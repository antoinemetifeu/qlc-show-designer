# Lumière — Plan 1 : fondations et validation technique (J0)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Poser les fondations du projet et lever les inconnues techniques du jalon J0 : lire un kit depuis un projet QLC+ 5, analyser un morceau, écrire un projet minimal que QLC+ 5 ouvre, le charger à chaud et le faire jouer, le tout exposé via un serveur MCP utilisable depuis Claude Code.

**Architecture:** Paquet Python `lumiere` en quatre modules indépendants (`rig`, `audio`, `qlc`, `mcp_server`). Les formats QLC+ 5 non documentés (Show, Audio, console virtuelle) sont appris sur un fichier de référence enregistré par QLC+ lui-même, qui devient la source de vérité des tests. Le plan lumière, le compilateur, le manifeste et le skill font l'objet des plans suivants (J1+).

**Tech Stack:** Python 3.12 via `uv` ; `mcp` (SDK officiel, FastMCP, stdio) ; `librosa`, `numpy`, `soundfile` ; `websockets`, `httpx` ; `pydantic` v2 ; tests `pytest`, `pytest-asyncio`, `aiohttp` (faux serveur QLC+). Structure optionnelle : `all-in-one-infer` ou `all-in-one-mps`.

**Spec:** `docs/superpowers/specs/2026-11-29-agent-eclairagiste-qlcplus-design.md`

## Global Constraints

- Cible unique : QLC+ 5 (5.3.x). Pas de compatibilité QLC+ 4.
- Mac Apple Silicon (arm64). Python du projet ≥ 3.12 géré par `uv` ; ne jamais utiliser le Python système (3.9).
- Interface web QLC+ : port par défaut `9999`, WebSocket `/qlcplusWS`, commandes `QLC+API|<cmd>|<args…>`, réponses `QLC+API|<cmd>|<valeurs…>` séparées par `|`.
- `/loadProject` : `POST` du XML du projet en corps brut (accepté hors multipart), puis `isProjectLoaded` répond `true`/`false`. Sans `--web-auth`, aucune authentification.
- Bibliothèques de projecteurs : `/Applications/QLC+*.app/Contents/Resources/Fixtures` et `~/Library/Application Support/QLC+/Fixtures`, surchargeables par la variable `LUMIERE_FIXTURE_DIRS` (chemins séparés par `:`).
- Tout ce que l'outil écrit dans un projet QLC+ est rangé sous le chemin de fonctions `IA/…` et ne modifie jamais le kit ni les éléments non générés.
- Sauvegarde horodatée `<projet>.<AAAAMMJJ-HHMMSS>.bak.qxw` à côté du projet avant toute écriture.
- Messages destinés à l'utilisateur (sorties des outils MCP) en français.
- Tout tourne en local ; aucun appel réseau sauf vers QLC+ en `127.0.0.1`.

## Review Focus

- QLC+ non lancé, lancé sans `-w`, ou port occupé : les outils MCP répondent par une phrase claire en français (comment lancer QLC+ avec `-w`), jamais une trace Python. → Task 4 et Task 6.
- Projecteur du projet introuvable dans les bibliothèques (définition perso absente) : le kit se lit quand même, le projecteur est marqué `capabilities={"inconnu"}` et signalé dans le résumé. → Task 2.
- Chemins avec espaces et accents (`~/Library/Application Support/…`, `Mes morceaux/Été.wav`) : tout fonctionne. → Task 2 et Task 3.
- Audio sans pulsation (silence, nappe) ou très court (< 5 s) : l'analyse renvoie `beats=[]`, `tempo=0.0`, une seule partie couvrant tout, sans exception. → Task 3.
- Nom de fonction QLC+ contenant `|` (casse le découpage de `getFunctionsList`) : le pont ne plante pas et l'écrivain refuse de générer de tels noms. → Task 4 et Task 5.

---

## Structure des fichiers

