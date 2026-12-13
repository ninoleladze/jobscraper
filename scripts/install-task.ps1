# Registers a Windows scheduled task that runs run-daily.ps1 every evening.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\install-task.ps1 [-At 21:00]
# Remove: Unregister-ScheduledTask -TaskName JobScraper -Confirm:$false

param([string]$At = "21:00")

$script = Join-Path $PSScriptRoot "run-daily.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`""
$trigger = New-ScheduledTaskTrigger -Daily -At $At
# StartWhenAvailable: if the PC was off at that time, run as soon as it is on again.
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries `
    -AllowStartIfOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30)

Register-ScheduledTask -TaskName "JobScraper" -Action $action -Trigger $trigger -Settings $settings `
    -Description "Collect jobs.ge postings and match them against profile.toml" -Force | Out-Null
Write-Host "JobScraper will run every day at $At. Results: data\matches.txt"
