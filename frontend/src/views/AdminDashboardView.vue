<template>
  <div class="dashboard-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">系统监控</h2>
        <p class="page-desc">系统运行状态与数据统计</p>
      </div>
    </div>

    <!-- 统计卡片 -->
    <div class="stats-grid" v-loading="statsLoading">
      <div class="stat-card" v-for="s in statCards" :key="s.label">
        <div class="stat-icon" :style="{ background: s.bg }">
          <el-icon :size="22"><component :is="s.icon" /></el-icon>
        </div>
        <div class="stat-info">
          <span class="stat-val">{{ s.value }}</span>
          <span class="stat-lbl">{{ s.label }}</span>
        </div>
      </div>
    </div>

    <!-- 邮件拉取状态 -->
    <div class="section-card">
      <div class="section-header">
        <h3 class="section-title">邮件拉取服务</h3>
        <el-button type="primary" size="small" :loading="fetching" @click="handleFetchNow">
          <el-icon><Refresh /></el-icon>立即拉取
        </el-button>
      </div>
      <div class="email-status" v-loading="emailLoading">
        <div class="status-item">
          <span class="status-label">运行状态</span>
          <el-tag :type="emailStatus.running ? 'success' : 'danger'" effect="dark" size="small">
            {{ emailStatus.running ? '运行中' : '已停止' }}
          </el-tag>
        </div>
        <div class="status-item">
          <span class="status-label">拉取间隔</span>
          <span class="status-val">{{ emailStatus.fetch_interval_minutes || '-' }} 分钟</span>
        </div>
        <div class="status-item">
          <span class="status-label">上次拉取</span>
          <span class="status-val">{{ emailStatus.last_fetch_time ? fmtTime(emailStatus.last_fetch_time) : '暂无' }}</span>
        </div>
        <div class="status-item">
          <span class="status-label">下次拉取</span>
          <span class="status-val">{{ emailStatus.next_fetch_time ? fmtTime(emailStatus.next_fetch_time) : '暂无' }}</span>
        </div>
      </div>
    </div>

    <!-- 拉取日志 -->
    <div class="section-card">
      <h3 class="section-title">最近拉取日志</h3>
      <el-table :data="fetchLogs" stripe style="width:100%" size="small">
        <el-table-column prop="email_uid" label="邮件UID" width="120" show-overflow-tooltip />
        <el-table-column prop="subject" label="邮件主题" min-width="250" show-overflow-tooltip />
        <el-table-column label="状态" width="100" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="logTagType(row.status)" effect="plain">{{ logLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="attachment_count" label="附件数" width="80" align="center" />
        <el-table-column label="时间" width="170">
          <template #default="{ row }">{{ fmtTime(row.fetch_time) }}</template>
        </el-table-column>
        <el-table-column prop="error_message" label="错误信息" min-width="200" show-overflow-tooltip />
      </el-table>
      <div v-if="!fetchLogs.length" class="no-logs">暂无拉取记录</div>
      <el-pagination
        v-if="logTotal > logPageSize"
        class="log-pagination"
        layout="total, prev, pager, next"
        :total="logTotal"
        :page-size="logPageSize"
        :current-page="logPage"
        @current-change="handleLogPageChange"
      />
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import api from '../api'

const statsLoading = ref(false)
const emailLoading = ref(false)
const fetching = ref(false)
const stats = ref({})
const emailStatus = ref({})
const fetchLogs = ref([])
const logTotal = ref(0)
const logPage = ref(1)
const logPageSize = 25

const statCards = computed(() => [
  { label: '活跃岗位', value: stats.value.active_positions ?? '-', icon: 'Briefcase', bg: 'linear-gradient(135deg,#6366f1,#818cf8)' },
  { label: '候选人总数', value: stats.value.total_candidates ?? '-', icon: 'User', bg: 'linear-gradient(135deg,#06b6d4,#67e8f9)' },
  { label: '待筛选', value: stats.value.pending_candidates ?? '-', icon: 'Clock', bg: 'linear-gradient(135deg,#f59e0b,#fbbf24)' },
  { label: '今日新增', value: stats.value.today_new_candidates ?? '-', icon: 'TrendCharts', bg: 'linear-gradient(135deg,#10b981,#6ee7b7)' },
  { label: '已通过', value: stats.value.approved_candidates ?? '-', icon: 'SuccessFilled', bg: 'linear-gradient(135deg,#22c55e,#86efac)' },
  { label: '已淘汰', value: stats.value.rejected_candidates ?? '-', icon: 'CircleCloseFilled', bg: 'linear-gradient(135deg,#ef4444,#fca5a5)' },
])

const fmtTime = iso => iso ? new Date(iso).toLocaleString('zh-CN') : ''
const logTagType = s => ({ success:'success', failed:'danger', no_attachment:'warning' })[s] || 'info'
const logLabel = s => ({ success:'成功', failed:'失败', no_attachment:'无附件' })[s] || s

async function fetchStats() {
  statsLoading.value = true
  try {
    const res = await api.get('/api/system/stats', {
      params: { log_page: logPage.value, log_page_size: logPageSize }
    })
    stats.value = res.data
    fetchLogs.value = res.data.recent_fetch_logs || []
    logTotal.value = res.data.fetch_log_total || 0
  } finally { statsLoading.value = false }
}

function handleLogPageChange(page) {
  logPage.value = page
  fetchStats()
}

async function fetchEmailStatus() {
  emailLoading.value = true
  try { emailStatus.value = (await api.get('/api/system/email-status')).data } finally { emailLoading.value = false }
}

async function handleFetchNow() {
  fetching.value = true
  try {
    const res = await api.post('/api/system/fetch-now', null, { timeout: 300000 })
    ElMessage.success(res.data.message || '拉取完成')
    fetchStats()
    fetchEmailStatus()
  } finally { fetching.value = false }
}

onMounted(() => { fetchStats(); fetchEmailStatus() })
</script>

<style scoped>
.page-header { margin-bottom: 24px; }
.page-title { font-size: 22px; font-weight: 700; margin-bottom: 4px; }
.page-desc { color: var(--text-secondary); font-size: 14px; }

.stats-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 16px; margin-bottom: 24px; }
.stat-card {
  background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-md);
  padding: 20px; display: flex; align-items: center; gap: 16px;
  transition: all 0.2s;
}
.stat-card:hover { border-color: var(--border-light); transform: translateY(-1px); }
.stat-icon {
  width: 48px; height: 48px; border-radius: 12px; display: flex;
  align-items: center; justify-content: center; color: #fff; flex-shrink: 0;
}
.stat-val { font-size: 24px; font-weight: 700; display: block; font-variant-numeric: tabular-nums; }
.stat-lbl { font-size: 13px; color: var(--text-secondary); }

.section-card {
  background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-md);
  padding: 24px; margin-bottom: 20px;
}
.section-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
.section-title { font-size: 16px; font-weight: 600; margin-bottom: 16px; }
.section-header .section-title { margin-bottom: 0; }

.email-status { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 16px; }
.status-item { display: flex; flex-direction: column; gap: 6px; }
.status-label { font-size: 12px; color: var(--text-muted); }
.status-val { font-size: 14px; font-weight: 500; }

.no-logs { text-align: center; padding: 40px 0; color: var(--text-muted); font-size: 14px; }
.log-pagination { margin-top: 16px; justify-content: flex-end; }
</style>
