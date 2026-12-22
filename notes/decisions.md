# Décisions de la V2

Model_Generator_V2 = réécriture propre de ../Model_Generator (abandonné car trop de code mort, doc trop longue, valeurs incohérentes). Objectif actuel (2026-12-21) : un seul programme Python, piloté depuis une page web locale, qui enchaîne toute la pipeline (voir PIPELINE_EXPLIQUE.md).

Décisions :
- Colab lancé par le CLI officiel `google-colab-cli` (uvx, `colab new/drivemount/exec/sessions/stop`), comme l'ancien `flow_3d/colab_gpu.py`. Transfert hero/raw.glb via Drive + rclone (remote `gdrive:`), contrat inbox/<clé>/job.json → outbox/<clé>/trellis2_<res>/, avec une clé unique par calcul (voir `_key` dans `steps/trellis.py`).
- Images : Chrome dédié piloté par CDP + Playwright sur Google Flow (agent Flow, Nano Banana 3). Ça marche ; détails : `git show 9cc0dd4:notes/flow_client.md`.
- Étape 4 (reconstruction Blender) : agent par défaut = Codex CLI, modèle « Astra 6.3 », effort élevé. Doit rester interchangeable (claude, agy...).
- Exécution étape par étape pour tous les objets (tous les héros, puis une seule session Colab pour tous, etc.), pas objet par objet.
- Étape 1 : une nouvelle série s'ajoute aux précédentes (rien n'est effacé, on peut revenir à une ancienne image). Détourage `birefnet-general-lite` : la version complète dépasse les 8 Go de la carte. Style « hard surface » unique, repris de la V1.
- Flow : même fonctionnement aux étapes 1 et 3, une session par image, en parallèle dans la même fenêtre (idée de l'utilisateur).
- Étape 3 : chaque vue est envoyée avec son propre rendu argile et le héros. Arrière et dessous redessinés, seul le contour est gardé. Silhouette comparée sans recadrage, car une vue décalée fausserait la lecture sur la grille ; alerte sous 0,95 (sur 24 vues de la V1, les bonnes dépassent 0,97 et la seule déformée est à 0,86, que le seuil V1 de 0,85 laissait passer).
- Étape 4 : l'agent n'écrit que `build.py` ; `check.py` l'exécute, exporte, mesure et fait les planches, donc le modèle livré est toujours celui qui a été contrôlé. La texture est une palette (une case par matériau) : aucun dépliage UV, aucune cuisson, les motifs plats se font en géométrie. Pas de bibliothèque de formes imposée à l'agent.
- Étape 4, bac à sable (demande de l'utilisateur, 2026-12-21) : un seul mur, `services/sandbox.py` (bwrap), le même pour tous les agents, dont les protections propres sont coupées. L'agent écrit seulement dans `rebuild/`, vide au départ, et lit seulement les références de son objet, `consignes/` et le code du contrôle (listes `TOOLS` et `REFERENCES` de `steps/rebuild.py`). Ni les autres objets, ni la V1, ni les autres propositions : il ne doit pas s'inspirer de résultats précédents.
- Repartir d'une passe (demande de l'utilisateur, 2026-12-22) : l'agent ne doit rien voir de la suite, pour ne pas être influencé. Chaque contrôle copie donc `notes.md` et les critiques dans sa passe, et la reprise n'en garde que cette version. Tout le reste est archivé hors du bac à sable plutôt qu'effacé.
- Interface (2026-12-22) : maquette d'Astra retenue, avec ses trois écrans. Pas de pause : aucune étape ne sait se mettre en pause, on arrête puis on reprend.
- Interface, choix de l'utilisateur (2026-12-22) : plus aucune question dans le terminal ; pas de validation automatique ; références glissées dans la page, donc pas de dossier d'entrée ; un dossier de sortie facultatif reçoit une copie du `.glb` livré.
- Lot 2 (choix de l'utilisateur, 2026-12-22) : les commandes que le serveur n'a pas encore sont cachées, pas grisées. En attendant les variantes, choisir un autre héros remplace l'ancien après confirmation, et ce qui en dépend est archivé. Pas de bouton pour reprendre `assets/` : ses objets sont déjà copiés et la commande suffit.
- Repartir d'une passe ou recommencer n'interrompt plus un autre objet (2026-12-22) : c'est refusé tant qu'il calcule.
- Serveur : bibliothèque standard seulement, sur 127.0.0.1. La page demande l'état chaque seconde plutôt que de garder une connexion ouverte : rien à rétablir après une coupure. Toute la mémoire est dans les fichiers, sauf le journal et le travail en cours, perdus si on quitte.
- Retiré de la page, faute de source ou parce que le changer casserait la suite : durée des étapes sauf TRELLIS, unités Colab, nombre de pièces, nom et résumé des passes, dossier Drive (le notebook a le même en dur), choix du notebook.
- Connexions dans le bac à sable : Codex reçoit son `auth.json` ; Claude reçoit seulement son jeton du moment (valable quelques heures) ; agy a une connexion dédiée dans `~/.local/share/model_generator/agy`, car la principale est dans le trousseau du système, qu'on n'ouvre pas à un agent. Pour la refaire : `bwrap --dev-bind / / --tmpfs /run/user --bind ~/.local/share/model_generator/agy ~/.gemini agy login --no-browser`. Leurs historiques sont effacés à la fin de chaque objet. Le réseau reste ouvert, ils en ont besoin pour joindre leur modèle. Vérifié avec les trois le 2026-12-21 : contrôle Blender, lecture d'images, sous-agent.
- Le produit, ce sont des assets 3D génériques : aucune mention d'une plateforme cible, ni d'optimisation pour une plateforme.
- La V1 (../Model_Generator) ne sert de référence que pour les prompts Flow et la procédure de reconstruction 3D. Rien d'autre, surtout pas son architecture.
- Machine : Blender 5.3 (~/.local/bin/blender), RTX 2070 Max-Q 8 Go, Python 3.14, uv, agy, codex, claude installés.

- Projets (choix de l'utilisateur, 2026-12-22) : hors du dépôt, par défaut dans `~/Documents/Projets_3D`. Dossier d'objet lisible et fixe, `<premier titre>-<6 caractères>`. Les dernières valeurs utilisées valent pour tous les projets. Déplacer un projet : à la main puis « Ouvrir » ; le bouton de la page viendra au lot 5.
- Copie du `.glb` livré : dossier choisi par projet, `<titre> <fin de l'identifiant>.glb`, pour que deux titres identiques ne s'écrasent pas.
- Un projet copié garde les identifiants de l'original : à l'ouverture, il faut dire s'il le remplace ou s'il devient un projet à part.
- Migration : l'ancien nom est gardé dans `objet.json` (`origin`), mais aucun résultat resté sur Drive n'est rattaché par son nom.

Pourquoi : l'utilisateur veut un code lisible, une étape = un fichier, chaque valeur définie à un seul endroit.
En pratique : pas de couches ni d'options non demandées ; l'état de la pipeline = les fichiers présents dans le dossier de l'objet.
