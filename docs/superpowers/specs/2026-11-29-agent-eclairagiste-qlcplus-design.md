# Agent éclairagiste de concert pour QLC+ — Conception

Date : 2026-11-29 · Statut : brouillon, en attente de validation

## 1. Intention

Un « éclairagiste de concert » virtuel : on lui donne un projet QLC+ où le kit lumière
est déjà modélisé, un ou plusieurs morceaux (fichiers audio) et une description de
l'artiste, du style et de l'ambiance voulue. Il analyse la musique, propose une
intention lumière, puis construit le show directement dans QLC+, où on le visualise
(vue 3D) et le retouche.

C'est un projet perso, mais qui doit pouvoir devenir un outil pro : les fichiers produits
doivent être propres, lisibles et retouchables par un vrai technicien lumière.

Le porteur du projet n'est pas éclairagiste : le savoir-faire « design lumière » doit
venir de l'outil (le skill), pas de l'utilisateur.

## 2. Objectifs

- Produire, pour chaque morceau, **un show sur timeline** dans QLC+ calé sur l'audio
  (piste audio incluse) **et une page de busking** sur la console virtuelle (ambiances
  et effets du morceau sur des boutons, pour le jouer en live).
- Fonctionner pour **un seul morceau** comme pour **un concert entier** (setlist), avec
  dans ce cas une dramaturgie sur la soirée (montée en intensité, effets forts gardés
  pour les temps forts, palette cohérente).
- Le kit est lu depuis le projet QLC+ (projecteurs, modes, capacités, adressage, groupes,
  positions 3D). Pas besoin de le décrire.
- Boucle de travail itérative : analyse → intention présentée → validation → construction
  → chargement dans QLC+ → lecture → retouches en langage naturel.
- Tout tourne en local, sans matériel lumière (visualisation dans QLC+).
- **Tout genre, tout spectacle** : l'outil ne se limite à aucun style (rock, électro,
  classique, jazz, chanson, musiques du monde, genre inconnu…) ni à aucun type de
  spectacle (concert, set DJ, théâtre, danse, conférence, mariage, festival…).
- **Dynamique au choix** : l'utilisateur peut préciser la dynamique voulue (suivre la
  musique, retenue, montée progressive, fort contraste, ou sa propre description) ;
  sans précision, l'agent en propose une et la dit.
- **Langues** : le serveur MCP (noms d'outils, descriptions, sorties, messages
  d'erreur, clés du plan lumière, vocabulaire d'effets) et le skill sont **en anglais**.
  L'agent, lui, parle et explique dans **la langue de l'utilisateur**.

## 3. Non-objectifs (pour l'instant)

