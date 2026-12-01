"""Audio analysis: tempo, beats, downbeats, energy, onsets and song parts."""

from collections import Counter
from pathlib import Path
from typing import Literal

import librosa
import numpy as np
from scipy.ndimage import maximum_filter1d, uniform_filter1d
from pydantic import BaseModel

from qlc_show_designer.audio import cache, structure
from qlc_show_designer.audio.structure import Section

ANALYSIS_VERSION = 5
"""Bump when the analysis output changes: it is part of the cache key."""

SR = 22050
MIN_DURATION = 5.0
RMS_BLOCK = 4
"""RMS frames averaged into one stored value (hop 512 at 22050 Hz: about 0.09 s)."""


class SongAnalysis(BaseModel):
    path: str
    duration: float
    tempo: float
    beats: list[float]
    downbeats: list[float]
    sections: list[Section]
    energy: list[float]
    onsets: list[float]
    kicks: list[float] = []
    rms: list[float] = []
    """Loudness curve, normalised like `energy`; `rms[i]` covers `i * rms_step` onwards."""
    rms_step: float = 0.0
    version: int = ANALYSIS_VERSION
    structure_source: Literal["allin1", "librosa"]


def unique_labels(sections: list[Section]) -> list[Section]:
    """Number every occurrence of a repeated label in time order (verse_1, verse_2, ...)."""
    ordered = sorted(sections, key=lambda s: s.start)
    total = Counter(s.label for s in ordered)
    seen: Counter[str] = Counter()
    out = []
    for s in ordered:
        seen[s.label] += 1
        label = f"{s.label}_{seen[s.label]}" if total[s.label] > 1 else s.label
        out.append(Section(label=label, start=s.start, end=s.end))
    return out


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


_KICK_WINDOW = 170  # frames (hop 512 at 22050 Hz): about 4 s
KICK_BEAT_TOLERANCE = 0.07
"""Seconds: a low-band onset counts as a kick only this close to a detected beat."""


