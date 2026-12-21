# Avancement

À lire au début d'une nouvelle session, avec `PIPELINE_EXPLIQUE.md` (le but), `notes/decisions.md` (les choix techniques) et `notes/flow_client.md`.

## Fonctionnement du code

- Lancement : `uv run main.py`. Il demande les objets, puis chaque étape de `STEPS` traite tous les objets d'un coup.
- Une étape = un fichier `steps/<nom>.py` avec deux fonctions : `done(asset) -> bool` et `run(assets)`.
- L'état de la pipeline = les fichiers présents dans `assets/<slug>/` (ignoré par git).
- Dans un dossier d'objet : `request.json` (réponses du lancement), `refs/`, `ideas.json`, `proposals/NN.png` (image de l'idée n° NN), `board.png`, `hero.png`, `hero_cut.png`, `trellis/`, `views/`. Un héros déposé à la main (`hero.png` ou `hero_cut.png`, sans `request.json`) saute les idées, les images et le choix. Pour rechoisir un héros : supprimer `hero.png` et relancer (voir aussi les points ouverts).
- Dans `views/` : `clay_<vue>.png` et `cameras.json` (rotation appliquée au brut, cadrage de chaque vue), `attempts/<vue>_NN.png` (essais de Flow), `<vue>.png` (vue gardée), `grid/` (rendus et vues gradués). Vues : front, back, left, right, top, bottom ; left est le côté gauche de l'objet lui-même. Pour rechoisir une vue : supprimer `views/<vue>.png`. Pour corriger l'avant : supprimer `views/` (tout est refait, images Flow comprises).
- Tests hors ligne des étapes 1 et 3 : `uv run python -m unittest discover tests`.
- Les outils externes sont dans `services/`, tous les réglages dans `config.py`.

## Fait

- [x] Squelette : `main.py`, `config.py`.
- [x] Étape 2 : `steps/trellis.py` + `services/colab.py`. Validée de bout en bout le 2026-12-21 (L4, 16 min, environ 0,8 CU).
- [x] Étape 1 : `steps/ideas.py`, `heroes.py`, `pick.py`, `cutout.py` + `services/flow.py`, questions de lancement dans `main.py`, `pyproject.toml` (uv). Validée en réel le 2026-12-21 avec 8 propositions et une référence : idées 38 s, 8 images 71 s, détourage 4 s, chaque image reliée à son idée.
- [x] Étape 3 : `steps/clay.py`, `views.py`, `pick_views.py`, `grid.py` + `blender_scripts/clay_views.py`, `services/blender.py`. Testée en réel le 2026-12-21 sur `robot_guerrier` : argile 7 s, 6 vues en 63 s avec Flow (Nano Banana 2.1, quota du 3 presque épuisé), silhouettes de 0,97 à 0,99 dès le premier essai. Choix et grille essayés sur une copie : les vues du robot restent à choisir par l'utilisateur.
- [x] Notebook v1.12 nettoyé et testé le 2026-12-21 : modèle chargé en 34 s (120 s avant), rendu identique à l'œil à la v1.11.
- [x] Notebook v1.13 validé le 2026-12-21 sur `robot_guerrier`, premier objet passé de l'idée à `raw.glb` : seul l'objet demandé est traité, plus d'avertissement sur les poids, 8,5 min de VM, environ 0,43 CU. La sortie se relit avec `colab log -s model-generator -o sortie.jsonl` (toutes les sessions s'y suivent : lire après le dernier `[NOTEBOOK]`).
- [x] rclone utilise un `client_id` personnel : celui par défaut est partagé et son quota saturé bloquait chaque appel environ 2 min.

## À faire, dans l'ordre

1. [ ] **Étape 4, la reconstruction :** un agent reconstruit l'objet par script Blender. Codex « Astra 6.3 » en effort élevé par défaut, interchangeable dans `config.py` (claude, agy). Procédure reprise de la V1 : passes successives, planches de comparaison, mesures, critique par un sous-agent.

## Points ouverts

- Si le héros change après l'étape 2, ou si un objet est recréé sous le même nom, `steps/trellis.py` reprend l'ancien `raw.glb` (dossier local `trellis/`, puis `outbox/<slug>` sur Drive, que le notebook saute aussi). L'étape 3 garde de même les anciennes vues. En attendant mieux, supprimer à la main `trellis/`, `outbox/<slug>`, `views/`, et `hero.png` si seul `hero_cut.png` avait été déposé ; piste : comparer le hash du héros dans `job.json`.
- Les jobs `un_vaisseau_spatial_v01` et `v02`, sur le Drive mais absents de la V2, ont été traités par le notebook le 2026-12-21. Demander à l'utilisateur s'ils sont à lui.
- `services/colab.py` détecte la fin de session par la présence du nom de session dans la sortie de `colab sessions`. Format vérifié le 2026-12-21 avec une session active : `[model-generator] gpu-l4-… | Hardware: L4 | …`.
- `colab drivemount` demande une validation dans le navigateur à chaque session, puis Entrée : `main.py` doit être lancé dans un vrai terminal.
- Après « Connection was lost », le CLI Colab reste bloqué. La préparation a un timeout de 5 min (jamais déclenché en réel) ; l'exécution du notebook n'en a pas.
