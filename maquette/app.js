'use strict'
// Les écrans Pipeline et Atelier, les fenêtres et les actions. Les données sont dans data.js, le Graphe dans graph.js,
// et demo.js joue le rôle du serveur.
const $ = (s) => document.querySelector(s)
const app = $('#app'),
  dialog = $('#dialog'),
  toast = $('#toast')
const SCREENS = { pipeline: 'PanelsTopLeft', graphe: 'Workflow', atelier: 'Columns2' }
const FACES = [
  ['front', 'Avant'],
  ['back', 'Arrière'],
  ['left', 'Gauche'],
  ['right', 'Droite'],
  ['top', 'Dessus'],
  ['bottom', 'Dessous'],
]
const STATUS = {
  todo: { label: 'À venir', icon: 'Circle' },
  running: { label: 'En cours', icon: 'LoaderCircle' },
  waiting: { label: 'À toi', icon: 'CircleHelp' },
  stopped: { label: 'Arrêtée', icon: 'Square' },
  error: { label: 'Erreur', icon: 'TriangleAlert' },
  done: { label: 'Terminée', icon: 'CircleCheck' },
}
// Ce que la pipeline peut demander pendant une étape.
const QUESTIONS = {
  login: {
    title: 'Connecte-toi à Google',
    text: 'Flow a besoin de ton compte. Une fenêtre Chrome vient de s’ouvrir.',
    button: 'Voir la marche à suivre',
    open: loginForm,
  },
  hero: { title: 'Choisis le héros', text: 'Il fixe la forme et les couleurs de tout le reste.', button: 'Voir les propositions', open: heroGallery },
  drive: {
    title: 'Autorise l’accès à Drive',
    text: 'Google redemande ton accord à chaque session Colab.',
    button: 'Donner l’accès',
    open: driveForm,
  },
  front: { title: 'Confirme l’avant de l’objet', text: 'Les six vues seront peintes d’après cette orientation.', button: 'Choisir l’avant', open: frontForm },
  views: { title: 'Vérifie les vues', text: 'Garde celles qui te vont, ou demande un nouvel essai.', button: 'Voir les vues', open: viewsForm },
}
// Ce que la page ajoute à chaque étape : icône, réglages et bouton des trois premières.
const STEP_UI = [
  { icon: 'Images', settings: ['model', 'count', 'cut'], action: 'gallery', actionLabel: 'Choisir le héros' },
  { icon: 'Box', settings: ['gpu', 'texture', 'faces'], action: 'image-raw', actionLabel: 'Voir le brut' },
  { icon: 'Scan', settings: ['clay', 'iou'], action: 'faces', actionLabel: 'Vérifier les vues' },
  { icon: 'Boxes', settings: ['agent'] },
]
const REBUILD = 3 // indice de la reconstruction
const SERVICES = ['blender', 'agy', 'chrome', 'port', 'profile', 'notebook', 'remote', 'quality', 'retry', 'wait']
const PROFILES = {
  Rapide: { count: 2, model: 'Nano Banana 2 Lite', texture: '2048' },
  Équilibré: { count: 4, model: 'Nano Banana 3', texture: '4096' },
  Qualité: { count: 8, model: 'Nano Banana 3', texture: '4096' },
  Debug: { count: 1, model: 'Nano Banana 2.1', texture: '1024' },
}
const CUSTOM = 'Personnalisé'
// Une liste d'options, un nombre borné, ou un texte libre.
const FIELDS = {
  style: { label: 'Profil', options: [...Object.keys(PROFILES), CUSTOM] },
  validation: { label: 'Validation', options: ['Manuelle', 'Automatique'] },
  input: { label: 'Dossier d’entrée', wide: true },
  output: { label: 'Dossier de sortie', wide: true },
  model: { label: 'Modèle d’image', options: ['Nano Banana 3', 'Nano Banana 2.1', 'Nano Banana 2 Lite'] },
  count: { label: 'Propositions', min: 1, max: 8 },
  cut: { label: 'Détourage' },
  gpu: { label: 'Priorité GPU', options: ['L4 → A100', 'A100 → L4', 'L4', 'A100'] },
  texture: { label: 'Texture (px)', options: ['4096', '2048', '1024'] },
  faces: { label: 'Cible de décimation', min: 1000, max: 5000000 },
  clay: { label: 'Rendu argile (px)', options: ['2048', '1024', '4096'] },
  iou: { label: 'Seuil de silhouette', min: 0, max: 1, step: 0.01 },
  agent: { label: 'Agent', options: ['Codex', 'Claude', 'Antigravity'] },
  blender: { label: 'Blender' },
  agy: { label: 'Antigravity' },
  chrome: { label: 'Chrome' },
  port: { label: 'Port de Chrome', min: 1, max: 65535 },
  profile: { label: 'Profil Chrome' },
  notebook: { label: 'Notebook' },
  remote: { label: 'Dossier Drive' },
  quality: { label: 'Pipeline TRELLIS.2', options: ['512', '1024_cascade', '1536_cascade'] },
  retry: { label: 'Nouvel essai GPU (s)', min: 1, max: 7200 },
  wait: { label: 'Attente max. (s)', min: 1, max: 86400 },
}

let screen = 'pipeline',
  inspected = REBUILD, // étape affichée dans l'inspecteur
  consoleTab = null, // onglet ouvert de la console, ou null
  shownPass = data.run.pass, // passe affichée dans l'Atelier
  reference = 'hero', // ce à quoi l'Atelier la compare
  split = 49, // position du curseur de comparaison, en %
  pickedHero = 1, // choix en cours dans la galerie
  pickedFront = 'front', // choix en cours de l'avant
  review = {}, // choix en cours des vues : { vue: { attempt, redo, clay } }
  draft = null // lancement en préparation, pour pouvoir revenir au formulaire
const opened = new Set() // étapes dépliées

const safe = (s) =>
  String(s).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;')
const pad = (n, size = 2) => String(n).padStart(size, '0')
const plural = (n, one, many) => `${n} ${n > 1 ? many : one}`
const percent = (n) => n.toFixed(1).replace('.', ',') + ' %'
const ratio = (n) => n.toFixed(2).replace('.', ',')
const integer = (n) => n.toLocaleString('fr-FR')

const ic = (name, size = 17, cls = '') =>
  `<svg class="${cls}" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name]}</svg>`
