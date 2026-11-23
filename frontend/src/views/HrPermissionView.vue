<template>
  <div class="hr-permission-view">
    <div class="page-header">
      <h2>HR 权限管理</h2>
      <p class="page-desc">管理团队级 HR 面试管理权限。Admin 和 Manager 自动具备 HR 权限，无需手动授予。</p>
    </div>

    <div class="toolbar">
      <el-select v-model="filterTeamId" placeholder="全部团队" clearable style="width: 200px" @change="fetchPermissions">
        <el-option v-for="t in teams" :key="t.id" :label="t.name" :value="t.id" />
      </el-select>
      <el-button type="primary" @click="grantDialogVisible = true">
        <el-icon><Plus /></el-icon>授予 HR 权限
      </el-button>
    </div>

    <el-table :data="permissions" v-loading="loading" empty-text="暂无 HR 权限记录" stripe>
      <el-table-column prop="display_name" label="用户" min-width="120">
        <template #default="{ row }">
          <div>
            <span class="user-name">{{ row.display_name }}</span>
            <span class="user-sub">{{ row.username }}</span>
          </div>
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
        <template #default="{ row }">
          {{ formatDate(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column label="操作" width="100" fixed="right">
        <template #default="{ row }">
          <el-popconfirm title="确定撤销该 HR 权限？" @confirm="revokePermission(row.id)">
            <template #reference>
              <el-button type="danger" text size="small">撤销</el-button>
            </template>
          </el-popconfirm>
        </template>
      </el-table-column>
    </el-table>

    <!-- 授予权限弹窗 -->
    <el-dialog v-model="grantDialogVisible" title="授予 HR 权限" width="480px" :close-on-click-modal="false">
      <el-form label-width="80px">
        <el-form-item label="选择用户">
          <el-select v-model="grantForm.user_id" filterable placeholder="搜索用户" style="width: 100%">
            <el-option v-for="u in availableUsers" :key="u.id"
              :label="`${u.display_name} (${u.username}) - ${{ leader: 'Leader', member: '成员' }[u.role] || u.role}`"
              :value="u.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="选择团队">
          <el-select v-model="grantForm.team_id" placeholder="选择团队" style="width: 100%">
            <el-option v-for="t in teams" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="grantDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="granting" @click="grantPermission"
          :disabled="!grantForm.user_id || !grantForm.team_id">确认授予</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import api from '../api'

const loading = ref(false)
const permissions = ref([])
const teams = ref([])
const availableUsers = ref([])
const filterTeamId = ref(null)

const grantDialogVisible = ref(false)
const granting = ref(false)
const grantForm = reactive({ user_id: null, team_id: null })

async function fetchPermissions() {
  loading.value = true
  try {
    const params = {}
    if (filterTeamId.value) params.team_id = filterTeamId.value
    const res = await api.get('/api/hr-permissions', { params })
    permissions.value = res.data
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '加载失败')
  } finally {
    loading.value = false
  }
}

async function fetchGrantOptions() {
  try {
    // grant-options 已按当前用户角色过滤出可授权的用户和团队，无需前端再筛
    const res = await api.get('/api/hr-permissions/grant-options')
    teams.value = res.data.teams || []
    availableUsers.value = res.data.users || []
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '加载可授权选项失败')
  }
}

async function grantPermission() {
  granting.value = true
  try {
    await api.post('/api/hr-permissions', {
      user_id: grantForm.user_id,
      team_id: grantForm.team_id,
    })
    ElMessage.success('HR 权限授予成功')
    grantDialogVisible.value = false
    grantForm.user_id = null
    grantForm.team_id = null
    fetchPermissions()
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '授予失败')
  } finally {
    granting.value = false
  }
}

async function revokePermission(id) {
  try {
    await api.delete(`/api/hr-permissions/${id}`)
    ElMessage.success('HR 权限已撤销')
    fetchPermissions()
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '撤销失败')
  }
}

function formatDate(isoStr) {
  if (!isoStr) return ''
  const d = new Date(isoStr)
  return d.toLocaleString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

onMounted(() => {
  fetchPermissions()
  fetchGrantOptions()
})
</script>

<style scoped>
.hr-permission-view {
  max-width: 1200px;
  margin: 0 auto;
  padding: 24px 32px;
}
.page-header {
  margin-bottom: 24px;
}
.page-header h2 {
  font-size: 22px;
  font-weight: 700;
  color: #1f2937;
  margin: 0 0 6px;
}
.page-desc {
  font-size: 14px;
  color: #6b7280;
  margin: 0;
}
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}
.user-name {
  font-weight: 600;
  color: #1f2937;
}
.user-sub {
  margin-left: 8px;
  font-size: 12px;
  color: #9ca3af;
}
</style>
