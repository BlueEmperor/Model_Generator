'use strict'

icons.Flux = '<path d="M12 12C9 8 8 6.5 5.8 6.5a5.5 5.5 0 0 0 0 11C10 17.5 14 6.5 18.2 6.5a5.5 5.5 0 0 1 0 11C16 17.5 15 16 12 12Z"/>'
icons.FluxHeart = '<path d="M20 5a5.5 5.5 0 0 0-8 1 5.5 5.5 0 0 0-8-1c-5 5 0 10 8 16 8-6 13-11 8-16Z"/>'
icons.FluxGrid = '<path fill="currentColor" stroke="none" d="M1 1h9v9H1zm13 0h9v9h-9zM1 14h9v9H1zm13 0h9v9h-9z"/>'
icons.FluxStar = '<path d="M11 3Q12 11 21 13Q12 14 11 23Q10 14 1 13Q10 11 11 3ZM19 1v6m-3-3h6"/>'

// Celui de demo.html ; la vraie page a fluxServer, dans live.js. Une demande = une image, annulable à l’arrêt.
const fluxDemo = {
  models: [['SDXL Lightning','5,4 s · le plus détaillé'],['SDXL-Turbo','0,6 s · le plus rapide'],['SD-Turbo','0,8 s · brouillon'],['FLUX.2 klein 4B','5,3 s · le plus fidèle au prompt']].map(([name,hint])=>({name,hint,size:name==='SDXL Lightning'?1024:512})),
  model: 'SDXL Lightning', state: 'ready', error: '',
  status() { return this },
  async load(model) {
    Object.assign(this, {model, state:'loading'})
    setTimeout(() => {
      if(this.state==='loading') this.state = 'ready'
      render()
    }, 1500)
    render()
  },
  async unload() {
    this.state = 'off'
    render()
  },
  initial: Array.from({length:16}, (_,i) => ({
    url: 'flux/'+i+'.webp', favorite: [0,2,4,8].includes(i)
  })),
  async improve(prompt) {
    await new Promise(resolve => setTimeout(resolve, 600))
    return prompt+', silhouette ronde et trapue, grands yeux de verre, joints en laiton, petites mousses entre les plaques'
  },
  async next(settings, signal) {
    await new Promise(resolve => {
      const timer = setTimeout(resolve, 2200)
      signal.addEventListener('abort', () => { clearTimeout(timer); resolve() }, {once:true})
    })
    signal.throwIfAborted()
    return {url: this.initial[settings.index % this.initial.length].url}
  }
}

