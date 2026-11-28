#!/usr/bin/env python3
"""Generate XFTA scripts for an Open-PSA MEF model, run XFTA, parse its results (stdlib only).

XFTA (Antoine Rauzy, AltaRica Association, freeware without source) is used strictly as a black box:
we write a model + script in the documented input languages, run `xftar script.xfta` and read the
documented tab-separated result file. Reference for every construct used here:
  [Book] A. Rauzy, "Probabilistic Safety Analysis with XFTA", AltaRica Association, 2020,
         ISBN 978-82-692273-0-7 (Rauzy2020-XFTABook.pdf, linked from the XFTA download page).
  [BSB]  "BDDs Strike Back" artifact, tools/translate.py (write_xml_xfta, write_xfta_prob/vec/importance).
  [Coyan] Coyan artifact, benchmarks/xfta/*/*.xfta and run_benchmarks*.sh.

Model translation (XFTA reads the *new* Open-PSA format of [Book] 5.8, not the full MEF 2.0d):
  * <define-fault-tree>/<model-data>/<define-component> containers are flattened: all definitions go at
    top level of <opsa-mef> (as in [BSB] write_xml_xfta); XFTA rejects <define-fault-tree> (syntax error).
  * <system-mission-time/> -> <mission-time/> ([Book] Table 6.1; [BSB] write_xml_xfta).
  * <constant value="true|false"/> -> <true/>|<false/> ([Book] Table 5.4 / 6.1).
  * xor(a,b) -> cardinality(min=1,max=1), iff(a,b) -> not(xor), imply(a,b) -> or(not a, b),
    null(x) -> x: only the connectives of [Book] Table 5.4 are emitted.
  * Untyped <event name=.../> references are resolved to gate/basic-event/house-event.
  * Names that do not follow [Book] 5.8.1 (letter or '_' first, then letters, digits, '_', '-') or that
    collide across element kinds are renamed; the mapping is written next to the model (names.json).

Tasks (script templates; options from [Book] ch. 10, 12.6.1, 13.2.1, 14; same as [BSB]):
  prob        build BDD <top>; compute probability <top> mission-time=<t>        (exact, no cut-off)
  curve       same, mission-time=range(a,b,step) or [t1, t2, ...]                ([BSB] vec.xfta)
  importance  build BDD <top>; compute importance-measures <top> mission-time=<t> ([BSB] importance.xfta)

Usage:
  make_script.py gen MODEL.xml OUTDIR [--task prob|curve|importance] [--mission 1] [--times SPEC] [--top G]
  make_script.py run MODEL.xml OUTDIR [--xftar /opt/xfta/2.0.1/xftar] [--timeout 120] [...]   -> JSON
  make_script.py parse RESULT.tsv                                                  -> JSON blocks
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

NAME_OK = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
CONTAINERS = {"define-fault-tree", "model-data", "define-component", "opsa-mef", "open-psa"}
DEFS = {"define-gate": "gate", "define-basic-event": "basic-event", "define-house-event": "house-event",
        "define-parameter": "parameter"}
DROP = {"label", "attributes", "attribute"}


class Translator:
    def __init__(self, root):
        self.defs = []  # (tag, element) in document order
        self._collect(root)
        self.kind = {}  # original name -> kind
        for tag, e in self.defs:
            self.kind.setdefault(e.get("name"), DEFS[tag])
        # name mapping: keep valid, unique-across-kinds names; rename the rest deterministically
        used, self.names = set(), {}
        seen_kind = {}
        for tag, e in self.defs:
            n, k = e.get("name"), DEFS[tag]
            key = (k, n)
            if key in self.names:
                continue
            new = n
            if not NAME_OK.match(n) or (n in seen_kind and seen_kind[n] != k) or n in used:
                base = "_x_" + re.sub(r"[^A-Za-z0-9_-]", "_", n)
                new, i = base, 1
                while new in used:
                    i += 1
                    new = f"{base}_{i}"
            seen_kind.setdefault(n, k)
            used.add(new)
            self.names[key] = new

    def _collect(self, node):
        for c in node:
            if c.tag in DEFS:
                self.defs.append((c.tag, c))
            elif c.tag in CONTAINERS:
                self._collect(c)
            elif c.tag.startswith("define-"):  # e.g. define-CCF-group: not translated, refuse loudly
                raise ValueError(f"unsupported Open-PSA construct <{c.tag}> for the XFTA translation")

    def ref(self, kind, name):
        return self.names.get((kind, name), name)

    def top_events(self):
        used = set()
        for tag, e in self.defs:
            if tag == "define-gate":
                for r in e.iter():
                    if r.tag in ("gate", "event") and r is not e:
                        used.add(r.get("name"))
        return [e.get("name") for tag, e in self.defs if tag == "define-gate" and e.get("name") not in used]

    def expr(self, e):
        """Translate a formula / stochastic expression element; returns a new element (or None to drop)."""
        t = e.tag
        if t in DROP:
            return None
        if t == "system-mission-time":
            return ET.Element("mission-time")
        if t == "constant":
            return ET.Element("true" if e.get("value", "").strip().lower() == "true" else "false")
        if t == "event":
            k = self.kind.get(e.get("name"))
            if k is None:
                raise ValueError(f"undefined event {e.get('name')!r}")
            t = k
        if t in ("gate", "basic-event", "house-event", "parameter"):
            return ET.Element(t, {"name": self.ref(t, e.get("name"))})
        kids = [x for x in (self.expr(c) for c in e) if x is not None]
        if t == "null":
            return kids[0]
        if t == "xor":
            if len(kids) != 2:  # parity of n arguments = chain of binary xors
                acc = kids[0]
                for k in kids[1:]:
                    acc = self._card11([acc, k])
                return acc
            return self._card11(kids)
        if t == "iff":
            n = ET.Element("not")
            n.append(self._card11(kids))
            return n
        if t == "imply":
            o, n = ET.Element("or"), ET.Element("not")
            n.append(kids[0])
            o.extend([n, kids[1]])
            return o
        out = ET.Element(t, dict(e.attrib))
        out.extend(kids)
        return out

    @staticmethod
    def _card11(kids):
        c = ET.Element("cardinality", {"min": "1", "max": "1"})
        c.extend(kids)
        return c

    def write(self, path):
        root = ET.Element("opsa-mef")
        done = set()
        for tag, e in self.defs:
            k = DEFS[tag]
            if (k, e.get("name")) in done:
                continue
            done.add((k, e.get("name")))
            d = ET.SubElement(root, tag, {"name": self.ref(k, e.get("name"))})
            for c in e:
                x = self.expr(c)
                if x is not None:
                    d.append(x)
        ET.indent(root, space=" ")
        ET.ElementTree(root).write(path, encoding="UTF-8", xml_declaration=True)


def times_spec(s):
    """'1' | '0,1,2' | 'range(0,10,0.5)' -> XFTA list descriptor ([Book] 13.2.1.2)."""
    s = s.strip()
    if s.startswith("range(") or s.startswith("["):
        return s.replace(" ", "")
    parts = [p for p in s.split(",") if p]
    return parts[0] if len(parts) == 1 else "[" + ", ".join(parts) + "]"


IMPORTANCE_OPTIONS = [  # [Book] ch. 14 (Table of print-* options); [BSB] importance.xfta prints only MIF
    "print-probability", "print-conditional-probability-1", "print-conditional-probability-0",
    "print-marginal-importance-factor", "print-critical-importance-factor",
    "print-diagnostic-importance-factor", "print-risk-achievement-worth", "print-risk-reduction-worth",
    "print-differential-importance-measure", "print-Barlow-Proschan-factor"]


def generate(model, outdir, task="prob", mission="1", top=None, measures=None):
    os.makedirs(outdir, exist_ok=True)
    tr = Translator(ET.parse(model).getroot())
    tops = tr.top_events()
    top = top or (tops[0] if tops else None)
    if top is None:
        raise ValueError("no top event (no unreferenced gate); pass --top")
    xtop = tr.ref(tr.kind.get(top, "gate"), top)
    tr.write(os.path.join(outdir, "model.xml"))
    renamed = {f"{k}:{n}": v for (k, n), v in tr.names.items() if n != v}
    with open(os.path.join(outdir, "names.json"), "w") as f:
        json.dump(renamed, f, indent=1)
    out = "result.tsv"
    lines = ['load model "model.xml" format=open-psa;',  # [Book] 10.3.3, [BSB]
             "build target-model;",                     # [Book] 10.3.1
             f"build BDD {xtop};"]                       # [Book] 12.6.1: exact, BDD of the top event
    t = times_spec(mission)
    if task in ("prob", "curve"):
        # BDD handle encodes a sum of disjoint products: exact probability, no quantification method
        # applies ([Book] 13.2.1.1); [BSB] prob.xfta / vec.xfta
        lines.append(f'compute probability {xtop} mission-time={t} output="{out}";')
    elif task == "importance":
        want = set(measures or ["print-probability", "print-marginal-importance-factor",
                                "print-critical-importance-factor", "print-diagnostic-importance-factor",
                                "print-risk-achievement-worth", "print-risk-reduction-worth"])
        for o in IMPORTANCE_OPTIONS:
            lines.append(f"set option {o} {'true' if o in want else 'false'};")
        lines.append(f'compute importance-measures {xtop} mission-time={t} output="{out}";')
    else:
        raise ValueError(task)
    script = os.path.join(outdir, "run.xfta")
    with open(script, "w") as f:
        f.write("\n".join(lines) + "\n")
    return {"script": script, "model": os.path.join(outdir, "model.xml"), "output": os.path.join(outdir, out),
            "top": top, "xfta_top": xtop, "renamed": len(renamed), "cwd": outdir,
            "command": f"cd {outdir} && xftar run.xfta"}


TIME_COLS = ("time", "mission-time")


def parse_blocks(path):
    """Parse an XFTA result file into blocks. Each block is: 'key<TAB>value' header lines (variable,
    source-handle, quantification-method), a column row ('time  Q' for compute probability, as in
    [Coyan] results.txt; 'variable  Pr  MIF  CIF ...' for compute importance-measures), then data rows.
    Returns [{'header': {...}, 'columns': [...], 'rows': [[...], ...]}] (numbers as float)."""
    blocks, cur = [], None
    with open(path) as f:
        for line in f:
            cells = line.rstrip("\n").split("\t")
            if not line.strip():
                continue
            # column row: 'time  Q' (2.0.1) or 'mission-time  Q' (2.0.2), or 'variable  Pr  MIF ...'
            is_col = cells[0] in TIME_COLS or (cells[0] == "variable" and len(cells) > 2)
            if cur is None or (cur["columns"] and not is_col and cells[0] == "variable" and len(cells) == 2):
                cur = {"header": {}, "columns": [], "rows": []}
                blocks.append(cur)
            if not cur["columns"]:
                if is_col:
                    cur["columns"] = cells
                else:
                    cur["header"][cells[0]] = cells[1] if len(cells) > 1 else ""
            else:
                cur["rows"].append([_num(c) for c in cells])
    return blocks


def _num(c):
    try:
        return float(c)
    except ValueError:
        return c


def parse_probability(path):
    """compute probability result -> [(time, Q), ...]."""
    return [(r[0], r[1]) for b in parse_blocks(path) if b["columns"][:1] and b["columns"][0] in TIME_COLS for r in b["rows"]]


def parse_importance(path, rename=None):
    """compute importance-measures result -> [{'time': t, 'Q': Q, 'events': {name: {col: value}}}].
    XFTA writes, per mission time, a 'time Q' block followed by a 'variable Pr MIF ...' block."""
    back = {v: k.split(":", 1)[1] for k, v in (rename or {}).items()}
    out = []
    for b in parse_blocks(path):
        if b["columns"][:1] and b["columns"][0] in TIME_COLS:
            out += [{"time": r[0], "Q": r[1], "events": {}} for r in b["rows"]]
        else:  # without print-probability there is no 'time Q' block: times are then unknown
            if not out or out[-1]["events"]:
                out.append({"time": None, "Q": None, "events": {}})
            cols = b["columns"][1:]
            for r in b["rows"]:
                out[-1]["events"][back.get(r[0], r[0])] = dict(zip(cols, r[1:]))
    return out


def run(model, outdir, xftar, timeout, **kw):
    info = generate(model, outdir, **kw)
    if os.path.exists(info["output"]):
        os.remove(info["output"])
    t0 = time.monotonic()
    try:
        p = subprocess.run([xftar, "run.xfta"], cwd=outdir, capture_output=True, text=True, timeout=timeout)
        rc, err = p.returncode, (p.stderr + p.stdout)[-2000:]
    except subprocess.TimeoutExpired:
        rc, err = "timeout", ""
    info.update({"xftar": xftar, "returncode": rc, "seconds": round(time.monotonic() - t0, 3)})
    # XFTA prints "done XFTA script" even after an error: success = exit 0 and a result file
    if rc == 0 and os.path.exists(info["output"]):
        if kw.get("task", "prob") == "importance":
            with open(os.path.join(outdir, "names.json")) as f:
                info["importance"] = parse_importance(info["output"], json.load(f))
        else:
            pts = parse_probability(info["output"])
            info["points"] = pts
            info["probability"] = pts[0][1] if len(pts) == 1 else None
    else:
        info["error"] = err
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("gen", "run"):
        p = sub.add_parser(name)
        p.add_argument("model")
        p.add_argument("outdir")
        p.add_argument("--task", default="prob", choices=["prob", "curve", "importance"])
        p.add_argument("--mission", "--times", dest="mission", default="1",
                       help="1 | 0,1,2 | range(0,10,0.5)")
        p.add_argument("--top")
        if name == "run":
            p.add_argument("--xftar", default="/opt/xfta/2.0.1/xftar")
            p.add_argument("--timeout", type=float, default=120)
    p = sub.add_parser("parse")
    p.add_argument("result")
    a = ap.parse_args()
    if a.cmd == "gen":
        r = generate(a.model, a.outdir, a.task, a.mission, a.top)
    elif a.cmd == "run":
        r = run(a.model, a.outdir, a.xftar, a.timeout, task=a.task, mission=a.mission, top=a.top)
    else:
        r = {"blocks": parse_blocks(a.result)}
    json.dump(r, sys.stdout, indent=1)
    print()
    return 0 if r.get("error") is None else 1


if __name__ == "__main__":
    sys.exit(main())
