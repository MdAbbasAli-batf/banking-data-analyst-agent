#!/usr/bin/env bash
# Starts the SQL Server container, loads the BankDemo database from the course
# script, and creates the read-only login for the agent.
#
#   ./scripts/setup_db.sh          macOS, Linux, WSL, Git Bash
#
# On Windows PowerShell, use scripts\setup_db.ps1 instead. It does the same.
#
# Run it again at any time to reset the data. The seed dates are counted back
# from the moment this script runs, so a re-run also refreshes "last 30 days".

set -euo pipefail

# Work from the repository root, wherever the script is called from.
cd "$(dirname "$0")/.."

# Git Bash on Windows rewrites arguments that look like /unix/paths.
# The paths below belong to the container, so that rewriting is switched off.
export MSYS_NO_PATHCONV=1

CONTAINER=bankdemo-sql

if [ ! -f .env ]; then
  echo "Missing .env. Copy .env.example to .env and fill it in."
  exit 1
fi
if grep -q -E '^(MSSQL_SA_PASSWORD|DB_PASSWORD)=(replace-with.*)?[[:space:]]*$' .env; then
  echo "MSSQL_SA_PASSWORD and DB_PASSWORD in .env still hold the placeholder or are empty."
  echo "Set both to your own passwords first. See the Setup section of README.md."
  exit 1
fi
if ! docker info >/dev/null 2>&1; then
  echo "Docker is not running. Start Docker Desktop, wait until it is ready, and try again."
  exit 1
fi

echo "[1/5] Starting the SQL Server container"
docker compose up -d

echo "[2/5] Copying the SQL scripts into the container"
docker cp database/. "$CONTAINER":/tmp/bankdemo

# The remaining steps run inside the container. See database/load_in_container.sh.
status=0
docker exec "$CONTAINER" bash /tmp/bankdemo/load_in_container.sh || status=$?

if [ "$status" -eq 3 ]; then
  exit 1    # the script inside the container has already printed the reason
elif [ "$status" -ne 0 ]; then
  echo
  echo "The database setup did not finish."
  # No "grep -q" here: it stops reading early, and with pipefail that counts as a failure.
  if docker logs "$CONTAINER" 2>&1 | grep -i "password validation failed" >/dev/null; then
    echo "SQL Server rejected MSSQL_SA_PASSWORD: it does not meet the password rules."
    echo "Set a new one in .env (see Setup, step 3, in README.md) and run this script again."
  else
    echo "Look at the SQL Server log with: docker logs $CONTAINER"
    echo "If you changed MSSQL_SA_PASSWORD after the first run, see Troubleshooting in README.md."
  fi
  exit 1
fi
