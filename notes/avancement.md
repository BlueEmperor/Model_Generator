# Avancement

À lire au début d'une nouvelle session, avec `PIPELINE_EXPLIQUE.md` (le but), `notes/decisions.md` (les choix techniques) et `notes/flow_client.md`.

## Fonctionnement du code

- Lancement : `python3 main.py`. Il demande les objets, puis chaque étape de `STEPS` traite tous les objets d'un coup.
- Une étape = un fichier `steps/<nom>.py` avec deux fonctions : `done(asset) -> bool` et `run(assets)`.
- L'état de la pipeline = les fichiers présents dans `assets/<slug>/` (ignoré par git).
- Les outils externes sont dans `services/`, tous les réglages dans `config.py`.

## Fait

- [x] Squelette : `main.py`, `config.py`.
- [x] Étape 2 : `steps/trellis.py` + `services/colab.py`. Validée de bout en bout le 2026-12-21 (L4, 16 min, environ 0,8 CU).
- [x] Notebook v1.12 nettoyé et testé le 2026-12-21 : modèle chargé en 34 s (120 s avant), rendu identique à l'œil à la v1.11.
- [x] rclone utilise un `client_id` personnel : celui par défaut est partagé et son quota saturé bloquait chaque appel environ 2 min.

## À faire, dans l'ordre

1. [ ] **Valider le notebook v1.13** au prochain vrai objet : seuls les objets demandés sont traités (`ONLY_ASSETS`), et `poids absents du checkpoint` n'apparaît plus (`rope_phases` ignoré). La sortie se relit avec `colab log -s model-generator -o sortie.jsonl`.
2. [ ] **Étape 1, les héros :**
   - [ ] `steps/ideas.py` : idées (titre, description, palette) avec `agy -p --json-schema`.
   - [ ] Étudier l'interface de Google Flow avec le navigateur intégré, puis écrire `services/flow.py`, plus simple que l'ancien client (voir `notes/flow_client.md`).
   - [ ] `steps/heroes.py` : une image par idée, en un seul message à l'agent Flow (Nano Banana 3). Prompts repris de la V1.
   - [ ] `steps/pick.py` : planche numérotée (PIL), ouverte avec `xdg-open`, puis choix dans le terminal ou nouvelle série.
   - [ ] `steps/cutout.py` : détourage BiRefNet en local, qui produit `hero_cut.png`.
   - [ ] Questions de lancement dans `main.py` : images de référence, nombre de propositions, modèle d'image.
   - [ ] Ajouter un `pyproject.toml` (uv) avec les premières dépendances : Pillow, Playwright, rembg.
3. [ ] **Étape 3, les vues de détail :** rendus argile orthographiques des 6 faces dans Blender (`blender_scripts/`), avec correction de l'avant si besoin ; repeinte de chaque vue par Flow avec le héros en référence ; choix des vues avec une alerte quand la silhouette est trop déformée (IoU des masques) ; grille graduée.
4. [ ] **Étape 4, la reconstruction :** un agent reconstruit l'objet par script Blender. Codex « Astra 6.3 » en effort élevé par défaut, interchangeable dans `config.py` (claude, agy). Procédure reprise de la V1 : passes successives, planches de comparaison, mesures, critique par un sous-agent.

## Points ouverts

- Les jobs `un_vaisseau_spatial_v01` et `v02`, sur le Drive mais absents de la V2, ont été traités par le notebook le 2026-12-21. Demander à l'utilisateur s'ils sont à lui.
- `services/colab.py` détecte la fin de session par la présence du nom de session dans la sortie de `colab sessions`. Format vérifié le 2026-12-21 avec une session active : `[model-generator] gpu-l4-… | Hardware: L4 | …`.
- `colab drivemount` demande une validation dans le navigateur à chaque session, puis Entrée : `main.py` doit être lancé dans un vrai terminal.
- Après « Connection was lost », le CLI Colab reste bloqué. La préparation a un timeout de 5 min (jamais déclenché en réel) ; l'exécution du notebook n'en a pas.
