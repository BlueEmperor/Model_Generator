'use strict'
// La vraie pipeline, derrière server.py. demo.html charge data.js et demo.js à la place de ce fichier.
const DEMO = false
const data = { agents: {}, envelope: '', machine: {}, projects: [], project: '', assets: [], asset: null, queue: [], paused: false, held: null, limits: {}, flux: { models: [], model: '', state: 'off', error: '' } }

let shown = { project: '', asset: '' }, // ce que cette page affiche ; vides : la dernière sélection
  loaded = false,
  offline = false,
  redraw = false, // même si rien n'a changé : une valeur refusée doit reprendre l'ancienne
  unsaved = 0, // saisies et sélections que le serveur n'a pas encore reçues
  turn = 0, // change à chaque ordre : une lecture commencée avant est périmée
  gesture = false // redessiner couperait un clic, un glisser ou un accent en cours de frappe
for (const start of ['pointerdown', 'compositionstart']) addEventListener(start, (e) => (gesture = !e.button), true) // pas le clic droit : son menu avale la fin du geste
for (const end of ['pointerup', 'pointercancel', 'blur', 'compositionend']) addEventListener(end, () => (gesture = false))

/** Lit l'état du serveur. `now` : l'appelant a besoin du nouvel objet, même pendant un geste. */
async function refresh(now = false) {
  const started = turn
  let next
  try {
    const response = await fetch('data?' + new URLSearchParams(shown))
    if (!response.ok) return
    next = { ...(await response.json()), limits }
  } catch {
    return connection(false)
  }
  connection(true)
  const field = document.activeElement
  const unconfirmed = field.matches('.inline input') && field.value !== String(values()[field.name] ?? '')
  if (unsaved || started !== turn || (!now && (gesture || trigger || unconfirmed))) return
  // La description en cours de frappe est déjà à l'écran : la redessiner ferait perdre « Annuler ».
  const typing = field.name === 'description'
  const text = (state) => JSON.stringify(state, (key, value) => (typing && key === 'description' ? undefined : value))
  // Le détail de l'objet affiché remplace son résumé : la page le reconnaît dans la liste.
  const index = next.assets.findIndex((a) => a.slug === next.asset?.slug)
  if (index >= 0) next.assets[index] = next.asset
  // Une image de plus ne doit pas reconstruire l’Atelier ou la Pipeline.
  const same = loaded && !redraw && text({ ...data, ...next, flux:data.flux }) === text(data)
  const fluxChanged = text(next.flux) !== text(data.flux)
  announce(next)
  Object.assign(data, next)
  shown = { project: data.project, asset: data.asset?.slug ?? '' }
  if (same && !now) {
    if (fluxChanged) {
      if (flux.page.isConnected) flux.sync()
      else flux.leave()
    }
    return
  }
  loaded = true
  redraw = false
  closeList() // une liste ouverte empêcherait de redessiner
  render()
}
let finished = [] // depuis que la page n'est plus regardée : une seule notification pour tout un lot
addEventListener('focus', () => (finished = []))
/** Notifie ce qui a changé pendant que la page n'est pas regardée. Le `tag` évite qu'un second onglet le répète. */
function announce(next) {
  if (!loaded || !next.machine.notifications || document.hasFocus()) return
  const state = (a) => [a.run.id, runStatus(a), a.steps[liveStep(a)]?.question].join(' ')
  const tell = (title, body, asset, tag = `${asset.slug} ${state(asset)}`) => {
    const notification = new Notification(title, { body, tag })
    notification.onclick = () => {
      focus()
      visit(asset.slug)
      notification.close()
    }
  }
  for (const asset of next.assets) {
    const before = findAsset(asset.slug)
    const status = runStatus(asset)
    if (!before || state(before) === state(asset)) continue
    if (['waiting', 'error'].includes(status)) tell(`${STATUS[status].label} · ${asset.name}`, operation(asset), asset)
    if (status === 'done' && asset.group) tell('Série prête · ' + asset.name, 'Choisis tes variantes', asset)
    else if (status === 'done') {
      finished.push(asset.name)
      tell(plural(finished.length, 'objet terminé', 'objets terminés'), finished.join(', '), asset, 'finished')
    }
  }
}
function connection(works) {
  if (offline === !works) return
  offline = !works
  closeList()
  if (loaded) render()
  else if (offline) app.innerHTML = `<main class="welcome"><p>${OFFLINE}</p></main>`
}
const OFFLINE = 'Le serveur ne répond pas. Relance « uv run main.py ».'
const corner = () => (offline ? `<div class="online row" role="alert">${OFFLINE}</div>` : '')

