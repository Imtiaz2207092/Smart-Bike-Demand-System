import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  Bike,
  Check,
  CircleHelp,
  Clock3,
  Gauge,
  LayoutDashboard,
  MapPin,
  Menu,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  Truck,
  X,
} from 'lucide-react'
import {
  getModelComparison,
  getLiveStations,
  getStationInventoryForecast,
  getRedistributionRecommendations,
  getForecastRedistribution,
  getStationForecastRedistribution,
  getStationForecastQuality
} from './services/api'

const statusStyles = {
  shortage: 'status-shortage',
  balanced: 'status-balanced',
  surplus: 'status-surplus',
  no_data: 'status-no-data',
}

const statusLabels = {
  shortage: 'Shortage',
  balanced: 'Balanced',
  surplus: 'Surplus',
  no_data: 'Awaiting data',
}

const forecastStatusLabels = {
  insufficient_history: 'Building history',
  stale_data: 'Stale history',
  not_operational: 'Not operational',
  invalid_inventory: 'Invalid inventory',
  invalid_timestamp: 'Invalid timestamp',
}

const EMPTY_STATION_FORECASTS = []
const SIDEBAR_KEY = 'cycleflow.sidebarOpen'
const FORECAST_TIME_ZONE = 'Asia/Dhaka'

function getDhakaDateTimeInputValue(date = new Date()) {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: FORECAST_TIME_ZONE,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(date)
  const values = Object.fromEntries(
    parts.map(({ type, value }) => [type, value])
  )

  return `${values.year}-${values.month}-${values.day}T${values.hour}:${values.minute}`
}

function getInitialSidebarState() {
  try {
    const saved = localStorage.getItem(SIDEBAR_KEY)
    return saved === null ? true : saved === 'true'
  } catch {
    return true
  }
}

function getTransferNeed(station) {
  if (station.status !== 'shortage' || station.available_bikes === null) return 0
  const thresholdToBalance = Math.floor(station.capacity * 0.2) + 1
  return Math.max(0, thresholdToBalance - station.available_bikes)
}

function getTransferSurplus(station) {
  if (station.status !== 'surplus' || station.available_bikes === null) return 0
  const bikesToKeep = Math.ceil(station.capacity * 0.8) - 1
  return Math.max(0, station.available_bikes - bikesToKeep)
}

function StatCard({ title, value, detail, icon: Icon, tone }) {
  return (
    <article className="stat-card">
      <div className={`stat-icon ${tone}`}>
        <Icon size={19} strokeWidth={2} />
      </div>
      <p className="stat-label">{title}</p>
      <div className="stat-value">{value}</div>
      <p className="stat-detail">{detail}</p>
    </article>
  )
}

function SectionHeading({ eyebrow, title, detail, action }) {
  return (
    <div className="section-heading">
      <div>
        <p className="eyebrow">{eyebrow}</p>
        <h2>{title}</h2>
        {detail && <p className="section-detail">{detail}</p>}
      </div>
      {action}
    </div>
  )
}

function StatusBadge({ status }) {
  return (
    <span className={`status-badge ${statusStyles[status] || statusStyles.no_data}`}>
      <span className="status-dot" />
      {statusLabels[status] || status}
    </span>
  )
}

function formatMetric(value, digits) {
  if (value === null || value === undefined || value === '') return '—'
  const numericValue = Number(value)
  return Number.isFinite(numericValue) ? numericValue.toFixed(digits) : '—'
}

function formatRatio(value) {
  if (value === null || value === undefined) return '—'
  const numericValue = Number(value)
  return Number.isFinite(numericValue) ? `${(numericValue * 100).toFixed(1)}%` : '—'
}

function StationCard({ station, forecast, forecastLoading, forecastError }) {
  const hasSnapshot = station.available_bikes !== null
  const percentage = hasSnapshot ? Number(station.bike_percentage) : null
  const need = getTransferNeed(station)
  const surplus = getTransferSurplus(station)
  const hasForecast = forecast?.forecast_status === 'forecasted'
  const recommendation = {
    shortage: need > 0
      ? `Dispatch ${need} ${need === 1 ? 'bike' : 'bikes'} to move above the 20% threshold.`
      : 'Dispatch a bike to move above the shortage threshold.',
    surplus: surplus > 0
      ? `Stage up to ${surplus} ${surplus === 1 ? 'bike' : 'bikes'} for redistribution.`
      : 'Review inventory for a potential transfer.',
    balanced: 'No transfer needed. Continue routine monitoring.',
    no_data: 'Verify station telemetry before planning a dispatch.',
  }[station.status] || 'Review the station status.'

  return (
    <article className={`station-card station-card-${station.status}`}>
      <div className="station-card-top">
        <div className="station-identity">
          <span className="station-pin"><MapPin size={16} /></span>
          <div className="station-names">
            <h3 title={station.station_name}>{station.station_name}</h3>
            <span>{station.station_id}</span>
          </div>
        </div>
        <StatusBadge status={station.status} />
      </div>

      <div className="bike-count-row">
        <div>
          <span className="data-caption">Bikes available</span>
          <p className="bike-count">
            {station.available_bikes ?? '—'}
            <span> / {station.capacity}</span>
          </p>
        </div>
        <div className="occupancy-value">
          <span className="data-caption">Occupancy</span>
          <strong>{hasSnapshot ? `${percentage}%` : '—'}</strong>
        </div>
      </div>

      <div className="station-meta">
        <span><Bike size={14} /> E-bikes <strong>{station.available_e_bikes ?? '—'}</strong></span>
        <span><Bike size={14} /> Mechanical <strong>{station.available_mechanical_bikes ?? '—'}</strong></span>
      </div>

      <div
        className="occupancy-track"
        role="progressbar"
        aria-label={`${station.station_name} occupancy`}
        aria-valuemin="0"
        aria-valuemax="100"
        aria-valuenow={hasSnapshot ? Math.min(percentage, 100) : 0}
      >
        <span
          className={`occupancy-fill fill-${station.status}`}
          style={{ width: `${hasSnapshot ? Math.min(Math.max(percentage, 0), 100) : 0}%` }}
        />
      </div>

      <div className="station-meta">
        <span><Bike size={14} /> Capacity <strong>{station.capacity ?? '—'}</strong></span>
        <span><Activity size={14} /> Docks <strong>{station.available_docks ?? '—'}</strong></span>
      </div>
      <div className="station-meta">
        <span><Gauge size={14} /> Source <strong>{station.source === 'capital_bikeshare_gbfs' ? 'Official GBFS' : station.source || 'Local'}</strong></span>
        <span><Clock3 size={14} /> Status <strong>{station.station_status || station.status || 'unknown'}</strong></span>
      </div>

      <div className="station-forecast-panel">
        <div className="station-forecast-heading">
          <span>ONE-HOUR OUTLOOK</span>
          {hasForecast ? (
            <StatusBadge status={forecast.projected_status} />
          ) : (
            <span className="station-forecast-state">
              {forecastError
                ? 'Unavailable'
                : forecastLoading
                  ? 'Loading'
                  : forecastStatusLabels[forecast?.forecast_status] || 'No forecast'}
            </span>
          )}
        </div>
        {hasForecast ? (
          <>
            <div className="station-forecast-values">
              <strong>
                {forecast.projected_available_bikes} / {forecast.capacity ?? station.capacity} bikes
              </strong>
              <span>
                {forecast.predicted_net_change > 0 ? '+' : ''}
                {forecast.predicted_net_change} projected
              </span>
            </div>
            <small className="station-forecast-method">
              TREND BASELINE
            </small>
          </>
        ) : (
          <p>
            {forecastError
              ? 'The station forecast could not be loaded.'
              : forecastLoading
                ? 'Checking recent station history…'
                : 'More fresh history is needed for a one-hour estimate.'}
          </p>
        )}
      </div>

      <div className={`station-recommendation recommendation-${station.status}`}>
        <span className="recommendation-icon">
          {station.status === 'shortage'
            ? <ArrowDownRight size={16} />
            : station.status === 'surplus'
              ? <ArrowUpRight size={16} />
              : station.status === 'balanced'
                ? <Check size={16} />
                : <CircleHelp size={16} />}
        </span>
        <p>{recommendation}</p>
      </div>
    </article>
  )
}

