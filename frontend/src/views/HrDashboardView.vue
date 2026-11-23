<template>
  <div class="hr-page">
    <!-- 团队选择器（多团队时显示） -->
    <div class="team-selector" v-if="hrTeams.length > 1">
      <el-select v-model="selectedTeamId" placeholder="选择团队" size="default"
        style="width: 240px" @change="onTeamChange">
        <el-option v-for="t in hrTeams" :key="t.id" :label="t.name" :value="t.id" />
      </el-select>
    </div>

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
        <el-upload
          ref="importUploadRef"
          :show-file-list="false"
          :before-upload="beforeImportExcel"
          :http-request="handleImportExcel"
          accept=".xlsx"
          drag
          class="import-upload"
        >
          <div class="import-upload-trigger">
            <el-icon><Upload /></el-icon>
            <span>导入面试状态</span>
          </div>
        </el-upload>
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

    <!-- 选中候选人时显示操作按钮 -->
    <div class="action-bar" v-if="selectedIds.length">
      <el-button size="small" @click="handleBatchDownload">
        <el-icon><Download /></el-icon>{{ selectedIds.length === 1 ? '下载简历' : `批量下载简历 (${selectedIds.length})` }}
      </el-button>
      <el-button size="small" type="primary" @click="showBatchStatusDialog">
        <el-icon><Edit /></el-icon>批量修改进度 ({{ selectedIds.length }})
      </el-button>
      <el-button size="small" @click="showBatchInterviewerDialog">
        <el-icon><User /></el-icon>批量设置面试官
      </el-button>
      <el-button size="small" @click="showExportDialog" v-if="selectedIds.length > 0">
        <el-icon><Document /></el-icon>导出面试安排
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
            <el-button link type="primary" @click="openPositionDetail(row.position_id)">{{ row.position_title }}</el-button>
          </template>
        </el-table-column>
        <el-table-column label="一面面试官" width="100" align="center">
          <template #default="{ row }">
            <span>{{ row.interviewer_round1 || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="二面面试官" width="100" align="center">
          <template #default="{ row }">
            <span>{{ row.interviewer_round2 || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="三面面试官" width="100" align="center">
          <template #default="{ row }">
            <span>{{ row.interviewer_round3 || '-' }}</span>
          </template>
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
          <template #default="{ row }">
            <span>{{ row.team_manager || '-' }}</span>
          </template>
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

    <!-- 候选人详情抽屉 -->
    <el-drawer v-model="drawerVisible" :title="drawerRow?.name || '候选人详情'" size="55%" direction="rtl" :destroy-on-close="false">
      <template #header>
        <div class="drawer-header" v-if="drawerRow">
          <span class="drawer-title">{{ drawerRow.name }}</span>
          <el-button size="small" @click="dlResume(drawerRow)"><el-icon><Download /></el-icon>下载简历</el-button>
        </div>
      </template>
      <template v-if="drawerRow">
        <!-- HR 操作区 -->
        <div class="drawer-toolbar">
          <div class="hr-drawer-controls">
            <div class="hr-control-item">
              <span class="hr-ctrl-label">面试进度</span>
              <el-select v-model="drawerRow.interview_status" size="small" style="width:180px"
                @change="saveDrawerField(drawerRow, 'interview_status')"
                filterable allow-create default-first-option placeholder="选择或输入状态">
                <el-option v-for="s in allStatuses" :key="s" :value="s" :label="s" />
              </el-select>
            </div>
          </div>
          <div class="hr-info-row">
            <div class="hr-info-item">
              <span class="hr-ctrl-label">面试岗位</span>
              <span>{{ drawerRow.position_title }}</span>
            </div>
            <div class="hr-info-item">
              <span class="hr-ctrl-label">面试官</span>
              <div class="hr-int-edit">
                <div class="hr-int-row">
                  <span class="hr-int-label">一面</span>
                  <el-input v-model="drawerRow.interviewer_round1" size="small" placeholder="面试官"
                    style="width:120px" @blur="saveDrawerField(drawerRow, 'interviewer_round1')" />
                </div>
                <div class="hr-int-row">
                  <span class="hr-int-label">二面</span>
                  <el-input v-model="drawerRow.interviewer_round2" size="small" placeholder="面试官"
                    style="width:120px" @blur="saveDrawerField(drawerRow, 'interviewer_round2')" />
                </div>
                <div class="hr-int-row">
                  <span class="hr-int-label">三面</span>
                  <el-input v-model="drawerRow.interviewer_round3" size="small" placeholder="面试官"
                    style="width:120px" @blur="saveDrawerField(drawerRow, 'interviewer_round3')" />
                </div>
              </div>
            </div>
          </div>
        </div>
        <!-- 主体内容（左右两栏布局） -->
        <div class="drawer-layout">
          <!-- 左侧信息 -->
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
            <!-- 操作记录 & 评论 -->
            <div class="drawer-card">
              <div class="sec-title"><el-icon><ChatDotRound /></el-icon>操作记录</div>
              <div class="comment-input">
                <el-input v-model="commentText" size="small" placeholder="添加评论..." @keyup.enter="submitComment">
                  <template #append>
                    <el-button :loading="commentLoading" @click="submitComment">发送</el-button>
                  </template>
                </el-input>
              </div>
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

    <!-- 岗位详情对话框 -->
    <el-dialog v-model="positionDialogVisible" title="岗位描述" width="600px">
      <div class="position-detail" v-if="positionDetail">
        <div class="desc-content">{{ positionDetail.description }}</div>
      </div>
      <template #footer>
        <el-button @click="positionDialogVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <!-- 批量修改进度对话框 -->
    <el-dialog v-model="batchStatusDialog" title="批量修改面试进度" width="400px">
      <p class="batch-tip">将为选中的 <b>{{ selectedIds.length }}</b> 位候选人修改面试进度</p>
      <el-form label-width="80px" style="margin-top:16px">
        <el-form-item label="面试进度">
          <el-select v-model="batchStatus" placeholder="请选择或输入自定义状态" style="width:100%"
            filterable allow-create default-first-option>
            <el-option v-for="s in allStatuses" :key="s" :value="s" :label="s" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="batchStatusDialog = false">取消</el-button>
        <el-button type="primary" :loading="batchLoading" @click="doBatchStatus">确定</el-button>
      </template>
    </el-dialog>

    <!-- 导出面试安排对话框 -->
    <el-dialog v-model="exportDialogVisible" title="导出面试安排" width="500px">
      <p class="export-tip">确定要导出选中的 <b>{{ selectedIds.length }}</b> 位候选人的面试安排吗？</p>
      <el-checkbox v-model="includeResumes" style="margin-top:12px">同时包含简历文件</el-checkbox>
      <template #footer>
        <el-button @click="exportDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="doExport">导出</el-button>
      </template>
    </el-dialog>

    <!-- 批量设置面试官对话框 -->
    <el-dialog v-model="batchInterviewerDialog" title="批量设置面试官" width="400px">
      <p class="batch-tip">将为选中的 <b>{{ selectedIds.length }}</b> 位候选人设置面试官</p>
      <el-form label-width="60px" style="margin-top:16px">
        <el-form-item label="一面">
          <el-input v-model="batchInterviewer.r1" placeholder="面试官姓名" />
        </el-form-item>
        <el-form-item label="二面">
          <el-input v-model="batchInterviewer.r2" placeholder="面试官姓名" />
        </el-form-item>
        <el-form-item label="三面">
          <el-input v-model="batchInterviewer.r3" placeholder="面试官姓名" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="batchInterviewerDialog = false">取消</el-button>
        <el-button type="primary" :loading="batchLoading" @click="doBatchInterviewer">确定</el-button>
      </template>
    </el-dialog>

    <!-- 导入面试状态预览对话框 -->
    <el-dialog v-model="importDialogVisible" title="导入面试状态预览" width="950px" :close-on-click-modal="false">
      <div v-if="importLoading" class="import-loading">
        <el-icon class="spin"><Loading /></el-icon>
        <span>正在解析Excel...</span>
      </div>
      <div v-else-if="importPreview">
        <div class="import-summary">
          <el-tag>系统候选人: {{ importPreview.total_rows }}</el-tag>
          <el-tag type="success">Excel中找到: {{ importPreview.matched_count }}</el-tag>
          <el-tag type="info">Excel中未找到: {{ importPreview.unmatched_count }}</el-tag>
          <el-tag v-if="importPreview.skipped_count > 0" type="warning">已跳过: {{ importPreview.skipped_count }}</el-tag>
        </div>
        <el-table :data="importPreview.items" max-height="400px" style="margin-top:12px">
          <el-table-column label="候选人姓名" prop="matched_name" width="100" />
          <el-table-column label="一面面试官" prop="excel_interviewer" width="100" />
          <el-table-column label="当前状态" width="120">
            <template #default="{ row }">
              <span class="text-muted">{{ row.current_interview_status || '-' }}</span>
            </template>
          </el-table-column>
          <el-table-column label="Excel状态" width="120">
            <template #default="{ row }">
              <el-tag v-if="row.excel_status" size="small">{{ row.excel_status }}</el-tag>
              <span v-else class="text-muted">-</span>
            </template>
          </el-table-column>
          <el-table-column label="将更新为" width="120">
            <template #default="{ row }">
              <span v-if="row.will_update" class="text-success">{{ row.new_interview_status }}</span>
              <span v-else class="text-muted">-</span>
            </template>
          </el-table-column>
          <el-table-column label="结果" min-width="140">
            <template #default="{ row }">
              <el-tag v-if="row.will_update" type="warning" size="small">待更新</el-tag>
              <el-tag v-else-if="row.excel_status" type="info" size="small">状态未变化</el-tag>
              <span v-else class="text-muted">{{ row.reason }}</span>
            </template>
          </el-table-column>
        </el-table>
      </div>
      <template #footer>
        <div class="import-footer">
          <div class="import-footer-left">
            <el-button v-if="unmatchedItems.length > 0" @click="exportUnmatched">
              <el-icon><Download /></el-icon>导出未匹配 ({{ unmatchedItems.length }}条)
            </el-button>
          </div>
          <div class="import-footer-right">
            <el-button @click="importDialogVisible = false">取消</el-button>
            <el-button type="primary" @click="doImportConfirm" :disabled="!hasUpdates" :loading="importConfirming">
              确认导入 ({{ updateCount }}条)
            </el-button>
          </div>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Download, Document, Search, School, OfficeBuilding, Briefcase, Edit, User, Clock, Upload, Loading, ChatDotRound } from '@element-plus/icons-vue'
import { parseReason, prioTag } from '../utils/candidate'
import MarkdownIt from 'markdown-it'
import * as XLSX from 'xlsx'
import api from '../api'
import ScoreBar from '../components/ScoreBar.vue'

const md = new MarkdownIt({ html: true, breaks: true })

// 判断面试状态是否超过2天（针对"已跟进面试"状态）
function isStaleFollowUp(row) {
  if (row.interview_status !== '已跟进面试') return false
  
  // 优先使用 interview_status_updated_at，如果没有则用 reviewed_at
  const statusTime = row.interview_status_updated_at || row.reviewed_at
  if (!statusTime) return false
  
  const updated = new Date(statusTime)
  const now = new Date()
  const diffDays = Math.floor((now - updated) / (1000 * 60 * 60 * 24))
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

// 团队选择
const hrTeams = ref([])
const selectedTeamId = ref(null)

// 批量修改进度
const batchStatusDialog = ref(false)
const batchStatus = ref('')
const batchLoading = ref(false)

// 导出面试安排
const exportDialogVisible = ref(false)
const includeResumes = ref(true)

// 批量设置面试官
const batchInterviewerDialog = ref(false)
const batchInterviewer = reactive({ r1: '', r2: '', r3: '' })

// 导入面试状态
const importUploadRef = ref(null)
const importDialogVisible = ref(false)
const importLoading = ref(false)
const importPreview = ref(null)
const importConfirming = ref(false)

const hasUpdates = computed(() => importPreview.value?.items?.some(item => item.will_update))
const updateCount = computed(() => importPreview.value?.items?.filter(item => item.will_update).length || 0)
const unmatchedItems = computed(() => importPreview.value?.items?.filter(item => !item.excel_status && !item.reason.startsWith('跳过')) || [])

// 抽屉
const drawerVisible = ref(false)
const drawerRow = ref(null)
const drawerDetail = ref(null)
const followUps = ref([])
const followUpsLoading = ref(false)
const commentText = ref('')
const commentLoading = ref(false)
const cityFilter = ref('')
const cityOptions = ref([])
const renderedResume = computed(() => drawerDetail.value?.resume_markdown ? md.render(drawerDetail.value.resume_markdown) : '')

// 岗位详情对话框
const positionDialogVisible = ref(false)
const positionDetail = ref(null)



function formatTime(isoString) {
  if (!isoString) return ''
  const d = new Date(isoString)
  const now = new Date()
  const diff = now - d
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

async function submitComment() {
  const text = commentText.value.trim()
  if (!text || !drawerRow.value) return
  commentLoading.value = true
  try {
    await api.post(`/api/candidates/${drawerRow.value.candidate_id}/comments`, { content: text })
    commentText.value = ''
    // refresh follow-ups
    const res = await api.get(`/api/candidates/${drawerRow.value.candidate_id}/follow-ups`)
    followUps.value = res.data
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '评论失败')
  } finally { commentLoading.value = false }
}

async function fetchTeams() {
  try {
    const res = await api.get('/api/hr/teams')
    hrTeams.value = res.data
    if (hrTeams.value.length === 1) {
      selectedTeamId.value = hrTeams.value[0].id
    }
  } catch (err) {
    // 团队加载失败不阻塞页面
  }
}

function onTeamChange() {
  currentPage.value = 1
  fetchStats()
  fetchCandidates()
  fetchPositions()
  fetchStatuses()
}

async function fetchStats() {
  statsLoading.value = true
  try {
    const params = {}
    if (selectedTeamId.value) params.team_id = selectedTeamId.value
    const res = await api.get('/api/hr/dashboard', { params })
    stats.value = res.data
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '获取看板数据失败')
  } finally { statsLoading.value = false }
}

// 更新URL参数
function updateQuery() {
  const query = {}
  if (filter.value) query.interview_status = filter.value
  if (searchName.value) query.search = searchName.value
  if (positionFilter.value) query.position_id = positionFilter.value
  router.replace({ query })
}

// 筛选变更处理
function onFilterChange() {
  currentPage.value = 1
  updateQuery()
  fetchCandidates()
}

// 分页变更
function onPageChange(page) {
  currentPage.value = page
  fetchCandidates()
}

// 防抖搜索
let searchTimer = null
function onSearchInput() {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    onFilterChange()
  }, 400)
}

async function fetchCandidates() {
  loading.value = true
  try {
    const params = { page: currentPage.value, page_size: pageSize.value }
    if (selectedTeamId.value) params.team_id = selectedTeamId.value
    if (filter.value) params.interview_status = filter.value
    if (searchName.value.trim()) params.search = searchName.value.trim()
    if (positionFilter.value) params.position_id = positionFilter.value
    if (cityFilter.value) params.city = cityFilter.value
    const res = await api.get('/api/hr/candidates', { params })
    candidates.value = res.data.items
    totalCandidates.value = res.data.total
    if (res.data.cities) cityOptions.value = res.data.cities
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '获取候选人列表失败')
  } finally { loading.value = false }
}

