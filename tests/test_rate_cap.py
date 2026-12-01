"""Flash, pulse, chase and colour-cycle rates are thinned to the strobe cap (photosensitivity)."""

import pytest

from qlc_show_designer.audio.analysis import SongAnalysis
from qlc_show_designer.audio.structure import Section
from qlc_show_designer.plan.validate import validate_plan
from qlc_show_designer.rig.model import build_rig
from real_library import have_real_library
from test_compile import POSITIONS, Setup
from qlc_show_designer.rig.library import FixtureLibrary


@pytest.fixture(scope="module")
def lib() -> FixtureLibrary:
    if not have_real_library():
        pytest.skip("real fixture library unavailable (install QLC+ or set QSD_FIXTURE_DIRS)")
    return FixtureLibrary()


def analysis(period=0.5, duration=60.0, onsets=None, kicks=None) -> SongAnalysis:
    n = int(duration / period)
    beats = [i * period for i in range(n)]
    return SongAnalysis(
        path="song.wav", duration=duration, tempo=60 / period, beats=beats, downbeats=beats[::4],
        sections=[Section(label="verse", start=0.0, end=duration)], energy=[0.5] * n,
        onsets=onsets if onsets is not None else beats, kicks=kicks if kicks is not None else beats[::2],
        structure_source="librosa",
    )


def make(tmp_path, layer: dict, an: SongAnalysis, group="Blinders", cap=4):
    raw = {
        "version": 1, "show": {"type": "concert"}, "rules": {"strobe_max_hz": cap},
        "songs": [{"id": "anthem", "title": "Anthem", "audio": "anthem.wav",
                   "parts": {"verse": {"groups": {group: layer}}}}],
    }
    s = Setup(tmp_path, "rock_full", raw)
    s.analyses = {"anthem": an}
    return s


def interval_ms(chaser) -> int:
    from test_compile import chaser_steps

    steps = chaser_steps(chaser)
    return sum(hold + fo for _, _, hold, fo in steps)


def thinned(report):
    return [w for w in report.warnings if "thinned" in w]


def test_fast_half_beat_flash_is_thinned(tmp_path, lib):
    s = make(tmp_path, {"effect": "flash", "sync": "half_beat"}, analysis(period=0.25))  # 8 flashes/s
    report = s.build(lib)
    assert interval_ms(s.fn("anthem/verse/Blinders/flash")) >= 250
    [w] = thinned(report)
    assert "8.0 Hz" in w and "4.0 Hz" in w


def test_slow_flash_is_untouched(tmp_path, lib):
    s = make(tmp_path, {"effect": "flash", "sync": "beat"}, analysis(period=0.5))
    report = s.build(lib)
    assert interval_ms(s.fn("anthem/verse/Blinders/flash")) == 500
    assert thinned(report) == []


def test_fast_pulse_is_thinned(tmp_path, lib):
    s = make(tmp_path, {"effect": "pulse", "sync": "beat"}, analysis(period=0.1))  # 10 Hz
    report = s.build(lib)
    assert interval_ms(s.fn("anthem/verse/Blinders/pulse")) >= 250
    assert len(thinned(report)) == 1


def test_dense_onsets_are_thinned_to_the_cap(tmp_path, lib):
    onsets = [i * 0.05 for i in range(1, 400)]  # 20 per second
    s = make(tmp_path, {"effect": "flash", "sync": "onset"}, analysis(onsets=onsets))
    report = s.build(lib)
    starts = sorted(st for _, st, _ in s.tracks()["Blinders – flash"])
    assert starts and all(b - a >= 250 for a, b in zip(starts, starts[1:]))
    assert len(thinned(report)) == 1


def test_tiny_chase_division_holds_at_least_the_interval(tmp_path, lib):
    s = make(tmp_path, {"effect": "chase", "sync": "beat", "params": {"division": 0.1}}, analysis(),
             group="Contres")
    report = s.build(lib)
    from test_compile import chaser_steps

    holds = [h for _, _, h, _ in chaser_steps(s.fn("anthem/verse/Contres/chase"))]
    assert holds and all(h >= 250 for h in holds)
    assert len(thinned(report)) == 1


def test_tiny_beats_per_color_holds_at_least_the_interval(tmp_path, lib):
    layer = {"effect": "color_cycle", "params": {"colors": ["red", "blue"], "beats_per_color": 0.1}}
    s = make(tmp_path, layer, analysis(period=0.1), group="Contres")
    report = s.build(lib)
    from test_compile import chaser_steps

    holds = [h for _, _, h, _ in chaser_steps(s.fn("anthem/verse/Contres/color_cycle"))]
    assert holds and all(h >= 250 for h in holds)
    assert len(thinned(report)) == 1


def test_higher_cap_allows_faster_flashes(tmp_path, lib):
    s = make(tmp_path, {"effect": "flash", "sync": "half_beat"}, analysis(period=0.25), cap=10)
    report = s.build(lib)
    assert interval_ms(s.fn("anthem/verse/Blinders/flash")) == 125
    assert thinned(report) == []


def test_validator_warns_when_expected_rate_exceeds_cap(tmp_path, lib):
    s = make(tmp_path, {"effect": "flash", "sync": "half_beat"}, analysis(period=0.25))
    probs = validate_plan(s.raw, build_rig(s.project, lib), s.analyses, POSITIONS)
    assert any(p.severity == "warning" and "Hz" in p.message and "cap" in p.message for p in probs)
    s = make(tmp_path / "ok", {"effect": "flash", "sync": "beat"}, analysis(period=0.5))
    probs = validate_plan(s.raw, build_rig(s.project, lib), s.analyses, POSITIONS)
    assert [p for p in probs if "Hz" in p.message] == []


def test_validator_warns_for_dense_onsets(tmp_path, lib):
    onsets = [i * 0.05 for i in range(1, 400)]
    s = make(tmp_path, {"effect": "flash", "sync": "onset"}, analysis(onsets=onsets))
    probs = validate_plan(s.raw, build_rig(s.project, lib), s.analyses, POSITIONS)
    assert any("Hz" in p.message and "onset" in p.message for p in probs)
