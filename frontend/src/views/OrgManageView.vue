<template>
  <div class="org-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">组织管理</h2>
        <p class="page-desc">管理团队、方向与成员层级</p>
      </div>
      <el-button type="primary" @click="openCreateTeam">
        <el-icon><Plus /></el-icon>创建团队
      </el-button>
    </div>

    <div class="org-tree" v-loading="loading">
      <div v-for="team in teams" :key="team.id" class="team-card">
        <div class="team-header">
          <div class="team-title-row">
            <el-icon class="team-icon"><OfficeBuilding /></el-icon>
            <h3 class="team-name">{{ team.name }}</h3>
            <el-tag v-if="team.manager" size="small" effect="plain" type="primary">
              经理：{{ team.manager.display_name }}
            </el-tag>
            <el-tag v-else size="small" effect="plain" type="info">未指定经理</el-tag>
          </div>
          <div class="team-meta">
            <span>{{ team.directions?.length || 0 }} 个方向</span>
            <span>{{ team.position_count || 0 }} 个岗位</span>
          </div>
          <div class="team-actions">
            <el-button text size="small" type="primary" @click="openEditTeam(team)">编辑</el-button>
            <el-button text size="small" type="primary" @click="openAssignManager(team)">指定经理</el-button>
            <el-button text size="small" type="primary" @click="openTeamMembers(team)">团队成员</el-button>
            <el-button text size="small" type="primary" @click="openMovePositions(team)">移入岗位</el-button>
            <el-button text size="small" type="success" @click="openCreateDirection(team)">添加方向</el-button>
            <el-button text size="small" type="danger" @click="handleArchiveTeam(team)">归档</el-button>
          </div>
        </div>
        <p v-if="team.description" class="team-desc">{{ team.description }}</p>

        <div class="team-members-section" v-if="team.members?.length">
          <span class="team-members-label">团队成员：</span>
          <el-tag v-for="m in team.members" :key="m.id" size="small" effect="plain" type="info" class="member-tag">
            {{ m.display_name }}
          </el-tag>
        </div>

        <div class="directions-list" v-if="teamDirections[team.id]?.length">
          <div v-for="dir in teamDirections[team.id]" :key="dir.id" class="direction-card">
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

      <div v-if="!loading && !teams.length" class="empty-state">
        <el-icon :size="48" color="var(--text-muted)"><OfficeBuilding /></el-icon>
        <p>暂无团队，点击右上角创建</p>
      </div>
    </div>

    <!-- 创建/编辑团队弹窗 -->
    <el-dialog v-model="teamDialogVisible" :title="editingTeam ? '编辑团队' : '创建团队'" width="450px" :close-on-click-modal="false" @closed="resetTeamForm">
      <el-form ref="teamFormRef" :model="teamForm" :rules="teamRules" label-position="top">
        <el-form-item label="团队名称" prop="name">
          <el-input v-model="teamForm.name" placeholder="如：算法团队" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="teamForm.description" type="textarea" :rows="3" placeholder="团队描述（可选）" />
        </el-form-item>
        <el-form-item v-if="!editingTeam" label="团队经理（可选）">
          <el-select v-model="teamForm.manager_user_id" placeholder="选择用户" style="width:100%" filterable clearable>
            <el-option v-for="u in allUsers" :key="u.id" :label="`${u.display_name} (${u.username})`" :value="u.id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="teamDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSaveTeam">{{ editingTeam ? '保存' : '创建' }}</el-button>
      </template>
    </el-dialog>

    <!-- 指定经理弹窗 -->
    <el-dialog v-model="managerDialogVisible" title="指定团队经理" width="450px" :close-on-click-modal="false">
      <p class="dialog-desc">为「{{ assigningTeam?.name }}」指定团队经理：</p>
      <el-select v-model="managerUserId" placeholder="选择用户（留空取消经理）" style="width:100%" filterable clearable>
        <el-option v-for="u in allUsers" :key="u.id" :label="`${u.display_name} (${u.username})`" :value="u.id" />
      </el-select>
      <template #footer>
        <el-button @click="managerDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleAssignManager">确认</el-button>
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
        <el-table-column label="系统角色" width="100" align="center">
          <template #default="{ row }">
            <el-tag size="small" effect="plain">{{ roleLabel(row.user_role) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="200" align="center">
          <template #default="{ row }">
            <template v-if="memberOrgType === 'directions'">
              <el-button v-if="row.role === 'member'" text size="small" type="warning" @click="handleUpdateMemberRole(row, 'lead')">设为负责人</el-button>
              <el-button v-else text size="small" @click="handleUpdateMemberRole(row, 'member')">降为成员</el-button>
              <el-button text size="small" type="primary" @click="openTransfer(row)">转移</el-button>
            </template>
            <el-button v-if="memberOrgType === 'teams'" text size="small" type="primary" @click="openTransfer(row)">转移</el-button>
            <el-button text size="small" type="danger" @click="handleRemoveMember(row)">移除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>

    <!-- 转移成员弹窗 -->
    <el-dialog v-model="transferDialogVisible" title="转移成员" width="480px" :close-on-click-modal="false">
      <p class="dialog-desc">将「{{ transferringMember?.display_name }}」从「{{ memberOrgName }}」转移到：</p>
      <el-form label-position="top">
        <el-form-item label="目标团队">
          <el-select v-model="transferTargetTeamId" placeholder="选择团队" style="width:100%" filterable @change="handleTransferTeamChange">
            <el-option v-for="t in teams" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="transferTargetDirs.length" label="目标方向">
          <el-select v-model="transferTargetDirId" placeholder="选择方向" style="width:100%" filterable clearable>
            <el-option v-for="dir in transferTargetDirs" :key="dir.id"
              :label="dir.name" :value="dir.id"
              :disabled="memberOrgType === 'directions' && dir.id === memberOrgId" />
          </el-select>
        </el-form-item>
        <p v-else-if="transferTargetTeamId" class="transfer-hint">该团队暂无子方向，将直接转入团队</p>
        <el-form-item label="在目标组织中的角色">
          <el-select v-model="transferRole" style="width:100%">
            <el-option value="member" label="成员" />
            <el-option value="lead" label="负责人" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="transferDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="!transferTargetTeamId" @click="handleTransfer">确认转移</el-button>
      </template>
    </el-dialog>

    <!-- 移入岗位弹窗 -->
    <el-dialog v-model="movePositionDialogVisible" :title="`移入岗位到「${moveTargetTeam?.name}」`" width="640px" :close-on-click-modal="false">
      <p class="dialog-desc">从其他团队选择岗位移入当前团队（勾选后点确认）：</p>
      <div class="move-pos-filter">
        <el-select v-model="moveSourceTeamId" placeholder="按来源团队筛选" style="width:200px" filterable clearable @change="filterMovePositions">
          <el-option v-for="t in otherTeams" :key="t.id" :label="t.name" :value="t.id" />
        </el-select>
        <span class="move-pos-stat">已选 {{ moveSelectedIds.length }} 个</span>
      </div>
      <el-table :data="filteredMovePositions" stripe style="width:100%" size="small" max-height="400"
        @selection-change="handleMoveSelectionChange" ref="movePosTableRef">
        <el-table-column type="selection" width="45" />
        <el-table-column prop="title" label="岗位名称" min-width="180" />
        <el-table-column label="当前团队" min-width="120">
          <template #default="{ row }">{{ row.team_name || '未分配' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="80" align="center">
          <template #default="{ row }">
            <el-tag :type="row.status === 'active' ? 'success' : 'info'" size="small">{{ row.status === 'active' ? '活跃' : '关闭' }}</el-tag>
          </template>
        </el-table-column>
      </el-table>
      <template #footer>
        <el-button @click="movePositionDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="!moveSelectedIds.length" @click="handleMovePositions">
          确认移入 ({{ moveSelectedIds.length }})
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../api'

const loading = ref(false)
const saving = ref(false)
const teams = ref([])
const teamDirections = ref({})
const allUsers = ref([])

const ROLE_LABEL = { admin: '管理员', manager: '团队经理', leader: 'Leader', member: '成员' }
const roleLabel = r => ROLE_LABEL[r] || r

// ── 团队 ──
const teamDialogVisible = ref(false)
const editingTeam = ref(null)
const teamFormRef = ref()
const teamForm = reactive({ name: '', description: '', manager_user_id: null })
const teamRules = { name: [{ required: true, message: '请输入团队名称', trigger: 'blur' }] }

// ── 指定经理 ──
const managerDialogVisible = ref(false)
const assigningTeam = ref(null)
const managerUserId = ref(null)

// ── 方向 ──
const dirDialogVisible = ref(false)
const editingDirection = ref(null)
const dirTeamId = ref(null)
const dirFormRef = ref()
const dirForm = reactive({ name: '', description: '' })
const dirRules = { name: [{ required: true, message: '请输入方向名称', trigger: 'blur' }] }

// ── 成员管理 ──
const memberDialogVisible = ref(false)
const memberOrgType = ref('directions') // 'teams' | 'directions'
const memberOrgId = ref(null)
const memberOrgName = ref('')
const orgMembers = ref([])
const addMemberUserId = ref(null)
const addMemberRole = ref('member')

const availableUsersForOrg = computed(() => {
  const existingIds = orgMembers.value.map(m => m.user_id)
  return allUsers.value.filter(u => !existingIds.includes(u.id))
})

// ── 转移成员 ──
const transferDialogVisible = ref(false)
const transferringMember = ref(null)
const transferTargetTeamId = ref(null)
const transferTargetDirId = ref(null)
const transferRole = ref('member')

const transferTargetDirs = computed(() => {
  if (!transferTargetTeamId.value) return []
  return teamDirections.value[transferTargetTeamId.value] || []
})

function openTransfer(member) {
  transferringMember.value = member
  transferTargetTeamId.value = null
  transferTargetDirId.value = null
  transferRole.value = member.role
  transferDialogVisible.value = true
}

function handleTransferTeamChange() {
  transferTargetDirId.value = null
}

async function handleTransfer() {
  saving.value = true
  try {
    const toType = transferTargetDirId.value ? 'directions' : 'teams'
    const toId = transferTargetDirId.value || transferTargetTeamId.value
    await api.post(
      `/api/org/${memberOrgType.value}/${memberOrgId.value}/members/${transferringMember.value.user_id}/transfer`,
      { to_org_type: toType, to_org_id: toId, role: transferRole.value },
    )
    ElMessage.success('成员转移成功')
    transferDialogVisible.value = false
    fetchOrgMembers()
    fetchTree()
    fetchUsers()
  } finally { saving.value = false }
}

// ── 数据加载 ──
async function fetchTree() {
  loading.value = true
  try {
    const res = await api.get('/api/org/tree', { _skipErrorToast: true })
    teams.value = res.data.sort((a, b) => {
      if (a.name === '预训练算法组') return -1
      if (b.name === '预训练算法组') return 1
      return 0
    })
    const dirMap = {}
    for (const t of res.data) {
      dirMap[t.id] = t.directions || []
    }
    teamDirections.value = dirMap
  } finally { loading.value = false }
}

async function fetchUsers() {
  try { allUsers.value = (await api.get('/api/auth/users', { _skipErrorToast: true })).data } catch {}
}

// ── 团队操作 ──
function openCreateTeam() {
  editingTeam.value = null
  teamForm.name = ''; teamForm.description = ''; teamForm.manager_user_id = null
  teamDialogVisible.value = true
}

function openEditTeam(team) {
  editingTeam.value = team
  teamForm.name = team.name
  teamForm.description = team.description
  teamDialogVisible.value = true
}

function resetTeamForm() {
  editingTeam.value = null
  teamForm.name = ''; teamForm.description = ''; teamForm.manager_user_id = null
}

async function handleSaveTeam() {
  if (!(await teamFormRef.value.validate().catch(() => false))) return
  saving.value = true
  try {
    if (editingTeam.value) {
      await api.put(`/api/org/teams/${editingTeam.value.id}`, { name: teamForm.name, description: teamForm.description })
      ElMessage.success('团队更新成功')
    } else {
      const payload = { name: teamForm.name, description: teamForm.description }
      if (teamForm.manager_user_id) payload.manager_user_id = teamForm.manager_user_id
      await api.post('/api/org/teams', payload)
      ElMessage.success('团队创建成功')
    }
    teamDialogVisible.value = false
    fetchTree()
  } finally { saving.value = false }
}

async function handleArchiveTeam(team) {
  await ElMessageBox.confirm(`确定归档团队「${team.name}」？归档后该团队下的方向和岗位仍可访问，但不会出现在组织树中。`, '归档团队', { type: 'warning' })
  await api.delete(`/api/org/teams/${team.id}`)
  ElMessage.success('团队已归档')
  fetchTree()
}

// ── 指定经理 ──
function openAssignManager(team) {
  assigningTeam.value = team
  managerUserId.value = team.manager?.id || null
  managerDialogVisible.value = true
}

async function handleAssignManager() {
  saving.value = true
  try {
    await api.put(`/api/org/teams/${assigningTeam.value.id}/manager`, { user_id: managerUserId.value || null })
    ElMessage.success(managerUserId.value ? '已指定团队经理' : '已取消团队经理')
    managerDialogVisible.value = false
    fetchTree()
    fetchUsers()
  } finally { saving.value = false }
}

// ── 方向操作 ──
function openCreateDirection(team) {
  editingDirection.value = null
  dirTeamId.value = team.id
  dirForm.name = ''; dirForm.description = ''
  dirDialogVisible.value = true
}

function openEditDirection(dir) {
  editingDirection.value = dir
  dirForm.name = dir.name
  dirForm.description = dir.description
  dirDialogVisible.value = true
}

function resetDirForm() {
  editingDirection.value = null
  dirTeamId.value = null
  dirForm.name = ''; dirForm.description = ''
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
    fetchTree()
  } finally { saving.value = false }
}

async function handleArchiveDirection(dir) {
  await ElMessageBox.confirm(`确定归档方向「${dir.name}」？`, '归档方向', { type: 'warning' })
  await api.delete(`/api/org/directions/${dir.id}`)
  ElMessage.success('方向已归档')
  fetchTree()
}

// ── 成员管理 ──
function openTeamMembers(team) {
  memberOrgType.value = 'teams'
  memberOrgId.value = team.id
  memberOrgName.value = team.name
  addMemberUserId.value = null
  addMemberRole.value = 'member'
  memberDialogVisible.value = true
  fetchOrgMembers()
}

async function openMembers(dir) {
  memberOrgType.value = 'directions'
  memberOrgId.value = dir.id
  memberOrgName.value = dir.name
  addMemberUserId.value = null
  addMemberRole.value = 'member'
  memberDialogVisible.value = true
  await fetchOrgMembers()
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
    fetchTree()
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
  fetchTree()
  fetchUsers()
}

// ── 移入岗位 ──
const movePositionDialogVisible = ref(false)
const moveTargetTeam = ref(null)
const moveSourceTeamId = ref(null)
const allPositions = ref([])
const moveSelectedIds = ref([])
const movePosTableRef = ref()

const otherTeams = computed(() => {
  if (!moveTargetTeam.value) return teams.value
  return teams.value.filter(t => t.id !== moveTargetTeam.value.id)
})

const filteredMovePositions = computed(() => {
  let list = allPositions.value.filter(p => p.team_id !== moveTargetTeam.value?.id)
  if (moveSourceTeamId.value) {
    list = list.filter(p => p.team_id === moveSourceTeamId.value)
  }
  return list
})

function filterMovePositions() {
  moveSelectedIds.value = []
}

function handleMoveSelectionChange(rows) {
  moveSelectedIds.value = rows.map(r => r.id)
}

async function openMovePositions(team) {
  moveTargetTeam.value = team
  moveSourceTeamId.value = null
  moveSelectedIds.value = []
  movePositionDialogVisible.value = true
  try {
    allPositions.value = (await api.get('/api/positions', { params: { status: 'all' } })).data
  } catch { allPositions.value = [] }
}

async function handleMovePositions() {
  saving.value = true
  try {
    await api.post('/api/positions/batch-move', {
      position_ids: moveSelectedIds.value,
      target_team_id: moveTargetTeam.value.id,
    })
    ElMessage.success(`已移入 ${moveSelectedIds.value.length} 个岗位`)
    movePositionDialogVisible.value = false
    fetchTree()
  } finally { saving.value = false }
}

onMounted(() => { fetchTree(); fetchUsers() })
</script>

<style scoped>
.page-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 24px; }
.page-title { font-size: 22px; font-weight: 700; margin-bottom: 4px; }
.page-desc { color: var(--text-secondary); font-size: 14px; }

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
.team-desc { font-size: 13px; color: var(--text-secondary); margin-bottom: 16px; line-height: 1.6; }
.team-members-section { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-bottom: 16px; }
.team-members-label { font-size: 13px; color: var(--text-secondary); flex-shrink: 0; }

.directions-list { margin-top: 16px; border-top: 1px solid var(--border-color); padding-top: 16px; display: flex; flex-direction: column; gap: 12px; }
.direction-card {
  background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 16px;
}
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

.dialog-desc { margin-bottom: 16px; color: var(--text-secondary); font-size: 14px; }

.member-toolbar { display: flex; gap: 8px; margin-bottom: 16px; }
.transfer-hint { font-size: 13px; color: var(--text-muted); margin: -4px 0 12px; padding: 8px 12px; background: #f0f9ff; border-radius: 4px; border-left: 3px solid #3b82f6; }
.move-pos-filter { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; }
.move-pos-stat { font-size: 13px; color: var(--text-secondary); }
</style>
