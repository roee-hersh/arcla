# Runs Chromium's hooks, writes out\Arcla\args.gn from chromium/args.gn and builds `chrome`.
# -Release: the build for a release, in out\ArclaRelease: args.release.gn too (docs/updates.md, "The release
# build"). Slower to build, so everyday work uses the plain one; the two do not disturb each other.
# A first build took 6 h 40 min on an 8-core Ryzen 7 7800X3D with 31 GB; later builds only redo what changed.
#
# Needs, on Windows: Visual Studio Build Tools 2026 with "Desktop development with C++" and the ATL/MFC
# component, and the Windows 11 SDK 10.0.28000 with its Debugging Tools. Build Tools live under
# Program Files (x86), where Chromium does not look, hence vs2026_install.
param([string]$Root = 'C:\cr', [string]$Target = 'chrome', [switch]$Release)
$ErrorActionPreference = 'Stop'
$env:DEPOT_TOOLS_WIN_TOOLCHAIN = '0'
if (-not $env:vs2026_install) {
  $env:vs2026_install = 'C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools'
}
$env:PATH = "$Root\depot_tools;$env:PATH"
$src = "$Root\chromium\src"
$name = if ($Release) { 'ArclaRelease' } else { 'Arcla' }
Set-Location $src
cmd /c "gclient runhooks"; if ($LASTEXITCODE) { throw "runhooks failed" }
if ($Release) {
  # The profiles PGO needs, by Chromium's own hooks (DEPS), which skip them unless .gclient asks. Without
  # V8's the build would go on and only be slower.
  cmd /c "python3 tools\update_pgo_profiles.py --target=win64 update --gs-url-base=chromium-optimization-profiles/pgo_profiles"
  if ($LASTEXITCODE) { throw "the PGO profile could not be downloaded" }
  # (--force: after a download that broke off, that script can take what is there as complete.)
  $force = if (Test-Path "$src\v8\tools\builtins-pgo\profiles\x64-rl.profile") { '' } else { '--force' }
  cmd /c "python3 v8\tools\builtins-pgo\download_profiles.py download --depot-tools third_party\depot_tools --check-v8-revision --quiet $force"
  if ($LASTEXITCODE) { throw "V8's PGO profiles could not be downloaded" }
}
New-Item -ItemType Directory -Force "$src\out\$name" | Out-Null
$gnArgs = Get-Content (Join-Path $PSScriptRoot '..\args.gn') -Raw
if ($Release) { $gnArgs += Get-Content (Join-Path $PSScriptRoot '..\args.release.gn') -Raw }
[System.IO.File]::WriteAllText("$src\out\$name\args.gn", $gnArgs)
cmd /c "gn gen out\$name"; if ($LASTEXITCODE) { throw "gn gen failed" }
# Blink's bindings first, one at a time. Each of these few steps starts a Python for every core, some 4 GB in
# all; the build would run them all at once, and a Mac with 24 GB went down (2026-12-30).
$bindings = cmd /c "gn ls out\$name //third_party/blink/renderer/bindings:*" |
  Where-Object { $_ -match ':generate_bindings_' } | ForEach-Object { $_.Trim().Substring(2) }
if (-not $bindings) { throw "no generate_bindings_* in third_party/blink/renderer/bindings: has Chromium renamed them?" }
cmd /c "autoninja -C out\$name -j 1 $($bindings -join ' ')"; if ($LASTEXITCODE) { throw "building Blink's bindings failed" }
# The ad blocker that comes with Arcla, beside the program (out\$name\arcla\), before the build: the
# installer (mini_installer) packs it.
& (Join-Path $PSScriptRoot 'ublock.ps1') -Root $Root -Out "$src\out\$name"
cmd /c "autoninja -C out\$name $Target"; if ($LASTEXITCODE) { throw "build failed" }
