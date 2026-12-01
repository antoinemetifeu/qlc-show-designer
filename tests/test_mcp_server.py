import re
import shutil
from pathlib import Path

import pytest

import yaml

from qlc_show_designer.mcp_server import (
    analyze_song,
    build,
    correct_structure,
    define_groups,
    define_positions,
    get_plan,
    list_effects,
    list_qlc_functions,
    load_in_qlc,
    mcp,
    play,
    preview,
    read_rig,
    reattach,
    slugify,
    stop,
    validate_plan,
    write_plan,
)
from qlc_show_designer.manifest import Manifest
from qlc_show_designer.project import Companion
from qlc_show_designer.qlc.workspace import Workspace, q


@pytest.fixture(autouse=True)
def env(data, tmp_path, monkeypatch):
    monkeypatch.setenv("QSD_FIXTURE_DIRS", str(data))
    monkeypatch.chdir(tmp_path)  # the analysis cache is relative to the current directory
    monkeypatch.setattr("qlc_show_designer.audio.structure.analyze_structure", lambda p: None)  # All-In-One is slow


@pytest.fixture
def reference_copy(data, tmp_path) -> Path:
    target = tmp_path / "proj" / "ref.qxw"
    target.parent.mkdir()
    shutil.copy(data / "reference_v5.qxw", target)
    return target


@pytest.fixture
def project(reference_copy) -> Path:
    return reference_copy


async def test_tools_registered():
    names = {t.name for t in await mcp.list_tools()}
    assert names == {
        "read_rig", "define_groups", "define_positions", "analyze_song", "correct_structure",
        "list_effects", "get_plan", "write_plan", "validate_plan", "build", "load_in_qlc",
        "list_qlc_functions", "play", "stop", "preview", "reattach",
    }


async def test_read_rig(project):
    out = await read_rig(str(project))
    assert "fixture(s)" in out and "PAR 1" in out


async def test_read_rig_missing_and_broken(tmp_path):
    assert "File not found:" in await read_rig(str(tmp_path / "nope.qxw"))
    bad = tmp_path / "bad.qxw"
    bad.write_text("<Workspace")
    out = await read_rig(str(bad))
    assert out.startswith("Cannot read the QLC+ project (invalid XML):") and "Traceback" not in out


async def test_analyze_song(click120):
    out = await analyze_song(str(click120))
    assert "BPM" in out and "Song id" not in out
    assert "File not found:" in await analyze_song(str(click120) + ".nope")


async def test_load_in_qlc_unavailable_message(project, monkeypatch):
    monkeypatch.setenv("QSD_QLC_PORT", "1")
    msg = await load_in_qlc(str(project))
    assert "-w" in msg and "Traceback" not in msg


async def test_list_play_stop(fake_qlc, monkeypatch):
    monkeypatch.setenv("QSD_QLC_PORT", str(fake_qlc.port))
    fake_qlc.functions = {3: "Demo", 4: "Autre"}
    assert "Demo" in await list_qlc_functions()
    assert "started" in await play("AI/Demo/Demo")
    assert fake_qlc.status[3] == "Running"
    assert "stopped" in await stop("Demo")
    assert fake_qlc.status[3] == "Stopped"
    out = await play("Inconnue")
    assert "No function named" in out and "Traceback" not in out


async def test_unavailable_everywhere(monkeypatch):
    monkeypatch.setenv("QSD_QLC_PORT", "1")
    for out in (await list_qlc_functions(), await play("x"), await stop("x")):
        assert "-w" in out


async def test_ambiguity_message_mentions_id(fake_qlc, monkeypatch):
    monkeypatch.setenv("QSD_QLC_PORT", str(fake_qlc.port))
    fake_qlc.functions = {3: "Demo", 4: "Demo"}
    out = await play("Demo")
    assert "3, 4" in out and 'play("3")' in out


async def test_clean_pipe_not_slash():
    from qlc_show_designer.mcp_server import _clean

    assert _clean("a|b") == "a-b"


async def test_unsupported_audio_message(tmp_path):
    bad = tmp_path / "x.m4a"
    bad.write_bytes(b"junk")
    out = await analyze_song(str(bad))
    assert "Unsupported audio format. Supported:" in out and "wav" in out and "flac" in out
    assert "Unexpected error" not in out


async def test_unavailable_exact_message(monkeypatch):
    monkeypatch.setenv("QSD_QLC_PORT", "1")
    assert await list_qlc_functions() == (
        "QLC+ is not answering on 127.0.0.1:1. Start QLC+ with the -w option (web access enabled)."
    )


