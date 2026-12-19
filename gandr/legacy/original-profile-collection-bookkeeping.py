#!/usr/bin/env python3
"""Instrument a generated Goose collection copy; never change production outputs."""
from pathlib import Path
import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--label', required=True)
parser.add_argument('--count', type=int, default=100)
parser.add_argument('--source-dir', type=Path, default=ROOT/'build/benchmark', help='Generated source directory or an archived diagnostic directory (uses original-* files)')
parser.add_argument('--snapshot-copy', action='store_true', help='Diagnostic counterfactual: copy slot records without comparing them first')
args = parser.parse_args()
if not re.fullmatch('[a-z0-9-]+', args.label) or not 10 <= args.count <= 1000:
    parser.error('Use a simple label and 10–1000 samples')
out = ROOT/'results/collection-bookkeeping'/(dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'-'+args.label)
out.mkdir(parents=True, exist_ok=False)
source_dir=args.source_dir.resolve()
def source_file(name):
    archived=source_dir/('original-'+name)
    return archived if archived.exists() else source_dir/name
client = source_file('client.goose').read_text()
runtime = source_file('collections_runtime.goose').read_text()
original = {'client.goose': client, 'collections_runtime.goose': runtime}
for name, source in original.items(): (out/('original-'+name)).write_text(source)
if args.snapshot_copy:
    guard='if items_changed && row != old_row { cells[slot] = row; }'
    if client.count(guard)!=1: raise ValueError('Snapshot layout changed')
    client=client.replace(guard,'if items_changed { cells[slot] = row; }',1)

clock = '\nextern fn book_clock() -> f64;\nextern fn book_phase(id:i32,start:f64);\n'
client = client.replace('import collections_runtime;', 'import collections_runtime;'+clock, 1)
runtime = runtime.replace('import std;', 'import std;'+clock, 1)

def once(source, before, after):
    if source.count(before) != 1: raise ValueError('Instrumentation anchor changed: '+before[:100])
    return source.replace(before, after, 1)

# Inclusive function measurements; child phases are reported separately, not summed.
client = once(client, 'fn valid_items(', 'fn valid_items_raw(')
client += '\nfn valid_items(xs:const Row[:]) -> bool { let start=book_clock(); let ok=valid_items_raw(xs); book_phase(2,start); return ok; }\n'
client = once(client, 'export fn flush() {', 'fn flush_raw() {')
client += '\nexport fn flush() { let start=book_clock(); flush_raw(); book_phase(14,start); }\n'
for name, phase, signature, call, result in [
    ('valid_keys', 8, 'plan:Plan&,keys:const i64[:]', 'plan,keys', 'bool'),
    ('same_keys', 5, 'plan:const Plan&,keys:const i64[:]', 'plan,keys', 'bool'),
    ('reconcile', 6, 'plan:Plan&,keys:const i64[:]', 'plan,keys', None),
]:
    runtime = once(runtime, 'fn '+name+'(', 'fn '+name+'_raw(')
    if result:
        runtime += f'\nfn {name}({signature}) -> {result} {{ let start=book_clock(); let ok={name}_raw({call}); book_phase({phase},start); return ok; }}\n'
    else:
        runtime += f'\nfn {name}({signature}) {{ let start=book_clock(); {name}_raw({call}); book_phase({phase},start); }}\n'

copy = 'if pending_items { draft.append(collection_buffer(staged_buffer)); } else { draft.append(collection_buffer(committed_buffer)); }'
if client.count(copy) != 7: raise ValueError('Standard benchmark draft layout changed')
client = client.replace(copy, 'let copy_start=book_clock();\n            '+copy+'\n            book_phase(0,copy_start);')
# Mutation bodies after the committed read view; preserve all original source statements.
pattern = r'(let rows: const Row\[:\] = collection_buffer\(committed_buffer\)\[\.\.\];\n)(.*?)(\n            if valid_items\(draft\))'
client, matches = re.subn(pattern, lambda m:m[1]+'            let mutation_start=book_clock();\n'+m[2]+'\n            book_phase(1,mutation_start);'+m[3], client, flags=re.S)
if matches != 7: raise ValueError('Standard benchmark mutation layout changed')
client = once(client, '        let prior_buffer = committed_buffer;', '        let commit_start=book_clock();\n        let prior_buffer = committed_buffer;')
client = once(client, 'collection_buffer(staged_buffer).clear(); pending_items = false;', 'collection_buffer(staged_buffer).clear(); pending_items = false; book_phase(3,commit_start);')
keys = 'var keys: i64[>..] = []; for &row in collection_buffer(committed_buffer) { keys.push(row.id); }'
client = once(client, keys, 'let keys_start=book_clock(); '+keys+' book_phase(4,keys_start);')

# Reconciliation subphases exclude the validation child measured by phase 8.
old_index = '    plan.hash_values = [0; 65536];\n    for slot,i in plan.order {'
if old_index in runtime:
    runtime = once(runtime, old_index, '    let index_start=book_clock();\n'+old_index)
else:
    runtime = once(runtime, '    for slot,i in plan.order {', '    let index_start=book_clock();\n    for slot,i in plan.order {')
runtime = once(runtime, '    var next: i64[>..]', '    book_phase(9,index_start); let match_start=book_clock();\n    var next: i64[>..]')
runtime = once(runtime, '    let removed_count =', '    book_phase(10,match_start); let lifetime_start=book_clock();\n    let removed_count =')
runtime = once(runtime, '    var tails: i64[>..]', '    book_phase(11,lifetime_start); let lis_start=book_clock();\n    var tails: i64[>..]')
runtime = once(runtime, '    plan.order.clear();', '    book_phase(12,lis_start); let final_index_start=book_clock();\n    plan.order.clear();')
runtime = once(runtime, '\n}\n\nfn valid_keys(', '\n    book_phase(13,final_index_start);\n}\n\nfn valid_keys(') if '\n}\n\nfn valid_keys(' in runtime else runtime
# The reconciliation wrapper follows the raw body; close its phase at the exact body end.
if 'book_phase(13,final_index_start)' not in runtime:
    end = runtime.index('\nfn valid_keys(', runtime.index('fn reconcile_raw('))
    close = runtime.rfind('\n}', 0, end)
    runtime = runtime[:close]+'\n    book_phase(13,final_index_start);'+runtime[close:]

(out/'client.goose').write_text(client)
(out/'collections_runtime.goose').write_text(runtime)
tool = ROOT/'.tools/goose-to-wasm-v2026.5-2-linux-x64'
subprocess.run([str(tool/'bin/goosew'), str(out/'client.goose'), '--stdlib', str(tool/'stdlib-web'), '-O2', '--wasm-max-pages', '2048', '-o', str(out/'app.wasm')], cwd=ROOT, check=True)
metadata = {'label':args.label, 'diagnostic':True, 'samplesPerCase':args.count,
    'sourceDirectory':str(source_dir),
    'counterfactual':'copy without snapshot equality guard' if args.snapshot_copy else None,
    'originalHashes':{name:hashlib.sha256(source.encode()).hexdigest() for name,source in original.items()},
    'files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir()) if p.is_file()},
    'notes':'Generated Goose instrumented copy. Node clock, no-op DOM capabilities, manual synchronous event/flush. No paint or DOM/UTF-8 decode costs. Phases include nested children; do not sum inclusive phases. Not upstream scores.'}
(out/'build.json').write_text(json.dumps(metadata,indent=2)+'\n')
subprocess.run(['node',str(ROOT/'scripts/profile-collection-bookkeeping.mjs'),str(out),str(args.count)],cwd=ROOT,check=True)
print(out)
