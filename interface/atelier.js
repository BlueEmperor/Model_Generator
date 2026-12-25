'use strict'
// --- Atelier ---
/** L'évolution du score, dans un cadre de 266 × 78. */
function curve() {
  const scores = data.asset.passes.map((pass) => pass.score)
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
  const { critiques, defects, report } = data.asset
  const entry = (action, icon, label) => btn(action, '', `<span>${ic(icon, 18)} ${label}</span>${ic('ArrowUpRight', 17)}`, 'review')
  const list = critiques.length ? entry('critique', 'MessageSquareText', plural(critiques.length, 'critique reçue', 'critiques reçues')) : ''
  const followed = defects.length ? entry('critique', defects.some((defect) => defect.open) ? 'TriangleAlert' : 'CircleCheck', defectSummary()) : ''
  return (list + followed || '<p>Aucune critique pour l’instant.</p>') + (report ? entry('report', 'FileText', 'Rapport de l’agent') : '')
}
function atelier() {
  const { run, passes } = data.asset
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
 ${btn('compare','Columns2','Comparer','border')}
 ${reference === 'raw' ? btn('viewer-raw', 'Box', 'Brut en 3D', 'border') : ''}${btn('viewer-' + shownPass, 'Box', 'Modèle 3D', 'border')}
 ${run.model ? btn('download', 'Download', 'GLB', 'primary') : callout()}</div>
 <div class="compare" style="--at:${split}%">
 <div class="comphead">${listButton('reference', 'Référence à comparer', reference,
    references.map(([value, text]) => ({ value, text, icon: ic(value === 'hero' ? 'Image' : 'Box', 16) })),
    (value) => { reference = value; render() })}<b>Passe ${pad(shownPass)}</b></div>
 <div class="half">${pic('r' + shownPass, 'Rendu de la passe ' + shownPass)}</div><div class="half before">${pic(reference, 'Référence')}</div>
 <div class="handle">${ic('ChevronsLeftRight', 23)}</div>
 <input id="scrub" aria-label="Séparation des deux rendus" type="range" min="0" max="100" step="any" value="${split}">
 <div class="modes">${btn('split-100', 'PanelLeft', '', '', 'Référence seule')}${btn('split-50', 'Columns2', '', '', 'Superposer')}${btn('split-0', 'PanelRight', '', '', 'Rendu seul')}</div>
 ${btn('image-r' + shownPass, 'Maximize2', '', 'big', 'Agrandir la passe')}</div>
 <div class="row hist"><h3>Historique des passes</h3><div class="grow"></div><small>${pad(shownPass)} / ${pad(passes.length)}</small>${btn('prev', 'ArrowLeft', '', 'border', 'Passe précédente')}${btn('next', 'ArrowRight', '', 'border', 'Passe suivante')}</div>
 <div class="film">${film.join('')}</div></section>
 <aside class="report"><div class="row"><h4>Reconstruction</h4>${btn('inspect-' + REBUILD, 'SlidersHorizontal', '', '', 'Paramètres')}</div>
 <h2>Passe <span>${pad(shownPass)}</span></h2>
 <div class="stats"><h4>Silhouette du héros</h4><strong>${percent(pass.score)}</strong>${curve()}
 <div class="row"><span>Triangles</span><b>${integer(pass.triangles)}</b></div><div class="row"><span>Pièces non étanches</span><b>${pass.open}</b></div></div>
 <h4>Avis de l’agent</h4>
 ${critiqueSummary()}
 ${run.model ? btn('image-sheet', 'GalleryHorizontal', 'Planche finale', 'border') : ''}
 ${btn('copyPass', 'Copy', 'Dupliquer depuis cette passe', 'border')}
 ${btn('restart', 'RotateCcw', 'Repartir de cette passe', 'primary')}</aside></div>`
}

// --- Console ---
const consoleTabs = () => ({
  Activité: () => true,
  Flow: (event) => event.tool === 'Flow',
  Colab: (event) => event.tool === 'Colab',
  Blender: (event) => event.tool === 'Blender',
  Reconstruction: (event) => event.tool === 'Reconstruction',
  Avertissements: (event) => !!event.level,
})
function consolePanel() {
  const tabs = consoleTabs()
  const entries = (data.asset?.events ?? []).filter(tabs[consoleTab])
  return `<section class="console"><div class="row">${Object.keys(tabs)
    .map((name) => btn('log-' + safe(name), '', safe(name), '', '', pressed(name === consoleTab)))
    .join('')}<div class="grow"></div>${btn('logs', 'X', '', 'shut', 'Fermer')}</div>
 ${entries.map(({ time, text, tool, level }) => `<div class="entry ${safe(level ?? '')}"><time>${safe(time)}</time><b>${safe(tool)}</b>${safe(text)}</div>`).join('') || '<p>Rien pour l’instant.</p>'}</section>`
}

// --- Modèle 3D ---
let viewer = null
const scripts = {}
function closeViewer() {
  for(const view of viewers)view.dispose()
  viewers=[]
  viewer?.dispose()
  viewer = null
}
/** Un script lourd, chargé au premier besoin seulement. */
function loadScript(src) {
  scripts[src] ??= new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = src
    script.onload = resolve
    script.onerror = () => {
      delete scripts[src] // un échec passager ne doit pas bloquer les essais suivants
      reject(new Error('Fichier introuvable : ' + src))
    }
    document.head.append(script)
  })
  return scripts[src]
}
/** `which` : un numéro de passe ou 'raw' ; vide, le modèle livré. `file` : le brut importé, { name, url }. */
async function showModel(which, file) {
  const name = file?.name ?? (which === 'raw' ? 'Brut 3D' : which ? 'Passe ' + pad(which) : 'Modèle livré')
  popup(
    `${safe(data.asset.name)} · ${safe(name)}`,
    `<div class="model"><p>Chargement du modèle…</p></div><div class="row vfoot">${btn('wire', 'Hexagon', 'Fil de fer', 'border', '', pressed(false))}${btn('center', 'Scan', 'Recentrer', 'border')}<div class="grow"></div>${which || file ? '' : btn('download', 'Download', 'GLB', 'primary')}</div><p>Glisser pour tourner · Molette pour zoomer · Clic droit pour déplacer</p>`,
    'wide',
  )
  const target = $('.model')
  try {
    const [model] = await Promise.all([file ? fetch(file.url).then((r) => r.arrayBuffer()) : modelBytes(data.asset, which), loadScript('vendor/viewer.js')])
    if (!target.isConnected) return
    const created = await window.displayModel(target, model)
    if (target.isConnected) viewer = created
    else created.dispose()
  } catch (error) {
    console.error(error)
    if (target.isConnected) target.innerHTML = file ? '<p>Aperçu 3D indisponible</p>' : pic(which === 'raw' ? 'raw' : 'r' + (which || data.asset.run.pass)) + '<p>Aperçu 3D indisponible · Rendu fixe</p>'
  }
}
/** `pass` : vide, le modèle livré. */
async function downloadModel(asset=data.asset,pass='') {
  let model
  try {
    model = await modelBytes(asset, pass)
  } catch (error) {
    console.error(error)
    notify('Impossible de charger le fichier GLB.')
    return
  }
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([model], { type: 'model/gltf-binary' }))
  link.download = asset.name + (pass && ' · passe ' + pad(pass)) + '.glb'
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
function callout(){
 const st=runStatus()
 if(['waiting','error'].includes(st))return btn('answer',STATUS[st].icon,st==='error'?'Voir l’erreur':QUESTIONS[data.asset.steps[liveStep()].question].button,'attention')
 return btn('pipeline','PanelsTopLeft','Pipeline','border')
}
let viewers=[],pair=[],linked=true,models=true
function linkViews(){
 if(viewers.length!==2)return
 const [a,b]=viewers
 if(linked)b.setPose(a.pose())
 a.link(linked?b:null)
 b.link(linked?a:null)
}
/** Le détail d’un objet, pour le comparer : le serveur n’envoie d’office que celui qui est affiché. */
const detail=async id=>(await ask('data',{asset:id})).asset
async function comparison(){
 const choices=data.assets.filter(a=>a.run.pass&&!a.group&&!a.trashed)
 const three=models
 const sides=pair.map(({asset,pass},i)=>{
  const label=i?'B':'A'
  const assetPicker=listButton('object'+i,'Objet '+label,asset.slug,choices.map(a=>({value:a.slug,text:displayName(a),hint:project(a.project).name})),async id=>{
    const a=await detail(id).catch(()=>null)
    if(!dialog.matches('.duo'))return // fermée entre-temps
    if(a?.slug!==id||!a.run.pass)return notify('Cet objet n’est plus disponible.')
    pair[i]={asset:a,pass:a.run.pass}
    comparison()
  })
  const passPicker=listButton('pass'+i,'Passe '+label,pass,asset.passes.map((_,j)=>({value:j+1,text:'Passe '+pad(j+1)})),value=>{pair[i].pass=value;comparison()})
  const p=asset.passes[pass-1]
  return `<section><div class="row"><b>${label}</b>${assetPicker}${passPicker}</div>
  <div class="model">${three?'<p>Chargement…</p>':pic('r'+pass,'',asset)}</div>
  <div class="row measures"><span>v${safe(asset.version)} · ${safe([asset.run.agent??'Agent inconnu',modelName((asset.used??asset.settings).agentModel)].filter(Boolean).join(' · '))}</span><b>${percent(p.score)}</b><span>${integer(p.triangles)} triangles</span><span>${plural(p.open,'pièce non étanche','pièces non étanches')}</span>
  ${btn('sideMenu-'+i,'More','','border','Actions · '+label+' · '+asset.name+' · passe '+pass)}</div></section>`
 })
 const different=pair[0].asset.run.reference!==pair[1].asset.run.reference
 popup('Comparer deux résultats',`<div class="row compareTools">${toggle('models','Vue 3D',models)}${three?toggle('linked','Caméras liées',linked)+btn('recenter','Scan','','border','Recentrer'):''}</div>
 <div class="pair">${sides.join('')}</div>
 <p>${different?'Références différentes. Compare les scores avec prudence. ':''}${three?DEMO?'Démo · Même GLB des deux côtés. Passe aux rendus pour voir les différences.':'Même angle et même échelle au départ.':'Comparaison des rendus de chaque passe.'}</p>`,'duo')
 if(!three)return
 const targets=[...$$('.pair .model')]
 try{
  await loadScript('vendor/viewer.js')
  for(const [i,target] of targets.entries()){
   const model=await modelBytes(pair[i].asset,pair[i].pass)
   if(!target.isConnected)return
   const view=await window.displayModel(target,model)
   if(!target.isConnected){view.dispose();return}
   viewers.push(view)
  }
  linkViews()
 }catch{
  if(targets[0].isConnected){
   models=false
   comparison()
   notify('Un des deux GLB est indisponible. Voici les rendus.')
  }
 }
}
async function duplicatePass(asset,pass){
 if(await command('duplicate',{pass},asset))return
 location.hash='pipeline'
 notify('Copie créée. Elle attend que tu la démarres.')
}
const atelierActions={
 atelier(){dialog.close();location.hash='atelier'},
 pass:i=>openPass(+i),prev:()=>openPass(shownPass>1?shownPass-1:data.asset.passes.length),next:()=>openPass(shownPass<data.asset.passes.length?shownPass+1:1),
 split:value=>setSplit(+value),
 rawModel:()=>showModel('', data.asset.run.raw),
 viewer:which=>which||data.asset.run.model?showModel(which):ACTIONS.image('r'+data.asset.run.pass),
 download:()=>downloadModel(),
 wire(_,button){if(viewer)button.setAttribute('aria-pressed',viewer.wire())},
 center:()=>viewer?.reset(),
 restart:()=>restartForm(),
 compare(){
  const asset=data.asset
  pair=[{asset,pass:shownPass},{asset,pass:Math.max(1,shownPass-1)}]
  linked=models=true
  comparison()
 },
 linked(_,button){linked=!linked;button.setAttribute('aria-checked',linked);linkViews()},
 models(){models=!models;comparison()},
 recenter(){for(const v of viewers)v.reset()},
 sideMenu(i){
  const {asset,pass}=pair[i]
  popup(`${+i?'B':'A'} · ${safe(displayName(asset))} · Passe ${pad(pass)}`,`<div class="files">
   ${btn('sideDownload-'+i,'Download',`Télécharger le GLB de la passe ${pad(pass)}`)}
   ${btn('sideCopy-'+i,'Copy','Dupliquer depuis cette passe')}
   ${btn('sideRestart-'+i,'RotateCcw','Repartir de cette passe')}</div>${footer(btn('backCompare','ArrowLeft','Comparaison','border'))}`)
 },
 backCompare:comparison,
 sideDownload(i){downloadModel(pair[i].asset,pair[i].pass)},
 sideCopy(i){
   dialog.close()
   duplicatePass(pair[i].asset,pair[i].pass)
 },
 copyPass:()=>duplicatePass(data.asset,shownPass),
 async sideRestart(i){
   const {asset,pass}=pair[i]
   if(!await selectObject(asset.slug))return
   openPass(pass)
   restartForm()
 }
}
document.addEventListener('input',({target})=>{
 if(target.id==='scrub')setSplit(target.value)
})

