'use strict'
// Les listes du bandeau, de l'Atelier et des réglages partagent une seule fenêtre flottante.
const optionsBox = document.querySelector('#options')
const lists = new Map()
let trigger = null

function listButton(id, label, value, items, choose) {
  lists.set(id, { items: items.map((item) => ({ ...item, selected: item.value === value })), choose })
  const selected = items.find((item) => item.value === value)
  const text = selected?.text ?? value
  return `<button type="button" class="picker" id="${id}" data-a="list-${id}" aria-label="${safe(label + ' · ' + text)}"
    aria-haspopup="listbox" aria-controls="options" aria-expanded="false">
    ${selected?.icon ?? ''}<span>${safe(text)}</span>${ic('ChevronDown', 15)}</button>`
}
function openList(id, button) {
  if (button === trigger) return closeList()
  closeList()
  const { items, choose } = lists.get(id)
  if(button.closest("dialog")) dialog.append(optionsBox)
  else document.body.append(optionsBox)
  trigger = button
  button.setAttribute('aria-expanded', 'true')
  optionsBox.setAttribute('aria-label', button.getAttribute('aria-label'))
  optionsBox.innerHTML = items.map(({ text, icon, hint, selected }) =>
    `<button type="button" role="option" tabindex="-1" aria-selected="${!!selected}">${icon ?? ''}
    <span>${safe(text)}${hint ? `<small>${safe(hint)}</small>` : ''}</span>${selected ? ic('Check', 16) : ''}</button>`).join('')
  const entries = [...optionsBox.children]
  entries.forEach((entry, i) => {
    entry.onclick = () => {
      optionsBox.hidePopover()
      button.focus({ preventScroll: true })
      choose(items[i].value)
    }
  })
  const box = button.getBoundingClientRect()
  optionsBox.style.minWidth = Math.min(innerWidth - 24, Math.max(box.width, 200)) + 'px'
  optionsBox.showPopover()
  const above = box.bottom + optionsBox.offsetHeight + 10 > innerHeight && box.top > innerHeight - box.bottom
  optionsBox.style.left = Math.max(12, Math.min(box.left, innerWidth - optionsBox.offsetWidth - 12)) + 'px'
  optionsBox.style.top = (above ? box.top - optionsBox.offsetHeight - 5 : box.bottom + 5) + 'px'
  const active = optionsBox.querySelector('[aria-selected=true]') ?? entries[0]
  active.focus({ preventScroll: true })
  active.scrollIntoView({ block: 'nearest' })
}
optionsBox.addEventListener('beforetoggle', ({ newState }) => {
  if (newState === 'closed') {
    trigger?.setAttribute('aria-expanded', 'false')
    trigger = null
  }
})
optionsBox.onkeydown = (event) => {
  const entries = [...optionsBox.children]
  const index = entries.indexOf(event.target)
  const next = { ArrowDown: index + 1, ArrowUp: index - 1, Home: 0, End: entries.length - 1 }[event.key]
  if (next !== undefined) {
    event.preventDefault()
    entries[(next + entries.length) % entries.length].focus()
  } else if (['Tab', 'Escape'].includes(event.key)) {
    if (event.key === 'Escape') event.preventDefault()
    trigger.focus({ preventScroll: true })
    optionsBox.hidePopover()
  }
}
document.addEventListener('keydown', (event) => {
  if (event.target.matches('.inline input') && ['Enter', 'Escape'].includes(event.key)) {
    if (event.key === 'Escape') event.target.value = values()[event.target.name]
    event.target.blur()
  }
  if (event.target.matches('.picker') && ['ArrowDown', 'ArrowUp'].includes(event.key)) {
    event.preventDefault()
    event.target.click()
  }
})
function closeList() {
  if (trigger) optionsBox.hidePopover()
}
document.addEventListener('pointerdown', (event) => {
  if (trigger && !trigger.contains(event.target) && !optionsBox.contains(event.target)) closeList()
})
addEventListener('resize', closeList)
document.addEventListener('scroll', (event) => {
  if (event.target !== optionsBox && (event.target === document || event.target.contains(trigger))) closeList()
}, true)

