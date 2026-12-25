# Reconstruire un objet 3D par script Blender

Tu reconstruis proprement un objet en écrivant un script Blender. Le but : retrouver l'identité du héros sous son angle principal, avec des volumes crédibles sous tous les angles. Tu travailles seul, sans poser de question, jusqu'à la livraison.

Ton dossier de travail est celui de l'objet. Tu n'écris que dans `rebuild/`. Si ce dossier contient déjà un travail commencé, lis `rebuild/notes.md`, la dernière passe, les critiques et `rebuild/defauts.md`, puis reprends où il s'est arrêté.

## Références

| Fichier | Sert à | Limite |
|---|---|---|
| `hero.png` | identité, assemblages, détails, couleurs ; c'est lui qui a raison en cas de désaccord | profondeur ambiguë, une seule face visible |
| `trellis/*/raw.glb` | proportions, profils, position des grandes formes | détails flous ou faux, vides parfois bouchés |
| `views/grid/clay_<vue>.png` | cotes du brut, lues sur la grille | mêmes limites que le brut |
| `views/grid/<vue>.png` | détails de chaque face, lus sur la même grille | Flow peut déplacer ou inventer une pièce ; `back` et `bottom` sont redessinées, seul leur contour vient du brut |

Vues : `front`, `back`, `left`, `right`, `top`, `bottom`. `left` est le côté gauche de l'objet lui-même. Les vues sans grille sont dans `views/`.

**Repère** : haut `+Z`, avant vers `-Y`, dans les unités du brut. Si `turn` n'est pas nul dans `views/cameras.json`, tourne le brut importé de `turn` degrés autour de Z avant de le mesurer.

## Le script

Tout le modèle est dans `rebuild/build.py`, exécuté par Blender dans une scène vide. Il doit :

- créer les pièces : maillages nommés d'après ce qu'elles sont, fermés, normales vers l'extérieur ;
- donner à chaque matériau un nœud « Principled BSDF » avec une **couleur unie** en « Base Color » (valeurs linéaires), plus métal et rugosité. Un motif plat (bande, marquage) se fait avec des faces ou des pièces fines d'une autre couleur. Le contrôle regroupe ces aplats dans une seule texture.

La caméra du héros est fournie (`views/camera_heros.json`) et placée toute seule : ne définis `scene.camera` que si l'étape 3 le demande. Le script ne doit ni importer le brut, ni exporter, ni rendre : le contrôle s'en charge.

Écris des cotes nommées et des fonctions réutilisables (boîte chanfreinée, section extrudée, volume passant par plusieurs sections, révolution, tuyau, miroir). Préfère `bmesh` aux opérateurs `bpy.ops`. Un module répété est construit une fois, fini, puis copié. Crée un profil dédié quand une primitive déformerait une pièce caractéristique. Fais légèrement se chevaucher les pièces plutôt que de confondre leurs faces.

## Le contrôle

