import * as T from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
/** Affiche un GLB (ArrayBuffer) dans `target` et rend de quoi le piloter. */
window.displayModel = async (target, glb) => {
  const { scene } = await new GLTFLoader().parseAsync(glb, '')
  const renderer = new T.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  const camera = new T.OrthographicCamera(-1, 1, 1, -1, 0.1, 100)
  camera.position.set(-2.2, 1.3, 4)
  const box = new T.Box3().setFromObject(scene)
  const model = new T.Group()
  for (const child of [...scene.children]) model.add(child)
  model.position.sub(box.getCenter(new T.Vector3()))
  scene.add(model, new T.HemisphereLight(0xfffaff, 0xd3cdde, 0.77))
  for (const [x, y, z, p] of [
    [-2, 4, 3, 0.95],
    [2, 1, -1, 0.68],
    [1, 0, 2, 0.27],
  ]) {
    const l = new T.DirectionalLight(0xffffff, p)
    l.position.set(x, y, z)
    scene.add(l)
  }
  target.replaceChildren(renderer.domElement)
  const controls = new OrbitControls(camera, renderer.domElement)
  // Même repère pour les deux modèles normalisés. Ne pas réémettre une
  // mise à jour reçue de l'autre vue (boucle OrbitControls).
  let partner = null, syncing = false
  const pose = () => ({
    position: camera.position.toArray(), target: controls.target.toArray(), zoom: camera.zoom,
  })
  controls.addEventListener('change', () => {
    if (!syncing) partner?.setPose(pose())
  })
  renderer.domElement.tabIndex = 0
  renderer.domElement.setAttribute('aria-label', 'Vue 3D · Flèches pour tourner, + ou − pour zoomer, Début pour recentrer')
  renderer.domElement.onkeydown = (event) => {
    const shift = Math.PI / 18
    const move = {
      ArrowLeft: () => controls.rotateLeft(shift),
      ArrowRight: () => controls.rotateLeft(-shift),
      ArrowDown: () => controls.rotateUp(-shift),
      ArrowUp: () => controls.rotateUp(shift),
      '+': () => controls.dollyIn(1.15),
      '-': () => controls.dollyOut(1.15),
      Home: () => controls.reset(),
    }[event.key]
    if (!move) return
    event.preventDefault()
    move()
    controls.update()
  }
  controls.minZoom = 0.5
  controls.maxZoom = 6
  let wireframe = false
  const draw = () => renderer.render(scene, camera)
  controls.addEventListener('change', draw)
  const resize = new ResizeObserver(() => {
    const w = target.clientWidth,
      h = target.clientHeight
    if (!w || !h) return
    renderer.setSize(w, h)
    const s = 1.38 / Math.min(w, h)
    Object.assign(camera, { top: (h * s) / 2, bottom: (-h * s) / 2, left: (-w * s) / 2, right: (w * s) / 2 })
    camera.updateProjectionMatrix()
    draw()
  })
  resize.observe(target)
  return {
    pose,
    link: (other) => { partner = other },
    setPose: (state) => {
      syncing = true
      camera.position.fromArray(state.position)
      controls.target.fromArray(state.target)
      camera.zoom = state.zoom
      camera.updateProjectionMatrix()
      controls.update()
      draw()
      syncing = false
    },
    reset: () => controls.reset(),
    wire: () => {
      wireframe = !wireframe
      model.traverse((m) => {
        if (m.isMesh) m.material.wireframe = wireframe
      })
      draw()
      return wireframe
    },
    dispose: () => {
      partner = null
      resize.disconnect()
      controls.dispose()
      scene.traverse((o) => {
        if (o.isMesh) {
          o.geometry.dispose()
          o.material.map?.dispose()
          o.material.dispose()
        }
      })
      renderer.dispose()
      renderer.forceContextLoss() // sinon Chrome garde jusqu'à 16 contextes graphiques ouverts
    },
  }
}
