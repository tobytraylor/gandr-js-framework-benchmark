#!/usr/bin/env python3
"""Build version-pinned production reference adapters of the upstream entries."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess

from context import ADAPTER, FORK
ROOT=ADAPTER
UP=FORK
SOURCES=ROOT/'references'

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def run(command,cwd,env=None): subprocess.run([str(p) for p in command],cwd=cwd,env=env,check=True)
def build():
    report={}
    tools=ROOT/'.tools/benchmark-build-tools'
    if not (tools/'node_modules/.bin/wasm-pack').exists():
        tools.mkdir(parents=True,exist_ok=True)
        shutil.copy2(SOURCES/'build-tools-package.json',tools/'package.json')
        shutil.copy2(SOURCES/'build-tools-package-lock.json',tools/'package-lock.json')
        run(['npm','ci'],tools)
    references=json.loads((ROOT/'upstream.json').read_text())['references']
    for name in references:
        source=SOURCES/name; dest=UP/'frameworks/keyed'/name
        dest.mkdir(exist_ok=True)
        for path in source.rglob('*'):
            if path.is_file():
                target=dest/path.relative_to(source);target.parent.mkdir(parents=True,exist_ok=True)
                if not target.exists() or target.read_bytes()!=path.read_bytes(): shutil.copy2(path,target)
        inputs={str(p.relative_to(source)):sha(p) for p in source.rglob('*') if p.is_file()}
        marker=dest/'.goose-reference-build.json'
        try:
            cache=json.loads(marker.read_text())
            valid=cache['inputs']==inputs and all((dest/p).is_file() and sha(dest/p)==digest for p,digest in cache['outputs'].items())
        except (OSError,ValueError,KeyError): valid=False
        if not valid:
            if name!='leptos-latest':
                run(['npm','ci','--ignore-scripts'],dest)
                run(['npm','run','build-prod'],dest)
                outputs=['index.html','package.json','package-lock.json',
                         *[str(p.relative_to(dest)) for p in sorted((dest/'dist').rglob('*')) if p.is_file()]]
                versions=references[name]
            else:
                env={**os.environ,'CARGO_HOME':str(ROOT/'.tools/benchmark-cargo')}
                run([tools/'node_modules/.bin/wasm-pack','build','--release','--target','web','--no-typescript',
                     '--out-name','js-framework-benchmark-leptos','--out-dir','bundled-dist','--','--locked'],dest,env)
                js=dest/'bundled-dist/js-framework-benchmark-leptos.js'
                run([UP/'server/node_modules/.bin/esbuild',js,'--minify','--format=esm','--outfile='+str(js)+'.min'],dest)
                (Path(str(js)+'.min')).replace(js)
                shutil.copy2(dest/'index.html',dest/'bundled-dist/index.html')
                outputs=['index.html','package.json','package-lock.json','Cargo.toml','Cargo.lock',
                         'bundled-dist/index.html','bundled-dist/js-framework-benchmark-leptos.js',
                         'bundled-dist/js-framework-benchmark-leptos_bg.wasm']
                versions={'leptos':'0.8.23','rustc':subprocess.check_output(['rustc','--version'],text=True).strip(),
                          'wasmPack':subprocess.check_output([str(tools/'node_modules/.bin/wasm-pack'),'--version'],text=True).strip(),
                          'features':['csr','delegation'],'flags':['release','LTO','codegen-units=1','wasm-opt -O4']}
            cache={'inputs':inputs,'outputs':{p:sha(dest/p) for p in outputs},'toolchain':versions}
            marker.write_text(json.dumps(cache,indent=2)+'\n')
        report[name]=cache
        print('Reference ready:',name,flush=True)
    from upstream_entries import build_upstream_entries
    report.update(build_upstream_entries())
    out=ROOT/'build';out.mkdir(exist_ok=True)
    (out/'benchmark-references.json').write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__': build()
