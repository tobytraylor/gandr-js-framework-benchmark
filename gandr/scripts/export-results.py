#!/usr/bin/env python3
"""Import finalized published data into Gandr; retain full artifacts in this fork."""
from pathlib import Path
import argparse,hashlib,json,os,shutil,tempfile
from context import RUNS,require_gandr
p=argparse.ArgumentParser(description=__doc__);p.add_argument('run');p.add_argument('--apply',action='store_true',help='Append the verified run to Gandr; default is validation only');a=p.parse_args()
if not a.run or Path(a.run).name!=a.run or a.run in {'.','..'}:p.error('supply one run ID')
source=RUNS/a.run;manifest=json.loads((source/'manifest.json').read_text())
if manifest['id']!=a.run or manifest['status'] not in {'passed','failed'} or not manifest.get('finishedAt'):raise SystemExit('Only a finalized run can be exported')
for name,info in manifest['artifacts'].items():
 rel=Path(name);file=source/rel
 if rel.is_absolute() or '..' in rel.parts or file.is_symlink() or not file.resolve().is_relative_to(source.resolve()):raise SystemExit('Unsafe artifact path')
 if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest()!=info['sha256']:raise SystemExit('Artifact checksum mismatch: '+name)
for file in source.rglob('*'):
 if file.is_symlink():raise SystemExit('Finalized export contains a symlink')
target=require_gandr()/'results/framework-benchmark/runs'/a.run
if target.exists():raise SystemExit('Refusing to overwrite immutable run '+a.run)
print('Validated finalized run; destination:',target)
if a.apply:
 target.parent.mkdir(parents=True,exist_ok=True)
 stage=Path(tempfile.mkdtemp(prefix='.benchmark-import-',dir=target.parent))
 try:
  for file in source.rglob('*'):
   relative=file.relative_to(source)
   if file.is_file() and (relative.as_posix() in {'manifest.json','summary.json'} or relative.parts[0]=='results'):
    dest=stage/relative;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(file,dest)
  if target.exists():raise SystemExit('Destination appeared during import; no overwrite')
  os.rename(stage,target)
 finally:
  if stage.exists():shutil.rmtree(stage)
 print('Appended published JSON; full run artifacts remain in the benchmark checkout. Rebuild the Gandr website.')
