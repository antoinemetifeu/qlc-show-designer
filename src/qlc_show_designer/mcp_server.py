"""MCP server "qlc-show-designer" (stdio): rig, song analysis, lighting plan, build, preview and QLC+ control."""

from __future__ import annotations

import asyncio
import functools
import json
import logging
import re
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

import soundfile as sf
import yaml
from mcp.server.mcpserver import MCPServer
from pydantic import ValidationError

from qlc_show_designer.audio import analysis as audio_analysis
from qlc_show_designer.audio.analysis import Correction, SongAnalysis
from qlc_show_designer.compile import _parts, compile_project
from qlc_show_designer.manifest import Allocator, Manifest, reattach as manifest_reattach
from qlc_show_designer.plan import positions as pos_mod
from qlc_show_designer.plan.effects import describe_effects
from qlc_show_designer.plan.schema import Plan
from qlc_show_designer.plan.validate import Problem, _pydantic_problems, format_problems, validate_plan as check_plan
from qlc_show_designer.project import Companion
from qlc_show_designer.qlc.bridge import FunctionInfo, QlcBridge, QlcUnavailable
from qlc_show_designer.qlc.functions import ShowItem, ShowTrack, add_fixture_group, add_show
from qlc_show_designer.qlc.workspace import Workspace, q
from qlc_show_designer.rig.library import FixtureLibrary
from qlc_show_designer.rig.model import (
    RigModel,
    build_rig,
    definitions_notice,
    orientation_warnings,
    propose_groups,
    summarize_rig,
)

logging.getLogger("httpx").setLevel(logging.WARNING)

INSTRUCTIONS = (
    "qlc-show-designer lets you design light shows in QLC+ 5. Workflow: read_rig (fixtures, groups, positions; "
    "define_groups and define_positions if needed), analyze_song for each song (fix the parts with "
    "correct_structure), list_effects, then write the lighting plan as YAML with write_plan (it is validated: "
    "fix the problems it lists), build it into the QLC+ project, load_in_qlc, then play or preview a part. "
    "Hand edits made in QLC+ are kept by the next build until reattach is called. "
    "Answer the user in their own language; tool output is in English — translate and explain it."
)

mcp = MCPServer("qlc-show-designer", instructions=INSTRUCTIONS)

PREVIEW_PATH = "AI/_preview"
PREVIEW_KEY = "_preview/show"
NO_PLAN = "No plan yet: call write_plan first."


def _audio_formats() -> str:
    available = sf.available_formats()
    return ", ".join(f.lower() for f in ("WAV", "FLAC", "OGG", "MP3", "AIFF") if f in available)


def _safe(fn):
    """Turn any error into an English sentence: never a traceback to Claude."""

    @functools.wraps(fn)
    async def wrapper(*args, **kwargs) -> str:
        try:
            return await fn(*args, **kwargs)
        except (QlcUnavailable, TimeoutError) as exc:
            return str(exc)
        except sf.LibsndfileError:
            return f"Unsupported audio format. Supported: {_audio_formats()}"
        except FileNotFoundError as exc:
            return f"File not found: {exc.filename or exc}"
        except ET.ParseError as exc:
            return f"Cannot read the QLC+ project (invalid XML): {exc}"
        except OSError as exc:
            return f"Cannot read file: {exc.filename or ''} ({exc.strerror or exc})".replace(" ()", "")
        except ValidationError as exc:  # never show pydantic's own text (it links to its docs)
            return "Invalid input:\n" + format_problems(_pydantic_problems(exc, {}))
        except ValueError as exc:  # explained errors (corrections, groups, manifest keys)
            return str(exc)
        except Exception as exc:  # noqa: BLE001 - tool boundary
            return f"Unexpected error: {type(exc).__name__}: {exc}"

    return wrapper


def _tool(fn):
    return mcp.tool()(_safe(fn))


def _clean(text: str) -> str:
    return text.replace("|", "-")


# --- project helpers -------------------------------------------------------------------------


