'use strict'
const $ = (s) => document.querySelector(s)
const $$ = (s) => document.querySelectorAll(s)
const app = $('#app'),
  dialog = $('#dialog'),
  toast = $('#toast')
const SCREENS = { pipeline: 'PanelsTopLeft', suivi: 'Activity', atelier: 'Columns2', flux: 'Flux' }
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
  waiting: { label: 'À valider', icon: 'CircleHelp' },
  stopped: { label: 'Arrêtée', icon: 'Square' },
  error: { label: 'Échec', icon: 'TriangleAlert' },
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
  hero: { title: 'Choisis le héros', text: 'Il fixe la forme et les couleurs de tout le reste.', button: 'Choisir le héros', open: heroGallery },
  drive: {
    title: 'Autorise l’accès à Drive',
    text: 'Google redemande ton accord à chaque session Colab.',
    button: 'Donner l’accès',
    open: driveForm,
  },
  front: { title: 'Confirme l’avant de l’objet', text: 'Les six vues seront peintes d’après cette orientation.', button: 'Choisir l’avant', open: frontForm },
  views: { title: 'Vérifie les vues', text: 'Garde celles qui te vont, ou demande un nouvel essai.', button: 'Vérifier les vues', open: viewsForm },
}
// Ce que la page ajoute à chaque étape : icône, réglages et bouton des trois premières.
const STEP_UI = [
  { icon: 'Images', settings: ['model', 'count', 'cut'], action: 'gallery', actionLabel: 'Choisir le héros' },
  { icon: 'Box', settings: ['where', 'raw', 'gpu', 'quality', 'texture', 'faces'], action: 'viewer-raw', actionLabel: 'Voir le brut' },
  { icon: 'Scan', settings: ['clay', 'iou', 'autoViews'], action: 'faces', actionLabel: 'Vérifier les vues' },
  { icon: 'Boxes', settings: ['agent', 'agentModel', 'effort'] },
]
const REBUILD = 3 // indice de la reconstruction
const SERVICES = ['blender', 'agy', 'chrome', 'port', 'profile', 'retry', 'wait']
// Une liste d'options, un nombre borné, ou un texte libre.
const FIELDS = {
  autoViews:{label:"Validation"},
  output: { label: 'Copie du GLB', placeholder: 'Aucune · Ex. ~/Modèles' },
  mode: { label: 'Point de départ', options: ['ideas', 'direct'] },
  model: { label: 'Modèle d’image', options: ['Nano Banana 3', 'Nano Banana 2.1', 'Nano Banana 2 Lite'] },
  count: { label: 'Propositions', min: 1, max: 8 },
  cut: { label: 'Détourage' },
  where: { label: 'Calcul du brut', options: ['local', 'colab'] },
  raw: { label: 'Modèle 3D', options: ['TRELLIS.2', 'Pixal3D'] },
  gpu: { label: 'Priorité GPU', options: ['L4 → A100', 'A100 → L4', 'L4', 'A100'] },
  texture: { label: 'Texture', options: ['1024', '2048', '4096'] },
  faces: { label: 'Faces cibles', min: 1000, max: 5000000 },
  clay: { label: 'Rendu argile', options: ['1024', '2048', '4096'] },
  iou: { label: 'Seuil silhouette', min: 0, max: 1, step: 0.01 },
  agent: { label: 'Fournisseur', options: ['ChatGPT', 'Claude', 'Gemini'] },
  agentModel: { label: 'Modèle' }, // options selon le fournisseur : data.agents
  effort: { label: 'Réflexion' }, // et selon le modèle
  blender: { label: 'Blender' },
  agy: { label: 'Antigravity' },
  chrome: { label: 'Chrome' },
  port: { label: 'Port de Chrome', min: 1, max: 65535 },
  profile: { label: 'Profil Chrome' },
  quality: { label: 'Résolution', options: ['512', '1024_cascade', '1536_cascade'] },
  retry: { label: 'Pause GPU (s)', min: 1, max: 7200 },
  wait: { label: 'Attente max. (s)', min: 1, max: 86400 },
}

