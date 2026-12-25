'use strict'

// Le brouillon reste dans ce navigateur. IndexedDB conserve le fichier sans l'encoder en texte.
function fluxDraft(){
  const key = 'flux.draft'
  let db, warned = false
  function warn(){
    if(!warned) notify('Ce navigateur ne peut pas conserver tous les réglages du flux.')
    warned = true
  }
  function file(value){
    db ??= new Promise((resolve,reject)=>{
      const open = indexedDB.open('flux',1)
      open.onupgradeneeded = () => open.result.createObjectStore('draft')
      open.onsuccess = () => resolve(open.result)
      open.onerror = reject
    })
    return db.then(database=>new Promise((resolve,reject)=>{
      const tx = database.transaction('draft',value===undefined?'readonly':'readwrite')
      const store = tx.objectStore('draft')
      const req = value===undefined ? store.get('reference') : store.put(value,'reference')
      tx.oncomplete = () => resolve(req.result)
      tx.onabort = reject
    })).catch(warn)
  }
  return {
    file,
    read(){ try { return JSON.parse(localStorage.getItem(key)) || {} } catch { warn(); return {} } },
    write(values){ try { localStorage.setItem(key,JSON.stringify(values)) } catch { warn() } }
  }
}

function fluxDate(date){
  return new Date(date).toLocaleString('fr-FR',{dateStyle:'medium',timeStyle:'short'})
}
function fluxGroup(meta){
  return meta && JSON.stringify([meta.prompt,meta.model,meta.style,meta.diversity,meta.reference,meta.description,meta.mode,meta.drift])
}
function fluxSummary(meta){
  return [meta.model,meta.style,meta.diversity+' %',meta.reference?'Avec référence':''].filter(Boolean).join(' · ')
}
function fluxDetails(meta){
  if(!meta) return '<h3>Image sans fiche</h3><p>Le prompt et les réglages de cette image n’ont pas été enregistrés.</p>'
  if(meta.upscale) return `<p>${safe(fluxDate(meta.date))}</p><h3>Copie ×2 · Lanczos sans IA</h3>
    <p>${meta.width} × ${meta.height} px</p><div class="originalPrompt">${safe(meta.prompt)}</div>`
  const p = meta.parameters
  const lines = [
    ['Modèle',meta.model],['Style',meta.style],['Dérive locale',meta.diversity+' %'],
    ['Moteur',({qwen:'Qwen · CPU',rules:'Règles locales',fallback:'Règles locales (repli Qwen)',off:'Sans dérive'})[meta.drift]],
    ['Rendu',meta.description],['Référence',meta.mode==='extra_images'?'Image initiale + guidage natif':meta.reference?'Image initiale':null],
    ['Dimensions',meta.width+' × '+meta.height+' px'],['Durée',meta.seconds.toLocaleString('fr-FR')+' s'],
    ['Seed',p.seed],['Étapes',p.steps],['CFG',p.cfg_scale],['Échantillonneur',p.sampler_name],
    ['Planification',p.scheduler],['Débruitage',p.denoising_strength]
  ]
  return `<p>${safe(fluxDate(meta.date))}</p><h3>Prompt</h3><div class="originalPrompt">${safe(meta.prompt)}</div>
    <button class="reuseFlux border">${ic('RotateCcw')} Reprendre les réglages</button>
    <dl>${lines.filter(([,v])=>v!=null).map(([k,v])=>`<dt>${k}</dt><dd>${safe(v)}</dd>`).join('')}</dl>
    ${meta.reference?`<img class="sourceFlux" alt="Référence" src="feed-reference/${safe(meta.reference)}">`:''}
    <details><summary>Prompt envoyé au modèle</summary><p>${safe(p.prompt)}</p></details>`
}

function fluxHistory(images, reuse, filter){
  const groups = new Map()
  for(const image of images.slice().reverse()){
    if(!image.meta?.parameters || image.trash) continue
    const key = fluxGroup(image.meta)
    if(!groups.has(key)) groups.set(key,[])
    groups.get(key).push(image)
  }
  popup('Historique des prompts', `<input type="search" aria-label="Rechercher un prompt" placeholder="Rechercher un prompt, un modèle, un style…">
    <div class="fluxGroups"></div>`, 'fluxHistory')
  const box = dialog.querySelector('.fluxGroups')
  const search = dialog.querySelector('input')
  search.oninput = () => {
    const query = search.value.toLowerCase().trim()
    const matches = [...groups.values()].filter(([{meta}])=>(meta.prompt+' '+fluxSummary(meta)).toLowerCase().includes(query))
    box.innerHTML = matches.map(([item,...others],i)=>`<article data-group="${i}">
      <img loading="lazy" src="${safe(item.url)}" alt="">
      <div><p>${safe(fluxDate(item.meta.date))}</p><strong>${safe(item.meta.prompt)}</strong>
      <p>${safe(fluxSummary(item.meta))}</p>
      <div class="historyActions"><button class="reuseFlux border">Reprendre</button>
      <button class="viewGroup">Voir ${plural(others.length+1,'image','images')}</button></div></div></article>`).join('') ||
      '<p>'+(groups.size?'Aucun résultat.':'Les prompts apparaîtront ici après la première génération avec une fiche.')+'</p>'
    box.onclick = e => {
      const row = e.target.closest('article')
      if(!row) return
      const meta = matches[row.dataset.group][0].meta
      if(e.target.closest('.reuseFlux')) reuse(matches[row.dataset.group][0])
      if(e.target.closest('.viewGroup')) filter(meta)
    }
  }
  search.oninput()
  search.focus()
}

