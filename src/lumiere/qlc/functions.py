"""Add generated Scene / Audio / Show functions and virtual-console pages."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import soundfile as sf

from lumiere.qlc.workspace import Workspace, q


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
        raise ValueError(f"'|' interdit dans le nom ou le chemin : {name!r}, {path!r}")
    if not path.startswith("IA/"):
        raise ValueError(f"le chemin d'une fonction générée doit commencer par 'IA/' : {path!r}")


def _new_function(ws: Workspace, ftype: str, name: str, path: str) -> ET.Element:
    """Build a Function element (not yet inserted: callers insert once fully built)."""
    _check(name, path)
    return ET.Element(q("Function"), {"ID": str(ws.next_function_id()), "Type": ftype, "Name": name, "Path": path})


def _sub(parent: ET.Element, tag: str, attrs: dict[str, str] | None = None, text: str | None = None) -> ET.Element:
    el = ET.SubElement(parent, q(tag), attrs or {})
    if text is not None:
        el.text = text
    return el


def add_scene(ws: Workspace, name: str, path: str, values: dict[tuple[int, int], int]) -> int:
    func = _new_function(ws, "Scene", name, path)
    _sub(func, "Speed", {"FadeIn": "0", "FadeOut": "0", "Duration": "0"})
    by_fixture: dict[int, dict[int, int]] = {}
    for (fid, ch), val in values.items():
        by_fixture.setdefault(fid, {})[ch] = max(0, min(255, int(val)))
    for fid in sorted(by_fixture):
        chans = by_fixture[fid]
        _sub(func, "FixtureVal", {"ID": str(fid)}, ",".join(f"{ch},{chans[ch]}" for ch in sorted(chans)))
    ws.insert_function(func)
    return int(func.get("ID"))


def add_audio(ws: Workspace, name: str, path: str, audio_file: Path) -> int:
    audio_file = Path(audio_file).resolve()
    func = _new_function(ws, "Audio", name, path)
    info = sf.info(str(audio_file))  # may raise: nothing inserted yet
    duration = round(info.frames / info.samplerate * 1000)
    _sub(func, "Speed", {"FadeIn": "0", "FadeOut": "0", "Duration": str(duration)})
    _sub(func, "RunOrder", text="SingleShot")
    _sub(func, "Source", text=str(audio_file))
    ws.insert_function(func)
    ws.audio_sources[func] = audio_file
    return int(func.get("ID"))


_COLORS = ["#608053", "#646464", "#5b7ea8", "#a8785b", "#8a5ba8", "#a85b6e"]


def add_show(ws: Workspace, name: str, path: str, bpm: float, tracks: list[ShowTrack]) -> int:
    func = _new_function(ws, "Show", name, path)
    for track in tracks:
        if "|" in track.name:
            raise ValueError(f"'|' interdit dans le nom : {track.name!r}")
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


def add_vc_page(ws: Workspace, title: str, buttons: list[VcButton]) -> None:
    for b in buttons:
        if "|" in b.label:
            raise ValueError(f"'|' interdit dans le nom : {b.label!r}")
    if "|" in title:
        raise ValueError(f"'|' interdit dans le nom : {title!r}")
    root = ws.root
    vc = root.find(q("VirtualConsole"))
    if vc is None:
        vc = ET.SubElement(root, q("VirtualConsole"))
    template = vc.find(q("Frame"))
    page = ET.SubElement(vc, q("Frame"), {"Caption": title})
    if template is not None:
        for child in template:
            if child.tag != q("Button"):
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
