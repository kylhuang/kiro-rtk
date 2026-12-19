#!/usr/bin/env bash
set -euo pipefail

# 2 Models x 2 Effort Levels matrix runner for RTK x AWS Kiro (kiro-cli 3.13.0).
# Models verified via `kiro-cli chat --list-models` on 2026-12-19:
#   - claude-haiku-5.5  (0.06x <=100K tokens; 0.30x >100K tokens)
#   - claude-opus-5.5   (2.00x flat up to 1M tokens)
#
# Defaults to DRY RUN (0 credits). Pass --execute to invoke live kiro-cli runs.
#
# Usage:
#   ./scripts/run_matrix.sh                 # Preview default pragmatic matrix (198 runs)
#   ./scripts/run_matrix.sh --pilot         # Preview Haiku 5.5 pilot only (27 runs)
#   ./scripts/run_matrix.sh --full-matrix   # Preview symmetric 6x5 matrix (360 runs)
#   ./scripts/run_matrix.sh --execute       # Run default pragmatic matrix live
#   ./scripts/run_matrix.sh --pilot --execute

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"
RUNNER="$SCRIPT_DIR/run_benchmark.py"

EXECUTE_FLAG=()
MODE="pragmatic"

for arg in "$@"; do
  case "$arg" in
    --execute) EXECUTE_FLAG=(--execute) ;;
    --pilot) MODE="pilot" ;;
    --full-matrix) MODE="full" ;;
    -h|--help)
      sed -n '3,16p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 1
      ;;
  esac
done

run_cell() {
  local model="$1"
  local effort="$2"
  local tasks="$3"
  local repeats="$4"
  local slug="${model#claude-}-${effort}"

  echo ""
  echo "=== Cell: ${model} | effort=${effort} | tasks=${tasks} | repeats=${repeats} ==="
  python3 "$RUNNER" \
    --kiro-model "$model" \
    --effort "$effort" \
    --tasks "$tasks" \
    --repeats "$repeats" \
    --runs-dir "$REPO_ROOT/runs/${slug}" \
    --out-csv "$REPO_ROOT/results-${slug}.csv" \
    "${EXECUTE_FLAG[@]+"${EXECUTE_FLAG[@]}"}"
}

if [[ "$MODE" == "pilot" ]]; then
  echo "Matrix mode: PILOT (27 runs — Haiku 5.5 / medium / T1,T3,T6 x 3)"
  run_cell "claude-haiku-5.5" "medium" "T1,T3,T6" 3
  exit 0
fi

if [[ "$MODE" == "full" ]]; then
  echo "Matrix mode: FULL SYMMETRIC (360 runs — 2 models x 2 efforts x 6 tasks x 5 repeats x 3 arms)"
  run_cell "claude-haiku-5.5" "medium" "T1,T2,T3,T4,T5,T6" 5
  run_cell "claude-haiku-5.5" "high"   "T1,T2,T3,T4,T5,T6" 5
  run_cell "claude-opus-5.5"  "medium" "T1,T2,T3,T4,T5,T6" 5
  run_cell "claude-opus-5.5"  "high"   "T1,T2,T3,T4,T5,T6" 5
  exit 0
fi

echo "Matrix mode: PRAGMATIC (198 runs — Haiku 5.5 medium full 6x5; other 3 cells T1,T3,T5,T6 x 3)"
run_cell "claude-haiku-5.5" "medium" "T1,T2,T3,T4,T5,T6" 5
run_cell "claude-haiku-5.5" "high"   "T1,T3,T5,T6"       3
run_cell "claude-opus-5.5"  "medium" "T1,T3,T5,T6"       3
run_cell "claude-opus-5.5"  "high"   "T1,T3,T5,T6"       3
