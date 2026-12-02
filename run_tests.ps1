# run_tests.ps1 - run the whole SIS 4 experiment headless, on 127.0.0.1 only.
#
# Usage (from the project folder, in Windows PowerShell):
#     powershell -ExecutionPolicy Bypass -File .\run_tests.ps1
#
# What it does:
#   1. records the machine and software versions in results\environment.txt
#   2. records the SHA-256 of report\prediction.md (proof it was not edited later)
#   3. starts target.py in the background
#   4. runs Locust headless at 20, 50, 100, 150 and 200 users, 60 s each,
#      with a 10 s cooldown between runs, writing CSV files to results\
#   5. stops target.py
#   6. prints the results table (summarize.py)

param(
    [int[]]$Users = @(20, 50, 100, 150, 200),
    [string]$RunTime = "60s",
    [int]$CooldownSeconds = 10
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
New-Item -ItemType Directory -Force results | Out-Null

# Spawn rates from the Week 12 handout table
$spawnRate = @{ 20 = 5; 50 = 10; 100 = 20; 150 = 25; 200 = 50 }

# 1. environment record
$cpu = Get-CimInstance Win32_Processor
$os  = Get-CimInstance Win32_OperatingSystem
$ram = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
$envLines = @(
    "Recorded:        $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz')",
    "OS:              $($os.Caption) $($os.Version)",
    "CPU:             $($cpu.Name) ($($cpu.NumberOfCores) cores, $($cpu.NumberOfLogicalProcessors) logical)",
    "RAM:             $ram GB",
    "Python:          $(python --version 2>&1)",
    "Locust:          $((python -m locust --version 2>$null | Select-Object -First 1))",
    "Target:          target.py --workers 5 --list-seconds 0.05 --detail-seconds 0.08 on 127.0.0.1:8000",
    "Load generator:  Locust, same machine, single process",
    "Run time:        $RunTime per level, stats reset after ramp-up (--reset-stats), cooldown ${CooldownSeconds}s",
    "Levels:          $($Users -join ', ') users"
)
$envLines | Set-Content -Encoding utf8 results\environment.txt

# 2. prediction hash
$hash = (Get-FileHash report\prediction.md -Algorithm SHA256).Hash
"$hash  report/prediction.md  (recorded $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz'), before the first load test)" |
    Set-Content -Encoding utf8 results\prediction_sha256.txt

# 3. start the target
$target = Start-Process python -ArgumentList "target.py" -PassThru -WindowStyle Hidden
Start-Sleep -Seconds 2
try {
    $probe = Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/items -TimeoutSec 5
    if ($probe.StatusCode -ne 200) { throw "target answered $($probe.StatusCode)" }

    # 4. the load levels
    foreach ($u in $Users) {
        $rate = if ($spawnRate.ContainsKey($u)) { $spawnRate[$u] } else { [math]::Max(1, [int]($u / 4)) }
        $prefix = "results\users_{0:D3}" -f $u
        Write-Host "=== $u users, spawn rate $rate, $RunTime ==="
        python -m locust -f locustfile.py --host http://127.0.0.1:8000 `
            --headless --users $u --spawn-rate $rate --run-time $RunTime `
            --reset-stats --only-summary --csv $prefix --csv-full-history `
            --loglevel WARNING
        Write-Host "cooldown ${CooldownSeconds}s"
        Start-Sleep -Seconds $CooldownSeconds
    }
}
finally {
    # 5. always stop the target
    Stop-Process -Id $target.Id -Force -ErrorAction SilentlyContinue
    Write-Host "target stopped"
}

# 6. summary table
python summarize.py
