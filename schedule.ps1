param([ValidateSet('Install', 'Status', 'Remove')][string]$Action = 'Status')
$ErrorActionPreference = 'Stop'
$name = 'Lucky Desk Hourly'
$script = Join-Path $PSScriptRoot 'hourly.py'
$existing = Get-ScheduledTask -TaskName $name -TaskPath '\' -ErrorAction SilentlyContinue
if ($existing -and $existing.Actions.Arguments -ne ('-X utf8 "{0}"' -f $script)) {
    throw 'A different task already uses this name. Check the path in Task Scheduler.'
}
if ($Action -eq 'Remove') {
    if ($existing) { Unregister-ScheduledTask -InputObject $existing -Confirm:$false }
    return
}
if ($Action -eq 'Install') {
    $python = (Get-Command pythonw.exe -CommandType Application | Select-Object -First 1).Source
    $user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    $run = New-ScheduledTaskAction -Execute $python -Argument ('-X utf8 "{0}"' -f $script) -WorkingDirectory $PSScriptRoot
    $now = Get-Date
    $first = $now.Date.AddHours($now.Hour).AddMinutes(5)
    if ($first -le $now) { $first = $first.AddHours(1) }
    $timer = New-ScheduledTaskTrigger -Once -At $first -RepetitionInterval (New-TimeSpan -Hours 1)
    $login = New-ScheduledTaskTrigger -AtLogOn -User $user
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    $options = @{
        StartWhenAvailable = $true
        MultipleInstances = 'IgnoreNew'
        AllowStartIfOnBatteries = $true
        DontStopIfGoingOnBatteries = $true
        ExecutionTimeLimit = New-TimeSpan -Minutes 8
    }
    $settings = New-ScheduledTaskSettingsSet @options
    $desc = 'Collect Lucky Desk public listings at login and hourly.'
    Register-ScheduledTask -TaskName $name -Action $run -Trigger @($timer, $login) -Principal $principal -Settings $settings -Description $desc -Force | Out-Null
    Start-ScheduledTask -TaskName $name
}
if ($Action -eq 'Status' -and !$existing) {
    Write-Output 'Lucky Desk Hourly is not installed.'
} else {
    Get-ScheduledTaskInfo -TaskName $name | Select-Object TaskName, LastRunTime, LastTaskResult, NextRunTime
}
