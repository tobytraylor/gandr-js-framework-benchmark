#!/usr/bin/env python3
"""Focused archive migration proof; never starts browsers or writes published results."""
import json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import run as runner

def rejects(fn):
    try: fn()
    except ValueError: return
    raise AssertionError('expected archive rejection')

with tempfile.TemporaryDirectory(prefix='archive-proof-',dir=runner.BUILD) as temporary:
    fixture=Path(temporary)
    runner.ARCHIVE_RUNS=fixture/'runs';runner.UPSTREAM=fixture/'upstream'
    snapshots=[]
    for index,suffix in enumerate(('a','b'),1):
        identity=f'20990101T00000{index}Z-'+suffix*8
        source=runner.ARCHIVE_RUNS/identity
        (source/'entry').mkdir(parents=True)
        (source/'entry/app.wasm').write_bytes(('renderer-'+suffix).encode())
        (source/'entry/package.json').write_text(json.dumps({'name':'original','js-framework-benchmark':{'frameworkVersion':'prototype'}}))
        (source/'source.zip').write_bytes(b'fixture source snapshot')
        prefix='benchmarks/js-framework/' if index==1 else 'benchmark-fork/frameworks/keyed/gandr/'
        metadata={'status':'passed','upstreamRevision':runner.LOCK['revision'],
                  'sourceHashes':{prefix+'App.gsx':'same',prefix+'data.goose':'same'},
                  'artifacts':{str(f.relative_to(source)):{'sha256':runner.sha(f)} for f in source.rglob('*') if f.is_file()}}
        (source/'manifest.json').write_text(json.dumps(metadata));snapshots.append(identity)
    builds=runner.prepare_comparison(snapshots)
    for name,build in builds.items():
        assert (runner.UPSTREAM/'frameworks/keyed'/name/'app.wasm').read_bytes()==(runner.ARCHIVE_RUNS/build['sourceRun']/'entry/app.wasm').read_bytes()
    changed=runner.ARCHIVE_RUNS/snapshots[1]/'entry/app.wasm'
    before=changed.read_bytes();changed.write_bytes(b'tampered');rejects(lambda:runner.prepare_comparison(snapshots));changed.write_bytes(before)
    manifest=changed.parent.parent/'manifest.json';metadata=json.loads(manifest.read_text());metadata['sourceHashes']['benchmark-fork/frameworks/keyed/gandr/App.gsx']='different';manifest.write_text(json.dumps(metadata));rejects(lambda:runner.prepare_comparison(snapshots))
print('PASS legacy/new archive identities, exact renderer bytes, tamper rejection and mismatched application rejection')
