import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const routes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('../views/LoginView.vue'),
    meta: { requiresAuth: false },
  },
  {
    path: '/',
    redirect: '/positions',
  },
  {
    path: '/positions',
    name: 'Positions',
    component: () => import('../views/PositionListView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/positions/:id/candidates',
    name: 'Candidates',
    component: () => import('../views/CandidateListView.vue'),
    meta: { requiresAuth: true },
    props: true,
  },
  {
    path: '/candidates/:id',
    name: 'CandidateDetail',
    component: () => import('../views/CandidateDetailView.vue'),
    meta: { requiresAuth: true },
    props: true,
  },
  {
    path: '/hr',
    name: 'HrDashboard',
    component: () => import('../views/HrDashboardView.vue'),
    meta: { requiresAuth: true, requiresHrOrAdmin: true },
  },
  {
    path: '/admin/users',
    name: 'AdminUsers',
    component: () => import('../views/AdminUserView.vue'),
    meta: { requiresAuth: true, requiresAdmin: true },
  },
  {
    path: '/admin/dashboard',
    name: 'AdminDashboard',
    component: () => import('../views/AdminDashboardView.vue'),
    meta: { requiresAuth: true, requiresAdmin: true },
  },
  {
    path: '/admin/analytics',
    name: 'Analytics',
    component: () => import('../views/AnalyticsView.vue'),
    meta: { requiresAuth: true, requiresAdmin: true },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to, from, next) => {
  const authStore = useAuthStore()

  if (to.meta.requiresAuth !== false && !authStore.isLoggedIn) {
    next('/login')
  } else if (to.meta.requiresAdmin && authStore.user?.role !== 'admin') {
    next('/positions')
  } else if (to.meta.requiresHrOrAdmin && !['admin', 'hr'].includes(authStore.user?.role)) {
    next('/positions')
  } else if (to.path === '/login' && authStore.isLoggedIn) {
    // 登录后根据角色跳转
    next(authStore.isHr ? '/hr' : '/positions')
  } else if (to.path === '/' || to.path === '/positions') {
    // HR 用户访问根路径或岗位列表时重定向到 HR 看板
    if (authStore.isHr) {
      next('/hr')
    } else {
      next()
    }
  } else {
    next()
  }
})

export default router