const pic = (id, alt = '') => `<img draggable="false" src="media/${id}.webp" alt="${safe(alt)}">`
/** `action` : une clé de ACTIONS, suivie si besoin de « -argument ». `label` est du HTML. */
const btn = (action, icon, label = '', cls = '', title = '', attributes = '') =>
  `<button type="button" class="${cls} ${icon && !label ? 'icon' : ''}" data-a="${action}" ${title ? `title="${title}" aria-label="${title}"` : ''} ${attributes}>${icon ? ic(icon) : ''}${label}</button>`
const pressed = (on) => `aria-pressed="${on}"`
const mark = `<svg width="33" height="36" viewBox="0 0 36 38" fill="currentColor"><path d="M1 10 18 0l17 10-7 4L18 8l-10 6z"/><path d="M1 13l7 4v7l8.5 5V37L1 28zM35 13l-7 4v7l-8.5 5V37L35 28z"/><path d="m18 11 7.5 4.5-7.5 4.3-7.5-4.3zM10.5 18l6 3.5v5l-6-3.5zM25.5 18l-6 3.5v5l6-3.5z"/></svg>`
/** L'indice de la première étape non terminée, ou -1. */
const liveStep = () => data.steps.findIndex((step) => step.status !== 'done')
const runStatus = () => data.steps[liveStep()]?.status ?? 'done'
const statusIcon = (status) => ic(STATUS[status].icon, 17, status === 'running' ? 'spin' : '')
const pill = () => `<span class="pill ${runStatus()}"><i></i>${STATUS[runStatus()].label}</span>`
/** L'état du travail, ou le bouton qui mène à la question en attente ou à l'erreur. */
function callout() {
  const status = runStatus()
  if (status === 'waiting') return btn('answer', 'CircleHelp', QUESTIONS[data.steps[liveStep()].question].title, 'attention')
  if (status === 'error') return btn('answer', 'TriangleAlert', 'Voir l’erreur', 'attention failed')
  return pill()
}
function controls() {
  const stop = btn('stop', 'Square', 'Arrêter', 'border'),
    resume = btn('resume', 'Play', 'Reprendre', 'border')
  const main = {
    todo: '',
    running: stop,
    waiting: stop,
    stopped: resume,
    error: resume,
    done: btn('download', 'Download', 'GLB', 'primary'),
  }[runStatus()]
  return `<div class="row controls">${main}</div>`
}

function header() {
  const links = Object.entries(SCREENS).map(
    ([name, icon]) =>
      `<a href="#${name}" ${name === screen ? 'aria-current="page"' : ''}>${ic(icon, 16)}${name[0].toUpperCase() + name.slice(1)}</a>`,
  )
  return `<header>
  <div class="brand">${mark}<span>Model Generator</span><small>V2</small></div>
  <nav aria-label="Écrans">${links.join('')}</nav>
  <div class="row tools"><span class="demo">Démo</span>${btn('settings', 'Settings2', '', '', 'Réglages globaux')}${btn('new', 'Plus', '<span>Nouvelle génération</span>', 'primary', 'Nouvelle génération')}</div>
</header>`
}
function dock() {
  const { gpu, units, elapsed } = data.run
  const total = (level) => data.events.filter((event) => event.level === level).length
  const errors = total('error'),
    warnings = total('warning')
  return `<footer>${btn('logs', 'Terminal', 'Console ' + ic(consoleTab ? 'ChevronDown' : 'ChevronUp', 14), '', '', `aria-expanded="${!!consoleTab}"`)}<span class="sep"></span><span class="${errors ? 'error' : ''}">${ic(errors ? 'TriangleAlert' : 'CircleCheck', 15)} ${plural(errors, 'erreur', 'erreurs')}</span><span class="warning">${ic('TriangleAlert', 15)} ${plural(warnings, 'avertissement', 'avertissements')}</span><div class="grow"></div>${demoMenu()}<span class="sep"></span>${gpu ? `<span>${ic('Cpu', 15)} ${[gpu, units].filter(Boolean).map(safe).join(' · ')}</span>` : ''}<span>${ic('Timer', 15)} ${safe(elapsed)}</span></footer>`
}

