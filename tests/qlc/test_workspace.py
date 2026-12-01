import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from qlc_show_designer.qlc.functions import ShowItem, ShowTrack, VcButton, add_audio, add_scene, add_show, add_vc_page
from qlc_show_designer.qlc.workspace import Workspace, q


@pytest.fixture
def reference(data) -> Path:
    return data / "reference_v5.qxw"


@pytest.fixture
def short_wav(data) -> Path:
    return data / "ref_audio.wav"


def fixtures_xml(path: Path) -> list[str]:
    root = ET.parse(path).getroot()
    return [ET.tostring(f, encoding="unicode") for f in root.iter(q("Fixture"))]


def shape(el: ET.Element):
    attrs = frozenset(el.attrib) - {"Path"}
    return (el.tag, attrs, [shape(c) for c in el])


def element_shape(ws: Workspace, fid: int):
    for f in ws.engine.findall(q("Function")):
        if int(f.get("ID")) == fid:
            return shape(f)


def element_shape_of_reference(reference: Path, name: str):
    for f in Workspace.load(reference).engine.findall(q("Function")):
        if f.get("Name") == name:
            return shape(f)


def test_roundtrip_preserves_rig(reference, tmp_path):
    ws = Workspace.load(reference)
    out = tmp_path / "out.qxw"
    ws.save(out, backup=False)
    assert fixtures_xml(out) == fixtures_xml(reference)
    text = out.read_text(encoding="utf-8")
    assert text.startswith('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE Workspace>\n<Workspace xmlns="http://www.qlcplus.org/Workspace"')
    assert "ns0:" not in text


def test_generated_structure_matches_reference(reference, tmp_path, short_wav):
    ws = Workspace.load(reference)
    sid = add_scene(ws, "Red", "AI/Demo", {(0, 0): 255, (0, 3): 255})
    aid = add_audio(ws, "Piste", "AI/Demo", short_wav)
    show = add_show(ws, "Demo", "AI/Demo", 120.0, [
        ShowTrack("Audio", [ShowItem(aid, 0, 4000)]),
        ShowTrack("Contres", [ShowItem(sid, 1000, 2000)])])
    add_vc_page(ws, "AI – Demo", [VcButton("Red", sid)])
    assert element_shape(ws, show) == element_shape_of_reference(reference, "Ref Show")
    assert element_shape(ws, sid) == element_shape_of_reference(reference, "Ref Scene")
    assert element_shape(ws, aid) == element_shape_of_reference(reference, "Ref Audio")
    assert {t for _, t, p in ws.functions() if p.startswith("AI/")} == {"Scene", "Audio", "Show"}
    assert (sid, aid, show) == (3, 4, 5)
    out = tmp_path / "out.qxw"
    ws.save(out, backup=False)
    reloaded = Workspace.load(out)
    pages = reloaded.root.find(q("VirtualConsole")).findall(q("Frame"))
    assert [p.get("Caption") for p in pages] == ["Page 1", "AI – Demo"]
    ids = [e.get("ID") for e in reloaded.root.find(q("VirtualConsole")).iter(q("Button"))]
    assert len(ids) == len(set(ids)) == 2
    assert shape(pages[1]) == shape(pages[0])


def test_audio_source_relative_to_project(reference, tmp_path, short_wav):
    p = tmp_path / "proj" / "a.qxw"
    p.parent.mkdir()
    shutil.copy(short_wav, p.parent / "ref_audio.wav")
    shutil.copy(reference, p)
    ws = Workspace.load(p)
    add_audio(ws, "Piste", "AI/x", p.parent / "ref_audio.wav")
    ws.save(p, backup=False)
    sources = [s.text for s in Workspace.load(p).root.iter(q("Source"))]
    assert sources == ["ref_audio.wav", "ref_audio.wav"]


