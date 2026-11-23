<template>
  <div class="hr-page">
    <!-- 看板统计 -->
    <div class="dashboard-row" v-loading="statsLoading">
      <div class="stat-card pending" :class="{ active: filter === '待跟进面试' }" @click="setFilter('待跟进面试')">
        <div class="stat-main">
          <span class="stat-num">{{ stats.total_pending }}</span>
          <span class="stat-label">待跟进面试</span>
        </div>
        <span class="stat-badge" :class="{ dim: !stats.today_pending }">+{{ stats.today_pending || 0 }} 今日</span>
      </div>
      <div class="stat-card scheduled" :class="{ active: filter === '已跟进面试' }" @click="setFilter('已跟进面试')">
        <div class="stat-main">
          <span class="stat-num">{{ stats.total_scheduled }}</span>
          <span class="stat-label">已跟进面试</span>
        </div>
        <span class="stat-badge" :class="{ dim: !stats.today_scheduled }">+{{ stats.today_scheduled || 0 }} 今日</span>
      </div>
      <div class="stat-card locked" :class="{ active: filter === '被其他部门锁定' }" @click="setFilter('被其他部门锁定')">
        <div class="stat-main">
          <span class="stat-num">{{ stats.total_locked }}</span>
          <span class="stat-label">被其他部门锁定</span>
        </div>
        <span class="stat-badge" :class="{ dim: !stats.today_locked }">+{{ stats.today_locked || 0 }} 今日</span>
      </div>
      <div v-for="(count, status) in stats.other_statuses" :key="status"
        class="stat-card other" :class="{ active: filter === status }" @click="setFilter(status)">
        <div class="stat-main">
          <span class="stat-num">{{ count }}</span>
          <span class="stat-label">{{ status }}</span>
        </div>
        <span class="stat-badge" :class="{ dim: !stats.today_other_statuses?.[status] }">+{{ stats.today_other_statuses?.[status] || 0 }} 今日</span>
      </div>
    </div>

    <!-- 筛选栏 -->
    <div class="filter-bar">
      <div class="filter-left">
        <el-radio-group v-model="filter" @change="onFilterChange">
          <el-radio-button value="">全部</el-radio-button>
          <el-radio-button v-for="s in allStatuses" :key="s" :value="s">{{ s }}</el-radio-button>
        </el-radio-group>
      </div>
      <div class="filter-right">
        <el-select v-model="positionFilter" placeholder="按岗位筛选" clearable size="small"
          style="width:180px" @change="onFilterChange">
          <el-option v-for="p in positions" :key="p.id" :label="p.title" :value="p.id" />
        </el-select>
        <el-select v-model="cityFilter" placeholder="期望城市" clearable size="small"
          style="width:120px" @change="onFilterChange" v-if="cityOptions.length">
          <el-option v-for="c in cityOptions" :key="c" :label="c" :value="c" />
        </el-select>
        <el-input v-model="searchName" placeholder="搜索姓名" clearable size="small"
          style="width:160px" @clear="onFilterChange" @keyup.enter="onFilterChange" @input="onSearchInput">
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
      </div>
    </div>

    <!-- 选中候选人时显示下载按钮 -->
    <div class="action-bar" v-if="selectedIds.length">
      <el-button size="small" @click="handleBatchDownload">
        <el-icon><Download /></el-icon>{{ selectedIds.length === 1 ? '下载简历' : `批量下载简历 (${selectedIds.length})` }}
      </el-button>
    </div>

    <!-- 候选人表格 -->
    <div class="table-wrapper" v-loading="loading">
      <el-table :data="candidates" stripe row-key="candidate_id" @selection-change="onSelectionChange" class="hr-table" :show-overflow-tooltip="false">
        <el-table-column type="selection" width="45" align="center" />
        <el-table-column type="index" label="序号" width="65" align="center" fixed />
        <el-table-column label="姓名" width="80" align="center">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetail(row)">{{ row.name }}</el-button>
          </template>
        </el-table-column>
        <el-table-column label="期望城市" width="90" align="center">
          <template #default="{ row }">
            <span v-if="row.expected_city">{{ row.expected_city }}</span>
            <span v-else class="muted">-</span>
          </template>
        </el-table-column>
        <el-table-column label="面试岗位" min-width="180" align="center">
          <template #default="{ row }">
            <span>{{ row.position_title }}</span>
          </template>
        </el-table-column>
        <el-table-column label="一面面试官" width="100" align="center">
          <template #default="{ row }"><span>{{ row.interviewer_round1 || '-' }}</span></template>
        </el-table-column>
        <el-table-column label="二面面试官" width="100" align="center">
          <template #default="{ row }"><span>{{ row.interviewer_round2 || '-' }}</span></template>
        </el-table-column>
        <el-table-column label="三面面试官" width="100" align="center">
          <template #default="{ row }"><span>{{ row.interviewer_round3 || '-' }}</span></template>
        </el-table-column>
        <el-table-column label="状态" min-width="140" align="center">
          <template #default="{ row }">
            <span :class="{'status-stale': isStaleFollowUp(row)}">
              {{ row.interview_status || '待跟进面试' }}
              <span v-if="isStaleFollowUp(row)" class="stale-badge">超2天</span>
            </span>
          </template>
        </el-table-column>
        <el-table-column label="团队经理" width="100" align="center">
          <template #default="{ row }"><span>{{ row.team_manager || '-' }}</span></template>
        </el-table-column>
        <el-table-column label="进入面试安排时间" width="140" align="center">
          <template #default="{ row }">
            <span v-if="row.reviewed_at" class="muted">{{ formatTime(row.reviewed_at) }}</span>
            <span v-else class="muted">-</span>
          </template>
        </el-table-column>
      </el-table>
      <div v-if="!loading && !candidates.length" class="empty-state">
        <el-icon :size="48" color="var(--text-muted)"><Document /></el-icon>
        <p>暂无候选人数据</p>
      </div>
    </div>

    <!-- 分页 -->
    <div class="pagination-wrapper" v-if="totalCandidates > pageSize">
      <el-pagination
        v-model:current-page="currentPage"
        :page-size="pageSize"
        :total="totalCandidates"
        layout="total, prev, pager, next"
        @current-change="onPageChange"
      />
    </div>

    <!-- 候选人详情抽屉（只读） -->
    <el-drawer v-model="drawerVisible" :title="drawerRow?.name || '候选人详情'" size="55%" direction="rtl" :destroy-on-close="false">
      <template #header>
        <div class="drawer-header" v-if="drawerRow">
          <span class="drawer-title">{{ drawerRow.name }}</span>
          <el-button size="small" @click="dlResume(drawerRow)"><el-icon><Download /></el-icon>下载简历</el-button>
        </div>
      </template>
      <template v-if="drawerRow">
        <!-- 只读信息区 -->
        <div class="drawer-toolbar">
          <div class="hr-info-row" style="border-top:none;margin-top:0;padding-top:0">
            <div class="hr-info-item">
              <span class="hr-ctrl-label">面试进度</span>
              <span class="status-value">{{ drawerRow.interview_status || '待跟进面试' }}</span>
            </div>
            <div class="hr-info-item">
              <span class="hr-ctrl-label">面试岗位</span>
              <span>{{ drawerRow.position_title }}</span>
            </div>
            <div class="hr-info-item">
              <span class="hr-ctrl-label">面试官</span>
              <div class="hr-int-vertical">
                <span v-if="drawerRow.interviewer_round1" class="int-line">一面: {{ drawerRow.interviewer_round1 }}</span>
                <span v-if="drawerRow.interviewer_round2" class="int-line">二面: {{ drawerRow.interviewer_round2 }}</span>
                <span v-if="drawerRow.interviewer_round3" class="int-line">三面: {{ drawerRow.interviewer_round3 }}</span>
                <span v-if="!drawerRow.interviewer_round1 && !drawerRow.interviewer_round2 && !drawerRow.interviewer_round3" class="muted">未安排</span>
              </div>
            </div>
          </div>
        </div>
        <!-- 主体内容 -->
        <div class="drawer-layout">
          <div class="drawer-info">
            <div class="drawer-card" v-if="drawerDetail?.job_match_score !== undefined">
              <div class="sec-title"><el-icon><Briefcase /></el-icon>岗位匹配评估</div>
              <div class="score-row">
                <span class="score-label">岗位匹配度</span>
                <ScoreBar :score="drawerDetail.job_match_score" />
              </div>
              <template v-if="drawerDetail.job_match_reason">
                <template v-if="parseReason(drawerDetail.job_match_reason)?.pros">
                  <div class="reason-group reason-pros">
                    <span class="reason-tag tag-pro">✔ 推荐理由</span>
                    <ul><li v-for="(p, i) in parseReason(drawerDetail.job_match_reason).pros" :key="i">{{ p }}</li></ul>
                  </div>
                  <div class="reason-group reason-cons" v-if="parseReason(drawerDetail.job_match_reason).cons.length">
                    <span class="reason-tag tag-con">✘ 不足之处</span>
                    <ul><li v-for="(p, i) in parseReason(drawerDetail.job_match_reason).cons" :key="i">{{ p }}</li></ul>
                  </div>
                </template>
                <ul class="reason-list" v-else>
                  <li v-for="(p, i) in parseReason(drawerDetail.job_match_reason).plain" :key="i">{{ p }}</li>
                </ul>
              </template>
              <div class="score-row" style="margin-top: 8px;">
                <span class="score-label">能力得分</span>
                <ScoreBar :score="drawerDetail.ability_score" />
              </div>
              <template v-if="drawerDetail.ability_reason">
                <template v-if="parseReason(drawerDetail.ability_reason)?.pros">
                  <div class="reason-group reason-pros">
                    <span class="reason-tag tag-pro">✔ 推荐理由</span>
                    <ul><li v-for="(p, i) in parseReason(drawerDetail.ability_reason).pros" :key="i">{{ p }}</li></ul>
                  </div>
                  <div class="reason-group reason-cons" v-if="parseReason(drawerDetail.ability_reason).cons.length">
                    <span class="reason-tag tag-con">✘ 不足之处</span>
                    <ul><li v-for="(p, i) in parseReason(drawerDetail.ability_reason).cons" :key="i">{{ p }}</li></ul>
                  </div>
                </template>
                <ul class="reason-list" v-else>
                  <li v-for="(p, i) in parseReason(drawerDetail.ability_reason).plain" :key="i">{{ p }}</li>
                </ul>
              </template>
              <div class="info-grid">
                <div class="info-item">
                  <span class="info-label">学校档次</span>
                  <el-tag size="small" effect="plain">{{ drawerDetail.school_level || '-' }}</el-tag>
                </div>
                <div class="info-item">
                  <span class="info-label">优先级</span>
                  <el-tag size="small" effect="dark" :type="prioTag(drawerDetail.candidate_priority)">{{ drawerDetail.candidate_priority || '-' }}</el-tag>
                </div>
                <div class="info-item">
                  <span class="info-label">建议</span>
                  <span class="sug-text">{{ drawerDetail.suggestion || '-' }}</span>
                </div>
              </div>
            </div>
            <div class="drawer-card" v-if="drawerDetail?.education?.length">
              <div class="sec-title"><el-icon><School /></el-icon>学历信息</div>
              <div class="edu-item" v-for="(e, i) in drawerDetail.education" :key="i">
                <div class="edu-degree">{{ e.degree }}</div>
                <div><span class="edu-school">{{ e.school }}</span><span class="edu-major">{{ e.major }}</span></div>
              </div>
            </div>
            <div class="drawer-card" v-if="drawerDetail?.work_experience?.length">
              <div class="sec-title"><el-icon><OfficeBuilding /></el-icon>工作经历</div>
              <div class="work-item" v-for="(w, i) in drawerDetail.work_experience" :key="i">
                <div class="work-head"><span class="work-co">{{ w.company }}</span><span class="work-pos">{{ w.position }}</span></div>
                <p class="work-desc">{{ w.description }}</p>
              </div>
            </div>
            <!-- 操作记录（只读，无评论输入） -->
            <div class="drawer-card">
              <div class="sec-title"><el-icon><ChatDotRound /></el-icon>操作记录</div>
              <div v-if="followUpsLoading" class="muted" style="text-align:center;padding:16px;">加载中...</div>
              <div v-else-if="!followUps.length" class="muted" style="text-align:center;padding:16px;">暂无记录</div>
              <div v-else class="follow-up-timeline">
                <div v-for="fu in followUps" :key="fu.id" :class="['fu-item', fu.action_type === 'comment' ? 'fu-comment' : 'fu-action']">
                  <div class="fu-header">
                    <span class="fu-user">{{ fu.user_name || '系统' }}</span>
                    <span class="fu-time">{{ formatTime(fu.created_at) }}</span>
                  </div>
                  <div v-if="fu.action_type === 'comment'" class="fu-bubble">{{ fu.new_value }}</div>
                  <div v-else class="fu-desc">
                    <el-tag size="small" effect="plain">{{ actionLabel(fu.action_type) }}</el-tag>
                    <span v-if="fu.old_value && fu.new_value">{{ fu.old_value }} → {{ fu.new_value }}</span>
                    <span v-else-if="fu.new_value">{{ fu.new_value }}</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
          <!-- 右侧完整简历 -->
          <div class="drawer-resume">
            <div class="drawer-card">
              <div class="sec-title"><el-icon><Document /></el-icon>完整简历</div>
              <div v-if="drawerDetail?.resume_markdown" class="resume-content" v-html="renderedResume"></div>
              <div v-else class="empty-resume">
                <el-icon :size="36" color="#9ca3af"><Document /></el-icon>
                <p>简历内容暂未解析</p>
              </div>
            </div>
          </div>
        </div>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Download, Document, Search, School, OfficeBuilding, Briefcase, ChatDotRound } from '@element-plus/icons-vue'
