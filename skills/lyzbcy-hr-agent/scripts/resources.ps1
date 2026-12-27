# Optional local snapshot for Windows. No paths, process names or device IDs.
param([switch]$Test)
$ErrorActionPreference = 'Stop'

function ThermalGrade($zone, $gpu, $throttled) {
    # Scheduling hints, not hardware specifications.
    if ($throttled -or $zone -ge 90 -or $gpu -ge 86) { return 'reduce' }
    if ($zone -ge 80 -or $gpu -ge 80) { return 'recheck' }
    if ($null -eq $zone -or $null -eq $gpu) { return 'partial' }
    if ($zone -lt 75 -and $gpu -lt 75) { return 'cool' }
    return 'watch'
}

function SpaceGrade($free, $total) {
    if ($null -eq $free -or $total -le 0) { return 'unknown' }
    if ($free -lt 10GB -or $free / $total -lt 0.05) { return 'critical' }
    if ($free -lt 25GB -or $free / $total -lt 0.10) { return 'low' }
    return 'ok'
}

if ($Test) {
    if ((ThermalGrade 56 40 $false) -ne 'cool' -or
        (ThermalGrade 75 55 $false) -ne 'watch' -or
        (ThermalGrade $null 80 $false) -ne 'recheck' -or
        (ThermalGrade 55 86 $false) -ne 'reduce' -or
        (ThermalGrade 90 $null $false) -ne 'reduce' -or
        (ThermalGrade $null $null $true) -ne 'reduce' -or
        (ThermalGrade 55 $null $false) -ne 'partial' -or
        (SpaceGrade 0 100GB) -ne 'critical' -or
        (SpaceGrade 40GB 1TB) -ne 'critical' -or
        (SpaceGrade 25GB 500GB) -ne 'low' -or
        (SpaceGrade 20GB 100GB) -ne 'low' -or
        (SpaceGrade $null 100GB) -ne 'unknown' -or
        (SpaceGrade 25GB 250GB) -ne 'ok') { throw 'Grade test failed' }
    'PASS: thermal and disk grades'
    return
}

$zone = $gpu = $cpu = $ram = $gpuLoad = $zoneFlags = $gpuThrottle = $null
try {
    $zones = @(Get-CimInstance Win32_PerfFormattedData_Counters_ThermalZoneInformation -OperationTimeoutSec 3)
    $values = foreach ($z in $zones) {
        if ($z.HighPrecisionTemperature -gt 2731 -and $z.HighPrecisionTemperature -lt 4032) {
            [math]::Round($z.HighPrecisionTemperature / 10.0 - 273.15, 1)
        } elseif ($z.Temperature -gt 273 -and $z.Temperature -lt 403) {
            [math]::Round($z.Temperature - 273.15, 1)
        }
    }
    $zone = ($values | Measure-Object -Maximum).Maximum
    $zoneFlags = ($zones | Measure-Object ThrottleReasons -Maximum).Maximum
} catch {}
try {
    $lines = & "$env:SystemRoot\System32\nvidia-smi.exe" --query-gpu=temperature.gpu,utilization.gpu,clocks_event_reasons.sw_thermal_slowdown,clocks_event_reasons.hw_thermal_slowdown --format=csv,noheader,nounits 2>$null
    $known = $true
    foreach ($line in $lines) {
        $f = $line -split ',\s*'
        if ($f[0] -match '^\d+$' -and [int]$f[0] -gt 0 -and [int]$f[0] -lt 130) {
            if ($null -eq $gpu -or [int]$f[0] -gt $gpu) { $gpu = [int]$f[0] }
        }
        if ($f[1] -match '^\d+$' -and ($null -eq $gpuLoad -or [int]$f[1] -gt $gpuLoad)) {
            $gpuLoad = [int]$f[1]
        }
        if ($f[2] -eq 'Active' -or $f[3] -eq 'Active') { $gpuThrottle = $true }
        if ($f[2] -ne 'Not Active' -or $f[3] -ne 'Not Active') { $known = $false }
    }
    if ($lines -and $known) { $gpuThrottle = $false }
} catch {}
try {
    $cpu = (Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'" -OperationTimeoutSec 3).PercentProcessorTime
} catch {}
try {
    $os = Get-CimInstance Win32_OperatingSystem -OperationTimeoutSec 3
    $ram = [math]::Round(100 * (1 - $os.FreePhysicalMemory / $os.TotalVisibleMemorySize), 1)
} catch {}
$disks = $null
try {
    $disks = @(foreach ($d in (Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' -OperationTimeoutSec 3)) {
        $free = if ($null -ne $d.FreeSpace) { [math]::Round($d.FreeSpace / 1GB, 2) }
        $pct = if ($d.Size -gt 0 -and $null -ne $d.FreeSpace) { [math]::Round(100 * $d.FreeSpace / $d.Size, 2) }
        [ordered]@{ drive=$d.DeviceID; freeGiB=$free; freePct=$pct; status=(SpaceGrade $d.FreeSpace $d.Size) }
    })
} catch {}
[ordered]@{
    at=[DateTimeOffset]::Now.ToString('o')
    grade=(ThermalGrade $zone $gpu ($gpuThrottle -or $zoneFlags -gt 0))
    zoneC=$zone; gpuC=$gpu; zoneFlags=$zoneFlags; gpuThermalThrottle=$gpuThrottle
    cpuPct=$cpu; gpuPct=$gpuLoad; ramPct=$ram; disks=$disks
} | ConvertTo-Json -Compress -Depth 4
