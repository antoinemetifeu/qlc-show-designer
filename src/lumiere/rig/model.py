"""Rig model: fixtures, capabilities and groups of a QLC+ project (.qxw)."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from lumiere._xml import child_text, local, parse_workspace
from lumiere.rig.fixture_def import ChannelDef, FixtureDef
from lumiere.rig.library import FixtureLibrary

if TYPE_CHECKING:
    from lumiere.qlc.workspace import Workspace

_HEX = re.compile(r"#[0-9a-fA-F]{6}$")
_COLOR_SLOT_PRESETS = {"ColorMacro", "ColorWheel"}
_STROBE_HZ_PRESETS = {"StrobeFreqRange", "StrobeFrequency"}


@dataclass
class Fixture:
    id: int
    name: str
    manufacturer: str
    model: str
    mode: str
    universe: int
    address: int
    channels: list[ChannelDef]
    capabilities: set[str]
    position_mm: tuple[int, int, int] | None = None
    definition: FixtureDef | None = None


@dataclass
class Group:
    id: int
    name: str
    fixture_ids: list[int]


@dataclass
class RigModel:
    fixtures: dict[int, Fixture] = field(default_factory=dict)
    groups: list[Group] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _has_hz(c) -> bool:
    try:
        return c.preset in _STROBE_HZ_PRESETS and float(c.res1) >= 0 and float(c.res2 or c.res1) > 0
    except ValueError:
        return False


def _capabilities(channels: list[ChannelDef]) -> set[str]:
    kinds = {c.kind for c in channels}
    caps: set[str] = set()
    if {"red", "green", "blue"} <= kinds:
        caps.add("rgb")
    if {"cyan", "magenta", "yellow"} <= kinds:
        caps.add("cmy")
    if "white" in kinds:
        caps.add("white")
    if "dimmer" in kinds:
        caps.add("dimmer")
    if "pan" in kinds and "tilt" in kinds:
        caps.add("pan_tilt")
    for k in ("strobe", "gobo", "zoom"):
        if k in kinds:
            caps.add(k)
    for ch in channels:
        if ch.kind == "color_wheel" and any(
            c.preset in _COLOR_SLOT_PRESETS and _HEX.match(c.res1) for c in ch.capabilities
        ):
            caps.add("color_wheel")
        if ch.kind == "strobe" and any(_has_hz(c) for c in ch.capabilities):
            caps.add("strobe_hz")
    return caps


def _int(text: str, default: int = 0) -> int:
    try:
        return int(text)
    except ValueError:
        return default


def _positions(engine: ET.Element) -> dict[int, tuple[int, int, int]]:
    out: dict[int, tuple[int, int, int]] = {}
    for mon in engine:
        if local(mon.tag) != "Monitor":
            continue
        for item in mon:
            if local(item.tag) == "FxItem" and item.get("ID") is not None:
                out[_int(item.get("ID", ""), -1)] = (
                    _int(item.get("XPos", "0")),
                    _int(item.get("YPos", "0")),
                    _int(item.get("ZPos", "0")),
                )
    return out


def build_rig(source: Path | Workspace, library: FixtureLibrary) -> RigModel:
    root = parse_workspace(source) if isinstance(source, (str, Path)) else source.root
    engine = next((e for e in root if local(e.tag) == "Engine"), None)
    rig = RigModel()
    if engine is None:
        rig.warnings.append("project has no Engine section")
        return rig
    positions = _positions(engine)
    for el in engine:
        tag = local(el.tag)
        if tag == "Fixture":
            _add_fixture(rig, el, library, positions)
        elif tag == "FixtureGroup":
            ids: list[int] = []
            for head in el:
                if local(head.tag) == "Head":
                    fid = _int(head.get("Fixture", ""), -1)
                    if fid >= 0 and fid not in ids:
                        ids.append(fid)
            rig.groups.append(Group(_int(el.get("ID", "0")), child_text(el, "Name"), ids))
    return rig


def _add_fixture(
    rig: RigModel,
    el: ET.Element,
    library: FixtureLibrary,
    positions: dict[int, tuple[int, int, int]],
) -> None:
    manufacturer = child_text(el, "Manufacturer")
    model = child_text(el, "Model")
    mode = child_text(el, "Mode")
    fid = _int(child_text(el, "ID"))
    name = child_text(el, "Name") or f"{manufacturer} {model}".strip()
    label = f"{manufacturer} {model}".strip()
    channels: list[ChannelDef] = []
    caps = {"unknown"}
    fdef = library.find(manufacturer, model)
    if fdef is None:
        rig.warnings.append(
            f"definition not found for {label} (fixture {fid} \"{name}\"): capabilities unknown"
        )
    elif mode not in fdef.modes:
        rig.warnings.append(
            f"mode \"{mode}\" not found for {label} (fixture {fid} \"{name}\"): capabilities unknown"
        )
    else:
        channels = fdef.modes[mode]
        caps = _capabilities(channels)
        declared = _int(child_text(el, "Channels"), len(channels))
        if declared != len(channels):
            rig.warnings.append(
                f"fixture {fid} \"{name}\": {declared} channels in the project, "
                f"{len(channels)} in the definition"
            )
    rig.fixtures[fid] = Fixture(
        id=fid,
        name=name,
        manufacturer=manufacturer,
        model=model,
        mode=mode,
        universe=_int(child_text(el, "Universe")),
        address=_int(child_text(el, "Address")),
        channels=channels,
        capabilities=caps,
        position_mm=positions.get(fid),
        definition=fdef,
    )


def summarize_rig(rig: RigModel) -> str:
    lines = [f"Rig: {len(rig.fixtures)} fixture(s), {len(rig.groups)} group(s)."]
    if rig.groups:
        lines.append("Groups:")
        for g in rig.groups:
            ids = ", ".join(str(i) for i in g.fixture_ids)
            lines.append(f"- {g.name} (id {g.id}): fixtures {ids}")
    lines.append("Fixtures:")
    for f in sorted(rig.fixtures.values(), key=lambda f: f.id):
        caps = ", ".join(sorted(f.capabilities))
        lines.append(
            f"- #{f.id} {f.name} — {f.manufacturer} {f.model} ({f.mode}), "
            f"universe {f.universe + 1} address {f.address + 1}: {caps}"
        )
    if rig.warnings:
        lines.append("Warnings:")
        lines.extend(f"- {w}" for w in rig.warnings)
    return "\n".join(lines)
