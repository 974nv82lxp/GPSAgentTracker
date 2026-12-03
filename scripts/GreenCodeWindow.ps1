param(
    [string]$BaseUrl = "http://127.0.0.1:8000",
    [ValidateRange(1, 60)]
    [int]$PollSeconds = 2,
    [switch]$ReplayExistingEvents
)

$ErrorActionPreference = "Stop"

# ------------------------------------------------------------
# SERVER ADDRESS VALIDATION
# ------------------------------------------------------------

try {
    $baseUri = [System.Uri]::new($BaseUrl, [System.UriKind]::Absolute)
}
catch {
    throw "Invalid server address: $BaseUrl"
}

if ($baseUri.Scheme -notin @("http", "https")) {
    throw "Only HTTP and HTTPS server addresses are supported."
}

if ($baseUri.Query -or $baseUri.Fragment) {
    throw "The server address must not contain a query string or fragment."
}

if ($baseUri.Scheme -eq "http" -and -not $baseUri.IsLoopback) {
    throw "Remote server connections require HTTPS. HTTP is allowed only for localhost."
}

$BaseUrl = $baseUri.GetLeftPart([System.UriPartial]::Authority) +
    $baseUri.AbsolutePath.TrimEnd("/")

# ------------------------------------------------------------
# CONSOLE CONFIGURATION
# ------------------------------------------------------------