import { parseReason, prioTag } from '../utils/candidate'
import MarkdownIt from 'markdown-it'
import api from '../api'
import ScoreBar from '../components/ScoreBar.vue'

const md = new MarkdownIt({ html: true, breaks: true })

function isStaleFollowUp(row) {
  if (row.interview_status !== '已跟进面试') return false
  const statusTime = row.interview_status_updated_at || row.reviewed_at
  if (!statusTime) return false
  const updated = new Date(statusTime)
  const diffDays = Math.floor((new Date() - updated) / 86400000)
  return diffDays >= 2
}

const route = useRoute()
const router = useRouter()

const statsLoading = ref(false)
const loading = ref(false)
const stats = ref({
  total_pending: 0, total_scheduled: 0, total_locked: 0,
  today_pending: 0, today_scheduled: 0, today_locked: 0,
  other_statuses: {}, today_other_statuses: {},
})
const candidates = ref([])
const totalCandidates = ref(0)
const currentPage = ref(1)
const pageSize = ref(50)
const filter = ref(route.query.interview_status || '')
const searchName = ref(route.query.search || '')
const positionFilter = ref(route.query.position_id ? parseInt(route.query.position_id) : '')
const positions = ref([])
const allStatuses = ref(['待跟进面试', '已跟进面试', '被其他部门锁定'])
const selectedIds = ref([])
const cityFilter = ref('')
const cityOptions = ref([])

