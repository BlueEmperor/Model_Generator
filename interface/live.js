'use strict'
// La vraie pipeline, derrière server.py. demo.html charge data.js et demo.js à la place de ce fichier.
const DEMO = false
const EMPTY = { assets: [], asset: null, steps: [], events: [], run: {}, heroes: [], views: [], passes: [], critiques: [], settings: {} }
let data = EMPTY
let current = '', // l'objet affiché ; vide : le serveur choisit
  received = '', // le dernier état reçu, pour ne redessiner que s'il change
  offline = false

/** Redessiner maintenant couperait un geste : un clic, un glisser, une saisie ou une liste ouverte. */
let pointing = false,
  typing = false
addEventListener('pointerdown', () => (pointing = true), true)
for (const end of ['pointerup', 'pointercancel', 'blur']) addEventListener(end, () => (pointing = false))
document.addEventListener('input', ({ target }) => (typing ||= !!target.closest('.inline')))
document.addEventListener('focusout', () => (typing = false))
document.addEventListener('change', () => (typing = false))

async function refresh() {
  const asked = current
  let text
  try {
    const response = await fetch('data?asset=' + encodeURIComponent(current))
    text = response.ok ? await response.text() : received // un fichier était en cours d'écriture : au prochain tour
    if (offline) received = ''
    offline = false
  } catch {
    if (!offline) {
      offline = true
      render()
    }
    return
  }
  if (pending || asked !== current) return // un autre objet a été choisi pendant la réponse
  if (!text || text === received || pointing || typing || trigger) return
  received = text
  data = { ...EMPTY, ...JSON.parse(text) } // sans objet, le serveur n'envoie que les réglages
  data.settings.style = profileOf(data.settings)
  current = data.asset?.slug ?? ''
  render()
}
/** Les limites de l'abonnement choisi, relues toutes les 5 minutes : chaque lecture lance le CLI de l'agent. */
const limits = {} // { fournisseur: { next, windows } } ; `windows` : null si la lecture a échoué
async function loadLimits() {
  const { agent } = data.settings
  if (!agent || document.hidden || Date.now() < limits[agent]?.next) return
  const entry = (limits[agent] = { ...limits[agent], next: Date.now() + 300_000 })
  try {
    const response = await fetch('limits?agent=' + encodeURIComponent(agent))
    entry.windows = response.ok ? await response.json() : null
  } catch {
    entry.windows = null
  }
  received = '' // le prochain tour redessine, sans couper un geste
}
async function watch() {
  try {
    await refresh()
    loadLimits()
  } catch (error) {
    console.error(error) // une erreur d'affichage ne doit pas couper la page du serveur
  }
  setTimeout(watch, 1000)
}
document.addEventListener('DOMContentLoaded', watch)

/** Transmet une réponse ou un ordre de l'utilisateur. Rend la raison d'un refus. */
async function send(name, content = {}) {
  let refusal
  try {
    const response = await fetch('send/' + name, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ asset: data.asset?.slug, ...content }),
    })
    const { error, asset } = await response.json()
    refusal = error
    if (asset) current = asset
  } catch (error) {
    console.error(error)
    refusal = 'Le serveur ne répond pas. Relance « uv run main.py ».'
  }
  received = '' // même si rien n'a changé : un réglage refusé doit retrouver sa valeur
  if (name !== 'settings') await refresh()
  if (refusal) notify(refusal)
  return refusal
}
function showAsset(slug) {
  current = slug
  refresh()
}
async function modelBytes() {
  const response = await fetch('model/' + encodeURIComponent(data.asset.slug))
  if (!response.ok) throw new Error('model.glb : ' + response.status)
  return response.arrayBuffer()
}