async function fetchPositions() {
  try {
    const params = {}
    if (selectedTeamId.value) params.team_id = selectedTeamId.value
    const res = await api.get('/api/hr/positions', { params })
    positions.value = res.data
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '获取岗位列表失败')
  }
}

async function fetchStatuses() {
  try {
    const params = {}
    if (selectedTeamId.value) params.team_id = selectedTeamId.value
    const res = await api.get('/api/hr/statuses', { params })
    allStatuses.value = res.data
  } catch {
    // 失败时保留默认3个状态
  }
}

function setFilter(val) {
  filter.value = filter.value === val ? '' : val
  currentPage.value = 1
  fetchCandidates()
}

// 批量修改进度
function showBatchStatusDialog() {
  batchStatus.value = ''
  batchStatusDialog.value = true
}

async function doBatchStatus() {
  if (!batchStatus.value) {
    ElMessage.warning('请选择面试进度')
    return
  }
  batchLoading.value = true
  try {
    await api.post('/api/hr/batch-update', {
      updates: selectedIds.value.map(cid => ({
        candidate_id: cid,
        interview_status: batchStatus.value,
      }))
    })
    ElMessage.success(`已为 ${selectedIds.value.length} 位候选人修改进度`)
    batchStatusDialog.value = false
    fetchCandidates()
    fetchStats()
    fetchStatuses()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '批量修改进度失败')
  } finally {
    batchLoading.value = false
  }
}

