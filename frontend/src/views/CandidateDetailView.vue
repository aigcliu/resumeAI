<template>
  <div class="detail-page" v-loading="loading">
    <div class="page-header">
      <el-button text @click="$router.back()" class="back-btn">
        <el-icon><ArrowLeft /></el-icon><span>返回</span>
      </el-button>
      <el-button @click="dlResume"><el-icon><Download /></el-icon>下载原始简历</el-button>
      <el-button @click="previewResume" v-if="canPreview"><el-icon><View /></el-icon>预览简历</el-button>
      <el-button @click="handleRescore" :loading="rescoring"><el-icon><RefreshRight /></el-icon>重新打分</el-button>
    </div>

    <div class="detail-layout" v-if="data">
      <!-- 左侧信息 -->
      <div class="info-panel">
        <div class="profile-card">
          <div class="profile-header">
            <div class="avatar">{{ data.name?.[0] || '?' }}</div>
            <div>
              <h2 class="name">{{ data.name }}</h2>
            </div>
          </div>
        </div>

        <div class="score-card" v-if="data.position">
          <h4 class="sec-title">
            <el-icon><Briefcase /></el-icon>{{ data.position.position_title }}
            <el-tag size="small" :type="stType(data.status)" effect="dark" style="margin-left:8px">{{ stLabel(data.status) }}</el-tag>
          </h4>
          <div class="score-row">
            <span class="score-label">岗位匹配度</span>
            <ScoreBar :score="data.job_match_score" />
          </div>
          <template v-if="data.job_match_reason">
            <template v-if="parseReason(data.job_match_reason)?.pros">
              <div class="reason-group reason-pros">
                <span class="reason-tag tag-pro">✔ 推荐理由</span>
                <ul><li v-for="(p, i) in parseReason(data.job_match_reason).pros" :key="i">{{ p }}</li></ul>
              </div>
              <div class="reason-group reason-cons" v-if="parseReason(data.job_match_reason).cons.length">
                <span class="reason-tag tag-con">✘ 不足之处</span>
                <ul><li v-for="(p, i) in parseReason(data.job_match_reason).cons" :key="i">{{ p }}</li></ul>
              </div>
            </template>
            <ul class="reason-list" v-else>
              <li v-for="(p, i) in parseReason(data.job_match_reason).plain" :key="i">{{ p }}</li>
            </ul>
          </template>
          <div class="score-row" style="margin-top: 8px;">
            <span class="score-label">能力得分</span>
            <ScoreBar :score="data.ability_score" />
          </div>
          <template v-if="data.ability_reason">
            <template v-if="parseReason(data.ability_reason)?.pros">
              <div class="reason-group reason-pros">
                <span class="reason-tag tag-pro">✔ 推荐理由</span>
                <ul><li v-for="(p, i) in parseReason(data.ability_reason).pros" :key="i">{{ p }}</li></ul>
              </div>
              <div class="reason-group reason-cons" v-if="parseReason(data.ability_reason).cons.length">
                <span class="reason-tag tag-con">✘ 不足之处</span>
                <ul><li v-for="(p, i) in parseReason(data.ability_reason).cons" :key="i">{{ p }}</li></ul>
              </div>
            </template>
            <ul class="reason-list" v-else>
              <li v-for="(p, i) in parseReason(data.ability_reason).plain" :key="i">{{ p }}</li>
            </ul>
          </template>
          <div class="info-grid">
            <div class="info-item">
              <span class="info-label">学校档次</span>
              <el-tag size="small" effect="plain">{{ data.school_level || '-' }}</el-tag>
            </div>
            <div class="info-item">
              <span class="info-label">优先级</span>
              <el-tag size="small" effect="dark" :type="prioTag(data.candidate_priority)">{{ data.candidate_priority || '-' }}</el-tag>
            </div>
            <div class="info-item">
              <span class="info-label">建议</span>
              <span class="sug-text">{{ data.suggestion || '-' }}</span>
            </div>
          </div>

          <!-- AI评分反馈 -->
          <div class="feedback-section" v-if="data.ability_score != null">
            <div class="feedback-header">
              <span class="feedback-title">AI评分是否准确？</span>
              <span class="feedback-ver" v-if="data.score_version">{{ data.score_version }}</span>
            </div>
            <div class="feedback-btns">
              <button
                :class="['fb-btn', { active: data.score_feedback === 'accurate' }]"
                @click="submitFeedback('accurate')"
              >准确</button>
              <button
                :class="['fb-btn fb-high', { active: data.score_feedback === 'too_high' }]"
                @click="submitFeedback('too_high')"
              >偏高</button>
              <button
                :class="['fb-btn fb-low', { active: data.score_feedback === 'too_low' }]"
                @click="submitFeedback('too_low')"
              >偏低</button>
            </div>
          </div>
        </div>

        <div class="info-section" v-if="education.length">
          <h4 class="sec-title"><el-icon><School /></el-icon>学历信息</h4>
          <div class="edu-item" v-for="(e, i) in education" :key="i">
            <div class="edu-degree">{{ e.degree }}</div>
            <div><span class="edu-school">{{ e.school }}</span><span class="edu-major">{{ e.major }}</span></div>
          </div>
        </div>

        <div class="info-section" v-if="workExp.length">
          <h4 class="sec-title"><el-icon><OfficeBuilding /></el-icon>工作经历</h4>
          <div class="work-item" v-for="(w, i) in workExp" :key="i">
            <div class="work-head"><span class="work-co">{{ w.company }}</span><span class="work-pos">{{ w.position }}</span></div>
            <p class="work-desc">{{ w.description }}</p>
          </div>
        </div>
      </div>

      <!-- 右侧简历 -->
      <div class="resume-panel">
        <div class="resume-card">
          <h4 class="sec-title"><el-icon><Document /></el-icon>完整简历</h4>
          <div class="resume-content" v-html="renderedMd"></div>
          <div v-if="!data.resume_markdown" class="empty-resume">
            <el-icon :size="36" color="var(--text-muted)"><Document /></el-icon>
            <p>简历内容暂未解析</p>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import MarkdownIt from 'markdown-it'
