'use strict'
let drawer=false,compact=false,query='',selecting=false,filter='',finishedOpen=false,offerNext=false
const folded=new Set(),selection=new Set()
const narrow=matchMedia('(max-width: 900px)')
function resetNavigation(){
 drawer=selecting=finishedOpen=offerNext=false
 query=filter=''
 folded.clear()
 selection.clear()
}
function syncDrawer(){
 const open=drawer&&narrow.matches&&screen==='pipeline'
 for(const el of $$('header,footer,.pipeline main,.console')) el.inert=open
 const side=$('.library')
 if(side)side.inert=narrow.matches&&!open
}
narrow.onchange=syncDrawer
document.addEventListener('keydown',e=>{
 if(drawer&&!dialog.open&&!trigger&&e.key==='Escape'){
  e.preventDefault()
  navigationActions.drawer()
 }
})
/** Affiche un objet. Faux s’il n’a pas pu l’être : l’appelant agirait sur un autre. */
async function selectObject(id){
 dialog.close()
 const a=findAsset(id)
 drawer=false
 await send('select',{asset:id,project:a.project})
 return data.asset?.slug===id
}
async function visit(id){
 if(!await selectObject(id))return
 const state=panels()
 state.opened.add(state.step<0?3:state.step)
 if(screen!=='pipeline')location.hash='pipeline'
 else render()
 requestAnimationFrame(()=>$('.live .head button')?.focus())
}
function displayName(a){
 return data.assets.some(b=>!b.trashed&&b.slug!==a.slug&&a.project===b.project&&a.group===b.group&&a.name===b.name)?`${a.name} · ${a.slug}`:a.name
}
function thumb(a){
 return `<span class="thumb">${a.thumb?pic(a.thumb,'',a):ic('Box',18)}</span>`
}
function operation(a){
 const i=liveStep(a)
 if(i<0)return a.run.pass?'Passe '+pad(a.run.pass,3):NO_PASS
 const s=a.steps[i]
 return ({waiting:QUESTIONS[s.question]?.title,error:s.message,running:i===3&&a.run.pass?'Passe '+pad(a.run.pass,3)+' · '+s.tasks[s.finished]:s.tasks[s.finished],queued:s.reason})[s.status]??STATUS[s.status].label
}
function objectRow(a,nested=false){
 const id=a.slug,st=runStatus(a),selected=a===data.asset
 const detail=`${displayName(a)} · ${a.steps[liveStep(a)]?.name??'Reconstruction'} · ${operation(a)}`
 const control=selecting?`<span class="tick">${selection.has(id)?ic('Check',14):''}</span>`:`<span class="${safe(st)}">${statusIcon(st)}</span>`
 return `<div class="objectRow ${nested?'nested':''} ${selected?'current':''}">${btn((selecting?'mark-':'select-')+id,'',`${thumb(a)}<span class="ellipsis grow">${safe(displayName(a))}</span>${control}`,'asset',detail,selecting?pressed(selection.has(id)):`aria-current="${selected}"`)}
 ${selecting?'':btn('manage-'+id,'More','','mini','Actions · '+a.name)}<span class="tooltip">${safe(detail)}</span></div>`
}
function tree(){
 const all=library()
 if(!all.length)return '<p class="empty">Aucun objet</p>'
 if(query)return all.filter(a=>displayName(a).toLowerCase().includes(query.toLowerCase())).map(a=>a.group?btn('select-'+a.slug,'Component',safe(a.name)):objectRow(a)).join('')||'<p class="empty">Aucun résultat</p>'
 function branch(key,label,children,group){
   const open=!folded.has(key)
   const exp=btn('fold-'+key,open?'ChevronDown':'ChevronRight','','mini',open?'Replier '+label:'Déplier '+label,`aria-expanded="${open}"`)
   return `<div class="row branch">${exp}${btn(group?'select-'+group.slug:'fold-'+key,group?'Component':open?'FolderOpen':'Folder',`<span class="ellipsis">${safe(label)}</span><small>${children.length}</small>`,'grow',label)}</div>${open?`<div class="children">${children.map(child=>row(child,true)).join('')}</div>`:''}`
 }
 function row(a,nested){
   return a.group?branch(a.slug,a.name,all.filter(b=>b.parent===a.slug),a):objectRow(a,nested)
 }
 const folders=new Set([...project().folders,...all.map(a=>a.folder).filter(Boolean)]) // un objet copié à la main garde le sien
 return [...folders].map((name,i)=>branch('f'+i,name,all.filter(a=>!a.parent&&a.folder===name))).join('')+all.filter(a=>!a.folder&&!a.parent).map(a=>row(a,false)).join('')
}
function sidebar(){
 const trash=data.assets.filter(a=>a.project===data.project&&a.trashed)
 return `<aside class="library ${drawer?'open':''}" aria-label="Bibliothèque">
 <div class="row">${btn('projects','Folder',`<span class="ellipsis">${safe(project()?.name??'Aucun projet')}</span>${ic('ChevronDown',15)}`,'grow project')}${btn('drawer',narrow.matches?'X':'PanelLeft','','','Fermer la bibliothèque')}</div>
 ${project()?btn('new','Plus','Nouvel objet','primary'):''}
 <div class="search">${ic('Search',16)}<input type="search" value="${safe(query)}" placeholder="Rechercher" aria-label="Rechercher un objet" id="search"></div>
 <div class="row section"><h4>Objets · ${library().filter(a=>!a.group).length}</h4><div class="grow"></div>${btn('selection',selecting?'X':'Select','','mini',selecting?'Annuler la sélection':'Sélection multiple',pressed(selecting))}</div>
 <div class="tree">${tree()}</div>
 ${selecting?btn('batch','Play',`Préparer le lot (${selection.size})`,'primary','',selection.size?'':'disabled'):btn('trash','Trash',`Corbeille <small>${trash.length||''}</small>`,'trash')}
 </aside>${drawer?'<button type="button" class="shade" data-a="drawer" aria-label="Fermer le tiroir"></button>':''}`
}
function groupPage(a){
 return `<div class="track"><div class="crumb">${ic('Component')} Groupe de variantes</div><h1>${safe(a.name)}</h1>
 ${liveStep(a)<0?'':stepCard(0)}
 <div class="choices">${a.heroes.map(h=>btn('image-'+h.image,'',pic(h.image)+`<span>${safe(h.name)}</span>`)).join('')}</div>
 ${btn('gallery','Plus','Créer des variantes','primary')}<div class="files">${library().filter(b=>b.parent===a.slug).map(b=>objectRow(b)).join('')}</div></div>`
}
document.addEventListener('input',({target})=>{
 if(target.id==='search'){
  query=target.value
  $('.tree').innerHTML=tree()
  $('.tree').scrollTop=0
 }
})
// Suivi : l’ordre en file est global. Le filtrage ne réordonne jamais les autres lignes.
const groups={waiting:'À valider',running:'En cours',queued:'En file',error:'Échecs',done:'Terminés'}
function workRow(a,key,index,list){
 const st=runStatus(a),s=a.steps[liveStep(a)]??a.steps[3],id=a.slug
 let actions=''
 if(key==='waiting')actions=btn('decide-'+id,'',QUESTIONS[s.question].button,'attention')
 if(key==='running')actions=st==='stopping'?'<p>Arrêt en cours</p>':btn('haltAsk-'+id,'Square','Arrêter','border')
 if(key==='queued')actions=btn('up-'+id,'ChevronUp','','border','Monter',index?'':'disabled')+btn('down-'+id,'ChevronDown','','border','Descendre',index<list.length-1?'':'disabled')+btn('removeQueue-'+id,'X','Retirer','border')
 if(key==='error')actions=btn('errorLog-'+id,'Terminal','','border','Console de cet objet')+(a.run.id==null?'':btn('retry-'+id,'RotateCcw','Réessayer','border')) // fiche illisible : rien à relancer
 if(key==='done')actions=btn('result-'+id,'Columns2','Atelier','border')
 return `<div class="work">${btn('visit-'+id,'',`${key==='queued'?`<small>${pad(data.queue.indexOf(id)+1)}</small>`:''}${thumb(a)}<span class="ellipsis">${safe(displayName(a))}<small>${safe(project(a.project).name)}</small></span>`,'job',displayName(a))}
 <div class="operation"><b>${safe(s.name)}</b><p>${safe(operation(a))}</p></div><div class="row">${actions}</div></div>`
}
function workList(key){
 const all=key==='queued'?data.queue.map(findAsset):data.assets
 return all.filter(a=>!(a.group&&key==='done')&&!a.trashed&&(!filter||a.project===filter)&&(runStatus(a)===key||key==='running'&&runStatus(a)==='stopping'))
}
const gpuNotice=()=>data.held?`<div class="notice" role="alert"><p>${safe(data.held)} <a class="link" target="_blank" rel="noreferrer" href="https://colab.research.google.com/">Ouvrir Colab</a></p>${btn('continue','Check','C’est vérifié, reprendre la file')}</div>`:''
function suivi(){
 const picker=listButton('projectFilter','Filtrer par projet',filter,[{value:'',text:'Tous les projets'},...data.projects.map(p=>({value:p.id,text:p.name}))],id=>{filter=id;render()})
 const sections=Object.entries(groups).map(([key,title])=>{
  const items=workList(key)
  if(!items.length)return ''
  const heading=`${statusIcon(key)} ${title} <small>${items.length}</small>`
  const head=key==='done'?btn('finished','',heading+ic(finishedOpen?'ChevronUp':'ChevronDown'),'','',`aria-expanded="${finishedOpen}"`):key==='queued'&&data.paused?`<div class="row"><h2 class="row grow">${heading}</h2>${btn('continue','Play','Reprendre la file','primary')}</div>`:`<h2 class="row">${heading}</h2>`
  return `<section class="workGroup ${key}">${head}${key==='done'&&!finishedOpen?'':`<div class="jobs">${items.map((a,i)=>workRow(a,key,i,items)).join('')}</div>`}</section>`
 }).join('')
 const next=workList('waiting')[0]
 return `<main class="suivi"><div class="track"><div class="row"><h1 class="grow">Suivi</h1>${picker}</div>
 ${gpuNotice()}
 ${offerNext&&next?btn('decide-'+next.slug,'ArrowRight',`Suivant · ${safe(next.name)}`,'border nextJob'):''}
 ${sections||'<p class="empty">Aucun travail à suivre.</p>'}</div></main>`
}
function move(id,delta){
 const rows=workList('queued')
 const other=rows[rows.findIndex(a=>a.slug===id)+delta]
 const before=delta<0?other.slug:data.queue[data.queue.indexOf(other.slug)+1]??null
 command('move',{before},findAsset(id))
 $(`[data-a="visit-${CSS.escape(id)}"]`)?.focus()
}
async function manage(id){
 if(!await selectObject(id))return
 const a=data.asset
 popup(safe(displayName(a)),`<div class="files">${btn('rename','FileText','Renommer ou ranger')}${a.group?'':btn('duplicate','Copy','Dupliquer depuis une étape')+btn('files','Folder','Fichiers')+btn('history','History','Historique')}
 ${btn('discard','Trash','Mettre à la corbeille','danger','',busy(a)?'disabled':'')}</div>${busy(a)?'<p>Arrête d’abord le travail en cours.</p>':''}`)
}
const busy=a=>['running','stopping'].includes(runStatus(a))||['login','drive'].includes(a.steps[liveStep(a)]?.question)
const navigationActions={
 drawer(){
  if(!narrow.matches)compact=!compact
  else drawer=!drawer
  render()
  $(drawer?'.library [data-a=projects]':'.drawerButton')?.focus()
 },
 fold(id){if(!folded.delete(id))folded.add(id);render()},
 select:selectObject,visit,manage,
 selection(){selecting=!selecting;selection.clear();render()},
 mark(id){if(!selection.delete(id))selection.add(id);render()},
 batch(){
   const list=[...selection].map(findAsset)
   const ready=list.filter(a=>runStatus(a)==='ready').length
   const active=list.filter(a=>busy(a)||runStatus(a)==='queued').length
   popup('Préparer le lot',`<p>${ready} prêts · ${list.length-active-ready} incomplets ou indisponibles · ${active} déjà en cours ou en file</p>${footer(cancel(),btn('enqueue','Play',`Mettre en file (${ready})`,'primary','',ready?'':'disabled'))}`)
 },
 enqueue(){
   const assets=[...selection].filter(id=>runStatus(findAsset(id))==='ready')
   resetNavigation()
   confirmAction('enqueue',{assets})
   location.hash='suivi'
 },
 projects(){
  popup('Projets récents',`<div class="files">${data.projects.map(p=>btn(p.missing?'openFolder':'switchProject-'+p.id,p.id===data.project?'FolderOpen':'Folder',safe(p.name)+(p.missing?`<small>Introuvable dans ${safe(p.path)}</small>`:''))).join('')}</div>
  ${footer(project()?btn('paths','FolderOutput','Emplacement et export','border'):'',btn('openFolder','FolderOpen','Ouvrir un dossier','border'),btn('newProject','Plus','Créer un projet','primary'))}`)
 },
 switchProject(project){dialog.close();resetNavigation();send('select',{project})},
 newProject(){popup('Créer un projet',`<form data-kind="project"><label>Nom du projet<input required pattern=".*\\S.*" name="name"></label>${footer(cancel(),submit('Créer'))}</form>`)},
 openFolder(){popup('Ouvrir un projet',`<form data-kind="open"><label>Dossier du projet<input required name="path" placeholder="~/Documents/Projets_3D/Forge"></label>${footer(cancel(),submit('Ouvrir'))}</form>`)},
 paths(){popup('Emplacement et export',`<form data-kind="paths"><p>Dossier du projet : <code>${safe(project().path)}</code></p><div class="files">${btn('relocate','FolderOutput','Déplacer le projet')}${btn('storage','HardDrive','Stockage et nettoyage')}</div><label>Copie du GLB<input name="output" placeholder="Facultatif" value="${safe(project().output)}"></label>${footer(cancel(),submit('Enregistrer'))}</form>`)},
 relocate(){popup('Déplacer le projet',`<form data-kind="relocate"><p>Tout est copié et vérifié avant d’ouvrir la nouvelle place. L’ancien dossier reste intact, tu choisiras ensuite de le garder ou non. Pendant la copie, ce projet ne peut ni changer ni calculer.</p><label>Nouveau dossier, qui n’existe pas encore<input required pattern=".*\\S.*" name="path" value="${safe(project().path)}"></label><p id="copying" role="status" hidden>Copie et vérification en cours…</p>${footer(cancel(),submit('Déplacer'))}</form>`)},
 removeOld(){confirmAction('removeOld')},
 storage(){lookup('Stockage · '+safe(project().name),'storage',{project:data.project},storageView)},
 emptyAsk(){confirmation('Vider la corbeille ?',`${plural(stored.trashed,'objet sera supprimé','objets seront supprimés')} définitivement, archives comprises : ${bytes(stored.trash)}. Plus rien ne pourra être restauré.`,'emptyTrash','Supprimer définitivement')},
 async emptyTrash(){if(!await confirmAction('emptyTrash'))navigationActions.storage()},
 purgeAsk(id){confirmation('Supprimer ces archives ?',`Les anciennes reprises de ${safe(displayName(findAsset(id)))} seront supprimées définitivement : ${bytes(stored.assets.find(one=>one.asset===id).archives)}. Ses résultats actuels restent, mais son historique n’aura plus rien à restaurer.`,'purge-'+id,'Supprimer définitivement')},
 async purge(id){if(!await confirmAction('purge',target(findAsset(id))))navigationActions.storage()},
 drive(){lookup('Nettoyer sur Drive','drive',{project:data.project},driveView)},
 async cleanDrive(){
  const button=$('.dfoot .primary'),refused=await confirmAction('cleanDrive',{keys:removable.map(one=>one.key)})
  if(!refused)notify('Ces calculs ne sont plus sur Drive.')
  else if(button.isConnected)navigationActions.drive() // ce qui reste, à essayer de nouveau
 },
 rename(){
  popup('Renommer ou ranger',`<form data-kind="rename"><label>Titre<input required pattern=".*\\S.*" name="name" value="${safe(data.asset.name)}"></label><label>Dossier<input list="folders" name="folder" value="${safe(data.asset.folder)}" placeholder="Aucun dossier"><datalist id="folders">${project().folders.map(f=>`<option value="${safe(f)}"></option>`).join('')}</datalist></label>${footer(cancel(),submit('Enregistrer'))}</form>`)
 },
 duplicate(){popup('Dupliquer depuis…',`<div class="files">${data.asset.steps.map((s,i)=>btn('copyStep-'+i,STEP_UI[i].icon,safe(s.name),'','',data.asset.steps.slice(0,i).every(s=>s.status==='done')?'':'disabled')).join('')}</div>`)},
 copyStep(i){query='';confirmAction('duplicate',{step:+i})},
 discard(){
  const a=data.asset,name=safe(displayName(a)),count=library().filter(b=>b.parent===a.slug).length
  if(!count)return confirmation('Mettre à la corbeille ?',`${name} quittera la bibliothèque et la file. Tu pourras le restaurer sans relancer de calcul.`,'remove','Mettre à la corbeille')
  popup('Mettre à la corbeille ?',`<p>${name} réunit ${plural(count,'variante','variantes')}. Si tu retires le groupe seul, elles restent dans la bibliothèque avec leurs résultats. Tout ce qui part quitte aussi la file, et peut être restauré sans relancer de calcul.</p>
  ${footer(cancel(),btn('remove-all','Trash',`Tout retirer (${count+1})`,'border'),btn('remove','','Retirer le groupe seul','primary'))}`)
 },
 remove(all){selection.clear();confirmAction('trash',{variants:!!all})},
 trash(){
  const rows=data.assets.filter(a=>a.trashed&&a.project===data.project)
  popup('Corbeille',`<div class="files">${rows.map(a=>btn('restore-'+a.slug,'RotateCcw',`<span class="ellipsis">${safe(a.name)}</span><small>Restaurer</small>`)).join('')||'<p>La corbeille est vide.</p>'}</div>${footer(btn('storage','HardDrive','Stockage','border'))}`)
 },
 restore(id){dialog.close();command('untrash',{},findAsset(id));visit(id)},
 finished(){finishedOpen=!finishedOpen;render()},
 async decide(id){if(await selectObject(id))ACTIONS.answer()},
 retry(id){command('resume',{},findAsset(id))},
 async errorLog(id){if(await selectObject(id))ACTIONS.log('Avertissements')},
 async haltAsk(id){if(await selectObject(id))ACTIONS.stop()},
 up:id=>move(id,-1),down:id=>move(id,1),
 continue(){command('continue')},
 removeQueue(id){command('dequeue',{},findAsset(id))},
 async result(id){if(await selectObject(id))location.hash='atelier'}
}
const bytes=n=>n<1e9?integer(Math.ceil(n/1e6))+' Mo':(n/1e9).toFixed(1).replace('.',',')+' Go'
let stored=null,removable=[] // ce que montrent les fenêtres Stockage et Drive
function storageView(sizes){
 stored=sizes
 const rows=sizes.assets.map(({asset,archives})=>btn('purgeAsk-'+asset,'Trash',`<span class="ellipsis">${safe(displayName(findAsset(asset)))}</span><small>${bytes(archives)}</small>`,'','Supprimer les archives · '+findAsset(asset).name))
 return `<div class="affected"><p>Résultats · <b>${bytes(sizes.results)}</b></p><p>Archives · <b>${bytes(sizes.archives)}</b></p><p>Corbeille · <b>${bytes(sizes.trash)}</b></p></div>
 <p>${sizes.archives+sizes.trash?`Tu peux récupérer jusqu’à ${bytes(sizes.archives+sizes.trash)}. Rien n’est supprimé sans ton accord.`:'Rien à récupérer : il n’y a que des résultats actuels.'}</p>
 <div class="files">${sizes.trash?btn('emptyAsk','Trash',`Vider la corbeille<small>${plural(sizes.trashed,'objet','objets')} · ${bytes(sizes.trash)}</small>`):''}</div>
 ${rows.length?`<h3>Archives par objet</h3><div class="files">${rows.join('')}</div>`:''}
 ${footer(btn('drive','Cloud','Nettoyer sur Drive','border'),btn('close','Check','Terminé','primary'))}`
}
function driveView({items,others}){
 removable=items.filter(one=>!one.kept)
 const row=({name,key,size,kept})=>`<p>${safe(name)} <small>${safe(key.split('-').at(-1))} · ${bytes(size)}${kept?' · '+safe(kept):''}</small></p>`
 const block=(title,list)=>list.length?`<div class="affected"><b>${title}</b>${list.map(row).join('')}</div>`:''
 const size=removable.reduce((sum,one)=>sum+one.size,0)
 return `<p>${items.length?'Les calculs du brut 3D que ce projet a laissés sur ton Drive. Les fichiers de cette machine ne changent pas.':'Ce projet n’a rien laissé sur ton Drive.'}</p>
 ${block('À supprimer',removable)}${block('À garder',items.filter(one=>one.kept))}
 ${others?`<p>${plural(others,'autre élément n’est pas reconnu ou vient','autres éléments ne sont pas reconnus ou viennent')} d’un autre projet : rien n’y touche.</p>`:''}
 ${footer(btn('close','','Fermer'),removable.length?btn('cleanDrive','Trash',`Supprimer ${plural(removable.length,'calcul','calculs')} de Drive · ${bytes(size)}`,'primary'):'')}`
}
function movedForm(old){
 if(!dialog.querySelector('[data-kind=relocate]'))return notify('Projet déplacé. L’ancien dossier est toujours là.') // la fenêtre a été fermée entre-temps
 popup('Projet déplacé',`<p>Chaque fichier a été vérifié à sa nouvelle place. L’ancien dossier est intact : <code>${safe(old)}</code></p><p>Le supprimer est définitif. S’il a changé depuis la copie, il sera gardé.</p>${footer(btn('removeOld','Trash','Supprimer l’ancien dossier','border danger'),btn('close','Check','Le garder','primary'))}`)
}
/** Le dossier ouvert est la copie d’un projet toujours en place. */
function copyForm(path,other){
 const choice=(value,text)=>`<label class="check"><input type="radio" name="copy" value="${value}" ${value==='clone'?'checked':''}> ${text}</label>`
 popup('Ce projet est une copie',`<form data-kind="copy"><p>L’original est toujours dans <code>${safe(other)}</code>.</p><input type="hidden" name="path" value="${safe(path)}">
 ${choice('clone','En faire un projet à part')}${choice('attach','L’utiliser à la place de l’original, dont les fichiers restent intacts')}${footer(cancel(),submit('Ouvrir'))}</form>`)
}
const navigationForms={
 project(form){resetNavigation();confirmAction('project',{name:form.get('name').trim()})},
 open(form){resetNavigation();confirmAction('open',{path:form.get('path').trim()})},
 copy(form){confirmAction('open',Object.fromEntries(form))},
 paths(form){confirmAction('project',Object.fromEntries(form))},
 async relocate(form){
  const copying=$('#copying')
  copying.hidden=false
  await confirmAction('relocate',{path:form.get('path').trim()})
  copying.hidden=true
 },
 rename(form){confirmAction('edit',{changes:{name:form.get('name').trim(),folder:form.get('folder').trim()}});render()}
}

