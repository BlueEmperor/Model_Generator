# Verdict sur les recherches d'optimisation

Bilan du 2026-12-23, complété le 24 par l'essai de Pixal3D : avis sur trois recherches (Claude, Astra, Gemini), complétées par une mesure sur deux objets et par la lecture des sources. But : de meilleurs modèles d'abord, plus de vitesse ensuite. **De tout cela, seul Pixal3D est fait : on le choisit à l'étape 2.**

**En bref : TRELLIS.2 est plus propre, Pixal3D plus fidèle au dessin ; reste à voir lequel donne la meilleure livraison. Ensuite, faire travailler l'agent pièce par pièce, avec des mesures toutes prêtes.** La plupart des autres modèles peuvent attendre ou être écartés.

## Ce qu'il faut faire, dans l'ordre

Voir [`plan_implementation.md`](plan_implementation.md), qui remplace l'ordre donné ici au départ.

## Ce que montrent nos deux objets

Décalage médian des détails **à l'intérieur** du contour, par rapport au héros, en pixels pour une image de 2048 :

| | Brut | Brut, caméra recalée au mieux | Livraison |
|---|---|---|---|
| Vaisseau | 14 à 24 | 7 à 16 | 16 |
| Robot | 12 à 17 | 10 à 15 | 18 |

- **La forme du brut est le premier défaut.** La caméra explique un tiers à la moitié de l'écart sur le vaisseau, presque rien sur le robot.
- **Sur le robot, l'agent fait moins bien que le brut** : silhouette du héros à 0,927 contre 0,949.
- **La silhouette ne suffit plus à juger.** Sur le vaisseau elle passe de 0,960 à 0,967 et ne bouge presque plus dès la passe 002, alors que presque tous les reproches des critiques sont dans le contour.
- **Voir les défauts n'est pas le blocage, les corriger à fond l'est.** Sur 16 points suivis entre les deux critiques du vaisseau, un seul est noté corrigé et 11 sont « partiels ».

**Méthode.** Le héros et le rendu sont comparés par corrélation locale. Chaque point sûr est replacé en 3D par lancer de rayon dans Blender, puis la caméra est réajustée. numpy et scipy suffisent. Les fourchettes viennent de trois tailles de fenêtre ; la livraison n'a été mesurée qu'avec une.

**Limites.** Deux objets seulement. Points sûrs : 7 à 30 % sur le vaisseau, dont les motifs se répètent, et environ 45 % sur le robot. Le bruit dû à la différence de style entre héros et rendu n'est pas mesuré. C'est une tendance, pas une preuve.

## Avis sur les trois recherches

