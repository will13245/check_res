# 一键停止：按 .run/*.pid 停止 Grafana、Prometheus 和演示应用。
# 用法：.\scripts\stop_stack.ps1

$root = Split-Path -Parent $PSScriptRoot
$runDir = Join-Path $root ".run"

foreach ($name in "grafana", "prometheus", "app") {
    $pidFile = Join-Path $runDir "$name.pid"
    if (-not (Test-Path $pidFile)) {
        Write-Host "[SKIP] $name：无 PID 文件"
        continue
    }
    $procId = Get-Content $pidFile | Select-Object -First 1
    try {
        Stop-Process -Id $procId -Force -ErrorAction Stop
        Write-Host "[OK] 已停止 $name (PID=$procId)"
    } catch {
        Write-Host "[WARN] $name (PID=$procId) 可能已退出：$($_.Exception.Message)"
    }
    Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
}

# Grafana 的数据源是独立子进程，按端口兜底清理
$conn = Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue
if ($conn) {
    Stop-Process -Id $conn.OwningProcess -Force -ErrorAction SilentlyContinue
    Write-Host "[OK] 已清理 3000 端口残留进程"
}
Get-Process -Name 'gpx_*' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
