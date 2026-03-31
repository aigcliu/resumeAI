<template>
  <div class="login-page">
    <div class="login-bg">
      <div class="bg-orb orb-1"></div>
      <div class="bg-orb orb-2"></div>
      <div class="bg-orb orb-3"></div>
    </div>
    <div class="login-card">
      <div class="login-header">
        <div class="logo-icon">
          <svg viewBox="0 0 32 32" fill="none">
            <path d="M8 4h10.5L24 9.5V26a2 2 0 01-2 2H8a2 2 0 01-2-2V6a2 2 0 012-2z" fill="rgba(255,255,255,0.2)" stroke="white" stroke-width="1.3"/>
            <path d="M18.5 4V8a1.5 1.5 0 001.5 1.5H24" stroke="white" stroke-width="1.3" stroke-linecap="round"/>
            <rect class="scan-line" x="9.5" y="13.5" width="10" height="1.3" rx=".65" fill="white" opacity=".75"/>
            <rect class="scan-line" x="9.5" y="17" width="7.5" height="1.3" rx=".65" fill="white" opacity=".5"/>
            <rect class="scan-line" x="9.5" y="20.5" width="9" height="1.3" rx=".65" fill="white" opacity=".35"/>
            <circle cx="22.5" cy="22.5" r="5.5" fill="#10b981"/>
            <path d="M19.8 22.5l1.8 1.8 3.5-3.5" stroke="white" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
        </div>
        <h1 class="login-title">Resume<span class="title-ai">AI</span></h1>
        <p class="login-subtitle">智能简历筛选系统</p>
      </div>
      <el-form ref="formRef" :model="form" :rules="rules" @submit.prevent="handleLogin" class="login-form">
        <el-form-item prop="username">
          <el-input v-model="form.username" placeholder="用户名" size="large" prefix-icon="User" />
        </el-form-item>
        <el-form-item prop="password">
          <el-input v-model="form.password" type="password" placeholder="密码" size="large"
            prefix-icon="Lock" show-password @keyup.enter="handleLogin" />
        </el-form-item>
        <el-button type="primary" size="large" :loading="loading" class="login-btn" @click="handleLogin">
          登 录
        </el-button>
      </el-form>
      <p class="powered-by">Powered by <a href="https://www.paddleocr.com" target="_blank" rel="noopener">PaddleOCR</a></p>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { ElMessage } from 'element-plus'

const router = useRouter()
const authStore = useAuthStore()
const formRef = ref()
const loading = ref(false)
const form = reactive({ username: '', password: '' })
const rules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

async function handleLogin() {
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  loading.value = true
  try {
    await authStore.login(form.username, form.password)
    ElMessage.success('登录成功')
    router.push('/positions')
  } catch (e) {
    const msg = e?.response?.data?.detail || '用户名或密码错误'
    ElMessage.error(msg)
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  position: relative;
  overflow: hidden;
  background: linear-gradient(135deg, #f0f5ff 0%, #e8f4f8 50%, #f5f7fa 100%);
}
.login-bg {
  position: absolute;
  inset: 0;
  z-index: 0;
}
.bg-orb {
  position: absolute;
  border-radius: 50%;
  filter: blur(80px);
  opacity: 0.4;
}
.orb-1 {
  width: 500px; height: 500px;
  background: #93c5fd;
  top: -150px; right: -100px;
  animation: float 8s ease-in-out infinite;
}
.orb-2 {
  width: 400px; height: 400px;
  background: #67e8f9;
  bottom: -100px; left: -100px;
  animation: float 10s ease-in-out infinite reverse;
}
.orb-3 {
  width: 300px; height: 300px;
  background: #86efac;
  top: 50%; left: 50%;
  transform: translate(-50%, -50%);
  animation: float 12s ease-in-out infinite;
}
@keyframes float {
  0%, 100% { transform: translate(0, 0); }
  33% { transform: translate(30px, -30px); }
  66% { transform: translate(-20px, 20px); }
}
.login-card {
  position: relative; z-index: 1;
  width: 420px;
  background: rgba(255, 255, 255, 0.9);
  backdrop-filter: blur(24px);
  border: 1px solid rgba(255, 255, 255, 0.6);
  border-radius: var(--radius-lg);
  padding: 48px 40px 40px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.08);
}
.login-header {
  text-align: center;
  margin-bottom: 36px;
}
.logo-icon {
  width: 64px; height: 64px;
  background: linear-gradient(135deg, #3b82f6 0%, #0891b2 100%);
  border-radius: 16px;
  display: inline-flex;
  align-items: center; justify-content: center;
  margin-bottom: 20px;
  box-shadow: 0 6px 24px rgba(8, 145, 178, 0.3);
}
.logo-icon svg {
  width: 40px; height: 40px;
}
.logo-icon .scan-line {
  animation: scanPulse 2.5s ease-in-out infinite;
}
.logo-icon .scan-line:nth-child(4) { animation-delay: 0s; }
.logo-icon .scan-line:nth-child(5) { animation-delay: 0.3s; }
.logo-icon .scan-line:nth-child(6) { animation-delay: 0.6s; }
@keyframes scanPulse {
  0%, 100% { opacity: 0.3; }
  50% { opacity: 0.9; }
}
.login-title {
  font-size: 30px; font-weight: 600;
  color: #1e293b;
  margin-bottom: 4px;
  letter-spacing: -0.5px;
}
.title-ai {
  font-weight: 800;
  background: linear-gradient(135deg, #3b82f6, #0891b2);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}
.login-subtitle { color: var(--text-secondary); font-size: 14px; }
.powered-by {
  text-align: center;
  font-size: 11px;
  color: #c0c4cc;
  margin-top: 24px;
  letter-spacing: 0.2px;
}
.powered-by a {
  color: #a0a4b0;
  text-decoration: none;
  transition: color 0.2s;
}
.powered-by a:hover {
  color: #0891b2;
}
.login-form { margin-top: 8px; }
.login-form .el-form-item { margin-bottom: 22px; }
.login-btn {
  width: 100%; height: 46px;
  font-size: 16px; font-weight: 600;
  background: var(--accent-gradient) !important;
  border: none !important;
  border-radius: var(--radius-sm);
  margin-top: 4px;
}
.login-btn:hover { opacity: 0.9; }
</style>
