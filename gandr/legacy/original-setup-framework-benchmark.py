#!/usr/bin/env python3
"""Pin/install the upstream driver and apply only the reviewed local transport patch."""
from pathlib import Path
import json
import subprocess

root = Path(__file__).resolve().parents[1]
lock = json.loads((root/'benchmarks/js-framework/upstream.json').read_text())
upstream = root/'.tools/js-framework-benchmark'
if not upstream.exists():
    subprocess.run(['git', 'clone', '--no-checkout', '--filter=blob:none', lock['repository'], str(upstream)], check=True)
    subprocess.run(['git', '-C', str(upstream), 'checkout', '--detach', lock['revision']], check=True)
actual = subprocess.check_output(['git', '-C', str(upstream), 'rev-parse', 'HEAD'], text=True).strip()
if actual != lock['revision']:
    raise SystemExit(f'Upstream checkout is {actual}, expected {lock["revision"]}; use a separate pinned checkout.')
patch = root/'benchmarks/js-framework/upstream.patch'
reverse = subprocess.run(['git', 'apply', '--reverse', '--check', str(patch)], cwd=upstream, capture_output=True)
if reverse.returncode:
    subprocess.run(['git', 'apply', '--check', str(patch)], cwd=upstream, check=True)
    subprocess.run(['git', 'apply', str(patch)], cwd=upstream, check=True)
for package in ('server', 'webdriver-ts'):
    directory = upstream/package
    subprocess.run(['npm', 'ci', '--ignore-scripts'], cwd=directory, check=True)
subprocess.run(['npm', 'run', 'compile'], cwd=upstream/'webdriver-ts', check=True)
subprocess.run(['python3', 'scripts/build-framework-benchmark.py'], cwd=root, check=True)
subprocess.run(['python3', 'scripts/build-benchmark-references.py'], cwd=root, check=True)
print('Benchmark ready. Run: python3 scripts/run-framework-benchmark.py --mode smoke')
