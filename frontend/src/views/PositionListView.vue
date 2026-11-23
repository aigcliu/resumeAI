<template>
  <div class="position-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">岗位管理</h2>
        <p class="page-desc">管理招聘岗位信息，查看各岗位候选人筛选进度</p>
      </div>
      <el-button v-if="authStore.canCreatePosition" type="primary" @click="openCreate">
        <el-icon><Plus /></el-icon>创建岗位
      </el-button>
    </div>

    <!-- 待分配候选人提示 -->
    <div class="transfer-reminder" v-if="pendingAssignCount > 0">
      <el-icon><Bell /></el-icon>
      <span>您有 <b>{{ pendingAssignCount }}</b> 位待分配候选人需要处理</span>
      <el-button size="small" type="primary" @click="$router.push('/manager/dashboard')">去分配</el-button>
    </div>

    <!-- 筛选栏：状态Tab + 搜索框 -->
    <div class="filter-bar">
      <el-radio-group v-model="statusFilter" size="default" @change="applyFilter">
        <el-radio-button value="all">全部 ({{ allPositions.length }})</el-radio-button>
        <el-radio-button value="active">招聘中 ({{ activeCount }})</el-radio-button>
        <el-radio-button value="closed">已关闭 ({{ closedCount }})</el-radio-button>
      </el-radio-group>
      <div class="filter-right-group">
        <!-- 全局候选人搜索 -->
        <el-popover ref="searchPopoverRef" placement="bottom-start" :width="420" trigger="focus" popper-class="candidate-search-popover" :show-arrow="false">
          <template #reference>
            <el-input v-model="candidateSearchQuery" placeholder="搜索候选人" clearable size="default"
              style="width: 200px" @input="onCandidateSearchInput" @clear="candidateSearchResults = []">
              <template #prefix><el-icon><Search /></el-icon></template>
            </el-input>
          </template>
          <div class="search-results" v-if="candidateSearchResults.length">
            <div v-for="r in candidateSearchResults" :key="r.candidate_id" class="search-item" @click="goToCandidate(r)">
              <div class="search-item-main">
                <span class="search-item-name">{{ r.name }}</span>
                <el-tag v-if="r.expected_city" size="small" type="info">{{ r.expected_city }}</el-tag>
                <el-tag size="small" :type="{ pending: 'warning', approved: 'success', rejected: 'danger', exported: 'info' }[r.status] || 'info'">
                  {{ { pending: '待筛选', approved: '通过', rejected: '淘汰', exported: '已发送HR' }[r.status] || r.status }}
                </el-tag>
              </div>
              <div class="search-item-sub">
                <span class="search-item-pos">{{ r.position_title }}</span>
                <span v-if="r.job_match_score != null" class="search-item-score">匹配 {{ r.job_match_score }}</span>
              </div>
            </div>
            <div v-if="candidateSearchTotal > candidateSearchResults.length" class="search-more">共 {{ candidateSearchTotal }} 条结果</div>
          </div>
          <div v-else-if="candidateSearchQuery && !candidateSearchLoading" class="search-empty">未找到匹配的候选人</div>
          <div v-else-if="candidateSearchLoading" class="search-empty">搜索中...</div>
        </el-popover>
        <el-input v-model="searchKeyword" placeholder="搜索岗位名称..." clearable
          style="width: 240px" :prefix-icon="Search" @input="applyFilter" />
      </div>
    </div>

    <div class="position-list" v-loading="loading">
      <template v-if="isAdmin && groupedByTeam.length">
        <div v-for="group in groupedByTeam" :key="group.teamId" class="team-group">
          <div class="team-group-header" @click="toggleTeamGroup(group.teamId)">
            <el-icon class="team-group-arrow" :class="{ expanded: expandedTeams.has(group.teamId) }"><ArrowRight /></el-icon>
            <span class="team-group-name">{{ group.teamName }}</span>
            <el-tag size="small" effect="plain">{{ group.positions.length }} 个岗位</el-tag>
            <el-tag v-if="group.activeCount" size="small" type="success" effect="plain">{{ group.activeCount }} 招聘中</el-tag>
          </div>
          <div class="position-grid" v-show="expandedTeams.has(group.teamId)">
      <div v-for="pos in group.positions" :key="pos.id"
        class="position-card" :class="{ 'position-card--closed': pos.status !== 'active' }"
        @click="$router.push(`/positions/${pos.id}/candidates`)">
        <div class="card-header">
          <div class="card-title-row">
            <h3 class="card-title">{{ pos.title }}</h3>
            <el-tag v-if="pos.created_by === currentUserId" size="small" type="primary" effect="plain" class="ownership-tag">我创建</el-tag>
            <el-tag v-else-if="isGranted(pos)" size="small" type="warning" effect="plain" class="ownership-tag">被授权</el-tag>
          </div>
          <el-tag :type="pos.status === 'active' ? 'success' : 'info'" size="small" effect="dark">
            {{ pos.status === 'active' ? '招聘中' : '已关闭' }}
          </el-tag>
        </div>
        <div class="card-org-info" v-if="pos.team_name">
          <span class="org-label">{{ pos.team_name }}</span>
        </div>
        <p class="card-desc" :class="{ 'card-desc--expanded': expandedDescs.has(pos.id) }"
          @click.stop="toggleDesc(pos.id)">
          {{ expandedDescs.has(pos.id) ? pos.description : truncate(pos.description, 100) }}
          <span v-if="pos.description && pos.description.length > 100" class="desc-toggle">
            {{ expandedDescs.has(pos.id) ? '收起' : '展开' }}
          </span>
        </p>
        <div class="card-stats">
          <div class="stat" @click.stop="$router.push(`/positions/${pos.id}/candidates`)">
            <span class="stat-num total clickable">{{ totalCount(pos) }}</span>
            <span class="stat-label">总计</span>
          </div>
          <div class="stat" @click.stop="$router.push(`/positions/${pos.id}/candidates?status=pending`)">
            <span class="stat-num pending clickable">{{ pos.pending_count }}</span>
            <span class="stat-label">待筛选</span>
          </div>
          <div class="stat" @click.stop="$router.push(`/positions/${pos.id}/candidates?status=approved`)">
            <span class="stat-num approved clickable">{{ pos.approved_count }}</span>
            <span class="stat-label">通过</span>
          </div>
          <div class="stat" @click.stop="$router.push(`/positions/${pos.id}/candidates?status=rejected`)">
            <span class="stat-num rejected clickable">{{ pos.rejected_count }}</span>
            <span class="stat-label">淘汰</span>
          </div>
          <div class="stat" @click.stop="$router.push(`/positions/${pos.id}/candidates?status=exported`)">
            <span class="stat-num exported clickable">{{ pos.exported_count }}</span>
            <span class="stat-label">已发送HR</span>
          </div>
        </div>
        <!-- 共享信息（HR不显示） -->
        <div class="grant-tags" v-if="shareInfo(pos).tags.length" @click.stop>
          <span class="grant-label">{{ shareInfo(pos).label }}</span>
          <el-tag v-for="t in shareInfo(pos).tags" :key="t.user_id" size="small"
            :closable="t.canRevoke" @close="handleRevoke(pos, t)" effect="plain">
            {{ t.display_name }}
          </el-tag>
        </div>
        <div class="card-footer">
          <span class="card-meta">{{ cardMeta(pos) }}</span>
          <div class="card-actions" @click.stop>
            <!-- Leader 被授权的岗位：可授权+导入（2个，直接显示） -->
            <template v-if="!isOwner(pos) && isGranted(pos) && pos.status === 'active' && isLeader">
              <el-button text size="small" type="primary" @click="openGrant(pos)">授权给成员</el-button>
              <el-button text size="small" type="success" @click="openImport(pos)">导入本地简历</el-button>
            </template>
            <!-- Member 被授权的岗位：仅导入 -->
            <template v-else-if="!isOwner(pos) && isGranted(pos) && pos.status === 'active'">
              <el-button text size="small" type="success" @click="openImport(pos)">导入本地简历</el-button>
            </template>
            <!-- 岗位所有者：已关闭（2个，直接显示） -->
            <template v-else-if="isOwner(pos) && pos.status !== 'active'">
              <el-button text size="small" type="success" @click="handleAction('reopen', pos)">重新开启</el-button>
              <el-button text size="small" type="danger" @click="handleAction('delete', pos)">删除岗位</el-button>
            </template>
            <!-- 岗位所有者：活跃（多个，折叠） -->
            <el-dropdown v-else-if="isOwner(pos)" trigger="click" @command="(cmd) => handleAction(cmd, pos)">
              <el-button text size="small" type="primary">
                操作<el-icon class="el-icon--right"><ArrowDown /></el-icon>
              </el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="edit">编辑岗位</el-dropdown-item>
                  <el-dropdown-item command="grant">授权</el-dropdown-item>
                  <el-dropdown-item command="import">导入本地简历</el-dropdown-item>
                  <el-dropdown-item command="close" divided>关闭岗位</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </div>
      </div>
          </div>
        </div>
      </template>
      <!-- 非 admin：扁平列表 -->
      <template v-else>
        <div class="position-grid">
          <div v-for="pos in filteredPositions" :key="pos.id"
            class="position-card" :class="{ 'position-card--closed': pos.status !== 'active' }"
            @click="$router.push(`/positions/${pos.id}/candidates`)">
            <!-- 复用同样的卡片内容，通过组件更好，但此处直接内联 -->
            <div class="card-header">
              <div class="card-title-row">
                <h3 class="card-title">{{ pos.title }}</h3>
                <el-tag v-if="pos.created_by === currentUserId" size="small" type="primary" effect="plain" class="ownership-tag">我创建</el-tag>
                <el-tag v-else-if="isGranted(pos)" size="small" type="warning" effect="plain" class="ownership-tag">被授权</el-tag>
              </div>
              <el-tag :type="pos.status === 'active' ? 'success' : 'info'" size="small" effect="dark">
                {{ pos.status === 'active' ? '招聘中' : '已关闭' }}
              </el-tag>
            </div>
            <p class="card-desc" :class="{ 'card-desc--expanded': expandedDescs.has(pos.id) }"
              @click.stop="toggleDesc(pos.id)">
              {{ expandedDescs.has(pos.id) ? pos.description : truncate(pos.description, 100) }}
              <span v-if="pos.description && pos.description.length > 100" class="desc-toggle">
                {{ expandedDescs.has(pos.id) ? '收起' : '展开' }}
              </span>
            </p>
            <div class="card-stats">
              <div class="stat" @click.stop="$router.push(`/positions/${pos.id}/candidates`)">
                <span class="stat-num total clickable">{{ totalCount(pos) }}</span>
                <span class="stat-label">总计</span>
              </div>
              <div class="stat" @click.stop="$router.push(`/positions/${pos.id}/candidates?status=pending`)">
                <span class="stat-num pending clickable">{{ pos.pending_count }}</span>
                <span class="stat-label">待筛选</span>
              </div>
              <div class="stat" @click.stop="$router.push(`/positions/${pos.id}/candidates?status=approved`)">
                <span class="stat-num approved clickable">{{ pos.approved_count }}</span>
                <span class="stat-label">通过</span>
              </div>
              <div class="stat" @click.stop="$router.push(`/positions/${pos.id}/candidates?status=rejected`)">
                <span class="stat-num rejected clickable">{{ pos.rejected_count }}</span>
                <span class="stat-label">淘汰</span>
              </div>
              <div class="stat" @click.stop="$router.push(`/positions/${pos.id}/candidates?status=exported`)">
                <span class="stat-num exported clickable">{{ pos.exported_count }}</span>
                <span class="stat-label">已发送HR</span>
              </div>
            </div>
            <div class="card-footer">
              <span class="card-meta">{{ cardMeta(pos) }}</span>
              <div class="card-actions" @click.stop>
                <!-- Leader 被授权的岗位：可授权+导入（2个，直接显示） -->
                <template v-if="!isOwner(pos) && isGranted(pos) && pos.status === 'active' && isLeader">
                  <el-button text size="small" type="primary" @click="openGrant(pos)">授权给成员</el-button>
                  <el-button text size="small" type="success" @click="openImport(pos)">导入本地简历</el-button>
                </template>
                <!-- Member 被授权的岗位：仅导入 -->
                <template v-else-if="!isOwner(pos) && isGranted(pos) && pos.status === 'active'">
                  <el-button text size="small" type="success" @click="openImport(pos)">导入本地简历</el-button>
                </template>
                <!-- 岗位所有者：已关闭（2个，直接显示） -->
                <template v-else-if="isOwner(pos) && pos.status !== 'active'">
                  <el-button text size="small" type="success" @click="handleAction('reopen', pos)">重新开启</el-button>
                  <el-button text size="small" type="danger" @click="handleAction('delete', pos)">删除岗位</el-button>
                </template>
                <!-- 岗位所有者：活跃（多个，折叠） -->
                <el-dropdown v-else-if="isOwner(pos)" trigger="click" @command="(cmd) => handleAction(cmd, pos)">
                  <el-button text size="small" type="primary">
                    操作<el-icon class="el-icon--right"><ArrowDown /></el-icon>
                  </el-button>
                  <template #dropdown>
                    <el-dropdown-menu>
                      <el-dropdown-item command="edit">编辑岗位</el-dropdown-item>
                      <el-dropdown-item command="grant">授权</el-dropdown-item>
                      <el-dropdown-item command="import">导入本地简历</el-dropdown-item>
                      <el-dropdown-item command="close" divided>关闭岗位</el-dropdown-item>
                    </el-dropdown-menu>
                  </template>
                </el-dropdown>
              </div>
            </div>
          </div>
        </div>
      </template>
      <div v-if="!loading && filteredPositions.length === 0" class="empty-state">
        <el-icon :size="48" color="var(--text-muted)"><Briefcase /></el-icon>
        <p v-if="allPositions.length === 0">暂无岗位，点击右上角创建</p>
        <p v-else-if="searchKeyword">未找到包含「{{ searchKeyword }}」的岗位</p>
        <p v-else>当前筛选条件下没有岗位</p>
      </div>
    </div>

    <!-- 创建/编辑岗位弹窗 -->
    <el-dialog v-model="showDialog" :title="editingId ? '编辑岗位' : '创建岗位'"
      width="600px" :close-on-click-modal="false" @closed="resetForm">
      <el-form ref="formRef" :model="form" :rules="formRules" label-position="top">
        <el-form-item v-if="!editingId && orgTree.length && !isLeader" label="归属团队" prop="team_id">
          <el-select v-model="form.team_id" placeholder="选择岗位所属团队" style="width: 100%" filterable>
            <el-option v-for="team in orgTree" :key="team.id" :label="team.name" :value="team.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="岗位名称" prop="title">
          <el-input v-model="form.title" placeholder="如：高级后端工程师" :disabled="!!editingId" />
        </el-form-item>
        <el-form-item label="岗位详细描述 / JD" prop="description">
          <el-input v-model="form.description" type="textarea" :rows="6"
            placeholder="此内容可直接用于Boss直聘发布" />
        </el-form-item>
        <el-form-item label="其他关注点（可选）">
          <el-input v-model="form.focus_points" type="textarea" :rows="3"
            placeholder="不会公开，仅用于AI打分参考。如：希望有分布式系统经验" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showDialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">{{ editingId ? '保存' : '创建' }}</el-button>
      </template>
    </el-dialog>

    <!-- 授权弹窗 -->
    <el-dialog v-model="showGrantDialog" title="授权岗位给用户" width="450px" :close-on-click-modal="false">
      <p class="grant-desc">将「{{ grantingPos?.title }}」授权给：</p>
      <el-select v-model="grantUserId" placeholder="选择用户" style="width: 100%" filterable>
        <el-option v-for="u in availableUsers" :key="u.id" :label="`${u.display_name} (${u.username})`" :value="u.id" />
      </el-select>
      <template #footer>
        <el-button @click="showGrantDialog = false">取消</el-button>
        <el-button type="primary" :disabled="!grantUserId" @click="handleGrant">确认授权</el-button>
      </template>
    </el-dialog>

    <!-- 导入简历弹窗 -->
    <el-dialog v-model="showImportDialog" title="导入本地简历" width="450px" :close-on-click-modal="false"
      :close-on-press-escape="!importing" @closed="resetImportFiles">
      <p class="import-desc">为「{{ importingPos?.title }}」导入简历（支持 PDF/DOCX/DOC/JPG/PNG，或 ZIP 压缩包）</p>
      <el-upload
        ref="uploadRef"
        class="resume-upload"
        :auto-upload="false"
        :multiple="true"
        :limit="100"
        :on-change="handleFileChange"
        :on-exceed="handleExceed"
        accept=".pdf,.docx,.doc,.jpg,.jpeg,.png,.zip"
        drag
        :disabled="importing"
      >
        <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
        <div class="el-upload__text">拖拽文件到此处或<em>点击上传</em></div>
        <template #tip>
          <div class="el-upload__tip">支持 PDF/DOCX/DOC/JPG/PNG，单文件≤10MB，最多100个；也可上传 ZIP 压缩包，系统自动解压逐份解析，包内简历数量不限</div>
        </template>
      </el-upload>
      <div v-if="uploadFiles.length" class="upload-file-list">
        <div v-for="(f, i) in uploadFiles" :key="i" class="upload-file-item">
          <span>{{ f.name }}</span>
          <el-icon v-if="!importing" @click="removeFile(i)"><Close /></el-icon>
        </div>
      </div>
      <!-- 导入进度 -->
      <div v-if="importing" class="import-progress">
        <el-progress :percentage="importPercent" :format="importProgressText" />
        <p class="import-progress-hint">正在导入 {{ importCurrent }}/{{ importTotal }}，请勿关闭窗口...</p>
      </div>
      <template #footer>
        <el-button @click="showImportDialog = false" :disabled="importing">取消</el-button>
        <el-button type="primary" :loading="importing" :disabled="!uploadFiles.length" @click="handleImport">
          {{ importing ? `导入中 ${importCurrent}/${importTotal}` : '导入' }}
        </el-button>
      </template>
    </el-dialog>

    <!-- 首次创建岗位后的简历接收提示 -->
    <el-dialog v-model="showResumeTip" title="如何接收简历？" width="520px">
      <div style="line-height: 1.8; font-size: 14px;">
        <p style="margin-bottom: 12px;"><strong>1. Boss直聘用户</strong></p>
        <p>请将 Boss直聘 上接收简历的邮箱修改为 <strong>{{ resumeInbox }}</strong>，修改时平台会要求输入验证码，请联系 <strong>管理员</strong> 获取。绑定邮箱后，还需要在 Boss直聘 上与候选人沟通并<strong>邀请候选人投递简历</strong>，或开通道具卡让候选人自动投递，简历才会同步到系统。</p>
        <p style="color: #E6A23C;">注意：Boss直聘发布的岗位名务必与系统中发布的岗位名一模一样，否则系统无法自动匹配。</p>
        <p style="margin-top: 16px; margin-bottom: 12px;"><strong>2. 其他渠道</strong></p>
        <p>请候选人将简历发送到 <strong>{{ resumeInbox }}</strong>，邮件主题和简历附件名称格式为「<strong>岗位名-姓名</strong>」，例如「后端开发工程师-张三」。岗位名务必与系统中发布的岗位名一模一样。</p>
      </div>
      <template #footer>
        <el-button type="primary" @click="showResumeTip = false">我知道了</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Search, ArrowDown, ArrowRight } from '@element-plus/icons-vue'
