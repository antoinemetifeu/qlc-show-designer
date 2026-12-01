"""Translate one part of a song (layers, look, accents) into function specs and show placements.

Pure: nothing here touches the workspace. `qlc_show_designer.compile` allocates the IDs and writes the specs.
"""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from qlc_show_designer.audio.analysis import SongAnalysis
from qlc_show_designer.plan.colors import parse_color
from qlc_show_designer.plan.effects import EFFECTS, EffectSpec
from qlc_show_designer.plan.schema import Accent, Layer, Part, Plan, Position
from qlc_show_designer.plan.validate import ABSOLUTE_STROBE_MAX_HZ
from qlc_show_designer.render import look_values, scale_intensity, shutter_open
from qlc_show_designer.rig.model import Fixture, RigModel

RGB = tuple[int, int, int]
PULSE_HIT_BEATS = 0.125
"""How long a pulse holds its full level before decaying, in beats."""
EFX_MAX_SIZE = 127
"""EFX width/height are radii around the offset (DMX units)."""
_DEFAULT_PAN_MAX = 540.0
_DEFAULT_TILT_MAX = 270.0
_EFX_SHAPES = {"circle": "Circle", "eight": "Eight", "line": "Line"}
_REGULAR_SYNCS = {"beat", "half_beat", "free"}
_NEEDS_CAPABILITY = {"color_cycle", "strobe", "sweep"}


# --- specs ----------------------------------------------------------------------------------


@dataclass
class SceneSpec:
    key: str
    name: str
    path: str
    values: dict[tuple[int, int], int]
    fade_in_ms: int = 0
    fade_out_ms: int = 0


@dataclass
class StepSpec:
    key: str
    fade_in_ms: int
    hold_ms: int
    fade_out_ms: int


@dataclass
class ChaserSpec:
    key: str
    name: str
    path: str
    steps: list[StepSpec]


@dataclass
class EfxSpec:
    key: str
    name: str
    path: str
    fixtures: list[int]
    algorithm: str
    width: int
    height: int
    x_offset: int
    y_offset: int
    duration_ms: int


@dataclass
class Placement:
    track: str
    key: str
    start: float
    end: float
    owner: str | None = None
    """Group the item belongs to (its tracks are ordered under it); None for accents."""
    cuttable: bool = True
    """A blackout accent on `owner` cuts a hole in this item."""


@dataclass
class PartResult:
    specs: list[SceneSpec | ChaserSpec | EfxSpec] = field(default_factory=list)
    placements: list[Placement] = field(default_factory=list)
    blackouts: list[tuple[str, float, float]] = field(default_factory=list)


def ms(seconds: float) -> int:
    return max(0, round(seconds * 1000))


# --- timing ---------------------------------------------------------------------------------


def _within(times: list[float], t0: float, t1: float) -> list[float]:
    return [t for t in times if t0 <= t < t1]


def _grid(t0: float, t1: float, step: float) -> list[float]:
    out: list[float] = []
    k = 0
    while (t := t0 + k * step) < t1 - 1e-9:
        out.append(t)
        k += 1
    return out


@dataclass
class Timing:
    """Time span `[t0, t1[` of a part and its local beat period (seconds)."""

    an: SongAnalysis
    t0: float
    t1: float
    period: float

    @classmethod
    def of(cls, an: SongAnalysis, t0: float, t1: float, fallback_bpm: float) -> Timing:
        beats = _within(an.beats, t0, t1)
        period = 0.0
        if len(beats) >= 2:
            period = statistics.median(b - a for a, b in zip(beats, beats[1:]))
        if period <= 0 and an.tempo > 0:
            period = 60.0 / an.tempo
        if period <= 0:
            period = 60.0 / (fallback_bpm if fallback_bpm > 0 else 100.0)
        return cls(an, t0, t1, period)

    def beats(self) -> list[float]:
        return _within(self.an.beats, self.t0, self.t1) or _grid(self.t0, self.t1, self.period)

    def events(self, sync: str) -> list[float]:
        if sync == "half_beat":
            beats = self.beats()
            mids = [(a + b) / 2 for a, b in zip(beats, beats[1:])]
            if beats and beats[-1] + self.period / 2 < self.t1:
                mids.append(beats[-1] + self.period / 2)
            return sorted(beats + mids)
        if sync in ("bar", "downbeat"):
            return _within(self.an.downbeats, self.t0, self.t1) or _grid(self.t0, self.t1, 4 * self.period)
        if sync == "kick":
            return _within(self.an.kicks, self.t0, self.t1) or self.events("downbeat")
        if sync == "onset":
            return _within(self.an.onsets, self.t0, self.t1) or self.beats()
        return self.beats()

    def step(self, sync: str) -> float:
        """Duration of one step of a regular effect for this sync."""
        return {"half_beat": self.period / 2, "bar": 4 * self.period, "downbeat": 4 * self.period}.get(
            sync, self.period
        )

    def anchor(self) -> float:
        """Start of looping effects: the first beat of the part when it is close to its start."""
        beats = _within(self.an.beats, self.t0, self.t1)
        return beats[0] if beats and beats[0] - self.t0 < self.period else self.t0


