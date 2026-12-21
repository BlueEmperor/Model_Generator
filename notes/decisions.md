# Décisions de la V2

Model_Generator_V2 = réécriture propre de ../Model_Generator (abandonné car trop de code mort, doc trop longue, valeurs incohérentes). Objectif actuel (2026-12-21) : un seul programme Python lancé dans le terminal qui enchaîne toute la pipeline (voir PIPELINE_EXPLIQUE.md).

Décisions :
- Colab lancé par le CLI officiel `google-colab-cli` (uvx, `colab new/drivemount/exec/sessions/stop`), comme l'ancien `flow_3d/colab_gpu.py`. Transfert hero/raw.glb via Drive + rclone (remote `gdrive:`), contrat inbox/<slug>/job.json → outbox/<slug>/trellis2_<res>/.
- Images : Chrome dédié piloté par CDP + Playwright sur Google Flow (agent Flow, Nano Banana 3). Ça marche ; à simplifier, voir notes/flow_client.md. L'interface sera réétudiée avec le navigateur intégré avant de réécrire le client.
- Étape 4 (reconstruction Blender) : agent par défaut = Codex CLI, modèle « Astra 6.3 », effort élevé. Doit rester interchangeable (claude, agy...).
- Exécution étape par étape pour tous les objets (tous les héros, puis une seule session Colab pour tous, etc.), pas objet par objet.
- Le produit, ce sont des assets 3D génériques : aucune mention d'une plateforme cible, ni d'optimisation pour une plateforme.
- La V1 (../Model_Generator) ne sert de référence que pour les prompts Flow et la procédure de reconstruction 3D. Rien d'autre, surtout pas son architecture.
- Machine : Blender 5.3 (~/.local/bin/blender), RTX 2070 Max-Q 8 Go, Python 3.14, uv, agy, codex, claude installés.

Pourquoi : l'utilisateur veut un code lisible, une étape = un fichier, chaque valeur définie à un seul endroit.
En pratique : pas de couches ni d'options non demandées ; l'état de la pipeline = les fichiers présents dans assets/<slug>/.
