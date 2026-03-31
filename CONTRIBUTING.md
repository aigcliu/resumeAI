# Contributing to ResumeAI

感谢你对 ResumeAI 的贡献！

## 开发环境搭建

### 环境要求

- Python 3.10+
- Node.js 18+
- Git

### 步骤

```bash
# 1. Fork 并克隆项目
git clone https://github.com/aigcliu/resumeai.git
cd resumeai

# 2. 后端环境
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 3. 前端环境
cd ../frontend
npm install

# 4. 配置
cp .env.example .env
# 编辑 .env 填入必要配置

# 5. 启动开发服务
# 终端1 - 后端
cd backend && uvicorn main:app --reload --port 8000

# 终端2 - 前端
cd frontend && npm run dev
```

## 提交规范

### Commit Message 格式

```
<type>: <description>

[optional body]
```

Type 取值：
- `feat`: 新功能
- `fix`: Bug 修复
- `docs`: 文档更新
- `refactor`: 代码重构
- `test`: 测试
- `chore`: 构建/工具变更

### Pull Request

1. 从 `main` 分支创建新分支
2. 确保代码能正常运行
3. 如有新增配置项，同步更新 `.env.example`
4. 提交 PR 并描述改动内容

## 代码规范

- 后端：遵循 PEP 8
- 前端：Vue 3 Composition API + `<script setup>` 语法
- 提交前确保 `pytest` 通过
