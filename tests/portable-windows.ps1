# Run from PowerShell on a Windows desktop with a current Chrome install.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
if (-not (Test-Path -LiteralPath '.\HALO.html')) { throw 'Missing HALO.html' }
& .\run-windows.cmd --check
if ($LASTEXITCODE -ne 0) { throw 'Launcher check failed' }
if (-not (Get-Command node.exe -ErrorAction SilentlyContinue)) { throw 'Node.js is required for automated QA only.' }
if (-not (Test-Path 'node_modules\playwright')) {
  & npm.cmd install --ignore-scripts --no-save --no-fund --no-audit playwright@1.56.1
  if ($LASTEXITCODE -ne 0) { throw 'Playwright install failed' }
}
$env:CHANNEL = 'chrome'
& node.exe tests\portable.cjs
if ($LASTEXITCODE -ne 0) { throw 'HALO browser test failed' }
