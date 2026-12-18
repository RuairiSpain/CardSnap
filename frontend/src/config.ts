/** Runtime configuration fetched from /config.json before mount (ADR-0012). */

export type AuthMode = 'entra' | 'dev'

export interface RuntimeConfig {
  apiBaseUrl: string
  authMode: AuthMode
  entraClientId: string
  entraAuthority: string
  entraKnownAuthority: string
  entraApiScope: string
  appInsightsConnectionString: string
  environment: string
}

const STRING_KEYS: (keyof RuntimeConfig)[] = [
  'apiBaseUrl',
  'entraClientId',
  'entraAuthority',
  'entraKnownAuthority',
  'entraApiScope',
  'appInsightsConnectionString',
  'environment'
]

let current: RuntimeConfig | null = null

export function parseConfig(raw: unknown): RuntimeConfig {
  if (typeof raw !== 'object' || raw === null) {
    throw new Error('config_invalid')
  }
  const source = raw as Record<string, unknown>
  const out: Record<string, string> = {}
  for (const key of STRING_KEYS) {
    const value = source[key]
    out[key] = typeof value === 'string' ? value : ''
  }
  const authMode = source.authMode
  if (authMode !== 'entra' && authMode !== 'dev') {
    throw new Error('config_invalid')
  }
  if (!out.apiBaseUrl) {
    throw new Error('config_invalid')
  }
  if (authMode === 'entra' && (!out.entraClientId || !out.entraAuthority || !out.entraApiScope)) {
    throw new Error('config_invalid')
  }
  return { ...(out as unknown as Omit<RuntimeConfig, 'authMode'>), authMode }
}

export async function loadConfig(fetchImpl: typeof fetch = fetch): Promise<RuntimeConfig> {
  const response = await fetchImpl('/config.json', { cache: 'no-store' })
  if (!response.ok) {
    throw new Error('config_unavailable')
  }
  current = parseConfig(await response.json())
  return current
}

export function setConfig(config: RuntimeConfig | null): void {
  current = config
}

export function getConfig(): RuntimeConfig {
  if (!current) {
    throw new Error('config_not_loaded')
  }
  return current
}
