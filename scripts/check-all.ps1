<#
.SYNOPSIS
  One command that proves Avolition + Avolition Stager work: Go core, Avolition tests,
  Stager tests, and a headless Cinema 4D (c4dpy) load/self-test of both plugins.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\check-all.ps1
  powershell -ExecutionPolicy Bypass -File scripts\check-all.ps1 -Quick   # skip Go race-free full test run
#>
[CmdletBinding()]
param([switch]$Quick)
$ErrorActionPreference = 'Continue'
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
$Avolition = Split-Path -Parent $PSScriptRoot
$Stager = Join-Path (Split-Path -Parent $Avolition) 'stager'
$Python = Join-Path $Avolition '.venv\Scripts\python.exe'
$C4dpy = 'C:\Program Files\Maxon Cinema 4D 2026\c4dpy.exe'
$Plugins = Join-Path $env:APPDATA 'Maxon\Maxon Cinema 4D 2026_1ABCDC12\plugins'
$results = New-Object System.Collections.Generic.List[object]

function Invoke-Step([string]$Name, [string]$Dir, [scriptblock]$Body) {
    Write-Host "`n=== $Name" -ForegroundColor Cyan
    $start = Get-Date
    Push-Location $Dir
    try { & $Body; $code = $LASTEXITCODE } catch { Write-Host $_ -ForegroundColor Red; $code = 1 } finally { Pop-Location }
    $results.Add([pscustomobject]@{ Check = $Name; Result = $(if ($code -eq 0) { 'PASS' } else { "FAIL ($code)" }); Seconds = [int]((Get-Date) - $start).TotalSeconds })
}

if (-not (Test-Path $Python)) { throw "Missing $Python. Create it: py -3.13 -m venv .venv; .venv\Scripts\pip install numpy==2.3.5 Pillow==12.3.0" }
$env:GOTOOLCHAIN = 'local'
# Go oracle tests compare against CPython with POSIX path rules and Linux errno text, so they only hold on
# Linux. On Windows their default "python3" is the Store stub (exit 9009, a false failure): point them at a
# missing interpreter so they skip. Run them under WSL/Linux when changing pycompat/oracle code.
$env:AVOLITION_PYTHON = 'no-python-oracle-on-windows'
# Some Go tests make paths relative between the repo and the temp dir; keep both on the same drive.
$GoTemp = Join-Path $Avolition 'temp\go-test'
New-Item -ItemType Directory -Force $GoTemp | Out-Null

Invoke-Step 'avolition: go vet' "$Avolition\gocore" { go vet ./... }
if (-not $Quick) {
    # -race needs cgo + gcc on Windows; the oracle tests use the venv Python (numpy + Pillow).
    Invoke-Step 'avolition: go test -short' "$Avolition\gocore" {
        $savedTmp, $savedTemp = $env:TMP, $env:TEMP
        $env:TMP = $GoTemp; $env:TEMP = $GoTemp
        go test -short ./...; $code = $LASTEXITCODE
        $env:TMP, $env:TEMP = $savedTmp, $savedTemp
        $global:LASTEXITCODE = $code
    }
}
Invoke-Step 'avolition: go build owio-core' "$Avolition\gocore" { go build -trimpath -ldflags '-s -w' -o bin/owio-core.exe ./cmd/owio-core }
Invoke-Step 'avolition: node tests' $Avolition { node --test (Get-ChildItem tests\*.mjs).FullName desktop\frames.test.cjs }
Invoke-Step 'avolition: python tests' $Avolition { & $Python -m unittest discover -s tests -p 'test_*.py' }
Invoke-Step 'stager: python tests' $Stager { & $Python -m unittest discover -s tests -p 'test_*.py' }
Invoke-Step 'stager: node tests' $Stager { node --test (Get-ChildItem tests\*.test.mjs, tests\*.test.cjs).FullName }

Invoke-Step 'c4d: plugins load from project folders' $Avolition {
    $ok = $true
    foreach ($pair in @(@('Avolition C4D Bridge', (Join-Path $Avolition 'c4d-plugin\Avolition C4D Bridge')), @('Avolition Stager', $Stager))) {
        $item = Get-Item -LiteralPath (Join-Path $Plugins $pair[0]) -ErrorAction SilentlyContinue
        $target = if ($item -and $item.LinkType -eq 'Junction') { [string]$item.Target } else { $null }
        if ($target -and ([IO.Path]::GetFullPath($target).TrimEnd('\') -eq [IO.Path]::GetFullPath($pair[1]).TrimEnd('\'))) { Write-Host "junction ok: $($pair[0]) -> $target" }
        else { Write-Host "NOT LINKED: plugins\$($pair[0]) is not a junction to $($pair[1])" -ForegroundColor Yellow; $ok = $false }
    }
    $global:LASTEXITCODE = $(if ($ok) { 0 } else { 1 })
}

Invoke-Step 'c4d: headless plugin check (c4dpy)' $Avolition {
    $out = Join-Path $env:TEMP 'avolition-c4d-check.out'
    $p = Start-Process -FilePath $C4dpy -ArgumentList "`"$Avolition\scripts\c4d_check.py`"" -RedirectStandardOutput $out -NoNewWindow -PassThru
    $null = $p.Handle
    if (-not $p.WaitForExit(600000)) { Stop-Process -Id $p.Id -Force; Write-Host 'c4dpy timed out'; $global:LASTEXITCODE = 1; return }
    Get-Content $out | Where-Object { $_ -notmatch '\[DBG\]' -and $_.Trim() }
    $global:LASTEXITCODE = $p.ExitCode
}

Write-Host "`n=== Summary" -ForegroundColor Cyan
$results | Format-Table -AutoSize | Out-String | Write-Host
$failed = @($results | Where-Object { $_.Result -ne 'PASS' })
if ($failed.Count) { Write-Host "$($failed.Count) check(s) failed" -ForegroundColor Red; exit 1 }
Write-Host 'All checks passed' -ForegroundColor Green; exit 0