```
pyproject.toml
.mcp.json                         # enregistre le serveur MCP pour Claude Code (projet)
src/lumiere/__init__.py
src/lumiere/rig/fixture_def.py    # lecture des .qxf → FixtureDef
src/lumiere/rig/library.py        # recherche des .qxf dans les bibliothèques
src/lumiere/rig/model.py          # RigModel, build_rig(), summarize_rig()
src/lumiere/audio/analysis.py     # SongAnalysis, analyze_song() (librosa)
src/lumiere/audio/structure.py    # adaptateur All-In-One optionnel
src/lumiere/audio/cache.py        # cache par empreinte du fichier
src/lumiere/qlc/bridge.py         # client WebSocket + /loadProject
src/lumiere/qlc/workspace.py      # lecture/écriture XML du .qxw, ids, sauvegarde
src/lumiere/qlc/functions.py      # ajout Scene / Audio / Show / page VC
src/lumiere/mcp_server.py         # outils MCP
tests/data/Generic-Generic-RGB.qxf        # copié du dépôt QLC+
tests/data/Test-MovingHead.qxf            # écrit à la main (style <Group>)
tests/data/reference_v5.qxw               # enregistré par QLC+ 5 (Task 5)
tests/data/rig_simple.qxw                 # 4 PAR RGB + 2 lyres + 1 groupe
tests/...
docs/notes/j0-validation.md               # constats de la validation
```

---

### Task 1 : Socle du projet

**Files:**
- Create: `pyproject.toml`, `src/lumiere/__init__.py`, `tests/test_smoke.py`, `.gitignore`

**Interfaces:**
- Produces: paquet installable `lumiere`, script `lumiere-mcp = "lumiere.mcp_server:main"`, `lumiere.__version__ = "0.1.0"`.

- [ ] **Step 1 : Initialiser** — `git init`, `uv init --package --name lumiere --python 3.12`, déplacer le code sous `src/lumiere`. `.gitignore` : `.venv/`, `__pycache__/`, `.lumiere/`, `*.bak.qxw`, `.DS_Store`.
- [ ] **Step 2 : Dépendances** — `uv add mcp librosa numpy soundfile websockets httpx pydantic` ; `uv add --dev pytest pytest-asyncio aiohttp` ; `[tool.pytest.ini_options] asyncio_mode = "auto"`.
- [ ] **Step 3 : Test de fumée**

```python
def test_version():
    import lumiere
    assert lumiere.__version__ == "0.1.0"
```

- [ ] **Step 4 : Lancer** — `uv run pytest -q` → `1 passed`.
- [ ] **Step 5 : Commit** — `git commit -m "chore: socle du projet lumiere"`

---

### Task 2 : Lecture du kit (projecteurs, capacités, groupes)

**Files:**
- Create: `src/lumiere/rig/fixture_def.py`, `src/lumiere/rig/library.py`, `src/lumiere/rig/model.py`
- Create: `tests/data/Generic-Generic-RGB.qxf` (copie de `resources/fixtures/Generic/Generic-Generic-RGB.qxf` du dépôt `mcallegari/qlcplus`), `tests/data/Test-MovingHead.qxf`, `tests/data/rig_simple.qxw`
- Test: `tests/rig/test_fixture_def.py`, `tests/rig/test_model.py`

**Interfaces:**
- Produces:
  - `ChannelDef(name: str, kind: str)` — `kind` ∈ `dimmer, red, green, blue, white, amber, uv, pan, pan_fine, tilt, tilt_fine, strobe, color_wheel, gobo, zoom, speed, other`
  - `FixtureDef(manufacturer: str, model: str, type: str, modes: dict[str, list[ChannelDef]])`
  - `parse_fixture_def(path: Path) -> FixtureDef`
  - `FixtureLibrary(dirs: list[Path] | None = None)` ; `.find(manufacturer: str, model: str) -> FixtureDef | None` ; `default_fixture_dirs() -> list[Path]`
  - `Fixture(id: int, name: str, manufacturer: str, model: str, mode: str, universe: int, address: int, channels: list[ChannelDef], capabilities: set[str])`
  - `Group(id: int, name: str, fixture_ids: list[int])`
  - `RigModel(fixtures: dict[int, Fixture], groups: list[Group], warnings: list[str])`
  - `build_rig(project: Path, library: FixtureLibrary) -> RigModel`
  - `summarize_rig(rig: RigModel) -> str` (français, compact)

