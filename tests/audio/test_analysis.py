import numpy as np
import pytest

from qlc_show_designer.audio.analysis import (
    Correction,
    analyze_song,
    apply_corrections,
    summarize_analysis,
)
from qlc_show_designer.audio.structure import Section


def test_click_120(click120):
    a = analyze_song(click120, use_allin1=False)
    assert abs(a.tempo - 120) < 2
    gaps = np.diff(a.beats)
    assert np.median(gaps) == pytest.approx(0.5, abs=0.02)
    assert a.sections[0].start == 0 and a.sections[-1].end == pytest.approx(a.duration)
    assert all(s.end == n.start for s, n in zip(a.sections, a.sections[1:]))
    assert len(a.energy) == len(a.beats)
    assert a.structure_source == "librosa"


def test_silence_short(silence3s):
    a = analyze_song(silence3s, use_allin1=False)
    assert a.tempo == 0.0 and a.beats == [] and len(a.sections) == 1


def test_cache_hit(click120, tmp_path, monkeypatch):
    analyze_song(click120, cache_dir=tmp_path, use_allin1=False)
    monkeypatch.setattr("librosa.beat.beat_track", lambda *a, **k: pytest.fail("recalcul"))
    analyze_song(click120, cache_dir=tmp_path, use_allin1=False)


def test_allin1_absent_falls_back(click120, tmp_path, monkeypatch):
    monkeypatch.setattr("qlc_show_designer.audio.structure.analyze_structure", lambda p: None)
    a = analyze_song(click120, cache_dir=tmp_path / "cache")
    assert a.structure_source == "librosa"


def test_summary_english(click120):
    s = summarize_analysis(analyze_song(click120, use_allin1=False))
    assert s.startswith("Tempo: 120 BPM, length ") and "Parts (librosa):" in s
    assert "- part_1 0.00–" in s and " s (0:00–" in s and " s), " in s and ": mean energy " in s


def test_pink_noise_contiguous_sections(pink20s):
    a = analyze_song(pink20s, use_allin1=False)
    assert a.sections[0].start == 0 and a.sections[-1].end == pytest.approx(a.duration)
    assert all(0.0 <= e <= 1.0 for e in a.energy)


@pytest.mark.parametrize("fixture", ["silence10s", "pad10s"])
def test_no_beat_long_enough(fixture, request):
    path = request.getfixturevalue(fixture)
    a = analyze_song(path, use_allin1=False)
    assert a.duration >= 5.0
    assert a.beats == [] and a.tempo == 0.0
    assert len(a.sections) == 1 and a.sections[0].label == "part_1"


def test_fallback_not_cached_under_allin1_key(click120, tmp_path, monkeypatch):
    from qlc_show_designer.audio import cache
    from qlc_show_designer.audio.structure import Section

    cache_dir = tmp_path / "cache"
    monkeypatch.setattr("qlc_show_designer.audio.structure.allin1_available", lambda: True)
    monkeypatch.setattr("qlc_show_designer.audio.structure.analyze_structure", lambda p: None)
    assert analyze_song(click120, cache_dir=cache_dir).structure_source == "librosa"
    assert cache.read_cache(cache_dir, cache.file_sha256(click120)) is None
    for marker in cache_dir.glob("*-allin1-failed.json"):
        marker.unlink()  # a new ANALYSIS_VERSION (or a manual clean) lets All-In-One be tried again

    fake = ([0.0, 2.0], [Section(label="intro", start=0.0, end=10.0),
                         Section(label="verse", start=10.0, end=20.0)])
    monkeypatch.setattr("qlc_show_designer.audio.structure.analyze_structure", lambda p: fake)
    a = analyze_song(click120, cache_dir=cache_dir)
    assert a.structure_source == "allin1"
    assert a.sections[0].start == 0 and a.sections[-1].end == pytest.approx(a.duration)
    assert analyze_song(click120, cache_dir=cache_dir).structure_source == "allin1"


