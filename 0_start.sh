#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

REBUILD=0
RENDER=0
for arg in "$@"; do
  case "$arg" in
    --rebuild) REBUILD=1 ;;
    --rebuild-render) REBUILD=1; RENDER=1 ;;
    --help|-h)
      echo "Uso: ./0_start.sh [--rebuild | --rebuild-render]"
      echo "  (nessun flag)     Avvia subito il server web (ricostruisce solo se manca il GLB)"
      echo "  --rebuild         Rigenera analisi foto + Blender + GLB Unity/Web + QA e avvia"
      echo "  --rebuild-render  Come --rebuild, ma include anche i 4 render Cycles in renders/"
      exit 0
      ;;
  esac
done

if [[ ! -f "exports/web/unical_campus.glb" || ! -f "web/public/models/unical_campus.glb" || "$REBUILD" -eq 1 ]]; then
  echo ">>> [1/4] Analisi foto di riferimento..."
  .venv/bin/python3 tools/analyze_photos.py
  echo ">>> [2/4] Pipeline Blender + Export Unity/Web + QA..."
  if [[ "$RENDER" -eq 1 ]]; then
    .venv/bin/python3 tools/build_all.py
  else
    .venv/bin/python3 tools/build_all.py --no-render
  fi
  echo ">>> [3/4] Generazione dati Mappa Dati & GUI Rilievi..."
  .venv/bin/python3 tools/survey_campus.py || true
  .venv/bin/python3 tools/build_survey_data.py
  echo ">>> [4/4] Build statico web + GUI..."
  (cd web && npm run build)
fi

if [[ ! -d "web/node_modules/three-mesh-bvh" || ! -d "web/node_modules/vite" ]]; then
  echo ">>> Installazione dipendenze web..."
  (cd web && npm install --no-audit --no-fund)
fi

if [[ ! -f "web/public/survey/survey_data.json" ]]; then
  .venv/bin/python3 tools/build_survey_data.py
fi

if [[ ! -f "web/dist/survey.html" ]] || [[ -n "$(find web/src web/survey.html web/index.html -newer web/dist/survey.html -print -quit)" ]]; then
  echo ">>> Build iniziale GUI Rilievi..."
  (cd web && npm run build)
fi

echo "http://127.0.0.1:5173/unical-walk/"

.venv/bin/python3 tools/survey_server.py 5174 >/dev/null 2>&1 &
SURVEY_PID=$!
cleanup() {
  kill "$SURVEY_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

cd web
./node_modules/.bin/vite --host 127.0.0.1 --port 5173 --logLevel silent --clearScreen false >/dev/null 2>&1
