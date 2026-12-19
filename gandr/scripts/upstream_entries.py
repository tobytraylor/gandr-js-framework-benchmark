"""Build four pinned upstream entries without changing their application source."""
from pathlib import Path
import hashlib,json,subprocess
from context import ADAPTER,FORK

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def build_upstream_entries():
 lock=json.loads((ADAPTER/'upstream.json').read_text());report={}
 for name,info in lock.get('upstreamEntries',{}).items():
  entry=FORK/'frameworks/keyed'/name
  tracked=subprocess.check_output(['git','ls-files','--',str(entry.relative_to(FORK))],cwd=FORK,text=True).splitlines()
  sources=[FORK/p for p in tracked]
  # Fail closed if an upstream application or dependency lock was edited locally.
  for p in sources:
   expected=subprocess.check_output(['git','show',lock['revision']+':'+p.relative_to(FORK).as_posix()],cwd=FORK)
   if p.read_bytes()!=expected:raise SystemExit('Changed pinned upstream entry source: '+str(p))
  source_hashes={p.relative_to(entry).as_posix():sha(p) for p in sources}
  if name in ('vue-vapor','marko'):
   subprocess.run(['npm','ci','--ignore-scripts','--prefer-offline'],cwd=entry,check=True)
   subprocess.run(['npm','run','build-prod'],cwd=entry,check=True)
  paths=list(sources)
  if (entry/'dist').is_dir():paths.extend(p for p in (entry/'dist').rglob('*') if p.is_file())
  outputs={p.relative_to(entry).as_posix():sha(p) for p in sorted(set(paths))}
  report[name]={'inputs':source_hashes,'outputs':outputs,'toolchain':info,'upstreamCommit':lock['revision'],
   'buildKind':'upstream-committed-prebuilt' if name=='dioxus' else 'no-build-required' if name=='vanillajs' else 'local-production-build'}
  print('Upstream reference ready:',name,info['version'],flush=True)
 return report
