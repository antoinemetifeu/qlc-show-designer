"""Render a "look" (colour, intensity, position, strobe) to DMX values for one fixture."""

from __future__ import annotations

import re

from lumiere.plan.colors import BASE_COLORS, parse_color
from lumiere.plan.schema import Position
from lumiere.rig.fixture_def import Capability
from lumiere.rig.model import Fixture

__all__ = ["BASE_COLORS", "look_values", "parse_color", "scale_intensity", "shutter_open"]

_STROBE_HZ_PRESETS = ("StrobeFreqRange", "StrobeFrequency")
_MAX_STROBE_HZ = 20.0
_COLOR_KINDS = {"red", "green", "blue", "white", "amber", "uv"}
_DEFAULT_PAN_MAX = 540.0
_DEFAULT_TILT_MAX = 270.0


def _dmx(value: float) -> int:
    return max(0, min(255, round(value)))


def _indices(fx: Fixture, kind: str) -> list[int]:
    return [i for i, ch in enumerate(fx.channels) if ch.kind == kind]


def _first(fx: Fixture, kind: str) -> int | None:
    found = _indices(fx, kind)
    return found[0] if found else None


def _hex_rgb(text: str) -> tuple[int, int, int] | None:
    t = text.strip()
    if len(t) == 7 and t[0] == "#":
        try:
            return int(t[1:3], 16), int(t[3:5], 16), int(t[5:7], 16)
        except ValueError:
            return None
    return None


def _mix(rgb: tuple[int, int, int], kinds: set[str]) -> dict[str, int]:
    """Split an RGB colour over the emitters the fixture has (full-intensity values)."""
    r, g, b = rgb
    out: dict[str, int] = {}
    if "white" in kinds:
        w = min(r, g, b)
        out["white"] = w
        r, g, b = r - w, g - w, b - w
    if "amber" in kinds:
        # Only warm colours (r >= g >= b and r > b) use the amber emitter.
        a = min(r, g) if (r >= g >= b and r > b) else 0
        out["amber"] = a
        r, g = r - a, g - a
    if "uv" in kinds:
        # Heuristic: violet-ish colours (b > r > g) drive the UV emitter with their blue level.
        out["uv"] = rgb[2] if rgb[2] > rgb[0] > rgb[1] else 0
    out["red"], out["green"], out["blue"] = r, g, b
    return out


def _wheel_value(fx: Fixture, idx: int, color: tuple[int, int, int] | None) -> int | None:
    caps = fx.channels[idx].capabilities
    if not caps:
        return None
    if color is None or color == (255, 255, 255):
        for c in caps:
            if any(w in c.label.lower() for w in ("open", "white")):
                return (c.min + c.max) // 2
        color = (255, 255, 255)
    best: Capability | None = None
    best_d = None
    for c in caps:
        rgb = _hex_rgb(c.res1)
        if rgb is None:
            continue
        d = sum((a - b) ** 2 for a, b in zip(rgb, color))
        if best_d is None or d < best_d:
            best, best_d = c, d
    if best is None:
        return None
    return (best.min + best.max) // 2


_STROBING_PRESET_PREFIXES = ("Strobe", "ShutterStrobe", "Pulse", "Ramp", "Random")
_BAD_OPEN_WORDS = ("strobe", "pulse", "random")


def _is_open_label(label: str) -> bool:
    """A label that clearly says "no strobing": open / no function / off / no strobe."""
    text = label.lower().replace("no strobe", "no_effect")
    if any(w in text for w in _BAD_OPEN_WORDS):
        return False
    return "open" in text or "no function" in text or "no_effect" in text or re.search(r"\boff\b", text) is not None


def shutter_open(fx: Fixture, idx: int) -> int | None:
    """DMX value that leaves the shutter open without strobing, or None when none is recognisable.

    Only a ShutterOpen preset or a label that says open / no function / off / no strobe
    (and does not mention strobe, pulse or random) counts. A channel without capabilities
    has no recognisable value either: callers use 0.
    """
    caps = fx.channels[idx].capabilities
    for c in caps:
        if c.preset == "ShutterOpen":
            return c.min
    for c in caps:
        if not c.preset.startswith(_STROBING_PRESET_PREFIXES) and _is_open_label(c.label):
            return c.min
    return None


def _to_float(text: str, default: float) -> float:
    try:
        return float(text)
    except ValueError:
        return default


