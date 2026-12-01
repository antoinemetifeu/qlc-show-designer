import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from qlc_show_designer.manifest import (
    Allocator, Manifest, fingerprint, prepare_rebuild, reattach, reconcile,
)
from qlc_show_designer.qlc.functions import (
    ChaserStep, ShowItem, ShowTrack, VcButton, add_chaser, add_scene, add_show, add_vc_page,
)
from qlc_show_designer.qlc.workspace import Workspace, q


@pytest.fixture
def ws(data) -> Workspace:
    return Workspace.load(data / "reference_effects_v5.qxw")


def build(ws: Workspace, manifest: Manifest, groups: list[str]) -> None:
    """Tiny stand-in for the compiler: one scene per group plus a chaser over them."""
    reconcile(ws, manifest)
    rewrite = prepare_rebuild(ws, manifest)
    alloc = Allocator(ws, manifest)
    scene_ids = []
    built: set[str] = set()
    for g in groups:
        key = f"song/{g}/scene"
        if not alloc.is_available(key):
            continue
        sid = alloc.id_for(key)
        scene_ids.append(sid)
        if key in rewrite or key not in manifest.entries:
            add_scene(ws, g, f"AI/song/{g}", {(0, 0): 10}, function_id=sid)
            manifest.record(key, ws.function_element(sid))
            built.add(key)
    key = "song/chase"
    cid = alloc.id_for(key)
    if key in rewrite or key not in manifest.entries:
        add_chaser(ws, "chase", "AI/song", [ChaserStep(s, 0, 100, 0) for s in scene_ids], function_id=cid)
        manifest.record(key, ws.function_element(cid))
        built.add(key)
    manifest.finish_build(built)


def ids(manifest: Manifest) -> dict[str, int]:
    return {k: e.function_id for k, e in manifest.entries.items()}


def test_ids_stable_over_two_builds(ws):
    m = Manifest()
    build(ws, m, ["a", "b"])
    first = ids(m)
    build(ws, m, ["a", "b"])
    assert ids(m) == first
    assert len({f[0] for f in ws.functions()}) == len(ws.functions())


def test_group_added_between_builds(ws):
    m = Manifest()
    build(ws, m, ["a", "b"])
    first = ids(m)
    build(ws, m, ["a", "new", "b"])
    after = ids(m)
    assert {k: after[k] for k in first} == first
    assert after["song/new/scene"] not in first.values()
    all_ids = [f[0] for f in ws.functions()]
    assert len(all_ids) == len(set(all_ids))


def test_hand_edit_detached_preserved_reported(ws):
    m = Manifest()
    build(ws, m, ["a", "b"])
    el = ws.function_element(m.entries["song/a/scene"].function_id)
    el.find(q("FixtureVal")).text = "0,99"
    rec = reconcile(ws, m)
    assert rec.detached == ["song/a/scene"] and rec.removed_by_user == []
    build(ws, m, ["a", "b"])
    assert ws.function_element(m.entries["song/a/scene"].function_id).find(q("FixtureVal")).text == "0,99"
    assert m.entries["song/a/scene"].detached


def test_hand_deleted_not_recreated(ws):
    m = Manifest()
    build(ws, m, ["a", "b"])
    gone = m.entries["song/b/scene"].function_id
    ws.remove_function(gone)
    rec = reconcile(ws, m)
    assert rec.removed_by_user == ["song/b/scene"]
    build(ws, m, ["a", "b"])
    assert ws.function_element(gone) is None
    assert m.entries["song/b/scene"].detached


def test_user_button_still_valid_after_rebuild(ws):
    m = Manifest()
    build(ws, m, ["a"])
    sid = m.entries["song/a/scene"].function_id
    ids = add_vc_page(ws, "My page", [VcButton("mine", sid)])
    build(ws, m, ["a"])
    page_el = ws.vc_pages("My page")[0]
    assert ws.page_widget_ids(page_el) == set(ids)
    assert page_el.find(q("Button")).find(q("Function")).get("ID") == str(sid)
    assert ws.function_element(sid) is not None


def user_function(ws: Workspace, fid: int) -> None:
    ws.insert_function(ET.Element(q("Function"), {"ID": str(fid), "Type": "Scene", "Name": "Mine", "Path": "Mine"}))


def next_call(m: Manifest, path: Path) -> Manifest:
    """Simulate a separate tool call: the manifest goes through its JSON file."""
    m.save(path)
    return Manifest.load(path)


def test_reattach_hand_edited_across_calls(ws, tmp_path):
    mp = tmp_path / "m.json"
    m = Manifest()
    build(ws, m, ["a"])
    key = "song/a/scene"
    fid = m.entries[key].function_id
    ws.function_element(fid).find(q("FixtureVal")).text = "0,99"
    build(ws, m, ["a"])
    assert m.entries[key].detached
    m2 = next_call(m, mp)
    reattach(m2, [key])
    m3 = next_call(m2, mp)
    build(ws, m3, ["a"])
    assert ws.function_element(fid).find(q("FixtureVal")).text == "0,10"
    assert not m3.entries[key].detached and not m3.entries[key].reattach_pending
    assert reconcile(ws, m3).detached == []


