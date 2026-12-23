# Améliorations de la pipeline

La seule liste de ce qui reste à faire. Une ligne faite se supprime : git garde l'historique, `notes/fonctionnement.md` décrit le résultat. Rien ici n'est commencé, sauf mention contraire.

Preuves : **[L]** mesuré sur nos objets, **[I]** mesuré par une équipe indépendante, **[A]** annoncé par les auteurs du modèle, **[E]** estimation. « NC » : usage commercial interdit.

## Où passe le temps aujourd'hui

| Étape | Outil | Durée [L] |
|---|---|---|
| Idées et images | Gemini, Flow | 38 s, puis 71 s pour 8 images |
| Détourage | BiRefNet, sur cette machine | 4 s |
| Brut 3D, ici | TRELLIS.2 par trellis.cpp | 4 à 10 min |
| Brut 3D, sur Colab | TRELLIS.2 | 8 à 10 min, plus l'attente d'un GPU (0 à plus de 2 h) |
| Vues | Blender, Flow | 7 s, puis 63 s |
| **Reconstruction** | agent LLM | **25 à 40 min** |

La reconstruction domine. Détail de l'une d'elles, 38 min : caméra et mesures 25 %, critiques 16 % au plus, contrôles 14 %, écriture du modèle 45 %. Accélérer les idées, le détourage ou les vues ne changerait presque rien.

## À faire, dans l'ordre

### 1. Sans nouveau modèle

Gain attendu pour l'ensemble : 6 à 9 min par objet [E].

- [ ] **Caler la caméra du héros par script**, juste après le brut, au lieu de laisser l'agent la chercher. Silhouette égale ou meilleure que la sienne, en 9 à 14 s [L] : 0,968 contre 0,954, et 0,951 contre 0,949. Limite : la silhouette seule ne fixe pas la focale, il faudra quelques repères intérieurs. Script d'essai : `notes/camera_heros.md`.
- [ ] **Donner à l'agent une fiche de mesures du brut** avant qu'il commence : boîtes, axes, symétrie, coupes, répétitions. Erreur de forme réduite de 44 % avec des mesures globales et par pièce [I]. Aujourd'hui, il mesure lui-même, et le contrôle ne compare qu'après coup.
- [ ] **Lui donner un brut allégé**, à 20 % des faces : silhouette conservée à 0,998 [L].
- [ ] **Compléter le contrôle** (`check.py`) : pièces qui flottent, auto-intersections, écart de contour au 95e centile. Ce dernier voit des progrès que la silhouette rate : de 21,9 à 16,5 px quand elle passe de 0,963 à 0,967 [L].
- [ ] **Signaler une passe qui dégrade le résultat.** Gain faible avec les meilleurs agents, +2 % [I] : seulement si c'est simple.
- [ ] **Vérifier le GLB livré** avec glTF-Validator (Apache 2.0).
- [ ] **Envoyer les images de référence à Gemini** : il n'a que le texte pour inventer ses idées. Utile seulement si tu joins des références.
- [ ] **Couper la texture sur Colab** : 81 % du temps de TRELLIS.2 est du traitement après le calcul [I], et la suite ignore la texture. Déjà le cas sur cette machine.

### 2. Choisir l'agent

- [ ] **Même objet, deux agents** : GPT Astra contre Claude, une fois le point 1 en place. Sur des objets, GPT-6 Astra était 2,8 fois plus rapide qu'Opus 5 avec moitié moins d'erreur [I], mais nos modèles sont plus récents.

### 3. Avec un nouveau modèle, un essai chacun

