# Décisions

Objectif : un seul programme Python, piloté depuis une page web locale, qui enchaîne toute la pipeline (voir `notes/PIPELINE_EXPLIQUE.md`).

C'est la réécriture d'une V1 abandonnée : trop de code mort, doc trop longue, valeurs incohérentes. D'où un code lisible, une étape = un fichier, chaque valeur définie à un seul endroit, ni couche ni option non demandée.

## Général

- Le produit, ce sont des assets 3D génériques : aucune mention d'une plateforme cible, ni d'optimisation pour une plateforme.
- Serveur : bibliothèque standard seulement, sur 127.0.0.1. La page demande l'état chaque seconde plutôt que de garder une connexion ouverte : rien à rétablir après une coupure. Toute la mémoire est dans les fichiers, sauf le journal, perdu si on quitte.
- Machine : Blender 5.3 (~/.local/bin/blender), RTX 2070 Max-Q 8 Go, Python 3.14, uv, agy, codex, claude installés.

## Exécution et file

- Exécution objet par objet (2026-12-22). Conséquence acceptée : une session Colab par objet.
- Plusieurs objets à la fois (idée de l'utilisateur, 2026-12-22) : une limite par outil, dans `PARALLEL` (`config.py`), sans réglage dans la page. Par outil et non par sous-étape, car le héros et les vues partagent le même Chrome. 1 pour Colab (une VM) et la carte de cette machine (détourage et brut local), 3 pour Gemini et Blender. Flow est revenu à 1 : 3 objets de 4 images étaient passés, mais pas 3 de 8 (2026-12-23, voir `notes/fonctionnement.md`). L'agent reste à 1 (choix de l'utilisateur, 2026-12-23), même si trois IA différentes à la fois ont tenu : trois fois la même viderait sa limite de 5 h. Une seule liste ordonnée : chaque outil prend le premier objet qui a besoin de lui.
- Repartir d'une passe ou recommencer n'interrompt jamais un autre objet (2026-12-22) : les fichiers sont préparés tout de suite, puis l'objet attend dans la file.
- File (choix de l'utilisateur, 2026-12-22) : après un redémarrage elle attend « Reprendre la file », et l'objet qui calculait est en tête. Une réponse remet son objet devant les autres, pour finir ce qui est commencé. Un échec ne bloque pas les suivants, sauf si un GPU est peut-être resté loué (Google n'a pas répondu à une demande, ou n'a pas confirmé un arrêt) : Colab se met en pause, et lui seul. « Reprendre la file », ou relancer soi-même un brut, lève la pause. C'est le serveur qui en décide, d'après un fichier, et non la pipeline : elle peut avoir été tuée.

## Projets

- Projets (choix de l'utilisateur, 2026-12-22) : hors du dépôt, par défaut dans `~/Documents/Projets_3D`. Dossier d'objet lisible et fixe, `<premier titre>-<6 caractères>`. Les dernières valeurs utilisées valent pour tous les projets. Déplacer un projet : le bouton de la page, qui copie et vérifie toujours, même sur le même disque, ou à la main puis « Ouvrir ».
- Copie du `.glb` livré : dossier choisi par projet, `<titre> <fin de l'identifiant>.glb`, pour que deux titres identiques ne s'écrasent pas.
- Un projet copié garde les identifiants de l'original : à l'ouverture, il faut dire s'il le remplace ou s'il devient un projet à part.
- Migration : l'ancien nom est gardé dans `objet.json` (`origin`), mais aucun résultat resté sur Drive n'est rattaché par son nom.
- Reprises (2026-12-23) : refuser une restauration qui mélangerait deux héros, deux bruts ou deux jeux de vues, plutôt que garder une copie complète de l'objet à chaque reprise, bien plus lourde.
- Suppressions définitives : seulement la corbeille, les archives d'un objet, l'ancien dossier d'un projet déplacé et les calculs reconnus sur Drive, chacune après confirmation. Jamais automatiques.

## Étape 1 et Flow

- Images : Chrome dédié piloté par CDP + Playwright sur Google Flow (agent Flow, Nano Banana 3). Ça marche ; détails : `git show 9cc0dd4:notes/flow_client.md`.
- Un seul Chrome pour Flow, même à plusieurs objets : un second demanderait un second profil et une seconde connexion à Google, sans changer le quota. Les onglets s'ouvrent l'un après l'autre (verrou dans `open_page`) : sans lui, deux objets sur trois se retrouvaient sur le même onglet (vérifié le 2026-12-22 avec un vrai Chrome sur une page vide).
- Arrêter pendant Flow : l'onglet est fermé par Chrome et le processus quitte aussitôt (`open_page`). Un KeyboardInterrupt reçu en plein échange casse Playwright : environ une fois sur 25, l'onglet restait ouvert ou le processus ne finissait plus (mesuré le 2026-12-23).
- Flow : même fonctionnement aux étapes 1 et 3, une session par image, en parallèle dans la même fenêtre (idée de l'utilisateur).
- Étape 1 : une nouvelle série s'ajoute aux précédentes (rien n'est effacé, on peut revenir à une ancienne image). Détourage `birefnet-general-lite` : la version complète dépasse les 8 Go de la carte. La version « lite » en demande 6,3, que les réglages de CUDA ne réduisent pas (mesuré le 2026-12-22) : si un autre programme occupe la carte, le détourage se fait sur le processeur, en 16 s au lieu de 3, avec le même masque. Style « hard surface » unique, repris de la V1.
- Prompt direct (choix de l'utilisateur, 2026-12-23) : aucun style ajouté, le fond blanc est à demander dans le texte. La phrase de service reste, car sans elle l'agent de Flow peut réécrire le texte ou poser une question ; la page montre le message complet.
- Imports (choix de l'utilisateur, 2026-12-23) : rien ne démarre après, même si Auto est actif, pour ne pas louer un GPU sans le vouloir.
- Nouvelle série (choix de l'utilisateur, 2026-12-23) : refusée pendant que l'objet calcule, car un objet n'a jamais deux processus. Un groupe peut en demander pendant que ses variantes calculent.

## Étape 2

- Brut sur cette machine ou sur Colab, au choix pour chaque objet (interrupteur demandé par l'utilisateur, 2026-12-23), pour ne plus dépendre de l'attente d'un GPU : ce jour-là, 28 min de demandes sans réponse. « Cette machine » par défaut. Sans texture : les rendus argile l'ignorent, et l'agent prend les couleurs sur le héros. Pas de bascule automatique vers Colab en cas d'échec : cela louerait un GPU sans accord.
- Colab lancé par le CLI officiel `google-colab-cli` (uvx, `colab new/drivemount/exec/sessions/stop`). Transfert hero/raw.glb via Drive + rclone (remote `gdrive:`), contrat inbox/<clé>/job.json → outbox/<clé>/trellis2_<res>/, avec une clé unique par calcul (voir `_key` dans `steps/trellis.py`).

- TRELLIS.2 ou Pixal3D sur cette machine, au choix pour chaque objet (menu demandé par l'utilisateur, 2026-12-24) : TRELLIS.2 est plus propre et plus droit, Pixal3D plus bruité mais plus fidèle au dessin. TRELLIS.2 par défaut. Pas de choix automatique ni de repli de l'un sur l'autre.

## Étape 3

- Étape 3 : chaque vue est envoyée avec son propre rendu argile et le héros. Arrière et dessous redessinés, seul le contour est gardé. Silhouette comparée sans recadrage, car une vue décalée fausserait la lecture sur la grille ; alerte sous 0,95 (sur 24 vues de la V1, les bonnes dépassent 0,97 et la seule déformée est à 0,86, que le seuil V1 de 0,85 laissait passer).
- Validation automatique des vues (choix de l'utilisateur, 2026-12-23) : coupée pour chaque nouvel objet, même si le dernier l'avait. Une variante ou une copie garde le réglage de sa source.

## Étape 4

- Étape 4 (reconstruction Blender) : agent par défaut = Codex CLI, modèle « Astra 6.3 », effort élevé. Doit rester interchangeable (claude, agy...).
- Étape 4 : l'agent n'écrit que `build.py` ; `check.py` l'exécute, exporte, mesure et fait les planches, donc le modèle livré est toujours celui qui a été contrôlé. La texture est une palette (une case par matériau) : aucun dépliage UV, aucune cuisson, les motifs plats se font en géométrie. Pas de bibliothèque de formes imposée à l'agent.
- Étape 4, méthode (accord de l'utilisateur, 2026-12-24) : sur trois reconstructions livrées, l'agent ne corrigeait que 3 à 5 minutes après chaque critique, la version livrée n'était pas jugée, et chacun réécrivait les mêmes scripts de mesure. D'où la caméra calculée d'avance, les quatre outils, la liste de défauts que seul un critique ferme, et la critique de la livraison. Le programme prévient sans bloquer : un modèle imparfait vaut mieux que rien après une heure de calcul. L'effet réel et le quota en plus restent à mesurer (lot 4 de `notes/plan_implementation.md`).
- Outils de l'agent : pas de cache, car le brut se charge en 3 à 6 s. Le décalage à l'intérieur du contour n'est pas dans le contrôle : 20 s par image, et il ne suivait pas les progrès du vaisseau.
- Étape 4, bac à sable (demande de l'utilisateur, 2026-12-21) : un seul mur, `services/sandbox.py` (bwrap), le même pour tous les agents, dont les protections propres sont coupées. L'agent écrit seulement dans `rebuild/`, vide au départ, et lit seulement les références de son objet, `consignes/` et le code du contrôle (listes `TOOLS` et `REFERENCES` de `steps/rebuild.py`). Ni les autres objets, ni les autres propositions : il ne doit pas s'inspirer de résultats précédents.
- Connexions dans le bac à sable : Codex reçoit son `auth.json` ; Claude reçoit seulement son jeton du moment (valable quelques heures) ; agy a une connexion dédiée dans `~/.local/share/model_generator/agy`, car la principale est dans le trousseau du système, qu'on n'ouvre pas à un agent. Pour la refaire : `bwrap --dev-bind / / --tmpfs /run/user --bind ~/.local/share/model_generator/agy ~/.gemini agy login --no-browser`. Leurs historiques sont effacés à la fin de chaque objet. Le réseau reste ouvert, ils en ont besoin pour joindre leur modèle. Vérifié avec les trois le 2026-12-21 : contrôle Blender, lecture d'images, sous-agent.
- Repartir d'une passe (demande de l'utilisateur, 2026-12-22) : l'agent ne doit rien voir de la suite, pour ne pas être influencé. Chaque contrôle copie donc `notes.md` et les critiques dans sa passe, et la reprise n'en garde que cette version. Tout le reste est archivé hors du bac à sable plutôt qu'effacé.

## Interface

- Interface (2026-12-22) : maquette d'Astra retenue, avec ses trois écrans. Pas de pause : aucune étape ne sait se mettre en pause, on arrête puis on reprend.
- Interface, choix de l'utilisateur (2026-12-22) : plus aucune question dans le terminal ; pas de validation automatique, sauf celle des vues ; références glissées dans la page, donc pas de dossier d'entrée ; un dossier de sortie facultatif reçoit une copie du `.glb` livré.
- Choisir un autre héros crée une variante, ou remplace l'ancien après confirmation, et ce qui en dépend est archivé (choix de l'utilisateur, 2026-12-23). Pas de bouton pour reprendre `assets/` : ses objets sont déjà copiés et la commande suffit.
- Retiré de la page, faute de source ou parce que le changer casserait la suite : durée des étapes sauf TRELLIS, unités Colab, nombre de pièces, nom et résumé des passes, dossier Drive (le notebook a le même en dur), choix du notebook.
