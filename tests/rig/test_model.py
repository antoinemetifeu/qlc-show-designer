from lumiere.rig.model import Group, build_rig, summarize_rig


def test_build_rig(rig_in_accented_dir, library):
    rig = build_rig(rig_in_accented_dir, library)
    assert rig.fixtures[0].capabilities == {"rgb", "dimmer"}
    assert {"pan_tilt", "strobe", "gobo", "color_wheel", "dimmer"} <= rig.fixtures[4].capabilities
    assert rig.fixtures[6].capabilities == {"unknown"}
    assert any("Acme Ghost" in w for w in rig.warnings)
    assert rig.groups == [Group(id=0, name="Contres", fixture_ids=[0, 1, 2, 3])]
    assert rig.fixtures[5].address == 25 and rig.fixtures[5].universe == 0


def test_summary_is_one_based(rig_in_accented_dir, library):
    rig = build_rig(rig_in_accented_dir, library)
    f = rig.fixtures[5]
    assert f"universe {f.universe + 1} address {f.address + 1}" in summarize_rig(rig)


def test_group_fixture_ids_unique_in_order(tmp_path, library):
    qxw = tmp_path / "p.qxw"
    qxw.write_text(
        '<Workspace><Engine><FixtureGroup ID="3"><Name>G</Name>'
        '<Head X="0" Y="0" Fixture="2">0</Head><Head X="1" Y="0" Fixture="1">0</Head>'
        '<Head X="2" Y="0" Fixture="2">1</Head></FixtureGroup></Engine></Workspace>'
    )
    rig = build_rig(qxw, library)
    assert rig.groups == [Group(id=3, name="G", fixture_ids=[2, 1])]


def test_summary_english(rig_in_accented_dir, library):
    s = summarize_rig(build_rig(rig_in_accented_dir, library))
    assert s.startswith("Rig: 7 fixture(s), 1 group(s).")
    assert "Contres" in s and "Warnings:" in s
    assert "- #0 Contre 1 — " in s and ", universe 1 address 41: unknown" in s
    assert "definition not found for Acme Ghost (fixture 6" in s