def slugify(text: str) -> str:
    """Song id from a file stem: lowercase, spaces to `-`, only a-z, 0-9 and `-`."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9-]", "", ascii_text.lower().replace(" ", "-"))
    return re.sub(r"-{2,}", "-", slug).strip("-") or "song"


def _project(project: str) -> Path:
    path = Path(project).expanduser()
    if not path.is_file():
        raise FileNotFoundError(2, "No such file", str(path))
    return path


def _audio_file(project: Path, audio: str) -> Path:
    path = Path(audio).expanduser()
    return path if path.is_absolute() else project.parent / path


def _problem_lines(exc: ValidationError, what: str) -> str:
    """A pydantic error as readable English lines (no pydantic URLs)."""
    return f"Invalid {what}:\n" + format_problems(_pydantic_problems(exc, {}))


def _rig(project: Path) -> RigModel:
    return build_rig(project, FixtureLibrary())


def _positions(project: Path, rig: RigModel) -> tuple[pos_mod.Positions, bool]:
    """The positions of the project, or the approximate defaults (second value True)."""
    found = pos_mod.load_positions(Companion(project).positions_path)
    return (found, False) if found is not None else (pos_mod.default_positions(rig), True)


def _corrections(project: Path, song_id: str) -> list[Correction]:
    path = Companion(project).corrections_path(song_id)
    if not path.is_file():
        return []
    return [Correction.model_validate(c) for c in json.loads(path.read_text(encoding="utf-8"))]


def _analyze(project: Path | None, song_id: str | None, audio: Path, corrections: bool = True) -> SongAnalysis:
    result = audio_analysis.analyze_song(audio)
    if corrections and project is not None and song_id:
        found = _corrections(project, song_id)
        if found:
            result = audio_analysis.apply_corrections(result, found)
    return result


def _remember_song(project: Path, song_id: str, audio: Path) -> None:
    companion = Companion(project)
    known = {}
    if companion.songs_path.is_file():
        known = json.loads(companion.songs_path.read_text(encoding="utf-8"))
    known[song_id] = str(audio)
    companion.write_text(companion.songs_path, json.dumps(known, indent=2, sort_keys=True) + "\n")


def _plan_text(project: Path) -> str | None:
    path = Companion(project).plan_path
    return path.read_text(encoding="utf-8") if path.is_file() else None


def _raw_songs(raw) -> list[tuple[str, str]]:
    songs = raw.get("songs") if isinstance(raw, dict) else None
    if not isinstance(songs, list):
        return []
    return [
        (s["id"], s["audio"]) for s in songs
        if isinstance(s, dict) and isinstance(s.get("id"), str) and isinstance(s.get("audio"), str)
    ]


def _analyses_of(project: Path, raw) -> dict[str, SongAnalysis]:
    """Analyses (with corrections) of the plan's songs whose audio file exists."""
    out: dict[str, SongAnalysis] = {}
    for sid, audio in _raw_songs(raw):
        file = _audio_file(project, audio)
        if sid in out or not file.is_file():
            continue
        try:
            out[sid] = _analyze(project, sid, file)
        except Exception:  # noqa: BLE001 - reported by the validation as a missing analysis
            continue
    return out


def _validate(project: Path, text: str):
    try:
        raw = yaml.safe_load(text) if text.strip() else None
    except yaml.YAMLError:
        raw = None  # reported by the validation itself
    rig = _rig(project)
    positions, _ = _positions(project, rig)
    analyses = _analyses_of(project, raw)
    problems = check_plan(text, rig, analyses, positions)
    notice = definitions_notice(rig)
    if notice:
        problems = [Problem("warning", "rig", notice), *problems]
    return problems, rig, positions, analyses


# --- rig -------------------------------------------------------------------------------------


