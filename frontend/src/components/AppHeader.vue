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
          <router-link to="/positions" class="nav-link" active-class="active">
            <el-icon><Briefcase /></el-icon>
            <span>岗位管理</span>
          </router-link>
          <router-link v-if="authStore.hasHrPermission" to="/hr" class="nav-link" active-class="active">
            <el-icon><List /></el-icon>
            <span>面试管理</span>
          </router-link>
          <template v-if="authStore.isManager">
            <router-link to="/manager/dashboard" class="nav-link" active-class="active">
              <el-icon><Monitor /></el-icon>
              <span>数据看板</span>
            </router-link>
            <router-link to="/manager/users" class="nav-link" active-class="active">
              <el-icon><User /></el-icon>
              <span>用户管理</span>
            </router-link>
          </template>
          <template v-if="authStore.isLeader">
            <router-link v-if="!authStore.hasHrPermission" to="/leader/interview-board" class="nav-link" active-class="active">
              <el-icon><List /></el-icon>
              <span>面试看板</span>
            </router-link>
            <router-link to="/manager/users" class="nav-link" active-class="active">
              <el-icon><User /></el-icon>
              <span>用户管理</span>
            </router-link>
          </template>
          <template v-if="authStore.isAdmin">
            <router-link to="/manager/dashboard" class="nav-link" active-class="active">
              <el-icon><TrendCharts /></el-icon>
              <span>数据看板</span>
            </router-link>
            <router-link to="/admin/org" class="nav-link" active-class="active">
              <el-icon><OfficeBuilding /></el-icon>
              <span>组织管理</span>
            </router-link>
            <router-link to="/admin/dashboard" class="nav-link" active-class="active">
              <el-icon><Monitor /></el-icon>
              <span>系统监控</span>
            </router-link>
            <router-link to="/admin/users" class="nav-link" active-class="active">
              <el-icon><User /></el-icon>
              <span>用户管理</span>
            </router-link>
            <router-link to="/admin/hr-permissions" class="nav-link" active-class="active">
              <el-icon><Stamp /></el-icon>
              <span>HR权限</span>
            </router-link>
          </template>
        </nav>
      </div>
      <div class="header-right">
        <el-button text class="help-btn" @click="helpVisible = true">
          <el-icon><QuestionFilled /></el-icon>
          <span>使用指南</span>
        </el-button>
        <!-- 通知中心 -->
        <el-popover ref="notifPopoverRef" placement="bottom-end" :width="380" trigger="click" popper-class="notif-popover" @show="onNotifShow">
          <template #reference>
            <el-badge :value="unreadCount" :hidden="!unreadCount" :max="99" class="notif-badge">
              <el-button text class="notif-btn">
                <el-icon :size="18"><Bell /></el-icon>
              </el-button>
            </el-badge>
          </template>
          <div class="notif-panel">
            <div class="notif-hd">
              <span class="notif-hd-title">通知中心</span>
              <div class="notif-hd-actions">
                <el-button v-if="unreadCount" text size="small" type="primary" @click="markAllRead">全部已读</el-button>
                <el-button v-if="notifications.length" text size="small" type="danger" @click="clearAll">清空</el-button>
              </div>
            </div>
            <div class="notif-list" v-if="notifications.length">
              <div v-for="n in notifications" :key="n.id" class="notif-item" :class="{ unread: !n.is_read }" @click="handleNotifClick(n)">
                <div class="notif-dot" v-if="!n.is_read" />
                <div class="notif-body">
                  <div class="notif-item-title">{{ n.title }}</div>
                  <div class="notif-item-desc" v-if="n.content">{{ n.content }}</div>
                  <div class="notif-item-time">{{ timeAgo(n.created_at) }}</div>
                </div>
                <el-icon class="notif-del" @click.stop="deleteNotif(n)"><Close /></el-icon>
              </div>
            </div>
            <div v-else class="notif-empty">暂无通知</div>
          </div>
        </el-popover>
        <div class="user-area">
          <span v-if="authStore.user?.org_info" class="org-info-badge">{{ authStore.user.org_info }}</span>
          <span :class="['role-tag', { admin: 'admin', manager: 'manager', leader: 'leader', member: 'member' }[authStore.user?.role] || 'member']">
            {{ { admin: '管理员', manager: '团队经理', leader: 'Leader', member: '成员' }[authStore.user?.role] || authStore.user?.role }}
          </span>
          <el-dropdown trigger="click" @command="handleCommand">
            <div class="user-trigger">
              <el-icon><UserFilled /></el-icon>
              <span>{{ authStore.user?.display_name }}</span>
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
    </div>
  </header>

  <el-drawer v-model="helpVisible" title="使用指南" size="520px" :append-to-body="true">
    <div class="help-content">
      <h3>1. 登录系统</h3>
      <p>浏览器打开系统地址，输入管理员分配的<strong>用户名</strong>和<strong>密码</strong>登录。右上角会显示你的角色：</p>
      <ul>
        <li><strong>经理</strong>：管理本团队下所有方向的岗位、候选人和成员，可查看数据看板、分配待分配候选人</li>
        <li><strong>Leader</strong>：方向负责人，可在本方向下创建/编辑岗位、管理候选人，并查看面试看板</li>
        <li><strong>成员</strong>：可查看、筛选、导入被授权岗位的候选人，不能创建岗位</li>
      </ul>
      <p class="help-tip">被授予 HR 权限后，导航栏会出现「面试管理」入口。经理默认拥有本团队的 HR 权限。</p>

      <h3>2. 岗位列表</h3>
      <p>登录后自动进入岗位列表页，按团队/方向分组显示你<strong>有权限查看的</strong>岗位：经理看到本团队全部岗位，Leader 看到本方向和被授权的岗位，成员看到被授权的岗位。</p>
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
        <li>勾选候选人后可<strong>下载简历</strong>、<strong>批量安排面试官</strong>或<strong>批量修改状态</strong></li>
        <li>简历投错岗位时，可<strong>转到本团队其他岗位</strong>或<strong>转给其他团队经理</strong></li>
      </ul>

      <h3>4. 候选人详情</h3>
      <p>点击候选人姓名，右侧滑出面板查看 AI 评分详情（推荐理由/不足之处）、学历、工作经历和完整简历。支持上下切换候选人、直接修改状态和填写面试官。同一候选人还投递了其他岗位时，会提示其他岗位的状态和分数。</p>

      <h3>5. 发送给HR</h3>
      <div class="help-warning">
        当有「通过」状态的候选人且已安排面试官时，页面会显示黄色提示条引导操作。发送后候选人状态变为「已发送HR」，HR 可在「面试管理」中查看并安排面试。
      </div>
      <p><strong>推荐流程：</strong>筛选候选人 → 标记通过 → 安排面试官 → 发送给HR</p>

      <h3>6. 修改密码</h3>
      <p>点击右上角姓名 → 「修改密码」。</p>

      <h3>常见问题</h3>
      <div class="help-faq">
        <p><strong>Q：怎样让系统自动接收我在Boss直聘上的简历？</strong></p>
        <p>A：系统通过定期从邮箱拉取简历来工作，主要支持 <strong>Boss直聘</strong> 平台。你需要将 Boss直聘 上接收简历的邮箱修改为 <strong>{{ resumeInbox }}</strong>。修改邮箱时平台会要求输入验证码，请联系 <strong>管理员</strong> 获取验证码完成设置。绑定邮箱后，你还需要在 Boss直聘 上与候选人沟通并<strong>邀请候选人投递简历</strong>，或开通道具卡让候选人自动投递，简历才会通过邮件同步到系统。注意：Boss直聘发布的岗位名务必与系统中发布的岗位名<strong>一模一样</strong>，否则系统无法自动匹配到对应岗位。</p>
        <p><strong>Q：没有Boss直聘，或者在其他渠道收集简历怎么办？</strong></p>
        <p>A：请候选人将简历发送到 <strong>{{ resumeInbox }}</strong>，邮件主题和简历附件名称格式为「<strong>岗位名+姓名</strong>」，例如「后端开发工程师-张三」。注意：岗位名务必与系统中发布的 JD 名称<strong>一模一样</strong>，否则系统无法自动匹配到对应岗位。</p>
        <p><strong>Q：为什么看不到某个岗位？</strong></p>
        <p>A：你只能看到管辖范围内的岗位（经理：本团队；Leader：本方向）和被授权给你的岗位。如需查看其他岗位，请联系岗位所在团队的经理或管理员授权。</p>
        <p><strong>Q：「待分配候选人」是什么？</strong></p>
        <p>A：其他团队把候选人转给你所在团队的经理后，候选人会进入待分配列表，经理可在「数据看板」中将其分配到本团队的具体岗位。</p>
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
import { ref, reactive, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../stores/auth'
import api from '../api'

const router = useRouter()
const authStore = useAuthStore()

const helpVisible = ref(false)
const resumeInbox = ref('管理员配置的收件邮箱')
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

// ── 通知中心 ──
const notifPopoverRef = ref()
const unreadCount = ref(0)
const notifications = ref([])
let notifTimer = null

function onNotifShow() {
  fetchNotifications()
}

async function fetchResumeInbox() {
  try {
    const res = await api.get('/api/system/resume-inbox', { _skipErrorToast: true })
    if (res.data.email) resumeInbox.value = res.data.email
  } catch {}
}

async function fetchNotifications() {
  try {
    const res = await api.get('/api/notifications', { params: { page_size: 20 }, _skipErrorToast: true })
    unreadCount.value = res.data.unread_count
    notifications.value = res.data.items
  } catch {}
}

async function handleNotifClick(n) {
  if (!n.is_read) {
    try {
      await api.post(`/api/notifications/${n.id}/read`)
      n.is_read = true
      unreadCount.value = Math.max(0, unreadCount.value - 1)
    } catch {}
  }
  notifPopoverRef.value?.hide()
  if (n.link) router.push(n.link)
}

async function markAllRead() {
  try {
    await api.post('/api/notifications/read-all')
    notifications.value.forEach(n => { n.is_read = true })
    unreadCount.value = 0
  } catch {}
}

async function deleteNotif(n) {
  try {
    await api.delete(`/api/notifications/${n.id}`)
    if (!n.is_read) unreadCount.value = Math.max(0, unreadCount.value - 1)
    notifications.value = notifications.value.filter(item => item.id !== n.id)
  } catch {}
}

async function clearAll() {
  try {
    await api.delete('/api/notifications')
    notifications.value = []
    unreadCount.value = 0
  } catch {}
}

function timeAgo(isoStr) {
  const now = new Date()
  const t = new Date(isoStr)
  const diffSec = Math.floor((now - t) / 1000)
  if (diffSec < 60) return '刚刚'
  const diffMin = Math.floor(diffSec / 60)
  if (diffMin < 60) return `${diffMin} 分钟前`
  const diffHour = Math.floor(diffMin / 60)
  if (diffHour < 24) return `${diffHour} 小时前`
  const diffDay = Math.floor(diffHour / 24)
  if (diffDay < 30) return `${diffDay} 天前`
  return t.toLocaleDateString('zh-CN')
}

onMounted(() => {
  fetchResumeInbox()
  fetchNotifications()
  notifTimer = setInterval(fetchNotifications, 60000)
  // 监听 SSE 实时通知
  window.addEventListener('sse-notification', onSseNotification)
})
onUnmounted(() => {
  if (notifTimer) clearInterval(notifTimer)
  window.removeEventListener('sse-notification', onSseNotification)
})

function onSseNotification(e) {
  const data = e.detail
  unreadCount.value++
  // 将新通知插入列表头部
  notifications.value.unshift({
    id: data.id,
    title: data.title,
    content: data.content || '',
    link: data.link || '',
    is_read: false,
    created_at: new Date().toISOString(),
  })
  ElMessage.info({ message: data.title, duration: 3000 })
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
.user-area {
  display: flex;
  align-items: center;
  gap: 8px;
}
.user-trigger {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  color: var(--text-secondary);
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
.role-tag.manager {
  background: #faf5ff;
  color: #7c3aed;
}
.role-tag.leader {
  background: #eff6ff;
  color: #2563eb;
}
.role-tag.member {
  background: #f0fdf4;
  color: #16a34a;
}
.org-info-badge {
  font-size: 12px;
  color: var(--text-muted);
  max-width: 160px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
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
/* scoped: 铃铛按钮和角标 */
.notif-badge { display: flex; align-items: center; }
.notif-btn { font-size: 16px; color: var(--text-secondary); padding: 6px; }
.notif-btn:hover { color: var(--accent-primary); }
</style>

<!-- 通知弹出面板样式（teleport 到 body，不能 scoped） -->
<style>
.notif-popover { padding: 0 !important; }
.notif-panel { max-height: 440px; display: flex; flex-direction: column; }
.notif-hd { display: flex; justify-content: space-between; align-items: center; padding: 14px 16px 10px; border-bottom: 1px solid #f0f0f0; }
.notif-hd-title { font-size: 15px; font-weight: 600; color: #1f2937; }
.notif-list { overflow-y: auto; max-height: 380px; padding: 4px 0; }
.notif-item { display: flex; align-items: flex-start; gap: 10px; padding: 10px 16px; cursor: pointer; transition: background 0.15s; }
.notif-item:hover { background: #f9fafb; }
.notif-item.unread { background: #eff6ff; }
.notif-item.unread:hover { background: #dbeafe; }
.notif-dot { width: 8px; height: 8px; border-radius: 50%; background: #3b82f6; flex-shrink: 0; margin-top: 6px; }
.notif-body { flex: 1; min-width: 0; }
.notif-item-title { font-size: 13px; font-weight: 600; color: #1f2937; line-height: 1.4; }
.notif-item-desc { font-size: 12px; color: #6b7280; margin-top: 2px; line-height: 1.4; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.notif-item-time { font-size: 11px; color: #9ca3af; margin-top: 4px; }
.notif-empty { text-align: center; padding: 40px 0; color: #9ca3af; font-size: 13px; }
.notif-hd-actions { display: flex; gap: 4px; }
.notif-item { position: relative; }
.notif-del { position: absolute; right: 12px; top: 50%; transform: translateY(-50%); font-size: 14px; color: #d1d5db; cursor: pointer; opacity: 0; transition: all 0.15s; }
.notif-item:hover .notif-del { opacity: 1; }
.notif-del:hover { color: #ef4444; }
</style>