def test_default_cache_hit_when_allin1_not_installed(click120, tmp_path, monkeypatch):
    cache_dir = tmp_path / "cache"
    monkeypatch.setattr("qlc_show_designer.audio.structure.allin1_available", lambda: False)
    monkeypatch.setattr("qlc_show_designer.audio.structure.analyze_structure", lambda p: None)
    first = analyze_song(click120, cache_dir=cache_dir)
    monkeypatch.setattr("librosa.beat.beat_track", lambda *a, **k: pytest.fail("recalcul"))
    assert analyze_song(click120, cache_dir=cache_dir) == first


def test_installed_but_failing_allin1_is_not_retried_every_call(click120, tmp_path, monkeypatch):
    cache_dir = tmp_path / "cache"
    calls = []
    monkeypatch.setattr("qlc_show_designer.audio.structure.allin1_available", lambda: True)
    monkeypatch.setattr("qlc_show_designer.audio.structure.analyze_structure", lambda p: calls.append(p) or None)
    first = analyze_song(click120, cache_dir=cache_dir)
    assert len(calls) == 1
    assert analyze_song(click120, cache_dir=cache_dir) == first
    assert len(calls) == 1  # the fallback is cached under its marker


def test_allin1_installed_later_reanalyses(click120, tmp_path, monkeypatch):
    cache_dir = tmp_path / "cache"
    calls = []
    monkeypatch.setattr("qlc_show_designer.audio.structure.allin1_available", lambda: False)
    monkeypatch.setattr("qlc_show_designer.audio.structure.analyze_structure", lambda p: None)
    analyze_song(click120, cache_dir=cache_dir)
    monkeypatch.setattr("qlc_show_designer.audio.structure.allin1_available", lambda: True)
    monkeypatch.setattr("qlc_show_designer.audio.structure.analyze_structure", lambda p: calls.append(p) or None)
    analyze_song(click120, cache_dir=cache_dir)
    assert calls  # the extra went from absent to present: it is tried


def test_cache_write_failure_keeps_analysis(click120, tmp_path, monkeypatch):
    from qlc_show_designer.audio import cache

    def boom(*a, **k):
        raise OSError("disque en lecture seule")

    monkeypatch.setattr(cache, "write_cache", boom)
    result = analyze_song(click120, cache_dir=tmp_path / "c", use_allin1=False)
    assert result.tempo > 0


def test_cache_key_is_versioned(click120, tmp_path):
    from qlc_show_designer.audio.analysis import ANALYSIS_VERSION

    assert ANALYSIS_VERSION == 5
    analyze_song(click120, cache_dir=tmp_path / "cache", use_allin1=False)
    names = [p.name for p in (tmp_path / "cache").iterdir()]
    assert len(names) == 1 and names[0].endswith(f"-v{ANALYSIS_VERSION}-librosa.json")


def test_kicks_on_low_click(kick_and_hat):
    a = analyze_song(kick_and_hat, use_allin1=False)
    assert len(a.kicks) == pytest.approx(len(a.beats) / 2, rel=0.25)


def test_kicks_empty_on_silence(silence3s, silence10s):
    assert analyze_song(silence3s, use_allin1=False).kicks == []
    assert analyze_song(silence10s, use_allin1=False).kicks == []


def test_cache_versioned(click120, tmp_path):
    from qlc_show_designer.audio.analysis import ANALYSIS_VERSION

    analyze_song(click120, cache_dir=tmp_path, use_allin1=False)
    assert any(f"-v{ANALYSIS_VERSION}" in p.name for p in tmp_path.iterdir())
    assert analyze_song(click120, cache_dir=tmp_path, use_allin1=False).version == ANALYSIS_VERSION


def test_default_cache_dir_from_env(click120, tmp_path, monkeypatch):
    target = tmp_path / "elsewhere"
    monkeypatch.setenv("QSD_CACHE_DIR", str(target))
    analyze_song(click120, use_allin1=False)
    assert any(target.iterdir())


def test_default_cache_dir_is_user_library(monkeypatch):
    from pathlib import Path

    from qlc_show_designer.audio import cache

    monkeypatch.delenv("QSD_CACHE_DIR")
    assert cache.default_cache_dir() == Path("~/Library/Caches/qlc-show-designer/analysis").expanduser()


