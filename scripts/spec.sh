#!/usr/bin/env bash
# DESC: Model-check the protocols in specs/ with Spock (a tier of check; skipped there if absent)
# Usage: ./dev spec [--sync]
#
#   (no args)   run every model against its `expect`; bug_ models must fail
#   --sync      then record that the models describe the code as it is now
#
# To read one model's behavior: spock check specs/host_adapter.spock --model NAME
source "$(dirname "$0")/lib/dev.sh"
cd "$PROJECT_ROOT"
if ! command -v spock > /dev/null 2>&1; then
    echo "spock not installed: cargo install --locked spock-cli" >&2
    exit 1
fi
spock test specs/
if [ "${1:-}" = "--sync" ]; then run_uv python -m tools.spec_sync; fi
