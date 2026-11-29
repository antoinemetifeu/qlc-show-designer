import shutil
from pathlib import Path

import pytest

from lumiere.rig.library import FixtureLibrary

DATA = Path(__file__).parent / "data"


@pytest.fixture
def data() -> Path:
    return DATA


@pytest.fixture
def library() -> FixtureLibrary:
    return FixtureLibrary([DATA])


@pytest.fixture
def rig_in_accented_dir(tmp_path: Path) -> Path:
    target = tmp_path / "Été avec espaces" / "rig_simple.qxw"
    target.parent.mkdir()
    shutil.copy(DATA / "rig_simple.qxw", target)
    return target