def test_remove_generated_keeps_user_functions(reference):
    ws = Workspace.load(reference)
    sid = add_scene(ws, "Red", "AI/Demo", {(0, 0): 255})
    add_vc_page(ws, "AI", [VcButton("Red", sid)])
    assert ws.remove_generated() == 1
    assert any(n.endswith("Ref Scene") for _, _, n in ws.functions())
    assert [b.get("Caption") for b in ws.root.iter(q("Button"))] == ["Ref Button"]


def test_backup_created(reference, tmp_path):
    p = tmp_path / "Mon projet.qxw"
    shutil.copy(reference, p)
    bak = Workspace.load(p).save(p)
    assert bak.exists() and bak.name.startswith("Mon projet.") and bak.name.endswith(".bak.qxw")


def test_no_backup_for_new_file(reference, tmp_path):
    assert Workspace.load(reference).save(tmp_path / "new.qxw") is None


def test_pipe_in_name_rejected(reference):
    with pytest.raises(ValueError):
        add_scene(Workspace.load(reference), "A|B", "AI/x", {})


def test_scene_values_sorted_per_fixture(reference):
    ws = Workspace.load(reference)
    sid = add_scene(ws, "S", "AI/x", {(1, 2): 5, (0, 3): 255, (0, 0): 10})
    f = [f for f in ws.engine.findall(q("Function")) if f.get("ID") == str(sid)][0]
    assert [(v.get("ID"), v.text) for v in f.findall(q("FixtureVal"))] == [("0", "0,10,3,255"), ("1", "2,5")]


def test_save_elsewhere_audio_source_resolves(reference, tmp_path, short_wav):
    ws = Workspace.load(reference)
    add_audio(ws, "Piste", "AI/x", short_wav)
    out = tmp_path / "autre" / "dossier" / "p.qxw"
    out.parent.mkdir(parents=True)
    ws.save(out, backup=False)
    src = [f for f in Workspace.load(out).engine.findall(q("Function")) if f.get("Path")][0].find(q("Source")).text
    assert Path(src).is_absolute() and Path(src).resolve() == short_wav.resolve()


def test_audio_in_subfolder_is_relative_outside_is_absolute(reference, tmp_path, short_wav):
    p = tmp_path / "proj" / "a.qxw"
    (p.parent / "audio").mkdir(parents=True)
    inside = p.parent / "audio" / "in.wav"
    shutil.copy(short_wav, inside)
    outside = tmp_path / "elsewhere" / "out.wav"
    outside.parent.mkdir()
    shutil.copy(short_wav, outside)
    ws = Workspace.load(reference)
    add_audio(ws, "In", "AI/x", inside)
    add_audio(ws, "Out", "AI/x", outside)
    ws.save(p, backup=False)
    by_name = {f.get("Name"): f.find(q("Source")).text for f in Workspace.load(p).engine.findall(q("Function"))
               if f.get("Type") == "Audio" and f.find(q("Source")) is not None}
    assert by_name["In"] == str(Path("audio") / "in.wav")
    assert by_name["Out"] == str(outside.resolve()) or Path(by_name["Out"]).resolve() == outside.resolve()
    assert Path(by_name["Out"]).is_absolute()


def test_backup_suffix_when_name_exists(reference, tmp_path, monkeypatch):
    from datetime import datetime as real

    class Frozen(real):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 1, 2, 3, 4, 5)

    monkeypatch.setattr("qlc_show_designer.qlc.workspace.datetime", Frozen)
    p = tmp_path / "p.qxw"
    shutil.copy(reference, p)
    ws = Workspace.load(p)
    names = [ws.save(p).name for _ in range(3)]
    assert names == ["p.20260102-030405.bak.qxw", "p.20260102-030405-2.bak.qxw", "p.20260102-030405-3.bak.qxw"]


