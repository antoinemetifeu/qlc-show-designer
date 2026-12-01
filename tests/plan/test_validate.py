import copy
from pathlib import Path

import pytest
import yaml

from qlc_show_designer.audio.analysis import SongAnalysis
from qlc_show_designer.audio.structure import Section
from qlc_show_designer.plan.schema import Position
from qlc_show_designer.plan.validate import Problem, format_problems, validate_plan

PLAN = Path(__file__).parent.parent / "data" / "plans" / "rock_simple.yaml"
POSITIONS = {"audience": {"Lyres": Position(pan=0, tilt=-30)}, "sky": {"Lyres": Position(pan=0, tilt=60)}}


def analysis(**kw) -> SongAnalysis:
    base = dict(
        path="demo.wav", duration=100.0, tempo=120.0,
        beats=[i * 0.5 for i in range(200)], downbeats=[i * 2.0 for i in range(50)],
        sections=[Section(label="intro", start=0, end=10), Section(label="verse", start=10, end=40),
                  Section(label="chorus", start=40, end=100)],
        energy=[0.5] * 10, onsets=[1.0], kicks=[0.5, 1.5], structure_source="librosa",
    )
    base.update(kw)
    return SongAnalysis(**base)


@pytest.fixture
def raw() -> dict:
    return yaml.safe_load(PLAN.read_text())


def check(raw, rig, analyses=None, positions=POSITIONS):
    return validate_plan(raw, rig, {"demo": analysis()} if analyses is None else analyses, positions)


def only(problems, severity=None):
    return [p for p in problems if severity is None or p.severity == severity]


def part(raw, name):
    return raw["songs"][0]["parts"][name]


def test_rock_simple_is_valid(raw, rock_rig):
    assert check(raw, rock_rig) == []
    assert format_problems([]) == "Plan is valid."


def test_yaml_string_valid_and_syntax_error(raw, rock_rig):
    assert check(PLAN.read_text(), rock_rig) == []
    probs = check("version: 1\nshow: [unclosed\n", rock_rig)
    assert len(probs) == 1 and probs[0].severity == "error"
    assert "line" in probs[0].message and "YAML" in probs[0].message


def test_unknown_group(raw, rock_rig):
    part(raw, "verse")["groups"]["Back"] = {"effect": "static"}
    [p] = only(check(raw, rock_rig), "error")
    assert p.where == "songs.demo.parts.verse.groups.Back"
    assert "unknown group `Back`" in p.message and "Face" in p.message


def test_unknown_group_in_accent(raw, rock_rig):
    part(raw, "verse")["accents"][0]["groups"] = ["Nope"]
    [p] = only(check(raw, rock_rig), "error")
    assert "unknown group `Nope`" in p.message and p.where.startswith("songs.demo.parts.verse.accents")


def test_unknown_part_lists_available(raw, rock_rig):
    raw["songs"][0]["parts"]["bridge"] = {}
    [p] = only(check(raw, rock_rig), "error")
    assert p.where == "songs.demo.parts.bridge"
    assert "intro" in p.message and "verse" in p.message and "chorus" in p.message


def test_range_part_ok_and_out_of_duration(raw, rock_rig):
    raw["songs"][0]["parts"] = {"0-10": {}, "10-120": {}}
    probs = only(check(raw, rock_rig), "error")
    assert any("beyond the song duration" in p.message for p in probs)
    raw["songs"][0]["parts"] = {"0-10": {}, "10-90": {}}
    assert check(raw, rock_rig) == []


def test_range_overlap(raw, rock_rig):
    raw["songs"][0]["parts"] = {"0-30": {}, "20-50": {}}
    assert any("overlaps" in p.message for p in only(check(raw, rock_rig), "error"))


def test_range_overlaps_label(raw, rock_rig):
    raw["songs"][0]["parts"]["5-15"] = {}
    assert any("overlaps `intro`" in p.message for p in only(check(raw, rock_rig), "error"))


def test_unknown_color(raw, rock_rig):
    part(raw, "verse")["groups"]["Face"]["color"] = "puce"
    [p] = only(check(raw, rock_rig), "error")
    assert p.where.endswith("groups.Face.color") and "unknown colour `puce`" in p.message


