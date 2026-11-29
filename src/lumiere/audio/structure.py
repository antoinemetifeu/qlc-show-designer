"""Optional song structure analysis through All-In-One (extra `structure`)."""

from pathlib import Path

from pydantic import BaseModel


class Section(BaseModel):
    label: str
    start: float
    end: float


def analyze_structure(path: Path) -> tuple[list[float], list[Section]] | None:
    """Return (downbeats, sections) from All-In-One, or None if absent/failing."""
    try:
        import allin1  # lazy: heavy and optional

        result = allin1.analyze(path)
        downbeats = [float(t) for t in result.downbeats]
        raw = [(s.label, float(s.start), float(s.end)) for s in result.segments]
        sections = [
            Section(label=label, start=start, end=end)
            for label, start, end in raw
            if end > start or label not in ("start", "end")
        ]
        sections = [s for s in sections if s.end > s.start]
        if not sections:
            return None
        return downbeats, sections
    except Exception:
        return None
