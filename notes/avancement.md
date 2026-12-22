# Avancement

À lire au début d'une nouvelle session, avec `PIPELINE_EXPLIQUE.md` (le but), `notes/decisions.md` (les choix techniques) et `notes/flow_client.md`.

## Fonctionnement du code

- Lancement : `uv run main.py`. Il demande les objets, puis chaque étape de `STEPS` traite tous les objets d'un coup.
- Une étape = un fichier `steps/<nom>.py` avec deux fonctions : `done(asset) -> bool` et `run(assets)`.
- L'état de la pipeline = les fichiers présents dans `assets/<slug>/` (ignoré par git).
- Dans un dossier d'objet : `request.json` (réponses du lancement), `refs/`, `ideas.json`, `proposals/NN.png` (image de l'idée n° NN), `board.png`, `hero.png`, `hero_cut.png`, `trellis/`, `views/`, `rebuild/`. Un héros déposé à la main (`hero.png` ou `hero_cut.png`, sans `request.json`) saute les idées, les images et le choix. Pour rechoisir un héros : supprimer `hero.png` et relancer (voir aussi les points ouverts).
- Dans `views/` : `clay_<vue>.png` et `cameras.json` (rotation appliquée au brut, cadrage de chaque vue), `attempts/<vue>_NN.png` (essais de Flow), `<vue>.png` (vue gardée), `grid/` (rendus et vues gradués). Vues : front, back, left, right, top, bottom ; left est le côté gauche de l'objet lui-même. Pour rechoisir une vue : supprimer `views/<vue>.png`. Pour corriger l'avant : supprimer `views/` et `rebuild/` (tout est refait, images Flow comprises).
- Dans `rebuild/` : `build.py` (le script Blender écrit par l'agent), `notes.md`, `critique_1.md`, `critique_2.md`, `report.md` (écrit en dernier par l'agent : travail fini), `passes/NNN/` (un contrôle : modèle, rendus, planches, `measures.json`, copie de `build.py`), `model.glb` (le résultat). Un travail interrompu est repris au lancement suivant. Pour l'améliorer : supprimer `model.glb` et relancer ; pour repartir de zéro : supprimer `rebuild/`.
- Repartir d'une passe, avec un message facultatif pour l'agent : `uv run python -m steps.rebuild <slug> <passe> "message"` (`restart` dans `steps/rebuild.py`), quand aucun agent ne travaille sur l'objet. L'ancien `rebuild/` part en entier dans `archives/rebuild_NN/`, jamais effacé automatiquement (environ 300 Mo pour 8 passes). La consigne de reprise attend dans `rebuild/reprise.md` jusqu'à la livraison.
- L'agent de l'étape 4 suit `consignes/reconstruction.md` et se contrôle avec `check.py`. Il se choisit dans `config.py` (`AGENT`).
- Interface : `maquette/` (voir son README), complète mais simulée : pas encore branchée à la pipeline.
- Tests hors ligne des étapes 1, 3 et 4 et de l'interface (la 4 lance le vrai Blender, l'interface le vrai Chrome) : `uv run python -m unittest discover tests`.
- Les outils externes sont dans `services/`, tous les réglages dans `config.py`.

## Fait