- Pas de pilotage en direct par l'IA pendant le concert : l'IA prépare, QLC+ (ou
  l'opérateur en busking) joue.
- Pas de création du kit depuis une description en langage courant (jalon ultérieur).
- Pas de support de QLC+ 4 ni d'autres logiciels (grandMA, Eos…).
- Pas d'interface graphique propre : l'interface, c'est Claude + QLC+.
- Pas de gestion du timecode externe (SMPTE/MIDI) dans un premier temps.

## 4. Anti-objectifs (échec même si « ça marche »)

- Un show générique qui clignote en permanence, identique quel que soit le style :
  le résultat doit montrer des choix (contraste, retenue, montée, blackouts).
- Écraser le travail fait à la main dans QLC+ (kit, scènes perso, réglages).
- Un plan lumière illisible pour un humain.
- Des strobes agressifs sans limite (risque photosensible) : fréquence plafonnée par
  défaut, dépassement uniquement si demandé explicitement.

## 5. Contraintes connues

- **Machine** : Mac Apple Silicon (arm64), macOS 27. `uv` et Homebrew installés.
  Python système en 3.9 : le projet utilise son propre Python (3.11 ou 3.12) via `uv`.
- **QLC+ 5** (stable, 5.3.1 au 2026-11-05), non installé pour l'instant.
  - Format projet `.qxw` = XML.
  - Interface web (QLC+ lancé avec `-w`, port 9999) :
    - WebSocket `/qlcplusWS`, commandes `QLC+API|…` disponibles en v5 :
      `getFunctionsList`, `getFunctionStatus`, `setFunctionStatus`, `getFunctionType`,
      `getChannelsValues`, `getWidgetsList`, `isProjectLoaded`, `sdResetChannel`, …
      **Aucune commande ne crée de fonction** → la création passe par le fichier projet.
    - HTTP `/loadProject` : reçoit un XML de projet complet et le charge à chaud
      (exige le niveau d'accès « super admin » côté web). Lu dans le code source,
      **à valider en pratique**.
  - Charger un projet remplace celui ouvert : les modifications non enregistrées dans
    QLC+ seraient perdues.
- **Claude n'entend pas l'audio** : tout passe par l'analyse.
- Bibliothèque de projecteurs QLC+ (`.qxf`) fournie avec l'application ; des définitions
  perso peuvent exister dans le dossier utilisateur QLC+.

## 6. Approches envisagées

| | Principe | Pour | Contre |
|---|---|---|---|
| A | MCP « tout en un » : logique lumière codée en Python, Claude appuie sur le bouton | Prévisible | Rigide, shows qui se ressemblent, savoir-faire enfoui dans le code |
| B | MCP bas niveau (scène, chaser, timeline), Claude compose canal par canal | Liberté totale | Centaines d'appels par morceau, lent, coûteux, erreurs ; intenable pour un concert |
| **C** | **Claude écrit un plan lumière au niveau musical (YAML) ; le MCP le compile en fonctions QLC+** | Claude raisonne en éclairagiste ; plan lisible et retouchable ; construction déterministe ; peu d'appels | Il faut concevoir un vocabulaire d'effets ; ce qui n'y est pas demande d'étendre le compilateur |

**Choix : C.** A échoue sur la créativité (et va contre l'idée de mettre le savoir-faire
dans le skill), B sur l'échelle d'un concert entier.

## 7. Conception

### 7.1 Vue d'ensemble

```
Utilisateur ⇄ Claude + skill « éclairagiste de concert »
                     │ (outils MCP)
                     ▼
            Serveur MCP (Python, stdio)
   ┌──────────┬──────────┬───────────┬──────────────┐
   │ Analyse  │ Lecture  │ Plan      │ Compilateur  │
   │ audio    │ du kit   │ (YAML,    │ plan → .qxw  │
   │          │ (.qxw +  │ schéma    │              │
   │          │ .qxf)    │ validé)   │              │
   └──────────┴──────────┴───────────┴──────┬───────┘
                                             ▼
                               Pont QLC+ (/loadProject,
                               WebSocket QLC+API)
                                             ▼
                                   QLC+ 5 (vue 3D, audio)
```

### 7.2 Analyse audio

- **Sorties** (JSON, mis en cache par empreinte du fichier audio) : tempo, beats,
  temps forts (downbeats/mesures), parties étiquetées (intro, couplet, refrain, pont,
  solo, break, outro) avec début/fin, courbe d'énergie (par beat et par partie),
  attaques (onsets).
- **Outils** :
  - `librosa` : tempo, beats, énergie, onsets (socle fiable).
  - **All-In-One** (variante qui s'installe proprement sur Mac Apple Silicon :
    `all-in-one-infer` ou `all-in-one-mps`, à départager) : downbeats + parties étiquetées.
  - **Optionnel** : séparation des sources (Demucs) pour suivre grosse caisse, caisse
    claire, basse et présence de la voix séparément.
- **Corrections manuelles** : un fichier de corrections par morceau (« le refrain 1
  commence à 1:12 », « fusionner couplet 2 et pré-refrain ») appliqué par-dessus
  l'analyse. Elles survivent à une ré-analyse.
- L'analyse doit se dégrader proprement : si All-In-One échoue, découpage non étiqueté
  par librosa + étiquetage proposé par Claude, que l'utilisateur confirme.

### 7.3 Lecture du kit

- Lit le `.qxw` : projecteurs, fabricant/modèle/mode, adresse et univers, groupes de
  projecteurs, positions dans la vue 3D.
- Résout les définitions `.qxf` (bibliothèque QLC+ + dossier perso) pour connaître les
  capacités de chaque canal : intensité, RVB/RVBW, CMY, roue de couleurs, pan/tilt,
  strobe, gobo, zoom…
- Produit un **modèle du kit** abstrait, adressé par **groupes**. Les groupes définis
  dans QLC+ sont l'unité que le plan manipule (« contres », « face », « lyres »,
  « strobes »). S'il n'y en a pas, l'agent propose un regroupement (par type et
  position) que l'utilisateur valide ; il est ensuite écrit dans le projet.

### 7.4 Le plan lumière (format pivot)

Fichier YAML, versionné (champ `version` du schéma), validé par un schéma (pydantic).
Structure :

