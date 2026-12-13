#!/usr/bin/env bash
# Rebuild everything derived from the discs and the pinned sources.
#   scripts/build_all.sh              regenerate the runtime, translate, compile
#   scripts/build_all.sh --runtime    stop after regenerating the runtime
# Paths to the discs come from config.env (see config.env.example).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck disable=SC1091
source config.env
export PYTHONUTF8=1

py -3 scripts/prepare_disc.py "$SPORTS_RVZ" "$MKW_RVZ"

mkdir -p work/dtk work/reports work/logs
cat > work/dtk/config.yml <<'EOF'
object: ../extracted/sys/main.dol
symbols: symbols.txt
splits: splits.txt
write_asm: false
EOF
rm -rf work/dtk/out work/dtk/symbols.txt work/dtk/splits.txt
(cd work/dtk && ../../tools/dtk/dtk-windows-x86_64.exe dol split config.yml out > ../logs/dtk.log 2>&1)

py -3 scripts/analyze_ws.py
py -3 scripts/rekey.py --target-dol work/extracted/sys/main.dol
py -3 scripts/post_rekey.py
py -3 scripts/patch_dol.py

[[ "${1:-}" == "--runtime" ]] && exit 0
exec bash scripts/rebuild.sh