// --- Pipeline ---
/** Les 4 premières propositions, dont toujours celle qui est choisie. */
function heroThumbs() {
  const numbers = data.heroes.slice(0, 4).map((_, i) => i + 1)
  if (data.run.hero > 4) numbers[3] = data.run.hero
  return numbers.map((n) => 'p' + n)
}
/** Les images déjà produites par une étape. */
function images(i) {
  const { run, steps, views } = data
  if (i === 0) return heroThumbs()
  if (i === 1) return steps[1].status === 'done' ? ['raw'] : []
  if (i === 2) return views.filter((view) => view.attempts.length).map(({ attempts, kept }) => (attempts[kept] ?? attempts.at(-1)).image)
  return run.pass ? ['r' + run.pass] : []
}
function strip(i) {
  const thumbs = images(i).map((id) => `<span class="${id === 'p' + data.run.hero ? 'picked' : ''}">${pic(id)}</span>`)
  const more = i === 0 && data.heroes.length > 4 ? `<b>+${data.heroes.length - 4}</b>` : ''
  return thumbs.length ? `<div class="strip g${i}">${thumbs.join('')}${more}</div>` : ''
}
/** Ce que l'étape attend de l'utilisateur, ou ce qui l'a arrêtée. */
function notice({ status, question, message }) {
  if (status === 'waiting') {
    const { title, text, button } = QUESTIONS[question]
    return `<div class="notice waiting">${statusIcon(status)}<p><b>${title}</b>${text}</p>${btn('answer', '', button, 'attention')}</div>`
  }
  if (status === 'error')
    return `<div class="notice error" role="alert">${statusIcon(status)}<p><b>L’étape a échoué</b>${safe(message)}</p>${btn('console', '', 'Voir la console', 'border')}${btn('resume', 'RotateCcw', 'Réessayer', 'border')}</div>`
  return ''
}
function taskList({ tasks, status, finished }) {
  const item = (task, i) => {
    const state = status === 'done' || i < finished ? 'done' : i === finished ? status : 'todo'
    return `<span class="${state}">${statusIcon(state)} ${safe(task)}</span>`
  }
  return `<div class="tasklist">${tasks.map(item).join('')}</div>`
}
/** L'en-tête d'une carte, laissé ouvert pour y ajouter un bouton. */
function stepHead(i, end, summary = data.steps[i].summary) {
  const { name, status, time } = data.steps[i]
  const text = status === 'todo' ? STATUS.todo.label : summary
  return `<div class="head"><div class="tile">${ic(STEP_UI[i].icon, 21)}</div>
 <div class="grow"><h3><span>${pad(i + 1)}</span> ${safe(name)}</h3><p>${safe(text)}</p></div>
 ${end}<time>${safe(time)}</time>`
}
function stepCard(i) {
  const step = data.steps[i],
    { status } = step
  if (status === 'todo') return `<article class="stage todo">${stepHead(i, '')}</div></article>`
  if (i === REBUILD) return rebuildStep()
  const { action, actionLabel } = STEP_UI[i]
  const settings = 'inspect-' + i
  if (status !== 'done')
    return `<article class="stage live ${status}">
 ${stepHead(i, strip(i) + pill())}${btn(settings, 'SlidersHorizontal', '', '', 'Réglages de l’étape')}</div>
 <div class="detail">${taskList(step)}${notice(step)}</div>
 </article>`
  const open = opened.has(i)
  return `<article class="stage">
 ${stepHead(i, strip(i))}${btn('expand-' + i, open ? 'ChevronUp' : 'ChevronDown', '', '', 'Détails de l’étape', `aria-expanded="${open}"`)}</div>
 <div class="detail" ${open ? '' : 'hidden'}>${taskList(step)}
 <div class="row">${btn(settings, 'SlidersHorizontal', 'Réglages', 'border')}${btn(action, 'Eye', actionLabel, 'border')}${btn('rerun-' + i, 'RotateCcw', '', '', 'Relancer ici')}</div></div>
 </article>`
}
const axes = `<svg class="axes" width="57" height="54" viewBox="0 0 57 54"><g stroke-width="1.5"><path stroke="#68b8ff" d="M25 29V11"/><path stroke="#ef848c" d="M25 29l19 8"/><path stroke="#81d69a" d="M25 29 10 39"/></g><circle cx="25" cy="29" r="3" fill="#aaa"/><g font-size="10" font-weight="600"><text x="22" y="10" fill="#68b8ff">Z</text><text x="45" y="42" fill="#ef848c">X</text><text x="2" y="45" fill="#81d69a">Y</text></g></svg>`
const NO_PASS = 'Aucune passe pour l’instant'
function rebuildStep() {
  const { run, passes, rebuildTasks } = data
  const step = data.steps[REBUILD],
    pass = passes[run.pass - 1]
  const viewport = pass
    ? `<div class="floor"></div>${pic('r' + run.pass, 'Reconstruction : ' + data.asset.name)}${axes}
 ${run.model ? btn('viewer', 'Box', 'Vue 3D', 'overlay') : ''}${btn('image-r' + run.pass, 'Maximize2', '', 'overlay expand', 'Agrandir le rendu')}`
    : `<p class="empty">${NO_PASS}</p>`
  const metrics = pass
    ? `<div class="metrics"><span>${ic('Triangle', 15)} ${integer(pass.triangles)} triangles</span>${pass.pieces ? `<span>${ic('Component', 15)} ${pass.pieces} pièces</span>` : ''}<span>${ic('ScanLine', 16)} ${percent(pass.score)} de recouvrement</span></div>`
    : ''
  const isDone = (task) => step.status === 'done' || run.pass >= task.until
  const current = rebuildTasks.find((task) => !isDone(task))
  const task = (item) => {
    const state = isDone(item) ? 'done' : item === current ? step.status : 'todo'
    return `<div class="${item === current ? 'last' : state}">${statusIcon(state)}${safe(item.name)}</div>`
  }
  const summary = `${pass ? `Passe ${pad(run.pass, 3)} · ` : ''}${run.agent} + Blender`
  return `<article class="stage live ${step.status}">
 ${stepHead(REBUILD, pill(), summary)}${btn('inspect-' + REBUILD, 'SlidersHorizontal', '', '', 'Réglages de reconstruction')}</div>
 <div class="actbody">
 <div class="viewport">
 ${viewport}
 </div><div class="subtasks">
 <h4>Progression</h4>
 ${rebuildTasks.map(task).join('')}
 ${btn('atelier', 'Columns2', 'Comparer les passes', 'border')}
 </div></div>
 ${notice(step)}${metrics}
 </article>`
}
function field(key, values = data.settings) {
  const { label, options, min, max, step = 1, wide } = FIELDS[key],
    value = values[key]
  const input = options
    ? `<select name="${key}">${[...new Set([...options, value])].map((option) => `<option ${value === option ? 'selected' : ''}>${safe(option)}</option>`).join('')}</select>`
    : `<input name="${key}" value="${safe(value)}" required ${min === undefined ? 'pattern=".*\\S.*"' : `type="number" min="${min}" max="${max}" step="${step}"`}>`
  return `<label class="${wide ? 'dir' : ''}">${label}${input}</label>`
}
/** La valeur d'un champ, dans son type d'origine. */
const typed = (key, value) => (FIELDS[key].min === undefined ? value.trim() : Number(value))

function inspector() {
  const { settings, events, steps } = data
  const folder = (key, icon, label) =>
    `<button type="button" data-a="dirs">${ic(icon)}<span>${label}<b>${safe(settings[key])}</b></span>${ic('ChevronRight', 15)}</button>`
  return `<aside class="inspector"><section>
 <div class="row"><h2>Inspecteur</h2><div class="grow"></div>${btn('settings', 'SlidersHorizontal', '', '', 'Tous les réglages')}</div>
 <select aria-label="Étape à configurer" id="stepSelect">${steps.map((step, i) => `<option value="${i}" ${i === inspected ? 'selected' : ''}>${pad(i + 1)} · ${safe(step.name)}</option>`).join('')}</select>
 <div class="inline">${STEP_UI[inspected].settings.map((key) => field(key)).join('')}</div>
 <h4>Dossiers</h4>
 ${folder('input', 'FolderInput', 'Entrée')}${folder('output', 'FolderOutput', 'Sortie')}
 </section>
 <section class="feed"><div class="row"><h2>Activité</h2><div class="grow"></div>${btn('console', 'ArrowUpRight', '', '', 'Ouvrir la console')}</div>
 ${events
   .slice(0, 5)
   .map(
     ({ time, text, tool }) =>
       `<div class="event"><span>${safe(text)}<small>${safe(tool)}</small></span><time>${safe(time)}</time></div>`,
   )
   .join('')}
 </section></aside>`
}
function pipeline() {
  const { asset, run, steps } = data
  const finished = steps.filter((step) => step.status === 'done').length
  return `<div class="pipeline"><main><div class="track">
 <div class="row heading"><div class="grow"><div class="crumb">${ic('FolderOpen', 15)} Objets ${ic('ChevronRight', 14)} ${safe(asset.slug)}</div><h1>${safe(asset.name)}</h1></div>
 ${btn('history', 'History', '', 'border', 'Historique')}${btn('files', 'Folder', '', 'border', 'Fichiers')}${controls()}</div>
 <div class="row overall"><b>${finished} sur ${steps.length} étapes terminées</b><div class="bars">${steps.map((step) => `<i class="${step.status}"></i>`).join('')}</div>${ic('Clock3', 15)} <time>${safe(run.elapsed)}</time></div>
 ${steps.map((_, i) => stepCard(i)).join('')}
 </div></main>${inspector()}</div>`
}

