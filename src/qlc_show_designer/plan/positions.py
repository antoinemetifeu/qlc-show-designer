"""Named pan/tilt positions of the moving heads (`positions.yaml` in the companion folder)."""

from __future__ import annotations

from pathlib import Path

import yaml

from qlc_show_designer.plan.schema import Position
from qlc_show_designer.rig.model import RigModel

Positions = dict[str, dict[str, Position]]

APPROXIMATE = "approximate — check in QLC+'s 3D view"

# Calibrated in QLC+ 5.3.1's 3D view for hung moving heads without rotation:
# tilt 0 is straight down; pan 0 with tilt +45 aims at stage left; pan +90 with tilt +45 at the audience.
DEFAULTS: dict[str, tuple[float, float]] = {
    "center": (0, 0),
    "audience": (90, 45),
    "floor_front": (90, 20),
    "sky": (90, 80),
    "stage_left": (0, 35),
    "stage_right": (180, 35),
}


def moving_groups(rig: RigModel) -> list[str]:
    return [
        g.name for g in rig.groups
        if g.name and any("pan_tilt" in rig.fixtures[i].capabilities for i in g.fixture_ids if i in rig.fixtures)
    ]


def default_positions(rig: RigModel) -> Positions:
    groups = moving_groups(rig)
    if not groups:
        return {}
    return {
        name: {g: Position(pan=pan, tilt=tilt) for g in groups} for name, (pan, tilt) in DEFAULTS.items()
    }


def load_positions(path: Path) -> Positions | None:
    """Positions of the file, or None when it does not exist."""
    path = Path(path)
    if not path.is_file():
        return None
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"{path.name} must map position names to groups")
    return {
        str(name): {str(g): Position.model_validate(v) for g, v in (table or {}).items()}
        for name, table in raw.items()
    }


def dump_positions(positions: Positions) -> str:
    data = {
        name: {g: {"pan": p.pan, "tilt": p.tilt} for g, p in table.items()}
        for name, table in positions.items()
    }
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def describe_positions(positions: Positions) -> str:
    return "\n".join(
        f"- {name}: " + ", ".join(f"{g} pan {p.pan:g} / tilt {p.tilt:g}" for g, p in table.items())
        for name, table in positions.items()
    )
