"""MCP server "lumiere" (stdio): rig, song analysis, demo and QLC+ control."""

from __future__ import annotations

import asyncio
import functools
import logging
import xml.etree.ElementTree as ET
from pathlib import Path

import soundfile as sf
from mcp.server.mcpserver import MCPServer

from lumiere import GENERATED_PREFIX
from lumiere.audio import analysis as audio_analysis
from lumiere.qlc.bridge import FunctionInfo, QlcBridge, QlcUnavailable
from lumiere.qlc.functions import (
    ShowItem,
    ShowTrack,
    VcButton,
    add_audio,
    add_scene,
    add_show,
    add_vc_page,
    remove_vc_page,
)
from lumiere.qlc.workspace import Workspace
from lumiere.rig.library import FixtureLibrary
from lumiere.rig.model import RigModel, build_rig, summarize_rig

logging.getLogger("httpx").setLevel(logging.WARNING)

INSTRUCTIONS = (
    "lumiere lets you design light shows in QLC+ 5: read the rig of a QLC+ project, analyze a song "
    "(tempo, beats, parts, energy), generate scenes, shows and virtual-console pages into a project, "
    "load it into a running QLC+ and play it. "
    "Answer the user in their own language; tool output is in English — translate and explain it."
)

mcp = MCPServer("lumiere", instructions=INSTRUCTIONS)

DEMO_NAME = "Demo"
DEMO_PATH = f"{GENERATED_PREFIX}{DEMO_NAME}"
VC_TITLE = "AI – Demo"

# (name, red, green, blue, white)
PALETTE = [
    ("red", 255, 0, 0, 0),
    ("blue", 0, 0, 255, 0),
    ("amber", 255, 120, 0, 0),
    ("white", 255, 255, 255, 255),
    ("green", 0, 255, 0, 0),
    ("magenta", 255, 0, 255, 0),
]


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
        except Exception as exc:  # noqa: BLE001 - tool boundary
            return f"Unexpected error: {type(exc).__name__}: {exc}"

    return wrapper


def _tool(fn):
    return mcp.tool()(_safe(fn))


def _clean(text: str) -> str:
    return text.replace("|", "-")


@_tool
async def read_rig(project_path: str) -> str:
    """Describe the rig of a QLC+ project (.qxw): fixtures, capabilities and groups."""
    rig = build_rig(Path(project_path), FixtureLibrary())
    return summarize_rig(rig)


@_tool
async def analyze_song(audio_path: str) -> str:
    """Analyze a song (tempo, beats, parts, energy) and return a summary."""
    result = await asyncio.to_thread(audio_analysis.analyze_song, Path(audio_path))
    return audio_analysis.summarize_analysis(result)


def _color_values(rig: RigModel, fixture_ids: list[int], color) -> dict[tuple[int, int], int]:
    _, r, g, b, w = color
    wanted = {"red": r, "green": g, "blue": b, "white": w, "dimmer": 255}
    values: dict[tuple[int, int], int] = {}
    for fid in fixture_ids:
        fixture = rig.fixtures.get(fid)
        if fixture is None:
            continue
        has_rgb = {"red", "green", "blue"} <= {c.kind for c in fixture.channels}
        for idx, channel in enumerate(fixture.channels):
            if channel.kind == "dimmer":
                values[(fid, idx)] = 255
            elif has_rgb and channel.kind in wanted:
                values[(fid, idx)] = wanted[channel.kind]
    return values


@_tool
async def build_demo(project_path: str, audio_path: str) -> str:
    """Build the demo in the project: scenes, a Show "AI/Demo" synced to the song, a console page."""
    project = Path(project_path)
    audio = Path(audio_path)
    if not project.is_file():
        return f"Project not found: {project_path}"
    if not audio.is_file():
        return f"Audio file not found: {audio_path}"

    ws = Workspace.load(project)
    previous = ws.generated_ids()
    ws.remove_generated()
    remove_vc_page(ws, VC_TITLE)
    rig = build_rig(project, FixtureLibrary())
    song = await asyncio.to_thread(audio_analysis.analyze_song, audio)

    targets: list[tuple[str, list[int]]] = [
        (g.name or f"Group {g.id}", g.fixture_ids) for g in rig.groups if g.fixture_ids
    ]
    if not targets:
        targets = [(f.name, [f.id]) for f in sorted(rig.fixtures.values(), key=lambda f: f.id)]

    scene_ids: list[int] = []
    scene_names: list[str] = []
    for i, (name, ids) in enumerate(targets):
        color = PALETTE[i % len(PALETTE)]
        values = _color_values(rig, ids, color)
        if not values:
            continue
        label = f"{_clean(name)} – {color[0]}"
        scene_ids.append(add_scene(ws, label, DEMO_PATH, values, function_id=previous.pop((DEMO_PATH, label), None)))
        scene_names.append(label)
    if not scene_ids:
        return "No controllable fixture found in the project: nothing was generated."

    audio_id = add_audio(
        ws, _clean(audio.stem), DEMO_PATH, audio,
        function_id=previous.pop((DEMO_PATH, _clean(audio.stem)), None),
    )
    audio_ms = round(song.duration * 1000)
    light = ShowTrack("Light")
    for i, section in enumerate(song.sections):
        start = round(section.start * 1000)
        light.items.append(
            ShowItem(scene_ids[i % len(scene_ids)], start, max(1, round(section.end * 1000) - start))
        )
    show_end = max([audio_ms] + [it.start_ms + it.duration_ms for it in light.items])
    add_show(
        ws, DEMO_NAME, DEMO_PATH, song.tempo or 120,
        [ShowTrack("Audio", [ShowItem(audio_id, 0, audio_ms)]), light],
        function_id=previous.pop((DEMO_PATH, DEMO_NAME), None),
    )
    add_vc_page(ws, VC_TITLE, [VcButton(n, sid) for n, sid in zip(scene_names, scene_ids)])
    backup = ws.save(project, backup=True)

    return (
        f"Demo generated in {project.name} under {DEMO_PATH}: {len(scene_ids)} scene(s), "
        f"{len(song.sections)} part(s), Show \"{DEMO_NAME}\" of {show_end / 1000:.1f} s "
        f"(play \"{DEMO_PATH}/{DEMO_NAME}\"), console page \"{VC_TITLE}\".\n"
        f"Backup of the previous project: {backup if backup else 'none'}.\n"
        "If QLC+ has unsaved changes, they will be lost on the next load: "
        "save them before running load_in_qlc."
    )


@_tool
async def load_in_qlc(project_path: str) -> str:
    """Load the project into a running QLC+ (web access enabled with -w)."""
    xml = Path(project_path).read_bytes()
    bridge = QlcBridge.from_env()
    await bridge.load_project(xml)
    count = len(await bridge.list_functions())
    plural = "function" if count == 1 else "functions"
    return (
        f"Project loaded into QLC+ ({count} {plural}). "
        "Warning: QLC+ keeps the file name it was started with — do not save with Cmd+S unless it "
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
    """Start a QLC+ function by name (e.g. "AI/Demo/Demo" or "Demo"), or by numeric id."""
    return await _set_running(function_name, True)


@_tool
async def stop(function_name: str) -> str:
    """Stop a QLC+ function by name (or numeric id)."""
    return await _set_running(function_name, False)


def main() -> None:
    mcp.run()
