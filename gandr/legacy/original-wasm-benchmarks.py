#!/usr/bin/env python3
"""Measure third-party prebuilt modules; this does not compile Goose to Wasm."""
import json
from pathlib import Path
import statistics
import subprocess

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT / ".tools/goose-wasm-bench"
ROWS = {
    "sum": [("Goose array", "sum_goose", "goose"),
            ("Rust Vec", "sum_rust", "rust")],
    "respond": [("Goose DTO", "respond_goose", "goose"),
                ("Goose streaming", "respond_stream_goose", "goose"),
                ("Rust DTO", "respond_dto_rust", "rust"),
                ("Rust streaming", "respond_stream_rust", "rust")],
}
report = {
    "node": subprocess.check_output(["node", "--version"], text=True).strip(),
    "source_commit": subprocess.check_output(
        ["git", "-C", str(REPO), "rev-parse", "HEAD"], text=True).strip(),
    "method": "7 fresh Node processes per module; median runtime; compilation and instantiation excluded",
    "provenance": "Third-party prebuilt modules, not rebuilt here. Native and Wasm use different compiler revisions.",
    "rows": [],
}
for benchmark, variants in ROWS.items():
    for size in ("small", "medium"):
        expected = None
        for label, suffix, language in variants:
            module = REPO / "web/dist/wasm" / f"{benchmark}_{size}_{suffix}.wasm"
            samples = []
            for _ in range(7):
                run = subprocess.run(
                    ["node", "--no-liftoff", "--no-wasm-lazy-compilation",
                     str(REPO / "host/run.mjs"), str(module), language],
                    check=True, capture_output=True, text=True, timeout=60)
                sample = json.loads(run.stdout)
                if sample["code"] != 0 or sample["err"]:
                    raise RuntimeError(sample)
                if expected is None:
                    expected = sample["out"]
                if sample["out"] != expected:
                    raise RuntimeError(f"Checksum mismatch: {module}")
                samples.append(sample)
            row = dict(benchmark=benchmark, size=size, implementation=label,
                       module_bytes=module.stat().st_size, output=expected,
                       median_ms=statistics.median(s["ms"] for s in samples),
                       median_compile_ms=statistics.median(s["compile_ms"] for s in samples),
                       samples=samples)
            report["rows"].append(row)
            print(f"{benchmark:8} {size:6} {label:16} {row['median_ms']:8.2f} ms  {row['module_bytes']:6} bytes", flush=True)
out = ROOT / "results/wasm-benchmarks.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(report, indent=2) + "\n")
print(f"All outputs matched. Saved {out}")
