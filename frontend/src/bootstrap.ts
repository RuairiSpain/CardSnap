/** App start-up (ADR-0012): load /config.json, set up auth and the API client, then mount. */
import { createPinia } from 'pinia'
import { createApp, type App as VueApp } from 'vue'
import VueKonva from 'vue-konva'
import type { Router } from 'vue-router'
import { registerSW } from 'virtual:pwa-register'
import App from './App.vue'
import { configureClient } from './api/client'
import { createAuthProvider, getAuthProvider, setAuthProvider } from './auth'
import { loadConfig, type RuntimeConfig } from './config'
import { i18n } from './i18n'
import { createAppRouter } from './router'
import { useAuthStore } from './stores/auth'
import { useClubStore } from './stores/club'
import { useUiStore } from './stores/ui'
import { sanitizeRedirectPath } from './lib/safeRedirect'
import './styles/main.css'

export interface BootstrapOptions {
  mount?: string
  load?: () => Promise<RuntimeConfig>
  router?: () => Router
}

function renderFatal(selector: string): void {
  const root = document.querySelector(selector)
  if (root) {
    root.innerHTML = ''
    const message = document.createElement('p')
    message.className = 'fatal'
    message.setAttribute('role', 'alert')
    message.textContent = i18n.global.t('app.configError')
    root.appendChild(message)
  }
}

export async function bootstrap(options: BootstrapOptions = {}): Promise<VueApp | null> {
  const selector = options.mount ?? '#app'
  let config: RuntimeConfig
  try {
    config = await (options.load ?? loadConfig)()
  } catch {
    renderFatal(selector)
    return null
  }

  setAuthProvider(createAuthProvider(config))
  const app = createApp(App)
  const pinia = createPinia()
  app.use(pinia)
  app.use(i18n)
  app.use(VueKonva)
  document.documentElement.lang = String(i18n.global.locale.value)

  const router = (options.router ?? createAppRouter)()
  configureClient({
    baseUrl: config.apiBaseUrl,
    getAuthHeaders: () => getAuthProvider().getAuthHeaders(),
    getClubId: () => useClubStore(pinia).currentClubId,
    onError: (error) => {
      if (error.isPaymentRequired) {
        useUiStore(pinia).showUpgrade(error)
      }
      if (error.status === 401) {
        useAuthStore(pinia).handleUnauthenticated()
        const current = router.currentRoute.value
        if (!current.meta.public) {
          void router.push({ name: 'sign-in', query: { redirect: current.fullPath } })
        }
      }
    }
  })

  const auth = useAuthStore(pinia)
  await auth.init()
  app.use(router)
  // Same-origin paths only (open-redirect protection, ADR-0025).
  const redirect = sanitizeRedirectPath(auth.consumeRedirectPath(), '')
  if (redirect) {
    await router.replace(redirect)
  }
  await router.isReady()
  app.mount(selector)
  registerSW({ immediate: true })
  return app
}