function NavLink({ href, icon: Icon, children, active, onClick }) {
  return (
    <a
      href={href}
      className={`nav-link${active ? ' nav-link-active' : ''}`}
      aria-current={active ? 'location' : undefined}
      onClick={onClick}
    >
      <Icon size={18} strokeWidth={1.8} />
      {children}
    </a>
  )
}

function App() {
  const [stations, setStations] = useState([])
  const [models, setModels] = useState([])
  const [stationForecast, setStationForecast] = useState(null)
  const [loading, setLoading] = useState(true)
  const [modelsLoading, setModelsLoading] = useState(true)
  const [stationForecastLoading, setStationForecastLoading] = useState(true)
  const [error, setError] = useState('')
  const [modelError, setModelError] = useState('')
  const [stationForecastError, setStationForecastError] = useState('')
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('all')
  const [lastUpdated, setLastUpdated] = useState(null)
  const [liveStatus, setLiveStatus] = useState({
    fetch_status: 'unknown',
    stale: true,
    last_successful_fetch: null,
  })
  const [sidebarOpen, setSidebarOpen] = useState(getInitialSidebarState)
  const [activeSection, setActiveSection] = useState('overview')
  const [redistributionData, setRedistributionData] = useState(null)
  const [redistributionLoading, setRedistributionLoading] = useState(true)
  const [redistributionError, setRedistributionError] = useState('')
  const [redistributionSearch, setRedistributionSearch] = useState('')
  const [forecastMinDateTime, setForecastMinDateTime] = useState(
    () => getDhakaDateTimeInputValue()
  )
  const [forecastDateTimeEdited, setForecastDateTimeEdited] = useState(false)
  const [forecastInput, setForecastInput] = useState(() => ({
    datetime: getDhakaDateTimeInputValue(new Date(Date.now() + 5 * 60 * 1000)),
    season: 4,
    holiday: 0,
    workingday: 1,
    weather: 1,
    temp: 20.5,
    atemp: 24.2,
    humidity: 60,
    windspeed: 10,
  }))

  const [forecastRedistribution, setForecastRedistribution] = useState(null)
  const [forecastRedistributionLoading, setForecastRedistributionLoading] = useState(false)
  const [forecastRedistributionError, setForecastRedistributionError] = useState('')
  const [stationForecastPlan, setStationForecastPlan] = useState(null)
  const [stationForecastPlanLoading, setStationForecastPlanLoading] = useState(false)
  const [stationForecastPlanError, setStationForecastPlanError] = useState('')
  const [stationForecastQuality, setStationForecastQuality] = useState(null)
  const [stationForecastQualityLoading, setStationForecastQualityLoading] = useState(false)
  const [stationForecastQualityError, setStationForecastQualityError] = useState('')

  useEffect(() => {
    const refreshMinimumDateTime = () => {
      const now = new Date()
      setForecastMinDateTime(getDhakaDateTimeInputValue(now))
      if (!forecastDateTimeEdited) {
        setForecastInput((previous) => ({
          ...previous,
          datetime: getDhakaDateTimeInputValue(
            new Date(now.getTime() + 5 * 60 * 1000)
          ),
        }))
      }
    }
    const intervalId = window.setInterval(refreshMinimumDateTime, 30000)

    return () => window.clearInterval(intervalId)
  }, [forecastDateTimeEdited])

  useEffect(() => {
    const sectionIds = ['overview', 'forecast', 'stations', 'redistribution', 'model-comparison']
    const updateActiveSection = () => {
      const scrollPosition = window.scrollY + 120
      let currentSection = sectionIds[0]

      for (const sectionId of sectionIds) {
        const section = document.getElementById(sectionId)
        const sectionTop = section
          ? section.getBoundingClientRect().top + window.scrollY
          : Number.POSITIVE_INFINITY
        if (sectionTop <= scrollPosition) {
          currentSection = sectionId
        }
      }

      setActiveSection(currentSection)
    }

    window.addEventListener('scroll', updateActiveSection, { passive: true })
    updateActiveSection()
    return () => window.removeEventListener('scroll', updateActiveSection)
  }, [])

  const toggleSidebar = useCallback(() => {
    setSidebarOpen((open) => {
      const next = !open
      try {
        localStorage.setItem(SIDEBAR_KEY, String(next))
      } catch {
        // Storage may be unavailable in private browsing.
      }
      return next
    })
  }, [])

  const loadStations = useCallback(async () => {
    try {
      const payload = await getLiveStations()
      const liveStations = Array.isArray(payload?.stations) ? payload.stations : []
      setStations(liveStations)
      setError(payload?.fetch_status === 'error' ? 'The latest live feed is currently unavailable.' : '')
      setLiveStatus({
        fetch_status: payload?.fetch_status || 'unknown',
        stale: Boolean(payload?.stale),
        last_successful_fetch: payload?.last_successful_fetch || null,
      })
      setLastUpdated(payload?.last_successful_fetch ? new Date(payload.last_successful_fetch) : new Date())
    } catch (err) {
      setStations([])
      setError(err.message || 'Could not connect to the backend.')
      setLiveStatus({ fetch_status: 'error', stale: true, last_successful_fetch: null })
    } finally {
      setLoading(false)
    }
  }, [])

  const loadModels = useCallback(async () => {
    try {
      const data = await getModelComparison()
      if (!Array.isArray(data)) throw new Error('The model report returned an unexpected response.')
      setModels(data)
      setModelError('')
    } catch (err) {
      setModelError(err.message || 'Could not load the model comparison report.')
    } finally {
      setModelsLoading(false)
    }
  }, [])

  const loadStationForecast = useCallback(async () => {
    setStationForecastLoading(true)
    try {
      const forecast = await getStationInventoryForecast()
      setStationForecast(forecast)
      setStationForecastError('')
    } catch (err) {
      setStationForecast(null)
      setStationForecastError(
        err.message || 'Could not load station inventory forecasts.'
      )
    } finally {
      setStationForecastLoading(false)
    }
  }, [])

  const loadRedistribution = useCallback(async () => {
    try {
      const data = await getRedistributionRecommendations()
      setRedistributionData(data)
      setRedistributionError('')
    } catch (err) {
      setRedistributionError(
        err.message || 'Could not load redistribution recommendations.'
      )
    } finally {
     setRedistributionLoading(false)
   }
  }, [])

  const handleForecastRedistribution = async (event) => {
  event.preventDefault()

  setForecastRedistributionLoading(true)
  setForecastRedistributionError('')

  try {
    const payload = {
      ...forecastInput,
      season: Number(forecastInput.season),
      holiday: Number(forecastInput.holiday),
      workingday: Number(forecastInput.workingday),
      weather: Number(forecastInput.weather),
      temp: Number(forecastInput.temp),
      atemp: Number(forecastInput.atemp),
      humidity: Number(forecastInput.humidity),
      windspeed: Number(forecastInput.windspeed),
    }

    const result = await getForecastRedistribution(payload)
    setForecastRedistribution(result)
  } catch (err) {
    setForecastRedistributionError(
      err.message || 'Could not generate forecast-informed recommendations.'
    )
    setForecastRedistribution(null)
  } finally {
    setForecastRedistributionLoading(false)
  }
}

  const handleStationForecastPlan = async () => {
    setStationForecastPlanLoading(true)
    setStationForecastPlanError('')

    try {
      const result = await getStationForecastRedistribution()
      setStationForecastPlan(result)
    } catch (err) {
      setStationForecastPlan(null)
      setStationForecastPlanError(
        err.message || 'Could not generate the station forecast transfer plan.'
      )
    } finally {
      setStationForecastPlanLoading(false)
    }
  }

  const handleRunStationForecastQuality = async () => {
    setStationForecastQualityLoading(true)
    setStationForecastQualityError('')

    try {
      const result = await getStationForecastQuality()
      setStationForecastQuality(result)
    } catch (err) {
      setStationForecastQuality(null)
      setStationForecastQualityError(
        err.message || 'Could not evaluate station forecast quality.'
      )
    } finally {
      setStationForecastQualityLoading(false)
    }
  }

  useEffect(() => {
    const initialLoad = window.setTimeout(() => {
      loadStations()
      loadModels()
      loadRedistribution()
      loadStationForecast()
    }, 0)
    const interval = window.setInterval(() => {
      setLoading(true)
      loadStations()
      loadStationForecast()
    }, 60_000)
    return () => {
      window.clearTimeout(initialLoad)
      window.clearInterval(interval)
    }
  }, [loadModels, loadRedistribution, loadStationForecast, loadStations])

  const knownStations = useMemo(
    () => stations.filter((station) => station.available_bikes !== null),
    [stations],
  )
  const totalBikes = knownStations.reduce(
    (sum, station) => sum + (Number(station.available_bikes) || 0),
    0,
  )
  const shortageCount = stations.filter((station) => station.status === 'shortage').length
  const balancedCount = stations.filter((station) => station.status === 'balanced').length
  const surplusCount = stations.filter((station) => station.status === 'surplus').length
  const forecastStations = stationForecast?.stations ?? EMPTY_STATION_FORECASTS
  const forecastableStations = forecastStations.filter(
    (station) => station.forecast_status === 'forecasted',
  )
  const forecastShortageCount = forecastableStations.filter(
    (station) => station.projected_status === 'shortage',
  ).length
  const forecastSurplusCount = forecastableStations.filter(
    (station) => station.projected_status === 'surplus',
  ).length
  const stationForecastById = useMemo(
    () => new Map(forecastStations.map((station) => [station.station_id, station])),
    [forecastStations],
  )
  const averageOccupancy = knownStations.length
    ? Math.round(knownStations.reduce(
      (sum, station) => sum + (Number(station.bike_percentage) || 0),
      0,
    ) / knownStations.length)
    : 0

  const filteredStations = useMemo(() => {
    const query = search.trim().toLowerCase()
    return stations.filter((station) => {
      const matchesSearch = !query
        || station.station_name.toLowerCase().includes(query)
        || station.station_id.toLowerCase().includes(query)
      return matchesSearch && (filter === 'all' || station.status === filter)
    })
  }, [filter, search, stations])

  const redistributionPlan = useMemo(
    () => redistributionData?.recommendations ?? [],
    [redistributionData],
  )
  const filteredRedistributionPlan = useMemo(() => {
    const query = redistributionSearch.trim().toLowerCase()
    if (!query) return redistributionPlan
    return redistributionPlan.filter((flow) => (
      String(flow.to_station_name ?? '').toLowerCase().includes(query)
      || String(flow.to_station_id ?? '').toLowerCase().includes(query)
    ))
  }, [redistributionPlan, redistributionSearch])
  const totalBikesToTransfer = redistributionData?.total_bikes_to_transfer ?? 0

  const bestModel = models.reduce((best, model) => (
    !best || Number(model.RMSE) < Number(best.RMSE) ? model : best
  ), null)
  const pulseStations = [...knownStations]
    .sort((a, b) => Number(b.bike_percentage) - Number(a.bike_percentage))
    .slice(0, 6)

  return (
    <div className="app-shell">
      <div
        aria-hidden="true"
        className={`sidebar-backdrop${sidebarOpen ? ' backdrop-visible' : ''}`}
      />

      <aside className={`sidebar${sidebarOpen ? ' sidebar-open' : ''}`} aria-label="Main navigation">
        <div className="brand">
          <a
            className="brand-main"
            href="#overview"
            onClick={() => setActiveSection('overview')}
          >
            <span className="brand-mark"><Bike size={23} strokeWidth={2.1} /></span>
            <span className="brand-copy">
              <strong>CycleFlow</strong>
              <small>URBAN MOBILITY INTELLIGENCE</small>
            </span>
          </a>
          <button
            className="sidebar-close"
            onClick={toggleSidebar}
            aria-label="Toggle navigation"
          >
            <X size={18} />
          </button>
        </div>

        <div className="workspace-label">CONTROL CENTER</div>
        <nav className="primary-nav">
          <NavLink
            href="#overview"
            icon={LayoutDashboard}
            active={activeSection === 'overview'}
            onClick={() => setActiveSection('overview')}
          >
            Overview
          </NavLink>
          <NavLink
            href="#forecast"
            icon={Activity}
            active={activeSection === 'forecast'}
            onClick={() => setActiveSection('forecast')}
          >
            Forecast &amp; models
          </NavLink>
          <NavLink
            href="#stations"
            icon={MapPin}
            active={activeSection === 'stations'}
            onClick={() => setActiveSection('stations')}
          >
            Station network
          </NavLink>
          <NavLink
            href="#redistribution"
            icon={Truck}
            active={activeSection === 'redistribution'}
            onClick={() => setActiveSection('redistribution')}
          >
            Redistribution
          </NavLink>
          <NavLink
            href="#model-comparison"
            icon={Sparkles}
            active={activeSection === 'model-comparison'}
            onClick={() => setActiveSection('model-comparison')}
          >
            Model comparison
          </NavLink>
        </nav>

        <div className="sidebar-bottom">
          <div className={`sidebar-health${error ? ' health-error' : ''}`}>
            <span className="health-icon"><ShieldCheck size={18} /></span>
            <div>
              <strong>{error ? 'Connection issue' : 'System monitoring'}</strong>
              <span>{error ? 'API needs attention' : 'Station API connected'}</span>
            </div>
            <span className="health-indicator" />
          </div>
          <p className="sidebar-footnote">SMART BIKE DEMAND SYSTEM <span>·</span> LIVE OPERATIONS</p>
        </div>
      </aside>

      <main className={`main-content${sidebarOpen ? ' main-content-shifted' : ''}`}>
        <header className="topbar">
          <div className="topbar-left">
            <button
              className="icon-button menu-button"
              onClick={toggleSidebar}
              aria-label={sidebarOpen ? 'Hide navigation' : 'Show navigation'}
              aria-expanded={sidebarOpen}
            >
              <Menu size={19} />
            </button>
            <div className="breadcrumbs"><span>Operations</span><span className="breadcrumb-slash">/</span> Fleet overview</div>
          </div>
          <div className="topbar-right">
            <span className={`connection-pill${error || liveStatus.stale ? ' connection-error' : ''}`}>
              <span className="live-dot" />
              {error ? 'API attention' : liveStatus.stale ? 'Stale snapshot' : 'Live system'}
            </span>
            <span className="topbar-divider" />
            <div className="operator">
              <span className="operator-avatar">FO</span>
              <span><strong>Fleet operator</strong><small>Operations</small></span>
            </div>
          </div>
        </header>

        <div className="dashboard-content">
          <section id="overview" className="welcome-row">
            <div>
              <p className="eyebrow">CITY MOBILITY · OPERATIONS CENTER</p>
              <h1>Your Fleet, <span>in Motion.</span></h1>
              <p className="welcome-description">
                A real-time view of station health, bike availability and where your team can make a difference.
              </p>
            </div>
            <div className="refresh-block">
              <span className="updated-label">
                <Clock3 size={14} />
                {lastUpdated
                  ? `Updated ${lastUpdated.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`
                  : loading ? 'Connecting to station network' : 'Waiting for station data'}
                {liveStatus.stale && !error ? ' · stale snapshot' : ''}
              </span>
              <button
                className="refresh-button"
                onClick={() => {
                  setLoading(true)
                  loadStations()
                }}
                disabled={loading}
              >
                <RefreshCw size={15} className={loading ? 'spin' : ''} />
                Refresh network
              </button>
            </div>
          </section>

          {error && (
            <div className="error-banner" role="alert">
              <AlertTriangle size={18} />
              <span>{error}. Check that FastAPI is running on port 8000.</span>
              <button
                onClick={() => {
                  setLoading(true)
                  loadStations()
                }}
              >
                Retry connection
              </button>
            </div>
          )}

          <section className="stats-grid" aria-label="Fleet summary">
            <StatCard
              title="Total stations"
              value={loading && stations.length === 0 ? '—' : stations.length}
              detail={`${knownStations.length} reporting live snapshots`}
              icon={MapPin}
              tone="tone-blue"
            />
            <StatCard
              title="Balanced"
              value={balancedCount}
              detail="Within operating range"
              icon={Check}
              tone="tone-green"
            />
            <StatCard
              title="Shortage"
              value={shortageCount}
              detail="Stations below 20% capacity"
              icon={ArrowDownRight}
              tone="tone-red"
            />
            <StatCard
              title="Surplus"
              value={surplusCount}
              detail="Stations above 80% capacity"
              icon={ArrowUpRight}
              tone="tone-amber"
            />
            <StatCard
              title="System health"
              value={error ? 'Attention' : lastUpdated ? 'Online' : loading ? 'Checking' : 'Offline'}
              detail={error ? 'Station API unavailable' : 'Station API connection'}
              icon={Gauge}
              tone={error ? 'tone-red' : 'tone-green'}
            />
          </section>

          <section className="network-ribbon" aria-label="Fleet snapshot">
            <div className="ribbon-copy">
              <span className="ribbon-icon"><Bike size={19} /></span>
              <span><strong>{totalBikes.toLocaleString()}</strong><small>bikes available across reporting stations</small></span>
            </div>
            <div className="ribbon-divider" />
            <div className="ribbon-copy">
              <span className="ribbon-icon ribbon-icon-light"><Activity size={18} /></span>
              <span><strong>{knownStations.length ? `${averageOccupancy}%` : '—'}</strong><small>average station occupancy</small></span>
            </div>
            <span className="snapshot-note"><span className="live-dot" /> Snapshot-based monitoring · auto-refreshes every 60 seconds</span>
          </section>

          <section id="forecast" className="forecast-section">
            <SectionHeading
              eyebrow="DEMAND PLANNING"
              title="Forecast & Model Insights"
              detail="Review network capacity trends and compare the demand models behind future planning."
            />
            <div className="analytics-grid" aria-label="Network analytics">
            <article className="panel pulse-panel">
              <SectionHeading
                eyebrow="LIVE NETWORK"
                title="Capacity Pulse"
                detail="Station occupancy from the latest available snapshot."
                action={<span className="panel-count">{knownStations.length} reporting</span>}
              />
              {pulseStations.length > 0 ? (
                <div className="pulse-list">
                  {pulseStations.map((station) => (
                    <div className="pulse-row" key={station.station_id}>
                      <span className="pulse-name" title={station.station_name}>{station.station_name}</span>
                      <span className="pulse-track"><span
                        className={`pulse-fill fill-${station.status}`}
                        style={{ width: `${Math.min(Math.max(Number(station.bike_percentage) || 0, 0), 100)}%` }}
                      /></span>
                      <strong className="pulse-value">{station.bike_percentage}%</strong>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="empty-inline">{loading ? 'Loading station snapshots…' : 'No station snapshots are available yet.'}</div>
              )}
              {knownStations.length > pulseStations.length && (
                <p className="panel-footnote">Showing highest-occupancy stations · all stations are listed below.</p>
              )}
              <div className="capacity-legend">
                <span><i className="legend-dot legend-low" /> Low &lt;20%</span>
                <span><i className="legend-dot legend-balanced" /> Balanced</span>
                <span><i className="legend-dot legend-high" /> High &gt;80%</span>
              </div>
            </article>

            <article className="panel intelligence-panel">
              <div className="intelligence-top">
                <span className="intelligence-icon"><Sparkles size={18} /></span>
                <span className="intelligence-label">FORECAST INTELLIGENCE</span>
                <span className="evaluation-tag">MODEL EVALUATION</span>
              </div>
              {modelsLoading ? (
                <div className="intelligence-main"><strong>Loading model report…</strong></div>
              ) : modelError ? (
                <div className="intelligence-main">
                  <strong>Model report unavailable</strong>
                  <p>{modelError}</p>
                </div>
              ) : bestModel ? (
                <>
                  <div className="intelligence-main">
                    <span>Best model by lowest RMSE</span>
                    <strong>{bestModel.Model}</strong>
                    <p>Evaluation R² <b>{Number(bestModel.R2_Score).toFixed(4)}</b> · MAPE <b>{Number(bestModel['MAPE (%)']).toFixed(2)}%</b></p>
                  </div>
                  <div className="intelligence-metrics">
                    <div><span>MAE</span><strong>{Number(bestModel.MAE).toFixed(2)}</strong></div>
                    <div><span>MSE (bikes²)</span><strong>{formatMetric(bestModel.MSE, 2)}</strong></div>
                    <div><span>RMSE</span><strong>{Number(bestModel.RMSE).toFixed(2)}</strong></div>
                    <div><span>R² score</span><strong>{Number(bestModel.R2_Score).toFixed(4)}</strong></div>
                  </div>
                </>
              ) : (
                <div className="intelligence-main"><strong>No evaluation results available</strong></div>
              )}
              <p className="intelligence-note">
                Metrics evaluate the system-wide demand model; the one-hour station outlook uses a separate inventory trend.
              </p>
            </article>
            </div>
            <article className="panel forecast-quality-panel">
              <SectionHeading
                eyebrow="FORECAST QUALITY"
                title="One-hour backtest"
                detail="Compare past trend projections with later station observations."
                action={
                  <button
                    type="button"
                    className="refresh-button"
                    onClick={handleRunStationForecastQuality}
                    disabled={stationForecastQualityLoading}
                  >
                    {stationForecastQualityLoading ? 'Evaluating…' : 'Run backtest'}
                    {!stationForecastQualityLoading && <RefreshCw size={14} />}
                  </button>
                }
              />

              {stationForecastQualityError && (
                <div className="error-banner" role="alert">
                  {stationForecastQualityError}
                </div>
              )}

              {!stationForecastQuality && !stationForecastQualityLoading && !stationForecastQualityError && (
                <div className="forecast-no-transfers">
                  <strong>Backtest not run yet</strong>
                  <p>This evaluates the trend baseline against historical outcomes; it does not train a model.</p>
                </div>
              )}

              {stationForecastQualityLoading && (
                <div className="empty-inline" role="status">Evaluating saved station history…</div>
              )}

              {stationForecastQuality?.status === 'insufficient_history' && !stationForecastQualityLoading && (
                <div className="forecast-no-transfers" role="status">
                  <strong>Not enough history for a backtest</strong>
                  <p>{stationForecastQuality.message}</p>
                  <small>
                    {stationForecastQuality.history_span_hours} hours collected ·
                    {' '}{stationForecastQuality.sample_count} complete evaluation samples
                  </small>
                </div>
              )}

              {stationForecastQuality?.metrics && !stationForecastQualityLoading && (
                <div className="forecast-quality-results">
                  <div className={`forecast-quality-state quality-state-${stationForecastQuality.status}`}>
                    <strong>
                      {stationForecastQuality.status === 'reviewable' ? 'Ready for review' : 'Preliminary'}
                    </strong>
                    <span>
                      {stationForecastQuality.sample_count} hourly samples across {stationForecastQuality.station_count} stations
                      · {stationForecastQuality.history_span_hours} hours of history
                    </span>
                    <small>{stationForecastQuality.message}</small>
                  </div>

                  <div className="forecast-quality-metrics">
                    <div className="forecast-metric">
                      <span>Trend baseline MAE</span>
                      <strong>{formatMetric(stationForecastQuality.metrics.trend_mae_bikes, 2)}</strong>
                      <small>Bikes per station</small>
                    </div>
                    <div className="forecast-metric">
                      <span>No-change MAE</span>
                      <strong>{formatMetric(stationForecastQuality.metrics.persistence_mae_bikes, 2)}</strong>
                      <small>Persistence comparison</small>
                    </div>
                    <div className="forecast-metric">
                      <span>MAE improvement</span>
                      <strong>
                        {stationForecastQuality.metrics.trend_mae_improvement_percent == null
                          ? '—'
                          : `${formatMetric(stationForecastQuality.metrics.trend_mae_improvement_percent, 1)}%`}
                      </strong>
                      <small>Over no-change baseline</small>
                    </div>
                    <div className="forecast-metric">
                      <span>Status accuracy</span>
                      <strong>{formatRatio(stationForecastQuality.metrics.status_accuracy)}</strong>
                      <small>Shortage / balanced / surplus</small>
                    </div>
                  </div>

                  <div className="forecast-quality-classes">
                    {['shortage', 'surplus'].map((status) => (
                      <div key={status}>
                        <strong>{status === 'shortage' ? 'Shortage detection' : 'Surplus detection'}</strong>
                        <span>Precision {formatRatio(stationForecastQuality.metrics[status].precision)}</span>
                        <span>Recall {formatRatio(stationForecastQuality.metrics[status].recall)}</span>
                        <span>F1 {formatRatio(stationForecastQuality.metrics[status].f1)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <p className="forecast-disclaimer">
                Reviewable means the sample and history minimums were reached; it is not a guarantee of future accuracy.
              </p>
            </article>
          </section>

          <section id="stations" className="stations-section">
            <SectionHeading
              eyebrow="THE CITY NETWORK"
              title="Station Overview"
              detail="Live inventory and a one-hour shortage or surplus outlook when history is available."
              action={
                <div className="station-controls">
                  <label className="search-control">
                    <Search size={16} />
                    <input
                      value={search}
                      onChange={(event) => setSearch(event.target.value)}
                      placeholder="Search stations"
                      aria-label="Search stations"
                    />
                  </label>
                  <select
                    value={filter}
                    onChange={(event) => setFilter(event.target.value)}
                    aria-label="Filter stations by status"
                  >
                    <option value="all">All statuses</option>
                    <option value="shortage">Shortage</option>
                    <option value="balanced">Balanced</option>
                    <option value="surplus">Surplus</option>
                    <option value="no_data">Awaiting data</option>
                  </select>
                </div>
              }
            />

            <div className="station-forecast-summary" role={stationForecastError ? 'alert' : 'status'}>
              <div>
                <strong>One-hour station outlook</strong>
                <span>One-hour projection from recent station inventory trend</span>
              </div>
              {stationForecastError ? (
                <p>{stationForecastError}</p>
              ) : stationForecastLoading ? (
                <span className="station-forecast-summary-state">Loading forecast…</span>
              ) : stationForecast?.status === 'insufficient_history' ? (
                <span className="station-forecast-summary-state">
                  Collecting history — no stations are forecastable yet
                </span>
              ) : (
                <div className="station-forecast-summary-counts">
                  <span><b>{forecastableStations.length}</b> forecastable</span>
                  <span><b>{forecastShortageCount}</b> projected shortage</span>
                  <span><b>{forecastSurplusCount}</b> projected surplus</span>
                </div>
              )}
              {stationForecast?.forecast_for && !stationForecastLoading && (
                <small>
                  Forecast for {new Date(stationForecast.forecast_for).toLocaleTimeString([], {
                    hour: '2-digit',
                    minute: '2-digit',
                  })}
                </small>
              )}
            </div>

            {loading && stations.length === 0 ? (
              <div className="station-empty"><RefreshCw size={19} className="spin" /> Connecting to the station network…</div>
            ) : error && stations.length === 0 ? (
              <div className="station-empty">Station data is unavailable. Retry the API connection above.</div>
            ) : filteredStations.length > 0 ? (
              <div className="station-grid">
                {filteredStations.map((station) => (
                <StationCard
                  key={station.station_id}
                  station={station}
                  forecast={stationForecastById.get(station.station_id)}
                  forecastLoading={stationForecastLoading}
                  forecastError={stationForecastError}
                />
                ))}
              </div>
            ) : (
              <div className="station-empty">No stations match your search or selected status.</div>
            )}
            <div className="station-list-footer">
              <span>Showing <strong>{filteredStations.length}</strong> of <strong>{stations.length}</strong> stations</span>
              <span>Each station card reflects its latest backend snapshot.</span>
            </div>
          </section>

          <section id="redistribution" className="redistribution-section">
            <SectionHeading
              eyebrow="FIELD OPERATIONS"
              title="Redistribution Desk"
              detail="Threshold-based transfer suggestions using the current station snapshot."
            />
            <article className="panel forecast-redistribution-panel station-forecast-plan-panel">
              <SectionHeading
                eyebrow="ONE-HOUR STATION OUTLOOK"
                title="Forecast-Based Rebalancing"
                detail="Plan nearby transfers using projected station inventories."
                action={<span className="forecast-panel-badge"><Truck size={13} /> Advisory plan</span>}
              />
              <div className="station-forecast-plan-toolbar">
                <p>
                  Uses the recent inventory-trend baseline. Suggestions do not move bikes automatically.
                </p>
                <button
                  type="button"
                  className="refresh-button"
                  onClick={handleStationForecastPlan}
                  disabled={stationForecastPlanLoading}
                >
                  {stationForecastPlanLoading
                    ? 'Building one-hour plan…'
                    : 'Generate one-hour transfer plan'}
                  {!stationForecastPlanLoading && <ArrowRight size={15} />}
                </button>
              </div>

              {stationForecastPlanError && (
                <div className="error-banner forecast-error" role="alert">
                  {stationForecastPlanError}
                </div>
              )}

              {stationForecastPlan && (
                <div className="forecast-result">
                  <div className="forecast-result-heading">
                    <div>
                      <p className="eyebrow">PROJECTED INVENTORY</p>
                      <h3>One-hour transfer plan</h3>
                    </div>
                    <span className="forecast-scope">
                      {stationForecastPlan.forecast?.forecast_for
                        ? `For ${new Date(stationForecastPlan.forecast.forecast_for).toLocaleTimeString([], {
                          hour: '2-digit',
                          minute: '2-digit',
                        })}`
                        : stationForecastPlan.status}
                    </span>
                  </div>

                  {stationForecastPlan.status === 'insufficient_history' ? (
                    <div className="forecast-no-transfers">
                      <strong>Not enough history to build a transfer plan</strong>
                      <p>Keep the backend running so station inventory history can accumulate.</p>
                    </div>
                  ) : (
                    <>
                      <div className="forecast-metrics">
                        <div className="forecast-metric">
                          <span>Forecastable stations</span>
                          <strong>{stationForecastPlan.forecastable_station_count ?? 0}</strong>
                          <small>Fresh one-hour projections</small>
                        </div>
                        <div className="forecast-metric">
                          <span>Projected shortage</span>
                          <strong>{stationForecastPlan.projected_shortage_station_count ?? 0}</strong>
                          <small>At or below 20% full</small>
                        </div>
                        <div className="forecast-metric">
                          <span>Projected surplus</span>
                          <strong>{stationForecastPlan.projected_surplus_station_count ?? 0}</strong>
                          <small>At or above 80% full</small>
                        </div>
                        <div className="forecast-metric forecast-metric-highlight">
                          <span>Bikes to transfer</span>
                          <strong>{stationForecastPlan.total_bikes_to_transfer ?? 0}</strong>
                          <small>Suggested across routes</small>
                        </div>
                      </div>

                      <div className="forecast-transfers-heading">
                        <div>
                          <h3>Suggested station transfers</h3>
                          <p>Nearest eligible projected surplus-to-shortage pairs</p>
                        </div>
                        <span>{stationForecastPlan.recommendations?.length ?? 0} routes</span>
                      </div>

                      {stationForecastPlan.recommendations?.length > 0 ? (
                        <div className="forecast-transfer-list">
                          {stationForecastPlan.recommendations.map((flow, index) => (
                            <div
                              className="forecast-transfer-row"
                              key={`${flow.from_station_id}-${flow.to_station_id}-${index}`}
                            >
                              <div className="forecast-transfer-station forecast-transfer-donor">
                                <span className="forecast-station-role">PROJECTED DONOR</span>
                                <strong>{flow.from_station_name}</strong>
                                <small>
                                  {flow.from_station_id} · {flow.from_projected_bikes} bikes projected
                                </small>
                              </div>
                              <div className="forecast-transfer-middle">
                                <strong>{flow.bikes_to_transfer} bikes</strong>
                                <span><ArrowRight size={15} /></span>
                                <small>{Number(flow.distance_km).toFixed(2)} km</small>
                              </div>
                              <div className="forecast-transfer-station forecast-transfer-recipient">
                                <span className="forecast-station-role">PROJECTED RECIPIENT</span>
                                <strong>{flow.to_station_name}</strong>
                                <small>
                                  {flow.to_station_id} · {flow.to_projected_bikes} bikes projected
                                </small>
                              </div>
                            </div>
                          ))}
                        </div>
                      ) : (
                        <div className="forecast-no-transfers">
                          <strong>No matched transfer routes</strong>
                          <p>
                            {stationForecastPlan.status === 'no_eligible_stations'
                              ? 'No fresh, operational stations with valid locations were eligible.'
                              : 'No projected donor-recipient pair was available for matching.'}
                          </p>
                        </div>
                      )}

                      {(stationForecastPlan.unmatched_surplus_stations?.length > 0
                        || stationForecastPlan.unmatched_shortage_stations?.length > 0) && (
                        <div className="forecast-plan-unmatched">
                          {stationForecastPlan.unmatched_surplus_stations?.length > 0 && (
                            <span>
                              Unmatched surplus: {stationForecastPlan.unmatched_surplus_stations
                                .map((station) => `${station.station_name} (${station.remaining_bikes})`)
                                .join(', ')}
                            </span>
                          )}
                          {stationForecastPlan.unmatched_shortage_stations?.length > 0 && (
                            <span>
                              Unmatched shortage: {stationForecastPlan.unmatched_shortage_stations
                                .map((station) => `${station.station_name} (${station.remaining_bikes_needed})`)
                                .join(', ')}
                            </span>
                          )}
                        </div>
                      )}

                      {stationForecastPlan.skipped_stations?.length > 0 && (
                        <details className="forecast-plan-skipped">
                          <summary>
                            {stationForecastPlan.skipped_stations.length} stations excluded from planning
                          </summary>
                          <ul>
                            {stationForecastPlan.skipped_stations.map((station, index) => (
                              <li key={`${station.station_id}-${index}`}>
                                {station.station_id || 'Unknown station'}: {station.reason}
                              </li>
                            ))}
                          </ul>
                        </details>
                      )}
                    </>
                  )}

                  <p className="forecast-disclaimer">
                    Recommendations use the trend-based station outlook and fresh station locations.
                    Confirm conditions before dispatch; no inventory is changed.
                  </p>
                </div>
              )}
            </article>

            <article className="panel forecast-redistribution-panel">
              <SectionHeading
                eyebrow="PREDICTIVE OPERATIONS"
                title="Forecast-Informed Redistribution"
                detail="Plan station transfers around expected demand and current inventory."
                action={<span className="forecast-panel-badge"><Sparkles size={13} /> Planning tool</span>}
              />

              <form className="forecast-form" onSubmit={handleForecastRedistribution}>
                <div className="forecast-input-groups">
                  <section className="forecast-input-group forecast-time-group">
                    <div className="forecast-group-heading">
                      <h3>Plan the forecast window</h3>
                      <p>Choose when you want to prepare station inventory.</p>
                    </div>
                    <div className="forecast-fields forecast-time-fields">
                      <label className="forecast-field">
                        <span>Forecast date and time</span>
                        <input
                          type="datetime-local"
                          value={forecastInput.datetime}
                          min={forecastMinDateTime}
                          onChange={(event) =>
                            {
                              setForecastDateTimeEdited(true)
                              setForecastInput((previous) => ({
                                ...previous,
                                datetime: event.target.value,
                              }))
                            }
                          }
                          required
                        />
                        <small>Choose now or a future time. Station inventory is based on the latest available data.</small>
                      </label>
                    </div>
                  </section>

                  <section className="forecast-input-group">
                    <div className="forecast-group-heading">
                      <h3>Demand conditions</h3>
                      <p>Adjust the conditions used by the demand model.</p>
                    </div>
                    <div className="forecast-fields">
                      {[
                        ['season', 'Season', [
                          ['1', 'Spring'],
                          ['2', 'Summer'],
                          ['3', 'Winter'],
                          ['4', 'Autumn'],
                          ['5', 'Late Autumn'],
                          ['6', 'Rainy'],
                        ]],
                        ['holiday', 'Holiday', [
                          ['0', 'No'],
                          ['1', 'Yes'],
                        ]],
                        ['workingday', 'Working day', [
                          ['0', 'No'],
                          ['1', 'Yes'],
                        ]],
                        ['weather', 'Weather', [
                          ['1', 'Clear'],
                          ['2', 'Partly cloudy'],
                          ['3', 'Mist or cloudy'],
                          ['4', 'Light rain'],
                          ['5', 'Heavy rain'],
                          ['6', 'Heat wave']
                        ]],
                      ].map(([name, label, options]) => (
                        <label className="forecast-field" key={name}>
                          <span>{label}</span>
                          <select
                            value={forecastInput[name]}
                            onChange={(event) =>
                              setForecastInput((previous) => ({
                                ...previous,
                                [name]: event.target.value,
                              }))
                            }
                            required
                          >
                            {options.map(([value, optionLabel]) => (
                              <option value={value} key={value}>{optionLabel}</option>
                            ))}
                          </select>
                        </label>
                      ))}
                      {[
                        ['temp', 'Temperature (°C)', -30, 57, 0.1, 'Raw training-data value, -30 to 57 °C'],
                        ['atemp', 'Feels-like temperature (°C)', -37, 63, 0.1, 'Raw training-data value, -37 to 63 °C'],
                        ['humidity', 'Humidity', 0, 100, 1, '0 to 100'],
                        ['windspeed', 'Wind speed', 0, 60, 0.1, 'Raw training-data value, 0 to 60'],
                      ].map(([name, label, min, max, step, hint]) => (
                        <label className="forecast-field" key={name}>
                          <span>{label}</span>
                          <input
                            type="number"
                            min={min}
                            max={max}
                            step={step}
                            value={forecastInput[name]}
                            onChange={(event) =>
                              setForecastInput((previous) => ({
                                ...previous,
                                [name]: event.target.value,
                              }))
                            }
                            aria-describedby={`forecast-hint-${name}`}
                            required
                          />
                          <small id={`forecast-hint-${name}`}>{hint}</small>
                        </label>
                      ))}
                    </div>
                  </section>
                </div>

                <div className="forecast-form-footer">
                  <p>Recommendations use the system-wide forecast and current station inventory.</p>
                  <button
                    type="submit"
                    className="refresh-button"
                    disabled={forecastRedistributionLoading}
                  >
                    {forecastRedistributionLoading
                      ? 'Generating recommendations…'
                      : 'Generate forecast-informed plan'}
                    {!forecastRedistributionLoading && <ArrowRight size={15} />}
                  </button>
                </div>
              </form>

              {forecastRedistributionError && (
                <div className="error-banner forecast-error" role="alert">
                  {forecastRedistributionError}
                </div>
              )}

              {forecastRedistribution && (
                <div className="forecast-result">
                  <div className="forecast-result-heading">
                    <div>
                      <p className="eyebrow">PLAN SUMMARY</p>
                      <h3>Forecast results</h3>
                    </div>
                    <span className="forecast-scope">
                      {forecastRedistribution.forecast_scope || 'Not specified'}
                    </span>
                  </div>

                  <div className="forecast-metrics">
                    <div className="forecast-metric">
                      <span>Predicted demand</span>
                      <strong>{forecastRedistribution.forecast?.predicted_demand ?? '—'}</strong>
                      <small>System-wide forecast</small>
                    </div>
                    <div className="forecast-metric">
                      <span>Peak hour</span>
                      <strong>{forecastRedistribution.forecast?.is_peak_hour === 1 ? 'Yes' : 'No'}</strong>
                      <small>Expected demand period</small>
                    </div>
                    <div className="forecast-metric">
                      <span>Target bike level</span>
                      <strong>{forecastRedistribution.target_bike_percentage ?? '—'}%</strong>
                      <small>Recommended station target</small>
                    </div>
                    <div className="forecast-metric forecast-metric-highlight">
                      <span>Bikes to transfer</span>
                      <strong>{forecastRedistribution.total_bikes_to_transfer ?? 0}</strong>
                      <small>Across all suggested routes</small>
                    </div>
                  </div>

                  <div className="forecast-transfers-heading">
                    <div>
                      <h3>Recommended transfers</h3>
                      <p>Suggested donor-to-recipient movements</p>
                    </div>
                    <span>{forecastRedistribution.recommendations?.length ?? 0} routes</span>
                  </div>

                  {forecastRedistribution.recommendations?.length > 0 ? (
                    <div className="forecast-transfer-list">
                      {forecastRedistribution.recommendations.map((flow, index) => (
                        <div
                          className="forecast-transfer-row"
                          key={`${flow.from_station_id}-${flow.to_station_id}-${index}`}
                        >
                          <div className="forecast-transfer-station forecast-transfer-donor">
                            <span className="forecast-station-role">DONOR</span>
                            <strong>{flow.from_station_name}</strong>
                            <small>{flow.from_station_id}</small>
                          </div>
                          <div className="forecast-transfer-middle">
                            <strong>{flow.bikes_to_transfer} bikes</strong>
                            <span><ArrowRight size={15} /></span>
                            <small>{Number(flow.distance_km).toFixed(2)} km</small>
                          </div>
                          <div className="forecast-transfer-station forecast-transfer-recipient">
                            <span className="forecast-station-role">RECIPIENT</span>
                            <strong>{flow.to_station_name}</strong>
                            <small>{flow.to_station_id}</small>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="forecast-no-transfers">
                      <strong>No transfers needed for this forecast</strong>
                      <p>No eligible donor-to-recipient routes were found.</p>
                    </div>
                  )}

                  <p className="forecast-disclaimer">
                    Planning suggestions are based on a system-wide demand forecast, not station-specific predictions.
                    They do not physically move bikes.
                  </p>
                </div>
              )}
            </article>

            <div className="redistribution-layout">
              <article className="panel flow-panel">
                <div className="flow-panel-heading">
                  <div>
                    <h3>Suggested Bike Movements</h3>
                    <p>CycleFlow Recommendations · Donor to Recipient</p>
                  </div>
                  <div className="flow-panel-controls">
                    <label className="search-control redistribution-search">
                      <Search size={15} aria-hidden="true" />
                      <input
                        type="search"
                        value={redistributionSearch}
                        onChange={(event) => setRedistributionSearch(event.target.value)}
                        placeholder="Search shortage station"
                        aria-label="Search recommendations by shortage station"
                      />
                    </label>
                    <span className="suggestion-count">
                      {filteredRedistributionPlan.length}{' '}
                      {filteredRedistributionPlan.length === 1 ? 'suggestion' : 'suggestions'}
                    </span>
                  </div>
                </div>
                {redistributionLoading ? (
                  <div className="no-flows">
                    <div>
                      <strong>Loading redistribution recommendations…</strong>
                    </div>
                  </div>
                ) : redistributionError ? (
                <div className="no-flows" role="alert">
                  <div>
                    <strong>Recommendations unavailable</strong>
                      <p>{redistributionError}</p>
                      <button onClick={loadRedistribution}>Retry</button>
                  </div>
                </div>
                ) : filteredRedistributionPlan.length > 0 ? (
                  <div className="flow-list">
                    {filteredRedistributionPlan.map((flow, index) => (
                      <div
                        className="flow-row"
                        key={`${flow.from_station_id}-${flow.to_station_id}-${index}`}
                      >
                        <div className="flow-station flow-donor">
                          <span className="flow-station-icon">
                            <Bike size={15} />
                          </span>
                          <span>
                            <strong>{flow.from_station_name}</strong>
                            <small>Donor station · {flow.from_station_id}</small>
                          </span>
                        </div>
                        <div className="flow-middle">
                          <span>
                            {flow.bikes_to_transfer}{' '}
                            {flow.bikes_to_transfer === 1 ? 'bike' : 'bikes'}
                          </span>
                          <span className="flow-arrow">
                            <ArrowRight size={17} />
                          </span>
                          <small>{Number(flow.distance_km).toFixed(2)} km</small>
                        </div>
                        <div className="flow-station flow-recipient">
                          <span className="flow-station-icon">
                            <MapPin size={15} />
                          </span>
                          <span>
                            <strong>{flow.to_station_name}</strong>
                            <small>Recipient station · {flow.to_station_id}</small>
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : redistributionPlan.length > 0 ? (
                  <div className="no-flows">
                    <span><Search size={17} /></span>
                    <div>
                      <strong>No matching shortage station</strong>
                      <p>Try a different station name or ID.</p>
                    </div>
                  </div>
                ) : (
                  <div className="no-flows">
                    <span><Check size={18} /></span>
                    <div>
                      <strong>No transfer recommendations available</strong>
                      <p>
                        {redistributionData?.message ||
                        'No eligible donor and recipient stations were found.'}
                      </p>
                    </div>
                  </div>
                )}
                <p className="flow-disclaimer">
                  Recommendations are generated by the backend redistribution algorithm.
                  Distances are estimates between station coordinates. No bikes are
                  physically moved by this API.
                </p>
              </article>

              <aside className="dispatch-card">
                <div className="dispatch-mark"><Truck size={20} /></div>
                <p className="eyebrow">DISPATCH SNAPSHOT</p>
                <strong>{totalBikesToTransfer}</strong>
                <span>bikes in suggested transfers</span>
                <div className="dispatch-rule" />
                <div className="dispatch-rows">
                  <span><i className="legend-dot legend-low" /> Shortage stations <b>{shortageCount}</b></span>
                  <span><i className="legend-dot legend-high" /> Surplus stations <b>{surplusCount}</b></span>
                </div>
                <p className="dispatch-footnote">Review suggestions with your field team before dispatch.</p>
              </aside>
            </div>
          </section>

          <section id="model-comparison" className="model-section" aria-labelledby="model-comparison-title">
            <SectionHeading
              eyebrow="PREDICTIVE PERFORMANCE"
              title="Model Comparison"
              detail="Evaluation metrics loaded from the ML engine’s saved comparison report."
              action={<span className="report-chip"><Activity size={14} /> ML ENGINE REPORT</span>}
            />
            <article className="panel model-table-panel">
              {modelsLoading ? (
                <div className="station-empty">Loading model evaluation report…</div>
              ) : modelError ? (
                <div className="model-error" role="alert">
                  <CircleHelp size={18} /><span>{modelError}</span>
                </div>
              ) : models.length > 0 ? (
                <div className="model-table-scroll">
                  <table className="model-table">
                    <thead>
                      <tr><th>Model</th><th>MAE <span>↓ lower is better</span></th><th>MSE (bikes²) <span>↓ lower is better</span></th><th>RMSE <span>↓ lower is better</span></th><th>MAPE <span>↓ lower is better</span></th><th>R² score <span>↑ higher is better</span></th></tr>
                    </thead>
                    <tbody>
                      {models.map((model) => (
                        <tr key={model.Model} className={model.Model === bestModel?.Model ? 'best-model-row' : ''}>
                          <td><span className="model-name"><span className="model-dot" />{model.Model}{model.Model === bestModel?.Model && <span className="best-tag">TOP RMSE</span>}</span></td>
                          <td>{Number(model.MAE).toFixed(4)}</td>
                          <td>{formatMetric(model.MSE, 4)}</td>
                          <td>{Number(model.RMSE).toFixed(4)}</td>
                          <td>{Number(model['MAPE (%)']).toFixed(2)}%</td>
                          <td>{Number(model.R2_Score).toFixed(4)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="station-empty">No model metrics are available in the ML report.</div>
              )}
              {!modelError && models.length > 0 && (
                <div className="model-table-footer">
                  <span><ShieldCheck size={15} /> Metrics generated by the ML evaluation pipeline</span>
                  <span>MAE = mean absolute error · MSE = mean squared error · RMSE = root mean square error · MAPE = mean absolute percentage error</span>
                </div>
              )}
            </article>
          </section>

          <footer className="dashboard-footer">
            <span>CycleFlow <i>·</i> Smart Bike Demand System</span>
            <span><span className={`live-dot${error ? ' live-dot-error' : ''}`} /> {error ? 'Backend connection needs attention' : 'Connected to the station operations API'}</span>
          </footer>
        </div>
      </main>
    </div>
  )
}

export default App