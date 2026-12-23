# Model Generator V2 · Interface

`demo.html`, à ouvrir directement dans un navigateur récent, montre toute l’interface avec des données simulées : rien n’y est lancé ni modifié. Le menu **Démo**, en bas à droite, saute d’une situation à l’autre.

`index.html` est la vraie page, ouverte par `uv run main.py`. Elle cache ce que le serveur ne sait pas encore faire : la corbeille, et dupliquer depuis une passe. La suite est dans `notes/plan_refonte_interface.md`, lots 5 et 6. Les parties ci-dessous décrivent la démo complète.

## Les trois écrans

- **Pipeline** — À gauche, la bibliothèque du projet : dossiers, variantes, recherche, sélection multiple et corbeille. Au centre, les quatre étapes de l’objet. Chaque carte porte ses réglages, son aide, son interrupteur **Auto** et une seule action principale. Le reste est dans le menu `⋯`.
- **Suivi** — Tous les projets : ce qui attend ta décision, ce qui calcule, la file à réordonner, les échecs et les travaux terminés. Un objet en file dit quel outil il attend et qui s’en sert. Le badge du bandeau compte les décisions et les échecs. L’ancienne adresse `#graphe` y mène. Après un redémarrage, la file attend **Reprendre la file**. Les notifications s’activent dans les réglages de la machine, tant que la page reste ouverte.
- **Atelier** — Comparer une passe à une référence avec le curseur, repartir d’une passe, ou **Comparer** deux résultats côte à côte, avec caméras liées si les deux modèles existent.

## Préparer et lancer un objet

1. **Nouvel objet** demande seulement un titre. Coller plusieurs lignes crée plusieurs objets. Deux titres identiques restent deux objets. Rien ne se lance à la création.
2. Dans **Héros 2D**, écris la description et ajoute des références si tu en as, puis clique sur **Démarrer**. **Idées avec Gemini** invente une idée par image. **Prompt direct** envoie ton texte tel quel à Flow ; **Voir le message envoyé** montre exactement ce qu’il reçoit. **Nouvelle série**, dans la galerie, ajoute des images sans toucher au héros déjà choisi.
3. Coche un héros pour le garder, ou plusieurs, même de séries différentes, pour créer autant d’objets indépendants. Ils se rangent dans un **groupe**, qui garde la galerie et peut demander d’autres séries. Un objet qui a déjà un héros le garde : une autre image crée une variante, ou le remplace après confirmation.
4. Les étapes 2 à 4 s’enchaînent si leur **Auto** est actif. Le réactiver après coup ne lance rien.

Dans les réglages de **Vues de détail**, **Valider automatiquement les vues conformes** garde seul les six vues si toutes atteignent le seuil. Une vue absente ou plus faible attend ton avis, sans repeinte. C’est coupé pour chaque nouvel objet.

Les menus `⋯` des étapes 01 et 02 permettent d’**importer un héros** (une image déjà détourée garde sa transparence) ou **un GLB brut**. Le fichier est vérifié et montré avant de remplacer quoi que ce soit. Rien ne démarre après un import : clique sur **Démarrer** pour continuer.

**Dupliquer depuis une étape**, dans le menu `⋯` de l’objet ou d’une carte, crée une copie indépendante avec les résultats d’avant cette étape. Elle attend que tu la démarres, et l’original continue.

**Modifier et recommencer** prépare les nouveaux réglages, liste ce qui sera archivé et ne change rien avant confirmation.

## Le code

| Fichier | Contenu |
|---|---|
| `data.js` | la forme des données, commentée, et un objet d’exemple |
| `demo.js` | le faux serveur : les situations (`MOMENTS`), et une fonction par action dans `replies`, avec le contenu qu’elle reçoit |
| `app.js` | bandeau, console, fenêtres communes, `render()`, table des actions (`ACTIONS`) et des formulaires (`SUBMIT`) |
| `navigation.js` | bibliothèque, projets, corbeille et écran Suivi |
| `pipeline.js` | écran Pipeline et cartes d’étape |
| `generation.js` | création, description, références, choix du héros, variantes, imports et vérification des vues |
| `controls.js` | listes, réglages, aides, limites d’abonnement, « Modifier et recommencer » |
| `atelier.js` | Atelier, comparaison et modèle 3D |
| `live.js` | le lien avec `server.py` : même rôle que `demo.js` ; `LATER` liste les boutons cachés |
| `style.css` | un thème par écran et la mise en page ; tiroir sous 900 px, téléphone sous 740 px |

Un bouton `data-a="nom-argument"` appelle `ACTIONS.nom(argument, bouton)`. Tout ce qui change les données passe par `send(nom, contenu)`, avec la cible : projet, objet et numéro d’exécution. Le serveur vérifie cette cible. `send` rend la raison d’un refus, une fois la page à jour : attendre sa réponse avant de se servir de `data.asset`.

Tout texte venant des données passe par `safe()` avant d’entrer dans la page. `render()` redessine l’écran en gardant le focus, la saisie et les défilements.

Tests, dans un vrai Chrome : `uv run python -m unittest tests.test_interface` pour la démo, `tests.test_serveur` pour la vraie page.

## Origine

Les images et le modèle de la démonstration viennent de `assets/robot_guerrier/`. Les polices Inter, Space Grotesk et IBM Plex Mono, les pictogrammes Lucide et le visualiseur basé sur Three.js sont embarqués ; leurs licences sont dans `vendor/`. La première maquette est conservée dans `archive/`. Les captures de `apercus/` montrent la version précédente.

Le fichier `viewer-source.js` est la source de `vendor/viewer.js`, compilée avec esbuild et Three.js 0.188.0. Pour l'actualiser dans un environnement contenant ces dépendances : `esbuild viewer-source.js --bundle --minify --outfile=vendor/viewer.js` depuis ce dossier.
