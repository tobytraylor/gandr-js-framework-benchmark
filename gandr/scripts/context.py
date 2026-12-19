"""Local benchmark paths; no Gandr checkout output/result mutation."""
from pathlib import Path
import os
ADAPTER=Path(__file__).resolve().parents[1]
FORK=ADAPTER.parent
GANDR=Path(os.environ.get('GANDR_ROOT',str(FORK.parents[1]/'gandr'))).expanduser().resolve()
BUILD=ADAPTER/'build'
RUNS=ADAPTER/'results/framework-benchmark/runs'
ARCHIVE_RUNS=Path(os.environ.get('GANDR_BENCH_ARCHIVES',str(RUNS))).expanduser().resolve()
def require_gandr():
    if not (GANDR/'scripts/gsxc').is_file():
        raise SystemExit('Set GANDR_ROOT to the Gandr source checkout with its matched native/Wasm toolchains.')
    return GANDR
def source_name(path):
    path=Path(path)
    try:return 'gandr-source/'+path.relative_to(GANDR).as_posix()
    except ValueError:return 'benchmark-fork/'+path.relative_to(FORK).as_posix()
