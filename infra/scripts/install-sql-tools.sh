#!/usr/bin/env bash
# Installs Microsoft ODBC Driver 18 (needed by pyodbc/Alembic) and go-sqlcmd on Ubuntu if they are missing.
# go-sqlcmd is optional: sql-run.sh falls back to pyodbc when it's unavailable.
set -euo pipefail

need_odbc=true
if odbcinst -q -d -n "ODBC Driver 18 for SQL Server" >/dev/null 2>&1; then need_odbc=false; fi

need_sqlcmd=true
if command -v sqlcmd >/dev/null 2>&1 && sqlcmd --help 2>&1 | grep -q -- '--authentication-method'; then
  need_sqlcmd=false
fi

if ! $need_odbc && ! $need_sqlcmd; then
  echo "ODBC Driver 18 and go-sqlcmd already installed"
  exit 0
fi

if ! grep -rqs "packages.microsoft.com/ubuntu" /etc/apt/sources.list /etc/apt/sources.list.d/; then
  curl -fsSL https://packages.microsoft.com/keys/microsoft.asc \
    | sudo gpg --dearmor --yes -o /usr/share/keyrings/microsoft-prod.gpg
  curl -fsSL "https://packages.microsoft.com/config/ubuntu/$(lsb_release -rs)/prod.list" \
    | sudo tee /etc/apt/sources.list.d/microsoft-prod.list >/dev/null
fi
sudo apt-get update -qq

if $need_odbc; then
  sudo ACCEPT_EULA=Y DEBIAN_FRONTEND=noninteractive apt-get install -y -qq msodbcsql18 unixodbc-dev
fi
if $need_sqlcmd; then
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq sqlcmd \
    || echo "::warning::go-sqlcmd could not be installed; sql-run.sh will use pyodbc instead."
fi
