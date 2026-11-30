# Lumière — Plan 2 : plan lumière, compilateur et skill (J1)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que Claude, guidé par un skill d'éclairagiste qui s'adapte à tout genre musical et à tout type de spectacle, écrive un plan lumière (YAML) au niveau musical — avec la dynamique voulue par l'utilisateur — et que le serveur MCP le compile en un vrai show QLC+ 5 (ambiances, chenillards, pulsations, flashs, strobes, mouvements de lyres) calé sur l'analyse audio, rechargeable à chaud, retouchable, et qui protège les retouches faites à la main dans QLC+.

**Architecture:** Approche C de la conception. Nouveaux modules : `lumiere.plan` (schéma + validation), `lumiere.render` (ambiance → valeurs DMX selon les capacités réelles), `lumiere.compile` (plan + kit + analyse → fonctions QLC+), `lumiere.manifest` (identifiants stables, empreintes, détachement). Les données propres à un projet vivent dans un dossier compagnon `<projet>.lumiere/`. Le skill est un skill de projet Claude Code (`.claude/skills/lighting-designer/`).

**Tech Stack:** inchangée (Python 3.12/uv, mcp, librosa, pydantic v2, websockets, httpx) + `pyyaml`.

**Spec:** `docs/superpowers/specs/2026-11-29-agent-eclairagiste-qlcplus-design.md` (sections 2, 7.4 à 7.9, 10). Constats J0 : `docs/notes/j0-validation.md` (dont « À reprendre au plan 2 »).

## Global Constraints

- **Langue** : tout ce qui est exposé par le serveur MCP est en anglais — noms et descriptions d'outils, instructions du serveur, sorties, messages d'erreur et de validation, clés du plan lumière, noms d'effets, noms de couleurs de base, étiquettes de parties (`part_1`…), noms générés dans QLC+. Le skill est rédigé en anglais et demande à l'agent de répondre dans la langue de l'utilisateur. Les documents du dépôt (`docs/`) restent en français.
- Préfixe des éléments générés dans QLC+ : `AI/` (constante `GENERATED_PREFIX`) ; fonctions sous `AI/<song id>/<part>` ; pages de console listées dans le manifeste. Jamais de modification d'un élément non généré.
- Sauvegarde horodatée avant toute écriture du `.qxw` : `<stem>.<YYYYMMDD-HHMMSS>[-n].bak.qxw` (suffixe `-n` si le nom existe), on garde les 10 plus récentes.
- Dossier compagnon : `<dossier du projet>/<stem>.lumiere/` contenant `plan.yaml`, `manifest.json`, `positions.yaml`, `corrections/<song id>.yaml`.
- Cache d'analyse : `~/Library/Caches/lumiere/analysis/<sha256>-v<N>[-librosa].json`, `N = ANALYSIS_VERSION` (2), surchargeable par `LUMIERE_CACHE_DIR`.
- Strobe : plafond par défaut `strobe_max_hz = 8`, dépassable seulement via `rules.strobe_max_hz` (max absolu 20).
- Synchro : chaque effet rythmique est réancré au début de chaque partie (dérive bornée à une partie).
- Sorties MCP compactes (jamais de listes brutes de milliers de temps).
- Le plan est la source de vérité : retouche = modifier le plan puis reconstruire ; même plan + même kit + même analyse → même projet.
- Aucun genre ni type de spectacle n'est présupposé par le code ou le skill ; la dynamique demandée par l'utilisateur est respectée.

## Review Focus

- Projecteur sans la capacité demandée (couleur sur un projecteur blanc, mouvement sur un PAR, strobe sans shutter) : la validation l'explique et propose l'équivalent ; la compilation dégrade proprement (intensité seule) sans planter. → Task 5, Task 6.
- Plan qui référence une partie, un groupe, une couleur ou une position inexistants : erreur précise (« unknown part `chorus_3`; available parts: … »), jamais une exception pydantic brute. → Task 5.
- Retouche manuelle dans QLC+ puis reconstruction : l'élément retouché est détaché et conservé, le reste reconstruit, les boutons de console de l'utilisateur restent valides. → Task 8.
- Kit modifié entre deux constructions (groupe ajouté/supprimé) : la construction réussit, les IDs inchangés restent identiques, aucune collision. → Task 8.
- Morceau sans pulsation (tempo 0) avec des effets au temps : avertissement + cadence de repli (`rules.fallback_bpm`, défaut 100). → Task 5, Task 9.

