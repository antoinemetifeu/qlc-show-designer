from lumiere.rig.fixture_def import parse_fixture_def
from lumiere.rig.library import FixtureLibrary


def test_generic_rgb_modes(data):
    fd = parse_fixture_def(data / "Generic-Generic-RGB.qxf")
    assert fd.manufacturer == "Generic" and fd.model == "Generic RGB"
    assert [c.kind for c in fd.modes["RGB Dimmer"]] == ["red", "green", "blue", "dimmer"]
    assert [c.kind for c in fd.modes["Dimmer RGB"]] == ["dimmer", "red", "green", "blue"]


def test_moving_head_group_style(data):
    fd = parse_fixture_def(data / "Test-MovingHead.qxf")
    kinds = [c.kind for c in fd.modes["9ch"]]
    assert kinds == ["pan", "pan_fine", "tilt", "tilt_fine", "speed", "dimmer", "strobe", "color_wheel", "gobo"]


def test_library_find_exact_and_case_insensitive(data):
    lib = FixtureLibrary([data])
    assert lib.find("Generic", "Generic RGB").model == "Generic RGB"
    assert lib.find("generic", "generic rgb").model == "Generic RGB"
    assert lib.find("Acme", "Acme Ghost") is None


def test_library_ignores_missing_dir(tmp_path):
    assert FixtureLibrary([tmp_path / "nope"]).find("a", "b") is None


def test_default_dirs_env_override(monkeypatch, tmp_path):
    from lumiere.rig.library import default_fixture_dirs

    monkeypatch.setenv("LUMIERE_FIXTURE_DIRS", f"{tmp_path}:{tmp_path / 'b'}")
    assert default_fixture_dirs() == [tmp_path, tmp_path / "b"]


def test_default_dirs_without_env(monkeypatch):
    from lumiere.rig.library import default_fixture_dirs

    monkeypatch.delenv("LUMIERE_FIXTURE_DIRS", raising=False)
    dirs = default_fixture_dirs()
    assert dirs[-1].parts[-2:] == ("QLC+", "Fixtures")
    assert all(d.name == "Fixtures" for d in dirs)


def test_library_default_uses_env(monkeypatch, data):
    monkeypatch.setenv("LUMIERE_FIXTURE_DIRS", str(data))
    assert FixtureLibrary().find("Generic", "Generic RGB") is not None