def _detect_kicks(y: np.ndarray, beat_times: np.ndarray) -> list[float]:
    """Low-band onsets (mel spectrogram capped at 150 Hz) that fall on a beat.

    The envelope is scaled by its local maximum (about 4 s window, floored at 5% of
    the 99th percentile so near-silence is not amplified): one loud hit or a quiet
    passage does not set the scale for the whole song. Keeping only onsets within
    KICK_BEAT_TOLERANCE of a beat rejects hi-hat and bass leakage. No beats, no kicks.
    """
    if len(beat_times) == 0:
        return []
    try:
        env = librosa.onset.onset_strength(y=y, sr=SR, n_fft=4096, n_mels=8, fmax=150)
        scale = float(np.percentile(env, 99)) if env.size else 0.0
        if scale <= 0:
            return []
        local = uniform_filter1d(maximum_filter1d(env, _KICK_WINDOW), _KICK_WINDOW // 2)
        times = librosa.onset.onset_detect(
            onset_envelope=env / np.maximum(local, 0.05 * scale),
            sr=SR, units="time", backtrack=False, delta=0.3, normalize=False,
        )
    except (librosa.util.exceptions.ParameterError, ValueError):
        return []  # too short / degenerate audio: no kicks
    return [
        float(t) for t in times if np.abs(beat_times - t).min() <= KICK_BEAT_TOLERANCE
    ]


def _rms_curve(y: np.ndarray, peak: float | None) -> tuple[list[float], float]:
    """Block-averaged RMS divided by `peak` (the largest block when None), and its step in s."""
    frames = librosa.feature.rms(y=y)[0]
    n = len(frames) // RMS_BLOCK * RMS_BLOCK
    if n == 0:
        return [], 0.0
    blocks = frames[:n].reshape(-1, RMS_BLOCK).mean(axis=1)
    top = peak if peak else float(blocks.max())
    values = [float(min(1.0, v / top)) if top > 0 else 0.0 for v in blocks]
    return values, RMS_BLOCK * 512 / SR


def _compute(path: Path, use_allin1: bool) -> SongAnalysis:
    y, _ = librosa.load(path, sr=SR, mono=True)
    duration = float(len(y) / SR)
    base = {"path": str(path), "duration": duration}
    if duration < MIN_DURATION:
        return SongAnalysis(
            **base, tempo=0.0, beats=[], downbeats=[], sections=_single_section(duration),
            energy=[], onsets=[], kicks=[], structure_source="librosa",
        )

    tempo, beat_frames = librosa.beat.beat_track(y=y, sr=SR, units="frames")
    beat_frames = np.asarray(beat_frames, dtype=int)
    if len(beat_frames) == 0:
        rms_values, rms_step = _rms_curve(y, None)
        return SongAnalysis(
            **base, tempo=0.0, beats=[], downbeats=[], sections=_single_section(duration),
            energy=[], onsets=[], kicks=[], rms=rms_values, rms_step=rms_step,
            structure_source="librosa",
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
    rms_values, rms_step = _rms_curve(y, peak)

    onsets = librosa.onset.onset_detect(y=y, sr=SR, units="time")

    kicks = _detect_kicks(y, beat_times)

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

    sections = unique_labels(sections)
    return SongAnalysis(
        **base,
        tempo=tempo,
        beats=[float(t) for t in beat_times],
        downbeats=downbeats,
        sections=sections,
        energy=energy,
        onsets=[float(t) for t in onsets],
        kicks=kicks,
        rms=rms_values,
        rms_step=rms_step,
        structure_source=source,
    )


def analyze_song(
    path: Path, cache_dir: Path | None = None, use_allin1: bool = True
) -> SongAnalysis:
    path = Path(path)
    cache_dir = cache_dir if cache_dir is not None else cache.default_cache_dir()
    sha = f"{cache.file_sha256(path)}-v{ANALYSIS_VERSION}"
    # Entries under the plain key are always All-In-One results; librosa-only
    # results (requested or fallback) live under "-librosa" so that a later
    # All-In-One success is never masked by a stale fallback.
    read_key = sha if use_allin1 else f"{sha}-librosa"
    read_keys = [read_key]
    installed = structure.allin1_available()
    if use_allin1 and not installed:
        # Base install: the fallback is the only possible result, so its cache is valid.
        read_keys.append(f"{sha}-librosa")
    elif use_allin1:
        # All-In-One is installed but failed on this file before: do not retry it until the next ANALYSIS_VERSION.
        read_keys.append(f"{sha}-allin1-failed")
    for key in read_keys:
        cached = cache.read_cache(cache_dir, key)
        if cached is None:
            continue
        try:
            return SongAnalysis.model_validate_json(cached)
        except ValueError:
            continue
    analysis = _compute(path, use_allin1)
    if analysis.structure_source == "allin1":
        out_key = sha
    elif use_allin1 and installed:
        out_key = f"{sha}-allin1-failed"  # fallback result, marked so it is not retried on every call
    else:
        out_key = f"{sha}-librosa"
    try:
        cache.write_cache(cache_dir, out_key, analysis.model_dump_json())
    except OSError:
        pass  # a failing cache must never discard a finished analysis
    return analysis


class Correction(BaseModel):
    action: Literal["move_start", "rename", "merge_with_next", "split"]
    part: str
    time: float | None = None
    name: str | None = None


def _index_of(sections: list[Section], part: str) -> int:
    for i, s in enumerate(sections):
        if s.label == part:
            return i
    available = ", ".join(s.label for s in sections)
    raise ValueError(f"Unknown part '{part}'. Available parts: {available}.")


def _require(value, what: str, c: Correction):
    if value is None:
        raise ValueError(f"Action '{c.action}' on part '{c.part}' requires '{what}'.")
    return value


def _check_unique(sections: list[Section], name: str, part: str) -> None:
    if any(s.label == name for s in sections):
        available = ", ".join(s.label for s in sections)
        raise ValueError(
            f"Cannot use name '{name}' for part '{part}': it already exists. "
            f"Available parts: {available}."
        )


def _apply_one(sections: list[Section], c: Correction) -> list[Section]:
    i = _index_of(sections, c.part)
    cur = sections[i]
    available = ", ".join(s.label for s in sections)
    out = list(sections)
    if c.action == "move_start":
        t = _require(c.time, "time", c)
        if i == 0:
            raise ValueError(
                f"Part '{c.part}' is the first part and always starts at 0. "
                f"Available parts: {available}."
            )
        prev = sections[i - 1]
        if not prev.start < t < cur.end:
            raise ValueError(
                f"Cannot move the start of '{c.part}' to {t}: it must stay between "
                f"{prev.start} and {cur.end} so no part becomes empty. "
                f"Available parts: {available}."
            )
        out[i - 1] = Section(label=prev.label, start=prev.start, end=t)
        out[i] = Section(label=cur.label, start=t, end=cur.end)
    elif c.action == "rename":
        name = _require(c.name, "name", c)
        if name != c.part:
            _check_unique(sections, name, c.part)
        out[i] = Section(label=name, start=cur.start, end=cur.end)
    elif c.action == "merge_with_next":
        if i == len(sections) - 1:
            raise ValueError(
                f"Part '{c.part}' is the last part: nothing to merge with. "
                f"Available parts: {available}."
            )
        nxt = sections[i + 1]
        out[i : i + 2] = [Section(label=cur.label, start=cur.start, end=nxt.end)]
    else:  # split
        t = _require(c.time, "time", c)
        name = _require(c.name, "name", c)
        if not cur.start < t < cur.end:
            raise ValueError(
                f"Cannot split '{c.part}' at {t}: it must fall inside "
                f"{cur.start}-{cur.end}. Available parts: {available}."
            )
        _check_unique(sections, name, c.part)
        out[i : i + 1] = [
            Section(label=cur.label, start=cur.start, end=t),
            Section(label=name, start=t, end=cur.end),
        ]
    return out


def apply_corrections(a: SongAnalysis, corrections: list[Correction]) -> SongAnalysis:
    """Return a new analysis with the user's structure corrections applied in order."""
    sections = [s.model_copy() for s in a.sections]
    for c in corrections:
        sections = _apply_one(sections, c)
    return a.model_copy(update={"sections": unique_labels(sections)})


def _mmss(t: float) -> str:
    m, s = divmod(int(round(t)), 60)
    return f"{m}:{s:02d}"


def _seconds(t: float) -> str:
    return f"{t:.2f}"


def _part_energy(a: SongAnalysis, s: Section) -> float:
    in_section = [e for e, b in zip(a.energy, a.beats) if s.start <= b < s.end]
    if in_section:
        return float(np.mean(in_section))
    if a.rms_step <= 0:
        return 0.0
    lo = int(s.start / a.rms_step)
    hi = max(lo + 1, int(np.ceil(s.end / a.rms_step)))
    window = a.rms[lo:hi]
    return float(np.mean(window)) if window else 0.0


def summarize_analysis(a: SongAnalysis, song_id: str | None = None) -> str:
    lines = []
    if song_id:
        lines.append(f"Song id: {song_id}")
    lines.append(f"Tempo: {a.tempo:.0f} BPM, length {_mmss(a.duration)} ({a.duration:.2f} s), {len(a.beats)} beats.")
    lines.append("Part times are in seconds: use them exactly for `start-end` range keys.")
    lines.append(f"Parts ({a.structure_source}):")
    for s in a.sections:
        attacks = sum(s.start <= t < s.end for t in a.onsets)
        kicks = sum(s.start <= t < s.end for t in a.kicks)
        density = attacks / (s.end - s.start) if s.end > s.start else 0.0
        lines.append(
            f"- {s.label} {_seconds(s.start)}–{_seconds(s.end)} s ({_mmss(s.start)}–{_mmss(s.end)}): mean energy {_part_energy(a, s):.2f}, "
            f"{density:.1f} attacks/s, {kicks} {'kick' if kicks == 1 else 'kicks'}"
        )
    return "\n".join(lines)
