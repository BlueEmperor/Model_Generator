'use strict'
const data = {
  // Copie de AGENT_MODELS (config.py) : { fournisseur: { modèle: [nom, niveaux de réflexion] } }
  agents: {
    ChatGPT: {
      'gpt-6.3-astra': ['GPT-6.3 Astra', ['low', 'medium', 'high', 'xhigh', 'max', 'ultra', 'persistent']],
      'gpt-6.2-astra': ['GPT-6.2 Astra', ['low', 'medium', 'high', 'xhigh', 'max', 'ultra']],
      'gpt-6.2-sol': ['GPT-6.2 Sol', ['low', 'medium', 'high', 'xhigh', 'max', 'ultra']],
      'gpt-6.1-terra': ['GPT-6.1 Terra', ['low', 'medium', 'high', 'xhigh', 'max', 'ultra']],
      'gpt-6.1-sol': ['GPT-6.1 Sol', ['low', 'medium', 'high', 'xhigh', 'max', 'ultra']],
      'gpt-6-astra': ['GPT-6 Astra', ['low', 'medium', 'high', 'xhigh', 'max', 'ultra']],
      'gpt-6-sol': ['GPT-6 Sol', ['low', 'medium', 'high', 'xhigh', 'max', 'ultra']],
      'gpt-6-luna': ['GPT-6 Luna', ['low', 'medium', 'high', 'xhigh', 'max']],
      'gpt-5.6-luna': ['GPT-5.6 Luna', ['low', 'medium', 'high', 'xhigh', 'max']],
    },
    Claude: {
      'claude-opus-5-6': ['Opus 5.6', ['low', 'medium', 'high', 'xhigh', 'max']],
      'claude-opus-5-5': ['Opus 5.5', ['low', 'medium', 'high', 'xhigh', 'max']],
      'claude-sonnet-5-6': ['Sonnet 5.6', ['low', 'medium', 'high', 'xhigh', 'max']],
      'claude-haiku-5-5': ['Haiku 5.5', ['low', 'medium', 'high', 'xhigh', 'max']],
      'claude-fable-5-2': ['Fable 5.2', ['low', 'medium', 'high', 'xhigh', 'max']],
    },
    Gemini: {
      'gemini-4-neon': ['Gemini Neon', ['low', 'medium', 'high', 'xhigh']],
      'gemini-4-carbon': ['Gemini Carbon', ['low', 'medium', 'high']],
      'gemini-helium': ['Gemini Helium', ['low', 'medium', 'high', 'xhigh']],
      'gemini-4-hydrogen': ['Gemini Hydrogen', ['low', 'medium', 'high', 'xhigh']],
    },
  },
  // Le message que Flow reçoit autour du texte, copie de `message` (services/flow.py). Avec des images jointes, il les annonce aussi.
  envelope: 'Request {n} of {count}. Generate exactly 1 image now with the prompt below, verbatim: do not rewrite, shorten or extend it, and do not ask questions.\n\n{text}',
  machine: {blender: 'blender',
    agy: 'agy',
    chrome: 'google-chrome',
    port: 9222,
    profile: '~/.chrome-flow-profile',
    retry: 10,
    wait: 7200,
    notifications: false, // la démo n’en envoie pas et ne demande rien au navigateur
  },
  // Projets ouverts. id stable, name affiché, path et output simulés, folders = dossiers logiques.
  // missing vrai si le dossier a disparu : le projet reste listé, à rouvrir à sa nouvelle place.
  projects: [],
  project: '', // id du projet affiché
  // Objets de tous les projets, dans l’ordre de la bibliothèque (forme ci-dessous). Le serveur n’y met que l’essentiel :
  // le reste (description, références, héros, vues, passes, événements, réglages) n’est envoyé que pour `asset`.
  assets: [],
  asset: null, // objet sélectionné, ou null si le projet est vide
  queue: [], // slugs des objets en file, par ordre de priorité, sans ceux qui calculent
  paused: false, // vrai si la file attend « Reprendre la file » : après un redémarrage, ou pour Colab seul si un GPU est peut-être resté loué
  held: null, // le message à montrer tant qu’un GPU est peut-être resté loué : « Reprendre la file » dit que c’est vérifié
  limits: {}, // par fournisseur, windows = [{ name, used (%), reset (secondes Unix) }] ou null
}