@_tool
async def read_rig(project: str) -> str:
    """Describe the rig of a QLC+ project (.qxw): fixtures, 3D positions, capabilities, groups.

    Proposes groups when the project has none (not written: confirm, then define_groups) and
    default positions for the moving heads when positions.yaml is missing.

    Args:
        project: path of the .qxw file.
    """
    path = _project(project)
    rig = _rig(path)
    lines = []
    notice = definitions_notice(rig)
    if notice:
        lines.append(f"WARNING: {notice}")
    lines.append(summarize_rig(rig))
    placed = [f for f in sorted(rig.fixtures.values(), key=lambda f: f.id) if f.position_mm is not None]
    if placed:
        lines.append("Positions in the 3D view (mm x/y/z, rotation x/y/z in degrees):")
        for f in placed:
            x, y, z = f.position_mm
            rx, ry, rz = f.rotation
            lines.append(f"- #{f.id}: {x}/{y}/{z}, rotation {rx:g}/{ry:g}/{rz:g}")
    hints = orientation_warnings(rig)
    if hints:
        lines.append("Orientation warnings:")
        lines.extend(f"- {h}" for h in hints)
    if not rig.groups and rig.fixtures:
        lines.append(
            "No fixture group in the project. Proposed groups (not written; ask the user, then call define_groups):"
        )
        lines.extend(f"- {name}: {ids}" for name, ids in propose_groups(rig).items())
    found = pos_mod.load_positions(Companion(path).positions_path)
    if found is not None:
        lines.append("Named positions (positions.yaml):")
        lines.append(pos_mod.describe_positions(found))
    elif pos_mod.moving_groups(rig):
        lines.append(
            f"No positions.yaml yet. Default positions ({pos_mod.APPROXIMATE}); call define_positions to save them:"
        )
        lines.append(pos_mod.describe_positions(pos_mod.default_positions(rig)))
    return "\n".join(lines)


@_tool
async def define_groups(project: str, groups: dict[str, list[int]]) -> str:
    """Write fixture groups into the project (after the user validated them). A backup is made first.

    Args:
        project: path of the .qxw file.
        groups: group name -> fixture ids (as listed by read_rig).
    """
    path = _project(project)
    ws = Workspace.load(path)
    for name, ids in groups.items():
        add_fixture_group(ws, name, list(ids))
    backup = ws.save(path, backup=True)
    return (
        f"{len(groups)} group(s) written to {path.name}. Backup: {backup.name if backup else 'none'}. "
        "Reload the project in QLC+ (load_in_qlc) to see them."
    )


@_tool
async def define_positions(project: str, positions: dict[str, dict[str, dict[str, float]]]) -> str:
    """Write named pan/tilt positions (positions.yaml), merged over the existing ones.

    When the file is missing the approximate defaults are the base. Pan and tilt are degrees from
    the centre of the range; tilt 0 aims straight down for a hung head.

    Args:
        project: path of the .qxw file.
        positions: position name -> group name -> {"pan": degrees, "tilt": degrees}; {} saves the defaults.
    """
    path = _project(project)
    rig = _rig(path)
    base, is_default = _positions(path, rig)
    merged = {name: dict(table) for name, table in base.items()}
    for name, table in positions.items():
        for group, value in table.items():
            try:
                merged.setdefault(name, {})[group] = pos_mod.Position.model_validate(value)
            except ValidationError as exc:
                raise ValueError(_problem_lines(exc, f"position `{name}` for group `{group}` (needs pan and tilt)")) from None
    companion = Companion(path)
    companion.write_text(companion.positions_path, pos_mod.dump_positions(merged))
    note = f" Defaults are {pos_mod.APPROXIMATE}." if is_default else ""
    return f"Saved {len(merged)} position(s).{note}\n{pos_mod.describe_positions(merged)}"


# --- songs -----------------------------------------------------------------------------------


@_tool
async def analyze_song(audio: str, project: str | None = None) -> str:
    """Analyze a song: tempo, parts with energy, attack density and kicks, and its song id.

    With `project`, the structure corrections saved for the song are applied and the song id
    (file name, slugified) is the one to use in the plan.

    Args:
        audio: path of the audio file (relative to the project folder when `project` is given).
        project: path of the .qxw file (optional).
    """
    if project is None:
        result = await asyncio.to_thread(audio_analysis.analyze_song, Path(audio).expanduser())
        return audio_analysis.summarize_analysis(result)
    proj = _project(project)
    file = _audio_file(proj, audio)
    song_id = slugify(file.stem)
    result = await asyncio.to_thread(_analyze, proj, song_id, file)
    _remember_song(proj, song_id, file)
    return audio_analysis.summarize_analysis(result, song_id)


