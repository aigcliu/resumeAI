<template>
  <header class="app-header">
    <div class="header-inner">
      <div class="header-left">
        <div class="logo" @click="$router.push('/positions')">
          <div class="logo-icon">
            <svg viewBox="0 0 32 32" fill="none">
              <path d="M8 4h10.5L24 9.5V26a2 2 0 01-2 2H8a2 2 0 01-2-2V6a2 2 0 012-2z" fill="rgba(255,255,255,0.2)" stroke="white" stroke-width="1.3"/>
              <path d="M18.5 4V8a1.5 1.5 0 001.5 1.5H24" stroke="white" stroke-width="1.3" stroke-linecap="round"/>
              <rect x="9.5" y="13.5" width="10" height="1.3" rx=".65" fill="white" opacity=".75"/>
              <rect x="9.5" y="17" width="7.5" height="1.3" rx=".65" fill="white" opacity=".5"/>
              <rect x="9.5" y="20.5" width="9" height="1.3" rx=".65" fill="white" opacity=".35"/>
              <circle cx="22.5" cy="22.5" r="5.5" fill="#10b981"/>
              <path d="M19.8 22.5l1.8 1.8 3.5-3.5" stroke="white" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
            </svg>
          </div>
          <span class="logo-text">Resume<span class="logo-text-ai">AI</span></span>
        </div>
        <nav class="nav-links">
          <router-link :to="authStore.isHr ? '/hr' : '/positions'" class="nav-link" active-class="active">
            <el-icon><Briefcase /></el-icon>
            <span>{{ authStore.isHr ? '面试管理' : '岗位管理' }}</span>
          </router-link>
          <template v-if="authStore.isAdmin">
            <router-link to="/admin/dashboard" class="nav-link" active-class="active">
              <el-icon><Monitor /></el-icon>
              <span>系统监控</span>
            </router-link>
            <router-link to="/admin/analytics" class="nav-link" active-class="active">
              <el-icon><TrendCharts /></el-icon>
              <span>数据分析</span>
            </router-link>
            <router-link to="/admin/users" class="nav-link" active-class="active">
              <el-icon><User /></el-icon>
              <span>用户管理</span>
            </router-link>
          </template>
        </nav>
      </div>
      <div class="header-right">
        <el-button v-if="!authStore.isHr" text class="help-btn" @click="helpVisible = true">
          <el-icon><QuestionFilled /></el-icon>
          <span>使用指南</span>
        </el-button>
        <el-dropdown trigger="click" @command="handleCommand">
          <div class="user-info user-trigger">
            <el-icon><UserFilled /></el-icon>
            <span>{{ authStore.user?.display_name }}</span>
            <span :class="['role-tag', { admin: 'admin', leader: 'leader', member: 'member', hr: 'hr' }[authStore.user?.role] || 'leader']">
              {{ { admin: '管理员', leader: 'Leader', member: '成员', hr: 'HR' }[authStore.user?.role] || authStore.user?.role }}
            </span>
            <el-icon class="arrow-icon"><ArrowDown /></el-icon>
          </div>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="password"><el-icon><Lock /></el-icon>修改密码</el-dropdown-item>
              <el-dropdown-item command="logout" divided><el-icon><SwitchButton /></el-icon>退出登录</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </div>
  </header>

  <el-drawer v-model="helpVisible" title="使用指南" size="520px" :append-to-body="true">
    <!-- HR 角色使用指南 -->
    <div class="help-content" v-if="authStore.isHr">
      <h3>1. 登录系统</h3>
      <p>浏览器打开系统地址，输入管理员分配的<strong>用户名</strong>和<strong>密码</strong>登录。</p>

      <h3>2. 面试管理</h3>
      <p>登录后进入面试管理页，显示管理员授权给你的岗位。点击岗位卡片进入候选人列表。</p>
      <p class="help-tip">你看到的是业务团队已确认要面试的候选人。</p>

      <h3>3. 候选人列表</h3>
      <p>列表中展示所有已确认面试的候选人及其信息。</p>
      <ul>
        <li>按<strong>面试进度</strong>筛选：待安排面试、已安排面试、被其他部门锁定</li>
        <li>按<strong>姓名</strong>搜索</li>
        <li><strong>更新面试进度</strong>：在「面试进度」列下拉选择当前状态</li>
        <li><strong>填写备注</strong>：在「HR备注」列填写候选人的其他情况（如联系方式、时间偏好等）</li>
        <li><strong>下载简历</strong>：勾选候选人后点击「下载简历」</li>
      </ul>

      <h3>4. 候选人详情</h3>
      <p>点击候选人姓名，右侧滑出面板查看详细信息和完整简历，支持上下切换候选人快速浏览。</p>

      <h3>5. 面试进度说明</h3>
      <ul>
        <li><strong>待安排面试</strong>：候选人刚导出，等待 HR 联系安排面试时间</li>
        <li><strong>已安排面试</strong>：已与候选人确认面试时间</li>
        <li><strong>被其他部门锁定</strong>：候选人已被其他部门优先锁定</li>
      </ul>

      <h3>6. 修改密码</h3>
      <p>点击右上角姓名 → 「修改密码」。</p>

      <h3>常见问题</h3>
      <div class="help-faq">
        <p><strong>Q：为什么看不到某个岗位？</strong></p>
        <p>A：你只能看到管理员授权给你的岗位，如需查看其他岗位请联系管理员。</p>
        <p><strong>Q：面试官是谁安排的？</strong></p>
        <p>A：面试官由业务团队 Leader 在导出前指定，你可以在候选人详情中查看。</p>
      </div>
    </div>
    <!-- Leader/成员/管理员 使用指南 -->
    <div class="help-content" v-else>
      <h3>1. 登录系统</h3>
      <p>浏览器打开系统地址，输入管理员分配的<strong>用户名</strong>和<strong>密码</strong>登录。</p>

      <h3>2. 岗位列表</h3>
      <p>登录后自动进入岗位列表页，显示你<strong>创建的</strong>和<strong>被授权查看的</strong>岗位。</p>
      <ul>
        <li><strong>创建岗位</strong>：点击「创建岗位」，填写岗位名称、描述、筛选关注点</li>
        <li><strong>编辑岗位</strong>：修改你创建的岗位信息</li>
        <li><strong>关闭/重新开启</strong>：管理岗位状态</li>
      </ul>
      <p class="help-tip">系统会根据邮件主题自动将简历匹配到对应岗位。</p>

      <h3>3. 候选人列表</h3>
      <p>点击岗位卡片进入候选人列表，每位候选人显示姓名、城市、学校层次、AI匹配分、能力评分和当前状态。</p>
      <ul>
        <li>按<strong>状态</strong>筛选：待筛选、通过、淘汰、已发送HR</li>
        <li>按<strong>学校层次</strong>筛选：顶级、985、211、普通</li>
        <li>按<strong>姓名</strong>搜索</li>
        <li>勾选候选人后可<strong>下载简历</strong>或<strong>批量安排面试官</strong></li>
      </ul>

      <h3>4. 候选人详情</h3>
      <p>点击候选人姓名，右侧滑出面板查看 AI 评分详情（推荐理由/不足之处）、学历、工作经历和完整简历。支持上下切换候选人、直接修改状态和填写面试官。</p>

      <h3>5. 发送给HR</h3>
      <div class="help-warning">
        当有「通过」状态的候选人且已安排面试官时，页面会显示黄色提示条引导操作。发送后候选人状态变为「已发送HR」，HR 可在HR工作台查看并安排面试。
      </div>
      <p><strong>推荐流程：</strong>筛选候选人 → 标记通过 → 安排面试官 → 发送给HR</p>

      <h3>6. 修改密码</h3>
      <p>点击右上角姓名 → 「修改密码」。</p>

      <h3>常见问题</h3>
      <div class="help-faq">
        <p><strong>Q：为什么看不到某个岗位？</strong></p>
        <p>A：你只能看到自己创建的和管理员授权的岗位，如需查看其他岗位请联系管理员。</p>
        <p><strong>Q：候选人分数怎么来的？</strong></p>
        <p>A：AI自动分析简历内容与岗位描述的匹配度，分数仅供参考。</p>
        <p><strong>Q：新简历多久出现？</strong></p>
        <p>A：系统每10分钟自动从邮箱拉取新简历并打分。</p>
        <p><strong>Q：已发送HR的候选人面试进度在哪看？</strong></p>
        <p>A：已发送HR的候选人状态栏会显示HR标记的面试进度（待跟进面试/已跟进面试等），点击候选人可查看详情。</p>
      </div>
    </div>
  </el-drawer>

  <el-dialog v-model="pwdVisible" title="修改密码" width="400px" :close-on-click-modal="false">
    <el-form ref="pwdFormRef" :model="pwdForm" :rules="pwdRules" label-width="80px">
      <el-form-item label="原密码" prop="old_password">
        <el-input v-model="pwdForm.old_password" type="password" show-password />
      </el-form-item>
      <el-form-item label="新密码" prop="new_password">
        <el-input v-model="pwdForm.new_password" type="password" show-password />
      </el-form-item>
      <el-form-item label="确认密码" prop="confirm">
        <el-input v-model="pwdForm.confirm" type="password" show-password />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="pwdVisible = false">取消</el-button>
      <el-button type="primary" :loading="pwdLoading" @click="submitPassword">确认修改</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, reactive } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../stores/auth'
