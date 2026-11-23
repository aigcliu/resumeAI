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
    meta: { requiresAuth: true, requiresHr: true },
  },
  // Admin 页面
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
    redirect: '/manager/dashboard',
  },
  {
    path: '/admin/org',
    name: 'OrgManage',
    component: () => import('../views/OrgManageView.vue'),
    meta: { requiresAuth: true, requiresAdmin: true },
  },
  {
    path: '/admin/hr-permissions',
    name: 'HrPermissions',
    component: () => import('../views/HrPermissionView.vue'),
    meta: { requiresAuth: true, requiresAdminOrManager: true },
  },
  // Manager 工作台
  {
    path: '/manager/dashboard',
    name: 'ManagerDashboard',
    component: () => import('../views/ManagerDashboardView.vue'),
    meta: { requiresAuth: true, requiresAdminOrManager: true },
  },
  {
    path: '/manager/users',
    name: 'ManagerUsers',
    component: () => import('../views/ManagerUserView.vue'),
    meta: { requiresAuth: true, requiresManagerOrAdmin: true },
  },
  // Leader 面试看板
  {
    path: '/leader/interview-board',
    name: 'LeaderInterviewBoard',
    component: () => import('../views/LeaderInterviewBoardView.vue'),
    meta: { requiresAuth: true, requiresLeader: true },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to, from, next) => {
  const authStore = useAuthStore()
  const role = authStore.user?.role

  if (to.meta.requiresAuth !== false && !authStore.isLoggedIn) {
    next('/login')
  } else if (to.meta.requiresAdmin && role !== 'admin') {
    next('/positions')
  } else if (to.meta.requiresAdminOrManager && !['admin', 'manager'].includes(role)) {
    next('/positions')
  } else if (to.meta.requiresManagerOrAdmin && !['admin', 'manager', 'leader'].includes(role)) {
    next('/positions')
  } else if (to.meta.requiresHr && !authStore.hasHrPermission) {
    next('/positions')
  } else if (to.meta.requiresLeader && role !== 'leader') {
    next('/positions')
  } else if (to.path === '/login' && authStore.isLoggedIn) {
    // 登录后根据角色跳转
    if (role === 'manager') next('/manager/dashboard')
    else next('/positions')
  } else {
    next()
  }
})

export default router
