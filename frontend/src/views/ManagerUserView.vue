<template>
  <div class="user-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">团队管理</h2>
        <p class="page-desc">管理团队组织结构与成员</p>
      </div>
      <el-button type="primary" @click="openCreate">
        <el-icon><Plus /></el-icon>创建用户
      </el-button>
    </div>

    <!-- ═══ 组织结构（仅 manager 可见） ═══ -->
    <div v-if="authStore.isManager" class="org-tree" v-loading="treeLoading">
      <div v-for="team in orgTree" :key="team.id" class="team-card">
        <div class="team-header">
          <div class="team-title-row">
            <el-icon class="team-icon"><OfficeBuilding /></el-icon>
            <h3 class="team-name">{{ team.name }}</h3>
            <el-tag v-if="team.manager" size="small" effect="plain" type="primary">
              经理：{{ team.manager.display_name }}
            </el-tag>
          </div>
          <div class="team-meta">
            <span>{{ team.directions?.length || 0 }} 个方向</span>
            <span>{{ team.position_count || 0 }} 个岗位</span>
          </div>
          <div class="team-actions">
            <el-button text size="small" type="primary" @click="openTeamMembers(team)">团队成员</el-button>
            <el-button text size="small" type="success" @click="openCreateDirection(team)">添加方向</el-button>
          </div>
        </div>

        <div class="team-members-section" v-if="team.members?.length">
          <span class="team-members-label">团队成员：</span>
          <el-tag v-for="m in team.members" :key="m.id" size="small" effect="plain" type="info" class="member-tag">
            {{ m.display_name }}
          </el-tag>
        </div>

        <div class="directions-list" v-if="team.directions?.length">
          <div v-for="dir in team.directions" :key="dir.id" class="direction-card">
            <div class="direction-header">
              <div class="direction-title-row">
                <el-icon class="direction-icon"><FolderOpened /></el-icon>
                <span class="direction-name">{{ dir.name }}</span>
              </div>
              <div class="direction-members" v-if="dir.members?.length">
                <el-tag v-for="m in dir.members" :key="m.id" size="small" effect="plain"
                  :type="m.role === 'lead' ? 'warning' : 'info'" class="member-tag">
                  {{ m.display_name }}{{ m.role === 'lead' ? '(负责人)' : '' }}
                </el-tag>
              </div>
              <div class="direction-stats">
                <span>{{ dir.position_count }} 岗位</span>
                <span>{{ dir.member_count }} 成员</span>
              </div>
              <div class="direction-actions">
                <el-button text size="small" type="primary" @click="openEditDirection(dir)">编辑</el-button>
                <el-button text size="small" type="primary" @click="openMembers(dir)">管理成员</el-button>
                <el-button text size="small" type="danger" @click="handleArchiveDirection(dir)">归档</el-button>
              </div>
            </div>
            <p v-if="dir.description" class="direction-desc">{{ dir.description }}</p>
          </div>
        </div>
        <div v-else class="no-directions">暂无方向，点击「添加方向」创建</div>
      </div>

      <div v-if="!treeLoading && !orgTree.length" class="empty-state">
        <el-icon :size="48" color="var(--text-muted)"><OfficeBuilding /></el-icon>
        <p>暂无团队数据</p>
      </div>
    </div>

    <!-- ═══ 用户列表 ═══ -->
    <h3 class="section-title">团队成员账号</h3>
    <div class="table-card" v-loading="loading">
      <el-table :data="users" stripe style="width: 100%">
        <el-table-column type="index" label="序号" width="70" />
        <el-table-column prop="username" label="用户名" min-width="120" />
        <el-table-column prop="display_name" label="姓名" min-width="120" />
        <el-table-column label="角色" width="120" align="center">
          <template #default="{ row }">
            <el-tag :type="roleTagType[row.role] || 'info'" size="small" effect="dark">
              {{ roleLabel[row.role] || row.role }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="org_info" label="归属组织" min-width="160">
          <template #default="{ row }">
            <span v-if="row.org_info" class="org-info-text">{{ row.org_info }}</span>
            <span v-else class="text-muted">-</span>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" min-width="160">
          <template #default="{ row }">{{ fmtDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150" align="center">
          <template #default="{ row }">
            <template v-if="canEditUser(row)">
              <el-button text size="small" type="primary" @click="openEdit(row)">编辑</el-button>
              <el-button text size="small" type="danger" @click="handleDelete(row)">删除</el-button>
            </template>
            <span v-else class="text-muted">-</span>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <!-- 创建/编辑用户弹窗 -->
    <el-dialog v-model="showDialog" :title="editingId ? '编辑用户' : '创建用户'" width="480px" :close-on-click-modal="false" @closed="resetForm">
      <el-form ref="formRef" :model="form" :rules="currentRules" label-position="top">
        <el-form-item label="用户名" prop="username" v-if="!editingId">
          <el-input v-model="form.username" placeholder="建议填邮箱前缀" />
        </el-form-item>
        <el-form-item v-if="editingId" label="用户名">
          <el-input :model-value="editingUsername" disabled />
        </el-form-item>
        <el-form-item label="姓名" prop="display_name">
          <el-input v-model="form.display_name" placeholder="填入中文名" />
        </el-form-item>
        <el-form-item :label="editingId ? '新密码（留空则不修改）' : '密码'" :prop="editingId ? '' : 'password'">
          <el-input v-model="form.password" type="password" :placeholder="editingId ? '留空则不修改密码' : '登录密码'" show-password />
        </el-form-item>
        <el-form-item label="角色" prop="role" v-if="!editingId">
          <el-select v-model="form.role" style="width: 100%" @change="handleRoleChange">
            <template v-if="authStore.isManager">
              <el-option value="leader" label="Leader（方向负责人，可创建岗位）" />
              <el-option value="member" label="成员（仅查看和操作被授权岗位）" />
            </template>
            <template v-if="authStore.isLeader">
              <el-option value="member" label="成员（仅查看和操作被授权岗位）" />
            </template>
          </el-select>
        </el-form-item>
        <el-form-item v-if="!editingId && form.role === 'leader'" label="归属方向" prop="direction_id">
          <el-select v-model="form.direction_id" placeholder="选择方向" style="width: 100%" filterable>
            <el-option-group v-for="team in orgTree" :key="team.id" :label="team.name">
              <el-option v-for="dir in team.directions" :key="dir.id" :label="dir.name" :value="dir.id" />
            </el-option-group>
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showDialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">{{ editingId ? '保存' : '创建' }}</el-button>
      </template>
    </el-dialog>

    <!-- 创建/编辑方向弹窗 -->
    <el-dialog v-model="dirDialogVisible" :title="editingDirection ? '编辑方向' : '创建方向'" width="450px" :close-on-click-modal="false" @closed="resetDirForm">
      <el-form ref="dirFormRef" :model="dirForm" :rules="dirRules" label-position="top">
        <el-form-item label="方向名称" prop="name">
          <el-input v-model="dirForm.name" placeholder="如：NLP方向" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="dirForm.description" type="textarea" :rows="3" placeholder="方向描述（可选）" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dirDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSaveDirection">{{ editingDirection ? '保存' : '创建' }}</el-button>
      </template>
    </el-dialog>

    <!-- ═══ HR 权限管理（仅 manager/admin 可见） ═══ -->
    <template v-if="authStore.isManager || authStore.isAdmin">
      <h3 class="section-title">HR 权限管理</h3>
      <p class="section-desc">管理团队级 HR 面试管理权限。Admin 和 Manager 自动具备 HR 权限，无需手动授予。</p>
      <div class="hr-toolbar">
        <el-select v-model="hrFilterTeamId" placeholder="全部团队" clearable style="width: 200px" @change="fetchHrPermissions">
          <el-option v-for="t in hrTeams" :key="t.id" :label="t.name" :value="t.id" />
        </el-select>
        <el-button type="primary" size="small" @click="hrGrantDialogVisible = true">
          <el-icon><Plus /></el-icon>授予 HR 权限
        </el-button>
      </div>
      <div class="table-card">
        <el-table :data="hrPermissions" v-loading="hrLoading" empty-text="暂无 HR 权限记录" stripe style="width: 100%" size="small">
          <el-table-column prop="display_name" label="用户" min-width="120">
            <template #default="{ row }">
              <span class="hr-user-name">{{ row.display_name }}</span>
              <span class="hr-user-sub">{{ row.username }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="user_role" label="角色" width="100">
            <template #default="{ row }">
              <el-tag size="small" :type="{ leader: '', member: 'success' }[row.user_role] || 'info'">
                {{ { leader: 'Leader', member: '成员' }[row.user_role] || row.user_role }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="team_name" label="团队" min-width="140" />
          <el-table-column prop="granted_by_name" label="授权人" width="120" />
          <el-table-column prop="created_at" label="授权时间" width="180">
            <template #default="{ row }">{{ fmtDate(row.created_at) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="100" fixed="right">
            <template #default="{ row }">
              <el-popconfirm title="确定撤销该 HR 权限？" @confirm="revokeHrPermission(row.id)">
                <template #reference>
                  <el-button type="danger" text size="small">撤销</el-button>
                </template>
              </el-popconfirm>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <!-- 授予 HR 权限弹窗 -->
      <el-dialog v-model="hrGrantDialogVisible" title="授予 HR 权限" width="480px" :close-on-click-modal="false">
        <el-form label-width="80px">
          <el-form-item label="选择用户">
            <el-select v-model="hrGrantForm.user_id" filterable placeholder="搜索用户" style="width: 100%">
              <el-option v-for="u in hrAvailableUsers" :key="u.id"
                :label="`${u.display_name} (${u.username}) - ${{ leader: 'Leader', member: '成员' }[u.role] || u.role}`"
                :value="u.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="选择团队">
            <el-select v-model="hrGrantForm.team_id" placeholder="选择团队" style="width: 100%">
              <el-option v-for="t in hrTeams" :key="t.id" :label="t.name" :value="t.id" />
            </el-select>
          </el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="hrGrantDialogVisible = false">取消</el-button>
          <el-button type="primary" :loading="hrGranting" @click="grantHrPermission"
            :disabled="!hrGrantForm.user_id || !hrGrantForm.team_id">确认授予</el-button>
        </template>
      </el-dialog>
    </template>

    <!-- 成员管理弹窗 -->
    <el-dialog v-model="memberDialogVisible" :title="`成员管理 - ${memberOrgName}`" width="600px" :close-on-click-modal="false">
      <div class="member-toolbar">
        <el-select v-model="addMemberUserId" placeholder="选择用户" filterable clearable style="flex:1">
          <el-option v-for="u in availableUsersForOrg" :key="u.id" :label="`${u.display_name} (${u.username})`" :value="u.id" />
        </el-select>
        <el-select v-model="addMemberRole" style="width:120px">
          <el-option value="member" label="成员" />
          <el-option v-if="memberOrgType === 'directions'" value="lead" label="负责人" />
        </el-select>
        <el-button type="primary" :disabled="!addMemberUserId" @click="handleAddMember">添加</el-button>
      </div>
      <el-table :data="orgMembers" stripe style="width:100%" size="small">
        <el-table-column prop="display_name" label="姓名" min-width="120" />
        <el-table-column prop="username" label="用户名" min-width="100" />
        <el-table-column label="组织角色" width="120" align="center">
          <template #default="{ row }">
            <el-tag :type="row.role === 'lead' ? 'warning' : 'info'" size="small" effect="dark">
              {{ row.role === 'lead' ? '负责人' : '成员' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="200" align="center">
          <template #default="{ row }">
            <template v-if="memberOrgType === 'directions'">
              <el-button v-if="row.role === 'member'" text size="small" type="warning" @click="handleUpdateMemberRole(row, 'lead')">设为负责人</el-button>
              <el-button v-else text size="small" @click="handleUpdateMemberRole(row, 'member')">降为成员</el-button>
            </template>
            <el-button text size="small" type="danger" @click="handleRemoveMember(row)">移除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { Plus } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useAuthStore } from '../stores/auth'
import api from '../api'

const authStore = useAuthStore()

// ── 基础状态 ──
const loading = ref(false)
const saving = ref(false)
const users = ref([])
const orgTree = ref([])
const treeLoading = ref(false)
const showDialog = ref(false)
const editingId = ref(null)
const editingUsername = ref('')
const formRef = ref()
const form = reactive({ username: '', password: '', display_name: '', role: 'member', direction_id: null })

const roleLabel = { admin: '管理员', manager: '团队经理', leader: 'Leader', member: '成员' }
const roleTagType = { admin: 'danger', manager: '', leader: 'primary', member: 'success' }

const createRules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  display_name: [{ required: true, message: '请输入姓名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }, { min: 4, message: '密码至少4位', trigger: 'blur' }],
  role: [{ required: true, message: '请选择角色', trigger: 'change' }],
  direction_id: [{ required: true, message: '请选择归属方向', trigger: 'change' }],
}
const editRules = {
  display_name: [{ required: true, message: '请输入姓名', trigger: 'blur' }],
}
const currentRules = computed(() => {
  if (editingId.value) return editRules
  const rules = { ...createRules }
  if (form.role !== 'leader') {
    delete rules.direction_id
  }
  return rules
})

const fmtDate = iso => iso ? new Date(iso).toLocaleString('zh-CN') : ''

function canEditUser(row) {
  if (row.role === 'admin' || row.role === 'manager') return false
  if (row.id === authStore.user?.id) return false
  if (authStore.isLeader && row.role !== 'member') return false
  return true
}

// ── 方向 CRUD ──
const dirDialogVisible = ref(false)
const editingDirection = ref(null)
const dirTeamId = ref(null)
const dirFormRef = ref()
const dirForm = reactive({ name: '', description: '' })
const dirRules = { name: [{ required: true, message: '请输入方向名称', trigger: 'blur' }] }

// ── 成员管理 ──
const memberDialogVisible = ref(false)
const memberOrgType = ref('directions')
const memberOrgId = ref(null)
const memberOrgName = ref('')
const orgMembers = ref([])
const addMemberUserId = ref(null)
const addMemberRole = ref('member')

const availableUsersForOrg = computed(() => {
  const existingIds = orgMembers.value.map(m => m.user_id)
  return users.value.filter(u => !existingIds.includes(u.id))
})

// ── 数据加载 ──
async function fetchUsers() {
  loading.value = true
  try { users.value = (await api.get('/api/auth/users')).data } finally { loading.value = false }
}

async function fetchOrgTree() {
  treeLoading.value = true
  try { orgTree.value = (await api.get('/api/org/tree', { _skipErrorToast: true })).data } catch { orgTree.value = [] }
  finally { treeLoading.value = false }
}

// ── 用户操作 ──
function openCreate() {
  resetForm()
  showDialog.value = true
}

function openEdit(row) {
  editingId.value = row.id
  editingUsername.value = row.username
  form.username = row.username
  form.display_name = row.display_name
  form.role = row.role
  form.password = ''
  form.direction_id = null
  showDialog.value = true
}

function resetForm() {
  editingId.value = null
  editingUsername.value = ''
  Object.assign(form, { username: '', password: '', display_name: '', role: 'member', direction_id: null })
}

function handleRoleChange() {
  if (form.role !== 'leader') form.direction_id = null
}

async function handleSave() {
  if (!(await formRef.value.validate().catch(() => false))) return
  saving.value = true
  try {
    if (editingId.value) {
      const payload = { display_name: form.display_name }
      if (form.password) payload.password = form.password
      await api.put(`/api/auth/users/${editingId.value}`, payload)
      ElMessage.success('用户信息已更新')
    } else {
      const payload = { username: form.username, password: form.password, role: form.role, display_name: form.display_name }
      if (form.role === 'leader' && form.direction_id) payload.direction_id = form.direction_id
      await api.post('/api/auth/users', payload)
      ElMessage.success('用户创建成功')
    }
    showDialog.value = false
    fetchUsers()
    fetchOrgTree()
  } finally { saving.value = false }
}

async function handleDelete(row) {
  await ElMessageBox.confirm(
    `确定删除用户「${row.display_name}（${row.username}）」？该用户的岗位授权和组织成员关系也将一并清除。`,
    '删除用户',
    { type: 'error', confirmButtonText: '确认删除', confirmButtonClass: 'el-button--danger' },
  )
  await api.delete(`/api/auth/users/${row.id}`)
  ElMessage.success('用户已删除')
  fetchUsers()
  fetchOrgTree()
}

// ── 方向操作 ──
function openCreateDirection(team) {
  editingDirection.value = null
  dirTeamId.value = team.id
  dirForm.name = ''
  dirForm.description = ''
  dirDialogVisible.value = true
}

function openEditDirection(dir) {
  editingDirection.value = dir
  dirForm.name = dir.name
  dirForm.description = dir.description || ''
  dirDialogVisible.value = true
}

function resetDirForm() {
  editingDirection.value = null
  dirTeamId.value = null
  dirForm.name = ''
  dirForm.description = ''
}

async function handleSaveDirection() {
  if (!(await dirFormRef.value.validate().catch(() => false))) return
  saving.value = true
  try {
    if (editingDirection.value) {
      await api.put(`/api/org/directions/${editingDirection.value.id}`, { name: dirForm.name, description: dirForm.description })
      ElMessage.success('方向更新成功')
    } else {
      await api.post(`/api/org/teams/${dirTeamId.value}/directions`, { name: dirForm.name, description: dirForm.description })
      ElMessage.success('方向创建成功')
    }
    dirDialogVisible.value = false
    fetchOrgTree()
  } finally { saving.value = false }
}

async function handleArchiveDirection(dir) {
  await ElMessageBox.confirm(`确定归档方向「${dir.name}」？`, '归档方向', { type: 'warning' })
  await api.delete(`/api/org/directions/${dir.id}`)
  ElMessage.success('方向已归档')
  fetchOrgTree()
}

// ── 成员管理操作 ──
function openTeamMembers(team) {
  memberOrgType.value = 'teams'
  memberOrgId.value = team.id
  memberOrgName.value = team.name
  addMemberUserId.value = null
  addMemberRole.value = 'member'
  memberDialogVisible.value = true
  fetchOrgMembers()
}

function openMembers(dir) {
  memberOrgType.value = 'directions'
  memberOrgId.value = dir.id
  memberOrgName.value = dir.name
  addMemberUserId.value = null
  addMemberRole.value = 'member'
  memberDialogVisible.value = true
  fetchOrgMembers()
}

async function fetchOrgMembers() {
  try { orgMembers.value = (await api.get(`/api/org/${memberOrgType.value}/${memberOrgId.value}/members`)).data } catch { orgMembers.value = [] }
}

async function handleAddMember() {
  try {
    await api.post(`/api/org/${memberOrgType.value}/${memberOrgId.value}/members`, {
      user_id: addMemberUserId.value,
      role: addMemberRole.value,
    })
    ElMessage.success('成员添加成功')
    addMemberUserId.value = null
    fetchOrgMembers()
    fetchOrgTree()
    fetchUsers()
  } catch {}
}

async function handleUpdateMemberRole(member, newRole) {
  try {
    await api.put(`/api/org/${memberOrgType.value}/${memberOrgId.value}/members/${member.user_id}`, { role: newRole })
    ElMessage.success('角色已更新')
    fetchOrgMembers()
    fetchUsers()
  } catch {}
}

async function handleRemoveMember(member) {
  await ElMessageBox.confirm(`确定将「${member.display_name}」移出？`, '移除成员', { type: 'warning' })
  await api.delete(`/api/org/${memberOrgType.value}/${memberOrgId.value}/members/${member.user_id}`)
  ElMessage.success('成员已移除')
  fetchOrgMembers()
  fetchOrgTree()
  fetchUsers()
}

// ── HR 权限管理 ──
const hrLoading = ref(false)
const hrPermissions = ref([])
const hrTeams = ref([])
const hrAvailableUsers = ref([])
const hrFilterTeamId = ref(null)
const hrGrantDialogVisible = ref(false)
const hrGranting = ref(false)
const hrGrantForm = reactive({ user_id: null, team_id: null })

async function fetchHrPermissions() {
  hrLoading.value = true
  try {
    const params = {}
    if (hrFilterTeamId.value) params.team_id = hrFilterTeamId.value
    hrPermissions.value = (await api.get('/api/hr-permissions', { params })).data
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '加载失败')
  } finally { hrLoading.value = false }
}

async function fetchHrGrantOptions() {
  try {
    const res = await api.get('/api/hr-permissions/grant-options')
    hrAvailableUsers.value = res.data.users
    hrTeams.value = res.data.teams
  } catch {}
}

async function grantHrPermission() {
  hrGranting.value = true
  try {
    await api.post('/api/hr-permissions', { user_id: hrGrantForm.user_id, team_id: hrGrantForm.team_id })
    ElMessage.success('HR 权限授予成功')
    hrGrantDialogVisible.value = false
    hrGrantForm.user_id = null
    hrGrantForm.team_id = null
    fetchHrPermissions()
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '授予失败')
  } finally { hrGranting.value = false }
}

async function revokeHrPermission(id) {
  try {
    await api.delete(`/api/hr-permissions/${id}`)
    ElMessage.success('HR 权限已撤销')
    fetchHrPermissions()
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '撤销失败')
  }
}

onMounted(() => {
  fetchUsers()
  fetchOrgTree()
  if (authStore.isManager || authStore.isAdmin) {
    fetchHrPermissions()
    fetchHrGrantOptions()
  }
})
</script>

<style scoped>
.page-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 24px; }
.page-title { font-size: 22px; font-weight: 700; margin-bottom: 4px; }
.page-desc { color: var(--text-secondary); font-size: 14px; }
.section-title { font-size: 17px; font-weight: 600; margin: 28px 0 12px; }
.table-card { background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-md); overflow: hidden; }
.text-muted { color: var(--text-muted); font-size: 13px; }
.org-info-text { font-size: 13px; color: var(--text-secondary); }