- **Claude : la meilleure piste (Pixal3D).** Sa caméra par script est déjà testée : silhouettes de 0,949 à 0,966 en 9 à 13 s. Son « second brut » tiré des vues Flow vient trop tôt, car ces vues se contredisent : dans trellis.cpp, combiner deux vues fait passer la silhouette de face [de 0,94 à 0,85](https://github.com/pwilkin/trellis.cpp/pull/68).
- **Astra : la plus rigoureuse.** Elle montre que les 18 vues passent le seuil de silhouette malgré des pièces déplacées, et que deux vues opposées donnent la même silhouette, donc comptent double. Ses optimisations de Colab ont perdu leur intérêt depuis que le brut se calcule ici, sans texture.
- **Gemini : la plus large, la moins fiable.** Ses gains de temps ne reposent sur aucun essai. MegaParts produit [des pièces en maillage](https://arxiv.org/abs/2608.14783), pas du code Blender. Plusieurs modèles cités sont interdits d'usage commercial.

## Chaque idée, triée

### À faire

| Idée | Pourquoi |
|---|---|
| Pixal3D pour le brut | Corrige nettement le défaut mesuré, essai fait |
| Caméra du héros par script | Au moins aussi bien que l'agent, en quelques secondes |
| Outils de mesure pour l'agent | Il les réécrit à chaque objet. Des outils qu'il interroge aident plus qu'une fiche figée ([3DHarnessBench](https://arxiv.org/abs/2609.06535)) |
| Signaler une passe qui dégrade | Prévenir et garder la meilleure, sans refuser d'office : le brut de référence est lui-même imparfait |
| Pièces nommées et leurs attaches, avant de modéliser | [Procedura](https://arxiv.org/abs/2608.26238) valide chaque pièce avant d'ajouter la suivante |

### Ensuite, une fois le brut réglé

| Idée | Pourquoi attendre |
|---|---|
| Héros projeté sur le brut | Demande un brut bien aligné |
| GeoSAM2, puis SegviGen, pour découper en pièces | GeoSAM2 d'abord (Apache 2.0, environ 30 s) ; SegviGen exige 24 Go. Les classements publiés se contredisent |
| Réglage automatique des cotes | Par petits groupes, sur la distance à la surface et non la silhouette ([ICAD](https://arxiv.org/abs/2611.37246)). Sur un brut faux, il copierait ses erreurs |
| Pixal3D à plusieurs vues | Voir plus bas. Des vues qui se contredisent peuvent le rendre flou |
| Une seule planche de vues dans Flow | Essai peu coûteux contre les contradictions |
| Images de référence envoyées à l'agent des idées | Petit gain, utile seulement s'il y a des références |

### Plus tard, si un défaut précis reste

- **Direct3D-V3 1.1** : affine une forme existante. Licence MIT, installation lourde, et son aide Qwen est sous licence de recherche.
- **LATO.2, HoloPart** : licence MIT.
- **Code Any Shape** : poids publiés sous licence libre, 16 Go de mémoire vidéo. Ses programmes sont bien trop courts pour un objet entier (celui du vaisseau fait 1 087 lignes), peut-être pas pour une pièce isolée.

### Écarté

| Idée | Raison |
|---|---|
| MoGe-2, VGGT, PartPacker, CAD-Recode, MeshCoder | Usage commercial interdit |
| Modèles Hunyuan | Licence qui exclut l'UE |
| MV-Adapter | Plus ancien et moins défini que Flow (768 px) |
| Cartes DINOv2, normales estimées par IA | Détectent mieux, alors que le blocage est la correction |
| CGAL, retopologie, tout sans LLM | Fige les erreurs du brut et perd le script modifiable |
| CMA-ES sur tous les paramètres à la fois | Un contrôle complet prend environ 15 s : trop lent pour cette boucle |
| Pile de plusieurs modèles sur Colab | Complexe, et le brut se calcule maintenant ici |
| Nouveau détourage, tri automatique des idées, TripoSR | Gain négligeable |
| Brut allégé, décalage intérieur dans `check.py` | Essayés le 2026-12-24 : l'un est inutile, l'autre trop lent et peu fiable (voir le plan) |

## Pixal3D : l'essai

Même héros, pleine résolution. Le brut TRELLIS.2 est celui de Colab. Décalages mesurés comme plus haut, avec la fenêtre moyenne ; la symétrie est l'écart médian entre l'objet et son reflet.

| | Silhouette du héros | Décalage intérieur | Après recalage de la caméra | Points sûrs | Symétrie |
|---|---|---|---|---|---|
| Robot, TRELLIS.2 | 0,950 | 16,0 | 12,4 | 28 % | 0,54 % |
| Robot, Pixal3D à 15° | 0,958 | **8,0** | **4,8** | 59 % | 0,67 % |
| Vaisseau, TRELLIS.2 | 0,954 | 24,3 | 14,8 | 14 % | 0,38 % |
| Vaisseau, Pixal3D à 35° | 0,982 | **8,0** | **5,8** | 24 % | 0,45 % |

- **Les détails tombent bien mieux à leur place** : décalage divisé par 2 sur le robot, par 3 sur le vaisseau.
- **L'angle de vue décide des autres côtés.** En basse résolution, le robot à 49° (valeur par défaut) sort tordu, pieds abîmés et symétrie à 1,01 % ; à 15° il est droit. Pourtant, vu du héros, les deux se valent : **le héros seul ne révèle pas un mauvais angle**, la symétrie oui.
- **Il sort un peu penché** (1,5° sur le robot, 2,2° sur le vaisseau, contre 0,1° pour TRELLIS.2) : le redressement par script ramène cela sous 0,5°.
- **Les côtés cachés sont inventés, comme avec TRELLIS.2** : le vaisseau a 6 tuyères au lieu de 4, le dos du robot est différent.
- **Bords un peu râpeux** sur le vaisseau. TRELLIS.2 calculé ici en a aussi : cela ne vient pas seulement de Pixal3D.

**Limites.** Deux objets et un seul tirage chacun. L'angle venait de la caméra réglée par l'agent ; avec celui du script, mêmes décalages (8,0 sur les deux objets). Une partie du gain avant recalage vient de ce que Pixal3D connaît sa caméra. L'effet sur le modèle livré n'est pas mesuré. Outils et résultats : `~/.local/share/trellis.cpp/essai_pixal3d/mesures/`.

## Pixal3D : ce qu'il faut savoir

- **Il tourne ici**, avec le `trellis-cli` 0.8.1 installé et la [version compressée q8](https://huggingface.co/raven38/pixal3d-sv-q8_0-v1) (4,2 Go). En pleine résolution (1024) : 4 à 7 min, pic de 6,3 Go de mémoire vidéo. Ne rien lancer d'autre sur la carte : un essai a échoué par manque de mémoire, sans doute à cause de rendus Blender simultanés.
- **L'objet sort [dans le repère de la caméra](https://arxiv.org/abs/2605.10922).** Avantage : la caméra du héros est connue, à l'angle de vue près. Inconvénient : l'objet sort de travers. Il faut le redresser avant les vues et les grilles, par exemple en l'alignant sur un brut TRELLIS.2. Aucune des trois recherches ne le signale.
- **Point faible à surveiller** : le dos et la profondeur. L'ancienne liste `ameliorations.md` (dans git) citait un essai indépendant : silhouette du héros à 97,0 contre 79,6 pour TRELLIS.2, mais erreur de profondeur de 1,31 à 3,65 contre 0,97 à 1,87. Chiffres non revérifiés.
- **Licence** : MIT, sans limite de territoire. La fiche officielle porte une mention excluant l'UE, inactive aujourd'hui. À garder en tête avant un usage commercial.
- **Plusieurs vues** : [pixal3d.cpp](https://github.com/raven38/pixal3d.cpp), dérivé de trellis.cpp, accepte quatre vues avec leurs caméras. Nos vues d'argile sont orthographiques : il faudrait les refaire en perspective.

## Ce que disent les études sur les agents

- **[AgentReconArena](https://arxiv.org/abs/2612.15179)** a testé les aides une par une. Peu battent le simple fait de laisser l'agent continuer : une géométrie de référence avec contrôle des rendus, un constructeur par objet, un contrôle géométrique. Le critique n'y figure pas. L'étude porte sur des scènes, pas sur des objets seuls.
- **[LEGO-Anything](https://arxiv.org/abs/2609.36380)** : les échecs viennent d'un mauvais départ, de retouches qui dégradent et d'agents qui se jugent mal. Les aides rapportent beaucoup aux agents faibles, bien moins à GPT-6 Astra.
- **Quel agent choisir ?** Les études se contredisent : Claude Opus 5.5 a la meilleure géométrie dans AgentReconArena, Astra est premier dans 3DHarnessBench. Seul un essai sur le même objet trancherait.

## Reste à vérifier

- L'effet de Pixal3D sur le modèle livré : refaire une reconstruction complète du robot avec ce brut (consomme les quotas de l'agent et de Flow).
- Les durées et la qualité annoncées par les auteurs des modèles : aucune n'a été reproduite ici, sauf pour Pixal3D.
- Les plans d'implémentation des trois recherches et leur comparatif n'ont pas été lus, exprès, pour ne pas biaiser cet avis.
