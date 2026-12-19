# Gandr benchmark integration

This is the [Gandr fork](https://github.com/tobytraylor/gandr-js-framework-benchmark)
of krausest/js-framework-benchmark. Upstream
is pinned in upstream.json; driver workloads, warmups, trace statistics and keyed
checks stay upstream. Only the reviewed local-port/CDP/batching patch is applied.
The local integration is maintained on the `gandr` branch. Upstream PR submission
is deferred until Gandr is public; no upstream acceptance is claimed.

Set GANDR_ROOT to a Gandr source checkout with its matched native/Wasm tools.
The default is a sibling ~/dev/gandr when this fork lives under ~/dev/gandr-benchmarks.
No compiler/runtime source is copied or forked here: the build consumes the
selected checkout, writes generated artifacts under gandr/build and builds the
entry under frameworks/keyed/gandr. Node and Python are benchmark-contributor tools.

```sh
export GANDR_ROOT=/path/to/gandr
python3 gandr/scripts/setup.py
python3 gandr/scripts/build-gandr.py
python3 gandr/scripts/run.py --mode smoke
# Only on a quiet machine, when a timing run is explicitly wanted:
python3 gandr/scripts/run.py --mode cpu --count 15 --quiet-machine
```

The default runner measures Gandr only. --all-frameworks explicitly builds/runs
the five version-pinned adapters in references/ plus Vanilla JS, Vue Vapor,
Dioxus and Marko from the pinned upstream checkout. The Dioxus entry uses its
upstream-committed prebuilt Wasm, explicitly recorded as such; Vue Vapor is a
prerelease. All entries must pass the same keyed check before timings. Historical aliases and saved
comparison semantics are retained. Ports5591–5593 are Gandr's registered benchmark
ports; do not run a second benchmark server concurrently. CDP uses pipes.

New attempts and logs stay under gandr/results/framework-benchmark/runs. They do
not write to Gandr's immutable published results. Set GANDR_BENCH_ARCHIVES to an
existing run directory for read-only --compare-runs input; renderer hashes and
application hashes must match. Export selected finalized attempts explicitly with
export-results.py after review. No measurements are published automatically.

The original diagnostic sources are retained in legacy/ without claiming they
were requalified. All prior published scores remain unchanged by this migration.

Exports verify the full finalized run locally, then copy only its original
manifest, raw result JSON and summary into Gandr. Full recordings, traces,
binaries and source archives stay in this benchmark repository's results tree
and separate archival storage; website builds validate the published data.

Version-updated reference adapters are authored once under `gandr/references/`;
the corresponding `frameworks/keyed/*-latest` directories are ignored generated
build trees. The exact Cargo/npm locks are committed with those authored sources.
`gandr/published/` contains the compact validated browser capture; full run archives
remain ignored under `gandr/results/`.
