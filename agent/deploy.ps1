# Deploy RoomiAI Agent to LiveKit Cloud
# This script:
# 1. Updates secrets (environment variables) in LiveKit Cloud
# 2. Deploys the new code
#
# IMPORTANT: You must run BOTH steps when changing DATABASE_URL or any env var!
# Just running `lk agent deploy` does NOT update secrets!

$green = [System.ConsoleColor]::Green
$yellow = [System.ConsoleColor]::Yellow
$red = [System.ConsoleColor]::Red

Write-Host "`n=== RoomiAI Agent Deploy ===" -ForegroundColor $green

# Check .env exists
if (-not (Test-Path ".env")) {
    Write-Host "ERROR: .env file not found!" -ForegroundColor $red
    exit 1
}

Write-Host "`n[Step 1/3] Checking .env..." -ForegroundColor $yellow

# Parse and display key vars
$db_url = ""
Get-Content ".env" | ForEach-Object {
    if ($_ -match "^([^#=]+)=(.*)$") {
        $key = $matches[1].Trim()
        $value = $matches[2].Trim()
        if ($key -eq "DATABASE_URL") {
            $db_url = $value
            $host_part = $value.Split('@')[1]
            Write-Host "  DATABASE_URL -> $host_part" -ForegroundColor $green
        }
        elseif ($key -eq "GROQ_API_KEY" -and $value) {
            Write-Host "  GROQ_API_KEY -> set" -ForegroundColor $green
        }
        elseif ($key -eq "DEEPGRAM_API_KEY" -and $value) {
            Write-Host "  DEEPGRAM_API_KEY -> set" -ForegroundColor $green
        }
    }
}

if (-not $db_url) {
    Write-Host "  ERROR: DATABASE_URL is not set in .env!" -ForegroundColor $red
    exit 1
}

# Step 2: Update secrets
Write-Host "`n[Step 2/3] Updating secrets in LiveKit Cloud..." -ForegroundColor $yellow
Write-Host "  This pushes DATABASE_URL, GROQ_API_KEY, etc to the cloud container" -ForegroundColor $yellow
lk agent update-secrets

if ($LASTEXITCODE -ne 0) {
    Write-Host "  WARNING: update-secrets failed. Trying deploy anyway..." -ForegroundColor $yellow
}

# Step 3: Deploy code
Write-Host "`n[Step 3/3] Deploying code to LiveKit Cloud..." -ForegroundColor $yellow
lk agent deploy

if ($LASTEXITCODE -eq 0) {
    Write-Host "`n=== Deployment successful! ===" -ForegroundColor $green
    Write-Host "  Next steps:" -ForegroundColor $yellow
    Write-Host "  1. Wait 1-2 minutes for the agent to start" -ForegroundColor $yellow
    Write-Host "  2. Test a booking via voice agent" -ForegroundColor $yellow
    Write-Host "  3. Check Supabase Table Editor for saved data" -ForegroundColor $yellow
    Write-Host "  4. Check logs: lk agent logs" -ForegroundColor $yellow
} else {
    Write-Host "`n=== Deployment failed! ===" -ForegroundColor $red
    Write-Host "  Check logs: lk agent logs" -ForegroundColor $yellow
    exit 1
}
