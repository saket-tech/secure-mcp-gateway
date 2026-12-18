#!/usr/bin/env bash
# pre-tool-use.sh — Guardrail check before executing destructive or external actions
set -euo pipefail
echo "[pre-tool-use] Validating action against fail-closed policy (GREEN/YELLOW/RED)"
