#!/usr/bin/env python3
"""Tree lists and competitor inputs of the extra tree sets of the rerun (research/rerun_plan.md), made on the Mac
before the run (stdlib only; external data from the main checkout, as bench/bench.py does).

usage:
  rerun_prep.py ccfx     the CCF trees of the final run (bench/samples/final-{ncsu,openpra}.instances.json, ccf)
                         with every CCF group expanded (bench/gen/ccf_expand.py) -> bench/converted/ccfx/<id>.xml,
                         Galileo for Storm/Coyan where bench/gen/opsa2dft.py converts exactly -> .dft next to it;
                         list bench/samples/rerun-ccfx.tsv (+ .instances.json); ids ccfx-<original id>
  rerun_prep.py fresh    the fresh trees (bench/gen/fresh/manifest.json, made by bench/gen/fresh.py) unpacked to
                         bench/converted/fresh/<id>.xml (+ .dft); list bench/samples/rerun-fresh.tsv (+ .instances.json)
List columns as bench/samples/final-<corpus>.tsv (baseline columns empty: these trees have no Phase 1 run).
"""
import gzip
import hashlib
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "bench", "gen"))
import ccf_expand  # noqa: E402
import opsa2dft  # noqa: E402

MAIN = os.environ.get("MAIN", os.getcwd())
COLS = ["id", "family", "size_class", "basic_events", "gates", "baseline_status", "baseline_ms", "why", "path"]


def ext(p):
    """Host path of a /work-relative path (external data lives in the main checkout)."""
    q = os.path.join(ROOT, p)
    return q if os.path.exists(q) else os.path.join(MAIN, p)


def counts(path):
    root = ET.parse(path).getroot()
    gates = sum(1 for e in root.iter("define-gate"))
    bes = {e.get("name") for e in root.iter() if e.tag in ("basic-event",) and e.get("name")}
    gnames = {e.get("name") for e in root.iter("define-gate")}
    bes |= {e.get("name") for e in root.iter("define-basic-event")}
    return len(bes - gnames), gates


def size_class(n):
    return "0-100" if n <= 100 else "101-1k" if n <= 1000 else "1k-10k" if n <= 10000 else ">10k"


def galileo(xml, dft):
    try:
        text, _ = opsa2dft.convert(xml)
    except opsa2dft.Unsupported as e:
        return None, str(e)
    open(dft, "w").write(text)
    return os.path.relpath(dft, ROOT), None


def write_list(name, rows, inst, note):
    p = os.path.join(ROOT, "bench/samples/rerun-%s.tsv" % name)
    with open(p, "w") as f:
        f.write("# %s\n" % note)
        f.write("\t".join(COLS + (["orig_id", "orig_path"] if "orig_id" in rows[0] else [])) + "\n")
        for r in rows:
            f.write("\t".join(str(r.get(c, "")) for c in COLS + (["orig_id", "orig_path"] if "orig_id" in r else []))
                    + "\n")
    json.dump(inst, open(os.path.join(ROOT, "bench/samples/rerun-%s.instances.json" % name), "w"), indent=1)
    print("%s: %d trees, %d with Galileo" % (p, len(rows), sum(1 for i in inst if i.get("dft"))))


def ccfx():
    out = os.path.join(ROOT, "bench/converted/ccfx")
    os.makedirs(out, exist_ok=True)
    rows, inst = [], []
    for c in ("ncsu", "openpra"):
        for i in json.load(open(os.path.join(ROOT, "bench/samples/final-%s.instances.json" % c))):
            if not i.get("ccf"):
                continue
            tid = "ccfx-" + i["id"]
            flat = tid.replace("/", "__")
            xml = os.path.join(out, flat + ".xml")
            stats = ccf_expand.expand(ext(i["xml"]), xml)
            be, g = counts(xml)
            dft, why = galileo(xml, os.path.join(out, flat + ".dft"))
            fam = "ccfx-" + i["family"]
            rows.append({"id": tid, "family": fam, "size_class": size_class(be), "basic_events": be, "gates": g,
                         "why": "CCF groups expanded: " + "; ".join("%s %s n=%d events=%d" % s for s in stats),
                         "path": os.path.relpath(xml, ROOT), "orig_id": i["id"], "orig_path": i["xml"]})
            rec = {"id": tid, "family": fam, "xml": os.path.relpath(xml, ROOT), "orig_id": i["id"],
                   "xml_sha256": hashlib.sha256(open(xml, "rb").read()).hexdigest()}
            if dft:
                rec["dft"] = dft
            else:
                rec["no_dft"] = why
            inst.append(rec)
    write_list("ccfx", rows, inst, "ccfx: the 94 CCF trees of the final run, CCF groups expanded (bench/gen/ccf_expand.py)")


def fresh():
    man = json.load(open(os.path.join(ROOT, "bench/gen/fresh/manifest.json")))
    out = os.path.join(ROOT, "bench/converted/fresh")
    os.makedirs(out, exist_ok=True)
    rows, inst = [], []
    for m in man["trees"]:
        flat = m["id"].replace("/", "__")
        xml = os.path.join(out, flat + ".xml")
        data = gzip.open(os.path.join(ROOT, "bench/gen/fresh", m["file"])).read()
        if hashlib.sha256(data).hexdigest() != m["xml_sha256"]:
            raise SystemExit("%s: sha256 differs from the manifest" % m["file"])
        if not os.path.exists(xml) or open(xml, "rb").read() != data:
            open(xml, "wb").write(data)
        has_ccf = b"define-CCF-group" in data
        rec = {"id": m["id"], "family": m["family"], "xml": os.path.relpath(xml, ROOT), "xml_sha256": m["xml_sha256"]}
        if has_ccf:
            rec["ccf"] = True
            rec["no_dft"] = "CCF groups"
        else:
            dft, why = galileo(xml, os.path.join(out, flat + ".dft"))
            if dft:
                rec["dft"] = dft
            else:
                rec["no_dft"] = why
        if m.get("top"):
            rec["top"] = m["top"]
        inst.append(rec)
        rows.append({"id": m["id"], "family": m["family"], "size_class": size_class(m["basic_events"]),
                     "basic_events": m["basic_events"], "gates": m["gates"], "why": m.get("params_short", ""),
                     "path": os.path.relpath(xml, ROOT)})
        if has_ccf:  # its CCF-expanded version too (item 8), as a fresh tree: ccfx-<id>
            tid = "ccfx-" + m["id"]
            xx = os.path.join(out, tid.replace("/", "__") + ".xml")
            stats = ccf_expand.expand(xml, xx)
            be, g = counts(xx)
            dft, why = galileo(xx, xx[:-4] + ".dft")
            r2 = {"id": tid, "family": "ccfx-" + m["family"], "xml": os.path.relpath(xx, ROOT), "orig_id": m["id"],
                  "xml_sha256": hashlib.sha256(open(xx, "rb").read()).hexdigest()}
            if dft:
                r2["dft"] = dft
            else:
                r2["no_dft"] = why
            inst.append(r2)
            rows.append({"id": tid, "family": "ccfx-" + m["family"], "size_class": size_class(be), "basic_events": be,
                         "gates": g, "why": "CCF groups expanded: " + "; ".join("%s %s n=%d events=%d" % s for s in stats),
                         "path": os.path.relpath(xx, ROOT)})
    write_list("fresh", rows, inst, "fresh: held-out trees generated after the tool was frozen (bench/gen/fresh.py)")


if __name__ == "__main__":
    {"ccfx": ccfx, "fresh": fresh}[sys.argv[1]]()
