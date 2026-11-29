# Validation J0

## Analyse audio (All-In-One)

- **Paquet retenu** : `all-in-one-infer` 3.1.0 (extra optionnel `structure`), module Python `allin1_infer`. `all-in-one-mps` n'a pas été essayé : le premier paquet fonctionne.
- **Installation** : `uv add --optional structure all-in-one-infer` passe (~15 s, tire torch 2.15). Deux écarts à connaître :
  - `torchaudio` n'est pas déclaré comme dépendance du paquet (import échoue) : ajouté explicitement à l'extra `structure`.
  - torchaudio >= 2.11 ne décode plus mp3/ogg sans `torchcodec` : `structure.py` convertit donc tout fichier non wav/flac en WAV temporaire via librosa avant l'analyse.
- **Exécution** : CPU uniquement. Sur MPS, demucs échoue (`Expected all tensors to be on the same device, mps:0 and cpu`), donc `device="cpu"` est imposé. Les poids du modèle sont téléchargés au premier appel (HF Hub).
- **Temps de calcul** (CPU, Apple Silicon, hors téléchargement des poids) : `nutcracker` (2:00) ≈ 25 s ; `brahms` (0:46) ≈ 8 s. Extrapolation pour 4 min : ≈ 50 s.
- **Qualité des étiquettes** (morceaux d'exemple de librosa, musique classique, pas de morceau personnel) :
  - `nutcracker` : 111 BPM / 53 downbeats détectés ; sections tout étiquetées `intro` (5 segments contigus) plus `start` (1,1 s) et `end` (2,8 s). Les frontières semblent plausibles, les étiquettes non : le modèle est entraîné sur de la pop (Harmonix).
  - `brahms` : `start`, `intro` x2, `start`. Même limite.
  - Conclusion : utile pour les frontières et les downbeats, étiquettes à prendre avec prudence hors pop/rock. À revalider sur de vrais morceaux de concert.
- Les tests normaux n'exigent pas All-In-One (`use_allin1=False` ou `analyze_structure` patché ; sans le paquet la fonction retourne `None` et on retombe sur librosa).

## Projet de référence QLC+ 5

`tests/data/reference_v5.qxw` a été capturé avec QLC+ 5.3.1 le 2026-11-29 : on a chargé un projet v4 écrit à la main (`-o file -w`) puis on l'a réenregistré depuis QLC+ (⌘S), donc le fichier est la sortie du writer de QLC+ lui-même. `tests/data/ref_audio.wav` (5 s) est l'audio vers lequel il pointe.

## Validation de bout en bout

Réalisée le 2026-11-29 avec QLC+ 5.3.1 (`/Applications/QLC+.app`, exécutable `Contents/MacOS/qlcplus5`), lancé avec `-o <projet> -w`.

- **Lancement** : `"/Applications/QLC+.app/Contents/MacOS/qlcplus5" -o <projet.qxw> -w` (ou `open -n -a "QLC+" --args -o <projet.qxw> -w`). L'interface web répond sur `127.0.0.1:9999` sans authentification.
- **Kits de test** : `examples/rigs/rock.qxw` (15 projecteurs, 5 groupes) et `examples/rigs/dj.qxw` (18 projecteurs, 4 groupes), écrits à la main puis réenregistrés par QLC+. `build_rig` les lit avec la vraie bibliothèque QLC+ (capacités correctes : lyres `pan_tilt/gobo/color_wheel`, PAR `rgb`, blinders `dimmer/strobe`).
- **Chaîne complète** sur une copie du kit rock et un morceau de test (« Let's Go Fishin' », exemple librosa, 2:13) : `read_rig` → `analyze_song` (117 BPM, 5 parties, 2,3 s, repli librosa car l'extra All-In-One n'est pas installé dans l'environnement de base) → `build_demo` (5 scènes, Show 133 s, page de console, sauvegarde `.bak.qxw`) → `load_in_qlc` (0,4 s, 7 fonctions) → `play("IA/Démo/Démo")`.
- **`/loadProject`** : charge à chaud sans relancer QLC+, `isProjectLoaded` passe à `true` en moins d'une seconde. Le titre de la fenêtre QLC+ garde l'ancien nom de fichier : un ⌘S dans QLC+ après un chargement web écraserait donc le fichier affiché dans le titre, pas le projet chargé. À signaler à l'utilisateur.
- **Synchro** : en interrogeant `getFunctionStatus` toutes les 5 s pendant la lecture, la scène 1 reste active jusqu'à ~0:49, la scène 2 prend le relais (partie 0:49–0:53), puis la scène 3 : les changements suivent les parties de l'analyse. Pas de dérive visible sur la première minute ; à mesurer précisément au jalon J1.
- **Vue 2D** : les projecteurs de la scène active s'allument avec la bonne couleur.
- **Pas encore vérifié** : démarrage d'un Show à un temps donné (l'API ne semble pas le permettre, à traiter en J1 via un Show de prévisualisation) ; rendu de la vue 3D pendant la lecture ; perte des modifications non enregistrées au rechargement (comportement attendu : le projet est remplacé).


### Vérifications complémentaires (après la revue finale)

- **Le chemin `IA/…` survit à un réenregistrement par QLC+** : projet généré par `build_demo`, rouvert avec `qlcplus5 -o … -w` puis ⌘S. Les 7 fonctions gardent `Path="IA/Démo"`, et le fichier réenregistré est identique au nôtre à l'indentation près (même ordre d'attributs, mêmes valeurs). Conséquence pour J1 : les empreintes du manifeste peuvent porter sur une forme canonique simple (XML sans espaces) ; reste à vérifier ce que QLC+ normalise quand un humain modifie un élément.
- **Kit et éléments non générés intacts** après génération, chargement et réenregistrement (15 projecteurs, 5 groupes, monitor 3D).
- **Page de console « IA – Démo »** : visible dans QLC+ à côté des pages 1 à 4, 5 boutons ; un clic sur « Contres – bleu » lance bien la scène correspondante (`getFunctionStatus` → `Running`).
- **Audio** : `<Source>fishin.ogg</Source>` relatif au projet, relu sans erreur par QLC+.