- **Concert** : nom, liste ordonnée de morceaux, palette de couleurs nommées,
  arc dramatique (intensité visée par morceau), règles globales (ex. plafond de strobe).
- **Morceau** : fichier audio, référence à l'analyse, style/intention en texte libre,
  parties.
- **Partie** (alignée sur l'analyse, ou sur une plage de temps explicite) : pour chaque
  groupe, une **ambiance** (couleur, intensité, position pour les lyres) et/ou un
  **effet** du vocabulaire, une **synchro** (`beat`, `mesure`, `grosse_caisse`,
  `onsets`, durée libre), une **transition** d'entrée (`cut`, `fondu` + durée).
- Ponctuations : « hits » ponctuels (flash, blackout) à un temps précis ou sur un
  temps fort.
- **Positions des lyres** : des **positions nommées** (« public », « chanteur »,
  « sol », « plafond »…), définies une fois dans le projet QLC+ (palettes de position
  de QLC+ 5 si elles s'y prêtent, sinon stockées par l'outil). Le plan et les effets
  de mouvement s'expriment avec ces noms (« balayage public → chanteur »). Le calcul
  automatique du pointage à partir de la géométrie 3D est reporté à plus tard.

Exemple :

```yaml
morceau: "Titre 3"
parties:
  refrain_1:
    ambiance_generale: { couleur: blanc_chaud, intensite: 90 }
    groupes:
      contres: { effet: chase, synchro: beat, sens: gauche_droite }
      strobes: { effet: flash, synchro: grosse_caisse }
      lyres:   { effet: balayage, vitesse: 2_mesures, couleur: ambre }
    transition: { type: cut }
```

Le plan est **la** source de vérité de ce que l'IA génère : une retouche = modifier le
plan puis reconstruire.

### 7.5 Vocabulaire d'effets (v1)

Petit et extensible : `statique`, `fondu`, `pulse` (sur synchro), `chase` (ordre, sens,
cadence), `flash` / `strobe` (cadence ou sur onsets, plafonné), `cycle_couleur`,
`balayage` (mouvement lyres, via EFX), `blackout`. Chaque effet a des paramètres typés
et une traduction documentée en fonctions QLC+. `list_effects` expose le vocabulaire
à Claude.

### 7.6 Compilateur (plan + kit + analyse → projet QLC+)

- Traduit le plan en fonctions QLC+ : scènes (ambiances), chasers/séquences, EFX
  (mouvements), puis, par morceau :
  - un **Show** (timeline) avec la piste audio et des pistes par groupe, chaque
    fonction placée au temps calculé depuis l'analyse ;
  - une **page de console virtuelle** (busking), pensée pour un groupe qui joue en
    live (tempo et structure qui varient) : une **liste de cues par partie** du morceau
    (intro, couplet, refrain…) avec un bouton « partie suivante » (Go), plus des boutons
    libres pour les ambiances et effets du morceau, un tap tempo / réglage de vitesse
    et un blackout.
- **Concert** : un seul projet QLC+ contenant tous les morceaux. Chaque morceau est
  lancé par l'opérateur (pas d'enchaînement automatique des Shows) : c'est ce qui
  fonctionne avec un vrai groupe. Le show sur timeline sert à la conception, à la
  démonstration et aux concerts joués sur bande/métronome.
- **Ne touche qu'à ce qu'il a généré** : les éléments générés sont identifiables (dossier
  de fonctions et préfixe de nom dédiés, ex. `IA/<morceau>/…`). Le kit, les groupes et
  tout ce qui n'a pas été généré sont préservés.
- **Protection des retouches manuelles (décidé : option B)** :
  - Un **manifeste** (fichier à côté du projet) associe chaque élément du plan
    (morceau / partie / groupe / effet) à l'identifiant de la fonction QLC+ générée et
    à une empreinte de son contenu.
  - **Identifiants stables** : un même élément du plan garde le même identifiant d'une
    construction à l'autre, pour que les boutons de console (y compris ceux ajoutés
    à la main) restent valides.
  - Avant chaque construction, le compilateur compare le projet actuel au manifeste.
    Un élément dont l'empreinte a changé a été retouché à la main : il est
    **détaché** (il appartient désormais à l'utilisateur, l'IA ne le régénère plus)
    et signalé dans le rapport de construction.
  - L'utilisateur peut **réattacher** explicitement un élément détaché (l'IA reprend
    la main et écrase la retouche).
  - Granularité : l'unité est la fonction QLC+. Retoucher le Show d'un morceau
    détache tout le Show de ce morceau ; l'agent le signale et propose soit de garder
    la version manuelle, soit de réattacher.
  - Un élément généré supprimé à la main est considéré comme volontairement retiré :
    il n'est pas recréé, sauf réattachement.
