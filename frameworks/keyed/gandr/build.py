#!/usr/bin/env python3
"""Compile the standard GSX table through the general client-collection profile."""
from pathlib import Path
import argparse
import gzip
import hashlib
import json
import shutil
import os
import shlex
import subprocess
import time

ENTRY = Path(__file__).resolve().parent
root = Path(os.environ.get('GANDR_ROOT','')).expanduser().resolve()
if not os.environ.get('GANDR_ROOT') or not (root/'scripts/gsxc').is_file():
    raise SystemExit('Set GANDR_ROOT to a Gandr source checkout with its pinned tools; see README.md')
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--destination', default=str(ENTRY))
args = parser.parse_args()
out = Path(os.environ.get('GANDR_BENCH_BUILD_OUTPUT', ENTRY/'.build')).resolve()
dest = Path(args.destination).expanduser().resolve()
out.mkdir(parents=True, exist_ok=True)
dest.mkdir(parents=True, exist_ok=True)
started = time.monotonic()
subprocess.run([str(root/'scripts/gsxc'), str(ENTRY/'App.gsx'), '--collections',
                '--support', str(ENTRY/'data.goose'), '--out', str(out)], cwd=root, check=True)
gsx_seconds = time.monotonic()-started
shutil.copy2(root/'packages/runtime/collections/collections_runtime.goose', out/'collections_runtime.goose')
tool = Path(os.environ.get('GANDR_BENCH_WASM_TOOLCHAIN', root/'.tools/goose-to-wasm-v2026.6-10-linux-x64')).resolve()
started = time.monotonic()
subprocess.run([str(tool/'bin/goosew'), str(out/'client.goose'), '--stdlib', str(tool/'stdlib-web'),
                '-O2', '--wasm-max-pages', '2048', '-o', str(dest/'app.wasm')], cwd=root, check=True)
wasm_seconds = time.monotonic()-started
shutil.copy2(root/'packages/browser/collection-bridge.js', dest/'collection-bridge.js')
shutil.copytree(root/'packages/browser/vendor', dest/'vendor', dirs_exist_ok=True)
(dest/'index.html').write_text('''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Gandr keyed</title>
<link href="/css/currentStyle.css" rel="stylesheet"></head>
<body><div id="main"></div><script type="module" src="./main.js"></script></body></html>
''')
(dest/'main.js').write_text('''import { createCollection } from './collection-bridge.js';
try { globalThis.gooseCollection = await createCollection('./app.wasm'); }
catch (error) { globalThis.gooseCollectionError = String(error); throw error; }
''')
package = {'name': 'js-framework-benchmark-gandr', 'version': '0.0.1', 'private': True,
           'type': 'module', 'js-framework-benchmark': {'frameworkVersion': '0.0.1-prototype',
            'language': 'Goose / GSX', 'issues': []}, 'scripts': {'build-prod':
             'python3 build.py'}}
(dest/'package.json').write_text(json.dumps(package, indent=2)+'\n')
(dest/'package-lock.json').write_text(json.dumps({'name': package['name'], 'version': package['version'],
    'lockfileVersion': 3, 'requires': True, 'packages': {'': {'name': package['name'], 'version': package['version']}}}, indent=2)+'\n')
shutil.copy2(root/'LICENSE',dest/'LICENSE')
if (root/'NOTICE').exists(): shutil.copy2(root/'NOTICE',dest/'NOTICE')
if dest != ENTRY:
    for name in ('build.py','App.gsx','data.goose','README.md','LICENSE.upstream'):
        shutil.copy2(ENTRY/name,dest/name)
sizes = {}
for path in sorted(dest.rglob('*')):
    if path.is_file():
        data = path.read_bytes()
        sizes[str(path.relative_to(dest))] = {'bytes': len(data), 'gzipBytes': len(gzip.compress(data, mtime=0)),
                                             'sha256': hashlib.sha256(data).hexdigest()}
(out/'build.json').write_text(json.dumps({'gsxSeconds': gsx_seconds, 'wasmSeconds': wasm_seconds,
    'flags': ['-O2', '--wasm-max-pages', '2048'], 'wasmCompiler': str(tool/'bin/goosew'),
    'wasmCompilerVersion': subprocess.check_output([str(tool/'bin/goosew'),'--version'],text=True).strip(),
    'wasmCompilerSha256': hashlib.sha256((tool/'bin/goosew').read_bytes()).hexdigest(), 'assets': sizes}, indent=2)+'\n')
print(f'Built GSX table: {sizes["app.wasm"]["bytes"]} Wasm bytes; GSX {gsx_seconds:.3f}s, Wasm {wasm_seconds:.3f}s')