// Les fenêtres remplacent parfois l'aperçu. Ses flèches ne doivent plus changer d'image.
function fluxForm(title, body, submitLabel, apply){
  dialog.onkeydown = null
  popup(title,`<form class="fluxForm">${body}${footer(cancel(),submit(submitLabel))}</form>`)
  const form = dialog.querySelector('.fluxForm')
  form.onsubmit = async e => {
    e.preventDefault()
    e.stopPropagation()
    const button = form.querySelector('.primary')
    if(button.disabled) return
    button.disabled = true
    try { await apply(new FormData(form)) }
    catch(error){ notify(error.message) }
    finally { button.disabled = false }
  }
  return form
}

function fluxObject(item, create){
  const projects = data.projects.filter(p=>!p.missing)
  if(!projects.length){
    notify('Crée ou ouvre d’abord un projet dans Pipeline.')
    return
  }
  const title = item.meta?.prompt.slice(0,60) || 'Image Flux'
  fluxForm('Envoyer vers Pipeline',`
    <label>Projet<select name="project">${projects.map(p=>`<option value="${safe(p.id)}" ${p.id===data.project?'selected':''}>${safe(p.name)}</option>`).join('')}</select></label>
    <label>Nom du nouvel objet<input required name="title" value="${safe(title)}"></label>
    <p>L’image devient le héros de l’objet. Tu lanceras la suite dans Pipeline.</p>`,
    'Créer l’objet',async values=>{
      if(await create({name:item.name,...Object.fromEntries(values)})) return
      dialog.close()
      location.hash = 'pipeline'
    })
}

function fluxFolders(groups, active, items, open, save){
  const entries = Object.entries(groups)
  const names = items?.map(item=>item.name)
  const form = fluxForm(items?'Classer la sélection':'Collections',`
    <div class="folderList">
      <button type="button" value="">${items?'Retirer de la collection':'Toutes les images'}</button>
      ${entries.map(([key,g])=>`<button type="button" value="${safe(key)}" ${pressed(key===active)}>${safe(g.title)}</button>`).join('')}
    </div>
    ${active&&!items?'<div class="row"><button type="button" class="renameFolder border">Renommer</button><button type="button" class="removeFolder">Supprimer la collection</button></div>':''}
    <label>Nouvelle collection<input name="title" maxlength="80" required></label>`,
    items?'Créer et classer':'Créer',values=>save({action:'create',title:values.get('title'),names}))
  form.querySelector('.folderList').onclick = e=>{
    const button = e.target.closest('button')
    if(!button) return
    if(items) save({action:'move',key:button.value,names})
    else open(button.value)
  }
  if(!active || items) return
  const title = safe(groups[active].title)
  form.querySelector('.renameFolder').onclick = ()=>fluxForm('Renommer la collection',
    `<label>Nom<input name="title" value="${title}" maxlength="80" required></label>`,'Renommer',
    values=>save({action:'rename',key:active,title:values.get('title')}))
  form.querySelector('.removeFolder').onclick = ()=>fluxForm('Supprimer la collection ?',
    `<p>Les images de « ${title} » resteront dans le flux.</p>`,'Supprimer',
    ()=>save({action:'remove',key:active}))
}

