# Client Google Flow (`services/flow.py`)

Interface étudiée et client réécrit le 2026-12-21. Si Flow change, les sélecteurs sont tous dans `services/flow.py`.

## Ce qu'il faut savoir avant d'y toucher

- Chrome dédié (`config.CHROME_PROFILE`, port 9222), lancé avec les options contre la mise en veille des fenêtres cachées, et `--ozone-platform=x11` (Wayland ne redessine pas une fenêtre cachée).
- L'onglet est créé réduit par CDP `Target.createTarget` ; la fenêtre n'est montrée que pour une connexion Google.
- Jamais `locator.click()`, qui ramène la fenêtre devant : `dispatch_event("click")`. Exception : le bouton d'import, qui exige un vrai clic pour ouvrir le sélecteur de fichiers.
- Le bouton Générer ignore un clic JavaScript : `press("Enter")`.
- Éditeur ProseMirror : `keyboard.insert_text` ligne par ligne, Shift+Enter entre les lignes.
- **Un projet Flow neuf par lot, une session du panneau latéral par image** (étapes 1 et 3) : les sessions génèrent en parallèle. Mesuré le 2026-12-21, tout compris : 6 vues en 63 s (5 min 20 une par une), 8 héros en 52 s (71 s en un seul message). Toutes les images générées du projet sont celles du lot. Les réglages (modèle, 1:1, x1) sont propres au projet, donc refaits à chaque fois.
- Toutes les images à joindre sont importées en une fois au début (environ 14 s pour 7), puis choisies dans la liste par la recherche. La recherche sélectionne déjà l'image : un clic la désélectionnerait. La liste masque les images déjà jointes.
- Un message non envoyé suit dans la session suivante, avec ses images : `_send` attend que l'éditeur soit vide.
- Modèle choisi par fin de libellé exacte (« Nano Banana 2 » ≠ « 2.1 »).
- Les images arrivent dans le désordre. Le bouton `redo` d'une tuile (« Réutiliser le prompt ») recopie son prompt exact dans l'éditeur : c'est ainsi que chaque image est reliée à son idée. Les images importées n'ont pas ce bouton.
- Nano Banana 3 a un quota journalier. S'il ne suffit pas, ou s'il s'agit de la dernière image, l'agent ne génère rien et propose des boutons `option-button` (« Switch to Nano Banana 2.1 »…) : le client choisit le modèle suivant de `config.IMAGE_MODELS`. **Chaque session pose sa question et seule la session ouverte la montre** : le client ouvre les sessions de l'historique à tour de rôle, reconnaît chacune à son prompt et y répond une fois. Il ne change plus de session dès que toutes ont leur réponse, ou dès que toutes les générations ont démarré (une tuile de plus par image dans la grille). Testé en réel de 3 vers 2.1 ; de 2.1 vers 2 Lite, seulement sur une fausse page, avec l'ancien client.
- Avec 2.1, les images font 1024×1024 malgré le réglage 2K.
- Le panneau latéral garde son état d'un projet à l'autre : le client l'ouvre s'il est fermé. Ses boutons sont repérés par leur icône.
- Deux scripts qui ouvrent un onglet Flow au même instant se prennent l'onglet l'un de l'autre : un seul à la fois.
- Pleine résolution (2048×2048 avec Nano Banana 3) : l'URL de la tuile avec le suffixe `=s0`.
- Une image de référence impose aussi son style : une référence dessinée au trait encré donne des héros au trait encré, malgré le prompt « 3D render ».
- L'option « Confirmer avant de générer » de l'agent ne concerne que les vidéos.

## Pas utilisé pour l'instant

- Réglages de l'agent visibles mais laissés par défaut : résolution (2K) et niveau de réflexion (Moyen).
- Un CAPTCHA n'est pas détecté : la pipeline s'arrêterait sur un délai dépassé.
