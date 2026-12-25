# Plan d'implémentation : de meilleures reconstructions

Écrit le 2026-12-24 à partir de `recherche_opti.md`, des plans d'Astra et de Gemini, du sommaire de celui de Claude (son texte est perdu) et de nouvelles mesures sur trois reconstructions livrées. Les lots 1 à 3 (caméra du héros, quatre outils, suivi des corrections) sont codés : voir l'étape 4 de `fonctionnement.md`. **Le reste n'est pas codé.** Supprimer un lot quand il est fait.

**En bref : mesurer par un essai comparé ce que valent les lots 1 à 3. Tout le reste attend le résultat de cet essai.**

## Ce que disent nos reconstructions

Robot, vaisseau et coffre, toutes passes comprises :

1. **Les corrections sont expédiées.** Après chaque critique, l'agent corrige pendant 3 à 5 minutes une liste de 9 à 17 points. D'où 11 points « partiels » sur 16 au vaisseau.
2. **La livraison n'est pas critiquée.** Vaisseau et coffre : la dernière critique porte sur la passe 005, la livraison est la 007 ou la 008. Les deux rapports le disent.
3. **Chaque agent réécrit les mêmes outils** : caler la caméra, couper le brut, agrandir la même zone du héros et du rendu, retrouver un point 3D sous un pixel, faire un rendu rapide. Le coffre d'« Essai agents » a laissé plus de 25 petits scripts.
4. **Les défauts restants sont des formes fausses à l'intérieur du contour** : entrées de nacelles, tuyères, mollets, poignées. La silhouette ne bouge plus dès la passe 002 au vaisseau et la 004 au robot.

## Critique des trois plans

| Plan | Le meilleur | Le problème |
|---|---|---|
| **Astra** | Commencer par la reconstruction, sur des données déjà payées. Point 3D sous un pixel, coupes, aperçu rapide sans créer de passe. Juger les images sans savoir d'où elles viennent. N'ajouter une IA que pour un défaut encore observé | Dix lots, neuf étapes, une bibliothèque de formes, un solveur, des manifestes : trop pour un gain non prouvé. Vise d'abord la vitesse |
| **Gemini** | Caméra fournie par défaut si `build.py` n'en pose pas. Repères d'essai concrets | Tout sur un « Super-Colab » avec six modèles, alors que le brut se calcule ici. Plusieurs licences interdites. Réduit les critiques à 0 ou 1, alors que nos corrections restent déjà incomplètes. Durées sans aucun essai |
| **Claude** (titres seuls) | Essais avant de coder. Pixal3D. Dire où c'est décalé | Première version sans LLM et une seule critique : même objection. Le détail ne peut plus être jugé |
| **Mon propre avis** (`recherche_opti.md`) | Outils et méthode avant de nouveaux modèles | Deux conseils ne passent pas l'essai, voir ci-dessous |

### Idées essayées avant d'écrire ce plan

| Idée | Essai | Décision |
|---|---|---|
| Caméra par script (les trois) | Aussi juste que celle de l'agent sur les trois objets, en 3 s | **Lot 1** |
| Outils tout prêts (les trois) | Brut chargé en 3 à 6 s, `build.py` et rendu en 1 à 3 s | **Lot 2**, sans cache |
| Brut allégé à 20 % (Astra, moi) | Inutile à ces vitesses | Retiré |
| Décalage intérieur dans `check.py` (moi, Claude) | 20 s par image. Au vaisseau, 11 à 16 % de points sûrs et aucun progrès visible entre les passes. Suit les progrès du robot, puis se fige à la passe 005 | Retiré du contrôle. Reste utile pour comparer deux bruts |
| Pièces flottantes, normales inversées (Gemini, Astra, moi) | Aucun cas sur les trois modèles livrés | Reporté |

## Lot 4 · L'essai comparé

**Consomme les quotas : demander l'accord avant chaque lancement.** Même agent, même modèle et même réflexion que l'original.

| Version du robot | Brut | Méthode | Coût |
|---|---|---|---|
| A, déjà là | TRELLIS.2 | Actuelle | Aucun |
| B | Le même | Lots 1 à 3 | Une reconstruction |
| C | Pixal3D | Lots 1 à 3 | Six images Flow et une reconstruction |

1. Dupliquer le robot depuis la reconstruction pour B, depuis le brut pour C.
2. L'utilisateur classe les trois planches **sans savoir laquelle est laquelle**. C'est ce classement qui décide.
3. Noter aussi : défauts de priorité 1 restants, silhouette, durée, part de la limite consommée.

**Décision.** B bat A : garder les lots 1 à 3. C bat B : Pixal3D par défaut. Résultat serré : refaire sur le vaisseau, car deux essais du même agent diffèrent aussi par hasard.

## Lot 5 · Projeter le héros sur les vues

**But.** Que Flow parte de ce que le héros montre vraiment. Les critiques signalent des vues qui contredisent le héros : équerres du coffre, cockpit du vaisseau.

1. **Prototype sans quota** : avec la caméra du lot 1, peindre les six vues argile avec les pixels du héros visibles, et laisser en gris les zones cachées ou rasantes. Regarder le résultat sur trois objets, avec les deux bruts.
2. Continuer seulement si les détails tombent au bon endroit. Le décalage de 16 à 24 px des bruts TRELLIS.2 peut suffire à tout gâcher ; Pixal3D est à 8 px.
3. Remplacer alors l'argile par cette image dans la demande à Flow, et comparer sur un objet. **Consomme Flow.**

## Seulement si un défaut précis reste

| Si l'essai montre… | Alors essayer |
|---|---|
| Des pièces bien faites mais mal placées | Un réglage automatique des cotes, par petits groupes, sur la distance au brut |
| Des pièces oubliées ou fusionnées | GeoSAM2, sur un seul objet, avant toute intégration |
| Des pièces qui flottent | Le contrôle déjà écrit pour l'essai : 2 s au plus sur le robot (814 pièces) |
| Un dos ou un dessous raté | Pixal3D à plusieurs vues |

## Écarté

- **Avant trouvé automatiquement** (Gemini) : la question coûte un clic. Et le héros est vu de trois quarts : sur le croiseur, l'angle trouvé tombe pile entre deux faces.
- **Bibliothèque de formes, `structure.json`, solveur général** (Astra) : aucun défaut relevé ne vient d'un manque de fonctions de base.
- **Super-Colab, normales, DINOv2, reconstruction sans LLM** (Gemini, Claude) : voir `recherche_opti.md`.
- **Modèle maître et copie optimisée, notes sur les images proposées, nouveau détourage** : ne corrigent aucun défaut relevé.

## Ordre

Lot 4. Le prototype du lot 5 peut se faire avant : la caméra du héros existe. Après chaque lot : `uv run tests/lancer.py` et la section concernée de `fonctionnement.md`.