Règles de traduction d'un canal `.qxf` en `kind` (deux styles coexistent dans la bibliothèque) :
- Attribut `Preset` : `IntensityMasterDimmer`/`IntensityDimmer`→dimmer ; `IntensityRed|Green|Blue|White|Amber|UV`→couleur ; `PositionPan`→pan ; `PositionPanFine`→pan_fine ; idem tilt ; préfixe `ShutterStrobe`→strobe ; préfixe `ColorWheel`/`ColorMacro`→color_wheel ; préfixe `GoboWheel`→gobo ; préfixe `BeamZoom`→zoom ; préfixe `Speed`→speed.
- Élément `<Group Byte="0|1">` : `Intensity` + `<Colour>Red…` → couleur, sinon dimmer ; `Pan`/`Tilt` (Byte 1 → `_fine`) ; `Shutter`→strobe ; `Colour`→color_wheel ; `Gobo`→gobo ; `Beam` dont le nom contient « zoom »→zoom ; `Speed`→speed.
- Le reste → `other`.

Capacités d'un projecteur (`capabilities`) : `rgb` (red+green+blue), `white`, `dimmer`, `pan_tilt`, `strobe`, `color_wheel`, `gobo`, `zoom` ; `{"inconnu"}` si la définition est introuvable.

Dans le `.qxw` : `Workspace/Engine/Fixture` (`Manufacturer, Model, Mode, ID, Name, Universe, Address, Channels`) et `Workspace/Engine/FixtureGroup` (attribut `ID`, `<Name>`, éléments `<Head Fixture="…">`). Espace de noms XML éventuel (`http://www.qlcplus.org/Workspace`) à gérer.

- [ ] **Step 1 : Écrire les données de test** — `Test-MovingHead.qxf` : modèle « Test Spot », mode « 9ch » : Pan, Pan fine, Tilt, Tilt fine, Speed, Dimmer, Shutter, Colour wheel, Gobo (style `<Group>`). `rig_simple.qxw` : 4 « Generic RGB » mode « RGB Dimmer » (ID 0–3, adresses 0,4,8,12), 2 « Test Spot » (ID 4–5, adresses 16, 25), 1 projecteur « Acme Ghost » absent des bibliothèques (ID 6), groupe ID 0 « Contres » = fixtures 0–3. Chemin des tests contenant un dossier `Été avec espaces/` (créé via `tmp_path`).
- [ ] **Step 2 : Tests en échec**

```python
def test_generic_rgb_modes(data):
    fd = parse_fixture_def(data / "Generic-Generic-RGB.qxf")
    assert [c.kind for c in fd.modes["RGB Dimmer"]] == ["red", "green", "blue", "dimmer"]

def test_moving_head_group_style(data):
    fd = parse_fixture_def(data / "Test-MovingHead.qxf")
    kinds = [c.kind for c in fd.modes["9ch"]]
    assert kinds == ["pan", "pan_fine", "tilt", "tilt_fine", "speed", "dimmer", "strobe", "color_wheel", "gobo"]

def test_build_rig(rig_in_accented_dir, library):
    rig = build_rig(rig_in_accented_dir, library)
    assert rig.fixtures[0].capabilities == {"rgb", "dimmer"}
    assert {"pan_tilt", "strobe", "gobo", "color_wheel", "dimmer"} <= rig.fixtures[4].capabilities
    assert rig.fixtures[6].capabilities == {"inconnu"}
    assert any("Acme Ghost" in w for w in rig.warnings)
    assert rig.groups == [Group(id=0, name="Contres", fixture_ids=[0, 1, 2, 3])]

def test_summary_fr(rig_in_accented_dir, library):
    s = summarize_rig(build_rig(rig_in_accented_dir, library))
    assert "Contres" in s and "introuvable" in s
```

- [ ] **Step 3 : Vérifier l'échec** — `uv run pytest tests/rig -q` → erreurs d'import.
- [ ] **Step 4 : Implémenter** avec `xml.etree.ElementTree` (pas de dépendance). `FixtureLibrary` indexe paresseusement les `.qxf` par (fabricant, modèle) en lisant uniquement les balises `Manufacturer`/`Model`.
- [ ] **Step 5 : Vérifier** — `uv run pytest tests/rig -q` → tout passe.
- [ ] **Step 6 : Commit** — `git commit -m "feat(rig): lecture du kit QLC+ et des capacités"`

---

### Task 3 : Analyse audio (librosa) + structure optionnelle + cache

