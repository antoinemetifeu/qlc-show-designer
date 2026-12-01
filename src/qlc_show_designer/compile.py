"""Compile a lighting plan into QLC+ functions: one Show per song, stable IDs, hand edits kept.

Build flow: load the workspace and the manifest, reconcile them (hand edits become detached,
hand deletions are not recreated), remove what will be rewritten, write every element of the
plan in a deterministic order with the ID the allocator gives it, then save the project (with a
timestamped backup, the 10 most recent kept) and the manifest.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, replace
from pathlib import Path

import soundfile as sf

from qlc_show_designer.audio.analysis import SongAnalysis
from qlc_show_designer.compile_effects import (
    ChaserSpec,
    EfxSpec,
    Placement,
    SceneSpec,
    Timing,
    Translator,
    ms,
)
from qlc_show_designer.manifest import Allocator, Manifest, prepare_rebuild, reconcile
from qlc_show_designer.plan.schema import Part, Plan, Song
from qlc_show_designer.project import Companion
from qlc_show_designer.qlc.functions import (
    ChaserStep,
    EfxFixture,
    ShowItem,
    ShowTrack,
    add_audio,
    add_chaser,
    add_efx,
    add_scene,
    add_show,
)
from qlc_show_designer.qlc.workspace import Workspace
from qlc_show_designer.rig.library import FixtureLibrary
from qlc_show_designer.rig.model import RigModel, build_rig

KEEP_BACKUPS = 10
_RANGE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*$")
_ACCENTS = "Accents"


# --- report ---------------------------------------------------------------------------------


def _summary(items: list[str], limit: int = 6) -> str:
    text = ", ".join(items[:limit])
    return text + (f" and {len(items) - limit} more" if len(items) > limit else "")


def _section(title: str, items: list[str], limit: int, noun: str) -> list[str]:
    if not items:
        return []
    lines = [f"{title}:"] + [f"- {x}" for x in items[:limit]]
    if len(items) > limit:
        lines.append(f"- and {len(items) - limit} more {noun}(s)")
    return lines


@dataclass
class BuildReport:
    created: int = 0
    reused: int = 0
    detached: list[str] = field(default_factory=list)
    """Keys edited by hand since the last build: kept as edited, no longer regenerated."""
    warnings: list[str] = field(default_factory=list)
    shows: dict[str, str] = field(default_factory=dict)
    """Song id -> `AI/<song>/<title>` of its Show."""
    show_ids: dict[str, int] = field(default_factory=dict)
    removed_by_user: list[str] = field(default_factory=list)
    overwritten: int = 0
    """Elements missing from songs whose project looks overwritten (not listed in `removed_by_user`)."""
    stale: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    removed: int = 0
    """Functions of a previous build that the plan no longer produces."""
    songs: int = 0
    backup: Path | None = None

    def text(self) -> str:
        lines = [f"Built {self.songs} song(s): {self.created} function(s) created, {self.reused} reused."]
        if self.removed:
            lines.append(f"Removed {self.removed} function(s) no longer in the plan.")
        if self.overwritten:
            lines.append(
                f"The project looks overwritten since the last build ({self.overwritten} elements missing). "
                'If you did not delete them on purpose, call reattach with ["all"] then build.'
            )
        for label, items in (
            ("Edited by hand, kept as edited (detached)", self.detached),
            ("Deleted by hand, not recreated", self.removed_by_user),
            ("Re-attach requested but no longer in the plan", self.stale),
            ("Not built", self.skipped),
        ):
            if items:
                lines.append(f"{label}: {_summary(items)}")
        lines += _section("Errors", self.errors, 8, "error")
        lines += _section("Warnings", self.warnings, 12, "warning")
        shows = [
            f"Show: {name} (id {self.show_ids[sid]})" if sid in self.show_ids else f"Show: {name}"
            for sid, name in self.shows.items()
        ]
        lines += shows[:10]
        if len(shows) > 10:
            lines.append(f"and {len(shows) - 10} more show(s)")
        if self.detached:
            lines.append("Re-attach a detached element to let qlc-show-designer regenerate it.")
        return "\n".join(lines)


# --- writing --------------------------------------------------------------------------------


@dataclass
class _AudioSpec:
    key: str
    name: str
    path: str
    file: Path


@dataclass
class _ShowSpec:
    key: str
    name: str
    path: str
    bpm: float
    tracks: list[ShowTrack]


class _Writer:
    """Writes specs with stable IDs; detached elements are referenced, never rewritten."""

    def __init__(self, ws: Workspace, manifest: Manifest, alloc: Allocator, report: BuildReport,
                 removed_now: set[str], warn):
        self.ws = ws
        self.warn = warn
        self.manifest = manifest
        self.alloc = alloc
        self.report = report
        self.removed_now = removed_now
        self.known = set(manifest.entries)
        self.ids: dict[str, int] = {}
        self.built: set[str] = set()
        self.audio_keys: list[str] = []
        self._seen: set[str] = set()

    def write(self, spec) -> int | None:
        key = spec.key
        if key in self._seen:
            self.warn(f"`{key}` is produced twice by the plan; the second one is ignored")
            return self.ids.get(key)
        self._seen.add(key)
        entry = self.manifest.entries.get(key)
        if entry is not None and entry.detached and self.alloc.is_available(key):
            fid = self.alloc.id_for(key)  # edited by hand: kept as edited, still referenced
            self.ids[key] = fid
            return fid
        if isinstance(spec, ChaserSpec):
            missing = [s.key for s in spec.steps if s.key not in self.ids]
            if missing:
                self.report.skipped.append(f"{key} (uses {missing[0]}, which is not built)")
                return None
        if not self.alloc.is_available(key):
            if key not in self.removed_now:
                self.report.skipped.append(f"{key} (deleted by hand)")
            return None
        fid = self.alloc.id_for(key)
        self.ids[key] = fid
        self._emit(spec, fid)
        self.manifest.record(key, self.ws.function_element(fid))
        self.built.add(key)
        if key in self.known:
            self.report.reused += 1
        else:
            self.report.created += 1
        return fid

    def _emit(self, spec, fid: int) -> None:
        ws = self.ws
        if isinstance(spec, SceneSpec):
            add_scene(ws, spec.name, spec.path, spec.values, function_id=fid,
                      fade_in_ms=spec.fade_in_ms, fade_out_ms=spec.fade_out_ms)
        elif isinstance(spec, ChaserSpec):
            steps = [ChaserStep(self.ids[s.key], s.fade_in_ms, s.hold_ms, s.fade_out_ms) for s in spec.steps]
            add_chaser(ws, spec.name, spec.path, steps, function_id=fid)
        elif isinstance(spec, EfxSpec):
            add_efx(ws, spec.name, spec.path, [EfxFixture(i) for i in spec.fixtures], spec.algorithm,
                    spec.width, spec.height, spec.x_offset, spec.y_offset, spec.duration_ms, function_id=fid)
        elif isinstance(spec, _AudioSpec):
            add_audio(ws, spec.name, spec.path, spec.file, function_id=fid)
            self.audio_keys.append(spec.key)
        elif isinstance(spec, _ShowSpec):
            add_show(ws, spec.name, spec.path, spec.bpm, spec.tracks, function_id=fid)
        else:  # pragma: no cover - programming error
            raise TypeError(f"unknown spec {spec!r}")


# --- songs ----------------------------------------------------------------------------------


def _clean(text: str) -> str:
    return text.replace("|", "-")


def _audio_file(project: Path, song: Song) -> Path:
    audio = Path(song.audio).expanduser()
    return audio if audio.is_absolute() else project.parent / audio


def _song_problem(project: Path, song: Song, analyses: dict[str, SongAnalysis]) -> str:
    if song.id not in analyses:
        return f"song `{song.id}`: no analysis; run analyze_song first"
    audio = _audio_file(project, song)
    if not audio.is_file():
        return f"song `{song.id}`: audio file not found: {audio}"
    try:
        sf.info(str(audio))
    except RuntimeError as e:
        return f"song `{song.id}`: cannot read the audio file {audio}: {e}"
    return ""


def _parts(song: Song, an: SongAnalysis, warn) -> list[tuple[float, float, str, Part]]:
    sections = {s.label: s for s in an.sections}
    out = []
    for key, part in song.parts.items():
        m = _RANGE.match(key)
        if key in sections:
            t0, t1 = sections[key].start, sections[key].end
        elif m:
            t0, t1 = float(m.group(1)), float(m.group(2))
        else:
            warn(f"songs.{song.id}.parts.{key}: unknown part; it is skipped")
            continue
        if t1 <= t0:
            warn(f"songs.{song.id}.parts.{key}: the part is empty; it is skipped")
            continue
        out.append((t0, t1, key, part))
    return sorted(out, key=lambda p: (p[0], p[2]))


def _minus(s: float, e: float, a: float, b: float) -> list[tuple[float, float]]:
    if b <= s or a >= e:
        return [(s, e)]
    return [seg for seg in ((s, a), (b, e)) if seg[1] - seg[0] > 1e-6]


def _cut(places: list[Placement], blackouts: list[tuple[str, float, float]]) -> list[Placement]:
    """Blackout accents cut holes in the items of their groups (dimmers mix highest-takes-precedence)."""
    out = []
    for p in places:
        pieces = [(p.start, p.end)]
        if p.cuttable and p.owner is not None:
            for g, a, b in blackouts:
                if g == p.owner:
                    pieces = [seg for s, e in pieces for seg in _minus(s, e, a, b)]
        out += [replace(p, start=s, end=e) for s, e in pieces]
    return out


def _tracks(places: list[Placement], ids: dict[str, int], audio_ms: int) -> list[ShowTrack]:
    items: dict[str, list[ShowItem]] = {}
    order: dict[str, tuple] = {}
    accents: list[ShowItem] = []
    for p in places:
        fid = ids.get(p.key)
        start, end = min(ms(p.start), audio_ms), min(ms(p.end), audio_ms)
        if fid is None or end <= start:
            continue
        item = ShowItem(fid, start, end - start)
        if p.owner is None:
            accents.append(item)
            continue
        items.setdefault(p.track, []).append(item)
        order.setdefault(p.track, (p.owner, p.track != p.owner, p.track))
    tracks = [ShowTrack(t, sorted(items[t], key=lambda i: (i.start_ms, i.function_id)))
              for t in sorted(items, key=order.__getitem__)]
    lanes: list[list[ShowItem]] = []
    for item in sorted(accents, key=lambda i: (i.start_ms, i.function_id)):
        for lane in lanes:  # items never overlap on a track
            if lane[-1].start_ms + lane[-1].duration_ms <= item.start_ms:
                lane.append(item)
                break
        else:
            lanes.append([item])
    tracks += [ShowTrack(_ACCENTS if n == 0 else f"{_ACCENTS} {n + 1}", lane) for n, lane in enumerate(lanes)]
    return tracks


def _build_song(song: Song, an: SongAnalysis, audio: Path, plan: Plan, tr: Translator, w: _Writer, warn) -> None:
    sid, title = song.id, _clean(song.title)
    info = sf.info(str(audio))
    audio_ms = round(info.frames / info.samplerate * 1000)
    fallback = plan.rules.fallback_bpm if plan.rules.fallback_bpm > 0 else 100.0
    if an.tempo <= 0:
        warn(f"song `{sid}`: no tempo detected; timing uses rules.fallback_bpm ({fallback:g} BPM)")
    specs, places, blackouts = [], [], []
    for t0, t1, pkey, part in _parts(song, an, warn):
        res = tr.part(sid, pkey, part, Timing.of(an, t0, t1, fallback), f"AI/{_clean(sid)}/{_clean(pkey)}")
        specs += res.specs
        places += res.placements
        blackouts += res.blackouts
    song_path = f"AI/{_clean(sid)}"
    audio_id = w.write(_AudioSpec(f"{sid}/audio", f"{title} (audio)", song_path, audio))
    for spec in specs:
        w.write(spec)
    tracks = _tracks(_cut(places, blackouts), w.ids, audio_ms)
    if audio_id is not None:
        tracks.insert(0, ShowTrack("Audio", [ShowItem(audio_id, 0, audio_ms)]))
    bpm = round(an.tempo) if an.tempo > 0 else fallback
    show_id = w.write(_ShowSpec(f"{sid}/show", title, song_path, bpm, tracks))
    if show_id is not None:
        el = w.ws.function_element(show_id)
        w.report.shows[sid] = f"{el.get('Path')}/{el.get('Name')}"
        w.report.show_ids[sid] = show_id
    w.report.songs += 1


# --- entry point ----------------------------------------------------------------------------


def _rotate_backups(project: Path, keep: int = KEEP_BACKUPS) -> None:
    pattern = re.compile(rf"^{re.escape(project.stem)}\.(\d{{8}}-\d{{6}})(?:-(\d+))?\.bak\.qxw$")
    found = [(m.group(1), int(m.group(2) or 1), p) for p in project.parent.iterdir() if (m := pattern.match(p.name))]
    baks = [p for *_, p in sorted(found, key=lambda t: t[:2])]
    for old in baks[:-keep]:
        old.unlink()


def _previous_functions(ws: Workspace, manifest: Manifest, song_ids: set[str]) -> dict[str, ET.Element]:
    """Attached generated functions of songs that cannot be built (kept as they are)."""
    out = {}
    for key, entry in manifest.entries.items():
        if entry.detached or key.split("/", 1)[0] not in song_ids:
            continue
        el = ws.function_element(entry.function_id)
        if el is not None and entry.is_ours(el):
            out[key] = el
    return out


def compile_project(
    project: Path,
    plan: Plan,
    rig: RigModel | None,
    analyses: dict[str, SongAnalysis],
    positions: dict,
    manifest: Manifest | None = None,
    *,
    library: FixtureLibrary | None = None,
) -> BuildReport:
    """Write the plan into the project's `.qxw` and return what was done.

    `rig` None: built from the loaded workspace (one parse). `manifest` None: loaded from the
    companion folder. The manifest is always saved to the companion folder. A song without
    analysis or audio file is reported as an error and keeps its previous functions.
    """
    project = Path(project)
    companion = Companion(project)
    report = BuildReport()
    warnings: dict[str, None] = {}

    def warn(message: str) -> None:
        warnings.setdefault(message, None)

    ws = Workspace.load(project)
    if manifest is None:
        manifest = Manifest.load(companion.manifest_path)
    if rig is None:
        rig = build_rig(ws, library or FixtureLibrary())
    attached: dict[str, int] = {}
    for key, entry in manifest.entries.items():
        if not entry.detached:
            attached[key.split("/", 1)[0]] = attached.get(key.split("/", 1)[0], 0) + 1
    rec = reconcile(ws, manifest)
    report.detached, report.removed_by_user = list(rec.detached), list(rec.removed_by_user)
    missing: dict[str, list[str]] = {}
    for key in rec.removed_by_user:
        missing.setdefault(key.split("/", 1)[0], []).append(key)
    for song_key, keys in missing.items():
        if len(keys) * 2 > attached.get(song_key, 0):
            report.overwritten += len(keys)
            report.removed_by_user = [k for k in report.removed_by_user if k not in keys]
    alloc = Allocator(ws, manifest)

    ready: dict[str, Path] = {}
    blocked: set[str] = set()
    for song in plan.songs:
        if song.id in ready or song.id in blocked:
            report.errors.append(f"song `{song.id}` appears twice in the plan; only the first one is built")
            continue
        problem = _song_problem(project, song, analyses)
        if problem:
            report.errors.append(f"{problem}. The song is not rebuilt; its previous functions are kept.")
            blocked.add(song.id)
        else:
            ready[song.id] = _audio_file(project, song)
    kept = _previous_functions(ws, manifest, blocked)

    prepare_rebuild(ws, manifest)
    for el in kept.values():
        ws.insert_function(el)

    writer = _Writer(ws, manifest, alloc, report, set(rec.removed_by_user), warn)
    tr = Translator(plan, rig, positions, warn)
    done: set[str] = set()
    for song in plan.songs:
        if song.id in ready and song.id not in done:
            done.add(song.id)
            _build_song(song, analyses[song.id], ready[song.id], plan, tr, writer, warn)
    report.warnings = list(warnings)

    report.stale = manifest.finish_build(writer.built | set(kept))
    keep = writer.built | set(kept)
    obsolete = [k for k, e in manifest.entries.items() if not e.detached and k not in keep]
    for key in obsolete:
        del manifest.entries[key]
    for key in [k for k, p in manifest.pages.items() if not p.detached and k not in keep]:
        del manifest.pages[key]
    report.removed = len(obsolete)

    report.backup = ws.save(project, backup=True)
    for key in writer.audio_keys:  # the audio Source is made relative to the project on save
        manifest.record(key, ws.function_element(writer.ids[key]))
    _rotate_backups(project)
    companion.dir.mkdir(parents=True, exist_ok=True)
    manifest.save(companion.manifest_path)
    return report
