# Model Generator · Interface

`demo.html`, à ouvrir directement dans un navigateur récent, montre toute l’interface avec des données simulées : rien n’y est lancé ni modifié. Le menu **Démo**, en bas à droite, saute d’une situation à l’autre.

`index.html` est la vraie page, ouverte par `uv run main.py`.

## Les quatre écrans

- **Pipeline** — À gauche, la bibliothèque du projet : dossiers, variantes, recherche, sélection multiple et corbeille. Au centre, les quatre étapes de l’objet. Chaque carte porte ses réglages, son aide, son interrupteur **Auto** et une seule action principale. Le reste est dans le menu `⋯`.
- **Suivi** — Tous les projets : ce qui attend ta décision, ce qui calcule, la file à réordonner, les échecs et les travaux terminés. Un objet en file dit quel outil il attend et qui s’en sert. Le badge du bandeau compte les décisions et les échecs. L’ancienne adresse `#graphe` y mène. Après un redémarrage, la file attend **Reprendre la file**. Si Google ne confirme pas qu’un GPU Colab est rendu, un message le dit ici et dans Pipeline, et aucun autre n’est demandé avant **C’est vérifié, reprendre la file**. Les notifications s’activent dans les réglages de la machine, tant que la page reste ouverte.
- **Atelier** — Comparer une passe à une référence avec le curseur, repartir d’une passe, la dupliquer, ou **Comparer** deux passes, même de deux objets, côte à côte et caméras liées. Si un des deux modèles manque, ce sont les rendus.
- **Flux** — Des images dessinées sur cette machine à partir d’un thème, par série ou en continu. Choisis un modèle, puis **Charger** ; en choisir un autre décharge le premier. **Enrichir** demande à Gemini un prompt plus clair et plus précis ; Ctrl+Z rend le tien. **Fidèle → Libre** dit à quel point chaque image s’en écarte : baisse-la pour un prompt long. La galerie retrouve les 500 dernières images ordinaires, tous les favoris et toutes les images classées. Dans l’aperçu, les flèches changent d’image. Tu peux aussi télécharger une image ou la réutiliser comme référence. Une référence peut être déposée sur la barre ou collée dans le prompt. Modifier le prompt, le style, la diversité ou la référence met le flux en pause. Entrée reprend la génération et Maj+Entrée ajoute une ligne. Le flux s’interrompt si la pipeline a besoin de la carte graphique. Dans la démo, 16 illustrations tournent en boucle.

### Régler la génération dans Flux

- **Série** propose 1, 4, 10 ou 50 images. La valeur initiale est 4. Une seed verrouillée limite le lancement à une image. Pour générer en continu, choisis **∞** puis **Démarrer ∞**. Le mode infini reste actif même si tu fermes le navigateur.
- Le serveur enchaîne les images sans défilement. Tu peux changer d’écran, réduire Firefox ou fermer la page. En revenant, tu retrouves la série et ses commandes. Garde le serveur en marche.
- **Pause** laisse finir l’image en cours. **Reprendre** poursuit la série avec ses réglages. **Arrêter** interrompt le calcul et décharge le modèle. Les images déjà enregistrées restent disponibles. Les autres écrans proposent aussi Pause et Arrêter.
- Sur le serveur, **Décharger après** libère les moteurs locaux après 1, 5, 10 ou 30 minutes d’inactivité, ou jamais. Le réglage initial est 5 minutes. Les autres étapes locales ont priorité sur la carte. La mémoire affichée est le seuil de chargement.
- **Session** cumule les images enregistrées par le serveur depuis son démarrage, leur temps moyen de calcul et le volume des WebP écrits, y compris les images supprimées ensuite. La démo simule uniquement la génération.

### Retrouver et gérer les images du Flux

