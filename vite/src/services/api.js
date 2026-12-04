const API_BASE_URL = 'http://127.0.0.1:8000'

async function getJson(path, resourceName) {
  const response = await fetch(`${API_BASE_URL}${path}`)

  if (!response.ok) {
    throw new Error(`Failed to load ${resourceName} (HTTP ${response.status})`)
  }

  return response.json()
}

export async function getStationStatus() {
  const response = await getJson('/stations/status', 'stations')
  if (Array.isArray(response)) return response
  if (response && Array.isArray(response.stations)) return response.stations
  throw new Error('The station API returned an unexpected response.')
}

export async function getLiveStations() {
  const response = await getJson('/stations/live', 'live stations')
  if (response && Array.isArray(response.stations)) return response
  if (Array.isArray(response)) return { stations: response, fetch_status: 'ok', stale: false }
  throw new Error('The live station API returned an unexpected response.')
}

export async function getStationInventoryForecast() {
  const response = await getJson('/stations/forecast', 'one-hour station forecast')
  if (response && Array.isArray(response.stations)) return response
  throw new Error('The station forecast API returned an unexpected response.')
}

export async function getStationForecastQuality() {
  const response = await getJson(
    '/stations/forecast/quality',
    'station forecast quality'
  )
  if (response && typeof response.status === 'string') return response
  throw new Error('The station forecast quality API returned an unexpected response.')
}

export async function getModelComparison() {
  return getJson('/models/comparison', 'model comparison')
}

export async function getRedistributionRecommendations() {
  return getJson('/api/redistribution', 'redistribution recommendations')
}

export async function getForecastRedistribution(payload) {
  const response = await fetch(
    `${API_BASE_URL}/api/redistribution/forecast`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload),
    }
  )

  if (!response.ok) {
    let message = `Failed to load forecast redistribution (HTTP ${response.status})`

    try {
      const errorData = await response.json()
      if (errorData.detail) message = errorData.detail
    } catch {
      // Keep the default error message.
    }

    throw new Error(message)
  }

  return response.json()
}

export async function getStationForecastRedistribution() {
  const response = await getJson(
    '/api/redistribution/forecast/stations',
    'station forecast transfer plan'
  )
  if (response && Array.isArray(response.recommendations)) return response
  throw new Error('The station forecast transfer API returned an unexpected response.')
}