async function watch() {
  try {
    await refresh()
    loadLimits()
  } catch (error) {
    console.error(error) // une erreur d'affichage ne doit pas couper la page du serveur
  }
  setTimeout(watch, 1000)
}

// Ce qui s'affiche sans attendre la réponse, et attend le retour du serveur au lieu de se perdre.
const SAVED = { edit: (a) => a, settings: (a) => a.settings, machine: () => data.machine }
const SLOW = new Set(['stop', 'relocate', 'removeOld', 'cleanDrive']) // rendre un GPU, copier un projet ou joindre Drive est long : la suite n'attend pas
let last = Promise.resolve()

/** Transmet un ordre, après ceux d'avant. Rend la raison d'un refus, une fois la page à jour. */
function send(name, content = {}) {
  if (name === 'ui') return handleUI(content)
  turn++
  const held = name in SAVED || name === 'select'
  if (held) unsaved++
  if (name in SAVED) Object.assign(SAVED[name](findAsset(content.asset)), content.changes)
  const result = last.then(async () => {
    const answer = await post(name, content)
    if (held) unsaved--
    turn++
    if (name === 'select' && !answer.error) shown = { project: content.project, asset: content.asset ?? '' }
    if (answer.project || answer.asset) shown = { project: answer.project ?? '', asset: answer.asset ?? '' }
    if (answer.copy) copyForm(content.path, answer.copy)
    if (answer.old) movedForm(answer.old)
    if (answer.error) redraw = true
    if (!(name in SAVED && unsaved)) await refresh(name === 'select' || !!(answer.project || answer.asset)) // une saisie suit : cette lecture serait jetée, et la retarderait
    if (answer.error) notify(answer.error)
    return answer.error
  })
  if (!SLOW.has(name)) last = result.catch(() => {})
  return result
}
async function post(name, content) {
  try {
    await attach(content)
  } catch {
    return { error: 'Un des fichiers ajoutés n’est plus lisible.' }
  }
  let response
  try {
    response = await fetch('send/' + name, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(content) })
  } catch {
    connection(false)
    if (!(name in SAVED)) return { error: OFFLINE }
    await new Promise((resolve) => setTimeout(resolve, 1000))
    return post(name, content)
  }
  return response.json().catch(() => ({ error: 'Le serveur a refusé cette demande.' }))
}
/** Les fichiers ajoutés dans la page partent avec leur contenu ; celles du serveur gardent leur adresse. */
async function attach({ references, file, changes, objects = [] }) {
  const lists = [references, file && [file], changes?.references, ...objects.map((one) => one.references)]
  for (const image of lists.flat()) {
    if (!image?.url.startsWith('blob:')) continue
    image.url = await dataURL(await (await fetch(image.url)).blob())
  }
}
const dataURL = (blob) =>
  new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result)
    reader.onerror = reject
    reader.readAsDataURL(blob)
  })

