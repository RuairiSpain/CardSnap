export interface AuthAccount {
  email: string
  name: string | null
}

export interface LoginOptions {
  email?: string
  platformAdmin?: boolean
  redirectPath?: string
}

export interface AuthProvider {
  readonly mode: 'entra' | 'dev'
  /** Completes a pending redirect (MSAL) and restores the session. */
  init(): Promise<void>
  isAuthenticated(): boolean
  account(): AuthAccount | null
  login(options?: LoginOptions): Promise<void>
  logout(): Promise<void>
  getAuthHeaders(): Promise<Record<string, string>>
  /** The path the user wanted before signing in, consumed once after the redirect. */
  consumeRedirectPath(): string | null
}
