"""Library of fixture definitions (.qxf), indexed lazily."""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from pathlib import Path

from qlc_show_designer.rig.fixture_def import FixtureDef, parse_fixture_def


def default_fixture_dirs() -> list[Path]:
    """Definition folders: QSD_FIXTURE_DIRS (separated by os.pathsep), otherwise QLC+'s own folders.

    Defaults cover macOS (app bundle and user folder), Linux (/usr/share/qlcplus, ~/.qlcplus) and
    Windows (C:\\QLC+\\Fixtures and %LOCALAPPDATA%\\QLC+\\Fixtures).
    """
    override = os.environ.get("QSD_FIXTURE_DIRS", "")
    if override.strip():
        return [Path(p).expanduser() for p in override.split(os.pathsep) if p.strip()]
    apps = sorted(Path("/Applications").glob("QLC+*.app"))
    dirs = [a / "Contents/Resources/Fixtures" for a in apps]
    dirs.append(Path.home() / "Library/Application Support/QLC+/Fixtures")
    dirs += [Path("/usr/share/qlcplus/fixtures"), Path.home() / ".qlcplus/fixtures"]
    dirs.append(Path("C:\\QLC+\\Fixtures"))
    local = os.environ.get("LOCALAPPDATA", "").strip()
    if local:
        dirs.append(Path(local) / "QLC+" / "Fixtures")
    return dirs


def _read_ids(path: Path) -> tuple[str, str] | None:
    """Read only Manufacturer and Model, without parsing the whole file."""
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

    @property
    def dirs(self) -> list[Path]:
        return list(self._dirs)

    def searched_text(self) -> str:
        """Folders searched, for messages when definitions are missing."""
        return "; ".join(str(d) for d in self._dirs) or "none"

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
        except (ET.ParseError, OSError, ValueError):
            return None


__all__ = ["FixtureLibrary", "default_fixture_dirs"]