async def test_load_in_qlc_exact_message(fake_qlc, reference_copy, monkeypatch):
    monkeypatch.setenv("QSD_QLC_PORT", str(fake_qlc.port))
    fake_qlc.functions = {1: "A", 2: "B"}
    assert await load_in_qlc(str(reference_copy)) == (
        "Project loaded into QLC+ (2 functions). Warning: QLC+ keeps the file name it was "
        "started with — do not save (Cmd+S / Ctrl+S) unless it is this same project; otherwise "
        "restart QLC+ with -o <project> -w."
    )


FRENCH_WORDS = (" le ", " la ", " les ", " des ", " pas ", " pour ", " sans ", " avec ", " dans ",
                "interdit", "projet", "introuvable", "erreur")


def _french_hits(text: str) -> list[str]:
    low = f" {text.lower()} "
    return [w for w in FRENCH_WORDS if w in low] + re.findall("[àâçéèêëîïôûùüÿœ]", low)


def test_server_instructions_in_english():
    assert "Answer the user in their own language; tool output is in English" in mcp.instructions
    assert not _french_hits(mcp.instructions)


async def test_tool_descriptions_english():
    for t in await mcp.list_tools():
        assert not _french_hits(t.description or ""), t.name


def test_no_french_string_literals_in_src():
    import ast

    import qlc_show_designer

    bad = []
    for path in Path(qlc_show_designer.__file__).parent.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                hits = _french_hits(node.value)
                if hits:
                    bad.append((path.name, node.lineno, hits))
    assert not bad, bad


def test_httpx_logs_silenced():
    import logging

    assert logging.getLogger("httpx").level == logging.WARNING


# --- v2 tools ------------------------------------------------------------------------------


def plan_yaml(audio: Path, part: str = "part_1", color: str = "red") -> str:
    return f"""version: 1
show: {{type: concert}}
songs:
  - id: ete-120
    title: Ete 120
    audio: {audio}
    parts:
      {part}: {{level: 80, groups: {{"Ref Group": {{effect: static, color: {color}}}}}}}
"""


def test_slugify():
    assert slugify("Une seule vie") == "une-seule-vie"
    assert slugify("Été 120!") == "ete-120"
    assert slugify("???") == "song"


async def test_analyze_song_with_project_gives_song_id(project, click120):
    out = await analyze_song(str(click120), str(project))
    assert out.startswith("Song id: ete-120\n") and "attacks/s" in out


async def test_correct_structure_roundtrip(project, click120):
    first = await analyze_song(str(click120), str(project))
    part = re.search(r"- (\w+) 0\.00", first).group(1)
    out = await correct_structure(str(project), "ete-120", [{"action": "rename", "part": part, "name": "intro"}])
    assert "- intro 0.00" in out and "Song id: ete-120" in out
    assert "- intro 0.00" in await analyze_song(str(click120), str(project))
    bad = await correct_structure(str(project), "ete-120", [{"action": "rename", "part": "nope", "name": "x"}])
    assert "Unknown part 'nope'" in bad
    assert "Unknown song" in await correct_structure(str(project), "zzz", [])
    assert "Corrections removed." in await correct_structure(str(project), "ete-120", [])
    assert "- intro 0.00" not in await analyze_song(str(click120), str(project))


async def test_list_effects():
    assert "static" in await list_effects()


async def test_read_rig_orientation_warning_and_group_proposal(project):
    out = await read_rig(str(project))
    assert "fixture 0 is on the floor but not rotated" in out and "180° in QLC+'s 3D view" in out
    assert "Proposed groups" not in out  # the reference project has a group
    ws = Workspace.load(project)
    for g in ws.engine.findall(q("FixtureGroup")):
        ws.engine.remove(g)
    for fx in ws.engine.find(q("Monitor")).findall(q("FxItem")):
        fx.set("XRot", "180")
    ws.save(project, backup=False)
    out = await read_rig(str(project))
    assert "Proposed groups" in out and "Generic Generic RGB: [0, 1, 2, 3]" in out
    assert "on the floor" not in out


async def test_define_groups_writes_and_backs_up(project):
    ws = Workspace.load(project)
    for g in ws.engine.findall(q("FixtureGroup")):
        ws.engine.remove(g)
    ws.save(project, backup=False)
    out = await define_groups(str(project), {"Left": [0, 1], "Right": [2, 3]})
    assert "2 group(s) written" in out
    assert [g.findtext(q("Name")) for g in Workspace.load(project).engine.findall(q("FixtureGroup"))] == ["Left", "Right"]
    assert list(project.parent.glob("*.bak.qxw"))
    assert "already exists" in await define_groups(str(project), {"Left": [0]})