def test_failed_adds_leave_workspace_unchanged(reference, tmp_path, short_wav):
    ws = Workspace.load(reference)
    before = ws.functions()
    vc_before = ET.tostring(ws.root.find(q("VirtualConsole")))
    with pytest.raises(ValueError):
        add_show(ws, "S", "AI/x", 120, [ShowTrack("a|b", [])])
    with pytest.raises(ValueError):
        add_scene(ws, "S", "IA|x", {})
    with pytest.raises(Exception):
        add_audio(ws, "A", "AI/x", tmp_path / "missing.wav")
    with pytest.raises(ValueError):
        add_vc_page(ws, "P", [VcButton("ok", 0), VcButton("a|b", 0)])
    assert ws.functions() == before
    assert ET.tostring(ws.root.find(q("VirtualConsole"))) == vc_before


def test_widget_ids_unique_across_widget_types(reference):
    ws = Workspace.load(reference)
    page = ws.root.find(q("VirtualConsole")).find(q("Frame"))
    slider = ET.SubElement(page, q("Slider"), {"Caption": "s", "ID": "7"})
    ET.SubElement(slider, q("WindowState"), {"Visible": "True"})
    add_vc_page(ws, "P", [VcButton("b", 0)])
    ids = [b.get("ID") for b in ws.root.iter(q("Button"))]
    assert "7" not in ids and ids == ["0", "8"]


def test_add_vc_page_does_not_copy_user_widgets(reference):
    ws = Workspace.load(reference)
    vc = ws.root.find(q("VirtualConsole"))
    page1 = vc.find(q("Frame"))
    slider = ET.SubElement(page1, q("Slider"), {"Caption": "S", "ID": "7"})
    ET.SubElement(slider, q("WindowState"), {"Visible": "True", "X": "0", "Y": "0", "Width": "5", "Height": "5"})
    sub = ET.SubElement(page1, q("Frame"), {"Caption": "Sub", "ID": "9"})
    ET.SubElement(sub, q("WindowState"), {"Visible": "True", "X": "0", "Y": "0", "Width": "5", "Height": "5"})
    add_vc_page(ws, "AI – Demo", [VcButton("A", 0), VcButton("B", 0)])
    page = next(f for f in vc.findall(q("Frame")) if f.get("Caption") == "AI – Demo")
    widgets = [c for c in page if c.get("ID") is not None]
    assert [c.tag for c in widgets] == [q("Button")] * 2
    assert all(int(c.get("ID")) > 9 for c in widgets)
    assert page.find(q("Slider")) is None and page.find(q("Frame")) is None
    ids = [c.get("ID") for c in vc.iter() if c.find(q("WindowState")) is not None and c.get("ID")]
    assert len(ids) == len(set(ids))


def test_function_id_reuse_and_collision(reference):
    ws = Workspace.load(reference)
    used = ws.functions()[0][0]
    with pytest.raises(ValueError):
        add_scene(ws, "X", "AI/Demo", {(0, 0): 1}, function_id=used)
    new_id = ws.next_function_id() + 5
    assert add_scene(ws, "X", "AI/Demo", {(0, 0): 1}, function_id=new_id) == new_id


def test_remove_generated_spares_user_page_buttons(reference):
    ws = Workspace.load(reference)
    sid = add_scene(ws, "Red", "AI/Demo", {(0, 0): 255})
    user = ws.root.find(q("VirtualConsole")).find(q("Frame"))
    btn = ET.SubElement(user, q("Button"), {"Caption": "Perso", "ID": "50"})
    ET.SubElement(btn, q("Function"), {"ID": str(sid)})
    add_vc_page(ws, "AI – Demo", [VcButton("Red", sid)])
    ws.remove_generated()
    assert sorted(b.get("Caption") for b in ws.root.iter(q("Button"))) == ["Perso", "Ref Button"]


def test_workspace_without_namespace(tmp_path, reference):
    p = tmp_path / "nons.qxw"
    p.write_text(reference.read_text().replace(' xmlns="http://www.qlcplus.org/Workspace"', ""))
    assert Workspace.load(p).functions()


def test_workspace_without_engine_is_rejected(tmp_path):
    p = tmp_path / "bad.qxw"
    p.write_text("<Workspace/>")
    with pytest.raises(ValueError, match="no <Engine>"):
        Workspace.load(p)
