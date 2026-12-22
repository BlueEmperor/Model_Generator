# Avancement

À lire au début d'une nouvelle session, avec `PIPELINE_EXPLIQUE.md` (le but), `notes/decisions.md` (les choix techniques) et, pour la refonte en cours, `notes/plan_refonte_interface.md` (commencer par « Où on en est », section 7). Avant de toucher à `services/flow.py`, lire l’ancienne note sur Flow : `git show 9cc0dd4:notes/flow_client.md`.

## Fonctionnement du code

- Lancement : `uv run main.py` ouvre l'interface (`http://127.0.0.1:8765/`). Ctrl+C dans le terminal arrête tout proprement, GPU compris.
- `server.py` sert la page et lance `pipeline.py` dans un processus à part, un seul à la fois. Chaque étape de `STEPS` traite tous les objets d'un coup.
- `link.py` est le seul lien entre les deux : `event()` raconte, `ask()` pose une question et attend la réponse. `snapshot.py` lit les dossiers des objets et donne à la page sa forme de données, la même que `interface/data.js`.
- Réglages : valeurs par défaut dans `config.py`, remplacées par `reglages.json` (écrit par la page, ignoré par git). `settings.py` fait la conversion et refuse les valeurs impossibles.
- « Relancer » une étape ou changer de héros : `reset` dans `pipeline.py` met les résultats de l'étape et des suivantes dans `archives/reprise_NN/`, et déplace l'ancien brut du Drive de `outbox/` vers `archives/`.
- Une étape = un fichier `steps/<nom>.py` avec deux fonctions : `done(asset) -> bool` et `run(assets)`.
- L'état de la pipeline = les fichiers présents dans `assets/<slug>/` (ignoré par git).
- Dans un dossier d'objet : `request.json` (réponses du lancement), `refs/`, `ideas.json`, `proposals/NN.png` (image de l'idée n° NN), `hero.png`, `hero_cut.png`, `trellis/`, `views/`, `rebuild/`. Un héros déposé à la main (`hero.png` ou `hero_cut.png`, sans `request.json`) saute les idées, les images et le choix. Pour rechoisir un héros : « Choisir le héros » dans la page.
- Dans `views/` : `clay_<vue>.png` et `cameras.json` (rotation appliquée au brut, cadrage de chaque vue), `attempts/<vue>_NN.png` (essais de Flow), `<vue>.png` (vue gardée), `grid/` (rendus et vues gradués). Vues : front, back, left, right, top, bottom ; left est le côté gauche de l'objet lui-même. Pour rechoisir une vue : supprimer `views/<vue>.png`. Pour corriger l'avant : « Relancer ici » sur les vues de détail (tout est refait, images Flow comprises).
- Dans `rebuild/` : `build.py` (le script Blender écrit par l'agent), `notes.md`, `critique_1.md`, `critique_2.md`, `report.md` (écrit en dernier par l'agent : travail fini), `passes/NNN/` (un contrôle : modèle, rendus, planches, `measures.json`, copie de `build.py`), `model.glb` (le résultat). Un travail interrompu est repris au lancement suivant. Pour l'améliorer : supprimer `model.glb` et relancer ; pour repartir de zéro : supprimer `rebuild/`.
- Repartir d'une passe, avec un message facultatif pour l'agent : `uv run python -m steps.rebuild <slug> <passe> "message"` (`restart` dans `steps/rebuild.py`), ou le bouton de l'Atelier (qui arrête d'abord le travail en cours). L'ancien `rebuild/` part en entier dans `archives/rebuild_NN/`, jamais effacé automatiquement (environ 300 Mo pour 8 passes). La consigne de reprise attend dans `rebuild/reprise.md` jusqu'à la livraison.
- L'agent de l'étape 4 suit `consignes/reconstruction.md` et se contrôle avec `check.py`. Fournisseur, modèle et niveau de réflexion se choisissent dans le groupe Reconstruction de la page. Les listes sont dans `AGENT_MODELS` (`config.py`), à tenir à jour à la main ; `settings.py` refuse un niveau que le modèle n'a pas. `services/limits.py` lit les limites des abonnements par les CLI, sans rien consommer ; celles de Claude viennent d'un texte (`/usage`), qui peut changer de forme.
- GPU Colab : L4 et A100 sont demandés à tour de rôle, une seule fois chacun, avec 10 s de pause entre deux tours (`GPU_RETRY_S`). Si Google ne répond pas du tout, la pipeline s'arrête : une VM est peut-être louée sans que le CLI le sache.
- Interface : `interface/` (voir son README). `demo.html` est la même page avec des données simulées, sans serveur.
- Tests hors ligne : `uv run python -m unittest discover tests` (la 4 lance le vrai Blender, l'interface et le serveur le vrai Chrome). Plus rapide en parallèle, un processus par fichier `tests/test_*.py`.
- Les outils externes sont dans `services/`, tous les réglages dans `config.py`.

## Fait

- [x] Interface (2026-12-22) — [Réglages par étape, préparation de plusieurs objets et relance](../interface/README.md), vérifiés dans la démo et avec le serveur de test.

- [x] Squelette : `main.py`, `config.py`.
- [x] Étape 2 : `steps/trellis.py` + `services/colab.py`. Validée de bout en bout le 2026-12-21 (L4, 16 min, environ 0,8 CU).
- [x] Étape 1 : `steps/ideas.py`, `heroes.py`, `pick.py`, `cutout.py` + `services/flow.py`, questions de lancement dans `main.py`, `pyproject.toml` (uv). Validée en réel le 2026-12-21 avec 8 propositions et une référence : idées 38 s, 8 images 71 s, détourage 4 s, chaque image reliée à son idée.
- [x] Étape 3 : `steps/clay.py`, `views.py`, `pick_views.py`, `grid.py` + `blender_scripts/clay_views.py`, `services/blender.py`. Testée en réel le 2026-12-21 sur `robot_guerrier` : argile 7 s, 6 vues en 63 s avec Flow (Nano Banana 2.1, quota du 3 presque épuisé), silhouettes de 0,97 à 0,99 dès le premier essai. Vues du robot : le premier essai de chacune, gardé avec la reconstruction de l'étape 4.
- [x] Notebook v1.12 nettoyé et testé le 2026-12-21 : modèle chargé en 34 s (120 s avant), rendu identique à l'œil à la v1.11.
- [x] Notebook v1.13 validé le 2026-12-21 sur `robot_guerrier`, premier objet passé de l'idée à `raw.glb` : seul l'objet demandé est traité, plus d'avertissement sur les poids, 8,5 min de VM, environ 0,43 CU. La sortie se relit avec `colab log -s model-generator -o sortie.jsonl` (toutes les sessions s'y suivent : lire après le dernier `[NOTEBOOK]`).
- [x] rclone utilise un `client_id` personnel : celui par défaut est partagé et son quota saturé bloquait chaque appel environ 2 min.
- [x] Étape 4 : `steps/rebuild.py`, `check.py`, `consignes/`, `services/sandbox.py` + `blender_scripts/check_rebuild.py`. Testée en réel le 2026-12-21 sur `robot_guerrier` avec Codex, avant l'ajout du bac à sable : 25 min, 8 contrôles d'environ 15 s, deux critiques, 814 pièces étanches, 76 356 triangles, silhouette du héros à 0,927 (0,949 pour le brut). Bac à sable essayé avec les trois agents sur une tâche courte, pas encore sur une reconstruction entière.