def _song(tmp_sections=None):
    from qlc_show_designer.audio.analysis import SongAnalysis

    secs = tmp_sections or [
        Section(label="intro", start=0.0, end=10.0),
        Section(label="verse", start=10.0, end=20.0),
        Section(label="chorus", start=20.0, end=30.0),
    ]
    return SongAnalysis(
        path="x.wav", duration=30.0, tempo=120.0, beats=[], downbeats=[], sections=secs,
        energy=[], onsets=[], kicks=[], structure_source="librosa",
    )


def test_corrections_keep_contiguity(click120):
    a = analyze_song(click120, use_allin1=False)
    b = apply_corrections(a, [Correction(action="move_start", part=a.sections[1].label, time=5.0)])
    assert b.sections[1].start == 5.0 and b.sections[0].end == 5.0


def test_move_start_pure_and_contiguous():
    a = _song()
    b = apply_corrections(a, [Correction(action="move_start", part="verse", time=12.0)])
    assert [(s.start, s.end) for s in b.sections] == [(0.0, 12.0), (12.0, 20.0), (20.0, 30.0)]
    assert a.sections[0].end == 10.0  # input untouched


def test_move_start_errors():
    a = _song()
    for t in (0.0, 25.0, 31.0):
        with pytest.raises(ValueError, match="verse"):
            apply_corrections(a, [Correction(action="move_start", part="verse", time=t)])
    with pytest.raises(ValueError, match="intro"):  # first part cannot move
        apply_corrections(a, [Correction(action="move_start", part="intro", time=1.0)])
    with pytest.raises(ValueError, match="time"):
        apply_corrections(a, [Correction(action="move_start", part="verse")])


def test_rename():
    b = apply_corrections(_song(), [Correction(action="rename", part="verse", name="couplet")])
    assert [s.label for s in b.sections] == ["intro", "couplet", "chorus"]
    with pytest.raises(ValueError, match="already exists"):
        apply_corrections(_song(), [Correction(action="rename", part="verse", name="intro")])
    with pytest.raises(ValueError, match="name"):
        apply_corrections(_song(), [Correction(action="rename", part="verse")])


def test_merge_with_next():
    b = apply_corrections(_song(), [Correction(action="merge_with_next", part="intro")])
    assert [(s.label, s.start, s.end) for s in b.sections] == [
        ("intro", 0.0, 20.0), ("chorus", 20.0, 30.0)
    ]
    with pytest.raises(ValueError, match="last part"):
        apply_corrections(_song(), [Correction(action="merge_with_next", part="chorus")])


def test_split():
    b = apply_corrections(
        _song(), [Correction(action="split", part="verse", time=15.0, name="bridge")]
    )
    assert [(s.label, s.start, s.end) for s in b.sections] == [
        ("intro", 0.0, 10.0), ("verse", 10.0, 15.0), ("bridge", 15.0, 20.0), ("chorus", 20.0, 30.0)
    ]
    for bad in (10.0, 20.0, 5.0):
        with pytest.raises(ValueError, match="verse"):
            apply_corrections(
                _song(), [Correction(action="split", part="verse", time=bad, name="z")]
            )
    with pytest.raises(ValueError, match="already exists"):
        apply_corrections(
            _song(), [Correction(action="split", part="verse", time=15.0, name="intro")]
        )


def test_unknown_part_lists_available():
    with pytest.raises(ValueError, match=r"nope.*intro, verse, chorus"):
        apply_corrections(_song(), [Correction(action="rename", part="nope", name="a")])


def test_kicks_robust_to_one_loud_kick(kick_one_loud):
    a = analyze_song(kick_one_loud, use_allin1=False)
    assert len(a.kicks) == pytest.approx(len(a.beats) / 2, rel=0.25)


def test_kicks_found_in_quiet_and_loud_halves(kick_quiet_then_loud):
    a = analyze_song(kick_quiet_then_loud, use_allin1=False)
    assert sum(k < 15 for k in a.kicks) >= 4
    assert sum(k >= 15 for k in a.kicks) >= 4
    assert len(a.kicks) == pytest.approx(len(a.beats) / 2, rel=0.35)


