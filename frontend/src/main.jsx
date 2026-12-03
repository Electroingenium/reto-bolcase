import { lazy, Suspense, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Activity, ArrowUpRight, Calculator, CalendarDays, CheckCircle2, ChevronDown, Download,
  Euro, History, Layers3, LayoutGrid, Plus, Search, Target, TrendingUp,
} from 'lucide-react'
import {
  Area, AreaChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from 'recharts'
import BolcaseLogo from './BolcaseLogo'
import './styles.css'

const TyrePreview = lazy(() => import('./TyrePreview'))
const isDemo = import.meta.env.MODE === 'demo'

const euro = new Intl.NumberFormat('es-ES', { style: 'currency', currency: 'EUR', maximumFractionDigits: 2 })
const integer = new Intl.NumberFormat('es-ES')
const percent = new Intl.NumberFormat('es-ES', { style: 'percent', maximumFractionDigits: 1 })
const monthFormat = new Intl.DateTimeFormat('es-ES', { month: 'short', year: '2-digit', timeZone: 'UTC' })
const dateFormat = new Intl.DateTimeFormat('es-ES', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC' })
const money = (value) => value == null ? '—' : euro.format(value)
const pct = (value) => value == null ? '—' : percent.format(value)
const month = (value) => monthFormat.format(new Date(value + '-01T00:00:00Z')).replace('.', '')
const day = (value) => dateFormat.format(new Date(value + 'T00:00:00Z'))
const statuses = [
  { key: 'aceptada', label: 'Aceptadas', rowLabel: 'Aceptada', color: '#c24b2c' },
  { key: 'rechazada', label: 'Rechazadas', rowLabel: 'Rechazada', color: '#292521' },
  { key: 'perdida_por_alternativa_propia', label: 'Alternativa elegida', rowLabel: 'Alternativa elegida', color: '#e8b3a5' },
]
const sections = [
  { id: 'panel', label: 'Panel general', icon: LayoutGrid },
  { id: 'cotizar', label: 'Cotizador', icon: Calculator },
  { id: 'historial', label: 'Historial', icon: History },
]

async function request(path, options) {
  if (isDemo) {
    const { demoRequest } = await import('./demo')
    options?.signal?.throwIfAborted()
    return demoRequest(path, options)
  }
  const response = await fetch('/api' + path, options)
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = data?.detail
    throw new Error(typeof detail === 'string' ? detail
      : detail?.map((error) => error.msg.replace('Value error, ', '')).join(' ')
        || 'El servidor no ha podido atender la solicitud.')
  }
  return data
}

function App() {
  const getPage = () => sections.find(({ id }) => window.location.hash === '#' + id)?.id ?? 'panel'
  const [page, setPage] = useState(getPage)
  const [period, setPeriod] = useState('todo')
  const [dashboard, setDashboard] = useState(null)
  const [refresh, setRefresh] = useState(0)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [quote, setQuote] = useState(null)

  useEffect(() => {
    const onHashChange = () => {
      setPage(getPage())
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    request('/dashboard?periodo=' + period, { signal: controller.signal })
      .then(setDashboard)
      .catch((cause) => { if (!controller.signal.aborted) setError(cause.message) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [period, refresh])

  function reload() {
    setError('')
    setLoading(true)
    setRefresh((value) => value + 1)
  }

  return <div className="shell">
    <aside className="sidebar">
      <a className="brand" href="#panel" aria-label="Bolcase, panel general">
        <BolcaseLogo />
        <span className="brand-copy">
          <strong>BOLCASE<span>.</span></strong>
          <small>Cotizacion, <span>en un click</span></small>
        </span>
      </a>
      <nav aria-label="Navegación principal">
        {sections.map(({ id, label, icon: Icon }) =>
          <a key={id} href={'#' + id} className={page === id ? 'selected' : ''} aria-current={page === id ? 'page' : undefined}>
            <Icon size={19} />{label}
          </a>
        )}
      </nav>
      <div className="sidebar-footer"><Layers3 size={19} /><span><b>Comercial Bolcase</b><small>Neumáticos industriales</small></span></div>
    </aside>
    <div className="workspace">
      <header className="topbar">
        <span>Área comercial <span className="slash">/</span> <b>{sections.find(({ id }) => id === page).label}</b></span>
        <a className="button primary compact" href="#cotizar" onClick={() => setQuote(null)}><Plus size={19} /> Nueva cotización</a>
      </header>
      <main className="content">
        {isDemo && <p className="notice">Ofertas, indicadores y cotizaciones simulados. Las cotizaciones se guardan en este navegador.</p>}
        {error && <div className="notice" role="alert">{error} <button type="button" onClick={reload}>Reintentar</button></div>}
        {page === 'panel' && <Dashboard data={dashboard} period={period} setPeriod={(value) => {
          setLoading(true)
          setError('')
          setPeriod(value)
        }} loading={loading} />}
        {page === 'cotizar' && <QuotePage data={dashboard} quote={quote} showQuote={(item) => {
          setQuote(item)
          reload()
        }} />}
        {page === 'historial' && <HistoryPage data={dashboard} openQuote={(item) => {
          setQuote(item)
          window.location.hash = 'cotizar'
        }} />}
        <footer className="footer">© Comercial Bolcase</footer>
      </main>
    </div>
  </div>
}

function Dashboard({ data, period, setPeriod, loading }) {
  const kpis = data?.kpis
  const range = data?.meses?.length > 0
    ? month(data.meses[0].mes) + ' a ' + month(data.meses.at(-1).mes) : 'Histórico de ofertas'
  return <>
    <section className="hero">
      <div className="hero-inner">
        <div className="hero-label"><span /> NEUMÁTICOS INDUSTRIALES</div>
        <h1>Panel comercial</h1>
        <p>Consulta precios, márgenes y resultados de tus ofertas.</p>
        <a className="button hero-button" href="#cotizar"><Calculator size={18} /> Calcular una cotización</a>
      </div>
    </section>
    <div className="section-heading">
      <div><h2>Resumen de ofertas</h2><p>{loading ? 'Cargando histórico…' : range}</p></div>
      <label className="period"><CalendarDays size={16} /><select aria-label="Período del histórico" value={period}
        onChange={(event) => setPeriod(event.target.value)}>
        <option value="todo">Todo el histórico</option><option value="12m">Últimos 12 meses</option><option value="6m">Últimos 6 meses</option>
      </select><ChevronDown size={16} /></label>
    </div>
    <div className="metrics" aria-busy={loading}>
      <Metric icon={Layers3} label="Ofertas registradas" value={kpis ? integer.format(kpis.ofertas) : '—'} note="En el período seleccionado" />
      <Metric icon={Target} label="Tasa de aceptación" value={pct(kpis?.aceptacion)} note={data ? data.resultados.aceptada + ' ofertas aceptadas' : 'Ofertas aceptadas'} />
      <Metric icon={Euro} label="Precio medio" value={money(kpis?.pvp)} note="PVP medio por oferta" />
      <Metric icon={TrendingUp} label="Margen medio" value={pct(kpis?.margen)} note="Beneficio sobre PVP" />
    </div>
    <div className="chart-grid">
      <PriceChart data={data?.meses ?? []} />
      <OutcomeChart data={data} />
    </div>
    <div className="chart-grid bottom-charts">
      <MarketChart data={data?.mercado ?? []} />
      <VolumeChart data={data?.meses ?? []} />
    </div>
    <div className="card recent">
      <div className="chart-heading"><div><h2>Últimas ofertas</h2><p>Precios y resultados del histórico comercial</p></div>
        <a href="#historial" className="text-link">Ver historial <ArrowUpRight size={17} /></a>
      </div>
      <OfferTable rows={data?.ofertas.slice(0, 5) ?? []} />
    </div>
  </>
}

function Metric({ icon: Icon, label, value, note }) {
  return <article className="card metric">
    <div className="metric-head"><span className="icon-tile"><Icon size={19} /></span><span>{label}</span></div>
    <strong>{value}</strong><small>{note}</small>
  </article>
}

const axis = { stroke: '#756e67', fontSize: 12, tickLine: false, axisLine: false }
const chartMargin = { left: 3, right: 12, top: 8, bottom: 1 }
const tooltipStyle = { borderRadius: 10, border: '1px solid #e8e2db', boxShadow: '0 8px 24px #23160b15' }

function Legend({ items }) {
  return <div className="legend">{items.map(([label, color]) => <span key={label}><i style={{ background: color }} />{label}</span>)}</div>
}

function PriceChart({ data }) {
  return <section className="card chart-card">
    <div className="chart-heading"><div><h2>Evolución de precios</h2><p>Promedios mensuales por oferta</p></div><span className="icon-tile"><Activity size={19} /></span></div>
    <Legend items={ [['PVP medio', '#c24b2c'], ['Coste medio', '#7b7974']] } />
    {data.length ? <div className="chart" role="img" aria-label="Evolución mensual del precio de venta y del coste medio">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={chartMargin}>
          <defs><linearGradient id="price-fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#da7658" stopOpacity=".25" /><stop offset="100%" stopColor="#da7658" stopOpacity=".02" /></linearGradient></defs>
          <CartesianGrid vertical={false} stroke="#ebe6df" strokeDasharray="4 4" />
          <XAxis {...axis} dataKey="mes" tickFormatter={month} minTickGap={23} />
          <YAxis {...axis} width={49} tickFormatter={(value) => value >= 1000 ? value / 1000 + ' k€' : value + ' €'} />
          <Tooltip contentStyle={tooltipStyle} formatter={money} labelFormatter={month} />
          <Area dataKey="pvp" name="PVP medio" stroke="#c24b2c" fill="url(#price-fill)" strokeWidth={2.5} />
          <Area dataKey="coste" name="Coste medio" stroke="#7b7974" fill="none" strokeWidth={2} strokeDasharray="5 5" />
        </AreaChart>
      </ResponsiveContainer>
    </div> : <p className="empty-chart">Sin precios para este período</p>}
  </section>
}

function OutcomeChart({ data }) {
  const slices = statuses.map((item) => ({ ...item, value: data?.resultados[item.key] ?? 0 }))
  const total = data?.kpis.ofertas ?? 0
  return <section className="card chart-card outcome">
    <div className="chart-heading"><div><h2>Resultado de ofertas</h2><p>Distribución en el período</p></div></div>
    <div className="donut" role="img" aria-label={slices.map(({ label, value }) => label + ' ' + value).join(', ')}>
      {total > 0 && <ResponsiveContainer width="100%" height="100%">
        <PieChart><Pie data={slices.filter(({ value }) => value > 0)} dataKey="value" nameKey="label" innerRadius="69%" outerRadius="92%" paddingAngle={4} stroke="none" cornerRadius={4}>
          {slices.filter(({ value }) => value > 0).map(({ key, color }) => <Cell key={key} fill={color} />)}
        </Pie><Tooltip contentStyle={tooltipStyle} /></PieChart>
      </ResponsiveContainer>}
      <div className="donut-label"><strong>{integer.format(total)}</strong><span>ofertas</span></div>
    </div>
    <div className="outcome-legend">{slices.map(({ key, color, label, value }) => <div key={key}>
      <span><i style={{ background: color }} />{label}</span><b>{value}</b>
    </div>)}</div>
  </section>
}

function MarketChart({ data }) {
  return <section className="card chart-card">
    <div className="chart-heading"><div><h2>Indicadores de mercado</h2><p>IPC de España y precio del caucho natural</p></div></div>
    <Legend items={ [['IPC', '#292521'], ['Caucho · €/kg', '#c24b2c']] } />
    {data.length ? <div className="chart" role="img" aria-label="Evolución mensual de IPC y caucho natural">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={chartMargin}>
          <CartesianGrid vertical={false} stroke="#ebe6df" strokeDasharray="4 4" />
          <XAxis {...axis} dataKey="mes" tickFormatter={month} minTickGap={23} />
          <YAxis {...axis} yAxisId="ipc" width={34} domain={['auto', 'auto']} />
          <YAxis {...axis} yAxisId="rubber" orientation="right" width={39} domain={['auto', 'auto']} />
          <Tooltip contentStyle={tooltipStyle} labelFormatter={month} formatter={(value, name) =>
            name === 'IPC' ? integer.format(value) : integer.format(value) + ' €/kg'} />
          <Line yAxisId="ipc" dataKey="ipc" name="IPC" stroke="#292521" strokeWidth={2} dot={false} />
          <Line yAxisId="rubber" dataKey="caucho" name="Caucho" stroke="#c24b2c" strokeWidth={2} dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </div> : <p className="empty-chart">Sin datos de mercado</p>}
  </section>
}

function VolumeChart({ data }) {
  return <section className="card chart-card">
    <div className="chart-heading"><div><h2>Actividad mensual</h2><p>Número de ofertas históricas</p></div></div>
    {data.length ? <div className="chart volume" role="img" aria-label="Número de ofertas por mes">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={chartMargin}>
          <CartesianGrid vertical={false} stroke="#ebe6df" strokeDasharray="4 4" />
          <XAxis {...axis} dataKey="mes" tickFormatter={month} minTickGap={23} />
          <YAxis {...axis} width={30} allowDecimals={false} />
          <Tooltip contentStyle={tooltipStyle} labelFormatter={month} />
          <Area type="linear" dataKey="ofertas" name="Ofertas" stroke="#c24b2c" strokeWidth={2} fill="#f3d9d0" />
        </AreaChart>
      </ResponsiveContainer>
    </div> : <p className="empty-chart">Sin ofertas para este período</p>}
  </section>
}

function QuotePage({ data, quote, showQuote }) {
  const [form, setForm] = useState({ medida: '', marca: '', cliente: '', pcompra: '' })
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const options = data?.opciones
  const brands = relatedOptions('medida', form.medida, 'marca')
  const models = form.marca.trim() ? relatedOptions('marca', form.marca, 'medida') : options?.medida
  const fields = [
    ['marca', 'Marca', 'ITR', brands.length ? brands : options?.marca, 'quote-tyre-brand'],
    ['medida', 'Medida y modelo', 'Selecciona o escribe una medida', models, 'quote-tyre-model'],
    ['cliente', 'Cliente', 'CLIENTE 13', options?.cliente, 'quote-client-code'],
  ]

  function relatedOptions(field, value, relatedField) {
    const key = value.trim().toUpperCase()
    if (!key) return []
    const matches = (data?.historial ?? [])
      .filter((offer) => offer[field].trim().toUpperCase() === key)
      .map((offer) => offer[relatedField].trim())
    return [...new Set(matches)].sort((a, b) => a.localeCompare(b, 'es'))
  }

  async function submit(event) {
    event.preventDefault()
    setPending(true)
    setError('')
    try {
      const item = await request('/cotizaciones', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...form, pcompra: Number(form.pcompra) }),
      })
      showQuote(item)
    } catch (cause) {
      setError(cause.message)
    } finally {
      setPending(false)
    }
  }

  function update(name, value) {
    setForm((before) => {
      const next = { ...before, [name]: value }
      if (name === 'marca' && value.trim() && before.medida) {
        const matchingModels = relatedOptions('marca', value, 'medida')
        const selected = before.medida.trim().toUpperCase()
        if (matchingModels.length && !matchingModels.some((model) => model.toUpperCase() === selected)) {
          next.medida = ''
        }
      }
      if (name === 'medida') {
        const matchingBrands = relatedOptions('medida', value, 'marca')
        const selected = before.marca.trim().toUpperCase()
        if (matchingBrands.length === 1) {
          next.marca = matchingBrands[0]
        } else if (matchingBrands.length && !matchingBrands.some((brand) => brand.toUpperCase() === selected)) {
          next.marca = ''
        }
      }
      return next
    })
  }

  return <>
    <div className="page-title">
      <h1 className="title-with-icon"><span className="icon-tile" aria-hidden="true"><Calculator size={22} /></span>Cotizador</h1>
      <p>{isDemo ? 'Simula un precio de venta a partir del coste del proveedor.'
        : 'Calcula un precio de venta a partir del coste del proveedor y del historial comercial.'}</p></div>
    <div className="quote-grid">
      <form className="card form-card" onSubmit={submit} autoComplete="off">
        <h2>Datos de la oferta</h2>
        {fields.map(([name, label, placeholder, suggestions, inputName]) => <label key={name}>{label}
          <input required name={inputName} autoComplete="off" list={'options-' + name} placeholder={placeholder}
            value={form[name]} maxLength="120" onChange={(event) => update(name, event.target.value)} />
          <datalist id={'options-' + name}>{suggestions?.map((item) => <option value={item} key={item} />)}</datalist>
        </label>)}
        <label>Coste del proveedor (€)<input required type="number" min="0.01" max="1000000000" step="0.01"
          name="quote-supplier-cost" autoComplete="off" placeholder="1600,00" value={form.pcompra}
          onChange={(event) => update('pcompra', event.target.value)} /></label>
        {error && <p className="notice" role="alert">{error}</p>}
        <button type="submit" className="button primary" disabled={pending}><Calculator size={18} />{pending ? 'Calculando…' : 'Calcular cotización'}</button>
      </form>
      <div className="quote-details">
        <QuoteResult quote={quote} />
        <Suspense fallback={<section className="card tyre-card" role="status">Cargando vista 3D…</section>}>
          <TyrePreview value={form.medida || quote?.medida || ''} />
        </Suspense>
      </div>
    </div>
  </>
}

function QuoteResult({ quote }) {
  if (!quote) return <section className="card waiting-result" aria-live="polite">
    <span className="icon-tile"><Target size={25} /></span><h2>Resultado de la cotización</h2>
    <p>Completa el formulario para ver el precio recomendado, el margen y la probabilidad de aceptación.</p>
  </section>
  const { result } = quote
  const figures = [
    ['Coste del proveedor', money(quote.pcompra)],
    ['Primera estimación', money(result.PRIMERA_ESTIMACION)],
    ['Margen bruto', money(result.MARGEN_EUR)],
    ['Margen sobre PVP', pct(result.MARGEN_PCT_PVP)],
    ['Margen sobre coste', pct(result.MARGEN_PCT_COSTE)],
    ['Margen esperado', money(result.MARGEN_ESPERADO_EUR)],
    ['Precio óptimo esperado', money(result.PVP_OPTIMO_ESPERADO)],
    ['Aceptación al precio óptimo', pct(result.PROB_EN_OPTIMO)],
    ['Margen esperado al precio óptimo', money(result.MARGEN_ESPERADO_OPTIMO_EUR)],
  ]
  return <section className="card quote-result" aria-live="polite">
    <div className="result-banner">
      <span><CheckCircle2 size={17} /> Cotización guardada · {day(quote.fecha)}</span>
      <h2>{quote.medida} · {quote.marca}</h2><p>{quote.cliente}</p>
      <div className="result-headline"><div><small>PVP recomendado</small><strong>{money(result.SEGUNDA_ESTIMACION)}</strong></div>
        <div><small>Aceptación · {result.CLASE_PROBABILIDAD}</small><strong>{pct(result.PROB_ACEPTACION)}</strong></div></div>
    </div>
    <dl>{figures.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
    {result.ALERTA_CAUCHO && <p className="notice">{result.ALERTA_CAUCHO}</p>}
    {!isDemo && <div className="quote-actions">
      <a className="button primary" href={`/api/cotizaciones/${quote.id}/informe.pdf`} download>
        <Download size={18} /> Descargar informe PDF
      </a>
    </div>}
  </section>
}

function HistoryPage({ data, openQuote }) {
  const [tab, setTab] = useState('ofertas')
  const [search, setSearch] = useState('')
  const source = tab === 'ofertas' ? data?.historial : data?.cotizaciones
  const term = search.trim().toLocaleLowerCase('es-ES')
  const rows = (source ?? []).filter(({ medida, marca, cliente }) =>
    [medida, marca, cliente].join(' ').toLocaleLowerCase('es-ES').includes(term))
  return <>
    <div className="page-title"><span className="icon-tile"><History size={22} /></span><h1>Historial comercial</h1>
      <p>{isDemo ? 'Consulta las ofertas simuladas y los resultados de las cotizaciones guardadas.'
        : 'Consulta las ofertas importadas y los resultados de las cotizaciones guardadas.'}</p></div>
    <section className="card history-card">
      <div className="history-tools">
        <div className="segmented" aria-label="Tipo de registro">
          <button type="button" aria-pressed={tab === 'ofertas'} onClick={() => setTab('ofertas')}>
            {isDemo ? 'Ofertas simuladas' : 'Ofertas importadas'}
          </button>
          <button type="button" aria-pressed={tab === 'cotizaciones'} onClick={() => setTab('cotizaciones')}>Cotizaciones guardadas</button>
        </div>
        <label className="search"><Search size={18} /><input type="search" aria-label="Buscar por medida, marca o cliente" placeholder="Medida, marca o cliente" value={search} onChange={(event) => setSearch(event.target.value)} /></label>
      </div>
      <OfferTable rows={rows} quotes={tab === 'cotizaciones'} openQuote={openQuote} />
    </section>
  </>
}

function OfferTable({ rows, quotes, openQuote }) {
  if (!rows.length) return <p className="empty-table">No hay registros para mostrar.</p>
  return <div className="table-scroll"><table>
    <thead><tr>{['Fecha', 'Medida y modelo', 'Marca', 'Cliente', 'Coste', 'PVP', quotes ? 'Aceptación estimada' : 'Resultado']
      .map((label) => <th key={label} scope="col">{label}</th>)}{quotes && <th scope="col">Detalle</th>}</tr></thead>
    <tbody>{rows.map((row) => {
      const status = statuses.find(({ key }) => key === row.resultado)
      return <tr key={row.id}><td>{day(row.fecha)}</td><td><strong>{row.medida}</strong></td><td>{row.marca}</td>
        <td>{row.cliente}</td><td>{money(row.pcompra)}</td><td>{money(quotes ? row.result.SEGUNDA_ESTIMACION : row.pvp)}</td>
        <td>{quotes ? pct(row.result.PROB_ACEPTACION) : <span className={'status ' + row.resultado}>{status?.rowLabel ?? row.resultado}</span>}</td>
        {quotes && <td><button className="text-link" type="button" onClick={() => openQuote(row)}>Ver cálculo</button></td>}
      </tr>
    })}</tbody>
  </table></div>
}

createRoot(document.getElementById('root')).render(<App />)