import api from '../api'

const router = useRouter()
const authStore = useAuthStore()

const helpVisible = ref(false)
const pwdVisible = ref(false)
const pwdLoading = ref(false)
const pwdFormRef = ref()
const pwdForm = reactive({ old_password: '', new_password: '', confirm: '' })
const pwdRules = {
  old_password: [{ required: true, message: '请输入原密码', trigger: 'blur' }],
  new_password: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    { min: 6, message: '密码至少6位', trigger: 'blur' },
  ],
  confirm: [
    { required: true, message: '请确认新密码', trigger: 'blur' },
    { validator: (_, v, cb) => v === pwdForm.new_password ? cb() : cb(new Error('两次密码不一致')), trigger: 'blur' },
  ],
}

function handleCommand(cmd) {
  if (cmd === 'logout') handleLogout()
  else if (cmd === 'password') {
    pwdForm.old_password = ''
    pwdForm.new_password = ''
    pwdForm.confirm = ''
    pwdVisible.value = true
  }
}

async function submitPassword() {
  const valid = await pwdFormRef.value.validate().catch(() => false)
  if (!valid) return
  pwdLoading.value = true
  try {
    await api.put('/api/auth/change-password', {
      old_password: pwdForm.old_password,
      new_password: pwdForm.new_password,
    })
    ElMessage.success('密码修改成功')
    pwdVisible.value = false
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '修改失败')
  } finally { pwdLoading.value = false }
}

