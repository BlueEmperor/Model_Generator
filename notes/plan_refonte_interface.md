# Model Generator V2 · Plan de refonte de l’interface et de la pipeline

**Statut** — Plan de développement. Les cases servent au suivi des travaux à venir. Les comportements non précisés dans les réponses sont des propositions à éprouver dans la démo, notamment la portée des derniers réglages et les règles de validation des vues.

**Objectif** — Pouvoir préparer un objet en quelques secondes, en laisser plusieurs avancer et comprendre immédiatement lequel a besoin de toi. Un utilisateur qui ne fabrique qu’un seul objet doit pouvoir ignorer la file, les variantes et les options avancées.

[Parcours](#1-parcours-de-référence) · [Interface](#2-interface) · [Commandes](#3-commandes-et-automatisation) · [Étapes](#4-les-quatre-étapes) · [Données](#5-projets-et-données) · [Exécution](#6-exécution) · [Livraison](#7-livraison) · [Recette](#8-recette)

## 1. Parcours de référence

### Premier objet

1. Au premier lancement, proposer de créer un projet, d’ouvrir un dossier existant ou de reprendre les objets de `assets/`. Ensuite, rouvrir le dernier projet et la dernière sélection disponibles.
2. Cliquer sur **+ Nouvel objet**, saisir un titre et valider. Afficher immédiatement la pipeline de l’objet enregistré. Aucune génération, requête Drive ou réservation GPU à la création.
3. Dans **Héros 2D**, saisir la description, ajouter éventuellement des références et cliquer sur **Démarrer**. Le modèle et les derniers réglages utilisés sont déjà proposés.
4. Choisir un héros. Après détourage, **Brut 3D** démarre si son interrupteur Auto est actif. Les validations nécessaires restent accessibles même si on navigue ailleurs.
5. Ouvrir le résultat dans **Atelier** ou télécharger le GLB livré depuis la carte finale.

### Plusieurs objets et variantes

Créer « Coffre », « Canon » et « Robot » en collant trois titres. Préparer les descriptions séparément, puis lancer les objets prêts ensemble. Pendant que Coffre attend un choix d’image, Canon continue et Robot peut être modifié. Choisir trois images du Coffre crée un groupe contenant trois variantes. Elles se règlent et se lancent indépendamment. **Suivi** rassemble les décisions et les travaux en cours.

### Décisions de départ

| Sujet | Décision |
|---|---|
| Organisation | Plusieurs projets déplaçables, dossiers facultatifs, variantes regroupées sous un parent. |
| Création | Un ou plusieurs titres, description distincte, brouillons sauvegardés, démarrage volontaire. |
| Génération | Concepts Gemini ou prompt direct Flow, nouvelles séries avec historique des prompts et références. |
| Automatismes | Auto actif par défaut aux étapes 2 à 4. Validation automatique des vues disponible séparément. |
| Réglages | Dernières valeurs utilisées à la création, puis valeurs indépendantes par objet. Suppression des profils. |
| Exécution | File modifiable, attentes humaines non bloquantes, parallélisme limité aux ressources compatibles. |
| Conservation | Corbeille locale, nettoyage Drive distinct, duplication depuis une étape, restauration d’archives. |
| Navigation | Proposition de remplacer Graphe par Suivi et d’étendre Atelier à la comparaison de deux résultats. |

## 2. Interface

### Trois écrans avec un rôle précis

| Écran | Question à laquelle il répond | Contenu visible à l’ouverture |
|---|---|---|
| **Pipeline** | Que faire sur cet objet ? | Titre, progression, quatre cartes, prochaine action. |
| **Suivi** | Qu’est-ce qui a besoin de moi ? | Décisions en attente, calculs actifs et file ordonnée. |
| **Atelier** | Quel résultat garder ou améliorer ? | Résultat sélectionné, référence, navigation entre les passes. |

**Pourquoi Suivi à la place de Graphe ?** Le graphe représente les dix opérations internes d’un seul objet. Avec plusieurs objets, l’information utile devient le prochain choix à faire et ce qui peut avancer pendant ce temps. Garder les détails techniques dans les cartes et la console. Remplacer Graphe quand Suivi couvre ces usages, rediriger les anciens liens `#graphe` et retirer le code devenu inutile.

### Exemple de Pipeline à l’ouverture d’un objet

```text
 Mon projet ▾       Pipeline      Suivi (2)      Atelier                ⚙
───────────────────────────────────────────────────────────────────────────
 + Nouvel objet     Coffre royal                                1/4    ⋯
 Rechercher
                    ✓  01  Héros 2D       [miniature]  4 propositions   ▸
 ▾ Coffres
   Coffre royal     ●  02  Brut 3D         Arrêtée    Auto ●   Reprendre
   Coffre doré  !          Envoi du héros · GPU Colab · Calcul · GLB
                           Réglages  ▸  L4 → A100 · 1024 · Texture 4K
 Canon          ◷
 Robot          ✓      03  Vues de détail                       Auto ●   ▸

                       04  Reconstruction                       Auto ○   ▸
 Corbeille
───────────────────────────────────────────────────────────────────────────
 Console  ▴
```

### Règles pour éviter la surcharge

- [ ] **Une seule action principale par carte active.** Placer les actions secondaires dans `⋯`. Toujours laisser Arrêter visible pendant le calcul. Écarter Recommencer de Reprendre.
- [ ] Ouvrir l’étape utile à la première visite. Replier les étapes terminées et futures avec un résumé. Autoriser l’ouverture d’une autre carte pour préparer la suite. Conserver les choix d’ouverture par objet.
- [ ] Supprimer la colonne de droite, le sélecteur de profils et le récapitulatif avant lancement. Garder les couleurs, les miniatures, les trois thèmes et la console repliée. Chaque thème appartient à un écran : Suivi reprend celui de Graphe.
- [ ] Dans chaque carte, garder les entrées indispensables visibles. Regrouper les autres champs sous **Réglages** et les options rares sous **Avancé** seulement si nécessaire. Afficher les valeurs effectives même lorsqu’elles sont verrouillées.
- [ ] Réserver l’engrenage aux réglages de la machine, aux connexions, aux délais partagés et aux notifications. Ranger l’emplacement et l’export dans le menu du projet. Les opérations de nettoyage restent dans les menus concernés.
- [ ] Éviter les fenêtres qui s’ouvrent toutes seules. Signaler une décision par un libellé et une icône. Ne jamais changer d’objet pendant une saisie. Réserver les confirmations aux actions qui interrompent un travail, remplacent un résultat ou suppriment des données.
- [ ] Garder le focus, le curseur, les défilements et les sélections pendant les mises à jour. Signaler discrètement un enregistrement en cours, rendre les erreurs de sauvegarde persistantes et permettre de réessayer.
- [ ] Sur petit écran, transformer la barre latérale en tiroir, empiler les champs et conserver les actions accessibles. Prévoir clavier, focus visible, contrastes et aides au clic. Aucun état indiqué uniquement par couleur.

### Navigation à gauche

- [ ] Sélecteur de projet et projets récents, **+ Nouvel objet**, recherche par titre, arborescence repliable et corbeille. Panneau réductible pour agrandir les aperçus.
- [ ] Une ligne par objet avec miniature, titre et état compact. Détailler l’étape et le motif d’attente au survol ou au focus. Garder l’ordre stable pendant les calculs.
- [ ] Menu `⋯` pour renommer, ranger, dupliquer, consulter les fichiers et l’historique, déplacer ou supprimer. Distinguer dossiers de classement et groupes de variantes avec galerie.
- [ ] Afficher les actions de lot uniquement en mode sélection. Indiquer combien d’objets sont prêts, incomplets ou déjà en cours avant de mettre les objets prêts en file.
- [ ] Dans la création, **Ajouter un objet** ou un collage multiligne ajoute des lignes. Accepter les virgules dans un titre. Après création, sélectionner le premier objet et rendre les autres immédiatement accessibles. Conserver l’ajout facultatif de références par ligne lors d’une création multiple. Les titres identiques doivent rester distincts.

### Suivi, une liste de travail

- [ ] **À valider** en premier. Chaque ligne affiche projet, objet, miniature, décision attendue et bouton précis, par exemple **Choisir le héros**. Après validation, proposer **Suivant** sans imposer le changement.
- [ ] **En cours** avec étape, opération réelle et action d’arrêt. **En file** avec motif d’attente, priorité, déplacement au clavier ou à la souris et retrait sans suppression des fichiers.
- [ ] Regrouper les échecs avec **Réessayer** et un lien vers la console filtrée. Replier les travaux terminés. Masquer les sections vides et éviter les estimations de temps non mesurées.
- [ ] Filtrer par projet et permettre de voir tous les projets actifs. Le badge du bandeau compte les interventions nécessaires, même hors du projet ouvert. Un clic sur le titre rejoint la bonne carte.
- [ ] Notifications facultatives pour décision, erreur et fin. Regrouper les fins de lot, éviter les doublons après actualisation et demander l’autorisation du navigateur uniquement à l’activation.

### Atelier et comparaison

- [ ] Conserver le mode actuel par défaut, le curseur de comparaison, les références, les critiques, le téléchargement et la reprise depuis une passe avec message.
- [ ] **Comparer** ouvre un deuxième emplacement. Choisir deux passes, variantes ou reconstructions d’agents différents. Afficher d’abord le même angle et la même échelle, avec commandes de caméra liées lorsque les deux modèles sont disponibles. Chaque passe garde son `model.glb`, mais le serveur ne donne aujourd’hui que le modèle livré.
- [ ] Indiquer objet, version, passe, agent et mesures réellement disponibles. Comparer les rendus si un GLB intermédiaire manque. Signaler les références différentes qui rendent deux scores peu comparables.
- [ ] Identifier clairement la cible de **Télécharger**, **Dupliquer** ou **Repartir de cette passe**. Une comparaison seule ne modifie aucun résultat. Charger les médias lourds à la demande.

## 3. Commandes et automatisation

### Comportement des cartes

| État | Action principale | Réglages et comportement |
|---|---|---|
| Brouillon incomplet | Démarrer désactivé | Indiquer le champ manquant à proximité. |
| Prérequis manquant | Démarrer désactivé | Préparer les paramètres et pointer vers le prérequis. |
| Prête | Démarrer | Exécuter ou mettre en file si la ressource est occupée. |
| En file | Retirer de la file | Modifiable jusqu’à la prise en charge. |
| En cours | Arrêter | Confirmer la cible et les conséquences. Verrouiller les valeurs utilisées. |
| À valider | Action attendue | Conserver les choix et permettre de quitter l’écran. Proposer Arrêter seulement si une session reste ouverte, comme pour Drive ou la connexion à Flow. |
| Arrêt en cours | Aucune | Attendre la fin du nettoyage. Bloquer les doubles demandes. |
| Arrêtée | Reprendre | Conserver les résultats valides. Distinguer les champs encore utiles. |
| Échec | Réessayer | Afficher la cause, la correction possible et les détails dans la console. |
| Terminée ou importée | Voir le résultat | Présenter les valeurs utilisées. Proposer Modifier et recommencer dans le menu. |

- [ ] **Reprendre** saute les opérations terminées. Une opération interrompue sans résultat complet peut repartir du début. Expliquer ce qui sera réutilisé.
- [ ] **Recommencer** prépare de nouveaux réglages sans toucher au résultat courant. Avant confirmation, lister les étapes affectées, les fichiers archivés et les relances automatiques prévues. Annuler laisse l’objet intact.
- [ ] **Arrêter** cible l’objet et l’exécution affichés. Conserver l’interruption propre et la libération Colab. Vérifier le résultat de `colab stop`, que `_release()` ignore aujourd’hui dans `services/colab.py`. Si la libération reste incertaine, afficher un avertissement et empêcher une nouvelle réservation conflictuelle. Une requête déjà transmise à Flow peut finir à distance.
- [ ] Déplacer **Reprendre** et **Arrêter**, aujourd’hui à côté du titre de l’objet dans Pipeline et Graphe, vers la carte concernée. L’arrêt de tout un lot reste une action distincte, explicitement nommée et confirmée.

### Auto et validation sont deux décisions différentes

- [ ] L’interrupteur **Auto** appartient à l’étape qui va démarrer. Les étapes 2 à 4 démarrent automatiquement par défaut après succès de la précédente. L’étape 1 se lance manuellement.
- [ ] Enregistrer chaque interrupteur dans l’objet. Le relire lors de la transition, même si on l’a changé pendant l’étape précédente. Si Auto est coupé, laisser la prochaine étape **Prête**. Le réactiver après coup ne lance rien rétroactivement.
- [ ] Un arrêt, une erreur ou un redémarrage du serveur ne valent jamais validation. Après une reprise volontaire réussie, les règles Auto s’appliquent à nouveau.
- [ ] Proposer **Valider automatiquement les vues conformes**, désactivé initialement. Garder le choix artistique du héros, l’orientation et les autorisations externes explicites. Une automatisation future du héros demanderait un critère de choix défini.
- [ ] Conserver les interrupteurs des étapes futures accessibles pendant un calcul. Expliquer le prochain arrêt prévu, par exemple « Après le détourage, Brut 3D démarrera automatiquement ».

## 4. Les quatre étapes

### 01 · Héros 2D

- [ ] Enregistrer titre, description et références séparément. Autoriser les brouillons vides de description. Glisser, prévisualiser, retirer et réordonner les références. Un changement de titre ne change ni le prompt ni les fichiers distants.
- [ ] Garder **Idées avec Gemini** par défaut. Gemini propose des concepts que Flow illustre. En **Prompt direct**, envoyer le texte saisi et les références sans réécriture Gemini. Rendre explicite toute consigne de style ajoutée et permettre de voir le texte réellement envoyé.
- [ ] Placer modèle Flow, nombre de propositions et détourage dans la carte. En direct, préciser que plusieurs propositions correspondent à plusieurs essais du même prompt. Adapter d’abord `services/flow.py`, qui relie chaque image et chaque question de quota à sa demande par le texte du prompt : avec des prompts identiques, une seule image serait gardée et une seule session recevrait le modèle de repli. Lui faire aussi rendre le modèle réellement utilisé, pour le distinguer du modèle demandé.
- [ ] **Nouvelle série** permet de modifier le texte, les références et le nombre d’images. Garder les séries précédentes avec leurs entrées, idées, essais et résultats. Utiliser un identifiant par série et image plutôt qu’un calcul fondé sur un nombre constant de propositions.
- [ ] Une nouvelle série exploratoire ne remplace jamais le héros actif avant confirmation. Permettre de choisir dans plusieurs séries et de créer une variante depuis une ancienne proposition, même après livraison.
- [ ] Proposer **Importer un héros** depuis le menu de création ou de la carte. Vérifier format, transparence et aperçu. Si l’image est déjà détourée, conserver le canal alpha et préparer le fond blanc requis par Flow. Sinon lancer le détourage après validation.

#### Passer d’une galerie à plusieurs objets

1. Un clic sur l’image l’agrandit, une case la sélectionne. Avec une sélection, proposer **Garder ce héros**. Avec plusieurs, afficher **Créer N variantes** et le nombre de calculs potentiels.
2. Préremplir des noms éditables. Reprendre le titre de l’idée si disponible. Présenter les réglages hérités et une option explicite pour mettre les variantes en file après création.
3. Au premier choix multiple, faire de l’objet initial un parent de galerie. Chaque enfant reçoit un identifiant propre, l’image choisie, sa description d’origine, les références nécessaires et une copie de ses réglages. Le parent ne compte pas comme un calcul supplémentaire. Son écran présente la galerie et la liste des enfants, sans les cartes de calcul d’un objet.
4. Si l’objet possède déjà un résultat, le conserver comme enfant avec son historique et son identité technique. Créer le parent autour de lui. Éviter de dupliquer le même enfant par inadvertance et permettre une copie volontaire.
5. Le détourage reste à effectuer pour chaque nouveau héros. Un enfant prêt au détourage ne doit pas régénérer les concepts ou les images. Sans demande de lancement, le laisser prêt. Les étapes suivantes respectent ses interrupteurs.
6. Garantir qu’un enfant reste utilisable après suppression d’un autre ou réorganisation du parent. En cas d’échec de création, présenter les éléments créés et permettre une reprise sans doublon.

### 02 · Brut 3D

- [ ] Regrouper priorité GPU, résolution TRELLIS, texture et faces cibles. Afficher l’opération réelle, le GPU obtenu et une éventuelle réduction de résolution.
- [ ] Avant un nouveau calcul, vérifier si un résultat distant complet correspond exactement à cette exécution. Une reprise peut le récupérer. Un changement de héros ou de paramètres doit créer une nouvelle exécution.
- [ ] Conserver le parcours d’autorisation Drive dans la page, avec délai, réessai et nettoyage de la session en cas d’échec.
- [ ] **Importer un GLB brut** copie et vérifie le fichier, puis affiche un aperçu et les références manquantes. Exiger un héros adapté avant les vues et un héros détouré avant la reconstruction. Ne pas inventer de paramètres TRELLIS pour un import.

### 03 · Vues de détail

- [ ] Regrouper résolution d’argile, seuil de silhouette et validation automatique. Afficher le modèle Flow utilisé pour les vues et sa provenance. Conserver la description liée au héros retenu.
- [ ] Sauvegarder les rendus en attente de confirmation de l’avant, les essais par face, les sélections et les demandes de repeinte. Reprendre une vérification sans relancer les six rendus.
- [ ] En mode manuel, le seuil déclenche une alerte. En automatique, accepter les six vues uniquement si chaque essai retenu existe, possède un score valide et atteint le seuil. À égalité, la vue passe. Appliquer une seule règle, calculée par le serveur sur le score arrondi à trois décimales, et afficher ces trois décimales.
- [ ] Si une vue échoue, présenter les exceptions en premier, garder les autres choix et laisser l’utilisateur accepter ou repeindre. Aucune boucle de régénération payante. Une vue sans essai attend elle aussi une demande : `steps/pick_views.py` la repeint aujourd’hui d’office à la première réponse. Après validation, produire les grilles puis évaluer Auto pour la reconstruction.
- [ ] Expliquer que la silhouette mesure la forme et le cadrage. Une couleur ou un détail erroné peut conserver un bon score.

### 04 · Reconstruction

- [ ] Réunir fournisseur, modèle, effort et limites disponibles. Filtrer les choix compatibles. Montrer les limites sur demande et conserver une interface utilisable si leur lecture échoue.
- [ ] Afficher la dernière passe, son aperçu et les mesures disponibles. Ouvrir les critiques et le rapport à la demande. Maintenir le contrôle Blender final avant livraison.
- [ ] Autoriser une reprise depuis une passe avec consigne facultative. Archiver la suite et ne présenter à l’agent que les fichiers et notes disponibles à la passe choisie. Prévoir **Dupliquer depuis cette passe** pour conserver les deux branches.
- [ ] Proposer l’export dans le dossier choisi. Prévenir les collisions entre titres identiques. Distinguer « Modèle livré, copie impossible » d’un échec de reconstruction et permettre de réessayer la copie seule.

### Aides contextuelles à écrire avec les contrôles

Chaque aide explique l’effet observable, le compromis et le moment où le réglage s’applique. L’icône d’aide reste accessible même si le champ est verrouillé. Réutiliser les mêmes descriptions dans la démo et la page réelle.

| Réglage | Exemple de conseil court |
|---|---|
| Propositions | « 4 produit jusqu’à quatre images pour cette série. Plus d’essais consomment davantage de générations Flow. » |
| Détourage | « Isole le héros avant la 3D. Un modèle plus lourd peut dépasser la mémoire de la carte graphique. » |
| Priorité GPU | « L4 puis A100 indique l’ordre des demandes. Le GPU obtenu dépend des disponibilités. » |
| Résolution TRELLIS | « Une résolution supérieure peut conserver plus de petits volumes et demander davantage de mémoire. » |
| Texture | « Modifie la texture du brut. La reconstruction finale utilise sa propre palette. » |
| Faces cibles | « Vise ce nombre de faces pour le brut. Le nombre de triangles final dépend de la reconstruction. » |
| Rendu argile | « Règle la taille des six rendus de référence produits par Blender. » |
| Seuil silhouette | « À 0,95, une vue à 0,94 est signalée. Si la validation automatique est active, elle attendra ton avis. » |
| Effort | « Une réflexion plus poussée peut prolonger le calcul et consommer davantage de quota. » |

## 5. Projets et données

### Organisation proposée sur disque

```text
Mon projet/
  projet.json                     identité, version du format, dossiers et groupes
  objets/<id_objet>/
    objet.json                    titre, origine, réglages, Auto, attentes et versions
    request.json                  données de génération compatibles avec les étapes
    refs/  series/                références et propositions conservées par série
    hero.png  hero_cut.png        héros actif
    trellis/  views/  rebuild/    résultats courants
    archives/                     anciennes versions restaurables
  corbeille/                      éléments retirés et emplacement d’origine
```

- [ ] **Identité stable.** Utiliser les identifiants du projet et de l’objet dans les commandes, les URL de médias, les journaux et la file. Les dossiers de classement peuvent être logiques. Renommer ou ranger ne doit jamais recréer un calcul. Le nom du dossier sert aujourd’hui de nom d’objet dans la consigne de l’agent, le prompt des vues sans `request.json`, le texte du journal, le GLB exporté et le téléchargement : y montrer le titre, ou la description dans les prompts, et garder l’identifiant pour relier les données. Détecter un projet copié avec le même identifiant et proposer de le rattacher ou de le cloner avec de nouveaux identifiants.
- [ ] **Sources de vérité.** Les fichiers complets prouvent les résultats. Les métadonnées décrivent les intentions, les choix et les réglages. Définir un propriétaire par champ et générer les entrées de calcul depuis cet état. Écrire par fichier temporaire puis remplacement. Prévoir une version du format et un contrôle de cohérence après interruption.
- [ ] **Brouillons.** Remplacer la déduction actuelle « absence de request.json = héros importé » par une détection explicite du héros ou du brouillon. Une racine vide ou un dossier ordinaire ne doit pas devenir un objet terminé.
- [ ] **Réglages.** Garder les programmes, profils Chrome et délais sur la machine. À chaque départ effectif d’étape, retenir sur cette machine les dernières valeurs choisies pour cette étape, tous projets confondus. Ce périmètre est proposé pour retrouver ses habitudes dans un nouveau projet. À la création, copier ces valeurs ou les valeurs initiales si aucune n’existe. Exclure titres, prompts, références, chemins et secrets. Auto 2–4 commence activé. Une duplication hérite des réglages de la source.
- [ ] **Traçabilité.** Distinguer valeurs préparées, valeurs figées au départ et valeurs réellement appliquées. Changer les valeurs par défaut ailleurs ne modifie aucun objet existant. Les résultats anciens sans historique fiable portent la mention « Non renseigné ».
- [ ] **Projet et export.** Le dossier du projet contient tout le travail. La copie facultative du GLB peut aller ailleurs. Proposer un sélecteur de dossier côté application locale et la saisie d’un chemin. Vérifier écriture, espace disponible, collisions, chemins imbriqués et liens sortant du dossier autorisé.
- [ ] **Déplacement.** Utiliser des chemins relatifs dans le projet. Si le projet est actif, proposer d’attendre ou d’arrêter proprement. Suspendre ses départs pendant le transfert. Copier vers un emplacement temporaire si nécessaire, vérifier les fichiers, ouvrir la nouvelle racine, puis offrir le retrait de l’ancienne. En cas d’échec, garder la source exploitable. Un dossier déplacé manuellement peut être retrouvé via **Ouvrir**.
- [ ] **Sandbox.** Recalculer les chemins depuis la racine ouverte. Préserver la liste de lecture de `steps/rebuild.py` et limiter l’écriture du projet à `rebuild/`. Mettre entre guillemets les chemins des commandes données à l’agent (`PROMPT` dans `steps/rebuild.py`), qu’un espace coupe aujourd’hui en deux. Tester les chemins avec espaces, les liens symboliques, les contrôles Blender et les trois agents. Ne jamais exposer le projet entier, les historiques futurs ou les objets voisins.
- [ ] **Migration.** Inventorier `assets/` sans écriture, prévisualiser les objets détectés et convertir sur copie. Conserver références, séries récupérables, héros déposés manuellement, passes, archives et fichiers inconnus. Préserver l’ancien nom distant comme information de migration. Ne jamais rattacher un ancien résultat Drive ambigu par son seul nom. Vérifier puis proposer la bascule. Permettre un retour à la source intacte.

### Drive, suppression et restauration

- [ ] Garder le contrat à un niveau de dossier du notebook en utilisant une clé distante opaque et unique par projet, objet et génération du brut. Employer la même clé dans `inbox`, `outbox`, `asset_slug` et `ONLY_ASSETS`. Vérifier le contrat avec le notebook et refuser un résultat obsolète ou incomplet.
- [ ] **Mettre à la corbeille** retire les tâches en attente après confirmation et exige la fin d’un calcul actif. Pour un parent, proposer de conserver les enfants ou de retirer tout le groupe avec décompte. Restaurer au bon emplacement sans relancer.
- [ ] **Nettoyer sur Drive** reste un bouton séparé. Afficher les éléments distants identifiés et demander confirmation. Exclure les éléments partagés, ambigus ou actifs. Conserver les identifiants nécessaires après suppression locale. En cas d’échec distant, indiquer ce qui reste et proposer un nouvel essai.
- [ ] **Stockage** calcule à la demande la taille des résultats, archives et éléments à la corbeille. Présenter l’espace récupérable et les conséquences avant purge définitive. Ne jamais nettoyer automatiquement les versions utilisées par une variante.
- [ ] **Historique** montre chaque reprise, son motif, ses réglages et ses résultats. Restaurer un ensemble cohérent en archivant d’abord l’état remplacé. Ne jamais associer le brut d’un héros aux vues d’un autre.
- [ ] **Dupliquer depuis une étape** copie uniquement les entrées complètes nécessaires avant cette étape, sans travaux actifs, question ouverte ou clé Drive réutilisable. On peut ainsi repartir à Reconstruction avec les mêmes vues pour comparer deux agents. Vérifier l’espace avant copie et isoler les fichiers modifiables.

## 6. Exécution

### Passer du travail unique à une file locale

Le serveur possède actuellement un seul `Job`, `pipeline.run()` parcourt dix opérations pour tout le lot et `link.ask()` bloque le processus jusqu’à la réponse. Les quatre cartes ne suffisent donc pas à garantir l’indépendance des objets. Conserver les dix opérations internes et ajouter les points de décision nécessaires entre elles.

- [ ] Donner à chaque travail une cible stable, une étape, une opération, une priorité, un identifiant d’exécution et une version des entrées. Empêcher deux écritures concurrentes sur le même objet. Ignorer les réponses tardives, doubles clics et résultats d’exécutions remplacées.
- [ ] Passer des réglages propres au travail au processus de calcul. Éviter la mutation partagée de `config` pour changer d’objet. Revalider les prérequis, les réglages et la disponibilité de la ressource au départ.
- [ ] À chaque fin d’opération, enregistrer le résultat, libérer les ressources devenues inutiles et décider de la suite. Respecter Auto à la frontière des quatre cartes. Garder les validations internes distinctes des changements d’étape.
- [ ] Transformer les choix du héros, de l’avant et des vues en attentes sauvegardées par objet. Rendre la main à la file et reprendre à la réponse sans refaire le calcul précédent. Permettre plusieurs questions simultanées. Pour Drive, maintenir uniquement la session indispensable et son délai maximal. La connexion Google de Flow bloque aussi la pipeline, jusqu’à 5 min : l’afficher dans **À valider**, ne retenir que les travaux qui utilisent Flow et laisser avancer les autres.
- [ ] Commencer par une file séquentielle. Choisir le premier travail compatible avec les ressources disponibles. Une erreur ou une question sur A ne doit pas empêcher B de progresser. Une priorité modifiée agit sur les prochains départs.
- [ ] Persister les demandes, interventions et événements utiles avec un journal borné. Fermer l’onglet laisse le serveur travailler. Après redémarrage du serveur, vérifier les résultats et sessions, présenter la file récupérée et attendre **Reprendre la file**. Ne jamais relouer un GPU sur une simple actualisation.
- [ ] À la fermeture du serveur, arrêter les processus suivis, rendre les GPU et signaler toute session incertaine. Ne jamais afficher « Arrêtée » avant la confirmation du nettoyage ou l’affichage explicite du problème.

### Concurrence et lots

Fait le 2026-12-22, avec d'autres limites que ce tableau : celles de `PARALLEL` (`config.py`) font foi.

| Ressource | Politique initiale |
|---|---|
| Flow | Une seule opération pilote le profil Chrome dédié. Conserver les images parallèles dans cette opération. |
| Colab | Une seule session à la fois. Conserver la possibilité de regrouper les bruts prêts et compatibles. |
| GPU local | Sérialiser les détourages et calculs locaux qui se disputent la mémoire. |
| Blender et agents | Limiter initialement à une reconstruction à la fois. Compter aussi ses contrôles Blender et protéger les connexions partagées. |

- [ ] Après les tests séquentiels, autoriser progressivement les combinaisons indépendantes, par exemple Flow pour A pendant un calcul Colab pour B. Vérifier la stabilité avant d’élargir. Aucun réglage de concurrence nécessaire dans le parcours courant.
- [ ] Préserver les économies d’un lot Colab seulement si les réglages, les autorisations et le contrôle d’arrêt sont compatibles. Commencer par des travaux séparés si nécessaire. Pour un lot partagé, retirer un objet avant son départ ou ignorer sa suite s’il est déjà envoyé. Indiquer clairement si son calcul distant continue. Seul **Arrêter la session** avec la liste des objets affectés peut interrompre les voisins.
- [ ] Éviter que l’interface affiche « En cours » pour tous les membres d’un lot. Montrer pour chacun son état réel, y compris « Attend le GPU », « À valider » et « Retiré de la file ».

### Carte des changements dans le dépôt

| Zone | Travaux prévus |
|---|---|
| `config.py`, `settings.py`, `state.py` | Séparer machine, dernières valeurs et paramètres des objets. Versionner les métadonnées et résoudre les chemins. |
| `server.py`, `snapshot.py` | Séparer création et lancement, exposer les projets, états, commandes ciblées et résumés de file. Valider chaque action côté serveur. |
| `pipeline.py`, `link.py` | Exécuter jusqu’au prochain point d’arrêt, communiquer les identifiants, gérer les réponses différées et les reprises. |
| `steps/ideas.py`, `heroes.py`, `pick.py`, `cutout.py` | Prompt direct, séries indépendantes, sélection multiple et images importées. |
| `services/flow.py` | Distinguer des demandes au prompt identique, pour les images comme pour les questions de quota. Rendre le modèle utilisé. Signaler l’attente de connexion par objet. |
| `steps/trellis.py`, `services/colab.py`, `colab/colab_trellis2.ipynb` | Vérifier les clés distantes, les lots, la reprise et la libération de session. Modifier le notebook seulement si le contrat évolue. |
| `steps/clay.py`, `views.py`, `pick_views.py`, `grid.py` | Dissocier calcul et validation, enregistrer les essais, appliquer le seuil et gérer les imports. |
| `steps/rebuild.py`, `services/sandbox.py`, `check.py` | Vérifier l’isolation, les chemins déplacés, les exports, la reprise et la duplication de passes. |
| `interface/app.js`, `generation.js`, `controls.js`, `style.css` | Panneau de gauche, cartes, états, formulaires, aides, clavier et affichage étroit. |
| `interface/live.js`, `demo.js`, `data.js` | Même contrat pour le serveur et les scénarios simulés. Préserver la saisie lors du rafraîchissement. |
| `interface/graph.js`, `index.html`, `demo.html`, `viewer-source.js` | Remplacer Graphe par Suivi, ajouter la comparaison dans Atelier. Donner accès à la caméra dans `viewer-source.js`, puis recompiler `vendor/viewer.js`, pour lier les deux vues. Retirer de `controls.js` l’usage de `nodes` avant de supprimer `graph.js`. |

**Limiter la taille du projet.** Garder le serveur Python local, les modules d’étape existants et la page sans nouveau framework. Isoler la gestion des projets et la file dans des modules dédiés à mesure qu’elles grandissent. Centraliser les états, les descriptions des paramètres et les règles de disponibilité. Ne pas dupliquer ces règles entre la démo, le navigateur et le serveur. Charger les résumés de liste séparément des détails de l’objet et des médias lourds. Éviter de parcourir toutes les archives à chaque seconde.

## 7. Livraison

Chaque lot doit aboutir à un parcours utilisable et testable. Les fonctionnalités avancées ne doivent pas retarder la correction des commandes de base. Les numéros ci-dessous indiquent un ordre de travail, sans engagement de durée.

### Où on en est (2026-12-22)

- **Lot 0 fait**, sur la branche `refonte-interface`. Le style est d’Astra. Le reprendre tel quel : mêmes composants, même CSS. Lire `interface/README.md` avant de toucher à la page.
- **Lot 1 fait** : `projects.py`, `migrate.py`, réglages par objet, clés Drive. Le fonctionnement est dans `notes/avancement.md`.
- **Lot 2 fait** : la vraie page pilote le serveur, Auto est respecté. Le fonctionnement est dans `notes/avancement.md`.
- **Lot 3 fait** : `jobs.py`, questions et échecs gardés dans `objet.json`, Suivi branché. Le fonctionnement est dans `notes/avancement.md`.
- **Lot 4 fait** : séries, prompt direct, variantes, imports, validation automatique des vues, duplication depuis une étape. Le fonctionnement est dans `notes/avancement.md`. Il reste à l'essayer avec les vrais outils.
- **Lot 6 commencé** : une limite par outil (`TOOLS`, `PARALLEL`), voir `notes/avancement.md`. Restent les lots Colab à plusieurs objets, Flow et l'agent à 3 après essai réel, et la récupération après panne.
- **Prochain : lot 5.** Corbeille, nettoyage Drive, stockage, restauration, duplication depuis une passe, comparaison de deux objets. Lire d'abord les « Points ouverts » de `notes/avancement.md`.
- **Contrat** : la forme des données est dans `interface/data.js`, chaque action et son contenu dans `replies` de `interface/demo.js`. Le serveur les suit déjà pour `select`, `project`, `open`, `create`, `edit`, `settings`, `machine`, `auto`, `start`, `stop`, `resume`, `rerun`, `restart`, `duplicate` (depuis une étape), `hero`, `series`, `abandon`, `variants`, `importHero`, `importRaw`, `drive`, `front`, `views`, `enqueue`, `move`, `dequeue` et `continue`. Il vérifie `project`, `asset` et `run`.
- **Écarts à connaître pour la suite** :
  - `data.assets` ne contient que des résumés, sauf pour l'objet affiché, dont `live.js` remet le détail dans la liste. Comparer deux objets (lot 5) demandera un second détail au serveur.
  - Aucun ordre ne touche au travail d'un autre objet : le nouveau attend dans la file si son outil est occupé.
  - `trash` et `duplicate` depuis une passe n'existent pas encore côté serveur. Leurs boutons sont cachés par `LATER` (`interface/live.js`).
  - Le modèle et le nombre d'images sont figés au premier départ : après un arrêt, la page les montre verrouillés. « Modifier et recommencer » les change.
- **Déjà fait dans la démo, à brancher seulement** : caméras liées dans le visualiseur.
- **Images** : la démo prête les rendus du Robot guerrier aux autres objets. Le serveur donne à chaque objet ses propres adresses (`media`), vérifié avec deux objets.
- Les cases de ce plan ne sont pas cochées une par une : l'état des lots est ici.
- Ne pas lancer Flow, Colab ou un agent sans l’accord de l’utilisateur : ils consomment ses quotas. Ne jamais modifier `assets/` : la migration travaille sur une copie.

| Lot | À réaliser | Condition pour passer à la suite |
|---|---|---|
| **0 · Valider la navigation** | Dans la démo, montrer un projet vide, Coffre arrêté, une galerie, une erreur et plusieurs objets actifs. Essayer les cartes et le panneau sur écran étroit. | On trouve immédiatement comment créer, reprendre et arrêter. Les options rares restent fermées. |
| **1 · Projets et sauvegarde** | Identifiants, ouverture et création de projets, dossiers, réglages indépendants, brouillons, migration sur copie, chemins et clés Drive. | Ouvrir deux projets contenant « Coffre », déplacer une copie puis retrouver les bons résultats. Les originaux restent intacts. |
| **2 · Pipeline utilisable** | Création simple et multiple, panneau gauche, quatre cartes, paramètres et aides, commandes ciblées, exécution par étape et Auto. Conserver provisoirement une seule exécution. | Préparer, fermer, rouvrir, exécuter puis arrêter et reprendre un objet sans modifier les autres. |
| **3 · File et Suivi** | Attentes persistantes, priorités, reprise de file, erreurs isolées, notifications, remplacement de Graphe. | A attend son héros pendant que B avance. Une réponse tardive ne s’applique jamais à B. |
| **4 · Génération et variantes** | Prompt direct, historique des séries, sélection multiple, parent, import image et GLB, validation des vues, duplication par étape. | Créer trois variantes, partager les résultats utiles sans dépendance fragile et traiter automatiquement les vues conformes. |
| **5 · Gestion et comparaison** | Corbeille, nettoyage Drive distinct, stockage, restauration, duplication de passe, Atelier à deux résultats et export. | Comparer deux agents, restaurer une version et retirer une variante sans endommager les autres. |
| **6 · Exécutions simultanées** | Verrous de ressources, recouvrement des tâches compatibles, lots Colab maîtrisés, récupération après panne et essais réels. | Aucun lancement en double, aucun conflit de profil, aucune session oubliée lors des scénarios vérifiés. |

**Critère ergonomique à chaque livraison** — Si une fonction ne concerne qu’un lot, une comparaison ou une opération de maintenance, elle ne doit pas ajouter de commande permanente à la carte d’un objet simple. Rejouer le parcours « Premier objet » après chaque lot.

À chaque lot, compléter les tests associés, mettre la démo à jour et retirer les anciens parcours devenus inutiles. Actualiser `interface/README.md`, `PIPELINE_EXPLIQUE.md`, `notes/avancement.md` et `notes/decisions.md` au moment de la livraison. Signaler notamment le remplacement de l’ancienne décision excluant la validation automatique et l’évolution du traitement par lot.

## 8. Recette

### Vérifications prioritaires

- [ ] **Première utilisation** — Sur 1280 × 720, le bouton principal, la progression et le prochain choix sont identifiables sans ouvrir la console. Sur petit écran, aucune commande essentielle ne sort du cadre. Vérifier les trois écrans, chacun avec son thème, et la navigation au clavier.
- [ ] **Saisie** — Taper une description, changer rapidement d’objet, revenir et actualiser la page. Ni mélange ni perte de texte ou de références. Tester une erreur d’écriture et deux onglets.
- [ ] **Lot** — Créer dix titres dont deux identiques, en préparer trois, puis démarrer les trois prêts. Aucun brouillon ne déclenche Flow. Réordonner la file et retirer un travail.
- [ ] **Réglages** — Préparer deux agents différents. Modifier la prochaine étape pendant le calcul courant. Vérifier les valeurs réellement utilisées et celles héritées par un nouvel objet.
- [ ] **Auto** — Couper Auto pendant le détourage, vérifier l’arrêt avant Colab, réactiver sans départ rétroactif puis démarrer manuellement. Tester arrêt, erreur, validation et redémarrage du serveur.
- [ ] **Sélections** — Générer deux séries de tailles différentes avec des descriptions différentes. Sélectionner des images des deux séries. Vérifier la bonne description à l’étape 3 et l’indépendance des variantes après suppression ou changement du parent.
- [ ] **Seuil** — Tester six vues conformes, une à la limite, une en dessous, une manquante et une sans score. Vérifier les modes manuel et automatique et l’absence de repeinte non demandée.
- [ ] **Imports et migration** — Tester un héros opaque, un héros détouré, un GLB invalide, un GLB sans références, un ancien objet terminé et un ancien dossier contenant uniquement un héros détouré et son brut.
- [ ] **Déplacement** — Déplacer un projet avec espaces et accents, simuler un manque de place et rouvrir après déplacement manuel. Vérifier l’isolation des agents et l’impossibilité de lire un voisin ou une passe future.
- [ ] **Reprise et archives** — Interrompre entre deux écritures. Restaurer un ancien résultat complet, dupliquer depuis une passe, comparer et exporter la bonne version. Un GLB déjà livré reste accessible si l’export échoue.
- [ ] **Drive** — Simuler deux projets homonymes, un ancien résultat, le retour tardif d’un calcul annulé et une panne réseau en cours de nettoyage. Aucune suppression distante implicite.
- [ ] **Charge** — Essayer une bibliothèque simulée de 100 objets avec plusieurs attentes. Vérifier que la recherche, la saisie et le changement d’objet restent fluides sans chargement de tous les modèles.
- [ ] **Arrêt** — Tester avant, pendant et après l’allocation GPU, pendant l’accord Drive, un calcul Colab, une opération Flow et une reconstruction. Fermer le serveur puis vérifier le sort de chaque processus et de la session distante.

### Moyens de vérification

Étendre `tests/test_interface.py` pour la démo et `tests/test_serveur.py` pour les échanges avec une fausse pipeline. Compléter les tests d’étapes et `tests/test_colab.py`. Ajouter des tests ciblés pour les projets, les migrations et la file avec dossiers temporaires, services simulés et pannes provoquées. Garder les essais nécessitant des quotas ou du GPU distincts de la suite courante.

Avant de considérer la refonte livrée, réaliser un parcours réel complet sur un projet d’essai, puis un second avec deux objets, une validation différée et un arrêt Colab contrôlé. Vérifier la libération effective de la session et la correspondance entre le modèle contrôlé, la version affichée et le fichier exporté.
