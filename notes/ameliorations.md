# Améliorations

Ce qui reste à faire, à essayer, ou déjà écarté. Une ligne faite se supprime.

## 1. L'essai comparé

Dire ce que valent la caméra du héros, les outils de l'agent et le suivi des défauts, jamais essayés dans une vraie reconstruction. **Consomme les quotas : demander l'accord avant chaque lancement.** Même agent, même modèle et même réflexion que l'original.

| Version du robot | Brut | Méthode | Coût |
|---|---|---|---|
| A, déjà là | TRELLIS.2 | Ancienne | Aucun |
| B | Le même | Actuelle | Une reconstruction |
| C | Pixal3D | Actuelle | Six images Flow et une reconstruction |

1. Dupliquer le robot depuis la reconstruction pour B, depuis le brut pour C.
2. L'utilisateur classe les trois planches **sans savoir laquelle est laquelle** : c'est ce qui décide.
3. Noter aussi : défauts de priorité 1 restants, silhouette, durée, part de la limite consommée.

B bat A : garder la méthode. C bat B : Pixal3D par défaut. Résultat serré : refaire sur le vaisseau, car deux essais du même agent diffèrent aussi par hasard.

## 2. Projeter le héros sur les vues

Que Flow parte de ce que le héros montre vraiment : les critiques signalent des vues qui le contredisent.

1. **Prototype sans quota**, possible avant l'essai comparé : avec la caméra du héros, peindre les six vues argile avec ses pixels visibles, et laisser en gris les zones cachées ou rasantes. Regarder trois objets, avec les deux bruts.
2. Continuer seulement si les détails tombent au bon endroit. Décalage mesuré dans le contour, pour une image de 2048 : 16 à 24 px avec TRELLIS.2, 8 px avec Pixal3D (outils : `~/.local/share/trellis.cpp/essai_pixal3d/mesures/`).
3. Remplacer alors l'argile par cette image dans la demande à Flow, et comparer sur un objet. **Consomme Flow.**

## 3. Seulement si un défaut précis reste

| Si l'on voit… | Alors essayer |
|---|---|
| Des pièces bien faites mais mal placées | Un réglage automatique des cotes, par petits groupes, sur la distance au brut |
| Des pièces oubliées ou fusionnées | GeoSAM2 (Apache 2.0), sur un seul objet |
| Des pièces qui flottent | Un contrôle dans `check.py` : 2 s au plus sur le robot |
| Un dos ou un dessous raté | Pixal3D à plusieurs vues ([pixal3d.cpp](https://github.com/raven38/pixal3d.cpp)) ; nos vues sont orthographiques, il les faudrait en perspective |
| Des vues qui se contredisent encore | Une seule planche de vues dans Flow |

## Jamais essayé en réel

- Colab arrêté en plein calcul, ou serveur tué pendant ce temps : vérifier que le GPU est bien rendu.
- Le brut en 1536 sur cette machine.

## Écarté

| Idée | Raison |
|---|---|
| Avant trouvé automatiquement | La question coûte un clic, et l'angle trouvé tombe parfois entre deux faces |
| Bibliothèque de formes, solveur général | Aucun défaut relevé ne vient de là |
| Tout sans LLM, CGAL, retopologie | Fige les erreurs du brut et perd le script modifiable |
| Normales ou cartes DINOv2 | Voir les défauts n'est pas le blocage, les corriger l'est |
| Brut allégé, décalage intérieur dans `check.py` | Essayés : l'un est inutile, l'autre lent et peu fiable |
| Plusieurs modèles sur Colab | Complexe, et le brut se calcule ici |
| Autre détourage, tri automatique des images | Gain négligeable |
| Poids q4 de TRELLIS.2 | Surfaces abîmées |
| MoGe-2, VGGT, PartPacker, CAD-Recode, MeshCoder | Usage commercial interdit |
| Modèles Hunyuan | Licence qui exclut l'UE |

Pixal3D est sous licence MIT, mais sa fiche porte une mention excluant l'UE, inactive aujourd'hui : à revoir avant un usage commercial.
