# Starts the SQL Server container, loads the BankDemo database from the course
# script, and creates the read-only login for the agent.
#
#   .\scripts\setup_db.ps1         Windows PowerShell
#
# On macOS and Linux, use scripts/setup_db.sh instead. It does the same.
#
# Run it again at any time to reset the data. The seed dates are counted back
# from the moment this script runs, so a re-run also refreshes "last 30 days".

# Work from the repository root, wherever the script is called from.
Set-Location (Split-Path -Parent $PSScriptRoot)

$Container = "bankdemo-sql"

if (-not (Test-Path ".env")) {
    Write-Host "Missing .env. Copy .env.example to .env and fill it in."
    exit 1
}
if (Select-String -Path ".env" -Pattern '^(MSSQL_SA_PASSWORD|DB_PASSWORD)=(replace-with.*)?\s*$' -Quiet) {
    Write-Host "MSSQL_SA_PASSWORD and DB_PASSWORD in .env still hold the placeholder or are empty."
    Write-Host "Set both to your own passwords first. See the Setup section of README.md."
    exit 1
}
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "Docker is not installed, or this window was opened before it was installed."
    Write-Host "Install Docker Desktop, open a new PowerShell window, and try again."
    exit 1
}
docker info 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Docker is not running. Start Docker Desktop, wait until it is ready, and try again."
    exit 1
}

Write-Host "[1/5] Starting the SQL Server container"
docker compose up -d
if ($LASTEXITCODE -ne 0) {
    Write-Host "The container did not start. If the message above names port 1433,"
    Write-Host "see 'Port 1433 is already in use' under Troubleshooting in README.md."
    exit 1
}

Write-Host "[2/5] Copying the SQL scripts into the container"
docker cp "database/." "${Container}:/tmp/bankdemo"
if ($LASTEXITCODE -ne 0) {
    Write-Host "Copying the SQL scripts into the container failed."
    exit 1
}

# The remaining steps run inside the container. See database/load_in_container.sh.
docker exec $Container bash /tmp/bankdemo/load_in_container.sh
if ($LASTEXITCODE -eq 3) {
    exit 1    # the script inside the container has already printed the reason
}
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "The database setup did not finish."
    $log = docker logs $Container 2>&1 | Out-String
    if ($log -match "password validation failed") {
        Write-Host "SQL Server rejected MSSQL_SA_PASSWORD: it does not meet the password rules."
        Write-Host "Set a new one in .env (see Setup, step 3, in README.md) and run this script again."
    }
    else {
        Write-Host "Look at the SQL Server log with: docker logs $Container"
        Write-Host "If you changed MSSQL_SA_PASSWORD after the first run, see Troubleshooting in README.md."
    }
    exit 1
}
