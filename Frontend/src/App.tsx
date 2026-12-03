import { useEffect, useState } from 'react'
import './App.css'

type Device = {
  device_id: string
  name: string
  device_type: 'router' | 'switch' | 'server'
  ip_address: string
  status: 'online' | 'offline'
}

type DevicesState =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; devices: Device[] }

function isDevice(value: unknown): value is Device {
  if (typeof value !== 'object' || value === null) return false
  const device = value as Record<string, unknown>
  return (
    typeof device.device_id === 'string' &&
    typeof device.name === 'string' &&
    (device.device_type === 'router' ||
      device.device_type === 'switch' ||
      device.device_type === 'server') &&
    typeof device.ip_address === 'string' &&
    (device.status === 'online' || device.status === 'offline')
  )
}

function App() {
  const [state, setState] = useState<DevicesState>({ kind: 'loading' })

  useEffect(() => {
    const controller = new AbortController()

    async function loadDevices() {
      try {
        const response = await fetch('/api/devices', { signal: controller.signal })
        if (!response.ok) {
          throw new Error(`Request failed (${response.status}).`)
        }
        const data: unknown = await response.json()
        if (!Array.isArray(data) || !data.every(isDevice)) {
          throw new Error('The server returned an invalid device list.')
        }
        setState({ kind: 'loaded', devices: data })
      } catch (error) {
        if (!controller.signal.aborted) {
          setState({
            kind: 'error',
            message: error instanceof Error ? error.message : 'Unable to load devices.',
          })
        }
      }
    }

    void loadDevices()
    return () => controller.abort()
  }, [])

  const devices = state.kind === 'loaded' ? state.devices : null
  const onlineCount = devices?.filter((device) => device.status === 'online').length
  const offlineCount = devices?.filter((device) => device.status === 'offline').length

  return (
    <main className="dashboard">
      <header className="dashboard-header">
        <p className="eyebrow">NetPulse</p>
        <h1>Network dashboard</h1>
        <p>Device inventory and current status</p>
      </header>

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

export default App
