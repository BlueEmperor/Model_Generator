# Model Generator V2 · Interface (démonstration)

Ouvrir `index.html` dans un navigateur récent. Aucune installation ni connexion requise. Les onglets changent à la fois la disposition et la direction graphique.

Le menu **Démo**, en bas à droite, saute d’une situation à l’autre : les cinq moments où la pipeline attend une réponse, les calculs en cours, une erreur, la fin. Répondre à une question fait avancer la démo jusqu’à la suivante. Il est masqué sous 850 px de large.

- **Pipeline** — Déplier une carte pour examiner ses résultats. Ouvrir la galerie du héros, les six vues ou le modèle 3D. L’étape qui attend une réponse passe en jaune, celle qui a échoué en rouge.
- **Graphe** — Déplacer les blocs par leur en-tête, déplacer le fond, zoomer et ouvrir les aperçus. Les numéros reprennent l’ordre des dix modules de `main.py`. Le contrôle et la critique se déroulent au sein de la reconstruction.
- **Atelier** — Choisir la référence en haut à gauche, sélectionner une passe dans le bandeau, puis déplacer le curseur. Les flèches du clavier déplacent aussi le curseur quand il a le focus. La vue 3D et le téléchargement utilisent toujours le GLB livré, indépendamment de la passe à l’écran. « Repartir de cette passe » retire les passes suivantes et accepte un message pour l’agent. La vraie action existe dans `steps/rebuild.py`, la page la simule.

## Le code

| Fichier | Contenu |
|---|---|
| `data.js` | toutes les données affichées, dans la forme que le serveur enverra |
| `demo.js` | la simulation : `send()` reçoit toutes les réponses de la page. C’est le fichier à remplacer par le serveur |
| `app.js` | Pipeline, Atelier, fenêtres, actions (`ACTIONS`) et formulaires (`SUBMIT`) |
| `graph.js` | l’écran Graphe |
| `style.css` | les trois thèmes et la mise en page |

Chaque étape porte son état (`status`) et, si elle attend, une clé de `QUESTIONS`.

Tout texte venant des données passe par `safe()` avant d’entrer dans la page. `render()` redessine l’écran en gardant le focus et les défilements. Test : `uv run python -m unittest tests.test_interface`, depuis la racine du projet.

## Origine et limites

Les rendus, les mesures et la géométrie proviennent de `assets/robot_guerrier/`. Le rapport décrit la livraison de la passe 007. Le dossier 008 contient un contrôle supplémentaire dont les mesures sont identiques. Les critiques sont résumées. Le recouvrement de la silhouette mesure la correspondance des contours sur la vue du héros.

Les événements horodatés illustrent une exécution. Les profils, le pilotage, les validations et la reprise sont simulés. La validation automatique n’existe pas encore dans la pipeline. Les modifications restent en mémoire dans la page. Les dossiers se saisissent au clavier : un navigateur ne donne jamais le chemin complet d’un dossier choisi. Aucune image choisie ne quitte le navigateur. La démo ne lance aucun service et ne modifie aucun fichier du projet.

Les polices Inter, Space Grotesk et IBM Plex Mono, les pictogrammes Lucide et le visualiseur basé sur Three.js sont embarqués. Leurs licences figurent dans `vendor/`. Le GLB de démonstration est encodé en base64 dans `media/robot.js` pour permettre une ouverture directe depuis le disque.

La maquette préexistante est conservée à part dans `archive/`.

## Aperçus

[Pipeline](apercus/pipeline.png) · [Graphe](apercus/graphe.png) · [Atelier](apercus/atelier.png)

Le fichier `viewer-source.js` est la source de `vendor/viewer.js`, compilée avec esbuild et Three.js 0.188.0. Pour actualiser le visualiseur dans un environnement contenant ces dépendances, lancer `esbuild viewer-source.js --bundle --minify --outfile=vendor/viewer.js` depuis ce dossier.
