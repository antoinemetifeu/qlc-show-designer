"""Effect vocabulary of the lighting plan."""

from dataclasses import dataclass, field
from typing import Any

COLOR_CAPS = {"rgb", "cmy", "color_wheel"}
_LIGHT = {"dimmer", "rgb", "cmy", "color_wheel", "white"}


@dataclass(frozen=True)
class ParamSpec:
    kind: str  # "number", "choice", "colors", "position"
    default: Any
    description: str = ""
    choices: tuple[str, ...] = ()
    unit: str = ""


@dataclass(frozen=True)
class EffectSpec:
    name: str
    description: str
    requires: frozenset[str] = frozenset(_LIGHT)
    params: dict[str, ParamSpec] = field(default_factory=dict)
    fallback: str = ""
    """Effect to suggest when the group cannot do this one."""
    missing: str = ""
    """Why the group cannot do it (short English fragment)."""


def _num(default, desc="", unit=""):
    return ParamSpec("number", default, desc, unit=unit)


EFFECTS: dict[str, EffectSpec] = {
    e.name: e
    for e in [
        EffectSpec("static", "hold the colour and intensity"),
        EffectSpec("fade", "ramp from dark to the level", params={"beats": _num(4, unit="beats")}),
        EffectSpec(
            "pulse",
            "hit on each sync point then decay to a low level",
            params={"low": _num(20, unit="%"), "decay": _num(0.5, unit="beats")},
        ),
        EffectSpec(
            "chase",
            "light the fixtures of the group one after the other",
            params={
                "order": ParamSpec(
                    "choice", "left_right", choices=("left_right", "right_left", "center_out", "out_center", "random")
                ),
                "division": _num(1),
                "background": _num(0, unit="%"),
            },
        ),
        EffectSpec(
            "color_cycle",
            "step through a list of colours",
            requires=frozenset(COLOR_CAPS),
            params={"colors": ParamSpec("colors", []), "beats_per_color": _num(4, unit="beats")},
            fallback="static",
            missing="has no colour mixing",
        ),
        EffectSpec("flash", "short bright hit on each sync point", params={"length": _num(0.25, unit="beats")}),
        EffectSpec(
            "strobe",
            "fast strobing at a fixed rate",
            requires=frozenset({"strobe", "strobe_hz"}),
            params={"hz": _num(6, unit="Hz")},
            fallback="flash",
            missing="has no strobe channel",
        ),
        EffectSpec(
            "sweep",
            "move the beams along a shape",
            requires=frozenset({"pan_tilt"}),
            params={
                "shape": ParamSpec("choice", "circle", choices=("circle", "eight", "line")),
                "amplitude": _num(30, unit="degrees"),
                "bars": _num(2, unit="bars"),
                "center": ParamSpec("position", None, "named position to sweep around"),
            },
            fallback="chase",
            missing="cannot move",
        ),
        EffectSpec("blackout", "everything off"),
    ]
}


def describe_effects() -> str:
    lines = []
    for e in EFFECTS.values():
        params = []
        for n, p in e.params.items():
            if p.kind == "choice":
                params.append(f"{n}={'|'.join(p.choices)} (default {p.default})")
            elif p.kind == "colors":
                params.append(f"{n}=list of colours (required)")
            elif p.kind == "position":
                params.append(f"{n}=named position (default: none)")
            else:
                params.append(f"{n}={p.default}{p.unit and ' ' + p.unit}")
        suffix = f" Params: {'; '.join(params)}." if params else ""
        lines.append(f"- {e.name}: {e.description}.{suffix}")
    return "\n".join(lines)
