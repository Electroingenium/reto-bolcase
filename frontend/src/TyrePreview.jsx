import { useEffect, useMemo, useRef, useState } from 'react'
import { Box, RotateCcw, RotateCw, Scan } from 'lucide-react'
import {
  AmbientLight, DirectionalLight, PerspectiveCamera, Scene, SRGBColorSpace, WebGLRenderer,
} from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { createTyre, disposeTyre, parseTyre } from './tyre-geometry'

export default function TyrePreview({ value }) {
  const model = useMemo(() => parseTyre(value), [value])
  return <section className="card tyre-card" aria-label="Vista previa del neumático">
    <div className="chart-heading">
      <div><h2>Vista 3D del neumático</h2><p>{model ? [model.size, model.code].filter(Boolean).join(' · ') : 'Indica la medida y el modelo'}</p></div>
      <span className="icon-tile"><Box size={19} /></span>
    </div>
    {model ? <TyreScene model={model} /> : <div className="tyre-stage tyre-empty">
      <Box size={32} strokeWidth={1.35} /><p>Introduce una medida como 26,5-25 EMR09.</p>
    </div>}
  </section>
}

function TyreScene({ model }) {
  const stage = useRef(null)
  const canvas = useRef(null)
  const view = useRef(null)
  const [unavailable, setUnavailable] = useState(false)

  useEffect(() => {
    const surface = canvas.current
    const container = stage.current
    let renderer
    try {
      const context = surface.getContext('webgl2', { alpha: true, antialias: true })
      if (!context) throw new Error('WebGL 2 unavailable')
      renderer = new WebGLRenderer({ canvas: surface, context, alpha: true, antialias: true })
    } catch {
      setUnavailable(true)
      return
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    renderer.outputColorSpace = SRGBColorSpace
    const scene = new Scene()
    const camera = new PerspectiveCamera(35, 1, .1, 30)
    camera.position.set(3.2, 1.65, 2.55)
    const controls = new OrbitControls(camera, surface)
    controls.enablePan = false
    controls.minDistance = 2.7
    controls.maxDistance = 7
    controls.minPolarAngle = Math.PI * .16
    controls.maxPolarAngle = Math.PI * .85
    controls.update()
    controls.saveState()

    const key = new DirectionalLight(0xffe6cd, 3.2)
    key.position.set(2, 4, 3)
    const fill = new DirectionalLight(0xc9d9f5, 1.6)
    fill.position.set(-4, 1, 3)
    const rim = new DirectionalLight(0xfff0df, 2.4)
    rim.position.set(0, 3, -4)
    scene.add(new AmbientLight(0xffffff, 1.1), key, fill, rim)

    const render = () => renderer.render(scene, camera)
    const resize = () => {
      const { clientWidth, clientHeight } = container
      if (!clientWidth || !clientHeight) return
      camera.aspect = clientWidth / clientHeight
      camera.updateProjectionMatrix()
      renderer.setSize(clientWidth, clientHeight, false)
      render()
    }
    const observer = new ResizeObserver(resize)
    observer.observe(container)
    controls.addEventListener('change', render)
    view.current = { camera, controls, scene, render }
    resize()
    return () => {
      view.current = null
      observer.disconnect()
      controls.dispose()
      renderer.dispose()
    }
  }, [])

  useEffect(() => {
    if (!view.current) return
    const { scene, render } = view.current
    const tyre = createTyre(model)
    scene.add(tyre)
    render()
    return () => {
      scene.remove(tyre)
      disposeTyre(tyre)
    }
  }, [model])

  function rotate(direction) {
    const { camera, controls } = view.current
    const angle = direction * Math.PI / 6
    const { x, z } = camera.position
    camera.position.x = x * Math.cos(angle) - z * Math.sin(angle)
    camera.position.z = x * Math.sin(angle) + z * Math.cos(angle)
    controls.update()
  }

  return <>
    <div className="tyre-stage" ref={stage}>
      <canvas ref={canvas} role="img" aria-label={'Representación 3D de ' + model.size + ' ' + model.code}
        hidden={unavailable} />
      {unavailable && <div className="tyre-empty"><Box size={32} strokeWidth={1.35} />
        <p>La vista 3D requiere un navegador con WebGL 2.</p></div>}
      {!unavailable && <div className="tyre-controls">
        <button type="button" onClick={() => rotate(-1)} aria-label="Girar a la izquierda" title="Girar a la izquierda"><RotateCcw size={17} /></button>
        <button type="button" onClick={() => rotate(1)} aria-label="Girar a la derecha" title="Girar a la derecha"><RotateCw size={17} /></button>
        <button type="button" onClick={() => view.current?.controls.reset()} aria-label="Restablecer vista" title="Restablecer vista"><Scan size={17} /></button>
      </div>}
    </div>
    <div className="tyre-caption">
      <span>Representación orientativa</span>
      {!unavailable && <span>Arrastra para girar · pellizca o usa la rueda para acercar</span>}
    </div>
  </>
}