- Dans l’aperçu, **Arbre des variations** permet de passer de la source à ses variantes et copies, même hors de la collection affichée. Restaure les images de la corbeille pour les retravailler.
- **Copie ×2** crée un nouveau WebP avec un filtre Lanczos classique, sans inventer de détails. **Compatibilité 3D** affiche cinq indices sur 20. Sur un fond complexe, le masque peut confondre ombre et objet. La note ne garantit pas la reconstruction.
- **Historique** regroupe les générations disponibles par prompt, modèle, style, diversité et référence. Recherche un mot du prompt ou un style, puis utilise **Voir les images** pour isoler la série. La croix du filtre réaffiche le flux complet.
- Un clic sur une image ouvre sa fiche avec le texte original, le texte traduit et enrichi envoyé au moteur, les paramètres, la seed et la durée. **Reprendre les réglages** remet la description et la référence dans la barre. Le moteur précédent est déchargé si nécessaire. La génération attend ton action, avec la seed verrouillée et les paramètres du moteur enregistrés. **Libérer** rétablit le tirage aléatoire et la limite choisie.
- **Créer des variations** place l’image choisie en référence et règle la dérive à 20 %. Précise le sujet pour les anciennes images sans fiche. Le curseur agit sur le débruitage et sur des règles locales qui ajoutent progressivement détails, couleurs, matières et formes. Une référence conserve la silhouette autant que possible.
- **Dérive Qwen · CPU** demande au modèle de texte local de proposer des détails adaptés au sujet. Cette option est plus lente et reste mémorisée. Si la proposition manque ou est invalide, les règles locales prennent le relais. La fiche précise le moteur utilisé.
- **Styles** ouvre les aperçus. Choisis une carte puis **Utiliser**, ou donne un nouveau nom et une description pour enregistrer ta version. Pour modifier un style personnel, garde son nom. Son dernier rendu dans la galerie sert d’aperçu.
- **Sélectionner** permet de choisir des images, y compris toutes celles du filtre courant, pour modifier les favoris, classer les images, télécharger un ZIP avec `parametres.json` ou déplacer le lot dans la corbeille. Depuis la corbeille, restaure une sélection ou confirme sa suppression définitive. Les favoris retrouvent leur cœur après restauration.
- **Classer** déplace l’image ou la sélection dans une collection existante ou nouvelle. Chaque image peut appartenir à un seul dossier, indépendamment des projets 3D. **Collections** ouvre un dossier. Pour le renommer ou le supprimer, ouvre à nouveau **Collections** dans ce dossier. Supprimer le dossier laisse ses images dans le flux.
- **Vers Pipeline** apparaît dans l’aperçu ou pour une sélection d’une seule image hors corbeille. Choisis un projet ouvert et un nom. L’objet reçoit sa propre copie du héros et le prompt disponible. Clique ensuite sur **Démarrer** dans Pipeline pour poursuivre à partir du détourage.
- Le navigateur garde le prompt, les réglages, la référence et la disposition de la galerie pour cette adresse. Le chargement du modèle et la génération ne redémarrent jamais automatiquement.
- La vraie page stocke les fiches et les fichiers sur cette machine. Une ancienne image sans fiche reste utilisable. La démo autonome ne conserve pas les changements et le ZIP nécessite le serveur.

### La source d’images

`createFlux` reçoit `fluxServer` (`live.js`) ou `fluxDemo` (`flux.js`). La vraie page envoie la série une seule fois, référence comprise, et suit `data.flux.series`. La galerie reçoit les nouvelles fiches à mesure que le compteur progresse. La démo seule démarre automatiquement et simule les dessins dans le navigateur.

## Préparer et lancer un objet

1. **Nouvel objet** demande seulement un titre. Coller plusieurs lignes crée plusieurs objets. Deux titres identiques restent deux objets. Rien ne se lance à la création.
2. Dans **Héros 2D**, écris la description et ajoute des références si tu en as, puis clique sur **Démarrer**. **Idées avec Gemini** invente une idée par image. **Prompt direct** envoie ton texte tel quel à Flow ; **Voir le message envoyé** montre exactement ce qu’il reçoit. **Nouvelle série**, dans la galerie, ajoute des images sans toucher au héros déjà choisi.
3. Coche un héros pour le garder, ou plusieurs, même de séries différentes, pour créer autant d’objets indépendants. Ils se rangent dans un **groupe**, qui garde la galerie et peut demander d’autres séries. Un objet qui a déjà un héros le garde : une autre image crée une variante, ou le remplace après confirmation.
4. Les étapes 2 à 4 s’enchaînent si leur **Auto** est actif. Le réactiver après coup ne lance rien.

Dans les réglages de **Vues de détail**, **Valider automatiquement les vues conformes** garde seul les six vues si toutes atteignent le seuil. Une vue absente ou plus faible attend ton avis, sans repeinte. C’est coupé pour chaque nouvel objet.

Les menus `⋯` des étapes 01 et 02 permettent d’**importer un héros** (une image déjà détourée garde sa transparence) ou **un GLB brut**. Le fichier est vérifié et montré avant de remplacer quoi que ce soit. Rien ne démarre après un import : clique sur **Démarrer** pour continuer.

