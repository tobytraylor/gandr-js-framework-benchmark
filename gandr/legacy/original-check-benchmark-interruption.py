#!/usr/bin/env python3
"""On-demand SIGTERM/checkpoint/owned-server cleanup check; retains its attempt."""
from pathlib import Path
import hashlib
import json
import signal
import subprocess
import time
import urllib.error
import urllib.request

root=Path(__file__).resolve().parents[1]
port=json.loads((root/'config/ports.json').read_text())['benchmarks']['server']
runs=root/'results/framework-benchmark/runs'
before=set(runs.iterdir())
with (root/'results/benchmark-interruption-check.log').open('w') as log:
    process=subprocess.Popen(['python3','scripts/run-framework-benchmark.py','--mode','smoke','--cases','09_clear1k_x8'],cwd=root,stdout=log,stderr=subprocess.STDOUT)
    directory=None
    try:
        deadline=time.monotonic()+60
        while time.monotonic()<deadline:
            for candidate in set(runs.iterdir())-before:
                server_log=candidate/'logs/server.log'
                if (candidate/'checkpoint.json').exists() and server_log.exists() and f'Server running on port {port}' in server_log.read_text():
                    directory=candidate;break
            if directory:break
            if process.poll() is not None:raise AssertionError('Runner exited before interruption point')
            time.sleep(.05)
        assert directory is not None,'No ready checkpoint/server'
        (directory/'interruption-test.json').write_text(json.dumps({'purpose':'Intentional SIGTERM recovery and owned-server cleanup test'})+'\n')
        process.send_signal(signal.SIGTERM)
        assert process.wait(timeout=30)!=0
    finally:
        if process.poll() is None:process.terminate();process.wait(timeout=30)
assert directory is not None
manifest=json.loads((directory/'manifest.json').read_text())
assert manifest['status']=='failed' and any('SIGTERM' in f for f in manifest['failures'])
assert json.loads((directory/'checkpoint.json').read_text())['status']=='failed'
assert not (directory/'dist').exists()
for name,info in manifest['artifacts'].items():
    assert hashlib.sha256((directory/name).read_bytes()).hexdigest()==info['sha256']
try:urllib.request.urlopen(f'http://127.0.0.1:{port}/ls',timeout=1)
except urllib.error.URLError:pass
else:raise AssertionError('Owned server remained after SIGTERM')
report={'run':directory.name,'intentionalInterruption':True,'failedManifestRetained':True,'checkpointRetained':True,'artifactHashesValid':True,'ownedServerStopped':True}
(root/'results/benchmark-interruption-check.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