// --- Atelier ---
/** L'évolution du score, dans un cadre de 266 × 78. */
function curve() {
  const scores = data.passes.map((pass) => pass.score)
  const low = Math.min(...scores),
    range = Math.max(...scores) - low || 1
  const points = scores.map((score, i) => [
    7 + (i * 252) / Math.max(1, scores.length - 1),
    66 - ((score - low) / range) * 54,
  ])
  const dots = points.map(([x, y], i) => {
    const on = i === shownPass - 1
    return `<circle cx="${x}" cy="${y}" r="${on ? 4.7 : 2.7}" fill="${on ? 'currentColor' : 'var(--panel)'}" stroke="currentColor" stroke-width="2"/>`
  })
  return `<svg viewBox="0 0 266 78" role="img" aria-label="Évolution du recouvrement par passe"><defs><linearGradient id="wash" x1="0" y1="0" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".24"/><stop offset="1" stop-color="currentColor" stop-opacity=".01"/></linearGradient></defs>
 <path d="M7 12H259M7 39H259M7 66H259" stroke="var(--line)" stroke-dasharray="3 4"/>
 <path fill="url(#wash)" d="M${points[0][0]} 76 L${points.join(' ')} V76Z"/><polyline points="${points.join(' ')}" fill="none" stroke="currentColor" stroke-width="2"/>
 ${dots.join('')}</svg>`
}
function critiqueSummary() {
  const { critiques } = data
  if (!critiques.length) return '<p>La première critique intervient après les formes secondaires.</p>'
  const latest = critiques.findLast((critique) => critique.from <= shownPass)
  return `${btn('critique', '', `<span>${ic('MessageSquareText', 18)} ${plural(critiques.length, 'critique reçue', 'critiques reçues')}</span>${ic('ArrowUpRight', 17)}`, 'review')}
 <p>${latest ? safe(latest.advice) : `Rien sur la passe ${pad(shownPass)} ni sur les précédentes.`}</p>`
}
function atelier() {
  const { run, passes } = data
  const pass = passes[shownPass - 1]
  if (!pass)
    return `<div class="atelier"><section class="studio"><div class="row atop"><h1>${safe(data.asset.name)}</h1><div class="grow"></div>${callout()}</div><p class="empty">${NO_PASS}</p></section></div>`
  const references = [['hero', 'Héros 2D'], ['raw', 'Brut 3D'], ...passes.map((_, i) => ['r' + (i + 1), 'Passe ' + pad(i + 1)])]
  const film = passes.map(
    (_, i) =>
      `<button type="button" data-a="pass-${i + 1}" aria-label="Passe ${pad(i + 1)}" ${pressed(i + 1 === shownPass)}>${pic('r' + (i + 1))}<span>${pad(i + 1)}</span></button>`,
  )
  return `<div class="atelier"><section class="studio">
 <div class="row atop"><h1>${safe(data.asset.name)}</h1>${btn('history', 'History', '', '', 'Historique')}<div class="grow"></div>
 ${run.model ? btn('viewer', 'Box', 'Modèle 3D', 'border') + btn('download', 'Download', 'GLB', 'primary') : callout()}</div>
 <div class="compare" style="--at:${split}%">
 <div class="comphead"><select aria-label="Référence à comparer" id="reference">${references.map(([id, label]) => `<option value="${id}" ${id === reference ? 'selected' : ''}>${label}</option>`).join('')}</select><b>Passe ${pad(shownPass)}</b></div>
 <div class="half">${pic('r' + shownPass, 'Rendu de la passe ' + shownPass)}</div><div class="half before">${pic(reference, 'Référence')}</div>
 <div class="handle">${ic('ChevronsLeftRight', 23)}</div>
 <input id="scrub" aria-label="Séparation des deux rendus" type="range" min="0" max="100" step="any" value="${split}">
 <div class="modes">${btn('split-100', 'PanelLeft', '', '', 'Référence seule')}${btn('split-50', 'Columns2', '', '', 'Superposer')}${btn('split-0', 'PanelRight', '', '', 'Rendu seul')}</div>
 ${btn('image-r' + shownPass, 'Maximize2', '', 'big', 'Agrandir la passe')}</div>
 <div class="row hist"><h3>Historique des passes</h3><div class="grow"></div><small>${pad(shownPass)} / ${pad(passes.length)}</small>${btn('prev', 'ArrowLeft', '', 'border', 'Passe précédente')}${btn('next', 'ArrowRight', '', 'border', 'Passe suivante')}</div>
 <div class="film">${film.join('')}</div></section>
 <aside class="report"><div class="row"><h4>Reconstruction</h4>${btn('inspect-' + REBUILD, 'SlidersHorizontal', '', '', 'Paramètres')}</div>
 <h2><span>${pad(shownPass)}</span> ${safe(pass.name)}</h2><p>${safe(pass.info)}</p>
 <div class="stats"><h4>Silhouette du héros</h4><strong>${percent(pass.score)}</strong>${curve()}
 <div class="row"><span>Triangles</span><b>${integer(pass.triangles)}</b></div><div class="row"><span>Pièces non étanches</span><b>${pass.open}</b></div></div>
 <h4>Avis de l’agent</h4>
 ${critiqueSummary()}
 ${run.model ? btn('image-sheet', 'GalleryHorizontal', 'Planche finale', 'border') : ''}
 ${btn('restart', 'RotateCcw', 'Repartir de cette passe', 'primary')}</aside></div>`
}