**Dupliquer depuis une étape**, dans le menu `⋯` de l’objet ou d’une carte, crée une copie indépendante avec les résultats d’avant cette étape. Elle attend que tu la démarres, et l’original continue.

**Historique**, dans le menu `⋯`, montre ce que chaque reprise a remplacé, et permet de le **restaurer**. L’état actuel rejoint alors l’historique, et rien ne démarre. Une reprise faite avec un autre héros ou un autre brut dit laquelle restaurer d’abord.

**Mettre à la corbeille** garde tout, et **Corbeille**, en bas de la bibliothèque, remet l’objet à sa place. Pour un groupe, tu choisis de garder ses variantes ou de tout retirer.

**Emplacement et export**, dans la liste des projets, permet de **déplacer le projet** et d’ouvrir **Stockage et nettoyage** : la place prise par les résultats, les archives, la corbeille et Drive. Rien n’y est supprimé sans confirmation.

**Modifier et recommencer** prépare les nouveaux réglages, liste ce qui sera archivé et ne change rien avant confirmation.

## Le code

| Fichier | Contenu |
|---|---|
| `data.js` | la forme des données, commentée, et un objet d’exemple |
| `demo.js` | le faux serveur : les situations (`MOMENTS`), et une fonction par action dans `replies`, avec le contenu qu’elle reçoit |
| `app.js` | bandeau, console, fenêtres communes, `render()`, table des actions (`ACTIONS`) et des formulaires (`SUBMIT`) |
| `navigation.js` | bibliothèque, projets, corbeille, stockage et écran Suivi |
| `pipeline.js` | écran Pipeline et cartes d’étape |
| `generation.js` | création, description, références, choix du héros, variantes, imports et vérification des vues |
| `controls.js` | listes, réglages, aides, limites d’abonnement, « Modifier et recommencer » |
| `atelier.js` | Atelier, comparaison et modèle 3D |
| `live.js` | le lien avec `server.py` : même rôle que `demo.js` |
| `flux.js`, `flux-library.js`, `flux.css` | écran Flux, et ses images de démonstration dans `flux/` |
| `style.css` | un thème par écran et la mise en page ; tiroir sous 900 px, téléphone sous 740 px |

Un bouton `data-a="nom-argument"` appelle `ACTIONS.nom(argument, bouton)`. Tout ce qui change les données passe par `send(nom, contenu)`, avec la cible : projet, objet et numéro d’exécution. Le serveur vérifie cette cible. Ce qui n’est lu qu’à la demande passe par `ask(nom, paramètres)`. `send` rend la raison d’un refus, une fois la page à jour : attendre sa réponse avant de se servir de `data.asset`.

Tout texte venant des données passe par `safe()` avant d’entrer dans la page. `render()` redessine l’écran en gardant le focus, la saisie et les défilements.

Tests, dans un vrai Chrome : `uv run tests/lancer.py interface` pour la démo, `uv run tests/lancer.py page_` pour la vraie page.

## Règles pour toute la page

- Reprendre le style en place : mêmes composants, même CSS, pas de framework.
- Une seule action principale par carte active, les secondaires dans `⋯`. Arrêter reste visible pendant le calcul, et Recommencer loin de Reprendre.
- Aucune fenêtre ne s’ouvre toute seule. Ne jamais changer d’objet pendant une saisie. Une confirmation seulement pour interrompre un travail, remplacer un résultat ou supprimer des données.
- Ce qui ne concerne qu’un groupe, une comparaison ou la maintenance n’ajoute pas de commande permanente à la carte d’un objet simple.
- Chaque aide dit l’effet visible, le compromis et le moment où le réglage s’applique, avec les mêmes textes dans la démo et la vraie page.
- Ne pas dupliquer les règles entre la démo, le navigateur et le serveur. Charger les médias lourds à la demande.

## Origine

Les images et le modèle de la démonstration viennent de `assets/robot_guerrier/`. Les polices Inter, Space Grotesk et IBM Plex Mono, les pictogrammes Lucide et le visualiseur basé sur Three.js sont embarqués ; leurs licences sont dans `vendor/`.

Le fichier `viewer-source.js` est la source de `vendor/viewer.js`, compilée avec esbuild et Three.js 0.188.0. Pour l'actualiser dans un environnement contenant ces dépendances : `esbuild viewer-source.js --bundle --minify --outfile=vendor/viewer.js` depuis ce dossier.
