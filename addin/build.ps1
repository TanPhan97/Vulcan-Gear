# Compiles the Task Pane add-in: addin\bin\VulcanGearAddin.dll. Needs SOLIDWORKS on this computer (for its
# interop assemblies, whose types are embedded: nothing of SOLIDWORKS is shipped).
param([string]$Out = (Join-Path $PSScriptRoot "bin"))
$ErrorActionPreference = "Stop"
$csc = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$redist = Get-ChildItem "HKLM:\SOFTWARE\SolidWorks" -ErrorAction SilentlyContinue |
    Where-Object { $_.PSChildName -match '^SOLIDWORKS \d{4}$' } | Sort-Object PSChildName -Descending |
    ForEach-Object { (Get-ItemProperty (Join-Path $_.PSPath "Setup") -ErrorAction SilentlyContinue).'SolidWorks Folder' } |
    Where-Object { $_ } | ForEach-Object { Join-Path $_ "api\redist" } | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $redist) { throw "SOLIDWORKS was not found: its interop assemblies are needed" }
New-Item -ItemType Directory -Force (Join-Path $Out "icons") | Out-Null
Copy-Item (Join-Path $PSScriptRoot "icons\*.png") (Join-Path $Out "icons") -Force
& $csc /nologo /target:library /platform:x64 /optimize+ /utf8output /codepage:65001 `
    "/link:$redist\SolidWorks.Interop.sldworks.dll" "/link:$redist\SolidWorks.Interop.swpublished.dll" `
    /r:System.dll /r:System.Drawing.dll /r:System.Windows.Forms.dll `
    "/out:$Out\VulcanGearAddin.dll" (Join-Path $PSScriptRoot "VulcanGearAddin.cs")
if ($LASTEXITCODE -ne 0) { throw "The add-in does not compile" }
Write-Host "OK: $Out\VulcanGearAddin.dll"
