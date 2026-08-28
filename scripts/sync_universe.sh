#!/usr/bin/env bash
set -euo pipefail
# Sync trading-cli universe from trading-suite source (single source of truth)
SRC="$HOME/Projects/trading-suite/backend/config/tickers.py"
DST="$HOME/Projects/trading-cli/trading_cli/universe.py"
if [[ ! -f "$SRC" ]]; then echo "src missing $SRC"; exit 1; fi
cp "$SRC" "$DST"
echo "synced $(grep -o '"[A-Z]\+"' "$DST" | wc -l) tickers from trading-suite"
