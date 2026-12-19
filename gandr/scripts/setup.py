#!/usr/bin/env python3
"""Prepare only the pinned driver and Gandr entry; never start timings."""
from pathlib import Path
import argparse,json,os,subprocess,sys
from context import ADAPTER,FORK,require_gandr
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--skip-install',action='store_true')
p.add_argument('--include-references',action='store_true',help='Explicitly build the five pinned reference adapters')
a=p.parse_args();require_gandr();lock=json.loads((ADAPTER/'upstream.json').read_text())
subprocess.run(['git','merge-base','--is-ancestor',lock['revision'],'HEAD'],cwd=FORK,check=True)
patch=(ADAPTER/'upstream.patch').read_bytes()
paths=['webdriver-ts/src/benchmarkRunner.ts','webdriver-ts/src/common.ts','webdriver-ts/src/isKeyed.ts','webdriver-ts/src/puppeteerAccess.ts']
actual=subprocess.check_output(['git','diff',lock['revision'],'--',*paths],cwd=FORK)
if actual!=patch:raise SystemExit('Driver patch mismatch; restore/review the pinned transport patch before running')
env={**os.environ,'PUPPETEER_SKIP_DOWNLOAD':'1','PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD':'1'}
if not a.skip_install:
 for name in ['server','webdriver-ts']:
  subprocess.run(['npm','ci','--ignore-scripts','--prefer-offline'],cwd=FORK/name,env=env,check=True)
subprocess.run(['npm','run','compile'],cwd=FORK/'webdriver-ts',env=env,check=True)
subprocess.run([sys.executable,str(ADAPTER/'scripts/build-gandr.py')],cwd=FORK,check=True)
if a.include_references:subprocess.run([sys.executable,str(ADAPTER/'scripts/build-references.py')],cwd=FORK,check=True)
print('Pinned upstream driver and Gandr ready. No timings run; references require explicit opt-in.')