// 导出面试安排
function showExportDialog() {
  includeResumes.value = true
  exportDialogVisible.value = true
}

async function doExport() {
  try {
    const res = await api.post('/api/export/hr/interview-list',
      { candidate_ids: selectedIds.value, include_resumes: includeResumes.value },
      { responseType: 'blob' }
    )
    // 检查是否返回了错误信息(JSON)
    const contentType = res.headers['content-type'] || ''
    if (contentType.includes('application/json')) {
      const text = await res.data.text()
      const err = JSON.parse(text)
      ElMessage.error(err.detail || '导出失败')
      return
    }
    const now = new Date()
    const timestamp = `${now.getFullYear()}${String(now.getMonth()+1).padStart(2,'0')}${String(now.getDate()).padStart(2,'0')}${String(now.getHours()).padStart(2,'0')}${String(now.getMinutes()).padStart(2,'0')}`
    const isZip = includeResumes.value
    const url = URL.createObjectURL(res.data)
    const a = document.createElement('a')
    a.href = url
    a.download = isZip ? `面试安排_${timestamp}.zip` : `面试安排表_${timestamp}.xlsx`
    a.click()
    URL.revokeObjectURL(url)
    ElMessage.success('导出成功')
    exportDialogVisible.value = false
  } catch (err) {
    console.error('导出失败:', err)
    const msg = err.response?.data?.detail || err.message || '导出失败'
    ElMessage.error(msg)
  }
}

