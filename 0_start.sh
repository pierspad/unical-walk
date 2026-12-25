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
  echo ">>> [1/3] Analisi foto di riferimento..."
  .venv/bin/python3 tools/analyze_photos.py
  echo ">>> [2/3] Pipeline Blender + Export Unity/Web + QA..."
  if [[ "$RENDER" -eq 1 ]]; then
    .venv/bin/python3 tools/build_all.py --skip-fetch
  else
    .venv/bin/python3 tools/build_all.py --skip-fetch --no-render
  fi
fi

if [[ ! -d "web/node_modules/three-mesh-bvh" || ! -d "web/node_modules/vite" ]]; then
  echo ">>> Installazione dipendenze web..."
  (cd web && npm install --no-audit --no-fund)
fi

echo ""
echo "=========================================================="
echo "  UniCal Walk pronto!"
echo "  Apri nel browser:  http://localhost:5173"
echo "  Tasti rapidi:      [1] Omino   [2] Auto   [3] Orbita"
echo "                     WASD muovi · Shift sprint/boost"
echo "                     Click a terra (Omino) · Click minimappa 3D"
echo "  Per ricostruire:   ./0_start.sh --rebuild"
echo "=========================================================="
echo ""

cd web
exec npm run dev -- --host 127.0.0.1 --port 5173