**Files:**
- Create: `src/lumiere/audio/analysis.py`, `src/lumiere/audio/structure.py`, `src/lumiere/audio/cache.py`
- Test: `tests/audio/test_analysis.py`, `tests/audio/conftest.py` (génère les sons)

**Interfaces:**
- Produces:
  - `Section(label: str, start: float, end: float)` (pydantic)
  - `SongAnalysis(path: str, duration: float, tempo: float, beats: list[float], downbeats: list[float], sections: list[Section], energy: list[float], onsets: list[float], structure_source: Literal["allin1", "librosa"])` — `energy` = RMS normalisé 0–1, une valeur par beat.
  - `analyze_song(path: Path, cache_dir: Path | None = None, use_allin1: bool = True) -> SongAnalysis`
  - `summarize_analysis(a: SongAnalysis) -> str` (français : tempo, durée, parties avec temps mm:ss et énergie moyenne)
  - `structure.analyze_structure(path: Path) -> tuple[list[float], list[Section]] | None` — `None` si All-In-One absent ou en échec.

Choix fixés : chargement `librosa.load(sr=22050, mono=True)` ; tempo/beats `librosa.beat.beat_track` ; onsets `librosa.onset.onset_detect(units="time")`. Sans All-In-One : downbeats = un beat sur 4 ; parties non étiquetées par `librosa.segment.agglomerative` sur chroma synchronisé aux beats, `k = clamp(round(durée/25), 2, 10)`, étiquettes `partie_1…n`. Parties contiguës, première à 0, dernière à `duration`. Audio < 5 s ou sans beat : `tempo=0.0`, `beats=[]`, une seule section `partie_1`. Cache : `cache_dir/<sha256 du fichier>.json` (défaut `.lumiere/cache/analysis` dans le dossier courant).

- [ ] **Step 1 : Sons de test** (conftest) — clic 120 BPM de 30 s (impulsions de 10 ms à 1 kHz toutes les 0,5 s, sr 22050) écrit en WAV dans `tmp_path/"Mes morceaux"/"Été 120.wav"` ; silence de 3 s ; bruit rose de 20 s.
- [ ] **Step 2 : Tests en échec**

```python
def test_click_120(click120):
    a = analyze_song(click120, use_allin1=False)
    assert abs(a.tempo - 120) < 2
    gaps = np.diff(a.beats)
    assert np.median(gaps) == pytest.approx(0.5, abs=0.02)
    assert a.sections[0].start == 0 and a.sections[-1].end == pytest.approx(a.duration)
    assert all(s.end == n.start for s, n in zip(a.sections, a.sections[1:]))
    assert len(a.energy) == len(a.beats)
    assert a.structure_source == "librosa"

def test_silence_short(silence3s):
    a = analyze_song(silence3s, use_allin1=False)
    assert a.tempo == 0.0 and a.beats == [] and len(a.sections) == 1

def test_cache_hit(click120, tmp_path, monkeypatch):
    analyze_song(click120, cache_dir=tmp_path, use_allin1=False)
    monkeypatch.setattr("librosa.beat.beat_track", lambda *a, **k: pytest.fail("recalcul"))
    analyze_song(click120, cache_dir=tmp_path, use_allin1=False)

def test_allin1_absent_falls_back(click120, monkeypatch):
    monkeypatch.setattr("lumiere.audio.structure.analyze_structure", lambda p: None)
    assert analyze_song(click120).structure_source == "librosa"

def test_summary_fr(click120):
    s = summarize_analysis(analyze_song(click120, use_allin1=False))
    assert "120" in s and "BPM" in s and "partie_1" in s
```

- [ ] **Step 3 : Vérifier l'échec** — `uv run pytest tests/audio -q`.
- [ ] **Step 4 : Implémenter** `analysis.py`, `cache.py`, `structure.py` (import paresseux, toute exception → `None`).
- [ ] **Step 5 : Vérifier** — `uv run pytest tests/audio -q` → tout passe.
- [ ] **Step 6 : Essai All-In-One (manuel, non bloquant)** — dans une branche d'essai : `uv add --optional structure all-in-one-infer` ; analyser un vrai morceau ; si échec d'installation ou d'exécution, essayer `all-in-one-mps`. Consigner dans `docs/notes/j0-validation.md` : paquet retenu, temps de calcul pour 4 min, qualité des étiquettes sur 2 morceaux. Garder le paquet retenu comme extra optionnel `structure`.
- [ ] **Step 7 : Commit** — `git commit -m "feat(audio): analyse librosa, structure optionnelle, cache"`

