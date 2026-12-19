#!/usr/bin/env python3
"""Paired diagnostic of archived Goose renderers; excludes DOM/paint costs."""
from pathlib import Path
import datetime as dt
import hashlib
import json
import subprocess

root=Path(__file__).resolve().parents[1]
before=root/'results/collection-dirty/b076-source'
after=root/'build/benchmark'
out=root/'results/collection-dirty'/('diagnostic-'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
out.mkdir(parents=True,exist_ok=False)
helper='''
var dirty_probe_mode:i32=0;
var dirty_probe_round:i64=0;
export fn dirty_probe_config(mode:i32) { dirty_probe_mode=mode; dirty_probe_round=0; next_id=1; }
fn dirty_probe(draft:Row[>..]&) {
    dirty_probe_round++;
    if dirty_probe_mode==0 {
        for index in [3,17,81,204,511,777,999,17] {
            draft[index].label=gx_collection::concat(draft[index].label," !!!");
        }
    } else if dirty_probe_mode==1 {
        for i in 37 {
            let index=(dirty_probe_round*97+i*i*13)%draft.len;
            draft[index].label=gx_collection::concat(draft[index].label," !!!");
        }
    } else if dirty_probe_mode==2 {
        for &row in draft { row.label=gx_collection::concat(row.label," !"); }
    } else if dirty_probe_mode==3 {
        for &row in draft { row.label.len++; row.label.len--; }
    } else if dirty_probe_mode==4 {
        let index=(dirty_probe_round*97)%draft.len;
        draft[index].label=gx_collection::concat(draft[index].label," !!!");
    } else {
        for index in [3,17,81,204,511,777,999] { draft[index].label.bytes[0] = draft[index].label.bytes[0] ^ 32; }
    }
}
export fn dirty_probe_checksum()->i64 {
    var value:i64=0;
    for &row in collection_buffer(committed_buffer) {
        value=(value*31+row.id)%1000000007;
        for c in row.label.bytes[..row.label.len] { value=(value*31+(c as i64))%1000000007; }
    }
    return value;
}
'''
tool=root/'.tools/goose-to-wasm-v2026.5-2-linux-x64'
sources={}
for role,directory in [('before',before),('after',after)]:
    target=out/role;target.mkdir()
    source=(directory/'client.goose').read_text()
    assert source.count('updateRows(draft);')==1
    (target/'original-client.goose').write_text(source)
    (target/'client.goose').write_text(source.replace('updateRows(draft);','dirty_probe(draft);')+helper)
    runtime=(directory/'collections_runtime.goose').read_bytes()
    (target/'collections_runtime.goose').write_bytes(runtime)
    subprocess.run([str(tool/'bin/goosew'),str(target/'client.goose'),'--stdlib',str(tool/'stdlib-web'),'-O2','--wasm-max-pages','2048','-o',str(target/'app.wasm')],cwd=root,check=True)
    sources[role]={'sourceDirectory':str(directory.relative_to(root)),
        'originalClientSha256':hashlib.sha256(source.encode()).hexdigest(),
        'runtimeSha256':hashlib.sha256(runtime).hexdigest()}
metadata={'diagnostic':True,'samplesPerCase':100,'repeats':16,'sources':sources,
    'method':'Alternating role order within paired samples. Deterministic identical reset data; final logical-state checksum and host-write counts must agree. No DOM, UTF-8 decoding or paint. Not upstream scores.'}
(out/'build.json').write_text(json.dumps(metadata,indent=2)+'\n')
subprocess.run(['node',str(root/'scripts/profile-collection-dirty.mjs'),str(out)],cwd=root,check=True)
metadata['files']={str(p.relative_to(out)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.rglob('*')) if p.is_file() and p.name!='build.json'}
(out/'build.json').write_text(json.dumps(metadata,indent=2)+'\n')
print(out)