// --- Console ---
const consoleTabs = () => ({
  Activité: () => true,
  Flow: (event) => event.tool === 'Flow',
  Colab: (event) => event.tool === 'Colab',
  [data.run.agent]: (event) => event.tool === data.run.agent,
  Blender: (event) => event.tool === 'Blender',
  Avertissements: (event) => event.level !== undefined,
})
function consolePanel() {
  const tabs = consoleTabs()
  const entries = data.events.filter(tabs[consoleTab])
  return `<section class="console"><div class="row">${Object.keys(tabs)
    .map((name) => btn('log-' + safe(name), '', safe(name), '', '', pressed(name === consoleTab)))
    .join('')}<div class="grow"></div>${btn('logs', 'X', '', 'shut', 'Fermer')}</div>
 ${entries.map(({ time, text, tool, level }) => `<div class="entry ${level ?? ''}"><time>${safe(time)}</time><b>${safe(tool)}</b>${safe(text)}</div>`).join('') || '<p>Rien pour l’instant.</p>'}</section>`
}

// --- Affichage ---
const SCROLLERS = ['.pipeline', '.pipeline main', '.inspector', '.atelier', '.studio', '.report', '.console', '#dialog']
/** Exécute `draw`, qui remplace du HTML, sans perdre le focus du clavier ni les défilements. */
function preserving(draw) {
  const focused = document.activeElement
  const selector = focused.id
    ? '#' + focused.id
    : focused.name
      ? `[name="${focused.name}"]`
      : focused.dataset.a
        ? `[data-a="${focused.dataset.a}"]`
        : null
  const rank = selector ? [...document.querySelectorAll(selector)].indexOf(focused) : -1
  const offsets = SCROLLERS.map((s) => $(s)?.scrollTop)
  draw()
  SCROLLERS.forEach((s, i) => {
    if (offsets[i] && $(s)) $(s).scrollTop = offsets[i]
  })
  if (focused.isConnected) return
  const same = selector ? document.querySelectorAll(selector) : []
  const next = same[rank] ?? same[0] ?? (dialog.open ? $('[data-a=close]') : $('nav [aria-current]'))
  next?.focus({ preventScroll: true })
}
/** Une passe affichée ou comparée a pu disparaître des données. */
function checkSelection() {
  const { passes, run } = data
  if (!passes[shownPass - 1]) shownPass = run.pass
  if (+reference.slice(1) > passes.length) reference = 'hero'
}
function render() {
  checkSelection()
  document.title = (runStatus() === 'waiting' ? 'À toi · ' : '') + 'Model Generator'
  preserving(() => {
    const wanted = location.hash.slice(1)
    screen = wanted in SCREENS ? wanted : 'pipeline'
    document.documentElement.className = screen
    app.innerHTML = header() + { pipeline, graphe: graph, atelier }[screen]() + dock() + (consoleTab ? consolePanel() : '')
  })
  if (screen === 'graphe') graphEvents()
  const thumb = $('.film [aria-pressed=true]')
  if (thumb) thumb.parentElement.scrollLeft = thumb.offsetLeft - thumb.parentElement.clientWidth / 2
}
let toastTimer
function notify(text) {
  clearTimeout(toastTimer)
  toast.textContent = text
  toast.hidePopover()
  toast.showPopover() // au-dessus d'une fenêtre ouverte
  toastTimer = setTimeout(() => toast.hidePopover(), 3500)
}

// --- Fenêtres ---
function popup(title, body, cls = '') {
  closeViewer()
  dialog.className = cls
  preserving(() => {
    dialog.innerHTML = `<div class="row dhead"><h2 id="dialogTitle">${title}</h2><div class="grow"></div>${btn('close', 'X', '', '', 'Fermer')}</div><div class="dbody">${body}</div>`
  })
  if (!dialog.open) dialog.showModal()
}
const footer = (...buttons) => `<div class="dfoot">${buttons.join('')}</div>`
const cancel = () => btn('close', '', 'Annuler')
const submit = (label) => `<button class="primary">${label}</button>`
const NOTE =
  '<p class="note">Maquette locale · Les changements restent dans cette démo jusqu’au rechargement.</p>'