def test_kicks_found_when_second_half_is_6db_down(kick_loud_then_quiet):
    a = analyze_song(kick_loud_then_quiet, use_allin1=False)
    assert sum(k < 15 for k in a.kicks) >= 4
    assert sum(k >= 15 for k in a.kicks) >= 4
    assert len(a.kicks) == pytest.approx(len(a.beats) / 2, rel=0.35)


def test_kicks_empty_without_beats(pad10s):
    assert analyze_song(pad10s, use_allin1=False).kicks == []


def test_kicks_on_real_music():
    import librosa

    try:
        path = librosa.example("fishin")
    except Exception as exc:  # noqa: BLE001 - offline: pooch cannot download
        pytest.skip(f"librosa example track unavailable (offline?): {exc}")
    a = analyze_song(path, use_allin1=False)
    assert 0.25 * len(a.beats) <= len(a.kicks) <= 1.1 * len(a.beats)


def _analysis(sections, **kw):
    from qlc_show_designer.audio.analysis import SongAnalysis

    base = dict(path="x.wav", duration=sections[-1][2], tempo=0.0, beats=[], downbeats=[],
                sections=[Section(label=n, start=a, end=b) for n, a, b in sections],
                energy=[], onsets=[], structure_source="allin1")
    base.update(kw)
    return SongAnalysis(**base)


def test_repeated_labels_are_numbered_in_time_order():
    from qlc_show_designer.audio.analysis import unique_labels

    secs = [Section(label=n, start=i, end=i + 1)
            for i, n in enumerate(["intro", "verse", "chorus", "verse", "chorus", "bridge", "chorus"])]
    assert [s.label for s in unique_labels(secs)] == [
        "intro", "verse_1", "chorus_1", "verse_2", "chorus_2", "bridge", "chorus_3"]


def test_labels_unique_after_corrections():
    a = _analysis([("verse_1", 0, 10), ("verse_2", 10, 20), ("chorus", 20, 30)])
    out = apply_corrections(a, [Correction(action="rename", part="verse_2", name="chorus_2")])
    labels = [s.label for s in out.sections]
    assert len(set(labels)) == len(labels)


def test_analysis_labels_unique(click120, monkeypatch):
    sections = [Section(label=n, start=i * 10.0, end=(i + 1) * 10.0) for i, n in enumerate(["verse", "chorus", "verse"])]
    monkeypatch.setattr("qlc_show_designer.audio.structure.allin1_available", lambda: True)
    monkeypatch.setattr("qlc_show_designer.audio.structure.analyze_structure", lambda p: ([0.0, 2.0], sections))
    a = analyze_song(click120)
    assert [s.label for s in a.sections] == ["verse_1", "chorus", "verse_2"]
    from qlc_show_designer.audio.analysis import ANALYSIS_VERSION

    assert ANALYSIS_VERSION == 5


def test_summary_energy_of_beatless_part_comes_from_rms():
    a = _analysis(
        [("intro", 0, 10), ("main", 10, 20)], tempo=120, beats=[10.0 + i * 0.5 for i in range(20)],
        energy=[1.0] * 20, rms=[0.5] * 10 + [1.0] * 10, rms_step=1.0,
    )
    s = summarize_analysis(a, song_id="demo")
    assert "Song id: demo" in s
    assert "- intro 0.00–10.00 s (0:00–0:10): mean energy 0.50" in s
    assert "- main 10.00–20.00 s (0:10–0:20): mean energy 1.00" in s


def test_summary_reports_attacks_and_kicks():
    a = _analysis([("p", 0, 10)], tempo=120, beats=[0.0, 0.5], energy=[0.4, 0.6],
                  onsets=[1.0, 2.0, 3.0, 4.0], kicks=[0.0, 0.5, 20.0])
    line = summarize_analysis(a).splitlines()[-1]
    assert "0.4 attacks/s" in line and "2 kicks" in line


def test_beatless_song_summary_has_energy(pad10s):
    a = analyze_song(pad10s, use_allin1=False)
    assert a.rms and a.rms_step > 0
    line = summarize_analysis(a).splitlines()[-1]
    assert "mean energy 0.00" not in line
