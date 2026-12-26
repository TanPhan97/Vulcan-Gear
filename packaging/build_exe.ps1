# Build the Windows release: dist\VulcanGear\VulcanGear.exe (window) + vulcan-gear-cli.exe
#   powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1 [-SkipFrontend] [-NoInstaller]
# Needs: uv, Node.js >= 22, Inno Setup 6. The result runs without Python/Node (needs the WebView2 Runtime).
param([switch]$SkipFrontend, [switch]$NoInstaller)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

uv sync --group build
if ($LASTEXITCODE -ne 0) { throw "uv sync failed" }

if (-not $SkipFrontend) {
    Push-Location frontend
    if (-not (Test-Path node_modules)) { npm install --no-fund --no-audit }
    npm run build
    if ($LASTEXITCODE -ne 0) { Pop-Location; throw "npm run build failed" }
    Pop-Location
}

# The Task Pane add-in needs SOLIDWORKS to compile; without it the last one is used
try { & (Join-Path $root "addin\build.ps1") } catch { Write-Warning "Add-in not compiled: $_" }

uv run --group build pyinstaller packaging\vulcan_gear.spec --noconfirm --clean `
    --distpath dist --workpath build\pyinstaller
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

$out = Join-Path $root "dist\VulcanGear"
# Smoke test of the frozen build: calculation, UI, API (no window)
& "$out\vulcan-gear-cli.exe" selfcheck
if ($LASTEXITCODE -ne 0) { throw "selfcheck failed" }

$version = (uv run python -c "import vulcan_gear; print(vulcan_gear.__version__)").Trim()
$size = [math]::Round(((Get-ChildItem $out -Recurse | Measure-Object Length -Sum).Sum / 1MB), 0)
Write-Host "OK: $out\VulcanGear.exe ($size MB)"

# Installer dist\VulcanGear-Setup-<ver>.exe (Inno Setup 6: winget install JRSoftware.InnoSetup)
if (-not $NoInstaller) {
    $iscc = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
    ) | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $iscc) { throw "Inno Setup 6 not found. Install it: winget install JRSoftware.InnoSetup" }
    & $iscc /Q "/DAppVersion=$version" (Join-Path $root "packaging\installer.iss")
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }
    Write-Host "Installer: $(Join-Path $root "dist\VulcanGear-Setup-$version.exe")"
}
