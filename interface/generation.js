'use strict'
// Le brouillon reste modifiable sur Pipeline jusqu'au lancement.
let draft = null, launching = false
function newForm() {
  popup('Nouvelle génération', `<form data-kind="new">
    <p>Un objet par ligne. Ajoute des images de référence si tu en as.</p>
    <div id="objects"></div>
    ${btn('addObject', 'Plus', 'Ajouter un objet', 'addObject')}
    ${footer(cancel(), submit('Continuer ' + ic('ArrowRight', 16)))}</form>`, 'creation')
  for (const object of draft ?? [{}]) addObject(object)
  $('#objects input').focus()
}
function addObject({ subject = '', files = [] } = {}) {
  const row = document.createElement('div')
  row.className = 'object'
  row.innerHTML = `<div class="row"><small></small>
    <input required name="subject" value="${safe(subject)}" placeholder="Ex. Robot guerrier, armure dorée">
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
// Même normalisation que pipeline.slugify : deux objets ne doivent pas partager un dossier.
function prepare() {
  const objects = []
  for (const row of $$('.object')) {
    const input = row.querySelector('[name=subject]')
    const subject = input.value.trim()
    const slug = subject.normalize('NFKD').replace(/[^\x00-\x7f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '')
    if (!slug || objects.some((object) => object.slug === slug)) {
      input.setCustomValidity(slug ? 'Ce nom correspond déjà à un autre objet de la liste.' : 'Donne un nom avec une lettre ou un chiffre.')
      input.reportValidity()
      input.setCustomValidity('')
      return
    }
    objects.push({ subject, slug, files: row.references })
  }
  draft = objects
  dialog.close()
  if (screen !== 'pipeline') location.hash = 'pipeline'
  else {
    render()
    $('.pipeline').scrollTop = $('.pipeline main').scrollTop = $('.inspector').scrollTop = 0
  }
}
function preparation() {
  const objects = draft.map(({ subject, slug, files }, i) => {
    const exists = data.assets.some((asset) => asset.slug === slug)
    const note = exists ? 'Reprise de l’objet existant · Images ajoutées ignorées, références initiales conservées' :
      files.length ? plural(files.length, 'référence', 'références') : 'Sans référence'
    return `<div class="row"><small>${pad(i + 1)}</small><div class="grow"><h3>${safe(subject)}</h3><p class="${exists ? 'warning' : ''}">${note}</p></div>
      ${exists ? '' : `<div class="batchRefs" data-index="${i}"></div>`}</div>`
  })
  const locked = launching ? 'disabled' : ''
  return `<main><div class="track preparation">
    <div class="crumb">${ic('Boxes', 16)} Nouvelle génération</div>
    <div class="row"><h1 class="grow">${plural(draft.length, 'objet à générer', 'objets à générer')}</h1>
    ${btn('edit', 'Images', 'Modifier', 'border', '', locked)}</div>
    <div class="batch">${objects.join('')}</div>
    <p>${DEMO ? 'La démo simule le lancement.' : 'Vérifie les réglages des étapes avant de lancer.'}</p>
    ${footer(btn('discard', '', 'Annuler', '', '', locked), btn('launch', 'Play', launching ? 'Lancement…' : 'Lancer', 'primary', '', locked))}
    </div></main>`
}
function previewReferences() {
  for (const strip of $$('.batchRefs')) {
    const { files } = draft[strip.dataset.index]
    strip.replaceChildren(...files.slice(0, 3).map(thumbnail))
  }
}
const dataURL = (file) =>
  new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result)
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(file)
  })
async function launch() {
  if (launching) return
  launching = true
  render()
  try {
    if (pending && await saving) return
    const objects = await Promise.all(draft.map(async ({ subject, files }) => ({
      subject, references: await Promise.all(files.map(dataURL)),
    })))
    if (!await send('launch', { objects })) draft = null
  } catch (error) {
    console.error(error)
    notify('Une image de référence ne peut plus être lue.')
  } finally {
    launching = false
    render()
  }
}
