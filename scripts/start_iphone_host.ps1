<#
.SYNOPSIS
    Starts Sensei safely for iPhone 13 access over Tailscale HTTPS.

.DESCRIPTION
    1. Creates a WAL-safe verified SQLite backup in data\backups\
    2. Builds web\dist if missing (or when -Rebuild is passed)
    3. Ensures Ollama (:11434), FastAPI (:8000), and Vite preview (:4173) are running
    4. Configures `tailscale serve --bg http://127.0.0.1:4173`
    5. Once Tailscale HTTPS Serve succeeds, switches .env to COOKIE_SECURE=true and
       FRONTEND_URL=https://<machine>.<tailnet>.ts.net and restarts the backend if needed
#>

param(
    [switch]$Rebuild,
    [switch]$NoTailscale
)

$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Root

$PythonExe = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    throw "Virtual environment Python not found at $PythonExe"
}

function Test-TcpPort {
    param(
        [string]$HostName = "127.0.0.1",
        [int]$Port
    )
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $async = $client.BeginConnect($HostName, $Port, $null, $null)
        if (-not $async.AsyncWaitHandle.WaitOne(400, $false)) {
            return $false
        }
        $client.EndConnect($async) | Out-Null
        return $true
    }
    catch {
        return $false
    }
    finally {
        $client.Dispose()
    }
}

function Wait-HttpOk {
    param(
        [string]$Url,
        [int]$TimeoutSeconds = 20
    )
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
            if ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 400) {
                return $true
            }
        }
        catch {
            Start-Sleep -Milliseconds 400
        }
    }
    return $false
}

function Stop-PortListener {
    param([int]$Port)
    $conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if ($conns) {
        $pids = $conns | Select-Object -ExpandProperty OwningProcess -Unique
        foreach ($procId in $pids) {
            if ($procId -gt 0) {
                Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
            }
        }
        Start-Sleep -Milliseconds 500
    }
}

function Find-TailscaleExe {
    $cmd = Get-Command tailscale -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $defaultPath = "C:\Program Files\Tailscale\tailscale.exe"
    if (Test-Path $defaultPath) { return $defaultPath }
    return $null
}

function Find-OllamaExe {
    $cmd = Get-Command ollama -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $defaultPath = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
    if (Test-Path $defaultPath) { return $defaultPath }
    return $null
}

function Update-DotEnvKeys {
    param(
        [string]$EnvPath,
        [hashtable]$Desired
    )
    $lines = if (Test-Path $EnvPath) {
        [System.IO.File]::ReadAllLines($EnvPath)
    }
    else {
        @()
    }
    $seen = @{}
    $out = New-Object System.Collections.Generic.List[string]
    $changed = $false
    foreach ($line in $lines) {
        $replaced = $false
        foreach ($k in $Desired.Keys) {
            if ($line.StartsWith("$k=")) {
                $newLine = "$k=$($Desired[$k])"
                if ($line -ne $newLine) {
                    $changed = $true
                }
                $out.Add($newLine)
                $seen[$k] = $true
                $replaced = $true
                break
            }
        }
        if (-not $replaced) {
            $out.Add($line)
        }
    }
    foreach ($k in $Desired.Keys) {
        if (-not $seen.ContainsKey($k)) {
            $out.Add("$k=$($Desired[$k])")
            $changed = $true
        }
    }
    if ($changed) {
        $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($EnvPath, ($out -join "`n") + "`n", $utf8NoBom)
    }
    return $changed
}

function Start-BackendServer {
    param([string]$LogDir)
    Start-Process -FilePath $PythonExe `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
        -WorkingDirectory $Root `
        -RedirectStandardOutput (Join-Path $LogDir "backend.out.log") `
        -RedirectStandardError (Join-Path $LogDir "backend.err.log") `
        -WindowStyle Hidden
    if (-not (Wait-HttpOk -Url "http://127.0.0.1:8000/health" -TimeoutSeconds 20)) {
        throw "FastAPI backend failed to respond at http://127.0.0.1:8000/health. Check data\logs\backend.err.log"
    }
}

