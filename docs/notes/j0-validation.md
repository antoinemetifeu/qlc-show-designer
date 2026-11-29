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

À compléter (validation réelle avec QLC+ 5, Task 6 étapes 5-6).
