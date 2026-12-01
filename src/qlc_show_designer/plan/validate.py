"""Plan validation: every problem is explained in plain English so it can be fixed."""

import re
import statistics
from dataclasses import dataclass
from typing import Any, Literal

import yaml
from pydantic import ValidationError

from qlc_show_designer.audio.analysis import SongAnalysis
from qlc_show_designer.plan.colors import parse_color
from qlc_show_designer.plan.effects import COLOR_CAPS, EFFECTS
from qlc_show_designer.plan.schema import Layer, Part, Plan, Song
from qlc_show_designer.rig.model import RigModel

ABSOLUTE_STROBE_MAX_HZ = 20.0
"""Photosensitivity safety ceiling: no plan may strobe faster, whatever `rules` say."""

_SONG_ID = re.compile(r"[a-z0-9-]+")
_UNQUOTED_HEX = re.compile(r"[:\-\[,]\s*(#[0-9a-fA-F]{3,8})\b")
_RANGE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*$")
_UNION_TAGS = {"float", "str", "int", "list[str]", "bool"}
_UNION_HELP = {
    "groups": "expected a list of group names or `all`",
    "at": "expected a time in seconds, `start`, `end` or `first_downbeat`",
}


@dataclass(frozen=True)
class Problem:
    severity: Literal["error", "warning"]
    where: str
    message: str
    hint: str = ""


def format_problems(problems: list[Problem]) -> str:
    if not problems:
        return "Plan is valid."
    errors = sum(p.severity == "error" for p in problems)
    lines = [f"{errors} error(s), {len(problems) - errors} warning(s)"]
    for p in problems:
        hint = f" (hint: {p.hint})" if p.hint else ""
        lines.append(f"- [{p.severity}] {p.where}: {p.message}{hint}")
    return "\n".join(lines)


# --- pydantic errors -> problems ---------------------------------------------------------


def _is_union_tag(x: Any) -> bool:
    return isinstance(x, str) and (x in _UNION_TAGS or x.startswith("literal["))


def _pydantic_problems(exc: ValidationError, raw: dict) -> list[Problem]:
    songs = raw.get("songs") if isinstance(raw.get("songs"), list) else []
    out: dict[str, Problem] = {}
    for err in exc.errors():
        loc = list(err["loc"])
        tagged = any(_is_union_tag(x) for x in loc)
        loc = [x for x in loc if not _is_union_tag(x)]
        parts: list[str] = []
        for i, x in enumerate(loc):
            if isinstance(x, int):
                if loc[:i] == ["songs"] and x < len(songs) and isinstance(songs[x], dict) and songs[x].get("id"):
                    parts.append(str(songs[x]["id"]))
                else:
                    parts[-1:] = [f"{parts[-1]}[{x}]"] if parts else [f"[{x}]"]
            else:
                parts.append(str(x))
        where = ".".join(parts) or "plan"
        field = loc[-1] if loc else ""
        t, ctx = err["type"], err.get("ctx", {})
        if tagged:
            msg = f"invalid value `{err.get('input')}`: " + _UNION_HELP.get(str(field), "unexpected type")
        elif t == "missing":
            msg = "is required but missing"
        elif t == "extra_forbidden":
            msg = f"unknown field `{field}`"
        elif t == "literal_error":
            msg = f"`{err.get('input')}` is not allowed; expected {ctx.get('expected')}"
        elif t in ("greater_than_equal", "less_than_equal"):
            msg = f"`{err.get('input')}` is out of range; it must be between 0 and 100"
        elif t in ("int_parsing", "int_from_float"):
            msg = f"`{err.get('input')}` must be a whole number"
        elif t == "float_parsing":
            msg = f"`{err.get('input')}` must be a number"
        elif t == "string_type" and "palette" in loc:
            msg = "must be text; hex colours must be quoted in YAML, e.g. \"#ff3000\""
        elif t in ("string_type", "list_type", "dict_type", "model_type"):
            msg = f"has the wrong type: {err['msg'].lower()}"
        else:
            msg = err["msg"].rstrip(".")
        out.setdefault(where + "|" + msg, Problem("error", where, msg))
    return list(out.values())


