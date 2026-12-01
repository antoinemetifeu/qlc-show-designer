from pathlib import Path

from qlc_show_designer.project import Companion


def test_companion_paths_and_lazy_creation(tmp_path: Path):
    c = Companion(tmp_path / "show.qxw")
    assert c.dir == tmp_path / "show.showdesigner"
    assert not c.dir.exists()
    assert c.plan_path.name == "plan.yaml"
    assert c.manifest_path.name == "manifest.json"
    assert c.positions_path.name == "positions.yaml"
    assert c.corrections_path("a").parent.name == "corrections"
    c.write_text(c.corrections_path("a"), "{}")
    assert c.corrections_path("a").read_text() == "{}"
