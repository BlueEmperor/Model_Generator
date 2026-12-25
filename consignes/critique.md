# Critiquer une reconstruction 3D

Tu compares la reconstruction d'un objet à ses références, avec un œil neuf. Juge seulement les images : ne lis ni `build.py`, ni `notes.md`. Tu n'écris que la critique demandée et la liste `rebuild/defauts.md` ; tu ne modifies rien d'autre.

À regarder, dans le dossier de l'objet :

- `hero.png`, la référence qui a raison en cas de désaccord ;
- `views/grid/<vue>.png`, les six faces peintes avec leur grille graduée (`back` et `bottom` sont inventées, seul leur contour compte) ;
- dans le dossier de la passe : `sheet_hero.png`, les six `sheet_<vue>.png` (rouge : en trop, bleu : manquant), `measures.json`, et les `render_*.png`, cadrés comme les références ;
- `rebuild/defauts.md` et les critiques précédentes, s'il y en a.

Pour les gros plans, sers-toi de la commande `zoom` des outils (`<outils> zoom hero 620,480,790,610`) : elle met la même zone du héros et de la dernière passe côte à côte, en pixels de `hero.png`. `--passe N` ajoute une passe plus ancienne.

Compare d'abord la silhouette, les vides et les assemblages, puis les reliefs, enfin les détails et les couleurs. Agrandis les zones importantes. Examine surtout l'intérieur des formes dont la silhouette coïncide : c'est là que restent la plupart des erreurs. Une pièce absente d'une face cachée du héros ne prouve rien. Signale ce qui est ambigu ou illisible sans imposer de correction.

## La critique

Commence par le titre `# Critique N de la passe NNN`. Écris les écarts classés par impact visuel. Pour chacun : son numéro dans la liste, la référence et la vue, ce qui est attendu, ce qui est observé, la correction proposée. S'il y a une critique précédente, dis ce qui a progressé et ce qui a régressé. Réponds avec les priorités en quelques lignes.

## La liste des défauts

`rebuild/defauts.md` suit chaque défaut jusqu'au bout, une ligne chacun :

| N° | Priorité | Zone | Attendu | État |
|---|---|---|---|---|
| 1 | 1 | hero 620,480,790,610 | Entrées de nacelles creuses, en trapèze | à corriger |

- **Priorité** : 1 change l'identité de l'objet ou se voit au premier regard, 2 se voit de près, 3 est une finition.
- **Zone** : la vue et le rectangle, écrits comme pour `zoom`.
- **Attendu** : la forme juste, assez précise pour être vérifiée.
- **État** : `à corriger`, `à vérifier`, `écarté : raison` ou `corrigé`. N'écris pas de « | » dans une cellule.

**Première critique**, ou pas encore de liste : crée-la.

**Les suivantes** : garde les numéros et regarde chaque ligne avec `zoom`. Un défaut « à vérifier » devient `corrigé` s'il a disparu, sinon il redevient `à corriger`, avec ce qui manque dans « Attendu ». Toi seul écris `corrigé`. Un défaut « écarté » sans bonne raison redevient `à corriger`. Ajoute les nouveaux défauts à la suite.

**Critique de la livraison** : sois court. Ferme la liste et cherche seulement les régressions ; n'ajoute que des défauts de priorité 1.
