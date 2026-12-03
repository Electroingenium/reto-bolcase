import {
  DoubleSide, ExtrudeGeometry, Group, InstancedMesh, LatheGeometry, Mesh, MeshStandardMaterial,
  Object3D, Shape, Vector2,
} from 'three'

export function parseTyre(value) {
  const match = value.trim().match(/^(\d+(?:[.,]\d+)?)(?:[/-](\d{2}))?-(\d{2})(?!\d)\s*(.*)$/)
  if (!match) return null
  const [, widthText, ratioText, rimText, suffix] = match
  const width = Number(widthText.replace(',', '.'))
  const rim = Number(rimText)
  const ratio = ratioText ? Number(ratioText) / 100 : 0.85
  if (!Number.isFinite(width) || !width || !rim || !ratio) return null
  const widthInches = width > 100 ? width / 25.4 : width
  const sidewall = widthInches * ratio
  const outer = rim / 2 + sidewall
  const code = suffix.trim().toUpperCase().replace(/^E[34]\s+(?=\S)/, '').replace(/\s+/g, ' ')
  return {
    code,
    size: widthText + (ratioText ? '/' + ratioText : '') + '-' + rimText,
    width: Math.min(Math.max(widthInches / outer, .18), 1.8),
    bead: Math.min(Math.max(rim / 2 / outer, .16), .82),
  }
}

function treadProfile(code) {
  const hash = [...code].reduce((value, char) => (Math.imul(value, 31) + char.charCodeAt(0)) >>> 0, 0)
  const kind = /^(EMY|VJT|VKT|ROCK|E4)/.test(code) ? 'zigzag'
    : /^(EMR|L3|E3)/.test(code) ? 'lug' : 'block'
  return {
    kind,
    count: (kind === 'zigzag' ? 23 : kind === 'lug' ? 28 : 32) + hash % 5,
    depth: 0.038 + (hash % 7) * 0.0025,
    angle: 0.16 + (hash % 4) * 0.045,
    phase: 0.12 + (hash % 6) * 0.07,
  }
}

function revolved(points, material) {
  return new Mesh(new LatheGeometry(points.map(([radius, axle]) => new Vector2(radius, axle)), 96), material)
}

function treadGeometry(radius, width, offset, pitch, profile, shoulder) {
  const { kind, depth, angle } = profile
  const lean = angle * (shoulder ? -1 : 1)
  const footprint = kind === 'zigzag'
    ? [[-.43, -.40], [.10, -.50], [.42, -.14], [.33, .45], [-.08, .50], [-.38, .11]]
    : kind === 'lug'
      ? [[-.43, -.49], [.27, -.49], [.44, -.22], [.43, .47], [-.25, .48], [-.44, .20]]
      : [[-.39, -.48], [.39, -.48], [.39, .48], [-.39, .48]]
  const shape = new Shape()
  footprint.forEach(([along, across], index) => {
    const point = [(along + lean * across) * pitch, across * width]
    if (index === 0) shape.moveTo(...point)
    else shape.lineTo(...point)
  })
  shape.closePath()
  const bevel = Math.min(0.008, width * 0.10)
  const geometry = new ExtrudeGeometry(shape, {
    depth: depth * (shoulder ? 0.78 : 1), bevelEnabled: true,
    bevelSegments: 1, bevelSize: bevel, bevelThickness: bevel, steps: 1,
  })
  const positions = geometry.attributes.position
  for (let index = 0; index < positions.count; index++) {
    const angle = positions.getX(index) / radius
    const distance = radius + positions.getZ(index)
    positions.setXYZ(index, Math.sin(angle) * distance, positions.getY(index) + offset, Math.cos(angle) * distance)
  }
  geometry.computeVertexNormals()
  return geometry
}

export function createTyre({ width, bead, code }) {
  const tyre = new Group()
  const half = width / 2
  const profile = treadProfile(code)
  const crown = 1 - profile.depth - .012
  const shoulder = Math.max(bead + (crown - bead) * .70, crown - .08)
  const rubber = new MeshStandardMaterial({ color: '#282727', roughness: .87, side: DoubleSide })
  const tread = new MeshStandardMaterial({ color: '#343230', roughness: .92 })
  const trim = new MeshStandardMaterial({ color: '#3a3835', roughness: .84, side: DoubleSide })

  tyre.add(revolved([
    [bead, -half * .63], [bead + .014, -half * .73], [bead + (crown - bead) * .17, -half * .92],
    [bead + (crown - bead) * .43, -half], [shoulder, -half * .97],
    [crown - .014, -half * .76], [crown, -half * .44], [crown, half * .44],
    [crown - .014, half * .76], [shoulder, half * .97], [bead + (crown - bead) * .43, half],
    [bead + (crown - bead) * .17, half * .92], [bead + .014, half * .73], [bead, half * .63],
    [bead + .016, half * .45], [bead + .020, 0], [bead + .016, -half * .45], [bead, -half * .63],
  ], rubber))

  const step = 2 * Math.PI / profile.count
  const instance = new Object3D()
  for (const side of [-1, 1]) {
    // Thin raised rings are part of the tyre sidewall around the bead and shoulder.
    for (const [height, axial] of [[.28, .969], [.57, 1.004], [.68, 1]]) {
      const radius = bead + (shoulder - bead) * height
      tyre.add(revolved([[radius - .009, side * half * (axial - .012)],
        [radius, side * half * axial], [radius + .009, side * half * (axial - .010)]], trim))
    }
    for (const outer of [false, true]) {
      const geometry = treadGeometry(
        outer ? crown - .013 : crown - .004, half * (outer ? .39 : .37),
        side * half * (outer ? .68 : .24), crown * step, profile, outer,
      )
      const blocks = new InstancedMesh(geometry, tread, profile.count)
      for (let index = 0; index < profile.count; index++) {
        instance.rotation.y = step * (index + (side === 1 ? profile.phase : 0) + (outer ? .22 : 0))
        instance.updateMatrix()
        blocks.setMatrixAt(index, instance.matrix)
      }
      tyre.add(blocks)
    }
  }
  tyre.rotation.z = Math.PI / 2
  return tyre
}

export function disposeTyre(tyre) {
  const materials = new Set()
  tyre.traverse((object) => {
    if (!object.isMesh) return
    object.geometry.dispose()
    materials.add(object.material)
    if (object.isInstancedMesh) object.dispose()
  })
  materials.forEach((material) => material.dispose())
}