# --- translation ----------------------------------------------------------------------------


@dataclass
class _Part:
    sid: str
    pkey: str
    part: Part
    timing: Timing
    path: str
    out: PartResult
    level: float = 1.0
    entry_fade: int = 0

    @property
    def where(self) -> str:
        return f"songs.{self.sid}.parts.{self.pkey}"

    def add(self, spec: SceneSpec | ChaserSpec | EfxSpec) -> None:
        self.out.specs.append(spec)

    def place(self, track: str, key: str, start: float, end: float, owner: str | None, cuttable=True) -> None:
        self.out.placements.append(Placement(track, key, start, end, owner, cuttable))


@dataclass
class _Layer:
    group: str
    base: str
    where: str
    fixtures: list[Fixture]
    layer: Layer
    params: dict[str, Any]
    color: RGB | None
    intensity: float
    position: Position | None


def _strobe_only(fx: Fixture) -> bool:
    return fx.definition is not None and fx.definition.type.lower() == "strobe"


def _x(f: Fixture) -> float | None:
    return float(f.position_mm[0]) if f.position_mm else None


def chase_order(fixtures: list[Fixture], order: str, seed: str) -> list[set[int]]:
    """Steps of a chase: the fixtures lit at each step."""
    ranked = sorted(fixtures, key=lambda f: (_x(f) is None, _x(f) or 0.0, f.id))
    if order == "right_left":
        return [{f.id} for f in reversed(ranked)]
    if order == "random":
        ids = [f.id for f in ranked]
        random.Random(seed).shuffle(ids)
        return [{i} for i in ids]
    if order in ("center_out", "out_center"):
        xs = [_x(f) for f in ranked]
        if any(x is None for x in xs):
            xs = [float(i) for i in range(len(ranked))]
        centre = (min(xs) + max(xs)) / 2
        rings: dict[int, set[int]] = {}
        for f, x in zip(ranked, xs):
            rings.setdefault(round(abs(x - centre)), set()).add(f.id)
        steps = [rings[d] for d in sorted(rings)]
        return steps if order == "center_out" else steps[::-1]
    return [{f.id} for f in ranked]