async def test_define_positions_defaults_and_merge(project, tmp_path):
    # a rig with a moving head
    target = tmp_path / "mh" / "mh.qxw"
    target.parent.mkdir()
    shutil.copy(project, target)
    from qlc_show_designer.rig.library import FixtureLibrary
    from qlc_show_designer.rig.model import build_rig

    text = target.read_text()
    text = text.replace("<Manufacturer>Generic</Manufacturer>", "<Manufacturer>Test</Manufacturer>", 1)
    text = text.replace("<Model>Generic RGB</Model>", "<Model>Test Spot</Model>", 1)
    text = text.replace("<Mode>RGB Dimmer</Mode>", "<Mode>9ch</Mode>", 1)
    target.write_text(text)
    rig = build_rig(target, FixtureLibrary())
    assert any("pan_tilt" in f.capabilities for f in rig.fixtures.values())
    out = await read_rig(str(target))
    assert "approximate — check in QLC+'s 3D view" in out and "audience" in out
    saved = await define_positions(str(target), {"audience": {"Ref Group": {"pan": 10, "tilt": 20}}})
    assert "Saved 6 position(s)" in saved
    data = yaml.safe_load(Companion(target).positions_path.read_text())
    assert data["audience"]["Ref Group"] == {"pan": 10, "tilt": 20}
    assert data["sky"]["Ref Group"] == {"pan": 90, "tilt": 80}
    again = await define_positions(str(target), {"x": {"Ref Group": {"pan": 1, "tilt": 2}}})
    assert "Saved 7 position(s)" in again and "approximate" not in again


async def test_plan_tools_without_plan(project):
    assert await get_plan(str(project)) == "No plan yet: call write_plan first."
    assert await validate_plan(str(project)) == "No plan yet: call write_plan first."
    assert await build(str(project)) == "No plan yet: call write_plan first."


async def test_write_plan_with_errors_writes_nothing(project, click120):
    out = await write_plan(str(project), plan_yaml(click120, color="not_a_color_zz"))
    assert out.startswith("Plan not saved.") and "[error]" in out
    assert not Companion(project).plan_path.exists()
    out = await write_plan(str(project), "version: [")
    assert "invalid YAML" in out and not Companion(project).plan_path.exists()


async def test_write_get_validate_plan(project, click120):
    text = plan_yaml(click120)
    assert (await write_plan(str(project), text)).startswith("Plan saved.")
    assert await get_plan(str(project)) == text
    assert await validate_plan(str(project)) == "Plan is valid."


async def test_build_twice_creates_nothing_the_second_time(project, click120):
    await write_plan(str(project), plan_yaml(click120))
    first = await build(str(project))
    assert "Built 1 song(s)" in first and "Cmd+S" in first and "Show: AI/ete-120/Ete 120" in first
    assert not re.search(r"\b0 function\(s\) created", first)
    second = await build(str(project))
    assert "0 function(s) created" in second and "reused" in second
    ws = Workspace.load(project)
    assert any(p.startswith("AI/ete-120/") for _, _, p in ws.functions())


async def test_build_refuses_a_plan_with_errors(project, click120):
    Companion(project).write_text(Companion(project).plan_path, plan_yaml(click120, color="nope_zz"))
    out = await build(str(project))
    assert out.startswith("Plan has errors") and "nothing was built" in out
    assert not Companion(project).manifest_path.exists()


async def test_preview_creates_then_replaces(fake_qlc, project, click120, monkeypatch):
    monkeypatch.setenv("QSD_QLC_PORT", str(fake_qlc.port))
    await write_plan(str(project), plan_yaml(click120))
    assert "not built yet" in await preview(str(project), "ete-120", "part_1")
    await build(str(project))
    assert "Unknown part 'zz'" in await preview(str(project), "ete-120", "zz")
    assert "Unknown song 'x'" in await preview(str(project), "x", "part_1")

    out = await preview(str(project), "ete-120", "part_1")
    assert 'AI/_preview/ete-120-part_1' in out
    assert "anything unsaved there was replaced" in out
    assert "unsaved changes in" in (preview.__doc__ or "")

    def previews():
        ws = Workspace.load(project)
        return [e for e in ws.engine.findall(q("Function")) if e.get("Path") == "AI/_preview"]

    (show,) = previews()
    fid = int(show.get("ID"))
    assert fake_qlc.status[fid] == "Running" and b"AI/_preview" in fake_qlc.last_project
    tracks = show.findall(q("Track"))
    assert tracks and all(t.get("Name") != "Audio" for t in tracks)
    starts = [int(i.get("StartTime")) for t in tracks for i in t.findall(q("ShowFunction"))]
    assert min(starts) == 0

    fake_qlc.functions = {fid: "x"}
    await preview(str(project), "ete-120", "part_1")
    (again,) = previews()
    assert int(again.get("ID")) == fid
    assert fake_qlc.events.index(f"stop:{fid}") < len(fake_qlc.events) - 1  # stopped before the second load

    assert "Stopped" in await stop()
    assert fake_qlc.status[fid] == "Stopped"

    out = await build(str(project))  # a build removes the preview
    assert previews() == [] and "no longer in the plan" not in out


