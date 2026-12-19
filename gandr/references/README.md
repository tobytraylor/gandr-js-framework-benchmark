# Primary reference implementations

**Svelte added at Toby's next request:** Svelte 5.60.2 ([release](https://github.com/sveltejs/svelte/releases/tag/svelte%405.60.2)) uses upstream `keyed/svelte`, including its Svelte 5 runes and keyed each block. Application sources and Rollup/Terser production build are unchanged; the Svelte dependency is pinned exactly and the local package name identifies the adapter. The npm lock and bundle hashes are retained. It joins Gandr, Solid, Leptos, React and Vue in run `20261209T034829Z-a11ae3be` (all six keyed checks and 54 CPU measurements passed); previous runs remain immutable.

**Expanded at Toby's subsequent request:** React 19.3.1 / react-dom 19.3.1 and Vue 3.5.47 join Solid/Leptos in the primary comparison group. This supersedes the earlier two-reference policy below. React uses upstream `keyed/react-hooks` with its production Webpack/Babel/Terser build and no React Compiler; Vue uses upstream `keyed/vue` SFC/Vite production build. Application workloads remain upstream; dependency versions are pinned, and Vue's deployment base is changed to `/frameworks/keyed/vue-latest/dist/`. Their npm locks and generated bundle hashes are retained.


Toby's December 8, 2026 policy: compare Gandr with **Leptos and current stable SolidJS**. Older vanilla runs remain archived harness evidence, not primary score tables.

Pinned on this date: **Solid 2.0.5**, `@solidjs/web` 2.0.5 and `@solidjs/babel-plugin` 2.0.4; **Leptos 0.8.23** (0.9.0-rc2 is a prerelease). Sources: [Solid releases](https://github.com/solidjs/solid/releases), [Leptos releases](https://github.com/leptos-rs/leptos/releases). These are local version-updated adapters of the pinned upstream benchmark examples, not official upstream published results. Upstream still pins Solid Next 2.0.0-rc.18 and its prebuilt Leptos 0.7.0 entry. We do not substitute those older builds under a “latest” label.

- `solid-latest` starts from upstream `keyed/solid-next`: workload/application source unchanged, with dependencies upgraded/pinned to the above stable versions. npm lockfile preserves transitive dependencies. Production Rollup/Babel/Terser configuration stays upstream.
- `leptos-latest` starts from upstream `keyed/leptos`. Pin Leptos 0.8.23 and use stable Rust with `csr`/`delegation`; remove the `nightly` feature. Required compatibility adjustments: explicitly dereference randomly chosen strings before joining, pass the selector key by reference, call `.set(...)` explicitly, and read the label through a closure so the template works without nightly callable signals. Retain `template!` row rendering, keyed `For`, per-row labels, selector behavior and upstream workload. Cargo.lock preserves dependency resolution. Release flags retain LTO, one codegen unit and wasm-opt `-O4`.

Build via `python3 gandr/scripts/build-references.py` after the pinned upstream server/driver setup. `wasm32-unknown-unknown` must be installed in the Rust toolchain. wasm-pack 0.15.1 and build-tool lockfiles are pinned here; the package/tool is installed under `.tools/benchmark-build-tools`. Cache/source/artifact hashes and reference toolchain settings are written to `build/benchmark-references.json` and archived with each measured run. All references must pass upstream keyed/DOM checks before timings.

The driver configuration is [upstream.json](../upstream.json). These exact pins are intentional; the runner does not silently upgrade dependencies when a new release appears.

The source layouts/word lists are adapted from krausest/js-framework-benchmark, retaining its [license](../LICENSE.upstream). Changing a version means rebuilding and collecting a new run, not rewriting historical samples.
