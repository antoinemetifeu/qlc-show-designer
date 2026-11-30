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


def test_summary_english(click120):
    s = summarize_analysis(analyze_song(click120, use_allin1=False))
    assert s.startswith("Tempo: 120 BPM, length ") and "Parts (librosa):" in s
    assert "- part_1 0:00–" in s and ": mean energy " in s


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
    from lumiere.audio import cache
    from lumiere.audio.structure import Section

    cache_dir = tmp_path / "cache"
    monkeypatch.setattr("lumiere.audio.structure.allin1_available", lambda: True)
    monkeypatch.setattr("lumiere.audio.structure.analyze_structure", lambda p: None)
    assert analyze_song(click120, cache_dir=cache_dir).structure_source == "librosa"
    assert cache.read_cache(cache_dir, cache.file_sha256(click120)) is None

    fake = ([0.0, 2.0], [Section(label="intro", start=0.0, end=10.0),
                         Section(label="verse", start=10.0, end=20.0)])
    monkeypatch.setattr("lumiere.audio.structure.analyze_structure", lambda p: fake)
    a = analyze_song(click120, cache_dir=cache_dir)
    assert a.structure_source == "allin1"
    assert a.sections[0].start == 0 and a.sections[-1].end == pytest.approx(a.duration)
    assert analyze_song(click120, cache_dir=cache_dir).structure_source == "allin1"


def test_default_cache_hit_when_allin1_not_installed(click120, tmp_path, monkeypatch):
    cache_dir = tmp_path / "cache"
    monkeypatch.setattr("lumiere.audio.structure.allin1_available", lambda: False)
    monkeypatch.setattr("lumiere.audio.structure.analyze_structure", lambda p: None)
    first = analyze_song(click120, cache_dir=cache_dir)
    monkeypatch.setattr("librosa.beat.beat_track", lambda *a, **k: pytest.fail("recalcul"))
    assert analyze_song(click120, cache_dir=cache_dir) == first


def test_installed_but_failing_allin1_recomputes(click120, tmp_path, monkeypatch):
    cache_dir = tmp_path / "cache"
    monkeypatch.setattr("lumiere.audio.structure.allin1_available", lambda: True)
    monkeypatch.setattr("lumiere.audio.structure.analyze_structure", lambda p: None)
    analyze_song(click120, cache_dir=cache_dir)
    calls = []
    monkeypatch.setattr(
        "lumiere.audio.structure.analyze_structure", lambda p: calls.append(p) or None
    )
    analyze_song(click120, cache_dir=cache_dir)
    assert calls  # All-In-One was tried again, not masked by the cached fallback


def test_cache_write_failure_keeps_analysis(click120, tmp_path, monkeypatch):
    from lumiere.audio import cache

    def boom(*a, **k):
        raise OSError("disque en lecture seule")

    monkeypatch.setattr(cache, "write_cache", boom)
    result = analyze_song(click120, cache_dir=tmp_path / "c", use_allin1=False)
    assert result.tempo > 0


def test_cache_key_is_versioned(click120, tmp_path):
    from lumiere.audio.analysis import ANALYSIS_VERSION

    assert ANALYSIS_VERSION == 2
    analyze_song(click120, cache_dir=tmp_path / "cache", use_allin1=False)
    names = [p.name for p in (tmp_path / "cache").iterdir()]
    assert len(names) == 1 and names[0].endswith("-v2-librosa.json")