function createFlux(source) {
  const page = document.createElement('main')
  page.className = 'feed'
  const images = source.initial.slice()
  let running = source === fluxDemo, favorites = false, request = null, reference = null
  let scroll = 0, beforeFavorites = 0, loadingGallery = !!source.gallery
  let changing = false, started = running, failure = '', referenceFile = null
  let lastState, lastError
  const saving = new Set()
  const draft = source===fluxDemo ? null : fluxDraft()
  let folders = {}, folder = '', members = new Set()
  let picking = false, chosen = new Set(), trash = false, group = null, working = false, referenceChanged = false
  const get = selector => page.querySelector(selector)
  let received = 0, updating = false, sending = false, editedSeries = null
  let batch = null, message = '', savingDelay = false
  const monitor = document.createElement('aside')
  monitor.className = 'fluxMonitor'
  monitor.innerHTML = '<a href="#flux"></a><button>Pause</button><button>Arrêter</button>'
  monitor.querySelector('button').onclick = () => setRunning(false)
  monitor.lastElementChild.onclick = stopSeries
  const limit = () => seed() ? 1 : Number(get('.limitFlux').value)
  let replay = null, catalog = null
  const seed = ()=>get('.seedFlux').value
  function fillStyles(selected){
    const select = get('[aria-label=Style]')
    select.replaceChildren(...Object.keys({...catalog.builtins,...catalog.styles}).map(name=>new Option(name,name)))
    if([...select.options].some(option=>option.value===selected)) select.value = selected
  }
  function remember(){
    draft?.write({
      limit:get(".limitFlux").value,
      seed:seed(), replay, qwen:get(".qwenFlux").checked, prompt:get('textarea').value, model:get('.fluxModel select').value,
      style:get('[aria-label=Style]').value, diversity:Number(get('[type=range]').value),
      folded:get('.feedSettings').hidden, large:get('.tiles').classList.contains('expandedTiles')
    })
  }
  function applySettings(values){
    const select = get('.fluxModel select'), style = get('[aria-label=Style]'), range = get('[type=range]')
    get('.qwenFlux').checked = !!values.qwen
    get('.seedFlux').value = values.parameters?.seed ?? values.seed ?? ''
    if(values.prompt!=null) get('textarea').value = values.prompt
    if(source.status().state==='off' && [...select.options].some(o=>o.value===values.model)) select.value = values.model
    if([...style.options].some(o=>o.value===values.style)) style.value = values.style
    if(values.diversity!=null) range.value = values.diversity
    range.oninput()
    get('.feedSettings').hidden = !!values.folded
    get('.fold').setAttribute('aria-expanded',!values.folded)
    if(values.large!=null){
      get('.tiles').classList.toggle('expandedTiles',values.large)
      get('.large').setAttribute('aria-pressed',values.large)
      get('.dense').setAttribute('aria-pressed',!values.large)
    }
  }
  async function reuse({name,meta}){
    const view = dialog.querySelector('.dbody')
    try {
      let file = null
      if(meta.reference){
        const response = await fetch('feed-reference/'+meta.reference)
        if(!response.ok) throw new Error('La référence est indisponible.')
        const blob = await response.blob()
        file = new File([blob],meta.parent || 'référence',{type:blob.type})
      }
      if(!view.isConnected || !dialog.open) return
      setRunning(false)
      const current = source.status()
      if(current.state!=='off' && current.model!==meta.model) await source.unload()
      if(!view.isConnected || !dialog.open) return
      applySettings(meta)
      setReference(file)
      replay = name
      remember()
      sync()
      dialog.close()
      get('textarea').focus()
      notify('Seed verrouillée. Le prompt du moteur sera repris à l’identique.')
    } catch(error){ notify(error.message) }
  }
  function visible(item){
    return (!folder || members.has(item.name)) && !!item.trash===trash && (!favorites||item.favorite) && (!group || fluxGroup(item.meta)===fluxGroup(group))
  }
  function resetSelection(){
    picking = false
    chosen.clear()
  }
  function showCollection(inTrash=false, meta=null, key=''){
    folder = key
    members = new Set(folders[key]?.names)
    get('.foldersFlux').setAttribute('aria-pressed',!!key)
    resetSelection()
    favorites = false
    trash = inTrash
    group = meta
    get('.onlyFav').setAttribute('aria-pressed',false)
    get('.binFlux').setAttribute('aria-pressed',trash)
    get('.groupFlux').hidden = !group && !folder
    get('.groupFlux').textContent = group ? group.prompt+' ×' : folder ? folders[folder].title+' ×' : ''
    draw()
    page.scrollTop = 0
  }
  function selectionBar(){
    const bar = get('.selectionFlux')
    bar.hidden = !picking
    get('.chooseFlux').setAttribute('aria-pressed',picking)
    get('.chooseFlux').textContent = picking?'Terminer':'Sélectionner'
    get('.tiles').classList.toggle('picking',picking)
    if(!picking) return
    const n = chosen.size
    get('.selectedFlux').textContent = plural(n,'sélectionnée','sélectionnées')
    get('.allFlux').textContent = n && n===images.filter(visible).length ? 'Désélectionner' : 'Tout sélectionner'
    get('.moveFlux').textContent = trash ? 'Restaurer' : 'À la corbeille'
    get('.fileFlux').hidden = trash || !source.collections
    get('.objectFlux').hidden = trash || !source.pipeline || n!==1
    get('.batchFav').hidden = trash
    get('.batchFav').textContent = allFavorite() ? 'Retirer des favoris' : 'Ajouter aux favoris'
    get('.eraseFlux').hidden = !trash
    for(const button of bar.querySelectorAll('button')) button.disabled = working || (!n && !button.matches('.allFlux'))
  }
  function mark(card, item){
    const selected = chosen.has(item)
    card.classList.toggle('picked',selected)
    card.querySelector('.openFlux').setAttribute('aria-pressed',selected)
    const check = card.querySelector('.tickFlux')
    check.innerHTML = selected ? ic('Check',15) : ''
  }
  const allFavorite = () => chosen.size && [...chosen].every(item=>item.favorite)
  async function move(items, action){
    if(working || !items.length) return
    working = true
    selectionBar()
    sync()
    try {
      await source.change?.(items,action)
      const affected = new Set(items)
      if(action==='favorite' || action==='unfavorite'){
        for(const item of items) item.favorite = action==='favorite'
      } else if(action==='delete'){
        for(let i=images.length-1;i>=0;i--) if(affected.has(images[i])) images.splice(i,1)
      } else {
        for(const item of items){
          item.trash = action==='trash'
          if(item.name) item.url = 'feed/'+item.name+(item.trash?'?trash=1':'')
        }
      }
      resetSelection()
      draw()
      notify(plural(items.length,'image','images')+' · '+({favorite:'Ajout aux favoris',unfavorite:'Retrait des favoris',trash:'Dans la corbeille',restore:'Restauration terminée',delete:'Suppression définitive'})[action])
    } catch(error){ notify(error.message) }
    finally { working = false; selectionBar(); sync() }
  }
  function organize(items){
    function open(key){
      dialog.close()
      showCollection(false,null,key)
    }
    fluxFolders(folders,folder,items,open,async content=>{
      if(working) return
      working = true
      try {
        const result = await source.collection(content)
        folders = result.groups
        open(folders[result.key] ? result.key : '')
      } catch(error){ notify(error.message) }
      finally { working = false; sync(); selectionBar() }
    })
  }
  function bindLibrary(){
    get('.foldersFlux').hidden = !source.collections
    get('.foldersFlux').onclick = () => organize()
    get('.fileFlux').onclick = () => organize([...chosen])
    get('.objectFlux').onclick = () => fluxObject([...chosen][0],source.pipeline)
    get('.batchFav').onclick = () => move([...chosen],allFavorite()?'unfavorite':'favorite')
    get('.historyFlux').onclick = () => {
      fluxHistory(images,reuse,meta=>{ dialog.close(); showCollection(false,meta) })
    }
    get('.groupFlux').onclick = () => showCollection()
    get('.binFlux').onclick = () => showCollection(!trash)
    get('.chooseFlux').onclick = () => {
      if(picking) resetSelection()
      else picking = true
      draw()
    }
    get('.allFlux').onclick = () => {
      const shown = images.filter(visible)
      chosen = new Set(chosen.size===shown.length ? [] : shown)
      for(const card of get('.tiles').children) mark(card,images[card.dataset.index])
      selectionBar()
    }
    get('.moveFlux').onclick = () => move([...chosen],trash?'restore':'trash')
    get('.eraseFlux').onclick = () => {
      const items = [...chosen]
      popup('Supprimer définitivement ?', `<p>Cette action efface la sélection et ses fiches de génération (${plural(items.length,'image','images')}). Elle est irréversible.</p>
        <div class="dfoot">${cancel()}<button class="confirmErase primary">Supprimer définitivement</button></div>`)
      dialog.querySelector('.confirmErase').onclick = () => { dialog.close(); move(items,'delete') }
    }
    get('.zipFlux').hidden = !source.zip
    get('.zipFlux').onclick = async () => {
      working = true
      selectionBar()
      sync()
      const button = get('.zipFlux')
      button.textContent = 'Préparation…'
      try { await source.zip([...chosen],trash) }
      catch(error){ notify(error.message) }
      finally { working = false; button.textContent = 'Télécharger ZIP'; selectionBar(); sync() }
    }
  }
  function setup() {
    page.innerHTML = `
      <div class="fluxTop"><section class="composer" aria-label="Création">
        <div class="promptLine">
          ${ic('FluxStar',26)}
          <textarea rows="1" aria-label="Prompt" placeholder="Décris ton image…">${source===fluxDemo?'Petit robot jardinier, céramique émaillée, plantes sur le dos':''}</textarea>
          <button class="improve" aria-label="Enrichir avec Gemini">${ic('FluxStar',17)}<span>Enrichir · Gemini</span></button>
          <button class="toggleRun primary"></button>
          <button class="fold icon" aria-label="Réglages du prompt" aria-expanded="true">${ic('ChevronDown')}</button>
        </div>
        <div class="feedSettings">
          <div class="fluxModel">
            <label><span>Modèle local</span><select aria-label="Modèle d’image">${source.status().models.map(({name,hint})=>`<option value="${safe(name)}" title="${safe(hint)}">${safe(name)}</option>`).join('')}</select></label>
            <button class="loadModel"></button>
          </div>
          <label><span>Style</span><select aria-label="Style"><option>3D stylisée</option><option>Argile</option><option>Croquis</option><option>Réaliste</option></select></label>
          <label class="variety"><span>Fidèle → Libre <output></output></span><input aria-label="Dérive créative" type="range" value="65"></label>
          <div class="referenceFlux"><input type="file" accept="image/png,image/jpeg,image/webp" hidden><button class="refFile" aria-label="Ajouter une référence"></button></div>
          <div class="creativeFlux" ${source.styles?'':'hidden'}>
            <button class="stylesFlux border" disabled>Styles</button>
            <label>Seed <input class="seedFlux" type="number" min="0" max="2147483647" step="1" placeholder="Aléatoire"></label>
            <button class="lockFlux border"></button>
            <label title="Propose des détails sur le processeur local. Plus lent."><input class="qwenFlux" type="checkbox">Dérive Qwen · CPU</label>
            <span class="driftHint"></span>
          </div>
        </div>
        <div class="feedInfo">
          <label>Série <select class="limitFlux" aria-label="Images par série">
            <option>1</option><option selected>4</option><option>10</option><option>50</option><option value="0">∞ · en continu</option>
          </select></label>
          <span class="singleFlux" hidden>1 image · seed fixe</span>
          <button class="stopFlux border" title="Interrompre et décharger le modèle" hidden>Arrêter</button>
          <button class="performanceFlux border" aria-expanded="false">Performance</button>
          <span class="feedStatus" role="status"></span><span class="modelInfo"></span></div>
        <div class="performancePanel" hidden>
          <label class="delayLabel">Décharger après <select class="idleFlux"></select></label>
          <strong class="sessionFlux"></strong>
          <small>${source.series?'La série continue sur le serveur même navigateur fermé. En mode ∞, pense à arrêter la génération.':'La démo fonctionne dans cette page.'} Pause finit l’image. Arrêter décharge le modèle.</small>
          <small class="memoryFlux"></small>
          <small class="sessionNote">Session du serveur · Tous les onglets. Moyenne sur les images enregistrées, traduction CPU et dessin compris, hors pauses et écriture. Cumul WebP écrit, hors fiches et références, même après suppression. La pipeline locale a priorité sur la carte.</small>
        </div>
      </section>
      <div class="feedBar">
        <h1>Flux</h1><span class="total"></span>
        <button class="onlyFav" aria-pressed="false">${ic('FluxHeart')} Favoris <span></span></button>
        <button class="foldersFlux" aria-label="Collections" title="Collections" aria-pressed="false">${ic('Folder')} Collections</button>
        <button class="historyFlux" aria-label="Historique des prompts" title="Historique des prompts">${ic('History')} Historique</button>
        <button class="binFlux" aria-pressed="false" title="Corbeille" aria-label="Corbeille">${ic('Trash')}<span></span></button>
        <button class="latest" hidden>Dernières images ↓</button>
        <button class="chooseFlux border" aria-pressed="false">Sélectionner</button>
        <button class="dense icon" aria-pressed="true" aria-label="Mosaïque">${ic('FluxGrid')}</button>
        <button class="large icon" aria-pressed="false" aria-label="Grandes images">${ic('Square')}</button>
      </div>
      <button class="groupFlux" hidden title="Retirer ce filtre"></button>
      <div class="selectionFlux" hidden>
        <strong class="selectedFlux"></strong><button class="allFlux"></button>
        <button class="batchFav border"></button>
        <button class="fileFlux border">Classer</button>
        <button class="objectFlux border">Vers Pipeline</button>
        <button class="zipFlux border">Télécharger ZIP</button><button class="moveFlux border"></button>
        <button class="eraseFlux">Supprimer définitivement</button>
      </div></div><div class="tiles"></div>
      <section class="emptyFlux"><div class="samples">${[1,0,2].map(n=>`<img alt="" src="flux/${n}.webp">`).join('')}</div>
        <h2></h2><p></p><button class="border example">Essayer un exemple</button>
      </section>`
    const prompt = get('textarea'), range = get('[type=range]'), file = get('[type=file]')
    get('.example').onclick = () => {
      prompt.value = 'Petit robot jardinier, céramique émaillée, plantes sur le dos'
      prompt.oninput()
      remember()
      prompt.focus()
    }
    get('.latest').onclick = () => { page.scrollTop = page.scrollHeight }
    get('.fold').onclick = e => {
      const settings = get('.feedSettings')
      settings.hidden = !settings.hidden
      e.currentTarget.setAttribute('aria-expanded', !settings.hidden)
      remember()
      sync()
    }
    range.oninput = () => {
      get('output').value = range.value+' %'
      range.title = 'Règles locales · '+['prompt seul','détails','+ couleurs','+ matières','+ formes'][Math.ceil(range.value/25)]
      range.style.setProperty('--value',range.value+'%')
    }
    range.oninput()
    get('.stylesFlux').onclick = () => {
      fluxStyles(catalog,images,get('[aria-label=Style]').value,source.saveStyle,name=>{
        setRunning(false)
        resetSeries()
        fillStyles(name)
        replay = null
        remember()
        dialog.close()
        sync()
      })
    }
    get('.lockFlux').onclick = () => {
      const field = get('.seedFlux')
      field.value = seed() ? '' : Math.floor(Math.random()*2**31)
      field.dispatchEvent(new Event('input',{bubbles:true}))
    }
    const model = get('.fluxModel select')
    if(source.status().state!=='off') model.value = source.status().model
    const change = async order => {
      changing = true
      cancelDrawing()
      failure = ''
      sync()
      try { await order() } catch(error) { failure = error.message }
      changing = false
      sync()
    }
    model.onchange = () => {
      failure = ''
      if(source.status().state!=='off') change(() => source.unload())
      else sync()
    }
    get('.loadModel').onclick = () => {
      if(source.status().state==='off') return change(() => source.load(model.value))
      change(() => source.unload())
    }
    const improve = get('.improve')
    improve.title = 'Envoyer ce texte à Gemini (quota Antigravity). Ctrl+Z pour annuler la modification.'
    prompt.oninput = () => {
      replay = null
      if (running) setRunning(false)
      sync()
    }
    improve.onclick = async () => {
      const label = improve.querySelector('span')
      setRunning(false)
      prompt.readOnly = true
      sync()
      label.textContent = 'Gemini écrit…'
      try {
        const text = await source.improve(prompt.value.trim())
        prompt.readOnly = false
        replay = null
        if(page.isConnected && !dialog.open) {
          prompt.focus()
          prompt.select()
          document.execCommand('insertText', false, text) // Ctrl+Z restitue le texte précédent.
        } else prompt.value = text
        remember()
      } catch(error) {
        notify(error.message)
      }
      prompt.readOnly = false
      sync()
      label.textContent = 'Enrichir · Gemini'
    }
    prompt.onkeydown = e => {
      if(e.key==='Enter' && !e.shiftKey && !e.isComposing){
        e.preventDefault()
        if(!running && !get('.toggleRun').disabled) setRunning(true)
      }
    }
    get('.performanceFlux').onclick = e => {
      const panel = get('.performancePanel')
      panel.hidden = !panel.hidden
      e.currentTarget.setAttribute('aria-expanded',!panel.hidden)
    }
    get('.idleFlux').onchange = async e => {
      savingDelay = true
      e.target.disabled = true
      try { await source.idle(Number(e.target.value)) }
      catch(error){ notify(error.message) }
      finally { savingDelay = e.target.disabled = false; sync() }
    }
    get('.stopFlux').onclick = stopSeries
    get('.limitFlux').onchange = () => {
      resetSeries()
      setRunning(false)
      remember()
    }
    get('.toggleRun').onclick = () => setRunning(!running)
    const ref = get('.refFile')
    ref.onclick = () => reference ? setReference(null) : file.click()
    file.onchange = () => {
      if(file.files[0]) setReference(file.files[0])
      file.value = ''
    }
    const composer = get('.composer')
    composer.ondragover = e => { if(e.dataTransfer.types.includes('Files')) e.preventDefault() }
    composer.ondrop = e => {
      e.preventDefault()
      if(e.dataTransfer.files[0]) setReference(e.dataTransfer.files[0])
    }
    composer.onpaste = e => {
      if(e.clipboardData.files[0]){
        e.preventDefault()
        setReference(e.clipboardData.files[0])
      }
    }
    bindLibrary()
    setReference(null,null,false)
    if(draft){
      const saved = draft.read()
      // Une ancienne préférence ∞ ne doit pas lancer par défaut une boucle sans navigateur.
      const select = get('.limitFlux')
      if(saved.limit!=='0' && [...select.options].some(o=>o.value===saved.limit)) select.value = saved.limit
      const current = source.status().series
      if(current && current.state!=='done') select.value = current.limit
      applySettings(saved)
      replay = saved.replay || null
      function edited(event){
        if(event.target.closest('.performancePanel,.feedInfo')) return
        resetSeries()
        if(event.target===model && event.type==='input') return
        replay = null
        if(running) setRunning(false)
        remember()
        sync()
      }
      composer.addEventListener('input',edited)
      composer.addEventListener('change',edited)
    }
    get('.onlyFav').onclick = e => {
      resetSelection()
      if(trash||group||folder) showCollection()
      if(!favorites) beforeFavorites = page.scrollTop
      favorites = !favorites
      e.currentTarget.setAttribute('aria-pressed',favorites)
      draw()
      page.scrollTop = favorites ? 0 : beforeFavorites
      sync()
    }
    for (const button of page.querySelectorAll('.dense,.large')) button.onclick = () => {
      const large = button.matches('.large')
      const anchor = [...get('.tiles').children].find(tile=>tile.getBoundingClientRect().bottom > get('.fluxTop').getBoundingClientRect().bottom)
      const top = anchor?.getBoundingClientRect().top
      get('.tiles').classList.toggle('expandedTiles',large)
      get('.large').setAttribute('aria-pressed',large)
      get('.dense').setAttribute('aria-pressed',!large)
      remember()
      if(anchor && page.scrollTop) page.scrollTop += anchor.getBoundingClientRect().top-top
      sync()
    }
    get('.tiles').onclick = e => {
      const card = e.target.closest('[data-index]')
      if(!card) return
      const i = Number(card.dataset.index), item = images[i]
      if(working) return
      if(picking){
        if(chosen.has(item)) chosen.delete(item)
        else chosen.add(item)
        mark(card,item)
        selectionBar()
      } else if(e.target.closest('.heart')) toggleFavorite(item)
      else preview(item)
    }
    page.onscroll = updateLatest
    new ResizeObserver(updateLatest).observe(page)
    draw()
    sync()
    if(source.gallery) restore()
  }
  async function restore(){
    received = source.status().session?.images
    try {
      const saved = draft.read()
      const style = get('[aria-label=Style]')
      style.disabled = true
      const stylesReady = source.styles().then(result=>{
        catalog = result
        fillStyles(saved.style)
        get('.stylesFlux').disabled = false
        sync()
      }).catch(()=>notify('Bibliothèque de styles indisponible.')).finally(()=>{style.disabled = false})
      const [active, discarded, file, groups] = await Promise.all([source.gallery(),source.gallery(true),draft.file(),source.collections(),stylesReady])
      folders = groups
      if(file && !referenceChanged) setReference(file,null,false)
      images.push(...[...active,...discarded].sort((a,b)=>a.name.localeCompare(b.name)))
      draw()
      if(page.isConnected) page.scrollTop = page.scrollHeight
      else scroll = Number.MAX_SAFE_INTEGER
    } catch {
      failure = 'Images locales indisponibles. Recharge la page pour réessayer.'
    } finally {
      loadingGallery = false
      sync()
    }
  }
  function setReference(file, sample = null, persist = true){
    if(file && !['image/png','image/jpeg','image/webp'].includes(file.type)){
      notify('Choisis une image PNG, JPG ou WebP.')
      return
    }
    if(persist && (file || sample || reference)) setRunning(false)
    if(persist){
      resetSeries()
      replay = null
      remember()
      referenceChanged = true
      draft?.file(file)
    }
    if(referenceFile) URL.revokeObjectURL(reference)
    referenceFile = file
    reference = file ? URL.createObjectURL(file) : sample
    const ref = get('.refFile')
    ref.innerHTML = reference ? `<img alt="" src="${reference}">Référence ${ic('X',15)}` : ic('Plus')+' Référence'
    ref.title = reference ? 'Retirer '+(file?.name || 'la référence') : 'Ajouter une image, la déposer ou la coller dans le prompt'
    ref.setAttribute('aria-label',reference?'Retirer la référence':'Ajouter une référence')
    if(persist) sync()
  }
  async function toggleFavorite(item){
    if(saving.has(item)) return
    saving.add(item)
    item.favorite = !item.favorite
    const heart = get(`[data-index="${images.indexOf(item)}"] .heart`)
    heart?.setAttribute('aria-pressed',item.favorite)
    counts()
    try { await source.favorite?.(item) }
    catch(error) {
      item.favorite = !item.favorite
      heart?.setAttribute('aria-pressed',item.favorite)
      notify(error.message)
    } finally {
      saving.delete(item)
      if(favorites) draw()
      else counts()
    }
  }
  function preview(item){
    const list = images.filter(visible)
    let index = list.indexOf(item)
    popup('Aperçu', `<div class="fluxInspect"><div class="preview"><img alt=""></div>
      <section class="fluxMeta"></section></div>
      <div class="previewActions">
        <button class="previous icon border" aria-label="Précédente">←</button><span></span>
        <button class="next icon border" aria-label="Suivante">→</button>
        <button class="keepFlux" aria-label="Favori">${ic('FluxHeart')}</button>
        <button class="toPipeline border">Vers Pipeline</button>
        <button class="toFolder border">Classer</button>
        <button class="useFlux border">Utiliser comme référence</button>
        <a class="border">Télécharger</a>
        <button class="previewMove">${trash?'Restaurer':'À la corbeille'}</button>
      </div>`, 'wide fluxDialog')
    const actions = dialog.querySelector('.previewActions')
    const keep = actions.querySelector('.keepFlux')
    keep.hidden = trash
    actions.querySelector('.toPipeline').hidden = trash || !source.pipeline
    actions.querySelector('.toPipeline').onclick = () => {
      fluxObject(list[index],source.pipeline)
    }
    actions.querySelector('.toFolder').hidden = trash || !source.collections
    actions.querySelector('.toFolder').onclick = () => organize([list[index]])
    actions.querySelector('.previewMove').onclick = () => {
      dialog.close()
      move([list[index]],trash?'restore':'trash')
    }
    const info = dialog.querySelector('.fluxMeta')
    function navigate(item){
      if(!list.includes(item)) list.push(item)
      show(list.indexOf(item),true)
    }
    function show(i, expanded=false){
      index = i
      const current = list[index], img = dialog.querySelector('.preview img')
      info.innerHTML = fluxDetails(current.meta)
      if(!trash && source.styles){
        const variation = document.createElement('button')
        variation.className = 'variationFlux border'
        variation.textContent = 'Créer des variations'
        variation.onclick = ()=>useImage(true)
        info.prepend(variation)
      }
      if(source.explore){
        const tools = fluxExplore(images,current,navigate,expanded,async enlarge=>{
          const result = await source.explore(current.name,enlarge)
          if(!enlarge) return result
          images.push(result)
          draw()
          sync()
          if(dialog.open && tools.isConnected) navigate(result)
          else notify('Copie ×2 enregistrée dans Flux.')
        })
        info.prepend(tools)
      }
      info.scrollTop = 0
      if(current.meta?.parameters) info.querySelector('.reuseFlux').onclick = () => reuse(current)
      img.src = current.url
      img.alt = 'Image '+(i+1)
      actions.querySelector('span').textContent = (i+1)+' / '+list.length
      actions.querySelector('.previous').disabled = i===0
      actions.querySelector('.next').disabled = i===list.length-1
      keep.setAttribute('aria-pressed',current.favorite)
      const link = actions.querySelector('a')
      link.href = current.url
      link.download = current.name || 'image-'+(i+1)+'.webp'
    }
    actions.querySelector('.previous').onclick = () => show(index-1)
    actions.querySelector('.next').onclick = () => show(index+1)
    keep.onclick = async () => {
      const current = list[index]
      const savingItem = toggleFavorite(current)
      keep.setAttribute('aria-pressed',current.favorite)
      await savingItem
      keep.setAttribute('aria-pressed',list[index].favorite)
    }
    actions.querySelector('.useFlux').onclick = () => useImage(false)
    async function useImage(variation){
      const current = list[index]
      try {
        if(source===fluxDemo) setReference(null, current.url)
        else {
          const response = await fetch(current.url)
          if(!response.ok) throw new Error()
          const blob = await response.blob()
          if(!actions.isConnected || list[index]!==current) return
          if(variation){
            const meta = current.meta
            applySettings({qwen:get('.qwenFlux').checked,prompt:meta?.prompt || 'Même sujet que la référence, mêmes proportions et couleurs',style:meta?.style,diversity:20})
            notify(meta?'Référence prête. Ajuste la dérive puis démarre.':'Image sans fiche. Précise le sujet si nécessaire.')
          }
          setReference(new File([blob], current.name, {type:blob.type}))
        }
        dialog.close()
        if(get('.feedSettings').hidden) get('.fold').click()
        get('textarea').focus()
      } catch { notify('Image indisponible.') }
    }
    dialog.onkeydown = e => {
      if(e.key==='ArrowLeft' && index>0) show(index-1)
      if(e.key==='ArrowRight' && index<list.length-1) show(index+1)
    }
    dialog.addEventListener('close',()=>{ dialog.onkeydown = null },{once:true})
    show(index)
  }
  function showPerformance(){
    const {session,minutes,delays} = source.status(), idle = get('.idleFlux')
    get('.delayLabel').hidden = get('.sessionNote').hidden = !session
    if(!session){
      get('.sessionFlux').textContent = source===fluxDemo ? 'Démo · Calcul simulé' : 'Redémarre le serveur pour activer la gestion de la carte.'
      return
    }
    if(!idle.options.length) for(const n of delays) idle.add(new Option(n ? n+' min' : 'Jamais',n))
    if(!savingDelay) idle.value = minutes
    const {images,seconds,bytes} = session
    const rate = images && seconds ? (seconds/images).toFixed(2)+' s/image · '+(60*images/seconds).toFixed(1)+' im/min' : 'Vitesse indisponible'
    get('.sessionFlux').textContent = 'Session · '+plural(images,'image','images')+' · '+rate+' · '+(bytes/1048576).toFixed(3)+' Mio écrits'
  }
  function sync(){
    const {state, error, models, model} = source.status(), prompt = get('textarea')
    const selector = get('.fluxModel select')
    if(!changing && state!=='off' && model) selector.value = model
    if(!models.length){
      get('.toggleRun').disabled = get('.loadModel').disabled = true
      get('.feedStatus').textContent = 'Connexion au serveur…'
      return
    }
    if(!selector.options.length) {
      for(const entry of models) selector.add(new Option(entry.name,entry.name))
      if(model) selector.value = model
    }
    const info = models.find(m=>m.name===selector.value)
    selector.title = info.hint
    get('.memoryFlux').textContent = info.vram ? 'Seuil de chargement · '+info.vram+' Mio libres selon nvidia-smi au chargement. Pas de mesure en direct. Qwen texte sur CPU.' : ''
    selector.disabled = changing
    const {reason,busy} = source.status()
    showPerformance()
    if(source.series){
      followSeries()
      if(source.status().session && page.isConnected && !loadingGallery && !updating && !working && received!==source.status().session?.images) updateGallery()
    }
    if(state!==lastState || error!==lastError){
      failure = error
      if(running && state!=='ready'){
        running = false
        cancelDrawing()
        failure ||= 'Flux interrompu. Recharge le modèle pour reprendre.'
      }
      lastState = state
      lastError = error
    }
    const load = get('.loadModel'), run = get('.toggleRun')
    get('.fluxModel').dataset.state = state
    load.disabled = changing
    load.textContent = {off:'Charger', loading:'Annuler', ready:'Décharger'}[state]
    const qwen = get('.qwenFlux')
    qwen.disabled = !source.status().qwenDrift
    const hint = qwen.checked && !qwen.disabled && Number(get('.variety input').value) ? 'Qwen local · plus lent' : get('.variety input').title
    const outdated = source.styles && (!Object.hasOwn(info,'reference') || !Object.hasOwn(source.status(),'series'))
    const unsupported = reference && source.styles && !info.reference
    const invalid = !get('.seedFlux').validity.valid
    get('.lockFlux').textContent = seed() ? 'Libérer' : 'Verrouiller'
    get('.lockFlux').setAttribute('aria-pressed',!!seed())
    get('.driftHint').textContent = outdated ? 'Redémarre le serveur pour activer les réglages Flux.' : unsupported ? 'Référence non prise en charge' : invalid ? 'Seed de 0 à 2147483647' :
      [replay?'Reprise exacte':hint, reference && (info.reference==='extra_images'?'Guidage natif + img2img':'img2img'),seed() && '1 image'].filter(Boolean).join(' · ')
    get('.limitFlux').disabled = !!seed()
    get('.limitFlux').parentElement.hidden = !!seed()
    get('.singleFlux').hidden = !seed()
    get('.stopFlux').hidden = !(running || request || busy || (batch && batch.state!=='done'))
    get('.stopFlux').disabled = changing
    const resume = batch && ['paused','error'].includes(batch.state)
    const incomplete = !!unsupported || invalid || !prompt.value.trim() || prompt.readOnly
    run.disabled = sending || (!running && (!!request || busy || !!outdated || (!resume && incomplete) || working || picking || changing || loadingGallery || state!=='ready'))
    run.title = resume ? 'Poursuivre avec les paramètres enregistrés sur le serveur.' : state!=='ready' ? 'Charge d’abord un modèle.' : !prompt.value.trim() ? 'Décris ton image.' : ''
    run.innerHTML = running ? 'Ⅱ &nbsp; Pause' : ic('Play')+(started?'Reprendre':limit()?'Démarrer':'Démarrer ∞')
    get('.improve').disabled = !prompt.value.trim() || prompt.readOnly
    const status = get('.feedStatus')
    const label = {off:'Non chargé',loading:'Chargement…',ready:'Prêt'}[state]
    status.classList.toggle('failed',!!failure || !!batch?.error)
    status.classList.toggle('busy',busy || !!request || state==='loading' || changing)
    const progress = batch ? batch.count+' / '+(batch.limit || '∞')+' · ' : ''
    status.textContent = failure || batch?.error || (changing ? 'Mise à jour du modèle…' :
      batch?.state==='pausing' ? progress+'Pause après cette image…' :
      running ? progress+'Génération en cours…' : busy ? 'Calcul en cours sur le serveur…' :
      loadingGallery ? 'Lecture des images…' : reason || message || (state==='ready' && started ? progress+'En pause' : label))
    get('.modelInfo').textContent = selector.value+' · '+info.size+' × '+info.size+' px · '+info.hint+
      (info.vram ? ' · VRAM requise ≥ '+info.vram+' Mio · '+label : '')
    showMonitor()
    const empty = get('.emptyFlux')
    empty.hidden = loadingGallery || images.some(visible)
    const filtered = favorites || trash || group || folder
    get('.chooseFlux').disabled = working || !empty.hidden || loadingGallery
    for(const button of page.querySelectorAll('.binFlux,.onlyFav,.historyFlux,.foldersFlux')) button.disabled = working || loadingGallery
    if(!empty.hidden){
      empty.querySelector('h2').textContent = trash ? 'Corbeille vide' : folder ? 'Collection vide' : group ? 'Aucune image dans cette série' : favorites ? 'Aucun favori' : busy || request ? 'Première image en cours…' : 'Imagine ta première image'
      empty.querySelector('p').textContent = trash ? 'Les images mises à la corbeille pourront être restaurées ici.' : group || folder ? 'Retire le filtre pour revenir au flux.' : favorites ? 'Clique sur Favoris pour revenir au flux, puis sur le cœur d’une image.' :
        state==='off' ? 'Choisis un modèle, clique sur Charger, puis décris ton idée.' :
        state==='loading' ? 'Le modèle se charge. Tu peux déjà écrire ton prompt.' :
        busy || request ? 'La traduction du prompt peut prendre quelques secondes.' : 'Décris ton idée et clique sur Démarrer.'
      empty.querySelector('.example').hidden = !!filtered || !!prompt.value.trim()
    }
    updateLatest()
  }
  function updateLatest(){
    get('.latest').hidden = favorites || page.scrollHeight-page.scrollTop <= page.clientHeight+30
  }
  function counts(){
    get('.total').textContent = plural(images.filter(visible).length,'image','images')
    get('.binFlux span').textContent = images.filter(item=>item.trash).length || ''
    selectionBar()
    get('.onlyFav span').textContent = images.filter(item=>item.favorite && !item.trash).length
    sync()
  }
  function tile(item,i){
    return `<div class="tileFlux" data-index="${i}">
      <button class="openFlux"><img loading="lazy" src="${safe(item.url)}" alt="Agrandir l’image ${i+1}"></button>
      ${picking?'<span class="tickFlux"></span>':''}
      <button ${trash||picking?'hidden':''} class="heart icon" ${pressed(!!item.favorite)} aria-label="Favori · image ${i+1}">${ic('FluxHeart',19)}</button>
    </div>`
  }
  function draw(){
    get('.tiles').innerHTML = images.map((item,i)=>visible(item)?tile(item,i):'').join('')
    counts()
  }
  function cancelDrawing(){
    request?.abort()
    request = null
  }
  function resetSeries(){
    editedSeries = source.status().series?.id
    batch = null
    started = false
    message = ''
  }
  function followSeries(){
    const current = source.status().series
    running = current?.state==='running'
    batch = current && (current.id!==editedSeries || running || current.state==='pausing') ? current : null
    started = !!batch && (batch.state!=='done' || (page.firstChild && !!seed()))
    message = batch?.state==='done' ? 'Série terminée · '+plural(batch.count,'image','images') : ''
  }
  function showMonitor(){
    if(!page.isConnected && (running || batch?.state==='pausing')){
      monitor.firstElementChild.textContent = 'Flux · '+(batch ? batch.count+' / '+(batch.limit || '∞') : 'Démo')
      monitor.querySelector('button').disabled = !running || sending
      if(!monitor.isConnected) document.body.append(monitor)
    } else monitor.remove()
  }
  async function updateGallery(){
    // Les noms permettent de suivre la rotation. Seules les nouvelles fiches sont relues.
    updating = true
    const count = source.status().session.images
    const after = images.reduce((last,item)=>item.name>last ? item.name : last,'')
    try {
      const active = await source.gallery(false,after)
      const names = new Set(active.map(item=>item.name))
      const known = new Set(images.map(item=>item.name))
      const added = active.filter(item=>!known.has(item.name))
      let expired = false
      for(let i=images.length-1;i>=0;i--){
        if(!images[i].trash && images[i].name<=after && !names.has(images[i].name)){
          images.splice(i,1)
          expired = true
        }
      }
      images.push(...added)
      if(added.some(item=>item.meta?.drift==='fallback') && !replay) notify('Qwen n’a pas proposé de détail utilisable. Règles locales appliquées.')
      received = count
      if(expired) draw()
      else {
        for(const [i,item] of added.entries()){
          if(visible(item)) get('.tiles').insertAdjacentHTML('beforeend',tile(item,images.length-added.length+i))
        }
        counts()
      }
    } catch {
      notify('Actualisation des images impossible. Recharge la galerie.')
      return
    } finally { updating = false }
    if(received!==source.status().session?.images) sync()
  }
  async function stopSeries(){
    const {instance,series} = source.status()
    cancelDrawing()
    resetSeries()
    changing = true
    failure = ''
    try { await source.unload(instance,series?.id) }
    catch(error){ failure = error.message; notify(failure) }
    finally {
      changing = false
      if(page.firstChild) sync()
      else showMonitor()
    }
  }
  async function setRunning(on){
    if(!source.series){
      running = on
      if(on){
        if(favorites || trash || group || folder) showCollection()
        started = true
        batch = {count:0,limit:limit()}
        simulate()
      } else cancelDrawing()
      sync()
      return
    }
    const {series, instance} = source.status()
    if(sending || (!on && series?.state!=='running')) return
    sending = true
    failure = ''
    try {
      if(!on) await source.series('fluxPause',{series:series.id})
      else {
        if(favorites || trash || group || folder) showCollection()
        page.scrollTop = page.scrollHeight
        if(batch && ['paused','error'].includes(batch.state)){
          await source.series('fluxResume',{series:batch.id})
        } else {
          await source.series('flux',{
            instance, limit:limit(), prompt:get('textarea').value.trim(),
            style:get('[aria-label=Style]').value, diversity:Number(get('[type=range]').value),
            seed:seed() ? Number(seed()) : null, replay, qwen:get('.qwenFlux').checked, reference:referenceFile
          })
        }
      }
    } catch(error){
      failure = error.message
      if(!page.isConnected) notify(failure)
    } finally {
      sending = false
      if(page.firstChild) sync()
      else { followSeries(); showMonitor() }
    }
  }
  async function simulate(){
    if(!running || request) return
    const controller = request = new AbortController()
    try {
      const item = await source.next({index:images.length},controller.signal)
      if(controller.signal.aborted) return
      request = null
      images.push(item)
      if(batch && ++batch.count===batch.limit){
        batch.state = 'done'
        running = started = false
        message = 'Série terminée'
      }
      if(images.length>source.initial.length+500) images.splice(source.initial.length,1)
      draw()
      simulate()
    } catch(error){
      if(!controller.signal.aborted){ failure = error.message; setRunning(false) }
    }
  }
  return {
    page,
    sync,
    enter(){
      if(!page.firstChild) setup()
      app.append(page)
      page.scrollTop = scroll
      if(!source.series) simulate()
      sync()
    },
    leave(){
      if(page.isConnected){
        scroll = page.scrollTop
        page.remove()
      }
      if(source.series) followSeries()
      showMonitor()
    }
  }
}
const flux = createFlux(DEMO ? fluxDemo : fluxServer)
