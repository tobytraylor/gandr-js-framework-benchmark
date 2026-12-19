#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export GOOSE_HOME="$project_dir/.goose-home"
mkdir -p "$project_dir/results"
exec python3 -u "$project_dir/.tools/goose/bench/run_bench.py" \
  --exe "$project_dir/.tools/goose-v2026.5-linux-x64/goose" \
  --only sum,respond --sizes small,medium --toolchains gcc --reps 5 \
  --out "$project_dir/results/native-benchmarks.md" "$@"
