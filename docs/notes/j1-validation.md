# Validation J1 — plan lumière, compilateur et skill

## Références d'effets

`tests/data/reference_effects_v5.qxw` a été capturé le 2026-11-30 avec QLC+ 5.3.1 : projet écrit à la main sur le kit `examples/rigs/rock.qxw` (3 Scenes, 2 Chasers, 2 EFX, 1 Show), ouvert avec `qlcplus5 -o … -w` puis réenregistré avec ⌘S. Le source écrit à la main est généré par `.lumiere/j1/make_ref_effects.py` (non versionné).

Normalisations constatées au réenregistrement :
- **Chaser** : ordre `Speed`, `Direction`, `RunOrder`, `SpeedModes`, puis `<Step Number FadeIn Hold FadeOut>ID</Step>` ; temps en ms.
- **Chaser « Beats »** : la balise `<TempoType>Beats</TempoType>` écrite avant `<Speed>` a été **perdue** (le Chaser est redevenu en temps). On reste donc sur des Chasers en millisecondes, calculés depuis le tempo de chaque partie (déjà la décision du plan).
- **EFX** : QLC+ réordonne — d'abord les `<Fixture>` (`ID`, `Head`, `Mode`, `Direction`, `StartOffset`), puis `PropagationMode`, `Speed`, `Direction`, `RunOrder`, `Algorithm`, `Width`, `Height`, `Rotation`, `StartOffset`, `IsRelative`, et **ajoute** `<DimmerControl>0</DimmerControl>`, puis les deux `<Axis Name="X|Y">` (`Offset`, `Frequency`, `Phase`). L'écrivain doit produire exactement cet ordre pour que l'empreinte du manifeste ne change pas au premier ⌘S.
- **Show** : `Color` ajouté sur chaque `ShowFunction` (déjà connu).

Vérifié en direct : en lançant le Show, le Chaser fait défiler les contres (un PAR rouge à la fois) et l'EFX fait tourner les 4 lyres (les indicateurs pan/tilt bougent dans la vue 2D, décalés entre lyres en mode `Asymmetric`).

## Écriture des chenillards, mouvements et groupes

Le 2026-11-30 : deux Scenes, un Chaser, un EFX (Circle sur les 4 lyres) et un groupe écrits par `lumiere.qlc.functions` sur une copie du kit rock, ouverts dans QLC+ 5.3.1 puis réenregistrés (⌘S) : fichier **identique à l'indentation près**, et le Chaser comme l'EFX tournent (`Running`). Une empreinte calculée sur le XML canonique sans espaces est donc stable pour ces types.