---

## Structure des fichiers

```
src/lumiere/_xml.py                 # local(), child_text(), parse tolérant à l'espace de noms (partagé)
src/lumiere/rig/fixture_def.py      # + kinds cyan/magenta/yellow, capacités (plages), PanMax/TiltMax
src/lumiere/rig/model.py            # + positions 3D, capacités enrichies, build_rig depuis Workspace ou chemin
src/lumiere/audio/analysis.py       # + kicks, ANALYSIS_VERSION, corrections, cache utilisateur
src/lumiere/project.py              # dossier compagnon <stem>.lumiere/
src/lumiere/plan/schema.py          # modèles pydantic du plan lumière (clés anglaises)
src/lumiere/plan/effects.py         # vocabulaire d'effets v1
src/lumiere/plan/validate.py        # validation contre kit + analyses
src/lumiere/render.py               # ambiance → valeurs DMX par projecteur
src/lumiere/qlc/functions.py        # + add_chaser, add_efx
src/lumiere/manifest.py             # IDs stables, empreintes, détachement, réattachement
src/lumiere/compile.py              # plan + kit + analyses + manifeste → projet QLC+
src/lumiere/mcp_server.py           # outils v2 (anglais)
.claude/skills/lighting-designer/SKILL.md
.claude/skills/lighting-designer/references/{principles,dynamics,genres,show-types,glossary}.md
tests/data/reference_effects_v5.qxw # Chaser + EFX enregistrés par QLC+ (Task 2)
tests/data/qxf/                     # définitions de test (CMY, roue de couleurs, strobe Hz, PanMax)
```

---

### Task 1 : Passage en anglais de l'interface MCP existante

