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

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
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