function confirmation(title, text, action, label) {
  popup(title, `<p>${text}</p>${footer(cancel(), btn(action, '', label, 'primary'))}`)
}
/** Une fenêtre de réglages. `groups` : [titre, champs]. L'envoi est traité par SUBMIT[kind]. */
function settingsForm(kind, title, groups, { before = '', values, label = 'Appliquer' } = {}) {
  const group = ([name, keys]) =>
    `<div class="formgroup">${name ? `<h4>${name}</h4>` : ''}<div class="fields">${keys.map((key) => field(key, values)).join('')}</div></div>`
  popup(
    title,
    `${NOTE}<form data-kind="${kind}">${before}${groups.map(group).join('')}${footer(cancel(), submit(label))}</form>`,
  )
}
function newForm() {
  settingsForm(
    'new',
    'Nouvelle génération',
    [
      ['Configuration', ['style', 'validation', 'model', 'count', 'texture', 'agent', 'gpu']],
      ['Dossiers', ['input', 'output']],
    ],
    {
      before: `<label>Objets à créer<input required pattern=".*\\S.*" name="subject" value="${safe(draft?.subject ?? '')}" placeholder="Ex. Robot guerrier, coffre en bois"></label><label class="upload">${ic('ImagePlus')} Ajouter des images de référence<input type="file" id="refs" name="refs" accept="image/png,image/jpeg,image/webp" multiple></label><div id="refstrip"></div>`,
      values: { ...data.settings, ...draft },
      label: 'Prévisualiser le lancement',
    },
  )
  if (draft?.files.length) {
    $('#refs').files = draft.files
    showReferences()
  }
}
function showReferences() {
  const images = [...$('#refs').files].map((file) => {
    const image = new Image()
    image.src = URL.createObjectURL(file)
    image.onload = image.onerror = () => URL.revokeObjectURL(image.src)
    return image
  })
  $('#refstrip').replaceChildren(...images)
}
function restartForm() {
  const { run, passes, asset } = data
  const next = shownPass + 1,
    last = passes.length
  const later = next > last ? '' : next === last ? `La passe ${pad(last)}` : `Les passes ${pad(next)} à ${pad(last)}`
  const model = run.model ? 'le modèle livré et son rapport' : ''
  const removed = [later, model].filter(Boolean).join(', ')
  const single = next === last && !model
  popup(
    `Repartir de la passe ${pad(shownPass)}`,
    `<form data-kind="restart"><p>L’agent reprend le script de cette passe et sait où il en est dans la procédure.${runStatus() === 'running' ? ' Le travail en cours sera arrêté.' : ''}</p>
 ${removed ? `<p>${removed[0].toUpperCase() + removed.slice(1)} ${single ? 'va' : 'vont'} dans <code>${safe(asset.slug)}/archives/</code>, que l’agent ne voit pas. Tu pourras ${single ? 'la' : 'les'} récupérer.</p>` : ''}
 <label>Message pour l’agent (facultatif)<textarea name="message" rows="4" placeholder="Ex. Affine la lame, et garde les pieds comme ils sont."></textarea></label>
 ${footer(cancel(), submit('Relancer l’agent'))}</form>`,
  )
}
function seriesForm() {
  popup(
    'Nouvelle série d’images',
    `<form data-kind="series"><p>Les images déjà proposées restent disponibles.</p><label>Sujet<input required pattern=".*\\S.*" name="subject" value="${safe(data.asset.name)}"></label>${footer(btn('gallery', '', 'Retour'), submit('Demander une série'))}</form>`,
  )
}
function heroGallery() {
  pickedHero = data.run.hero ?? 1
  const choice = (name, i) =>
    `<button type="button" data-a="pick-${i + 1}" ${pressed(i + 1 === pickedHero)}>${pic('p' + (i + 1))}<span>${pad(i + 1)} · ${safe(name)}</span></button>`
  popup(
    'Choisir le héros',
    `<p>${safe(data.run.imageModel)} · ${plural(data.heroes.length, 'proposition', 'propositions')}</p><div class="choices">${data.heroes.map(choice).join('')}</div><p>Dans la démo, la suite montre toujours l’Éclaireur Mantis.</p>${footer(btn('series', 'RefreshCw', 'Autre série', 'border'), btn('keep', 'Check', 'Valider le héros', 'primary'))}`,
    'wide',
  )
}
function loginForm() {
  popup(
    'Connecte-toi à Google',
    `<ol class="howto"><li>Va dans la fenêtre Chrome qui vient de s’ouvrir.</li><li>Connecte-toi au compte qui a ton abonnement à Flow.</li><li>C’est tout : la pipeline le détecte et continue seule.</li></ol><p>Sans connexion au bout de 5 min, l’étape s’arrête et tu pourras la relancer.</p>${footer(btn('close', '', 'Fermer'), btn('reply-login', '', 'Simuler la connexion', 'primary'))}`,
  )
}
function driveForm() {
  popup(
    'Autorise l’accès à Drive',
    `<ol class="howto"><li>Google a ouvert une page dans ton navigateur. Sinon, ${btn('drive', '', 'ouvre-la ici', 'link')}.</li><li>Choisis le compte où se trouve ton Drive, puis accepte.</li><li>Reviens ici et confirme.</li></ol><p>Sans réponse au bout de 5 min, le GPU est rendu et l’étape s’arrête.</p>${footer(cancel(), btn('reply-drive', 'Check', 'J’ai autorisé l’accès', 'primary'))}`,
  )
}
function frontForm() {
  pickedFront = 'front'
  const choice = ([id], i) =>
    `<button type="button" data-a="face-${id}" ${pressed(id === pickedFront)}>${pic('clay_' + id)}<span>Rendu ${i + 1}</span></button>`
  popup(
    'Où est l’avant de l’objet ?',
    `<p>Clique sur le rendu qui montre l’objet de face.</p><div class="front"><figure>${pic('hero', 'Le héros')}<figcaption>Le héros</figcaption></figure><div class="choices">${FACES.slice(0, 4).map(choice).join('')}</div></div>${footer(cancel(), btn('front', 'Check', 'Confirmer l’avant', 'primary'))}`,
    'wide',
  )
}
/** Une vue sans essai doit être repeinte : il n'y a rien à garder. */
function viewsForm() {
  review = {}
  for (const { id, attempts, kept } of data.views)
    review[id] = { attempt: attempts[kept] ? kept : attempts.length - 1, redo: !attempts.length, clay: !attempts.length }
  drawViews()
}
function drawViews() {
  const threshold = data.settings.iou
  const card = ({ id, attempts }) => {
    const { attempt, redo, clay } = review[id]
    const label = FACES.find(([face]) => face === id)[1]
    const shown = attempts[attempt]
    const low = shown?.score < threshold
    const tries = attempts.length > 1 ? attempts.map((_, i) => btn(`attempt-${id}-${i}`, '', `Essai ${i + 1}`, '', '', pressed(i === attempt))) : []
    return `<figure class="${redo ? 'redo' : ''}"><button type="button" class="compareView" data-a="clay-${id}" aria-label="${label} : comparer au rendu argile" ${pressed(clay)}>${pic(clay ? 'clay_' + id : shown.image, label)}<em>${clay ? 'Rendu argile' : 'Vue peinte'}</em></button>
 <figcaption><b>${label}</b><span class="${low ? 'low' : ''}">${shown ? `${low ? ic('TriangleAlert', 14) : ''} silhouette ${ratio(shown.score)}` : 'aucun essai'}</span></figcaption>
 <div class="row">${btn('redo-' + id, 'RefreshCw', 'Repeindre', 'border', '', pressed(redo) + (attempts.length ? '' : ' disabled'))}${tries.join('')}</div></figure>`
  }
  const count = Object.values(review).filter(({ redo }) => redo).length
  popup(
    'Ces vues te vont ?',
    `<p>Clique sur une vue pour la comparer à son rendu argile. Une silhouette sous ${ratio(threshold)} signale une vue déformée, 1 est parfait.</p><div class="reviews">${data.views.map(card).join('')}</div>${footer(cancel(), btn('views', count ? 'RefreshCw' : 'Check', count ? `Repeindre ${plural(count, 'vue', 'vues')}` : `Garder les ${data.views.length} vues`, 'primary'))}`,
    'wide',
  )
}
const FILTERS = { flow: ['Flow', ''], clay: ['Argile', 'clay_'], grid: ['Grille', 'grid'] } // nom, préfixe des images
function faceGallery(filter) {
  const prefix = FILTERS[filter][1]
  const tabs = Object.entries(FILTERS).map(([key, [label]]) => btn('filter-' + key, '', label, '', '', pressed(key === filter)))
  const face = ([id, label]) =>
    `<button type="button" data-a="image-${prefix + id}">${pic(prefix + id)}<span>${label} ${ic('Maximize2', 14)}</span></button>`
  popup('Vues de détail', `<div class="row">${tabs.join('')}</div><div class="choices faces">${FACES.map(face).join('')}</div>`, 'wide')
}
function fileList() {
  const { asset, run, heroes, passes, critiques } = data
  const files = [
    heroes.length && ['gallery', 'Images', 'proposals/', plural(heroes.length, 'image', 'images')],
    run.hero && ['image-hero', 'Image', 'hero_cut.png', 'Héros'],
    images(1).length && ['image-raw', 'Box', 'trellis/trellis2_1024/raw.glb', 'Aperçu'],
    images(2).length && ['faces', 'Images', 'views/', plural(images(2).length, 'vue', 'vues')],
    passes.length && ['atelier', 'History', 'rebuild/passes/', plural(passes.length, 'passe', 'passes')],
    critiques.length && ['critique', 'FileText', 'rebuild/critique_*.md', 'Synthèse'],
    run.model && ['viewer', 'Box', 'rebuild/model.glb', 'Vue 3D'],
  ].filter(Boolean)
  popup(
    'Fichiers',
    `<p>assets/${safe(asset.slug)}/</p><div class="files">${files.map(([action, icon, path, note]) => btn(action, icon, `${path}<small>${note}</small>`)).join('') || '<p>Aucun fichier pour l’instant.</p>'}</div>${run.model ? btn('download', 'Download', 'Télécharger model.glb', 'primary') : ''}`,
  )
}
function historyList() {
  const pass = ({ name, score }, i) =>
    btn('pass-' + (i + 1), 'History', `${pad(i + 1)} · ${safe(name)}<small>${percent(score)}</small>`)
  popup(`Historique · ${safe(data.asset.name)}`, `<div class="files">${data.passes.map(pass).join('') || `<p>${NO_PASS}</p>`}</div>`)
}
function critiqueList() {
  const critique = ({ pass, text }, i) =>
    `<h3>${pad(i + 1)} · Passe ${pad(pass, 3)}</h3><p>${safe(text)}</p>${btn('pass-' + pass, 'Columns2', 'Examiner la passe ' + pad(pass), 'border')}`
  popup('Critiques indépendantes', `<div class="crit">${data.critiques.map(critique).join('') || '<p>Aucune critique pour l’instant.</p>'}</div>`)
}

