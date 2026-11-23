<template>
  <div class="app-container">
    <AppHeader v-if="authStore.isLoggedIn" />
    <main class="app-main" :class="{ 'no-header': !authStore.isLoggedIn }">
      <router-view v-slot="{ Component }">
        <transition name="fade" mode="out-in">
          <component :is="Component" />
        </transition>
      </router-view>
    </main>
    <footer v-if="authStore.isLoggedIn" class="app-footer">
      Powered by <a href="https://www.paddleocr.com" target="_blank" rel="noopener">PaddleOCR</a>
    </footer>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { useAuthStore } from './stores/auth'
import { ElMessageBox, ElMessage } from 'element-plus'
import AppHeader from './components/AppHeader.vue'
import api from './api'

const authStore = useAuthStore()
let eventSource = null

onMounted(() => {
  authStore.initAuth()
  // 启动 SSE 监听
  startSSE()
})

onUnmounted(() => {
  stopSSE()
})

function startSSE() {
  const token = localStorage.getItem('token')
  if (!token) return
  
  eventSource = new EventSource(`/api/events?token=${encodeURIComponent(token)}`)
  
  eventSource.onmessage = async (event) => {
    try {
      const msg = JSON.parse(event.data)
      if (msg.type === 'duplicate_candidate') {
        handleDuplicateCandidate(msg.data)
      } else if (msg.type === 'new_notification') {
        window.dispatchEvent(new CustomEvent('sse-notification', { detail: msg.data }))
      }
    } catch (e) {
      // 忽略解析错误
    }
  }
  
  eventSource.onerror = () => {
    // 连接失败时重试
    setTimeout(() => {
      if (authStore.isLoggedIn) {
        startSSE()
      }
    }, 5000)
  }
}

function stopSSE() {
  if (eventSource) {
    eventSource.close()
    eventSource = null
  }
}

async function handleDuplicateCandidate(data) {
  const { candidate_id, name, school, existing_id } = data
  
  try {
    await ElMessageBox.confirm(
      `候选人「${name}」（${school}）与现有候选人 #${existing_id} 重复，是否删除此重复候选人？`,
      '发现重复候选人',
      { confirmButtonText: '删除', cancelButtonText: '保留', type: 'warning' }
    )
    
    // 用户确认删除
    await api.delete(`/api/candidates/${candidate_id}`)
    ElMessage.success('已删除重复候选人')
    
    // 刷新页面数据
    window.location.reload()
  } catch (e) {
    // 用户取消或删除失败，不做处理
    if (e !== 'cancel') {
      console.error('删除候选人失败:', e)
    }
  }
}
</script>

<style scoped>
.app-container {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}
.app-main {
  flex: 1;
  padding: 24px 32px;
  margin-top: 60px;
  max-width: 1440px;
  width: 100%;
  margin-left: auto;
  margin-right: auto;
}
.app-main.no-header {
  margin-top: 0;
  padding: 0;
  max-width: none;
}
.app-footer {
  text-align: center;
  padding: 20px 0 16px;
  font-size: 11px;
  color: #c8cbd0;
  letter-spacing: 0.2px;
}
.app-footer a {
  color: #b0b4ba;
  text-decoration: none;
  transition: color 0.2s;
}
.app-footer a:hover {
  color: #0891b2;
}
@media (max-width: 768px) {
  .app-main {
    padding: 12px 12px;
  }
}
</style>