// 批量设置面试官
const pendingCandidates = ref([])  // 待筛选的候选人列表

async function showBatchInterviewerDialog() {
  // 检查选中的候选人中是否有"待筛选"状态
  pendingCandidates.value = selectedIds.value
    .map(cid => candidates.value.find(c => c.candidate_id === cid))
    .filter(c => c && c.status === 'pending')

  if (pendingCandidates.value.length > 0) {
    // 有待筛选的候选人，弹出确认对话框
    const names = pendingCandidates.value.map(c => c.name).join('、')
    try {
      await ElMessageBox.confirm(
        `以下候选人状态为"待筛选"：${names}。是否将他们改为"通过"状态后继续安排面试官？`,
        '状态确认',
        { confirmButtonText: '确认为通过并继续', cancelButtonText: '取消', type: 'warning' }
      )
      // 用户确认，先将待筛选的改为通过
      await approvePendingCandidates()
      // 然后打开面试官对话框
      openInterviewerDialog()
    } catch {
      // 用户取消
    }
  } else {
    // 没有待筛选的，直接打开面试官对话框
    openInterviewerDialog()
  }
}

async function approvePendingCandidates() {
  // 批量将待筛选的候选人改为通过
  const updates = pendingCandidates.value.map(c => ({
    candidate_id: c.candidate_id,
    status: 'approved'
  }))
  await api.post('/api/hr/batch-update', { updates })
  ElMessage.success(`已将 ${pendingCandidates.value.length} 位候选人状态改为"通过"`)
  fetchCandidates()
}

