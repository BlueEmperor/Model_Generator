# La pipeline expliquée simplement

On part d'une idée en mots et on arrive à un modèle 3D propre.

## 0. Le lancement

Tu lances un seul programme, `uv run main.py`. Il ouvre une page dans ton navigateur, d'où tout se pilote. Clique sur **Nouvel objet** et donne-lui un titre. Dans **Héros 2D**, décris-le, ajoute des références si tu en as, vérifie les [réglages](../interface/README.md), puis clique sur **Démarrer**. Les étapes suivantes s'enchaînent si leur **Auto** est actif. Plusieurs objets avancent en même temps, tant qu'ils n'ont pas besoin du même outil : l'un est reconstruit pendant qu'un autre calcule son brut. Les autres attendent dans la file, que tu ordonnes dans **Suivi** ; chaque ligne dit quel outil est occupé, et par qui.

Tes objets sont rangés dans des **projets** : un dossier où tu veux sur ton disque, avec tout le travail dedans. Chaque objet y garde sa description et ses réglages. Recommencer une étape ne perd rien : l'**historique** de l'objet garde ce qui a été remplacé et sait le remettre en place. Un objet retiré va dans la **corbeille** du projet.

Chaque fois que la pipeline a besoin de toi, la page passe en jaune et te pose la question. Pendant que tu choisis un héros, l'avant ou les vues, les autres objets avancent. Tu peux répondre plus tard, même après avoir fermé le programme.

Ensuite il enchaîne les étapes tout seul. Si une étape a déjà été faite sur un objet, par exemple après une panne, il la saute.

## 1. L'image « héros » (2D)

- **Les idées** : le CLI **Antigravity** de Google (un modèle de texte Gemini, sur le quota Google AI Pro) invente plusieurs idées pour l'objet : un titre, une courte description, une palette de couleurs.
- **Les images** : un **Chrome** piloté automatiquement ouvre **Google Flow**. L'agent de Flow dessine une image par idée avec **Nano Banana 3**, toutes générées en même temps, chacune dans sa session. Les prompts visent une image facile à passer en 3D : vue de trois quarts, fond blanc, lumière plate sans ombres, matériaux mats, grandes formes lisibles, style « hard surface » (panneaux plans, arêtes chanfreinées).
- **Le choix** : une galerie s'ouvre et tu choisis ton image préférée, ou tu redemandes une série avec un autre texte, d'autres références ou un autre modèle. Les séries d'avant restent. Cocher plusieurs images crée autant d'objets indépendants. Tu peux aussi écrire toi-même le texte envoyé à Flow, sans passer par Gemini, ou importer ton propre héros.
- **Le détourage** : **BiRefNet**, un modèle de détourage qui tourne sur la carte graphique, enlève le fond de l'image choisie.

## 2. Le brut 3D

**TRELLIS.2**, un modèle qui transforme une image en maillage 3D, tourne à l'endroit que tu choisis pour chaque objet :

- **Sur cette machine**, le choix par défaut : ta carte graphique calcule la forme seule, en 4 à 10 minutes, sans rien attendre ni rien envoyer.
- **Sur Colab** : le héros part sur **Google Drive** grâce à **rclone**, un notebook loue un GPU (une L4 ou une A100), et le modèle revient avec sa texture. L'attente d'un GPU libre peut être longue.

Si tu as déjà un modèle, tu peux importer son GLB à la place.

Ce brut donne de **bonnes proportions**, mais ses détails sont flous ou faux. Il sert de base de forme, pas de modèle final.

## 3. Les vues de détail

- **Blender** rend le brut en gris neutre (« argile »), en vue orthographique, sous ses 6 faces : avant, arrière, côtés, dessus, dessous. Si TRELLIS a mal orienté l'objet, on lui indique où est vraiment l'avant.
- Chaque rendu repart dans **Flow** avec le héros en référence. Flow le repeint en gardant la forme du rendu et en reprenant les couleurs et les détails du héros. L'arrière et le dessous, invisibles sur le héros, sont redessinés : Flow ne garde que le contour.
- Une galerie fait choisir chaque vue. Elle prévient si Flow a trop déformé la silhouette. Tu peux aussi laisser passer seules six vues conformes : une seule absente ou trop déformée, et la page te demande.
- Pour finir, chaque vue reçoit une **grille graduée** : on y lit directement la position et la taille de chaque détail.

## 4. La reconstruction

Un agent IA (LLM) **reconstruit l'objet proprement dans Blender, par script**, en suivant une procédure fixe :

- les grandes formes viennent du brut 3D, les détails viennent du héros et des vues de Flow ;
- il avance par passes : la silhouette d'abord, puis les formes secondaires, puis les détails et les couleurs ;
- il se contrôle avec des **planches de comparaison** (la vue Flow, sa reconstruction vue sous le même angle, et l'écart de silhouette avec le brut en rouge et bleu) et avec des **mesures** : nombre de triangles, étanchéité, symétrie, distance au brut ;
- aux étapes clés, un **sous-agent critique indépendant** compare le modèle aux références et tient la liste de ce qui ne va pas, jusqu'à la version livrée.

L'agent travaille enfermé : il ne voit que les références de son objet et n'écrit que dans un dossier à part, vide au départ.

On obtient un modèle propre avec une texture en aplats de couleur.

**En une phrase** : Gemini invente l'objet, Nano Banana le dessine, TRELLIS.2 en tire un premier volume, Flow repeint ses six faces, puis un LLM le reconstruit proprement dans Blender.