def test_bad_palette_entry(raw, rock_rig):
    raw["palette"]["bad"] = "nonsense"
    [p] = only(check(raw, rock_rig), "error")
    assert p.where == "palette.bad"


def test_unknown_color_in_cycle_and_accent(raw, rock_rig):
    part(raw, "chorus")["groups"]["Contres"]["params"]["colors"] = ["main", "puce"]
    part(raw, "verse")["accents"][0]["color"] = "zzz"
    probs = only(check(raw, rock_rig), "error")
    assert len(probs) == 2


def test_unknown_position(raw, rock_rig):
    part(raw, "verse")["groups"]["Lyres"]["position"] = "stage_left"
    [p] = only(check(raw, rock_rig), "error")
    assert "unknown position `stage_left`" in p.message and "audience" in p.message


def test_unknown_sweep_center(raw, rock_rig):
    part(raw, "verse")["groups"]["Lyres"]["params"]["center"] = "nowhere"
    [p] = only(check(raw, rock_rig), "error")
    assert "unknown position `nowhere`" in p.message


def test_position_without_pan_tilt(raw, rock_rig):
    part(raw, "verse")["groups"]["Face"]["position"] = "audience"
    [p] = only(check(raw, rock_rig), "error")
    assert "cannot move" in p.message


def test_unknown_effect(raw, rock_rig):
    part(raw, "verse")["groups"]["Face"]["effect"] = "rainbow"
    [p] = only(check(raw, rock_rig), "error")
    assert p.where.endswith("groups.Face.effect")
    assert "unknown effect `rainbow`" in p.message and "chase" in p.message


def test_avoided_effect(raw, rock_rig):
    raw["rules"]["avoid"] = ["strobe"]
    [p] = only(check(raw, rock_rig), "error")
    assert "avoid" in p.message and p.where.endswith("groups.Strobe")


def test_sweep_on_static_group(raw, rock_rig):
    part(raw, "verse")["groups"]["Contres"] = {"effect": "sweep"}
    [p] = only(check(raw, rock_rig), "error")
    assert p.message == "group `Contres` cannot move: `sweep` is impossible"
    assert p.hint == "try `chase`"


def test_strobe_without_strobe_channel(raw, rock_rig, monkeypatch):
    for fid in rock_rig.groups[3].fixture_ids:
        rock_rig.fixtures[fid].capabilities -= {"strobe", "strobe_hz"}
    part(raw, "verse")["groups"]["Blinders"] = {"effect": "strobe"}
    [p] = only(check(raw, rock_rig), "error")
    assert "strobe" in p.message and p.hint == "try `flash`"


def test_strobe_hz_capped(raw, rock_rig):
    part(raw, "chorus")["groups"]["Strobe"]["params"]["hz"] = 15
    [p] = check(raw, rock_rig)
    assert p.severity == "warning" and "capped to 8" in p.message


def test_strobe_hz_must_be_positive(raw, rock_rig):
    part(raw, "chorus")["groups"]["Strobe"]["params"]["hz"] = 0
    assert only(check(raw, rock_rig), "error")


def test_kick_sync_without_kicks(raw, rock_rig):
    probs = check(raw, rock_rig, {"demo": analysis(kicks=[])})
    [p] = probs
    assert p.severity == "warning" and "kick" in p.message and "beat" in p.message


def test_kick_sync_zero_tempo(raw, rock_rig):
    [p] = check(raw, rock_rig, {"demo": analysis(tempo=0.0)})
    assert p.severity == "warning" and "fallback_bpm" in p.message


def test_level_and_intensity_range(raw, rock_rig):
    part(raw, "verse")["level"] = 120
    part(raw, "intro")["look"]["intensity"] = -5
    probs = only(check(raw, rock_rig), "error")
    assert {p.where for p in probs} == {
        "songs.demo.parts.verse.level", "songs.demo.parts.intro.look.intensity"}
    assert all("between 0 and 100" in p.message for p in probs)
    assert "pydantic" not in format_problems(probs) and "http" not in format_problems(probs)