// --- Modèle 3D ---
let viewer = null,
  scripts = null
function closeViewer() {
  viewer?.dispose()
  viewer = null
}
/** Le modèle et le visualiseur pèsent 7,5 Mo : chargés au premier besoin seulement. */
function loadScripts() {
  const load = (src) =>
    new Promise((resolve, reject) => {
      const script = document.createElement('script')
      script.src = src
      script.onload = resolve
      script.onerror = () => reject(new Error('Fichier introuvable : ' + src))
      document.head.append(script)
    })
  scripts ??= Promise.all(['media/robot.js', 'vendor/viewer.js'].map(load)).catch((error) => {
    scripts = null // un échec passager ne doit pas bloquer les essais suivants
    throw error
  })
  return scripts
}
const modelBytes = () => Uint8Array.from(atob(window.robotGLB), (c) => c.charCodeAt(0))
async function showModel() {
  popup(
    `${safe(data.asset.name)} · Modèle livré`,
    `<div class="model"><p>Chargement du modèle…</p></div><div class="row vfoot">${btn('wire', 'Hexagon', 'Fil de fer', 'border', '', pressed(false))}${btn('center', 'Scan', 'Recentrer', 'border')}<div class="grow"></div>${btn('download', 'Download', 'GLB', 'primary')}</div><p>Glisser pour tourner · Molette pour zoomer · Clic droit pour déplacer</p>`,
    'wide',
  )
  const target = $('.model')
  try {
    await loadScripts()
    if (!target.isConnected) return
    const created = await window.displayModel(target, modelBytes().buffer)
    if (target.isConnected) viewer = created
    else created.dispose()
  } catch (error) {
    console.error(error)
    if (target.isConnected) target.innerHTML = pic('r' + data.run.pass) + '<p>Aperçu 3D indisponible · Rendu fixe</p>'
  }
}
async function downloadModel() {
  try {
    await loadScripts()
  } catch (error) {
    console.error(error)
    notify('Impossible de charger le fichier GLB.')
    return
  }
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([modelBytes()], { type: 'model/gltf-binary' }))
  link.download = data.asset.slug + '.glb'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 10000)
}

