# Fetches depot_tools and the pinned Chromium source (no history) into $Root (default C:\cr).
# About 5 minutes on a fast line; the tree is about 40 GB.
param([string]$Root = 'C:\cr')
$ErrorActionPreference = 'Stop'
$conf = Get-Content (Join-Path $PSScriptRoot '..\upstream.conf') | Where-Object { $_ -match '^CHROMIUM_VERSION=' }
$version = ($conf -split '=')[1]
New-Item -ItemType Directory -Force $Root, "$Root\chromium" | Out-Null
if (-not (Test-Path "$Root\depot_tools")) {
  git clone -q https://chromium.googlesource.com/chromium/tools/depot_tools.git "$Root\depot_tools"
}
@"
solutions = [
  {
    "name": "src",
    "url": "https://chromium.googlesource.com/chromium/src.git@$version",
    "managed": False,
    "custom_deps": {},
    "custom_vars": {},
  },
]
"@ | Out-File -Encoding ascii "$Root\chromium\.gclient"
$env:DEPOT_TOOLS_WIN_TOOLCHAIN = '0'
$env:PATH = "$Root\depot_tools;$env:PATH"
Set-Location "$Root\chromium"
cmd /c "gclient sync --nohooks --no-history -j 8"
if ($LASTEXITCODE) { throw "gclient sync failed: $LASTEXITCODE" }
# The ad blocker's package (not in the repository): downloaded and checked against chromium/ublock.conf.
& (Join-Path $PSScriptRoot 'ublock.ps1') -Root $Root