import api from '../api'
import { parseReason, prioTag } from '../utils/candidate'
import ScoreBar from '../components/ScoreBar.vue'

const route = useRoute()
const cid = route.params.id
const loading = ref(false)
const rescoring = ref(false)
const data = ref(null)
const md = new MarkdownIt({ html: false, breaks: true })

const education = computed(() => data.value?.education || [])
const workExp = computed(() => data.value?.work_experience || [])
const renderedMd = computed(() => data.value?.resume_markdown ? md.render(data.value.resume_markdown) : '')

const stType = s => ({ pending:'info', approved:'success', rejected:'danger', exported:'warning' })[s] || 'info'
const stLabel = s => ({ pending:'待筛选', approved:'通过', rejected:'淘汰', exported:'已导出' })[s] || s

async function fetchDetail() {
  loading.value = true
  try { data.value = (await api.get(`/api/candidates/${cid}`)).data } finally { loading.value = false }
}

const canPreview = computed(() => {
  const fn = data.value?.original_filename || ''
  return /\.(pdf|jpg|jpeg|png)$/i.test(fn)
})

async function previewResume() {
  window.open(`/api/candidates/${cid}/resume/preview`, '_blank')
}

async function handleRescore() {
  try {
    await ElMessageBox.confirm('确认重新触发AI打分？这将覆盖当前评分结果。', '重新打分', { type: 'warning' })
  } catch { return }
  rescoring.value = true
  try {
    const res = await api.post(`/api/candidates/${cid}/rescore`)
    ElMessage.success(`打分完成：能力 ${res.data.ability_score}，匹配 ${res.data.job_match_score}`)
    await fetchDetail()
  } catch (e) {
    ElMessage.error('重新打分失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    rescoring.value = false
  }
}

async function submitFeedback(feedback) {
  // 点击已选中的按钮则取消反馈
  const val = data.value.score_feedback === feedback ? '' : feedback
  try {
    await api.put(`/api/candidates/${cid}/score-feedback`, { feedback: val })
    data.value.score_feedback = val || null
  } catch (e) {
    ElMessage.error('反馈提交失败')
  }
}

async function dlResume() {
  try {
    const res = await api.get(`/api/candidates/${cid}/resume/download`, { responseType: 'blob' })
    const disposition = res.headers['content-disposition'] || ''
    const match = disposition.match(/filename\*?=(?:UTF-8'')?(.+)/i)
    const filename = match ? decodeURIComponent(match[1]) : `简历_${data.value?.name || cid}.pdf`
    const url = URL.createObjectURL(res.data)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    a.click()
    URL.revokeObjectURL(url)
  } catch {}
}

onMounted(fetchDetail)
</script>

<style scoped>
.page-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 24px; }
.back-btn { color: var(--text-secondary) !important; font-size: 14px; display: flex; align-items: center; gap: 4px; }
.detail-layout { display: grid; grid-template-columns: 420px 1fr; gap: 24px; align-items: start; }
@media (max-width: 1100px) { .detail-layout { grid-template-columns: 1fr; } }
.info-panel { display: flex; flex-direction: column; gap: 16px; }
.profile-card, .score-card, .info-section {
  background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-md); padding: 20px;
}
.profile-header { display: flex; align-items: center; gap: 16px; }
.avatar {
  width: 52px; height: 52px; background: var(--accent-gradient); border-radius: 14px;
  display: flex; align-items: center; justify-content: center; font-size: 22px; font-weight: 700; color: #fff;
}
.name { font-size: 20px; font-weight: 700; }
.sec-title { display: flex; align-items: center; gap: 8px; font-size: 15px; font-weight: 600; margin-bottom: 16px; }
.score-row { display: flex; align-items: center; gap: 12px; margin-bottom: 6px; }
.score-label { font-size: 13px; color: var(--text-secondary); min-width: 72px; }
.reason-list { color: var(--text-secondary); font-size: 12px; line-height: 1.8; margin: 0 0 12px 0; padding-left: 100px; list-style: disc; }
.reason-list li { margin-bottom: 2px; }
.reason-group { margin: 6px 0 8px 84px; padding: 8px 12px; border-radius: 6px; font-size: 12px; line-height: 1.8; }
.reason-group ul { margin: 4px 0 0 0; padding-left: 18px; list-style: disc; }
.reason-group li { margin-bottom: 1px; }
.reason-tag { font-size: 12px; font-weight: 600; }
.reason-pros { background: #f0fdf4; border-left: 3px solid #22c55e; }
.reason-pros, .reason-pros li { color: #15803d; }
.tag-pro { color: #16a34a; }
.reason-cons { background: #fff7ed; border-left: 3px solid #f97316; }
.reason-cons, .reason-cons li { color: #9a3412; }
.tag-con { color: #ea580c; }
.info-grid { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--border-color); }
.info-item { display: flex; flex-direction: column; gap: 6px; }
.info-label { font-size: 12px; color: var(--text-muted); }
.sug-text { font-size: 14px; font-weight: 600; color: var(--accent-primary); }
.edu-item { display: flex; align-items: flex-start; gap: 12px; padding: 10px 0; border-bottom: 1px solid var(--border-color); }
.edu-item:last-child { border-bottom: none; }
.edu-degree { background: rgba(88,166,255,0.12); color: var(--accent-primary); padding: 3px 10px; border-radius: 4px; font-size: 12px; font-weight: 600; white-space: nowrap; }
.edu-school { font-size: 14px; font-weight: 600; }
.edu-major { display: block; font-size: 13px; color: var(--text-secondary); margin-top: 2px; }
.work-item { padding: 10px 0; border-bottom: 1px solid var(--border-color); }
.work-item:last-child { border-bottom: none; }
.work-head { display: flex; gap: 8px; margin-bottom: 4px; }
.work-co { font-weight: 600; font-size: 14px; }
.work-pos { color: var(--text-secondary); font-size: 13px; }
.work-desc { color: var(--text-secondary); font-size: 13px; line-height: 1.5; }
.resume-panel { position: sticky; top: 84px; }
.resume-card { background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-md); padding: 24px; max-height: calc(100vh - 120px); overflow-y: auto; }
.resume-content { font-size: 14px; line-height: 1.8; color: var(--text-primary); }
.resume-content :deep(h1), .resume-content :deep(h2), .resume-content :deep(h3) { margin-top: 16px; margin-bottom: 8px; }
.resume-content :deep(p) { margin-bottom: 8px; }
.resume-content :deep(ul), .resume-content :deep(ol) { padding-left: 20px; margin-bottom: 8px; }
.resume-content :deep(img) { display: none; }
.empty-resume { text-align: center; padding: 60px 0; color: var(--text-muted); }
.empty-resume p { margin-top: 8px; font-size: 14px; }

/* AI评分反馈 */
.feedback-section { margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--border-color); }
.feedback-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
.feedback-title { font-size: 13px; color: var(--text-secondary); font-weight: 500; }
.feedback-ver { font-size: 11px; color: var(--text-muted); background: #f1f5f9; padding: 1px 6px; border-radius: 3px; }
.feedback-btns { display: flex; gap: 8px; }
.fb-btn {
  flex: 1; padding: 6px 0; border: 1px solid var(--border-color); border-radius: 6px; background: #fff;
  font-size: 13px; color: var(--text-secondary); cursor: pointer; transition: all 0.2s;
}
.fb-btn:hover { border-color: #10b981; color: #10b981; }
.fb-btn.active { background: #ecfdf5; border-color: #10b981; color: #10b981; font-weight: 600; }
.fb-btn.fb-high:hover { border-color: #f59e0b; color: #f59e0b; }
.fb-btn.fb-high.active { background: #fffbeb; border-color: #f59e0b; color: #f59e0b; }
.fb-btn.fb-low:hover { border-color: #ef4444; color: #ef4444; }
.fb-btn.fb-low.active { background: #fef2f2; border-color: #ef4444; color: #ef4444; }
</style>
