#!/usr/bin/env python3
"""Prints "RESULT probability compute-ms circuit-nodes" of one vibefta analyze output (bench/p2/dbg.sh)."""
import re
import sys

o = open(sys.argv[1]).read()


def f(pat):
    m = re.search(pat, o)
    return m.group(1) if m else None


print("RESULT", f(r'"probability": \{"value": ([\d.eE+-]+)'), f(r'"analysis": ([\d.]+)'), f(r'"circuitNodes": (\d+)'))
