<template>
  <div class="position-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">{{ authStore.isHr ? '面试管理' : '岗位管理' }}</h2>
        <p class="page-desc">{{ authStore.isHr ? '查看待安排面试的候选人，更新面试进度' : '管理招聘岗位信息，查看各岗位候选人筛选进度' }}</p>
      </div>
      <el-button v-if="authStore.canCreatePosition" type="primary" @click="openCreate">
        <el-icon><Plus /></el-icon>创建岗位
      </el-button>
    </div>

    <!-- 筛选栏：状态Tab + 搜索框 -->
    <div class="filter-bar" v-if="!authStore.isHr">
      <el-radio-group v-model="statusFilter" size="default" @change="applyFilter">
        <el-radio-button value="all">全部 ({{ allPositions.length }})</el-radio-button>
        <el-radio-button value="active">招聘中 ({{ activeCount }})</el-radio-button>
        <el-radio-button value="closed">已关闭 ({{ closedCount }})</el-radio-button>
      </el-radio-group>
      <el-input v-model="searchKeyword" placeholder="搜索岗位名称..." clearable
        style="width: 240px" :prefix-icon="Search" @input="applyFilter" />
    </div>

    <div class="position-grid" v-loading="loading">
      <div v-for="pos in filteredPositions" :key="pos.id"
        class="position-card" :class="{ 'position-card--closed': pos.status !== 'active' }"
        @click="$router.push(`/positions/${pos.id}/candidates`)">
        <div class="card-header">
          <div class="card-title-row">
            <h3 class="card-title">{{ pos.title }}</h3>
            <el-tag v-if="!authStore.isHr && pos.created_by === currentUserId" size="small" type="primary" effect="plain" class="ownership-tag">我创建</el-tag>
            <el-tag v-else-if="!authStore.isHr && isGranted(pos)" size="small" type="warning" effect="plain" class="ownership-tag">被授权</el-tag>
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
        <div class="card-stats" v-if="!authStore.isHr">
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
        <div class="card-stats" v-else>
          <div class="stat">
            <span class="stat-num exported">{{ pos.exported_count }}</span>
            <span class="stat-label">待面试候选人</span>
          </div>
        </div>
        <!-- 共享信息（HR不显示） -->
        <div class="grant-tags" v-if="!authStore.isHr && shareInfo(pos).tags.length" @click.stop>
          <span class="grant-label">{{ shareInfo(pos).label }}</span>
          <el-tag v-for="t in shareInfo(pos).tags" :key="t.user_id" size="small"
            :closable="t.canRevoke" @close="handleRevoke(pos, t)" effect="plain">
            {{ t.display_name }}
          </el-tag>
        </div>
        <div class="card-footer" v-if="!authStore.isHr">
          <span class="card-meta">{{ cardMeta(pos) }}</span>
          <div class="card-actions" @click.stop>
            <!-- 仅有导入操作时直接显示按钮，不用下拉菜单 -->
            <template v-if="!isOwner(pos) && isGranted(pos) && pos.status === 'active'">
              <el-button text size="small" type="success" @click="openImport(pos)">导入本地简历</el-button>
            </template>
            <!-- 有多个操作时用下拉菜单 -->
            <el-dropdown v-else-if="isOwner(pos)" trigger="click" @command="(cmd) => handleAction(cmd, pos)">
              <el-button text size="small" type="primary">
                操作<el-icon class="el-icon--right"><ArrowDown /></el-icon>
              </el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <template v-if="pos.status === 'active'">
                    <el-dropdown-item command="edit">编辑岗位</el-dropdown-item>
                    <el-dropdown-item command="grant">授权</el-dropdown-item>
                    <el-dropdown-item command="import">导入本地简历</el-dropdown-item>
                    <el-dropdown-item command="close" divided>关闭岗位</el-dropdown-item>
                  </template>
                  <template v-else>
                    <el-dropdown-item command="reopen">重新开启</el-dropdown-item>
                    <el-dropdown-item command="delete" divided>删除岗位</el-dropdown-item>
                  </template>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </div>
      </div>
      <div v-if="!loading && filteredPositions.length === 0" class="empty-state">
        <el-icon :size="48" color="var(--text-muted)"><Briefcase /></el-icon>
        <p v-if="authStore.isHr">暂无待面试的岗位，请联系管理员授权</p>
        <p v-else-if="allPositions.length === 0">暂无岗位，点击右上角创建</p>
        <p v-else-if="searchKeyword">未找到包含「{{ searchKeyword }}」的岗位</p>
        <p v-else>当前筛选条件下没有岗位</p>
      </div>
    </div>

    <!-- 创建/编辑岗位弹窗 -->
    <el-dialog v-model="showDialog" :title="editingId ? '编辑岗位' : '创建岗位'"
      width="600px" :close-on-click-modal="false" @closed="resetForm">
      <el-form ref="formRef" :model="form" :rules="formRules" label-position="top">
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
      :close-on-press-escape="!importing">
      <p class="import-desc">为「{{ importingPos?.title }}」导入简历（支持 PDF/DOCX/DOC/JPG/PNG）</p>
      <el-upload
        ref="uploadRef"
        class="resume-upload"
        :auto-upload="false"
        :multiple="true"
        :limit="10"
        :on-change="handleFileChange"
        :on-exceed="handleExceed"
        accept=".pdf,.docx,.doc,.jpg,.jpeg,.png"
        drag
        :disabled="importing"
      >
        <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
        <div class="el-upload__text">拖拽文件到此处或<em>点击上传</em></div>
        <template #tip>
          <div class="el-upload__tip">支持 PDF/DOCX/DOC/JPG/PNG，单文件≤10MB，最多10个</div>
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
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Search, ArrowDown } from '@element-plus/icons-vue'
import api from '../api'
import { useAuthStore } from '../stores/auth'

