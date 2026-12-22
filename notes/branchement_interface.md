# Brancher l'interface à la pipeline

La suite du projet, écrite le 2026-12-22. À lire après `notes/avancement.md`, avec `maquette/README.md`.

**But** : piloter toute la pipeline depuis la page `maquette/`, sans terminal. Aujourd'hui la page est complète mais simulée : rien de ce qu'on y fait n'atteint la pipeline.

## À régler avec l'utilisateur avant de commencer

1. **Commit.** Rien n'est commité depuis `fc5931c` (branche `etapes-1-et-3`) : reprise d'une passe, interface, tests, notes. Le lui proposer d'abord.
2. **Questions dans le terminal.** Les supprimer une fois la page branchée, pour ne pas entretenir deux façons de répondre ? Proposé deux fois, il n'a pas répondu.
3. **Validation automatique.** Le réglage est affiché mais n'existe pas dans la pipeline. Le développer ou l'enlever ? Pas de réponse non plus.
4. **Dossiers d'entrée et de sortie.** Il veut pouvoir les choisir. La pipeline n'a qu'un dossier, `config.ASSETS_DIR`. Proposition : références glissées dans la page (pas de dossier d'entrée), et un dossier de sortie où copier le `.glb` livré.

## Déjà décidé par l'utilisateur

- La maquette d'Astra, avec ses trois écrans (Pipeline, Graphe, Atelier), même si Graphe sert peu.
- Pas de pause. Arrêter, puis reprendre.
- Accord Drive : un bouton à cliquer une fois l'accès validé.
- Repartir d'une passe, avec un message facultatif, sans que l'agent voie la suite.

## Ce qui est prêt côté page

- `maquette/data.js` : la forme exacte des données attendues. Chaque étape porte `status` (todo, running, waiting, stopped, error, done), `finished` (nombre de tâches faites), `question` si elle attend, `message` si elle a échoué.
- `maquette/demo.js` : le faux serveur, **le fichier à remplacer**. Il fournit `send()`, `addEvent()` et le menu Démo (`demoMenu()`, appelé dans `dock()` de `app.js`).
- `render()` redessine tout en gardant le focus et les défilements. Il ne protège ni un champ en cours de saisie, ni un glisser en cours, ni une liste ouverte : à traiter quand les mises à jour arriveront du serveur.

Les messages de `send(nom, contenu)` :

| Nom | Contenu | Équivalent dans la pipeline |
|---|---|---|
| `hero` | `{number}` | numéro tapé dans `steps/pick.py` |
| `series` | `{subject}` | `r` ou `r nouveau sujet` dans `steps/pick.py` |
| `drive` | – | touche Entrée de `colab drivemount` |
| `front` | `{view}` : front, back, left ou right | clé de `TURNS` dans `steps/clay.py` |
| `views` | `{keep: {vue: indice d'essai, depuis 0}, redo: [vues]}` | réponse de `steps/pick_views.py` ; `redo` non vide = repeindre, puis reposer la question |
| `stop`, `resume` | – | interrompre, relancer `main.py` sur les mêmes objets |
| `restart` | `{pass, message}` | `restart()` puis `run()` de `steps/rebuild.py` |
| `settings` | tous les réglages | `config.py` |
| `rerun`, `launch` | **rien pour l'instant** | l'étape à refaire et le contenu du formulaire restent à transmettre |
| `login` | – | seulement pour la démo : Flow détecte la connexion seul |

## Ce qu'il faut construire

Proposition, pas encore validée par l'utilisateur :

1. **Un seul point de passage dans la pipeline** pour les questions et les messages : par exemple un module avec `ask(...)` et `event(...)`. Y faire passer les 6 `input()` (`main.py` ×3, `pick.py`, `clay.py`, `pick_views.py`), les `print`, et le début et la fin de chaque étape dans `main()`. `board.show` n'ouvre plus d'image à l'écran.
2. **Un petit serveur Python**, sur `127.0.0.1` seulement. Il lance la pipeline dans un processus à part, lit ses messages, les pousse à la page et lui rend les réponses. Il sert aussi les images et les GLB de `assets/`.
3. **La lecture des fichiers** de `assets/<slug>/` pour remplir `data` (tableau plus bas), y compris pour un objet déjà fait ou un héros déposé à la main (sans `request.json`).
4. **L'accord Drive** dans `services/colab.py`, à tester tôt : c'est le seul point incertain.
5. **Plusieurs objets** : la page n'en montre qu'un. Il faut une liste, un état par objet, et des références propres à chacun. La pipeline traite tous les objets étape par étape.
6. **Les réglages** : un fichier lu par `config.py`, avec conversion des valeurs.