// Symboles des fournisseurs des trois agents configurés dans settings.py.
function provider(name) {
  let shape
  if (name === 'Claude') {
    shape = Array.from({ length: 14 }, (_, i) =>
      `<path transform="rotate(${i * 360 / 14} 12 12)" d="M10.7 12 11 ${i % 3 ? 1 : 2.5}l1.8 -.5.6 11Z"/>`).join('')
  } else if (name === 'Gemini') {
    shape = '<defs><linearGradient id="gemini" x2="1" y2="1"><stop stop-color="#f39a6f"/><stop offset=".35" stop-color="#ad8fff"/><stop offset=".66" stop-color="#52a4ff"/><stop offset="1" stop-color="#49dcb2"/></linearGradient></defs><path fill="url(#gemini)" d="M12 0C13 7 17 11 24 12 17 13 13 17 12 24 11 17 7 13 0 12 7 11 11 7 12 0Z"/>'
  } else {
    shape = Array.from({ length: 6 }, (_, i) =>
      `<path transform="rotate(${i * 60} 12 12)" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linejoin="round" d="M8.2 14.2V6.8a5.55 5.55 0 0 1 10.36-2.75L19 4.8M8.2 9.8l6.42-3.71"/>`).join('')
  }
  return `<svg width="20" height="20" viewBox="0 0 24 24" fill="#ed936e" aria-hidden="true">${shape}</svg>`
}
icons.Trash = '<path d="M3 6h18M9 6V3h6v3M5 6l1 14a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1l1-14M10 10v7m4-7v7"/>'