import api from '../api'
import { useAuthStore } from '../stores/auth'

const authStore = useAuthStore()
const router = useRouter()
const isAdmin = computed(() => authStore.isAdmin)

const loading = ref(false)
const saving = ref(false)
const allPositions = ref([])
const orgTree = ref([])
const showDialog = ref(false)
const showResumeTip = ref(false)
const resumeInbox = ref('管理员配置的收件邮箱')
const editingId = ref(null)
const formRef = ref()
const form = reactive({ title: '', description: '', focus_points: '', team_id: null })
const isLeader = computed(() => authStore.user?.role === 'leader')
const formRules = computed(() => ({
  title: [{ required: true, message: '请输入岗位名称', trigger: 'blur' }],
  description: [{ required: true, message: '请输入岗位详细描述', trigger: 'blur' }],
  team_id: isLeader.value ? [] : [{ required: true, message: '请选择归属团队', trigger: 'change' }],
}))

// 筛选相关
const statusFilter = ref('all')
const searchKeyword = ref('')
const expandedDescs = ref(new Set())

const activeCount = computed(() => allPositions.value.filter(p => p.status === 'active').length)
const closedCount = computed(() => allPositions.value.filter(p => p.status !== 'active').length)

const filteredPositions = computed(() => {
  let list = allPositions.value
  if (statusFilter.value === 'active') {
    list = list.filter(p => p.status === 'active')
  } else if (statusFilter.value === 'closed') {
    list = list.filter(p => p.status !== 'active')
  }
  if (searchKeyword.value.trim()) {
    const kw = searchKeyword.value.trim().toLowerCase()
    list = list.filter(p => p.title.toLowerCase().includes(kw))
  }
  return list
})