def test_pydantic_errors_readable(raw, rock_rig):
    part(raw, "verse")["groups"]["Face"]["sync"] = "never"
    part(raw, "verse")["bogus"] = 1
    del raw["show"]["type"]
    raw["version"] = 2
    probs = check(raw, rock_rig)
    text = format_problems(probs)
    assert "http" not in text and "Input should" not in text
    wheres = {p.where for p in probs}
    assert "songs.demo.parts.verse.groups.Face.sync" in wheres
    assert "songs.demo.parts.verse.bogus" in wheres
    assert "show.type" in wheres and "version" in wheres
    assert any("unknown field" in p.message for p in probs)
    assert any("required" in p.message for p in probs)


def test_union_error_is_single_and_readable(raw, rock_rig):
    part(raw, "verse")["accents"][0]["groups"] = "everything"
    probs = check(raw, rock_rig)
    assert len(probs) == 1 and "`all`" in probs[0].message


def test_missing_analysis(raw, rock_rig):
    [p] = check(raw, rock_rig, {})
    assert p.severity == "error" and p.where == "songs.demo"
    assert p.message == "no analysis for song `demo`; run analyze_song first"


def test_color_without_color_mixing_warning(raw, rock_rig):
    part(raw, "verse")["groups"]["Blinders"] = {"effect": "static", "color": "red"}
    [p] = check(raw, rock_rig)
    assert p.severity == "warning"
    assert p.message == "group `Blinders` has no colour mixing; only intensity will be used"


def test_color_cycle_needs_color_capability(raw, rock_rig):
    part(raw, "verse")["groups"]["Blinders"] = {"effect": "color_cycle", "params": {"colors": ["red"]}}
    [p] = only(check(raw, rock_rig), "error")
    assert "colour mixing" in p.message


def test_unknown_param_and_bad_choice(raw, rock_rig):
    part(raw, "verse")["groups"]["Contres"]["params"] = {"speed": 3, "order": "sideways"}
    probs = only(check(raw, rock_rig), "error")
    assert len(probs) == 2
    assert any("unknown parameter `speed`" in p.message for p in probs)
    assert any("`sideways`" in p.message and "left_right" in p.message for p in probs)


def test_duplicate_song_ids(raw, rock_rig):
    raw["songs"].append(copy.deepcopy(raw["songs"][0]))
    assert any("duplicate song id" in p.message for p in only(check(raw, rock_rig), "error"))


def test_accent_beyond_song(raw, rock_rig):
    part(raw, "verse")["accents"][0]["at"] = 500
    [p] = only(check(raw, rock_rig), "error")
    assert "duration" in p.message


def test_fade_transition_without_beats_warns(raw, rock_rig):
    part(raw, "intro")["transition"]["beats"] = 0
    [p] = check(raw, rock_rig)
    assert p.severity == "warning" and "cut" in p.message


def test_format_problems():
    text = format_problems([
        Problem("error", "songs.song-1.parts.chorus_1.groups.Back", "group `Back` cannot move", "try `chase`"),
        Problem("warning", "songs.song-1", "heads up"),
    ])
    lines = text.splitlines()
    assert lines[0] == "1 error(s), 1 warning(s)"
    assert lines[1] == "- [error] songs.song-1.parts.chorus_1.groups.Back: group `Back` cannot move (hint: try `chase`)"
    assert lines[2] == "- [warning] songs.song-1: heads up"


def test_unquoted_hex_in_yaml_text(rock_rig):
    for text in ("palette:\n  main: #ff3000\n", "a:\n  color: #ff0000\n", "params: {colors: [red, #00ff00]}\n"):
        probs = check(text, rock_rig)
        assert probs and probs[0].severity == "error"
        assert "must be quoted" in probs[0].message and "line" in probs[0].message
    assert check(PLAN.read_text().replace('"#ff3000"', "#ff3000"), rock_rig)[0].message.startswith("line")


def test_quoted_hex_and_comments_not_flagged(rock_rig):
    text = PLAN.read_text() + "\n# note: use #ff0000 here\n"
    assert check(text, rock_rig) == []


