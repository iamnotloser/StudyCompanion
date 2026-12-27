# 养成系 AI 学习助理 — M0

项目提供 Windows 桌面工程骨架、FastAPI 和 LangGraph 规划测试。默认配置不使用云服务或存储；开启本地存储后，用户可以确认草案并保存。真实模型、向量服务和 LangSmith 已用虚构任务验证。当前为开发预览，不要输入真实用户隐私数据。

## 对话式学习与专注

在预览界面直接用文字描述学习任务、空闲时间和作息。大模型会追问缺失的信息并提出单日计划；本机会检查时间冲突和时长，用户确认后才保存计划。用户可选择同时记住作息，也可以继续对话修改；放不下的任务会单独列出。已保存计划可带回对话重新调整，新计划与旧计划分别保留。

从已保存计划选择任务，可以开始专注计时；用户可自行确认完成、延长或结束。完成任务后，预设小伙伴会逐步获得围巾和花，状态保存在本机。当前按本机时间生成单日计划，暂不支持跨天时段、自动拆分任务、外部日历或自动调整后续计划。原先保存的草案仍可查看。云模式会将当前对话和已保存作息发送给配置的模型服务商；启用追踪时也可能发送至 LangSmith。

配置记忆服务后，只有用户主动点击消息下的“记住这整条消息”才会保存该消息并发送给向量服务；“使用已保存记忆”默认关闭，打开后新消息会发送给向量服务检索，相关记忆会提供给模型。界面支持查看和删除检索记录，但本机 Mem0 操作历史可能仍保留原文。

这仍是单机开发预览：支持点击录音和语音回复，已有桌面悬浮窗和可选监督原型；对话刷新后不会保留，计时到期仅在打开的窗口中提示；真实用户授权、多设备数据同步和安装包尚未实现。

## 换电脑继续

通过 Git 仓库同步源代码，另一台电脑克隆后按下方步骤安装依赖。Git 不会自动同步聊天、数据库、模型资产、密钥或 `.env`；勿提交密钥。可复制 `.env.example` 到项目根目录的 `.env`，保持默认值不会开启云服务、存储或追踪。本机数据库保存在 Docker 数据卷，跨设备数据同步尚未实现。

详细的另一台电脑环境配置与排错步骤见 [Windows 换机指南](docs/windows-setup.md)；尚未在另一台电脑实测。

## 可选开发功能

以下接口没有账号认证，仅用于本机虚构数据测试；务必只监听 `127.0.0.1`，不要开放到网络。

- 任务与计划存储：启动数据库，并在根目录的 `.env` 中设置 `DEV_STORAGE_ENABLED=true` 和 `DATABASE_URL`。界面可以确认草案并查看保存的计划；另提供 `GET/POST /api/dev/tasks` 和 `GET/POST /api/dev/plans`。数据保存在本机 PostgreSQL。
- 开发记忆：在任务存储设置之外，设置 `DEV_MEMORY_ENABLED=true`、`OPENAI_API_KEY`、`MEM0_EMBEDDING_MODEL` 和 `MEM0_EMBEDDING_DIMENSIONS`，重启后端后可在界面主动保存、检索或删除记忆。也可使用 `GET/POST /api/dev/memories` 和 `DELETE /api/dev/memories/{id}`。写入及检索文字会发送到所配置的向量模型服务商，向量保存在 PostgreSQL，Mem0 操作历史保存在本机 `.mem0-dev`；接口删除记忆不保证清除历史记录。首次配置后不要随意更改向量维度，否则现有集合可能不兼容。
- 云模型：将 `APP_MODE` 设为 `openai`，填写 `OPENAI_API_KEY`、`OPENAI_MODEL`，按需填写 `OPENAI_BASE_URL`。任务文字会发送给所选服务商，接口需要支持聊天补全及 JSON 对象输出；费用和数据处理由该服务商决定。默认 `mock` 不调用模型。
- LangSmith：可选择设置 `LANGSMITH_TRACING=true`、`LANGSMITH_API_KEY` 和项目名。启用后，任务和模型调用内容可能上传到 LangSmith，只能用虚构数据测试。在 `apps/server` 目录运行 `python -m app.check_tracing`，脚本会用虚构任务调用已配置的模型，并检查远端是否出现工作流节点和模型调用；这会产生模型调用费用。执行后建议把 `LANGSMITH_TRACING` 设回 `false` 并重启后端。

配置或密钥变更后重启后端。密钥只填本机 `.env`，不要发送到聊天或提交仓库。

## 后端（Windows PowerShell）

```powershell
cd apps/server
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 19001
```

运行 `python -m unittest -v` 可执行后端测试；其中 Mem0 测试使用临时 Qdrant 数据、模拟向量和虚构用户，禁用遥测，不检验真实语义效果。

本地 PostgreSQL 启动后，可在 `apps/server` 目录运行以下可选测试，验证 Mem0 与数据库的连接、跨实例读取、用户过滤和删除：

```powershell
$env:STUDY_TEST_POSTGRES = "1"
python -m unittest -v test_mem0_postgres
Remove-Item Env:STUDY_TEST_POSTGRES
```

测试只连接本机开发数据库，使用随机名称的临时表、虚构数据和模拟向量，并在结束时清理该表。如果数据库端口已通过 `STUDY_POSTGRES_PORT` 修改，运行测试时也要设置相同的环境变量。测试不验证真实语义效果或生产环境的访问隔离。

如需重新验证真实向量服务，在本机 `.env` 配置向量模型、维度和服务密钥，并启动数据库后，在 `apps/server` 执行：