const authStore = useAuthStore()
const isAdmin = computed(() => authStore.isAdmin)

const loading = ref(false)
const saving = ref(false)
const allPositions = ref([])
const showDialog = ref(false)
const editingId = ref(null)
const formRef = ref()
const form = reactive({ title: '', description: '', focus_points: '' })
const formRules = {
  title: [{ required: true, message: '请输入岗位名称', trigger: 'blur' }],
  description: [{ required: true, message: '请输入岗位详细描述', trigger: 'blur' }],
}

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
  return allUsers.value.filter(u => u.id !== grantingPos.value.created_by && !grantedIds.includes(u.id))
})

const currentUserId = computed(() => authStore.user?.id)
const isOwner = (pos) => isAdmin.value || pos.created_by === currentUserId.value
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

async function fetchUsers() {
  // 管理员和Leader需要用户列表（用于岗位授权）
  if (!isAdmin.value && authStore.user?.role !== 'leader') return
  try {
    const res = await api.get('/api/auth/users', { _skipErrorToast: true })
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
  form.title = ''; form.description = ''; form.focus_points = ''
}

async function handleSave() {
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  saving.value = true
  try {
    if (editingId.value) {
      await api.put(`/api/positions/${editingId.value}`, form)
      ElMessage.success('岗位更新成功')
    } else {
      await api.post('/api/positions', form)
      ElMessage.success('岗位创建成功')
    }
    showDialog.value = false
    fetchPositions()
  } finally { saving.value = false }
}

async function handleClose(pos) {
  await ElMessageBox.confirm(`确定关闭「${pos.title}」？关闭后不再匹配新候选人。`, '关闭岗位', { type: 'warning' })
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
function openImport(pos) {
  importingPos.value = pos
  uploadFiles.value = []
  importCurrent.value = 0
  importTotal.value = 0
  showImportDialog.value = true
}

function handleFileChange(file, files) {
  uploadFiles.value = files.slice(-10)
}

function handleExceed() {
  ElMessage.warning('最多只能上传10个文件')
}

function removeFile(index) {
  uploadFiles.value.splice(index, 1)
}

async function handleImport() {
  if (!uploadFiles.value.length) return
  importing.value = true
  importTotal.value = uploadFiles.value.length
  importCurrent.value = 0
  let successCount = 0
  let failCount = 0

  for (const fileItem of uploadFiles.value) {
    const file = fileItem.raw
    const formData = new FormData()
    formData.append('file', file)

    try {
      await api.post(`/api/positions/${importingPos.value.id}/import-resume`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      })
      successCount++
    } catch (e) {
      failCount++
      console.error('导入失败:', file.name, e)
    }
    importCurrent.value++
  }

  importing.value = false
  showImportDialog.value = false

  if (failCount === 0) {
    ElMessage.success(`成功导入 ${successCount} 个简历`)
  } else {
    ElMessage.warning(`导入完成：成功 ${successCount} 个，失败 ${failCount} 个`)
  }

  fetchPositions()
}

onMounted(() => { fetchPositions(); fetchUsers() })
</script>

<style scoped>
.page-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 28px; }
.page-title { font-size: 22px; font-weight: 700; margin-bottom: 4px; }
.page-desc { color: var(--text-secondary); font-size: 14px; }
.filter-bar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; gap: 16px; flex-wrap: wrap; }
.position-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(360px, 1fr)); gap: 20px; }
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
.card-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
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
</style>