let screen = 'pipeline',
  consoleTab = null, // onglet ouvert de la console, ou null
  shownPass = 0, // passe affichée dans l'Atelier
  latestPass = 0, // la dernière passe connue : l'Atelier la suit s'il l'affichait
  shownSlug = null, // l'objet affiché au dernier dessin
  reference = 'hero', // ce à quoi l'Atelier la compare
  split = 49; // position du curseur de comparaison, en %
const safe = (s) =>
  String(s).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;')
const pad = (n, size = 2) => String(n).padStart(size, '0')
const plural = (n, one, many) => `${n} ${n > 1 ? many : one}`
const percent = (n) => n.toFixed(1).replace('.', ',') + ' %'
const ratio = (n) => n.toFixed(3).replace('.', ',')
const integer = (n) => n.toLocaleString('fr-FR')

const ic = (name, size = 17, cls = '') =>
  `<svg class="${cls}" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name]}</svg>`
/** `action` : une clé de ACTIONS, suivie si besoin de « -argument ». `label` est du HTML. */
const btn = (action, icon, label = '', cls = '', title = '', attributes = '') =>
  `<button type="button" class="${cls} ${icon && !label ? 'icon' : ''}" data-a="${safe(action)}" ${title ? `title="${safe(title)}" aria-label="${safe(title)}"` : ''} ${attributes}>${icon ? ic(icon) : ''}${label}</button>`
