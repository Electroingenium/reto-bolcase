import { parseTyre } from './tyre-geometry.js'

const products = [
  { marca: 'NORTE DEMO', medida: '26,5-25 EMR09', cost: 1700 },
  { marca: 'NORTE DEMO', medida: '23,5-25 L3', cost: 1350 },
  { marca: 'SIERRA DEMO', medida: '29,5-25 E4', cost: 2400 },
  { marca: 'SIERRA DEMO', medida: '26,5-25 EMR09', cost: 1790 },
  { marca: 'COSTA DEMO', medida: '20,5-25 L3', cost: 1050 },
]
const outcomes = ['aceptada', 'rechazada', 'perdida_por_alternativa_propia']
const clients = ['CLIENTE DEMO A', 'CLIENTE DEMO B', 'CLIENTE DEMO C']
const quotePrefix = 'bolcase-demo:quote:'
const roundMoney = (value) => Math.round(value * 100) / 100
const average = (rows, getValue) => rows.reduce((sum, row) => sum + getValue(row), 0) / rows.length

const recentMonth = new Date()
const months = Array.from({ length: 18 }, (_, index) => {
  const date = new Date(Date.UTC(recentMonth.getUTCFullYear(), recentMonth.getUTCMonth() - 18 + index, 1))
  return date.toISOString().slice(0, 7)
})
const groups = months.map((mes, month) => Array.from({ length: 5 + (month * 7) % 6 }, (_, index) => {
  const { marca, medida, cost } = products[(month + index) % products.length]
  const pcompra = cost + month * 12 + (index * 37) % 100
  return {
    id: `${mes}-${index}`,
    fecha: `${mes}-${String(2 + index * 2).padStart(2, '0')}`,
    marca,
    medida,
    cliente: clients[(month * 2 + index) % clients.length],
    pcompra,
    pvp: roundMoney(pcompra * (1.16 + ((month + index) % 9) / 100)),
    resultado: (month * 3 + index * 7) % 11 < 6 ? outcomes[0] : outcomes[1 + (index % 2)],
  }
}))
const historial = groups.flat().reverse()
const opciones = Object.fromEntries(['marca', 'medida', 'cliente'].map((key) => [
  key, [...new Set(historial.map((offer) => offer[key]))].sort(),
]))
const mercado = months.map((mes, month) => ({
  mes,
  ipc: roundMoney(112 + month * .31 + Math.sin(month * .8)),
  caucho: roundMoney(1.48 + month * .027 + Math.cos(month * .72) * .17),
}))

function savedQuotes() {
  try {
    return Object.keys(localStorage)
      .filter((key) => key.startsWith(quotePrefix))
      .flatMap((key) => {
        try {
          const item = JSON.parse(localStorage.getItem(key))
          return item?.result && typeof item.createdAt === 'string' ? [item] : []
        } catch {
          return []
        }
      })
      .sort((a, b) => b.createdAt.localeCompare(a.createdAt))
  } catch {
    return []
  }
}

function dashboard(period) {
  const length = { '6m': 6, '12m': 12 }[period] ?? months.length
  const selected = groups.slice(-length)
  const ofertas = selected.flat().reverse()
  const resultados = Object.fromEntries(outcomes.map((status) => [
    status, ofertas.filter((offer) => offer.resultado === status).length,
  ]))
  return {
    kpis: {
      ofertas: ofertas.length,
      aceptacion: resultados.aceptada / ofertas.length,
      pvp: average(ofertas, (offer) => offer.pvp),
      margen: average(ofertas, (offer) => (offer.pvp - offer.pcompra) / offer.pvp),
    },
    resultados,
    meses: selected.map((offers) => ({
      mes: offers[0].fecha.slice(0, 7),
      pvp: average(offers, (offer) => offer.pvp),
      coste: average(offers, (offer) => offer.pcompra),
      ofertas: offers.length,
    })),
    mercado,
    ofertas,
    historial,
    cotizaciones: savedQuotes(),
    opciones,
  }
}

function createQuote({ medida, marca, cliente, pcompra }) {
  if (!medida.trim() || !marca.trim() || !cliente.trim()) {
    throw new Error('Completa la medida, la marca y el cliente.')
  }
  if (!parseTyre(medida)) {
    throw new Error('Introduce una medida válida, por ejemplo 26,5-25 EMR09.')
  }
  if (!Number.isFinite(pcompra) || pcompra < .01 || pcompra > 1_000_000_000) {
    throw new Error('Introduce un coste de proveedor válido.')
  }

  const price = roundMoney(pcompra * 1.24)
  const margin = roundMoney(price - pcompra)
  const probability = .7
  const optimalPrice = roundMoney(pcompra * 1.29)
  const optimalProbability = .62
  const createdAt = new Date().toISOString()
  const item = {
    id: crypto.randomUUID(),
    createdAt,
    fecha: createdAt.slice(0, 10),
    medida: medida.trim(),
    marca: marca.trim().toUpperCase(),
    cliente: cliente.trim().toUpperCase(),
    pcompra,
    result: {
      PRIMERA_ESTIMACION: roundMoney(pcompra * 1.2),
      SEGUNDA_ESTIMACION: price,
      MARGEN_EUR: margin,
      MARGEN_PCT_PVP: margin / price,
      MARGEN_PCT_COSTE: margin / pcompra,
      PROB_ACEPTACION: probability,
      CLASE_PROBABILIDAD: 'Simulada',
      MARGEN_ESPERADO_EUR: roundMoney(margin * probability),
      PVP_OPTIMO_ESPERADO: optimalPrice,
      PROB_EN_OPTIMO: optimalProbability,
      MARGEN_ESPERADO_OPTIMO_EUR: roundMoney((optimalPrice - pcompra) * optimalProbability),
    },
  }
  try {
    localStorage.setItem(quotePrefix + item.id, JSON.stringify(item))
  } catch {
    throw new Error('El navegador no ha podido guardar la cotización. Revisa los permisos o el espacio de almacenamiento.')
  }
  return item
}

export function demoRequest(path, options) {
  const url = new URL(path, window.location.origin)
  if (url.pathname === '/dashboard') return dashboard(url.searchParams.get('periodo'))
  return createQuote(JSON.parse(options.body))
}
