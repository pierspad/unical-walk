#!/usr/bin/env bash
set -euo pipefail

# Read-only ADB hardware probe for Android Camera2 & IMU/GPS capabilities.
# Saves output to data/pipeline_runs/android_device_probe.txt.

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="$ROOT/data/pipeline_runs"
OUT_FILE="$OUT_DIR/android_device_probe.txt"

if ! command -v adb >/dev/null 2>&1; then
  echo "ERRORE: adb non trovato. Installa con: sudo pacman -S android-tools"
  exit 1
fi

DEVICE_COUNT="$(adb devices | awk 'NR>1 && $2=="device" {count++} END {print count+0}')"
if [[ "$DEVICE_COUNT" -eq 0 ]]; then
  echo "Nessun dispositivo Android autorizzato rilevato da ADB."
  echo ""
  echo "Stato attuale 'adb devices -l':"
  adb devices -l
  echo ""
  echo "Come collegarlo correttamente:"
  echo "  1. Sul telefono apri Impostazioni -> Informazioni sul telefono -> tocca 7 volte 'Numero build'."
  echo "  2. Apri Opzioni sviluppatore -> attiva 'Debug USB'."
  echo "  3. Usa un cavo USB dati (non solo ricarica) e collega il telefono al PC."
  echo "  4. Accetta la finestra di autorizzazione RSA ('Consenti debug USB') sullo schermo del telefono."
  echo "  5. Rilancia: ./tools/check_android_phone.sh"
  exit 2
fi

mkdir -p "$OUT_DIR"

{
  echo "=== unical-walk Android Device Probe ==="
  echo "Data: $(date -Is)"
  echo ""
  echo "--- DISPOSITIVO ---"
  adb devices -l
  echo "Manufacturer : $(adb shell getprop ro.product.manufacturer | tr -d '\r')"
  echo "Model        : $(adb shell getprop ro.product.model | tr -d '\r')"
  echo "Android      : $(adb shell getprop ro.build.version.release | tr -d '\r') (SDK $(adb shell getprop ro.build.version.sdk | tr -d '\r'))"
  echo "ABI          : $(adb shell getprop ro.product.cpu.abi | tr -d '\r')"
  echo "Hardware     : $(adb shell getprop ro.hardware | tr -d '\r')"
  echo ""
  echo "--- SPAZIO LIBERO (/sdcard) ---"
  adb shell df -h /sdcard 2>/dev/null | tr -d '\r' || true
  echo ""
  echo "--- CAMERA2 (dumpsys media.camera filtrato) ---"
  adb shell dumpsys media.camera 2>/dev/null \
    | tr -d '\r' \
    | grep -iE "Device [0-9]|Camera [0-9]|Facing|Hardware Level|Concurrent|Physical camera|Logical|Focal|Sensor size|Active array|Capabilities|OIS|EIS|STREAM_CONFIGURATION|RAW|MANUAL_SENSOR|DEPTH" \
    | head -n 180 || true
  echo ""
  echo "--- SENSORI (dumpsys sensorservice filtrato) ---"
  adb shell dumpsys sensorservice 2>/dev/null \
    | tr -d '\r' \
    | grep -iE "Accelerometer|Gyroscope|Magnet|Rotation Vector|Gravity|Linear Acceleration|Barometer|Pressure|maxRate|minDelay|maxDelay" \
    | head -n 120 || true
} > "$OUT_FILE"

echo "Probe completato! Salvato in: ${OUT_FILE#$ROOT/}"
echo ""
head -n 45 "$OUT_FILE"
