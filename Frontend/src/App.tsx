import { useEffect, useState, type FormEvent } from 'react'
import './App.css'
import {
  deviceTypes,
  getDeviceAnalytics,
  getDevices,
  registerDevice,
  type Device,
  type DeviceAnalytics,
  type DeviceStatus,
  type DeviceType,
  type NewDevice,
} from './services/devices'

type DevicesState =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; devices: Device[] }

type AnalyticsState =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; analytics: DeviceAnalytics }

function App() {
  const [state, setState] = useState<DevicesState>({ kind: 'loading' })
  const [analyticsState, setAnalyticsState] = useState<AnalyticsState>({
    kind: 'loading',
  })
  const [isRegistrationOpen, setRegistrationOpen] = useState(false)
  const [announcement, setAnnouncement] = useState('')

  useEffect(() => {
    const controller = new AbortController()

    async function loadDevices() {
      try {
        setState({ kind: 'loaded', devices: await getDevices(controller.signal) })
      } catch (error) {
        if (!controller.signal.aborted) {
          setState({
            kind: 'error',
            message: error instanceof Error ? error.message : 'Unable to load devices.',
          })
        }
      }
    }

    async function loadAnalytics() {
      try {
        setAnalyticsState({
          kind: 'loaded',
          analytics: await getDeviceAnalytics(controller.signal),
        })
      } catch (error) {
        if (!controller.signal.aborted) {
          setAnalyticsState({
            kind: 'error',
            message:
              error instanceof Error
                ? error.message
                : 'Unable to load device analytics.',
          })
        }
      }
    }

    void loadDevices()
    void loadAnalytics()
    return () => controller.abort()
  }, [])

  async function handleRegister(device: NewDevice): Promise<Device> {
    const registered = await registerDevice(device)
    setState((current) =>
      current.kind === 'loaded'
        ? { kind: 'loaded', devices: [...current.devices, registered] }
        : current,
    )

    setAnalyticsState({ kind: 'loading' })
    const [deviceRefresh, analyticsRefresh] = await Promise.allSettled([
      getDevices(),
      getDeviceAnalytics(),
    ])
    const refreshErrors: string[] = []

    if (deviceRefresh.status === 'fulfilled') {
      setState({ kind: 'loaded', devices: deviceRefresh.value })
    } else {
      const message =
        deviceRefresh.reason instanceof Error
          ? deviceRefresh.reason.message
          : 'Unable to reload the device list.'
      refreshErrors.push(`the inventory could not be refreshed: ${message}`)
    }

    if (analyticsRefresh.status === 'fulfilled') {
      setAnalyticsState({ kind: 'loaded', analytics: analyticsRefresh.value })
    } else {
      const message =
        analyticsRefresh.reason instanceof Error
          ? analyticsRefresh.reason.message
          : 'Unable to reload device analytics.'
      setAnalyticsState({ kind: 'error', message })
      refreshErrors.push(`analytics could not be refreshed: ${message}`)
    }

    setAnnouncement(
      refreshErrors.length === 0
        ? `Device "${registered.name}" was registered successfully.`
        : `Device "${registered.name}" was registered, but ${refreshErrors.join(' and ')}.`,
    )
    return registered
  }

  const devices = state.kind === 'loaded' ? state.devices : null
  const onlineCount = devices?.filter((device) => device.status === 'online').length
  const offlineCount = devices?.filter((device) => device.status === 'offline').length
  const maxDeviceTypeCount = Math.max(
    0,
    ...deviceTypes.map(
      (type) => devices?.filter((device) => device.device_type === type).length ?? 0,
    ),
  )

  return (
    <main className="dashboard">
      <header className="dashboard-header">
        <p className="eyebrow">NetPulse</p>
        <div className="dashboard-heading">
          <div>
            <h1>Network dashboard</h1>
            <p>Device inventory and current status</p>
          </div>
          <button
            className="primary-button"
            type="button"
            onClick={() => {
              setAnnouncement('')
              setRegistrationOpen(true)
            }}
          >
            Add Device
          </button>
        </div>
      </header>

      {announcement && (
        <p className="announcement" role="status">
          {announcement}
        </p>
      )}

      {isRegistrationOpen && (
        <DeviceRegistrationForm
          onCancel={() => setRegistrationOpen(false)}
          onRegister={handleRegister}
          onSuccess={() => setRegistrationOpen(false)}
        />
      )}

      <section className="summary" aria-label="Device summary">
        <div className="summary-card">
          <h2>Total Devices</h2>
          <p>{devices?.length ?? '—'}</p>
        </div>
        <div className="summary-card">
          <h2>Online Devices</h2>
          <p>{onlineCount ?? '—'}</p>
        </div>
        <div className="summary-card">
          <h2>Offline Devices</h2>
          <p>{offlineCount ?? '—'}</p>
        </div>
      </section>

      <section className="analytics-grid" aria-label="Device and alert analytics">
        <section className="analytics-panel" aria-labelledby="device-analytics-title">
          <div className="analytics-heading">
            <div>
              <h2 id="device-analytics-title">Device Analytics</h2>
              <p>Online and offline devices by type</p>
            </div>
          </div>

          {state.kind === 'loading' && (
            <p role="status">Loading device analytics…</p>
          )}
          {state.kind === 'error' && (
            <p role="alert">Could not load device analytics. {state.message}</p>
          )}
          {state.kind === 'loaded' && state.devices.length === 0 && (
            <p role="status">No device data available yet.</p>
          )}
          {state.kind === 'loaded' && state.devices.length > 0 && (
            <>
              <div className="chart-legend" aria-label="Chart legend">
                <span><i className="legend-swatch legend-swatch--online" />Online</span>
                <span><i className="legend-swatch legend-swatch--offline" />Offline</span>
              </div>
              <div className="device-type-chart">
                {deviceTypes.map((type) => {
                  const typeDevices = state.devices.filter(
                    (device) => device.device_type === type,
                  )
                  const online = typeDevices.filter(
                    (device) => device.status === 'online',
                  ).length
                  const offline = typeDevices.filter(
                    (device) => device.status === 'offline',
                  ).length
                  const total = online + offline

                  return (
                    <div className="device-type-row" key={type}>
                      <div className="device-type-label">
                        <span>{type[0].toUpperCase() + type.slice(1)}</span>
                        <strong>{total}</strong>
                      </div>
                      <div
                        className="stacked-bar"
                        role="img"
                        aria-label={`${type}: ${online} online, ${offline} offline`}
                      >
                        <span
                          className="stacked-bar__online"
                          style={{
                            width: `${(online / maxDeviceTypeCount) * 100}%`,
                          }}
                        />
                        <span
                          className="stacked-bar__offline"
                          style={{
                            width: `${(offline / maxDeviceTypeCount) * 100}%`,
                          }}
                        />
                      </div>
                      <div className="device-type-counts">
                        <span>{online} online</span>
                        <span>{offline} offline</span>
                      </div>
                    </div>
                  )
                })}
              </div>
            </>
          )}
        </section>

        <section className="analytics-panel" aria-labelledby="alert-analytics-title">
          <div className="analytics-heading">
            <div>
              <h2 id="alert-analytics-title">Alert Analytics</h2>
              <p>Alert volume and recent activity</p>
            </div>
          </div>

          {analyticsState.kind === 'loading' && (
            <p role="status">Loading alert analytics…</p>
          )}
          {analyticsState.kind === 'error' && (
            <p role="alert">Could not load alert analytics. {analyticsState.message}</p>
          )}
          {analyticsState.kind === 'loaded' && (
            <>
              <div className="alert-summary">
                <div>
                  <span>Total alerts</span>
                  <strong>{analyticsState.analytics.total_alerts}</strong>
                </div>
                <div>
                  <span>Devices with repeated alerts</span>
                  <strong>
                    {analyticsState.analytics.repeated_alert_devices.length}
                  </strong>
                </div>
              </div>

              <div className="alert-detail-grid">
                <section aria-labelledby="repeated-alerts-title">
                  <h3 id="repeated-alerts-title">Repeated-alert devices</h3>
                  {analyticsState.analytics.repeated_alert_devices.length === 0 ? (
                    <p className="analytics-empty">No repeated-alert devices.</p>
                  ) : (
                    <div className="table-scroll">
                      <table>
                        <thead>
                          <tr>
                            <th scope="col">Device</th>
                            <th scope="col">Alerts</th>
                          </tr>
                        </thead>
                        <tbody>
                          {analyticsState.analytics.repeated_alert_devices.map(
                            (device) => (
                              <tr key={device.device_id}>
                                <td>
                                  <strong>{device.name}</strong>
                                  <span className="device-id">{device.device_id}</span>
                                </td>
                                <td>{device.alert_count}</td>
                              </tr>
                            ),
                          )}
                        </tbody>
                      </table>
                    </div>
                  )}
                </section>

                <section aria-labelledby="latest-alerts-title">
                  <h3 id="latest-alerts-title">Latest alerts</h3>
                  {analyticsState.analytics.latest_alerts.length === 0 ? (
                    <p className="analytics-empty">No alerts recorded.</p>
                  ) : (
                    <div className="latest-alert-list">
                      {analyticsState.analytics.latest_alerts.map((alert) => (
                        <article className="latest-alert-card" key={alert.id}>
                          <div>
                            <strong>{alert.name}</strong>
                            <span className="device-id">{alert.device_id}</span>
                          </div>
                          <p>{alert.message}</p>
                          <time dateTime={alert.timestamp}>
                            {new Date(alert.timestamp).toLocaleString()}
                          </time>
                        </article>
                      ))}
                    </div>
                  )}
                </section>
              </div>
            </>
          )}
        </section>
      </section>

      <section className="inventory" aria-labelledby="inventory-title">
        <h2 id="inventory-title">Device inventory</h2>
        {state.kind === 'loading' && <p role="status">Loading devices…</p>}
        {state.kind === 'error' && (
          <p role="alert">Could not load devices. {state.message}</p>
        )}
        {state.kind === 'loaded' && state.devices.length === 0 && (
          <p role="status">No devices found.</p>
        )}
        {devices && devices.length > 0 && (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col">ID</th>
                  <th scope="col">Name</th>
                  <th scope="col">Type</th>
                  <th scope="col">IP address</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {devices.map((device) => (
                  <tr key={device.device_id}>
                    <td>{device.device_id}</td>
                    <td>{device.name}</td>
                    <td>{device.device_type}</td>
                    <td>{device.ip_address}</td>
                    <td>
                      <span className={`status status--${device.status}`}>
                        {device.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  )
}

type DeviceRegistrationFormProps = {
  onCancel: () => void
  onRegister: (device: NewDevice) => Promise<Device>
  onSuccess: () => void
}

const ipv4Pattern =
  '(?:25[0-5]|2[0-4]\\d|1\\d\\d|[1-9]?\\d)(?:\\.(?:25[0-5]|2[0-4]\\d|1\\d\\d|[1-9]?\\d)){3}'

function DeviceRegistrationForm({
  onCancel,
  onRegister,
  onSuccess,
}: DeviceRegistrationFormProps) {
  const [deviceId, setDeviceId] = useState('')
  const [name, setName] = useState('')
  const [deviceType, setDeviceType] = useState<DeviceType>(deviceTypes[0])
  const [ipAddress, setIpAddress] = useState('')
  const [status, setStatus] = useState<DeviceStatus>('online')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')

    if (!deviceId.trim() || !name.trim() || !ipAddress.trim()) {
      setError('Device ID, name, device type and IP address are required.')
      return
    }

    setSubmitting(true)
    try {
      await onRegister({
        device_id: deviceId.trim(),
        name: name.trim(),
        device_type: deviceType,
        ip_address: ipAddress.trim(),
        status,
      })
    } catch (submitError) {
      setError(
        submitError instanceof TypeError
          ? 'Could not reach the NetPulse API. Check the server connection and try again.'
          : submitError instanceof Error
            ? submitError.message
            : 'Device registration failed. Please try again.',
      )
      setSubmitting(false)
      return
    }

    setSubmitting(false)
    onSuccess()
  }

  return (
    <section className="registration-panel" aria-labelledby="registration-title">
      <div className="registration-heading">
        <div>
          <h2 id="registration-title">Register a device</h2>
          <p>Enter the device details to add it to your inventory.</p>
        </div>
        <button
          className="secondary-button"
          type="button"
          onClick={onCancel}
          disabled={submitting}
        >
          Cancel
        </button>
      </div>

      <form className="registration-form" onSubmit={handleSubmit}>
        <label>
          Device ID
          <input
            autoFocus
            autoComplete="off"
            name="device_id"
            required
            value={deviceId}
            onChange={(event) => setDeviceId(event.target.value)}
          />
        </label>
        <label>
          Name
          <input
            autoComplete="off"
            name="name"
            required
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </label>
        <label>
          Device type
          <select
            name="device_type"
            required
            value={deviceType}
            onChange={(event) => {
              const value = event.currentTarget.value
              const selectedType = deviceTypes.find((type) => type === value)
              if (selectedType) setDeviceType(selectedType)
            }}
          >
            {deviceTypes.map((type) => (
              <option key={type} value={type}>
                {type}
              </option>
            ))}
          </select>
        </label>
        <label>
          IP address
          <input
            autoComplete="off"
            inputMode="decimal"
            name="ip_address"
            pattern={ipv4Pattern}
            required
            title="Enter a valid IPv4 address, for example 192.168.10.1."
            value={ipAddress}
            onChange={(event) => setIpAddress(event.target.value)}
          />
        </label>
        <label>
          Initial status
          <select
            name="status"
            value={status}
            onChange={(event) => {
              const value = event.currentTarget.value
              if (value === 'online' || value === 'offline') setStatus(value)
            }}
          >
            <option value="online">online</option>
            <option value="offline">offline</option>
          </select>
        </label>

        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}

        <div className="form-actions">
          <button className="primary-button" type="submit" disabled={submitting}>
            {submitting ? 'Registering…' : 'Register device'}
          </button>
        </div>
      </form>
    </section>
  )
}

export default App
