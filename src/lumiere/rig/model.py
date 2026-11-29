"""Modèle du kit : projecteurs, capacités et groupes d'un projet QLC+ (.qxw)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from lumiere.rig.fixture_def import ChannelDef, child_text, local
from lumiere.rig.library import FixtureLibrary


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


def _capabilities(kinds: set[str]) -> set[str]:
    caps: set[str] = set()
    if {"red", "green", "blue"} <= kinds:
        caps.add("rgb")
    if "white" in kinds:
        caps.add("white")
    if "dimmer" in kinds:
        caps.add("dimmer")
    if "pan" in kinds and "tilt" in kinds:
        caps.add("pan_tilt")
    for k in ("strobe", "color_wheel", "gobo", "zoom"):
        if k in kinds:
            caps.add(k)
    return caps


def _int(text: str, default: int = 0) -> int:
    try:
        return int(text)
    except ValueError:
        return default


def build_rig(project: Path, library: FixtureLibrary) -> RigModel:
    root = ET.parse(project).getroot()
    engine = next((e for e in root if local(e.tag) == "Engine"), None)
    rig = RigModel()
    if engine is None:
        rig.warnings.append("projet sans section Engine")
        return rig
    for el in engine:
        tag = local(el.tag)
        if tag == "Fixture":
            _add_fixture(rig, el, library)
        elif tag == "FixtureGroup":
            ids: list[int] = []
            for head in el:
                if local(head.tag) == "Head":
                    fid = _int(head.get("Fixture", ""), -1)
                    if fid >= 0 and fid not in ids:
                        ids.append(fid)
            rig.groups.append(Group(_int(el.get("ID", "0")), child_text(el, "Name"), ids))
    return rig


def _add_fixture(rig: RigModel, el: ET.Element, library: FixtureLibrary) -> None:
    manufacturer = child_text(el, "Manufacturer")
    model = child_text(el, "Model")
    mode = child_text(el, "Mode")
    fid = _int(child_text(el, "ID"))
    name = child_text(el, "Name") or f"{manufacturer} {model}".strip()
    label = f"{manufacturer} {model}".strip()
    channels: list[ChannelDef] = []
    caps = {"inconnu"}
    fdef = library.find(manufacturer, model)
    if fdef is None:
        rig.warnings.append(
            f"définition introuvable pour {label} (projecteur {fid} « {name} ») : capacités inconnues"
        )
    elif mode not in fdef.modes:
        rig.warnings.append(
            f"mode « {mode} » introuvable pour {label} (projecteur {fid} « {name} ») : capacités inconnues"
        )
    else:
        channels = fdef.modes[mode]
        caps = _capabilities({c.kind for c in channels})
        declared = _int(child_text(el, "Channels"), len(channels))
        if declared != len(channels):
            rig.warnings.append(
                f"projecteur {fid} « {name} » : {declared} canaux dans le projet, "
                f"{len(channels)} dans la définition"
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
    )


def summarize_rig(rig: RigModel) -> str:
    lines = [f"Kit : {len(rig.fixtures)} projecteur(s), {len(rig.groups)} groupe(s)."]
    if rig.groups:
        lines.append("Groupes :")
        for g in rig.groups:
            ids = ", ".join(str(i) for i in g.fixture_ids)
            lines.append(f"- {g.name} (id {g.id}) : projecteurs {ids}")
    lines.append("Projecteurs :")
    for f in sorted(rig.fixtures.values(), key=lambda f: f.id):
        caps = ", ".join(sorted(f.capabilities))
        lines.append(
            f"- #{f.id} {f.name} — {f.manufacturer} {f.model} ({f.mode}), "
            f"univers {f.universe + 1} adresse {f.address + 1} : {caps}"
        )
    if rig.warnings:
        lines.append("Avertissements :")
        lines.extend(f"- {w}" for w in rig.warnings)
    return "\n".join(lines)
