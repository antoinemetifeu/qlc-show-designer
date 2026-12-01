"""Add generated Scene / Audio / Show functions and virtual-console pages."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import soundfile as sf

from qlc_show_designer import GENERATED_PREFIX
from qlc_show_designer.qlc.workspace import Workspace, q


@dataclass
class ShowItem:
    function_id: int
    start_ms: int
    duration_ms: int


@dataclass
class ShowTrack:
    name: str
    items: list[ShowItem] = field(default_factory=list)


@dataclass
class VcButton:
    label: str
    function_id: int


def _check(name: str, path: str) -> None:
    if "|" in name or "|" in path:
        raise ValueError(f"'|' is not allowed in a name or path: {name!r}, {path!r}")
    if not path.startswith(GENERATED_PREFIX):
        raise ValueError(f"a generated function path must start with {GENERATED_PREFIX!r}: {path!r}")


def _new_function(
    ws: Workspace, ftype: str, name: str, path: str, function_id: int | None = None
) -> ET.Element:
    """Build a Function element (not yet inserted: callers insert once fully built).

    `function_id` lets a rebuild keep the ID a generated function had before; it must not
    collide with a function that is still in the project (i.e. a non-generated one).
    """
    _check(name, path)
    if function_id is None:
        fid = ws.next_function_id()
    else:
        fid = int(function_id)
        if fid < 0 or any(i == fid for i, _, _ in ws.functions()):
            raise ValueError(f"function id already used or invalid: {function_id}")
    return ET.Element(q("Function"), {"ID": str(fid), "Type": ftype, "Name": name, "Path": path})


def _sub(parent: ET.Element, tag: str, attrs: dict[str, str] | None = None, text: str | None = None) -> ET.Element:
    el = ET.SubElement(parent, q(tag), attrs or {})
    if text is not None:
        el.text = text
    return el


def add_scene(
    ws: Workspace, name: str, path: str, values: dict[tuple[int, int], int], *, function_id: int | None = None,
    fade_in_ms: int = 0, fade_out_ms: int = 0,
) -> int:
    if fade_in_ms < 0 or fade_out_ms < 0:
        raise ValueError(f"scene fade times must be >= 0: {fade_in_ms}, {fade_out_ms}")
    func = _new_function(ws, "Scene", name, path, function_id)
    _sub(func, "Speed", {"FadeIn": str(int(fade_in_ms)), "FadeOut": str(int(fade_out_ms)), "Duration": "0"})
    by_fixture: dict[int, dict[int, int]] = {}
    for (fid, ch), val in values.items():
        by_fixture.setdefault(fid, {})[ch] = max(0, min(255, int(val)))
    for fid in sorted(by_fixture):
        chans = by_fixture[fid]
        _sub(func, "FixtureVal", {"ID": str(fid)}, ",".join(f"{ch},{chans[ch]}" for ch in sorted(chans)))
    ws.insert_function(func)
    return int(func.get("ID"))


def add_audio(
    ws: Workspace, name: str, path: str, audio_file: Path, *, function_id: int | None = None
) -> int:
    audio_file = Path(audio_file).resolve()
    func = _new_function(ws, "Audio", name, path, function_id)
    info = sf.info(str(audio_file))  # may raise: nothing inserted yet
    duration = round(info.frames / info.samplerate * 1000)
    _sub(func, "Speed", {"FadeIn": "0", "FadeOut": "0", "Duration": str(duration)})
    _sub(func, "RunOrder", text="SingleShot")
    _sub(func, "Source", text=str(audio_file))
    ws.insert_function(func)
    ws.audio_sources[func] = audio_file
    return int(func.get("ID"))


_COLORS = ["#608053", "#646464", "#5b7ea8", "#a8785b", "#8a5ba8", "#a85b6e"]


def add_show(
    ws: Workspace, name: str, path: str, bpm: float, tracks: list[ShowTrack], *, function_id: int | None = None
) -> int:
    func = _new_function(ws, "Show", name, path, function_id)
    for track in tracks:
        if "|" in track.name:
            raise ValueError(f"'|' is not allowed in a name: {track.name!r}")
    _sub(func, "TimeDivision", {"Type": "Time", "BPM": str(int(bpm)) if float(bpm).is_integer() else str(bpm)})
    for tid, track in enumerate(tracks):
        tel = _sub(func, "Track", {"ID": str(tid), "Name": track.name, "isMute": "0"})
        for item in track.items:
            _sub(tel, "ShowFunction", {
                "ID": str(item.function_id), "StartTime": str(int(item.start_ms)),
                "Duration": str(int(item.duration_ms)), "Color": _COLORS[tid % len(_COLORS)],
            })
    ws.insert_function(func)
    return int(func.get("ID"))


BUTTON_W, BUTTON_H, GAP = 100, 60, 20
COLUMNS = 8


def _next_widget_id(vc: ET.Element) -> int:
    ids = [int(e.get("ID")) for e in vc.iter()
           if e.find(q("WindowState")) is not None and e.get("ID", "").isdigit()]
    return max(ids) + 1 if ids else 0


_PAGE_PROPS = {q(t) for t in (
    "Appearance", "WindowState", "AllowResize", "ShowHeader", "ShowEnableButton", "Collapsed", "Disabled"
)}


def remove_vc_page(ws: Workspace, title: str) -> None:
    """Remove the generated virtual-console page(s) captioned `title`."""
    vc = ws.root.find(q("VirtualConsole"))
    if vc is None:
        return
    for frame in vc.findall(q("Frame")):
        if frame.get("Caption") == title:
            vc.remove(frame)


def add_vc_page(ws: Workspace, title: str, buttons: list[VcButton]) -> list[int]:
    """Add a page; return the widget IDs of its buttons (the manifest tracks a page by them).

    Pages carry no ID of their own in QLC+ files. An empty page is refused: it could not be tracked.
    """
    if not buttons:
        raise ValueError("a virtual-console page needs at least one button")
    for b in buttons:
        if "|" in b.label:
            raise ValueError(f"'|' is not allowed in a name: {b.label!r}")
    if "|" in title:
        raise ValueError(f"'|' is not allowed in a name: {title!r}")
    root = ws.root
    vc = root.find(q("VirtualConsole"))
    if vc is None:
        vc = ET.SubElement(root, q("VirtualConsole"))
    template = vc.find(q("Frame"))
    page = ET.SubElement(vc, q("Frame"), {"Caption": title})
    if template is not None:
        for child in template:
            # page properties only: never widgets (they carry an ID or a WindowState child)
            if (
                child.tag in _PAGE_PROPS
                and child.get("ID") is None
                and child.find(q("WindowState")) is None
            ):
                page.append(ET.fromstring(ET.tostring(child)))
    else:
        app = _sub(page, "Appearance")
        _sub(app, "Font", text="Roboto Condensed,16,-1,5,400,0,0,0,0,0,0,0,0,0,0,1")
        _sub(page, "WindowState", {"Visible": "True", "X": "0", "Y": "0", "Width": "1920", "Height": "1080"})
        for tag, val in [("AllowResize", "False"), ("ShowHeader", "False"), ("ShowEnableButton", "True"),
                         ("Collapsed", "False"), ("Disabled", "False")]:
            _sub(page, tag, text=val)
    next_id = _next_widget_id(vc)
    for i, b in enumerate(buttons):
        col, row = i % COLUMNS, i // COLUMNS
        btn = _sub(page, "Button", {"Caption": b.label, "ID": str(next_id + i)})
        _sub(btn, "WindowState", {
            "Visible": "True", "X": str(GAP + col * (BUTTON_W + GAP)),
            "Y": str(GAP + row * (BUTTON_H + GAP)), "Width": str(BUTTON_W), "Height": str(BUTTON_H)})
        _sub(btn, "Function", {"ID": str(b.function_id)})
        _sub(btn, "Action", text="Toggle")
    return [next_id + i for i in range(len(buttons))]


@dataclass
class ChaserStep:
    function_id: int
    fade_in_ms: int
    hold_ms: int
    fade_out_ms: int


def add_chaser(
    ws: Workspace, name: str, path: str, steps: list[ChaserStep], loop: bool = True,
    function_id: int | None = None,
) -> int:
    func = _new_function(ws, "Chaser", name, path, function_id)
    if not steps:
        raise ValueError("a chaser needs at least one step")
    known = {i for i, _, _ in ws.functions()}
    for s in steps:
        if s.function_id not in known:
            raise ValueError(f"chaser step references an unknown function id: {s.function_id}")
        if min(s.fade_in_ms, s.hold_ms, s.fade_out_ms) < 0:
            raise ValueError(f"chaser step times must be >= 0: {s}")
    _sub(func, "Speed", {"FadeIn": "0", "FadeOut": "0", "Duration": str(int(steps[0].hold_ms))})
    _sub(func, "Direction", text="Forward")
    _sub(func, "RunOrder", text="Loop" if loop else "SingleShot")
    _sub(func, "SpeedModes", {"FadeIn": "PerStep", "FadeOut": "PerStep", "Duration": "PerStep"})
    for n, s in enumerate(steps):
        _sub(func, "Step", {"Number": str(n), "FadeIn": str(int(s.fade_in_ms)),
                            "Hold": str(int(s.hold_ms)), "FadeOut": str(int(s.fade_out_ms))},
             str(int(s.function_id)))
    ws.insert_function(func)
    return int(func.get("ID"))


@dataclass
class EfxFixture:
    fixture_id: int
    head: int = 0
    start_offset: int = 0


# (frequency, phase) for the X and Y axes, as QLC+ defaults them per algorithm
_EFX_AXES = {
    "Circle": ((1, 90), (1, 0)),
    "Eight": ((2, 90), (1, 0)),
    "Line": ((1, 0), (1, 0)),
}


def _fixture_ids(ws: Workspace) -> set[int]:
    return {int(f.findtext(q("ID"))) for f in ws.engine.findall(q("Fixture")) if f.findtext(q("ID"))}


def add_efx(
    ws: Workspace, name: str, path: str, fixtures: list[EfxFixture],
    algorithm: Literal["Circle", "Eight", "Line"], width: int, height: int, x_offset: int, y_offset: int,
    duration_ms: int, propagation: Literal["Parallel", "Serial", "Asymmetric"] = "Asymmetric",
    function_id: int | None = None,
) -> int:
    func = _new_function(ws, "EFX", name, path, function_id)
    if algorithm not in _EFX_AXES:
        raise ValueError(f"unknown EFX algorithm: {algorithm!r}")
    if propagation not in ("Parallel", "Serial", "Asymmetric"):
        raise ValueError(f"unknown EFX propagation mode: {propagation!r}")
    for label, v in (("width", width), ("height", height), ("x_offset", x_offset), ("y_offset", y_offset)):
        if not 0 <= int(v) <= 255:
            raise ValueError(f"EFX {label} must be between 0 and 255: {v}")
    if duration_ms <= 0:
        raise ValueError(f"EFX duration_ms must be > 0: {duration_ms}")
    if not fixtures:
        raise ValueError("an EFX needs at least one fixture")
    known = _fixture_ids(ws)
    for f in fixtures:
        if f.fixture_id not in known:
            raise ValueError(f"EFX references an unknown fixture id: {f.fixture_id}")
        if f.head < 0 or f.start_offset < 0:
            raise ValueError(f"EFX head and start_offset must be >= 0: {f}")
    for f in fixtures:
        fe = _sub(func, "Fixture")
        _sub(fe, "ID", text=str(f.fixture_id))
        _sub(fe, "Head", text=str(f.head))
        _sub(fe, "Mode", text="0")
        _sub(fe, "Direction", text="Forward")
        _sub(fe, "StartOffset", text=str(f.start_offset))
    _sub(func, "PropagationMode", text=propagation)
    _sub(func, "Speed", {"FadeIn": "0", "FadeOut": "0", "Duration": str(int(duration_ms))})
    _sub(func, "Direction", text="Forward")
    _sub(func, "RunOrder", text="Loop")
    _sub(func, "Algorithm", text=algorithm)
    _sub(func, "Width", text=str(int(width)))
    _sub(func, "Height", text=str(int(height)))
    _sub(func, "Rotation", text="0")
    _sub(func, "StartOffset", text="0")
    _sub(func, "IsRelative", text="0")
    _sub(func, "DimmerControl", text="0")
    for axis, off, (freq, phase) in zip(("X", "Y"), (x_offset, y_offset), _EFX_AXES[algorithm]):
        ax = _sub(func, "Axis", {"Name": axis})
        _sub(ax, "Offset", text=str(int(off)))
        _sub(ax, "Frequency", text=str(freq))
        _sub(ax, "Phase", text=str(phase))
    ws.insert_function(func)
    return int(func.get("ID"))


def add_fixture_group(ws: Workspace, name: str, fixture_ids: list[int]) -> int:
    """Add a FixtureGroup. The only writer allowed outside the generated `AI/` path rule."""
    if "|" in name:
        raise ValueError(f"'|' is not allowed in a name: {name!r}")
    engine = ws.engine
    groups = engine.findall(q("FixtureGroup"))
    if any(g.findtext(q("Name")) == name for g in groups):
        raise ValueError(f"a fixture group named {name!r} already exists")
    if not fixture_ids:
        raise ValueError("a fixture group needs at least one fixture")
    known = _fixture_ids(ws)
    for fid in fixture_ids:
        if fid not in known:
            raise ValueError(f"unknown fixture id: {fid}")
    gid = max((int(g.get("ID", "-1")) for g in groups), default=-1) + 1
    group = ET.Element(q("FixtureGroup"), {"ID": str(gid)})
    _sub(group, "Name", text=name)
    _sub(group, "Size", {"X": str(len(fixture_ids)), "Y": "1"})
    for x, fid in enumerate(fixture_ids):
        _sub(group, "Head", {"X": str(x), "Y": "0", "Fixture": str(fid)}, "0")
    kids = list(engine)
    for tag in ("FixtureGroup", "Fixture", "InputOutputMap"):
        idx = [i for i, c in enumerate(kids) if c.tag == q(tag)]
        if idx:
            engine.insert(idx[-1] + 1, group)
            return gid
    engine.insert(0, group)
    return gid
