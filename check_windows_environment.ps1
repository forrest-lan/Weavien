$ErrorActionPreference = 'Continue'
$checks = [System.Collections.Generic.List[object]]::new()
function Add-Check([string]$Name, [bool]$Ok, [string]$Detail) {
    $checks.Add([pscustomobject]@{ Check = $Name; Result = $(if ($Ok) { 'PASS' } else { 'MISSING/REVIEW' }); Detail = $Detail })
}

$isWindows = [System.Environment]::OSVersion.Platform -eq [System.PlatformID]::Win32NT
Add-Check 'Windows' $isWindows ([System.Environment]::OSVersion.VersionString)

$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) { $python = Get-Command py -ErrorAction SilentlyContinue }
if ($python) {
    $pyInfo = & $python.Source -c "import platform,sys; print(f'{sys.version.split()[0]} | {platform.architecture()[0]} | {sys.executable}')" 2>&1
    $pyOk = ($LASTEXITCODE -eq 0)
    Add-Check 'Python' $pyOk ([string]$pyInfo)
    if ($pyOk) {
        $moduleInfo = & $python.Source -c "import importlib.util as u; print('pywebview='+str(bool(u.find_spec('webview')))+'; pythonnet='+str(bool(u.find_spec('clr')))+'; send2trash='+str(bool(u.find_spec('send2trash'))))" 2>&1
        Add-Check 'Python modules' ($LASTEXITCODE -eq 0 -and ([string]$moduleInfo -match 'pywebview=True') -and ([string]$moduleInfo -match 'pythonnet=True') -and ([string]$moduleInfo -match 'send2trash=True')) ([string]$moduleInfo)
    }
} else {
    Add-Check 'Python' $false 'Python executable was not found on PATH.'
}

$release = $null
try { $release = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full' -Name Release -ErrorAction Stop).Release } catch {}
$netOk = ($null -ne $release -and [int]$release -ge 528040)
Add-Check '.NET Framework 4.8+' $netOk $(if ($release) { "Release registry value: $release" } else { 'Registry release value not found.' })

$wv2 = @()
foreach ($hive in @('HKLM:\SOFTWARE\Microsoft\EdgeUpdate\Clients','HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients','HKCU:\SOFTWARE\Microsoft\EdgeUpdate\Clients')) {
    if (Test-Path $hive) {
        $wv2 += Get-ChildItem $hive -ErrorAction SilentlyContinue | ForEach-Object {
            try { Get-ItemProperty $_.PSPath -ErrorAction Stop } catch {}
        } | Where-Object { $_.name -like '*WebView2 Runtime*' }
    }
}
$wv2Version = ($wv2 | Select-Object -First 1).pv
Add-Check 'Microsoft Edge WebView2 Runtime' ([bool]$wv2Version) $(if ($wv2Version) { "Detected version: $wv2Version" } else { 'Not detected in standard EdgeUpdate registry locations; verify installation.' })

$checks | Format-Table -AutoSize -Wrap
if ($checks.Where({ $_.Result -ne 'PASS' }).Count -gt 0) {
    Write-Host 'Some checks need attention. This script only reads environment information; it does not install or change system settings.' -ForegroundColor Yellow
    exit 1
}
Write-Host 'Environment checks passed. Application behavior still requires the GUI test steps.' -ForegroundColor Green
