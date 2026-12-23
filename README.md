# 养成系 AI 学习助理 — M0

M0 提供 Windows 桌面工程骨架、FastAPI 健康检查，以及无密钥即可运行的 LangGraph 规划测试。**真实模型调用、PostgreSQL 和应用内 Mem0 尚未接入**；LangSmith 需要用户自行配置并验证。不要输入真实用户隐私数据。

## 换电脑继续

通过私有 Git 仓库同步源代码（仓库需要你自行创建并授权），另一台电脑克隆后按下方步骤安装依赖。Git 不会自动同步聊天、数据库、模型资产或 `.env`；勿提交密钥。可复制 `.env.example` 到项目根目录的 `.env`，按需配置 LangSmith；保持默认值则不会开启追踪。真实模型和数据库配置暂未接入。

## 后端（Windows PowerShell）

```powershell
cd apps/server
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

运行 `python -m unittest -v` 可执行后端测试；其中 Mem0 测试使用临时 Qdrant 数据、模拟向量和虚构用户，禁用遥测，不检验真实语义效果。

浏览 http://127.0.0.1:8000/docs 可调用 `GET /health` 和 `POST /api/dev/plan`。测试仅使用虚构的任务；此阶段不提供真实用户认证，也不要对公网开放。

## 前端

安装 Node.js 和 Rust、Windows 构建工具后：

```powershell
cd apps/desktop
npm ci
npm run tauri dev
```

也可运行 `npm run dev` 在浏览器查看界面；桌面打包还需安装 Tauri 官方文档要求的 Windows 依赖。前端默认连接本机 8000 端口。

## 已验证的范围

- 后端模拟工作流和输入验证测试通过；本机 HTTP 健康检查和草案接口可用。
- React 前端已通过 TypeScript 和 Vite 构建。
- Tauri 桌面窗口、真实模型、Mem0、PostgreSQL 和 LangSmith 追踪尚未完成端到端验证。

## 后续 M0 待完成

- 安装并验证 Rust、Windows 构建依赖和 Docker。
- 安装 Docker 后可用 `docker compose -f infra/compose.yaml up -d` 启动仅供本机开发的 PostgreSQL + pgvector；尚未在本机验证。进一步将业务数据和 Mem0 接入该数据库，明确模型、向量化服务与存储各自的数据流。
- 增加真实模型适配，配置 LangSmith 并用虚构数据验证追踪。
- 将开发环境与密钥保存在本地；跨设备数据同步需另行设计。
