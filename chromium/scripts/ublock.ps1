# The ad blocker that comes with Arcla (chromium/ublock.conf): downloads the pinned uBlock Origin Lite
# package into $Root\ublock if it is not there, checks its SHA-256, and with -Out puts it beside the
# program: <Out>\arcla\ublock.crx and ublock.json, where Arcla looks for it on a profile's first start.
# Called by fetch.ps1 (download only) and build.ps1 (with -Out). The package is not in the repository.
param([string]$Root = 'C:\cr', [string]$Out = '')
$ErrorActionPreference = 'Stop'
$conf = @{}
Get-Content (Join-Path $PSScriptRoot '..\ublock.conf') | ForEach-Object {
  if ($_ -match '^(UBLOCK_\w+)=(\S+)') { $conf[$Matches[1]] = $Matches[2] }
}
$dir = "$Root\ublock"
$crx = "$dir\ublock-$($conf.UBLOCK_VERSION).crx"
New-Item -ItemType Directory -Force $dir | Out-Null
if (-not (Test-Path $crx)) {
  Invoke-WebRequest -Uri $conf.UBLOCK_URL -OutFile "$crx.part" -UseBasicParsing
  Move-Item "$crx.part" $crx -Force
}
$hash = (Get-FileHash $crx -Algorithm SHA256).Hash.ToLower()
if ($hash -ne $conf.UBLOCK_SHA256) {
  throw "uBlock Origin Lite: $crx has SHA-256 $hash, not the pinned $($conf.UBLOCK_SHA256)"
}
if ($Out) {
  New-Item -ItemType Directory -Force "$Out\arcla" | Out-Null
  Copy-Item $crx "$Out\arcla\ublock.crx" -Force
  $note = '{"id": "' + $conf.UBLOCK_ID + '", "version": "' + $conf.UBLOCK_VERSION + '", "crx": "ublock.crx"}'
  [System.IO.File]::WriteAllText("$Out\arcla\ublock.json", $note + "`n")
  $copied = (Get-FileHash "$Out\arcla\ublock.crx" -Algorithm SHA256).Hash.ToLower()
  if ($copied -ne $conf.UBLOCK_SHA256) { throw "uBlock Origin Lite: the copy beside the program is not the pinned file" }
}
