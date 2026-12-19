#!/usr/bin/env python3
"""Run pinned upstream checks/timings and retain immutable, self-describing artifacts."""
from pathlib import Path
import argparse
import datetime as dt
import hashlib
import json
import math
import os
import platform
import re
import shutil
import signal
import statistics
import subprocess
import time
import urllib.request
import uuid
import zipfile

from context import ADAPTER, FORK, BUILD, RUNS, ARCHIVE_RUNS, GANDR, require_gandr, source_name
ROOT = GANDR
UPSTREAM = FORK
LOCK = json.loads((ADAPTER/'upstream.json').read_text())
PORTS = json.loads((ADAPTER/'ports.json').read_text())['benchmarks']

def canonical_framework(name):
    # Read-only aliases preserve archived evidence across the project rename.
    return LOCK.get('historicalFrameworkAliases',{}).get(name,name)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def tree_sha(directory):
    digest=hashlib.sha256()
    for path in sorted(directory.rglob('*')):
        if path.is_file(): digest.update(str(path.relative_to(directory)).encode()); digest.update(path.read_bytes())
    return digest.hexdigest()

def output(command, cwd=ROOT):
    return subprocess.check_output(command, cwd=cwd, text=True, stderr=subprocess.STDOUT).strip()

def validate_results(directory, expected, count):
    """A zero exit status is insufficient: require every expected framework/case."""
    if not expected or count<2: raise ValueError('CPU comparison requires a nonempty expected matrix and at least two samples')
    found = {}
    for path in sorted(directory.glob('*.json')):
        data = json.loads(path.read_text())
        identity = (data['framework'], data['benchmark'])
        if identity not in expected or identity in found or data['type'] != 'cpu' or data['keyed'] is not True:
            raise ValueError(f'Unexpected/duplicate result {path.name}')
        for metric in ('total', 'script', 'paint'):
            stats = data['values'][metric]
            values = stats['values']
            # Upstream intentionally records ten extra select-row samples.
            minimum = count + (10 if data['benchmark']=='04_select1k' else 0)
            if len(values) != minimum or not all(isinstance(x,(int,float)) and math.isfinite(x) and x>=0 for x in values):
                raise ValueError(f'Invalid samples in {path.name}/{metric}')
            if not all(math.isfinite(stats[k]) and stats[k]>=0 for k in ('min','max','median','mean','stddev')):
                raise ValueError(f'Invalid statistics in {path.name}/{metric}')
            recomputed={'min':min(values),'max':max(values),'median':statistics.median(values),
                        'mean':statistics.mean(values),'stddev':statistics.stdev(values)}
            if not all(math.isclose(stats[key],value,rel_tol=1e-9,abs_tol=1e-9) for key,value in recomputed.items()):
                raise ValueError(f'Statistics disagree with raw samples in {path.name}/{metric}')
        found[identity] = {'file': path.name, **data}
    missing = expected-set(found)
    if missing:
        raise ValueError(f'Missing expected results: {sorted(missing)}')
    return list(found.values())

