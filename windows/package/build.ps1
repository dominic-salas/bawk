# Makes the installer and the Store's package in windows\dist. Needs uv, Inno Setup 6 and the
# Windows SDK. Usage: powershell -File package\build.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
function Check { if ($LASTEXITCODE) { throw "The last step failed with $LASTEXITCODE" } }

$version = [regex]::Match((Get-Content bawk\__init__.py -Raw), 'VERSION = "([\d.]+)"').Groups[1].Value
uv sync --locked --group build; Check
uv run --no-sync python ..\licenses\make_notices.py windows bawk\data\notices.txt; Check
if (Test-Path dist) { Remove-Item dist -Recurse -Force }
uv run --no-sync pyinstaller --noconfirm --distpath dist --workpath build package\bawk.spec; Check

$inno = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
& $inno /Qp "/DVersion=$version" package\bawk.iss; Check

$sdk = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\10.*\x64\makeappx.exe" |
    Sort-Object { [version]$_.Directory.Parent.Name } | Select-Object -Last 1
$tools = $sdk.DirectoryName
$stage = "build\store"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item $stage -ItemType Directory | Out-Null
Copy-Item package\images $stage\images -Recurse
(Get-Content package\AppxManifest.xml -Raw).Replace("@VERSION@", "$version.0") |
    Set-Content $stage\AppxManifest.xml -Encoding utf8
Push-Location $stage  # the index of the pictures, before the program's own files are there
& "$tools\makepri.exe" createconfig /cf ..\priconfig.xml /dq en-us /o | Out-Null; Check
& "$tools\makepri.exe" new /pr . /cf ..\priconfig.xml /mn AppxManifest.xml /of resources.pri /o | Out-Null; Check
Pop-Location
Copy-Item dist\Bawk\* $stage -Recurse
& "$tools\makeappx.exe" pack /d $stage /p "dist\Bawk-$version-store.msix" /o | Out-Null; Check

$sums = Get-ChildItem dist\Bawk-* -File | ForEach-Object {
    "$((Get-FileHash $_ -Algorithm SHA256).Hash.ToLower())  $($_.Name)"
}
[IO.File]::WriteAllText("$PWD\dist\SHA256SUMS.txt", ($sums -join "`n") + "`n")
Get-ChildItem dist -File | Format-Table Name, Length