- [ ] **GeoSAM2** : découper le brut en pièces, pour donner des mesures par pièce. 74,4 contre 59,1 pour PartField, 30 s, Apache 2.0 [A]. En second choix, SegviGen (24 Go de mémoire vidéo).
- [ ] **Pixal3D contre TRELLIS.2**, avec notre caméra calée. Bien meilleur vu du héros (silhouette 97,0 contre 79,6), moins bon en profondeur (erreur 1,31 à 3,65 contre 0,97 à 1,87) [I]. À régler avant : ses poids portent une mention qui exclut l'UE, alors que la licence affichée est MIT.
- [ ] **Projeter le héros sur le brut** pour guider les vues de détail, sans IA. Dépend de la caméra calée.
- [ ] **Une seule planche de vues dans Flow** au lieu de six demandes. Si les vues se contredisent encore : MV-Adapter (33 s, Apache 2.0).
- [ ] **Code-Any-Shape** sur trois pièces isolées : 80,7 % de réussite, 8,8 s par objet, Apache 2.0 [A]. Demande 16 Go de mémoire vidéo. Pas sur un objet entier.
- [ ] **RoMa v2** : montrer à l'agent où le rendu s'écarte du héros. Jamais testé entre un rendu et une image peinte.
- [ ] **Réglage numérique des cotes** (CMA-ES, SciPy) à partir du script de l'agent. Gain non chiffré.

**Garder un changement** s'il fait gagner au moins 20 % du temps à qualité égale, ou s'il améliore nettement l'image à temps égal.

### Plus tard, si le besoin apparaît

- Relever la palette du héros par script. Comparer les couleurs et les contours intérieurs des vues : la silhouette seule laisse passer des vues fausses.
- Direct3D-V3 1.1, si Pixal3D déçoit : erreur de forme −11 % [A], sans son aide Qwen, qui est NC.
- Faire décrire à l'agent comment les pièces s'attachent avant de les modéliser : note de 0,828 contre 0,791 sans ce plan [A].
- Grouper les bruts Colab dans une session, ou la garder ouverte pour l'objet suivant : environ 19 min au lieu de 28 pour trois bruts. Une panne toucherait alors tout le groupe. Peu utile depuis que le brut se calcule ici.

## Essais réels à faire, avec ton accord

- [ ] **Un objet complet depuis un brut local**, jusqu'à la reconstruction. « Coffre rouge », dans `~/Documents/Projets_3D/Essai Flow` : brut lancé ici le 2026-12-23.
- [ ] **Le vaisseau et le coffre avec tous les poids en q8**, et la précision 1536 sur cette machine.
- [ ] **L'agent sur 3 objets à la fois** (`PARALLEL`), arrêtés après leur première passe. Trois agents vident trois fois plus vite la limite de 5 h, et avec Codex ou agy ils partagent un fichier de connexion.
- [ ] **Flow** : 3 objets de 8 images, avec des références jointes, des vues peintes en même temps, un quota épuisé en route ; une vue repeinte.
- [ ] **Colab** : un arrêt pendant le calcul, puis un serveur tué ; vérifier que le GPU est bien rendu.
- [ ] **Nettoyage du vrai Drive**, la liste d'abord. `un_vaisseau_spatial_v01` et `v02` y sont, absents de tout projet : sont-ils à toi ?
- [ ] **Sans quota** : déplacement d'un projet vers `/mnt/data`, imports, duplication, variantes, notification.

Pour essayer une autre limite sans toucher à `config.py` : `uv run python -c "import sys; sys.path.insert(0, 'src'); import config; config.PARALLEL['Agent'] = 3; import server; server.serve()"`

## Limites connues

- Un échec garde son message, pas son journal : la console est perdue quand on quitte.
- Les notifications demandent que la page reste ouverte.
- Déposer à la main un autre `hero_cut.png` sur un objet déjà avancé ne refait pas la suite : utiliser « Relancer ici » sur le brut 3D.
- Les passes d'avant le 2026-12-22 n'ont pas de copie de leurs notes ni des critiques : en repartir, sauf de la dernière, fait recommencer les notes.
- Le renouvellement des connexions de Codex et d'agy depuis le bac à sable n'a jamais été vu. Si un agent se dit déconnecté : `codex login`, ou la commande d'agy dans `notes/decisions.md`.
- Le brut local garde quelques trous minuscules.

