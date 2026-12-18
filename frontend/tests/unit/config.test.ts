import { afterEach, describe, expect, it, vi } from 'vitest'
import { getConfig, loadConfig, parseConfig, setConfig } from '@/config'

const DEV = {
  apiBaseUrl: 'http://localhost:8000',
  authMode: 'dev',
  entraClientId: '',
  entraAuthority: '',
  entraKnownAuthority: '',
  entraApiScope: '',
  appInsightsConnectionString: '',
  environment: 'local'
}

afterEach(() => setConfig(null))

describe('runtime config', () => {
  it('parses the documented keys and defaults missing strings', () => {
    expect(parseConfig({ apiBaseUrl: 'x', authMode: 'dev' })).toEqual({ ...DEV, apiBaseUrl: 'x', environment: '' })
  })

  it('rejects malformed config', () => {
    expect(() => parseConfig(null)).toThrow('config_invalid')
    expect(() => parseConfig('x')).toThrow('config_invalid')
    expect(() => parseConfig({ ...DEV, authMode: 'other' })).toThrow('config_invalid')
    expect(() => parseConfig({ ...DEV, apiBaseUrl: '' })).toThrow('config_invalid')
    expect(() => parseConfig({ ...DEV, authMode: 'entra' })).toThrow('config_invalid')
  })

  it('accepts a complete Entra config', () => {
    const entra = { ...DEV, authMode: 'entra', entraClientId: 'c', entraAuthority: 'a', entraApiScope: 's' }
    expect(parseConfig(entra).authMode).toBe('entra')
  })

  it('loads /config.json without caching and stores it', async () => {
    const fetchImpl = vi.fn(async () => new Response(JSON.stringify(DEV)))
    const config = await loadConfig(fetchImpl as never)
    expect(fetchImpl).toHaveBeenCalledWith('/config.json', { cache: 'no-store' })
    expect(getConfig()).toBe(config)
  })

  it('fails when the file is unavailable or not loaded', async () => {
    await expect(loadConfig((async () => new Response('', { status: 404 })) as never)).rejects.toThrow('config_unavailable')
    expect(() => getConfig()).toThrow('config_not_loaded')
  })
})
