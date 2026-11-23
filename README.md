# ResumeAI - 智能简历筛选系统

AI 驱动的简历自动收集、解析、评分与面试管理平台。

支持从邮箱自动拉取简历附件，通过 OCR + LLM 大模型进行智能解析和多维度打分，帮助招聘团队高效筛选候选人。

## 系统截图

> 截图即将更新，欢迎 Star 关注。

## 核心功能

- **邮件自动拉取** -- 从 IMAP 邮箱自动抓取简历附件（PDF/DOCX/DOC/JPG/PNG，含 QQ 邮箱超大附件），也可手动上传
- **AI 简历解析** -- PaddleOCR 提取内容 + LLM 大模型智能评估，支持配置备用模型自动切换（不配置 OCR 也能用，见下方说明）
- **多维度打分** -- 能力评估（学历 + 加分项）+ 岗位匹配度（技术/经历/领域/深度/潜力 5 维度独立评分）
- **两级组织架构** -- 团队 → 方向两级管理，团队经理、方向负责人分级管理岗位与成员（v2.0 新增）
- **岗位管理** -- 创建岗位、设置 JD 和关注点，候选人自动匹配岗位，支持岗位授权给其他用户
- **候选人管理** -- 状态流转（待筛选/通过/淘汰）、批量操作、评论、手动导入简历、删除/改名、批量重新打分
- **候选人流转与查重** -- 同团队转岗位、跨团队转给其他经理；按姓名+学校、手机号/邮箱、简历编号识别重复投递（v2.0 新增）
- **权限体系** -- 管理员 / 经理 / Leader / 成员 四级角色，岗位级授权，HR 权限按团队授予
- **HR 工作台** -- 跨岗位候选人管理、Excel 面试进度导入、批量设置面试官、导出面试安排
- **经理看板 & 面试看板** -- 经理查看团队数据并分配其他团队转来的候选人，Leader 跟踪本方向面试进度（v2.0 新增）
- **数据分析** -- 候选人趋势、分布统计、AI 准确率分析、prompt 版本对比
- **站内通知** -- 基于 SSE 的实时事件推送（新候选人入库、打分完成、重复提醒等）
- **AI 反馈闭环** -- 人工评价 AI 打分准确性（准确/偏高/偏低），按 prompt 版本追踪改进效果

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | Vue 3 + Element Plus + Pinia + Vite |
| 后端 | Python FastAPI + SQLAlchemy + Alembic + APScheduler |
| AI 引擎 | PaddleOCR-VL + OpenAI 兼容协议（支持智谱/DeepSeek/通义千问/Claude/MiniMax 等任意大模型） |
| 数据库 | SQLite（零配置，启动时通过 Alembic 自动迁移） |
| 部署 | Docker Compose / 裸机部署均可 |

## 快速开始

### 最小配置（3 分钟跑通）

只需要两样东西就能启动系统：

