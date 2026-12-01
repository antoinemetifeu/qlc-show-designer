"""Reader for QLC+ fixture definitions (.qxf)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from qlc_show_designer._xml import child_text, local

_COLORS = {"red", "green", "blue", "white", "amber", "uv", "cyan", "magenta", "yellow"}

_PRESET_EXACT = {
    "IntensityMasterDimmer": "dimmer",
    "IntensityDimmer": "dimmer",
    "IntensityRed": "red",
    "IntensityGreen": "green",
    "IntensityBlue": "blue",
    "IntensityWhite": "white",
    "IntensityAmber": "amber",
    "IntensityUV": "uv",
    "IntensityCyan": "cyan",
    "IntensityMagenta": "magenta",
    "IntensityYellow": "yellow",
    "PositionPan": "pan",
    "PositionPanFine": "pan_fine",
    "PositionTilt": "tilt",
    "PositionTiltFine": "tilt_fine",
}
_PRESET_PREFIX = (
    ("ShutterStrobe", "strobe"),
    ("ColorWheel", "color_wheel"),
    ("ColorMacro", "color_wheel"),
    ("GoboWheel", "gobo"),
    ("BeamZoom", "zoom"),
    ("Speed", "speed"),
)


@dataclass(frozen=True)
class Capability:
    min: int
    max: int
    preset: str = ""
    res1: str = ""
    res2: str = ""
    label: str = ""


@dataclass(frozen=True)
class ChannelDef:
    name: str
    kind: str
    capabilities: list[Capability] = field(default_factory=list, compare=False)


@dataclass
class FixtureDef:
    manufacturer: str
    model: str
    type: str
    modes: dict[str, list[ChannelDef]] = field(default_factory=dict)
    pan_max: float = 0.0
    tilt_max: float = 0.0


__all__ = ["Capability", "ChannelDef", "FixtureDef", "child_text", "local", "parse_fixture_def"]


def _num(text: str | None, default: float = 0.0) -> float:
    try:
        return float(text) if text is not None else default
    except ValueError:
        return default


def _capabilities(channel: ET.Element) -> list[Capability]:
    out = []
    for c in channel:
        if local(c.tag) != "Capability":
            continue
        res1 = c.get("Res1") or c.get("Color") or c.get("Res") or ""
        out.append(
            Capability(
                min=int(_num(c.get("Min"))),
                max=int(_num(c.get("Max"))),
                preset=c.get("Preset", ""),
                res1=res1,
                res2=c.get("Res2", ""),
                label=(c.text or "").strip(),
            )
        )
    return out


def _channel_kind(channel: ET.Element) -> str:
    preset = channel.get("Preset")
    if preset:
        if preset in _PRESET_EXACT:
            return _PRESET_EXACT[preset]
        for prefix, kind in _PRESET_PREFIX:
            if preset.startswith(prefix):
                return kind
    group = next((c for c in channel if local(c.tag) == "Group"), None)
    if group is None:
        return "other"
    gname = (group.text or "").strip()
    fine = group.get("Byte") == "1"
    if gname == "Intensity":
        colour = child_text(channel, "Colour").lower()
        if not colour:
            return "dimmer"
        return colour if colour in _COLORS else "other"
    if gname in ("Pan", "Tilt"):
        return gname.lower() + ("_fine" if fine else "")
    if gname == "Shutter":
        return "strobe"
    if gname == "Colour":
        return "color_wheel"
    if gname == "Gobo":
        return "gobo"
    if gname == "Beam" and "zoom" in (channel.get("Name") or "").lower():
        return "zoom"
    if gname == "Speed":
        return "speed"
    return "other"


def parse_fixture_def(path: Path) -> FixtureDef:
    root = ET.parse(path).getroot()
    kinds: dict[str, ChannelDef] = {}
    for el in root:
        if local(el.tag) == "Channel":
            name = el.get("Name", "")
            kinds[name] = ChannelDef(name, _channel_kind(el), _capabilities(el))
    modes: dict[str, list[ChannelDef]] = {}
    for el in root:
        if local(el.tag) != "Mode":
            continue
        numbered = []
        for ch in el:
            if local(ch.tag) == "Channel":
                name = (ch.text or "").strip()
                numbered.append((int(ch.get("Number", "0")), kinds.get(name, ChannelDef(name, "other"))))
        modes[el.get("Name", "")] = [c for _, c in sorted(numbered, key=lambda t: t[0])]
    pan_max = tilt_max = 0.0
    for el in root:
        if local(el.tag) == "Physical":
            for f in el:
                if local(f.tag) == "Focus":
                    pan_max = _num(f.get("PanMax"))
                    tilt_max = _num(f.get("TiltMax"))
    return FixtureDef(
        pan_max=pan_max,
        tilt_max=tilt_max,
        manufacturer=child_text(root, "Manufacturer"),
        model=child_text(root, "Model"),
        type=child_text(root, "Type"),
        modes=modes,
    )
