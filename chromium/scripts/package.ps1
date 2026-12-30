# Makes the Windows release files of Arcla on Chromium in $Out (default C:\cr\release). Uploads nothing:
# publishing a release is the maintainer's step.
#
#   Arcla-<version>-chromium-windows-setup.exe   Chromium's installer (mini_installer) with Arcla in it:
#                                                installs for the user who runs it, no administrator
#   update-chromium-win64.xml                    the feed the update card reads (README, "Updates")
#   SHA256SUMS-chromium.txt                      the two files' SHA-256
#
# <version> is Arcla's (chrome/browser/arcla/version.h), the feed's appVersion Chromium's (upstream.conf).
# -NoBuild: from what out\ArclaRelease already has (the last build.ps1 -Release -Target mini_installer).
param([string]$Root = 'C:\cr', [string]$Out = '', [switch]$NoBuild)
$ErrorActionPreference = 'Stop'
if (-not $Out) { $Out = "$Root\release" }
$here = Split-Path $PSScriptRoot -Parent
$header = Get-Content (Join-Path $here 'src\chrome\browser\arcla\version.h') -Raw
if ($header -notmatch 'kArclaVersion\[\] = "(\d+\.\d+\.\d+)"') { throw "no Arcla version in version.h" }
$version = $Matches[1]
$engine = (Get-Content (Join-Path $here 'upstream.conf') | Where-Object { $_ -match '^CHROMIUM_VERSION=' }) -replace '^CHROMIUM_VERSION=', ''
if ($engine -notmatch '^\d+(\.\d+){3}$') { throw "no Chromium version in upstream.conf" }

if (-not $NoBuild) { & (Join-Path $PSScriptRoot 'build.ps1') -Root $Root -Release -Target mini_installer }

# The installer must be this version's, not one left from before the version was raised: its version is
# Chromium's with the patch's PATCH as its last part (docs/updates.md, "Versions").
$installer = "$Root\chromium\src\out\ArclaRelease\mini_installer.exe"
if ((Get-Content (Join-Path $here 'patches\arcla.patch') -Raw) -notmatch '(?m)^\+PATCH=(\d+)\r?$') { throw "no PATCH in patches/arcla.patch" }
$want = ($engine -replace '\.\d+$', '') + '.' + $Matches[1]
$have = (Get-Item $installer).VersionInfo.FileVersion
if ($have -ne $want) { throw "the installer is $have, not ${want}: run build.ps1 -Release -Target mini_installer" }

New-Item -ItemType Directory -Force $Out | Out-Null
$setup = "Arcla-$version-chromium-windows-setup.exe"
Copy-Item $installer (Join-Path $Out $setup) -Force
$tag = "arcla-$version"
$feed = '<?xml version="1.0"?>' + "`n" + '<updates>' + "`n" +
  "  <update type=`"minor`" displayVersion=`"$version`" appVersion=`"$engine`" " +
  "detailsURL=`"https://github.com/roee-hersh/arcla/releases/tag/$tag`"/>`n</updates>`n"
[System.IO.File]::WriteAllText((Join-Path $Out 'update-chromium-win64.xml'), $feed)
$sums = foreach ($name in $setup, 'update-chromium-win64.xml') {
  "$((Get-FileHash (Join-Path $Out $name) -Algorithm SHA256).Hash.ToLower())  $name"
}
[System.IO.File]::WriteAllText((Join-Path $Out 'SHA256SUMS-chromium.txt'), ($sums -join "`n") + "`n")
Get-ChildItem $Out | Format-Table Name, Length
