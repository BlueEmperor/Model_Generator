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
    if (event.key === 'Escape') event.target.value = data.settings[event.target.name]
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

// Les réglages sont écrits dans l'ordre des gestes, même avec plusieurs clics rapprochés.
let saving = Promise.resolve(), pending = 0, servicesOpen = false
function saveSettings(changes, redraw = true) {
  Object.assign(data.settings, changes)
  data.settings.style = profileOf(data.settings)
  pending++
  if (redraw) render()
  else updateSaveStatus()
  saving = saving.then(async () => {
    const error = await send('settings', changes)
    pending--
    if (!pending) {
      if (!DEMO) await refresh()
      updateSaveStatus(error)
    }
    return error
  })
}
function updateSaveStatus(error) {
  const status = $('#saveStatus')
  if (status) status.textContent = pending ? 'Enregistrement…' : error ? 'Modification refusée' : 'Enregistré'
}
function segments(key, label, options) {
  const agent = key === 'agent'
  const choices = options.map((value, i) => {
    const text = agent ? provider(value) + value : +value / 1024 + 'K'
    const title = agent ? ['ChatGPT · Codex', 'Claude · Claude Code', 'Gemini · Antigravity'][i] : value + ' px'
    return btn('choose-' + key + '-' + i, '', text, '', title, pressed(data.settings[key] === value))
  })
  return `<div class="segments ${key}" role="group" aria-label="${label}">${choices.join('')}</div>`
}
/** Fournisseur, modèle et réflexion partent ensemble : un choix que le nouveau modèle n'a pas est remplacé. */
function chooseAgent(changes) {
  let { agent, agentModel, effort } = { ...data.settings, ...changes }
  const models = data.agents[agent]
  if (!models[agentModel]) agentModel = Object.keys(models)[0]
  if (!models[agentModel][1].includes(effort)) effort = 'high'
  saveSettings({ agent, agentModel, effort })
}
function agentList(key, label) {
  const { agent, agentModel } = data.settings
  const models = data.agents[agent]
  const choices = key === 'agentModel'
    ? Object.entries(models).map(([value, [text]]) => ({ value, text }))
    : (models[agentModel]?.[1] ?? []).map((value) => ({ value, text: value }))
  return listButton(key, label, data.settings[key], choices, (value) => chooseAgent({ [key]: value }))
}
function field(key) {
  const { label, options, min, max, step = 1, placeholder } = FIELDS[key]
  const value = data.settings[key]
  if (key === 'agent') return segments(key, label, options)
  let input
  if (['agentModel', 'effort'].includes(key)) input = agentList(key, label)
  else if (['texture', 'clay'].includes(key)) input = segments(key, label, options)
  else if (options) {
    const choices = options.map((item) => {
      const preset = PROFILES[item]
      const text = item.replace('_cascade', ' · Cascade')
      const hint = preset && `${preset.count} × ${preset.model} · ${+preset.texture / 1024}K`
      const icon = key === 'model' ? ic('Image', 15) : key === 'gpu' ? ic('Cpu', 15) : ''
      return { value: item, text, hint, icon }
    })
    input = listButton(key, label, value, choices, (item) => saveSettings(key === 'style' ? PROFILES[item] : { [key]: item }))
  } else {
    const limits = min === undefined ? 'pattern=".*\\S.*"' : `type="number" min="${min}" max="${max}" step="${step}"`
    input = `<input aria-label="${label}" name="${key}" value="${safe(value)}" ${placeholder ? `placeholder="${placeholder}"` : 'required ' + limits}>`
    if (min !== undefined) {
      const adjust = (icon, text) => btn('adjust-' + key + '-' + icon, icon, '', '', text + ' · ' + label)
      input = `<div class="stepper">${adjust('Minus', 'Diminuer')}${input}${adjust('Plus', 'Augmenter')}</div>`
    }
  }
  return `<div class="setting"><span>${label}</span>${input}</div>`
}
/** Ce qui est consommé de l'abonnement du fournisseur choisi : `limits` vient de live.js ou de demo.js. */
function quotas() {
  const { agent } = data.settings
  const windows = limits[agent]?.windows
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
  const next = data.settings[key] + (icon === 'Plus' ? delta : -delta)
  saveSettings({ [key]: Math.min(max, Math.max(min, +next.toFixed(2))) })
}
function inspector() {
  const groups = STEP_UI.map(({ icon, settings }, i) =>
    `<section class="category s${i}" id="settings${i}" tabindex="-1">
      <h3>${ic(icon, 17)}${safe(data.steps[i]?.name ?? nodes[i].label)}<small>${pad(i + 1)}</small></h3>
      ${settings.map(field).join('')}${i === REBUILD ? quotas() : ''}</section>`)
  return `<aside class="inspector inline" aria-label="Réglages">
    <section class="preferences">
      <div class="row"><h2>Réglages</h2><div class="grow"></div>${field('style')}</div>
      <p>Pour les prochains lancements et reprises</p>
    </section>
    ${groups.join('')}
    <section class="destination">${field('output')}</section>
    <div class="services">${btn('services', 'Settings2', 'Services et délais' + ic(servicesOpen ? 'ChevronUp' : 'ChevronDown', 15), '', '', `aria-expanded="${servicesOpen}"`)}
      <small id="saveStatus" role="status">${pending ? 'Enregistrement…' : ''}</small></div>
    ${servicesOpen ? `<section class="advanced">${SERVICES.map(field).join('')}</section>` : ''}
    <section class="feed"><div class="row"><h2>Activité</h2><div class="grow"></div>${btn('console', 'ArrowUpRight', '', '', 'Ouvrir la console')}</div>
    ${data.events.slice(0, 5).map(({ time, text, tool }) =>
      `<div class="event"><span>${safe(text)}<small>${safe(tool)}</small></span><time>${safe(time)}</time></div>`).join('')}
    </section></aside>`
}
function inspect(index = '') {
  if (screen !== 'pipeline') location.hash = 'pipeline'
  const focusGroup = () => {
    const group = index === '' ? $('.preferences') : $('#settings' + index)
    if (!group) return
    group.scrollIntoView({ block: 'start' })
    group.querySelector('input,button').focus({ preventScroll: true })
  }
  if (screen === 'pipeline') focusGroup()
  else window.addEventListener('hashchange', focusGroup, { once: true })
}
document.addEventListener('change', ({ target }) => {
  if (!target.matches('.inline input')) return
  const { name, value } = target
  if (!target.validity.valid) {
    notify(`${FIELDS[name].label} · ${target.validationMessage}`)
    target.value = data.settings[name]
    return
  }
  // Ne pas remplacer le bouton qui reçoit le clic après la saisie.
  saveSettings({ [name]: FIELDS[name].min === undefined ? value.trim() : Number(value) }, false)
  if (name === 'count') {
    $('#style span').textContent = data.settings.style
    $('#style').setAttribute('aria-label', 'Profil · ' + data.settings.style)
    for (const item of lists.get('style').items) item.selected = item.value === data.settings.style
  }
})