function openInterviewerDialog() {
  batchInterviewer.r1 = ''
  batchInterviewer.r2 = ''
  batchInterviewer.r3 = ''
  batchInterviewerDialog.value = true
}

async function doBatchInterviewer() {
  if (!batchInterviewer.r1 && !batchInterviewer.r2 && !batchInterviewer.r3) {
    ElMessage.warning('请至少填写一位面试官')
    return
  }
  batchLoading.value = true
  try {
    await api.post('/api/hr/batch-update', {
      updates: selectedIds.value.map(cid => ({
        candidate_id: cid,
        interviewer_round1: batchInterviewer.r1 || undefined,
        interviewer_round2: batchInterviewer.r2 || undefined,
        interviewer_round3: batchInterviewer.r3 || undefined,
      }))
    })
    ElMessage.success(`已为 ${selectedIds.value.length} 位候选人设置面试官`)
    batchInterviewerDialog.value = false
    fetchCandidates()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '批量设置面试官失败')
  } finally {
    batchLoading.value = false
  }
}

async function saveHrUpdate(row) {
  try {
    await api.put(`/api/candidates/${row.candidate_id}/hr-update`, {
      interview_status: row.interview_status,
    })
    fetchStats()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '更新失败')
  }
}

async function saveDrawerField(row, field) {
  try {
    const payload = {}
    payload[field] = row[field] || ''
    await api.put(`/api/candidates/${row.candidate_id}/hr-update`, payload)
    // 同步更新列表中的数据
    const listRow = candidates.value.find(c => c.candidate_id === row.candidate_id)
    if (listRow) listRow[field] = row[field]
    if (field === 'interview_status') { fetchStats(); fetchStatuses() }
    ElMessage.success('已保存')
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '保存失败')
  }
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
  // 获取跟进历史
  try {
    const res = await api.get(`/api/candidates/${row.candidate_id}/follow-ups`)
    followUps.value = res.data
  } catch (err) {
    // 跟进历史获取失败不阻塞
  }
}

async function openPositionDetail(positionId) {
  positionDetail.value = null
  positionDialogVisible.value = true
  try {
    const res = await api.get(`/api/hr/positions/${positionId}`)
    positionDetail.value = res.data
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '获取岗位详情失败')
  }
}

async function dlResume(row) {
  try {
    const res = await api.get(`/api/candidates/${row.candidate_id}/resume/download`, { responseType: 'blob' })
    const disposition = res.headers['content-disposition'] || ''
    const match = disposition.match(/filename\*?=(?:UTF-8'')?(.+)/i)
    const filename = match ? decodeURIComponent(match[1]) : `简历_${row.name}.pdf`
    const url = URL.createObjectURL(res.data)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    a.click()
    URL.revokeObjectURL(url)
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '下载简历失败')
  }
}

const onSelectionChange = rows => { selectedIds.value = rows.map(r => r.candidate_id) }

