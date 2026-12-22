'use strict'
// Démonstration, d'après assets/robot_guerrier/. Une fois l'interface branchée, le serveur enverra cette même forme.
const data = {
  asset: { slug: 'robot_guerrier', name: 'Robot guerrier' },
  // Ce qui a servi à fabriquer ce qui est affiché. Les réglages, eux, ne concernent que le prochain lancement.
  run: {
    hero: 2, // null tant qu'il n'est pas choisi
    imageModel: 'Nano Banana 3',
    agent: 'Codex',
    pass: 7, // 0 avant la première ; ici la passe livrée ; la 008 n'est que le contrôle final
    model: true, // rebuild/model.glb existe
    gpu: 'L4',
    units: '0,43 CU',
    elapsed: '36:51',
  },
  // `status` : todo, running, waiting (attend l'utilisateur), stopped, error ou done.
  // Étape non terminée : `finished` = nombre de tâches faites, `question` = une clé de QUESTIONS si elle attend,
  // `message` = ce qui s'est passé si elle est en erreur.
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
    { name: 'Reconstruction', status: 'running', time: '24:46' },
  ],
  // `until` : la passe à partir de laquelle la tâche est terminée. Le contrôle final n'en a pas.
  rebuildTasks: [
    { name: 'Silhouette', until: 2 },
    { name: 'Formes secondaires', until: 3 },
    { name: 'Détails et couleurs', until: 5 },
    { name: 'Critique indépendante', until: 6 },
    { name: 'Contrôle du GLB' },
  ],
  heroes: [
    'Tour de siège',
    'Éclaireur Mantis',
    'Garde de porcelaine',
    'Colosse des abysses',
    'Bélier cuirassé',
    'Duelliste solaire',
    'Golem de forge',
    'Hussard aérien',
  ],
  // Un essai par peinture de Flow. `score` : part commune avec la silhouette du rendu argile. `kept` : l'essai retenu.
  views: [
    { id: 'front', kept: 0, attempts: [{ image: 'front', score: 0.989 }] },
    { id: 'back', kept: 0, attempts: [{ image: 'back', score: 0.99 }] },
    { id: 'left', kept: 0, attempts: [{ image: 'left', score: 0.99 }] },
    { id: 'right', kept: 0, attempts: [{ image: 'right', score: 0.984 }] },
    { id: 'top', kept: 0, attempts: [{ image: 'top', score: 0.98 }] },
    { id: 'bottom', kept: 0, attempts: [{ image: 'bottom', score: 0.971 }] },
  ],
  passes: [
    {
      name: 'Gabarit',
      score: 66.2,
      triangles: 120,
      open: 0,
      info: 'Les volumes de base fixent la posture et les proportions.',
    },
    {
      name: 'Volumes',
      score: 87.7,
      triangles: 8032,
      open: 0,
      info: 'La coque, les tambours et les jambes donnent sa silhouette au robot.',
    },
    {
      name: 'Assemblages',
      score: 91,
      triangles: 29524,
      open: 0,
      info: 'Les volumes sont fermés. Il reste à dégager le viseur et à séparer les doigts.',
    },
    {
      name: 'Détails',
      score: 92.7,
      triangles: 36832,
      open: 0,
      info: 'Le poing et les pieds sont articulés. Les panneaux du torse doivent encore être raccordés.',
    },
    {
      name: 'Matériaux',
      score: 92.6,
      triangles: 81448,
      open: 0,
      info: 'Les aplats et les fixations sont en place. Il manque les axes des talons.',
    },
    {
      name: 'Corrections',
      score: 92.6,
      triangles: 86932,
      open: 0,
      info: 'Les axes sont rétablis. Le poignet et les plaques des cuisses ont été ajustés.',
    },
    {
      name: 'Finitions',
      score: 92.7,
      triangles: 76356,
      open: 0,
      pieces: 814,
      info: 'Les 814 pièces sont étanches. Les principaux écarts de silhouette concernent les bras et les pieds.',
    },
    {
      name: 'Contrôle',
      score: 92.7,
      triangles: 76356,
      open: 0,
      pieces: 814,
      info: 'La relecture du GLB confirme les UV, les matériaux et les 76 356 triangles.',
    },
  ],
  // `pass` : la passe jugée. `advice` s'affiche dans l'Atelier à partir de la passe `from`.
  critiques: [
    {
      pass: 3,
      text: 'La posture et la flexion des jambes sont fidèles. Dégager l’espace sous les tambours, creuser le viseur et séparer les doigts.',
      from: 3,
      advice: 'Surveiller les volumes sous les tambours et la position des pieds.',
    },
    {
      pass: 5,
      text: 'Les supports ont été allégés. Rétablir les axes des talons, corriger la pointe sous la mâchoire et resserrer le pied éloigné.',
      from: 6,
      advice:
        'Les corrections ont rétabli les axes des talons et affiné la lame. Les semelles restent interprétées.',
    },
  ],
  // Du plus récent au plus ancien. `level` : 'warning' ou 'error'.
  events: [
    { time: '14:36:51', text: 'Vérification du GLB', tool: 'Blender' },
    { time: '14:36:34', text: 'Passe 007 enregistrée', tool: 'Codex' },
    { time: '14:35:12', text: '814 pièces étanches', tool: 'Blender' },
    { time: '14:32:48', text: 'Seconde critique reçue', tool: 'Codex' },
    { time: '14:28:04', text: 'Ajout des matériaux', tool: 'Codex' },
    { time: '14:12:05', text: 'Reconstruction lancée', tool: 'Codex' },
    { time: '14:11:58', text: 'Six vues validées', tool: 'Flow' },
    { time: '14:10:56', text: 'Repli sur Nano Banana 2.1', tool: 'Flow', level: 'warning' },
    { time: '14:10:48', text: 'Brut téléchargé', tool: 'Colab' },
    { time: '14:02:18', text: 'GPU L4 attribué', tool: 'Colab' },
    { time: '14:02:14', text: 'Héros 02 sélectionné', tool: 'Flow' },
    { time: '14:00:00', text: 'Création de huit idées', tool: 'Gemini' },
  ],
  settings: {
    style: 'Équilibré',
    validation: 'Manuelle',
    input: 'assets/robot_guerrier/refs/',
    output: 'assets/robot_guerrier/',
    model: 'Nano Banana 3',
    count: 4,
    cut: 'birefnet-general-lite',
    gpu: 'L4 → A100',
    texture: '4096',
    faces: 1000000,
    clay: '2048',
    iou: 0.95,
    agent: 'Codex',
    blender: 'blender',
    agy: 'agy',
    chrome: 'google-chrome',
    port: 9222,
    profile: '~/.chrome-flow-profile',
    notebook: 'colab/colab_trellis2.ipynb',
    remote: 'gdrive:ModelGenerator_3D',
    quality: '1024_cascade',
    retry: 300,
    wait: 7200,
  },
}
