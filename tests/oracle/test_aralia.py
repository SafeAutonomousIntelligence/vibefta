"""Aralia golden test: 42 published top-event probabilities (6 significant digits).

Reference: tests/models/aralia/SOURCE_README.md (openpra-org/aralia-fault-tree-dataset v2.0.0,
CC-BY-SA-4.0). Tolerance: half a unit in the 6th significant digit (the published precision).
"""
import json
import os
import re
import shlex
import subprocess

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FTA = os.environ.get("FTA_BIN", os.path.join(ROOT, "build", "release", "vibefta"))
if not os.path.exists(FTA):
    FTA = os.path.join(ROOT, "build", "dev", "vibefta")
ARALIA = os.path.join(ROOT, "tests", "models", "aralia")
EXTRA = shlex.split(os.environ.get("FTA_EXTRA_ARGS", ""))  # e.g. "--reorder sift --reorder-at 1"


def references():
    refs = {}
    with open(os.path.join(ARALIA, "SOURCE_README.md")) as f:
        for line in f:
            m = re.match(r"\|\s*\d+\s*\|\s*(\w+)\s*\|.*\|\s*([\d,.E+]+|unknown)\s*\|\s*([\d.E+-]+|unknown)\s*\|\s*$", line)
            if m and m.group(3) != "unknown":
                refs[m.group(1)] = (m.group(3), m.group(2))
    return refs


REFS = references()

# Corrections to the published table, each with evidence. Every entry needs human review
# (see docs/PROGRESS.md). Values are taken from independent tools, never from fta itself.
CORRECTIONS = {
    # README: 6.07651E-08. GPMC (2.1694159512165e-11), Storm (2.169415951e-11) and XFTA (2.16942e-11)
    # logs in the Coyan artifact (zenodo 11191730) all agree on the value below.
    "das9204": ("2.1694159512165e-11", "GPMC/Storm/XFTA logs, Coyan artifact"),
}
for _k, (_v, _src) in CORRECTIONS.items():
    REFS[_k] = (_v, REFS[_k][1])


def test_reference_table_parsed():
    assert len(REFS) == 42


@pytest.mark.skipif(not os.path.exists(FTA), reason="engine not built")
@pytest.mark.parametrize("name", sorted(REFS))
def test_aralia_probability(name):
    ref_text, _mcs = REFS[name]
    ref = float(ref_text)
    exp10 = int(f"{ref:.5e}".split("e")[1])
    tol = 0.5 * 10 ** (exp10 - 5) * (1 + 1e-9)
    if name in CORRECTIONS:
        tol = 1e-9 * ref
    r = subprocess.run([FTA, "analyze", os.path.join(ARALIA, name + ".xml"), *EXTRA], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    p = out["results"][0]["probability"]["value"]
    assert abs(p - ref) <= tol, f"{name}: engine {p!r} reference {ref_text}"


# Gate values (--task gates) with Boolean optimization (P9) must equal those without it. Regression:
# P9 can turn an observable gate into a new node outside the root's cone that shares nodes with a
# root sub-module; module detection must count that reference (edfpa15b g2: 0.353225 instead of 0.346448).
@pytest.mark.skipif(not os.path.exists(FTA), reason="engine not built")
@pytest.mark.parametrize("name", ["edfpa15b", "edfpa14b", "baobab1", "das9201", "isp9605"])
def test_aralia_gate_values_p9(name):
    def gates(extra, env):
        r = subprocess.run([FTA, "analyze", os.path.join(ARALIA, name + ".xml"), "--task", "gates", *extra],
                           capture_output=True, text=True, timeout=300, env=dict(os.environ, **env))
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)["gates"]
    with_p9 = gates([], {"FTA_PREPROC": "p9-first"})
    without = gates(["--disable", "P9"], {})
    assert with_p9.keys() == without.keys()
    bad = {g: (with_p9[g], without[g]) for g in with_p9 if abs(with_p9[g] - without[g]) > 1e-12 * max(1e-300, abs(without[g]))}
    assert not bad, bad