def test_reattach_hand_deleted_across_calls(ws, tmp_path):
    mp = tmp_path / "m.json"
    m = Manifest()
    build(ws, m, ["a", "b"])
    fid = m.entries["song/a/scene"].function_id
    ws.remove_function(fid)
    build(ws, m, ["a", "b"])
    assert ws.function_element(fid) is None
    m2 = next_call(m, mp)
    reattach(m2, "all")
    build(ws, next_call(m2, mp), ["a", "b"])
    assert ws.function_element(fid) is not None


def test_freed_id_taken_by_user_function(ws):
    m = Manifest()
    build(ws, m, ["a", "b"])
    key = "song/a/scene"
    fid = m.entries[key].function_id
    ws.remove_function(fid)
    user_function(ws, fid)  # QLC+ hands the freed id to a user function
    rec = reconcile(ws, m)
    assert rec.removed_by_user == [key] and rec.detached == []
    reattach(m, [key])
    build(ws, m, ["a", "b"])
    assert ws.function_element(fid).get("Name") == "Mine"
    assert m.entries[key].function_id != fid
    chase = ws.function_element(m.entries["song/chase"].function_id)
    assert str(fid) not in [s.text for s in chase.findall(q("Step"))]


def test_pending_never_deletes_user_function_with_same_id(ws):
    m = Manifest()
    build(ws, m, ["a"])
    key = "song/a/scene"
    fid = m.entries[key].function_id
    ws.remove_function(fid)
    user_function(ws, fid)
    m.entries[key].detached = True
    reattach(m, [key])
    prepare_rebuild(ws, m)
    assert ws.function_element(fid).get("Name") == "Mine"


def test_id_for_is_idempotent(ws):
    m = Manifest()
    build(ws, m, ["a"])
    prepare_rebuild(ws, m)
    alloc = Allocator(ws, m)
    first = alloc.id_for("song/a/scene")
    add_scene(ws, "a", "AI/song/a", {(0, 0): 10}, function_id=first)
    assert alloc.id_for("song/a/scene") == first
    n1 = alloc.id_for("new")
    assert alloc.id_for("new") == n1


def test_reattach_unknown_key(ws):
    m = Manifest()
    build(ws, m, ["a"])
    with pytest.raises(ValueError, match="song/a/scene"):
        reattach(m, ["nope"])


def gen_page(ws, m, caption="AI"):
    ids = add_vc_page(ws, caption, [VcButton("y", 0), VcButton("z", 0)])
    m.record_page("main", caption, ids)
    return ids


def test_user_page_named_ai_untouched_and_tracked_page_removed(ws):
    m = Manifest()
    mine = add_vc_page(ws, "AI", [VcButton("x", 0)])
    gen_page(ws, m)
    assert reconcile(ws, m).detached == []
    prepare_rebuild(ws, m)
    pages = ws.vc_pages("AI")
    assert len(pages) == 1 and ws.page_widget_ids(pages[0]) == set(mine)


def test_button_moved_to_user_page_keeps_user_page(ws):
    m = Manifest()
    ids = gen_page(ws, m)
    user = ws.root.find(q("VirtualConsole")).find(q("Frame"))
    gen = ws.vc_pages("AI")[0]
    btn = next(b for b in gen if b.get("ID") == str(ids[0]))
    gen.remove(btn)
    user.append(btn)
    assert reconcile(ws, m).detached == ["main"]
    prepare_rebuild(ws, m)
    assert btn in list(user) and ws.vc_pages("AI") == [gen]


def test_user_widget_added_to_generated_page_is_kept(ws):
    m = Manifest()
    gen_page(ws, m)
    gen = ws.vc_pages("AI")[0]
    ET.SubElement(gen, q("Slider"), {"Caption": "mine", "ID": "99"})
    assert reconcile(ws, m).detached == ["main"]
    prepare_rebuild(ws, m)
    assert ws.vc_pages("AI") == [gen] and gen.find(q("Slider")) is not None
    reattach(m, ["main"])
    prepare_rebuild(ws, m)
    assert ws.vc_pages("AI") == []


def test_page_deleted_by_user_reported(ws):
    m = Manifest()
    gen_page(ws, m)
    ws.remove_vc_frame(ws.vc_pages("AI")[0])
    assert reconcile(ws, m).removed_by_user == ["main"]


def test_empty_page_refused(ws):
    with pytest.raises(ValueError):
        add_vc_page(ws, "AI", [])