def _strobe_value(fx: Fixture, idx: int, hz: float, max_hz: float) -> int:
    """Value for a strobe at `hz`: from the channel's ranges, or 0..20 Hz over 0..255 without ranges.

    0 (not strobing) when the channel has ranges but none of them is a recognised strobe preset.
    """
    caps = fx.channels[idx].capabilities
    hz = max(0.0, min(hz, max_hz, _MAX_STROBE_HZ))
    if not caps:
        return _dmx(hz / _MAX_STROBE_HZ * 255)
    for c in caps:
        if c.preset in _STROBE_HZ_PRESETS:
            lo = _to_float(c.res1, 0.0)
            hi = _to_float(c.res2, lo) if c.res2 else lo
            hz = max(lo, min(hz, hi))
            frac = (hz - lo) / (hi - lo) if hi > lo else 0.0
            return _dmx(c.min + frac * (c.max - c.min))
    for c in caps:
        if c.preset.startswith(("StrobeSlowToFast", "ShutterStrobe")):
            return _dmx(c.min + hz / _MAX_STROBE_HZ * (c.max - c.min))
    return 0


def _position(fx: Fixture, pos: Position) -> dict[int, int]:
    out: dict[int, int] = {}
    fdef = fx.definition
    pan_max = (fdef.pan_max if fdef else 0.0) or _DEFAULT_PAN_MAX
    tilt_max = (fdef.tilt_max if fdef else 0.0) or _DEFAULT_TILT_MAX
    for deg, span, coarse, fine in (
        (pos.pan, pan_max, "pan", "pan_fine"),
        (pos.tilt, tilt_max, "tilt", "tilt_fine"),
    ):
        ci = _first(fx, coarse)
        if ci is None:
            continue
        v16 = max(0, min(65535, round((deg / span + 0.5) * 65535)))
        out[ci] = v16 >> 8
        fi = _first(fx, fine)
        if fi is not None:
            out[fi] = v16 & 0xFF
    return out


def look_values(
    fx: Fixture,
    color: tuple[int, int, int] | None,
    intensity: float,
    position: Position | None = None,
    strobe_hz: float | None = None,
    max_hz: float = 8,
) -> dict[int, int]:
    """DMX values (channel index -> 0..255) for one fixture showing the given look.

    Only channels the look addresses are returned (callers merge); everything else stays 0.
    The shutter/strobe channel is always set: a recognised "open" value, else 0, unless `strobe_hz` is given.

    Colour mixing: RGB(+W/A/UV) emitters get the colour, with white = min(r, g, b)
    extracted, amber = min(r, g) for warm colours, and UV = blue for violet-ish colours.
    CMY fixtures get 255 - rgb; without a dimmer CMY cannot be dimmed, so intensity is
    ignored there. Colour wheels pick the slot nearest in RGB distance. Intensity goes to
    the dimmer when there is one, otherwise it scales the colour emitters. With no colour
    the look is white at the given intensity.
    """
    intensity = max(0.0, min(1.0, intensity))
    out: dict[int, int] = {}
    kinds = {ch.kind for ch in fx.channels}
    dimmers = _indices(fx, "dimmer")
    rgb = color if color is not None else (255, 255, 255)
    scale = 1.0 if dimmers else intensity

    for i in dimmers:
        out[i] = _dmx(intensity * 255)

    if {"red", "green", "blue"} <= kinds:
        mix = _mix(rgb, kinds & _COLOR_KINDS)
        for kind, value in mix.items():
            for i in _indices(fx, kind):
                out[i] = _dmx(value * scale)
    elif {"cyan", "magenta", "yellow"} <= kinds:
        for kind, value in zip(("cyan", "magenta", "yellow"), (255 - rgb[0], 255 - rgb[1], 255 - rgb[2])):
            for i in _indices(fx, kind):
                out[i] = _dmx(value)
    else:
        for i in _indices(fx, "white"):
            out[i] = _dmx(255 * scale)
    if "color_wheel" in kinds and not ({"red", "green", "blue"} <= kinds):
        for i in _indices(fx, "color_wheel"):
            value = _wheel_value(fx, i, color)
            if value is not None:
                out[i] = value

    for i in _indices(fx, "strobe"):
        if strobe_hz is not None and strobe_hz > 0:
            out[i] = _strobe_value(fx, i, strobe_hz, max_hz)
        else:
            out[i] = shutter_open(fx, i) or 0

    if position is not None:
        out.update(_position(fx, position))
    return out


def scale_intensity(values: dict[int, int], fx: Fixture, factor: float) -> dict[int, int]:
    """Scale the intensity channels (dimmer, or colour emitters without a dimmer) by `factor`.

    Pan/tilt, shutter, colour wheel and CMY channels are left untouched.
    """
    has_dimmer = any(ch.kind == "dimmer" for ch in fx.channels)
    targets = {"dimmer"} if has_dimmer else _COLOR_KINDS
    out = dict(values)
    for i, v in values.items():
        if 0 <= i < len(fx.channels) and fx.channels[i].kind in targets:
            out[i] = _dmx(v * factor)
    return out