---

### Task 4 : Pont QLC+ (WebSocket + /loadProject)

**Files:**
- Create: `src/lumiere/qlc/bridge.py`
- Test: `tests/qlc/test_bridge.py`, `tests/qlc/fake_qlc.py` (faux serveur aiohttp : `GET /qlcplusWS` en WebSocket, `POST /loadProject`)

**Interfaces:**
- Produces:
  - `class QlcUnavailable(Exception)` — message français : « QLC+ ne répond pas sur 127.0.0.1:<port>. Lance QLC+ avec l'option -w (interface web activée). »
  - `FunctionInfo(id: int, name: str)`
  - `class QlcBridge(host: str = "127.0.0.1", port: int = 9999, timeout: float = 5.0)` avec méthodes async :
    - `ping() -> bool`
    - `load_project(xml: bytes, wait: float = 30.0) -> None` — POST brut puis interroge `isProjectLoaded` toutes les 0,25 s jusqu'à `true` ; `TimeoutError` sinon.
    - `list_functions() -> list[FunctionInfo]`
    - `set_function_running(function_id: int, running: bool) -> None` — `QLC+API|setFunctionStatus|<id>|<1|0>`
    - `get_function_status(function_id: int) -> str` — `Running` / `Stopped` / `Undefined`
  - Hôte et port lus depuis `LUMIERE_QLC_HOST` / `LUMIERE_QLC_PORT` par `QlcBridge.from_env()`.

Découpage de `getFunctionsList` : réponse `QLC+API|getFunctionsList|id|nom|id|nom…`. Un nom contenant `|` décale le découpage : parcourir les jetons et ne démarrer une paire que sur un jeton entièrement numérique suivi d'un nom, en rattachant au nom précédent tout jeton supplémentaire.

- [ ] **Step 1 : Faux serveur** — répond aux commandes ci-dessus depuis un état en mémoire ; `/loadProject` stocke le corps et passe `isProjectLoaded` à `true` après 0,5 s.
- [ ] **Step 2 : Tests en échec**

```python
async def test_load_project(fake_qlc):
    b = QlcBridge(port=fake_qlc.port)
    await b.load_project(b"<Workspace/>")
    assert fake_qlc.last_project == b"<Workspace/>"

async def test_functions_roundtrip(fake_qlc):
    fake_qlc.functions = {3: "IA/Démo/Show", 7: "Rouge|Bleu"}
    b = QlcBridge(port=fake_qlc.port)
    assert await b.list_functions() == [FunctionInfo(3, "IA/Démo/Show"), FunctionInfo(7, "Rouge|Bleu")]
    await b.set_function_running(3, True)
    assert await b.get_function_status(3) == "Running"

async def test_unavailable():
    with pytest.raises(QlcUnavailable, match="-w"):
        await QlcBridge(port=1).list_functions()
```

- [ ] **Step 3 : Vérifier l'échec**, **Step 4 : implémenter** (`websockets.connect` sur `ws://host:port/qlcplusWS`, `httpx.AsyncClient.post` sur `/loadProject` ; toute erreur de connexion → `QlcUnavailable`), **Step 5 : vérifier** — `uv run pytest tests/qlc/test_bridge.py -q`.
- [ ] **Step 6 : Commit** — `git commit -m "feat(qlc): pont WebSocket et chargement à chaud"`

---

### Task 5 : Écriture d'un projet QLC+ 5 minimal (Scene, Audio, Show, page de console)

**Files:**
- Create: `tests/data/reference_v5.qxw` (enregistré par QLC+ 5, voir Step 1)
- Create: `src/lumiere/qlc/workspace.py`, `src/lumiere/qlc/functions.py`
- Test: `tests/qlc/test_workspace.py`

