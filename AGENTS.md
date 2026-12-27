# Model Generator

D'une idée en mots à un modèle 3D propre : un programme Python local, piloté depuis une page web. Code, notes et messages en français.

## Où est quoi

- `main.py` : le lancement (`uv run main.py`). Tout le code Python est dans `src/`.
- `src/server.py` reçoit les ordres de la page, `jobs.py` tient la file, `pipeline.py` enchaîne les étapes dans un processus par objet, `snapshot.py` donne à la page ce qu'elle affiche, `projects.py` et `state.py` lisent et écrivent les fiches, `camera.py` retrouve d'où le dessin est vu, `history.py` restaure les reprises, `storage.py` mesure et nettoie le disque et Drive, `check.py` et `outils.py` sont lancés par l'agent de reconstruction.
- `src/steps/` : une étape = un fichier. `src/services/` : les outils externes (Flow, Colab, trellis.cpp, flux d'images, Blender, bac à sable). `src/config.py` : toutes les valeurs.
- `interface/` : la page, sans framework. La table de ses fichiers est dans `interface/README.md`. `demo.js` simule le serveur.
- `consignes/` : ce que lit l'agent de reconstruction. `colab/` : le notebook.
- `donnees/` : réglages et projets de cette machine, hors de git. `assets/` : anciens objets, à ne jamais modifier.

## Quoi lire, seulement si la tâche en a besoin

- Comment marche un sujet : la section voulue de `notes/fonctionnement.md` (`grep -n '^## '`).
- Changer un choix technique ou de comportement : `notes/decisions.md`.
- Améliorer la pipeline, ou savoir ce qui reste à faire, à essayer ou déjà écarté : `notes/ameliorations.md`.
- Toucher à `src/services/flow.py` : aussi `git show 9cc0dd4:notes/flow_client.md`.

## Tests

- Seules des notes changent, ou il s'agit d'une question : aucun test.
- Pendant le travail : seulement ceux du sujet touché, avec des mots de leur nom (`uv run tests/lancer.py colab test_file`), 1 à 10 s.
- Avant un commit qui touche au code : la suite complète, une seule fois, `uv run tests/lancer.py` (environ 45 s).

Toujours par ce lanceur, qui n'affiche que les échecs. Un comportement se teste contre le vrai serveur (`test_serveur.py`), pas contre `demo.js`.

## Règles

- Ne jamais lancer Flow, Colab, ni un agent de la pipeline (agy, codex, claude) sans l'accord de l'utilisateur : ils consomment ses quotas.
- Dans les tests, ne pas retirer le `killpg` protégé de `test_serveur.py`, ouvrir les pages avec `navigateur.chrome()`, et ne jamais laisser une fausse pipeline appeler les vraies étapes.
- Code lisible, chaque valeur définie à un seul endroit, ni couche ni option non demandée.
- L'état d'un objet = les fichiers de son dossier. Une étape lit ses réglages avec `state.setting`, jamais `config`.
- Ne pas chercher dans `interface/media/` ni `interface/vendor/` : `robot.js` fait 7 Mo sur une ligne.
- Quand un comportement change, mettre à jour la section concernée de `notes/fonctionnement.md`, sans raconter l'historique : git le garde. Une amélioration faite se supprime de `notes/ameliorations.md`.