function handleLogout() {
  authStore.logout()
  router.push('/login')
}
</script>

<style scoped>
.app-header {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  height: 60px;
  background: #ffffff;
  border-bottom: 1px solid var(--border-color);
  z-index: 1000;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.06);
}
.header-inner {
  max-width: 1440px;
  margin: 0 auto;
  height: 100%;
  padding: 0 32px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.header-left {
  display: flex;
  align-items: center;
  gap: 36px;
}
.logo {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
  user-select: none;
}
.logo-icon {
  width: 36px;
  height: 36px;
  background: linear-gradient(135deg, #3b82f6 0%, #0891b2 100%);
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 2px 8px rgba(59, 130, 246, 0.3);
}
.logo-icon svg {
  width: 24px;
  height: 24px;
}
.logo-text {
  font-size: 18px;
  font-weight: 600;
  color: var(--text-primary);
  letter-spacing: -0.3px;
}
.logo-text-ai {
  font-weight: 800;
  background: linear-gradient(135deg, #3b82f6, #0891b2);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}
.nav-links {
  display: flex;
  gap: 4px;
}
.nav-link {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  border-radius: var(--radius-sm);
  color: var(--text-secondary);
  text-decoration: none;
  font-size: 14px;
  transition: all 0.2s;
}
.nav-link:hover {
  color: var(--text-primary);
  background: #f3f4f6;
}
.nav-link.active {
  color: var(--accent-primary);
  background: #eff6ff;
}
.header-right {
  display: flex;
  align-items: center;
  gap: 16px;
}
.user-info {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  color: var(--text-secondary);
}
.user-trigger {
  cursor: pointer;
  padding: 4px 8px;
  border-radius: var(--radius-sm);
  transition: background 0.2s;
}
.user-trigger:hover {
  background: #f3f4f6;
}
.arrow-icon {
  font-size: 12px;
  color: var(--text-muted);
}
.role-tag {
  display: inline-block;
  padding: 1px 8px;
  border-radius: 10px;
  font-size: 12px;
  font-weight: 600;
  line-height: 20px;
}
.role-tag.admin {
  background: #fef2f2;
  color: #dc2626;
}
.role-tag.leader {
  background: #eff6ff;
  color: #2563eb;
}
.role-tag.member {
  background: #f0fdf4;
  color: #16a34a;
}
.role-tag.hr {
  background: #fef3c7;
  color: #d97706;
}
.help-btn {
  font-size: 14px;
  color: var(--text-secondary);
}
.help-btn:hover {
  color: var(--accent-primary);
}
.help-content h3 {
  margin: 20px 0 8px;
  font-size: 15px;
  color: var(--text-primary);
  padding-bottom: 6px;
  border-bottom: 1px solid #f0f0f0;
}
.help-content h3:first-child {
  margin-top: 0;
}
.help-content p {
  margin: 6px 0;
  font-size: 14px;
  color: var(--text-secondary);
  line-height: 1.7;
}
.help-content ul {
  margin: 6px 0;
  padding-left: 20px;
}
.help-content li {
  font-size: 14px;
  color: var(--text-secondary);
  line-height: 1.8;
}
.help-tip {
  background: #f0f9ff;
  border-left: 3px solid #3b82f6;
  padding: 8px 12px;
  border-radius: 4px;
  font-size: 13px !important;
}
.help-warning {
  background: #fef3c7;
  border-left: 3px solid #f59e0b;
  padding: 10px 14px;
  border-radius: 4px;
  margin: 10px 0;
  font-size: 14px;
  color: #92400e;
  line-height: 1.7;
}
.help-faq p {
  margin: 4px 0;
}
</style>
