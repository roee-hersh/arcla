# check-on-windows.ps1 -Installer SETUP.EXE -Zip APP.ZIP -Out DIR [-Signer NAME [-Trusted]]
#
# Tries a built Arcla for Windows on a real Windows: what the installer and Windows show a person
# as Arcla's name and version. The release workflow runs it on one of GitHub's Windows machines
# (docs/updates.md, "Tested on Windows by the release workflow"). It needs administrator rights,
# installs into C:\arcla-check and removes that again; run it on a machine made for it, not on a
# PC that has Arcla installed.
#
# 1. The .zip: the app's real version (application.ini) is still Firefox's. Websites, add-ons and
#    the updater depend on that; only what people are shown is Arcla's version.
# 2. Starts the installer as a person would and reads its window's title: "Arcla <version> Setup".
#    Nobody clicks; it is closed again.
# 3. Installs silently (/S) and reads the entry Windows lists under installed apps: the name is
#    "Arcla", the version is Arcla's (firefox/VERSION), the publisher is Arcla, and Firefox's
#    version is there only as "based on Firefox".
# 3b. The ad blocker: uBlock Origin is beside the installed program (distribution\extensions), the
#    .xpi pinned in firefox/ublock.conf, and adblock.py passes on the installed app, headless: it is in
#    a new profile, blocks, and its switches work.
# 4. Uninstalls.
# With -Signer NAME (Windows code signing, docs/updates.md), also: the installer, every file in the
# .zip whose product name is Arcla, and the same files once installed, carry a signature by NAME
# that matches the file. With -Trusted, Windows itself has to call each signature valid (a
# certificate it trusts, nothing changed since) and each has to have a timestamp. Without -Trusted
# the certificate may be one Windows does not know: that is the rehearsal, whose certificate is
# made up for the run.
# Everything it sees goes to DIR; summary.md there says what happened. Every wait has a time limit
# and failing it fails the run by name.
param(
  [Parameter(Mandatory = $true)][string]$Installer,
  [Parameter(Mandatory = $true)][string]$Zip,
  [Parameter(Mandatory = $true)][string]$Out,
  [string]$Signer = '',
  [switch]$Trusted
)
$ErrorActionPreference = 'Stop'
$layer = Split-Path -Parent $PSScriptRoot
$version = (Get-Content (Join-Path $layer 'VERSION') -Raw).Trim()
$firefox = ((Get-Content (Join-Path $layer 'upstream.conf')) -match '^FIREFOX_VERSION=')[0].Split('=')[1].Trim()
New-Item -ItemType Directory -Force $Out | Out-Null
$Out = (Resolve-Path $Out).Path
$Installer = (Resolve-Path $Installer).Path
$Zip = (Resolve-Path $Zip).Path
$summary = Join-Path $Out 'summary.md'
$script:failed = $false
function Say([string]$text) { $text | Tee-Object -FilePath $summary -Append | Write-Host }
function Fail([string]$text) { Say "- **FAILED:** $text"; $script:failed = $true }
function Expect([string]$what, $got, $want) {
  if ($got -ceq $want) { Say "- ${what}: ``$got``" } else { Fail "$what is ``$got``, expected ``$want``" }
}
# Wait-Until SECONDS { test }: the test's first true value, or $null once the time is up.
function Wait-Until([int]$seconds, [scriptblock]$test) {
  $until = (Get-Date).AddSeconds($seconds)
  while ((Get-Date) -lt $until) {
    $value = & $test
    if ($value) { return $value }
    Start-Sleep -Milliseconds 500
  }
  return $null
}
function Save-Screen([string]$path) {
  try {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bitmap = New-Object System.Drawing.Bitmap $bounds.Width, $bounds.Height
    $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
    $graphics.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
    $bitmap.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
    $graphics.Dispose(); $bitmap.Dispose()
    return $true
  } catch {
    "no picture: $_" | Add-Content (Join-Path $Out 'installer-window.txt')
    return $false
  }
}
function Get-ArclaEntries {
  $roots = 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall',
           'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall',
           'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall'
  foreach ($root in $roots) {
    if (Test-Path $root) {
      Get-ChildItem $root | ForEach-Object { Get-ItemProperty $_.PSPath } |
        Where-Object { $_.PSChildName -like 'Arcla*' -or $_.DisplayName -like 'Arcla*' }
    }
  }
}