const pressed = (on) => `aria-pressed="${on}"`
const mark = `<svg width="33" height="36" viewBox="0 0 36 38" fill="currentColor"><path d="M1 10 18 0l17 10-7 4L18 8l-10 6z"/><path d="M1 13l7 4v7l8.5 5V37L1 28zM35 13l-7 4v7l-8.5 5V37L35 28z"/><path d="m18 11 7.5 4.5-7.5 4.3-7.5-4.3zM10.5 18l6 3.5v5l-6-3.5zM25.5 18l-6 3.5v5l6-3.5z"/></svg>`
const statusIcon = (status) => ic(STATUS[status].icon, 17, status === 'running' ? 'spin' : '')
const axes = `<svg class="axes" width="57" height="54" viewBox="0 0 57 54"><g stroke-width="1.5"><path stroke="#68b8ff" d="M25 29V11"/><path stroke="#ef848c" d="M25 29l19 8"/><path stroke="#81d69a" d="M25 29 10 39"/></g><circle cx="25" cy="29" r="3" fill="#aaa"/><g font-size="10" font-weight="600"><text x="22" y="10" fill="#68b8ff">Z</text><text x="45" y="42" fill="#ef848c">X</text><text x="2" y="45" fill="#81d69a">Y</text></g></svg>`
const NO_PASS = 'Aucune passe pour l’instant'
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
  closeList()
  document.body.append(optionsBox)
  dialog.scope = target()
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
function confirmation(title, text, action, label) {
  popup(title, `<p>${text}</p>${footer(cancel(), btn(action, '', label, 'primary'))}`)
}
function restartForm() {
  const asset = data.asset
  const { run, passes } = asset
  const next = shownPass + 1,
    last = passes.length
  const later = next > last ? '' : next === last ? `La passe ${pad(last)}` : `Les passes ${pad(next)} à ${pad(last)}`
  const model = run.model ? 'le modèle livré et son rapport' : ''
  const removed = [later, model].filter(Boolean).join(', ')
  const single = next === last && !model
  popup(
    `Repartir de la passe ${pad(shownPass)}`,
    `<form data-kind="restart"><input type="hidden" name="pass" value="${shownPass}"><p>L’agent reprend le script de cette passe et sait où il en est dans la procédure.${runStatus() === 'running' ? ' Le travail en cours sera arrêté sur cet objet.' : ''}</p>
 ${removed ? `<p>${removed[0].toUpperCase() + removed.slice(1)} ${single ? 'va' : 'vont'} dans <code>${safe(asset.slug)}/archives/</code>, que l’agent ne voit pas. Tu pourras ${single ? 'la' : 'les'} récupérer.</p>` : ''}
 <label>Message pour l’agent (facultatif)<textarea name="message" rows="4" placeholder="Ex. Affine la lame, et garde les pieds comme ils sont."></textarea></label>
 ${footer(cancel(), submit('Relancer l’agent'))}</form>`,
  )
}
function loginForm() {
  popup(
    'Connecte-toi à Google',
    `<ol class="howto"><li>Va dans la fenêtre Chrome qui vient de s’ouvrir.</li><li>Connecte-toi au compte qui a ton abonnement à Flow.</li><li>C’est tout : la pipeline le détecte et continue seule.</li></ol><p>Sans connexion au bout de 5 min, l’étape s’arrête et tu pourras la relancer.</p>${footer(btn('close', '', 'Fermer'), DEMO ? btn('reply-login', '', 'Simuler la connexion', 'primary') : '')}`,
  )
}
function driveForm() {
  popup(
    'Autorise l’accès à Drive',
    `<ol class="howto"><li>Google a ouvert une page dans ton navigateur. Sinon, <a class="link" target="_blank" rel="noreferrer" href="${safe(data.asset.steps[1].url ?? '#')}">ouvre-la ici</a>.</li><li>Choisis le compte où se trouve ton Drive, puis accepte.</li><li>Reviens ici et confirme.</li></ol><p>Sans réponse au bout de 5 min, le GPU est rendu et l’étape s’arrête.</p>${footer(cancel(), btn('reply-drive', 'Check', 'J’ai autorisé l’accès', 'primary'))}`,
  )
}
function frontForm() {
  const pickedFront = panels().front
  const choice = ([id], i) =>
    `<button type="button" data-a="face-${id}" ${pressed(id === pickedFront)}>${pic('clay_' + id)}<span>Rendu ${i + 1}</span></button>`
  popup(
    'Où est l’avant de l’objet ?',
    `<p>Clique sur le rendu qui montre l’objet de face.</p><div class="front"><figure>${pic('hero', 'Le héros')}<figcaption>Le héros</figcaption></figure><div class="choices">${FACES.slice(0, 4).map(choice).join('')}</div></div>${footer(cancel(), btn('front', 'Check', 'Confirmer l’avant', 'primary'))}`,
    'wide',
  )
}
const FILTERS = { flow: ['Flow', ''], clay: ['Argile', 'clay_'], grid: ['Grille', 'grid'] } // nom, préfixe des images
function faceGallery(filter) {
  const prefix = FILTERS[filter][1]
  const tabs = Object.entries(FILTERS).map(([key, [label]]) => btn('filter-' + key, '', label, '', '', pressed(key === filter)))
  const shown = FACES.filter(([id]) => has(prefix + id))
  const face = ([id, label]) =>
    `<button type="button" data-a="image-${prefix + id}">${pic(prefix + id)}<span>${label} ${ic('Maximize2', 14)}</span></button>`
  popup('Vues de détail', `<div class="row">${tabs.join('')}</div><div class="choices faces">${shown.map(face).join('') || '<p>Aucune image pour l’instant.</p>'}</div>`, 'wide')
}
function fileList() {
  const asset = data.asset
  const { run, heroes, passes, critiques, defects } = asset
  const files = [
    heroes.length && ['gallery', 'Images', 'proposals/', plural(heroes.length, 'image', 'images')],
    run.hero && ['image-hero', 'Image', 'hero_cut.png', 'Héros'],
    images(1).length && ['viewer-raw', 'Box', 'trellis/', 'Vue 3D'],
    images(2).length && ['faces', 'Images', 'views/', plural(images(2).length, 'vue', 'vues')],
    passes.length && ['atelier', 'History', 'rebuild/passes/', plural(passes.length, 'passe', 'passes')],
    critiques.length && ['critique', 'FileText', 'rebuild/critique_*.md', plural(critiques.length, 'critique', 'critiques')],
    defects.length && ['critique', 'TriangleAlert', 'rebuild/defauts.md', defectSummary()],
    data.asset.report && ['report', 'FileText', 'rebuild/report.md', 'Rapport'],
    run.model && ['viewer', 'Box', 'rebuild/model.glb', 'Vue 3D'],
  ].filter(Boolean)
  popup(
    'Fichiers',
    `<p>objets/${safe(asset.slug)}/</p><div class="files">${files.map(([action, icon, path, note]) => btn(action, icon, `${path}<small>${note}</small>`)).join('') || '<p>Aucun fichier pour l’instant.</p>'}</div>${run.model ? btn('download', 'Download', 'Télécharger model.glb', 'primary') : ''}`,
  )
}
/** Une fenêtre dont le contenu est lu à la demande : `show` le met en forme. */
async function lookup(title, name, params, show, cls) {
  popup(title, '<p>Lecture en cours…</p>', cls)
  const waiting = $('.dbody')
  const body = await ask(name, params).then(show, (error) => {
    console.warn(error)
    return `<p>${name === 'drive' ? 'Drive ne répond pas' : 'Le serveur ne répond pas'}. Rien n’a été modifié.</p>${footer(btn('close', '', 'Fermer'), btn(name, 'RotateCcw', 'Réessayer', 'primary'))}`
  })
  if (waiting.isConnected) popup(title, body, cls)
}
let past = [] // les reprises montrées par l’historique
function historyList() {
  const asset = data.asset
  const pass = ({ score }, i) =>
    btn('pass-' + (i + 1), 'History', `Passe ${pad(i + 1)}<small>${percent(score)}</small>`)
  const reprise = ({ id, date, steps, used, passes, score, picture, blocker }) => {
    const when = new Date(date * 1000).toLocaleString('fr-FR', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })
    const settings = steps.filter((i) => STEP_UI[i].settings.every((key) => key in used)).map((i) => safe(summary(i, used)))
    const result = [passes && plural(passes, 'passe', 'passes'), score != null && percent(score)].filter(Boolean).join(' · ')
    return `<article class="row past">${picture ? `<img src="${safe(picture)}" alt="">` : ''}<div class="grow"><b>Reprise ${safe(id.split('_')[1])} · ${when}</b>
      <p>${steps.map((i) => safe(asset.steps[i].name)).join(' · ')}${result ? ' · ' + result : ''}</p>${settings.map((text) => `<small>${text}</small>`).join('')}
      ${blocker ? `<p class="notice">${safe(blocker)}</p>` : ''}</div>${btn('archive-' + id, 'RotateCcw', 'Restaurer', 'border', '', blocker ? 'disabled' : '')}</article>`
  }
  lookup(`Historique · ${safe(asset.name)}`, 'history', { asset: asset.slug }, (list) => {
    past = list
    return `<div class="files">${asset.passes.map(pass).join('') || `<p>${NO_PASS}</p>`}</div>
      <h3>Anciennes reprises</h3>${list.map(reprise).join('') || '<p>Rien n’a encore été remplacé sur cet objet.</p>'}`
  })
}
function archiveForm(id) {
  const { steps, gallery } = past.find((one) => one.id === id)
  popup('Restaurer cette reprise ?', `<p>Reviennent : ${steps.map((i) => safe(data.asset.steps[i].name)).join(' · ')}. Ce qu’ils remplacent rejoint l’historique.</p>
    ${consequences(steps[0], { images: gallery, launch: false })}${footer(cancel(), btn('restoreArchive-' + id, 'RotateCcw', 'Restaurer', 'primary'))}`)
}
const defectSummary = ({ defects } = data.asset) => `${plural(defects.filter((defect) => defect.open).length, 'défaut ouvert', 'défauts ouverts')} sur ${defects.length}`
/** La liste suivie par les critiques : les défauts ouverts d’abord, les plus importants en tête. */
function defectList() {
  const { defects } = data.asset
  if (!defects.length) return ''
  const sorted = defects.toSorted((a, b) => b.open - a.open || a.priority - b.priority || a.number - b.number)
  const line = ({ number, priority, expected, state, open }) =>
    `<li class="${open ? 'open' : ''}"><b>N° ${safe(number)} · Priorité ${safe(priority)}</b><span>${safe(state || 'État non précisé')}</span><p>${safe(expected)}</p></li>`
  return `<h3>${defectSummary()}</h3><ul class="defects">${sorted.map(line).join('')}</ul>`
}
function critiqueList() {
  const critique = ({ number, pass, text }) =>
    `<h3>Critique ${number}</h3><p class="plain">${safe(text)}</p>${data.asset.passes[pass - 1] ? btn('pass-' + pass, 'Columns2', 'Examiner la passe ' + pad(pass), 'border') : ''}`
  popup('Critiques indépendantes', `<div class="crit">${defectList()}${data.asset.critiques.map(critique).join('') || '<p>Aucune critique pour l’instant.</p>'}</div>`)
}

