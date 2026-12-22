'use strict'
// L'écran Graphe : blocs déplaçables, liens, zoom. Une position est [x, y, largeur, hauteur], par largeur d'écran.
const nodes = [
  { step: 0, icon: 'Images', label: 'Héros 2D', action: 'gallery', number: '01–04', tool: 'Gemini + Flow', wide: [0, 48, 236, 300], compact: [0, 0, 264, 248] },
  { step: 1, icon: 'Box', label: 'Brut 3D', action: 'image-raw', number: '05', tool: 'TRELLIS.2', wide: [306, 69, 214, 258], compact: [328, 0, 264, 248] },
  { step: 2, icon: 'Scan', label: 'Vues de détail', action: 'faces', number: '06–09', tool: 'Blender + Flow', wide: [590, 48, 246, 300], compact: [328, 321, 264, 248] },
  { step: 3, icon: 'Boxes', label: 'Reconstruction', action: 'viewer', number: '10', wide: [907, 28, 270, 340], compact: [0, 321, 264, 248] },
  { step: 3, icon: 'MessageSquareText', label: 'Critique', action: 'critique', number: '10.B', wide: [590, 429, 246, 112], compact: [328, 640, 264, 112] },
  { step: 3, icon: 'ScanLine', label: 'Contrôle', action: 'atelier', number: '10.A', wide: [907, 429, 270, 112], compact: [0, 640, 264, 112] },
]
// Où un lien quitte et rejoint un bloc : [part de la largeur, part de la hauteur].
const LEFT = [0, 0.5],
  RIGHT = [1, 0.5],
  TOP = [0.5, 0],
  BOTTOM = [0.5, 1]
const edges = [
  { from: 0, to: 1, wide: [RIGHT, LEFT], compact: [RIGHT, LEFT] },
  { from: 1, to: 2, wide: [RIGHT, LEFT], compact: [BOTTOM, TOP] },
  { from: 2, to: 3, wide: [RIGHT, LEFT], compact: [LEFT, RIGHT] },
  { from: 3, to: 5, wide: [BOTTOM, TOP], compact: [BOTTOM, TOP], loop: true },
  { from: 5, to: 4, wide: [LEFT, RIGHT], compact: [RIGHT, LEFT], loop: true },
  { from: 4, to: 3, wide: [[1, 0.25], [0, 0.8]], compact: [[0.15, 0], [0.85, 1]], loop: true },
]
const defaults = structuredClone(nodes)
const COMPACT_WIDTH = 740
const NUMBER_HEIGHT = 23 // le numéro dépasse au-dessus de chaque bloc
let zoom = 1,
  scale = 1, // échelle réelle à l'écran : cadrage × zoom
  panX = 0,
  panY = 0,
  layout = 'wide',
  framed = null // la zone cadrée à 100 % ; fixe pendant un déplacement, sinon chaque bloc écarté réduirait le graphe

function graph() {
  const { run, steps, passes, critiques, events } = data
  const pass = passes[run.pass - 1]
  const footers = {
    Reconstruction: safe(run.agent) + ' + Blender',
    Critique: plural(critiques.length, 'rapport reçu', 'rapports reçus'),
    Contrôle: pass ? 'Silhouette · ' + percent(pass.score) : 'Aucune passe',
  }
  const block = (node, i) => {
    const [x, y, w, h] = node[layout]
    const step = steps[node.step]
    // Critique et contrôle n'ont pas d'étape à eux : ils existent dès qu'ils ont un résultat.
    const own = i < steps.length
    const status = own ? step.status : (node.label === 'Critique' ? critiques.length : pass) ? 'done' : 'todo'
    const active = own && node.step === liveStep()
    const thumbs = own ? images(node.step) : []
    const action = active && ['waiting', 'error'].includes(status) ? 'answer' : node.action
    const usable = action === 'answer' || thumbs.length || (!own && status === 'done') ? '' : 'disabled'
    const badge = node.step === REBUILD ? 'Passe ' + pad(run.pass, 3) : status === 'done' ? step.badge : step.summary
    const text = active && status !== 'running' ? STATUS[status].label : (footers[node.label] ?? node.tool)
    const preview = `<button type="button" class="npreview" data-a="${action}" aria-label="Aperçu, ${node.label}" ${usable}><div class="g${node.step}">${thumbs.map((id) => pic(id)).join('')}</div>${thumbs.length ? `<em>${safe(badge)}</em>` : ''}</button>`
    return `<article data-node="${i}" class="node n${i} ${status} ${active ? 'active' : ''}" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px">
 <div class="nh row">${ic(node.icon, 20)}<h3>${node.label}</h3>${btn('inspect-' + node.step, 'SlidersHorizontal', '', '', 'Paramètres')}</div>
 ${own ? preview : ''}
 <button type="button" class="nf" data-a="${action}" ${usable}>${statusIcon(status)}${text} ${ic('ChevronRight', 15)}</button>
 <small>${node.number}</small></article>`
  }
  return `<div class="graph">
 <div class="gtitle row"><div class="grow row"><h1>${safe(data.asset.name)}</h1>${callout()}</div>${btn('history', 'History', '<span>Historique</span>', 'border', 'Historique')}${btn('files', 'Folder', '<span>Fichiers</span>', 'border', 'Fichiers')}${controls()}</div>
 <div id="canvas"><div id="board">
 <svg id="edges" width="1180" height="570"></svg>
 ${nodes.map(block).join('')}
 <div class="loop">${ic('Repeat2')} Boucle de correction</div>
 </div></div>
 <div class="graphbottom"><div class="zoom row">${btn('minus', 'Minus', '', '', 'Réduire')}<b id="percent"></b>${btn('plus', 'Plus', '', '', 'Agrandir')}${btn('fit', 'Scan', '', '', 'Recentrer')}${btn('reset', 'RotateCcw', '', '', 'Réinitialiser les blocs')}</div>
 <span>Glisser pour déplacer · Molette pour zoomer</span>${btn('console', 'Activity', `<span>${safe(events[0]?.text ?? 'Activité')}</span>` + ic('ChevronUp', 15), 'border')}</div></div>`
}

