import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import api from '../api'

export const useAuthStore = defineStore('auth', () => {
  const token = ref(localStorage.getItem('token') || '')
  const user = ref(JSON.parse(localStorage.getItem('user') || 'null'))

  const isLoggedIn = computed(() => !!token.value)
  const isAdmin = computed(() => user.value?.role === 'admin')
  const isHr = computed(() => user.value?.role === 'hr')
  const canCreatePosition = computed(() => user.value?.role === 'admin' || user.value?.role === 'leader')

  async function login(username, password) {
    const res = await api.post('/api/auth/login', { username, password })
    token.value = res.data.access_token
    user.value = res.data.user
    localStorage.setItem('token', token.value)
    localStorage.setItem('user', JSON.stringify(user.value))
    // 设置 axios 默认 header
    api.defaults.headers.common['Authorization'] = `Bearer ${token.value}`
  }

  function logout() {
    token.value = ''
    user.value = null
    localStorage.removeItem('token')
    localStorage.removeItem('user')
    delete api.defaults.headers.common['Authorization']
  }

  async function initAuth() {
    if (token.value) {
      api.defaults.headers.common['Authorization'] = `Bearer ${token.value}`
      // 刷新用户信息，确保角色等数据是最新的
      try {
        const res = await api.get('/api/auth/me')
        user.value = res.data
        localStorage.setItem('user', JSON.stringify(res.data))
      } catch {
        // token 无效则清除登录态
        logout()
      }
    }
  }

  return { token, user, isLoggedIn, isAdmin, isHr, canCreatePosition, login, logout, initAuth }
})
