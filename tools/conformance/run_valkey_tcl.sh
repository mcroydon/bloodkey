#!/usr/bin/env bash
set -euo pipefail

# Out-of-tree Valkey BSD-3-Clause Tcl conformance runner for bloodkey.
# Shallow-clones valkey-io/valkey into .cache/valkey (gitignored) so zero BSD-3 files
# are vendored into bloodkey's MIT source tree.

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VALKEY_TAG="${VALKEY_TAG:-8.1.0}"
VALKEY_DIR="${ROOT}/.cache/valkey"
BINARY="${1:-${ROOT}/target/bloodkey}"
PORT="${BLOODKEY_TEST_PORT:-16579}"

if [ ! -x "$BINARY" ]; then
  echo "bloodkey binary not found or not executable: $BINARY" >&2
  exit 1
fi

if [ ! -d "$VALKEY_DIR/.git" ]; then
  mkdir -p "${ROOT}/.cache"
  echo "Fetching valkey-io/valkey @ ${VALKEY_TAG} (BSD-3-Clause, out-of-tree)..."
  git clone --depth 1 --branch "$VALKEY_TAG" https://github.com/valkey-io/valkey.git "$VALKEY_DIR"
fi

"$BINARY" --port "$PORT" >/tmp/bloodkey_valkey_tcl.log 2>&1 &
SRV_PID=$!
trap 'kill "$SRV_PID" 2>/dev/null || true; wait "$SRV_PID" 2>/dev/null || true' EXIT

for _ in $(seq 1 40); do
  if nc -z 127.0.0.1 "$PORT" 2>/dev/null; then
    break
  fi
  sleep 0.05
done

shift || true
TESTS=("$@")
if [ "${#TESTS[@]}" -eq 0 ]; then
  TESTS=("unit/type/incr")
fi

TCLSH="${TCLSH:-}"
if [ -z "$TCLSH" ]; then
  if command -v tclsh8.6 >/dev/null 2>&1; then
    TCLSH="$(command -v tclsh8.6)"
  elif [ -x /usr/bin/tclsh ]; then
    TCLSH="/usr/bin/tclsh"
  else
    TCLSH="$(command -v tclsh)"
  fi
fi

cd "$VALKEY_DIR"
TAGS="${VALKEY_TCL_TAGS:--needs:repl -needs:debug -needs:save -cluster -external:skip}"
for t in "${TESTS[@]}"; do
  echo "=== Running Valkey Tcl suite (${TCLSH}): ${t} against bloodkey:${PORT} ==="
  "$TCLSH" tests/test_helper.tcl --host 127.0.0.1 --port "$PORT" --single "$t" --tags "$TAGS" --dont-clean || true
done
