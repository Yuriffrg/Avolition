<#
.SYNOPSIS
  Apply the current source to the installed export tool in ..\..\app (F:\Projects\Avolition\app).
  Builds the Go core, refreshes the app's code, web UI, docs, source copy and the bundled Cinema 4D plugin,
  and leaves Avolition.exe's Electron runtime, library\ and toolchain\ untouched. The replaced files are kept
  in ..\..\_attic\app-previous (one rolling copy). Run after check-all passes.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\deploy-app.ps1
#>
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
$Avolition = Split-Path -Parent $PSScriptRoot
$Workspace = Split-Path -Parent $Avolition
$App = Join-Path $Workspace 'app'
$Python = Join-Path $Avolition '.venv\Scripts\python.exe'
$Core = Join-Path $Avolition 'temp\app-core\owio-core.exe'

# Files in use cannot be replaced: refuse while the installed Avolition is running.
$running = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
    try { $_.Path -and $_.Path.StartsWith($App + '\', [StringComparison]::OrdinalIgnoreCase) } catch { $false } })
if ($running.Count) { throw "Close Avolition first (running: $(($running | ForEach-Object { $_.ProcessName }) -join ', '))." }

Push-Location (Join-Path $Avolition 'gocore')
try {
    $env:GOTOOLCHAIN = 'local'
    go build -trimpath -ldflags '-s -w' -o $Core ./cmd/owio-core
    if ($LASTEXITCODE -ne 0) { throw 'Go core build failed.' }
} finally { Pop-Location }

& $Python (Join-Path $Avolition 'tools\update_app.py') --app $App --go-core $Core --backup (Join-Path $Workspace '_attic\app-previous')
if ($LASTEXITCODE -ne 0) { throw 'Updating the app folder failed.' }
Remove-Item -Recurse -Force (Join-Path $Avolition 'temp\app-core')

# Prove the installed copy now matches the source.
$expected = (Get-Content -Raw (Join-Path $Avolition 'desktop\package.json') | ConvertFrom-Json).version
$built = (Get-Content -Raw (Join-Path $App 'BUILD.json') | ConvertFrom-Json).version
$ui = Select-String -Path (Join-Path $App 'resources\web\index.html') -Pattern "v$([regex]::Escape($expected))<" -Quiet
$plugin = Test-Path (Join-Path $App 'Cinema 4D\Avolition\Avolition.pyp')
$same = (Get-FileHash (Join-Path $App 'resources\web\app.js')).Hash -eq (Get-FileHash (Join-Path $Avolition 'web\app.js')).Hash
Write-Host ("BUILD.json {0} | UI shows v{1}: {2} | Cinema 4D\Avolition plugin: {3} | web identical to source: {4}" -f $built, $expected, $ui, $plugin, $same)
if ($built -ne $expected -or -not $ui -or -not $plugin -or -not $same) { throw 'The installed app does not match the source.' }
Write-Host "App updated to $expected" -ForegroundColor Green
