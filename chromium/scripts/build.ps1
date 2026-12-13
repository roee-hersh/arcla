# Runs Chromium's hooks, writes out\Arcla\args.gn from chromium/args.gn and builds `chrome`.
# A first build took 6 h 40 min on an 8-core Ryzen 7 7800X3D with 31 GB; later builds only redo what changed.
#
# Needs, on Windows: Visual Studio Build Tools 2026 with "Desktop development with C++" and the ATL/MFC
# component, and the Windows 11 SDK 10.0.28000 with its Debugging Tools. Build Tools live under
# Program Files (x86), where Chromium does not look, hence vs2026_install.
param([string]$Root = 'C:\cr', [string]$Target = 'chrome')
$ErrorActionPreference = 'Stop'
$env:DEPOT_TOOLS_WIN_TOOLCHAIN = '0'
if (-not $env:vs2026_install) {
  $env:vs2026_install = 'C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools'
}
$env:PATH = "$Root\depot_tools;$env:PATH"
$src = "$Root\chromium\src"
Set-Location $src
cmd /c "gclient runhooks"; if ($LASTEXITCODE) { throw "runhooks failed" }
New-Item -ItemType Directory -Force "$src\out\Arcla" | Out-Null
Copy-Item (Join-Path $PSScriptRoot '..\args.gn') "$src\out\Arcla\args.gn" -Force
cmd /c "gn gen out\Arcla"; if ($LASTEXITCODE) { throw "gn gen failed" }
# The ad blocker that comes with Arcla, beside the program (out\Arcla\arcla\), before the build: the
# installer (mini_installer) packs it.
& (Join-Path $PSScriptRoot 'ublock.ps1') -Root $Root -Out "$src\out\Arcla"
cmd /c "autoninja -C out\Arcla $Target"; if ($LASTEXITCODE) { throw "build failed" }