- **Déterministe** : même plan + même kit + même analyse → même projet.
- Plafonds de sécurité appliqués ici (fréquence de strobe).
- Sauvegarde horodatée du `.qxw` avant chaque écriture.

### 7.7 Pont QLC+

- Écrit le `.qxw` sur disque (le fichier sur disque est la référence ; l'utilisateur
  enregistre dans QLC+ avant de demander une construction — rappelé par l'agent).
- Envoie le projet via `/loadProject`, attend `isProjectLoaded`.
- Prévisualisation : `getFunctionsList` + `setFunctionStatus` pour lancer le show d'un
  morceau, une ambiance, ou une partie. L'API ne permet pas (a priori) de démarrer un
  Show à un temps donné : la prévisualisation d'une partie passera par un Show de
  prévisualisation temporaire ne contenant que cette partie (à confirmer au jalon 0).
- Si QLC+ ne tourne pas ou que l'interface web est inaccessible : le fichier est quand
  même écrit, et l'outil dit à l'utilisateur de l'ouvrir à la main.

### 7.8 Serveur MCP — outils

| Outil | Rôle |
|---|---|
| `analyze_song(audio)` | Analyse (avec cache) et renvoie un résumé lisible + chemin du JSON |
| `correct_structure(song, corrections)` | Applique des corrections à la structure |
| `read_rig(project)` | Résumé du kit (groupes, capacités, positions) |
| `define_groups(project, groups)` | Écrit des groupes proposés dans le projet |
| `list_effects()` | Vocabulaire et paramètres |
| `get_plan` / `write_plan` / `validate_plan` | Lecture, écriture, validation du plan |
| `build(project, plan)` | Compile et écrit le projet ; renvoie un rapport |
| `load_in_qlc(project)` | Charge le projet dans QLC+ |
| `preview(song, part?)` / `stop()` | Lecture dans QLC+ |

Les réponses des outils sont des résumés compacts (Claude ne reçoit jamais des milliers
de beats bruts).

### 7.9 Skill « éclairagiste de concert »

- **Déroulé** : lire le kit → analyser le(s) morceau(x) → (concert) arc dramatique →
  intention lumière par partie présentée à l'utilisateur → validation → plan →
  construction → chargement → lecture → retouches.
- **Principes de design lumière** : contraste et retenue, dramaturgie, usage des
  couleurs, des blackouts et des strobes, lisibilité de l'artiste (face), ne pas tout
  donner dès le premier titre, cohérence de palette sur un concert.
- **Méthode générique d'abord** : déduire énergie, densité, tempo et structure de
  l'analyse pour n'importe quel style, y compris inconnu ; puis **fiches indicatives**
  par genre (une vingtaine) et **par type de spectacle**.
- **Dynamiques** : traduction de chaque mode de dynamique en niveaux et densité
  d'effets par partie et sur une soirée.
- **Lexique** pour un utilisateur non spécialiste.
- Sécurité photosensible.
- Rédigé en anglais ; l'agent répond dans la langue de l'utilisateur.

## 8. Expérience type

1. L'utilisateur ouvre son projet QLC+ (kit modélisé), l'enregistre, lance QLC+ avec
   l'interface web.
2. « Voici 3 morceaux d'un groupe de rock indé, salle de 300 personnes, ambiance sombre
   et tendue, explosion sur le dernier titre. »
3. L'agent lit le kit, analyse les morceaux, propose un arc et une intention par partie.
4. L'utilisateur corrige (« le refrain du 2 démarre plus tôt », « moins de rouge »).
5. L'agent écrit le plan, construit, charge dans QLC+ et lance la lecture.
6. Retouches en langage naturel → plan modifié → reconstruction.

## 9. Jalons

- **J0 — Validation technique** : installer QLC+ 5 ; vérifier `/loadProject`,
  `isProjectLoaded`, `setFunctionStatus` ; écrire par programme un `.qxw` minimal
  (une scène, un Show avec piste audio, une page de console virtuelle) qui s'ouvre
  correctement ; installer et tester All-In-One sur Apple Silicon. Le format exact des
  Shows et de la console virtuelle s'apprend sur des fichiers enregistrés par QLC+
  lui-même.
- **J1 — Un morceau, show sur timeline** : kit de démonstration (PAR RVB + lyres +
  strobe), analyse, plan, compilation, chargement, lecture.
- **J1.5 — Voix et paroles** (prochain chantier, demandé par l'utilisateur le 2026-11-30) :
  - **Présence de la voix** : séparation des sources (Demucs, local) → pour chaque partie,
    les moments où la voix est présente. Usage : face et lyre sur le chanteur quand il
    chante, effets mis en avant sur les passages instrumentaux.
  - **Paroles minutées** : transcription locale (type Whisper) → texte mot par mot avec
    les temps, ou paroles collées par l'utilisateur puis calées sur la voix. Claude en tire
    le sens et l'émotion (palette, intention, contraste texte / musique) et repère les
    mots-clés et lignes fortes (titre chanté, phrase a cappella) pour y caler accents,
    blackouts ou coups de blinders. Nouvelle synchro du plan : sur un mot / une ligne.
  - **Contraintes** : tout reste local ; les paroles sont protégées par le droit d'auteur
    → utilisées pour concevoir le show, jamais enregistrées dans le projet ni republiées
    (seuls des repères temporels et des mots-clés courts peuvent être conservés dans
    l'analyse) ; dépendances lourdes en option, comme All-In-One.
- **J2 — Busking** : page de console virtuelle par morceau.
- **J3 — Concert entier** : setlist, arc dramatique, palette commune.
- **J4 et après** : création du kit depuis une description, séparation des sources,
  timecode, sortie Art-Net vers du vrai matériel.

## 10. Décidé avec l'utilisateur

- QLC+ 5 comme cible unique.
- Approche C (plan lumière + compilateur).
- Le kit est lu depuis le projet QLC+ ; la description en langage courant est pour plus tard.
- Produire à la fois le show sur timeline et le kit de busking.
- Un morceau seul et un concert entier doivent tous deux être possibles.
- L'« agent » est Claude + un skill, pas un agent programmé à part.
- Pas de pilotage en direct par l'IA pendant le concert.
- Retouches manuelles dans QLC+ : détectées et protégées (élément « détaché »),
  réattachables sur demande (option B).
- Tout genre musical et tout type de spectacle ; dynamique précisable par l'utilisateur.
- MCP et skill en anglais ; l'agent s'adapte à la langue de l'utilisateur.
- Plafond strobe par défaut à 4 Hz (relevable jusqu'à 20 sur demande explicite).
- Prochain chantier : voix et paroles (J1.5).

## 11. Choix de Claude (à vérifier par l'utilisateur)

- Python + SDK MCP officiel, transport stdio, environnement géré par `uv`.
- Cible : Claude Code (dont l'onglet Code de l'app desktop), livré sous forme de
  plugin Claude Code (serveur MCP + skill). Claude Desktop « chat » plus tard.
- Page de busking organisée en liste de cues par partie (Go) + boutons libres ;
  morceaux lancés à la main par l'opérateur dans un concert.
- Lyres pointées via des positions nommées, pas par calcul 3D.
- Analyse : librosa + All-In-One, Demucs en option ; corrections manuelles persistantes.
- Plan en YAML validé par schéma.
- Le plan adresse des groupes de projecteurs, pas des projecteurs individuels.
- Plafond de fréquence de strobe par défaut.
- Sauvegarde du projet avant chaque écriture ; le compilateur ne touche qu'à ce qu'il a généré.

## 12. Laissé au constructeur

- Structure du code, nommage, tests.
- Traduction exacte de chaque effet en fonctions QLC+ (chaser à tempo vs fonctions
  posées beat par beat sur la timeline), tant que la synchro reste juste sur toute la
  durée du morceau.
- Choix entre `all-in-one-infer` et `all-in-one-mps`.
- Format du cache d'analyse et du fichier de corrections.
- Mise en page des pages de console virtuelle.

## 13. Risques et inconnues

- `/loadProject` : comportement réel, authentification, durée de chargement.
- Format `.qxw` v5 des Shows, de l'audio et de la console virtuelle : peu documenté,
  à apprendre sur des fichiers réels ; risque de fichiers que QLC+ refuse.
- Précision de l'étiquetage des parties (All-In-One) selon les styles.
- Dérive de synchro entre audio et effets sur un long morceau.
- Prévisualisation d'une partie précise (démarrage d'un Show à un temps donné).
