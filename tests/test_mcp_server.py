import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from lumiere.mcp_server import (
    analyze_song,
    build_demo,
    list_qlc_functions,
    load_in_qlc,
    mcp,
    play,
    read_rig,
    stop,
)
from lumiere.qlc.workspace import Workspace, q


@pytest.fixture(autouse=True)
def env(data, tmp_path, monkeypatch):
    monkeypatch.setenv("LUMIERE_FIXTURE_DIRS", str(data))
    monkeypatch.chdir(tmp_path)  # the analysis cache is relative to the current directory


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
    assert {"read_rig", "analyze_song", "build_demo", "load_in_qlc",
            "list_qlc_functions", "play", "stop"} <= names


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
    assert "BPM" in out
    assert "File not found:" in await analyze_song(str(click120) + ".nope")


async def test_load_in_qlc_unavailable_message(project, monkeypatch):
    monkeypatch.setenv("LUMIERE_QLC_PORT", "1")
    msg = await load_in_qlc(str(project))
    assert "-w" in msg and "Traceback" not in msg


async def test_build_demo_then_load(fake_qlc, reference_copy, click120, monkeypatch):
    monkeypatch.setenv("LUMIERE_QLC_PORT", str(fake_qlc.port))
    report = await build_demo(str(reference_copy), str(click120))
    assert "AI/Demo" in report and "scene(s)" in report and "QLC+" in report
    fake_qlc.functions = {1: "Demo"}
    msg = await load_in_qlc(str(reference_copy))
    assert msg.startswith("Project loaded into QLC+ (1 function).")
    assert "QLC+ keeps the file name it was started with" in msg and "-o <project> -w" in msg
    assert b"AI/" in fake_qlc.last_project


async def test_build_demo_content_and_idempotent(reference_copy, click120):
    await build_demo(str(reference_copy), str(click120))
    first = Workspace.load(reference_copy)
    await build_demo(str(reference_copy), str(click120))
    ws = Workspace.load(reference_copy)
    gen = [f for f in ws.functions() if f[2].startswith("AI/")]
    assert len(gen) == len([f for f in first.functions() if f[2].startswith("AI/")])
    types = sorted(t for _, t, _ in gen)
    assert types.count("Show") == 1 and types.count("Audio") == 1 and types.count("Scene") >= 1
    assert "AI/Demo/Demo" in [p for _, t, p in gen if t == "Show"]
    scene = next(f for f in ws.engine.findall(q("Function")) if f.get("Type") == "Scene")
    assert scene.find(q("FixtureVal")) is not None
    vc = ws.root.find(q("VirtualConsole"))
    assert any(f.get("Caption") == "AI – Demo" for f in vc.iter(q("Frame")))
    assert list(reference_copy.parent.glob("*.bak.qxw"))


async def test_build_demo_errors(reference_copy, click120, tmp_path):
    assert "Project not found" in await build_demo(str(tmp_path / "x.qxw"), str(click120))
    assert "Audio file not found" in await build_demo(str(reference_copy), str(tmp_path / "x.wav"))


async def test_list_play_stop(fake_qlc, monkeypatch):
    monkeypatch.setenv("LUMIERE_QLC_PORT", str(fake_qlc.port))
    fake_qlc.functions = {3: "Demo", 4: "Autre"}
    assert "Demo" in await list_qlc_functions()
    assert "started" in await play("AI/Demo/Demo")
    assert fake_qlc.status[3] == "Running"
    assert "stopped" in await stop("Demo")
    assert fake_qlc.status[3] == "Stopped"
    out = await play("Inconnue")
    assert "No function named" in out and "Traceback" not in out


async def test_unavailable_everywhere(monkeypatch):
    monkeypatch.setenv("LUMIERE_QLC_PORT", "1")
    for out in (await list_qlc_functions(), await play("x"), await stop("x")):
        assert "-w" in out


async def test_build_demo_keeps_user_buttons_and_ids(reference_copy, click120):
    await build_demo(str(reference_copy), str(click120))
    ws = Workspace.load(reference_copy)
    gen = ws.generated_ids()
    scene_name, scene_id = next((n, i) for (p, n), i in gen.items() if n != "Demo" and n != click120.stem)
    vc = ws.root.find(q("VirtualConsole"))
    user_frame = next(f for f in vc.findall(q("Frame")) if f.get("Caption") != "AI – Demo")
    btn = ET.SubElement(user_frame, q("Button"), {"Caption": "Mon bouton", "ID": "99"})
    ET.SubElement(btn, q("WindowState"), {"Visible": "True", "X": "0", "Y": "0", "Width": "10", "Height": "10"})
    ET.SubElement(btn, q("Function"), {"ID": str(scene_id)})
    ws.save(reference_copy, backup=False)

    await build_demo(str(reference_copy), str(click120))
    await build_demo(str(reference_copy), str(click120))
    ws2 = Workspace.load(reference_copy)
    assert ws2.generated_ids() == gen
    mine = next(b for b in ws2.root.iter(q("Button")) if b.get("Caption") == "Mon bouton")
    target = int(mine.find(q("Function")).get("ID"))
    assert target == scene_id
    assert any(i == target and p.endswith(scene_name) for i, _, p in ws2.functions())


async def test_ambiguity_message_mentions_id(fake_qlc, monkeypatch):
    monkeypatch.setenv("LUMIERE_QLC_PORT", str(fake_qlc.port))
    fake_qlc.functions = {3: "Demo", 4: "Demo"}
    out = await play("Demo")
    assert "3, 4" in out and 'play("3")' in out


async def test_clean_pipe_not_slash():
    from lumiere.mcp_server import _clean

    assert _clean("a|b") == "a-b"


async def test_unsupported_audio_message(reference_copy, tmp_path):
    bad = tmp_path / "x.m4a"
    bad.write_bytes(b"junk")
    out = await build_demo(str(reference_copy), str(bad))
    assert "Unsupported audio format. Supported:" in out and "wav" in out and "flac" in out
    assert "Unexpected error" not in out


async def test_unavailable_exact_message(monkeypatch):
    monkeypatch.setenv("LUMIERE_QLC_PORT", "1")
    assert await list_qlc_functions() == (
        "QLC+ is not answering on 127.0.0.1:1. Start QLC+ with the -w option (web access enabled)."
    )


async def test_load_in_qlc_exact_message(fake_qlc, reference_copy, monkeypatch):
    monkeypatch.setenv("LUMIERE_QLC_PORT", str(fake_qlc.port))
    fake_qlc.functions = {1: "A", 2: "B"}
    assert await load_in_qlc(str(reference_copy)) == (
        "Project loaded into QLC+ (2 functions). Warning: QLC+ keeps the file name it was "
        "started with — do not save with Cmd+S unless it is this same project; otherwise "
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

    import lumiere

    bad = []
    for path in Path(lumiere.__file__).parent.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                hits = _french_hits(node.value)
                if hits:
                    bad.append((path.name, node.lineno, hits))
    assert not bad, bad


def test_httpx_logs_silenced():
    import logging

    assert logging.getLogger("httpx").level == logging.WARNING
