# 一键启动：演示应用(8000) + Prometheus(9090) + Grafana(3000)
# 原生 Windows 路线，不依赖 Docker。
#
# 用法：
#   $env:GRAFANA_ADMIN_PASSWORD = "你的实验密码"   # 必填，禁止把密码写进文件
#   .\scripts\start_stack.ps1
#
# 可选环境变量：
#   PROMETHEUS_HOME   Prometheus 解压目录，默认 tools\prometheus-3.16.0.windows-amd64
#   GRAFANA_HOME      Grafana 解压目录，默认 tools\grafana-13.2.1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$runDir = Join-Path $root ".run"
New-Item -ItemType Directory -Force -Path $runDir | Out-Null

$promHome = if ($env:PROMETHEUS_HOME) { $env:PROMETHEUS_HOME } else { Join-Path $root "tools\prometheus-3.16.0.windows-amd64" }
$grafHome = if ($env:GRAFANA_HOME) { $env:GRAFANA_HOME } else { Join-Path $root "tools\grafana-13.2.1" }
$python = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) { throw "找不到虚拟环境：$python（先执行 python -m venv .venv 并安装依赖）" }
if (-not (Test-Path (Join-Path $promHome "prometheus.exe"))) { throw "找不到 Prometheus：$promHome" }
if (-not (Test-Path (Join-Path $grafHome "bin\grafana.exe"))) { throw "找不到 Grafana：$grafHome" }
if (-not $env:GRAFANA_ADMIN_PASSWORD) { throw "未设置 GRAFANA_ADMIN_PASSWORD，请先注入实验密码" }

function Test-PortListening([int]$port) {
    return [bool](Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
}

foreach ($p in 8000, 9090, 3000) {
    if (Test-PortListening $p) { throw "端口 $p 已被占用，请先执行 .\scripts\stop_stack.ps1 或检查占用进程" }
}

# 1) 演示应用：单 worker，避免多进程指标聚合问题
$a = Start-Process -FilePath $python `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory $root -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $runDir "app.log") -RedirectStandardError (Join-Path $runDir "app.err.log")
$a.Id | Set-Content (Join-Path $runDir "app.pid")
Write-Host "[OK] 应用启动 PID=$($a.Id) -> http://127.0.0.1:8000"

# 2) Prometheus：工作目录设为 prometheus/，rules.yml 相对路径才能解析
$p = Start-Process -FilePath (Join-Path $promHome "prometheus.exe") `
    -ArgumentList "--config.file=$(Join-Path $root 'prometheus\prometheus.yml')", `
                  "--storage.tsdb.path=$(Join-Path $root 'prometheus\data')", `
                  "--web.listen-address=127.0.0.1:9090" `
    -WorkingDirectory (Join-Path $root "prometheus") -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $runDir "prometheus.log") -RedirectStandardError (Join-Path $runDir "prometheus.err.log")
$p.Id | Set-Content (Join-Path $runDir "prometheus.pid")
Write-Host "[OK] Prometheus 启动 PID=$($p.Id) -> http://127.0.0.1:9090"

# 3) Grafana：数据/日志/provisioning 全部指到本实验目录
$env:GF_SERVER_HTTP_ADDR = "127.0.0.1"
$env:GF_SERVER_HTTP_PORT = "3000"
$env:GF_PATHS_HOME = $grafHome
$env:GF_PATHS_DATA = Join-Path $root "grafana\data"
$env:GF_PATHS_LOGS = Join-Path $root "grafana\data\log"
$env:GF_PATHS_PROVISIONING = Join-Path $root "grafana\provisioning"
$env:GF_PATHS_PLUGINS = Join-Path $grafHome "data\plugins"
$env:GF_PATHS_PUBLIC = Join-Path $grafHome "public"
$env:GF_SECURITY_ADMIN_USER = "admin"
$env:GF_SECURITY_ADMIN_PASSWORD = $env:GRAFANA_ADMIN_PASSWORD
$env:GF_PLUGINS_PREINSTALL_DISABLED = "true"

New-Item -ItemType Directory -Force -Path $env:GF_PATHS_DATA | Out-Null
$g = Start-Process -FilePath (Join-Path $grafHome "bin\grafana.exe") `
    -ArgumentList "server", "--homepath", $grafHome `
    -WorkingDirectory $grafHome -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $runDir "grafana.log") -RedirectStandardError (Join-Path $runDir "grafana.err.log")
$g.Id | Set-Content (Join-Path $runDir "grafana.pid")
Write-Host "[OK] Grafana 启动 PID=$($g.Id) -> http://127.0.0.1:3000"

Write-Host ""
Write-Host "等待 10 秒后健康检查 ..."
Start-Sleep -Seconds 10
foreach ($url in "http://127.0.0.1:8000/healthz", "http://127.0.0.1:9090/-/ready", "http://127.0.0.1:3000/api/health") {
    try {
        (Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 5).StatusCode | ForEach-Object { Write-Host "[OK] $url -> $_" }
    } catch {
        Write-Host "[WARN] $url 尚未就绪：$($_.Exception.Message)"
    }
}
Write-Host "下一步：设置 GRAFANA_PASSWORD 后运行 python -m scripts.load_dashboard 导入 Dashboard"