// --- Actions ---
function openPass(number) {
  shownPass = number
  dialog.close()
  if (screen === 'atelier') render()
  else location.hash = 'atelier'
}
/** Enfonce un bouton et relâche ses voisins. */
function press(button) {
  for (const other of button.parentElement.children) other.setAttribute('aria-pressed', other === button)
}
function setSplit(value) {
  split = value
  $('#scrub').value = split
  $('.compare').style.setProperty('--at', split + '%')
}
/** Un bouton data-a="nom-argument" appelle ACTIONS.nom(argument, bouton). */
const ACTIONS = {
  close: () => dialog.close(),
  // Lancement
  stop: () =>
    confirmation(
      'Arrêter le travail ?',
      'L’étape en cours s’interrompt et le GPU Colab est rendu. Les passes enregistrées restent, et « Reprendre » relancera l’étape.',
      'halt',
      'Arrêter',
    ),
  halt() {
    dialog.close()
    send('stop')
  },
  resume() {
    dialog.close()
    send('resume')
  },
  answer() {
    const { status, question, name, message } = data.steps[liveStep()]
    if (status === 'waiting') QUESTIONS[question].open()
    else confirmation(`${safe(name)} : l’étape a échoué`, safe(message), 'resume', 'Réessayer')
  },
  reply(name) {
    dialog.close()
    send(name)
  },
  drive: () => notify('La page de Google s’ouvrirait ici.'),
  face(id, button) {
    pickedFront = id
    press(button)
  },
  front() {
    dialog.close()
    send('front', { view: pickedFront })
  },
  clay(id) {
    review[id].clay = !review[id].clay
    drawViews()
  },
  redo(id) {
    review[id].redo = !review[id].redo
    drawViews()
  },
  attempt(argument) {
    const [id, attempt] = argument.split('-')
    Object.assign(review[id], { attempt: +attempt, clay: false })
    drawViews()
  },
  views() {
    const choices = Object.entries(review)
    dialog.close()
    send('views', {
      keep: Object.fromEntries(choices.map(([id, { attempt }]) => [id, attempt])),
      redo: choices.filter(([, { redo }]) => redo).map(([id]) => id),
    })
  },
  rerun: (i) =>
    confirmation(
      `Relancer « ${safe(data.steps[i].name)} » ?`,
      `À refaire : ${data.steps
        .slice(i)
        .map((step) => safe(step.name))
        .join(', ')}. Dans la démo, aucune étape ne sera exécutée.`,
      'reply-rerun',
      'Simuler la reprise',
    ),
  restart: restartForm,
  // Réglages
  settings: () =>
    settingsForm('settings', 'Réglages', [
      ['Profil', ['style', 'validation']],
      ['Dossiers', ['input', 'output']],
      ...data.steps.map((step, i) => [safe(step.name), STEP_UI[i].settings]),
      ['Services', SERVICES],
    ]),
  inspect: (i) => settingsForm('settings', safe(data.steps[i].name), [['', STEP_UI[i].settings]]),
  dirs: () => settingsForm('settings', 'Dossiers', [['', ['input', 'output']]]),
  new() {
    draft = null
    newForm()
  },
  edit: newForm,
  // Navigation
  expand(i) {
    if (!opened.delete(+i)) opened.add(+i)
    render()
  },
  logs() {
    consoleTab = consoleTab ? null : 'Activité'
    render()
  },
  console() {
    consoleTab = 'Activité'
    render()
  },
  log(tab) {
    consoleTab = tab
    render()
  },
  atelier() {
    dialog.close()
    location.hash = 'atelier'
  },
  // Résultats
  files: fileList,
  history: historyList,
  critique: critiqueList,
  image: (id) => popup('Aperçu', `<div class="preview">${pic(id, 'Aperçu du fichier sélectionné')}</div>`, 'wide'),
  faces: () => (data.steps[liveStep()]?.question === 'views' ? viewsForm() : faceGallery('flow')),
  filter: faceGallery,
  gallery: heroGallery,
  pick(i, button) {
    pickedHero = +i
    press(button)
  },
  keep() {
    dialog.close()
    send('hero', { number: pickedHero })
  },
  series: seriesForm,
  // Atelier
  pass: (i) => openPass(+i),
  prev: () => openPass(shownPass > 1 ? shownPass - 1 : data.passes.length),
  next: () => openPass(shownPass < data.passes.length ? shownPass + 1 : 1),
  split: (value) => setSplit(+value),
  // Modèle 3D
  viewer: () => (data.run.model ? showModel() : ACTIONS.image('r' + data.run.pass)),
  download: downloadModel,
  wire(_, button) {
    if (viewer) button.setAttribute('aria-pressed', viewer.wire())
  },
  center: () => viewer?.reset(),
  // Graphe
  plus: () => setZoom(zoom + 0.1),
  minus: () => setZoom(zoom - 0.1),
  fit: fitGraph,
  reset: resetNodes,
}
/** L'envoi des formulaires, par data-kind. */
const SUBMIT = {
  settings(form) {
    const { settings } = data
    for (const [key, text] of form) {
      const value = typed(key, text)
      if (key in PROFILES.Rapide && !form.has('style') && value !== settings[key]) settings.style = CUSTOM
      settings[key] = value
    }
    dialog.close()
    render()
    send('settings', settings)
  },
  new(form, element) {
    draft = { files: element.elements.refs.files }
    form.delete('refs')
    for (const [key, value] of form) draft[key] = key === 'subject' ? value.trim() : typed(key, value)
    const lines = [
      ['Objets', draft.subject],
      ['Références', draft.files.length || 'Aucune'],
      ['Images', `${plural(draft.count, 'proposition', 'propositions')} par objet, ${draft.model}`],
      ['Brut 3D', `GPU ${draft.gpu}, texture ${draft.texture} px`],
      ['Agent', draft.agent],
      ['Sortie', draft.output],
    ]
    popup(
      'Prêt à lancer',
      `<dl class="summary">${lines.map(([label, value]) => `<dt>${label}</dt><dd>${safe(value)}</dd>`).join('')}</dl><p>Dans la démo, aucune tâche réelle ne sera lancée.</p>${footer(btn('edit', '', 'Modifier'), btn('reply-launch', '', 'Simuler le lancement', 'primary'))}`,
    )
  },
  series(form) {
    dialog.close()
    send('series', { subject: form.get('subject').trim() })
  },
  restart(form) {
    dialog.close()
    send('restart', { pass: shownPass, message: form.get('message').trim() })
  },
}

document.addEventListener('click', (e) => {
  const button = e.target.closest('[data-a]')
  if (button) {
    const [, name, argument] = button.dataset.a.match(/^(\w+)-?(.*)$/)
    ACTIONS[name](argument, button)
  } else e.target.closest('.stage:not(.live) .head')?.querySelector('[data-a^=expand]').click()
})
document.addEventListener('change', ({ target }) => {
  const { id, name, form, value } = target
  if (id === 'stepSelect') {
    inspected = +value
    preserving(() => ($('.inspector').outerHTML = inspector()))
  } else if (id === 'reference') {
    reference = value
    render()
  } else if (id === 'refs') showReferences()
  else if (target.closest('.inline')) {
    // Sans redessiner : le bouton que l'on est en train de cliquer disparaîtrait avant de recevoir le clic.
    if (!target.reportValidity()) return
    data.settings[name] = typed(name, value)
    if (name in PROFILES.Rapide) data.settings.style = CUSTOM
  } else if (form?.elements.style) {
    if (name in PROFILES.Rapide) form.elements.style.value = CUSTOM
    if (name === 'style')
      for (const [key, preset] of Object.entries(PROFILES[value] ?? {})) form.elements[key].value = preset
  }
})
document.addEventListener('input', ({ target }) => {
  if (target.id === 'scrub') setSplit(target.value)
})
dialog.addEventListener('submit', (e) => {
  e.preventDefault()
  SUBMIT[e.target.dataset.kind](new FormData(e.target), e.target)
})
dialog.addEventListener('close', () => {
  if (dialog.open) return // déjà rouverte avec un autre contenu : cet événement arrive en retard
  closeViewer()
  dialog.innerHTML = ''
})
// Un clic sur le fond ferme la fenêtre, sauf s'il termine une sélection de texte commencée dedans.
let pressedOutside = false
const isOutside = ({ target, clientX, clientY }) => {
  const box = dialog.getBoundingClientRect()
  return target === dialog && (clientX < box.left || clientX > box.right || clientY < box.top || clientY > box.bottom)
}
dialog.addEventListener('pointerdown', (e) => (pressedOutside = isOutside(e)))
dialog.addEventListener('click', (e) => {
  if (pressedOutside && isOutside(e)) dialog.close()
})
window.addEventListener('hashchange', () => {
  dialog.close()
  consoleTab = null
  render()
})
render()