Commencer par 1, 2 et 3 en lecture seule (afficher les vrais objets), puis les questions, puis le lancement et l'arrêt, puis les réglages.

## Pièges connus

- **Drive** : le CLI Colab lit Entrée sur `/dev/tty`, et sur `stdin` seulement s'il n'y a pas de terminal. Lancer `drivemount` avec `start_new_session=True`, `stdin=PIPE`, `stdout=PIPE`, lire le lien Google dans sa sortie, écrire une ligne au clic. Garder `stdin` ouvert jusque-là : fermé, le CLI continue sans l'accord. Vérifié avec un programme qui imite cette attente, jamais avec une vraie session.
- **Drive, délai** : `services/colab.py` abandonne après 300 s, le CLI après 600 s. Un clic trop tôt ou un mauvais compte Google n'est vu qu'à l'étape suivante, et le GPU est alors rendu : mieux vaudrait permettre de réessayer. La page annonce 5 min (`driveForm()`).
- **Arrêter** : envoyer SIGINT et attendre la fin. SIGTERM saute le `finally` de `colab.py`, et le GPU continue de coûter.
- **Un seul lancement à la fois** : deux lancements partagent la session Colab `model-generator` et l'onglet Flow. Le second coupe le premier.
- **Repartir d'une passe** : jamais pendant qu'un agent travaille sur l'objet. L'arrêter et attendre sa fin.
- **Changer de héros ou relancer une étape** : une étape dont les fichiers existent n'est pas refaite, et l'ancien brut revient même depuis Drive. Il faut retirer tout ce qui en dépend : `hero_cut.png`, `trellis/`, `outbox/<slug>` sur Drive, `views/`, `rebuild/`. Demander confirmation, et archiver plutôt qu'effacer.
- **Taille des rendus argile** : la changer entre les étapes 3 et 4 fausse les scores de `check.py` sans erreur. Il devrait lire la taille des `clay_*.png` existants.
- **Réglages et bac à sable** : `check.py` tourne dans un autre processus, enfermé. Un fichier de réglages doit être ajouté à `TOOLS` dans `steps/rebuild.py`, sinon il n'y sera pas lu.
- **Valeurs de la page** : elles sont écrites pour être lues (`Codex`, `L4 → A100`, `~/…`). `config.py` attend `codex`, `["L4", "A100"]` et des chemins complets.
- **Erreurs** : une `RuntimeError` arrête aujourd'hui tous les objets, sauf à l'étape 4. Un objet ignoré n'est signalé que par un `print`, et le programme finit quand même avec le code 0.

## D'où viennent les données

| Dans `data` | Source |
|---|---|
| sujet, modèle d'image, série, héros choisi | `request.json` |
| noms des propositions | `ideas.json` (`title`) |
| GPU, durée, faces du brut | `trellis/*/result.json` |
| essais d'une vue | `views/attempts/<vue>_NN.png`, score par `silhouette_iou()` de `steps/pick_views.py` |
| passes : score, triangles, pièces non étanches | `rebuild/passes/NNN/measures.json` (`silhouettes.hero`, à multiplier par 100, `triangles`, `pieces_non_etanches`) |
| rendu et modèle d'une passe | `render_hero.png` et `model.glb` de la passe |
| critiques, rapport | `rebuild/critique_1.md`, `critique_2.md`, `report.md` |

**Sans source aujourd'hui** : durées des étapes, unités Colab, nombre de pièces, nom et résumé de chaque passe, tâches de la reconstruction, vignette en couleur du brut (elle n'existe qu'à partir de la première passe, `raw_hero.png`). À produire ou à retirer de la page.

Le visualiseur 3D (`window.displayModel`) accepte n'importe quel GLB, mais `app.js` charge toujours celui de `media/robot.js`. Le brut pèse environ 70 Mo.

## Vérifier

- `uv run python -m unittest discover tests` : 17 tests, dont 6 pour l'interface dans un vrai Chrome. `test_questions` contrôle les messages de `send()`.
- Ne pas lancer Colab, Flow ou un agent sans l'accord de l'utilisateur : ils consomment ses quotas.
- Jamais essayé en réel : repartir d'une passe avec un vrai agent, une reconstruction entière dans le bac à sable.