**Interfaces:**
- Consumes: `RigModel`, `Fixture` (Task 2) ; `SongAnalysis` (Task 3).
- Produces:
  - `class Workspace` : `Workspace.load(path: Path) -> Workspace` ; `.save(path: Path, backup: bool = True) -> Path | None` (renvoie le chemin de la sauvegarde) ; `.to_bytes() -> bytes` ; `.next_function_id() -> int` ; `.functions() -> list[tuple[int, str, str]]` (id, type, chemin+nom) ; `.remove_generated(prefix: str = "IA/") -> int`.
  - `add_scene(ws: Workspace, name: str, path: str, values: dict[tuple[int, int], int]) -> int` — clé (fixture_id, index de canal), valeur 0–255.
  - `add_audio(ws: Workspace, name: str, path: str, audio_file: Path) -> int`
  - `add_show(ws: Workspace, name: str, path: str, bpm: float, tracks: list[ShowTrack]) -> int`
  - `ShowTrack(name: str, items: list[ShowItem])`, `ShowItem(function_id: int, start_ms: int, duration_ms: int)`
  - `add_vc_page(ws: Workspace, title: str, buttons: list[VcButton]) -> None`, `VcButton(label: str, function_id: int)`
  - Toute fonction générée a un `path` commençant par `IA/` ; un `name` contenant `|` lève `ValueError`.

Le fichier de référence est la source de vérité des noms d'éléments et d'attributs XML (Show, Track, ShowFunction, Audio, TimeDivision, console virtuelle). Repères connus du code QLC+ : `Function` (attributs `ID`, `Type`, `Name`, `Path`), `TimeDivision Type="…" BPM="…"`, `Track ID Name isMute`, `ShowFunction ID StartTime Duration`. Les ids de Track/ShowFunction suivent ce que montre la référence.

