# 啟動後自動開啟瀏覽器；關閉此終端或按 Ctrl+C 即停止本機伺服器。
param([int]$Port = 8765)
$ErrorActionPreference = 'Stop'
$projectPython = Join-Path $PSScriptRoot '..\..\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $projectPython)) {
    $projectPython = (Get-Command python -ErrorAction Stop).Source
}
if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'node_modules\three\build\three.module.js'))) {
    throw '請先在 glass-prototype 目錄執行 npm install。'
}
Write-Host "玻璃材質預覽：http://127.0.0.1:$Port/ （Ctrl+C 停止）"
Start-Process "http://127.0.0.1:$Port/"
& $projectPython -m http.server $Port --bind 127.0.0.1 --directory $PSScriptRoot