- [x] Squelette : `main.py`, `config.py`.
- [x] Étape 2 : `steps/trellis.py` + `services/colab.py`. Validée de bout en bout le 2026-12-21 (L4, 16 min, environ 0,8 CU).
- [x] Étape 1 : `steps/ideas.py`, `heroes.py`, `pick.py`, `cutout.py` + `services/flow.py`, questions de lancement dans `main.py`, `pyproject.toml` (uv). Validée en réel le 2026-12-21 avec 8 propositions et une référence : idées 38 s, 8 images 71 s, détourage 4 s, chaque image reliée à son idée.
- [x] Étape 3 : `steps/clay.py`, `views.py`, `pick_views.py`, `grid.py` + `blender_scripts/clay_views.py`, `services/blender.py`. Testée en réel le 2026-12-21 sur `robot_guerrier` : argile 7 s, 6 vues en 63 s avec Flow (Nano Banana 2.1, quota du 3 presque épuisé), silhouettes de 0,97 à 0,99 dès le premier essai. Vues du robot : le premier essai de chacune, gardé avec la reconstruction de l'étape 4.
- [x] Notebook v1.12 nettoyé et testé le 2026-12-21 : modèle chargé en 34 s (120 s avant), rendu identique à l'œil à la v1.11.
- [x] Notebook v1.13 validé le 2026-12-21 sur `robot_guerrier`, premier objet passé de l'idée à `raw.glb` : seul l'objet demandé est traité, plus d'avertissement sur les poids, 8,5 min de VM, environ 0,43 CU. La sortie se relit avec `colab log -s model-generator -o sortie.jsonl` (toutes les sessions s'y suivent : lire après le dernier `[NOTEBOOK]`).
- [x] rclone utilise un `client_id` personnel : celui par défaut est partagé et son quota saturé bloquait chaque appel environ 2 min.
- [x] Étape 4 : `steps/rebuild.py`, `check.py`, `consignes/`, `services/sandbox.py` + `blender_scripts/check_rebuild.py`. Testée en réel le 2026-12-21 sur `robot_guerrier` avec Codex, avant l'ajout du bac à sable : 25 min, 8 contrôles d'environ 15 s, deux critiques, 814 pièces étanches, 76 356 triangles, silhouette du héros à 0,927 (0,949 pour le brut). Bac à sable essayé avec les trois agents sur une tâche courte, pas encore sur une reconstruction entière.

## Points ouverts

- Reprise d'une passe : testée sans vrai agent. Les passes faites avant le 2026-12-22 n'ont pas de copie de `notes.md` ni des critiques : en repartir (sauf de la dernière) fait recommencer les notes.
- **Prochaine étape : brancher l'interface à la pipeline**, voir `notes/branchement_interface.md` (questions à poser d'abord, plan, pièges).
- `check.py` rend à `config.CLAY_SIZE` et compare aux rendus argile existants : changer ce réglage entre les étapes 3 et 4 fausse les scores sans erreur (0,918 devient 0,226).
- Si le héros change après l'étape 2, ou si un objet est recréé sous le même nom, `steps/trellis.py` reprend l'ancien `raw.glb` (dossier local `trellis/`, puis `outbox/<slug>` sur Drive, que le notebook saute aussi). Les étapes 3 et 4 gardent de même les anciennes vues et l'ancienne reconstruction. En attendant mieux, supprimer à la main `trellis/`, `outbox/<slug>`, `views/`, `rebuild/`, et `hero.png` si seul `hero_cut.png` avait été déposé ; piste : comparer le hash du héros dans `job.json`.
- Étape 4 : le renouvellement des connexions de Codex et d'agy depuis le bac à sable n'a pas été vu. Si un agent se dit déconnecté, se reconnecter (`codex login`, ou la commande d'agy dans `notes/decisions.md`).
- Les jobs `un_vaisseau_spatial_v01` et `v02`, sur le Drive mais absents de la V2, ont été traités par le notebook le 2026-12-21. Demander à l'utilisateur s'ils sont à lui.
- `services/colab.py` détecte la fin de session par la présence du nom de session dans la sortie de `colab sessions`. Format vérifié le 2026-12-21 avec une session active : `[model-generator] gpu-l4-… | Hardware: L4 | …`.
- `colab drivemount` demande une validation dans le navigateur à chaque session, puis Entrée : `main.py` doit être lancé dans un vrai terminal.
- Après « Connection was lost », le CLI Colab reste bloqué. La préparation a un timeout de 5 min (jamais déclenché en réel) ; l'exécution du notebook n'en a pas.