def test_palette_none_gets_quote_hint(raw, rock_rig):
    raw["palette"]["main"] = None
    [p] = check(raw, rock_rig)
    assert "quoted" in p.message


def test_strobe_max_hz_ceiling(raw, rock_rig):
    raw["rules"]["strobe_max_hz"] = 50
    [p] = only(check(raw, rock_rig), "error")
    assert p.where == "rules.strobe_max_hz" and "20" in p.message
    raw["rules"]["strobe_max_hz"] = 0
    assert only(check(raw, rock_rig), "error")


def test_strobe_hz_above_absolute_limit_warns(raw, rock_rig):
    raw["rules"]["strobe_max_hz"] = 20
    part(raw, "chorus")["groups"]["Strobe"]["params"]["hz"] = 30
    [p] = check(raw, rock_rig)
    assert p.severity == "warning" and "safety limit" in p.message and "capped to 20" in p.message


def test_avoid_applies_to_accents(raw, rock_rig):
    raw["rules"]["avoid"] = ["blackout"]
    [p] = only(check(raw, rock_rig), "error")
    assert "accents[0]" in p.where and "blackout" in p.message


@pytest.mark.parametrize("effect,param,value", [
    ("chase", "division", 0), ("sweep", "bars", 0), ("color_cycle", "beats_per_color", 0),
    ("fade", "beats", -1), ("flash", "length", 0), ("sweep", "amplitude", 270),
    ("strobe", "hz", 0), ("pulse", "low", 150), ("chase", "background", -5),
    ("pulse", "decay", 0), ("chase", "division", True),
])
def test_param_bounds(raw, rock_rig, effect, param, value):
    params = {param: value}
    if effect == "color_cycle":
        params["colors"] = ["red"]
    group = {"sweep": "Lyres", "strobe": "Strobe"}.get(effect, "Contres")
    part(raw, "verse")["groups"] = {group: {"effect": effect, "params": params}}
    probs = only(check(raw, rock_rig), "error")
    assert any(p.where.endswith(f"params.{param}") for p in probs), probs


def test_param_valid_boundaries(raw, rock_rig):
    part(raw, "verse")["groups"] = {"Contres": {"effect": "chase", "params": {"division": 0.25, "background": 100}},
                                    "Lyres": {"effect": "sweep", "params": {"amplitude": 180, "bars": 1}}}
    assert check(raw, rock_rig) == []


def test_trailing_comments_with_hex_are_fine(rock_rig):
    text = PLAN.read_text().replace("level: 40", "level: 40  # was: #ff0000").replace(
        "color: cyan", "color: cyan  # alt, #00ff00") .replace("accent: cyan", 'accent: cyan  # alt, #00ff00')
    assert "# was: #ff0000" in text
    assert check(text, rock_rig) == []
    assert check('palette:\n  a: "#ff3000"  # alt, #00ff00\n', rock_rig)[0].message != ""


def test_unquoted_hex_reports_with_other_problems(raw, rock_rig):
    text = PLAN.read_text().replace('main: "#ff3000"', "main: #ff3000").replace("level: 100", "level: 300")
    probs = check(text, rock_rig)
    msgs = [p.message for p in probs]
    assert any("must be quoted" in m and "line" in m for m in msgs)
    assert any("between 0 and 100" in m for m in msgs)
    assert not any("`None`" in m for m in msgs)


def test_strobe_warning_names_both_limits(raw, rock_rig):
    part(raw, "chorus")["groups"]["Strobe"]["params"]["hz"] = 30
    [p] = check(raw, rock_rig)
    assert "capped to 8 Hz" in p.message and "rules.strobe_max_hz" in p.message and "20 Hz" in p.message


def test_song_id_must_be_a_slug(raw, rock_rig):
    for bad in ("../x", "a/b", "Anthem", "my song"):
        raw["songs"][0]["id"] = bad
        probs = [p for p in check(raw, rock_rig) if "is not allowed" in p.message]
        assert probs and probs[0].severity == "error" and "analyze_song" in probs[0].hint, bad
    raw["songs"][0]["id"] = "ete-120"
    assert not [p for p in check(raw, rock_rig) if "is not allowed" in p.message]
