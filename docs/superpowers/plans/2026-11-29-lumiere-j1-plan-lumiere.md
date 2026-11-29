# Lumière — Plan 2 : plan lumière, compilateur et skill (J1)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que Claude, guidé par un skill d'éclairagiste qui s'adapte à tout genre musical et à tout type de spectacle, écrive un plan lumière (YAML) au niveau musical — avec la dynamique voulue par l'utilisateur — et que le serveur MCP le compile en un vrai show QLC+ 5 (ambiances, chenillards, pulsations, flashs, strobes, mouvements de lyres) calé sur l'analyse audio, rechargeable à chaud, retouchable, et qui protège les retouches faites à la main dans QLC+.

**Architecture:** Approche C de la conception. Nouveaux modules : `lumiere.plan` (schéma + validation), `lumiere.render` (traduction d'une ambiance en valeurs DMX selon les capacités réelles des projecteurs), `lumiere.compile` (plan + kit + analyse → fonctions QLC+), `lumiere.manifest` (identifiants stables, empreintes, détachement). Les données propres à un projet vivent dans un dossier compagnon `<projet>.lumiere/`. Le skill est un skill de projet Claude Code (`.claude/skills/eclairagiste/`).

**Tech Stack:** inchangée (Python 3.12/uv, mcp, librosa, pydantic v2, websockets, httpx) + `pyyaml`.

**Spec:** `docs/superpowers/specs/2026-11-29-agent-eclairagiste-qlcplus-design.md` (sections 7.4 à 7.9). Constats J0 : `docs/notes/j0-validation.md` (dont « À reprendre au plan 2 »).

## Global Constraints

- Tout ce qui est généré vit sous le chemin de fonctions `IA/<morceau>/…` (et pages de console listées dans le manifeste). Jamais de modification d'un élément non généré.
- Sauvegarde horodatée avant toute écriture du `.qxw` ; nom `<stem>.<AAAAMMJJ-HHMMSS>[-n].bak.qxw` (suffixe `-n` si le fichier existe déjà) ; on garde les 10 plus récentes.
- Dossier compagnon : `<dossier du projet>/<stem>.lumiere/` contenant `plan.yaml`, `manifest.json`, `positions.yaml`, `corrections/<morceau>.yaml`.
- Cache d'analyse : `~/Library/Caches/lumiere/analysis/<sha256>-v<N>[-librosa].json`, `N` = `ANALYSIS_VERSION` (entier, commence à 2).
- Plafond strobe par défaut `strobe_max_hz = 8` ; dépassable seulement via `regles.strobe_max_hz` dans le plan (max absolu 20).
- Synchro : chaque effet rythmique est réancré au début de chaque partie (dérive bornée à une partie).
- Sorties des outils MCP et messages de validation en français, compacts (jamais de listes brutes de milliers de temps).
- Le plan lumière est la source de vérité : une retouche = modifier le plan puis reconstruire ; même plan + même kit + même analyse → même projet (déterministe).
- Le skill ne présuppose aucun genre : il fonctionne pour tout style (y compris inconnu) et tout type de spectacle, et respecte la dynamique demandée par l'utilisateur quand elle est donnée.

## Review Focus

- Projecteur sans la capacité demandée (couleur sur un projecteur blanc, mouvement sur un PAR, strobe sans canal shutter) : la validation l'explique en français et propose l'équivalent possible ; la compilation dégrade proprement (intensité seule) sans planter. → Task 4 et Task 5.
- Plan qui référence une partie, un groupe, une couleur ou une position inexistants : erreur de validation précise (« partie `refrain_3` inconnue, parties disponibles : … »), jamais une exception pydantic brute. → Task 4.
- Retouche manuelle dans QLC+ puis reconstruction : l'élément retouché est détaché et conservé, le reste reconstruit, les boutons de console de l'utilisateur restent valides. → Task 7.
- Kit modifié entre deux constructions (groupe ajouté/supprimé) : la construction réussit, les IDs des éléments inchangés restent identiques, aucune collision. → Task 7.
- Morceau sans pulsation détectée (tempo 0) avec des effets synchronisés au temps : la validation avertit et la compilation retombe sur une cadence fixe (`cadence_par_defaut_bpm`, défaut 100). → Task 4 et Task 8.

---

## Structure des fichiers

```
src/lumiere/_xml.py                 # local(), child_text(), parse tolérant à l'espace de noms (partagé)
src/lumiere/rig/fixture_def.py      # + kinds cyan/magenta/yellow, plages strobe, slots roue de couleurs, PanMax/TiltMax
src/lumiere/rig/model.py            # + positions 3D, capacités enrichies, build_rig depuis Workspace ou chemin
src/lumiere/audio/analysis.py       # + kicks, ANALYSIS_VERSION, cache utilisateur
src/lumiere/project.py              # dossier compagnon <stem>.lumiere/ (chemins, lecture/écriture YAML/JSON)
src/lumiere/plan/schema.py          # modèles pydantic du plan lumière
src/lumiere/plan/effects.py         # vocabulaire d'effets v1 (paramètres, description française)
src/lumiere/plan/validate.py        # validation contre kit + analyses → liste de problèmes français
src/lumiere/render.py               # ambiance → valeurs DMX par projecteur
src/lumiere/qlc/functions.py        # + add_chaser, add_efx
src/lumiere/manifest.py             # IDs stables, empreintes, détachement, réattachement
src/lumiere/compile.py              # plan + kit + analyses + manifeste → projet QLC+
src/lumiere/mcp_server.py           # nouveaux outils
.claude/skills/eclairagiste/SKILL.md
.claude/skills/eclairagiste/references/{principes,dynamiques,genres,spectacles,vocabulaire}.md
tests/data/reference_effects_v5.qxw # Chaser + EFX + Palette enregistrés par QLC+ (Task 1)
tests/data/qxf/                     # définitions de test (CMY, roue de couleurs, strobe Hz, PanMax)
```

---

### Task 1 : Références QLC+ pour les chenillards et les mouvements (manuel, contrôleur)

**Files:**
- Create: `tests/data/reference_effects_v5.qxw`, section « ## Références d'effets » dans `docs/notes/j1-validation.md`

**Interfaces:**
- Produces: un fichier enregistré par QLC+ 5.3.1 contenant, sur le kit `examples/rigs/rock.qxw` : une Scene, un Chaser « Ref Chaser » (3 pas, temps en ms, `SpeedModes` Common/PerStep), un Chaser en mode Beats (`<TempoType>Beats</TempoType>`), un EFX « Ref EFX » (algorithme Circle sur les 4 lyres, `IsRelative=0`) et un EFX relatif (`IsRelative=1`), un Show contenant un Chaser et un EFX sur deux pistes.

- [ ] **Step 1 :** écrire le projet à la main au format v4 (éléments `Step Number FadeIn Hold FadeOut` + `<Function>` id ; `Algorithm`, `Width`, `Height`, `Rotation`, `StartOffset`, `IsRelative`, `Axis Name="X"` avec `Offset/Frequency/Phase`, `Fixture` avec `ID/Head/Mode/Direction/StartOffset`), l'ouvrir avec `qlcplus5 -o <fichier> -w`, ⌘S.
- [ ] **Step 2 :** vérifier dans la vue 2D que l'EFX bouge les lyres et que le Chaser enchaîne ; noter les différences entre l'écrit à la main et le réenregistré (ordre, attributs ajoutés).
- [ ] **Step 3 : Commit** — `git commit -m "test(data): références Chaser et EFX enregistrées par QLC+ 5.3.1"`

---

### Task 2 : Socle XML unique et kit enrichi

**Files:**
- Create: `src/lumiere/_xml.py`, `tests/data/qxf/Test-CMY.qxf`, `tests/data/qxf/Test-WheelStrobe.qxf`
- Modify: `src/lumiere/rig/fixture_def.py`, `src/lumiere/rig/model.py`, `src/lumiere/qlc/workspace.py`
- Test: `tests/rig/test_capabilities_v2.py`, `tests/qlc/test_workspace.py`

**Interfaces:**
- Produces:
  - `_xml.local(tag) -> str`, `_xml.child_text(el, name, default="") -> str`, `_xml.parse_workspace(path_or_bytes) -> ET.Element` (accepte avec ou sans espace de noms).
  - `ChannelDef(name, kind, capabilities: list[Capability])`, `Capability(min: int, max: int, preset: str, res1: str, res2: str, label: str)`.
  - kinds ajoutés : `cyan`, `magenta`, `yellow`, `pan_fine`/`tilt_fine` inchangés ; `Intensity` de couleur inconnue → `other` (plus `dimmer`).
  - `FixtureDef.pan_max: float`, `FixtureDef.tilt_max: float` (depuis `<Physical><Focus PanMax TiltMax>`, 0 si absent).
  - `Fixture.position_mm: tuple[int, int, int] | None` (depuis `Monitor/FxItem XPos/YPos/ZPos`), `Fixture.definition: FixtureDef | None`.
  - Capacités ajoutées : `cmy`, `color_wheel` uniquement si au moins un slot couleur (`Preset` `ColorMacro`/`ColorWheel` avec `Res1="#rrggbb"`), `strobe_hz` si une capacité `StrobeFreqRange`/`StrobeFrequency` donne des Hz (`Res1`/`Res2`).
  - `build_rig(source: Path | Workspace, library) -> RigModel` (évite la double lecture).
  - `Workspace.load` accepte un fichier sans espace de noms ; message d'erreur français si pas de `<Engine>`.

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

- [ ] **Step 2 :** vérifier l'échec ; **Step 3 :** implémenter (déplacer `local`/`child_text` dans `_xml.py`, garder des réexports) ; **Step 4 :** `uv run pytest -q` tout vert ; **Step 5 : Commit** `feat(rig): capacités CMY, roue, strobe Hz, positions 3D`

---

### Task 3 : Analyse — grosse caisse, version et cache utilisateur

**Files:**
- Modify: `src/lumiere/audio/analysis.py`, `src/lumiere/audio/cache.py`
- Test: `tests/audio/test_analysis.py`

**Interfaces:**
- Produces: `SongAnalysis.kicks: list[float]` (onsets basse fréquence : `librosa.onset.onset_strength` sur un mel limité à `fmax=150`, puis `onset_detect(units="time")`) ; `SongAnalysis.version: int = ANALYSIS_VERSION` ; `ANALYSIS_VERSION = 2` ; cache par défaut `~/Library/Caches/lumiere/analysis` (surchargeable par `LUMIERE_CACHE_DIR`), clé incluant `-v2`.
- Corrections : `apply_corrections(a: SongAnalysis, corrections: list[Correction]) -> SongAnalysis` avec `Correction(action: Literal["deplacer_debut", "renommer", "fusionner", "scinder"], partie: str, temps: float | None, nom: str | None)` ; les parties restent contiguës.

- [ ] **Step 1 : Tests en échec**

```python
def test_kicks_on_low_click(kick_and_hat):  # grosse caisse 60 Hz aux temps 1 et 3, charleston 8 kHz partout
    a = analyze_song(kick_and_hat, use_allin1=False)
    assert len(a.kicks) == pytest.approx(len(a.beats) / 2, rel=0.25)

def test_cache_versioned(click120, tmp_path):
    analyze_song(click120, cache_dir=tmp_path, use_allin1=False)
    assert any("-v2" in p.name for p in tmp_path.iterdir())

def test_corrections_keep_contiguity(click120):
    a = analyze_song(click120, use_allin1=False)
    b = apply_corrections(a, [Correction(action="deplacer_debut", partie=a.sections[1].label, temps=5.0)])
    assert b.sections[1].start == 5.0 and b.sections[0].end == 5.0
```

- [ ] **Step 2-4 :** échec, implémentation, suite verte ; **Step 5 : Commit** `feat(audio): grosse caisse, corrections, cache versionné`

---

### Task 4 : Schéma du plan lumière, vocabulaire d'effets, validation

**Files:**
- Create: `src/lumiere/project.py`, `src/lumiere/plan/{__init__,schema,effects,validate}.py`
- Test: `tests/plan/test_schema.py`, `tests/plan/test_validate.py`, `tests/data/plans/rock_simple.yaml`

**Interfaces:**
- Produces:
  - `project.Companion(project: Path)` : `.dir`, `.plan_path`, `.manifest_path`, `.positions_path`, `.corrections_path(song_id)` ; crée le dossier à l'écriture.
  - Schéma (pydantic, `extra="forbid"`, messages français via `validate.explain`) :
    - `Plan(version: Literal[1], spectacle: Spectacle, palette: dict[str, str], positions: dict[str, dict[str, Position]] = {}, regles: Regles = Regles(), morceaux: list[Morceau])`
    - `Spectacle(type: str, artiste: str = "", style: str = "", intention: str = "", dynamique: Dynamique = Dynamique())` — `type` libre (concert, dj, theatre, danse, conference, mariage…).
    - `Dynamique(mode: Literal["suivre", "retenue", "montee", "contraste", "personnalisee"] = "suivre", description: str = "")`
    - `Regles(strobe_max_hz: float = 8, cadence_par_defaut_bpm: float = 100, eviter: list[str] = [])` (`eviter` : noms d'effets interdits, ex. `["strobe"]`).
    - `Morceau(id: str, titre: str, audio: str, intention: str = "", parties: dict[str, Partie])` — clés de `parties` = étiquettes de l'analyse corrigée, ou `"debut-fin"` en secondes (`"72.0-98.5"`).
    - `Partie(niveau: int = 70 (0–100), ambiance: Ambiance | None = None, groupes: dict[str, Couche] = {}, ponctuations: list[Ponctuation] = [], transition: Transition = Transition())`
    - `Ambiance(couleur: str | None, intensite: int = 100)` ; `Couche(effet: str = "statique", couleur: str | None, intensite: int | None, position: str | None, synchro: Literal["beat","demi_beat","mesure","temps_fort","grosse_caisse","onsets","libre"] = "beat", params: dict[str, float | str] = {})`
    - `Ponctuation(effet: Literal["flash","blackout","hit_couleur"], groupes: list[str] | Literal["tous"], quand: float | Literal["debut","fin","temps_fort_1"], couleur: str | None, duree_beats: float = 1)`
    - `Transition(type: Literal["cut","fondu"] = "cut", beats: float = 0)`
    - `Position(pan: float, tilt: float)` en degrés depuis le centre.
  - `effects.EFFECTS: dict[str, EffectSpec]` avec `EffectSpec(nom, description_fr, capacites_requises: set[str], params: dict[str, ParamSpec])`. Vocabulaire v1 (paramètres et défauts) :
    - `statique` ; `fondu` (`beats`=4) ; `pulse` (`bas`=20 %, `decroissance`=0.5 beat) ; `chase` (`ordre`=gauche_droite|droite_gauche|centre_exterieur|exterieur_centre|aleatoire, `division`=1, `fond`=0 %) ; `cycle_couleur` (`couleurs`=liste de noms de palette, `beats_par_couleur`=4) ; `flash` (`duree`=0.25 beat) ; `strobe` (`hz`=6) ; `balayage` (`forme`=cercle|huit|ligne, `amplitude`=30°, `mesures`=2, `centre`=position) ; `blackout`.
    - `list_effects_fr() -> str`.
  - `validate.validate_plan(plan_dict, rig, analyses: dict[str, SongAnalysis]) -> list[Probleme]` où `Probleme(niveau: Literal["erreur","avertissement"], ou: str, message: str)` ; `validate.format_problems(list) -> str`.

Règles de validation (chacune testée) : groupe inconnu ; partie inconnue (liste les parties disponibles) ; plage `"a-b"` hors durée ou chevauchante ; couleur ni dans la palette ni `#rrggbb` ; position inconnue ; effet inconnu ou dans `regles.eviter` ; capacité manquante (message + alternative : « `Contres` n'a pas de mouvement : `balayage` impossible, essaie `chase` ») ; `strobe.hz` > plafond (ramené au plafond, avertissement) ; synchro `grosse_caisse` avec `kicks` vides ou tempo 0 (avertissement + repli) ; `niveau`/`intensite` hors 0–100 ; YAML invalide → message avec ligne.

- [ ] **Step 1 :** tests en échec (un test par règle ci-dessus, plus `rock_simple.yaml` valide contre le kit rock) ; **Step 2-4 ;** **Step 5 : Commit** `feat(plan): schéma, vocabulaire d'effets, validation`

---

### Task 5 : Rendu — d'une ambiance aux valeurs DMX

**Files:**
- Create: `src/lumiere/render.py`
- Test: `tests/test_render.py`

**Interfaces:**
- Consumes: `Fixture`, `ChannelDef`, `Capability` (Task 2).
- Produces:
  - `parse_color(name_or_hex, palette) -> tuple[int,int,int]` ; noms de base français fournis (`rouge, orange, ambre, jaune, vert, cyan, bleu, indigo, violet, magenta, rose, blanc, blanc_chaud, blanc_froid, uv`).
  - `look_values(fx: Fixture, couleur: rgb | None, intensite: float (0–1), position: Position | None = None, strobe_hz: float | None = None, max_hz: float = 8) -> dict[int, int]` (index de canal → valeur 0–255).
  - Règles : RGB(W/A/UV) → mélange (blanc = min(r,g,b) extrait si canal W) ; CMY → 255 − rgb ; roue → slot de couleur le plus proche (distance RGB) ; sans couleur → intensité seule ; dimmer = intensité × 255, sinon intensité appliquée aux canaux couleur ; shutter ouvert par défaut (capacité `ShutterOpen` ou valeur 255 si inconnue) ; strobe : interpolation linéaire Hz→valeur dans la capacité Hz, plafonnée ; position : `pan_dmx = round((deg / pan_max + 0.5) * 65535)` répartie MSB/LSB (fine si présent), bornée.
  - `intensity_scale(values, fx, factor) -> dict[int,int]` (applique le `niveau` de la partie aux canaux d'intensité seulement).

- [ ] **Step 1 :** tests (couleur sur PAR RGB, RGBW avec extraction du blanc, CMY, roue → slot le plus proche, projecteur sans couleur, strobe 6 Hz sur plage 1–20 Hz, plafond, position 0° → centre, ±pan_max/2 → bornes, `intensity_scale` ne touche pas pan/tilt) ; **Step 2-4 ;** **Step 5 : Commit** `feat(render): ambiances vers valeurs DMX`

---

### Task 6 : Écriture des chenillards et des mouvements

**Files:**
- Modify: `src/lumiere/qlc/functions.py`
- Test: `tests/qlc/test_effects_xml.py`

**Interfaces:**
- Consumes: `tests/data/reference_effects_v5.qxw` (Task 1) — source de vérité des noms et de l'ordre.
- Produces:
  - `ChaserStep(function_id: int, fade_in_ms: int, hold_ms: int, fade_out_ms: int)`
  - `add_chaser(ws, name, path, steps: list[ChaserStep], loop: bool = True, function_id: int | None = None) -> int` (temps en ms, `SpeedModes` PerStep)
  - `EfxFixture(fixture_id: int, head: int = 0, start_offset: int = 0)`
  - `add_efx(ws, name, path, fixtures: list[EfxFixture], algorithm: Literal["Circle","Eight","Line"], width: int, height: int, x_offset: int, y_offset: int, duration_ms: int, propagation: Literal["Parallel","Serial","Asymmetric"] = "Asymmetric", function_id: int | None = None) -> int` (`width/height/offset` en unités EFX 0–255).
  - Mêmes garanties que J0 : validation avant insertion, `|` refusé, `IA/` obligatoire.

- [ ] **Step 1 :** tests de forme contre la référence (même arborescence et attributs que « Ref Chaser » et « Ref EFX ») + atomicité ; **Step 2-4 ;** **Step 5 : Commit** `feat(qlc): chenillards et EFX`

---

### Task 7 : Manifeste — IDs stables, empreintes, détachement

**Files:**
- Create: `src/lumiere/manifest.py`
- Modify: `src/lumiere/qlc/workspace.py` (`function_element(id)`, `vc_page_by_id(id)`, `next_free_id(reserved: set[int])`)
- Test: `tests/test_manifest.py`

**Interfaces:**
- Produces:
  - `Manifest(version: int = 1, entries: dict[str, Entry], pages: dict[str, int])`, `Entry(function_id: int, fingerprint: str, detached: bool = False)`. Clé d'entrée = identifiant logique stable produit par le compilateur (ex. `"titre-3/refrain_1/contres/chase"`).
  - `fingerprint(el: ET.Element) -> str` : SHA-256 de `ET.canonicalize` de l'élément après suppression des espaces non significatifs et de l'attribut `Color` des `ShowFunction` (constat J0 : QLC+ réenregistre à l'identique hors indentation).
  - `Manifest.load(path) / .save(path)` (JSON trié, déterministe).
  - `reconcile(ws, manifest) -> Reconciliation(detached: list[str], removed_by_user: list[str])` : empreinte différente → détaché ; fonction absente → retirée par l'utilisateur (ne pas recréer).
  - `Allocator(ws, manifest)` : `.id_for(key) -> int` réutilise l'ID du manifeste, sinon `ws.next_free_id(reserved=ids du manifeste)` ; jamais d'ID d'un élément non généré.
  - `reattach(manifest, keys: list[str] | Literal["tout"])`.
- Remplace `remove_generated` + max+1 de J0 par : retirer uniquement les entrées non détachées et non conservées, puis réécrire aux mêmes IDs.

- [ ] **Step 1 : Tests en échec** — IDs identiques sur deux constructions ; groupe ajouté entre deux constructions → aucune collision, IDs des éléments inchangés identiques ; élément retouché (changer une valeur de `FixtureVal`) → détaché, conservé, signalé ; élément supprimé à la main → non recréé ; bouton de console utilisateur pointant vers un élément généré toujours valide après reconstruction ; réattachement → réécrit ; une page de console nommée « IA » par l'utilisateur n'est jamais touchée (pages suivies par ID).
- [ ] **Step 2-4 ;** **Step 5 : Commit** `feat(manifest): IDs stables et protection des retouches`

---

### Task 8 : Compilateur

**Files:**
- Create: `src/lumiere/compile.py`
- Test: `tests/test_compile.py`, `tests/data/plans/rock_complet.yaml`, `tests/data/plans/dj_complet.yaml`, `tests/data/plans/acoustique.yaml`

**Interfaces:**
- Consumes: Tasks 2–7.
- Produces: `compile_project(project: Path, plan: Plan, rig: RigModel, analyses: dict[str, SongAnalysis], positions: dict, manifest: Manifest) -> BuildReport` où `BuildReport(fonctions_creees: int, fonctions_reutilisees: int, detachees: list[str], avertissements: list[str], shows: dict[str, str])` et `BuildReport.fr() -> str`.

Traduction (décidée) — pour chaque morceau, chaque partie `[t0, t1[`, chaque groupe :
- tempo local = intervalle médian des `beats` de la partie (repli `cadence_par_defaut_bpm`) ; événements de synchro : `beat` → beats de la partie, `demi_beat` → beats + milieux, `mesure`/`temps_fort` → downbeats, `grosse_caisse` → kicks (repli downbeats), `onsets` → onsets.
- `niveau` de la partie appliqué par `intensity_scale` à toutes les valeurs de la partie (la dynamique est donc réellement visible).
- `statique` → Scene, item de `t0` à `t1`. `fondu` → même Scene avec `FadeIn = beats × tempo`.
- `chase`/`cycle_couleur` → Chaser de Scenes (un pas par projecteur dans l'ordre demandé — `gauche_droite` trie par `position_mm.x`, `aleatoire` utilise un `random.Random(hash(clé))` déterministe — ou par couleur), `hold = période × division`, item de `t0` à `t1` (réancré à chaque partie).
- `pulse`/`flash` en synchro `beat|demi_beat` → Chaser 2 pas (haut avec fade-out, bas) ; en synchro sur événements irréguliers (`grosse_caisse`, `onsets`, `temps_fort`) → une Scene « flash » posée comme item court (`duree`) à chaque événement sur une piste dédiée.
- `strobe` → Scene avec canal strobe calculé par `look_values(strobe_hz=…)`. `blackout` → Scene à 0. `balayage` → EFX (`cercle`→Circle, `huit`→Eight, `ligne`→Line) centré sur la position nommée, amplitude convertie en unités EFX via `pan_max/tilt_max`, `duration_ms = mesures × 4 × période`, items de `t0` à `t1`.
- `ambiance` de la partie appliquée aux groupes sans couche ; `transition.fondu` → `FadeIn` sur les Scenes d'entrée de la partie.
- Ponctuations → items courts sur une piste « Ponctuations ».
- Un Show par morceau `IA/<id>/<titre>` : piste Audio + une piste par groupe + « Ponctuations » ; noms et pistes déterministes.
- Toutes les fonctions sous `IA/<id morceau>/<partie>` ; IDs via `Allocator` ; entrées du manifeste mises à jour ; sauvegarde + rotation des `.bak`.

- [ ] **Step 1 :** tests — compilation des trois plans (rock, DJ, acoustique sans strobe et à `niveau` bas) sur les kits d'exemple ; déterminisme (deux compilations → octets identiques hors horodatage) ; un `chase gauche_droite` sur les contres suit l'ordre X ; `niveau: 30` divise par ~3 les intensités ; strobe plafonné ; balayage sur PAR → dégradé en `statique` + avertissement ; tempo 0 → cadence par défaut + avertissement ; durée du Show = durée de l'audio.
- [ ] **Step 2-4 ;** **Step 5 : Commit** `feat(compile): plan lumière vers projet QLC+`

---

### Task 9 : Outils MCP v2

**Files:**
- Modify: `src/lumiere/mcp_server.py`
- Test: `tests/test_mcp_server.py`

**Interfaces (tous renvoient du français compact) :**
- `read_rig(project)` — résumé + positions 3D + capacités enrichies.
- `analyze_song(audio, project=None)` — applique les corrections du dossier compagnon ; résumé par partie (début–fin, énergie, densité d'attaques, nombre de kicks).
- `correct_structure(project, song_id, corrections: list[dict])`.
- `list_effects()`.
- `define_positions(project, positions: dict[str, dict[str, dict]])` — écrit `positions.yaml` ; défauts proposés pour les lyres accrochées si absent (`centre` 0/0, `public` 0/+45, `sol` 0/−60, `scene_jardin` −35/−30, `scene_cour` +35/−30), marqués « à vérifier dans la vue 3D ».
- `get_plan(project)`, `write_plan(project, yaml_text)` (valide puis écrit ; refuse si erreurs), `validate_plan(project)`.
- `build(project)` — compile, rapport (créées/réutilisées/détachées/avertissements), rappel ⌘S.
- `preview(project, song_id, partie)` — Show temporaire `IA/_apercu` (lumière seule, partie ramenée à 0) chargé et lancé ; `stop()`.
- `reattach(project, keys)`.
- `build_demo` conservé pour J0 mais redirigé vers un petit plan généré.

- [ ] **Step 1 :** tests via appels directs (faux QLC+ de `tests/conftest.py`) pour chaque outil, dont : `write_plan` avec erreur → rien d'écrit et message listant les problèmes ; `build` deux fois → « 0 créée, N réutilisées » ; `preview` crée puis remplace `IA/_apercu`.
- [ ] **Step 2-4 ;** **Step 5 : Commit** `feat(mcp): outils plan lumière, build, aperçu, réattachement`

---

### Task 10 : Skill « éclairagiste » v1 (tout genre, tout spectacle, dynamique au choix)

**Files:**
- Create: `.claude/skills/eclairagiste/SKILL.md`, `.claude/skills/eclairagiste/references/principes.md`, `dynamiques.md`, `genres.md`, `spectacles.md`, `vocabulaire.md`

**Interfaces:**
- Consumes: outils de Task 9.
- `SKILL.md` (frontmatter `name: eclairagiste`, `description` déclenchée par « show lumière », « éclairage », « QLC+ », « plan lumière », « concert », « spectacle ») décrit le déroulé : lire le kit → analyser chaque morceau (corriger la structure si besoin) → **demander ou déduire le type de spectacle, le style et la dynamique voulue** (sans bloquer : proposer une dynamique par défaut et la dire) → proposer une intention par partie (tableau partie / niveau / couleurs / effets / pourquoi) → validation de l'utilisateur → `write_plan` → `build` → `load_in_qlc` → `play`/`preview` → retouches en langage naturel (modifier le plan, jamais le `.qxw`).
- `dynamiques.md` : traduction de chaque mode de `Dynamique` en niveaux et densité d'effets par partie (`suivre` = niveau ≈ énergie de l'analyse ; `retenue` = plafond 60, effets lents, pas de strobe ; `montee` = niveau croissant sur le morceau/la soirée, réserve des effets forts pour la fin ; `contraste` = creux à 20–30 et pics à 100, blackouts avant les refrains ; `personnalisee` = suivre la description de l'utilisateur, en l'expliquant), et comment l'appliquer à un concert entier (arc de soirée).
- `genres.md` : méthode **générique** d'abord (déduire l'énergie, la densité, le tempo et la structure depuis l'analyse ; choisir palette, vitesse et densité d'effets à partir de ces mesures) puis fiches indicatives et non limitatives : rock, metal, punk, pop, chanson, folk/acoustique, jazz, blues, soul/funk, reggae, hip-hop/rap, R&B, électro (house, techno, drum & bass, trance), classique/orchestral, musiques du monde, gospel, et « genre inconnu ».
- `spectacles.md` : concert (groupe live : busking, face pour l'artiste), set DJ/club (continuité, montée, pas de face), théâtre/danse/cirque (pas de synchro au temps, transitions lentes, lisibilité des interprètes), conférence/événementiel (sobriété), mariage/soirée privée, festival (kit partagé).
- `principes.md` : contraste et retenue, couleurs (température, complémentaires), utilisation des blackouts, lisibilité de l'artiste, ne pas tout donner au premier titre, sécurité photosensible (plafond strobe, prévenir l'utilisateur).
- `vocabulaire.md` : lexique pour un non-spécialiste et correspondance avec les effets du plan.

- [ ] **Step 1 :** écrire le skill ; **Step 2 :** essai à blanc : avec Claude Code dans le projet, demander un show pour trois cas très différents (rock énergique, chanson acoustique « tout en retenue », set électro « montée progressive ») sur les kits d'exemple ; vérifier que les plans produits valident et diffèrent nettement (niveaux, effets, palettes) ; consigner dans `docs/notes/j1-validation.md` ; **Step 3 : Commit** `feat(skill): éclairagiste tout genre avec dynamique au choix`

---

### Task 11 : Validation en direct (manuel, contrôleur + utilisateur)

- [ ] **Step 1 :** kit rock + morceau de l'utilisateur : plan → build → load → play ; vérifier dans la vue 3D chenillards, pulsations, mouvements, strobes plafonnés, changements de partie.
- [ ] **Step 2 :** retoucher une scène générée dans QLC+, ⌘S, reconstruire : la scène est détachée et conservée ; réattacher.
- [ ] **Step 3 :** ajouter un groupe au kit dans QLC+, reconstruire : pas de collision, IDs stables.
- [ ] **Step 4 :** kit DJ + morceau électro, dynamique « montée progressive » ; kit rock + morceau calme, dynamique « retenue ».
- [ ] **Step 5 :** consigner dans `docs/notes/j1-validation.md` (y compris la dérive de synchro mesurée sur un morceau entier) ; **Commit** `docs(notes): validation J1`

---

## Plans suivants (hors de ce plan)

- **Plan 3 (J2)** : page de busking (liste de cues par partie avec « partie suivante » + boutons libres, tap tempo).
- **Plan 4 (J3)** : arc de concert outillé (setlist, palette commune, réserve d'effets), empaquetage en plugin Claude Code, création du kit depuis une description, sortie Art-Net vers du vrai matériel.
