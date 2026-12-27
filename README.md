# 养成系 AI 学习助理

学习小伙伴是一个面向 Windows 的 AI 学习陪伴项目。希望用户通过语音或文字说出要做的事，由助手帮助安排时间、陪伴专注，并通过桌面小伙伴提供轻量的提醒和反馈。

**当前阶段：MVP 开发预览。** 项目已有桌面窗口、对话规划、语音和监督原型，但尚未完成真实使用验收，也没有可独立安装的正式版本。新电脑需要自行配置开发环境、数据库和服务密钥。

## 现在可以做什么

| 功能 | 当前实现 | 状态与限制 |
| --- | --- | --- |
| 对话与时间安排 | 通过自然语言描述任务、空闲时间和作息；助手追问缺失信息，提出单日计划，用户确认后保存。 | 默认只安排任务、时间和时长；用户明确要求时才提供学习方法。计划不能跨天，模型判断仍需人工确认。 |
| 专注与养成 | 从已保存的计划开始专注，可完成、延长或结束；完成任务后可获得围巾、花等成长反馈。 | 计时到期只在打开的窗口中提示；后续任务不会自动重排。 |
| 桌面小伙伴 | Tauri 置顶悬浮窗支持拖动、查看任务和倒计时，以及完成、延长、聊天和监督入口。当前使用绿色小熊形象。 | 小熊新版的实际桌面显示与交互仍待完整验证；这是开发窗口，不是独立安装包。 |
| 语音交流 | 点击录音，识别文字后可修改并发送；支持语音回复，也可以使用文字。 | 录音和语音回复使用 AGICTO；真实麦克风、桌面窗口的识别质量和播放体验仍需验收。 |
| 学习监督 | 用户主动同意后，在专注期间定期分析前台窗口；支持暂停，持续明显偏离任务时显示提醒。 | 原型尚未验证真实窗口采集、浏览器兼容性和提醒准确率；目前为文字提醒，没有语音提醒。 |
| 记忆 | 配置后可主动保存对话消息、查看和删除记忆，并可选择在对话中检索。 | 默认不使用记忆；悬浮窗当前对话不使用记忆，刷新后对话不保留。 |

## 学习监督如何工作

监督默认关闭。开始专注任务后，需在悬浮窗阅读说明并主动开启；暂停、专注结束、窗口隐藏或连接失效时会停止。开启期间，程序大约每分钟采集当前前台窗口，将**截图、软件名称、网页域名和当前任务**发送至 AGICTO 模型判断。连续约五分钟被判断为明显偏离时，界面会提示回到学习任务。暂停前已发出的请求可能仍在完成。

程序会尽力跳过密码、支付、部分聊天场景和无法获取域名的浏览器页面，但不能保证识别所有敏感内容，也可能截到遮挡前台窗口的画面。截图不会写入项目文件；查看隐私内容前应手动暂停。此功能仍是原型，尚不适合用于真实隐私内容。

## 项目结构

```text
apps/desktop/     React + TypeScript + Vite，Tauri Windows 桌面窗口
apps/server/      FastAPI、LangGraph 对话规划、语音与监督服务
infra/            本机 PostgreSQL + pgvector 的 Docker Compose 配置
docs/             Windows 环境说明与 MVP 排期
scripts/          开发预览启动脚本
```

## 在 Windows 上运行开发预览

需要 Git、Python 3.12、Node.js（本机使用 Node 22）、Docker Desktop、Rust MSVC 工具链、Visual Studio C++ Build Tools、Windows SDK 和 WebView2 Runtime。完整步骤与排错见 [Windows 换机指南](docs/windows-setup.md)。以下命令在 PowerShell 中运行。

1. 克隆仓库，进入项目目录，并准备本地配置：

   ```powershell
   git clone git@github.com:iamnotloser/StudyCompanion.git
   cd StudyCompanion
   Copy-Item .env.example .env
   ```

   如果已有 `.env`，不要覆盖。默认配置使用模拟模型并关闭存储和追踪。要使用真实对话模型，在 `.env` 中设置 `APP_MODE=openai`，并填写兼容接口的 `OPENAI_BASE_URL`、`OPENAI_MODEL` 和 `OPENAI_API_KEY`。语音与监督目前固定调用 AGICTO，并使用 `OPENAI_API_KEY`；请只在本机填写相应服务的密钥。

2. 启动 Docker Desktop，在项目根目录启动数据库。需要保存计划时，在 `.env` 中设置 `DEV_STORAGE_ENABLED=true`，并确认 `DATABASE_URL` 与数据库端口一致：

   ```powershell
   docker compose -p study-companion -f infra/compose.yaml up -d
   ```

   开发数据库默认只监听本机 `15433` 端口。修改 `.env` 后需要重启后端。

3. 安装并启动后端：

   ```powershell
   cd apps/server
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 19001
   ```

4. 保持后端运行，在另一个 PowerShell 中安装前端依赖并启动桌面开发窗口：

   ```powershell
   cd apps/desktop
   npm ci
   npm run tauri dev
   ```

   也可以运行 `npm run dev`，通过浏览器访问 `http://127.0.0.1:19000/`。浏览器预览不能替代悬浮桌面窗口的实际验证。

本机已经安装依赖并编译桌面程序后，启动 Docker Desktop，再双击项目根目录的 `启动学习小伙伴.cmd`，可尝试一键启动开发预览。脚本依赖本机编译产物与开发环境，并非正式安装包；重启电脑后的完整启动流程仍待验证。

## 数据与服务

- 计划等开发数据保存在本机 PostgreSQL 的 Docker 数据卷中，不会通过 Git 同步。跨设备数据同步尚未实现。
- 云模型会接收对话内容；语音识别会发送录音，语音合成会发送回复文本。监督开启时发送的数据见上文，使用云服务可能产生费用。
- 可选记忆使用 Mem0 和向量服务：主动保存或检索时会发送相关文字，向量保存在 PostgreSQL，本机 `.mem0-dev` 中可能留有操作历史。删除记忆不保证清除历史记录。
- 可选 LangSmith 追踪会发送工作流及模型调用信息。启用需在 `.env` 中配置 `LANGSMITH_TRACING`、`LANGSMITH_API_KEY` 和项目名；开发验证请使用虚构数据。
- `.env`、密钥、本机数据库和依赖不应提交到 Git。开发接口没有账号认证，仅供本机使用，不要开放到公网。

## 测试与已知情况

在 `apps/server` 中运行 `python -m unittest -v` 执行后端测试；在 `apps/desktop` 中运行 `npm run build` 检查 TypeScript 并构建前端。可选 PostgreSQL / Mem0 集成测试及新电脑配置见 [Windows 换机指南](docs/windows-setup.md)。

此前已完成前端构建、桌面程序编译、模型与向量服务的虚构数据验证；监督相关测试使用模拟数据。这些结果不代表真实桌面视觉、语音识别或监督体验已经完成验收。

## 接下来

1. 验证新版小熊悬浮窗的尺寸、拖动、按钮和完成后的快捷语音入口。
2. 用真实麦克风检查识别准确率、文字确认和语音回复，修复桌面端问题。
3. 在授权的非敏感测试场景中验证监督的采集、暂停、识别与提醒。
4. 完善对话、计划与专注闭环，并检查重启后的启动和数据保留。
5. 评估独立安装包、本机存储和跨设备同步方案。

更详细的目标和历史排期见 [MVP 排期草案](docs/mvp-roadmap.md)。