```powershell
$env:STUDY_TEST_REAL_EMBEDDINGS = "1"
python -m unittest -v test_mem0_live
Remove-Item Env:STUDY_TEST_REAL_EMBEDDINGS
```

此测试会将虚构英文文本发送给配置的向量服务商并产生少量费用；它使用独立临时表和本地临时历史文件，完成后清理。默认测试不会调用真实向量服务。

浏览 http://127.0.0.1:19001/docs 可调用 `GET /health` 和 `POST /api/dev/plan`。测试仅使用虚构的任务；此阶段不提供真实用户认证，也不要对公网开放。

## 前端

已在本机装好依赖并编译过桌面开发程序后，可以先启动 Docker Desktop，然后双击根目录的 `启动学习小伙伴.cmd`；脚本会启动数据库、后端、前端并打开桌面窗口。详情和故障排查见 [Windows 换机指南](docs/windows-setup.md)。该入口是开发预览，不是正式安装包。

安装 Node.js 和 Rust、Windows 构建工具后：

```powershell
cd apps/desktop
npm ci
npm run tauri dev
```

如果 Rust 安装在本项目的 `.dev-tools` 而没有加入系统 PATH，可在项目根目录先设置当前 PowerShell 会话，再运行上述前端命令：

```powershell
$env:RUSTUP_HOME = Join-Path (Get-Location) '.dev-tools\rustup'
$env:CARGO_HOME = Join-Path (Get-Location) '.dev-tools\cargo'
$env:Path = (Join-Path $env:CARGO_HOME 'bin') + ';' + $env:Path
```

这个目录不包含在 Git 仓库中；其他电脑需要自己安装 Rust 和 Windows 构建工具。

也可运行 `npm run dev` 后访问 http://127.0.0.1:19000 查看界面；桌面打包还需安装 Tauri 官方文档要求的 Windows 依赖。前端默认连接本机 19001 端口。Windows 可能保留部分端口；如果启动时报端口占用或权限错误，检查端口和系统排除范围，再同步修改前端、后端 CORS、Tauri 配置与启动命令。

### 语音对话

点击“开始说话”并允许使用麦克风，说完后点击“结束录音”。录音最长 45 秒，会发送给 AGICTO 的音频模型识别，可能产生费用。识别出的文字可编辑，点击发送后才会进入模型对话。

语音回复默认开启，助手的回复文字会发送到 AGICTO 的 `seed-tts-2.0` 接口，可能产生费用；可在输入框旁关闭。音频播放器可手动播放或重播（某些浏览器可能阻止自动播放）。语音接口使用根目录 `.env` 中的 `OPENAI_API_KEY`，密钥不会发送到前端。请先使用虚构内容测试。

### 桌面悬浮窗与监督原型

桌面开发程序会打开独立的置顶小伙伴窗口，可拖动标题栏；关闭悬浮窗后可通过主窗口的“打开悬浮搭子”找回。正在专注时，悬浮窗显示倒计时并提供完成、延长操作。

学习监督默认关闭，须在悬浮窗展开说明、勾选同意并在专注任务进行时主动开启。开启后大约每分钟截取当前前台窗口，将截图、软件名称、浏览器域名和当前任务发给 AGICTO 模型判断，可能产生费用。连续约五分钟判断为明显偏离时提示；未获取到浏览器地址等情形会跳过。截图不写入项目文件。可以随时暂停；专注结束、窗口隐藏或连接失效后会停止监督。截图完成后再次检查连接和任务；已发出的云端请求无法撤回，可能仍在完成。

自动跳过密码、支付和聊天场景只是尽力而为，无法保证识别所有敏感画面，也可能截到与前台窗口重叠的内容；查看隐私内容前请手动暂停。本功能是开发原型，真实窗口采集、浏览器兼容、AI 判断和提醒效果尚需测试，不要用于真实隐私内容。

## 已验证的范围

- 后端模拟工作流和输入验证测试通过；本机 HTTP 健康检查和草案接口可用。
- React 前端已通过 TypeScript 和 Vite 构建。
- 在新电脑上，前后端 HTTP 测试、前端构建、后端测试、PostgreSQL + pgvector 基础查询及 Mem0 的 PostgreSQL 离线集成测试通过。真实模型已用虚构任务验证，界面的草案确认和本地保存流程也已验证。
- 开发记忆和任务接口已使用本机 PostgreSQL、虚构数据和模拟向量做集成测试；也已使用虚构数据验证真实向量服务的写入、检索、用户过滤和删除。已在本机编译并打开 Tauri 开发窗口，用虚构任务验证模型生成草案。
- 已用虚构任务验证 LangSmith 中可观察到 LangGraph 工作流节点和真实模型调用；不代表真实数据的追踪已启用。

## 后续 M0 待完成

- Rust 已在本机项目的 `.dev-tools` 中安装，微软 C++ 构建工具和 Windows SDK 已安装并用于启动 Tauri 开发窗口。跨电脑需分别安装工具链；安装包打包和另一台电脑的运行仍待验证。
- 可用 `docker compose -p study-companion -f infra/compose.yaml up -d` 启动仅供本机开发的 PostgreSQL + pgvector，默认绑定本机 15433 端口；可用环境变量 `STUDY_POSTGRES_PORT` 调整端口，并同步调整数据库连接配置。进一步将业务数据和 Mem0 接入该数据库，明确模型、向量化服务与存储各自的数据流。
- 继续完善本地开发体验，并在另一台电脑实际验证安装和启动。
- 将开发环境与密钥保存在本地；跨设备数据同步需另行设计。