try {
    $Host.UI.RawUI.WindowTitle = "GPSAgentTracker - Proximity Alerts"
    $Host.UI.RawUI.BackgroundColor = "DarkGreen"
    $Host.UI.RawUI.ForegroundColor = "White"
    Clear-Host
}
catch {
    # Continue if the host does not support console configuration.
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor White
Write-Host "             GPS AGENT TRACKER - ALERT MONITOR" -ForegroundColor White
Write-Host "============================================================" -ForegroundColor White
Write-Host ""

Write-Host "SERVER: $BaseUrl" -ForegroundColor White
Write-Host "PROXIMITY RADIUS: 5 metres" -ForegroundColor Yellow
Write-Host "GPS accuracy requirement: 20 metres or better" -ForegroundColor White
Write-Host "Maximum reading age: 60 seconds" -ForegroundColor White
Write-Host "Polling interval: $PollSeconds seconds" -ForegroundColor White

if ($ReplayExistingEvents) {
    Write-Host "EVENT MODE: Replay existing events" -ForegroundColor Yellow
}
else {
    Write-Host "EVENT MODE: New events only" -ForegroundColor Green
}

Write-Host ""
Write-Host "IMPORTANT: A proximity warning is NOT confirmation of collision." -ForegroundColor Yellow
Write-Host ""

# ------------------------------------------------------------
# COMPANY AUTHENTICATION
# ------------------------------------------------------------

$credential = Get-Credential -Message "Enter your GPSAgentTracker company login"

if ($null -eq $credential) {
    Write-Host "Login cancelled." -ForegroundColor Red
    exit 1
}

$email = $credential.UserName
$password = $credential.GetNetworkCredential().Password
$credential = $null

$session = New-Object Microsoft.PowerShell.Commands.WebRequestSession

$loginBody = @{
    email = $email
    password = $password
} | ConvertTo-Json -Compress

$password = $null

try {
    Write-Host "Connecting to server..." -ForegroundColor White

    $login = Invoke-RestMethod `
        -Uri "$BaseUrl/api/company-auth/login" `
        -Method Post `
        -Body $loginBody `
        -ContentType "application/json" `
        -WebSession $session `
        -TimeoutSec 20

    $loginBody = $null

    if (-not $login.authenticated) {
        throw "The server did not confirm authentication."
    }

    Write-Host "Company login successful." -ForegroundColor Green

    # --------------------------------------------------------
    # INITIAL EVENT CURSOR
    # --------------------------------------------------------

    if ($ReplayExistingEvents) {
        $cursor = [long]0

        Write-Host "Previous events will be retrieved." -ForegroundColor Yellow
    }
    else {
        $latest = Invoke-RestMethod `
            -Uri "$BaseUrl/api/company/proximity/events/latest-id" `
            -Method Get `
            -WebSession $session `
            -TimeoutSec 20

        $cursor = [long]$latest.latest_id

        Write-Host "Existing events skipped." -ForegroundColor Gray
    }

    Write-Host ""
    Write-Host "Monitoring started." -ForegroundColor Green
    Write-Host "Starting cursor: $cursor" -ForegroundColor Gray
    Write-Host "Maximum events per request: 500" -ForegroundColor Gray
    Write-Host ""
    Write-Host "Press Ctrl+C to stop monitoring." -ForegroundColor White
    Write-Host ""

    $running = $true

    # --------------------------------------------------------
    # EVENT MONITORING LOOP
    # --------------------------------------------------------

    while ($running) {

        try {
            $events = @(
                Invoke-RestMethod `
                    -Uri "$BaseUrl/api/company/proximity/events?after_id=$cursor&limit=500" `
                    -Method Get `
                    -WebSession $session `
                    -TimeoutSec 20
            )

            foreach ($event in $events) {

                $eventId = [long]$event.id

                # Ignore an event already processed.
                if ($eventId -le $cursor) {
                    continue
                }

                $recordedTime = [DateTimeOffset]::Parse(
                    [string]$event.recorded_at
                ).ToLocalTime().ToString("yyyy-MM-dd HH:mm:ss zzz")

                $agentA = "$($event.agent_low_name) [$($event.agent_low_code)]"
                $agentB = "$($event.agent_high_name) [$($event.agent_high_code)]"

                $distance = "{0:N2}" -f [double]$event.distance_meters

                # ------------------------------------------------
                # ENTER EVENT
                # ------------------------------------------------

                if ($event.event_type -eq "ENTER") {

                    Write-Host ""
                    Write-Host "!!!!!!!!!!!!!!!! PROXIMITY WARNING !!!!!!!!!!!!!!!!" -ForegroundColor Green

                    Write-Host "TWO AGENTS HAVE ENTERED THE 5-METRE ZONE" -ForegroundColor Green

                    Write-Host ""
                    Write-Host "Agent 1: $agentA" -ForegroundColor White
                    Write-Host "Agent 2: $agentB" -ForegroundColor White

                    Write-Host "Distance: $distance metres" -ForegroundColor White

                    Write-Host "Triggered by: $($event.trigger_agent_name) [$($event.trigger_agent_code)]" -ForegroundColor White

                    Write-Host "Time: $recordedTime" -ForegroundColor White

                    Write-Host ""
                    Write-Host "WARNING: PROXIMITY ONLY - NOT A CONFIRMED COLLISION" -ForegroundColor Yellow

                    Write-Host "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!" -ForegroundColor Green
                    Write-Host ""
                }

                # ------------------------------------------------
                # EXIT EVENT
                # ------------------------------------------------

                elseif ($event.event_type -eq "EXIT") {

                    Write-Host ""
                    Write-Host "PROXIMITY ZONE CLEARED" -ForegroundColor Yellow

                    Write-Host "Agent 1: $agentA" -ForegroundColor White
                    Write-Host "Agent 2: $agentB" -ForegroundColor White

                    Write-Host "Distance: $distance metres" -ForegroundColor White
                    Write-Host "Time: $recordedTime" -ForegroundColor White

                    Write-Host ""
                }

                else {
                    Write-Host "Unknown proximity event type: $($event.event_type)" -ForegroundColor Yellow
                }

                # Advance cursor only after processing this event.
                $cursor = $eventId
            }

        }
        catch {

            $statusCode = 0

            try {
                $statusCode = [int]$_.Exception.Response.StatusCode
            }
            catch {
                $statusCode = 0
            }

            if ($statusCode -eq 401) {

                Write-Host ""
                Write-Host "Company session expired or is no longer valid." -ForegroundColor Red

                Write-Host "Close this window and restart the monitor to log in." -ForegroundColor Yellow

                $running = $false
            }
            else {

                Write-Host ""
                Write-Host "Monitor request failed: $($_.Exception.Message)" -ForegroundColor Yellow

                Write-Host "Current event cursor: $cursor" -ForegroundColor Gray

                Write-Host "Will retry in $PollSeconds seconds." -ForegroundColor Gray
            }
        }

        if ($running) {
            Start-Sleep -Seconds $PollSeconds
        }
    }
}
catch {

    Write-Host ""
    Write-Host "MONITOR STARTUP FAILED" -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
}
finally {

    $loginBody = $null
    $password = $null

    if ($null -ne $session) {

        try {
            Invoke-RestMethod `
                -Uri "$BaseUrl/api/company-auth/logout" `
                -Method Post `
                -WebSession $session `
                -TimeoutSec 10 | Out-Null
        }
        catch {
            # Logout may fail if the server or session is unavailable.
        }
    }

    Write-Host ""
    Write-Host "GPSAgentTracker monitor stopped." -ForegroundColor Yellow
}
