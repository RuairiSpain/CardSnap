/**
 * Entra External ID via MSAL redirect flow (ADR-0006, ARCHITECTURE §6, ADR-0025).
 *
 * MSAL Browser always uses the authorization-code flow with PKCE (no implicit flow). Tokens are cached in
 * sessionStorage (per tab, cleared when the tab closes) instead of localStorage, and never copied anywhere else by the
 * app. The post-login path travels in the `state` parameter and is sanitised against open redirects.
 */
import {
  InteractionRequiredAuthError,
  PublicClientApplication,
  type AccountInfo,
  type Configuration,
  type IPublicClientApplication
} from '@azure/msal-browser'
import type { RuntimeConfig } from '../config'
import type { AuthAccount, AuthProvider, LoginOptions } from './types'
import { ApiError } from '../api/client'
import { sanitizeRedirectPath } from '../lib/safeRedirect'

export type MsalFactory = (configuration: Configuration) => IPublicClientApplication

export const defaultMsalFactory: MsalFactory = (configuration) => new PublicClientApplication(configuration)

export function msalConfiguration(config: RuntimeConfig, origin: string): Configuration {
  return {
    auth: {
      clientId: config.entraClientId,
      authority: config.entraAuthority,
      knownAuthorities: config.entraKnownAuthority ? [config.entraKnownAuthority] : [],
      redirectUri: origin,
      postLogoutRedirectUri: `${origin}/sign-in`,
      navigateToLoginRequestUrl: false
    },
    cache: { cacheLocation: 'sessionStorage' },
    system: { allowRedirectInIframe: false }
  }
}

function toAccount(info: AccountInfo): AuthAccount {
  const claims = (info.idTokenClaims ?? {}) as Record<string, unknown>
  const emails = claims.emails
  const email =
    (typeof claims.email === 'string' && claims.email) ||
    (Array.isArray(emails) && typeof emails[0] === 'string' && emails[0]) ||
    info.username
  return { email, name: info.name ?? null }
}

export function createMsalAuth(
  config: RuntimeConfig,
  factory: MsalFactory = defaultMsalFactory,
  origin: string = window.location.origin
): AuthProvider {
  const pca = factory(msalConfiguration(config, origin))
  const scopes = [config.entraApiScope]
  let redirectPath: string | null = null

  const activeAccount = (): AccountInfo | null => pca.getActiveAccount() ?? pca.getAllAccounts()[0] ?? null

  return {
    mode: 'entra',
    async init() {
      await pca.initialize()
      const result = await pca.handleRedirectPromise()
      if (result?.account) {
        pca.setActiveAccount(result.account)
        redirectPath = result.state ? sanitizeRedirectPath(result.state, '') || null : null
      } else {
        const account = activeAccount()
        if (account) {
          pca.setActiveAccount(account)
        }
      }
    },
    isAuthenticated() {
      return activeAccount() !== null
    },
    account() {
      const info = activeAccount()
      return info ? toAccount(info) : null
    },
    async login(options: LoginOptions = {}) {
      await pca.loginRedirect({ scopes, state: sanitizeRedirectPath(options.redirectPath, '') })
    },
    async logout() {
      await pca.logoutRedirect({ account: activeAccount() })
    },
    async getAuthHeaders(): Promise<Record<string, string>> {
      const account = activeAccount()
      if (!account) {
        return {}
      }
      try {
        const result = await pca.acquireTokenSilent({ scopes, account })
        return { Authorization: `Bearer ${result.accessToken}` }
      } catch (error) {
        if (error instanceof InteractionRequiredAuthError) {
          await pca.acquireTokenRedirect({ scopes, account })
          throw new ApiError({ code: 'token_expired', status: 401 })
        }
        throw error
      }
    },
    consumeRedirectPath() {
      const path = redirectPath
      redirectPath = null
      return path
    }
  }
}
