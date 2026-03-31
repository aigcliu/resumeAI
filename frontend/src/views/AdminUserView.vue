<template>
  <div class="user-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">用户管理</h2>
        <p class="page-desc">管理系统用户账号</p>
      </div>
      <el-button type="primary" @click="openCreate">
        <el-icon><Plus /></el-icon>创建用户
      </el-button>
    </div>

    <div class="table-card" v-loading="loading">
      <el-table :data="users" stripe style="width: 100%">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="username" label="用户名" min-width="120" />
        <el-table-column prop="display_name" label="姓名" min-width="120" />
        <el-table-column label="角色" width="120" align="center">
          <template #default="{ row }">
            <el-tag :type="{ admin: 'danger', leader: 'primary', member: 'success', hr: 'warning' }[row.role] || 'info'" size="small" effect="dark">
              {{ { admin: '管理员', leader: 'Leader', member: '成员', hr: 'HR' }[row.role] || row.role }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" min-width="160">
          <template #default="{ row }">{{ fmtDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150" align="center">
          <template #default="{ row }">
            <el-button text size="small" type="primary" @click="openEdit(row)">编辑</el-button>
            <el-button text size="small" type="danger" @click="handleDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <!-- 创建/编辑用户弹窗 -->
    <el-dialog v-model="showDialog" :title="editingId ? '编辑用户' : '创建用户'" width="450px" :close-on-click-modal="false" @closed="resetForm">
      <el-form ref="formRef" :model="form" :rules="currentRules" label-position="top">
        <el-form-item label="用户名" prop="username" v-if="!editingId">
          <el-input v-model="form.username" placeholder="登录用户名" />
        </el-form-item>
        <el-form-item v-if="editingId" label="用户名">
          <el-input :model-value="editingUsername" disabled />
        </el-form-item>
        <el-form-item :label="editingId ? '新密码（留空则不修改）' : '密码'" :prop="editingId ? '' : 'password'">
          <el-input v-model="form.password" type="password" :placeholder="editingId ? '留空则不修改密码' : '登录密码'" show-password />
        </el-form-item>
        <el-form-item v-if="editingId" label="姓名" prop="display_name">
          <el-input v-model="form.display_name" placeholder="显示姓名" />
        </el-form-item>
        <el-form-item label="角色" prop="role">
          <el-select v-model="form.role" style="width: 100%">
            <el-option value="leader" label="Leader（可创建岗位）" />
            <el-option value="member" label="成员（仅查看和操作被授权岗位）" />
            <el-option value="hr" label="HR（管理已导出候选人的面试进度）" />
            <el-option value="admin" label="管理员" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showDialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">{{ editingId ? '保存' : '创建' }}</el-button>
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
const users = ref([])
const showDialog = ref(false)
const editingId = ref(null)
const editingUsername = ref('')
const formRef = ref()
const form = reactive({ username: '', password: '', display_name: '', role: 'member' })

const createRules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }, { min: 4, message: '密码至少4位', trigger: 'blur' }],
  role: [{ required: true, message: '请选择角色', trigger: 'change' }],
}
const editRules = {
  display_name: [{ required: true, message: '请输入姓名', trigger: 'blur' }],
  role: [{ required: true, message: '请选择角色', trigger: 'change' }],
}
const currentRules = computed(() => editingId.value ? editRules : createRules)

const fmtDate = iso => iso ? new Date(iso).toLocaleString('zh-CN') : ''

async function fetchUsers() {
  loading.value = true
  try { users.value = (await api.get('/api/auth/users')).data } finally { loading.value = false }
}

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
  showDialog.value = true
}

function resetForm() {
  editingId.value = null
  editingUsername.value = ''
  Object.assign(form, { username: '', password: '', display_name: '', role: 'member' })
}

async function handleSave() {
  if (!(await formRef.value.validate().catch(() => false))) return
  saving.value = true
  try {
    if (editingId.value) {
      const payload = { display_name: form.display_name, role: form.role }
      if (form.password) payload.password = form.password
      await api.put(`/api/auth/users/${editingId.value}`, payload)
      ElMessage.success('用户信息已更新')
    } else {
      await api.post('/api/auth/users', form)
      ElMessage.success('用户创建成功')
    }
    showDialog.value = false
    fetchUsers()
  } finally { saving.value = false }
}

async function handleDelete(row) {
  await ElMessageBox.confirm(`确定删除用户「${row.display_name}（${row.username}）」？该用户的岗位授权也将一并清除。`, '删除用户', { type: 'error', confirmButtonText: '确认删除', confirmButtonClass: 'el-button--danger' })
  await api.delete(`/api/auth/users/${row.id}`)
  ElMessage.success('用户已删除')
  fetchUsers()
}

onMounted(fetchUsers)
</script>

<style scoped>
.page-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 24px; }
.page-title { font-size: 22px; font-weight: 700; margin-bottom: 4px; }
.page-desc { color: var(--text-secondary); font-size: 14px; }
.table-card { background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-md); overflow: hidden; }
</style>