Write-Host "==> [1/5] Backing up SQLite database..." -ForegroundColor Cyan
& $PythonExe (Join-Path $Root "scripts\backup_db.py")
if ($LASTEXITCODE -ne 0) {
    throw "Database backup failed. Aborting startup to protect data."
}

$DistIndex = Join-Path $Root "web\dist\index.html"
if ($Rebuild -or -not (Test-Path $DistIndex)) {
    Write-Host "==> [2/5] Building production PWA frontend..." -ForegroundColor Cyan
    Push-Location (Join-Path $Root "web")
    try {
        npm run build
        if ($LASTEXITCODE -ne 0) {
            throw "Frontend build failed."
        }
    }
    finally {
        Pop-Location
    }
}
else {
    Write-Host "==> [2/5] Using existing web\dist build (pass -Rebuild to force rebuild)." -ForegroundColor Cyan
}

$LogDir = Join-Path $Root "data\logs"
New-Item -ItemType Directory -Path $LogDir -Force | Out-Null

Write-Host "==> [3/5] Ensuring Ollama, FastAPI, and Vite preview are running..." -ForegroundColor Cyan
if (-not (Test-TcpPort -Port 11434)) {
    $OllamaExe = Find-OllamaExe
    if ($OllamaExe) {
        Start-Process -FilePath $OllamaExe -ArgumentList "serve" `
            -RedirectStandardOutput (Join-Path $LogDir "ollama.out.log") `
            -RedirectStandardError (Join-Path $LogDir "ollama.err.log") `
            -WindowStyle Hidden
        if (-not (Wait-HttpOk -Url "http://127.0.0.1:11434/api/tags" -TimeoutSeconds 15)) {
            Write-Warning "Ollama started but did not respond within 15s."
        }
    }
    else {
        Write-Warning "Ollama executable not found. Chat will stay offline until Ollama starts."
    }
}

if (-not (Test-TcpPort -Port 8000)) {
    Start-BackendServer -LogDir $LogDir
}

if ($Rebuild -and (Test-TcpPort -Port 4173)) {
    Stop-PortListener -Port 4173
}

if (-not (Test-TcpPort -Port 4173)) {
    $NodeCmd = Get-Command node -ErrorAction SilentlyContinue
    if (-not $NodeCmd) {
        throw "Node.js executable not found in PATH."
    }
    $ViteBin = Join-Path $Root "web\node_modules\vite\bin\vite.js"
    Start-Process -FilePath $NodeCmd.Source `
        -ArgumentList "`"$ViteBin`"", "preview", "--host", "127.0.0.1", "--port", "4173", "--strictPort" `
        -WorkingDirectory (Join-Path $Root "web") `
        -RedirectStandardOutput (Join-Path $LogDir "frontend.out.log") `
        -RedirectStandardError (Join-Path $LogDir "frontend.err.log") `
        -WindowStyle Hidden
    if (-not (Wait-HttpOk -Url "http://127.0.0.1:4173/" -TimeoutSeconds 15)) {
        throw "Vite preview server failed to respond at http://127.0.0.1:4173/. Check data\logs\frontend.err.log"
    }
}

Write-Host "==> [4/5] Checking Tailscale identity..." -ForegroundColor Cyan
$TailscaleExe = Find-TailscaleExe
$DnsName = $null
$TailscaleLoggedOut = $false

if ($TailscaleExe -and -not $NoTailscale) {
    $rawJson = & $TailscaleExe status --json 2>$null
    if ($LASTEXITCODE -eq 0 -and $rawJson) {
        try {
            $tsStatus = $rawJson | ConvertFrom-Json
            if ($tsStatus.BackendState -eq "Running" -and $tsStatus.Self -and $tsStatus.Self.DNSName) {
                $DnsName = ($tsStatus.Self.DNSName.ToString()).TrimEnd('.')
            }
            elseif ($tsStatus.BackendState -eq "NeedsLogin" -or $tsStatus.BackendState -eq "Stopped") {
                $TailscaleLoggedOut = $true
            }
        }
        catch {
            $TailscaleLoggedOut = $true
        }
    }
    else {
        $TailscaleLoggedOut = $true
    }
}

Write-Host "==> [5/5] Configuring Tailscale HTTPS serve..." -ForegroundColor Cyan
if ($DnsName -and -not $NoTailscale) {
    $tsOut = Join-Path $LogDir "tailscale_serve.out.log"
    $tsErr = Join-Path $LogDir "tailscale_serve.err.log"
    $tsProc = Start-Process -FilePath $TailscaleExe `
        -ArgumentList "serve", "--bg", "http://127.0.0.1:4173" `
        -RedirectStandardOutput $tsOut `
        -RedirectStandardError $tsErr `
        -WindowStyle Hidden `
        -PassThru

    $finished = $tsProc.WaitForExit(8000)
    $serveOutput = ""
    if (Test-Path $tsOut) { $serveOutput += (Get-Content $tsOut -Raw -ErrorAction SilentlyContinue) }
    if (Test-Path $tsErr) { $serveOutput += "`n" + (Get-Content $tsErr -Raw -ErrorAction SilentlyContinue) }

    if (-not $finished) {
        Stop-Process -Id $tsProc.Id -Force -ErrorAction SilentlyContinue
        Write-Host ""
        Write-Warning "Tailscale Serve needs one-time activation on your tailnet."
        if ($serveOutput.Trim()) {
            Write-Host $serveOutput.Trim() -ForegroundColor Yellow
        }
        Write-Host "After enabling Serve at the link above, re-run: .\scripts\start_iphone_host.ps1" -ForegroundColor Cyan
        Write-Host "Local production preview running at: http://127.0.0.1:4173/login" -ForegroundColor Gray
    }
    elseif ($tsProc.ExitCode -ne 0) {
        Write-Host ""
        Write-Warning "tailscale serve exited with code $($tsProc.ExitCode)."
        if ($serveOutput.Trim()) {
            Write-Host $serveOutput.Trim() -ForegroundColor Yellow
        }
        Write-Host "Local production preview running at: http://127.0.0.1:4173/login" -ForegroundColor Gray
    }
    else {
        $TargetUrl = "https://$DnsName"
        $envChanged = Update-DotEnvKeys -EnvPath (Join-Path $Root ".env") -Desired @{
            "FRONTEND_URL"  = $TargetUrl
            "COOKIE_SECURE" = "true"
        }
        if ($envChanged) {
            Write-Host "    Updated .env FRONTEND_URL=$TargetUrl and COOKIE_SECURE=true" -ForegroundColor Green
            Stop-PortListener -Port 8000
            Start-BackendServer -LogDir $LogDir
        }
        Write-Host ""
        Write-Host "============================================================" -ForegroundColor Green
        Write-Host " Sensei is ready for your iPhone 13!" -ForegroundColor Green
        Write-Host "============================================================" -ForegroundColor Green
        Write-Host " Open Safari on your iPhone 13 (with Tailscale ON):" -ForegroundColor White
        Write-Host "   https://$DnsName/login" -ForegroundColor Yellow
        Write-Host ""
        Write-Host " Install as an app:" -ForegroundColor White
        Write-Host "   Tap Share (square + up arrow) -> Add to Home Screen" -ForegroundColor Gray
        Write-Host "============================================================" -ForegroundColor Green
    }
}
else {
    Write-Host ""
    Write-Host "Local production preview running at: http://127.0.0.1:4173/login" -ForegroundColor Yellow
    if ($TailscaleExe -and ($TailscaleLoggedOut -or -not $DnsName) -and -not $NoTailscale) {
        Write-Host ""
        Write-Host "Next steps to enable iPhone 13 access:" -ForegroundColor Cyan
        Write-Host "  1. Sign into Tailscale on this PC: & `"$TailscaleExe`" up" -ForegroundColor White
        Write-Host "  2. In Tailscale Admin -> DNS, enable MagicDNS and HTTPS Certificates." -ForegroundColor White
        Write-Host "  3. Sign into the Tailscale iOS app on your iPhone 13 with the SAME account." -ForegroundColor White
        Write-Host "  4. Re-run: .\scripts\start_iphone_host.ps1" -ForegroundColor White
    }
}
