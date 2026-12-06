param([switch]$StartOnly)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$script = Join-Path $PSScriptRoot 'cloudflare_keepalive.py'
$runtime = Join-Path $projectRoot '.runtime'
New-Item -ItemType Directory -Force -Path $runtime | Out-Null

if (-not $StartOnly) {
    $action = New-ScheduledTaskAction -Execute $python -Argument ('"' + $script + '" --watch') -WorkingDirectory $projectRoot
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name)
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    Register-ScheduledTask -TaskName 'MentalSkillsPlayground-CloudflareKeepalive' -Action $action -Trigger $trigger -Settings $settings -Description 'Keeps Mental Skills Playground permanent Cloudflare URL (https://mental-skills-playground.chef-mind.workers.dev) connected to localhost:8010.' -Force | Out-Null
    Start-ScheduledTask -TaskName 'MentalSkillsPlayground-CloudflareKeepalive'
    Write-Output 'Registered and started Scheduled Task: MentalSkillsPlayground-CloudflareKeepalive'
} else {
    Start-Process -FilePath $python -ArgumentList @($script, '--watch') -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtime 'keepalive.out.log') -RedirectStandardError (Join-Path $runtime 'keepalive.err.log') | Out-Null
    Write-Output 'Started Mental Skills Playground Cloudflare keepalive in background.'
}
