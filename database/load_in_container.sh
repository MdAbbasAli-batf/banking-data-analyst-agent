#!/bin/bash
# Runs INSIDE the SQL Server container, not on your own machine.
#
# scripts/setup_db.sh (macOS, Linux) and scripts/setup_db.ps1 (Windows) copy
# this folder into the container and then run this file there. Keeping the
# database steps in one place means both platforms do exactly the same thing.
#
# It waits for SQL Server, loads BankDemo from the course script, and creates
# the read-only login. The passwords are read from the container's own
# environment (docker-compose.yml fills it from .env), so they never appear on
# your machine's command line.
#
# Exit codes: 0 done, 2 SQL Server never became ready, 3 a step failed and the
# reason is printed above.

HERE="$(cd "$(dirname "$0")" && pwd)"

# Runs sqlcmd as the admin.
run_sql() {
  /opt/mssql-tools18/bin/sqlcmd -S localhost -U sa -P "$MSSQL_SA_PASSWORD" -C -b "$@"
}

echo "[3/5] Waiting for SQL Server to accept logins"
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
  exit 2
fi

echo "[4/5] Loading BankDemo from the course script"
if ! output=$(run_sql -i "$HERE/BankDemo_Setup.sql" 2>&1); then
  echo "$output" | tail -n 20
  echo "The course script failed. The lines above are the end of its output."
  exit 3
fi

echo "[5/5] Creating the read-only login"
if ! output=$(run_sql -v READER_USER="$DB_USER" READER_PASSWORD="$DB_PASSWORD" \
                      -i "$HERE/create_readonly_user.sql" 2>&1); then
  echo "$output" | tail -n 20
  echo "Creating the read-only login failed. The lines above are SQL Server's reason."
  echo "DB_PASSWORD must follow the same rules as MSSQL_SA_PASSWORD. Fix it in .env and run the setup script again."
  exit 3
fi

recent=$(run_sql -d BankDemo -h -1 -W -Q \
  "SET NOCOUNT ON; SELECT COUNT(*) FROM dbo.Accounts WHERE OpenedDate >= DATEADD(DAY, -30, CAST(GETDATE() AS date));" \
  | tr -d '[:space:]')

echo "Done. BankDemo is loaded. Accounts opened in the last 30 days: $recent (expected 6)."
