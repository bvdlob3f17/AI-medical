param([switch]$TestPair,[switch]$Standalone)
$ErrorActionPreference = 'Stop'
$base = $PSScriptRoot
$ports = if ($TestPair) { @(18017,18000) } else { @(8017,8018) }
$services = Get-CimInstance Win32_Process -Filter "Name='python.exe'"
foreach ($port in $ports) {
    $isConsult = $port -eq $ports[0]
    if (!$isConsult -and $Standalone) { continue }
    $record = Join-Path $base "var\$port.pid"
    if (!(Test-Path -LiteralPath $record)) { continue }
    $exe = if ($isConsult) { Join-Path $base '.venv\Scripts\python.exe' } else {
        Join-Path (Split-Path -Parent $base) '智慧导诊\backend\.venv\Scripts\python.exe'
    }
    $module = if ($isConsult) { 'backend.main:app' } else { 'app.main:app' }
    $marker = "-m uvicorn $module --host 127.0.0.1 --port $port --no-access-log"
    $wrapperId = [int](Get-Content -LiteralPath $record -Raw)
    $wrapper = $services | Where-Object { $_.ProcessId -eq $wrapperId }
    if (!$wrapper) { Remove-Item -LiteralPath $record; continue }
    if ($wrapper.ExecutablePath -ne $exe -or !$wrapper.CommandLine.Contains($marker)) {
        Write-Warning "PID $wrapperId does not match the recorded project service. Skipping."
        continue
    }
    $children = $services | Where-Object { $_.ParentProcessId -eq $wrapperId -and $_.CommandLine.Contains($marker) }
    if ($children) {
        foreach ($child in $children) { Stop-Process -Id $child.ProcessId }
        Wait-Process -Id $wrapperId -Timeout 8 -ErrorAction SilentlyContinue
    } else { Stop-Process -Id $wrapperId }
    if (!(Get-Process -Id $wrapperId -ErrorAction SilentlyContinue)) {
        Remove-Item -LiteralPath $record
        Write-Output "Stopped $module on $port"
    }
}
