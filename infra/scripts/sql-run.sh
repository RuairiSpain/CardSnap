#!/usr/bin/env bash
# Runs a T-SQL file or query against Azure SQL with Microsoft Entra authentication, with retries
# (a serverless database that is auto-paused takes about a minute to resume).
#
# Usage:
#   sql-run.sh -S <server-fqdn> -d <database> (-i <file.sql> | -Q "<query>") [-v NAME=VALUE ...]
#              [--retries N] [--delay SECONDS]
#
# Authentication (no passwords, no SQL logins):
#   1. sqlcmd (Go, "go-sqlcmd") with --authentication-method ActiveDirectoryDefault. Its DefaultAzureCredential
#      picks up the Azure CLI session created by azure/login (GitHub OIDC) or `az login`.
#   2. Fallback when go-sqlcmd is missing: Python + pyodbc + ODBC Driver 18 with an access token from
#      `az account get-access-token --resource https://database.windows.net/`.
set -euo pipefail

server=""
database=""
input_file=""
query=""
retries=1
delay=15
sqlvars=()

usage() { sed -n '2,14p' "$0" >&2; exit 2; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    -S) server="$2"; shift 2 ;;
    -d) database="$2"; shift 2 ;;
    -i) input_file="$2"; shift 2 ;;
    -Q) query="$2"; shift 2 ;;
    -v) sqlvars+=("$2"); shift 2 ;;
    --retries) retries="$2"; shift 2 ;;
    --delay) delay="$2"; shift 2 ;;
    -h|--help) usage ;;
    *) echo "Unknown argument: $1" >&2; usage ;;
  esac
done

[[ -n "$server" && -n "$database" ]] || usage
[[ -n "$input_file" || -n "$query" ]] || usage
[[ -z "$input_file" || -f "$input_file" ]] || { echo "SQL file not found: $input_file" >&2; exit 2; }

has_go_sqlcmd() {
  command -v sqlcmd >/dev/null 2>&1 && sqlcmd --help 2>&1 | grep -q -- '--authentication-method'
}

run_go_sqlcmd() {
  local args=(-S "tcp:${server},1433" -d "$database" --authentication-method ActiveDirectoryDefault -b -l 60)
  if [[ -n "$input_file" ]]; then args+=(-i "$input_file"); else args+=(-Q "$query"); fi
  local v
  for v in "${sqlvars[@]}"; do args+=(-v "$v"); done
  sqlcmd "${args[@]}"
}

run_pyodbc() {
  python3 - "$server" "$database" "$input_file" "$query" "${sqlvars[@]}" <<'PY'
import re
import struct
import subprocess
import sys

import pyodbc

server, database, input_file, query, *pairs = sys.argv[1:]
token = subprocess.check_output(
    ["az", "account", "get-access-token", "--resource", "https://database.windows.net/",
     "--query", "accessToken", "-o", "tsv"],
    text=True,
).strip()
raw = token.encode("utf-16-le")
token_struct = struct.pack(f"<I{len(raw)}s", len(raw), raw)
SQL_COPT_SS_ACCESS_TOKEN = 1256

sql = open(input_file, encoding="utf-8").read() if input_file else query
for pair in pairs:
    key, _, value = pair.partition("=")
    sql = sql.replace(f"$({key})", value)

conn = pyodbc.connect(
    "Driver={ODBC Driver 18 for SQL Server};"
    f"Server=tcp:{server},1433;Database={database};Encrypt=yes;TrustServerCertificate=no;Connection Timeout=60",
    attrs_before={SQL_COPT_SS_ACCESS_TOKEN: token_struct},
    autocommit=True,
)
cursor = conn.cursor()
for batch in re.split(r"^\s*GO\s*$", sql, flags=re.MULTILINE | re.IGNORECASE):
    if batch.strip():
        cursor.execute(batch)
        while True:
            for message in cursor.messages or []:
                print(message[1])
            if not cursor.nextset():
                break
conn.close()
PY
}

runner=run_pyodbc
if has_go_sqlcmd; then runner=run_go_sqlcmd; fi
echo "Using ${runner#run_} against ${server}/${database}"

attempt=1
until "$runner"; do
  if (( attempt >= retries )); then
    echo "SQL execution failed after ${attempt} attempt(s)" >&2
    exit 1
  fi
  echo "Attempt ${attempt}/${retries} failed (database may be resuming); retrying in ${delay}s..." >&2
  sleep "$delay"
  attempt=$((attempt + 1))
done
