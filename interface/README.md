# Model Generator V2 · Interface

`uv run main.py`, à la racine du projet, ouvre la page et pilote la vraie pipeline. `demo.html`, à ouvrir directement dans un navigateur récent, montre la même page avec des données simulées : rien n'y est lancé ni modifié.

## Préparer une génération

1. Dans **Nouvelle génération**, saisis un objet par ligne. Le **+** ajoute une ligne, la corbeille la retire. La virgule fait partie du nom. Glisse ou choisis les références sur la ligne de leur objet. Clique sur une miniature pour la retirer.
2. **Continuer** affiche le lot sur Pipeline. **Modifier** retrouve les lignes avec leurs images. Si le dossier existe, le récapitulatif signale la reprise. L’objet garde ses références et ses paramètres d’image initiaux.
3. Vérifie les réglages, puis clique sur **Lancer**. Le brouillon reste en mémoire dans la page jusqu’au lancement ou à l’annulation. Fermer ou recharger la page le perd.

## Régler et reprendre

- **Pipeline** — Les quatre groupes de réglages restent visibles à droite, y compris avant le premier objet. Sur petit écran, ils passent sous les résultats et le bouton de réglages du bandeau y mène directement. Le profil change le modèle d’image, le nombre de propositions et la texture. La reconstruction se règle en trois choix : fournisseur, modèle, réflexion ; les niveaux proposés sont ceux du modèle choisi. En dessous, la part déjà utilisée de l'abonnement de ce fournisseur, relue toutes les 5 minutes. **Services et délais** regroupe les programmes, Chrome et les attentes GPU.
- Les changements s’enregistrent pour les prochains lancements et reprises. Dans un champ, Entrée valide et Échap rétablit la valeur avant validation. Dans une liste, les flèches parcourent les choix et Échap ferme sans modifier.
- **Résultats** — Clique sur les miniatures pour les examiner ou déplie une carte. Une étape en jaune attend une réponse. Une étape en rouge permet de réessayer après une erreur. La console reste accessible en bas.
- **Reprendre** continue avec les résultats disponibles. La flèche circulaire sur une étape demande confirmation, archive ses résultats et ceux des étapes suivantes, puis relance cet objet. Si un lot tourne, cette action arrête d’abord tout le lot. Relancer depuis **Héros 2D** applique aussi le modèle d’image et le nombre de propositions actuels. La demande précédente est archivée avec les images.
- **Graphe** — Déplacer les blocs par leur en-tête, déplacer le fond, zoomer et ouvrir les aperçus. Les numéros reprennent l'ordre des dix étapes de `pipeline.py`.
- **Atelier** — Choisir la référence en haut à gauche, sélectionner une passe, puis déplacer le curseur. La vue 3D et le téléchargement utilisent toujours le modèle livré. « Repartir de cette passe » archive les suivantes et accepte un message pour l'agent.

La liste en haut à gauche change d'objet et signale ceux qui attendent une réponse.

## Le code

| Fichier | Contenu |
|---|---|
| `index.html`, `live.js` | la vraie page : demande l'état à `server.py` chaque seconde (`refresh`) et lui transmet les réponses (`send`) |
| `demo.html`, `data.js`, `demo.js` | la démonstration : les mêmes données et le même `send`, simulés. Le menu **Démo**, en bas à droite, saute d'une situation à l'autre |
| `app.js` | Pipeline, Atelier, fenêtres, actions (`ACTIONS`) et formulaires (`SUBMIT`) |
| `controls.js` | sélecteurs, commandes de l’inspecteur et enregistrement des réglages |
| `generation.js` | lignes d’objets, références, brouillon et lancement |
| `graph.js` | l'écran Graphe |
| `style.css` | les trois thèmes et la mise en page |

Tout texte venant des données passe par `safe()` avant d'entrer dans la page. `render()` redessine l'écran en gardant le focus et les défilements ; `live.js` attend la fin d'un clic, d'une saisie ou d'un choix dans une liste avant de l'appeler.

Tests : `tests/test_interface.py` (la démonstration) et `tests/test_serveur.py` (la vraie page, avec une fausse pipeline).

## Origine

Les images et le modèle de la démonstration viennent de `assets/robot_guerrier/`. Les polices Inter, Space Grotesk et IBM Plex Mono, les pictogrammes Lucide et le visualiseur basé sur Three.js sont embarqués ; leurs licences sont dans `vendor/`. La première maquette est conservée dans `archive/`.

Le fichier `viewer-source.js` est la source de `vendor/viewer.js`, compilée avec esbuild et Three.js 0.188.0. Pour l'actualiser dans un environnement contenant ces dépendances : `esbuild viewer-source.js --bundle --minify --outfile=vendor/viewer.js` depuis ce dossier.