# Test-Signatures WHAT FOLDER-OR-FILE: every program and library there whose product name is Arcla
# has to be signed by $Signer. Returns nothing; says what it found.
function Test-Signatures([string]$what, [string]$path) {
  if (-not $Signer) { return }
  $files = @(Get-ChildItem -LiteralPath $path -Recurse -File | Where-Object { $_.Extension -in '.exe', '.dll' })
  $count = 0
  $bad = 0
  foreach ($file in $files) {
    if ($file.VersionInfo.ProductName -cne 'Arcla') { continue }
    $count++
    $signature = Get-AuthenticodeSignature -LiteralPath $file.FullName
    $by = if ($signature.SignerCertificate) {
      $signature.SignerCertificate.GetNameInfo([System.Security.Cryptography.X509Certificates.X509NameType]::SimpleName, $false)
    } else { '' }
    $wrong = $null
    if ($signature.Status -eq 'NotSigned' -or -not $signature.SignerCertificate) { $wrong = 'is not signed' }
    elseif ($by -cne $Signer) { $wrong = "is signed by ``$by``, not ``$Signer``" }
    elseif ($signature.Status -eq 'HashMismatch') { $wrong = 'was changed after it was signed' }
    elseif ($Trusted -and $signature.Status -ne 'Valid') { $wrong = "has a signature Windows calls ``$($signature.Status)``: $($signature.StatusMessage)" }
    elseif ($Trusted -and -not $signature.TimeStamperCertificate) { $wrong = 'has a signature without a timestamp' }
    elseif (-not $Trusted -and $signature.Status -notin 'Valid', 'UnknownError', 'NotTrusted') { $wrong = "has a signature Windows calls ``$($signature.Status)``: $($signature.StatusMessage)" }
    if ($wrong) { $bad++; Fail "${what}: ``$($file.Name)`` $wrong" }
    "$what`t$($file.FullName)`t$($signature.Status)`t$by" | Add-Content (Join-Path $Out 'signatures.txt')
  }
  if ($count -eq 0) { Fail "${what}: no program or library whose product name is Arcla" }
  elseif ($bad -eq 0) {
    $how = if ($Trusted) { 'Windows calls each signature valid, each has a timestamp' } else { 'each signature matches its file; the certificate is a rehearsal''s, which Windows does not trust' }
    Say "- ${what}: $count Arcla file$(if ($count -ne 1) { 's' }) signed by ``$Signer`` ($how)"
  }
}

Set-Content $summary '## Arcla on Windows'
$os = Get-CimInstance Win32_OperatingSystem
Say "- $($os.Caption) $($os.Version), $(Split-Path -Leaf $Installer), $(Split-Path -Leaf $Zip)"
Say "- Expected: Arcla $version, based on Firefox $firefox"
if (@(Get-ArclaEntries).Count -gt 0) {
  Fail 'Arcla is already installed on this machine; this check is for a machine without it'
  exit 1
}

# 1. The app's real version.
$temp = if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { [IO.Path]::GetTempPath() }
$unzipped = Join-Path $temp 'arcla-zip'
if (Test-Path $unzipped) { Remove-Item -Recurse -Force $unzipped }
Expand-Archive -Path $Zip -DestinationPath $unzipped
$ini = Join-Path $unzipped 'arcla\application.ini'
if (Test-Path $ini) {
  $real = ((Get-Content $ini) -match '^Version=')[0].Split('=')[1].Trim()
  Expect 'The app''s real version (application.ini in the .zip), which stays Firefox''s' $real $firefox
  $exe = (Get-Item (Join-Path $unzipped 'arcla\arcla.exe')).VersionInfo
  Say "- arcla.exe's file properties (not changed, recorded): product ``$($exe.ProductName)``, product version ``$($exe.ProductVersion)``, file version ``$($exe.FileVersion)``"
} else {
  Fail 'no arcla\application.ini in the .zip'
}
Test-Signatures 'The installer' $Installer
Test-Signatures 'The .zip' $unzipped

# 2. The installer's window, as a person starting it sees it.
$before = @(Get-Process | ForEach-Object Id)
$shown = Start-Process -FilePath $Installer -PassThru
# Every window title the installer's processes show on the way is kept: the small window that
# unpacks it comes first and is often gone too fast to be seen here.
$seen = New-Object System.Collections.Generic.List[string]
$title = Wait-Until 120 {
  $setup = $null
  foreach ($p in Get-Process | Where-Object { $before -notcontains $_.Id -and $_.MainWindowTitle }) {
    $line = "$($p.ProcessName): $($p.MainWindowTitle)"
    if (-not $seen.Contains($line)) { $seen.Add($line) }
    if ($p.MainWindowTitle -like '*Setup*') { $setup = $p.MainWindowTitle }
  }
  $setup
}
$seen | Set-Content (Join-Path $Out 'installer-window.txt')
if ($title) {
  Start-Sleep -Seconds 2
  if (Save-Screen (Join-Path $Out 'installer-window.png')) { $picture = ' (installer-window.png)' } else { $picture = '' }
  Expect "The installer's window title$picture" $title "Arcla $version Setup"
} else {
  Fail 'the installer showed no window titled "... Setup" within 120 seconds (installer-window.txt has what was there)'
}
Get-Process | Where-Object { $before -notcontains $_.Id -and ($_.Id -eq $shown.Id -or $_.ProcessName -eq 'setup') } |
  Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2

