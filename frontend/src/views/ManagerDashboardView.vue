<template>
  <div class="dashboard-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">数据看板</h2>
        <p class="page-desc">团队整体数据概览与深度分析</p>
      </div>
      <div class="header-actions">
        <el-select v-if="teams.length > 1" v-model="selectedTeamId" style="width:200px" @change="fetchAll">
          <el-option value="all" label="全部团队" />
          <el-option v-for="t in teams" :key="t.id" :label="t.name" :value="t.id" />
        </el-select>
        <el-select v-model="days" style="width:140px" @change="fetchAll">
          <el-option value="all" label="全部日期" />
          <el-option :value="7" label="近 7 天" />
          <el-option :value="30" label="近 30 天" />
          <el-option :value="90" label="近 90 天" />
          <el-option :value="180" label="近 180 天" />
        </el-select>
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

    <!-- 待分配候选人 -->
    <div class="section-card" v-if="pendingAssigns.length">
      <h3 class="section-title">待分配候选人 <el-tag size="small" type="danger" effect="dark">{{ pendingAssigns.length }}</el-tag></h3>
      <p class="section-desc">其他团队流转过来的候选人，需要分配到具体岗位</p>
      <el-table :data="pendingAssigns" stripe size="small" style="margin-top: 12px;">
        <el-table-column label="候选人" prop="candidate_name" min-width="100" />
        <el-table-column label="能力分" prop="ability_score" width="80">
          <template #default="{ row }">{{ row.ability_score ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="学校层级" prop="school_level" width="90">
          <template #default="{ row }">{{ row.school_level || '-' }}</template>
        </el-table-column>
        <el-table-column label="来源岗位" prop="from_position" min-width="130" />
        <el-table-column label="流转人" prop="transferred_by" width="90" />
        <el-table-column label="备注" prop="remark" min-width="120" show-overflow-tooltip />
        <el-table-column label="流转时间" width="140">
          <template #default="{ row }">{{ row.created_at?.replace('T', ' ').slice(0, 16) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="110" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" size="small" @click="openAssignDialog(row)">分配到岗位</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <!-- 分配候选人对话框 -->
    <el-dialog v-model="assignDialog" title="分配候选人到岗位" width="420px" :close-on-click-modal="false">
      <p style="margin-bottom: 16px; color: #6b7280;">将 <b>{{ assigningItem?.candidate_name }}</b> 分配到：</p>
      <el-select v-model="assignTargetPid" filterable placeholder="选择目标岗位" style="width: 100%">
        <el-option v-for="p in assignPositionOptions" :key="p.id" :label="p.title" :value="p.id" />
      </el-select>
      <template #footer>
        <el-button @click="assignDialog = false">取消</el-button>
        <el-button type="primary" :loading="assignLoading" @click="doAssign">确认分配</el-button>
      </template>
    </el-dialog>

    <!-- 招聘漏斗 -->
    <div class="section-card" v-loading="analyticsLoading" v-if="funnelStages.length">
      <h3 class="section-title">招聘漏斗</h3>
      <p class="section-desc">从投递到面试的各阶段转化率</p>
      <div class="funnel-chart">
        <div v-for="(stage, i) in funnelStages" :key="stage.key" class="funnel-stage">
          <div class="funnel-info">
            <span class="funnel-label">{{ stage.label }}</span>
            <span class="funnel-count">{{ stage.count }} 人</span>
            <span class="funnel-rate" v-if="i > 0 && stage.rate > 0">转化率 {{ stage.rate }}%</span>
          </div>
          <div class="funnel-bar-wrap">
            <div class="funnel-bar" :style="{ width: stage.pct + '%', background: stage.color }" />
          </div>
          <div class="funnel-arrow" v-if="i < funnelStages.length - 1">
            &#8595;
            <span class="funnel-duration" v-if="funnelDurations[i]">平均 {{ funnelDurations[i] }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 每日趋势 -->
    <div class="section-card" v-loading="analyticsLoading">
      <h3 class="section-title">每日新增趋势
        <span class="title-extra">期间新增 <b>{{ totalCandidates }}</b> 人 · 平均能力分 <b>{{ analytics.avg_ability_score ?? '-' }}</b> · 平均匹配分 <b>{{ analytics.avg_job_match_score ?? '-' }}</b></span>
      </h3>
      <div class="trend-chart" v-if="analytics.daily_trend?.length">
        <div class="trend-bars">
          <div
            v-for="d in analytics.daily_trend" :key="d.date"
            class="trend-bar-col"
            :title="`${d.date}: ${d.count} 人`"
          >
            <span class="trend-count" v-if="d.count">{{ d.count }}</span>
            <div class="trend-bar" :style="{ height: barHeight(d.count) + 'px' }" />
            <span class="trend-date">{{ shortDate(d.date) }}</span>
          </div>
        </div>
      </div>
      <div v-else class="empty-hint">暂无数据</div>
    </div>

    <!-- 分布统计 -->
    <div class="dist-grid">
      <div class="section-card">
        <h3 class="section-title">候选人状态分布</h3>
        <div class="dist-list" v-if="statusItems.length">
          <div v-for="s in statusItems" :key="s.key" class="dist-row">
            <span class="dist-label">{{ s.label }}</span>
            <div class="dist-bar-wrap">
              <div class="dist-bar" :style="{ width: s.pct + '%', background: s.color }" />
            </div>
            <span class="dist-count">{{ s.count }}</span>
          </div>
        </div>
        <div v-else class="empty-hint">暂无数据</div>
      </div>
      <div class="section-card">
        <h3 class="section-title">学校档次分布</h3>
        <div class="dist-list" v-if="schoolItems.length">
          <div v-for="s in schoolItems" :key="s.key" class="dist-row">
            <span class="dist-label">{{ s.label }}</span>
            <div class="dist-bar-wrap">
              <div class="dist-bar" :style="{ width: s.pct + '%', background: s.color }" />
            </div>
            <span class="dist-count">{{ s.count }}</span>
          </div>
        </div>
        <div v-else class="empty-hint">暂无数据</div>
      </div>
      <div class="section-card">
        <h3 class="section-title">优先级分布</h3>
        <div class="dist-list" v-if="priorityItems.length">
          <div v-for="s in priorityItems" :key="s.key" class="dist-row">
            <span class="dist-label">{{ s.label }}</span>
            <div class="dist-bar-wrap">
              <div class="dist-bar" :style="{ width: s.pct + '%', background: s.color }" />
            </div>
            <span class="dist-count">{{ s.count }}</span>
          </div>
        </div>
        <div v-else class="empty-hint">暂无数据</div>
      </div>
    </div>

    <!-- 岗位排行 -->
    <div class="section-card" v-loading="analyticsLoading">
      <h3 class="section-title">岗位候选人数 TOP 10</h3>
      <div class="ranking-list" v-if="analytics.position_ranking?.length">
        <div v-for="(p, i) in analytics.position_ranking" :key="p.title" class="ranking-row">
          <span class="ranking-idx" :class="{ top3: i < 3 }">{{ i + 1 }}</span>
          <span class="ranking-title">{{ p.title }}</span>
          <div class="ranking-bar-wrap">
            <div class="ranking-bar" :style="{ width: rankPct(p.count) + '%' }" />
          </div>
          <span class="ranking-count">{{ p.count }} 人</span>
        </div>
      </div>
      <div v-else class="empty-hint">暂无数据</div>
    </div>

    <!-- AI打分准确率（仅管理员） -->
    <div class="section-card" v-loading="analyticsLoading" v-if="sa.total_reviewed">
      <h3 class="section-title">AI打分准确率分析</h3>
      <p class="section-desc">对比AI推荐建议与最终结果（仅统计已发送HR或已淘汰的候选人：{{ sa.total_reviewed }} 人）</p>
      <div class="accuracy-grid">
        <div class="accuracy-card">
          <span class="accuracy-val" :class="accClass(sa.precision)">{{ sa.precision ?? '-' }}%</span>
          <span class="accuracy-lbl">精确率</span>
          <span class="accuracy-desc">AI推荐中实际通过的比例</span>
        </div>
        <div class="accuracy-card">
          <span class="accuracy-val" :class="accClass(sa.recall)">{{ sa.recall ?? '-' }}%</span>
          <span class="accuracy-lbl">召回率</span>
          <span class="accuracy-desc">人工通过中AI也推荐的比例</span>
        </div>
        <div class="accuracy-card">
          <span class="accuracy-val" :class="accClass(sa.accuracy)">{{ sa.accuracy ?? '-' }}%</span>
          <span class="accuracy-lbl">总准确率</span>
          <span class="accuracy-desc">AI判断与人工一致的比例</span>
        </div>
      </div>
      <div class="confusion-matrix">
        <h4 class="sub-title">混淆矩阵</h4>
        <table class="cm-table">
          <thead><tr><th></th><th>人工通过</th><th>人工淘汰</th></tr></thead>
          <tbody>
            <tr>
              <td class="cm-label">AI推荐</td>
              <td class="cm-cell tp">{{ sa.true_positive }}</td>
              <td class="cm-cell fp">{{ sa.false_positive }}</td>
            </tr>
            <tr>
              <td class="cm-label">AI不推荐</td>
              <td class="cm-cell fn">{{ sa.false_negative }}</td>
              <td class="cm-cell tn">{{ sa.true_negative }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="band-section" v-if="bandData.length">
        <h4 class="sub-title">各分数段人工通过率</h4>
        <div class="band-list">
          <div v-for="b in bandData" :key="b.range" class="band-row">
            <span class="band-label">{{ b.range }}分</span>
            <div class="band-bar-wrap">
              <div class="band-bar" :style="{ width: (b.pass_rate || 0) + '%', background: bandColor(b.pass_rate) }" />
            </div>
            <span class="band-rate">{{ b.pass_rate ?? '-' }}%</span>
            <span class="band-detail">{{ b.passed }}/{{ b.total }}</span>
          </div>
        </div>
      </div>
    </div>
    <div class="section-card" v-else-if="!analyticsLoading">
      <h3 class="section-title">AI打分准确率分析</h3>
      <div class="empty-hint">暂无已审核的候选人数据，需要有人工通过/淘汰操作后才能统计</div>
    </div>

    <!-- 人工评分反馈（仅管理员） -->
    <div class="section-card" v-loading="analyticsLoading" v-if="feedbackTotal">
      <h3 class="section-title">人工评分反馈统计</h3>
      <p class="section-desc">用户对AI评分准确性的主观反馈（共 {{ feedbackTotal }} 条）</p>
      <div class="feedback-summary">
        <div class="fb-stat-card" v-for="fb in feedbackItems" :key="fb.key">
          <span class="fb-stat-val" :style="{ color: fb.color }">{{ fb.count }}</span>
          <span class="fb-stat-lbl">{{ fb.label }}</span>
          <div class="fb-stat-bar">
            <div class="fb-stat-fill" :style="{ width: fb.pct + '%', background: fb.color }" />
          </div>
          <span class="fb-stat-pct">{{ fb.pct }}%</span>
        </div>
      </div>
      <div class="version-feedback" v-if="Object.keys(analytics.version_feedback || {}).length > 1">
        <h4 class="sub-title">各版本反馈对比</h4>
        <div class="vf-table-wrap">
          <table class="vf-table">
            <thead><tr><th>版本</th><th>准确</th><th>偏高</th><th>偏低</th><th>准确率</th></tr></thead>
            <tbody>
              <tr v-for="v in versionRows" :key="v.ver">
                <td class="vf-ver">{{ v.ver }}</td>
                <td>{{ v.accurate }}</td>
                <td>{{ v.too_high }}</td>
                <td>{{ v.too_low }}</td>
                <td :class="accClass(v.accRate)">{{ v.accRate }}%</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- 跨岗位重复候选人（折叠） -->
    <div class="section-card" v-loading="dedupLoading" v-if="dedupGroups.length">
      <div class="section-header-toggle" @click="dedupExpanded = !dedupExpanded">
        <h3 class="section-title" style="margin-bottom:0; cursor:pointer;">
          跨岗位重复候选人 <el-tag size="small" type="warning" effect="dark">{{ dedupGroups.length }} 组</el-tag>
          <el-icon style="margin-left:6px; transition:transform 0.2s;" :style="{ transform: dedupExpanded ? 'rotate(90deg)' : '' }"><ArrowRight /></el-icon>
        </h3>
      </div>
      <template v-if="dedupExpanded">
        <p class="section-desc" style="margin-top:12px;">以下候选人（同名+同学校）出现在多个岗位中，点击岗位名可跳转查看</p>
        <div v-for="group in dedupGroups" :key="group.name + group.first_school" class="dedup-group">
          <div class="dedup-group-header">
            {{ group.name }}
            <span class="dedup-school">{{ group.first_school }}</span>
            <el-tag size="small" type="warning">{{ group.count }} 条记录</el-tag>
          </div>
          <div v-for="c in group.candidates" :key="c.candidate_id" class="dedup-item">
            <el-link type="primary" @click="$router.push(`/positions/${c.position_id}/candidates`)">{{ c.position_title }}</el-link>
            <span class="dedup-meta">能力分 {{ c.ability_score ?? '-' }} · 匹配分 {{ c.job_match_score ?? '-' }} · {{ statusLabel(c.status) }}</span>
          </div>
        </div>
      </template>
    </div>

  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../stores/auth'
import api from '../api'

const authStore = useAuthStore()

// ── 基础状态 ──
const statsLoading = ref(false)
const analyticsLoading = ref(false)
const stats = ref({})
const analytics = ref({})
const teams = ref([])
const selectedTeamId = ref('all')
const days = ref('all')

// ── 统计卡片 ──
const statCards = computed(() => [
  { label: '活跃岗位', value: stats.value.active_positions ?? '-', icon: 'Briefcase', bg: 'linear-gradient(135deg,#6366f1,#818cf8)' },
  { label: '候选人总数', value: stats.value.total_candidates ?? '-', icon: 'User', bg: 'linear-gradient(135deg,#06b6d4,#67e8f9)' },
  { label: '待筛选', value: stats.value.pending_candidates ?? '-', icon: 'Clock', bg: 'linear-gradient(135deg,#f59e0b,#fbbf24)' },
  { label: '今日新增', value: stats.value.today_new_candidates ?? '-', icon: 'TrendCharts', bg: 'linear-gradient(135deg,#10b981,#6ee7b7)' },
  { label: '已通过', value: stats.value.exported_candidates ?? '-', icon: 'SuccessFilled', bg: 'linear-gradient(135deg,#22c55e,#86efac)' },
  { label: '已淘汰', value: stats.value.rejected_candidates ?? '-', icon: 'CircleCloseFilled', bg: 'linear-gradient(135deg,#ef4444,#fca5a5)' },
  { label: '平均匹配分', value: analytics.value.avg_job_match_score != null ? Math.round(analytics.value.avg_job_match_score) : '-', icon: 'Aim', bg: 'linear-gradient(135deg,#8b5cf6,#c4b5fd)' },
  { label: '平均能力分', value: analytics.value.avg_ability_score != null ? Math.round(analytics.value.avg_ability_score) : '-', icon: 'DataAnalysis', bg: 'linear-gradient(135deg,#ec4899,#f9a8d4)' },
])

// ── 数据获取 ──
async function fetchStats() {
  statsLoading.value = true
  try {
    const params = {}
    if (days.value && days.value !== 'all') params.days = days.value
    if (selectedTeamId.value && selectedTeamId.value !== 'all') params.team_id = selectedTeamId.value
    stats.value = (await api.get('/api/system/stats', { params, _skipErrorToast: true })).data
  } finally { statsLoading.value = false }
}

async function fetchAnalytics() {
  analyticsLoading.value = true
  try {
    const params = {}
    if (days.value && days.value !== 'all') params.days = days.value
    if (selectedTeamId.value && selectedTeamId.value !== 'all') params.team_id = selectedTeamId.value
    analytics.value = (await api.get('/api/system/analytics', { params, _skipErrorToast: true })).data
  } finally { analyticsLoading.value = false }
}

async function fetchTeams() {
  try {
    const res = await api.get('/api/org/teams', { _skipErrorToast: true })
    teams.value = res.data
  } catch {}
}

function fetchAll() {
  fetchStats()
  fetchAnalytics()
  fetchPendingAssigns()
  fetchDedupGroups()
}

// ── 待分配候选人 ──
const pendingAssigns = ref([])

// ── 跨岗位去重 ──
const dedupGroups = ref([])
const dedupExpanded = ref(false)
const dedupLoading = ref(false)

async function fetchDedupGroups() {
  dedupLoading.value = true
  try {
    const res = await api.get('/api/candidates/cross-duplicates', { _skipErrorToast: true })
    dedupGroups.value = res.data.groups || []
  } catch { dedupGroups.value = [] }
  finally { dedupLoading.value = false }
}
const assignDialog = ref(false)
const assigningItem = ref(null)
const assignTargetPid = ref(null)
const assignPositionOptions = ref([])
const assignLoading = ref(false)

async function fetchPendingAssigns() {
  try {
    pendingAssigns.value = (await api.get('/api/candidates/pending-assign', { _skipErrorToast: true })).data
  } catch {}
}

async function openAssignDialog(row) {
  assigningItem.value = row
  assignTargetPid.value = null
  assignDialog.value = true
  try {
    const res = await api.get('/api/positions', { params: { status: 'active' } })
    assignPositionOptions.value = res.data
  } catch {}
}

async function doAssign() {
  if (!assignTargetPid.value) {
    ElMessage.warning('请选择目标岗位')
    return
  }
  assignLoading.value = true
  try {
    await api.post(`/api/candidates/${assigningItem.value.candidate_id}/assign`, {
      position_id: assignTargetPid.value,
    })
    ElMessage.success('候选人已分配，正在重新评分')
    assignDialog.value = false
    fetchPendingAssigns()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '分配失败')
  } finally {
    assignLoading.value = false
  }
}

// ── 招聘漏斗 ──
const funnel = computed(() => analytics.value.funnel || {})
const funnelDurationData = computed(() => analytics.value.funnel_duration || {})
const FUNNEL_STAGES = [
  { key: 'total', label: '投递总量', color: '#3b82f6' },
  { key: 'exported', label: '筛选通过', color: '#10b981' },
  { key: 'interview_followed', label: '已跟进面试', color: '#f59e0b' },
]
const DURATION_KEYS = ['submit_to_exported_hours', 'exported_to_interview_hours']

function formatDuration(hours) {
  if (hours == null) return ''
  if (hours < 1) return `${Math.round(hours * 60)} 分钟`
  if (hours < 24) return `${hours} 小时`
  return `${(hours / 24).toFixed(1)} 天`
}

const funnelDurations = computed(() => {
  const fd = funnelDurationData.value
  return DURATION_KEYS.map(key => {
    const h = fd[key]
    return h != null ? formatDuration(h) : null
  })
})
const funnelStages = computed(() => {
  const f = funnel.value
  if (!f.total) return []
  const maxCount = f.total || 1
  return FUNNEL_STAGES.map((stage, i) => {
    const count = f[stage.key] || 0
    const prevCount = i > 0 ? (f[FUNNEL_STAGES[i - 1].key] || 0) : 0
    const rate = i > 0 && prevCount > 0 ? Math.round(count / prevCount * 100) : 0
    return { ...stage, count, pct: Math.max((count / maxCount) * 100, count ? 3 : 0), rate }
  })
})

// ── 每日趋势 ──
const totalCandidates = computed(() =>
  (analytics.value.daily_trend || []).reduce((sum, d) => sum + d.count, 0)
)
const maxTrend = computed(() => Math.max(...(analytics.value.daily_trend || []).map(d => d.count), 1))
function barHeight(count) {
  return Math.max((count / maxTrend.value) * 140, count ? 4 : 0)
}
function shortDate(dateStr) {
  const d = dateStr.split('-')
  return `${d[1]}/${d[2]}`
}

// ── 分布统计 ──
const STATUS_MAP = {
  pending: { label: '待筛选', color: '#f59e0b' },
  approved: { label: '通过', color: '#10b981' },
  rejected: { label: '淘汰', color: '#ef4444' },
  exported: { label: '已发送HR', color: '#6366f1' },
}
function statusLabel(s) { return STATUS_MAP[s]?.label || s }
const SCHOOL_MAP = {
  '顶级名校': { label: '顶级名校', color: '#dc2626' },
  '顶级': { label: '顶级名校', color: '#dc2626' },
  '985档': { label: '985', color: '#2563eb' },
  '985': { label: '985', color: '#2563eb' },
  '211档': { label: '211', color: '#0891b2' },
  '211': { label: '211', color: '#0891b2' },
  '普通本科': { label: '普通本科', color: '#64748b' },
  '普通': { label: '普通本科', color: '#64748b' },
  '专科': { label: '专科', color: '#a1a1aa' },
  '无学历': { label: '无学历/专科', color: '#d4d4d8' },
  '无学历/专科': { label: '无学历/专科', color: '#d4d4d8' },
  '海外名校': { label: '海外名校', color: '#7c3aed' },
  '海外': { label: '海外', color: '#8b5cf6' },
}
const PRIORITY_MAP = {
  '强烈推荐': '#dc2626', '推荐': '#f59e0b', '考虑': '#3b82f6', '不推荐': '#94a3b8',
}
function buildDistItems(dist, labelMap) {
  if (!dist) return []
  const entries = Object.entries(dist)
  const max = Math.max(...entries.map(([, c]) => c), 1)
  return entries.map(([key, count]) => ({
    key,
    label: labelMap[key]?.label || labelMap[key] || key,
    color: (typeof labelMap[key] === 'object' ? labelMap[key].color : labelMap[key]) || '#94a3b8',
    count, pct: (count / max) * 100,
  })).sort((a, b) => b.count - a.count)
}
const statusItems = computed(() => buildDistItems(analytics.value.status_distribution, STATUS_MAP))
const schoolItems = computed(() => buildDistItems(analytics.value.school_distribution, SCHOOL_MAP))
const priorityItems = computed(() => buildDistItems(analytics.value.priority_distribution, PRIORITY_MAP))

// ── 岗位排行 ──
const maxRank = computed(() => Math.max(...(analytics.value.position_ranking || []).map(p => p.count), 1))
function rankPct(count) { return (count / maxRank.value) * 100 }

// ── AI打分准确率 ──
const sa = computed(() => analytics.value.scoring_accuracy || {})
const bandData = computed(() => (sa.value.score_band_pass_rates || []).filter(b => b.total > 0))
function accClass(val) {
  if (val == null) return ''
  if (val >= 80) return 'acc-good'
  if (val >= 60) return 'acc-ok'
  return 'acc-bad'
}
function bandColor(rate) {
  if (rate == null) return '#94a3b8'
  if (rate >= 70) return '#10b981'
  if (rate >= 40) return '#f59e0b'
  return '#ef4444'
}

// ── 人工评分反馈 ──
const FEEDBACK_MAP = {
  accurate: { label: '准确', color: '#10b981' },
  too_high: { label: '偏高', color: '#f59e0b' },
  too_low: { label: '偏低', color: '#ef4444' },
}
const feedbackTotal = computed(() => {
  const d = analytics.value.feedback_distribution || {}
  return Object.values(d).reduce((s, c) => s + c, 0)
})
const feedbackItems = computed(() => {
  const d = analytics.value.feedback_distribution || {}
  const total = feedbackTotal.value || 1
  return Object.entries(FEEDBACK_MAP).map(([key, { label, color }]) => ({
    key, label, color,
    count: d[key] || 0,
    pct: Math.round(((d[key] || 0) / total) * 100),
  }))
})
const versionRows = computed(() => {
  const vf = analytics.value.version_feedback || {}
  return Object.entries(vf).map(([ver, counts]) => {
    const accurate = counts.accurate || 0
    const too_high = counts.too_high || 0
    const too_low = counts.too_low || 0
    const total = accurate + too_high + too_low
    return { ver, accurate, too_high, too_low, accRate: total ? Math.round(accurate / total * 100) : 0 }
  }).sort((a, b) => b.ver.localeCompare(a.ver))
})

onMounted(async () => {
  await fetchTeams()
  fetchAll()
})
</script>

<style scoped>
.page-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 24px; }
.page-title { font-size: 22px; font-weight: 700; margin-bottom: 4px; }
.page-desc { color: var(--text-secondary); font-size: 14px; }
.header-actions { display: flex; align-items: center; gap: 8px; }