## Points ouverts

- **Refonte en cours (2026-12-22), branche `refonte-interface`** : le lot 0 de `notes/plan_refonte_interface.md` est fait, dans la démo seulement. La vraie page attend le nouveau serveur (lots 1 et suivants), donc `test_page` de `tests/test_serveur.py` échoue sur cette branche. La version qui marche est sur `etapes-1-et-3`.
- Reprise d'une passe : testée sans vrai agent. Les passes faites avant le 2026-12-22 n'ont pas de copie de `notes.md` ni des critiques : en repartir (sauf de la dernière) fait recommencer les notes.
- Interface branchée le 2026-12-22, essayée avec une fausse pipeline et un faux CLI Colab seulement (`tests/test_serveur.py`, `tests/test_colab.py` : la VM est rendue même si on arrête pendant qu'elle est louée ou rendue). **Reste à faire : un parcours réel complet depuis la page** (sur `etapes-1-et-3`, ou à la fin de la refonte), en surveillant surtout l'accord Drive et l'arrêt pendant le calcul sur Colab.
- Déposer à la main un autre `hero_cut.png` sur un objet déjà avancé ne refait pas la suite : passer par « Relancer ici » sur le brut 3D.
- Étape 4 : le renouvellement des connexions de Codex et d'agy depuis le bac à sable n'a pas été vu. Si un agent se dit déconnecté, se reconnecter (`codex login`, ou la commande d'agy dans `notes/decisions.md`).
- Les jobs `un_vaisseau_spatial_v01` et `v02`, sur le Drive mais absents de la V2, ont été traités par le notebook le 2026-12-21. Demander à l'utilisateur s'ils sont à lui.
- `services/colab.py` détecte la fin de session par la présence du nom de session dans la sortie de `colab sessions`. Format vérifié le 2026-12-21 avec une session active : `[model-generator] gpu-l4-… | Hardware: L4 | …`.
- `colab drivemount` demande une validation dans le navigateur à chaque session. Le CLI n'a pas de terminal et lit donc Entrée sur son `stdin`, que `services/colab.py` remplit au clic dans la page. Trois essais, sans rendre le GPU entre deux.
- Après « Connection was lost », le CLI Colab reste bloqué. La préparation a un timeout de 5 min (jamais déclenché en réel) ; l'exécution du notebook n'en a pas.