**Files:**
- Modify: `src/lumiere/mcp_server.py`, `src/lumiere/rig/model.py` (`summarize_rig`), `src/lumiere/audio/analysis.py` (`summarize_analysis`, étiquettes `partie_n` → `part_n`), `src/lumiere/qlc/bridge.py` (messages), `src/lumiere/qlc/functions.py` et `workspace.py` (messages d'erreur), tests correspondants.

**Interfaces:**
- Produces: constante `lumiere.GENERATED_PREFIX = "AI/"` utilisée partout à la place de `"IA/"` ; page de démo `"AI – Demo"` ; `MCPServer("lumiere", instructions=…)` avec des instructions anglaises qui rappellent : « Answer the user in their own language; tool output is in English. » ; descriptions d'outils (docstrings) en anglais.
- Messages de référence (exacts, testés) :
  - `QlcUnavailable` : `"QLC+ is not answering on 127.0.0.1:<port>. Start QLC+ with the -w option (web access enabled)."`
  - `load_in_qlc` : `"Project loaded into QLC+ (N function[s]). Warning: QLC+ keeps the file name it was started with — do not save with Cmd+S unless it is this same project; otherwise restart QLC+ with -o <project> -w."`
  - fichier introuvable : `"File not found: <path>"` ; XML illisible : `"Cannot read the QLC+ project (invalid XML): <détail>"` ; inattendu : `"Unexpected error: <Type>: <message>"` ; audio non supporté : `"Unsupported audio format. Supported: <liste>"`.
  - `summarize_rig` : `"Rig: 15 fixture(s), 5 group(s)."`, lignes `"- #0 Face 1 — Cameo FLAT PRO 18 (8 Channel), universe 1 address 1: color_wheel, dimmer, rgb, strobe, white"`, section `"Warnings:"`, `"definition not found for Acme Ghost (fixture 6 …)"`.
  - `summarize_analysis` : `"Tempo: 117 BPM, length 2:13, 248 beats."`, `"Parts (librosa):"`, `"- part_1 0:00–0:49: mean energy 0.73"`.
- `ANALYSIS_VERSION` passe à 2 dès cette tâche (les étiquettes changent), ce qui invalide les anciens caches.

- [ ] **Step 1 :** mettre à jour les tests sur les nouvelles chaînes exactes (ils échouent) ; **Step 2 :** traduire ; **Step 3 :** `uv run pytest -q` vert et `grep -rn "[éèàçùâêîôû]" src/lumiere` ne renvoie que des données (noms de couleurs, aucune sortie) ; **Step 4 : Commit** `refactor: MCP interface in English`

---

### Task 2 : Références QLC+ pour les chenillards et les mouvements (manuel, contrôleur)

**Files:**
- Create: `tests/data/reference_effects_v5.qxw`, section « ## Références d'effets » dans `docs/notes/j1-validation.md`

**Interfaces:**
- Produces: un fichier enregistré par QLC+ 5.3.1 contenant, sur le kit `examples/rigs/rock.qxw` : une Scene, un Chaser « Ref Chaser » (3 pas, temps en ms, `SpeedModes` PerStep), un Chaser en mode Beats (`<TempoType>Beats</TempoType>`), un EFX « Ref EFX » (algorithme Circle sur les 4 lyres, `IsRelative=0`) et un EFX relatif (`IsRelative=1`), un Show contenant un Chaser et un EFX sur deux pistes.

- [ ] **Step 1 :** écrire le projet à la main (Chaser : `<Step Number FadeIn Hold FadeOut>ID</Step>` ; EFX : `PropagationMode`, `Algorithm`, `Width`, `Height`, `Rotation`, `StartOffset`, `IsRelative`, `Axis Name="X|Y"` avec `Offset/Frequency/Phase`, `Fixture` avec `ID/Head/Mode/Direction/StartOffset`), l'ouvrir avec `qlcplus5 -o <fichier> -w`, ⌘S.
- [ ] **Step 2 :** vérifier dans la vue 2D que l'EFX bouge les lyres et que le Chaser enchaîne ; noter les normalisations de QLC+.
- [ ] **Step 3 : Commit** — `test(data): Chaser and EFX references saved by QLC+ 5.3.1`

---

### Task 3 : Socle XML unique et kit enrichi

**Files:**
- Create: `src/lumiere/_xml.py`, `tests/data/qxf/Test-CMY.qxf`, `tests/data/qxf/Test-WheelStrobe.qxf`
- Modify: `src/lumiere/rig/fixture_def.py`, `src/lumiere/rig/model.py`, `src/lumiere/qlc/workspace.py`
- Test: `tests/rig/test_capabilities_v2.py`, `tests/qlc/test_workspace.py`

**Interfaces:**
- Produces:
  - `_xml.local(tag) -> str`, `_xml.child_text(el, name, default="") -> str`, `_xml.parse_workspace(path_or_bytes) -> ET.Element` (avec ou sans espace de noms).
  - `ChannelDef(name, kind, capabilities: list[Capability])`, `Capability(min: int, max: int, preset: str, res1: str, res2: str, label: str)`.
  - kinds ajoutés : `cyan`, `magenta`, `yellow` ; un `Intensity` de couleur inconnue → `other` (plus `dimmer`).
  - `FixtureDef.pan_max: float`, `FixtureDef.tilt_max: float` (depuis `<Physical><Focus PanMax TiltMax>`, 0 si absent).
  - `Fixture.position_mm: tuple[int, int, int] | None` (depuis `Monitor/FxItem XPos/YPos/ZPos`), `Fixture.definition: FixtureDef | None`.
  - Capacités ajoutées : `cmy` ; `color_wheel` seulement s'il existe au moins un slot couleur (`Preset` `ColorMacro`/`ColorWheel` avec `Res1="#rrggbb"`) ; `strobe_hz` si une capacité `StrobeFreqRange`/`StrobeFrequency` donne des Hz.
  - `build_rig(source: Path | Workspace, library) -> RigModel`.
  - `Workspace.load` accepte un fichier sans espace de noms ; message anglais si pas de `<Engine>`.

- [ ] **Step 1 : Tests en échec**

```python
def test_cmy_not_dimmer(qxf):
    fd = parse_fixture_def(qxf / "Test-CMY.qxf")
    assert [c.kind for c in fd.modes["CMY"]] == ["cyan", "magenta", "yellow", "dimmer"]

def test_wheel_slots_and_strobe_hz(qxf):
    fd = parse_fixture_def(qxf / "Test-WheelStrobe.qxf")
    wheel = next(c for c in fd.modes["8ch"] if c.kind == "color_wheel")
    assert ("#ff0000", 10, 19) in [(c.res1.lower(), c.min, c.max) for c in wheel.capabilities]
    strobe = next(c for c in fd.modes["8ch"] if c.kind == "strobe")
    assert any(c.preset == "StrobeFreqRange" and c.res2 == "20" for c in strobe.capabilities)
    assert fd.pan_max == 540 and fd.tilt_max == 270

def test_rock_rig_positions_and_caps(rock_rig):
    lyre = rock_rig.fixtures[8]
    assert lyre.position_mm == (2000, 5000, 1600)
    assert {"pan_tilt", "color_wheel", "strobe_hz"} <= lyre.capabilities

def test_workspace_without_namespace(tmp_path, reference):
    p = tmp_path / "nons.qxw"
    p.write_text(reference.read_text().replace(' xmlns="http://www.qlcplus.org/Workspace"', ""))
    assert Workspace.load(p).functions()
```

- [ ] **Step 2-4 :** échec, implémentation (réexports conservés), suite verte ; **Step 5 : Commit** `feat(rig): CMY, colour wheel slots, strobe Hz, 3D positions`

---

### Task 4 : Analyse — grosse caisse, corrections, cache utilisateur

**Files:**
- Modify: `src/lumiere/audio/analysis.py`, `src/lumiere/audio/cache.py`
- Test: `tests/audio/test_analysis.py`

**Interfaces:**
- Produces: `SongAnalysis.kicks: list[float]` (`librosa.onset.onset_strength` sur un mel `fmax=150`, puis `onset_detect(units="time")`) ; `SongAnalysis.version: int` ; cache par défaut `~/Library/Caches/lumiere/analysis` (`LUMIERE_CACHE_DIR`).
- `Correction(action: Literal["move_start", "rename", "merge_with_next", "split"], part: str, time: float | None = None, name: str | None = None)` ; `apply_corrections(a, corrections) -> SongAnalysis` (parties toujours contiguës, de 0 à la durée).

- [ ] **Step 1 : Tests en échec**

```python
def test_kicks_on_low_click(kick_and_hat):  # grosse caisse 60 Hz sur les temps 1 et 3, charleston 8 kHz partout
    a = analyze_song(kick_and_hat, use_allin1=False)
    assert len(a.kicks) == pytest.approx(len(a.beats) / 2, rel=0.25)

def test_cache_versioned(click120, tmp_path):
    analyze_song(click120, cache_dir=tmp_path, use_allin1=False)
    assert any("-v2" in p.name for p in tmp_path.iterdir())

def test_corrections_keep_contiguity(click120):
    a = analyze_song(click120, use_allin1=False)
    b = apply_corrections(a, [Correction(action="move_start", part=a.sections[1].label, time=5.0)])
    assert b.sections[1].start == 5.0 and b.sections[0].end == 5.0
```

- [ ] **Step 2-4 ;** **Step 5 : Commit** `feat(audio): kicks, structure corrections, versioned user cache`

---

### Task 5 : Schéma du plan lumière, vocabulaire d'effets, validation

**Files:**
- Create: `src/lumiere/project.py`, `src/lumiere/plan/{__init__,schema,effects,validate}.py`
- Test: `tests/plan/test_schema.py`, `tests/plan/test_validate.py`, `tests/data/plans/rock_simple.yaml`

**Interfaces:**
- Produces:
  - `project.Companion(project: Path)` : `.dir`, `.plan_path`, `.manifest_path`, `.positions_path`, `.corrections_path(song_id)` ; crée le dossier à l'écriture.
  - Schéma (pydantic, `extra="forbid"`) :
    - `Plan(version: Literal[1], show: ShowInfo, palette: dict[str, str] = {}, rules: Rules = Rules(), songs: list[Song])`
    - `ShowInfo(type: str, artist: str = "", style: str = "", intent: str = "", dynamics: Dynamics = Dynamics())` — `type` libre (concert, dj_set, theatre, dance, conference, wedding, festival…).
    - `Dynamics(mode: Literal["follow", "restrained", "build", "contrast", "custom"] = "follow", description: str = "")`
    - `Rules(strobe_max_hz: float = 8, fallback_bpm: float = 100, avoid: list[str] = [])`
    - `Song(id: str, title: str, audio: str, intent: str = "", parts: dict[str, Part])` — clés de `parts` = étiquettes de l'analyse corrigée, ou plage en secondes `"72.0-98.5"`.
    - `Part(level: int = 70 (0–100), look: Look | None = None, groups: dict[str, Layer] = {}, accents: list[Accent] = [], transition: Transition = Transition())`
    - `Look(color: str | None = None, intensity: int = 100)` ; `Layer(effect: str = "static", color: str | None = None, intensity: int | None = None, position: str | None = None, sync: Literal["beat", "half_beat", "bar", "downbeat", "kick", "onset", "free"] = "beat", params: dict[str, float | str | list[str]] = {})`
    - `Accent(effect: Literal["flash", "blackout", "color_hit"], groups: list[str] | Literal["all"], at: float | Literal["start", "end", "first_downbeat"], color: str | None = None, beats: float = 1)`
    - `Transition(type: Literal["cut", "fade"] = "cut", beats: float = 0)`
  - Positions nommées hors du plan (`positions.yaml`) : `dict[str, dict[str, Position]]` (nom → groupe → `Position(pan: float, tilt: float)` en degrés depuis le centre).
  - `effects.EFFECTS: dict[str, EffectSpec]`, `EffectSpec(name, description, requires: set[str], params: dict[str, ParamSpec])`. Vocabulaire v1 (paramètres → défauts) :
    - `static` ; `fade` (`beats`=4) ; `pulse` (`low`=20 %, `decay`=0.5 beat) ; `chase` (`order`=left_right|right_left|center_out|out_center|random, `division`=1, `background`=0 %) ; `color_cycle` (`colors`=liste de couleurs, `beats_per_color`=4) ; `flash` (`length`=0.25 beat) ; `strobe` (`hz`=6) ; `sweep` (`shape`=circle|eight|line, `amplitude`=30°, `bars`=2, `center`=position) ; `blackout`.
    - `describe_effects() -> str` (anglais, compact).
  - `validate.validate_plan(plan_dict, rig, analyses: dict[str, SongAnalysis], positions) -> list[Problem]`, `Problem(severity: Literal["error", "warning"], where: str, message: str)`, `validate.format_problems(list) -> str`.

Règles de validation (chacune testée, messages anglais) : groupe inconnu ; partie inconnue (liste les parties disponibles) ; plage hors durée ou chevauchante ; couleur ni dans la palette ni `#rrggbb` ni couleur de base ; position inconnue ; effet inconnu ou listé dans `rules.avoid` ; capacité manquante (« group `Back` cannot move: `sweep` is impossible, try `chase` ») ; `strobe.hz` au-dessus du plafond (ramené, warning) ; sync `kick` avec `kicks` vides ou tempo 0 (warning + repli) ; `level`/`intensity` hors 0–100 ; YAML invalide → message avec numéro de ligne ; erreurs pydantic converties en messages lisibles (jamais de trace).

- [ ] **Step 1 :** tests en échec (un par règle + `rock_simple.yaml` valide sur le kit rock) ; **Step 2-4 ;** **Step 5 : Commit** `feat(plan): schema, effect vocabulary, validation`

---

### Task 6 : Rendu — d'une ambiance aux valeurs DMX

**Files:**
- Create: `src/lumiere/render.py`
- Test: `tests/test_render.py`

**Interfaces:**
- Consumes: `Fixture`, `ChannelDef`, `Capability` (Task 3) ; `Position` (Task 5).
- Produces:
  - `BASE_COLORS` (noms anglais) : `red, orange, amber, yellow, green, cyan, blue, indigo, violet, magenta, pink, white, warm_white, cool_white, uv` ; `parse_color(name_or_hex, palette) -> tuple[int, int, int]`.
  - `look_values(fx: Fixture, color: tuple | None, intensity: float, position: Position | None = None, strobe_hz: float | None = None, max_hz: float = 8) -> dict[int, int]` (index de canal → 0–255).
  - Règles : RGB(+W/A/UV) → mélange (blanc = min(r, g, b) extrait si canal W) ; CMY → 255 − rgb ; roue → slot le plus proche (distance RGB) ; sans couleur → intensité seule ; dimmer = intensité × 255, sinon intensité appliquée aux canaux couleur ; shutter ouvert par défaut (`ShutterOpen` sinon 255) ; strobe : interpolation Hz → valeur dans la capacité, plafonnée ; position : `pan_dmx = round((deg / pan_max + 0.5) * 65535)`, MSB/LSB si canal fin, borné.
  - `scale_intensity(values, fx, factor) -> dict[int, int]` (canaux d'intensité seulement).

- [ ] **Step 1 :** tests (PAR RGB, RGBW avec extraction du blanc, CMY, roue → slot le plus proche, projecteur sans couleur, strobe 6 Hz sur plage 1–20 Hz, plafond, position 0° → centre, ±pan_max/2 → bornes, `scale_intensity` ne touche pas pan/tilt) ; **Step 2-4 ;** **Step 5 : Commit** `feat(render): looks to DMX values`

---

### Task 7 : Écriture des chenillards et des mouvements

**Files:**
- Modify: `src/lumiere/qlc/functions.py`
- Test: `tests/qlc/test_effects_xml.py`

**Interfaces:**
- Consumes: `tests/data/reference_effects_v5.qxw` (Task 2).
- Produces:
  - `ChaserStep(function_id: int, fade_in_ms: int, hold_ms: int, fade_out_ms: int)` ; `add_chaser(ws, name, path, steps, loop: bool = True, function_id: int | None = None) -> int` (temps en ms, `SpeedModes` PerStep).
  - `EfxFixture(fixture_id: int, head: int = 0, start_offset: int = 0)` ; `add_efx(ws, name, path, fixtures, algorithm: Literal["Circle", "Eight", "Line"], width: int, height: int, x_offset: int, y_offset: int, duration_ms: int, propagation: Literal["Parallel", "Serial", "Asymmetric"] = "Asymmetric", function_id: int | None = None) -> int` (unités EFX 0–255).
  - Mêmes garanties qu'en J0 : validation avant insertion, `|` refusé, préfixe `AI/` obligatoire.
  - `add_fixture_group(ws, name, fixture_ids: list[int]) -> int` — seule écriture autorisée hors `AI/` (spec 7.3 : regroupement proposé par l'agent et validé par l'utilisateur) ; format `FixtureGroup ID/Name/Size/Head` comme dans `examples/rigs/rock.qxw` ; refuse un nom déjà utilisé.

- [ ] **Step 1 :** tests de forme contre « Ref Chaser », « Ref EFX » et les groupes de `rock.qxw` + atomicité ; **Step 2-4 ;** **Step 5 : Commit** `feat(qlc): chasers and EFX`

---

### Task 8 : Manifeste — IDs stables, empreintes, détachement

**Files:**
- Create: `src/lumiere/manifest.py`
- Modify: `src/lumiere/qlc/workspace.py` (`function_element(id)`, `vc_page_by_id(id)`, `next_free_id(reserved: set[int])`)
- Test: `tests/test_manifest.py`

**Interfaces:**
- Produces:
  - `Manifest(version: int = 1, entries: dict[str, Entry], pages: dict[str, int])`, `Entry(function_id: int, fingerprint: str, detached: bool = False)` ; clé = identifiant logique stable du compilateur (ex. `"song-3/chorus_1/back/chase"`).
  - `fingerprint(el) -> str` : SHA-256 de `ET.canonicalize` après suppression des espaces non significatifs et de l'attribut `Color` des `ShowFunction` (constat J0 : QLC+ réenregistre à l'identique hors indentation).
  - `Manifest.load(path) / .save(path)` (JSON trié).
  - `reconcile(ws, manifest) -> Reconciliation(detached: list[str], removed_by_user: list[str])` : empreinte différente → détaché ; fonction absente → retirée par l'utilisateur (ne pas recréer).
  - `Allocator(ws, manifest).id_for(key) -> int` : réutilise l'ID du manifeste, sinon `ws.next_free_id(reserved=ids du manifeste)` ; jamais l'ID d'un élément non généré.
  - `reattach(manifest, keys: list[str] | Literal["all"])`.
  - Remplace « supprimer `AI/` puis max+1 » de J0.

- [ ] **Step 1 : Tests en échec** — IDs identiques sur deux constructions ; groupe ajouté entre deux constructions → aucune collision, IDs inchangés identiques ; élément retouché (valeur de `FixtureVal` modifiée) → détaché, conservé, signalé ; élément supprimé à la main → non recréé ; bouton de console utilisateur toujours valide ; réattachement → réécrit ; une page nommée « AI » par l'utilisateur n'est jamais touchée (pages suivies par ID).
- [ ] **Step 2-4 ;** **Step 5 : Commit** `feat(manifest): stable IDs and protection of manual edits`

---

### Task 9 : Compilateur

**Files:**
- Create: `src/lumiere/compile.py`
- Test: `tests/test_compile.py`, `tests/data/plans/rock_full.yaml`, `tests/data/plans/dj_full.yaml`, `tests/data/plans/acoustic.yaml`

**Interfaces:**
- Consumes: Tasks 3–8.
- Produces: `compile_project(project: Path, plan: Plan, rig: RigModel, analyses: dict[str, SongAnalysis], positions: dict, manifest: Manifest) -> BuildReport`, `BuildReport(created: int, reused: int, detached: list[str], warnings: list[str], shows: dict[str, str])`, `BuildReport.text() -> str` (anglais).

Traduction (décidée) — pour chaque morceau, partie `[t0, t1[`, groupe :
- tempo local = intervalle médian des `beats` de la partie (repli `rules.fallback_bpm`) ; événements : `beat`, `half_beat` (beats + milieux), `bar`/`downbeat` (downbeats), `kick` (kicks, repli downbeats), `onset`.
- `level` de la partie appliqué par `scale_intensity` (la dynamique est réellement visible).
- `static` → Scene de `t0` à `t1` ; `fade` → même Scene avec `FadeIn = beats × période`.
- `chase`/`color_cycle` → Chaser de Scenes (un pas par projecteur dans l'ordre — `left_right` trie par `position_mm.x`, `random` via `random.Random(clé)` déterministe — ou par couleur), `hold = période × division`, item de `t0` à `t1`.
- `pulse`/`flash` en sync `beat|half_beat` → Chaser 2 pas (haut avec fade-out, bas) ; en sync irrégulière (`kick`, `onset`, `downbeat`) → Scene « flash » posée comme item court à chaque événement sur une piste dédiée.
- `strobe` → Scene avec canal strobe via `look_values(strobe_hz=…)` ; `blackout` → Scene à 0 ; `sweep` → EFX (`circle`→Circle, `eight`→Eight, `line`→Line) centré sur la position nommée, amplitude convertie via `pan_max/tilt_max`, `duration_ms = bars × 4 × période`.
- `look` de la partie appliqué aux groupes sans couche ; `transition.fade` → `FadeIn` des Scenes d'entrée.
- Accents → items courts sur une piste « Accents ».
- Un Show par morceau `AI/<id>/<title>` : piste Audio + une piste par groupe + « Accents » ; noms et pistes déterministes ; IDs via `Allocator` ; manifeste mis à jour ; sauvegarde + rotation des `.bak`.

- [ ] **Step 1 :** tests — compilation des trois plans (rock, DJ, acoustique sans strobe avec `level` bas) sur les kits d'exemple ; déterminisme (octets identiques hors horodatage) ; `chase left_right` suit l'ordre X ; `level: 30` divise les intensités par ~3 ; strobe plafonné ; `sweep` sur PAR → `static` + warning ; tempo 0 → cadence de repli + warning ; durée du Show = durée de l'audio.
- [ ] **Step 2-4 ;** **Step 5 : Commit** `feat(compile): lighting plan to QLC+ project`

---

### Task 10 : Outils MCP v2

**Files:**
- Modify: `src/lumiere/mcp_server.py`
- Test: `tests/test_mcp_server.py`

**Interfaces (anglais, sorties compactes) :**
- `read_rig(project)` — résumé + positions 3D + capacités enrichies ; si le kit n'a aucun groupe, propose un regroupement (par modèle et par position) sans l'écrire.
- `define_groups(project, groups: dict[str, list[int]])` — écrit les groupes validés par l'utilisateur (sauvegarde avant écriture).
- `analyze_song(audio, project=None)` — applique les corrections du dossier compagnon ; par partie : début–fin, énergie, densité d'attaques, nombre de kicks.
- `correct_structure(project, song_id, corrections: list[dict])`.
- `list_effects()`.
- `define_positions(project, positions)` — écrit `positions.yaml` ; défauts proposés si absent pour les lyres accrochées (`center` 0/0, `audience` 0/+45, `floor` 0/−60, `stage_left` −35/−30, `stage_right` +35/−30), signalés « to check in the 3D view ».
- `get_plan(project)`, `write_plan(project, yaml_text)` (valide puis écrit ; refuse si erreurs), `validate_plan(project)`.
- `build(project)` — compile ; rapport (created/reused/detached/warnings) + rappel ⌘S.
- `preview(project, song_id, part)` — Show temporaire `AI/_preview` (lumière seule, partie ramenée à 0) chargé et lancé ; `stop()`.
- `reattach(project, keys)`.
- `load_in_qlc`, `list_qlc_functions`, `play` conservés ; `build_demo` retiré (remplacé par `build`).

- [ ] **Step 1 :** tests par appels directs (faux QLC+), dont : `write_plan` avec erreurs → rien d'écrit, problèmes listés ; `build` deux fois → « 0 created, N reused » ; `preview` crée puis remplace `AI/_preview` ; **Step 2-4 ;** **Step 5 : Commit** `feat(mcp): plan, build, preview and reattach tools`

---

### Task 11 : Skill « lighting-designer » v1 (en anglais ; tout genre, tout spectacle, dynamique au choix)

**Files:**
- Create: `.claude/skills/lighting-designer/SKILL.md`, `references/principles.md`, `references/dynamics.md`, `references/genres.md`, `references/show-types.md`, `references/glossary.md`

**Interfaces:**
- Consumes: outils de Task 10.
- `SKILL.md` (anglais ; frontmatter `name: lighting-designer`, `description` déclenchée par light show, lighting design, stage lighting, QLC+, DMX, concert/show lighting, et leurs équivalents dans d'autres langues) :
  - **Language rule** en tête : « Always talk to the user in the language they write in. Tool output, plan keys and effect names stay in English; translate and explain them. »
  - Déroulé : read the rig → analyse each song (correct structure if needed) → determine show type, style and the **desired dynamics** (ask once if unclear; otherwise propose a default and say so) → propose an intent per part (table: part / level / colours / effects / why) → user validation → `write_plan` → `build` → `load_in_qlc` → `play`/`preview` → edits in natural language (always edit the plan, never the `.qxw`).
- `dynamics.md` : chaque mode de `Dynamics` → niveaux et densité d'effets par partie (`follow` ≈ énergie de l'analyse ; `restrained` = plafond 60, effets lents, pas de strobe ; `build` = niveaux croissants, effets forts réservés à la fin ; `contrast` = creux 20–30 et pics 100, blackouts avant les refrains ; `custom` = suivre la description et l'expliquer) ; application à une soirée entière.
- `genres.md` : **méthode générique d'abord** (déduire énergie, densité, tempo, structure de l'analyse ; choisir palette, vitesse et densité d'effets à partir de ces mesures), puis fiches indicatives et non limitatives : rock, metal, punk, pop, chanson/singer-songwriter, folk/acoustic, jazz, blues, soul/funk, reggae, hip-hop/rap, R&B, electronic (house, techno, drum & bass, trance), classical/orchestral, world music, gospel, unknown genre.
- `show-types.md` : live band concert (busking, front light for the artist), DJ set/club (continuity, build, no front light), theatre/dance/circus (no beat sync, slow transitions, performer visibility), conference/corporate (sobriety), wedding/private party, festival (shared rig).
- `principles.md` : contrast and restraint, colour temperature and complements, blackouts, artist visibility, don't peak on song one, photosensitive safety (strobe cap, warn the user).
- `glossary.md` : lexique pour non-spécialiste et correspondance avec les effets du plan.

- [ ] **Step 1 :** écrire le skill ; **Step 2 :** essai à blanc avec Claude Code dans le projet, en français puis en anglais : trois cas très différents (rock énergique ; chanson acoustique « tout en retenue » ; set électro « montée progressive ») sur les kits d'exemple ; vérifier que l'agent répond dans la langue utilisée, que les plans valident et diffèrent nettement (niveaux, effets, palettes) ; consigner dans `docs/notes/j1-validation.md` ; **Step 3 : Commit** `feat(skill): lighting-designer for any genre and show type`

---

### Task 12 : Validation en direct (manuel, contrôleur + utilisateur)

- [ ] **Step 1 :** kit rock + morceau de l'utilisateur : plan → build → load → play ; vérifier dans la vue 3D chenillards, pulsations, mouvements, strobes plafonnés, changements de partie.
- [ ] **Step 2 :** retoucher une scène générée dans QLC+, ⌘S, reconstruire : détachée et conservée ; réattacher.
- [ ] **Step 3 :** ajouter un groupe au kit dans QLC+, reconstruire : pas de collision, IDs stables.
- [ ] **Step 4 :** kit DJ + morceau électro, dynamique `build` ; kit rock + morceau calme, dynamique `restrained`.
- [ ] **Step 5 :** consigner dans `docs/notes/j1-validation.md` (dont la dérive de synchro mesurée sur un morceau entier) ; **Commit** `docs(notes): J1 validation`

---

## Plans suivants (hors de ce plan)

- **Plan 3 (J2)** : page de busking (liste de cues par partie avec « next part » + boutons libres, tap tempo).
- **Plan 4 (J3)** : arc de concert outillé (setlist, palette commune, réserve d'effets), empaquetage en plugin Claude Code, création du kit depuis une description, sortie Art-Net vers du vrai matériel.
