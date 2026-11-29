"""Serveur MCP « lumiere » (stdio) : kit, analyse, démo J0 et pilotage de QLC+."""

from __future__ import annotations

import asyncio
import functools
import logging
import xml.etree.ElementTree as ET
from pathlib import Path

import soundfile as sf
from mcp.server.mcpserver import MCPServer

from lumiere.audio import analysis as audio_analysis
from lumiere.qlc.bridge import FunctionInfo, QlcBridge, QlcUnavailable
from lumiere.qlc.functions import (
    ShowItem,
    ShowTrack,
    VcButton,
    add_audio,
    add_scene,
    add_show,
    add_vc_page,
    remove_vc_page,
)
from lumiere.qlc.workspace import Workspace
from lumiere.rig.library import FixtureLibrary
from lumiere.rig.model import RigModel, build_rig, summarize_rig

logging.getLogger("httpx").setLevel(logging.WARNING)

mcp = MCPServer("lumiere")

DEMO_PATH = "IA/Démo"
DEMO_NAME = "Démo"
VC_TITLE = "IA – Démo"

# (nom, rouge, vert, bleu, blanc)
PALETTE = [
    ("rouge", 255, 0, 0, 0),
    ("bleu", 0, 0, 255, 0),
    ("ambre", 255, 120, 0, 0),
    ("blanc", 255, 255, 255, 255),
    ("vert", 0, 255, 0, 0),
    ("magenta", 255, 0, 255, 0),
]


def _audio_formats() -> str:
    available = sf.available_formats()
    return ", ".join(f.lower() for f in ("WAV", "FLAC", "OGG", "MP3", "AIFF") if f in available)


def _safe(fn):
    """Transforme toute erreur en phrase française : jamais de traceback vers Claude."""

    @functools.wraps(fn)
    async def wrapper(*args, **kwargs) -> str:
        try:
            return await fn(*args, **kwargs)
        except (QlcUnavailable, TimeoutError) as exc:
            return str(exc)
        except sf.LibsndfileError:
            return f"Format audio non pris en charge. Formats acceptés : {_audio_formats()}."
        except FileNotFoundError as exc:
            return f"Fichier introuvable : {exc.filename or exc}"
        except ET.ParseError as exc:
            return f"Le fichier projet n'est pas un XML valide ({exc})."
        except OSError as exc:
            return f"Fichier illisible : {exc.filename or ''} ({exc.strerror or exc})".replace(" ()", "")
        except Exception as exc:  # noqa: BLE001 - frontière de l'outil
            return f"Erreur inattendue : {type(exc).__name__}: {exc}"

    return wrapper


def _tool(fn):
    return mcp.tool()(_safe(fn))


def _clean(text: str) -> str:
    return text.replace("|", "-")


@_tool
async def read_rig(project_path: str) -> str:
    """Décrit le kit d'un projet QLC+ (.qxw) : projecteurs, capacités, groupes."""
    rig = build_rig(Path(project_path), FixtureLibrary())
    return summarize_rig(rig)


@_tool
async def analyze_song(audio_path: str) -> str:
    """Analyse un morceau (tempo, temps, parties, énergie) et en donne un résumé."""
    result = await asyncio.to_thread(audio_analysis.analyze_song, Path(audio_path))
    return audio_analysis.summarize_analysis(result)


def _color_values(rig: RigModel, fixture_ids: list[int], color) -> dict[tuple[int, int], int]:
    _, r, g, b, w = color
    wanted = {"red": r, "green": g, "blue": b, "white": w, "dimmer": 255}
    values: dict[tuple[int, int], int] = {}
    for fid in fixture_ids:
        fixture = rig.fixtures.get(fid)
        if fixture is None:
            continue
        has_rgb = {"red", "green", "blue"} <= {c.kind for c in fixture.channels}
        for idx, channel in enumerate(fixture.channels):
            if channel.kind == "dimmer":
                values[(fid, idx)] = 255
            elif has_rgb and channel.kind in wanted:
                values[(fid, idx)] = wanted[channel.kind]
    return values


