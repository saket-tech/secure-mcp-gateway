#!/usr/bin/env bash
# session-start.sh — Load goals, active milestone, and memory at session start
set -euo pipefail
echo "[session-start] Loading MEMORY.md and active milestone from planner.md"
head -n 20 "memory/MEMORY.md" 2>/dev/null || true