# --- semantic checks ---------------------------------------------------------------------


class _Ctx:
    def __init__(self, plan: Plan, rig: RigModel, positions: dict):
        self.plan = plan
        self.rig = rig
        self.positions = positions
        self.groups = {g.name: g for g in rig.groups}
        self.problems: list[Problem] = []

    def add(self, severity, where, message, hint=""):
        self.problems.append(Problem(severity, where, message, hint))

    def caps_ok(self, group: str, wanted: set[str] | frozenset[str]) -> bool:
        for fid in self.groups[group].fixture_ids:
            f = self.rig.fixtures.get(fid)
            if f and ("unknown" in f.capabilities or f.capabilities & wanted):
                return True
        return False

    def color(self, where: str, value: str) -> None:
        try:
            parse_color(value, self.plan.palette)
        except ValueError as e:
            self.add("error", where, str(e))

    def position(self, where: str, name: str, group: str | None) -> None:
        if name not in self.positions:
            known = ", ".join(sorted(self.positions)) or "none defined"
            self.add("error", where, f"unknown position `{name}` (known positions: {known})")
        elif group and group not in self.positions[name]:
            self.add("warning", where, f"position `{name}` has no angle for group `{group}`; it will be ignored")


_RATE_EFFECTS = {"flash", "pulse", "chase", "color_cycle"}


def _expected_rate(layer: Layer, spec, an: SongAnalysis, span: tuple[float, float]) -> tuple[float, str] | None:
    """Expected flashes (or steps) per second of a layer in a part, with a short description."""
    t0, t1 = span
    beats = [b for b in an.beats if t0 <= b < t1]
    period = statistics.median(b - a for a, b in zip(beats, beats[1:])) if len(beats) >= 2 else 0.0
    if period <= 0 and an.tempo > 0:
        period = 60.0 / an.tempo
    if period <= 0:
        return None
    sync = layer.sync
    params = {n: layer.params.get(n, p.default) for n, p in spec.params.items()}
    if layer.effect in ("flash", "pulse") and sync in ("onset", "kick"):
        events = an.onsets if sync == "onset" else (an.kicks or an.downbeats)
        inside = [t for t in events if t0 <= t < t1]
        gaps = [b - a for a, b in zip(inside, inside[1:]) if b > a]
        if not gaps:
            return None
        return 1 / min(gaps), f"its closest two `{sync}` events are {min(gaps) * 1000:.0f} ms apart"
    step = {"half_beat": period / 2, "bar": 4 * period, "downbeat": 4 * period}.get(sync, period)
    if layer.effect == "chase":
        div = params.get("division")
        step *= div if isinstance(div, (int, float)) and not isinstance(div, bool) and div > 0 else 1
    elif layer.effect == "color_cycle":
        n = params.get("beats_per_color")
        step = period * (n if isinstance(n, (int, float)) and not isinstance(n, bool) and n > 0 else 4)
    return 1 / step, f"each step lasts {step * 1000:.0f} ms"


def _check_rate(c: _Ctx, where: str, layer: Layer, spec, an: SongAnalysis, span: tuple[float, float]) -> None:
    rules = c.plan.rules
    cap = min(rules.strobe_max_hz, ABSOLUTE_STROBE_MAX_HZ) if rules.strobe_max_hz > 0 else ABSOLUTE_STROBE_MAX_HZ
    found = _expected_rate(layer, spec, an, span)
    if found is None:
        return
    rate, why = found
    if rate > cap + 1e-9:
        c.add(
            "warning", where,
            f"`{layer.effect}` with sync `{layer.sync}` would run at about {rate:.1f} Hz ({why}), above the "
            f"cap of {cap:g} Hz; the build will thin it to the cap",
            "use a slower sync (`bar`, `downbeat`) or longer steps",
        )


