#!/bin/sh
# Post-processing PPP of MIZU (2025-04-01 00-01 h) with MADOCA SSR corrections.
# usage: ./run.sh /path/to/bnc
set -e
cd "$(dirname "$0")"
BNC=${1:-bnc}
for f in Input/*.gz; do [ -f "${f%.gz}" ] || gunzip -k "$f"; done
QT_QPA_PLATFORM=${QT_QPA_PLATFORM:-offscreen} "$BNC" --nw --conf MIZU_PPP_MADOCA.bnc --key logFile Output/bnc_run.log
python3 compare.py Output/bnc_run.log_* Input/madocalib_MIZU_20250401-0000.pp.pos