function applyFilter() { /* filteredPositions is computed, no-op trigger */ }

// 按团队分组（admin 视图）
const expandedTeams = ref(new Set())
const groupedByTeam = computed(() => {
  const map = new Map()
  for (const pos of filteredPositions.value) {
    const tid = pos.team_id || 0
    const tname = pos.team_name || '未分配团队'
    if (!map.has(tid)) map.set(tid, { teamId: tid, teamName: tname, positions: [], activeCount: 0 })
    const g = map.get(tid)
    g.positions.push(pos)
    if (pos.status === 'active') g.activeCount++
  }
  // 未分配团队排最后
  const groups = [...map.values()].sort((a, b) => {
    if (a.teamId === 0) return 1
    if (b.teamId === 0) return -1
    if (a.teamName === '预训练算法组') return -1
    if (b.teamName === '预训练算法组') return 1
    return a.teamName.localeCompare(b.teamName)
  })
  // 首次自动展开所有分组
  if (expandedTeams.value.size === 0 && groups.length) {
    expandedTeams.value = new Set(groups.map(g => g.teamId))
  }
  return groups
})

function toggleTeamGroup(teamId) {
  const s = new Set(expandedTeams.value)
  if (s.has(teamId)) s.delete(teamId)
  else s.add(teamId)
  expandedTeams.value = s
}

