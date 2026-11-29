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
    monkeypatch.chdir(tmp_path)  # le cache d'analyse est relatif au dossier courant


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
    assert "projecteur" in out and "PAR 1" in out


async def test_read_rig_missing_and_broken(tmp_path):
    assert "introuvable" in await read_rig(str(tmp_path / "nope.qxw"))
    bad = tmp_path / "bad.qxw"
    bad.write_text("<Workspace")
    out = await read_rig(str(bad))
    assert "XML" in out and "Traceback" not in out


async def test_analyze_song(click120):
    out = await analyze_song(str(click120))
    assert "BPM" in out
    assert "introuvable" in await analyze_song(str(click120) + ".nope")


async def test_load_in_qlc_unavailable_message(project, monkeypatch):
    monkeypatch.setenv("LUMIERE_QLC_PORT", "1")
    msg = await load_in_qlc(str(project))
    assert "-w" in msg and "Traceback" not in msg


async def test_build_demo_then_load(fake_qlc, reference_copy, click120, monkeypatch):
    monkeypatch.setenv("LUMIERE_QLC_PORT", str(fake_qlc.port))
    report = await build_demo(str(reference_copy), str(click120))
    assert "IA/Démo" in report and "scène" in report and "QLC+" in report
    fake_qlc.functions = {1: "Démo"}
    msg = await load_in_qlc(str(reference_copy))
    assert "Projet chargé dans QLC+ (1 fonction)." in msg
    assert "garde le nom du fichier ouvert au lancement" in msg and "-o <projet> -w" in msg
    assert b"IA/" in fake_qlc.last_project


async def test_build_demo_content_and_idempotent(reference_copy, click120):
    await build_demo(str(reference_copy), str(click120))
    first = Workspace.load(reference_copy)
    await build_demo(str(reference_copy), str(click120))
    ws = Workspace.load(reference_copy)
    gen = [f for f in ws.functions() if f[2].startswith("IA/")]
    assert len(gen) == len([f for f in first.functions() if f[2].startswith("IA/")])
    types = sorted(t for _, t, _ in gen)
    assert types.count("Show") == 1 and types.count("Audio") == 1 and types.count("Scene") >= 1
    assert "IA/Démo/Démo" in [p for _, t, p in gen if t == "Show"]
    scene = next(f for f in ws.engine.findall(q("Function")) if f.get("Type") == "Scene")
    assert scene.find(q("FixtureVal")) is not None
    vc = ws.root.find(q("VirtualConsole"))
    assert any(f.get("Caption") == "IA – Démo" for f in vc.iter(q("Frame")))
    assert list(reference_copy.parent.glob("*.bak.qxw"))


async def test_build_demo_errors(reference_copy, click120, tmp_path):
    assert "introuvable" in await build_demo(str(tmp_path / "x.qxw"), str(click120))
    assert "introuvable" in await build_demo(str(reference_copy), str(tmp_path / "x.wav"))


async def test_list_play_stop(fake_qlc, monkeypatch):
    monkeypatch.setenv("LUMIERE_QLC_PORT", str(fake_qlc.port))
    fake_qlc.functions = {3: "Démo", 4: "Autre"}
    assert "Démo" in await list_qlc_functions()
    assert "lancé" in await play("IA/Démo/Démo")
    assert fake_qlc.status[3] == "Running"
    assert "arrêté" in await stop("Démo")
    assert fake_qlc.status[3] == "Stopped"
    out = await play("Inconnue")
    assert "Aucune fonction" in out and "Traceback" not in out


async def test_unavailable_everywhere(monkeypatch):
    monkeypatch.setenv("LUMIERE_QLC_PORT", "1")
    for out in (await list_qlc_functions(), await play("x"), await stop("x")):
        assert "-w" in out


async def test_build_demo_keeps_user_buttons_and_ids(reference_copy, click120):
    await build_demo(str(reference_copy), str(click120))
    ws = Workspace.load(reference_copy)
    gen = ws.generated_ids()
    scene_name, scene_id = next((n, i) for (p, n), i in gen.items() if n != "Démo" and n != click120.stem)
    vc = ws.root.find(q("VirtualConsole"))
    user_frame = next(f for f in vc.findall(q("Frame")) if f.get("Caption") != "IA – Démo")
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
    fake_qlc.functions = {3: "Démo", 4: "Démo"}
    out = await play("Démo")
    assert "3, 4" in out and 'play("3")' in out


async def test_clean_pipe_not_slash():
    from lumiere.mcp_server import _clean

    assert _clean("a|b") == "a-b"


async def test_unsupported_audio_message(reference_copy, tmp_path):
    bad = tmp_path / "x.m4a"
    bad.write_bytes(b"junk")
    out = await build_demo(str(reference_copy), str(bad))
    assert "Format audio non pris en charge" in out and "wav" in out and "flac" in out
    assert "Erreur inattendue" not in out


def test_httpx_logs_silenced():
    import logging

    assert logging.getLogger("httpx").level == logging.WARNING
