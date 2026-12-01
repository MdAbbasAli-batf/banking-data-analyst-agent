#!/usr/bin/env bash
# Starts the SQL Server container, loads the BankDemo database from the course
# script, and creates the read-only login for the agent.
#
# Run it again at any time to reset the data. The seed dates are counted back
# from the moment this script runs, so a re-run also refreshes "last 30 days".

set -euo pipefail
cd "$(dirname "$0")"

CONTAINER=bankdemo-sql

# Runs sqlcmd as the admin inside the container. The password is read from the
# container's own environment, so it never appears on this machine's command line.
run_sql() {
  docker exec "$CONTAINER" bash -c \
    '/opt/mssql-tools18/bin/sqlcmd -S localhost -U sa -P "$MSSQL_SA_PASSWORD" -C -b "$@"' sqlcmd "$@"
}

if [ ! -f .env ]; then
  echo "Missing .env. Copy .env.example to .env and fill it in."
  exit 1
fi
if ! docker info >/dev/null 2>&1; then
  echo "Docker is not running. Start Docker Desktop (open -a Docker) and try again."
  exit 1
fi

echo "[1/5] Starting the SQL Server container"
docker compose up -d

echo "[2/5] Waiting for SQL Server to accept logins"
ready=no
for _ in $(seq 1 60); do
  if run_sql -Q "SELECT 1" >/dev/null 2>&1; then
    ready=yes
    break
  fi
  sleep 2
done
if [ "$ready" != yes ]; then
  echo "SQL Server did not accept logins within 120 seconds."
  echo "Look at the log with: docker logs $CONTAINER"
  echo "If you changed MSSQL_SA_PASSWORD after the first run, see Troubleshooting in README.md."
  exit 1
fi

echo "[3/5] Copying the SQL scripts into the container"
docker cp ../BankDemo_Setup.sql "$CONTAINER":/tmp/BankDemo_Setup.sql
docker cp create_readonly_user.sql "$CONTAINER":/tmp/create_readonly_user.sql

echo "[4/5] Loading BankDemo from the course script"
if ! output=$(run_sql -i /tmp/BankDemo_Setup.sql 2>&1); then
  echo "$output" | tail -n 20
  echo "The course script failed. The lines above are the end of its output."
  exit 1
fi

echo "[5/5] Creating the read-only login"
if ! output=$(docker exec "$CONTAINER" bash -c \
  '/opt/mssql-tools18/bin/sqlcmd -S localhost -U sa -P "$MSSQL_SA_PASSWORD" -C -b \
     -v READER_USER="$DB_USER" READER_PASSWORD="$DB_PASSWORD" \
     -i /tmp/create_readonly_user.sql' 2>&1); then
  echo "$output" | tail -n 20
  echo "Creating the read-only login failed. Check DB_USER and DB_PASSWORD in .env."
  exit 1
fi

recent=$(run_sql -d BankDemo -h -1 -W -Q \
  "SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.Accounts WHERE OpenedDate >= DATEADD(DAY, -30, CAST(GETDATE() AS date));" \
  | tr -d '[:space:]')

echo "Done. BankDemo is loaded. Accounts opened in the last 30 days: $recent (expected 6)."