const totalCount = (pos) => (pos.pending_count || 0) + (pos.approved_count || 0) + (pos.rejected_count || 0) + (pos.exported_count || 0)

// 描述展开/收起
function toggleDesc(posId) {
  const s = new Set(expandedDescs.value)
  if (s.has(posId)) {
    s.delete(posId)
  } else {
    s.add(posId)
  }
  expandedDescs.value = s
}

// 授权相关
const showGrantDialog = ref(false)
const grantingPos = ref(null)
const grantUserId = ref(null)
const allUsers = ref([])

// 导入简历相关
const showImportDialog = ref(false)
const importingPos = ref(null)
const uploadFiles = ref([])
const uploadRef = ref()
const importing = ref(false)
const importCurrent = ref(0)
const importTotal = ref(0)

const importPercent = computed(() => {
  if (importTotal.value === 0) return 0
  return Math.round((importCurrent.value / importTotal.value) * 100)
})

const importProgressText = () => `${importCurrent.value}/${importTotal.value}`

const availableUsers = computed(() => {
  if (!grantingPos.value) return []
  const grantedIds = (grantingPos.value.granted_users || []).map(g => g.user_id)
  let users = allUsers.value.filter(u => u.id !== grantingPos.value.created_by && !grantedIds.includes(u.id))
  return users
})

