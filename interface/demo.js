'use strict'
// La simulation, sans serveur, pour essayer la page et la tester : `send` reçoit ses réponses et modifie `data`.
const DEMO = true
const inHours = (hours) => Date.now() / 1000 + hours * 3600
data.limits = {
  ChatGPT: { windows: [{ name: '5 h', used: 71, reset: inHours(3) }, { name: 'Semaine', used: 59, reset: inHours(120) }] },
  Claude: { windows: [{ name: '5 h', used: 34, reset: inHours(2) }, { name: 'Semaine', used: 96, reset: inHours(160) }] },
  Gemini: { windows: null }, // la lecture a échoué
}
// Les scénarios restent immobiles jusqu’à un geste. Seuls les calculs déclenchés par ce geste avancent.
const MOMENTS = {
 multi:'Plusieurs objets actifs', empty:'Projet vide', coffre:'Coffre arrêté', hero:'Galerie de héros', error:'Erreur de connexion',
 library:'Bibliothèque de 100 objets', paused:'File après un redémarrage', gpu:'GPU à vérifier',
 draft:'01 · Brouillon incomplet', blocked:'02 · Prérequis manquant', ready:'03 · Prête', queued:'04 · En file',
 raw:'05 · En cours', views:'06 · À valider', stopping:'07 · Arrêt en cours', stopped:'08 · Arrêtée', failed:'09 · Échec', done:'10 · Terminée',
 long:'Titre très long', twins:'Deux titres identiques', missing:'Image absente', bare:'Aucune référence',
 login:'Connexion à Flow', drive:'Accès à Drive', front:'Avant de l’objet', paint:'Peinture des vues', exceptions:'Vues à corriger', rebuild:'Reconstruction',
}
const GPU_UNSURE = 'Google ne confirme pas que le GPU Colab est rendu : il tourne peut-être encore. Aucun autre ne sera demandé avant ta vérification, sur Colab, dans « Gérer les sessions ».'
let moment = 'multi', serial=0, draining=false // draining : la file avance
const timers = new Map()
const archives = new Map() // reprises de chaque objet, avec l’état à remettre en place
let onDrive = [] // ce que la démo prétend trouver sur Drive
const interrupted = new Map()
const drawing = new Map() // série en cours : ce qui a été demandé, et l’état des étapes à rendre après
const states = {
 draft:[0,'draft'], ready:[0,'ready'], login:[0,'waiting',1,'login'], hero:[0,'waiting',2,'hero'],
 queued:[1,'queued'], raw:[1,'running',3], drive:[1,'waiting',2,'drive'], stopped:[1,'stopped',3],
 stopping:[1,'stopping',3], front:[2,'waiting',1,'front'], paint:[2,'running',2], views:[2,'waiting',3,'views'],
 error:[2,'error',2], rebuild:[3,'running',5], done:[3,'done',6],
}
// Comme TOOLS (pipeline.py) et PARALLEL (config.py), sans Gemini : ici, les idées et les images ne font qu’un.
const PARALLEL={Flow:1,'GPU local':1,Colab:1,Blender:3,Agent:1}
const tool=a=>[a.run.hero&&!a.run.extra?'GPU local':'Flow',a.settings.where==='local'?'GPU local':'Colab',a.run.front?'Flow':'Blender','Agent'][liveStep(a)]
const users=a=>data.assets.filter(b=>b!==a&&busy(b)&&tool(b)===tool(a))
const free=a=>users(a).length<PARALLEL[tool(a)]
function reason(a){
 if(data.held&&tool(a)==='Colab')return 'Colab en pause, à vérifier'
 if(data.paused)return 'File en pause'
 return tool(a)+' occupé'+(free(a)?'':' par '+users(a).map(b=>`« ${b.name} »`).join(', '))
}
function log(a,text,tool='Démo',level){
 a.events.unshift({time:new Date().toLocaleTimeString('fr-FR'),text,tool,level})
}
function addSeries(a,{description,references,count,mode,model}){
 const id=a.series.length+1
 a.series.push({id,description,references,count,mode,model})
 for(const hero of EXAMPLE.heroes.slice(0,count)){
   const n=a.heroes.length+1,direct=mode==='direct',k=hero.number
   a.heroes.push({number:n,name:direct?'Essai '+k:hero.name,image:'p'+k,series:id,model,sent:messageFor(direct?description:hero.name,references.length,count,k)})
 }
 if(!a.run.hero)a.run.imageModel=model
}
function stage(a,i,status,finished=0,question){
 const s=a.steps[i]
 Object.assign(s,{status,finished,question})
 if(status==='queued'){
   s.reason=reason(a)
   data.queue.push(a.slug)
 }
 if(status==='done') s.summary=[imported(0,a)?'Image importée':`${a.heroes.length} propositions · Héros ${pad(a.run.hero)}`,a.run.raw?'GLB importé':a.settings.where==='local'?a.settings.raw:'TRELLIS.2 · Texture '+(+a.settings.texture/1024)+'K','6 vues validées','Passe '+pad(a.run.pass,3)][i]
 if(status==='error'){
   s.message='Flow est resté inaccessible pendant 5 min. Reconnecte-toi à Google. Les rendus argile sont conservés.'
   log(a,s.message,'Flow','error')
 }
}
function sample(name,state,thumb=null,extra={}){
 const a={...structuredClone(EXAMPLE),slug:'o'+(++serial),name,thumb,...extra}
 const [i,status,finished,question]=states[state]
 a.heroes=[]
 if(i||question==='hero') addSeries(a,{...a,...a.settings})
 else {
   a.description=state==='draft'?'':a.description
   a.settings.count=4
 }
 if(!i) a.run.hero=null
 else if(thumb) a.run.hero=Number(thumb.slice(1))
 if(i<3){
   Object.assign(a,{passes:[],critiques:[],defects:[],report:null,events:a.events.slice([13,11,9][i])})
   Object.assign(a.run,{model:false,pass:0,gpu:i===1&&finished>=2?'L4':null,started:null})
   if(question!=='views') a.views=state==='paint'?a.views.slice(0,3):[]
 }
 if(i>=2&&question!=='front') a.run.front='front'
 if(status==='done') a.run.ended=Date.now()/1000
 a.steps.forEach((s,j)=>stage(a,j,j<i?'done':'blocked'))
 stage(a,i,status,finished,question)
 a.run.reference=a.thumb
 data.assets.push(a)
 return a
}
/** Un groupe ne garde que sa galerie et l’étape qui dessine de nouvelles séries. */
function becomeGroup(a){
 a.group=true
 a.steps=[{...a.steps[0],status:'done',tasks:a.steps[0].tasks.slice(0,2)}]
 a.run.hero=null
}
/** Garde les résultats que la suite va remplacer, à partir de l’étape `step`. */
function archive(a,step){
 const steps=[0,1,2,3].filter(i=>i>=step&&(a.steps[i].status==='done'||i===3&&a.run.pass))
 if(!steps.length)return
 const {passes,critiques,defects,report,views,thumb,heroes,series,description,references,run}=a
 const state=structuredClone({steps:a.steps,passes,critiques,defects,report,views,thumb,heroes,series,description,references,run})
 if(state.steps[3].status==='running')state.steps[3].status='stopped'
 archives.set(a,[{id:'reprise_'+pad(++serial),date:Date.now()/1000,steps,gallery:!step,passes:passes.length,score:passes.at(-1)?.score??null,model:run.model,used:{...a.settings},picture:imageURL(run.pass?'r'+run.pass:a.thumb,a),blocker:null,state},...archives.get(a)??[]])
}
function goTo(name){
 for(const timer of timers.values())clearTimeout(timer)
 timers.clear()
 interrupted.clear()
 drawing.clear()
 archives.clear()
 onDrive=[{key:'coffre-1a2b3c-00aa11bb',name:'Coffre',size:48e6,kept:null},{key:'golem-4d5e6f-22cc33dd',name:'Golem de forge',size:51e6,kept:null},{key:'belier-7a8b9c-44ee55ff',name:'Bélier cuirassé',size:2e6,kept:'calcul en cours ou en file'}]
 moment=name
 data.queue=[]
 data.held=name==='gpu'?GPU_UNSURE:null
 data.paused=['paused','gpu'].includes(name)
 draining=false
 data.assets=[]
 data.projects=[{id:'forge',name:'Forge mécanique',folders:[],path:'~/Projets/Forge',output:''},{id:'ruins',name:'Ruines antiques',folders:[],path:'~/Projets/Ruines',output:''}]
 data.project='forge'
 if(name==='multi'||name==='library'){
   data.projects[0].folders=['Sentinelles','Accessoires']
   const folder='Sentinelles'
   sample('Robot guerrier','rebuild','p2',{folder})
   sample('Tour de siège','hero','p1',{folder})
   sample('Bélier cuirassé','raw','p5',{folder})
   sample('Canon léger','queued',null,{folder:'Accessoires'})
   sample('Coffre','stopped',null,{folder:'Accessoires'})
   const group=sample('Gardiens','hero','p7')
   becomeGroup(group)
   sample('Golem de forge','views','p7',{parent:group.slug})
   sample('Garde de porcelaine','done','p3',{parent:group.slug})
   sample('Duelliste solaire','queued','p6')
   sample('Colosse des abysses','error','p4')
   sample('Hussard aérien','done','p8',{project:'ruins'})
   if(name==='library'){
    for(let i=10;i<=100;i++)sample('Automate '+pad(i,3),i%9?'done':'hero','p'+(1+i%8))
   }
 }else if(name==='paused'){
   sample('Coffre','hero')
   sample('Canon léger','queued','p5')
   sample('Duelliste solaire','ready')
   stage(data.assets[2],0,'queued')
   sample('Colosse des abysses','error','p4')
 }else if(name==='gpu'){
   stage(sample('Coffre','raw','p5'),1,'error',3)
   data.assets[0].steps[1].message=GPU_UNSURE
   sample('Canon léger','queued','p5')
   sample('Golem de forge','views','p7')
 }else if(name!=='empty'){
   const state=({coffre:'stopped',failed:'error',bare:'ready',long:'rebuild',missing:'hero',twins:'ready',exceptions:'views',blocked:'draft'})[name]??name
   const title=name==='coffre'||name==='twins'?'Coffre':name==='long'?'Éclaireur des profondeurs de la forge mécanique, série spéciale avec armure renforcée et deux canons de siège déployables':'Robot guerrier'
   const a=sample(title,state,['draft','ready','hero','login'].includes(state)||name==='coffre'?null:'p2')
   if(name==='twins')sample(title,'stopped',null)
   if(name==='missing')a.missing=['p2']
   if(name==='exceptions'){
    a.views[0].attempts[0].score=.95
    a.views[2].attempts[0].score=.949
    a.views[4].attempts[0].score=null
    a.views[5].attempts=[]
   }
 }
 data.asset=data.assets[0]??null
 resetUI()
 if(name==='blocked')panels().opened=new Set([1])
 render()
}
function later(a,fn,ms=3000){
 clearTimeout(timers.get(a))
 timers.set(a,setTimeout(()=>{fn();advance();render()},ms))
}
function finish(a,i){
 stage(a,i,'done')
 log(a,a.steps[i].name+' terminée')
 if(i===3){a.run.model=true;return}
 const next=liveStep(a) // un brut importé avant le héros est déjà fait
 if(next<i)return
 stage(a,next,'ready')
 if(a.auto[next])start(a)
 if(runStatus(a)==='queued')data.queue.unshift(data.queue.pop()) // déjà commencé : devant les autres
}
/** Le résultat de cette étape vient d’un fichier : la suite est prête, mais rien ne démarre. */
function settle(a,i){
 stage(a,i,'done')
 const next=liveStep(a)
 if(next>i)stage(a,next,'ready')
}
/** Les tâches du brut suivent l’endroit où il est calculé. */
function place(a){
 a.steps[1].tasks=a.settings.where!=='local'?[...EXAMPLE.steps[1].tasks]:a.settings.raw==='Pixal3D'?['Angle de vue','Pixal3D','Redressement']:['TRELLIS.2','Allègement']
}
function compute(a,i,op){
 stage(a,i,'running',op)
 if(i===0)later(a,()=>finish(a,0),1200)
 if(i===1){
   a.run.gpu=a.settings.where==='local'?'cette machine':a.settings.gpu.split(' ')[0]
   later(a,()=>finish(a,1))
 }
 if(i===2)later(a,()=>{
   a.views=structuredClone(EXAMPLE.views)
   if(a.settings.autoViews&&a.views.every(v=>conforms(v.attempts[v.kept],a.settings.iou)))finish(a,2)
   else stage(a,2,'waiting',3,'views')
 })
 if(i===3)later(a,()=>{
   for(const k of ['passes','critiques','defects','report']) a[k]=structuredClone(EXAMPLE[k])
   a.run.pass=7
   finish(a,3)
 },5000)
}
function advance(){
 for(const a of data.queue.map(findAsset)){
  if(draining&&free(a)){
   data.queue=data.queue.filter(id=>id!==a.slug)
   start(a)
  }else a.steps[liveStep(a)].reason=reason(a)
 }
}
function start(a){
 const i=liveStep(a)
 if(draining&&!free(a))return stage(a,i,'queued')
 a.run.id++
 log(a,'Démarrage · '+a.steps[i].name)
 if(i===0){
   if(a.run.hero)return compute(a,0,3)
   stage(a,0,'running')
   later(a,()=>{addSeries(a,{...a,...a.settings});stage(a,0,'waiting',2,'hero')},1500)
 }else if(i===1)a.settings.where==='local'?compute(a,1,0):stage(a,1,'waiting',2,'drive')
 else if(i===2)a.run.front?compute(a,2,2):stage(a,2,'waiting',1,'front')
 else {a.run.agent=a.settings.agent;compute(a,3,0)}
}
function unqueue(a){
 data.queue=data.queue.filter(id=>id!==a.slug)
 stage(a,liveStep(a),'ready')
}
function resetFrom(a,i){
 clearTimeout(timers.get(a))
 drawing.delete(a)
 a.run.extra=false
 if(runStatus(a)==='queued'&&liveStep(a)>=i)unqueue(a)
 a.version++
 a.steps.forEach((s,j)=>{if(j>=i)stage(a,j,'blocked')})
 if(!i) {a.run.hero=null;a.thumb=null}
 if(i<=1)a.run.gpu=a.run.raw=null
 if(i<=2){a.views=[];a.run.front=null}
 Object.assign(a.run,{pass:0,model:false})
 Object.assign(a,{passes:[],report:null,critiques:[],defects:[]})
 if(liveStep(a)===i)stage(a,i,i||a.description.trim()?'ready':'draft')
}
function draw(a){
 stage(a,0,'running',1)
 later(a,()=>{addSeries(a,drawing.get(a).inputs);restore(a)},1500)
}
function restore(a){
 a.steps=drawing.get(a).steps
 a.run.extra=false
 drawing.delete(a)
}
function retain(a,number){
 const hero=a.heroes.find(h=>h.number===number)
 const series=a.series.find(s=>s.id===hero.series)
 a.run.hero=number
 a.run.imageModel=series.model??null
 a.thumb=a.run.reference=hero.image
 a.description=series.description||a.description
 a.references=series.references.slice()
 stage(a,0,'ready',3)
}

