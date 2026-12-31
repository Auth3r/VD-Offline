[CmdletBinding()]
param([switch]$Candidate)
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
$oldTemp = $env:TEMP
$oldTmp = $env:TMP
try {
    $compiler = 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    if (!(Test-Path -LiteralPath $compiler)) { throw "Missing compiler: $compiler" }
    $release = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full').Release
    if ($release -lt 528040) { throw '.NET Framework 4.8 or later is required.' }
    $destination = if ($Candidate) { '.\candidate' } else { '.\bin' }
    $bin = (New-Item -ItemType Directory -Force -Path $destination).FullName
    if (Get-Process -Name 'VD.Launcher' -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq "$bin\VD.Launcher.exe" }) {
        throw 'The selected launcher is running. Close it or use -Candidate.'
    }
    $env:TEMP = $env:TMP = $bin
    # Build-time scope, never walk a player's installation.
    $components = @('vd_server/__init__.py','vd_server/errors.py','vd_server/goal_events.py',
        'vd_server/host.py','vd_server/router.py','vd_server/rules.py','vd_server/session.py',
        'vd_server/state.py','vd_server/wire.py') + @(
        'ability_catalog','ability_slot_perks','account_levels','battle_pass','character_stats',
        'gestures','item_catalog','loot_objects','outfit_default_colors','outfit_fit','outfit_goods',
        'perks','story_110102_rules','story_catalog','weapon_crafting'
    ).ForEach({ "vd_server/data/$_.json" })
    $list = foreach ($name in $components) {
        $hash = (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot "../$name") -Algorithm SHA256).Hash.ToLowerInvariant()
        "$name|$hash"
    }
    [IO.File]::WriteAllLines("$bin\components.txt", [string[]]$list, [Text.UTF8Encoding]::new($false))
    $vendor = Join-Path $PSScriptRoot 'vendor\webview2'
    $flags = @('/nologo', '/target:winexe', '/main:VD.Launcher.Program', '/platform:x64',
        '/optimize+', '/warn:4', '/warnaserror+', '/codepage:65001', '/utf8output',
        "/out:$bin\VD.Launcher.exe", '/win32manifest:src\app.manifest', '/win32icon:ui\forge.ico',
        '/reference:System.dll,System.Core.dll,System.Drawing.dll,System.Management.dll,System.Windows.Forms.dll,System.Web.Extensions.dll',
        '/reference:System.IO.Compression.dll', "/resource:$bin\components.txt,VD.UI.components",
        "/reference:$vendor\Microsoft.Web.WebView2.Core.dll", "/reference:$vendor\Microsoft.Web.WebView2.WinForms.dll")
    foreach ($asset in 'index.html','launcher.css','launcher.js','hearth.svg','seal.svg') {
        $flags += "/resource:ui\$asset,VD.UI.$asset"
    }
    $sources = @(Get-ChildItem -LiteralPath '.\src' -Filter '*.cs' -File | ForEach-Object FullName)
    if (Test-Path -LiteralPath '.\src\GamePatchRunner.cs') { $flags += '/define:VD_EMBEDDED_RUNNER' }
    & $compiler @flags @sources
    if ($LASTEXITCODE -ne 0) { throw "csc exit code $LASTEXITCODE" }
    foreach ($file in 'Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll','WebView2Loader.dll','LICENSE.txt') {
        Copy-Item -LiteralPath (Join-Path $vendor $file) -Destination $bin -Force
    }
    Write-Output "Built $bin\VD.Launcher.exe (x64, .NET Framework 4.8, 0 warnings, 0 errors)"
}
finally {
    $env:TEMP = $oldTemp
    $env:TMP = $oldTmp
    Pop-Location
}
