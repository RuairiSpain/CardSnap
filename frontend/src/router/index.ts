import { createRouter, createWebHistory, type Router, type RouterHistory } from 'vue-router'
import { i18n } from '../i18n'
import { navigationGuard } from './guards'
import { routes } from './routes'

export function createAppRouter(history: RouterHistory = createWebHistory()): Router {
  const router = createRouter({
    history,
    routes,
    scrollBehavior: (_to, _from, saved) => saved ?? { top: 0 }
  })
  router.beforeEach(navigationGuard)
  router.afterEach((to) => {
    const app = i18n.global.t('app.name')
    document.title = to.meta.titleKey ? `${i18n.global.t(to.meta.titleKey)} · ${app}` : app
  })
  return router
}