## Déjà écarté

Pour ne pas refaire la recherche. À rouvrir seulement si la raison change.

| Candidat | Raison |
|---|---|
| **Images et détourage** | |
| FLUX.2 klein | 13 Go, impossible ici ; gain non chiffré |
| SigLIP 2, OpenCLIP, MMR, MiniLM | trier 8 images que tu regardes de toute façon |
| BEN2, isnet, SAM 2 | BiRefNet suffit, en 4 s |
| **Brut 3D** | |
| Se passer du brut | il donne les proportions, et l'agent se mesure à lui |
| Hunyuan3D 2 à 3, et Hunyuan3D-Paint | licence excluant l'UE |
| BLIP-3D | le mieux noté [A], mais NC |
| TRELLIS à plusieurs vues | 4 fois plus d'erreur que Pixal3D à six vues [A] |
| TripoSG, TripoSR, SPAR3D, Hi3DGen, SAM 3D Objects | plus anciens ou moins précis que TRELLIS.2 |
| Poids `q4` de trellis.cpp | surfaces écaillées ou hachurées [L] |
| **Avant et caméra** | |
| Orient Anything V2 | 86 % de bonnes directions au mieux [A] : ton clic est plus sûr |
| MASt3R, FoundationPose, nvdiffrast | NC |
| VGGT, MegaPose, LightGlue, PyTorch3D | inutiles si le calage par silhouette suffit |
| **Vues** | |
| Era3D, SyncMVD | battus par MV-Adapter [A] |
| MVPaint, MaterialMVP | pas de licence pour l'un ; nos objets sont en aplats |
| StableDelight, IntrinsicAnything | même raison : une palette suffit |
| **Découpage** | |
| PartField, SAMesh, P3-SAM, SAM3D-Part | NC, ou nettement derrière GeoSAM2 et SegviGen |
| HoloPart, PartCrafter, PartPacker, OmniPart, FlexPart | pièces trop souvent fausses |
| RANSAC, CGAL | le brut est trop bosselé |
| **Reconstruction** | |
| CAD-Recode, MeshCoder, CADFit, SuperFit | NC ou licence de recherche |
| CAD-Coder, cadrille | 0,135 et 0,092 contre 0,792 pour un simple LLM [I] |
| MeshAnything V2, BPT, DeepMesh, FastMesh, LATO.2 | maillage non modifiable par script |
| StepCAD, MegaParts, QuadGPT, Kiln, PartLLM | aucune licence, ou poids introuvables |
| Img2CAD, Point2CAD, PrimitiveAnything | pièces simples seulement |
| PolyFit, KSR, VSA, Dual Contouring, QuadWild, CoACD | suivent les erreurs du brut, ou répondent à un autre besoin |
| **Contrôle** | |
| MoGe-2 | poids NC |
| StableNormal, Lotus, Marigold | normales devinées : une erreur de plus à vérifier |
| DINOv2, DreamSim, LPIPS | peuvent ignorer une pièce absente |
| gltfpack | nos GLB font 3 à 5 Mio |

Aucun de ces modèles n'a tourné sur nos objets, sauf ceux marqués [L]. Les licences sont celles affichées par leurs dépôts.

Sources principales : [Sprint3D](https://arxiv.org/abs/2611.16701) (TRELLIS.2 et Pixal3D), [3DHarnessBench](https://arxiv.org/abs/2609.06535) (mesures et agents), [Procedura](https://arxiv.org/abs/2608.26238) (forme vers code), [LEGO-Anything](https://arxiv.org/abs/2609.36380) (refus des régressions), [Code-Any-Shape](https://huggingface.co/Dyfcalid/code-any-shape-4b), [licence de Pixal3D](https://github.com/TencentARC/Pixal3D/issues/33).
