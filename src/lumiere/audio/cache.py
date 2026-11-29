"""Disk cache for song analyses, keyed by the sha256 of the audio file."""

import hashlib
from pathlib import Path

DEFAULT_CACHE_DIR = Path(".lumiere") / "cache" / "analysis"


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def cache_file(cache_dir: Path, key: str) -> Path:
    return cache_dir / f"{key}.json"


def read_cache(cache_dir: Path, key: str) -> str | None:
    try:
        return cache_file(cache_dir, key).read_text(encoding="utf-8")
    except OSError:
        return None


def write_cache(cache_dir: Path, key: str, text: str) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file(cache_dir, key).write_text(text, encoding="utf-8")
