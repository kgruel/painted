#!/usr/bin/env bash
# DESC: Plant each fault in specs/faults.toml and require its test to fail (not part of check)
# Usage: ./dev faults [ID ...] [--against PATH ...]
source "$(dirname "$0")/lib/dev.sh"
cd "$PROJECT_ROOT"
run_uv python -m tools.plant_faults "$@"
