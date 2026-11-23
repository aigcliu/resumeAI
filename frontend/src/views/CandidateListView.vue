<template>
  <div class="candidate-page">
    <div class="page-header">
      <div class="header-left">
        <el-button text @click="$router.push('/positions')" class="back-btn">
          <el-icon><ArrowLeft /></el-icon>
        </el-button>
        <div>
          <h2 class="page-title">{{ positionTitle }}</h2>
        </div>
      </div>
    </div>


    <div class="filter-bar">
      <el-radio-group v-model="statusFilter" @change="onFilterChange">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button value="pending">待筛选 <span class="cnt">{{ counts.pending }}</span></el-radio-button>
        <el-radio-button value="approved">通过 <span class="cnt">{{ counts.approved }}</span></el-radio-button>
        <el-radio-button value="rejected">淘汰 <span class="cnt">{{ counts.rejected }}</span></el-radio-button>
        <el-radio-button value="exported">已发送HR <span class="cnt">{{ counts.exported }}</span></el-radio-button>
      </el-radio-group>
      <div class="filter-right">
        <el-input v-model="searchName" placeholder="搜索姓名" clearable size="small"
          style="width:150px" @clear="onFilterChange" @keyup.enter="onFilterChange">
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <el-select v-model="cityFilter" placeholder="期望城市" clearable size="small"
          style="width:120px" @change="onFilterChange" v-if="cityOptions.length">
          <el-option v-for="c in cityOptions" :key="c" :label="c" :value="c" />
        </el-select>
        <el-select v-model="schoolFilter" placeholder="学校层级" clearable size="small"
          style="width:120px" @change="onFilterChange">
          <el-option label="顶级" value="顶级" />
          <el-option label="985" value="985" />
          <el-option label="211" value="211" />
          <el-option label="普通" value="普通" />
        </el-select>
        <el-checkbox v-model="unviewedOnly" size="small" class="unviewed-cb" @change="onFilterChange">只看未查看</el-checkbox>
        <el-button v-if="isAdmin" size="small" :loading="rescoreAllLoading" @click="handleRescoreAll">
          <el-icon><Refresh /></el-icon>全部重新打分
        </el-button>
      </div>
    </div>

    <!-- 待导出提示条（HR不显示） -->
    <div class="export-reminder" v-if="counts.approved > 0 && !hideReminder">
      <span class="reminder-text">📢 您有 <b>{{ counts.approved }}</b> 位候选人待确认面试安排，请及时发送HR</span>
      <el-button type="primary" size="small" @click="handleExport">立即发送</el-button>
      <el-button size="small" @click="hideReminder = true" v-if="!hideReminder">稍后</el-button>
    </div>

    <!-- 选中候选人时显示操作按钮 -->
    <div class="action-bar" v-if="selectedIds.length">
      <el-button size="small" @click="handleBatchDownload">
        <el-icon><Download /></el-icon>{{ selectedIds.length === 1 ? '下载简历' : `批量下载简历 (${selectedIds.length})` }}
      </el-button>
      <el-button v-if="statusFilter !== 'rejected' && statusFilter !== 'exported'" type="primary" size="small" @click="showBatchInterview">
        <el-icon><UserFilled /></el-icon>{{ selectedIds.length === 1 ? '安排面试官' : '批量安排面试官' }}
      </el-button>
      <el-button v-if="statusFilter === 'rejected' || statusFilter === 'exported'" type="warning" size="small" @click="handleBatchReset">
        <el-icon><RefreshRight /></el-icon>{{ selectedIds.length === 1 ? '重置为待筛选' : `批量重置为待筛选 (${selectedIds.length})` }}
      </el-button>
      <el-button v-if="canTransferSelected" type="info" size="small" @click="openTransferDialog">
        <el-icon><Sort /></el-icon>{{ selectedIds.length === 1 ? '流转到其他岗位' : `批量流转 (${selectedIds.length})` }}
      </el-button>
      <el-button v-if="statusFilter !== 'exported'" type="success" size="small" @click="handleBatchApprove">
        <el-icon><Check /></el-icon>批量通过 ({{ selectedIds.length }})
      </el-button>
      <el-button v-if="statusFilter !== 'exported'" type="danger" size="small" @click="handleBatchReject">
        <el-icon><Close /></el-icon>批量淘汰 ({{ selectedIds.length }})
      </el-button>
    </div>

    <div class="table-wrapper" v-loading="loading">
      <el-table :data="candidates" @selection-change="onSelectionChange" @sort-change="onSortChange"
        :default-sort="{ prop: 'ability_score', order: 'descending' }" row-key="candidate_id" stripe>
        <el-table-column type="selection" width="45" />
        <el-table-column label="姓名" min-width="100" fixed prop="name" sortable="custom">
          <template #default="{ row }">
            <span class="name-cell">
              <span class="name-row">
                <el-button link type="primary" @click="toggleExpand(row)">{{ row.scored_at ? row.name : '...' }}</el-button>
                <el-dropdown v-if="isPositionOwner && row.scored_at" trigger="click" @command="cmd => handleNameCmd(cmd, row)">
                  <el-icon class="name-more"><MoreFilled /></el-icon>
                  <template #dropdown>
                    <el-dropdown-menu>
                      <el-dropdown-item command="rename">修改姓名</el-dropdown-item>
                      <el-dropdown-item v-if="row.status === 'pending' || row.status === 'rejected'" command="transfer">流转到其他岗位</el-dropdown-item>
                      <el-dropdown-item command="delete" divided style="color:var(--el-color-danger)">删除候选人</el-dropdown-item>
                    </el-dropdown-menu>
                  </template>
                </el-dropdown>
                <el-tag v-if="row.expected_city" size="small" class="city-tag">{{ row.expected_city }}</el-tag>
              </span>
              <el-tag v-if="row.viewed_at" size="small" type="info" class="viewed-tag" closable @close="unmarkViewed(row)">已查看</el-tag>
            </span>
          </template>
        </el-table-column>
        <el-table-column v-if="hasCandidateNo" label="编号" width="120" prop="candidate_no">
          <template #default="{ row }">
            <span v-if="row.candidate_no" class="candidate-no">{{ row.candidate_no }}</span>
            <span v-else class="muted">-</span>
          </template>
        </el-table-column>
        <el-table-column label="岗位匹配度" min-width="140" prop="job_match_score" sortable="custom">
          <template #default="{ row }">
            <span v-if="!row.scored_at" class="scoring-tag"><el-icon class="spin"><Loading /></el-icon> AI 解析中</span>
            <ScoreBar v-else :score="row.job_match_score" />
          </template>
        </el-table-column>
        <el-table-column label="能力得分" min-width="140" prop="ability_score" sortable="custom">
          <template #default="{ row }">
            <span v-if="!row.scored_at" class="muted">-</span>
            <ScoreBar v-else :score="row.ability_score" />
          </template>
        </el-table-column>
        <el-table-column label="建议" width="100" align="center">
          <template #default="{ row }">
            <span v-if="!row.scored_at" class="muted">-</span>
            <span v-else :class="['sug', sugCls(row.suggestion)]">{{ row.suggestion || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="学历" min-width="220">
          <template #default="{ row }">
            <span v-if="!row.scored_at" class="muted">-</span>
            <div v-else-if="row.education?.length" class="edu-list">
              <div v-for="(e, i) in row.education" :key="i" class="edu-row">
                <div class="edu-line1">
                  <span class="edu-degree">{{ e.degree }}</span>
                  <span class="edu-school">{{ e.school }}</span>
                  <span v-if="schoolTier(e.school, row.school_level, i)" :class="['tier-tag', tierCls(schoolTier(e.school, row.school_level, i))]">{{ schoolTier(e.school, row.school_level, i) }}</span>
                </div>
                <div v-if="e.major" class="edu-line2">{{ e.major }}</div>
              </div>
            </div>
            <span v-else class="muted">-</span>
          </template>
        </el-table-column>
        <el-table-column label="最近工作" min-width="160">
          <template #default="{ row }">
            <span v-if="!row.scored_at" class="muted">-</span>
            <span v-else-if="row.work_experience?.length">{{ row.work_experience[0].company }} - {{ row.work_experience[0].position }}</span>
            <span v-else class="muted">-</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="130" align="center" prop="status" sortable="custom">
          <template #default="{ row }">
            <template v-if="row.status === 'exported'">
              <div class="exported-cell">
                <el-tag size="small" effect="dark" type="warning">已发送HR</el-tag>
                <template v-if="row.interview_status === '已跟进面试'">
                  <el-tooltip v-if="row.hr_remark" :content="row.hr_remark" placement="top">
                    <el-tag size="small" type="info" class="hr-remark-tag">{{ row.hr_remark.length > 8 ? row.hr_remark.slice(0, 8) + '...' : row.hr_remark }}</el-tag>
                  </el-tooltip>
                  <el-tag v-else size="small" :type="intStatusType(row.interview_status)">{{ row.interview_status }}</el-tag>
                </template>
                <el-tag v-else-if="row.interview_status" size="small" :type="intStatusType(row.interview_status)">{{ row.interview_status }}</el-tag>
                <el-button link size="small" type="primary" @click="handleReset(row)">重置</el-button>
              </div>
            </template>
            <template v-else>
              <div :class="['status-sel', `st-${row.status}`]">
                <el-select v-model="row.status" size="small" @change="v => handleStatus(row, v)" style="width:76px">
                  <el-option value="pending" label="待筛选" />
                  <el-option value="approved" label="通过" />
                  <el-option value="rejected" label="淘汰" />
                </el-select>
              </div>
            </template>
          </template>
        </el-table-column>
        <el-table-column label="面试官" min-width="280" v-if="statusFilter !== 'rejected'">
          <template #default="{ row }">
            <div v-if="row.status === 'approved'" class="int-grid">
              <div class="int-item">
                <span class="int-label">一面</span>
                <el-input v-model="row.interviewer_round1" placeholder="姓名" size="small" @blur="saveInt(row)" />
              </div>
              <div class="int-item">
                <span class="int-label">二面</span>
                <el-input v-model="row.interviewer_round2" placeholder="姓名" size="small" @blur="saveInt(row)" />
              </div>
              <div class="int-item">
                <span class="int-label">三面</span>
                <el-input v-model="row.interviewer_round3" placeholder="姓名" size="small" @blur="saveInt(row)" />
              </div>
            </div>
            <div v-else-if="row.status === 'exported'" class="int-grid">
              <div class="int-item"><span class="int-label">一面</span><span>{{ row.interviewer_round1 || '-' }}</span></div>
              <div class="int-item"><span class="int-label">二面</span><span>{{ row.interviewer_round2 || '-' }}</span></div>
              <div class="int-item"><span class="int-label">三面</span><span>{{ row.interviewer_round3 || '-' }}</span></div>
            </div>
            <span v-else></span>
          </template>
        </el-table-column>
      </el-table>
      <div v-if="!loading && !candidates.length" class="empty-state">
        <el-icon :size="48" color="var(--text-muted)"><Document /></el-icon>
        <p>暂无候选人数据</p>
      </div>
    </div>

    <!-- 分页 -->
    <div class="pagination-bar" v-if="totalCandidates > pageSize">
      <el-pagination
        v-model:current-page="currentPage"
        v-model:page-size="pageSize"
        :total="totalCandidates"
        :page-sizes="[20, 50, 100]"
        layout="total, sizes, prev, pager, next"
        @current-change="fetchCandidates"
        @size-change="() => { currentPage = 1; fetchCandidates() }"
      />
    </div>

    <!-- 候选人详情抽屉 -->
    <el-drawer v-model="drawerVisible" :title="expandedRow?.name || '候选人详情'" size="65%" direction="rtl" :destroy-on-close="false">
      <template #header>
        <div class="drawer-header" v-if="expandedRow">
          <span class="drawer-title">{{ expandedRow.name }}</span>
          <el-tag v-if="expandedRow.candidate_no" size="small" type="info" class="drawer-no">编号 {{ expandedRow.candidate_no }}</el-tag>
          <el-button size="small" @click="dlResume(expandedRow)"><el-icon><Download /></el-icon>下载原始简历</el-button>
          <el-button size="small" @click="previewResume(expandedRow)" v-if="canPreviewResume(expandedRow)"><el-icon><View /></el-icon>预览</el-button>
          <el-button size="small" @click="handleRescore(expandedRow)" :loading="rescoring"><el-icon><RefreshRight /></el-icon>重新打分</el-button>
          <el-button v-if="expandedRow.status === 'pending' || expandedRow.status === 'rejected'" size="small" type="info" @click="openTransferDialogSingle(expandedRow)"><el-icon><Sort /></el-icon>流转到其他岗位</el-button>
        </div>
      </template>
      <template v-if="expandedRow">
        <!-- 抽屉顶部：导航 + 状态选择 -->
        <div class="drawer-toolbar">
          <div class="nav-buttons">
            <el-button size="small" :disabled="!hasPrev" @click="prevCandidate">
              <el-icon><ArrowLeft /></el-icon>上一个
            </el-button>
            <span class="nav-index">{{ currentIndex + 1 }} / {{ candidates.length }}</span>
            <el-button size="small" :disabled="!hasNext" @click="nextCandidate">
              下一个<el-icon style="margin-left:4px"><ArrowRight /></el-icon>
            </el-button>
          </div>
          <!-- Leader/成员视角：状态切换 + 面试官编辑 -->
            <div class="status-section" v-if="expandedRow.status !== 'exported'">
              <el-radio-group v-model="expandedRow.status" @change="drawerHandleStatus" class="status-radio">
                <el-radio-button value="pending">待筛选</el-radio-button>
                <el-radio-button value="approved">通过</el-radio-button>
                <el-radio-button value="rejected">淘汰</el-radio-button>
              </el-radio-group>
              <div class="interview-inputs" v-if="expandedRow.status === 'approved'">
                <div class="int-item"><span class="int-label">一面</span><el-input v-model="expandedRow.interviewer_round1" placeholder="姓名" size="small" @blur="drawerSaveInt" /></div>
                <div class="int-item"><span class="int-label">二面</span><el-input v-model="expandedRow.interviewer_round2" placeholder="姓名" size="small" @blur="drawerSaveInt" /></div>
                <div class="int-item"><span class="int-label">三面</span><el-input v-model="expandedRow.interviewer_round3" placeholder="姓名" size="small" @blur="drawerSaveInt" /></div>
              </div>
            </div>
            <div class="status-section" v-else>
              <el-tag type="warning" effect="dark">已发送HR</el-tag>
              <el-tag v-if="expandedRow.interview_status" size="small" :type="intStatusType(expandedRow.interview_status)" style="margin-top:8px">{{ expandedRow.interview_status }}</el-tag>
              <el-tag v-if="expandedRow.hr_remark" size="small" type="info" style="margin-top:4px">{{ expandedRow.hr_remark }}</el-tag>
            </div>
        </div>
        <!-- 跨岗位重复警告 -->
        <el-alert v-if="crossMatches.length" type="warning" :closable="false" show-icon class="cross-match-alert">
          <template #title>该候选人还投递了其他 {{ crossMatches.length }} 个岗位</template>
          <div v-for="m in crossMatches" :key="m.candidate_id" class="cross-match-item">
            <el-link type="primary" @click="$router.push(`/positions/${m.position_id}/candidates`)">{{ m.position_title }}</el-link>
            <el-tag size="small" :type="m.status === 'exported' ? 'success' : m.status === 'rejected' ? 'danger' : m.status === 'pending' ? 'warning' : 'info'" style="margin: 0 6px">{{ {pending:'待筛选', exported:'已通过', rejected:'已淘汰'}[m.status] || m.status }}</el-tag>
            <span class="cross-match-score">能力分 {{ m.ability_score ?? '-' }} · 匹配分 {{ m.job_match_score ?? '-' }}</span>
            <span v-if="m.interview_status" class="cross-match-score" style="margin-left:4px">· {{ m.interview_status }}</span>
          </div>
        </el-alert>
        <!-- 主体内容 -->
        <div class="drawer-layout">
          <!-- 左侧信息 -->
          <div class="drawer-info">
            <div class="drawer-card" v-if="expandedRow.scored_at">
              <div class="sec-title"><el-icon><Briefcase /></el-icon>岗位匹配评估</div>
              <div class="score-row">
                <span class="score-label">岗位匹配度</span>
                <ScoreBar :score="expandedRow.job_match_score" />
              </div>
              <template v-if="expandedRow.job_match_reason">
                <template v-if="parseReason(expandedRow.job_match_reason)?.pros">
                  <div class="reason-group reason-pros">
                    <span class="reason-tag tag-pro">✔ 推荐理由</span>
                    <ul><li v-for="(p, i) in parseReason(expandedRow.job_match_reason).pros" :key="i">{{ p }}</li></ul>
                  </div>
                  <div class="reason-group reason-cons" v-if="parseReason(expandedRow.job_match_reason).cons.length">
                    <span class="reason-tag tag-con">✘ 不足之处</span>
                    <ul><li v-for="(p, i) in parseReason(expandedRow.job_match_reason).cons" :key="i">{{ p }}</li></ul>
                  </div>
                </template>
                <ul class="reason-list" v-else>
                  <li v-for="(p, i) in parseReason(expandedRow.job_match_reason).plain" :key="i">{{ p }}</li>
                </ul>
              </template>
              <div class="score-row" style="margin-top: 8px;">
                <span class="score-label">能力得分</span>
                <ScoreBar :score="expandedRow.ability_score" />
              </div>
              <template v-if="expandedRow.ability_reason">
                <template v-if="parseReason(expandedRow.ability_reason)?.pros">
                  <div class="reason-group reason-pros">
                    <span class="reason-tag tag-pro">✔ 推荐理由</span>
                    <ul><li v-for="(p, i) in parseReason(expandedRow.ability_reason).pros" :key="i">{{ p }}</li></ul>
                  </div>
                  <div class="reason-group reason-cons" v-if="parseReason(expandedRow.ability_reason).cons.length">
                    <span class="reason-tag tag-con">✘ 不足之处</span>
                    <ul><li v-for="(p, i) in parseReason(expandedRow.ability_reason).cons" :key="i">{{ p }}</li></ul>
                  </div>
                </template>
                <ul class="reason-list" v-else>
                  <li v-for="(p, i) in parseReason(expandedRow.ability_reason).plain" :key="i">{{ p }}</li>
                </ul>
              </template>
              <div class="info-grid">
                <div class="info-item">
                  <span class="info-label">学校档次</span>
                  <el-tag size="small" effect="plain">{{ expandedRow.school_level || '-' }}</el-tag>
                </div>
                <div class="info-item">
                  <span class="info-label">优先级</span>
                  <el-tag size="small" effect="dark" :type="prioTag(expandedRow.candidate_priority)">{{ expandedRow.candidate_priority || '-' }}</el-tag>
                </div>
                <div class="info-item">
                  <span class="info-label">建议</span>
                  <span class="sug-text">{{ expandedRow.suggestion || '-' }}</span>
                </div>
              </div>

              <!-- AI评分反馈 -->
              <div class="feedback-section" v-if="expandedRow.ability_score != null">
                <div class="feedback-header">
                  <span class="feedback-title">AI评分是否准确？</span>
                  <span class="feedback-ver" v-if="drawerDetail?.score_version">{{ drawerDetail.score_version }}</span>
                </div>
                <div class="feedback-btns">
                  <button
                    :class="['fb-btn', { active: drawerDetail?.score_feedback === 'accurate' }]"
                    @click="submitFeedback('accurate')"
                  >准确</button>
                  <button
                    :class="['fb-btn fb-high', { active: drawerDetail?.score_feedback === 'too_high' }]"
                    @click="submitFeedback('too_high')"
                  >偏高</button>
                  <button
                    :class="['fb-btn fb-low', { active: drawerDetail?.score_feedback === 'too_low' }]"
                    @click="submitFeedback('too_low')"
                  >偏低</button>
                </div>
              </div>
            </div>
            <div class="drawer-card" v-if="expandedRow.education?.length">
              <div class="sec-title"><el-icon><School /></el-icon>学历信息</div>
              <div class="edu-item" v-for="(e, i) in expandedRow.education" :key="i">
                <div class="edu-degree">{{ e.degree }}</div>
                <div><span class="edu-school">{{ e.school }}</span><span class="edu-major">{{ e.major }}</span></div>
              </div>
            </div>
            <div class="drawer-card" v-if="expandedRow.work_experience?.length">
              <div class="sec-title"><el-icon><OfficeBuilding /></el-icon>工作经历</div>
              <div class="work-item" v-for="(w, i) in expandedRow.work_experience" :key="i">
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

    <!-- 批量安排面试官对话框 -->
    <el-dialog v-model="batchIntDialog" :title="selectedIds.length === 1 ? '安排面试官' : '批量安排面试官'" width="400px">
      <p class="batch-int-tip" v-if="selectedIds.length > 1">将为选中的 <b>{{ selectedIds.length }}</b> 位候选人设置面试官</p>
      <p class="batch-int-tip" v-else>为该候选人设置面试官</p>
      <el-form label-width="60px" style="margin-top: 16px;">
        <el-form-item label="一面">
          <el-input v-model="batchInt.r1" placeholder="面试官姓名" />
        </el-form-item>
        <el-form-item label="二面">
          <el-input v-model="batchInt.r2" placeholder="面试官姓名" />
        </el-form-item>
        <el-form-item label="三面">
          <el-input v-model="batchInt.r3" placeholder="面试官姓名" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="batchIntDialog = false">取消</el-button>
        <el-button type="primary" @click="doBatchInterview">确定</el-button>
      </template>
    </el-dialog>

    <!-- 修改姓名弹窗 -->
    <el-dialog v-model="editNameDialog" title="修改候选人姓名" width="350px" :close-on-click-modal="false">
      <el-form @submit.prevent="doEditName">
        <el-form-item label="姓名">
          <el-input v-model="editingName" placeholder="请输入候选人姓名" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editNameDialog = false">取消</el-button>
        <el-button type="primary" @click="doEditName">确定</el-button>
      </template>
    </el-dialog>

    <!-- 流转候选人对话框 -->
    <el-dialog v-model="transferDialog" title="流转候选人" width="500px" :close-on-click-modal="false">
      <p class="transfer-tip">将 <b>{{ transferCandidates.length }}</b> 位候选人流转到其他岗位</p>
      <el-form label-width="90px" style="margin-top: 16px;">
        <el-form-item label="流转方式">
          <el-radio-group v-model="transferMode">
            <el-radio value="position">同团队流转到其他岗位</el-radio>
            <el-radio v-if="authStore.isManager || authStore.isAdmin" value="manager">跨团队流转给其他经理</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="transferMode === 'position'" label="目标岗位">
          <el-select v-model="transferTargetPid" filterable placeholder="选择目标岗位" style="width: 100%">
            <el-option v-for="p in transferPositionOptions" :key="p.id" :label="p.title" :value="p.id" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="transferMode === 'manager'" label="目标经理">
          <el-select v-model="transferTargetMgrId" filterable placeholder="选择目标经理" style="width: 100%">
            <el-option v-for="m in transferManagerOptions" :key="m.id" :label="`${m.display_name} (${m.org_info || ''})`" :value="m.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="transferRemark" placeholder="可选，说明流转原因" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="transferDialog = false">取消</el-button>
        <el-button type="primary" :loading="transferLoading" @click="doTransfer">确认流转</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowUp, ArrowRight, ArrowLeft, School, OfficeBuilding, Briefcase, Download, Document, UserFilled, RefreshRight, Refresh, MoreFilled, View, Check, Close, ChatDotRound, Sort, Search, Loading } from '@element-plus/icons-vue'
import { parseReason, prioTag } from '../utils/candidate'
import MarkdownIt from 'markdown-it'
import api from '../api'
import ScoreBar from '../components/ScoreBar.vue'
import { useAuthStore } from '../stores/auth'

const md = new MarkdownIt({ html: false, breaks: true })
const authStore = useAuthStore()
const isAdmin = computed(() => authStore.isAdmin)
const currentUserId = computed(() => authStore.user?.id)

const route = useRoute()
const router = useRouter()
const pid = route.params.id
const positionTitle = ref('')
const positionInfo = ref(null) // 岗位信息，包含created_by

const isPositionOwner = computed(() => {
  if (!positionInfo.value) return false
  return isAdmin.value || positionInfo.value.created_by === currentUserId.value
})
const loading = ref(false)
const candidates = ref([])
const statusFilter = ref(route.query.status || '')
const searchName = ref(route.query.search || '')
const schoolFilter = ref(route.query.school || '')
const unviewedOnly = ref(route.query.unviewed === '1')
const selectedIds = ref([])
const counts = reactive({ pending: 0, approved: 0, rejected: 0, exported: 0 })
const currentPage = ref(1)
const pageSize = ref(50)
const sortBy = ref('ability_score')
const sortOrder = ref('desc')
const totalCandidates = ref(0)
const hideReminder = ref(false)
const batchIntDialog = ref(false)
const batchInt = reactive({ r1: '', r2: '', r3: '' })
const editNameDialog = ref(false)
const editingNameCandidate = ref(null)
const editingName = ref('')
const expandedId = ref(null)
const drawerVisible = ref(false)
const drawerDetail = ref(null)
const cityFilter = ref('')
const cityOptions = ref([])
const followUps = ref([])
const followUpsLoading = ref(false)
const commentText = ref('')
const commentLoading = ref(false)
const crossMatches = ref([])
const expandedRow = computed(() => candidates.value.find(c => c.candidate_id === expandedId.value) || null)
// 校招简历才有编号，有值时才显示该列，避免其他岗位出现空列
const hasCandidateNo = computed(() => candidates.value.some(c => c.candidate_no))
const renderedResume = computed(() => drawerDetail.value?.resume_markdown ? md.render(drawerDetail.value.resume_markdown) : '')

// 当前候选人在列表中的索引和导航
const currentIndex = computed(() => candidates.value.findIndex(c => c.candidate_id === expandedId.value))
const hasPrev = computed(() => currentIndex.value > 0)
const hasNext = computed(() => currentIndex.value >= 0 && currentIndex.value < candidates.value.length - 1)

// 切换到上一个/下一个候选人
async function prevCandidate() {
  if (!hasPrev.value) return
  const prevRow = candidates.value[currentIndex.value - 1]
  expandedId.value = prevRow.candidate_id
  drawerDetail.value = null
  followUps.value = []
  crossMatches.value = []
  commentText.value = ''
  try {
    const res = await api.get(`/api/candidates/${prevRow.candidate_id}`)
    drawerDetail.value = res.data
  } catch {}
  fetchFollowUps(prevRow.candidate_id)
  fetchCrossMatches(prevRow.candidate_id)
  try {
    await api.post(`/api/candidates/${prevRow.candidate_id}/viewed`)
    prevRow.viewed_at = new Date().toISOString()
  } catch {}
}

async function nextCandidate() {
  if (!hasNext.value) return
  const nextRow = candidates.value[currentIndex.value + 1]
  expandedId.value = nextRow.candidate_id
  drawerDetail.value = null
  followUps.value = []
  crossMatches.value = []
  commentText.value = ''
  try {
    const res = await api.get(`/api/candidates/${nextRow.candidate_id}`)
    drawerDetail.value = res.data
  } catch {}
  fetchFollowUps(nextRow.candidate_id)
  fetchCrossMatches(nextRow.candidate_id)
  try {
    await api.post(`/api/candidates/${nextRow.candidate_id}/viewed`)
    nextRow.viewed_at = new Date().toISOString()
  } catch {}
}

// 抽屉内状态变更
async function drawerHandleStatus(val) {
  if (!expandedRow.value) return
  try {
    await api.put(`/api/candidates/${expandedRow.value.candidate_id}/positions/${pid}`, {
      status: val,
      interviewer_round1: expandedRow.value.interviewer_round1,
      interviewer_round2: expandedRow.value.interviewer_round2,
      interviewer_round3: expandedRow.value.interviewer_round3,
    })
    expandedRow.value.status = val
    ElMessage.success('状态已更新')
    updateCounts()
  } catch {}
}

async function drawerSaveInt() {
  if (!expandedRow.value) return
  try {
    await api.put(`/api/candidates/${expandedRow.value.candidate_id}/positions/${pid}`, {
      status: expandedRow.value.status,
      interviewer_round1: expandedRow.value.interviewer_round1,
      interviewer_round2: expandedRow.value.interviewer_round2,
      interviewer_round3: expandedRow.value.interviewer_round3,
    })
  } catch {}
}

async function submitFeedback(feedback) {
  if (!expandedRow.value || !drawerDetail.value) return
  const val = drawerDetail.value.score_feedback === feedback ? '' : feedback
  try {
    await api.put(`/api/candidates/${expandedRow.value.candidate_id}/score-feedback`, { feedback: val })
    drawerDetail.value.score_feedback = val || null
  } catch {
    ElMessage.error('反馈提交失败')
  }
}

// 操作记录
async function fetchFollowUps(cid) {
  followUpsLoading.value = true
  try {
    const res = await api.get(`/api/candidates/${cid}/follow-ups`)
    followUps.value = res.data
  } catch { followUps.value = [] }
  finally { followUpsLoading.value = false }
}

async function fetchCrossMatches(cid) {
  try {
    const res = await api.get(`/api/candidates/${cid}/cross-matches`, { _skipErrorToast: true })
    crossMatches.value = res.data.matches || []
  } catch { crossMatches.value = [] }
}

const ACTION_LABELS = { status: '状态变更', interviewer: '面试官', interview_status: '面试进度', hr_remark: 'HR备注', transfer: '流转', comment: '评论' }
function actionLabel(type) { return ACTION_LABELS[type] || type }

function formatTime(dt) {
  if (!dt) return ''
  const d = new Date(dt)
  const pad = n => String(n).padStart(2, '0')
  return `${d.getMonth() + 1}/${d.getDate()} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

async function submitComment() {
  const text = commentText.value.trim()
  if (!text || !expandedId.value) return
  commentLoading.value = true
  try {
    await api.post(`/api/candidates/${expandedId.value}/comments`, { content: text })
    commentText.value = ''
    await fetchFollowUps(expandedId.value)
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '评论失败')
  } finally { commentLoading.value = false }
}

// 批量通过/淘汰
async function handleBatchApprove() {
  try {
    await ElMessageBox.confirm(`确认将选中的 ${selectedIds.value.length} 位候选人状态改为"通过"？`, '批量通过', { type: 'warning', confirmButtonText: '确认通过' })
    await api.post(`/api/positions/${pid}/candidates/batch-status`, { candidate_ids: selectedIds.value, status: 'approved' })
    ElMessage.success(`已批量通过 ${selectedIds.value.length} 位候选人`)
    fetchCandidates()
  } catch {}
}

async function handleBatchReject() {
  try {
    await ElMessageBox.confirm(`确认将选中的 ${selectedIds.value.length} 位候选人状态改为"淘汰"？`, '批量淘汰', { type: 'warning', confirmButtonText: '确认淘汰', confirmButtonClass: 'el-button--danger' })
    await api.post(`/api/positions/${pid}/candidates/batch-status`, { candidate_ids: selectedIds.value, status: 'rejected' })
    ElMessage.success(`已批量淘汰 ${selectedIds.value.length} 位候选人`)
    fetchCandidates()
  } catch {}
}

function updateCounts() {
  counts.pending = candidates.value.filter(c => c.status === 'pending').length
  counts.approved = candidates.value.filter(c => c.status === 'approved').length
  counts.rejected = candidates.value.filter(c => c.status === 'rejected').length
  counts.exported = candidates.value.filter(c => c.status === 'exported').length
}

// 展开/收起详情
async function toggleExpand(row) {
  if (expandedId.value === row.candidate_id) {
    expandedId.value = null
    drawerVisible.value = false
  } else {
    expandedId.value = row.candidate_id
    drawerVisible.value = true
    drawerDetail.value = null
    followUps.value = []
    commentText.value = ''
    // 获取完整详情（含简历markdown）
    try {
      const res = await api.get(`/api/candidates/${row.candidate_id}`)
      drawerDetail.value = res.data
    } catch {}
    // 获取操作记录
    fetchFollowUps(row.candidate_id)
    fetchCrossMatches(row.candidate_id)
    // 标记已读
    try {
      await api.post(`/api/candidates/${row.candidate_id}/viewed`)
      row.viewed_at = new Date().toISOString()
    } catch {}
  }
}

// 下载原始简历
async function unmarkViewed(row) {
  try {
    await api.delete(`/api/candidates/${row.candidate_id}/viewed`)
    row.viewed_at = null
  } catch {}
}

async function dlResume(row) {
  try {
    const res = await api.get(`/api/candidates/${row.candidate_id}/resume/download`, { responseType: 'blob' })
    const disposition = res.headers['content-disposition'] || ''
    const match = disposition.match(/filename\*?=(?:UTF-8'')?(.+)/i)
    const filename = match ? decodeURIComponent(match[1]) : `简历_${row.name || row.candidate_id}.pdf`
    const url = URL.createObjectURL(res.data)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    a.click()
    URL.revokeObjectURL(url)
  } catch {}
}

const rescoring = ref(false)
const rescoreAllLoading = ref(false)
const canPreviewResume = (row) => /\.(pdf|jpg|jpeg|png)$/i.test(row.name || '')

function previewResume(row) {
  window.open(`/api/candidates/${row.candidate_id}/resume/preview`, '_blank')
}

async function handleRescore(row) {
  try {
    await ElMessageBox.confirm('确认重新触发AI打分？这将覆盖当前评分结果。', '重新打分', { type: 'warning' })
  } catch { return }
  rescoring.value = true
  try {
    const res = await api.post(`/api/candidates/${row.candidate_id}/rescore`)
    ElMessage.success(`打分完成：能力 ${res.data.ability_score}，匹配 ${res.data.job_match_score}`)
    await fetchCandidates()
  } catch (e) {
    ElMessage.error('重新打分失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    rescoring.value = false
  }
}

async function handleRescoreAll() {
  try {
    await ElMessageBox.confirm(
      '将对该岗位下所有候选人重新执行AI打分，后台异步处理，可能需要几分钟。确认继续？',
      '全部重新打分', { type: 'warning' }
    )
  } catch { return }
  rescoreAllLoading.value = true
  try {
    const res = await api.post(`/api/positions/${pid}/rescore-all`)
    ElMessage.success(res.data.message || '已提交后台处理')
  } catch (e) {
    ElMessage.error('提交失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    rescoreAllLoading.value = false
  }
}

const sugCls = s => s?.includes('强烈') ? 'sr' : s?.includes('推荐') && !s?.includes('不') ? 'r' : s?.includes('考虑') ? 'c' : 'nr'
const intStatusType = s => ({ '待跟进面试': 'info', '已跟进面试': 'success', '被其他部门锁定': 'danger' })[s] || 'info'

const SCHOOL_985 = ['清华','北大','北京大学','浙大','浙江大学','上交','上海交通','复旦','中科大','中国科学技术','南大','南京大学','哈工大','哈尔滨工业','华科','华中科技','电子科大','电子科技大学','北航','北京航空','北邮','北京邮电','西安交通','同济','武大','武汉大学','中山大学','东南大学','天津大学','北理工','北京理工','华南理工','西北工业','大连理工','中南大学','重庆大学','山东大学','四川大学','吉林大学','兰州大学','中国人民','国防科技','厦门大学','湖南大学','东北大学','中国农业','中国海洋','西北农林','中央民族']
const SCHOOL_211 = ['上海大学','苏州大学','郑州大学','南昌大学','太原理工','安徽大学','西南大学','云南大学','贵州大学','广西大学','海南大学','河北工业','南京航空','南京理工','江南大学','合肥工业','福州大学','华中师范','华中农业','中南财经','武汉理工','长安大学','西安电子','西北大学','中国石油','中国地质','中国矿业','中国药科','南京师范','南京农业','河海大学','东华大学','上海财经','上海外国语','华东理工','华东师范','北京交通','北京工业','北京科技','北京化工','北京林业','北京中医','北京外国语','北京体育','中国传媒','中央财经','对外经济贸易','中国政法','哈尔滨工程','大连海事','东北师范','东北农业','延边大学','辽宁大学','内蒙古大学','新疆大学','石河子大学','宁夏大学','青海大学','西藏大学','暨南大学','华南师范']
const SCHOOL_TOP = ['清华','北大','北京大学','浙大','浙江大学','上交','上海交通','复旦','中科大','中国科学技术','南大','南京大学','哈工大','哈尔滨工业','华科','华中科技','电子科大','电子科技大学','北航','北京航空','北邮','北京邮电','港大','香港大学','港科大','香港科技','台大','中国科学院','MIT','Stanford','CMU','Harvard','Berkeley','Cambridge','Oxford','Princeton','Caltech','ETH']

function schoolTier(name, rowLevel, index) {
  if (!name) return ''
  const exact = (list) => list.some(k => {
    if (name === k) return true
    if (name.includes(k) && !name.replace(k, '').match(/[一-龥]/)) return true
    if (k.length >= 4 && name.includes(k)) return true
    return false
  })
  if (exact(SCHOOL_TOP)) return '顶级'
  if (exact(SCHOOL_985)) return '985'
  if (exact(SCHOOL_211)) return '211'
  if (index === 0 && rowLevel) {
    if (rowLevel.includes('顶级')) return '顶级'
    if (rowLevel.includes('985')) return '985'
    if (rowLevel.includes('211')) return '211'
  }
  return ''
}

function tierCls(tier) {
  if (tier === '顶级') return 'top'
  if (tier === '985') return 's985'
  if (tier === '211') return 's211'
  return ''
}

async function fetchPosition() {
  try {
    const res = await api.get('/api/positions')
    const p = res.data.find(x => x.id == pid)
    if (p) {
      positionTitle.value = p.title
      positionInfo.value = p
    }
  } catch {}
}

// 更新URL参数
function updateQuery() {
  const query = {}
  if (statusFilter.value) query.status = statusFilter.value
  if (searchName.value) query.search = searchName.value
  if (schoolFilter.value) query.school = schoolFilter.value
  if (cityFilter.value) query.city = cityFilter.value
  if (unviewedOnly.value) query.unviewed = '1'
  router.replace({ query })
}

// 筛选变更处理
function onFilterChange() {
  currentPage.value = 1
  updateQuery()
  fetchCandidates()
}

function onSortChange({ prop, order }) {
  if (!prop || !order) {
    sortBy.value = 'ability_score'
    sortOrder.value = 'desc'
  } else {
    sortBy.value = prop
    sortOrder.value = order === 'ascending' ? 'asc' : 'desc'
  }
  currentPage.value = 1
  fetchCandidates()
}

async function fetchCandidates() {
  loading.value = true
  try {
    const params = { page: currentPage.value, page_size: pageSize.value }
    if (statusFilter.value) params.status = statusFilter.value
    if (searchName.value.trim()) params.search = searchName.value.trim()
    if (schoolFilter.value) params.school_level = schoolFilter.value
    if (cityFilter.value) params.city = cityFilter.value
    if (unviewedOnly.value) params.viewed = 'unviewed'
    if (sortBy.value) params.sort_by = sortBy.value
    if (sortOrder.value) params.sort_order = sortOrder.value
    const res = await api.get(`/api/positions/${pid}/candidates`, { params })
    let data = res.data.items || res.data
    totalCandidates.value = res.data.total || data.length
    if (res.data.cities) cityOptions.value = res.data.cities
    candidates.value = data
    // 使用后端返回的各状态总计数（不受筛选/分页影响）
    if (res.data.status_counts) {
      counts.pending = res.data.status_counts.pending
      counts.approved = res.data.status_counts.approved
      counts.rejected = res.data.status_counts.rejected
      counts.exported = res.data.status_counts.exported
    }
  } finally { loading.value = false }
}

// 候选人操作菜单
function handleNameCmd(cmd, row) {
  if (cmd === 'rename') openEditName(row)
  else if (cmd === 'delete') handleDeleteCandidate(row)
  else if (cmd === 'transfer') openTransferDialogSingle(row)
}

// 修改姓名
function openEditName(row) {
  editingNameCandidate.value = row
  editingName.value = row.name
  editNameDialog.value = true
}

async function doEditName() {
  if (!editingName.value.trim()) {
    ElMessage.warning('请输入姓名')
    return
  }
  try {
    await api.put(`/api/candidates/${editingNameCandidate.value.candidate_id}/name`, { name: editingName.value.trim() })
    ElMessage.success('姓名已更新')
    editNameDialog.value = false
    // 更新列表中的姓名
    editingNameCandidate.value.name = editingName.value.trim()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '更新失败')
  }
}

// 删除候选人
async function handleDeleteCandidate(row) {
  await ElMessageBox.confirm(`确定删除候选人「${row.name}」？此操作不可恢复。`, '删除候选人', { type: 'warning', confirmButtonText: '确认删除', confirmButtonClass: 'el-button--danger' })
  try {
    await api.delete(`/api/candidates/${row.candidate_id}`)
    ElMessage.success('候选人已删除')
    fetchCandidates()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '删除失败')
  }
}

const onSelectionChange = rows => { selectedIds.value = rows.map(r => r.candidate_id) }

// 批量安排面试官
const pendingCandidates = ref([])  // 待筛选的候选人列表

async function showBatchInterview() {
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
      openInterviewDialog()
    } catch {
      // 用户取消
    }
  } else {
    // 没有待筛选的，直接打开面试官对话框
    openInterviewDialog()
  }
}

async function approvePendingCandidates() {
  // 批量将待筛选的候选人改为通过
  const promises = pendingCandidates.value.map(c =>
    api.put(`/api/candidates/${c.candidate_id}/positions/${pid}`, {
      status: 'approved',
      interviewer_round1: c.interviewer_round1,
      interviewer_round2: c.interviewer_round2,
      interviewer_round3: c.interviewer_round3,
    })
  )
  await Promise.all(promises)
  ElMessage.success(`已将 ${pendingCandidates.value.length} 位候选人状态改为"通过"`)
  fetchCandidates()
}

function openInterviewDialog() {
  batchInt.r1 = ''
  batchInt.r2 = ''
  batchInt.r3 = ''
  batchIntDialog.value = true
}

async function doBatchInterview() {
  if (!batchInt.r1 && !batchInt.r2 && !batchInt.r3) {
    ElMessage.warning('请至少填写一位面试官')
    return
  }
  try {
    // 批量更新每个候选人的面试官
    const promises = selectedIds.value.map(cid => {
      const row = candidates.value.find(c => c.candidate_id === cid)
      if (!row) return null
      return api.put(`/api/candidates/${cid}/positions/${pid}`, {
        status: row.status,
        interviewer_round1: batchInt.r1 || row.interviewer_round1,
        interviewer_round2: batchInt.r2 || row.interviewer_round2,
        interviewer_round3: batchInt.r3 || row.interviewer_round3,
      })
    }).filter(Boolean)
    await Promise.all(promises)
    ElMessage.success(`已为 ${selectedIds.value.length} 位候选人设置面试官`)
    batchIntDialog.value = false
    fetchCandidates()
  } catch {}
}

async function handleStatus(row, val) {
  try {
    await api.put(`/api/candidates/${row.candidate_id}/positions/${pid}`, {
      status: val, interviewer_round1: row.interviewer_round1,
      interviewer_round2: row.interviewer_round2, interviewer_round3: row.interviewer_round3,
    })
    ElMessage.success('状态已更新')
    fetchCandidates()
  } catch { fetchCandidates() }
}

async function handleReset(row) {
  // 如果面试进度不是"待跟进面试"，禁止重置
  if (row.interview_status && row.interview_status !== '待跟进面试') {
    ElMessage.warning('该候选人已进入面试流程，如需修改面试信息请联系HR')
    return
  }

  // 面试进度为"待跟进面试"时，弹出确认提示
  try {
    await ElMessageBox.confirm(
      '重置后该候选人将回到"待筛选"状态，可以重新安排面试官。',
      '确认重置',
      { confirmButtonText: '确定重置', cancelButtonText: '取消', type: 'warning' }
    )
    await api.put(`/api/candidates/${row.candidate_id}/positions/${pid}`, { status: 'pending' })
    ElMessage.success('已重置为待筛选')
    fetchCandidates()
  } catch { /* 用户取消 */ }
}

async function handleBatchReset() {
  // 检查是否有已进入面试流程的候选人
  const inProgress = selectedIds.value.filter(id => {
    const row = candidates.value.find(c => c.candidate_id === id)
    return row && row.interview_status && row.interview_status !== '待跟进面试'
  })

  if (inProgress.length > 0) {
    ElMessage.warning(`有 ${inProgress.length} 位候选人已进入面试流程，无法重置`)
    return
  }

  try {
    await ElMessageBox.confirm(
      `确定将选中的 ${selectedIds.value.length} 位候选人重置为"待筛选"状态吗？重置后可以重新安排面试官。`,
      '批量重置确认',
      { confirmButtonText: '确定重置', cancelButtonText: '取消', type: 'warning' }
    )
    const promises = selectedIds.value.map(id => {
      return api.put(`/api/candidates/${id}/positions/${pid}`, { status: 'pending' })
    })
    await Promise.all(promises)
    ElMessage.success(`已重置 ${selectedIds.value.length} 位候选人为待筛选`)
    fetchCandidates()
  } catch { /* 用户取消 */ }
}

async function saveInt(row) {
  try {
    await api.put(`/api/candidates/${row.candidate_id}/positions/${pid}`, {
      status: row.status, interviewer_round1: row.interviewer_round1,
      interviewer_round2: row.interviewer_round2, interviewer_round3: row.interviewer_round3,
    })
  } catch {}
}

async function handleBatchDownload() {
  if (!selectedIds.value.length) return
  
  // 单个候选人直接下载原始简历
  if (selectedIds.value.length === 1) {
    const row = candidates.value.find(c => c.candidate_id === selectedIds.value[0])
    if (!row) return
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
    } catch {}
    return
  }
  
  // 多个候选人打包下载
  try {
    const now = new Date()
    const timestamp = `${now.getFullYear()}${String(now.getMonth()+1).padStart(2,'0')}${String(now.getDate()).padStart(2,'0')}${String(now.getHours()).padStart(2,'0')}${String(now.getMinutes()).padStart(2,'0')}`
    const filename = `${positionTitle.value}_${timestamp}.zip`
    const res = await api.post('/api/candidates/batch-download', { candidate_ids: selectedIds.value }, { responseType: 'blob' })
    const url = URL.createObjectURL(res.data)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    a.click()
    URL.revokeObjectURL(url)
  } catch { /* 全局拦截器已提示 */ }
}

async function handleExport() {
  // 检查是否有通过状态但未填写一面面试官的候选人
  const approvedWithoutInt = candidates.value.filter(c => c.status === 'approved' && !c.interviewer_round1)

  if (approvedWithoutInt.length > 0) {
    const names = approvedWithoutInt.map(c => c.name).join('、')
    try {
      await ElMessageBox.confirm(
        `以下候选人未安排一面面试官：\n${names}\n\n是否现在批量安排？`,
        '面试官未安排提醒',
        {
          confirmButtonText: '批量安排',
          cancelButtonText: '稍后',
          type: 'warning',
        }
      )
      // 用户选择批量安排：选中这些候选人并打开批量安排弹窗
      selectedIds.value = approvedWithoutInt.map(c => c.candidate_id)
      showBatchInterview()
    } catch {
      // 用户选择稍后，不做任何操作
    }
    return
  }

  // 所有通过状态的候选人都已安排面试官，更新状态为"已发送HR"
  try {
    // 批量更新状态
    const approvedCandidates = candidates.value.filter(c => c.status === 'approved')
    const promises = approvedCandidates.map(c => {
      return api.put(`/api/candidates/${c.candidate_id}/positions/${pid}`, {
        status: 'exported',
        interviewer_round1: c.interviewer_round1,
        interviewer_round2: c.interviewer_round2,
        interviewer_round3: c.interviewer_round3,
      })
    })
    await Promise.all(promises)
    ElMessage.success(`已发送 ${approvedCandidates.length} 位候选人至HR`)
    fetchCandidates()
  } catch {}
}

// 自动刷新：存在未打分候选人时每15秒刷新
let autoRefreshTimer = null
function startAutoRefresh() {
  stopAutoRefresh()
  autoRefreshTimer = setInterval(() => {
    const hasScoring = candidates.value.some(c => !c.scored_at)
    if (hasScoring) {
      fetchCandidates()
    } else {
      stopAutoRefresh()
    }
  }, 15000)
}
function stopAutoRefresh() {
  if (autoRefreshTimer) { clearInterval(autoRefreshTimer); autoRefreshTimer = null }
}

onMounted(() => { fetchPosition(); fetchCandidates().then(startAutoRefresh) })
onBeforeUnmount(stopAutoRefresh)

// ── 候选人流转 ──
const transferDialog = ref(false)
const transferMode = ref('position')
const transferTargetPid = ref(null)
const transferTargetMgrId = ref(null)
const transferRemark = ref('')
const transferLoading = ref(false)
const transferCandidates = ref([])
const transferPositionOptions = ref([])
const transferManagerOptions = ref([])

const canTransferSelected = computed(() => {
  if (!candidates.value.length) return false
  const selected = candidates.value.filter(c => selectedIds.value.includes(c.candidate_id))
  return selected.some(c => c.status === 'pending' || c.status === 'rejected')
})

function openTransferDialogSingle(row) {
  transferCandidates.value = [row]
  _openTransferDialog()
}

function openTransferDialog() {
  const selected = candidates.value.filter(c => selectedIds.value.includes(c.candidate_id))
  const transferable = selected.filter(c => c.status === 'pending' || c.status === 'rejected')
  if (!transferable.length) {
    ElMessage.warning('选中的候选人中没有可流转的（仅待筛选/已淘汰可流转）')
    return
  }
  transferCandidates.value = transferable
  _openTransferDialog()
}

async function _openTransferDialog() {
  transferMode.value = 'position'
  transferTargetPid.value = null
  transferTargetMgrId.value = null
  transferRemark.value = ''
  transferDialog.value = true

  // 加载同团队岗位
  try {
    const res = await api.get('/api/positions', { params: { status: 'active' } })
    const currentTeamId = positionInfo.value?.team_id
    transferPositionOptions.value = res.data.filter(p => p.id != pid && p.team_id === currentTeamId)
  } catch {}

  // 加载经理列表
  if (authStore.isManager || authStore.isAdmin) {
    try {
      const res = await api.get('/api/auth/users', { params: { include_managers: true }, _skipErrorToast: true })
      transferManagerOptions.value = res.data.filter(u => u.role === 'manager' && u.id !== currentUserId.value)
    } catch {}
  }
}

async function doTransfer() {
  if (transferMode.value === 'position' && !transferTargetPid.value) {
    ElMessage.warning('请选择目标岗位')
    return
  }
  if (transferMode.value === 'manager' && !transferTargetMgrId.value) {
    ElMessage.warning('请选择目标经理')
    return
  }

  transferLoading.value = true
  try {
    const results = []
    for (const c of transferCandidates.value) {
      if (transferMode.value === 'position') {
        await api.post(`/api/candidates/${c.candidate_id}/transfer`, {
          target_position_id: transferTargetPid.value,
          remark: transferRemark.value,
        })
      } else {
        await api.post(`/api/candidates/${c.candidate_id}/transfer-to-manager`, {
          target_manager_id: transferTargetMgrId.value,
          remark: transferRemark.value,
        })
      }
      results.push(c.name)
    }
    ElMessage.success(`已流转 ${results.length} 位候选人`)
    transferDialog.value = false
    fetchCandidates()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '流转失败')
  } finally {
    transferLoading.value = false
  }
}
</script>

<style scoped>
.pagination-bar { display: flex; justify-content: center; padding: 16px 0; }
.page-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; }
.header-left { display: flex; align-items: center; gap: 12px; }
.back-btn { color: var(--text-secondary) !important; font-size: 20px; }
.page-title { font-size: 22px; font-weight: 700; color: var(--text-primary); }
.page-desc { color: var(--text-secondary); font-size: 13px; }
.header-actions { display: flex; gap: 8px; }

/* 待导出提示条 */
.export-reminder {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 16px;
  background: linear-gradient(135deg, #fef3c7 0%, #fde68a 100%);
  border: 1px solid #f59e0b;
  border-radius: 8px;
  padding: 12px 20px;
  margin-bottom: 20px;
}
.reminder-text {
  font-size: 14px;
  color: #92400e;
}
.reminder-text b {
  color: #dc2626;
  font-size: 16px;
}

.batch-int-tip {
  font-size: 14px;
  color: #6b7280;
}
.batch-int-tip b {
  color: #2563eb;
}
.transfer-tip { font-size: 14px; color: #6b7280; }
.transfer-tip b { color: #2563eb; }

.filter-bar { margin-bottom: 20px; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; }
.filter-bar .cnt { margin-left: 4px; font-size: 12px; opacity: 0.7; }
.filter-right { display: flex; align-items: center; gap: 8px; }
.unviewed-cb { margin-right: 0; white-space: nowrap; }
.candidate-no { font-family: var(--el-font-family-monospace, monospace); font-size: 13px; color: var(--text-regular, #606266); }
.drawer-no { font-family: var(--el-font-family-monospace, monospace); }
.action-bar { display: flex; gap: 8px; margin-bottom: 12px; }
.table-wrapper {
  background: var(--bg-card);
  border-radius: var(--radius-md);
  border: 1px solid var(--border-color);
  overflow: hidden;
  box-shadow: var(--shadow-sm);
}
.muted { color: var(--text-muted); font-size: 13px; }
.name-cell { display: flex; flex-direction: column; align-items: center; gap: 2px; }
.name-row { display: flex; align-items: center; gap: 4px; }
.name-more { font-size: 14px; color: var(--text-muted); cursor: pointer; opacity: 0; transition: opacity 0.2s; margin-left: 4px; }
.name-more:hover { color: var(--accent-primary); }
.city-tag {
  background: #f0f9ff;
  color: #0369a1;
  border: none;
  font-size: 10px;
  padding: 0 4px;
  height: 16px;
  line-height: 16px;
}
.viewed-tag { transform: scale(0.85); }

/* 建议文字 */
.sug { font-size: 13px; font-weight: 600; }
.sug.sr { color: #16a34a; }
.sug.r { color: #2563eb; }
.sug.c { color: #d97706; }
.sug.nr { color: var(--text-muted); }

/* 学历列 */
.edu-list { display: flex; flex-direction: column; gap: 6px; }
.edu-row { display: flex; flex-direction: column; gap: 1px; }
.edu-line1 { display: flex; align-items: center; gap: 6px; line-height: 1.5; }
.edu-line2 { font-size: 12px; color: var(--text-secondary); padding-left: 2px; line-height: 1.4; }
.edu-degree {
  display: inline-block;
  font-size: 11px;
  font-weight: 600;
  padding: 0 6px;
  border-radius: 3px;
  background: #eff6ff;
  color: #2563eb;
  white-space: nowrap;
  line-height: 18px;
}
.edu-school { font-size: 13px; font-weight: 500; color: var(--text-primary); }

/* 学校层次标注 */
.tier-tag {
  display: inline-block;
  font-size: 10px;
  font-weight: 700;
  padding: 0 5px;
  border-radius: 3px;
  line-height: 16px;
  white-space: nowrap;
}
.tier-tag.top {
  background: #fef2f2;
  color: #dc2626;
}
.tier-tag.s985 {
  background: #fffbeb;
  color: #d97706;
}
.tier-tag.s211 {
  background: #eff6ff;
  color: #2563eb;
}

/* 面试官 — 三列并排 */
.int-grid {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: 6px;
}
.int-item { display: flex; flex-direction: column; gap: 2px; }
.int-label { font-size: 11px; color: var(--text-muted); }

/* 已发送HR状态单元格 */
.exported-cell { display: flex; flex-direction: column; align-items: center; gap: 2px; }
.hr-remark-tag { max-width: 100px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

/* 解析中提示 */
.scoring-tag { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; color: var(--accent-primary); }
.spin { animation: spin 1.2s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

.empty-state { text-align: center; padding: 80px 0; color: var(--text-muted); }
.empty-state p { margin-top: 12px; font-size: 14px; }
</style>

<style>
/* 状态选择框 — 非scoped以穿透Element Plus组件 */
.status-sel .el-select {
  --el-select-input-focus-border-color: transparent !important;
}
.status-sel .el-input__wrapper {
  border-radius: 16px !important;
  padding: 0 4px 0 8px !important;
  height: 28px !important;
  line-height: 28px !important;
}
.status-sel .el-input__inner {
  font-size: 12px !important;
  font-weight: 600 !important;
  text-align: center !important;
  height: 28px !important;
  line-height: 28px !important;
}
.status-sel .el-select__suffix,
.status-sel .el-select__caret {
  color: inherit !important;
  font-size: 12px !important;
}

/* 待筛选 — 蓝 */
.status-sel.st-pending .el-input__wrapper {
  background: #dbeafe !important;
  box-shadow: none !important;
}
.status-sel.st-pending .el-input__inner,
.status-sel.st-pending .el-icon {
  color: #1d4ed8 !important;
}

/* 通过 — 绿 */
.status-sel.st-approved .el-input__wrapper {
  background: #dcfce7 !important;
  box-shadow: none !important;
}
.status-sel.st-approved .el-input__inner,
.status-sel.st-approved .el-icon {
  color: #15803d !important;
}

/* 淘汰 — 红 */
.status-sel.st-rejected .el-input__wrapper {
  background: #fee2e2 !important;
  box-shadow: none !important;
}
.status-sel.st-rejected .el-input__inner,
.status-sel.st-rejected .el-icon {
  color: #b91c1c !important;
}

/* 姓名列操作菜单图标 — 悬停时显示 */
.el-table__row:hover .name-more {
  opacity: 1;
}


</style>

<style>
/* 抽屉详情样式（不能 scoped，因为 el-drawer 渲染在 body 层） */
.drawer-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
}
.drawer-title {
  font-size: 18px;
  font-weight: 700;
}
.drawer-layout {
  display: grid;
  grid-template-columns: 400px 1fr;
  gap: 20px;
  align-items: start;
}
@media (max-width: 900px) {
  .drawer-layout { grid-template-columns: 1fr; }
}
.drawer-resume {
  position: sticky;
  top: 0;
}
.drawer-info {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.drawer-card {
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 20px;
}
.drawer-info .profile-header { display: flex; align-items: center; gap: 16px; }
.drawer-info .avatar {
  width: 52px; height: 52px;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  border-radius: 14px;
  display: flex; align-items: center; justify-content: center;
  font-size: 22px; font-weight: 700; color: #fff;
}
.drawer-info .name { font-size: 20px; font-weight: 700; margin: 0; }
.drawer-info .sec-title { display: flex; align-items: center; gap: 8px; font-size: 15px; font-weight: 600; margin-bottom: 16px; }
.drawer-info .score-row { display: flex; align-items: center; gap: 12px; margin-bottom: 6px; }
.drawer-info .score-label { font-size: 13px; color: #6b7280; min-width: 72px; }
.drawer-info .reason { color: #6b7280; font-size: 12px; line-height: 1.6; margin-bottom: 12px; padding-left: 84px; }
.drawer-info .info-grid { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; margin-top: 12px; padding-top: 12px; border-top: 1px solid #e5e7eb; }
.drawer-info .info-item { display: flex; flex-direction: column; gap: 6px; }
.drawer-info .info-label { font-size: 12px; color: #9ca3af; }
.drawer-info .sug-text { font-size: 14px; font-weight: 600; color: #3b82f6; }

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

.drawer-info .edu-item { display: flex; align-items: flex-start; gap: 12px; padding: 10px 0; border-bottom: 1px solid #e5e7eb; }
.drawer-info .edu-item:last-child { border-bottom: none; }
.drawer-info .edu-degree { background: rgba(88,166,255,0.12); color: #3b82f6; padding: 3px 10px; border-radius: 4px; font-size: 12px; font-weight: 600; white-space: nowrap; }
.drawer-info .edu-school { font-size: 14px; font-weight: 600; }
.drawer-info .edu-major { display: block; font-size: 13px; color: #6b7280; margin-top: 2px; }
.drawer-info .work-item { padding: 10px 0; border-bottom: 1px solid #e5e7eb; }
.drawer-info .work-item:last-child { border-bottom: none; }
.drawer-info .work-head { display: flex; gap: 8px; margin-bottom: 4px; }
.drawer-info .work-co { font-weight: 600; font-size: 14px; }
.drawer-info .work-pos { color: #6b7280; font-size: 13px; }
.drawer-info .work-desc { color: #6b7280; font-size: 13px; line-height: 1.5; margin: 0; }
.reason-list { color: #6b7280; font-size: 12px; line-height: 1.8; margin: 0 0 12px 0; padding-left: 100px; list-style: disc; }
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
.resume-content { font-size: 14px; line-height: 1.8; color: #1f2937; }
.resume-content h1, .resume-content h2, .resume-content h3 { margin-top: 16px; margin-bottom: 8px; }
.resume-content p { margin-bottom: 8px; }
.resume-content ul, .resume-content ol { padding-left: 20px; margin-bottom: 8px; }
.resume-content img { display: none; }
.empty-resume { text-align: center; padding: 60px 0; color: #9ca3af; }
.empty-resume p { margin-top: 8px; font-size: 14px; }

/* 抽屉顶部工具栏 */
.drawer-toolbar {
  background: #f9fafb;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 16px;
}
.nav-buttons {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 16px;
  margin-bottom: 12px;
}
.nav-index {
  font-size: 13px;
  color: #6b7280;
  min-width: 60px;
  text-align: center;
}
.status-section {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
}
.status-radio .el-radio-button__inner {
  padding: 8px 20px;
}
.status-radio .el-radio-button__original-radio:checked + .el-radio-button__inner {
  box-shadow: none;
}
.interview-inputs {
  display: flex;
  gap: 12px;
  width: 100%;
  max-width: 400px;
}
.drawer-toolbar .int-item { flex: 1; display: flex; flex-direction: column; gap: 4px; }
.drawer-toolbar .int-label { font-size: 11px; color: #6b7280; text-align: center; }

/* HR 抽屉控件 */
.hr-drawer-controls {
  display: flex;
  gap: 16px;
  align-items: flex-end;
  width: 100%;
}
.hr-control-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.hr-ctrl-label {
  font-size: 12px;
  color: #6b7280;
}
.hr-interviewer-info {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid #e5e7eb;
}
.hr-int-tags {
  display: flex;
  gap: 8px;
}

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

/* 跨岗位重复警告 */
.cross-match-alert { margin-bottom: 12px; }
.cross-match-item { font-size: 12px; margin-top: 4px; }
.cross-match-score { margin-left: 8px; color: #6b7280; }
</style>
