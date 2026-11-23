<template>
  <div class="analytics-page" v-loading="loading">
    <div class="page-header">
      <div>
        <h2 class="page-title">数据分析</h2>
        <p class="page-desc">候选人趋势、分布统计与岗位排行</p>
      </div>
      <div class="header-actions">
        <el-select v-if="teams.length > 1" v-model="selectedTeamId" style="width:200px" @change="fetchData">
          <el-option value="all" label="全部团队" />
          <el-option v-for="t in teams" :key="t.id" :label="t.name" :value="t.id" />
        </el-select>
        <el-select v-model="days" style="width:140px" @change="fetchData">
          <el-option value="all" label="全部日期" />
          <el-option :value="7" label="近 7 天" />
          <el-option :value="30" label="近 30 天" />
          <el-option :value="90" label="近 90 天" />
          <el-option :value="180" label="近 180 天" />
        </el-select>
      </div>
    </div>

    <!-- 汇总卡片 -->
    <div class="summary-grid">
      <div class="summary-card">
        <span class="summary-val">{{ data.avg_ability_score ?? '-' }}</span>
        <span class="summary-lbl">平均能力分</span>
      </div>
      <div class="summary-card">
        <span class="summary-val">{{ data.avg_job_match_score ?? '-' }}</span>
        <span class="summary-lbl">平均匹配分</span>
      </div>
      <div class="summary-card">
        <span class="summary-val">{{ totalCandidates }}</span>
        <span class="summary-lbl">期间新增候选人</span>
      </div>
    </div>

    <!-- 招聘漏斗 -->
    <div class="section-card" v-if="funnelStages.length">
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
          <div class="funnel-arrow" v-if="i < funnelStages.length - 1">&#8595;</div>
        </div>
      </div>
    </div>

    <!-- 每日趋势 -->
    <div class="section-card">
      <h3 class="section-title">每日新增趋势</h3>
      <div class="trend-chart" v-if="data.daily_trend?.length">
        <div class="trend-bars">
          <div
            v-for="d in data.daily_trend" :key="d.date"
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
      <!-- 状态分布 -->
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

      <!-- 学校分布 -->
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

      <!-- 优先级分布 -->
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
    <div class="section-card">
      <h3 class="section-title">岗位候选人数 TOP 10</h3>
      <div class="ranking-list" v-if="data.position_ranking?.length">
        <div v-for="(p, i) in data.position_ranking" :key="p.title" class="ranking-row">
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

    <!-- AI打分准确率 -->
    <div class="section-card" v-if="sa.total_reviewed">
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
          <thead>
            <tr><th></th><th>人工通过</th><th>人工淘汰</th></tr>
          </thead>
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
    <div class="section-card" v-else>
      <h3 class="section-title">AI打分准确率分析</h3>
      <div class="empty-hint">暂无已审核的候选人数据，需要有人工通过/淘汰操作后才能统计</div>
    </div>

    <!-- 人工评分反馈 -->
    <div class="section-card" v-if="feedbackTotal">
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

      <!-- 按版本分组 -->
      <div class="version-feedback" v-if="Object.keys(data.version_feedback || {}).length > 1">
        <h4 class="sub-title">各版本反馈对比</h4>
        <div class="vf-table-wrap">
          <table class="vf-table">
            <thead>
              <tr><th>版本</th><th>准确</th><th>偏高</th><th>偏低</th><th>准确率</th></tr>
            </thead>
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
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import api from '../api'

const loading = ref(false)
const days = ref('all')
const data = ref({})
const teams = ref([])
const selectedTeamId = ref('all')

const totalCandidates = computed(() =>
  (data.value.daily_trend || []).reduce((sum, d) => sum + d.count, 0)
)

const STATUS_MAP = {
  pending: { label: '待筛选', color: '#f59e0b' },
  approved: { label: '通过', color: '#10b981' },
  rejected: { label: '淘汰', color: '#ef4444' },
  exported: { label: '已发送HR', color: '#6366f1' },
}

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
  '强烈推荐': '#dc2626',
  '推荐': '#f59e0b',
  '考虑': '#3b82f6',
  '不推荐': '#94a3b8',
}

function buildDistItems(dist, labelMap) {
  if (!dist) return []
  const entries = Object.entries(dist)
  const max = Math.max(...entries.map(([, c]) => c), 1)
  return entries.map(([key, count]) => ({
    key,
    label: labelMap[key]?.label || labelMap[key] || key,
    color: (typeof labelMap[key] === 'object' ? labelMap[key].color : labelMap[key]) || '#94a3b8',
    count,
    pct: (count / max) * 100,
  })).sort((a, b) => b.count - a.count)
}

const statusItems = computed(() => buildDistItems(data.value.status_distribution, STATUS_MAP))
const schoolItems = computed(() => buildDistItems(data.value.school_distribution, SCHOOL_MAP))
const priorityItems = computed(() => buildDistItems(data.value.priority_distribution, PRIORITY_MAP))

