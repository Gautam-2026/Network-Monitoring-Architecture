export const deviceTypes = ['router', 'switch', 'server'] as const

export type DeviceType = (typeof deviceTypes)[number]
export type DeviceStatus = 'online' | 'offline'

export type Device = {
  device_id: string
  name: string
  device_type: DeviceType
  ip_address: string
  status: DeviceStatus
}

export type NewDevice = Omit<Device, 'status'> & {
  status?: DeviceStatus
}

export type DeviceTypeCount = {
  device_type: DeviceType
  count: number
}

export type DeviceStatusCount = {
  status: DeviceStatus
  count: number
}

export type DeviceAlertCount = {
  device_id: string
  name: string
  alert_count: number
}

export type LatestDeviceAlert = {
  id: number
  device_id: string
  name: string
  message: string
  timestamp: string
}

export type DeviceAnalytics = {
  total_devices: number
  online_devices: number
  offline_devices: number
  devices_by_type: DeviceTypeCount[]
  devices_by_status: DeviceStatusCount[]
  total_alerts: number
  alert_counts_per_device: DeviceAlertCount[]
  repeated_alert_devices: DeviceAlertCount[]
  latest_alerts: LatestDeviceAlert[]
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function isNonNegativeInteger(value: unknown): value is number {
  return typeof value === 'number' && Number.isInteger(value) && value >= 0
}

function isDevice(value: unknown): value is Device {
  if (!isRecord(value)) return false
  return (
    typeof value.device_id === 'string' &&
    typeof value.name === 'string' &&
    deviceTypes.some((type) => type === value.device_type) &&
    typeof value.ip_address === 'string' &&
    (value.status === 'online' || value.status === 'offline')
  )
}

function isDeviceTypeCount(value: unknown): value is DeviceTypeCount {
  return (
    isRecord(value) &&
    deviceTypes.some((type) => type === value.device_type) &&
    isNonNegativeInteger(value.count)
  )
}

function isDeviceStatusCount(value: unknown): value is DeviceStatusCount {
  return (
    isRecord(value) &&
    (value.status === 'online' || value.status === 'offline') &&
    isNonNegativeInteger(value.count)
  )
}

function isDeviceAlertCount(value: unknown): value is DeviceAlertCount {
  return (
    isRecord(value) &&
    typeof value.device_id === 'string' &&
    typeof value.name === 'string' &&
    isNonNegativeInteger(value.alert_count)
  )
}

function isLatestDeviceAlert(value: unknown): value is LatestDeviceAlert {
  return (
    isRecord(value) &&
    isNonNegativeInteger(value.id) &&
    typeof value.device_id === 'string' &&
    typeof value.name === 'string' &&
    typeof value.message === 'string' &&
    typeof value.timestamp === 'string' &&
    !Number.isNaN(Date.parse(value.timestamp))
  )
}

function isDeviceAnalytics(value: unknown): value is DeviceAnalytics {
  if (!isRecord(value)) return false
  return (
    isNonNegativeInteger(value.total_devices) &&
    isNonNegativeInteger(value.online_devices) &&
    isNonNegativeInteger(value.offline_devices) &&
    Array.isArray(value.devices_by_type) &&
    value.devices_by_type.every(isDeviceTypeCount) &&
    Array.isArray(value.devices_by_status) &&
    value.devices_by_status.every(isDeviceStatusCount) &&
    isNonNegativeInteger(value.total_alerts) &&
    Array.isArray(value.alert_counts_per_device) &&
    value.alert_counts_per_device.every(isDeviceAlertCount) &&
    Array.isArray(value.repeated_alert_devices) &&
    value.repeated_alert_devices.every(isDeviceAlertCount) &&
    Array.isArray(value.latest_alerts) &&
    value.latest_alerts.every(isLatestDeviceAlert)
  )
}

function formatValidationErrors(detail: unknown): string | undefined {
  if (!Array.isArray(detail)) return undefined

  const messages = detail.flatMap((item) => {
    if (!isRecord(item) || typeof item.msg !== 'string') return []
    const location = Array.isArray(item.loc)
      ? item.loc.filter((part): part is string | number => typeof part === 'string' || typeof part === 'number')
      : []
    const field = location.length > 0 ? `${location.join('.')}: ` : ''
    return [`${field}${item.msg}`]
  })

  return messages.length > 0 ? messages.join('; ') : undefined
}

async function getErrorMessage(response: Response): Promise<string> {
  let body: unknown
  try {
    body = await response.json()
  } catch (error) {
    if (error instanceof SyntaxError) {
      return `Request failed (${response.status}).`
    }
    throw error
  }

  if (isRecord(body)) {
    if (typeof body.detail === 'string') return body.detail
    const validationMessage = formatValidationErrors(body.detail)
    if (validationMessage) return validationMessage
  }
  return `Request failed (${response.status}).`
}

export async function getDevices(signal?: AbortSignal): Promise<Device[]> {
  const response = await fetch('/api/devices', { signal })
  if (!response.ok) throw new Error(await getErrorMessage(response))

  const data: unknown = await response.json()
  if (!Array.isArray(data) || !data.every(isDevice)) {
    throw new Error('The server returned an invalid device list.')
  }
  return data
}

export async function getDeviceAnalytics(
  signal?: AbortSignal,
): Promise<DeviceAnalytics> {
  const response = await fetch('/api/analytics/devices', { signal })
  if (!response.ok) throw new Error(await getErrorMessage(response))

  const data: unknown = await response.json()
  if (!isDeviceAnalytics(data)) {
    throw new Error('The server returned invalid device analytics.')
  }
  return data
}

export async function registerDevice(device: NewDevice): Promise<Device> {
  const response = await fetch('/api/devices', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(device),
  })
  if (!response.ok) throw new Error(await getErrorMessage(response))

  const data: unknown = await response.json()
  if (!isDevice(data)) {
    throw new Error('The server returned an invalid registered device.')
  }
  return data
}