const CHOICES = { ideas: 'Idées avec Gemini', direct: 'Prompt direct', local: 'Cette machine', colab: 'Colab' }
const COLAB_ONLY = ['gpu', 'texture', 'faces'] // sans effet sur un brut calculé ici
const HINTS = { 'TRELLIS.2': 'Le plus propre', Pixal3D: 'Le plus fidèle au dessin' }
const LOCAL_ONLY = ['raw'] // Colab ne calcule que TRELLIS.2
function segments(key, label, options) {
  const agent = key === 'agent'
  const choices = options.map((value, i) => {
    const text = agent ? provider(value) + value : CHOICES[value] ?? +value / 1024 + 'K'
    const title = CHOICES[value] ? '' : agent ? ['ChatGPT · Codex', 'Claude · Claude Code', 'Gemini · Antigravity'][i] : value + ' px'
    return btn('choose-' + key + '-' + i, '', text, '', title, pressed(values()[key] === value))
  })
  return `<div class="segments ${key}" role="group" aria-label="${label}">${choices.join('')}</div>`
}
/** Fournisseur, modèle et réflexion partent ensemble : un choix que le nouveau modèle n'a pas est remplacé. */
function chooseAgent(changes) {
  let { agent, agentModel, effort } = { ...values(), ...changes }
  const models = data.agents[agent]
  if (!models[agentModel]) agentModel = Object.keys(models)[0]
  if (!models[agentModel][1].includes(effort)) effort = 'high'
  saveSettings({ agent, agentModel, effort })
}
/** Son identifiant s’il n’est plus dans les listes. */
const modelName = (id) => Object.values(data.agents).find((models) => models[id])?.[id][0] ?? id
function agentList(key, label) {
  const { agent, agentModel } = values()
  const models = data.agents[agent]
  const choices = key === 'agentModel'
    ? Object.entries(models).map(([value, [text]]) => ({ value, text }))
    : (models[agentModel]?.[1] ?? []).map((value) => ({ value, text: value }))
  return listButton(key, label, values()[key], choices, (value) => chooseAgent({ [key]: value }))
}
function field(key) {
  const { label, options, min, max, step = 1, placeholder } = FIELDS[key]
  const value = values()[key]
  if(key==='agent')return setting(key,segments(key,label,options))
  if(key==='autoViews')return setting(key,toggle('validate','Valider automatiquement les vues conformes',value))
  let input
  if (['agentModel', 'effort'].includes(key)) input = agentList(key, label)
  else if (['mode', 'where', 'texture', 'clay'].includes(key)) input = segments(key, label, options)
  else if (options) {
    const choices = options.map((item) => {
      const text = item.replace('_cascade', ' · Cascade')
      const icon = key === 'model' ? ic('Image', 15) : key === 'gpu' ? ic('Cpu', 15) : ''
      return { value: item, text, icon, hint: HINTS[item] }
    })
    input = listButton(key, label, value, choices, (item) => saveSettings({ [key]: item }))
  } else {
    const limits = min === undefined ? 'pattern=".*\\S.*"' : `type="number" min="${min}" max="${max}" step="${step}"`
    input = `<input aria-label="${label}" name="${key}" value="${safe(value)}" ${placeholder ? `placeholder="${placeholder}"` : 'required ' + limits}>`
    if (min !== undefined) {
      const adjust = (icon, text) => btn('adjust-' + key + '-' + icon, icon, '', '', text + ' · ' + label)
      input = `<div class="stepper">${adjust('Minus', 'Diminuer')}${input}${adjust('Plus', 'Augmenter')}</div>`
    }
  }
  return setting(key, input)
}
/** Ce qui est consommé de l'abonnement du fournisseur choisi : `limits` vient de live.js ou de demo.js. */
function quotas() {
  const { agent } = values()
  const windows = data.limits[agent]?.windows
  if (!windows) return `<p class="quotas">${windows === null ? 'Limites indisponibles' : 'Lecture des limites…'}</p>`
  const rows = windows.map(({ name, used, reset }) => {
    const date = reset && new Date(reset * 1000)
    const today = date && date.toDateString() === new Date().toDateString()
    const when = date && date.toLocaleString('fr-FR', { ...(today ? {} : { weekday: 'short', day: 'numeric' }), hour: '2-digit', minute: '2-digit' })
    return `<div class="${used >= 90 ? 'low' : ''}"><span>${safe(name)}</span>
      <progress max="100" value="${+used}" aria-label="${safe('Limite ' + name)}"></progress><b>${Math.round(used)} %</b>
      <small>${when ? 'Remise à zéro : ' + when : ''}</small></div>`
  })
  return `<div class="quotas"><p>Abonnement ${safe(agent)} · déjà utilisé</p>${rows.join('')}</div>`
}
function adjust(argument) {
  const [key, icon] = argument.split('-')
  const { min, max, step } = FIELDS[key]
  const delta = ({ faces: 50000, retry: 30, wait: 60 })[key] ?? step ?? 1
  const next = values()[key] + (icon === 'Plus' ? delta : -delta)
  saveSettings({ [key]: Math.min(max, Math.max(min, +next.toFixed(2))) })
}
const HELP={
 mode:'Gemini invente une idée différente par image. En prompt direct, chaque image est un essai de ton texte.',
 model:'Flow utilise ce modèle pour les propositions puis pour les vues. Un modèle de repli peut être utilisé si le quota est atteint.',
 count:'Nombre maximal d’images par série. Chaque essai consomme une génération Flow.',
 cut:'Isole le héros avant la 3D. Un modèle lourd peut dépasser la mémoire graphique.',
 where:'Cette machine : sans attente ni accord Drive, forme seule sans couleurs, et ta carte graphique est occupée pendant le calcul. Colab : GPU loué, avec texture, mais il faut parfois attendre longtemps.',
 raw:'TRELLIS.2 : surfaces plus propres et objet bien droit, mais formes parfois éloignées du dessin. Pixal3D : proportions et pièces plus fidèles au dessin, mais bords plus bruités, et un peu plus long.',
 gpu:'Colab essaie les GPU dans cet ordre. Le premier disponible est retenu.',
 quality:'Une résolution élevée conserve davantage de petits volumes et demande plus de mémoire.',
 texture:'Taille de la texture du brut. La reconstruction utilise sa propre palette.',
 faces:'Nombre de faces visé pour le brut. La reconstruction détermine le nombre final de triangles.',
 clay:'Définit la taille des six rendus de référence produits par Blender.',
 iou:'À 0,950, une vue à 0,949 attend ton avis. La silhouette mesure la forme et le cadrage, sans vérifier les couleurs.',
 autoViews:'Valide les six vues si chaque score atteint le seuil. Toute exception attend ta décision, sans repeinte automatique.',
 agent:'Choisis le fournisseur qui exécutera la reconstruction. Les modèles et limites dépendent du compte.',
 agentModel:'Le modèle écrit et corrige le script Blender. Son choix détermine les niveaux de réflexion disponibles.',
 effort:'Une réflexion plus poussée peut prolonger chaque passe et consommer plus de quota.'
}
function toggle(action,label,on,title=label){
 return btn(action,'',`${label}<i></i>`,'switch',title,`role="switch" aria-checked="${on}"`)
}
let revision=null // réglages pas encore appliqués : { step, settings }, ou { settings, redraw } pour une nouvelle série
function values(){
 if(dialog.open&&dialog.matches('.machine'))return data.machine
 return revision?.settings??data.asset?.settings??{}
}
function setting(key,input){
 const help=HELP[key]?`<details class="help"><summary aria-label="Aide · ${FIELDS[key].label}">${ic('CircleHelp',15)}</summary><p>${HELP[key]}</p></details>`:''
 return `<div class="setting ${key}Field"><div class="row">${FIELDS[key].label}${help}</div>${input}</div>`
}
async function saveSettings(changes,redraw=true){
 if(revision){
  Object.assign(revision.settings,changes)
  if(redraw)(revision.redraw??revisionForm)()
 }else if(dialog.matches('.machine')){
  const saved=command('machine',{changes})
  if(redraw)machineForm()
  if(await saved&&dialog.matches('.machine'))machineForm()
 }else{
  command('settings',{changes})
  if(redraw)render()
 }
}
/** Ce que Reprendre ne change plus : la demande partie au premier départ, et la taille des rendus déjà orientés. */
function frozen(i){
 const {series,run,used,steps}=data.asset,asked=series.findLast(s=>!s.file)
 if(DEMO||revision||!['queued','stopped','error'].includes(steps[i].status))return {}
 return [asked?{mode:asked.mode,model:asked.model,count:asked.count}:{},{},run.front?{clay:used.clay}:{},{}][i]
}
function settingsGrid(i,locked=false){
 const a=data.asset,finished=a.steps[i].status==='done'
 const keys=[...(!i&&(revision||locked)?['mode']:[]),...STEP_UI[i].settings] // avant le premier départ, le mode est au-dessus de la description
 const local=(finished&&a.used?a.used:revision?.settings??a.settings).where==='local'
 const fields=keys.filter(key=>key in a.settings&&!(local?COLAB_ONLY:LOCAL_ONLY).includes(key)).map(key=>{
  if(!locked&&!(key in frozen(i)))return field(key)
  const value=frozen(i)[key]??(finished&&a.used?a.used[key]??'Non renseigné':a.settings[key])
  const text=key==='agentModel'?modelName(value):['mode','where'].includes(key)?CHOICES[value]??value:key==='autoViews'?value?'Activée':'Désactivée':value
  return setting(key,`<output>${safe(text)}</output>`)
 }).join('')
 return `<div class="inline settingsGrid">${fields}</div>
 ${i===2?`<p>Vues avec ${safe(a.run.imageModel||a.settings.model)}${a.run.imageModel?' · modèle du héros':''}</p>`:''}
 ${i===3?`<details class="limits"><summary>Limites de l’abonnement</summary>${quotas()}</details>`:''}`
}
function machineForm(){
 dialog.className='machine' // `values` regarde quelle fenêtre est ouverte
 if(!dialog.open)dialog.showModal()
 popup('Réglages de la machine',`<div class="inline">${SERVICES.map(field).join('')}</div>${footer(toggle('notifications','Notifications',data.machine.notifications),btn('close','Check','Terminé','primary'))}`,'machine')
}
/** Ce qui sera archivé à partir de `step`, puis ce qui repartira seul. `keep` : rien n’est archivé, un brut importé reste.
 `images` : les propositions, archivées aussi ou gardées. `launch` : faux si rien ne démarre avant un clic. */