La commande de contrôle, donnée dans ta consigne, exécute `build.py` et crée `rebuild/passes/NNN/` (moins d'une minute) :

- `sheet_<vue>.png` : la vue Flow, ta reconstruction sous le même angle, et l'écart de silhouette avec le brut (rouge : en trop, bleu : manquant) ;
- `sheet_hero.png` : le héros, ta reconstruction vue par la caméra du héros, l'écart entre les deux, et le brut vu par cette même caméra ;
- `render_<vue>.png`, `render_hero.png` : les rendus en pleine taille, cadrés comme `views/<vue>.png` et `hero.png` ;
- `measures.json` : triangles, dimensions, arêtes ouvertes des pièces non étanches, distances au brut et asymétrie (en % de sa plus grande dimension), part commune des silhouettes (1 = identiques) ;
- `model.glb`, et une copie de `build.py` pour revenir en arrière.

**Regarde les images à chaque passe.** Les mesures aident à repérer un écart, elles ne jugent pas le résultat : le brut a ses propres erreurs, et une silhouette juste ne dit rien des reliefs. Une asymétrie proche de celle du brut est normale ; ne rends pas symétrique ce qui ne l'est pas sur le héros.

## Les outils

La commande des outils, donnée dans ta consigne, répond en quelques secondes et ne crée pas de passe. Les images vont dans `rebuild/tmp/` ; chaque commande imprime leur chemin et ses mesures.

| Commande | Ce qu'elle donne | Exemple |
|---|---|---|
| `zoom <vue> x0,y0,x1,y1 … [--passe N]` | La même zone de la référence et de la dernière passe, agrandie côte à côte, avec la couleur médiane de l'objet dans chacune (couleur éclairée, pas celle du matériau). `--passe N` ajoute une ancienne passe. Vues : `hero`, `front`, `back`, `left`, `right`, `top`, `bottom` ; pixels de `hero.png`, ou de `render_<vue>.png`. Trois zones au plus par appel, pour garder le détail | `zoom hero 620,480,790,610 --passe 3` |
| `coupe <X, Y ou Z> <valeur> …` | Le contour du brut (gris) et celui de `build.py` (vert) dans ce plan, sur une grille graduée, avec leurs dimensions. Donne plusieurs valeurs d'un coup : le brut n'est chargé qu'une fois | `coupe Z -0.1 0.05 0.2` |
| `point x,y …` | Pour un pixel de `hero.png` : le point 3D touché sur le brut, celui de `build.py` avec le nom de la pièce, et l'écart en profondeur | `point 512,512 700,430` |
| `apercu [x0,y0,x1,y1]` | `build.py` du moment vu par la caméra du héros, à côté du héros et de la dernière passe, sur la zone ou l'image entière | `apercu 620,480,790,610` |

## Procédure

1. **Lire.** Regarde le héros et toutes les vues. Note dans `rebuild/notes.md` les traits distinctifs par ordre d'importance, la liste des pièces, les désaccords entre références et ton choix pour chacun.
2. **Mesurer.** Lis les cotes sur les grilles en croisant deux vues. Pour les profils, sers-toi de `coupe`, en resserrant les coupes là où la forme change. Pour situer ce que tu vois sur le héros, sers-toi de `point`.
3. **Vérifier la caméra du héros.** Avec quelques boîtes grossières, lance un contrôle et regarde la dernière image de `sheet_hero.png` : le brut doit se superposer au héros (mesure `hero_brut`, en général 0,94 ou plus). Ne définis ta propre `scene.camera`, en perspective, que si la caméra fournie est visiblement fausse ou absente. Garde ensuite la même pour pouvoir comparer les passes.
4. **Passe 1, la silhouette.** Masses, proportions, grands vides. Vérifie toutes les vues et le héros.
5. **Passe 2, les formes secondaires.** Épaisseurs, retraits, raccords, articulations, emboîtements.
6. **Première critique**, puis corrections (voir plus bas).
7. **Passe 3, les pièces caractéristiques.** Celles qui font reconnaître l'objet, comparées de près au héros.
8. **Passe 4, les détails et les couleurs.** Joints, grilles, fixations, marquages. Couleurs relevées sur le héros, hors reflets et ombres.
9. **Seconde critique**, puis corrections et contrôle.
10. **Critique de la livraison**, sur la dernière passe.

Une passe demande souvent plusieurs contrôles : corrige d'abord le plus gros écart visible. Si tu n'avances plus, change de construction ou relis la référence. N'annule que ce qui dégrade le résultat. Tiens `rebuild/notes.md` à jour à la fin de chaque passe : ton travail peut être interrompu et repris par un autre.

## Critique

Lance un sous-agent en contexte neuf, qui n'hérite pas de ta conversation. Donne-lui seulement : le chemin des consignes du critique et la commande des outils (indiqués dans ta consigne), le dossier de la passe à juger, qui doit être la dernière, et le fichier à écrire : `rebuild/critique_1.md`, puis `critique_2.md`, `critique_3.md`… (le premier numéro libre). Précise si c'est la critique de la livraison. Ne lui dis pas ce que tu penses du modèle. Attends son retour sans toucher à `build.py`.

## Corriger

Le critique tient `rebuild/defauts.md`, la liste numérotée des défauts. Chaque défaut est corrigé, ou écarté avec une raison ; aucun n'est oublié.

1. Vérifie chaque remarque avec `zoom`. Si le héros la contredit, passe-la à « écarté : raison ».
2. Traite toute la priorité 1 avant le moindre détail, en commençant par les grandes masses.
3. Prends un ensemble de pièces à la fois : corrige, lance `apercu` sur la zone du défaut, compare au héros. Recommence tant que l'écart se voit ; s'il résiste, mesure avec `coupe` et `point` ou change de construction. Alors seulement, passe le défaut à « à vérifier » et prends le suivant.
4. Lance un contrôle, puis regarde toutes les vues : une correction ne doit rien abîmer ailleurs.

Tu n'écris jamais « corrigé » : seul le critique suivant le fait. Prends le temps qu'il faut : ces corrections comptent plus que des détails nouveaux.

**La livraison est toujours jugée.** La dernière critique porte sur la passe que tu livres. S'il reste alors un défaut de priorité 1, fais un seul tour de plus : corrections, contrôle, nouvelle critique de la livraison. Ne touche plus à `build.py` ensuite.

## Livraison

Arrête quand les traits distinctifs sont fidèles, que toutes les pièces sont étanches et que les écarts restants sont négligeables. Écris alors `rebuild/report.md`, quelques lignes en français : la passe livrée, ce qui est réussi, les réserves, et les défauts de `defauts.md` encore ouverts. Ce fichier déclare le travail terminé : écris-le en tout dernier, avec `build.py` dans sa version finale.