const currentUserId = computed(() => authStore.user?.id)
const isOwner = (pos) => isAdmin.value || (!pos.is_readonly && (authStore.isManager || pos.created_by === currentUserId.value))
const isGranted = (pos) => {
  if (!pos.granted_users) return false
  return pos.granted_users.some(g => g.user_id === currentUserId.value)
}

function hasActions(pos) {
  if (isOwner(pos)) return true
  if (isGranted(pos) && pos.status === 'active') return true
  return false
}

function handleAction(command, pos) {
  switch (command) {
    case 'edit': openEdit(pos); break
    case 'grant': openGrant(pos); break
    case 'close': handleClose(pos); break
    case 'reopen': handleReopen(pos); break
    case 'delete': handleDelete(pos); break
    case 'import': openImport(pos); break
  }
}

function shareInfo(pos) {
  const myId = currentUserId.value
  const grants = pos.granted_users || []
  const isCreatorOrAdmin = isAdmin.value || pos.created_by === myId

  if (isCreatorOrAdmin) {
    // 创建者/管理员视角：显示授权给了谁，可撤销
    const tags = grants
      .filter(g => g.user_id !== myId)
      .map(g => ({ ...g, canRevoke: true }))
    return { label: '已授权：', tags }
  } else {
    const tags = []
    if (pos.creator_name) {
      tags.push({ user_id: pos.created_by, display_name: pos.creator_name, canRevoke: false })
    }
    grants.forEach(g => {
      if (g.user_id !== myId) {
        tags.push({ ...g, canRevoke: false })
      }
    })
    return { label: '共享用户：', tags }
  }
}

function cardMeta(pos) {
  if (pos.updated_by_name) {
    return `由 ${pos.updated_by_name} 于 ${formatDate(pos.updated_at)} 更新`
  }
  return `由 ${pos.creator_name} 于 ${formatDate(pos.created_at)} 创建`
}

