#!/usr/bin/env bash
# Demarre le terminal en local. Fermer cette fenetre (ou Ctrl+C) l'arrete.
set -e
cd "$(dirname "$0")"

PORT="${PORT:-3000}"

PY=""
for candidate in python3 python; do
  if command -v "$candidate" >/dev/null 2>&1; then
    PY="$candidate"
    break
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3 n'est pas installe. Installe-le depuis https://www.python.org/downloads/"
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  echo "[1/3] Creation de l'environnement Python..."
  "$PY" -m venv .venv
else
  echo "[1/3] Environnement Python deja present."
fi

if [ ! -f .env ] && [ -f .env.example ]; then
  cp .env.example .env
fi

if [ ! -f .venv/installed.txt ]; then
  echo "[2/3] Installation des dependances, environ 1 minute..."
  .venv/bin/python -m pip install --quiet --disable-pip-version-check -r backend/requirements.txt
  touch .venv/installed.txt
else
  echo "[2/3] Dependances deja installees."
fi

echo "[3/3] Demarrage sur http://127.0.0.1:$PORT"
echo "Laisse cette fenetre ouverte. Ctrl+C pour arreter."
(
  sleep 4
  { xdg-open "http://127.0.0.1:$PORT" || open "http://127.0.0.1:$PORT"; } >/dev/null 2>&1 || true
) &

exec .venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port "$PORT"
