# Installs what build.ps1 made and uses it the way a person would, with a computer voice instead of a
# microphone. For a test machine only: it types into Notepad, and removes Bawk with all its data.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$out = New-Item dist\try -ItemType Directory -Force
function Check($name, $true_) { if (-not $true_) { throw "Failed: $name" } else { "ok   $name" } }

$app = "$env:LOCALAPPDATA\Programs\Bawk"
$run = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
function Install {
    $setup = Get-Item dist\Bawk-*-setup.exe
    $done = Start-Process $setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/LOG=$out\setup.log" -Wait -PassThru
    Check "the installer ends well" ($done.ExitCode -eq 0)
}
Install
Check "the program is there" (Test-Path $app\Bawk.exe)
foreach ($needed in "vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll", "msvcp140_1.dll") {
    # Without them the speech model starts only where another program has brought them.
    Check "$needed is in it" (Get-ChildItem $app -Recurse -Filter $needed)
}
Check "it starts with Windows" ((Get-ItemProperty $run).Bawk -like "*--background")

# Room for the pictures, where Windows lets it be set.
try { Set-DisplayResolution -Width 1920 -Height 1080 -Force } catch { "     the screen keeps its size" }

Add-Type -AssemblyName System.Speech
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
$kind = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo 16000, Sixteen, Mono
$long = "I looked at the numbers again. Sales went up in March, and they fell a little in April. " +
    "I think we should wait for the May numbers before we decide. " +
    "Otherwise we may order too much and pay for storage all summer."
foreach ($said in @{ first = "I need to order three lamps on Friday."; second = "Undo that."; counted = "Test one two three test test test."; long = $long }.GetEnumerator()) {
    $voice.SetOutputToWaveFile("$out\$($said.Key).wav", $kind)
    $voice.Speak($said.Value)
}
$voice.SetOutputToNull()

$env:PYTHONPATH = "."
uv run --no-sync python package\try.py "$app\Bawk.exe" $out ..\model
Check "using it" ($LASTEXITCODE -eq 0)

# An update over a Bawk that runs, and then the uninstaller.
Start-Process $app\Bawk.exe -ArgumentList "--background"
Start-Sleep 6
Check "it runs" (Get-Process Bawk -ErrorAction SilentlyContinue)
New-Item $app\_internal\left-over.txt | Out-Null
Install
Check "the update ended the old one" (-not (Get-Process Bawk -ErrorAction SilentlyContinue))
Check "old program files are gone" (-not (Test-Path $app\_internal\left-over.txt))
Start-Process $app\Bawk.exe -ArgumentList "--background"
Start-Sleep 6
Start-Process $app\unins000.exe -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES" -Wait
Start-Sleep 4
Check "the program is gone" (-not (Test-Path $app\Bawk.exe))
Check "it no longer starts with Windows" (-not (Get-ItemProperty $run).Bawk)
Check "settings are kept unless asked" (Test-Path $env:LOCALAPPDATA\Bawk\settings.json)
Remove-Item $env:LOCALAPPDATA\Bawk -Recurse -Force