const truncate = (s, n) => s && s.length > n ? s.substring(0, n) + '...' : s
const formatDate = (iso) => iso ? new Date(iso).toLocaleDateString('zh-CN') : ''

async function fetchPositions() {
  loading.value = true
  try {
    const res = await api.get('/api/positions', { params: { status: 'all' } })
    allPositions.value = res.data
  } finally { loading.value = false }
}

async function fetchOrgTree() {
  if (!authStore.canCreatePosition) return
  try { orgTree.value = (await api.get('/api/org/tree', { _skipErrorToast: true })).data } catch {}
}

async function fetchUsers() {
  // 管理员、经理和Leader需要用户列表（用于岗位授权）
  if (!isAdmin.value && authStore.user?.role !== 'manager' && authStore.user?.role !== 'leader') return
  try {
    const res = await api.get('/api/auth/users', { params: { for_grant: true }, _skipErrorToast: true })
    allUsers.value = res.data
  } catch {}
}

function openCreate() {
  resetForm()
  showDialog.value = true
}

function openEdit(pos) {
  editingId.value = pos.id
  form.title = pos.title
  form.description = pos.description
  form.focus_points = pos.focus_points || ''
  showDialog.value = true
}

function resetForm() {
  editingId.value = null
  form.title = ''; form.description = ''; form.focus_points = ''; form.team_id = null
}

async function handleSave() {
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  saving.value = true
  try {
    if (editingId.value) {
      await api.put(`/api/positions/${editingId.value}`, { title: form.title, description: form.description, focus_points: form.focus_points })
      ElMessage.success('岗位更新成功')
    } else {
      const myId = authStore.user?.id
      const hasOwnPosition = allPositions.value.some(p => p.created_by === myId)
      const payload = { title: form.title, description: form.description, focus_points: form.focus_points }
      if (form.team_id) payload.team_id = form.team_id
      await api.post('/api/positions', payload)
      ElMessage.success('岗位创建成功')
      if (!hasOwnPosition) {
        showResumeTip.value = true
      }
    }
    showDialog.value = false
    fetchPositions()
  } finally { saving.value = false }
}

async function handleClose(pos) {
  // 检查是否有遗留候选人
  const pending = pos.pending_count || 0
  const approved = pos.approved_count || 0
  if (pending > 0 || approved > 0) {
    const parts = []
    if (pending > 0) parts.push(`${pending} 位待筛选`)
    if (approved > 0) parts.push(`${approved} 位已通过`)
    await ElMessageBox.confirm(
      `该岗位还有 ${parts.join('、')} 的候选人尚未处理。\n\n关闭岗位后这些候选人将被冻结，建议先处理或流转。确定要关闭吗？`,
      '关闭岗位', { type: 'warning', confirmButtonText: '仍然关闭', cancelButtonText: '取消' }
    )
  } else {
    await ElMessageBox.confirm(`确定关闭「${pos.title}」？关闭后不再匹配新候选人。`, '关闭岗位', { type: 'warning' })
  }
  await api.delete(`/api/positions/${pos.id}`)
  ElMessage.success('岗位已关闭')
  fetchPositions()
}

async function handleReopen(pos) {
  await ElMessageBox.confirm(`确定重新开启「${pos.title}」？`, '重新开启', { type: 'info' })
  await api.post(`/api/positions/${pos.id}/reopen`)
  ElMessage.success('岗位已重新开启')
  fetchPositions()
}

async function handleDelete(pos) {
  await ElMessageBox.confirm(`确定永久删除「${pos.title}」？该岗位下的所有候选人数据也将被删除，此操作不可恢复。`, '删除岗位', { type: 'error', confirmButtonText: '确认删除', confirmButtonClass: 'el-button--danger' })
  await api.delete(`/api/positions/${pos.id}/permanent`)
  ElMessage.success('岗位已删除')
  fetchPositions()
}

// 授权操作
function openGrant(pos) {
  grantingPos.value = pos
  grantUserId.value = null
  showGrantDialog.value = true
}

async function handleGrant() {
  try {
    await api.post(`/api/positions/${grantingPos.value.id}/grants`, { user_id: grantUserId.value })
    ElMessage.success('授权成功')
    showGrantDialog.value = false
    fetchPositions()
  } catch {}
}

async function handleRevoke(pos, gu) {
  await ElMessageBox.confirm(`确定撤销「${gu.display_name}」对「${pos.title}」的访问权限？`, '撤销授权', { type: 'warning' })
  await api.delete(`/api/positions/${pos.id}/grants/${gu.user_id}`)
  ElMessage.success('已撤销授权')
  fetchPositions()
}

// 导入简历相关
function resetImportFiles() {
  uploadFiles.value = []
  uploadRef.value?.clearFiles()
}

function openImport(pos) {
  importingPos.value = pos
  uploadFiles.value = []
  importCurrent.value = 0
  importTotal.value = 0
  showImportDialog.value = true
  // el-upload 自己维护一份内部文件列表，必须显式清空，
  // 否则上次选过的文件会残留，下次选文件时被 on-change 带回来重复导入
  nextTick(() => uploadRef.value?.clearFiles())
}

function handleFileChange(file, files) {
  uploadFiles.value = files.slice(-100)
}

