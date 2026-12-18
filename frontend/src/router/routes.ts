import type { RouteRecordRaw } from 'vue-router'
import type { Role } from '../api/types'

declare module 'vue-router' {
  interface RouteMeta {
    public?: boolean
    platform?: boolean
    /** Platform admins and read-only platform support staff (ADR-0027); no club context. */
    platformStaff?: boolean
    role?: Role
    bare?: boolean
    titleKey?: string
  }
}

export const clubChildren: RouteRecordRaw[] = [
  { path: '', redirect: { name: 'dashboard' } },
  {
    path: 'dashboard',
    name: 'dashboard',
    component: () => import('../views/DashboardView.vue'),
    meta: { role: 'staff', titleKey: 'nav.dashboard' }
  },
  {
    path: 'capture',
    name: 'capture',
    component: () => import('../views/CaptureView.vue'),
    meta: { role: 'staff', titleKey: 'nav.capture' }
  },
  {
    path: 'scans',
    name: 'scans',
    component: () => import('../views/ScanQueueView.vue'),
    meta: { role: 'staff', titleKey: 'nav.scans' }
  },
  {
    path: 'scans/:scanId',
    name: 'validation',
    component: () => import('../views/ValidationView.vue'),
    meta: { role: 'staff', titleKey: 'validation.title' }
  },
  {
    path: 'courses',
    name: 'courses',
    component: () => import('../views/CoursesView.vue'),
    meta: { role: 'staff', titleKey: 'nav.courses' }
  },
  {
    path: 'courses/:courseId',
    name: 'course-editor',
    component: () => import('../views/CourseEditorView.vue'),
    meta: { role: 'admin', titleKey: 'courses.editTitle' }
  },
  {
    path: 'courses/:courseId/templates/:templateId',
    name: 'template-editor',
    component: () => import('../views/TemplateEditorView.vue'),
    meta: { role: 'admin', titleKey: 'template.title' }
  },
  {
    path: 'golfers',
    name: 'golfers',
    component: () => import('../views/GolfersView.vue'),
    meta: { role: 'staff', titleKey: 'nav.golfers' }
  },
  {
    path: 'golfers/:golferId',
    name: 'golfer-detail',
    component: () => import('../views/GolferDetailView.vue'),
    meta: { role: 'staff', titleKey: 'golfers.detailTitle' }
  },
  {
    path: 'competitions',
    name: 'competitions',
    component: () => import('../views/CompetitionsView.vue'),
    meta: { role: 'staff', titleKey: 'nav.competitions' }
  },
  {
    path: 'competitions/:competitionId',
    name: 'competition-detail',
    component: () => import('../views/CompetitionDetailView.vue'),
    meta: { role: 'staff', titleKey: 'competitions.detailTitle' }
  },
  {
    path: 'competitions/:competitionId/entries/:roundId',
    name: 'competition-scorecard',
    component: () => import('../views/ScorecardView.vue'),
    meta: { role: 'staff', titleKey: 'scorecard.title' }
  },
  {
    path: 'competitions/:competitionId/print',
    name: 'competition-print',
    component: () => import('../views/CompetitionPrintView.vue'),
    meta: { role: 'staff', bare: true, titleKey: 'competitions.printTitle' }
  },
  {
    path: 'team',
    name: 'team',
    component: () => import('../views/TeamView.vue'),
    meta: { role: 'admin', titleKey: 'nav.team' }
  },
  {
    path: 'billing',
    name: 'billing',
    component: () => import('../views/BillingView.vue'),
    meta: { role: 'staff', titleKey: 'nav.billing' }
  },
  {
    path: 'settings',
    name: 'settings',
    component: () => import('../views/SettingsView.vue'),
    meta: { role: 'staff', titleKey: 'nav.settings' }
  },
  {
    path: 'integrations',
    name: 'integrations',
    component: () => import('../views/IntegrationsView.vue'),
    meta: { role: 'admin', titleKey: 'nav.integrations' }
  },
  {
    path: 'accuracy',
    name: 'accuracy',
    component: () => import('../views/AccuracyView.vue'),
    meta: { role: 'admin', titleKey: 'nav.accuracy' }
  },
  {
    path: 'audit',
    name: 'audit',
    component: () => import('../views/AuditLogView.vue'),
    meta: { role: 'admin', titleKey: 'nav.audit' }
  }
]