// 抽屉
const drawerVisible = ref(false)
const drawerRow = ref(null)
const drawerDetail = ref(null)
const followUps = ref([])
const followUpsLoading = ref(false)
const renderedResume = computed(() => drawerDetail.value?.resume_markdown ? md.render(drawerDetail.value.resume_markdown) : '')

function formatTime(isoString) {
  if (!isoString) return ''
  const d = new Date(isoString)
  const diff = new Date() - d
  const minutes = Math.floor(diff / 60000)
  const hours = Math.floor(diff / 3600000)
  const days = Math.floor(diff / 86400000)
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes}分钟前`
  if (hours < 24) return `${hours}小时前`
  if (days < 7) return `${days}天前`
  return d.toLocaleDateString('zh-CN')
}

const ACTION_LABELS = { status: '状态变更', interviewer: '面试官', interview_status: '面试进度', hr_remark: 'HR备注', transfer: '流转', comment: '评论' }
function actionLabel(type) { return ACTION_LABELS[type] || type }

function updateQuery() {
  const query = {}
  if (filter.value) query.interview_status = filter.value
  if (searchName.value) query.search = searchName.value
  if (positionFilter.value) query.position_id = positionFilter.value
  router.replace({ query })
}

function onFilterChange() { currentPage.value = 1; updateQuery(); fetchCandidates() }
function onPageChange(page) { currentPage.value = page; fetchCandidates() }
function setFilter(val) { filter.value = filter.value === val ? '' : val; currentPage.value = 1; fetchCandidates() }

let searchTimer = null
function onSearchInput() { clearTimeout(searchTimer); searchTimer = setTimeout(onFilterChange, 400) }

async function fetchStats() {
  statsLoading.value = true
  try {
    const res = await api.get('/api/leader/interview-board/stats')
    stats.value = res.data
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '获取看板数据失败')
  } finally { statsLoading.value = false }
}

async function fetchCandidates() {
  loading.value = true
  try {
    const params = { page: currentPage.value, page_size: pageSize.value }
    if (filter.value) params.interview_status = filter.value
    if (searchName.value.trim()) params.search = searchName.value.trim()
    if (positionFilter.value) params.position_id = positionFilter.value
    if (cityFilter.value) params.city = cityFilter.value
    const res = await api.get('/api/leader/interview-board/candidates', { params })
    candidates.value = res.data.items
    totalCandidates.value = res.data.total
    if (res.data.cities) cityOptions.value = res.data.cities
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '获取候选人列表失败')
  } finally { loading.value = false }
}

async function fetchPositions() {
  try {
    const res = await api.get('/api/leader/interview-board/positions')
    positions.value = res.data
  } catch {}
}

async function openDetail(row) {
  drawerRow.value = row
  drawerVisible.value = true
  drawerDetail.value = null
  followUps.value = []
  try {
    const res = await api.get(`/api/candidates/${row.candidate_id}`)
    drawerDetail.value = res.data
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '获取候选人详情失败')
  }
  try {
    const res = await api.get(`/api/candidates/${row.candidate_id}/follow-ups`)
    followUps.value = res.data
  } catch {}
}

async function dlResume(row) {
  try {
    const res = await api.get(`/api/candidates/${row.candidate_id}/resume/download`, { responseType: 'blob' })
    const disposition = res.headers['content-disposition'] || ''
    const match = disposition.match(/filename\*?=(?:UTF-8'')?(.+)/i)
    const filename = match ? decodeURIComponent(match[1]) : `简历_${row.name}.pdf`
    const url = URL.createObjectURL(res.data)
    const a = document.createElement('a')
    a.href = url; a.download = filename; a.click()
    URL.revokeObjectURL(url)
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '下载简历失败')
  }
}

const onSelectionChange = rows => { selectedIds.value = rows.map(r => r.candidate_id) }

async function handleBatchDownload() {
  if (!selectedIds.value.length) return
  if (selectedIds.value.length === 1) {
    const row = candidates.value.find(c => c.candidate_id === selectedIds.value[0])
    if (row) dlResume(row)
    return
  }
  try {
    const now = new Date()
    const ts = `${now.getFullYear()}${String(now.getMonth()+1).padStart(2,'0')}${String(now.getDate()).padStart(2,'0')}${String(now.getHours()).padStart(2,'0')}${String(now.getMinutes()).padStart(2,'0')}`
    const res = await api.post('/api/candidates/batch-download', { candidate_ids: selectedIds.value }, { responseType: 'blob' })
    const url = URL.createObjectURL(res.data)
    const a = document.createElement('a')
    a.href = url; a.download = `面试简历_${ts}.zip`; a.click()
    URL.revokeObjectURL(url)
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '批量下载失败')
  }
}

onMounted(() => {
  fetchStats()
  fetchCandidates()
  fetchPositions()
})
</script>

<style scoped>
.hr-page { max-width: 1400px; }
.dashboard-row { display: flex; flex-wrap: wrap; gap: 14px; margin-bottom: 24px; }
.stat-card { position: relative; background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-md); padding: 20px 16px 16px; cursor: pointer; transition: all 0.2s; overflow: hidden; min-width: 180px; flex: 1; }
.stat-card::before { content: ''; position: absolute; top: 0; left: 0; right: 0; height: 3px; }
.stat-card:hover { transform: translateY(-2px); box-shadow: 0 4px 16px rgba(0,0,0,0.08); }
.stat-card.active { border-color: var(--accent-primary); box-shadow: 0 0 0 2px rgba(59,130,246,0.15); }
.stat-main { display: flex; flex-direction: column; gap: 4px; }
.stat-num { font-size: 30px; font-weight: 700; font-variant-numeric: tabular-nums; line-height: 1.1; }
.stat-label { font-size: 13px; color: var(--text-secondary); }
.stat-badge { position: absolute; top: 8px; right: 8px; font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 10px; line-height: 1.4; }
.stat-badge.dim { opacity: 0.4; }
.stat-card.pending::before { background: #2563eb; }
.stat-card.pending .stat-num { color: #2563eb; }
.stat-card.pending .stat-badge { background: #eff6ff; color: #2563eb; }
.stat-card.scheduled::before { background: #16a34a; }
.stat-card.scheduled .stat-num { color: #16a34a; }
.stat-card.scheduled .stat-badge { background: #f0fdf4; color: #16a34a; }
.stat-card.locked::before { background: #dc2626; }
.stat-card.locked .stat-num { color: #dc2626; }
.stat-card.locked .stat-badge { background: #fef2f2; color: #dc2626; }
.stat-card.other::before { background: #6366f1; }
.stat-card.other .stat-num { color: #6366f1; }
.stat-card.other .stat-badge { background: #eef2ff; color: #6366f1; }
.action-bar { display: flex; gap: 8px; margin-bottom: 12px; }
.filter-bar { margin-bottom: 16px; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; }
.filter-left { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.filter-right { display: flex; align-items: center; gap: 8px; }
.table-wrapper { background: var(--bg-card); border-radius: var(--radius-md); border: 1px solid var(--border-color); overflow: hidden; box-shadow: var(--shadow-sm); }
.muted { color: var(--text-muted); font-size: 13px; }
.empty-state { text-align: center; padding: 80px 0; color: var(--text-muted); }
.empty-state p { margin-top: 12px; font-size: 14px; }
.pagination-wrapper { display: flex; justify-content: center; margin-top: 16px; }
.hr-page .status-stale { color: var(--el-color-danger) !important; font-weight: 600; }
.hr-page .stale-badge { display: inline-block; margin-left: 4px; padding: 2px 6px; font-size: 12px; font-weight: normal; background: var(--el-color-danger); color: #fff; border-radius: 4px; }
</style>

<style>
/* 抽屉样式（不能 scoped） */
.hr-page .drawer-header { display: flex; align-items: center; justify-content: space-between; width: 100%; }
.hr-page .drawer-title { font-size: 18px; font-weight: 700; }
.hr-page .drawer-toolbar { background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 8px; padding: 16px; margin-bottom: 16px; }
.hr-page .hr-ctrl-label { font-size: 12px; color: #6b7280; }
.hr-page .hr-info-row { display: flex; gap: 24px; margin-top: 12px; padding-top: 12px; border-top: 1px solid #e5e7eb; flex-wrap: wrap; }
.hr-page .hr-info-item { display: flex; flex-direction: column; gap: 4px; font-size: 14px; }
.hr-page .hr-int-vertical { display: flex; flex-direction: column; gap: 2px; font-size: 14px; }
.hr-page .int-line { color: var(--text-primary); }
.hr-page .status-value { font-size: 14px; font-weight: 600; color: var(--accent-primary); }
.hr-page .drawer-card { border: 1px solid #e5e7eb; border-radius: 8px; padding: 20px; }
.hr-page .sec-title { display: flex; align-items: center; gap: 8px; font-size: 15px; font-weight: 600; margin-bottom: 16px; }
.hr-page .edu-item { display: flex; align-items: flex-start; gap: 12px; padding: 10px 0; border-bottom: 1px solid #e5e7eb; }
.hr-page .edu-item:last-child { border-bottom: none; }
.hr-page .edu-degree { background: rgba(88,166,255,0.12); color: #3b82f6; padding: 3px 10px; border-radius: 4px; font-size: 12px; font-weight: 600; white-space: nowrap; }
.hr-page .edu-school { font-size: 14px; font-weight: 600; }
.hr-page .edu-major { display: block; font-size: 13px; color: #6b7280; margin-top: 2px; }
.hr-page .work-item { padding: 10px 0; border-bottom: 1px solid #e5e7eb; }
.hr-page .work-item:last-child { border-bottom: none; }
.hr-page .work-head { display: flex; gap: 8px; margin-bottom: 4px; }
.hr-page .work-co { font-weight: 600; font-size: 14px; }
.hr-page .work-pos { color: #6b7280; font-size: 13px; }
.hr-page .work-desc { color: #6b7280; font-size: 13px; line-height: 1.5; margin: 0; }
.hr-page .resume-content { font-size: 14px; line-height: 1.8; color: #1f2937; }
.hr-page .resume-content h1, .hr-page .resume-content h2, .hr-page .resume-content h3 { margin-top: 16px; margin-bottom: 8px; }
.hr-page .resume-content p { margin-bottom: 8px; }
.hr-page .resume-content ul, .hr-page .resume-content ol { padding-left: 20px; margin-bottom: 8px; }
.hr-page .resume-content img { display: none; }
.hr-page .drawer-layout { display: grid; grid-template-columns: 400px 1fr; gap: 20px; align-items: start; }
@media (max-width: 900px) { .hr-page .drawer-layout { grid-template-columns: 1fr; } }
.hr-page .drawer-resume { position: sticky; top: 0; }
.hr-page .drawer-info { display: flex; flex-direction: column; gap: 16px; }
.hr-page .score-row { display: flex; align-items: center; gap: 12px; margin-bottom: 6px; }
.hr-page .score-label { font-size: 13px; color: #6b7280; min-width: 72px; }
.hr-page .reason-list { color: #6b7280; font-size: 12px; line-height: 1.8; margin: 0 0 12px 0; padding-left: 100px; list-style: disc; }
.hr-page .reason-group { margin: 6px 0 8px 84px; padding: 8px 12px; border-radius: 6px; font-size: 12px; line-height: 1.8; }
.hr-page .reason-group ul { margin: 4px 0 0 0; padding-left: 18px; list-style: disc; }
.hr-page .reason-tag { font-size: 12px; font-weight: 600; }
.hr-page .reason-pros { background: #f0fdf4; border-left: 3px solid #22c55e; }
.hr-page .reason-pros, .hr-page .reason-pros li { color: #15803d; }
.hr-page .tag-pro { color: #16a34a; }
.hr-page .reason-cons { background: #fff7ed; border-left: 3px solid #f97316; }
.hr-page .reason-cons, .hr-page .reason-cons li { color: #9a3412; }
.hr-page .tag-con { color: #ea580c; }
.hr-page .info-grid { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; margin-top: 12px; padding-top: 12px; border-top: 1px solid #e5e7eb; }
.hr-page .info-item { display: flex; flex-direction: column; gap: 6px; }
.hr-page .info-label { font-size: 12px; color: #9ca3af; }
.hr-page .sug-text { font-size: 14px; font-weight: 600; color: #3b82f6; }
.hr-page .empty-resume { text-align: center; padding: 60px 0; color: #9ca3af; }
.hr-page .empty-resume p { margin-top: 8px; font-size: 14px; }
.comment-input { margin-bottom: 12px; }
.follow-up-timeline { display: flex; flex-direction: column; gap: 10px; max-height: 350px; overflow-y: auto; }
.fu-item { padding: 8px 10px; border-radius: 6px; }
.fu-action { background: #f9fafb; }
.fu-comment { background: #eff6ff; }
.fu-header { display: flex; justify-content: space-between; margin-bottom: 4px; }
.fu-user { font-size: 12px; font-weight: 600; color: #374151; }
.fu-time { font-size: 11px; color: #9ca3af; }
.fu-bubble { font-size: 13px; color: #1e40af; line-height: 1.5; }
.fu-desc { display: flex; align-items: center; gap: 6px; font-size: 12px; color: #6b7280; flex-wrap: wrap; }
</style>