def prepare_comparison(run_ids):
    """Use exact archived renderers; only discovery labels are changed."""
    builds={}; manifests=[]
    for role,run_id in zip(('before','after'),run_ids):
        if not re.fullmatch(r'\d{8}T\d{6}Z-[a-f0-9]{8}',run_id):raise ValueError('Invalid comparison run ID')
        source=ARCHIVE_RUNS/run_id
        manifest=json.loads((source/'manifest.json').read_text())
        if manifest['status']!='passed' or manifest['upstreamRevision']!=LOCK['revision'] or not (source/'entry').is_dir():
            raise ValueError('Comparison requires a passed archived Goose entry on the pinned upstream revision')
        entry_files=['entry/'+str(p.relative_to(source/'entry')) for p in (source/'entry').rglob('*') if p.is_file()]
        for name in ['source.zip',*entry_files]:
            file=source/name
            if not file.resolve().is_relative_to(source.resolve()) or sha(file)!=manifest['artifacts'][name]['sha256']:
                raise ValueError('Changed comparison source: '+name)
        name='goose-compare-'+role;destination=UPSTREAM/'frameworks/keyed'/name
        if destination.exists():
            if not (destination/'.goose-comparison.json').exists():raise ValueError('Refusing to replace unowned comparison entry')
            shutil.rmtree(destination)
        shutil.copytree(source/'entry',destination)
        package=json.loads((destination/'package.json').read_text())
        package['name']='js-framework-benchmark-'+name
        package['js-framework-benchmark']['frameworkVersion']=package['js-framework-benchmark']['frameworkVersion']+'-'+role
        (destination/'package.json').write_text(json.dumps(package,indent=2)+'\n')
        (destination/'.goose-comparison.json').write_text(json.dumps({'sourceRun':run_id})+'\n')
        builds[name]={'role':role,'sourceRun':run_id,'sourceManifestSha256':sha(source/'manifest.json'),
            'sourceArchiveSha256':sha(source/'source.zip'),'metadataOverrides':['package name','framework discovery version suffix'],
            'outputs':{str(p.relative_to(destination)):sha(p) for p in sorted(destination.rglob('*')) if p.is_file()}}
        manifests.append(manifest)
    for name in ('App.gsx','data.goose'):
        def application_hash(manifest):
            for key in ('benchmarks/js-framework/'+name,'benchmark-fork/frameworks/keyed/gandr/'+name):
                if key in manifest['sourceHashes']:return manifest['sourceHashes'][key]
            raise ValueError('Archived application source hash missing: '+name)
        if application_hash(manifests[0])!=application_hash(manifests[1]):raise ValueError('Comparison application sources differ')
    return builds

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('smoke','cpu'), default='smoke')
    parser.add_argument('--count', type=int, default=3, help='CPU repetitions; upstream warmups and extra select samples are retained')
    parser.add_argument('--headful', action='store_true', help='Requires a desktop/display; default is explicitly labeled headless research data')
    parser.add_argument('--chrome', type=Path)
    parser.add_argument('--reuse-server', action='store_true', help='Use an already running pinned server on the configured benchmark port')
    parser.add_argument('--cases', nargs='+', choices=LOCK['cpuCases'], default=LOCK['cpuCases'])
    selection=parser.add_mutually_exclusive_group()
    selection.add_argument('--all-frameworks',action='store_true',help='Explicitly rebuild and rerun every pinned reference; default is Gandr only')
    selection.add_argument('--compare-runs',nargs=2,metavar=('BEFORE','AFTER'),help='Measure two checksum-validated archived Goose entries with the upstream harness')
    parser.add_argument('--quiet-machine',action='store_true',help='Record user-confirmed quiet workload; does not assert CPU/power isolation')
    args = parser.parse_args()
    if args.count < (2 if args.mode=='cpu' else 1): parser.error('CPU results require at least two samples; use smoke for one-shot correctness')
    chrome = args.chrome
    if not chrome:
        candidates = sorted((Path.home()/'.cache/ms-playwright').glob('chromium-*/chrome-linux64/chrome'),
                            key=lambda path: int(path.parts[-3].split('-')[-1]), reverse=True)
        if not candidates: parser.error('Supply --chrome /path/to/chrome')
        chrome = candidates[0]
    chrome=chrome.expanduser().resolve()
    revision = output(['git','-C',str(UPSTREAM),'rev-parse','HEAD'])
    if subprocess.run(['git','merge-base','--is-ancestor',LOCK['revision'],'HEAD'],cwd=UPSTREAM).returncode:raise SystemExit('Fork does not contain the pinned upstream base')
    actual_patch = subprocess.check_output(['git','diff',LOCK['revision'],'--','webdriver-ts/src/benchmarkRunner.ts','webdriver-ts/src/common.ts','webdriver-ts/src/isKeyed.ts','webdriver-ts/src/puppeteerAccess.ts'], cwd=UPSTREAM)
    if actual_patch != (ADAPTER/'upstream.patch').read_bytes():
        raise SystemExit('Driver transport patch mismatch; run setup-framework-benchmark.py')
    # Recompile so a stale dist tree cannot silently change what the run measures.
    subprocess.run(['npm','run','compile'], cwd=UPSTREAM/'webdriver-ts', check=True)
    comparison=prepare_comparison(args.compare_runs) if args.compare_runs else {}
    measured_frameworks=['keyed/'+name for name in comparison] if comparison else LOCK['frameworks'] if args.all_frameworks else ['keyed/gandr']
    if not comparison:
        subprocess.run(['python3',str(ADAPTER/'scripts/build-gandr.py')], cwd=ROOT, check=True)
        if args.all_frameworks:subprocess.run(['python3',str(ADAPTER/'scripts/build-references.py')], cwd=ROOT, check=True)
    run_id = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]
    directory = RUNS/run_id
    directory.mkdir(parents=True, exist_ok=False)
    (directory/'logs').mkdir(); (directory/'results').mkdir(); (directory/'traces').mkdir()
    (directory/'dist').symlink_to(UPSTREAM/'webdriver-ts/dist', target_is_directory=True)
    env = {**os.environ, 'PORT': str(PORTS['server']), 'HOST': '127.0.0.1',
           'GOOSE_BENCH_CHROME_PORT': str(PORTS['chrome']), 'GOOSE_BENCH_DRIVER_PORT': str(PORTS['driver']),
           'GOOSE_BENCH_BATCHING':'0', 'LANG':'en_US.UTF-8'}
    require_gandr()
    sources = [*sorted((ROOT/'packages/compiler').rglob('*.goose')), *sorted((ROOT/'packages/formatting').rglob('*.goose')), *sorted((ROOT/'packages/runtime/text').rglob('*')), *sorted((ROOT/'packages/browser/vendor').rglob('*')),
               *sorted((ADAPTER/'scripts').glob('*.py')), *sorted((ADAPTER/'references').rglob('*')), *sorted((UPSTREAM/'frameworks/keyed/gandr').glob('*.gsx')), *sorted((UPSTREAM/'frameworks/keyed/gandr').glob('*.py')),
               UPSTREAM/'frameworks/keyed/gandr/data.goose', ADAPTER/'upstream.json', ADAPTER/'upstream.patch',ADAPTER/'ports.json',
               ROOT/'scripts/goose',ROOT/'scripts/gsxc',ROOT/'packages/runtime/collections/collections_runtime.goose',ROOT/'packages/browser/collection-bridge.js']
    wasm_tool=Path(os.environ.get('GANDR_BENCH_WASM_TOOLCHAIN',ROOT/'.tools/goose-to-wasm-v2026.6-10-linux-x64')).resolve()
    manifest = {'schema':1, 'id':run_id, 'startedAt':dt.datetime.now(dt.timezone.utc).isoformat(), 'status':'running',
        'mode':args.mode, 'launchMode':'headful' if args.headful else 'headless', 'upstreamRevision':LOCK['revision'],'forkRevision':revision,
        'runner':LOCK['runner'], 'frameworks':measured_frameworks, 'cases':args.cases, 'count':args.count,
        'runScope':'archived-goose-comparison' if comparison else 'all-frameworks' if args.all_frameworks else 'goose-only',
        'workloadContext':'user-confirmed quiet' if args.quiet_machine else 'shared development workload',
        'userContext':os.environ.get('GANDR_BENCH_WORKLOAD_NOTE',''),
        'effectiveCount':1 if args.mode=='smoke' else args.count,
        'browserStartupPolicy':'One retry for puppeteer.launch TimeoutError before any page/workload; no measured-work retries',
        'batching':False, 'cpuThrottling':'Upstream per-case factors enabled', 'browserViewport':[1280,800], 'cdpTransport':'pipe',
        'sourceHashes':{source_name(path):sha(path) for path in sources if path.is_file()},
        'browser':{'version':output([str(chrome),'--version']), 'binary':str(chrome), 'sha256':sha(chrome)},
        'system':{'platform':platform.platform(), 'cpu':platform.processor(), 'logicalCPUs':os.cpu_count(),
                  'cpuInfo':Path('/proc/cpuinfo').read_text().split('\n\n')[0],
                  'memoryInfo':Path('/proc/meminfo').read_text().splitlines()[:3],
                  'governors':{str(p):p.read_text().strip() for p in Path('/sys/devices/system/cpu').glob('cpu*/cpufreq/scaling_governor')},
                  'loadAverage':list(os.getloadavg()), 'isolation':'Shared development machine; no CPU pinning/power control or display isolation.'},
        'toolchain':{'node':output(['node','--version']), 'gsxcBinarySha256':sha(ROOT/'build/gsxc'),
                     'nativeGooseVersion':output([str(ROOT/'scripts/goose'),'--version']),
                     'wasmGooseVersion':output([str(wasm_tool/'bin/goosew'),'--version']),
                     'nativeGoose':sha(ROOT/'.tools/goose-v2026.6-linux-x64/goose'),
                     'wasmGoose':sha(wasm_tool/'bin/goosew'),
                     'wasmStdlibSha256':tree_sha(wasm_tool/'stdlib-web')},
        'ports':PORTS, 'commands':[], 'warnings':['Exploratory local data; not an upstream official result.'], 'failures':[]}
    manifest['build'] = {} if comparison else json.loads((BUILD/'benchmark/build.json').read_text())
    manifest['referenceBuilds']=json.loads((BUILD/'benchmark-references.json').read_text()) if args.all_frameworks else {}
    if comparison:
        manifest['comparisonBuilds']=comparison
        manifest['sourceScope']='Workspace hashes describe the measurement harness; comparison renderer provenance is in each archived source manifest/zip.'
        for name,build in comparison.items():
            target=directory/'comparisons'/name;target.mkdir(parents=True)
            original=ARCHIVE_RUNS/build['sourceRun']
            shutil.copytree(UPSTREAM/'frameworks/keyed'/name,target/'entry')
            shutil.copy2(original/'manifest.json',target/'source-manifest.json')
            shutil.copy2(original/'source.zip',target/'source.zip')
    else:shutil.copytree(UPSTREAM/'frameworks/keyed/gandr', directory/'entry')
    for reference in manifest['referenceBuilds']:
        shutil.copytree(UPSTREAM/'frameworks/keyed'/reference,directory/'references'/reference,
                        ignore=shutil.ignore_patterns('node_modules','target','.git'))
    evidence=ROOT/'results/collections-checks.json'
    if evidence.exists(): shutil.copy2(evidence,directory/'collections-checks.json')
    manifest['caseDefinitions'] = json.loads(output(['node','--input-type=module','-e',
        'import {cpuBenchmarkInfosArray} from "./dist/benchmarksCommon.js"; console.log(JSON.stringify(cpuBenchmarkInfosArray));'],cwd=UPSTREAM/'webdriver-ts'))
    with zipfile.ZipFile(directory/'source.zip','x',compression=zipfile.ZIP_DEFLATED) as archive:
        for source in sources:
            if source.is_file(): archive.write(source,source_name(source))
        for source in (BUILD/'benchmark').glob('*.goose'): archive.write(source,source_name(source))
    shutil.copy2(ADAPTER/'upstream.patch', directory/'upstream.patch')
    shutil.copy2(ADAPTER/'LICENSE.upstream', directory/'LICENSE.upstream')
    for package in ('server','webdriver-ts'):
        shutil.copy2(UPSTREAM/package/'package-lock.json', directory/(package+'-package-lock.json'))
    if not args.headful: manifest['warnings'].append('Headless Chrome; rendering trace checks still apply. Do not compare with unrelated headful/official-machine results.')
    if args.quiet_machine:manifest['warnings'].append('User confirmed other workloads stopped; CPU frequency, power and display remain uncontrolled.')
    server = None
    def checkpoint():
        temporary=directory/'checkpoint.tmp'
        temporary.write_text(json.dumps(manifest,indent=2)+'\n')
        temporary.replace(directory/'checkpoint.json')
    def interrupted(signum, frame):
        raise InterruptedError('Interrupted by '+signal.Signals(signum).name)
    previous_term=signal.signal(signal.SIGTERM,interrupted)
    checkpoint()
    def run(command, log, cwd=directory):
        manifest['commands'].append({'argv':command, 'cwd':str(cwd)})
        checkpoint()
        with (directory/'logs'/log).open('w') as stream:
            result = subprocess.run(command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=int(os.environ.get('GANDR_BENCH_COMMAND_TIMEOUT','10800')))
        if result.returncode: raise RuntimeError(f'{log} exited {result.returncode}')
        return (directory/'logs'/log).read_text()
    try:
        if not args.reuse_server:
            stream = (directory/'logs/server.log').open('w')
            server = subprocess.Popen(['npm','start'], cwd=UPSTREAM/'server', env=env, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
        frameworks = None
        for _ in range(100):
            if server and server.poll() is not None: raise RuntimeError('Owned benchmark server failed to start (possibly a port collision)')
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{PORTS["server"]}/ls', timeout=1) as response: frameworks=json.load(response)
                break
            except OSError: time.sleep(.1)
        if frameworks is None: raise RuntimeError('Benchmark server did not become ready')
        selected = [f for f in frameworks if f'{f["type"]}/{f["directory"]}' in measured_frameworks]
        if len(selected) != len(measured_frameworks): raise RuntimeError('Server is missing expected frameworks')
        manifest['frameworkMetadata'] = selected
        common = ['--framework', *measured_frameworks, '--chromeBinary', str(chrome)]
        if not args.headful: common.append('--headless')
        keyed = run(['node',str(UPSTREAM/'webdriver-ts/dist/isKeyed.js'),*common], 'isKeyed.log')
        if 'ERROR' in keyed or not all(f['frameworkVersionString']+' is keyed for' in keyed for f in selected):
            raise RuntimeError('Upstream keyed gate did not confirm every selected implementation')
        manifest['keyedChecks']='passed'
        command = ['node',str(UPSTREAM/'webdriver-ts/dist/benchmarkRunner.js'),*common,'--runner',LOCK['runner'],'--count',str(args.count),'--benchmark',*args.cases]
        if args.mode=='smoke': command.append('--smoketest')
        log = run(command,'benchmark.log')
        # The upstream parent can also swallow failures. Require an explicit clean end.
        if 'The following benchmarks failed:' in log or 'ERROR in run Benchmark' in log or 'Executing ' in log and ' failed:' in log:
            raise RuntimeError('Upstream benchmark reported failed cases; see benchmark.log')
        expected={(f['frameworkVersionString'],case) for f in selected for case in args.cases}
        if args.mode=='cpu':
            data=validate_results(directory/'results', expected, args.count)
            for name,build in {**manifest['referenceBuilds'],**comparison}.items():
                for filename,digest in build['outputs'].items():
                    if sha(UPSTREAM/'frameworks/keyed'/name/filename)!=digest:
                        raise RuntimeError('Reference artifact changed during measurement: '+name+'/'+filename)
            (directory/'summary.json').write_text(json.dumps({'schema':1,'results':data},indent=2)+'\n')
        else:
            # Smoke intentionally writes no JSON: demand a successful duration for each pair.
            for f in selected:
                for case in args.cases:
                    if f'duration for {f["directory"]} and {case}:' not in log:
                        raise RuntimeError('Smoke did not finish every requested framework/case')
        if not comparison:
            for filename,info in manifest['build']['assets'].items():
                if sha(UPSTREAM/'frameworks/keyed/gandr'/filename)!=info['sha256']:
                    raise RuntimeError('Gandr artifact changed during measurement: '+filename)
        for source in sources:
            if source.is_file() and sha(source)!=manifest['sourceHashes'][source_name(source)]:
                raise RuntimeError('Source changed during measurement: '+source_name(source))
        if sha(ROOT/'build/gsxc')!=manifest['toolchain']['gsxcBinarySha256'] or sha(wasm_tool/'bin/goosew')!=manifest['toolchain']['wasmGoose']:
            raise RuntimeError('Compiler changed during measurement')
        manifest['status']='passed'
    except (Exception, KeyboardInterrupt) as error:
        manifest['status']='failed'; manifest['failures'].append(str(error)); print(f'FAILED: {error}', flush=True)
    finally:
        signal.signal(signal.SIGTERM,signal.SIG_IGN)
        if server and server.poll() is None:
            try: os.killpg(server.pid,signal.SIGTERM)
            except ProcessLookupError: pass
            try: server.wait(timeout=10)
            except subprocess.TimeoutExpired: os.killpg(server.pid,signal.SIGKILL); server.wait()
        (directory/'dist').unlink(missing_ok=True)
        manifest['browserStartupRetriesByPhase']={name:(directory/'logs'/name).read_text(errors='replace').count('[browser-startup-retry]')
            for name in ('isKeyed.log','benchmark.log') if (directory/'logs'/name).exists()}
        manifest['browserStartupRetries']=sum(manifest['browserStartupRetriesByPhase'].values())
        manifest['finishedAt']=dt.datetime.now(dt.timezone.utc).isoformat()
        checkpoint()
        manifest['artifacts']={str(path.relative_to(directory)):{'bytes':path.stat().st_size,'sha256':sha(path)}
            for path in sorted(directory.rglob('*')) if path.is_file()}
        (directory/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        print(f'{manifest["status"]}: {directory}',flush=True)
        signal.signal(signal.SIGTERM,previous_term)
    return 0 if manifest['status']=='passed' else 1

if __name__=='__main__': raise SystemExit(main())
