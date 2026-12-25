#!/usr/bin/env bash
set -euo pipefail

# Installs Arch/CachyOS + AUR dependencies for the unical-walk photogrammetry pipeline
# and builds OpenMVS headless (avoiding the broken AUR vcpkg schema v1 issue).
#
# Usage:
#   ./pipeline/setup_arch_deps.sh
#   ./pipeline/setup_arch_deps.sh --with-open3d
#   ./pipeline/setup_arch_deps.sh --skip-openmvs

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

WITH_OPEN3D=0
SKIP_OPENMVS=0
for arg in "$@"; do
  case "$arg" in
    --with-open3d) WITH_OPEN3D=1 ;;
    --skip-openmvs) SKIP_OPENMVS=1 ;;
    -h|--help)
      echo "Uso: ./pipeline/setup_arch_deps.sh [--with-open3d] [--skip-openmvs]"
      echo "  (default)       Installa pacchetti ufficiali + COLMAP (BUILD_CUDA=OFF) + OpenMVS headless in ~/.local/bin."
      echo "  --with-open3d   Installa anche python-open3d da AUR (compilazione lunga da sorgente)."
      echo "  --skip-openmvs  Salta la compilazione locale di OpenMVS."
      exit 0
      ;;
  esac
done

build_openmvs_headless() {
  local src_root="${HOME}/.cache/unical-openmvs-src"
  local install_prefix="${HOME}/.local"
  mkdir -p "$src_root" "$install_prefix"

  echo ">>> [3b/4] Build OpenMVS headless (senza vcpkg / senza CUDA / senza OpenGL)..."
  echo "    Directory sorgenti: $src_root"
  echo "    Prefisso installazione: $install_prefix/bin"

  if [[ ! -d "$src_root/openMVS/.git" ]]; then
    git clone --depth 1 --branch v2.4.0 https://github.com/cdcseacave/openMVS.git "$src_root/openMVS" || \
      git clone --depth 1 https://github.com/cdcseacave/openMVS.git "$src_root/openMVS"
  fi
  if [[ ! -d "$src_root/vcglib/.git" ]]; then
    git clone --depth 1 https://github.com/cnr-isti-vclab/vcglib.git "$src_root/vcglib"
  fi

  local nanoflann_flag=()
  if [[ ! -f /usr/include/nanoflann.hpp && ! -f /usr/local/include/nanoflann.hpp ]]; then
    if [[ ! -d "$src_root/nanoflann/.git" ]]; then
      git clone --depth 1 https://github.com/jlblancoc/nanoflann.git "$src_root/nanoflann"
    fi
    nanoflann_flag=(-DNanoflann_INCLUDE_DIR="$src_root/nanoflann/include")
  fi

  cmake -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$install_prefix" \
    -DVCG_DIR="$src_root/vcglib" \
    "${nanoflann_flag[@]}" \
    -DOpenMVS_USE_CUDA=OFF \
    -DOpenMVS_USE_OPENGL=OFF \
    -DOpenMVS_USE_CERES=ON \
    -DOpenMVS_USE_BREAKPAD=OFF \
    -S "$src_root/openMVS" \
    -B "$src_root/build"

  cmake --build "$src_root/build" -j "$(nproc)"
  cmake --install "$src_root/build"

  echo "    OK: OpenMVS installato in $install_prefix/bin/OpenMVS (o $install_prefix/bin)."
  if [[ ":${PATH}:" != *":${HOME}/.local/bin:"* ]]; then
    echo "    NOTA: aggiungi 'export PATH=\"\$HOME/.local/bin:\$PATH\"' al tuo ~/.bashrc o ~/.zshrc."
  fi
}

echo ">>> [1/4] Configurazione .venv (include-system-site-packages = true)..."
if [[ -f ".venv/pyvenv.cfg" ]]; then
  if grep -q "^include-system-site-packages" ".venv/pyvenv.cfg"; then
    sed -i 's/^include-system-site-packages.*/include-system-site-packages = true/' ".venv/pyvenv.cfg"
  else
    echo "include-system-site-packages = true" >> ".venv/pyvenv.cfg"
  fi
  echo "    OK: .venv/pyvenv.cfg aggiornato."
else
  echo "    WARN: .venv/pyvenv.cfg non trovato; saltato."
fi

echo ">>> [2/4] Installazione pacchetti ufficiali Arch/CachyOS (sudo pacman)..."
# Nota: python-opencv di Arch include cv2.aruco con DICT_APRILTAG_36h11.
sudo pacman -S --needed \
  python-opencv \
  python-scipy \
  python-trimesh \
  python-numpy \
  python-pillow \
  python-shapely \
  hugin \
  cmake \
  ninja \
  eigen \
  boost \
  ceres-solver \
  cgal \
  libjxl

echo ">>> [3/4] Installazione COLMAP (BUILD_CUDA=OFF per AMD RX 7800 XT)..."
if command -v paru >/dev/null 2>&1; then
  BUILD_CUDA=OFF paru -S --needed colmap
  if [[ "$WITH_OPEN3D" -eq 1 ]]; then
    echo "    Installazione opzionale python-open3d da AUR (può richiedere molto tempo)..."
    paru -S --needed python-open3d
  fi
elif command -v yay >/dev/null 2>&1; then
  BUILD_CUDA=OFF yay -S --needed colmap
  if [[ "$WITH_OPEN3D" -eq 1 ]]; then
    echo "    Installazione opzionale python-open3d da AUR (può richiedere molto tempo)..."
    yay -S --needed python-open3d
  fi
else
  echo "    WARN: nessun AUR helper (paru/yay) trovato. Installa manualmente colmap con BUILD_CUDA=OFF."
fi

if [[ "$SKIP_OPENMVS" -eq 0 ]]; then
  build_openmvs_headless
else
  echo ">>> [3b/4] Build OpenMVS saltata (--skip-openmvs)."
fi

echo ">>> [4/4] Aggiornamento report hardware e qualità locale..."
if [[ -x ".venv/bin/python3" ]]; then
  .venv/bin/python3 pipeline/00_check_hardware.py
  .venv/bin/python3 pipeline/09_quality_report.py
else
  python3 pipeline/00_check_hardware.py
  python3 pipeline/09_quality_report.py
fi

echo ""
echo "Setup completato! Verifica lo stato nella GUI locale (./0_start.sh -> http://127.0.0.1:5174)."