// Les commandes d’objet portent project, asset (slug) et run (id d’exécution).
// Les actions locales (ouverture de panneau, focus…) restent dans l’interface.
const replies={
 // select : asset à afficher. project seul sélectionne le premier objet du projet.
 select(a,{project}){
  data.project=project
  data.asset=a??library()[0]??null
 },
 // project : name pour un projet vide, ou output pour le projet ouvert.
 project(a,{name,output}){
  if(name){
    data.projects.push({name,id:'p'+(++serial),folders:[],path:'~/Projets/'+name,output:''})
    replies.select(null,{project:data.projects.at(-1).id})
  }else Object.assign(project(),{output})
 },
 // open : path d’un projet existant, même déplacé. Le serveur répond { copy: autre dossier } si c’est la copie d’un projet
 // toujours en place : renvoyer alors copy = attach (il remplace l’autre) ou clone (projet à part, nouveaux identifiants).
 open(a,{path,copy}){
  const folder=p=>p.split('/').filter(Boolean).at(-1),twin=data.projects.find(p=>p.path!==path&&folder(p.path)===folder(path))
  if(twin&&!copy)return copyForm(path,twin.path)
  if(copy==='attach')replies.select(null,{project:twin.id})
  else replies.project(null,{name:folder(path)})
  project().path=path
 },
 // create : objects = [{name, references}], ordre de saisie conservé.
 create(a,{objects}){
   const created=objects.map(o=>sample(o.name,'draft',null,{project:data.project,references:o.references}))
   data.asset=created[0]
 },
 // edit : changes contient le titre (name), le dossier (folder), description ou references.
 edit(a,{changes}){
  Object.assign(a,changes)
  if(a.folder&&!project().folders.includes(a.folder))project().folders.push(a.folder)
  if('description'in changes&&['draft','ready','queued'].includes(runStatus(a))&&!liveStep(a)){
   if(!a.description.trim()&&runStatus(a)==='queued')unqueue(a)
   if(runStatus(a)!=='queued')stage(a,0,a.description.trim()?'ready':'draft')
  }
 },
 // relocate : path du nouveau dossier. Le serveur répond { old: l’ancien dossier }, resté intact ; removeOld le supprime.
 relocate(a,{path}){
  const old=project().path
  project().path=path
  movedForm(old)
 },
 removeOld(){notify('Ancien dossier supprimé.')},
 // trash : refusé pendant un calcul. variants vrai emmène aussi les variantes d’un groupe. untrash les ramène ensemble, sans rien relancer.
 trash(a,{variants}){
  for(const one of [a,...variants?data.assets.filter(b=>b.parent===a.slug&&!b.trashed):[]]){
   if(busy(one))return notify(`« ${one.name} » est en cours de calcul : arrête-le d’abord.`)
  }
  for(const one of [a,...variants?data.assets.filter(b=>b.parent===a.slug&&!b.trashed):[]]){
   if(runStatus(one)==='queued')unqueue(one)
   Object.assign(one,{trashed:true,trashedWith:one===a?null:a.slug})
  }
  for(const one of data.assets)if(!variants&&one.parent===a.slug)Object.assign(one,{parent:null,formerly:a.slug})
  if(data.asset.trashed)data.asset=library()[0]??null
 },
 untrash(a){
  for(const one of data.assets){
   if(one===a||one.trashedWith===a.slug)one.trashed=false
   if(one.formerly===a.slug)one.parent=a.slug
  }
 },
 // emptyTrash : tout le projet. purge : les archives de l’objet. Les deux sont définitifs.
 emptyTrash(a,{project}){data.assets=data.assets.filter(b=>b.project!==project||!b.trashed)},
 purge(a){archives.delete(a)},
 // cleanDrive : keys lues par ask('drive'). Un refus dit ce qui reste.
 cleanDrive(a,{keys}){onDrive=onDrive.filter(one=>!keys.includes(one.key))},
 // restore : archive = id d’une reprise lue par ask('history'). Ce qu’elle remplace est archivé, et rien ne démarre.
 restore(a,{archive:id}){
  const list=archives.get(a),one=list.find(b=>b.id===id),run=a.run.id+1
  clearTimeout(timers.get(a))
  if(runStatus(a)==='queued')unqueue(a)
  archives.set(a,list.filter(b=>b!==one))
  archive(a,one.steps[0])
  Object.assign(a,structuredClone(one.state),{version:a.version+1})
  a.run.id=run
 },
 // export : refait la copie du modèle livré dans le dossier de sortie.
 export(a){a.run.exported=true},
 // duplicate : step = indice de départ, ou pass = passe à conserver. La copie est indépendante et ne lance rien.
 duplicate(a,{step,pass}){
  const copy=structuredClone(a)
  Object.assign(copy,{name:a.name+' · copie',slug:'o'+(++serial),parent:null,events:[],version:1})
  data.assets.push(copy)
  data.asset=copy
  if(pass){truncate(copy,pass);stage(copy,3,'ready')}
  else resetFrom(copy,step)
  if(step===0)copy.heroes=copy.series=[]
 },
 // settings : changes contient uniquement les champs modifiés de l’objet.
 settings(a,{changes}){Object.assign(a.settings,changes);if(changes.where||changes.raw)place(a)},
 // machine : changes contient les préférences partagées.
 machine(a,{changes}){Object.assign(data.machine,changes)},
 // auto : step (1 à 3), enabled (booléen), sans départ rétroactif.
 auto(a,{step,enabled}){a.auto[step]=enabled},
 // start : step prêt à lancer. enqueue : assets = slugs prêts du lot.
 start(a,{step}){if(step===liveStep(a)&&runStatus(a)==='ready')start(a)},
 enqueue(a,{assets}){
   for(const id of assets){
    const target=findAsset(id)
    if(runStatus(target)==='ready')stage(target,liveStep(target),'queued')
   }
 },
 // move : before = slug de la ligne suivante, null pour la fin. dequeue : cible seule.
 move(a,{before}){
  data.queue=data.queue.filter(id=>id!==a.slug)
  data.queue.splice(before?data.queue.indexOf(before):data.queue.length,0,a.slug)
 },
 dequeue:unqueue,
 // continue : la file repart. Rien ne le fait à la place de l’utilisateur.
 continue(){
  data.paused=false
  data.held=null
  draining=true
 },
 // login et drive : autorisation simulée pour la cible, sans identifiant de connexion.
 login(a){addSeries(a,{...a,...a.settings});stage(a,0,'waiting',2,'hero')},
 drive(a){compute(a,1,3)},
 // series : description, references, mode, model et count de la nouvelle série. Refusée si l’objet calcule ou attend dans la file.
 // Le héros actif et la suite ne changent pas, même une fois la série dessinée.
 series(a,{description,references,mode,model,count}){
  if(busy(a)||runStatus(a)==='queued')return notify('Cet objet calcule ou attend dans la file.')
  Object.assign(a.settings,{mode,model,count})
  drawing.set(a,{inputs:{description,references,mode,model,count},steps:structuredClone(a.steps)})
  a.run.extra=!!a.run.hero||a.group
  if(!a.run.extra)Object.assign(a,{description,references})
  draw(a)
 },
 // abandon : oublie une série en plus, arrêtée ou en échec. L’objet reprend où il en était.
 abandon:restore,
 // hero : number identifie l’image, même entre séries.
 hero(a,{number}){drawing.delete(a);retain(a,number);start(a)},
 // variants : choices = [{number,name}], enqueue lance ou laisse prêt au détourage. L’objet devient un groupe ;
 // s’il a déjà un héros, il reste intact et rejoint un nouveau groupe.
 variants(a,{choices,enqueue}){
  let group=a
  if(a.parent)group=findAsset(a.parent)
  else if(a.run.hero){
    group={...structuredClone(a),slug:'o'+(++serial)}
    data.assets.push(group)
    a.parent=group.slug
  }
  if(!group.group)becomeGroup(group)
  for(const {name,number} of choices){
   const child=structuredClone(a)
   Object.assign(child,{slug:'o'+(++serial),parent:group.slug,group:false,name,events:[],steps:structuredClone(EXAMPLE.steps)})
   child.heroes=child.heroes.filter(h=>h.number===number)
   child.series=child.series.filter(s=>s.id===child.heroes[0].series)
   resetFrom(child,0)
   retain(child,number)
   data.assets.push(child)
   if(enqueue)stage(child,0,'queued',3)
  }
  data.asset=group
 },
 // importHero : file = { name, url } vérifié par la page, cut vrai si l’image est déjà détourée, description pour les vues.
 // Le héros précédent et sa suite sont archivés. Un brut importé avant lui est gardé. Rien ne démarre.
 importHero(a,{file,cut,description}){
  if(a.run.hero){archive(a,0);resetFrom(a,0)}
  else if(runStatus(a)==='queued')unqueue(a)
  const number=Math.max(0,...a.heroes.map(h=>h.number))+1,id=a.series.length+1
  a.series.push({id,mode:'import',file,cut,description,references:[],count:1})
  a.heroes.push({number,name:file.name.replace(/\.\w+$/,''),image:'h'+number,series:id})
  a.media['h'+number]=file.url
  retain(a,number)
  if(cut)settle(a,0)
 },
 // importRaw : file = { name, url } vérifié par la page. L’ancien brut et sa suite sont archivés. Rien ne démarre.
 importRaw(a,{file}){
  archive(a,1)
  resetFrom(a,1)
  a.run.raw=file
  settle(a,1)
 },
 // front : view est la clé du rendu d’argile.
 front(a,{view}){a.run.front=view;start(a)},
 // views : keep associe face et indice d’essai, redo liste les faces à repeindre explicitement.
 views(a,{keep,redo}){
  for(const v of a.views){
   v.kept=keep[v.id]
   if(redo.includes(v.id)){
    v.kept=v.attempts.push({image:v.id,score:.99})-1
   }
   v.image=v.attempts[v.kept]?.image
  }
  if(!redo.length)finish(a,2)
  else notify('Nouvel essai simulé. Vérifie les vues.')
 },
 // stop et resume : cible seule. Conserver la question ou l’opération interrompue.
 stop(a){
  const i=liveStep(a),s=a.steps[i]
  interrupted.set(a,{...s})
  stage(a,i,'stopping',s.finished)
  later(a,()=>{stage(a,i,'stopped',s.finished);log(a,'Travail arrêté')},900)
 },
 resume(a){
  const i=liveStep(a),s=interrupted.get(a)??a.steps[i]
  if(tool(a)==='Colab')data.held=null // il a vérifié
  if(drawing.has(a))draw(a)
  else if(s.question)a.steps[i]={...s}
  else if(i===0&&!a.run.hero)start(a)
  else compute(a,i,s.finished)
  log(a,'Travail repris')
 },
 // rerun : étape step et nouveaux settings à appliquer après confirmation.
 rerun(a,{step,settings}){archive(a,step);resetFrom(a,step);a.settings=settings;place(a);if(runStatus(a)==='ready')start(a)},
 // restart : numéro pass et message facultatif pour l’agent.
 restart(a,{pass,message}){
  clearTimeout(timers.get(a))
  archive(a,3)
  truncate(a,pass)
  a.run.id++
  stage(a,3,'running',1)
  log(a,`Reprise à la passe ${pad(pass,3)} · ${message}`,'Reconstruction')
 },
}
function truncate(a,pass){
 a.passes.length=pass
 a.critiques=a.critiques.filter(c=>c.pass<pass)
 if(!a.critiques.length)a.defects=[] // la première critique crée la liste
 Object.assign(a.run,{pass,model:false})
 a.report=null
 a.version++
}
function send(name,content={}){
 // scenario : name est la clé du menu Démo. ui : commande locale et argument du bouton.
 if(name==='scenario')return goTo(content.name)
 if(name==='ui')return handleUI(content)
 const a=findAsset(content.asset)
 if(content.run!=null && (a?.project!==content.project||a.run.id!==content.run))return notify('Cette exécution a changé.')
 replies[name](a,content)
 advance()
 // Un champ en cours de saisie garde son nœud jusqu’au prochain dessin.
 if(!['edit','settings','machine'].includes(name))render()
}
function corner(){
 // media/ ne contient que les rendus du Robot guerrier (p2) : les autres objets les empruntent.
 const a=data.asset,borrowed=a&&!a.group&&a.thumb!=='p2'&&a.steps[1].status==='done'
 return `<div class="online row"><i></i>Démo ${borrowed?'<span class="borrowed">· Rendus empruntés au Robot guerrier</span> ':''}${listButton('moment','Scénario',moment,Object.entries(MOMENTS).map(([value,text])=>({value,text})),name=>send('scenario',{name}))}</div>`
}
// Ce que le serveur n’envoie qu’à la demande, en octets et en secondes. Mêmes noms que ses adresses.
const readings={
 data:({asset})=>({asset:findAsset(asset)}),
 // gallery : les propositions reviennent aussi. blocker : pourquoi cette reprise ne peut pas être restaurée.
 history:({asset})=>archives.get(findAsset(asset))??[],
 storage({project}){
  const mine=data.assets.filter(a=>a.project===project),trashed=mine.filter(a=>a.trashed).length
  const kept=mine.filter(a=>!a.trashed&&archives.get(a)?.length).map(a=>({asset:a.slug,archives:archives.get(a).length*12e7}))
  return {results:(mine.length-trashed)*2e8,archives:kept.reduce((sum,one)=>sum+one.archives,0),trash:trashed*2e8,trashed,assets:kept}
 },
 // kept : pourquoi ce calcul doit rester. others : ce qui n’est pas reconnu, et que rien ne touche.
 drive:()=>({items:onDrive,others:2}),
}
const ask=async(name,params)=>readings[name](params)
async function modelBytes(){ // le même modèle pour tous les objets
 await loadScript('media/robot.js')
 return Uint8Array.from(atob(window.robotGLB),c=>c.charCodeAt(0)).buffer
}