/** Les images de l'écran Flux, dessinées par services/flux.py. Hors de `send` : une image est longue, et les ordres ne doivent pas l'attendre. */
const fluxServer = {
  initial: [],
  image: (name, favorite) => ({ url: 'feed/' + name, name, favorite }),
  status: () => data.flux,
  async load(model) {
    const { error } = await post('fluxLoad', { model })
    await refresh(true)
    if (error) throw new Error(error)
  },
  async idle(minutes) {
    const { error } = await post('fluxIdle', { minutes })
    await refresh(true)
    if (error) throw new Error(error)
  },
  async unload(instance = data.flux.instance, series) {
    const { error } = await post('fluxUnload', { instance, series })
    await refresh(true)
    if (error) throw new Error(error)
  },
  async gallery(trash = false, after = "") {
    const rows = await ask('feed', trash ? {details:1, trash:1} : {details:1, after})
    return rows.map(({name, favorite, meta}) => ({...this.image(name, favorite), meta, trash,
      url: 'feed/' + name + (trash ? '?trash=1' : '')}))
  },
  styles: () => ask('feed-styles', {}),
  async saveStyle(content) {
    const result = await post('fluxStyle', content)
    if (result.error) throw new Error(result.error)
    return result
  },
  collections: () => ask('feed-collections', {}),
  async collection(content) {
    const result = await post('fluxCollection', content)
    if (result.error) throw new Error(result.error)
    return result
  },
  async explore(name, enlarge) {
    const result = await post(enlarge ? 'fluxUpscale' : 'fluxAnalyse', { name })
    if (result.error) throw new Error(result.error)
    return enlarge ? {...this.image(result.name, false), meta: result.meta} : result
  },
  pipeline: content => send('fluxHero', content),
  async change(images, action) {
    const { error } = await post('fluxImages', { names: images.map(item => item.name), action })
    if (error) throw new Error(error)
  },
  async zip(images, trash) {
    const response = await fetch('send/fluxZip', {
      method: 'POST', headers: {'Content-Type':'application/json'},
      body: JSON.stringify({names: images.map(item => item.name), trash})
    })
    if (!response.ok) throw new Error((await response.json()).error)
    const link = document.createElement('a')
    link.href = URL.createObjectURL(await response.blob())
    link.download = 'flux-' + images.length + '-images.zip'
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 30000)
  },
  async series(action, content) {
    const file = content.reference
    if (file) content.reference = { name: file.name, url: await dataURL(file) }
    turn++
    const { error } = await post(action, content)
    turn++
    await refresh(true)
    if (error) throw new Error(error)
  },
  async improve(prompt) {
    const answer = await post('fluxPrompt', { prompt })
    if (answer.error) throw new Error(answer.error)
    return answer.prompt
  },
  async favorite({ name, favorite }) {
    const { error } = await post('fluxFavorite', { name, favorite })
    if (error) throw new Error(error)
  },
}

/** Les limites de l'abonnement, si elles sont dépliées : relues toutes les 15 s, jamais deux lectures à la fois (chacune lance le CLI de l'agent). */
const limits = {} // { fournisseur: { next, windows } } ; `windows` : null si la lecture a échoué
async function loadLimits() {
  const { agent } = values()
  if (!agent || !$('.limits[open]') || document.hidden || Date.now() < limits[agent]?.next) return
  const next = Date.now() + 15_000
  const entry = (limits[agent] = { ...limits[agent], next: Infinity })
  try {
    const response = await fetch('limits?' + new URLSearchParams({ agent }))
    entry.windows = response.ok ? await response.json() : null
  } catch {
    entry.windows = null
  }
  entry.next = next
  // Seulement ce bloc : tout redessiner fermerait une liste ouverte dans la fenêtre.
  const block = (revision ? dialog : app).querySelector('.quotas')
  if (block) block.outerHTML = quotas()
}
/** Lit ce que le serveur n'envoie qu'à la demande : history, storage, drive, ou data pour un autre objet. */
async function ask(name, params) {
  const response = await fetch(name + '?' + new URLSearchParams(params))
  if (!response.ok) throw new Error(name + ' : ' + response.status)
  return response.json()
}
/** `which` : un numéro de passe ou 'raw' ; vide, le modèle livré. */
async function modelBytes(asset = data.asset, which = '') {
  const response = await fetch('model/' + encodeURIComponent(asset.slug) + (which && '/' + which))
  if (!response.ok) throw new Error('GLB : ' + response.status)
  return response.arrayBuffer()
}
