import axios from 'axios'
import { ElMessage } from 'element-plus'

const api = axios.create({
  baseURL: '',
  timeout: 30000,
})

// 请求拦截器：注入 token
api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token')
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  },
  (error) => Promise.reject(error)
)

// 响应拦截器：统一错误处理
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const status = error.response?.status
    const data = error.response?.data

    // 允许调用方标记跳过全局错误提示
    const skipToast = error.config?._skipErrorToast

    // 如果是 blob 类型响应的错误，尝试解析 JSON
    if (data instanceof Blob) {
      try {
        const text = await data.text()
        const json = JSON.parse(text)
        error.response.data = json
        const message = json?.detail || error.message
        if (status === 401) {
          localStorage.removeItem('token')
          localStorage.removeItem('user')
          window.location.href = '/login'
        } else if (!skipToast) {
          ElMessage.error(message || '请求失败')
        }
        return Promise.reject(error)
      } catch {
        // 解析失败，说明是真正的二进制错误
      }
    }

    const message = error.response?.data?.detail || error.message

    if (status === 401) {
      localStorage.removeItem('token')
      localStorage.removeItem('user')
      window.location.href = '/login'
    } else if (!skipToast) {
      if (status === 403) {
        ElMessage.error('权限不足')
      } else if (status >= 500) {
        ElMessage.error('服务器错误，请稍后重试')
      } else {
        ElMessage.error(message || '请求失败')
      }
    }

    return Promise.reject(error)
  }
)

export default api