class Translator:
    def __init__(self, plan: Plan, rig: RigModel, positions: dict, warn: Callable[[str], None]):
        self.plan = plan
        self.rig = rig
        self.positions = positions
        self.warn = warn
        self.groups = {g.name: g for g in rig.groups}
        self.max_hz = min(plan.rules.strobe_max_hz, ABSOLUTE_STROBE_MAX_HZ)
        self._shutter_checked: set[int] = set()

    # -- lookups --

    def fixtures(self, group: str) -> list[Fixture]:
        out = []
        for fid in self.groups[group].fixture_ids:
            fx = self.rig.fixtures.get(fid)
            if fx is None:
                continue
            if not fx.channels:
                self.warn(f'group `{group}`: fixture {fid} "{fx.name}" has no known definition; it is left out')
                continue
            out.append(fx)
        if not out:
            self.warn(f"group `{group}` has no fixture with a known definition; nothing is generated for it")
        return out

    def color(self, name: str | None, where: str) -> RGB | None:
        if name is None:
            return None
        try:
            return parse_color(name, self.plan.palette)
        except ValueError as e:
            self.warn(f"{where}: {e}; white is used instead")
            return None

    def position(self, name: str | None, group: str, where: str) -> Position | None:
        if not name:
            return None
        table = self.positions.get(name)
        if table is None:
            self.warn(f"{where}: unknown position `{name}`; it is ignored")
            return None
        pos = table.get(group) if isinstance(table, dict) else None
        if pos is None:
            self.warn(f"{where}: position `{name}` has no angle for group `{group}`; it is ignored")
            return None
        return pos if isinstance(pos, Position) else Position.model_validate(pos)

    def values(
        self, fixtures: list[Fixture], color: RGB | None, intensity: float, level: float,
        position: Position | None = None, strobe_hz: float | None = None, allow_strobe_only: bool = False,
    ) -> dict[tuple[int, int], int]:
        out: dict[tuple[int, int], int] = {}
        for fx in fixtures:
            vals = look_values(fx, color, intensity, position, strobe_hz, max(self.max_hz, 0.0))
            if not allow_strobe_only and _strobe_only(fx):
                vals = {i: 0 for i in vals}  # a xenon strobe must not light up as a wash
            self._check_shutter(fx)
            vals = scale_intensity(vals, fx, level)
            out.update({(fx.id, ch): v for ch, v in vals.items()})
        return out

    def _check_shutter(self, fx: Fixture) -> None:
        if fx.id in self._shutter_checked:
            return
        self._shutter_checked.add(fx.id)
        for i, ch in enumerate(fx.channels):
            if ch.kind == "strobe" and ch.capabilities and shutter_open(fx, i) is None and not _strobe_only(fx):
                self.warn(
                    f'fixture {fx.id} "{fx.name}": channel "{ch.name}" has no recognisable open shutter value; '
                    "it is left at 0 and the fixture may stay dark"
                )

    # -- parts --

    def part(self, sid: str, pkey: str, part: Part, timing: Timing, path: str) -> PartResult:
        c = _Part(sid, pkey, part, timing, path, PartResult(), part.level / 100)
        if part.transition.type == "fade":
            c.entry_fade = ms(part.transition.beats * timing.period)
        layered: dict[str, Layer] = {}
        for g, layer in part.groups.items():
            if g in self.groups:
                layered[g] = layer
            else:
                self.warn(f"{c.where}.groups.{g}: unknown group `{g}`; it is skipped")
        for g in sorted(self.groups) if part.look else sorted(layered):
            if g in layered:
                self._layer(c, g, layered[g])
            else:
                self._look(c, g)
        for i, acc in enumerate(part.accents, 1):
            self._accent(c, i, acc)
        return c.out

    def _look(self, c: _Part, g: str) -> None:
        fixtures = self.fixtures(g)
        if not fixtures or c.part.look is None:
            return
        look = c.part.look
        key = f"{c.sid}/{c.pkey}/look/{g}"
        color = self.color(look.color, f"{c.where}.look.color")
        vals = self.values(fixtures, color, look.intensity / 100, c.level)
        c.add(SceneSpec(key, f"{g} – look", c.path, vals, fade_in_ms=c.entry_fade))
        c.place(g, key, c.timing.t0, c.timing.t1, g)

    def _effect(self, where: str, g: str, layer: Layer, fixtures: list[Fixture]) -> str:
        name = layer.effect
        spec = EFFECTS.get(name)
        reason = ""
        if spec is None:
            reason = f"unknown effect `{name}`"
        elif name in self.plan.rules.avoid:
            reason = f"`{name}` is listed in rules.avoid"
        elif name in _NEEDS_CAPABILITY and not any(f.capabilities & spec.requires for f in fixtures):
            reason = f"group `{g}` {spec.missing}"
        elif name == "strobe" and self.max_hz <= 0:
            reason = "rules.strobe_max_hz is not above 0"
        elif name == "color_cycle" and not layer.params.get("colors"):
            reason = "`color_cycle` has no `colors`"
        if reason:
            self.warn(f"{where}: {reason}; `{name}` is replaced by `static`")
            return "static"
        return name

    @staticmethod
    def _params(spec: EffectSpec, given: dict) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for n, p in spec.params.items():
            v = given.get(n, p.default)
            if p.kind == "number" and (isinstance(v, bool) or not isinstance(v, (int, float)) or not p.in_bounds(v)):
                v = p.default
            elif p.kind == "choice" and v not in p.choices:
                v = p.default
            elif p.kind == "colors" and not isinstance(v, list):
                v = []
            out[n] = v
        return out

    def _layer(self, c: _Part, g: str, layer: Layer) -> None:
        where = f"{c.where}.groups.{g}"
        fixtures = self.fixtures(g)
        if not fixtures:
            return
        effect = self._effect(where, g, layer, fixtures)
        look_color = c.part.look.color if c.part.look else None
        L = _Layer(
            group=g,
            base=f"{c.sid}/{c.pkey}/{g}/{effect}",
            where=where,
            fixtures=fixtures,
            layer=layer,
            params=self._params(EFFECTS[effect], layer.params),
            color=self.color(layer.color or look_color, f"{where}.color"),
            intensity=(layer.intensity if layer.intensity is not None else 100) / 100,
            position=None if effect == "sweep" else self.position(layer.position, g, f"{where}.position"),
        )
        getattr(self, f"_fx_{effect}")(c, L)

    # -- rate cap (photosensitivity) --

    @property
    def min_interval(self) -> float:
        """Shortest time between two flashes/steps (seconds): 1 / min(rules.strobe_max_hz, 20)."""
        return 1.0 / (self.max_hz if self.max_hz > 0 else 4.0)

    def _thinned(self, L: _Layer, effect: str, before: float, after: float) -> None:
        self.warn(
            f"{L.where}: `{effect}` on `{L.group}` would run at {before:.1f} Hz; thinned to {after:.1f} Hz "
            f"(cap {1 / self.min_interval:g} Hz, rules.strobe_max_hz)"
        )

    def _hold_ms(self, L: _Layer, effect: str, step: float, hold: float) -> int:
        seconds = self._hold(L, effect, step, hold)
        return max(ms(seconds), math.ceil(self.min_interval * 1000 - 1e-6))

    def _hold(self, L: _Layer, effect: str, step: float, hold: float) -> float:
        """Seconds a chase/colour step is held: at least the minimum interval, in whole `step`s."""
        if hold >= self.min_interval - 1e-9:
            return hold
        hold_new = step * math.ceil(self.min_interval / step - 1e-9)
        self._thinned(L, effect, 1 / hold, 1 / hold_new)
        return hold_new

    # -- effects --

    def _single(self, c: _Part, L: _Layer, label: str, vals: dict, fade_in: int) -> None:
        c.add(SceneSpec(L.base, f"{L.group} – {label}", c.path, vals, fade_in_ms=fade_in))
        c.place(L.group, L.base, c.timing.t0, c.timing.t1, L.group)

    def _fx_static(self, c: _Part, L: _Layer) -> None:
        vals = self.values(L.fixtures, L.color, L.intensity, c.level, L.position)
        self._single(c, L, "static", vals, c.entry_fade)

    def _fx_fade(self, c: _Part, L: _Layer) -> None:
        vals = self.values(L.fixtures, L.color, L.intensity, c.level, L.position)
        self._single(c, L, "fade", vals, ms(float(L.params["beats"]) * c.timing.period))

    def _fx_blackout(self, c: _Part, L: _Layer) -> None:
        self._single(c, L, "blackout", self.values(L.fixtures, None, 0.0, c.level), 0)

    def _fx_strobe(self, c: _Part, L: _Layer) -> None:
        hz = float(L.params["hz"])
        if hz > self.max_hz:
            self.warn(f"{L.where}: strobe at {hz:g} Hz capped to {self.max_hz:g} Hz")
        vals = self.values(L.fixtures, L.color, L.intensity, c.level, L.position, strobe_hz=min(hz, self.max_hz),
                           allow_strobe_only=True)
        self._single(c, L, "strobe", vals, c.entry_fade)

    def _chaser(self, c: _Part, L: _Layer, label: str, steps: list[tuple[dict, int, int, int]], names: list[str]):
        step_specs = []
        for n, ((vals, fade_in, hold, fade_out), step_name) in enumerate(zip(steps, names), 1):
            key = f"{L.base}/step-{n}"
            c.add(SceneSpec(key, f"{L.group} – {step_name}", c.path, vals))
            step_specs.append(StepSpec(key, fade_in, hold, fade_out))
        c.add(ChaserSpec(L.base, f"{L.group} – {label}", c.path, step_specs))
        c.place(L.group, L.base, c.timing.anchor(), c.timing.t1, L.group)

    def _fx_chase(self, c: _Part, L: _Layer) -> None:
        lit_steps = chase_order(L.fixtures, L.params["order"], L.base)
        background = float(L.params["background"]) / 100
        step = c.timing.step(L.layer.sync)
        hold = max(1, self._hold_ms(L, "chase", step, step * float(L.params["division"])))
        steps = []
        for lit in lit_steps:
            vals: dict[tuple[int, int], int] = {}
            for fx in L.fixtures:
                inten = L.intensity if fx.id in lit else L.intensity * background
                vals.update(self.values([fx], L.color, inten, c.level, L.position))
            steps.append((vals, 0, hold, 0))
        self._chaser(c, L, "chase", steps, [f"chase step {n}" for n in range(1, len(steps) + 1)])

    def _fx_color_cycle(self, c: _Part, L: _Layer) -> None:
        hold = max(1, self._hold_ms(L, "color_cycle", c.timing.period, c.timing.period * float(L.params["beats_per_color"])))
        steps = []
        for i, name in enumerate(L.params["colors"]):
            color = self.color(name, f"{L.where}.params.colors[{i}]")
            steps.append((self.values(L.fixtures, color, L.intensity, c.level, L.position), 0, hold, 0))
        self._chaser(c, L, "color cycle", steps, [f"color step {n}" for n in range(1, len(steps) + 1)])

    def _fx_pulse(self, c: _Part, L: _Layer) -> None:
        p = c.timing.period
        self._hits(c, L, "pulse", PULSE_HIT_BEATS * p, float(L.params["decay"]) * p, float(L.params["low"]) / 100)

    def _fx_flash(self, c: _Part, L: _Layer) -> None:
        self._hits(c, L, "flash", float(L.params["length"]) * c.timing.period, 0.0, 0.0)

    def _hits(self, c: _Part, L: _Layer, effect: str, hit: float, fade: float, low: float) -> None:
        """Pulse/flash: a two-step chaser on regular syncs, short flash items on irregular ones."""
        allow = effect == "flash"
        high = self.values(L.fixtures, L.color, L.intensity, c.level, L.position, allow_strobe_only=allow)
        rest = self.values(L.fixtures, L.color, L.intensity * low, c.level, L.position, allow_strobe_only=allow)
        sync = L.layer.sync
        if sync in _REGULAR_SYNCS:
            step = c.timing.step(sync)
            k = 1
            while step * k < self.min_interval - 1e-9:
                k *= 2
            if k > 1:
                self._thinned(L, effect, 1 / step, 1 / (step * k))
            interval = max(2, ms(step * k))
            hit_ms = min(max(1, ms(hit)), interval - 1)
            fade_ms = min(ms(fade), interval - hit_ms)
            steps = [(high, 0, hit_ms, fade_ms), (rest, 0, interval - hit_ms, 0)]
            self._chaser(c, L, effect, steps, [f"{effect} hit", f"{effect} rest"])
            return
        events = self._thin_events(c, L, effect, c.timing.events(sync))
        if sync == "kick" and not _within(c.timing.an.kicks, c.timing.t0, c.timing.t1):
            self.warn(f"{L.where}: no kicks in this part; it follows the downbeats instead")
        if effect == "pulse":
            self._single(c, L, "pulse", rest, c.entry_fade)
        key = f"{L.base}/flash"
        c.add(SceneSpec(key, f"{L.group} – {effect} flash", c.path, high, fade_out_ms=ms(fade)))
        track = f"{L.group} – {effect}"
        for t, nxt in zip(events, [*events[1:], c.timing.t1]):
            c.place(track, key, t, min(t + hit, nxt), L.group)

    def _thin_events(self, c: _Part, L: _Layer, effect: str, events: list[float]) -> list[float]:
        """Keep an event only if it is at least the minimum interval after the last kept one."""
        kept: list[float] = []
        for t in events:
            if not kept or t - kept[-1] >= self.min_interval - 1e-9:
                kept.append(t)
        if len(kept) < len(events):
            span = max(c.timing.t1 - c.timing.t0, 1e-9)
            self._thinned(L, effect, len(events) / span, len(kept) / span)
        return kept

    def _fx_sweep(self, c: _Part, L: _Layer) -> None:
        movers = [f for f in L.fixtures if "pan_tilt" in f.capabilities]
        centre_name = L.params.get("center") or L.layer.position
        centre = self.position(centre_name, L.group, f"{L.where}.params.center") or Position(pan=0, tilt=0)
        fdef = movers[0].definition
        pan_max = (fdef.pan_max if fdef else 0.0) or _DEFAULT_PAN_MAX
        tilt_max = (fdef.tilt_max if fdef else 0.0) or _DEFAULT_TILT_MAX
        amplitude = float(L.params["amplitude"])

        def offset(deg: float, span: float) -> int:
            return max(0, min(255, round((deg / span + 0.5) * 255)))

        def size(span: float) -> int:
            return max(0, min(EFX_MAX_SIZE, round(amplitude / span * 255)))

        light = f"{L.base}/light"
        vals = self.values(L.fixtures, L.color, L.intensity, c.level)  # the EFX owns pan/tilt
        c.add(SceneSpec(light, f"{L.group} – sweep light", c.path, vals, fade_in_ms=c.entry_fade))
        c.add(EfxSpec(
            L.base, f"{L.group} – sweep", c.path, [f.id for f in movers], _EFX_SHAPES[L.params["shape"]],
            size(pan_max), size(tilt_max), offset(centre.pan, pan_max), offset(centre.tilt, tilt_max),
            max(1, ms(float(L.params["bars"]) * 4 * c.timing.period)),
        ))
        c.place(L.group, light, c.timing.t0, c.timing.t1, L.group)
        c.place(f"{L.group} – sweep", L.base, c.timing.t0, c.timing.t1, L.group, cuttable=False)

    # -- accents --

    def _accent(self, c: _Part, i: int, acc: Accent) -> None:
        where = f"{c.where}.accents[{i - 1}]"
        if acc.effect in self.plan.rules.avoid:
            self.warn(f"{where}: `{acc.effect}` is listed in rules.avoid; the accent is skipped")
            return
        dur = acc.beats * c.timing.period
        if dur <= 0:
            self.warn(f"{where}: `beats` must be above 0; the accent is skipped")
            return
        t0, t1 = c.timing.t0, c.timing.t1
        if acc.at == "start":
            start = t0
        elif acc.at == "end":
            start = max(t0, t1 - dur)
        elif acc.at == "first_downbeat":
            downbeats = _within(c.timing.an.downbeats, t0, t1)
            start = downbeats[0] if downbeats else t0
        else:
            start = float(acc.at)
        if acc.groups == "all":
            groups = sorted(self.groups)
        else:
            groups = []
            for g in acc.groups:
                if g in self.groups:
                    groups.append(g)
                else:
                    self.warn(f"{where}: unknown group `{g}`; it is skipped")
        color = self.color(acc.color, f"{where}.color")
        label = acc.effect.replace("_", " ")
        for g in groups:
            fixtures = self.fixtures(g)
            if not fixtures:
                continue
            key = f"{c.sid}/{c.pkey}/accent-{i}/{g}"
            if acc.effect == "blackout":
                vals = self.values(fixtures, None, 0.0, c.level)
                c.out.blackouts.append((g, start, start + dur))
            else:
                explicit = acc.groups != "all" and acc.effect in ("strobe", "flash")
                vals = self.values(fixtures, color, 1.0, c.level, allow_strobe_only=explicit)
            c.add(SceneSpec(key, f"Accent {i} – {g} {label}", c.path, vals))
            c.place("Accents", key, start, start + dur, None, cuttable=False)
