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