Object.assign(STATUS,{
 draft:{label:'Brouillon',icon:'FileText'},blocked:{label:'Prérequis manquant',icon:'Circle'},
 ready:{label:'Prête',icon:'Play'},queued:{label:'En file',icon:'Clock3'},
 stopping:{label:'Arrêt en cours',icon:'LoaderCircle'},
})
Object.assign(icons,{
 Cloud:'<path d="M7 19a5 5 0 0 1-.6-9.9A6.5 6.5 0 0 1 19 10.6 4.3 4.3 0 0 1 18 19z"/>',
 HardDrive:'<rect x="3" y="13" width="18" height="7" rx="2"/><path d="m3.6 13.6 3-8.2A2 2 0 0 1 8.500 4h7a2 2 0 0 1 1.900 1.400l3 8.200M7 16.500h.01M11 16.500h.01"/>',
 More:'<path stroke-width="4" d="M5 12h.01M12 12h.01M19 12h.01"/>',
 Search:'<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/>',
 Gear:'<circle cx="12" cy="12" r="3.3"/><path d="m9 4 1-2h4l1 2 2 1 2-.2 2 3.5-1.5 2v3.4l1.5 2-2 3.5-2-.2-2 1-1 2h-4l-1-2-2-1-2 .2-2-3.5 1.5-2v-3.4L3 8.3l2-3.5 2 .2z"/>',
 Copy:'<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M15 5V3H4Q3 3 3 4v11h2"/>',
 Select:'<rect x="3" y="3" width="18" height="18" rx="4"/><path d="m7 12 3 3 7-7"/>',
 Link:'<path d="M9 15l6-6m-4-3 2-2a5 5 0 0 1 7 7l-3 3M7 10l-3 3a5 5 0 0 0 7 7l3-3"/>'
})
const findAsset=id=>data.assets.find(a=>a.slug===id)
const project=(id=data.project)=>data.projects.find(p=>p.id===id)
const library=()=>data.assets.filter(a=>a.project===data.project&&!a.trashed)
const liveStep=(a=data.asset)=>a.steps.findIndex(s=>s.status!=='done')
const runStatus=(a=data.asset)=>a.steps[liveStep(a)]?.status??'done'
const interventions=()=>data.assets.filter(a=>!a.trashed&&['waiting','error'].includes(runStatus(a)))
const has=(id,a=data.asset)=>!!id&&!a?.missing.includes(id)&&(DEMO||(id==='hero'?a.thumb:id) in a.media)
const imageURL=(id,a=data.asset)=>a?.media[id]??`media/${id}.webp`
function pic(id,alt='',a=data.asset){
 if(id==='hero'&&a?.thumb&&!a.media.hero)id=a.thumb // détouré si possible, sinon la proposition choisie
 return has(id,a)?`<img draggable="false" src="${safe(imageURL(id,a))}" alt="${safe(alt)}">`:`<span class="missing">${ic('Image')}Image absente</span>`
}
const target=(a=data.asset)=>({project:a?.project??data.project,asset:a?.slug,run:a?.run.id})
const command=(name,body={},a=data.asset)=>send(name,{...target(a),...body})
/** La fenêtre reste ouverte si la demande est refusée. Rend la raison du refus. */
async function confirmAction(name,body={}){
 const content=$('.dbody'),button=content.querySelector('.dfoot .primary')
 if(button)button.disabled=true // un second clic ferait deux demandes
 const refused=await send(name,{...dialog.scope,...body})
 if(refused){if(button)button.disabled=false}
 else if(content.isConnected)dialog.close()
 return refused
}
function header(){
 const count=interventions().length+(data.held?1:0)
 const links=Object.entries(SCREENS).map(([name,icon])=>`<a href="#${name}" ${name===screen?'aria-current="page"':''}>${ic(icon,16)}${name[0].toUpperCase()+name.slice(1)}${name==='suivi'&&count?`<b aria-label="${count} interventions">${count}</b>`:''}</a>`)
 return `<header><div class="brand">${mark}<span>Model Generator</span><small>V2</small></div>
 <nav aria-label="Écrans">${links.join('')}</nav>
 <div class="row tools">${screen==='pipeline'?btn('drawer','PanelLeft','','drawerButton','Bibliothèque'):''}
 ${screen==='atelier'&&library().length?listButton('assetSelect','Objet',data.asset.slug,library().filter(a=>!a.group).map(a=>({value:a.slug,text:displayName(a),hint:STATUS[runStatus(a)].label})),selectObject):''}
 ${screen!=='flux'&&project()?btn('new','Plus','Nouvel objet','primary quick'):''}${btn('services','Gear','','','Réglages de la machine')}</div></header>`
}
function dock(){
 const events=data.asset?.events??[]
 const latest=events[0]
 return `<footer>${btn('logs','Terminal','Console '+ic(consoleTab?'ChevronDown':'ChevronUp',14),'','',`aria-expanded="${!!consoleTab}"`)}
 ${latest?`<span class="sep"></span>${btn('console','Activity',`<span>${safe(latest.text)}</span>`,'latest')}`:''}
 <div class="grow"></div>${corner()}</footer>`
}
// L’objet reste l’unité de navigation. Les choix inachevés survivent à un détour par un autre écran.
const panelState=new Map()
function panels(a=data.asset){
 const step=liveStep(a)
 let state=panelState.get(a.slug)
 if(!state){
  state={opened:new Set(),settings:new Set(),selected:new Set(),front:'front',review:{},scroll:0}
  panelState.set(a.slug,state)
 }
 if(state.version!==a.version)Object.assign(state,{version:a.version,selected:new Set(),front:'front',review:{}}) // d’autres résultats
 if(state.step!==step){
  if(state.step!=null)state.opened.delete(state.step)
  state.step=step
  state.opened.add(step<0?3:step)
 }
 return state
}
function resetUI(){
 dialog.close()
 shownSlug=null
 panelState.clear()
 resetNavigation()
 consoleTab=null
}
// Conserver aussi les défilements horizontaux et la valeur non validée d’un champ numérique.
function preserving(draw){
 const el=document.activeElement
 const key=el.id?'#'+CSS.escape(el.id):el.name?`[name="${CSS.escape(el.name)}"]`:el.dataset.a?`[data-a="${CSS.escape(el.dataset.a)}"]`:null
 const rank=key?[...$$(key)].indexOf(el):-1
 const offsets=[...$$('main,aside,.tree,.atelier,.studio,.report,.film,.console,.console>.row,dialog,textarea')].map(e=>[e.scrollLeft,e.scrollTop])
 const selection=[el.selectionStart,el.selectionEnd,el.selectionDirection]
 const unfolded=[...$$('details')].map(e=>e.open)
 draw()
 const details=$$('details')
 if(details.length===unfolded.length)details.forEach((e,i)=>e.open=unfolded[i])
 if(!el.isConnected){
  const next=(key&&$$(key)[rank])??(dialog.open?$('[data-a=close]'):$('nav [aria-current]'))
  if(next){
    if(el.matches('input:not([type=file]),textarea')&&next.name===el.name&&next.tagName===el.tagName){
      next.value=el.value
      if(selection[0]!=null)next.setSelectionRange(...selection)
    }
    next.focus({preventScroll:true})
  }
 }
 $$('main,aside,.tree,.atelier,.studio,.report,.film,.console,.console>.row,dialog,textarea').forEach((e,i)=>{if(offsets[i])e.scrollTo(...offsets[i])})
}
function render(){
 if(trigger)return
 const wanted=location.hash.slice(1)
 if(wanted==='graphe')history.replaceState(null,'','#suivi')
 screen=wanted==='graphe'?'suivi':Object.hasOwn(SCREENS,wanted)?wanted:'pipeline'
 document.documentElement.className=screen
 const a=data.asset
 const changed=shownSlug!==a?.slug
 if(changed){
  if(shownSlug&&panelState.has(shownSlug))panelState.get(shownSlug).scroll=$('main')?.scrollTop??0
  shownPass=0
  reference='hero'
  shownSlug=a?.slug
 }
 if(a){
   if(!a.passes[shownPass-1]||shownPass===latestPass)shownPass=a.run.pass
   latestPass=a.run.pass
   if(+reference.slice(1)>a.passes.length)reference='hero'
 }
 document.title=(interventions().length||data.held?'À toi · ':'')+'Model Generator'
 if(screen==='flux'){
  // Les mises à jour de la pipeline ne doivent pas interrompre la saisie ou le flux.
  if(flux.page.isConnected) app.querySelector('header').outerHTML=header()
  else {
   app.innerHTML=header()
   flux.enter()
  }
  flux.sync()
  return
 }
 flux.leave()
 preserving(()=>{
  app.innerHTML=header()+({pipeline,suivi,atelier:()=>a&&!a.group?atelier():welcome()}[screen]())+dock()+(consoleTab?consolePanel():'')
 })
 if(changed&&screen==='pipeline'&&a)$('main').scrollTop=panels().scroll
 syncDrawer()
}
const ACTIONS={
 close:()=>dialog.close(),
 logs(){consoleTab=consoleTab?null:'Activité';render()},
 console(){consoleTab='Activité';render()},
 log(tab){consoleTab=tab;render()},
 list:openList,
 files:fileList,history:historyList,archive:archiveForm,
 restoreArchive:(archive)=>confirmAction('restore',{archive}),
 critique:critiqueList,
 report:()=>popup('Rapport de l’agent',`<p class="plain">${safe(data.asset.report)}</p>`),
 image:(id)=>popup('Aperçu',`<div class="preview">${pic(id,'Aperçu')}</div>`,'wide'),
 faces:()=>faceGallery('flow'),filter:faceGallery,
 ...navigationActions,...pipelineActions,...generationActions,...controlActions,...atelierActions,
}
const SUBMIT={
 ...navigationForms,...generationForms,
 restart(form){confirmAction('restart',{pass:Number(form.get('pass')),message:form.get('message').trim()})}
}
function handleUI({action,argument,button}){
 ACTIONS[action](argument,button)
}
document.addEventListener('click',e=>{
 const button=e.target.closest('[data-a]')
 if(button){
   const [,action,argument]=button.dataset.a.match(/^(\w+)-?(.*)$/)
   send('ui',{action,argument,button})
 }
})
dialog.addEventListener('submit',e=>{
 e.preventDefault()
 SUBMIT[e.target.dataset.kind](new FormData(e.target),e.target)
})
dialog.addEventListener('close',()=>{
 if(dialog.open)return
 closeViewer()
 closeList()
 document.body.append(optionsBox)
 dialog.innerHTML=''
 dialog.className=''
 if(revision){
  revision=null
  render() // la page a pu être redessinée avec les réglages abandonnés
 }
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
window.addEventListener('hashchange',()=>{
 dialog.close()
 closeList()
 consoleTab=null
 drawer=false
 render()
})
if(DEMO)goTo('multi')
else watch()