def _song_audio(project: Path, song_id: str) -> Path:
    text = _plan_text(project)
    try:
        raw = yaml.safe_load(text) if text else None
    except yaml.YAMLError:
        raw = None
    for sid, audio in _raw_songs(raw):
        if sid == song_id:
            return _audio_file(project, audio)
    songs = Companion(project).songs_path
    known = json.loads(songs.read_text(encoding="utf-8")) if songs.is_file() else {}
    if song_id in known:
        return Path(known[song_id]).expanduser()
    raise ValueError(f"Unknown song '{song_id}': call analyze_song with the project first.")


@_tool
async def correct_structure(project: str, song_id: str, corrections: list[dict]) -> str:
    """Correct the parts of a song; corrections are saved and applied by every later analysis.

    Each correction is {"action": ..., "part": label, ...}: "move_start" (time), "rename" (name),
    "merge_with_next", "split" (time and name of the new second part). An empty list removes all
    corrections of the song.

    Args:
        project: path of the .qxw file.
        song_id: song id given by analyze_song.
        corrections: new corrections, applied after the saved ones.
    """
    proj = _project(project)
    companion = Companion(proj)
    audio = _song_audio(proj, song_id)
    path = companion.corrections_path(song_id)
    base = await asyncio.to_thread(_analyze, proj, song_id, audio, False)
    if not corrections:
        path.unlink(missing_ok=True)
        return "Corrections removed.\n" + audio_analysis.summarize_analysis(base, song_id)
    new = []
    for n, c in enumerate(corrections, 1):
        try:
            new.append(Correction.model_validate(c))
        except ValidationError as exc:
            raise ValueError(_problem_lines(exc, f"correction #{n}")) from None
    everything = _corrections(proj, song_id) + new
    result = audio_analysis.apply_corrections(base, everything)  # raises with the valid parts listed
    companion.write_text(path, json.dumps([c.model_dump(exclude_none=True) for c in everything], indent=2) + "\n")
    return audio_analysis.summarize_analysis(result, song_id)


@_tool
async def list_effects() -> str:
    """List the effects a plan layer can use, with their parameters."""
    return describe_effects()


# --- plan ------------------------------------------------------------------------------------


@_tool
async def get_plan(project: str) -> str:
    """Return the current lighting plan (YAML) of the project.

    Args:
        project: path of the .qxw file.
    """
    return _plan_text(_project(project)) or NO_PLAN


@_tool
async def write_plan(project: str, yaml_text: str) -> str:
    """Validate a lighting plan (YAML) and save it; nothing is written when there are errors.

    Args:
        project: path of the .qxw file.
        yaml_text: the whole plan as YAML (version, show, palette, rules, songs).
    """
    path = _project(project)
    problems, *_ = await asyncio.to_thread(_validate, path, yaml_text)
    if any(p.severity == "error" for p in problems):
        return "Plan not saved.\n" + format_problems(problems)
    companion = Companion(path)
    companion.write_text(companion.plan_path, yaml_text if yaml_text.endswith("\n") else yaml_text + "\n")
    warnings = [p for p in problems if p.severity == "warning"]
    return "Plan saved." + (f"\n{format_problems(warnings)}" if warnings else "")


@_tool
async def validate_plan(project: str) -> str:
    """Validate the saved plan against the rig, the songs and the positions.

    Args:
        project: path of the .qxw file.
    """
    path = _project(project)
    text = _plan_text(path)
    if text is None:
        return NO_PLAN
    problems, *_ = await asyncio.to_thread(_validate, path, text)
    return format_problems(problems)


def _drop_preview(project: Path) -> None:
    """Remove the temporary preview Show so it never mixes with a build."""
    companion = Companion(project)
    manifest = Manifest.load(companion.manifest_path)
    ws = Workspace.load(project)
    changed = False
    for el in ws.engine.findall(q("Function")):
        if el.get("Path") == PREVIEW_PATH:
            ws.remove_function(int(el.get("ID")))
            changed = True
    if changed:
        ws.save(project, backup=False)
    if manifest.entries.pop(PREVIEW_KEY, None) is not None:
        manifest.save(companion.manifest_path)