1. **一个 LLM API Key** -- 从[智谱开放平台](https://open.bigmodel.cn/)免费申请，或使用 DeepSeek/通义千问/OpenAI 等任意大模型
2. **一个随机字符串** -- 用于 JWT 签名（`openssl rand -hex 32` 生成）

> 不需要配置邮箱、不需要部署 OCR，系统可以通过「手动导入简历」+「内置文本提取」独立工作。

### 方式一：Docker Compose（推荐）

```bash
# 1. 克隆项目
git clone https://github.com/aigcliu/resumeai.git
cd resumeai

# 2. 创建配置文件
cp .env.example .env
# 编辑 .env，填写 JWT_SECRET_KEY 和 LLM_API_KEY

# 3. 启动
docker-compose up -d

# 4. 访问
# 前端: http://localhost
# 后端API: http://localhost:8000/docs
# 默认管理员: admin / admin123（请立即修改密码）
```

### 方式二：裸机部署

#### 环境要求

- Python 3.10+
- Node.js 18+
- SQLite 3

#### 后端

```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 配置环境变量
cp ../.env.example ../.env
# 编辑 ../.env，填写必要配置

# 启动（自动初始化数据库）
uvicorn main:app --host 0.0.0.0 --port 8000
```

#### 前端

```bash
cd frontend
npm install
npm run dev  # 开发模式，默认 https://localhost:8443
```

#### 生产构建

```bash
cd frontend
npm run build  # 产物在 dist/ 目录，可用 Nginx 托管
```

#### HTTPS（可选）

如需 HTTPS，在项目根目录创建 `certs/` 目录，放入 SSL 证书：

```bash
mkdir -p certs
# 生成自签名证书（仅开发用）
openssl req -x509 -newkey rsa:2048 -keyout certs/key.pem -out certs/cert.pem -days 365 -nodes -subj '/CN=localhost'

# 后端启用 SSL
uvicorn main:app --host 0.0.0.0 --port 8000 --ssl-keyfile certs/key.pem --ssl-certfile certs/cert.pem
```

## 配置说明

所有配置通过 `.env` 文件管理，详见 [.env.example](.env.example)。

### 必填配置

| 变量 | 说明 |
|------|------|
| `JWT_SECRET_KEY` | JWT 签名密钥，至少 32 字符（`openssl rand -hex 32` 生成） |
| `LLM_API_KEY` | LLM 大模型 API Key |

### LLM 大模型

系统通过 OpenAI 兼容协议对接各家大模型，只需修改 `LLM_BASE_URL` 和 `LLM_MODEL`：

| 供应商 | LLM_BASE_URL | LLM_MODEL 示例 |
|--------|--------------|----------------|
| 智谱 GLM | `https://open.bigmodel.cn/api/paas/v4` | `glm-4-flash` |
| DeepSeek | `https://api.deepseek.com` | `deepseek-chat` |
| 通义千问 | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` |
| Moonshot | `https://api.moonshot.cn/v1` | `moonshot-v1-8k` |
| MiniMax | `https://api.minimax.chat/v1` | `MiniMax-M2.7` |
| OpenAI | `https://api.openai.com/v1` | `gpt-4o` |
| 本地 Ollama | `http://localhost:11434/v1` | `llama3` |

> 也可以配合 [ONE-API](https://github.com/songquanpeng/one-api) 等中转服务统一管理多个模型。
>
> 设置 `LLM_MODEL_FALLBACKS`（逗号分隔）后，主模型限流、超时或不可用时会依次尝试备用模型。

### OCR 配置（可选）

系统支持两种简历解析方式：

| 方式 | 配置 | 支持格式 | 精度 |
|------|------|----------|------|
| **PaddleOCR-VL**（推荐） | 配置 `PADDLE_OCR_API_URL` 和 `PADDLE_OCR_TOKEN` | PDF/DOCX/DOC/JPG/PNG | 高（支持扫描件和图片简历） |
| **内置文本提取**（默认） | 无需配置，自动启用 | PDF/DOCX | 中（仅支持文字型文档） |

**不配置 OCR 时**，系统自动使用内置的 PyPDF2 / python-docx 提取文本，对纯文字版 PDF 和 DOCX 简历效果良好。只有需要处理**扫描件**或**图片格式简历**时才需要配置 PaddleOCR。

如需启用 PaddleOCR：

1. 访问 [PaddleOCR 官网](https://paddleocr.com/) 注册账号并申请 API Token
2. 在 `.env` 中填写 `PADDLE_OCR_API_URL` 和 `PADDLE_OCR_TOKEN`，可通过 `PADDLE_OCR_MODEL` 指定模型版本（默认 `PaddleOCR-VL-1.6`）

### 邮箱配置（可选）

邮件自动拉取功能需要配置 IMAP 邮箱。**不配置邮箱也能正常使用系统**，通过岗位页面的「导入简历」按钮手动上传即可。

如需启用邮件自动拉取：

1. 在 `.env` 中配置 `IMAP_HOST`、`IMAP_USER`、`IMAP_PASSWORD`
2. QQ 邮箱用户需要先开启 IMAP 服务并生成授权码：
   - 登录 [QQ 邮箱](https://mail.qq.com) → 设置 → 账户 → POP3/IMAP/SMTP/Exchange/CardDAV/CalDAV 服务 → 开启 IMAP/SMTP 服务
   - 按提示生成授权码，将授权码填入 `IMAP_PASSWORD`（不是 QQ 密码）
3. 其他邮箱（Gmail、Outlook 等）修改 `IMAP_HOST` 为对应服务器地址即可
4. 可选：`EMAIL_FETCH_LOOKBACK_DAYS` 控制回溯拉取最近多少天的邮件（默认 30）；`RESUME_INBOX` 设置页面上提示给用户的投递邮箱（默认同 `IMAP_USER`）

### 打分引擎定制

- **学校档次和加分项** -- 编辑 `backend/scoring_engine/school_config.json`
- **打分权重** -- 在 `.env` 中调整 `SCORE_WEIGHT_ABILITY`、`JOB_MATCH_WEIGHT_*` 等
- **优先级阈值** -- 在 `.env` 中调整 `PRIORITY_THRESHOLD_*`

## 项目结构

```
resumeai/
├── backend/
│   ├── main.py                  # FastAPI 入口
│   ├── config.py                # 配置管理（读取 .env）
│   ├── models.py                # SQLAlchemy 数据模型
│   ├── database.py              # 数据库连接
│   ├── auth.py                  # JWT 认证
│   ├── dependencies.py          # 依赖注入
│   ├── init_db.py               # 数据库初始化（默认管理员）
│   ├── batch_score.py           # 批量打分脚本
│   ├── alembic.ini              # Alembic 配置
│   ├── alembic/versions/        # 数据库迁移脚本（启动时自动执行）
│   ├── middleware/
│   │   └── response_wrapper.py  #   统一响应格式 {code, message, data}
│   ├── routers/                 # API 路由
│   │   ├── auth_router.py       #   认证 & 用户管理
│   │   ├── org_router.py        #   组织架构（团队/方向/成员）
│   │   ├── hr_permission_router.py # HR 权限授予/撤销
│   │   ├── position_router.py   #   岗位管理
│   │   ├── candidate_router.py  #   候选人管理 & 流转/查重
│   │   ├── hr_router.py         #   HR 工作台
│   │   ├── export_router.py     #   导出（ZIP/Excel）
│   │   ├── notification_router.py #  站内通知
│   │   └── system_router.py     #   系统管理 & 数据分析
│   ├── scoring_engine/          # AI 打分引擎
│   │   ├── main.py              #   打分入口
│   │   ├── llm_api.py           #   LLM 调用封装（含备用模型切换）
│   │   ├── paddleocr_vl_wrapper.py #  OCR 封装（异步 job 接口）
│   │   └── school_config.json   #   学校档次配置（可自定义）
│   ├── services/                # 业务服务
│   │   ├── email_fetcher.py     #   邮件拉取 & AI 打分触发
│   │   ├── scheduler.py         #   APScheduler 定时任务
│   │   ├── event_bus.py         #   SSE 事件总线
│   │   ├── notification_service.py # 通知发送
│   │   └── position_matcher.py  #   岗位匹配
│   ├── utils/
│   │   ├── city.py              #   城市/姓名/简历编号提取
│   │   ├── contact.py           #   手机号/邮箱提取（查重用）
│   │   └── cache.py             #   TTL 缓存
│   ├── tests/                   # 测试
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── views/               # 页面
│   │   │   ├── LoginView.vue            # 登录
│   │   │   ├── PositionListView.vue     # 岗位管理
│   │   │   ├── CandidateListView.vue    # 候选人列表
│   │   │   ├── CandidateDetailView.vue  # 候选人详情
│   │   │   ├── HrDashboardView.vue      # HR 工作台
│   │   │   ├── AnalyticsView.vue        # 数据分析
│   │   │   ├── AdminDashboardView.vue   # 管理面板
│   │   │   ├── AdminUserView.vue        # 用户管理
│   │   │   ├── OrgManageView.vue        # 组织管理（管理员）
│   │   │   ├── HrPermissionView.vue     # HR 权限管理
│   │   │   ├── ManagerDashboardView.vue # 经理数据看板 & 待分配候选人
│   │   │   ├── ManagerUserView.vue      # 团队管理
│   │   │   └── LeaderInterviewBoardView.vue # Leader 面试看板
│   │   ├── components/          # 通用组件
│   │   │   ├── AppHeader.vue    #   顶部导航栏
│   │   │   └── ScoreBar.vue     #   分数条组件
│   │   ├── stores/auth.js       # Pinia 状态管理
│   │   ├── api/index.js         # Axios API 封装
│   │   ├── router/index.js      # Vue Router
│   │   ├── styles/global.css    # 全局样式
│   │   ├── App.vue
│   │   └── main.js
│   ├── vite.config.js
│   └── package.json
├── .env.example                 # 环境变量模板
├── docker-compose.yml           # Docker 编排
├── Dockerfile.backend           # 后端镜像
├── Dockerfile.frontend          # 前端镜像
├── nginx.conf                   # Nginx 配置
├── backup.sh                    # 数据备份脚本
├── restart_backend.sh           # 后端重启脚本
├── restart_frontend.sh          # 前端重启脚本
├── CONTRIBUTING.md              # 贡献指南
├── SECURITY.md                  # 安全策略
├── USER_GUIDE.md                # 用户指南
├── CHANGELOG.md                 # 版本记录
└── LICENSE                      # MIT License
```

## 角色权限

v2.0 起采用「团队 → 方向」两级组织架构，权限按层级继承：管理员 ⊃ 经理 ⊃ Leader ⊃ 成员。

| 角色 | 管辖范围 | 创建岗位 | 编辑岗位 | 查看/筛选候选人 | 数据分析 | 用户与组织管理 |
|------|------|:---:|:---:|:---:|:---:|:---:|
| 管理员 (admin) | 全部团队 | ✅ | ✅ | 全部 | ✅ 全部 | 团队、经理、所有账号 |
| 经理 (manager) | 本团队 | 本团队下 | 本团队下 | 本团队下 | ✅ 本团队 | 方向、方向负责人、创建 Leader/成员 |
| Leader | 本方向 | 本方向下 | 本方向+被授权的 | 本方向+被授权的 | ❌ | 创建成员 |
| 成员 (member) | 被授权的岗位 | ❌ | ❌ | 被授权的 | ❌ | ❌ |

**HR 权限**：v2.0 不再有独立的 HR 角色。管理员和经理自动拥有管辖范围内的 HR 工作台权限；Leader 和成员可由管理员/经理按团队授予 HR 权限（「HR 权限管理」页面）。从 v1.x 升级时，原 HR 账号会自动转为成员并获得 HR 权限。

## 开发

```bash
# 后端热重载
cd backend && uvicorn main:app --reload --port 8000

# 前端热重载
cd frontend && npm run dev

# 运行测试
cd backend && pytest
```

## License

[MIT](LICENSE)