def _check_layer(
    c: _Ctx, where: str, gname: str, layer: Layer, an: SongAnalysis | None,
    span: tuple[float, float] | None = None,
) -> None:
    rules = c.plan.rules
    spec = EFFECTS.get(layer.effect)
    if spec is None:
        c.add("error", f"{where}.effect", f"unknown effect `{layer.effect}`; available: {', '.join(EFFECTS)}")
        return
    if layer.effect in rules.avoid:
        c.add("error", where, f"effect `{layer.effect}` is listed in rules.avoid")
        return
    runnable = True
    fixtures = [c.rig.fixtures[f] for f in c.groups[gname].fixture_ids if f in c.rig.fixtures]
    if fixtures and all(f.capabilities == {"unknown"} for f in fixtures):
        c.add(
            "warning", where,
            f"cannot check `{layer.effect}` on group `{gname}`: fixture definitions not found "
            "(set QSD_FIXTURE_DIRS)",
        )
    if not c.caps_ok(gname, spec.requires):
        runnable = False
        reason = spec.missing or "has no suitable fixture"
        hint = f"try `{spec.fallback}`" if spec.fallback else ""
        c.add("error", where, f"group `{gname}` {reason}: `{layer.effect}` is impossible", hint)
    if layer.color is not None:
        c.color(f"{where}.color", layer.color)
        if runnable and layer.effect != "color_cycle" and not c.caps_ok(gname, COLOR_CAPS):
            c.add("warning", where, f"group `{gname}` has no colour mixing; only intensity will be used")
    if layer.position is not None:
        if not c.caps_ok(gname, {"pan_tilt"}):
            c.add("error", f"{where}.position", f"group `{gname}` cannot move: `position` is impossible")
        else:
            c.position(f"{where}.position", layer.position, gname)
    if an is not None and layer.sync == "kick":
        if an.tempo <= 0:
            c.add(
                "warning", where,
                f"sync `kick` needs a detected tempo and this song has none; falling back to the downbeats of a 4-beat grid "
                f"at rules.fallback_bpm ({rules.fallback_bpm:g} BPM)",
            )
        elif not an.kicks:
            c.add("warning", where, "no kicks were detected in this song; sync `kick` falls back to the downbeats")
    for name, value in layer.params.items():
        pw = f"{where}.params.{name}"
        p = spec.params.get(name)
        if p is None:
            known = ", ".join(spec.params) or "none"
            c.add("error", pw, f"unknown parameter `{name}` for `{layer.effect}` (parameters: {known})")
        elif p.kind == "number" and (isinstance(value, bool) or not isinstance(value, (int, float))):
            c.add("error", pw, f"`{name}` must be a number, got `{value}`")
        elif p.kind == "number" and not p.in_bounds(value):
            c.add("error", pw, f"`{name}` must be {p.bounds_text()}, got {value:g}")
        elif p.kind == "choice" and value not in p.choices:
            c.add("error", pw, f"`{value}` is not valid for `{name}`; choose one of: {', '.join(p.choices)}")
        elif p.kind == "colors":
            if not isinstance(value, list) or not value:
                c.add("error", pw, f"`{name}` must be a non-empty list of colours")
            else:
                for i, col in enumerate(value):
                    c.color(f"{pw}[{i}]", col)
        elif p.kind == "position":
            if not isinstance(value, str):
                c.add("error", pw, f"`{name}` must be a position name")
            else:
                c.position(pw, value, gname)
    if layer.effect == "color_cycle" and "colors" not in layer.params:
        c.add("error", where, "`color_cycle` needs a `colors` parameter (a list of colours)")
    if an is not None and span is not None and layer.effect in _RATE_EFFECTS:
        _check_rate(c, where, layer, spec, an, span)
    if layer.effect == "strobe":
        hz = layer.params.get("hz", spec.params["hz"].default)
        limit = min(rules.strobe_max_hz, ABSOLUTE_STROBE_MAX_HZ) if rules.strobe_max_hz > 0 else ABSOLUTE_STROBE_MAX_HZ
        if isinstance(hz, (int, float)) and not isinstance(hz, bool) and hz > limit:
            if rules.strobe_max_hz >= ABSOLUTE_STROBE_MAX_HZ:
                tail = f"the absolute maximum is {ABSOLUTE_STROBE_MAX_HZ:g} Hz (safety limit)"
            elif hz > ABSOLUTE_STROBE_MAX_HZ:
                tail = (
                    f"rules.strobe_max_hz is {limit:g} Hz and {ABSOLUTE_STROBE_MAX_HZ:g} Hz "
                    "is the absolute maximum (safety limit)"
                )
            else:
                tail = "set by rules.strobe_max_hz"
            c.add(
                "warning", f"{where}.params.hz",
                f"strobe at {hz:g} Hz is too fast; it will be capped to {limit:g} Hz ({tail})",
            )


