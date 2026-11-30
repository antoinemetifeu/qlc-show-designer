import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from lumiere.manifest import (
    Allocator, Manifest, fingerprint, prepare_rebuild, reattach, reconcile,
)
from lumiere.qlc.functions import (
    ChaserStep, ShowItem, ShowTrack, VcButton, add_chaser, add_scene, add_show, add_vc_page,
)
from lumiere.qlc.workspace import Workspace, q


@pytest.fixture
def ws(data) -> Workspace:
    return Workspace.load(data / "reference_effects_v5.qxw")


def build(ws: Workspace, manifest: Manifest, groups: list[str], *, check: bool = True) -> None:
    """Tiny stand-in for the compiler: one scene per group plus a chaser over them."""
    if check:
        reconcile(ws, manifest)
    rewrite = prepare_rebuild(ws, manifest)
    alloc = Allocator(ws, manifest)
    scene_ids = []
    for g in groups:
        key = f"song/{g}/scene"
        sid = alloc.id_for(key)
        if ws.function_element(sid) is not None or key in rewrite or key not in manifest.entries:
            scene_ids.append(sid)
        if key in rewrite or key not in manifest.entries:
            add_scene(ws, g, f"AI/song/{g}", {(0, 0): 10}, function_id=sid)
            manifest.record(key, ws.function_element(sid))
    key = "song/chase"
    cid = alloc.id_for(key)
    if key in rewrite or key not in manifest.entries:
        add_chaser(ws, "chase", "AI/song", [ChaserStep(s, 0, 100, 0) for s in scene_ids], function_id=cid)
        manifest.record(key, ws.function_element(cid))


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
    page = add_vc_page(ws, "My page", [VcButton("mine", sid)])
    build(ws, m, ["a"])
    page_el = ws.vc_page_by_id(page)
    assert page_el is not None
    assert page_el.find(q("Button")).find(q("Function")).get("ID") == str(sid)
    assert ws.function_element(sid) is not None


def test_reattach_rewrites(ws):
    m = Manifest()
    build(ws, m, ["a"])
    key = "song/a/scene"
    fid = m.entries[key].function_id
    ws.function_element(fid).find(q("FixtureVal")).text = "0,99"
    reconcile(ws, m)
    reattach(m, [key])
    build(ws, m, ["a"], check=False)
    assert ws.function_element(fid).find(q("FixtureVal")).text == "0,10"
    assert not m.entries[key].detached
    reattach(m, "all")


def test_reattach_unknown_key(ws):
    m = Manifest()
    build(ws, m, ["a"])
    with pytest.raises(ValueError, match="song/a/scene"):
        reattach(m, ["nope"])


def test_user_page_named_ai_untouched_and_tracked_page_removed(ws):
    m = Manifest()
    mine = add_vc_page(ws, "AI", [VcButton("x", 0)])
    ours = add_vc_page(ws, "AI", [VcButton("y", 0)])
    m.record_page("main", ours)
    prepare_rebuild(ws, m)
    assert ws.vc_page_by_id(mine) is not None
    assert ws.vc_page_by_id(ours) is None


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


def test_save_load_format(tmp_path):
    m = Manifest()
    m.record("b", ET.fromstring(f'<Function xmlns="{q("x")[1:-2]}" ID="3"/>'))
    m.record_page("p", 7)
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