def test_allocator_never_uses_non_generated_id(ws):
    m = Manifest()
    user_ids = {f[0] for f in ws.functions()}
    alloc = Allocator(ws, m)
    new = [alloc.id_for(f"k{i}") for i in range(3)]
    assert len(set(new)) == 3 and not set(new) & user_ids


def test_fingerprint_survives_save_and_reload(ws, tmp_path):
    m = Manifest()
    build(ws, m, ["a"])
    fid = m.entries["song/a/scene"].function_id
    out = tmp_path / "o.qxw"
    ws.save(out, backup=False)
    again = Workspace.load(out)
    assert fingerprint(again.function_element(fid)) == m.entries["song/a/scene"].fingerprint
    assert reconcile(again, m).detached == []


def test_fingerprint_ignores_show_color(ws):
    sid = add_scene(ws, "s", "AI/s", {(0, 0): 1})
    show = add_show(ws, "sh", "AI/sh", 120, [ShowTrack("t", [ShowItem(sid, 0, 1000)])])
    el = ws.function_element(show)
    before = fingerprint(el)
    for sf in el.iter(q("ShowFunction")):
        sf.set("Color", "#123456")
    assert fingerprint(el) == before
    el.find(q("Track")).find(q("ShowFunction")).set("StartTime", "5")
    assert fingerprint(el) != before


def test_fingerprint_ignores_audio_speed_duration():
    ns = q("x")[1:-2]
    audio = ET.fromstring(f'<Function xmlns="{ns}" ID="1" Type="Audio"><Speed FadeIn="0" Duration="1000"/></Function>')
    before = fingerprint(audio)
    audio.find(q("Speed")).set("Duration", "58123")
    assert fingerprint(audio) == before
    scene = ET.fromstring(f'<Function xmlns="{ns}" ID="2" Type="Scene"><Speed FadeIn="0" Duration="1000"/></Function>')
    other = fingerprint(scene)
    scene.find(q("Speed")).set("Duration", "5")
    assert fingerprint(scene) != other


def test_save_load_format(tmp_path):
    m = Manifest()
    m.record("b", ET.fromstring(f'<Function xmlns="{q("x")[1:-2]}" ID="3"/>'))
    m.record_page("p", "AI", [7, 8])
    path = tmp_path / "m.json"
    m.save(path)
    text = path.read_text()
    assert text.endswith("}\n") and '\n  "entries"' in text
    assert Manifest.load(path) == m
    assert Manifest.load(tmp_path / "missing.json") == Manifest()


def test_load_invalid_json(tmp_path: Path):
    path = tmp_path / "m.json"
    path.write_text("{nope")
    with pytest.raises(ValueError, match="Invalid manifest"):
        Manifest.load(path)


def test_user_function_takes_freed_id_without_reattach(ws):
    m = Manifest()
    build(ws, m, ["a", "b"])
    key = "song/a/scene"
    fid = m.entries[key].function_id
    ws.remove_function(fid)
    user_function(ws, fid)
    build(ws, m, ["a", "b"])
    assert m.entries[key].detached
    assert ws.function_element(fid).get("Name") == "Mine"
    chase = ws.function_element(m.entries["song/chase"].function_id)
    assert str(fid) not in [s.text for s in chase.findall(q("Step"))]
    with pytest.raises(ValueError, match="re-attach"):
        Allocator(ws, m).id_for(key)


def test_removed_key_not_available_until_reattached(ws):
    m = Manifest()
    build(ws, m, ["a", "b"])
    key = "song/a/scene"
    ws.remove_function(m.entries[key].function_id)
    reconcile(ws, m)
    assert not Allocator(ws, m).is_available(key)
    reattach(m, [key])
    assert Allocator(ws, m).is_available(key)


def test_key_namespace_shared(ws):
    m = Manifest()
    build(ws, m, ["a"])
    with pytest.raises(ValueError):
        m.record_page("song/a/scene", "AI", [1])
    m.record_page("pg", "AI", [1])
    with pytest.raises(ValueError):
        m.record("pg", ws.function_element(m.entries["song/a/scene"].function_id))


def test_finish_build_reports_stale_pending(ws):
    m = Manifest()
    build(ws, m, ["a", "b"])
    for e in m.entries.values():
        e.detached = True
    reattach(m, "all")
    build(ws, m, ["a"])  # "b" is no longer built
    assert m.entries["song/b/scene"].reattach_pending is False
    m2 = Manifest()
    build(ws, m2, ["z"])
    m2.entries["song/z/scene"].detached = True
    reattach(m2, "all")
    assert m2.finish_build(set()) == ["song/z/scene"]


def test_renamed_generated_function_reported_as_edited(ws):
    m = Manifest()
    build(ws, m, ["a", "b"])
    key = "song/a/scene"
    ws.function_element(m.entries[key].function_id).set("Name", "Renamed")
    rec = reconcile(ws, m)
    assert rec.detached == [key] and rec.removed_by_user == []
