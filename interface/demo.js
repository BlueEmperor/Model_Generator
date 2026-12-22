'use strict'
// La simulation, sans serveur, pour essayer la page et la tester : `send` reçoit ses réponses et modifie `data`.
const DEMO = true
const complete = structuredClone(data) // la reconstruction presque finie, d'où sont tirés les autres moments
const inHours = (hours) => Date.now() / 1000 + hours * 3600
const limits = {
  ChatGPT: { windows: [{ name: '5 h', used: 71, reset: inHours(3) }, { name: 'Semaine', used: 59, reset: inHours(120) }] },
  Claude: { windows: [{ name: '5 h', used: 34, reset: inHours(2) }, { name: 'Semaine', used: 96, reset: inHours(160) }] },
  Gemini: { windows: null }, // la lecture a échoué
}
const upTo = (index, ...latest) => [...latest, ...complete.events.slice(index)]
// `step` : l'étape en cours, décrite par `state`. Celles d'avant sont faites, celles d'après à venir.
const MOMENTS = {
  login: {
    label: 'Connexion à Flow',
    step: 0,
    state: { status: 'waiting', question: 'login', finished: 1, summary: '8 idées prêtes', time: '00:41' },
    data: { heroes: [], events: upTo(11, { time: '14:00:41', text: 'Connexion à Google demandée', tool: 'Flow', level: 'warning' }) },
  },
  hero: {
    label: 'Choix du héros',
    step: 0,
    state: { status: 'waiting', question: 'hero', finished: 2, summary: '8 propositions', time: '01:49' },
    data: { events: upTo(11, { time: '14:01:49', text: 'Huit images reçues', tool: 'Flow' }) },
  },
  drive: {
    label: 'Accès à Drive',
    step: 1,
    state: { status: 'waiting', question: 'drive', finished: 2, summary: 'GPU L4 obtenu', time: '00:12' },
    data: { events: upTo(9) },
  },
  raw: {
    label: 'Calcul du brut',
    step: 1,
    state: { status: 'running', finished: 3, summary: 'TRELLIS.2 calcule sur Colab', time: '06:04' },
    data: { events: upTo(9, { time: '14:02:41', text: 'Accès à Drive validé', tool: 'Colab' }) },
    next: 'front',
  },
  front: {
    label: 'Avant de l’objet',
    step: 2,
    state: { status: 'waiting', question: 'front', finished: 1, summary: '6 rendus argile prêts', time: '00:07' },
    data: { events: upTo(8) },
  },
  paint: {
    label: 'Peinture des vues',
    step: 2,
    state: { status: 'running', finished: 2, summary: '3 vues reçues sur 6', time: '00:38' },
    data: { views: complete.views.slice(0, 3), events: upTo(7) },
    next: 'views',
  },
  views: {
    label: 'Choix des vues',
    step: 2,
    state: { status: 'waiting', question: 'views', finished: 3, summary: '6 vues à vérifier', time: '01:10' },
    data: { views: complete.views, events: upTo(7, { time: '14:11:52', text: 'Six vues reçues', tool: 'Flow' }) },
  },
  error: {
    label: 'Erreur',
    step: 2,
    state: {
      status: 'error',
      finished: 2,
      summary: 'Peinture interrompue',
      message: 'Flow est resté inaccessible : la connexion à Google n’a pas été faite en 5 min. Les rendus argile sont gardés.',
      time: '05:07',
    },
    data: { events: upTo(8, { time: '14:16:03', text: 'Flow inaccessible', tool: 'Flow', level: 'error' }) },
  },
  rebuild: { label: 'Reconstruction', step: 3, state: {} },
  done: { label: 'Terminé', step: 4 },
}
let moment = 'rebuild',
  interrupted = null, // l'étape telle qu'elle était avant « Arrêter »
  timer

function goTo(name, { play = false } = {}) {
  clearTimeout(timer)
  moment = name
  const { step, state, data: changes, next } = MOMENTS[name]
  const { settings, asset } = data
  const hero = data.run.hero ?? complete.run.hero
  Object.assign(data, structuredClone(complete), { settings, asset })
  data.run.hero = step === 0 ? null : hero
  if (step < 3) {
    Object.assign(data, { passes: [], critiques: [], views: [], report: null })
    Object.assign(data.run, { pass: 0, model: false })
    if (step === 0) data.run.gpu = null
  }
  Object.assign(data, structuredClone(changes))
  data.steps = data.steps.map((item, i) => {
    if (i < step) return { ...item, status: 'done' }
    if (i > step) return { ...item, status: 'todo', time: '' }
    return { ...item, ...state }
  })
  data.assets[0].status = runStatus()
  render()
  // Après une réponse, la démo enchaîne ; choisie dans le menu, une situation reste affichée.
  if (play && next) timer = setTimeout(goTo, 5000, next, { play })
}
const play = (name) => goTo(name, { play: true })

const REPLIES = {
  login: () => play('hero'),
  hero({ number }) {
    const waiting = data.steps[0].status === 'waiting'
    data.run.hero = number
    if (waiting) play('drive')
    else render()
    notify(`Héros ${pad(number)} retenu dans la démo.`)
  },
  series: () => notify('Nouvelle série simulée.'),
  drive: () => play('raw'),
  front: () => play('paint'),
  views({ keep, redo }) {
    if (!redo.length) {
      play('rebuild')
      return
    }
    for (const view of data.views) {
      view.kept = keep[view.id]
      if (redo.includes(view.id)) view.kept = view.attempts.push({ ...view.attempts.at(-1) }) - 1
    }
    render()
    notify('Nouvel essai simulé, avec la même image.')
  },
  stop() {
    clearTimeout(timer)
    const step = data.steps[liveStep()]
    interrupted = { ...step }
    step.status = 'stopped'
    addEvent('Travail arrêté', 'Démo')
    render()
  },
  resume() {
    if (data.steps[liveStep()].status === 'error') {
      play('paint')
      return
    }
    data.steps[liveStep()] = interrupted
    addEvent('Travail repris', 'Démo')
    render()
  },
  restart({ pass, message }) {
    data.passes.length = pass
    data.critiques = data.critiques.filter((critique) => critique.pass < pass)
    Object.assign(data.steps[REBUILD], { status: 'running', finished: 1, summary: `Passe ${pad(pass, 3)}` })
    Object.assign(data.run, { pass, model: false })
    data.report = null
    addEvent(`Reprise à la passe ${pad(pass, 3)}${message ? ` : « ${message} »` : ''}`, 'Reconstruction')
    render()
    notify('Reprise simulée · Choisis un moment de la démo pour retrouver toutes les passes.')
  },
  rerun({ step }) {
    play(['hero', 'drive', 'front', 'rebuild'][step])
    notify('Relance simulée · Aucun fichier modifié.')
  },
  launch: () => notify('Simulé · Aucune tâche lancée.'),
  settings: () => {},
}
/** Transmet une réponse ou un ordre de l'utilisateur. */
function send(name, content = {}) {
  REPLIES[name](content)
}
function addEvent(text, tool) {
  data.events.unshift({ time: new Date().toLocaleTimeString('fr-FR'), text, tool })
}
const demoMenu = () =>
  `<div class="online row"><i></i> Démo ${listButton('moment', 'Scénario', moment,
    Object.entries(MOMENTS).map(([value, { label }]) => ({ value, text: label })), goTo)}</div>`
const showAsset = () => {}
/** Le modèle pèse 7 Mo en texte : chargé au premier besoin seulement. */
async function modelBytes() {
  await loadScript('media/robot.js')
  return Uint8Array.from(atob(window.robotGLB), (c) => c.charCodeAt(0)).buffer
}