def _check_part_keys(c: _Ctx, sid: str, song: Song, an: SongAnalysis) -> None:
    sections = {s.label: s for s in an.sections}
    ranges: list[tuple[float, float, str]] = []
    for key in song.parts:
        where = f"songs.{sid}.parts.{key}"
        m = _RANGE.match(key)
        if key in sections:
            ranges.append((sections[key].start, sections[key].end, key))
        elif m:
            a, b = float(m.group(1)), float(m.group(2))
            if b <= a:
                c.add("error", where, f"range `{key}` must end after it starts")
            elif b > an.duration:
                c.add("error", where, f"range `{key}` goes beyond the song duration ({an.duration:g} s)")
            else:
                ranges.append((a, b, key))
        else:
            avail = ", ".join(sections) or "none"
            c.add(
                "error", where,
                f"unknown part `{key}`; available parts: {avail} (or a range in seconds like `72.0-98.5`)",
            )
    for i, (a1, b1, k1) in enumerate(ranges):
        for a2, b2, k2 in ranges[i + 1:]:
            if a1 < b2 and a2 < b1 and (_RANGE.match(k1) or _RANGE.match(k2)):
                late = k2 if _RANGE.match(k2) else k1
                other = k1 if late == k2 else k2
                c.add("error", f"songs.{sid}.parts.{late}", f"range `{late}` overlaps `{other}`")


def _part_span(key: str, an: SongAnalysis | None) -> tuple[float, float] | None:
    if an is None:
        return None
    for sec in an.sections:
        if sec.label == key:
            return sec.start, sec.end
    m = _RANGE.match(key)
    if m and float(m.group(2)) > float(m.group(1)):
        return float(m.group(1)), float(m.group(2))
    return None


def _check_part(c: _Ctx, sid: str, key: str, part: Part, an: SongAnalysis | None) -> None:
    base = f"songs.{sid}.parts.{key}"
    if part.look and part.look.color is not None:
        c.color(f"{base}.look.color", part.look.color)
    for gname, layer in part.groups.items():
        where = f"{base}.groups.{gname}"
        if gname not in c.groups:
            c.add("error", where, f"unknown group `{gname}`; rig groups: {', '.join(c.groups) or 'none'}")
            continue
        _check_layer(c, where, gname, layer, an, _part_span(key, an))
    for i, acc in enumerate(part.accents):
        where = f"{base}.accents[{i}]"
        if acc.effect in c.plan.rules.avoid:
            c.add("error", where, f"accent effect `{acc.effect}` is listed in rules.avoid")
        if acc.groups != "all":
            for g in acc.groups:
                if g not in c.groups:
                    c.add("error", f"{where}.groups", f"unknown group `{g}`; rig groups: {', '.join(c.groups)}")
        if acc.color is not None:
            c.color(f"{where}.color", acc.color)
        if acc.beats <= 0:
            c.add("error", f"{where}.beats", "`beats` must be greater than 0")
        if an is not None and isinstance(acc.at, (int, float)) and not 0 <= acc.at <= an.duration:
            c.add("error", f"{where}.at", f"time {acc.at:g} s is outside the song duration ({an.duration:g} s)")
    if part.transition.type == "fade" and part.transition.beats <= 0:
        c.add("warning", f"{base}.transition", "a `fade` transition with 0 beats behaves like a `cut`")