@_tool
async def build(project: str) -> str:
    """Compile the saved plan into the QLC+ project: one Show per song (audio and lights).

    Stable ids: building again only rewrites what changed in the plan; functions edited by hand
    in QLC+ are kept (detached) until reattach.

    Args:
        project: path of the .qxw file.
    """
    path = _project(project)
    text = _plan_text(path)
    if text is None:
        return NO_PLAN
    problems, rig, positions, analyses = await asyncio.to_thread(_validate, path, text)
    if any(p.severity == "error" for p in problems):
        return "Plan has errors; fix them with write_plan, nothing was built.\n" + format_problems(problems)
    plan = Plan.model_validate(yaml.safe_load(text))
    _drop_preview(path)
    report = await asyncio.to_thread(
        compile_project, path, plan, rig, analyses, positions, library=FixtureLibrary()
    )
    lines = [report.text()]
    notice = definitions_notice(rig)
    if notice:
        lines.insert(0, f"WARNING: {notice}")
    if not Companion(path).positions_path.is_file() and pos_mod.moving_groups(rig):
        lines.append(f"positions.yaml is missing: default positions were used ({pos_mod.APPROXIMATE}).")
    lines.append(
        "Next: load_in_qlc to try it (unsaved changes in QLC+ are replaced, so save them first). "
        "To keep hand edits made in QLC+ for the next build, save (Cmd+S / Ctrl+S) in QLC+ before building again."
    )
    return "\n".join(lines)


@_tool
async def reattach(project: str, keys: list[str]) -> str:
    """Let the next build overwrite elements edited or deleted by hand in QLC+.

    Args:
        project: path of the .qxw file.
        keys: manifest keys as listed by build (e.g. "anthem/show"), or ["all"].
    """
    path = _project(project)
    companion = Companion(path)
    manifest = Manifest.load(companion.manifest_path)
    manifest_reattach(manifest, "all" if keys == ["all"] else list(keys))
    companion.dir.mkdir(parents=True, exist_ok=True)
    manifest.save(companion.manifest_path)
    pending = [k for k, e in [*manifest.entries.items(), *manifest.pages.items()] if e.reattach_pending]
    return f"{len(pending)} element(s) will be regenerated by the next build: call build."


# --- QLC+ ------------------------------------------------------------------------------------


async def _load(bridge: QlcBridge, project: Path) -> tuple[int, int]:
    """Stop what runs (QLC+ 5.3.1 can crash otherwise), load the project; return (stopped, functions)."""
    xml = project.read_bytes()
    stopped = await bridge.stop_all()
    await bridge.load_project(xml)
    return stopped, len(await bridge.list_functions())


@_tool
async def preview(project: str, song_id: str, part: str) -> str:
    """Play one part of a built song, lights only, from a temporary Show "AI/_preview/...".

    The preview replaces the previous one and is removed by the next build. Use stop to end it.
    It also loads the project into QLC+: that REPLACES what is open there, so unsaved changes in
    QLC+ are lost. Save first (Cmd+S / Ctrl+S).

    Args:
        project: path of the .qxw file.
        song_id: song id of the plan.
        part: part key as written in the plan (label or "start-end" seconds).
    """
    path = _project(project)
    text = _plan_text(path)
    if text is None:
        return NO_PLAN
    plan = Plan.model_validate(yaml.safe_load(text))
    song = next((s for s in plan.songs if s.id == song_id), None)
    if song is None:
        return f"Unknown song '{song_id}'. Songs in the plan: {', '.join(s.id for s in plan.songs)}."
    analysis = await asyncio.to_thread(_analyze, path, song_id, _audio_file(path, song.audio))
    spans = {key: (t0, t1) for t0, t1, key, _ in _parts(song, analysis, lambda m: None)}
    if part not in spans:
        return f"Unknown part '{part}' in song '{song_id}'. Parts: {', '.join(spans) or 'none'}."
    t0, t1 = round(spans[part][0] * 1000), round(spans[part][1] * 1000)

    companion = Companion(path)
    manifest = Manifest.load(companion.manifest_path)
    ws = Workspace.load(path)
    entry = manifest.entries.get(f"{song_id}/show")
    show = ws.function_element(entry.function_id) if entry else None
    if show is None:
        return f"Song '{song_id}' is not built yet: call build first."
    tracks = []
    for track in show.findall(q("Track")):
        if track.get("Name") == "Audio":
            continue
        items = []
        for sf_ in track.findall(q("ShowFunction")):
            start, dur = int(sf_.get("StartTime", "0")), int(sf_.get("Duration", "0"))
            end = min(start + dur, t1)
            if end > t0 and start < t1:
                items.append(ShowItem(int(sf_.get("ID")), max(start, t0) - t0, end - max(start, t0)))
        if items:
            tracks.append(ShowTrack(track.get("Name", ""), items))
    if not tracks:
        return f"Nothing to preview in part '{part}': no light item overlaps it."
    for el in ws.engine.findall(q("Function")):
        if el.get("Path") == PREVIEW_PATH:
            ws.remove_function(int(el.get("ID")))
    fid = Allocator(ws, manifest).id_for(PREVIEW_KEY)
    bpm = float(show.find(q("TimeDivision")).get("BPM", "120"))
    name = _clean(f"{song_id}-{part}")
    add_show(ws, name, PREVIEW_PATH, bpm, tracks, function_id=fid)
    manifest.record(PREVIEW_KEY, ws.function_element(fid))
    ws.save(path, backup=False)
    companion.dir.mkdir(parents=True, exist_ok=True)
    manifest.save(companion.manifest_path)

    bridge = QlcBridge.from_env()
    await _load(bridge, path)
    await bridge.set_function_running(fid, True)
    return (
        f"Previewing {song_id} / {part} ({(t1 - t0) / 1000:.1f} s, lights only) as "
        f"\"{PREVIEW_PATH}/{name}\". Call stop to end it. "
        "The project was reloaded in QLC+: anything unsaved there was replaced."
    )


