import numpy as np
import pytest

from lumiere.audio.analysis import analyze_song, summarize_analysis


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
    monkeypatch.setattr("lumiere.audio.structure.analyze_structure", lambda p: None)
    a = analyze_song(click120, cache_dir=tmp_path / "cache")
    assert a.structure_source == "librosa"


def test_summary_fr(click120):
    s = summarize_analysis(analyze_song(click120, use_allin1=False))
    assert "120" in s and "BPM" in s and "partie_1" in s


def test_pink_noise_contiguous_sections(pink20s):
    a = analyze_song(pink20s, use_allin1=False)
    assert a.sections[0].start == 0 and a.sections[-1].end == pytest.approx(a.duration)
    assert all(0.0 <= e <= 1.0 for e in a.energy)