function handleExceed() {
  ElMessage.warning('一次最多只能上传100个文件，简历较多时建议打包成 ZIP 上传')
}

function removeFile(index) {
  const target = uploadFiles.value[index]
  uploadFiles.value.splice(index, 1)
  // 同步从 el-upload 内部列表移除，否则下次选文件时该文件会被带回来
  if (target) uploadRef.value?.handleRemove(target)
}

async function handleImport() {
  if (!uploadFiles.value.length) return
  importing.value = true
  importTotal.value = uploadFiles.value.length
  importCurrent.value = 0
  let successCount = 0
  let failCount = 0
  let skipCount = 0

  for (const fileItem of uploadFiles.value) {
    const file = fileItem.raw
    const formData = new FormData()
    formData.append('file', file)

    try {
      // 压缩包一次可能导入大量简历，单独放宽超时
      const res = await api.post(`/api/positions/${importingPos.value.id}/import-resume`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 600000,
      })
      // 单份简历返回 imported=1，压缩包返回包内实际导入数
      successCount += res.data?.imported ?? 1
      skipCount += res.data?.skipped?.length ?? 0
    } catch (e) {
      failCount++
      console.error('导入失败:', file.name, e)
    }
    importCurrent.value++
  }

  importing.value = false
  showImportDialog.value = false
  // 导入完成后清空已选文件（含 el-upload 内部列表），避免下次打开时重复导入
  uploadFiles.value = []
  uploadRef.value?.clearFiles()

  const parts = [`成功导入 ${successCount} 份简历`]
  if (skipCount) parts.push(`跳过 ${skipCount} 份`)
  if (failCount) parts.push(`失败 ${failCount} 个文件`)
  const msg = parts.join('，')
  if (failCount === 0 && skipCount === 0) {
    ElMessage.success(msg)
  } else {
    ElMessage.warning(msg)
  }

  fetchPositions()
}

// ── 候选人全局搜索 ──
const searchPopoverRef = ref()
const candidateSearchQuery = ref('')
const candidateSearchResults = ref([])
const candidateSearchTotal = ref(0)
const candidateSearchLoading = ref(false)
let candidateSearchTimer = null

function onCandidateSearchInput() {
  clearTimeout(candidateSearchTimer)
  const q = candidateSearchQuery.value.trim()
  if (!q) { candidateSearchResults.value = []; candidateSearchTotal.value = 0; return }
  candidateSearchLoading.value = true
  candidateSearchTimer = setTimeout(async () => {
    try {
      const res = await api.get('/api/candidates/search', { params: { q, page_size: 10 }, _skipErrorToast: true })
      candidateSearchResults.value = res.data.items
      candidateSearchTotal.value = res.data.total
    } catch { candidateSearchResults.value = [] }
    finally { candidateSearchLoading.value = false }
  }, 300)
}

function goToCandidate(r) {
  searchPopoverRef.value?.hide()
  candidateSearchQuery.value = ''
  candidateSearchResults.value = []
  if (r.position_id) {
    router.push(`/positions/${r.position_id}/candidates?search=${encodeURIComponent(r.name)}`)
  }
}

async function fetchResumeInbox() {
  try {
    const res = await api.get('/api/system/resume-inbox', { _skipErrorToast: true })
    if (res.data.email) resumeInbox.value = res.data.email
  } catch {}
}

onMounted(() => {
  fetchPositions(); fetchUsers(); fetchOrgTree(); fetchPendingAssignCount(); fetchResumeInbox()
  // manager/leader 首次登录弹出简历接收提示
  const role = authStore.user?.role
  if (role === 'manager' || role === 'leader') {
    const tipKey = `resume_tip_v2_${authStore.user.id}`
    if (!localStorage.getItem(tipKey)) {
      localStorage.setItem(tipKey, '1')
      showResumeTip.value = true
    }
  }
})

// ── 待分配候选人提示 ──
const pendingAssignCount = ref(0)
async function fetchPendingAssignCount() {
  if (!authStore.isManager && !authStore.isAdmin) return
  try {
    const res = await api.get('/api/candidates/pending-assign', { _skipErrorToast: true })
    pendingAssignCount.value = res.data.length
  } catch {}
}
</script>