// Les pastilles illustrent les rendus intégrés en attendant le premier exemple de la galerie.
function fluxStyles(catalog, images, selected, save, choose){
  const entries = Object.entries({...catalog.builtins,...catalog.styles})
  const cards = entries.map(([name,description],i)=>{
    const sample = images.findLast(item=>!item.trash && item.meta?.style===name &&
      (!item.meta.description || item.meta.description===description))
    const preview = sample ? `<img alt="Exemple de la galerie" src="${safe(sample.url)}">` :
      Object.hasOwn(catalog.builtins,name) ? `<span class="swatch tone${i}" title="Illustration du style"></span>` :
      '<span class="swatch">Aperçu après création</span>'
    return `<button type="button" class="border" aria-pressed="${selected===name}">${preview}<strong>${safe(name)}</strong></button>`
  })
  popup('Bibliothèque de styles', `<div class="styleCards">${cards.join('')}</div>
    <p>Les illustrations sont remplacées par le dernier exemple de la galerie.</p>
    <form class="styleEdit">
      <label>Nom du style<input required maxlength="48" placeholder="Mon style"></label>
      <label>Description du rendu<textarea required maxlength="320" rows="3"></textarea></label>
      <small role="alert"></small>
      <div class="row"><button type="button" class="border applyStyle">Utiliser</button>
      <button class="primary saveStyle"></button></div>
    </form>`, 'fluxStyles')
  const form = dialog.querySelector('.styleEdit')
  const title = form.querySelector('input'), description = form.querySelector('textarea')
  const apply = form.querySelector('.applyStyle'), submit = form.querySelector('.saveStyle')
  const buttons = dialog.querySelectorAll('.styleCards button')
  function refresh(){
    apply.disabled = title.value!==selected || description.value!==entries.find(([name])=>name===selected)[1]
    submit.textContent = title.value===selected && Object.hasOwn(catalog.styles,selected) ? 'Mettre à jour' : 'Enregistrer une copie'
  }
  function select(index){
    const [name,text] = entries[index]
    selected = title.value = name
    description.value = text
    buttons.forEach((button,i)=>button.setAttribute('aria-pressed',i===index))
    form.querySelector('small').textContent = ''
    refresh()
  }
  buttons.forEach((button,i)=>button.onclick = ()=>select(i))
  select(Math.max(0,entries.findIndex(([name])=>name===selected)))
  form.oninput = refresh
  apply.onclick = ()=>choose(selected)
  form.onsubmit = async e=>{
    e.preventDefault()
    e.stopPropagation()
    submit.disabled = true
    try {
      const result = await save({title:title.value,description:description.value,update:title.value===selected && Object.hasOwn(catalog.styles,selected)})
      catalog.styles = result.styles
      if(form.isConnected && dialog.open) choose(result.title)
    } catch(error){ form.querySelector('small').textContent = error.message }
    finally { submit.disabled = false }
  }
}

// L'arbre traverse les filtres de la galerie. Un parent effacé garde sa place.
function fluxExplore(images,current,navigate,expanded,run){
  const tools = document.createElement('div')
  tools.className = 'exploreFlux'
  tools.innerHTML = `<details><summary>Arbre des variations</summary><div class="treeFlux"></div></details>
    ${current.trash?'':`<button class="upscaleFlux border">Copie ×2 · Lanczos sans IA</button>
    <button class="analyseFlux border">Compatibilité 3D</button>
    <div class="scoreFlux" aria-live="polite"></div>`}`
  const details = tools.querySelector('details')
  details.ontoggle = ()=>{
    const tree = tools.querySelector('.treeFlux')
    if(!details.open || tree.childElementCount) return
    const index = new Map(images.map(item=>[item.name,item]))
    const children = new Map()
    for(const item of images){
      const parent = item.meta?.parent
      if(!parent) continue
      if(!children.has(parent)) children.set(parent,[])
      children.get(parent).push(item.name)
    }
    let root = current.name
    const seen = new Set()
    while(index.get(root)?.meta?.parent && !seen.has(root)){
      seen.add(root)
      root = index.get(root).meta.parent
    }
    seen.clear()
    const stack = [[root,0]]
    while(stack.length){
      const [name,depth] = stack.pop()
      if(seen.has(name)) continue
      seen.add(name)
      const item = index.get(name)
      const button = document.createElement('button')
      button.style.marginLeft = Math.min(depth,6)*12+'px'
      const label = !item?'Parent absent':item.meta?.upscale?'Copie ×2':depth?'Variante':item.meta?'Origine':'Sans fiche'
      button.textContent = (depth?'↳ ':'')+label+(item?.trash?' · corbeille':'')
      button.disabled = !item || !!item.trash!==!!current.trash || item===current
      if(item){
        const thumb = new Image()
        thumb.loading = 'lazy'
        thumb.src = item.url
        thumb.alt = ''
        button.prepend(thumb)
        button.title = item.name
        button.setAttribute('aria-label',button.textContent+' · '+item.name)
        button.onclick = ()=>navigate(item)
      }
      if(item===current) button.setAttribute('aria-current','true')
      tree.append(button)
      for(const child of (children.get(name)||[]).reverse()) stack.push([child,depth+1])
    }
    const selected = tree.querySelector('[aria-current]')
    tree.scrollTop = selected.offsetTop - tree.clientHeight/2
  }
  details.open = expanded
  if(current.trash) return tools
  const output = tools.querySelector('.scoreFlux')
  for(const button of tools.querySelectorAll('button')){
    button.onclick = async ()=>{
      const enlarge = button.classList.contains('upscaleFlux')
      button.disabled = true
      output.textContent = enlarge?'Agrandissement…':'Analyse locale…'
      try {
        const result = await run(enlarge)
        if(enlarge) return
        output.innerHTML = `<h3>Lisibilité 3D · ${result.score}/100</h3>
          ${result.criteria.map(c=>`<strong>${safe(c.title)} · ${c.points}/20</strong><p>${safe(c.measure)}</p>`).join('')}
          <p>Masque estimé · ${safe(result.method)}. Un fond chargé, des ombres ou des textures peuvent fausser ces mesures. Une seule vue ne révèle ni la profondeur ni les faces cachées. Ce score ne garantit pas la reconstruction.</p>`
      } catch(error){ output.textContent = error.message }
      finally { button.disabled = false }
    }
  }
  return tools
}
