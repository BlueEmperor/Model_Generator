'use strict'
function images(i){
 const a=data.asset
 if(!i){
  const first=a.heroes.slice(0,4)
  const hero=a.heroes.find(h=>h.number===a.run.hero)
  if(hero&&!first.includes(hero))first[3]=hero
  return first.map(h=>h.image)
 }
 if(i===1)return a.steps[1].status==='done'&&!a.run.raw&&has('raw')?['raw']:[]
 if(i===2)return a.views.filter(v=>v.image).map(v=>v.image)
 return a.passes[a.run.pass-1]?['r'+a.run.pass]:[]
}
function strip(i){
 const a=data.asset
 const thumbs=images(i).map(id=>`<span class="${id===a.thumb?'picked':''}">${pic(id)}</span>`).join('')
 if(!thumbs)return ''
 const more=!i&&a.heroes.length>4?`<b>+${a.heroes.length-4}</b>`:''
 return btn(STEP_UI[i].action??'atelier','',`<span class="strip g${i}">${thumbs}${more}</span>`,'previewLink','Aperçu · '+a.steps[i].name)
}
/** Le fichier importé qui remplace le résultat de l’étape, ou undefined. */
function imported(i,a=data.asset){
 if(i===1)return a.run.raw
 if(!i)return a.series.find(s=>s.id===a.heroes.find(h=>h.number===a.run.hero)?.series)?.file
}
function summary(i,settings=data.asset.settings){
 const {mode,model,count,where,raw,gpu,quality,texture,clay,iou,agent,agentModel,effort}=settings
 return [mode==='direct'?`Prompt direct · ${count} × ${model}`:`Gemini · ${count} × ${model}`,
 where==='local'?`${raw} · Cette machine · ${quality.split('_')[0]}`:`${gpu} · ${quality.split('_')[0]} · Texture ${+texture/1024}K`,
 `Argile ${+clay/1024}K · Seuil ${ratio(iou)}`,
 `${agent} · ${modelName(agentModel)} · ${effort}`][i]
}
function taskList(s){
 return `<div class="tasklist">${s.tasks.map((t,i)=>{
 const state=s.status==='done'||i<s.finished?'done':i===s.finished?s.status:'todo'
 return `<span class="${safe(state)}">${statusIcon(state)}${safe(t)}</span>`
 }).join('')}</div>`
}
function resultPanel(){
 const {passes,run,report,critiques,defects}=data.asset,p=passes[run.pass-1]
 if(!p)return `<p>${NO_PASS}</p>`
 return `<div class="actbody">
 <div class="viewport"><div class="floor"></div>${pic('r'+run.pass,'Dernier rendu')}${axes}
 ${btn(run.model?'viewer':'viewer-'+run.pass,'Box','Vue 3D','overlay')}${btn('image-r'+run.pass,'Maximize2','','overlay expand','Agrandir')}</div>
 <div class="metrics"><h4>Dernière passe · ${pad(run.pass,3)}</h4><strong>${percent(p.score)}</strong><p>de recouvrement · ${integer(p.triangles)} triangles</p>
 <div class="row">${critiques.length||defects.length?btn('critique','MessageSquareText',critiques.length?plural(critiques.length,'critique','critiques'):defectSummary()):''}${report?btn('report','FileText','Rapport'):''}</div>
 ${btn('atelier','Columns2','Ouvrir l’Atelier','border')}</div></div>`
}
function mainAction(i){
 const s=data.asset.steps[i]
 switch(s.status){
 case 'waiting':return btn('answer','',QUESTIONS[s.question].button,'attention')
 case 'running':return btn('stop','Square','Arrêter','stop border')
 case 'queued':return btn('dequeue','X','Retirer de la file','border')
 case 'stopping':return ''
 case 'stopped':return btn('resume','Play','Reprendre','primary')
 case 'error':return btn('resume','RotateCcw','Réessayer','primary')
 case 'done':return i===3?(data.asset.run.model?btn('download','Download','Télécharger le GLB','primary'):''):btn(i===1&&imported(1)?'rawModel':STEP_UI[i].action,'Eye','Voir le résultat','border')
 default:return btn('start-'+i,'Play','Démarrer','primary','',s.status==='ready'?'':'disabled')
 }
}
function info(i){
 const a=data.asset,s=a.steps[i]
 if(!i&&a.run.extra&&s.status==='running')return `<p>${a.group?'Les nouvelles images rejoindront la galerie.':'Ton héros ne change pas. Après cette série, la suite attendra que tu la relances.'}</p>`
 switch(s.status){
 case 'waiting':return `<p class="notice">${QUESTIONS[s.question].text}</p>`
 case 'blocked':{
  const need=a.steps.findLastIndex((step,j)=>j<i&&step.status!=='done')
  return btn('prerequisite-'+need,'ArrowLeft','Termine d’abord '+safe(a.steps[need].name),'prerequisite')
 }
 case 'error':return `<div class="notice" role="alert"><p>${safe(s.message)}</p>${btn('errorLog-'+a.slug,'Terminal','Voir la console')}</div>`
 case 'stopping':return `<p>${i===1&&a.settings.where==='colab'?'Libération du GPU Colab…':'Fermeture de la session…'} Tu pourras reprendre après le nettoyage.</p>`
 case 'stopped':return `<p>${['Les images reçues sont conservées.','Le héros détouré est prêt. Le calcul du brut reprendra '+(a.settings.where==='colab'?'sur Colab.':'du début, sur cette machine.'),'Les rendus déjà disponibles sont conservés.','Les passes enregistrées seront réutilisées.'][i]}</p>`
 case 'queued':return `<p>Priorité ${data.queue.indexOf(a.slug)+1} · ${safe(s.reason)}. Tu peux encore modifier les réglages.</p>${data.paused?btn('continue','Play','Reprendre la file','prerequisite'):''}`
 case 'done':if(i===3&&a.run.exported===false)return `<div class="notice"><p>Le GLB livré n’est pas dans ${safe(project(a.project).output)}.</p>${btn('export','FolderOutput','Le copier')}</div>`
  return i===1&&!a.run.hero?'<p class="notice">Il manque un héros. Ajoute-le à l’étape 01 pour peindre les vues.</p>':''
 default:{
  const next=a.steps.findIndex((step,j)=>j>i&&step.status!=='done')
  return next>0?`<p>${safe(a.steps[next].name)} ${a.auto[next]?'démarrera automatiquement':'attendra ton accord'} après cette étape.</p>`:''
 }
 }
}
function stepCard(i){
 const a=data.asset,s=a.steps[i],st=s.status
 const live=i===(liveStep()<0?3:liveStep()),state=panels(),open=state.opened.has(i),settings=state.settings.has(i)
 const locked=['running','stopping','waiting','done'].includes(st)
 const brief=st==='done'?(i===3&&!a.run.pass?NO_PASS:s.summary):['blocked','draft','ready'].includes(st)?summary(i):st==='stopped'?'Calcul interrompu':st==='error'?'Interrompue par une erreur':operation(a)
 const auto=i?toggle('auto-'+i,'Auto',a.auto[i],'Démarrage automatique · '+s.name):''
 const preview=i===3&&open?'':strip(i)
 const more=!a.group&&st!=='stopping'&&(i<2||locked||['error','stopped'].includes(st))?btn('stepMenu-'+i,'More','','mini','Actions · '+s.name):'<span class="mini space"></span>'
 const title=`<span class="tile s${i}">${ic(STEP_UI[i].icon,21)}</span><span class="caption"><b><small>${pad(i+1)}</small>${safe(s.name)}</b><span>${safe(brief)}</span></span>`
 const badge=live?`<span class="pill ${safe(st)}">${statusIcon(st)}${STATUS[st].label}</span>`:''
 const head=`<div class="head">${btn('expand-'+i,'',title,'stepTitle','',`aria-expanded="${open}"`)}${preview}${badge}${auto}${more}${btn('expand-'+i,open?'ChevronUp':'ChevronDown','','mini',open?'Replier':'Déplier',`aria-expanded="${open}"`)}</div>`
 let content=''
 if(open){
  const edit=!i&&!a.run.hero&&(['draft','ready'].includes(st)||st==='queued'&&!a.series.length)
  const tasks=['running','waiting','stopped','error','stopping'].includes(st)?taskList(s):''
  const body=edit?descriptionForm(a):i===3&&st!=='blocked'?resultPanel():!i&&s.question==='hero'?heroRibbon():''
  const controls=btn('settings-'+i,'SlidersHorizontal',(locked?'Réglages utilisés':'Réglages')+ic(settings?'ChevronUp':'ChevronDown',14),'settingsBtn','',`aria-expanded="${settings}"`)
  const stop=st==='waiting'&&busy(a)?btn('stop','Square','Arrêter','stop border'):''
  const drop=!i&&a.run.extra&&['stopped','error'].includes(st)?btn('abandon','X','Abandonner la série','border'):''
  const note=i===1&&a.run.gpu?`<small>GPU · ${safe(a.run.gpu)}</small>`:''
  content=`<div class="detail">${body}${tasks}${info(i)}
  ${settings?st==='done'&&imported(i)?`<p>Fichier importé · ${safe(imported(i).name)}</p>`:settingsGrid(i,locked):''}
  <div class="row actionbar">${controls}${note}<div class="grow"></div>${stop}${drop}${mainAction(i)}</div></div>`
 }else if(live)content=`<div class="row collapsed">${mainAction(i)}</div>`
 return `<article class="stage ${safe(st)} ${live?'live':''}" id="step${i}"><span class="pin">${statusIcon(st)}</span>${head}${content}</article>`
}
function welcome(){
 if(!project())return firstProject()
 return `<main class="welcome"><div>${mark}<h1>${data.asset?'Choisis une variante':'Ton premier objet'}</h1><p>${data.asset?'Ouvre un résultat dans la bibliothèque.':'Donne-lui un titre. Tu pourras le décrire juste après.'}</p>${data.asset?btn('pipeline','PanelLeft','Bibliothèque','primary'):btn('new','Plus','Nouvel objet','primary')}</div></main>`
}
function firstProject(){
 return `<main class="welcome"><div>${mark}<h1>Ton premier projet</h1><p>Un projet est un dossier qui réunit tes objets.</p>${btn('newProject','Plus','Créer un projet','primary')} ${btn('openFolder','FolderOpen','Ouvrir un dossier','border')}</div></main>`
}
function pipeline(){
 const a=data.asset
 let main
 if(!a)main=welcome()
 else if(!a.settings)main=`<main><div class="track"><h1>${safe(a.name)}</h1><div class="notice" role="alert"><p>${safe(a.steps[0].message)}</p></div></div></main>` // fiche illisible
 else if(a.group)main=`<main>${groupPage(a)}</main>`
 else {
  const count=a.steps.filter(s=>s.status==='done').length
  const path=[project().name,a.folder,findAsset(a.parent)?.name].filter(Boolean).map(safe).join(' &nbsp;/&nbsp; ')
  main=`<main><div class="track">${gpuNotice()}<div class="crumb">${ic('FolderOpen',15)}<span class="ellipsis">${path}</span></div>
  <div class="row heading"><h1 class="grow" title="${safe(a.name)}">${safe(displayName(a))}</h1>
   <div class="progress"><div class="bars">${a.steps.map(s=>`<i class="${safe(s.status)}"></i>`).join('')}</div><small>${count} / 4</small></div>
  ${btn('manage-'+a.slug,'More','','border','Actions de l’objet')}</div>
  ${a.steps.map((_,i)=>stepCard(i)).join('')}</div></main>`
 }
 return `<div class="pipeline ${compact?'compact':''}">${sidebar()}${main}</div>`
}
function toggleSet(set,i){if(!set.delete(+i))set.add(+i);render()}
function focusStep(i){
 panels().opened.add(+i)
 render()
 const el=$('#step'+i)
 el.scrollIntoView({block:'nearest'})
 el.querySelector('button').focus({preventScroll:true})
}
const pipelineActions={
 pipeline(){location.hash='pipeline'},
 expand(i){toggleSet(panels().opened,i)},
 settings(i){toggleSet(panels().settings,i);$(`#step${i} .settingsGrid`)?.scrollIntoView({block:'nearest'})},
 inspect(i){panels().settings.add(+i);location.hash='pipeline';requestAnimationFrame(()=>focusStep(i))},
 prerequisite:focusStep,
 auto(i){command('auto',{step:+i,enabled:!data.asset.auto[i]})},
 start(i){command('start',{step:+i})},
 dequeue(){command('dequeue')},
 abandon(){command('abandon')},
 async export(){if(!await command('export'))notify('GLB copié.')},
 stop(){
  const a=data.asset,s=a.steps[liveStep()]
  if(!s)return // il vient de finir
  confirmation(`Arrêter ${safe(displayName(a))} ?`,`<b>${safe(s.name)} · ${safe(operation(a))}</b><br>${liveStep()===1?a.settings.where==='colab'?'Le GPU Colab sera libéré. ':'Le brut sera à recalculer du début. ':liveStep()<3?'Une demande déjà envoyée à Flow peut finir à distance. ':''}Les résultats complets seront conservés. Les autres objets continuent.`,'halt','Arrêter')
 },
 halt(){dialog.close();send('stop',dialog.scope)}, // sans attendre la fin de l’arrêt
 resume(){if(dialog.open)confirmAction('resume');else command('resume')},
 answer(){
  const s=data.asset.steps[liveStep()]
  if(s?.status==='waiting')QUESTIONS[s.question].open()
  else if(s?.status==='error')confirmation('Échec · '+safe(s.name),safe(s.message),'resume','Réessayer')
 },
 stepMenu(i){
  const s=data.asset.steps[i],off=busy(data.asset)?'disabled':''
  const again=['blocked','draft','ready','queued'].includes(s.status)?'':(i==0&&byHand()?'':btn('rerun-'+i,'RotateCcw','Modifier et recommencer'))+btn('copyStep-'+i,'Copy','Dupliquer depuis cette étape')
  const files=[btn('importHero','ImagePlus','Importer un héros','','',off),btn('importRaw','Box','Importer un GLB brut','','',off)][i]??''
  popup(safe(s.name),`<div class="files">${again}${files}${btn('history','History','Historique')}${btn('files','Folder','Fichiers')}</div>${files&&off?'<p>Arrête d’abord le travail en cours pour importer un fichier.</p>':''}`)
 }
}

