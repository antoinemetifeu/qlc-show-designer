"""Optional song structure analysis through All-In-One (extra `structure`)."""

import tempfile
from pathlib import Path

from pydantic import BaseModel


class Section(BaseModel):
    label: str
    start: float
    end: float


def allin1_available() -> bool:
    """Cheap probe: is the optional All-In-One package installed? (no heavy import)"""
    import importlib.util

    try:
        return importlib.util.find_spec("allin1_infer") is not None
    except (ImportError, ValueError):
        return False


def analyze_structure(path: Path) -> tuple[list[float], list[Section]] | None:
    """Return (downbeats, sections) from All-In-One, or None if absent/failing."""
    try:
        import allin1_infer  # lazy: heavy and optional
        import librosa
        import soundfile as sf

        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(path)
            if audio.suffix.lower() not in (".wav", ".flac"):
                # allin1_infer only decodes wav/flac without torchcodec.
                y, sr = librosa.load(audio, sr=None, mono=False)
                audio = Path(tmp) / "input.wav"
                sf.write(audio, y.T, sr)
            result = allin1_infer.analyze(
                audio,
                device="cpu",  # demucs fails on MPS (mixed-device tensors)
                demix_dir=Path(tmp) / "demix",
                spec_dir=Path(tmp) / "spec",
                multiprocess=False,
            )
        downbeats = [float(t) for t in result.downbeats]
        sections = [
            Section(label=s.label, start=float(s.start), end=float(s.end))
            for s in result.segments
            if s.end > s.start  # drops zero-length start/end markers
        ]
        if not sections:
            return None
        return downbeats, sections
    except Exception:
        return None
