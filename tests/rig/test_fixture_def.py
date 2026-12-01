from qlc_show_designer.rig.fixture_def import parse_fixture_def
from qlc_show_designer.rig.library import FixtureLibrary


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
    import os

    from qlc_show_designer.rig.library import default_fixture_dirs

    monkeypatch.setenv("QSD_FIXTURE_DIRS", f"{tmp_path}{os.pathsep}{tmp_path / 'b'}")
    assert default_fixture_dirs() == [tmp_path, tmp_path / "b"]


def test_default_dirs_without_env(monkeypatch):
    from qlc_show_designer.rig.library import default_fixture_dirs

    monkeypatch.delenv("QSD_FIXTURE_DIRS", raising=False)
    dirs = default_fixture_dirs()
    assert any(d.parts[-2:] == ("QLC+", "Fixtures") for d in dirs)


def test_library_default_uses_env(monkeypatch, data):
    monkeypatch.setenv("QSD_FIXTURE_DIRS", str(data))
    assert FixtureLibrary().find("Generic", "Generic RGB") is not None


def test_malformed_qxf_is_not_fatal(data, tmp_path, rig_in_accented_dir):
    from qlc_show_designer.rig.model import build_rig

    text = (data / "Generic-Generic-RGB.qxf").read_text()
    assert 'Number="0"' in text
    (tmp_path / "bad.qxf").write_text(text.replace('Number="0"', 'Number="x"', 1))
    lib = FixtureLibrary([tmp_path])
    assert lib.find("Generic", "Generic RGB") is None
    rig = build_rig(rig_in_accented_dir, lib)
    assert rig.fixtures[0].capabilities == {"unknown"}
    assert any("definition not found" in w for w in rig.warnings)


def test_fixture_dirs_use_os_pathsep_and_platform_defaults(monkeypatch, tmp_path):
    import os

    from qlc_show_designer.rig.library import default_fixture_dirs

    monkeypatch.setenv("QSD_FIXTURE_DIRS", os.pathsep.join([str(tmp_path / "a"), str(tmp_path / "b")]))
    assert default_fixture_dirs() == [tmp_path / "a", tmp_path / "b"]
    monkeypatch.delenv("QSD_FIXTURE_DIRS")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    dirs = {str(d) for d in default_fixture_dirs()}
    assert "/usr/share/qlcplus/fixtures" in dirs
    assert str(tmp_path / "local" / "QLC+" / "Fixtures") in dirs
    assert any(d.endswith(".qlcplus/fixtures") for d in dirs)
