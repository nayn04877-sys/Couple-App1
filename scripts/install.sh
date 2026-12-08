#!/usr/bin/env bash
# ForgeLab backend installer - creates a virtual environment and installs deps.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND="$ROOT/backend"
PYTHON_BIN="${PYTHON_BIN:-python3}"

echo "== ForgeLab Couple & Family Monitoring System - installer =="
"$PYTHON_BIN" - <<'PY'
import sys
if sys.version_info < (3, 11):
    sys.exit("Python 3.11+ is required (found %s.%s)" % sys.version_info[:2])
print("Python", ".".join(map(str, sys.version_info[:3])), "OK")
PY

cd "$BACKEND"
if [ ! -d .venv ]; then
  echo "-- creating virtual environment (.venv)"
  "$PYTHON_BIN" -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip >/dev/null
python -m pip install -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  SECRET="$(python -c 'import secrets;print(secrets.token_urlsafe(64))')"
  python - "$SECRET" <<'PY'
import pathlib, sys
p = pathlib.Path(".env")
p.write_text(p.read_text().replace("SECRET_KEY=", f"SECRET_KEY={sys.argv[1]}", 1))
print("-- wrote backend/.env with a generated SECRET_KEY")
PY
fi

mkdir -p storage
echo
echo "Install complete."
echo "Next:"
echo "  1) create the first administrator (optional, one time):"
echo "     cd backend && source .venv/bin/activate && python -m app.cli create-admin --email you@example.com"
echo "  2) run the API:  ./scripts/run.sh"
