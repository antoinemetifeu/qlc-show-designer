"""Audio analysis: tempo, beats, downbeats, energy, onsets and song parts."""

from pathlib import Path
from typing import Literal

import librosa
import numpy as np
from pydantic import BaseModel

from lumiere.audio import cache, structure
from lumiere.audio.structure import Section

ANALYSIS_VERSION = 2
"""Bump when the analysis output changes: it is part of the cache key."""

SR = 22050
MIN_DURATION = 5.0


class SongAnalysis(BaseModel):
    path: str
    duration: float
    tempo: float
    beats: list[float]
    downbeats: list[float]
    sections: list[Section]
    energy: list[float]
    onsets: list[float]
    structure_source: Literal["allin1", "librosa"]


def _single_section(duration: float) -> list[Section]:
    return [Section(label="part_1", start=0.0, end=duration)]


def _librosa_sections(
    y: np.ndarray, beat_frames: np.ndarray, beat_times: np.ndarray, duration: float
) -> list[Section]:
    k = int(min(10, max(2, round(duration / 25))))
    if len(beat_frames) < 2 * k:
        return _single_section(duration)
    chroma = librosa.feature.chroma_cqt(y=y, sr=SR)
    sync = librosa.util.sync(chroma, beat_frames, aggregate=np.median)
    bounds = librosa.segment.agglomerative(sync, k)
    starts = np.concatenate([[0.0], beat_times])
    times = sorted({float(starts[min(b, len(starts) - 1)]) for b in bounds} - {0.0})
    edges = [0.0] + [t for t in times if 0.0 < t < duration] + [duration]
    return [
        Section(label=f"part_{i + 1}", start=a, end=b)
        for i, (a, b) in enumerate(zip(edges, edges[1:]))
    ]


def _fit_sections(sections: list[Section], duration: float) -> list[Section]:
    """Make sections contiguous from 0 to duration."""
    sections = sorted(sections, key=lambda s: s.start)
    out: list[Section] = []
    for i, s in enumerate(sections):
        start = 0.0 if i == 0 else out[-1].end
        end = duration if i == len(sections) - 1 else s.end
        out.append(Section(label=s.label, start=start, end=end))
    return out


def _compute(path: Path, use_allin1: bool) -> SongAnalysis:
    y, _ = librosa.load(path, sr=SR, mono=True)
    duration = float(len(y) / SR)
    base = {"path": str(path), "duration": duration}
    if duration < MIN_DURATION:
        return SongAnalysis(
            **base, tempo=0.0, beats=[], downbeats=[], sections=_single_section(duration),
            energy=[], onsets=[], structure_source="librosa",
        )

    tempo, beat_frames = librosa.beat.beat_track(y=y, sr=SR, units="frames")
    beat_frames = np.asarray(beat_frames, dtype=int)
    if len(beat_frames) == 0:
        return SongAnalysis(
            **base, tempo=0.0, beats=[], downbeats=[], sections=_single_section(duration),
            energy=[], onsets=[], structure_source="librosa",
        )
    tempo = float(np.atleast_1d(tempo)[0])
    beat_times = librosa.frames_to_time(beat_frames, sr=SR)
    if len(beat_times) >= 4:
        # beat_track's tempo is quantised by its tempo grid; the mean beat
        # interval over the whole song is far more accurate.
        tempo = float(60.0 * (len(beat_times) - 1) / (beat_times[-1] - beat_times[0]))

    rms = librosa.feature.rms(y=y)[0]
    per_beat = [
        float(seg.mean()) if seg.size else 0.0
        for seg in np.split(rms, np.clip(beat_frames, 0, len(rms)))[1:]
    ]
    # np.split yields len(beats)+1 chunks; chunk i (i>=1) starts at beat i-1.
    peak = max(per_beat) if per_beat else 0.0
    energy = [v / peak if peak > 0 else 0.0 for v in per_beat]

    onsets = librosa.onset.onset_detect(y=y, sr=SR, units="time")

    downbeats = [float(t) for t in beat_times[::4]]
    sections = None
    source: Literal["allin1", "librosa"] = "librosa"
    if use_allin1:
        found = structure.analyze_structure(path)
        if found is not None:
            downbeats, sections = found[0], _fit_sections(found[1], duration)
            source = "allin1"
    if sections is None:
        sections = _librosa_sections(y, beat_frames, beat_times, duration)

    return SongAnalysis(
        **base,
        tempo=tempo,
        beats=[float(t) for t in beat_times],
        downbeats=downbeats,
        sections=sections,
        energy=energy,
        onsets=[float(t) for t in onsets],
        structure_source=source,
    )


def analyze_song(
    path: Path, cache_dir: Path | None = None, use_allin1: bool = True
) -> SongAnalysis:
    path = Path(path)
    cache_dir = cache_dir if cache_dir is not None else cache.DEFAULT_CACHE_DIR
    sha = f"{cache.file_sha256(path)}-v{ANALYSIS_VERSION}"
    # Entries under the plain key are always All-In-One results; librosa-only
    # results (requested or fallback) live under "-librosa" so that a later
    # All-In-One success is never masked by a stale fallback.
    read_key = sha if use_allin1 else f"{sha}-librosa"
    read_keys = [read_key]
    if use_allin1 and not structure.allin1_available():
        # Base install: the fallback is the only possible result, so its cache is valid.
        read_keys.append(f"{sha}-librosa")
    for key in read_keys:
        cached = cache.read_cache(cache_dir, key)
        if cached is None:
            continue
        try:
            return SongAnalysis.model_validate_json(cached)
        except ValueError:
            continue
    analysis = _compute(path, use_allin1)
    out_key = sha if analysis.structure_source == "allin1" else f"{sha}-librosa"
    try:
        cache.write_cache(cache_dir, out_key, analysis.model_dump_json())
    except OSError:
        pass  # a failing cache must never discard a finished analysis
    return analysis


def _mmss(t: float) -> str:
    m, s = divmod(int(round(t)), 60)
    return f"{m}:{s:02d}"


def summarize_analysis(a: SongAnalysis) -> str:
    lines = [f"Tempo: {a.tempo:.0f} BPM, length {_mmss(a.duration)}, {len(a.beats)} beats."]
    lines.append(f"Parts ({a.structure_source}):")
    for s in a.sections:
        in_section = [
            e for e, b in zip(a.energy, a.beats) if s.start <= b < s.end
        ]
        avg = float(np.mean(in_section)) if in_section else 0.0
        lines.append(f"- {s.label} {_mmss(s.start)}–{_mmss(s.end)}: mean energy {avg:.2f}")
    return "\n".join(lines)