function graphBounds() {
  const boxes = nodes.map((node) => node[layout])
  return {
    left: Math.min(...boxes.map(([x]) => x)),
    top: Math.min(...boxes.map(([, y]) => y)) - NUMBER_HEIGHT,
    right: Math.max(...boxes.map(([x, , w]) => x + w)),
    bottom: Math.max(...boxes.map(([, y, , h]) => y + h)),
  }
}

function drawGraph() {
  if (!$('#board')) return
  const { width, height } = $('#canvas').getBoundingClientRect()
  const wanted = width < COMPACT_WIDTH ? 'compact' : 'wide'
  if (layout !== wanted) {
    layout = wanted
    framed = null
    panX = panY = 0
    render()
    return
  }
  framed ??= graphBounds()
  const available = [Math.max(1, width - (layout === 'compact' ? 26 : 78)), Math.max(1, height - 60)]
  scale =
    Math.min(available[0] / (framed.right - framed.left), available[1] / (framed.bottom - framed.top), 1.35) * zoom
  const centerX = (framed.left + framed.right) / 2,
    centerY = (framed.top + framed.bottom) / 2
  // On peut se déplacer jusqu'au bloc le plus éloigné, pas au-delà.
  const { left, top, right, bottom } = graphBounds()
  const limit = (offset, space, reach) => {
    const max = Math.abs(space / 2 - reach * scale)
    return Math.max(-max, Math.min(offset, max))
  }
  panX = limit(panX, available[0], Math.max(centerX - left, right - centerX))
  panY = limit(panY, available[1], Math.max(centerY - top, bottom - centerY))
  const x = width / 2 - centerX * scale + panX
  const y = height / 2 - centerY * scale + panY
  $('#board').style.transform = `translate(${x}px,${y}px) scale(${scale})`
  $('#percent').textContent = Math.round(zoom * 100) + ' %'
  drawEdges()
}

function drawEdges() {
  const point = (node, [fx, fy]) => {
    const [x, y, w, h] = nodes[node][layout]
    return [x + w * fx, y + h * fy]
  }
  $('#edges').innerHTML = edges
    .map((edge) => {
      const [sx, sy] = point(edge.from, edge[layout][0]),
        [ex, ey] = point(edge.to, edge[layout][1])
      const d = (ex - sx) * 0.6
      const path = `M${sx} ${sy} C${sx + d} ${sy},${ex - d} ${ey},${ex} ${ey}`
      const active = nodes[edge.to].step === liveStep() && runStatus() === 'running'
      const flow = active ? `<path class="dash" d="${path}"/>` : ''
      return `<g class="${edge.loop ? 'recur' : ''}"><path d="${path}"/>${flow}<circle cx="${sx}" cy="${sy}" r="5"/><circle cx="${ex}" cy="${ey}" r="5"/></g>`
    })
    .join('')
}

function setZoom(value) {
  zoom = Math.max(0.55, Math.min(3, value))
  drawGraph()
}

function fitGraph() {
  framed = null
  panX = panY = 0
  setZoom(1)
}

function resetNodes() {
  nodes.forEach((node, i) => (node[layout] = [...defaults[i][layout]]))
  zoom = 1
  panX = panY = 0
  framed = null
  render()
}

function graphEvents() {
  const canvas = $('#canvas')
  let move = null
  drawGraph()
  canvas.onpointerdown = (e) => {
    if (e.button || e.target.closest('button')) return
    const block = e.target.closest('.node')
    const box = block && nodes[block.dataset.node][layout]
    move = { block, box, from: box ? [box[0], box[1]] : [panX, panY], x: e.clientX, y: e.clientY }
    canvas.setPointerCapture(e.pointerId)
  }
  canvas.onpointermove = (e) => {
    if (!move) return
    const { block, box, from } = move
    const dx = e.clientX - move.x,
      dy = e.clientY - move.y
    if (box) {
      box[0] = from[0] + dx / scale
      box[1] = from[1] + dy / scale
      block.style.left = box[0] + 'px'
      block.style.top = box[1] + 'px'
      drawEdges()
    } else {
      panX = from[0] + dx
      panY = from[1] + dy
      drawGraph()
    }
  }
  canvas.onpointerup = canvas.onpointercancel = () => (move = null)
  canvas.onwheel = (e) => {
    e.preventDefault()
    if (e.deltaY) setZoom(zoom * (e.deltaY > 0 ? 0.92 : 1.08))
  }
}
window.addEventListener('resize', drawGraph)
