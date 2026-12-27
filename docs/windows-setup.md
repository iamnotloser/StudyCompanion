# 在另一台 Windows 电脑继续开发

本指南针对当前单机开发预览，不是正式部署说明。Git 同步源代码，数据库、模型密钥、桌面资产和聊天记录不会随 Git 同步。

## 1. 准备环境

- 安装 Git、Python 3.12、Node.js（本机已验证 Node 22）和 Docker Desktop。
- 安装 Rust 的 MSVC 工具链、Visual Studio C++ Build Tools（“使用 C++ 的桌面开发”，包含 Windows SDK），并确保 Microsoft Edge WebView2 Runtime 可用。参考 [Tauri 官方 Windows 环境说明](https://v2.tauri.app/start/prerequisites/)。
- 启动 Docker Desktop。数据库仅绑定本机地址，开发接口没有账号认证，不要把服务开放到网络。
- 不要复制另一台电脑的 `.venv`、`node_modules`、`.dev-tools` 或数据库文件；在新电脑重新安装依赖。

## 2. 获取代码与准备本机设置

克隆 GitHub 仓库并进入项目根目录。SSH 身份验证需要在新电脑单独配置；不要复制其他电脑的私钥。

```powershell
git clone git@github.com:iamnotloser/StudyCompanion.git
cd StudyCompanion
Copy-Item .env.example .env
```

如果已有 `.env`，不要覆盖。默认是模拟模型且不启用存储；在本机 `.env` 单独填写需要的模型地址、模型名与 API Key，密钥不要提交仓库或发送到聊天。云模型、向量服务和 LangSmith 会将相应文本发送给配置的服务商；只使用虚构数据测试。

## 3. 启动本机数据库

在项目根目录执行：

```powershell
docker compose -p study-companion -f infra/compose.yaml up -d
docker compose -p study-companion -f infra/compose.yaml ps
```

数据库默认只监听本机 15433 端口。如果该端口被占用，可先设置 `$env:STUDY_POSTGRES_PORT = "其他可用端口"` 再启动，并相应修改 `.env` 的数据库地址。要在界面确认并保存计划，设置 `DEV_STORAGE_ENABLED=true`。数据库存放在该电脑的 Docker 数据卷中。

## 4. 安装并启动后端

打开一个 PowerShell，在项目根目录执行：

```powershell
cd apps/server
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 19001
```

保留此窗口运行。修改 `.env` 后须重启后端。

## 5. 启动桌面开发窗口

### 本机一键启动

本机已安装 Docker Desktop、Python/Node 依赖并编译过桌面窗口时，先启动 Docker Desktop，再双击项目根目录的 `启动学习小伙伴.cmd`。脚本会检查端口、启动数据库和本地服务，然后打开桌面开发窗口；如果有问题，窗口会显示具体提示。也可以在项目根目录运行 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-preview.ps1`。

这仍是开发预览，依赖本项目的 `.venv`、`node_modules`、桌面调试程序及 Docker 数据库；不是可直接分发的安装包。服务日志保存在未加入 Git 的 `.dev-tools/runtime`，其中可能含运行信息，不要直接公开分享。

### 手动启动

打开第二个 PowerShell，在项目根目录执行：

```powershell
cd apps/desktop
npm ci
npm run tauri dev
```

首次编译可能需要几分钟。也可用 `npm run dev`，在浏览器访问 http://127.0.0.1:19000/。开发窗口依赖本地后端与前端进程，它不是独立安装包。

## 6. 常见问题

- `cargo` 未找到：确认 Rust 已安装并重新打开终端；如果 Rust 安装在自定义目录，需要把该目录的 Cargo `bin` 加入当前 PATH。
- 编译提示 `link.exe` 或 Windows SDK 缺失：在 Visual Studio Installer 中检查 C++ 桌面开发工作负载及 SDK 是否安装完成。
- 本机端口不可用：检查端口占用及 Windows 排除范围；前后端端口更改时需同步调整项目配置和启动命令。
- 计划无法保存：确认 Docker 数据库健康、本地 `.env` 已启用开发存储、数据库地址正确，并重启后端。
- 模型调用失败：检查本机密钥、服务地址、模型名、账户额度和网络；不要把密钥或含密钥的日志发给他人。

数据库迁移、跨设备用户数据同步、正式账号和安装包尚未实现。可选真实向量和 LangSmith 验证步骤见根目录 README。