# 3. Installed, as Windows lists it.
$dir = 'C:\arcla-check'
if (Test-Path $dir) { Fail "$dir exists already"; exit 1 }
$install = Start-Process -FilePath $Installer -ArgumentList '/S', "/InstallDirectoryPath=$dir" -PassThru
if (-not $install.WaitForExit(600000)) {
  Fail 'STOPPED after 600 seconds without finishing: the silent install'
  Get-Process | Where-Object { $before -notcontains $_.Id -and ($_.Id -eq $install.Id -or $_.ProcessName -eq 'setup') } |
    Stop-Process -Force -ErrorAction SilentlyContinue
} elseif (-not (Wait-Until 60 { Test-Path (Join-Path $dir 'arcla.exe') })) {
  Fail "the silent install ended (exit code $($install.ExitCode)) and there is no $dir\arcla.exe"
} else {
  $entries = @(Wait-Until 60 { $e = @(Get-ArclaEntries); if ($e.Count) { , $e } })
  $entries | Format-List PSPath, DisplayName, DisplayVersion, Publisher, Comments, InstallLocation, UninstallString, URLInfoAbout, HelpLink |
    Out-String -Width 300 | Set-Content (Join-Path $Out 'installed-apps.txt')
  if ($entries.Count -ne 1) {
    Fail "Windows lists $($entries.Count) entries for Arcla, expected one (installed-apps.txt)"
  } else {
    $entry = $entries[0]
    Say '- In Windows'' list of installed apps (installed-apps.txt):'
    Expect '  Name' $entry.DisplayName 'Arcla'
    Expect '  Version' $entry.DisplayVersion $version
    Expect '  Publisher' $entry.Publisher 'Arcla'
    Expect '  Comments' $entry.Comments "Arcla $version, based on Firefox $firefox (x64 en-US)"
  }
  $installedIni = Join-Path $dir 'application.ini'
  $real = ((Get-Content $installedIni) -match '^Version=')[0].Split('=')[1].Trim()
  Expect 'The installed app''s real version (application.ini)' $real $firefox
  Test-Signatures 'The installed app' $dir

  # 3b. The ad blocker.
  $xpi = Join-Path $dir 'distribution\extensions\uBlock0@raymondhill.net.xpi'
  $pin = ((Get-Content (Join-Path $layer 'ublock.conf')) -match '^UBLOCK_SHA256=')[0].Split('=')[1].Trim()
  if (Test-Path $xpi) {
    Expect 'uBlock Origin beside the installed program (its SHA-256)' (Get-FileHash $xpi -Algorithm SHA256).Hash.ToLower() $pin
  } else {
    Fail "no ${xpi}: a new profile would have no ad blocker"
  }
  $env:MOZ_HEADLESS = '1'
  $test = Start-Process -FilePath 'python' -NoNewWindow -PassThru `
    -ArgumentList @("`"$(Join-Path $layer 'test\adblock.py')`"", "`"$(Join-Path $dir 'arcla.exe')`"", '--out', "`"$(Join-Path $Out 'adblock')`"") `
    -RedirectStandardOutput (Join-Path $Out 'adblock.txt') -RedirectStandardError (Join-Path $Out 'adblock-errors.txt')
  $null = $test.Handle  # without it ExitCode stays empty once the process has ended
  if (-not $test.WaitForExit(420000)) {
    Fail 'STOPPED after 420 seconds without finishing: adblock.py on the installed app (adblock.txt)'
    $test | Stop-Process -Force -ErrorAction SilentlyContinue
  } elseif ($test.ExitCode -eq 0) {
    Say '- `adblock.py` on the installed app (headless): passed (adblock.txt)'
  } else {
    Fail "adblock.py on the installed app failed with exit code $($test.ExitCode) (adblock.txt, adblock-errors.txt)"
  }
  Remove-Item Env:MOZ_HEADLESS

  # 4. Remove it again. The uninstaller copies itself elsewhere and returns at once.
  $helper = Join-Path $dir 'uninstall\helper.exe'
  $uninstall = Start-Process -FilePath $helper -ArgumentList '/S' -PassThru
  if (-not $uninstall.WaitForExit(120000)) {
    Fail 'STOPPED after 120 seconds without finishing: the uninstaller'
    $uninstall | Stop-Process -Force -ErrorAction SilentlyContinue
  } elseif (Wait-Until 180 { (@(Get-ArclaEntries).Count -eq 0) -and -not (Test-Path (Join-Path $dir 'arcla.exe')) }) {
    Say '- Uninstalled: the app and its entry in the list are gone.'
  } else {
    Fail 'STOPPED after 180 seconds without finishing: the uninstall (the app or its entry is still there)'
  }
}

if ($script:failed) { exit 1 }
Say '- **Result: passed.** Not covered: a person clicking through the installer, and SmartScreen''s warning on a downloaded copy.'
