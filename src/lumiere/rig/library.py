"""Bibliothèque de définitions de projecteurs (.qxf), indexée paresseusement."""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from lumiere.rig.fixture_def import FixtureDef, parse_fixture_def


def default_fixture_dirs() -> list[Path]:
    """Dossiers usuels de QLC+ (ceux qui n'existent pas sont ignorés à l'indexation)."""
    home = Path.home()
    if sys.platform == "darwin":
        return [
            home / "Library/Application Support/QLC+/Fixtures",
            Path("/Applications/QLC+.app/Contents/Resources/Fixtures"),
        ]
    if sys.platform == "win32":
        return [
            home / "QLC+/Fixtures",
            Path("C:/QLC+5/Fixtures"),
            Path("C:/QLC+/Fixtures"),
        ]
    return [
        home / ".qlcplus/fixtures",
        Path("/usr/share/qlcplus/fixtures"),
        Path("/usr/local/share/qlcplus/fixtures"),
    ]


def _read_ids(path: Path) -> tuple[str, str] | None:
    """Lit uniquement Manufacturer et Model, sans analyser tout le fichier."""
    manufacturer = model = ""
    try:
        for _, el in ET.iterparse(path):
            tag = el.tag.rpartition("}")[2]
            if tag == "Manufacturer":
                manufacturer = (el.text or "").strip()
            elif tag == "Model":
                model = (el.text or "").strip()
            if manufacturer and model:
                return manufacturer, model
    except (ET.ParseError, OSError):
        return None
    return None


class FixtureLibrary:
    def __init__(self, dirs: list[Path] | None = None) -> None:
        self._dirs = list(dirs) if dirs is not None else default_fixture_dirs()
        self._index: dict[tuple[str, str], Path] | None = None

    def _build_index(self) -> dict[tuple[str, str], Path]:
        index: dict[tuple[str, str], Path] = {}
        for d in self._dirs:
            if not d.is_dir():
                continue
            for path in sorted(d.rglob("*.qxf")):
                ids = _read_ids(path)
                if ids:
                    index.setdefault(ids, path)
        return index

    def find(self, manufacturer: str, model: str) -> FixtureDef | None:
        if self._index is None:
            self._index = self._build_index()
        path = self._index.get((manufacturer, model))
        if path is None:
            key = (manufacturer.casefold(), model.casefold())
            path = next(
                (p for (m, mo), p in self._index.items() if (m.casefold(), mo.casefold()) == key),
                None,
            )
        if path is None:
            return None
        try:
            return parse_fixture_def(path)
        except (ET.ParseError, OSError):
            return None


__all__ = ["FixtureLibrary", "default_fixture_dirs"]