def _unquoted_hex(text: str) -> list[Problem]:
    """Find `#rrggbb` written as a bare YAML value (YAML reads it as a comment)."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        bare = re.sub(r"\"[^\"]*\"|'[^']*'", '""', line)
        for m in re.finditer(r"#", bare):
            i = m.start()
            if i > 0 and not bare[i - 1].isspace():
                continue
            # First comment marker on the line: everything after it is a comment.
            before = bare[:i].rstrip()
            hexm = re.match(r"#[0-9a-fA-F]{3,8}\b", bare[i:])
            if hexm and before and before[-1] in ":-[,{":
                out.append(Problem(
                    "error", "plan",
                    f"line {n}: `{hexm.group(0)}` must be quoted in YAML (\"{hexm.group(0)}\"); "
                    "unquoted it is read as a comment",
                ))
            break
    return out


def _loads(text: str):
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError:
        return None


def validate_plan(
    plan_data: dict | str,
    rig: RigModel,
    analyses: dict[str, SongAnalysis],
    positions: dict,
) -> list[Problem]:
    raw = plan_data
    if isinstance(plan_data, str):
        bad = _unquoted_hex(plan_data)
        if bad:
            rest = validate_plan(_loads(plan_data), rig, analyses, positions)
            noise = ("quoted in YAML", "`None`")
            return bad + [p for p in rest if not any(t in p.message for t in noise)]
        try:
            raw = yaml.safe_load(plan_data)
        except yaml.YAMLError as e:
            mark = getattr(e, "problem_mark", None)
            line = f" at line {mark.line + 1}" if mark else ""
            detail = getattr(e, "problem", None) or str(e)
            return [Problem("error", "plan", f"invalid YAML{line}: {detail}")]
    if not isinstance(raw, dict):
        return [Problem("error", "plan", "the plan must be a YAML mapping with `version`, `show` and `songs`")]
    try:
        plan = Plan.model_validate(raw)
    except ValidationError as e:
        return _pydantic_problems(e, raw)

    c = _Ctx(plan, rig, positions)
    max_hz = plan.rules.strobe_max_hz
    if max_hz <= 0 or max_hz > ABSOLUTE_STROBE_MAX_HZ:
        c.add(
            "error", "rules.strobe_max_hz",
            f"`strobe_max_hz` must be above 0 and at most {ABSOLUTE_STROBE_MAX_HZ:g} Hz "
            f"(photosensitivity safety limit), got {max_hz:g}",
        )
    for name, value in plan.palette.items():
        try:
            parse_color(name, plan.palette)
        except ValueError as e:
            c.add("error", f"palette.{name}", str(e))
    seen: set[str] = set()
    for song in plan.songs:
        sid = song.id
        if not _SONG_ID.fullmatch(sid):
            c.add(
                "error", f"songs.{sid}",
                f"song id `{sid}` is not allowed: use only lowercase letters, digits and `-`",
                "analyze_song prints the id to use (the file name, slugified)",
            )
        if sid in seen:
            c.add("error", f"songs.{sid}", f"duplicate song id `{sid}`")
        seen.add(sid)
        an = analyses.get(sid)
        if an is None:
            c.add("error", f"songs.{sid}", f"no analysis for song `{sid}`; run analyze_song first")
        else:
            _check_part_keys(c, sid, song, an)
        for key, part in song.parts.items():
            _check_part(c, sid, key, part, an)
    return c.problems
