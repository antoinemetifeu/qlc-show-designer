import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from qlc_show_designer.qlc.functions import (
    ChaserStep, EfxFixture, add_chaser, add_efx, add_fixture_group, add_scene,
)
from qlc_show_designer.qlc.workspace import Workspace, q

ROOT = Path(__file__).parent.parent.parent


def shape(el: ET.Element):
    return (el.tag, frozenset(el.attrib) - {"Path"}, [shape(c) for c in el])


def tags(el: ET.Element):
    return [c.tag for c in el]


@pytest.fixture
def ws(data) -> Workspace:
    return Workspace.load(data / "reference_effects_v5.qxw")


def func(w: Workspace, name: str) -> ET.Element:
    return next(f for f in w.engine.findall(q("Function")) if f.get("Name") == name)


def snapshot(w: Workspace) -> bytes:
    return ET.tostring(w.root)


def test_chaser_shape_matches_reference(ws):
    fid = add_chaser(ws, "Ch", "AI/x", [ChaserStep(0, 0, 500, 100), ChaserStep(1, 0, 500, 100), ChaserStep(2, 0, 500, 100)])
    new, ref = func(ws, "Ch"), func(ws, "Ref Chaser")
    assert int(new.get("ID")) == fid
    assert list(new.attrib) == ["ID", "Type", "Name", "Path"]
    assert shape(new) == shape(ref)
    assert new.find(q("Speed")).attrib == ref.find(q("Speed")).attrib
    assert new.find(q("RunOrder")).text == "Loop"
    assert [s.text for s in new.findall(q("Step"))] == ["0", "1", "2"]


def test_chaser_single_shot_and_roundtrip(ws, tmp_path):
    add_chaser(ws, "Once", "AI/x", [ChaserStep(0, 10, 300, 20)], loop=False)
    assert func(ws, "Once").find(q("RunOrder")).text == "SingleShot"
    assert func(ws, "Once").find(q("Speed")).get("Duration") == "300"
    out = tmp_path / "o.qxw"
    ws.save(out, backup=False)
    again = Workspace.load(out)
    assert ET.tostring(func(again, "Once")) == ET.tostring(func(ws, "Once"))


@pytest.mark.parametrize("steps", [[], [ChaserStep(99, 0, 1, 0)], [ChaserStep(0, -1, 1, 0)]])
def test_chaser_invalid_is_atomic(ws, steps):
    before = snapshot(ws)
    with pytest.raises(ValueError):
        add_chaser(ws, "Bad", "AI/x", steps)
    assert snapshot(ws) == before


def test_chaser_bad_path_and_pipe(ws):
    before = snapshot(ws)
    with pytest.raises(ValueError):
        add_chaser(ws, "a|b", "AI/x", [ChaserStep(0, 0, 1, 0)])
    with pytest.raises(ValueError):
        add_chaser(ws, "ok", "Other", [ChaserStep(0, 0, 1, 0)])
    assert snapshot(ws) == before


def test_chaser_keeps_function_id(ws):
    assert add_chaser(ws, "K", "AI/x", [ChaserStep(0, 0, 1, 0)], function_id=40) == 40


def _efx(ws, **kw):
    args = dict(name="E", path="AI/x", fixtures=[EfxFixture(8), EfxFixture(9, start_offset=0)],
                algorithm="Circle", width=64, height=48, x_offset=127, y_offset=100, duration_ms=4000)
    args.update(kw)
    return add_efx(ws, args.pop("name"), args.pop("path"), args.pop("fixtures"), **args)


def test_efx_shape_matches_reference(ws):
    _efx(ws)
    new, ref = func(ws, "E"), func(ws, "Ref EFX")
    assert list(new.attrib) == ["ID", "Type", "Name", "Path"]
    # reference has 4 fixtures, ours 2: compare tag order with fixtures collapsed
    collapse = lambda e: [t for i, t in enumerate(tags(e)) if i == 0 or t != tags(e)[i - 1]]
    assert collapse(new) == collapse(ref)
    assert shape(new.find(q("Fixture"))) == shape(ref.find(q("Fixture")))
    for tag in ("Speed", "Axis"):
        assert shape(new.find(q(tag))) == shape(ref.find(q(tag)))
    assert new.find(q("DimmerControl")).text == "0"
    assert new.find(q("IsRelative")).text == "0"
    assert new.find(q("PropagationMode")).text == "Asymmetric"
    assert new.find(q("Speed")).get("Duration") == "4000"
    assert [a.get("Name") for a in new.findall(q("Axis"))] == ["X", "Y"]