<style scoped>
.page-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 28px; }
.page-title { font-size: 22px; font-weight: 700; margin-bottom: 4px; }
.page-desc { color: var(--text-secondary); font-size: 14px; }
.transfer-reminder {
  display: flex; align-items: center; gap: 10px; padding: 12px 20px; margin-bottom: 16px;
  background: linear-gradient(135deg, #eff6ff, #faf5ff); border: 1px solid #c7d2fe; border-radius: var(--radius-md);
  font-size: 14px; color: #4338ca;
}
.transfer-reminder b { font-weight: 700; }
.filter-bar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; gap: 16px; flex-wrap: wrap; }
.filter-right-group { display: flex; align-items: center; gap: 12px; }
.position-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(360px, 1fr)); gap: 20px; align-items: start; }
.position-card {
  background: var(--bg-card); border: 1px solid var(--border-color);
  border-radius: var(--radius-md); padding: 24px; cursor: pointer; transition: all 0.25s;
}
.position-card:hover {
  border-color: var(--accent-primary); background: var(--bg-card-hover);
  transform: translateY(-2px); box-shadow: 0 8px 25px rgba(88,166,255,0.1);
}
.position-card--closed {
  opacity: 0.6;
}
.position-card--closed:hover {
  opacity: 0.85;
}
.card-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; }
.card-org-info { display: flex; align-items: center; gap: 4px; margin-bottom: 8px; font-size: 12px; color: var(--text-muted); }
.org-sep { color: var(--text-muted); }
.card-title-row { display: flex; align-items: center; gap: 8px; flex: 1; min-width: 0; }
.card-title { font-size: 17px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ownership-tag { flex-shrink: 0; }
.card-desc {
  color: var(--text-secondary); font-size: 13px; line-height: 1.6; margin-bottom: 20px; min-height: 42px;
  cursor: text; position: relative;
}
.card-desc--expanded { white-space: pre-wrap; }
.desc-toggle {
  color: var(--accent-primary); font-size: 12px; cursor: pointer; margin-left: 4px;
}
.desc-toggle:hover { text-decoration: underline; }
.card-stats {
  display: flex; gap: 24px; margin-bottom: 16px; padding: 14px 0;
  border-top: 1px solid var(--border-color); border-bottom: 1px solid var(--border-color);
}
.stat { display: flex; flex-direction: column; align-items: center; gap: 4px; cursor: pointer; }
.stat:hover .stat-num { opacity: 0.7; }
.stat-num { font-size: 22px; font-weight: 700; font-variant-numeric: tabular-nums; transition: opacity 0.2s; }
.stat-num.clickable { text-decoration: none; }
.stat-num.clickable:hover { text-decoration: underline; }
.stat-num.total { color: var(--text-primary); }
.stat-num.pending { color: var(--info); }
.stat-num.approved { color: var(--success); }
.stat-num.rejected { color: var(--text-muted); }
.stat-num.exported { color: var(--warning); }
.stat-label { font-size: 12px; color: var(--text-muted); }
.grant-tags { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-bottom: 12px; }
.grant-label { font-size: 12px; color: var(--text-muted); white-space: nowrap; }
.card-footer { display: flex; justify-content: space-between; align-items: center; }
.card-meta { font-size: 12px; color: var(--text-muted); }
.card-actions { display: flex; gap: 4px; }
.grant-desc { margin-bottom: 16px; color: var(--text-secondary); font-size: 14px; }
.import-desc { margin-bottom: 16px; color: var(--text-secondary); font-size: 14px; }
.resume-upload { width: 100%; }
.resume-upload .el-upload-dragger { width: 100%; }
.upload-file-list { margin-top: 12px; }
.upload-file-item { display: flex; justify-content: space-between; align-items: center; padding: 8px 12px; background: var(--bg-page); border-radius: 4px; margin-bottom: 6px; }
.upload-file-item span { font-size: 13px; }
.upload-file-item .el-icon { cursor: pointer; color: var(--text-muted); }
.upload-file-item .el-icon:hover { color: var(--el-color-danger); }
.import-progress { margin-top: 16px; }
.import-progress-hint { font-size: 12px; color: var(--text-muted); margin-top: 8px; text-align: center; }
.empty-state { grid-column: 1/-1; text-align: center; padding: 80px 0; color: var(--text-muted); }
.empty-state p { margin-top: 12px; font-size: 14px; }

/* 团队分组 */
.team-group { margin-bottom: 24px; }
.team-group-header {
  display: flex; align-items: center; gap: 10px; padding: 12px 16px; cursor: pointer;
  background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-md);
  margin-bottom: 16px; user-select: none; transition: background 0.2s;
}
.team-group-header:hover { background: var(--bg-card-hover); }
.team-group-arrow { transition: transform 0.2s; font-size: 14px; color: var(--text-muted); }
.team-group-arrow.expanded { transform: rotate(90deg); }
.team-group-name { font-size: 16px; font-weight: 600; }
</style>

<!-- 候选人搜索弹出样式（teleport 到 body，不能 scoped） -->
<style>
.candidate-search-popover { padding: 0 !important; }
.candidate-search-popover .search-results { max-height: 400px; overflow-y: auto; }
.candidate-search-popover .search-item { padding: 10px 16px; cursor: pointer; border-bottom: 1px solid #f5f5f5; transition: background 0.15s; }
.candidate-search-popover .search-item:hover { background: #f9fafb; }
.candidate-search-popover .search-item:last-child { border-bottom: none; }
.candidate-search-popover .search-item-main { display: flex; align-items: center; gap: 6px; }
.candidate-search-popover .search-item-name { font-size: 14px; font-weight: 600; color: #1f2937; }
.candidate-search-popover .search-item-sub { display: flex; align-items: center; gap: 8px; margin-top: 4px; }
.candidate-search-popover .search-item-pos { font-size: 12px; color: #6b7280; }
.candidate-search-popover .search-item-score { font-size: 12px; color: #3b82f6; font-weight: 500; }
.candidate-search-popover .search-more { text-align: center; padding: 8px; font-size: 12px; color: #9ca3af; }
.candidate-search-popover .search-empty { text-align: center; padding: 24px 0; color: #9ca3af; font-size: 13px; }
</style>