## À reprendre au plan 2

- **IDs stables (priorité 1)** : `build_demo` repose sur « tout supprimer sous `IA/` puis max+1 ». Si le kit change entre deux générations, un nouvel ID peut prendre celui qu'attend encore l'audio ou le Show → erreur, rien n'est enregistré. Le manifeste J1 doit faire un upsert par ID stable (et réserver les anciens IDs).
- **Pages générées** : `remove_generated` considère aussi une page de console nommée exactement « IA » comme générée ; le manifeste doit suivre les pages par ID.
- **Avant le compilateur** : les canaux `Intensity` de couleur inconnue (cyan, magenta…) sont classés `dimmer` ; un dimmer à 255 sur un canal cyan éteint le projecteur.
- **Avant de changer `SongAnalysis`** : ajouter une version à la clé du cache d'analyse ; ne jamais prendre le chemin audio dans `SongAnalysis.path` (il peut être celui d'une copie).
- **Un seul lecteur XML** : `rig/model.py` et `qlc/workspace.py` lisent le `.qxw` chacun de leur côté (helpers à mettre dans `_xml.py`, `Workspace` à rendre tolérant à l'absence d'espace de noms).
- **Audio hors du dossier du projet** : vérifier en direct que QLC+ résout bien un `<Source>` relatif quand le projet chargé n'est pas celui ouvert au lancement ; sinon écrire des chemins absolus.
- Petits points restants : sauvegardes `.bak.qxw` sans rotation (horodatage à la seconde), erreurs HTTP 4xx/5xx de `/loadProject` annoncées comme « lance QLC+ avec -w », port `LUMIERE_QLC_PORT` invalide, couleurs des éléments du Show par piste plutôt que par type.
