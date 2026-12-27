param([switch]$NoWindow)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$serverDir = Join-Path $projectRoot 'apps\server'
$desktopDir = Join-Path $projectRoot 'apps\desktop'
$pythonPath = Join-Path $serverDir '.venv\Scripts\python.exe'
$desktopExe = Join-Path $desktopDir 'src-tauri\target\debug\study-companion.exe'
foreach ($candidate in @('.dev-tools\floating-preview\floating-preview.exe', '.dev-tools\pet-preview\floating-preview-2.exe', '.dev-tools\pet-preview-small\floating-preview-3.exe', '.dev-tools\pet-preview-tiny\floating-preview-4.exe', '.dev-tools\pet-preview-toolbar\floating-preview-5.exe', '.dev-tools\pet-preview-bear\floating-preview-6.exe')) {
    $preview = Join-Path $projectRoot $candidate
    if ((Test-Path -LiteralPath $preview) -and ((-not (Test-Path -LiteralPath $desktopExe)) -or (Get-Item -LiteralPath $preview).LastWriteTimeUtc -gt (Get-Item -LiteralPath $desktopExe).LastWriteTimeUtc)) { $desktopExe = $preview }
}
$composePath = Join-Path $projectRoot 'infra\compose.yaml'
$runtimeDir = Join-Path $projectRoot '.dev-tools\runtime'

function Test-Port([int]$Port) {
    $client = [System.Net.Sockets.TcpClient]::new()
    try { $client.Connect('127.0.0.1', $Port); return $true }
    catch { return $false }
    finally { $client.Dispose() }
}

function Test-Backend {
    try { return (Invoke-RestMethod 'http://127.0.0.1:19001/api/dev/identity' -TimeoutSec 2).service -eq 'study-companion-dev' }
    catch { return $false }
}

function Test-Frontend {
    try {
        $page = Invoke-WebRequest 'http://127.0.0.1:19000/' -UseBasicParsing -TimeoutSec 2
        return $page.Content.Contains('/src/main.tsx') -and $page.Content.Contains('lang="zh-CN"') -and $page.Content.Contains('/@vite/client')
    } catch { return $false }
}

function Wait-Ready([scriptblock]$Check, [int]$Seconds) {
    $deadline = [DateTime]::UtcNow.AddSeconds($Seconds)
    do {
        if (& $Check) { return $true }
        Start-Sleep -Milliseconds 500
    } while ([DateTime]::UtcNow -lt $deadline)
    return $false
}

try {
    if (-not (Test-Path -LiteralPath $pythonPath)) { throw '找不到后端 Python 环境。请按 docs/windows-setup.md 安装后端依赖。' }
    if (-not (Test-Path -LiteralPath (Join-Path $desktopDir 'node_modules\.bin\vite.cmd'))) { throw '找不到前端依赖。请先在 apps/desktop 目录运行 npm ci。' }
    if (-not (Test-Path -LiteralPath (Join-Path $projectRoot '.env'))) { throw '找不到项目根目录的 .env 配置。请参考 docs/windows-setup.md。' }
    if (-not $NoWindow -and -not (Test-Path -LiteralPath $desktopExe)) { throw '找不到桌面开发程序。请先参考 docs/windows-setup.md 编译桌面窗口。' }
    $npm = Get-Command npm.cmd -ErrorAction Stop
    $docker = Get-Command docker -ErrorAction Stop
    if ((Test-Port 19001) -and -not (Test-Backend)) { throw '19001 端口被其他服务占用，请先释放端口。' }
    if ((Test-Port 19000) -and -not (Test-Frontend)) { throw '19000 端口被其他服务占用，请先释放端口。' }
    New-Item -ItemType Directory -Force -Path $runtimeDir | Out-Null
    Write-Host '正在启动本机数据库…'
    & $docker.Source compose -p study-companion -f $composePath up -d
    if ($LASTEXITCODE -ne 0) { throw '数据库启动失败。请确认 Docker Desktop 已启动，再重试。' }
    $databaseReady = Wait-Ready { & $docker.Source compose -p study-companion -f $composePath exec -T postgres pg_isready -U study -d study_companion 2>$null | Out-Null; $LASTEXITCODE -eq 0 } 45
    if (-not $databaseReady) { throw '数据库启动超时。请检查 Docker Desktop 和本机数据库状态。' }
    if (-not (Test-Backend)) {
        Write-Host '正在启动后端…'
        Start-Process -FilePath $pythonPath -ArgumentList '-m','uvicorn','app.main:app','--host','127.0.0.1','--port','19001' -WorkingDirectory $serverDir -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtimeDir 'backend.log') -RedirectStandardError (Join-Path $runtimeDir 'backend-error.log')
        if (-not (Wait-Ready { Test-Backend } 30)) { throw '后端启动失败。请检查 .dev-tools/runtime/backend-error.log。' }
    }
    if (-not (Test-Frontend)) {
        Write-Host '正在启动界面…'
        Start-Process -FilePath $npm.Source -ArgumentList 'run','dev' -WorkingDirectory $desktopDir -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtimeDir 'frontend.log') -RedirectStandardError (Join-Path $runtimeDir 'frontend-error.log')
        if (-not (Wait-Ready { Test-Frontend } 30)) { throw '界面启动失败。请检查 .dev-tools/runtime/frontend-error.log。' }
    }
    try { Invoke-RestMethod 'http://127.0.0.1:19001/api/dev/chat-plans' -TimeoutSec 10 | Out-Null }
    catch { throw '服务已启动，但无法读取本机计划。请检查数据库配置和 .env。' }
    if (-not $NoWindow) { Start-Process -FilePath $desktopExe -WorkingDirectory (Split-Path $desktopExe) }
    Write-Host '学习小伙伴已就绪。'
    exit 0
} catch {
    Write-Host ("启动失败：" + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