@pytest.mark.parametrize("algo,x,y", [("Circle", ("1", "90"), ("1", "0")), ("Eight", ("2", "90"), ("1", "0")),
                                      ("Line", ("1", "0"), ("1", "0"))])
def test_efx_axes_per_algorithm(ws, algo, x, y):
    _efx(ws, algorithm=algo)
    ax, ay = func(ws, "E").findall(q("Axis"))
    assert (ax.find(q("Frequency")).text, ax.find(q("Phase")).text) == x
    assert (ay.find(q("Frequency")).text, ay.find(q("Phase")).text) == y
    assert ax.find(q("Offset")).text == "127" and ay.find(q("Offset")).text == "100"


def test_efx_roundtrip(ws, tmp_path):
    _efx(ws, propagation="Serial")
    out = tmp_path / "o.qxw"
    ws.save(out, backup=False)
    assert ET.tostring(func(Workspace.load(out), "E")) == ET.tostring(func(ws, "E"))


@pytest.mark.parametrize("kw", [
    dict(width=256), dict(height=-1), dict(x_offset=300), dict(y_offset=-5), dict(duration_ms=0),
    dict(fixtures=[]), dict(fixtures=[EfxFixture(999)]), dict(algorithm="Spiral"), dict(propagation="Weird"),
    dict(name="a|b"), dict(path="Other"),
])
def test_efx_invalid_is_atomic(ws, kw):
    before = snapshot(ws)
    with pytest.raises(ValueError):
        _efx(ws, **kw)
    assert snapshot(ws) == before


def group(w: Workspace, name: str) -> ET.Element:
    return next(g for g in w.engine.findall(q("FixtureGroup")) if g.findtext(q("Name")) == name)


def test_group_shape_matches_rock(data):
    w = Workspace.load(ROOT / "examples/rigs/rock.qxw")
    gid = add_fixture_group(w, "New", [0, 1, 2])
    assert gid == 5
    new = group(w, "New")
    assert [t.split('}')[1] for t in tags(new)] == ["Name", "Size", "Head", "Head", "Head"]
    assert list(new.find(q("Head")).attrib) == list(group(w, "Face").find(q("Head")).attrib)
    assert new.get("ID") == "5"
    assert new.find(q("Size")).attrib == {"X": "3", "Y": "1"}
    heads = new.findall(q("Head"))
    assert [(h.get("X"), h.get("Y"), h.get("Fixture"), h.text) for h in heads] == [
        ("0", "0", "0", "0"), ("1", "0", "1", "0"), ("2", "0", "2", "0")]
    kids = list(w.engine)
    idx = kids.index(new)
    assert kids[idx - 1].tag == q("FixtureGroup")  # placed right after the other groups


def test_group_without_existing_groups_goes_after_fixtures(tmp_path, data):
    w = Workspace.load(data / "reference_v5.qxw")
    for g in w.engine.findall(q("FixtureGroup")):
        w.engine.remove(g)
    fid = next(f.findtext(q("ID")) for f in w.engine.findall(q("Fixture")))
    assert add_fixture_group(w, "G", [int(fid)]) == 0
    kids = list(w.engine)
    i = kids.index(group(w, "G"))
    assert kids[i - 1].tag == q("Fixture")


def test_group_errors_atomic():
    w = Workspace.load(ROOT / "examples/rigs/rock.qxw")
    before = snapshot(w)
    for name, ids in [("Face", [0]), ("X", [0, 999]), ("Y", []), ("a|b", [0])]:
        with pytest.raises(ValueError):
            add_fixture_group(w, name, ids)
    assert snapshot(w) == before


def test_group_survives_save(tmp_path):
    w = Workspace.load(ROOT / "examples/rigs/rock.qxw")
    add_fixture_group(w, "New", [0, 1])
    out = tmp_path / "o.qxw"
    w.save(out, backup=False)
    assert ET.tostring(group(Workspace.load(out), "New")) == ET.tostring(group(w, "New"))