- [ ] **Step 1 : Capturer la référence (manuel, avec l'utilisateur)** — installer QLC+ 5.3.x ; nouveau projet ; ajouter 4 « Generic RGB » (RGB Dimmer) ; créer une scène « Ref Scene » (projecteur 0 rouge 255) ; une fonction Audio sur un WAV court ; un Show « Ref Show » avec une piste audio et une piste contenant la scène de 1 000 à 3 000 ms ; un bouton de console virtuelle sur « Ref Scene » ; enregistrer sous `tests/data/reference_v5.qxw`. Noter la version exacte dans `docs/notes/j0-validation.md`.
- [ ] **Step 2 : Tests en échec**

```python
def test_roundtrip_preserves_rig(reference, tmp_path):
    ws = Workspace.load(reference)
    out = tmp_path / "out.qxw"
    ws.save(out, backup=False)
    assert fixtures_xml(out) == fixtures_xml(reference)

def test_generated_structure_matches_reference(reference, tmp_path, short_wav):
    ws = Workspace.load(reference)
    sid = add_scene(ws, "Rouge", "IA/Démo", {(0, 0): 255, (0, 3): 255})
    aid = add_audio(ws, "Piste", "IA/Démo", short_wav)
    show = add_show(ws, "Démo", "IA/Démo", 120.0, [
        ShowTrack("Audio", [ShowItem(aid, 0, 4000)]),
        ShowTrack("Contres", [ShowItem(sid, 1000, 2000)])])
    add_vc_page(ws, "IA – Démo", [VcButton("Rouge", sid)])
    assert element_shape(ws, show) == element_shape_of_reference(reference, "Ref Show")
    assert {t for _, t, p in ws.functions() if p.startswith("IA/")} == {"Scene", "Audio", "Show"}

def test_remove_generated_keeps_user_functions(reference):
    ws = Workspace.load(reference)
    add_scene(ws, "Rouge", "IA/Démo", {(0, 0): 255})
    assert ws.remove_generated() == 1
    assert any(n.endswith("Ref Scene") for _, _, n in ws.functions())

def test_backup_created(reference, tmp_path):
    p = tmp_path / "Mon projet.qxw"; shutil.copy(reference, p)
    bak = Workspace.load(p).save(p)
    assert bak.exists() and bak.name.startswith("Mon projet.") and bak.name.endswith(".bak.qxw")

def test_pipe_in_name_rejected(reference):
    with pytest.raises(ValueError):
        add_scene(Workspace.load(reference), "A|B", "IA/x", {})
```

`element_shape` compare l'arborescence des balises et l'ensemble des noms d'attributs, pas les valeurs.

- [ ] **Step 3 : Vérifier l'échec**, **Step 4 : implémenter** (`xml.etree.ElementTree`, conserver `<!DOCTYPE Workspace>` et l'espace de noms à l'écriture), **Step 5 : vérifier** — `uv run pytest tests/qlc -q`.
- [ ] **Step 6 : Commit** — `git commit -m "feat(qlc): écriture de Scene, Audio, Show et page de console"`

---

### Task 6 : Serveur MCP et validation de bout en bout

**Files:**
- Create: `src/lumiere/mcp_server.py`, `.mcp.json`, `docs/notes/j0-validation.md`
- Test: `tests/test_mcp_server.py`

**Interfaces:**
- Consumes: `build_rig`, `summarize_rig`, `FixtureLibrary` (Task 2) ; `analyze_song`, `summarize_analysis` (Task 3) ; `QlcBridge`, `QlcUnavailable` (Task 4) ; `Workspace`, `add_scene`, `add_audio`, `add_show`, `add_vc_page` (Task 5).
- Produces (outils FastMCP du serveur `lumiere`, tous renvoient `str` en français) :
  - `read_rig(project_path: str)`
  - `analyze_song(audio_path: str)`
  - `build_demo(project_path: str, audio_path: str)` — démo J0 : une scène par groupe (ou par projecteur sans groupe) en couleur fixe, un Show « IA/Démo » calé sur les parties de l'analyse (une scène par partie, en alternance), une page de console ; sauvegarde puis renvoie le rapport.
  - `load_in_qlc(project_path: str)`
  - `list_qlc_functions()`
  - `play(function_name: str)` / `stop(function_name: str)` — résolution par nom exact via `list_functions`.
  - `main()` lance `mcp.run()` (stdio).
- `.mcp.json` : `{"mcpServers": {"lumiere": {"command": "uv", "args": ["run", "--directory", "<racine du projet>", "lumiere-mcp"]}}}`

- [ ] **Step 1 : Tests en échec** (appel direct des fonctions d'outil)

```python
async def test_load_in_qlc_unavailable_message(project, monkeypatch):
    monkeypatch.setenv("LUMIERE_QLC_PORT", "1")
    msg = await load_in_qlc(str(project))
    assert "-w" in msg and "Traceback" not in msg

async def test_build_demo_then_load(fake_qlc, reference_copy, click120, monkeypatch):
    monkeypatch.setenv("LUMIERE_QLC_PORT", str(fake_qlc.port))
    report = await build_demo(str(reference_copy), str(click120))
    assert "IA/Démo" in report
    await load_in_qlc(str(reference_copy))
    assert b"IA/" in fake_qlc.last_project
```

- [ ] **Step 2 : Vérifier l'échec**, **Step 3 : implémenter**, **Step 4 : vérifier** — `uv run pytest -q` → toute la suite passe.
- [ ] **Step 5 : Validation réelle (manuel, avec l'utilisateur)** — lancer QLC+ 5 : `"/Applications/QLC+.app/Contents/MacOS/qlcplus" -w -o <projet de référence>` (adapter au nom réel de l'app) ; dans Claude Code, avec le serveur `lumiere` actif : `read_rig` → `analyze_song` (un vrai morceau) → `build_demo` → `load_in_qlc` → `play("IA/Démo/Démo")`. Vérifier à l'œil : le projet se recharge sans relancer QLC+, l'audio joue, les scènes changent aux bons moments dans la vue 3D, le bouton de console fonctionne, le kit et les fonctions manuelles sont intacts.
- [ ] **Step 6 : Consigner** dans `docs/notes/j0-validation.md` : version QLC+, nom et chemin réels de l'app, comportement de `/loadProject` (durée, état de la vue 3D après rechargement, modifications non enregistrées perdues ou non), possibilité ou non de démarrer un Show à un temps donné, paquet All-In-One retenu, écarts de synchro observés. Ces constats alimentent le Plan 2.
- [ ] **Step 7 : Commit** — `git commit -m "feat(mcp): serveur MCP et validation J0"`

---

## Plans suivants (hors de ce plan)

- **Plan 2 (J1)** : schéma du plan lumière (YAML + pydantic), vocabulaire d'effets v1, compilateur vers Scene/Chaser/EFX/Show, positions nommées, manifeste et détachement des retouches, skill « éclairagiste de concert » v1.
- **Plan 3 (J2)** : page de busking (cues par partie + boutons libres).
- **Plan 4 (J3)** : concert entier (setlist, arc, palette commune), empaquetage en plugin Claude Code.