function consequences(step,{keep=false,images=true,launch=true}={}){
 const a=data.asset
 const affected=keep?[]:a.steps.slice(step).filter(s=>!['blocked','draft','ready','queued'].includes(s.status))
 const next=[]
 for(let i=step+1;i<4;i++){
  if(keep&&a.steps[i].status==='done')continue
  if(!a.auto[i])break
  next.push(a.steps[i].name)
 }
 return `<div class="affected"><b>Résultats à archiver</b><p>${affected.map(s=>safe(s.name)).join(' · ')||'Aucun'}</p>
 <p>${[images?'Images et détourage':'Héros et détourage','Brut GLB','Vues et grilles','Passes et modèle'].slice(step,step+affected.length).join(' · ')}</p>
 <p>${launch?'Relance automatique après validation · '+safe(next.join(' → ')||'Aucune'):'Rien ne démarre : tu lanceras la suite toi-même.'}</p>
 ${busy(a)?'<p>Le travail en cours sur cet objet sera interrompu.</p>':''}</div>`
}
function revisionForm(){
 const {step}=revision,a=data.asset
 popup('Modifier et recommencer',`<p>${safe(displayName(a))} · ${safe(a.steps[step].name)}</p>
 ${settingsGrid(step)}
 ${consequences(step)}
 ${footer(cancel(),btn('again','RotateCcw','Recommencer','primary'))}`,'revision')
}
const controlActions={
 services:machineForm,
 async notifications(){
  const notifications=!data.machine.notifications
  if(notifications&&!DEMO&&await Notification.requestPermission()!=='granted')return notify('Ton navigateur bloque les notifications de cette page.')
  command('machine',{changes:{notifications}})
  if(dialog.matches('.machine'))machineForm()
 },
 rerun(i){revision={step:+i,settings:{...data.asset.settings}};revisionForm()},
 async again(){if(!await confirmAction('rerun',revision))dialog.close()}, // même si la fenêtre a été redessinée ; sa fermeture oublie `revision`
 validate(){saveSettings({autoViews:!values().autoViews})},
 adjust,
 choose(argument){
  const [key,index]=argument.split('-')
  const value=FIELDS[key].options[index]
  if(key==='agent')chooseAgent({agent:value})
  else saveSettings({[key]:value})
 }
}
document.addEventListener('change',({target})=>{
 if(!target.matches('.inline input'))return
 const {name,value}=target
 if(!target.validity.valid){
  notify(`${FIELDS[name].label} · ${target.validationMessage}`)
  target.value=values()[name]
  return
 }
 saveSettings({[name]:FIELDS[name].min===undefined?value.trim():Number(value)},false)
})

