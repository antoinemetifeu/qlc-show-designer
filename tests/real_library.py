"""Skip guard: is the real QLC+ fixture library reachable (installed, or via QSD_FIXTURE_DIRS)?"""

from pathlib import Path

from qlc_show_designer.rig.library import FixtureLibrary, default_fixture_dirs


def real_library_dir() -> Path | None:
    """First configured fixture folder, or None."""
    return next((d for d in default_fixture_dirs() if d.is_dir()), None)


def have_real_library() -> bool:
    return FixtureLibrary().find("Cameo", "Auro Spot 200") is not None