async function handleBatchDownload() {
  if (!selectedIds.value.length) return

  // 单个候选人直接下载
  if (selectedIds.value.length === 1) {
    const row = candidates.value.find(c => c.candidate_id === selectedIds.value[0])
    if (row) dlResume(row)
    return
  }

  // 多个候选人打包下载
  try {
    const now = new Date()
    const timestamp = `${now.getFullYear()}${String(now.getMonth()+1).padStart(2,'0')}${String(now.getDate()).padStart(2,'0')}${String(now.getHours()).padStart(2,'0')}${String(now.getMinutes()).padStart(2,'0')}`
    const res = await api.post('/api/candidates/batch-download', { candidate_ids: selectedIds.value }, { responseType: 'blob' })
    const url = URL.createObjectURL(res.data)
    const a = document.createElement('a')
    a.href = url
    a.download = `面试简历_${timestamp}.zip`
    a.click()
    URL.revokeObjectURL(url)
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '批量下载失败')
  }
}

// 导入面试状态
function beforeImportExcel(file) {
  if (!file.name.endsWith('.xlsx')) {
    ElMessage.error('请上传Excel文件(.xlsx)')
    return false
  }
  return true
}

async function handleImportExcel({ file }) {
  importLoading.value = true
  importDialogVisible.value = true
  importPreview.value = null

  const formData = new FormData()
  formData.append('file', file)

  try {
    const res = await api.post('/api/hr/import-preview', formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    })
    importPreview.value = res.data
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '解析Excel失败')
    importDialogVisible.value = false
  } finally {
    importLoading.value = false
  }
}

async function doImportConfirm() {
  if (!importPreview.value) return

  const updates = importPreview.value.items
    .filter(item => item.will_update && item.matched_candidate_id)
    .map(item => ({
      candidate_id: item.matched_candidate_id,
      interview_status: item.new_interview_status
    }))

  if (updates.length === 0) {
    ElMessage.warning('没有需要更新的候选人')
    return
  }

  importConfirming.value = true
  try {
    const res = await api.post('/api/hr/import-confirm', { updates })
    ElMessage.success(`成功更新 ${res.data.success_count} 位候选人状态`)
    if (res.data.failed_count > 0) {
      ElMessage.warning(`${res.data.failed_count} 位更新失败`)
    }
    importDialogVisible.value = false
    fetchCandidates()
    fetchStats()
    fetchStatuses()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '导入失败')
  } finally {
    importConfirming.value = false
  }
}

// 导出未匹配的候选人
function exportUnmatched() {
  if (!unmatchedItems.value.length) return
  
  // 构建数据
  const headers = ['候选人姓名', '一面面试官', '原因']
  const rows = unmatchedItems.value.map(item => [
    item.matched_name,
    item.excel_interviewer || '',
    item.reason
  ])
  
  // 使用xlsx库生成Excel文件
  const ws = XLSX.utils.aoa_to_sheet([headers, ...rows])
  const wb = XLSX.utils.book_new()
  XLSX.utils.book_append_sheet(wb, ws, '未匹配候选人')
  
  // 设置列宽
  ws['!cols'] = [
    { wch: 12 },  // 候选人姓名
    { wch: 12 },  // 一面面试官
    { wch: 30 },  // 原因
  ]
  
  // 下载文件
  XLSX.writeFile(wb, `Excel中未找到的候选人_${new Date().toISOString().slice(0,10)}.xlsx`)
  ElMessage.success(`已导出 ${unmatchedItems.value.length} 条记录`)
}

onMounted(async () => {
  await fetchTeams()
  fetchStats()
  fetchCandidates()
  fetchPositions()
  fetchStatuses()
})
</script>

<style scoped>
.hr-page { max-width: 1400px; }
.team-selector { margin-bottom: 16px; }
.page-header { margin-bottom: 24px; }
.page-title { font-size: 22px; font-weight: 700; color: var(--text-primary); }
.page-desc { color: var(--text-secondary); font-size: 14px; margin-top: 4px; }

