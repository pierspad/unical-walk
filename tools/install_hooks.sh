#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
chmod +x "$ROOT/tools/hooks/pre-push" "$ROOT/0_start.sh"
ln -sf "$ROOT/tools/hooks/pre-push" "$ROOT/.git/hooks/pre-push"
echo "Installed pre-push hook -> .git/hooks/pre-push"