// Exemple d’objet complet. Les scénarios retirent les résultats pas encore disponibles.
const EXAMPLE = {
  slug: 'robot', // identifiant stable, unique même entre projets, indépendant du titre
  name: 'Robot guerrier',
  project: 'forge', // id du projet propriétaire
  folder: '', // nom du dossier facultatif
  parent: null, // slug du groupe de variantes, ou null
  group: false, // parent de galerie : seulement l’étape 01, avec ses deux premières tâches
  trashed: false, // dans la corbeille du projet : masqué partout ailleurs
  thumb: 'p2', // clé de miniature locale, null si absente
  missing: [], // clés des images indisponibles pour cet objet
  media: {}, // adresse des images importées, par clé ; les autres sont dans media/
  description: 'Un robot de combat jaune ocre, avec de longues jambes et deux canons latéraux.', // indépendante du titre
  references: [], // images dans l’ordre du prompt, chacune avec name et url locale
  version: 1, // numéro de version des résultats
  auto: [false, true, true, true], // lancement à la fin de l’étape précédente
  // heroes[].number identifie une proposition, image sa clé média, series sa série. model est le modèle réellement utilisé,
  // sent le message envoyé à Flow ; null s’ils ne sont pas connus.
  // Séries avec id, description, references, count, mode et model d’origine : description est null si elle n’a pas été gardée. Un héros importé a sa propre série :
  // mode import, file = { name, url }, cut = vrai si l’image était déjà détourée. byHand : déposé dans le dossier, impossible à refaire.
  series: [],
  // run.id identifie l’exécution à cibler. run.front est l’orientation validée.
  // steps[].status = draft, blocked, ready, queued, running, waiting, stopping, stopped, error ou done.
  // finished indexe aussi l’opération active dans tasks. reason décrit l’attente dans la file.
  // Ce qui a servi à fabriquer ce qui est affiché. Les réglages, eux, ne concernent que le prochain lancement.
  run: {
    id: 1, front: null,
    raw: null, // { name, url } du GLB importé, null si le brut vient de TRELLIS
    hero: 2, // null tant qu'il n'est pas choisi
    extra: false, // vrai pendant qu’une série demandée en plus se dessine : le héros et la suite ne changent pas
    reference: null, // empreinte du héros : la même pour deux objets faits d’après la même image
    imageModel: 'Nano Banana 3', // demandé pour la série du héros ; null s’il est importé
    agent: 'ChatGPT',
    pass: 7, // 0 avant la première ; ici la passe livrée ; la 008 n'est que le contrôle final
    model: true, // rebuild/model.glb existe
    exported: null, // faux si sa copie manque dans le dossier de sortie du projet, null s’il n’y a rien à copier
    gpu: 'L4',
    started: Date.now() / 1000 - 2211, // en secondes ; null si l'objet n'est pas du dernier lancement
    ended: null,
  },
  // Étape non terminée : `finished` = nombre de tâches faites, `question` = une clé de QUESTIONS si elle attend,
  // `message` = ce qui s'est passé si elle est en erreur, `url` = le lien Google de la question drive.
  steps: [
    {
      name: 'Héros 2D',
      status: 'done',
      time: '02:18',
      summary: '8 propositions · BiRefNet',
      badge: '8 propositions',
      tasks: ['Idées', 'Images Flow', 'Choix du héros', 'Détourage'],
    },
    {
      name: 'Brut 3D',
      status: 'done',
      time: '08:30',
      summary: 'TRELLIS.2 · Texture 4K',
      badge: 'Texture 4K',
      tasks: ['Envoi du héros', 'GPU Colab', 'Accès à Drive', 'TRELLIS.2', 'Récupération du GLB'],
    },
    {
      name: 'Vues de détail',
      status: 'done',
      time: '01:17',
      summary: '6 vues validées · Blender + Flow',
      badge: '6 / 6',
      tasks: ['Rendus argile', 'Avant de l’objet', 'Peinture Flow', 'Choix des vues', 'Grilles'],
    },
    {
      name: 'Reconstruction',
      status: 'running',
      finished: 5,
      time: '',
      summary: 'Passe 007',
      tasks: ['Première passe', 'Première critique', 'Seconde critique', 'Dernière critique', 'Rapport de l’agent', 'Contrôle final'],
    },
  ],
  // Les numéros peuvent se suivre avec des trous : Flow oublie parfois une image.
  heroes: [
    { number: 1, name: 'Tour de siège' },
    { number: 2, name: 'Éclaireur Mantis' },
    { number: 3, name: 'Garde de porcelaine' },
    { number: 4, name: 'Colosse des abysses' },
    { number: 5, name: 'Bélier cuirassé' },
    { number: 6, name: 'Duelliste solaire' },
    { number: 7, name: 'Golem de forge' },
    { number: 8, name: 'Hussard aérien' },
  ],
  // `image` : la vue à montrer. Un essai par peinture de Flow. `score` : part commune avec la silhouette du rendu argile. `kept` : l'essai retenu tant que le choix est en cours.
  views: [
    { id: 'front', image: 'front', kept: 0, attempts: [{ image: 'front', score: 0.989 }] },
    { id: 'back', image: 'back', kept: 0, attempts: [{ image: 'back', score: 0.99 }] },
    { id: 'left', image: 'left', kept: 0, attempts: [{ image: 'left', score: 0.99 }] },
    { id: 'right', image: 'right', kept: 0, attempts: [{ image: 'right', score: 0.984 }] },
    { id: 'top', image: 'top', kept: 0, attempts: [{ image: 'top', score: 0.98 }] },
    { id: 'bottom', image: 'bottom', kept: 0, attempts: [{ image: 'bottom', score: 0.971 }] },
  ],
  // `score` : recouvrement de la silhouette du héros, en %. `open` : pièces non étanches.
  passes: [
    { score: 66.2, triangles: 120, open: 0 },
    { score: 87.7, triangles: 8032, open: 0 },
    { score: 91, triangles: 29524, open: 0 },
    { score: 92.7, triangles: 36832, open: 0 },
    { score: 92.6, triangles: 81448, open: 0 },
    { score: 92.6, triangles: 86932, open: 0 },
    { score: 92.7, triangles: 76356, open: 0 },
    { score: 92.7, triangles: 76356, open: 0 },
  ],
  // `pass` : la passe jugée, null si la critique ne la nomme pas.
  critiques: [
    { number: 1, pass: 3, text: 'La posture et la flexion des jambes sont fidèles. Dégager l’espace sous les tambours, creuser le viseur et séparer les doigts.' },
    { number: 2, pass: 5, text: 'Les supports ont été allégés. Rétablir les axes des talons, corriger la pointe sous la mâchoire et resserrer le pied éloigné.' },
    { number: 3, pass: 7, text: 'Les talons et la mâchoire sont justes. Il reste à affiner le pied éloigné et les rivets du torse.' },
  ],
  // La liste suivie dans rebuild/defauts.md, vide si l'agent n'en tient pas. `priority` : 1 change l'identité de l'objet. `zone` : l'endroit du héros ou d'une vue.
  defects: [
    { number: 1, priority: 1, zone: 'hero 420,610,560,760', expected: 'Espace dégagé sous les tambours', state: 'corrigé', open: false },
    { number: 2, priority: 1, zone: 'hero 480,120,600,210', expected: 'Viseur creux, en retrait du casque', state: 'corrigé', open: false },
    { number: 3, priority: 2, zone: 'hero 700,820,860,960', expected: 'Pied éloigné resserré, dans l’axe du talon', state: 'à vérifier', open: true },
    { number: 4, priority: 2, zone: 'left 40,60,200,220', expected: 'Six rivets par plaque', state: 'écarté : inventé par Flow, absent du héros', open: false },
    { number: 5, priority: 3, zone: 'hero 450,300,620,420', expected: 'Rivets du torse plus petits', state: 'à corriger', open: true },
  ],
  report: 'Les 814 pièces sont étanches. Les écarts restants concernent les contours des bras et des pieds.',
  // Du plus récent au plus ancien. `level` : 'warning' ou 'error'.
  events: [
    { time: '14:36:51', text: 'Vérification du GLB', tool: 'Blender' },
    { time: '14:36:45', text: 'Dernière critique reçue', tool: 'Reconstruction' },
    { time: '14:36:34', text: 'Passe 007 enregistrée', tool: 'Reconstruction' },
    { time: '14:35:12', text: '814 pièces étanches', tool: 'Blender' },
    { time: '14:32:48', text: 'Seconde critique reçue', tool: 'Reconstruction' },
    { time: '14:28:04', text: 'Ajout des matériaux', tool: 'Reconstruction' },
    { time: '14:12:05', text: 'Reconstruction lancée', tool: 'Reconstruction' },
    { time: '14:11:58', text: 'Six vues validées', tool: 'Flow' },
    { time: '14:10:56', text: 'Repli sur Nano Banana 2.1', tool: 'Flow', level: 'warning' },
    { time: '14:10:48', text: 'Brut téléchargé', tool: 'Colab' },
    { time: '14:02:18', text: 'GPU L4 attribué', tool: 'Colab' },
    { time: '14:02:14', text: 'Héros 02 sélectionné', tool: 'Flow' },
    { time: '14:00:00', text: 'Création de huit idées', tool: 'Gemini' },
  ],
  // `used` : mêmes champs, ceux qui ont servi aux résultats. Un champ absent n’est pas connu. La démo s’en passe.
  settings: {
    mode: 'ideas', // ideas pour Gemini ou direct pour le texte sans réécriture
    autoViews: false, // accepter les six vues conformes sans intervention
    model: 'Nano Banana 3',
    count: 8,
    cut: 'birefnet-general-lite',
    where: 'colab', // ou local : cette machine, sans gpu, texture ni faces
    raw: 'TRELLIS.2', // ou Pixal3D, seulement sur cette machine
    gpu: 'L4 → A100',
    texture: '4096',
    faces: 1000000,
    clay: '2048',
    iou: 0.95,
    agent: 'ChatGPT',
    agentModel: 'gpt-6.3-astra',
    effort: 'high',
    quality: '1024_cascade',
  },
}
