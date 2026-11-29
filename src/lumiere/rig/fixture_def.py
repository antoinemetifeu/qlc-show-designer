"""Lecture des définitions de projecteurs QLC+ (.qxf)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

_COLORS = {"red", "green", "blue", "white", "amber", "uv"}

_PRESET_EXACT = {
    "IntensityMasterDimmer": "dimmer",
    "IntensityDimmer": "dimmer",
    "IntensityRed": "red",
    "IntensityGreen": "green",
    "IntensityBlue": "blue",
    "IntensityWhite": "white",
    "IntensityAmber": "amber",
    "IntensityUV": "uv",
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
class ChannelDef:
    name: str
    kind: str


@dataclass
class FixtureDef:
    manufacturer: str
    model: str
    type: str
    modes: dict[str, list[ChannelDef]] = field(default_factory=dict)


def local(tag: str) -> str:
    """Nom de balise sans espace de noms XML."""
    return tag.rpartition("}")[2]


def child_text(elem: ET.Element, name: str, default: str = "") -> str:
    for c in elem:
        if local(c.tag) == name:
            return (c.text or "").strip()
    return default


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
        return colour if colour in _COLORS else "dimmer"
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
            kinds[name] = ChannelDef(name, _channel_kind(el))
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
    return FixtureDef(
        manufacturer=child_text(root, "Manufacturer"),
        model=child_text(root, "Model"),
        type=child_text(root, "Type"),
        modes=modes,
    )