async def test_preview_shifts_a_late_part(fake_qlc, project, click120, monkeypatch):
    monkeypatch.setenv("QSD_QLC_PORT", str(fake_qlc.port))
    await write_plan(str(project), plan_yaml(click120, part="10-20"))
    await build(str(project))
    await preview(str(project), "ete-120", "10-20")
    ws = Workspace.load(project)
    (show,) = [e for e in ws.engine.findall(q("Function")) if e.get("Path") == "AI/_preview"]
    items = [i for t in show.findall(q("Track")) for i in t.findall(q("ShowFunction"))]
    assert min(int(i.get("StartTime")) for i in items) == 0
    assert max(int(i.get("StartTime")) + int(i.get("Duration")) for i in items) <= 10_000


async def test_load_in_qlc_stops_running_functions_first(fake_qlc, project, monkeypatch):
    monkeypatch.setenv("QSD_QLC_PORT", str(fake_qlc.port))
    fake_qlc.functions = {1: "Show", 2: "Other"}
    fake_qlc.status = {1: "Running"}
    out = await load_in_qlc(str(project))
    assert "Stopped 1 running function(s) first." in out
    assert fake_qlc.status[1] == "Stopped"
    assert fake_qlc.events == ["stop:1", "load"]


async def test_stop_without_name_stops_everything(fake_qlc, monkeypatch):
    monkeypatch.setenv("QSD_QLC_PORT", str(fake_qlc.port))
    fake_qlc.functions = {1: "A", 2: "B"}
    fake_qlc.status = {1: "Running", 2: "Running"}
    assert await stop() == "Stopped 2 running function(s)."
    assert set(fake_qlc.status.values()) == {"Stopped"}


async def test_reattach(project, click120):
    await write_plan(str(project), plan_yaml(click120))
    await build(str(project))
    assert "Unknown manifest keys" in await reattach(str(project), ["nope"])
    ws = Workspace.load(project)
    scene = next(e for e in ws.engine.findall(q("Function")) if e.get("Type") == "Scene" and e.get("Path"))
    scene.set("Name", scene.get("Name") + " edited")
    ws.save(project, backup=False)
    out = await build(str(project))
    assert "detached" in out
    entries = Manifest.load(Companion(project).manifest_path).entries
    key = next(k for k, e in entries.items() if e.detached)
    assert "1 element(s) will be regenerated" in await reattach(str(project), [key])
    assert "detached" not in await build(str(project))


async def test_missing_fixture_definitions_are_reported_first(project, click120, tmp_path, monkeypatch):
    empty = tmp_path / "no-fixtures"
    empty.mkdir()
    monkeypatch.setenv("QSD_FIXTURE_DIRS", str(empty))
    out = await read_rig(str(project))
    assert out.startswith("WARNING:") and "QSD_FIXTURE_DIRS" in out and str(empty) in out
    await write_plan(str(project), plan_yaml(click120))
    checked = await validate_plan(str(project))
    assert "[warning] rig:" in checked and "QSD_FIXTURE_DIRS" in checked
    assert "cannot check `static` on group `Ref Group`: fixture definitions not found" in checked
    built = await build(str(project))
    assert built.startswith("WARNING:") and "QSD_FIXTURE_DIRS" in built


async def test_pydantic_errors_are_readable(project, click120):
    await analyze_song(str(click120), str(project))
    out = await define_positions(str(project), {"front": {"Ref Group": {"pan": 10}}})
    assert "tilt" in out and "pydantic" not in out.lower() and "https://" not in out
    out = await correct_structure(str(project), "ete-120", [{"action": "explode", "part": "x"}])
    assert "https://" not in out and "pydantic" not in out.lower() and "correction #1" in out


async def test_analyze_song_expands_the_user_home(click120, monkeypatch):
    monkeypatch.setenv("HOME", str(click120.parent.parent))
    rel = "~/" + str(click120.relative_to(click120.parent.parent))
    out = await analyze_song(rel)
    assert "BPM" in out