@_tool
async def build_demo(project_path: str, audio_path: str) -> str:
    """Construit la démo J0 dans le projet : scènes, Show « IA/Démo » calé sur le morceau, page de console."""
    project = Path(project_path)
    audio = Path(audio_path)
    if not project.is_file():
        return f"Projet introuvable : {project_path}"
    if not audio.is_file():
        return f"Fichier audio introuvable : {audio_path}"

    ws = Workspace.load(project)
    previous = ws.generated_ids()
    ws.remove_generated()
    remove_vc_page(ws, VC_TITLE)
    rig = build_rig(project, FixtureLibrary())
    song = await asyncio.to_thread(audio_analysis.analyze_song, audio)

    targets: list[tuple[str, list[int]]] = [
        (g.name or f"Groupe {g.id}", g.fixture_ids) for g in rig.groups if g.fixture_ids
    ]
    if not targets:
        targets = [(f.name, [f.id]) for f in sorted(rig.fixtures.values(), key=lambda f: f.id)]

    scene_ids: list[int] = []
    scene_names: list[str] = []
    for i, (name, ids) in enumerate(targets):
        color = PALETTE[i % len(PALETTE)]
        values = _color_values(rig, ids, color)
        if not values:
            continue
        label = f"{_clean(name)} – {color[0]}"
        scene_ids.append(add_scene(ws, label, DEMO_PATH, values, function_id=previous.pop((DEMO_PATH, label), None)))
        scene_names.append(label)
    if not scene_ids:
        return "Aucun projecteur pilotable trouvé dans le projet : rien n'a été généré."

    audio_id = add_audio(
        ws, _clean(audio.stem), DEMO_PATH, audio,
        function_id=previous.pop((DEMO_PATH, _clean(audio.stem)), None),
    )
    audio_ms = round(song.duration * 1000)
    light = ShowTrack("Lumière")
    for i, section in enumerate(song.sections):
        start = round(section.start * 1000)
        light.items.append(
            ShowItem(scene_ids[i % len(scene_ids)], start, max(1, round(section.end * 1000) - start))
        )
    show_end = max([audio_ms] + [it.start_ms + it.duration_ms for it in light.items])
    add_show(
        ws, DEMO_NAME, DEMO_PATH, song.tempo or 120,
        [ShowTrack("Audio", [ShowItem(audio_id, 0, audio_ms)]), light],
        function_id=previous.pop((DEMO_PATH, DEMO_NAME), None),
    )
    add_vc_page(ws, VC_TITLE, [VcButton(n, sid) for n, sid in zip(scene_names, scene_ids)])
    backup = ws.save(project, backup=True)

    return (
        f"Démo générée dans {project.name} sous {DEMO_PATH} : {len(scene_ids)} scène(s), "
        f"{len(song.sections)} partie(s), Show « {DEMO_NAME} » de {show_end / 1000:.1f} s "
        f"(lance « {DEMO_PATH}/{DEMO_NAME} »), page de console « {VC_TITLE} ».\n"
        f"Sauvegarde de l'ancien projet : {backup if backup else 'aucune'}.\n"
        "Si tu avais des modifications non enregistrées dans QLC+, elles seront perdues au prochain "
        "chargement : enregistre-les avant de lancer load_in_qlc."
    )


@_tool
async def load_in_qlc(project_path: str) -> str:
    """Charge le projet dans QLC+ en marche (interface web activée avec -w)."""
    xml = Path(project_path).read_bytes()
    bridge = QlcBridge.from_env()
    await bridge.load_project(xml)
    count = len(await bridge.list_functions())
    plural = "fonction" if count == 1 else "fonctions"
    return (
        f"Projet chargé dans QLC+ ({count} {plural}).\n"
        "QLC+ garde le nom du fichier ouvert au lancement : n'enregistre pas avec ⌘S sauf si c'est "
        "ce même projet ; sinon relance QLC+ avec -o <projet> -w."
    )


@_tool
async def list_qlc_functions() -> str:
    """Liste les fonctions du projet actuellement chargé dans QLC+."""
    functions = await QlcBridge.from_env().list_functions()
    if not functions:
        return "Aucune fonction dans le projet chargé."
    return "\n".join(f"- {f.id} : {f.name}" for f in functions)


def _resolve(functions: list[FunctionInfo], query: str) -> FunctionInfo | str:
    """Résout une fonction par nom exact.

    QLC+ (getFunctionsList) ne renvoie que le nom nu, sans chemin : on essaie donc
    la requête telle quelle, puis son dernier segment (« IA/Démo/Démo » -> « Démo »),
    puis un identifiant numérique. Si plusieurs fonctions portent ce nom, on refuse
    de deviner et on liste les identifiants à utiliser.
    """
    query = query.strip()
    candidates = [query, query.rsplit("/", 1)[-1]]
    for cand in candidates:
        matches = [f for f in functions if f.name == cand]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            ids = ", ".join(str(f.id) for f in matches)
            return f"Plusieurs fonctions s'appellent « {cand} » (identifiants {ids}) : passe son numéro (ex. play(\"{matches[0].id}\"))."
    if query.isdigit():
        matches = [f for f in functions if f.id == int(query)]
        if matches:
            return matches[0]
    return f"Aucune fonction nommée « {query} » dans QLC+. Utilise list_qlc_functions pour voir les noms."


async def _set_running(function_name: str, running: bool) -> str:
    bridge = QlcBridge.from_env()
    found = _resolve(await bridge.list_functions(), function_name)
    if isinstance(found, str):
        return found
    await bridge.set_function_running(found.id, running)
    return f"Fonction « {found.name} » {'lancée' if running else 'arrêtée'}."


@_tool
async def play(function_name: str) -> str:
    """Lance une fonction QLC+ par son nom (ex. « IA/Démo/Démo » ou « Démo »)."""
    return await _set_running(function_name, True)


@_tool
async def stop(function_name: str) -> str:
    """Arrête une fonction QLC+ par son nom."""
    return await _set_running(function_name, False)


def main() -> None:
    mcp.run()