/* 组织树 */
.team-card {
  background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-md);
  padding: 24px; margin-bottom: 20px;
}
.team-header { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin-bottom: 8px; }
.team-title-row { display: flex; align-items: center; gap: 8px; flex: 1; min-width: 0; }
.team-icon { font-size: 20px; color: var(--accent-primary); flex-shrink: 0; }
.team-name { font-size: 18px; font-weight: 600; }
.team-meta { display: flex; gap: 16px; font-size: 13px; color: var(--text-muted); }
.team-actions { display: flex; gap: 4px; margin-left: auto; }
.team-members-section { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-bottom: 16px; }
.team-members-label { font-size: 13px; color: var(--text-secondary); flex-shrink: 0; }

.directions-list { margin-top: 16px; border-top: 1px solid var(--border-color); padding-top: 16px; display: flex; flex-direction: column; gap: 12px; }
.direction-card { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 16px; }
.direction-header { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
.direction-title-row { display: flex; align-items: center; gap: 8px; flex: 1; min-width: 0; }
.direction-icon { font-size: 16px; color: #f59e0b; flex-shrink: 0; }
.direction-name { font-size: 15px; font-weight: 600; }
.direction-members { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.member-tag { margin: 0; }
.direction-stats { display: flex; gap: 12px; font-size: 12px; color: var(--text-muted); }
.direction-actions { display: flex; gap: 4px; }
.direction-desc { font-size: 13px; color: var(--text-secondary); margin-top: 8px; }
.no-directions { text-align: center; padding: 24px 0; color: var(--text-muted); font-size: 13px; margin-top: 12px; border-top: 1px dashed var(--border-color); }

.empty-state { text-align: center; padding: 80px 0; color: var(--text-muted); }
.empty-state p { margin-top: 12px; font-size: 14px; }

.section-desc { font-size: 13px; color: var(--text-muted); margin: -8px 0 12px; }
.hr-toolbar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.hr-user-name { font-weight: 600; color: #1f2937; }
.hr-user-sub { margin-left: 8px; font-size: 12px; color: #9ca3af; }

.member-toolbar { display: flex; gap: 8px; margin-bottom: 16px; }
</style>