// ── 招聘漏斗 ──
const funnel = computed(() => data.value.funnel || {})
const FUNNEL_STAGES = [
  { key: 'total', label: '投递总量', color: '#3b82f6' },
  { key: 'exported', label: '筛选通过', color: '#10b981' },
  { key: 'interview_followed', label: '已跟进面试', color: '#f59e0b' },
]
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

const maxTrend = computed(() => Math.max(...(data.value.daily_trend || []).map(d => d.count), 1))
function barHeight(count) {
  return Math.max((count / maxTrend.value) * 140, count ? 4 : 0)
}

function shortDate(dateStr) {
  const d = dateStr.split('-')
  return `${d[1]}/${d[2]}`
}

const maxRank = computed(() => Math.max(...(data.value.position_ranking || []).map(p => p.count), 1))
function rankPct(count) {
  return (count / maxRank.value) * 100
}

// AI打分准确率
const sa = computed(() => data.value.scoring_accuracy || {})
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

// 人工评分反馈
const FEEDBACK_MAP = {
  accurate: { label: '准确', color: '#10b981' },
  too_high: { label: '偏高', color: '#f59e0b' },
  too_low: { label: '偏低', color: '#ef4444' },
}
const feedbackTotal = computed(() => {
  const d = data.value.feedback_distribution || {}
  return Object.values(d).reduce((s, c) => s + c, 0)
})
const feedbackItems = computed(() => {
  const d = data.value.feedback_distribution || {}
  const total = feedbackTotal.value || 1
  return Object.entries(FEEDBACK_MAP).map(([key, { label, color }]) => ({
    key, label, color,
    count: d[key] || 0,
    pct: Math.round(((d[key] || 0) / total) * 100),
  }))
})
const versionRows = computed(() => {
  const vf = data.value.version_feedback || {}
  return Object.entries(vf).map(([ver, counts]) => {
    const accurate = counts.accurate || 0
    const too_high = counts.too_high || 0
    const too_low = counts.too_low || 0
    const total = accurate + too_high + too_low
    return { ver, accurate, too_high, too_low, accRate: total ? Math.round(accurate / total * 100) : 0 }
  }).sort((a, b) => b.ver.localeCompare(a.ver))
})

async function fetchData() {
  loading.value = true
  try {
    const params = {}
    if (days.value && days.value !== 'all') params.days = days.value
    if (selectedTeamId.value && selectedTeamId.value !== 'all') params.team_id = selectedTeamId.value
    const res = await api.get('/api/system/analytics', { params })
    data.value = res.data
  } finally {
    loading.value = false
  }
}

async function fetchTeams() {
  try {
    teams.value = (await api.get('/api/org/teams', { _skipErrorToast: true })).data
  } catch {}
}

onMounted(() => { fetchTeams(); fetchData() })
</script>

<style scoped>
.page-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 24px; }
.page-title { font-size: 22px; font-weight: 700; margin-bottom: 4px; }
.page-desc { color: var(--text-secondary); font-size: 14px; }
.header-actions { display: flex; align-items: center; gap: 8px; }

.summary-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-bottom: 24px; }
.summary-card {
  background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-md);
  padding: 24px; text-align: center;
}
.summary-val { font-size: 32px; font-weight: 700; display: block; font-variant-numeric: tabular-nums; color: var(--accent-primary); }
.summary-lbl { font-size: 13px; color: var(--text-secondary); margin-top: 4px; display: block; }

.section-card {
  background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-md);
  padding: 24px; margin-bottom: 20px;
}
.section-title { font-size: 16px; font-weight: 600; margin-bottom: 16px; }

/* 趋势图 */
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

.empty-hint { text-align: center; padding: 32px 0; color: var(--text-muted); font-size: 14px; }

/* AI准确率 */
.section-desc { font-size: 13px; color: var(--text-muted); margin: -8px 0 16px; }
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

@media (max-width: 768px) {
  .summary-grid { grid-template-columns: 1fr; }
  .accuracy-grid { grid-template-columns: 1fr; }
  .dist-grid { grid-template-columns: 1fr; }
  .ranking-title { width: 120px; }
  .feedback-summary { grid-template-columns: 1fr; }
}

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

/* 招聘漏斗 */
.section-desc { font-size: 13px; color: var(--text-muted); margin: -4px 0 16px; }
.funnel-chart { display: flex; flex-direction: column; gap: 4px; }
.funnel-stage { display: flex; flex-direction: column; align-items: center; }
.funnel-info { display: flex; align-items: center; gap: 12px; width: 100%; margin-bottom: 6px; }
.funnel-label { width: 80px; font-size: 13px; color: var(--text-secondary); text-align: right; flex-shrink: 0; }
.funnel-count { font-size: 15px; font-weight: 700; font-variant-numeric: tabular-nums; min-width: 60px; }
.funnel-rate { font-size: 12px; color: var(--text-muted); margin-left: auto; }
.funnel-bar-wrap { width: 100%; height: 28px; background: #f1f5f9; border-radius: 6px; overflow: hidden; display: flex; justify-content: center; }
.funnel-bar { height: 100%; border-radius: 6px; transition: width 0.5s ease; }
.funnel-arrow { color: var(--text-muted); font-size: 14px; padding: 2px 0; line-height: 1; }
</style>