export const routes: RouteRecordRaw[] = [
  { path: '/', name: 'home', component: () => import('../views/ClubPickerView.vue') },
  {
    path: '/sign-in',
    name: 'sign-in',
    component: () => import('../views/SignInView.vue'),
    meta: { public: true, bare: true, titleKey: 'signIn.title' }
  },
  {
    path: '/clubs',
    name: 'clubs',
    component: () => import('../views/ClubPickerView.vue'),
    meta: { titleKey: 'clubs.title' }
  },
  {
    path: '/clubs/new',
    name: 'club-create',
    component: () => import('../views/ClubCreateView.vue'),
    meta: { titleKey: 'clubs.createTitle' }
  },
  {
    path: '/invite/:token',
    name: 'invite',
    component: () => import('../views/InviteAcceptView.vue'),
    meta: { public: true, bare: true, titleKey: 'invite.title' }
  },
  {
    path: '/admin',
    name: 'platform-admin',
    component: () => import('../views/PlatformAdminView.vue'),
    meta: { platform: true, titleKey: 'admin.title' }
  },
  {
    path: '/admin/dashboard',
    name: 'platform-dashboard',
    component: () => import('../views/PlatformDashboardView.vue'),
    meta: { platformStaff: true, titleKey: 'platform.title' }
  },
  {
    path: '/admin/dashboard/regions/:region',
    name: 'platform-region',
    component: () => import('../views/PlatformDashboardView.vue'),
    meta: { platformStaff: true, titleKey: 'platform.title' }
  },
  {
    path: '/admin/dashboard/countries/:country',
    name: 'platform-country',
    component: () => import('../views/PlatformDashboardView.vue'),
    meta: { platformStaff: true, titleKey: 'platform.title' }
  },
  {
    path: '/admin/dashboard/clubs/:clubId',
    name: 'platform-club',
    component: () => import('../views/PlatformDashboardView.vue'),
    meta: { platformStaff: true, titleKey: 'platform.title' }
  },
  {
    path: '/admin/feedback',
    name: 'platform-feedback',
    component: () => import('../views/FeedbackInboxView.vue'),
    meta: { platformStaff: true, titleKey: 'platform.feedbackInbox' }
  },
  {
    path: '/admin/clubs/:clubId/competitions',
    name: 'admin-club-competitions',
    component: () => import('../views/AdminClubCompetitionsView.vue'),
    meta: { platformStaff: true, titleKey: 'nav.competitions' }
  },
  {
    path: '/admin/clubs/:clubId/competitions/:competitionId',
    name: 'admin-competition',
    component: () => import('../views/AdminCompetitionView.vue'),
    meta: { platformStaff: true, titleKey: 'competitions.detailTitle' }
  },
  {
    path: '/admin/clubs/:clubId/competitions/:competitionId/entries/:roundId',
    name: 'admin-competition-scorecard',
    component: () => import('../views/ScorecardView.vue'),
    meta: { platformStaff: true, titleKey: 'scorecard.title' }
  },
  {
    path: '/p/leaderboards/:token',
    name: 'public-leaderboard',
    component: () => import('../views/PublicLeaderboardView.vue'),
    meta: { public: true, bare: true, titleKey: 'publicBoard.title' }
  },
  { path: '/c/:clubId', children: clubChildren },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('../views/NotFoundView.vue'),
    meta: { public: true, titleKey: 'notFound.title' }
  }
]