/* 看板统计 */
.dashboard-row {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  margin-bottom: 24px;
}
.stat-card {
  position: relative;
  background: var(--bg-card);
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  padding: 20px 16px 16px;
  cursor: pointer;
  transition: all 0.2s;
  overflow: hidden;
  min-width: 180px;
  flex: 1;
}
.stat-card::before {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 3px;
}
.stat-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 4px 16px rgba(0,0,0,0.08);
}
.stat-card.active {
  border-color: var(--accent-primary);
  box-shadow: 0 0 0 2px rgba(59,130,246,0.15);
}
.stat-main {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.stat-num {
  font-size: 30px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  line-height: 1.1;
}
.stat-label {
  font-size: 13px;
  color: var(--text-secondary);
}
.stat-badge {
  position: absolute;
  top: 8px;
  right: 8px;
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 10px;
  line-height: 1.4;
}
.stat-badge.dim {
  opacity: 0.4;
}

/* 卡片颜色 */
.stat-card.pending::before { background: #2563eb; }
.stat-card.pending .stat-num { color: #2563eb; }
.stat-card.pending .stat-badge { background: #eff6ff; color: #2563eb; }

.stat-card.scheduled::before { background: #16a34a; }
.stat-card.scheduled .stat-num { color: #16a34a; }
.stat-card.scheduled .stat-badge { background: #f0fdf4; color: #16a34a; }

.stat-card.locked::before { background: #dc2626; }
.stat-card.locked .stat-num { color: #dc2626; }
.stat-card.locked .stat-badge { background: #fef2f2; color: #dc2626; }

.stat-card.rejected::before { background: #d97706; }
.stat-card.rejected .stat-num { color: #d97706; }
.stat-card.rejected .stat-badge { background: #fffbeb; color: #d97706; }

.stat-card.unreachable::before { background: #9333ea; }
.stat-card.unreachable .stat-num { color: #9333ea; }
.stat-card.unreachable .stat-badge { background: #faf5ff; color: #9333ea; }

.stat-card.other::before { background: #6366f1; }
.stat-card.other .stat-num { color: #6366f1; }
.stat-card.other .stat-badge { background: #eef2ff; color: #6366f1; }

/* 操作栏 */
.action-bar { display: flex; gap: 8px; margin-bottom: 12px; }

/* 筛选栏 */
.filter-bar {
  margin-bottom: 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
}
.filter-left { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.filter-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

/* HR备注单元格 */
.hr-remark-cell { display: flex; align-items: flex-start; gap: 4px; }
.hr-remark-cell .el-input { flex: 1; }
.template-btn { flex-shrink: 0; margin-top: 2px; }

/* 批量操作对话框 */
.batch-tip, .export-tip { font-size: 14px; color: #6b7280; }
.batch-tip b, .export-tip b { color: #2563eb; }

/* 表格 */
.table-wrapper {
  background: var(--bg-card);
  border-radius: var(--radius-md);
  border: 1px solid var(--border-color);
  overflow: hidden;
  box-shadow: var(--shadow-sm);
}
.muted { color: var(--text-muted); font-size: 13px; }
.city-tag {
  background: #f0f9ff;
  color: #0369a1;
  border: none;
  font-size: 10px;
  padding: 0 4px;
  height: 16px;
  line-height: 16px;
  margin-left: 4px;
}

/* 学历 */
/* 面试官 tags */
.int-tags { display: flex; flex-wrap: wrap; gap: 4px; }
.int-vertical { display: flex; flex-direction: column; gap: 2px; font-size: 13px; }
.int-line { color: var(--text-primary); }

/* 面试进度选择框 */
.hr-status-select { width: 150px; }

/* 导入上传区域 */
.import-upload :deep(.el-upload-dragger) {
  padding: 0;
  border: none;
  background: transparent;
}
.import-upload :deep(.el-upload-dragger):hover {
  border: none;
}
.import-upload-trigger {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  background: var(--el-color-success);
  color: #fff;
  border-radius: var(--el-border-radius-base);
  font-size: 14px;
  cursor: pointer;
  transition: background 0.2s;
}
.import-upload-trigger:hover {
  background: var(--el-color-success-light-3);
}

/* 状态单元格 */
.status-text { font-size: 14px; font-weight: 600; color: var(--text-primary); }

/* 停留过久状态 - 非scoped */
.hr-page .status-stale { color: var(--el-color-danger) !important; font-weight: 600; }
.hr-page .stale-badge {
  display: inline-block;
  margin-left: 4px;
  padding: 2px 6px;
  font-size: 12px;
  font-weight: normal;
  background: var(--el-color-danger);
  color: #fff;
  border-radius: 4px;
}

/* 抽屉内状态值 */
.status-value { font-size: 14px; font-weight: 600; color: var(--accent-primary); }

/* 导入对话框底部 */
.import-footer { display: flex; justify-content: space-between; align-items: center; width: 100%; }
.import-footer-left { flex: 1; }
.import-footer-right { display: flex; gap: 8px; }

.empty-state { text-align: center; padding: 80px 0; color: var(--text-muted); }
.empty-state p { margin-top: 12px; font-size: 14px; }

/* 分页 */
.pagination-wrapper {
  display: flex;
  justify-content: center;
  margin-top: 16px;
}
</style>

<style>
/* 抽屉样式（不能 scoped） */
.hr-page .drawer-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
}
.hr-page .drawer-title {
  font-size: 18px;
  font-weight: 700;
}
.hr-page .drawer-toolbar {
  background: #f9fafb;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 16px;
}
.hr-page .hr-drawer-controls {
  display: flex;
  gap: 16px;
  align-items: flex-end;
  width: 100%;
}
.hr-page .hr-control-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.hr-page .hr-ctrl-label {
  font-size: 12px;
  color: #6b7280;
}
.hr-page .hr-info-row {
  display: flex;
  gap: 24px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid #e5e7eb;
  flex-wrap: wrap;
}
.hr-page .hr-info-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 14px;
}
.hr-page .hr-int-vertical {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 14px;
}
.hr-page .hr-int-edit {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.hr-page .hr-int-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}
.hr-page .hr-int-label {
  min-width: 28px;
  color: #6b7280;
  font-size: 12px;
}
.hr-page .drawer-body {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.hr-page .drawer-card {
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 20px;
}
.hr-page .sec-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 15px;
  font-weight: 600;
  margin-bottom: 16px;
}
.hr-page .edu-item {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid #e5e7eb;
}
.hr-page .edu-item:last-child { border-bottom: none; }
.hr-page .edu-degree {
  background: rgba(88,166,255,0.12);
  color: #3b82f6;
  padding: 3px 10px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}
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

/* 左右两栏布局 */
.hr-page .drawer-layout {
  display: grid;
  grid-template-columns: 400px 1fr;
  gap: 20px;
  align-items: start;
}
@media (max-width: 900px) {
  .hr-page .drawer-layout { grid-template-columns: 1fr; }
}
.hr-page .drawer-resume {
  position: sticky;
  top: 0;
}
.hr-page .drawer-info {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* 评分行 */
.hr-page .score-row { display: flex; align-items: center; gap: 12px; margin-bottom: 6px; }
.hr-page .score-label { font-size: 13px; color: #6b7280; min-width: 72px; }

/* 推荐理由/不足之处 */
.hr-page .reason-list { color: #6b7280; font-size: 12px; line-height: 1.8; margin: 0 0 12px 0; padding-left: 100px; list-style: disc; }
.hr-page .reason-list li { margin-bottom: 2px; }
.hr-page .reason-group { margin: 6px 0 8px 84px; padding: 8px 12px; border-radius: 6px; font-size: 12px; line-height: 1.8; }
.hr-page .reason-group ul { margin: 4px 0 0 0; padding-left: 18px; list-style: disc; }
.hr-page .reason-group li { margin-bottom: 1px; }
.hr-page .reason-tag { font-size: 12px; font-weight: 600; }
.hr-page .reason-pros { background: #f0fdf4; border-left: 3px solid #22c55e; }
.hr-page .reason-pros, .hr-page .reason-pros li { color: #15803d; }
.hr-page .tag-pro { color: #16a34a; }
.hr-page .reason-cons { background: #fff7ed; border-left: 3px solid #f97316; }
.hr-page .reason-cons, .hr-page .reason-cons li { color: #9a3412; }
.hr-page .tag-con { color: #ea580c; }

/* 信息网格 */
.hr-page .info-grid { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; margin-top: 12px; padding-top: 12px; border-top: 1px solid #e5e7eb; }
.hr-page .info-item { display: flex; flex-direction: column; gap: 6px; }
.hr-page .info-label { font-size: 12px; color: #9ca3af; }
.hr-page .sug-text { font-size: 14px; font-weight: 600; color: #3b82f6; }

/* 空简历 */
.hr-page .empty-resume { text-align: center; padding: 60px 0; color: #9ca3af; }
.hr-page .empty-resume p { margin-top: 8px; font-size: 14px; }

/* 岗位详情对话框 */
.hr-page .position-detail { padding: 0 4px; }
.hr-page .desc-content { font-size: 14px; line-height: 1.8; color: var(--text-secondary); white-space: pre-wrap; }

/* 跟进历史 */
.hr-page .follow-up-list { display: flex; flex-direction: column; gap: 12px; }
.hr-page .follow-up-item { display: flex; flex-direction: column; gap: 4px; padding: 10px; background: #f9fafb; border-radius: 6px; }
.hr-page .follow-up-time { font-size: 12px; color: #9ca3af; }
.hr-page .follow-up-content { font-size: 13px; color: #374151; }
.hr-page .follow-up-user { font-size: 12px; color: #6b7280; }

/* 导入面试状态 */
.import-loading { display: flex; align-items: center; justify-content: center; gap: 12px; padding: 40px; color: var(--accent-primary); }
.import-loading .spin { animation: spin 1s linear infinite; font-size: 24px; }
@keyframes spin { to { transform: rotate(360deg); } }
.import-summary { display: flex; gap: 12px; margin-bottom: 8px; }
.text-muted { color: var(--text-muted); }
.text-success { color: #16a34a; font-weight: 500; }

/* 操作记录时间线 */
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
