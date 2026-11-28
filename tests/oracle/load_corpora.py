#!/usr/bin/env python3
"""Loads every benchmark corpus with `vibefta validate` and summarises (M0 acceptance).

A file "loads" when the reader parses it into the model without crashing or hanging. Constructs
outside the format are reported as warnings; dynamic gates are recognised. Exit code 1 if any file
of a corpus marked `must_validate` produces an error, or if any file crashes the reader.
"""
import argparse
import collections
import glob
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXT = os.path.join(ROOT, "benchmarks", "external")

CORPORA = [
    # name, glob, must_validate (no errors expected)
    ("aralia (committed)", "tests/models/aralia/*.xml", True),
    ("robotics literature", "benchmarks/robotics/literature/*.dft", True),
    ("bdds-strike-back SFT", "benchmarks/external/bdds-strike-back/extracted/artifact/sft-benchmarks/**/*.dft", True),
    ("bdds-strike-back DFT", "benchmarks/external/bdds-strike-back/extracted/artifact/dft-benchmarks/**/*.dft", True),
    ("coyan artifact", "benchmarks/external/coyan-artifact/extracted/benchmarks/dfts/**/*.dft", True),
    ("ffort", "benchmarks/external/ffort/**/*.dft", False),
    ("scram inputs", "benchmarks/external/scram-input/input/**/*.xml", False),
    ("openpra synthetic", "benchmarks/external/openpra-synthetic-models/models/*/openpsa/*.xml", False),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fta", default=os.path.join(ROOT, "build", "dev", "vibefta"))
    ap.add_argument("--max-files", type=int, default=0, help="limit per corpus (0 = all)")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    failed = False
    for name, pattern, must in CORPORA:
        files = sorted(glob.glob(os.path.join(ROOT, pattern), recursive=True))
        if not files:
            print(f"{name:24s} (not present, skipped)")
            continue
        if args.max_files:
            files = files[: args.max_files]
        ok = invalid = crashed = 0
        codes = collections.Counter()
        examples = {}
        for f in files:
            try:
                r = subprocess.run([args.fta, "validate", f], capture_output=True, text=True, timeout=60)
            except subprocess.TimeoutExpired:
                crashed += 1
                examples.setdefault("TIMEOUT", f)
                continue
            if r.returncode == 0:
                ok += 1
            elif r.returncode == 1:
                invalid += 1
            else:
                crashed += 1
                examples.setdefault(f"EXIT{r.returncode}", f + ": " + r.stderr.strip()[-200:])
            for m in re.finditer(r"\b(error|warning) \[([A-Z0-9-]+)\]", r.stderr):
                codes[(m.group(1), m.group(2))] += 1
                if m.group(1) == "error":
                    examples.setdefault(m.group(2), f)
        status = "OK" if (invalid == 0 or not must) and crashed == 0 else "FAIL"
        if status == "FAIL":
            failed = True
        print(f"{name:24s} {len(files):5d} files  valid {ok:5d}  invalid {invalid:4d}  crashed {crashed:3d}  {status}")
        if not args.quiet:
            for (sev, code), n in codes.most_common(8):
                print(f"{'':26s}{sev:7s} {code:28s} x{n}")
            for code, ex in list(examples.items())[:4]:
                print(f"{'':26s}e.g. {code}: {os.path.relpath(ex, ROOT) if os.path.exists(ex) else ex}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
