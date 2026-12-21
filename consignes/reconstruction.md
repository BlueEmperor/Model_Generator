# Reconstruire un objet 3D par script Blender

Tu reconstruis proprement un objet en écrivant un script Blender. Le but : retrouver l'identité du héros sous son angle principal, avec des volumes crédibles sous tous les angles. Tu travailles seul, sans poser de question, jusqu'à la livraison.

Ton dossier de travail est celui de l'objet. Tu n'écris que dans `rebuild/`. Si ce dossier contient déjà un travail commencé, lis `rebuild/notes.md`, la dernière passe et les critiques, puis reprends où il s'est arrêté.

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
- donner à chaque matériau un nœud « Principled BSDF » avec une **couleur unie** en « Base Color » (valeurs linéaires), plus métal et rugosité. Un motif plat (bande, marquage) se fait avec des faces ou des pièces fines d'une autre couleur. Le contrôle regroupe ces aplats dans une seule texture ;
- définir `scene.camera` : une caméra en perspective placée comme celle du héros.

Il ne doit ni importer le brut, ni exporter, ni rendre : le contrôle s'en charge.

Écris des cotes nommées et des fonctions réutilisables (boîte chanfreinée, section extrudée, volume passant par plusieurs sections, révolution, tuyau, miroir). Préfère `bmesh` aux opérateurs `bpy.ops`. Crée un profil dédié quand une primitive déformerait une pièce caractéristique. Fais légèrement se chevaucher les pièces plutôt que de confondre leurs faces.

## Le contrôle

La commande de contrôle, donnée dans ta consigne, exécute `build.py` et crée `rebuild/passes/NNN/` (environ 15 s) :

- `sheet_<vue>.png` : la vue Flow, ta reconstruction sous le même angle, et l'écart de silhouette avec le brut (rouge : en trop, bleu : manquant) ;
- `sheet_hero.png` : le héros, ta reconstruction vue par `scene.camera`, l'écart entre les deux, et le brut vu par cette même caméra ;
- `render_<vue>.png`, `render_hero.png` : les rendus en pleine taille, cadrés comme `views/<vue>.png` et `hero.png`. Découpe la même zone dans les deux images pour comparer un détail de près ;
- `measures.json` : triangles, dimensions, arêtes ouvertes des pièces non étanches, distances au brut et asymétrie (en % de sa plus grande dimension), part commune des silhouettes (1 = identiques) ;
- `model.glb`, et une copie de `build.py` pour revenir en arrière.

**Regarde les images à chaque passe.** Les mesures aident à repérer un écart, elles ne jugent pas le résultat : le brut a ses propres erreurs, et une silhouette juste ne dit rien des reliefs. Une asymétrie proche de celle du brut est normale ; ne rends pas symétrique ce qui ne l'est pas sur le héros.

## Procédure

1. **Lire.** Regarde le héros et toutes les vues. Note dans `rebuild/notes.md` les traits distinctifs par ordre d'importance, la liste des pièces, les désaccords entre références et ton choix pour chacun.
2. **Mesurer.** Lis les cotes sur les grilles en croisant deux vues. Pour les profils, coupe le brut par des plans dans Blender (`bmesh.ops.bisect_plane`), en resserrant les coupes là où la forme change.
3. **Placer la caméra du héros.** Avec quelques boîtes grossières, règle `scene.camera` jusqu'à ce que le brut se superpose au héros (mesure `hero_brut`, dernière image de `sheet_hero.png`). Garde-la ensuite fixe pour pouvoir comparer les passes.
4. **Passe 1, la silhouette.** Masses, proportions, grands vides. Vérifie toutes les vues et le héros.
5. **Passe 2, les formes secondaires.** Épaisseurs, retraits, raccords, articulations, emboîtements.
6. **Première critique** (voir plus bas), puis corrections.
7. **Passe 3, les pièces caractéristiques.** Celles qui font reconnaître l'objet, comparées de près au héros.
8. **Passe 4, les détails et les couleurs.** Joints, grilles, fixations, marquages. Couleurs relevées sur le héros, hors reflets et ombres.
9. **Seconde critique**, puis corrections et dernier contrôle.

Une passe demande souvent plusieurs contrôles : corrige d'abord le plus gros écart visible. Si tu n'avances plus, change de construction ou relis la référence. N'annule que ce qui dégrade le résultat. Tiens `rebuild/notes.md` à jour à la fin de chaque passe : ton travail peut être interrompu et repris par un autre.

## Critique

Lance un sous-agent en contexte neuf, qui n'hérite pas de ta conversation. Donne-lui seulement : le chemin des consignes du critique (indiqué dans ta consigne), le dossier de la passe à juger, et le fichier à écrire (`rebuild/critique_1.md`, puis `rebuild/critique_2.md`). Ne lui dis pas ce que tu penses du modèle. Attends son retour, vérifie ses remarques sur les images, corrige les écarts importants confirmés, puis contrôle les zones touchées et l'ensemble.

## Livraison

Arrête quand les traits distinctifs sont fidèles, que toutes les pièces sont étanches et que les écarts restants sont négligeables. Écris alors `rebuild/report.md`, quelques lignes en français : la passe livrée, ce qui est réussi, les réserves. Ce fichier déclare le travail terminé : écris-le en tout dernier, avec `build.py` dans sa version finale.
