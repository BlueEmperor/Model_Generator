'use strict'
function newForm() {
  popup('Nouvel objet', `<form data-kind="new">
    <p>Un objet par ligne. Ajoute des images de référence si tu en as.</p>
    <div id="objects"></div>
    ${btn('addObject', 'Plus', 'Ajouter un objet', 'addObject')}
    ${footer(cancel(), submit('Créer ' + ic('ArrowRight', 16)))}</form>`, 'creation')
  addObject()
  $('#objects input').focus()
}
function addObject({ subject = '', files = [] } = {}) {
  const row = document.createElement('div')
  row.className = 'object'
  row.innerHTML = `<div class="row"><small></small>
    <input required pattern=".*\\S.*" name="subject" value="${safe(subject)}" placeholder="Ex. Robot guerrier, armure dorée">
    ${btn('removeObject', 'Trash', '', 'remove', 'Supprimer cet objet')}</div>
    <div class="references"><div class="refstrip"></div>
    <label class="upload">${ic('ImagePlus')} Ajouter des images<input type="file" accept="image/png,image/jpeg,image/webp" multiple></label></div>`
  $('#objects').append(row)
  const input = row.querySelector('input')
  const upload = row.querySelector('[type=file]')
  row.references = [...files]
  upload.onchange = () => {
    row.references.push(...upload.files)
    upload.value = ''
    showReferences(row)
  }
  showReferences(row)
  numberObjects()
  input.focus()
}
function numberObjects() {
  const rows = $$('.object')
  rows.forEach((row, i) => {
    row.querySelector('small').textContent = pad(i + 1)
    row.querySelector('input').setAttribute('aria-label', 'Objet ' + (i + 1))
    row.querySelector('.remove').disabled = rows.length === 1
  })
}
function thumbnail(file) {
  const image = new Image()
  image.onload = image.onerror = () => URL.revokeObjectURL(image.src)
  image.src = URL.createObjectURL(file)
  image.alt = file.name
  return image
}
function showReferences(row) {
  const thumbs = row.references.map((file, i) => {
    const remove = document.createElement('button')
    remove.type = 'button'
    remove.title = 'Retirer ' + file.name
    remove.innerHTML = ic('X', 13)
    remove.onclick = () => {
      row.references.splice(i, 1)
      showReferences(row)
    }
    remove.prepend(thumbnail(file))
    return remove
  })
  row.querySelector('.refstrip').replaceChildren(...thumbs)
}
document.addEventListener('dragover', (e) => {
  e.preventDefault()
  e.target.closest?.('.object')?.classList.add('drag')
})
document.addEventListener('dragleave', (e) => e.target.closest?.('.object')?.classList.remove('drag'))
document.addEventListener('drop', (e) => {
  e.preventDefault()
  const row = e.target.closest?.('.object')
  if (!row) return
  row.classList.remove('drag')
  row.references.push(...e.dataTransfer.files)
  showReferences(row)
})
document.addEventListener('paste',e=>{
 if(!e.target.matches('[name=subject]'))return
 const lines=e.clipboardData.getData('text').split(/\r?\n/).map(s=>s.trim()).filter(Boolean)
 if(lines.length<2)return
 e.preventDefault()
 e.target.value=lines.shift()
 let last=e.target.closest('.object')
 for(const subject of lines){
  addObject({subject})
  last.after($('#objects').lastElementChild)
  last=last.nextElementSibling
 }
 numberObjects()
 last.querySelector('input').focus()
})
function localRefs(files){
 return [...files].filter(file=>/^image\/(png|jpeg|webp)$/.test(file.type)).map(file=>({name:file.name,url:URL.createObjectURL(file)}))
}
function descriptionForm(a){
 const direct=a.settings.mode==='direct'
 return `<div class="row mode">${segments('mode',FIELDS.mode.label,FIELDS.mode.options)}
 <small id="saveStatus" role="status"></small></div>
 <label class="prompt">${direct?'Texte envoyé à Flow':'Description'}<textarea rows="3" name="description" placeholder="Ex. Un coffre en chêne avec des ferrures dorées…">${safe(a.description)}</textarea></label>
 <p id="promptHint" ${a.description.trim()?'hidden':''}>Ajoute une description pour démarrer.</p>
 ${direct?`<p>Chaque proposition est un essai de ce texte. Demandes-y un fond blanc : le détourage et la 3D en ont besoin. ${btn('message','Eye','Voir le message envoyé')}</p>`:''}
 <div class="refEditor">${a.references.map((r,i)=>btn('ref-'+i,'',`<img src="${safe(r.url)}" alt="${safe(r.name)}">`,'',r.name)).join('')}
 <label class="upload">${ic('ImagePlus')} ${a.references.length?plural(a.references.length,'référence','références'):'Ajouter des références'}<input id="refs" multiple type="file" accept="image/png,image/jpeg,image/webp"></label></div>`
}
function saveRefs(references){
 command('edit',{changes:{references}})
 render()
}
document.addEventListener('change',({target})=>{
 if(target.id==='refs')saveRefs([...data.asset.references,...localRefs(target.files)])
})
document.addEventListener('drop',e=>{
 if(e.target.closest?.('.refEditor,.prompt'))saveRefs([...data.asset.references,...localRefs(e.dataTransfer.files)])
})
document.addEventListener('input',async({target})=>{
 if(target.name!=='description'||dialog.open)return
 const prev=runStatus(),text=target.value,slug=data.asset.slug
 const saved=command('edit',{changes:{description:text}})
 if(prev!==runStatus())render()
 $('#promptHint').hidden=!!text.trim()
 $('#saveStatus').textContent=saved?'Enregistrement…':'Enregistré'
 const refused=await saved
 if($('#saveStatus')&&data.asset.slug===slug&&$('[name=description]').value===text)$('#saveStatus').textContent=refused?'Non enregistré':'Enregistré'
})
function heroRibbon(){
 return `<div class="ribbon">${data.asset.heroes.slice(-8).map(h=>btn('image-'+h.image,'',pic(h.image),'',h.name,has(h.image)?'':'disabled')).join('')}</div>`
}
/** Le message complet pour ce texte, comme `message` dans services/flow.py. */
function messageFor(text,references,count,n='1'){
 const [service,body]=data.envelope.replace('{n}',n).replace('{count}',count).split('\n\n')
 return service+(references?' Give the attached images as references.':'')+'\n\n'+body.replace('{text}',()=>text)
}
function seriesForm(){
 const a=data.asset,fields=()=>['mode','model','count'].map(field).join('')
 const label=()=>revision.settings.mode==='direct'?'Texte envoyé à Flow':'Description'
 revision={settings:{...a.settings},redraw(){
  $('dialog .inline').innerHTML=fields()
  $('#seriesText').textContent=label()
 }}
 popup('Nouvelle série',`<form data-kind="series"><p>Les séries précédentes restent disponibles.${a.run.hero?' Ton héros et la suite ne changent pas.':''}</p>
 <label><span id="seriesText">${label()}</span><textarea name="description" required rows="3">${safe(a.description)}</textarea></label>
 <div class="inline settingsGrid">${fields()}</div>
 <label class="upload">${ic('ImagePlus')} Ajouter des références<input type="file" name="images" multiple accept="image/png,image/jpeg,image/webp"></label>
 ${a.references.length?'<label class="check"><input name="inherit" type="checkbox" checked> Conserver les références actuelles</label>':''}
 ${footer(btn('gallery','','Retour'),submit('Demander une série'))}</form>`)
}
/** Le modèle demandé, puis ceux de repli que Flow a vraiment utilisés. */
function seriesTitle({id,mode,count,model}){
 const others=data.asset.heroes.filter(h=>h.series===id&&h.model&&h.model!==model).map(h=>h.model)
 const used=[...new Set(others)].map(name=>` · ${others.filter(m=>m===name).length} en ${safe(name)}`).join('')
 return `${mode==='direct'?'Prompt direct · ':''}${plural(count,'proposition','propositions')} · ${safe(model)}${used}`
}
function heroGallery(){
 revision=null
 const a=data.asset,chosen=panels().selected
 const choice=h=>`<div class="proposal">
 ${btn('zoomHero-'+h.number,'',pic(h.image),'','Agrandir · '+h.name,has(h.image)?'':'disabled')}
 ${btn('pick-'+h.number,'',`<i class="tick">${chosen.has(h.number)?ic('Check',14):''}</i>${safe(h.name)}`,'pick','',pressed(chosen.has(h.number))+(has(h.image)?'':' disabled'))}</div>`
 const body=a.series.map(s=>`<details class="seriesInfo"><summary>Série ${pad(s.id)} · ${s.file?'Image importée':seriesTitle(s)}</summary><p>${safe(s.description??'Description non conservée')}${s.references.length?` · ${s.references.length} réf.`:''}</p></details>
 <div class="choices">${a.heroes.filter(h=>h.series===s.id).map(choice).join('')}</div>`).join('')
 const multiple=chosen.size>1||a.group||a.run.hero
 const other=!a.group&&a.run.hero&&chosen.size===1&&!chosen.has(a.run.hero)
 popup(a.group?'Créer des variantes':'Choisir le héros',`<p>Agrandis une image ou coche tes préférées. Plusieurs images font autant d’objets indépendants.</p>${body}
 ${byHand()?'':footer(btn('series','Plus','Nouvelle série','border'),other?btn('replaceAsk','RefreshCw','Remplacer le héros','border'):'',btn('keep','Check',multiple?`Créer ${plural(chosen.size,'variante','variantes')}`:'Garder ce héros','primary','',chosen.size?'':'disabled'))}`,'wide gallery')
}
/** Un héros déposé à la main, sans demande : le serveur ne saurait pas le refaire. */
const byHand=()=>!!data.asset.series[0]?.byHand
function replaceForm(){
 popup('Remplacer le héros ?',`<p>Les propositions restent. L’objet repart du détourage avec la nouvelle image.</p>
 ${consequences(0,{images:false})}${footer(btn('gallery','','Retour'),btn('replace','Check','Remplacer','primary'))}`)
}
function variantsForm(){
 const a=data.asset,chosen=panels().selected
 const rows=[...chosen].map(n=>{
 const h=a.heroes.find(h=>h.number===n)
 const direct=a.series.find(s=>s.id===h.series).mode==='direct'
 return `<label class="variant">${pic(h.image)}<input required pattern=".*\\S.*" name="title" value="${safe(direct?a.name+' · '+h.name:h.name||a.name)}" aria-label="Nom de la variante ${n}"></label>`
 }).join('')
 popup('Nommer les variantes',`<form data-kind="variants"><p>${plural(chosen.size,'calcul possible','calculs possibles')} · Chacune repart du détourage avec les réglages de ${safe(a.name)}.</p>
 ${rows}<p>${safe(summary(1))} · ${safe(summary(3))}</p>
 <label class="check"><input type="checkbox" name="enqueue"> Mettre en file dès la création</label>
 ${footer(btn('gallery','','Retour'),submit('Créer'))}</form>`)
}
// Un fichier importé remplace le résultat d’une étape. Il est vérifié et montré avant toute demande.
let importing=null
function importForm(hero){
 importing=null
 const a=data.asset
 popup(hero?'Importer un héros':'Importer un GLB brut',`<form data-kind="import">
 <p>${hero?'Une image déjà détourée garde sa transparence.':'Il remplace le calcul TRELLIS.2 de cet objet.'}</p>
 <label class="upload">${ic(hero?'ImagePlus':'Box')} <span>Choisir un fichier</span><input type="file" id="importFile" accept="${hero?'image/png,image/jpeg,image/webp':'.glb'}"></label>
 <div id="importPreview"></div><p id="importNote" role="status"></p>
 ${hero?`<label>Description<textarea name="description" rows="2" placeholder="Facultatif. Elle guide la peinture des vues.">${safe(a.description)}</textarea></label>`:''}
 ${hero?consequences(0,{keep:!a.run.hero,images:false,launch:false}):consequences(1,{launch:false})}
 ${footer(cancel(),submit('Importer'))}</form>`,'import')
 $('dialog .primary').disabled=true
 $('#importFile').onchange=({target})=>checkImport(target.files[0],hero)
}
async function checkImport(file,hero){
 if(!file)return
 const preview=$('#importPreview'),note=$('#importNote'),button=$('dialog .primary')
 const current=importing={hero,file:{name:file.name}}
 const stale=()=>importing!==current||!preview.isConnected
 closeViewer()
 preview.replaceChildren()
 preview.className=''
 button.disabled=true
 note.textContent='Vérification…'
 try{
  if(hero){
   const image=await createImageBitmap(file)
   if(stale())return
   current.cut=transparent(image)
   note.textContent=`${image.width} × ${image.height} px · ${current.cut?'Déjà détourée, la transparence est conservée.':'Fond présent, le détourage suivra.'}`
   preview.append(thumbnail(file))
   preview.className='preview'
  }else{
   const bytes=await file.arrayBuffer(),head=new DataView(bytes)
   // En-tête d’un GLB : « glTF », version 2, taille exacte du fichier.
   if(head.getUint32(0,true)!==0x46546c67||head.getUint32(4,true)!==2||head.getUint32(8,true)!==bytes.byteLength)throw new Error('En-tête GLB invalide')
   await loadScript('vendor/viewer.js')
   if(stale())return
   preview.className='model'
   const created=await window.displayModel(preview,bytes)
   if(stale())return created.dispose()
   viewer=created
   note.textContent=`${file.size<1e6?Math.ceil(file.size/1e3)+' Ko':(file.size/1e6).toFixed(1).replace('.',',')+' Mo'}${data.asset.run.hero?'':' · Il manquera un héros pour peindre les vues.'}`
  }
  current.file.url=URL.createObjectURL(file)
  button.disabled=false
 }catch(error){
  if(stale())return
  preview.className=''
  preview.replaceChildren()
  note.textContent=hero?'Ce fichier n’est pas une image lisible.':'Ce fichier n’est pas un GLB lisible.'
 }
}
function transparent(image){
 const canvas=new OffscreenCanvas(256,256),context=canvas.getContext('2d')
 context.drawImage(image,0,0,256,256)
 return context.getImageData(0,0,256,256).data.some((value,i)=>i%4===3&&value<128)
}
function conforms(attempt,threshold){
 return !!attempt?.image&&Number.isFinite(attempt.score)&&Number(attempt.score.toFixed(3))>=threshold
}
function viewsForm(){
 const a=data.asset,review=panels().review,threshold=a.settings.iou
 for(const {id,attempts,kept} of a.views)if(!review[id]||review[id].attempt<0&&attempts.length)review[id]={attempt:attempts[kept]?kept:attempts.length-1,redo:false,clay:false}
 const valid=v=>conforms(v.attempts[review[v.id].attempt],threshold)
 const card=v=>{
  const {id,attempts}=v,{attempt,redo,clay}=review[id]
  const label=FACES.find(([key])=>key===id)[1]
  const shown=attempts[attempt]
  const tries=attempts.length>1?attempts.map((_,i)=>btn(`attempt-${id}-${i}`,'',`Essai ${i+1}`,'','',pressed(i===attempt))).join(''):''
  const value=!shown?'Aucun essai':Number.isFinite(shown.score)?ratio(shown.score):'Sans score'
  return `<figure class="${redo?'redo':''}">${btn('clay-'+id,'',`${pic(clay||!shown?'clay_'+id:shown.image,label)}<em>${clay||!shown?'Argile':'Vue peinte'}</em>`,'compareView','Comparer · '+label,pressed(clay))}
   <figcaption><b>${label}</b><span class="${valid(v)?'':'low'}">${valid(v)?'':ic('TriangleAlert',14)} ${value}</span></figcaption>
   <div class="row">${btn('redo-'+id,redo?'Check':'RefreshCw',redo?'À repeindre':'Repeindre','border','',pressed(redo))}${tries}</div></figure>`
 }
 const count=Object.values(review).filter(r=>r.redo).length
 const missing=a.views.some(v=>!v.attempts.length&&!review[v.id].redo)
 const views=[...a.views].sort((a,b)=>valid(a)-valid(b))
 popup('Vérifier les vues',`<p>Clique sur une vue pour voir l’argile. Le seuil de ${ratio(threshold)} mesure la forme et le cadrage, pas les couleurs.</p>
 <div class="reviews">${views.map(card).join('')}</div>
 ${missing?'<p>Demande une repeinte pour chaque vue absente.</p>':''}
 ${footer(cancel(),btn('views',count?'RefreshCw':'Check',count?`Repeindre ${plural(count,'vue','vues')}`:'Garder les 6 vues','primary','',missing?'disabled':''))}`,'wide')
}
const generationActions={
 new:newForm,
 addObject:()=>addObject(),
 removeObject(_,button){
  const row=button.closest('.object'),next=row.nextElementSibling??row.previousElementSibling
  row.remove();numberObjects();next.querySelector('input').focus()
 },
 message(){
  const {description,references,settings}=data.asset
  popup('Message envoyé à Flow',`<p>${plural(settings.count,'message','messages')}, avec un numéro différent dans chacun.</p><p class="plain">${safe(messageFor(description,references.length,settings.count))}</p>`)
 },
 ref(i){
  const refs=data.asset.references,r=refs[i]
  popup(safe(r.name),`<div class="preview"><img src="${safe(r.url)}" alt="Référence"></div>
  ${footer(btn('shift-'+i+'-left','ArrowLeft','','border','Déplacer à gauche',+i?'':'disabled'),btn('shift-'+i+'-right','ArrowRight','','border','Déplacer à droite',+i<refs.length-1?'':'disabled'),btn('deleteRef-'+i,'Trash','Retirer','border'))}`)
 },
 shift(arg){
  const [i,dir]=arg.split('-'),refs=data.asset.references.slice()
  refs.splice(+i+(dir==='left'?-1:1),0,...refs.splice(i,1))
  dialog.close();saveRefs(refs)
 },
 deleteRef(i){dialog.close();saveRefs(data.asset.references.filter((_,j)=>j!==+i))},
 gallery:heroGallery,series:seriesForm,
 importHero:()=>importForm(true),importRaw:()=>importForm(false),
 zoomHero(i){
  const h=data.asset.heroes.find(h=>h.number===+i)
  popup(safe(h.name),`<div class="preview">${pic(h.image)}</div>${h.sent?`<details class="seriesInfo"><summary>${safe(h.model??'Modèle inconnu')} · Message envoyé à Flow</summary><p class="plain">${safe(h.sent)}</p></details>`:''}${footer(btn('gallery','ArrowLeft','Galerie','border'),btn('pick-'+i,'Check',panels().selected.has(+i)?'Désélectionner':'Sélectionner','primary'))}`,'wide')
 },
 pick(i){
  const {selected}=panels(),added=!selected.delete(+i)
  if(added)selected.add(+i)
  heroGallery()
 },
 keep(){
  if(panels().selected.size!==1||data.asset.group||data.asset.run.hero)return variantsForm()
  generationActions.replace()
 },
 replaceAsk:replaceForm,
 async replace(){
  const {selected}=panels(),[number]=selected
  offerNext=true
  if(!await confirmAction('hero',{number}))selected.clear()
 },
 reply(name){offerNext=true;confirmAction(name)},
 face(id,button){panels().front=id;press(button)},
 front(){offerNext=true;confirmAction('front',{view:panels().front})},
 clay(id){const r=panels().review[id];r.clay=!r.clay;viewsForm()},
 redo(id){const r=panels().review[id];r.redo=!r.redo;viewsForm()},
 attempt(arg){
  const [id,index]=arg.split('-')
  Object.assign(panels().review[id],{attempt:+index,clay:false})
  viewsForm()
 },
 async views(){
  const state=panels(),choices=Object.entries(state.review)
  offerNext=true
  if(!await confirmAction('views',{keep:Object.fromEntries(choices.map(([id,r])=>[id,r.attempt])),redo:choices.filter(([,r])=>r.redo).map(([id])=>id)}))state.review={}
 }
}
const generationForms={
 async new(){
  const objects=[...$$('.object')].map(row=>({name:row.querySelector('input').value.trim(),references:localRefs(row.references)}))
  if(await confirmAction('create',{objects}))return
  resetNavigation()
  location.hash='pipeline'
  render()
  requestAnimationFrame(()=>$('[name=description]')?.focus())
 },
 async series(form){
  const references=[...(form.has('inherit')?data.asset.references:[]),...localRefs(form.getAll('images'))]
  const {mode,model,count}=revision.settings
  await confirmAction('series',{description:form.get('description').trim(),mode,model,count,references})
 },
 import(form){
  const {hero,file,cut}=importing
  if(hero)confirmAction('importHero',{file,cut,description:form.get('description').trim()})
  else confirmAction('importRaw',{file})
 },
 variants(form){
  const choices=[...panels().selected].map((number,i)=>({number,name:form.getAll('title')[i].trim()}))
  panels().selected.clear()
  offerNext=true
  confirmAction('variants',{choices,enqueue:form.has('enqueue')})
 }
}

