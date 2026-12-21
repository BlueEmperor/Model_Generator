# Décisions de la V2

Model_Generator_V2 = réécriture propre de ../Model_Generator (abandonné car trop de code mort, doc trop longue, valeurs incohérentes). Objectif actuel (2026-12-21) : un seul programme Python lancé dans le terminal qui enchaîne toute la pipeline (voir PIPELINE_EXPLIQUE.md).

Décisions :
- Colab lancé par le CLI officiel `google-colab-cli` (uvx, `colab new/drivemount/exec/sessions/stop`), comme l'ancien `flow_3d/colab_gpu.py`. Transfert hero/raw.glb via Drive + rclone (remote `gdrive:`), contrat inbox/<slug>/job.json → outbox/<slug>/trellis2_<res>/.
- Images : Chrome dédié piloté par CDP + Playwright sur Google Flow (agent Flow, Nano Banana 3). Ça marche ; détails dans notes/flow_client.md.
- Étape 4 (reconstruction Blender) : agent par défaut = Codex CLI, modèle « Astra 6.3 », effort élevé. Doit rester interchangeable (claude, agy...).
- Exécution étape par étape pour tous les objets (tous les héros, puis une seule session Colab pour tous, etc.), pas objet par objet.
- Étape 1 : une nouvelle série s'ajoute aux précédentes (rien n'est effacé, on peut revenir à une ancienne image). Détourage `birefnet-general-lite` : la version complète dépasse les 8 Go de la carte. Style « hard surface » unique, repris de la V1.
- Flow : même fonctionnement aux étapes 1 et 3, une session par image, en parallèle dans la même fenêtre (idée de l'utilisateur).
- Étape 3 : chaque vue est envoyée avec son propre rendu argile et le héros. Arrière et dessous redessinés, seul le contour est gardé. Silhouette comparée sans recadrage, car une vue décalée fausserait la lecture sur la grille ; alerte sous 0,95 (sur 24 vues de la V1, les bonnes dépassent 0,97 et la seule déformée est à 0,86, que le seuil V1 de 0,85 laissait passer).
- Le produit, ce sont des assets 3D génériques : aucune mention d'une plateforme cible, ni d'optimisation pour une plateforme.
- La V1 (../Model_Generator) ne sert de référence que pour les prompts Flow et la procédure de reconstruction 3D. Rien d'autre, surtout pas son architecture.
- Machine : Blender 5.3 (~/.local/bin/blender), RTX 2070 Max-Q 8 Go, Python 3.14, uv, agy, codex, claude installés.

Pourquoi : l'utilisateur veut un code lisible, une étape = un fichier, chaque valeur définie à un seul endroit.
En pratique : pas de couches ni d'options non demandées ; l'état de la pipeline = les fichiers présents dans assets/<slug>/.
