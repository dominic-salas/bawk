# Installs the Store's package that build.ps1 made, signed for this machine alone, and starts it.
# For a test machine only, as an administrator: it trusts a certificate made here, and removes Bawk and its settings.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$out = (New-Item dist\try -ItemType Directory -Force).FullName
function Check($name, $true_) { if (-not $true_) { throw "Failed: $name" } else { "ok   $name" } }
function Wait-For($name, [scriptblock]$true_, $seconds) {
    $until = (Get-Date).AddSeconds($seconds)
    while (-not (& $true_) -and (Get-Date) -lt $until) { Start-Sleep 1 }
    Check $name (& $true_)
}

$kits = "${env:ProgramFiles(x86)}\Windows Kits\10"
$signtool = Get-ChildItem "$kits\bin\10.*\x64\signtool.exe" |
    Sort-Object { [version]$_.Directory.Parent.Name } | Select-Object -Last 1
$identity = ([xml](Get-Content package\AppxManifest.xml -Raw)).Package.Identity
$package = "$env:TEMP\bawk-try.msix"
Copy-Item dist\Bawk-*-store.msix $package -Force
$certificate = New-SelfSignedCertificate -Type Custom -Subject $identity.Publisher -KeyUsage DigitalSignature `
    -CertStoreLocation Cert:\CurrentUser\My -NotAfter (Get-Date).AddDays(1) `
    -TextExtension @("2.5.29.37={text}1.3.6.1.5.5.7.3.3", "2.5.29.19={text}")
Export-Certificate -Cert $certificate -FilePath "$env:TEMP\bawk-try.cer" | Out-Null
Import-Certificate "$env:TEMP\bawk-try.cer" -CertStoreLocation Cert:\LocalMachine\TrustedPeople | Out-Null
& $signtool.FullName sign /q /fd SHA256 /sha1 $certificate.Thumbprint $package
Check "the package can be signed" ($LASTEXITCODE -eq 0)

Remove-Item $env:LOCALAPPDATA\Bawk -Recurse -Force -ErrorAction SilentlyContinue
Add-AppxPackage $package
$app = Get-AppxPackage $identity.Name
Check "the package installs" $app
"     $($app.PackageFullName), family $($app.PackageFamilyName)"
$data = "$env:LOCALAPPDATA\Packages\$($app.PackageFamilyName)\LocalState"
Start-Process "shell:AppsFolder\$($app.PackageFamilyName)!Bawk"
Wait-For "it starts, and keeps its files in its own folder" { Test-Path $data\status.json } 60
Check "it left nothing in the other version's folder" (-not (Test-Path $env:LOCALAPPDATA\Bawk))
Start-Sleep 8
Check "the window is open" (Get-Process Bawk | Where-Object MainWindowTitle -eq "Bawk")
Get-Content $data\*.log
Invoke-CommandInDesktopPackage -PackageFamilyName $app.PackageFamilyName -AppId Bawk `
    -Command "$($app.InstallLocation)\Bawk.exe" -Args "--quit"
Wait-For "--quit ends it" { -not (Get-Process Bawk -ErrorAction SilentlyContinue) } 30
Remove-AppxPackage $app.PackageFullName
Wait-For "removing it removes its files too" { -not (Test-Path $data) } 30

$kit = "$kits\App Certification Kit\appcert.exe"
if (Test-Path $kit) {
    $report = "$out\certification.xml"
    $test = Start-Process $kit -ArgumentList "test", "-appxpackagepath", $package, "-reportoutputpath", $report -PassThru -NoNewWindow
    if (-not $test.WaitForExit(900000)) { $test.Kill(); "     the certification kit took too long" }
    elseif (Test-Path $report) {
        $result = [xml](Get-Content $report -Raw)
        "     certification kit: $($result.REPORT.OVERALL_RESULT)"
        $result.SelectNodes("//TEST") | Where-Object { $_.RESULT.InnerText -ne "PASS" } |
            ForEach-Object { "     $($_.RESULT.InnerText) $($_.NAME) $($_.MESSAGES.MESSAGE.TEXT -join ' | ')" }
    }
}
