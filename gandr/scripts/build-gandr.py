#!/usr/bin/env python3
"""Contributor wrapper around the self-contained upstream entry builder."""
import os,subprocess,sys
from context import FORK,BUILD
entry=FORK/'frameworks/keyed/gandr'
raise SystemExit(subprocess.call([sys.executable,str(entry/'build.py'),*sys.argv[1:]],
    env=os.environ|{'GANDR_BENCH_BUILD_OUTPUT':str(BUILD/'benchmark')}))
