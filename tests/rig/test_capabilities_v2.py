from qlc_show_designer.rig.fixture_def import parse_fixture_def


def test_cmy_not_dimmer(qxf):
    fd = parse_fixture_def(qxf / "Test-CMY.qxf")
    assert [c.kind for c in fd.modes["CMY"]] == ["cyan", "magenta", "yellow", "dimmer"]


def test_wheel_slots_and_strobe_hz(qxf):
    fd = parse_fixture_def(qxf / "Test-WheelStrobe.qxf")
    wheel = next(c for c in fd.modes["8ch"] if c.kind == "color_wheel")
    assert ("#ff0000", 10, 19) in [(c.res1.lower(), c.min, c.max) for c in wheel.capabilities]
    strobe = next(c for c in fd.modes["8ch"] if c.kind == "strobe")
    assert any(c.preset == "StrobeFreqRange" and c.res2 == "20" for c in strobe.capabilities)
    assert fd.pan_max == 540 and fd.tilt_max == 270


def test_rock_rig_positions_and_caps(rock_rig):
    lyre = rock_rig.fixtures[8]
    assert lyre.position_mm == (2000, 5000, 1600)
    assert {"pan_tilt", "color_wheel", "strobe_hz"} <= lyre.capabilities
    assert lyre.definition is not None and lyre.definition.tilt_max == 235


def test_cmy_capability_and_wheel_without_slots(qxf, tmp_path):
    from qlc_show_designer.rig.library import FixtureLibrary
    from qlc_show_designer.rig.model import build_rig

    qxw = tmp_path / "p.qxw"
    qxw.write_text(
        "<Workspace><Engine>"
        "<Fixture><Manufacturer>Test</Manufacturer><Model>Test CMY</Model><Mode>CMY</Mode>"
        "<ID>0</ID><Universe>0</Universe><Address>0</Address><Channels>4</Channels></Fixture>"
        "<Monitor><FxItem ID=\"0\" XPos=\"1\" YPos=\"2\" ZPos=\"3\"/></Monitor>"
        "</Engine></Workspace>"
    )
    rig = build_rig(qxw, FixtureLibrary([qxf]))
    assert rig.fixtures[0].capabilities == {"cmy", "dimmer"}
    assert rig.fixtures[0].position_mm == (1, 2, 3)