@_tool
async def load_in_qlc(project: str) -> str:
    """Load the project into a running QLC+ (web access enabled with -w); running functions are stopped first.

    Args:
        project: path of the .qxw file.
    """
    stopped, count = await _load(QlcBridge.from_env(), _project(project))
    plural = "function" if count == 1 else "functions"
    note = f" Stopped {stopped} running function(s) first." if stopped else ""
    return (
        f"Project loaded into QLC+ ({count} {plural}).{note} "
        "Warning: QLC+ keeps the file name it was started with — do not save (Cmd+S / Ctrl+S) unless it "
        "is this same project; otherwise restart QLC+ with -o <project> -w."
    )


@_tool
async def list_qlc_functions() -> str:
    """List the functions of the project currently loaded in QLC+."""
    functions = await QlcBridge.from_env().list_functions()
    if not functions:
        return "No function in the loaded project."
    return "\n".join(f"- {f.id}: {f.name}" for f in functions)


def _resolve(functions: list[FunctionInfo], query: str) -> FunctionInfo | str:
    """Resolve a function by exact name.

    QLC+ (getFunctionsList) only returns the bare name, without the path: so we try
    the query as is, then its last segment ("AI/Demo/Demo" -> "Demo"), then a numeric
    id. If several functions share that name, we refuse to guess and list the ids to use.
    """
    query = query.strip()
    candidates = [query, query.rsplit("/", 1)[-1]]
    for cand in candidates:
        matches = [f for f in functions if f.name == cand]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            ids = ", ".join(str(f.id) for f in matches)
            return f"Several functions are named \"{cand}\" (ids {ids}): pass its id instead (e.g. play(\"{matches[0].id}\"))."
    if query.isdigit():
        matches = [f for f in functions if f.id == int(query)]
        if matches:
            return matches[0]
    return f"No function named \"{query}\" in QLC+. Use list_qlc_functions to see the names."


async def _set_running(function_name: str, running: bool) -> str:
    bridge = QlcBridge.from_env()
    found = _resolve(await bridge.list_functions(), function_name)
    if isinstance(found, str):
        return found
    await bridge.set_function_running(found.id, running)
    return f"Function \"{found.name}\" {'started' if running else 'stopped'}."


@_tool
async def play(function_name: str) -> str:
    """Start a QLC+ function by name (e.g. "AI/anthem/Anthem" or "Anthem"), or by numeric id."""
    return await _set_running(function_name, True)


@_tool
async def stop(function_name: str = "") -> str:
    """Stop a QLC+ function by name (or numeric id); with no name, stop every running function."""
    if not function_name.strip():
        stopped = await QlcBridge.from_env().stop_all()
        return f"Stopped {stopped} running function(s)."
    return await _set_running(function_name, False)


def main() -> None:
    mcp.run()