.stats-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 16px; margin-bottom: 24px; }
.stat-card {
  background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-md);
  padding: 20px; display: flex; align-items: center; gap: 16px; transition: all 0.2s;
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
.section-title { font-size: 16px; font-weight: 600; margin-bottom: 16px; display: flex; align-items: center; gap: 8px; }
.section-desc { font-size: 13px; color: var(--text-muted); margin-top: -8px; margin-bottom: 12px; }
.title-extra { font-size: 13px; font-weight: 400; color: var(--text-muted); margin-left: auto; }
.title-extra b { color: var(--text-secondary); font-weight: 600; }

/* 漏斗 */
.funnel-chart { display: flex; flex-direction: column; gap: 4px; }
.funnel-stage { display: flex; flex-direction: column; align-items: center; }
.funnel-info { display: flex; align-items: center; gap: 12px; width: 100%; margin-bottom: 6px; }
.funnel-label { width: 80px; font-size: 13px; color: var(--text-secondary); text-align: right; flex-shrink: 0; }
.funnel-count { font-size: 15px; font-weight: 700; font-variant-numeric: tabular-nums; min-width: 60px; }
.funnel-rate { font-size: 12px; color: var(--text-muted); margin-left: auto; }
.funnel-bar-wrap { width: 100%; height: 28px; background: #f1f5f9; border-radius: 6px; overflow: hidden; display: flex; justify-content: center; }
.funnel-bar { height: 100%; border-radius: 6px; transition: width 0.5s ease; }
.funnel-arrow { color: var(--text-muted); font-size: 14px; padding: 2px 0; line-height: 1; display: flex; align-items: center; justify-content: center; gap: 6px; }
.funnel-duration { font-size: 11px; color: #d97706; font-weight: 500; background: #fffbeb; padding: 1px 8px; border-radius: 4px; }

/* 去重区域 */
.dedup-group { margin-bottom: 12px; padding: 12px; background: #fffbeb; border-radius: 8px; border: 1px solid #fde68a; }
.dedup-group-header { font-weight: 600; margin-bottom: 6px; display: flex; align-items: center; gap: 8px; }
.dedup-school { font-weight: 400; color: #6b7280; font-size: 12px; }
.dedup-item { font-size: 12px; padding: 2px 0; }
.dedup-meta { margin-left: 8px; color: #6b7280; }
.section-header-toggle { cursor: pointer; user-select: none; }

/* 趋势 */
.trend-chart { overflow-x: auto; }
.trend-bars { display: flex; align-items: flex-end; gap: 4px; min-height: 180px; padding-top: 20px; }
.trend-bar-col { display: flex; flex-direction: column; align-items: center; flex: 1; min-width: 28px; }
.trend-count { font-size: 11px; color: var(--text-secondary); margin-bottom: 4px; }
.trend-bar { background: linear-gradient(180deg, #3b82f6, #60a5fa); border-radius: 3px 3px 0 0; width: 100%; max-width: 32px; min-width: 12px; transition: height 0.3s; }
.trend-date { font-size: 10px; color: var(--text-muted); margin-top: 6px; white-space: nowrap; }

/* 分布 */
.dist-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px; margin-bottom: 20px; }
.dist-list { display: flex; flex-direction: column; gap: 12px; }
.dist-row { display: flex; align-items: center; gap: 10px; }
.dist-label { width: 80px; font-size: 13px; color: var(--text-secondary); text-align: right; flex-shrink: 0; }
.dist-bar-wrap { flex: 1; height: 20px; background: #f1f5f9; border-radius: 4px; overflow: hidden; }
.dist-bar { height: 100%; border-radius: 4px; transition: width 0.4s ease; }
.dist-count { width: 40px; font-size: 13px; font-weight: 600; text-align: right; font-variant-numeric: tabular-nums; }

/* 排行 */
.ranking-list { display: flex; flex-direction: column; gap: 12px; }
.ranking-row { display: flex; align-items: center; gap: 12px; }
.ranking-idx {
  width: 24px; height: 24px; border-radius: 6px; display: flex; align-items: center;
  justify-content: center; font-size: 12px; font-weight: 700; background: #f1f5f9; color: var(--text-secondary); flex-shrink: 0;
}
.ranking-idx.top3 { background: linear-gradient(135deg, #f59e0b, #fbbf24); color: #fff; }
.ranking-title { width: 180px; font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex-shrink: 0; }
.ranking-bar-wrap { flex: 1; height: 20px; background: #f1f5f9; border-radius: 4px; overflow: hidden; }
.ranking-bar { height: 100%; background: linear-gradient(90deg, #6366f1, #818cf8); border-radius: 4px; transition: width 0.4s ease; }
.ranking-count { width: 60px; font-size: 13px; font-weight: 600; text-align: right; color: var(--text-secondary); flex-shrink: 0; }

/* AI准确率 */
.accuracy-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-bottom: 24px; }
.accuracy-card { text-align: center; padding: 16px; background: #f8fafc; border-radius: var(--radius-md); }
.accuracy-val { font-size: 28px; font-weight: 700; display: block; font-variant-numeric: tabular-nums; }
.accuracy-val.acc-good { color: #10b981; }
.accuracy-val.acc-ok { color: #f59e0b; }
.accuracy-val.acc-bad { color: #ef4444; }
.accuracy-lbl { font-size: 14px; font-weight: 600; margin-top: 4px; display: block; }
.accuracy-desc { font-size: 11px; color: var(--text-muted); display: block; margin-top: 2px; }

.sub-title { font-size: 14px; font-weight: 600; margin: 20px 0 12px; }
.confusion-matrix { margin-bottom: 8px; }
.cm-table { border-collapse: collapse; width: 100%; max-width: 360px; }
.cm-table th, .cm-table td { padding: 10px 16px; text-align: center; border: 1px solid var(--border-color); font-size: 13px; }
.cm-table th { background: #f8fafc; font-weight: 600; }
.cm-label { background: #f8fafc; font-weight: 600; text-align: right; }
.cm-cell { font-weight: 700; font-size: 18px; font-variant-numeric: tabular-nums; }
.cm-cell.tp { background: #ecfdf5; color: #10b981; }
.cm-cell.fp { background: #fef2f2; color: #ef4444; }
.cm-cell.fn { background: #fffbeb; color: #f59e0b; }
.cm-cell.tn { background: #f0fdf4; color: #22c55e; }

.band-list { display: flex; flex-direction: column; gap: 10px; }
.band-row { display: flex; align-items: center; gap: 10px; }
.band-label { width: 70px; font-size: 13px; color: var(--text-secondary); text-align: right; flex-shrink: 0; }
.band-bar-wrap { flex: 1; height: 20px; background: #f1f5f9; border-radius: 4px; overflow: hidden; }
.band-bar { height: 100%; border-radius: 4px; transition: width 0.4s ease; }
.band-rate { width: 45px; font-size: 13px; font-weight: 600; text-align: right; font-variant-numeric: tabular-nums; }
.band-detail { width: 50px; font-size: 11px; color: var(--text-muted); text-align: right; }

/* 人工评分反馈 */
.feedback-summary { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-bottom: 16px; }
.fb-stat-card { text-align: center; padding: 16px; background: #f8fafc; border-radius: var(--radius-md); }
.fb-stat-val { font-size: 28px; font-weight: 700; display: block; font-variant-numeric: tabular-nums; }
.fb-stat-lbl { font-size: 14px; font-weight: 600; margin-top: 2px; display: block; color: var(--text-secondary); }
.fb-stat-bar { height: 6px; background: #e2e8f0; border-radius: 3px; margin-top: 10px; overflow: hidden; }
.fb-stat-fill { height: 100%; border-radius: 3px; transition: width 0.4s ease; }
.fb-stat-pct { font-size: 12px; color: var(--text-muted); margin-top: 4px; display: block; }

.vf-table-wrap { overflow-x: auto; }
.vf-table { border-collapse: collapse; width: 100%; max-width: 500px; }
.vf-table th, .vf-table td { padding: 8px 16px; text-align: center; border: 1px solid var(--border-color); font-size: 13px; }
.vf-table th { background: #f8fafc; font-weight: 600; }
.vf-ver { font-weight: 600; text-align: left; }

.empty-hint { text-align: center; padding: 32px 0; color: var(--text-muted); font-size: 14px; }

@media (max-width: 768px) {
  .accuracy-grid { grid-template-columns: 1fr; }
  .dist-grid { grid-template-columns: 1fr; }
  .ranking-title { width: 120px; }
  .feedback-summary { grid-template-columns: 1fr; }
}
</style>
