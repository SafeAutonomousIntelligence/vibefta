#!/usr/bin/env python3
"""Downloads the external benchmark data into benchmarks/external/ (see INDEX.md there).

Pinned sources: Zenodo archives are verified by SHA-256, git repositories are checked out at a
fixed commit. Nothing downloaded is executed. Standard library only (plus the git command).

    scripts/fetch_benchmarks.py             # the sets used by bench/bench.py
    scripts/fetch_benchmarks.py --all       # also the OpenPRA PSA models and synthetic results
    scripts/fetch_benchmarks.py --list
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile

ROOT = os.environ.get("FTA_BENCH_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "benchmarks", "external")

# name -> source. "core" sets are what the benchmark corpus (bench/bench.py) reads.
ZENODO = {
    "coyan-artifact": dict(core=True, url="https://zenodo.org/records/11191730/files/files.zip?download=1",
                           file="files.zip", extract="extracted",
                           sha256="29f7cd9164873ed62c5ca3027d01fcc03fbdcb0eb382da1cfacfdc9dd7d8b0f0"),
    "bdds-strike-back": dict(core=True, url="https://zenodo.org/records/6390998/files/artifact.zip?download=1",
                             file="artifact.zip", extract="extracted",
                             sha256="afd0322d63913bbdf8bb2586688c607681e53803b8b790ce35fbf70d010dcd89"),
    "modular-criticality-dft": dict(core=False,
                                    url="https://zenodo.org/records/13338381/files/modular_criticality.zip?download=1",
                                    file="modular_criticality.zip", extract="extracted",
                                    sha256="2f610ca3d7d95f431522739cccb92044a36e0b24d03f3bc763c005ab9f4111cb"),
    "aralia-zenodo": dict(core=False,
                          url="https://zenodo.org/records/20160659/files/aralia-fault-tree-dataset-v2.0.0.zip?download=1",
                          file="aralia-fault-tree-dataset-v2.0.0.zip", extract=None,
                          sha256="c6412846e48b89b9d02df3952390a8f3ab911345ed2d560c89cd2a693be00d8c"),
}

# Zenodo records fetched file by file through the API; each file is checked against the MD5 that Zenodo lists.
ZENODO_API = {
    "ncsu-ccf-synthetic": dict(core=False, record="7706616", pattern=".xml",
                               note="Earthperson, Farag, Aras, Diaconeasa 2023, CC-BY-4.0: 171 Open-PSA FTs (100-10k BE) "
                                    "+ 90 CCF FTs"),
    "openpra-synthetic-openpsa": dict(core=False, record="13996371", pattern=".zip", extract=True,
                                      note="Synthetic Open-PSA Models v0.0.1, CC-BY-4.0: c1-c7 (100-5,000 BE)"),
}


def _get(url, timeout=300):
    """GET with retries and back-off (Zenodo answers 429 when requests come too fast)."""
    import time
    for attempt in range(8):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "vibefta-fetch"}),
                                          timeout=timeout).read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 502, 503, 504) or attempt == 7:
                raise
            time.sleep(min(120, 5 * 2 ** attempt))


def fetch_zenodo_api(name, s):
    import time
    d = os.path.join(ROOT, name)
    os.makedirs(d, exist_ok=True)
    meta = json.loads(_get(f"https://zenodo.org/api/records/{s['record']}", 120))
    files = [f for f in meta["files"] if f["key"].endswith(s["pattern"])]
    n_new = 0
    for f in files:
        path = os.path.join(d, f["key"])
        algo, want = f["checksum"].split(":")
        if os.path.exists(path) and hashlib.new(algo, open(path, "rb").read()).hexdigest() == want:
            continue
        url = f["links"]["self"]
        data = _get(url)
        time.sleep(0.5)  # be gentle with Zenodo
        if hashlib.new(algo, data).hexdigest() != want:
            raise SystemExit(f"  checksum mismatch for {f['key']}")
        open(path, "wb").write(data)
        n_new += 1
        if s.get("extract") and f["key"].endswith(".zip"):
            with zipfile.ZipFile(path) as z:
                z.extractall(os.path.join(d, "extracted"))
    json.dump({"record": s["record"], "version": meta.get("metadata", {}).get("version"), "files": len(files)},
              open(os.path.join(d, "SOURCE.json"), "w"), indent=1)
    print(f"  {len(files)} files ({n_new} downloaded), checksums ok")


GIT = {
    "ffort": dict(core=True, url="https://dftbenchmarks.utwente.nl/public/ffort.git",
                  commit="f568269ac5c4227e051310c5a4f8f76172d3b37a"),
    "aralia-openpra": dict(core=False, url="https://github.com/openpra-org/aralia-fault-tree-dataset",
                           commit="493988b2259a9f6e6cb7b1ef8295d4ea643f827f"),
    "scram-input": dict(core=False, url="https://github.com/rakhimov/scram",
                        commit="b85b78940de38996eeffec54d946824bd4280a1c", sparse=["input", "tests/input"]),
    "storm-dft-examples": dict(core=False, url="https://github.com/moves-rwth/storm",
                               commit="42202114640957217045f38ffa1bb8c8aec582a7",
                               sparse=["resources/examples/testfiles/dft", "resources/examples/testfiles/bdd"]),
    "wang-fault-tree-statistic": dict(core=False, url="https://github.com/hugh788/Fault-Tree-Statistic",
                                      commit="d574afe6e37ab73e344d1ca5c884018d9fb45224"),  # MIT, Wang 2026 RESS
    "openpra-generic-pwr-model": dict(core=False, url="https://github.com/openpra-org/generic-pwr-model",
                                      commit="ce2ef006ab3880e1982e8dd38e87149f6d54d603"),
    "openpra-synthetic-benchmarks": dict(core=False, url="https://github.com/openpra-org/synthetic-benchmarks",
                                         commit="dd9101ade8e38fbea05ac5cbd73e1fe9d94e880f"),
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_zenodo(name, s):
    d = os.path.join(ROOT, name)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, s["file"])
    if not (os.path.exists(path) and sha256(path) == s["sha256"]):
        print(f"  downloading {s['url']}")
        tmp = path + ".part"
        req = urllib.request.Request(s["url"], headers={"User-Agent": "fta-fetch-benchmarks"})
        with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
        got = sha256(tmp)
        if got != s["sha256"]:
            os.remove(tmp)
            raise SystemExit(f"  checksum mismatch for {name}: {got}")
        os.replace(tmp, path)
    print(f"  {s['file']}: sha256 ok")
    if s["extract"]:
        out = os.path.join(d, s["extract"])
        if not os.path.isdir(out):
            with zipfile.ZipFile(path) as z:  # zipfile drops absolute paths and '..' components
                z.extractall(out)
            print(f"  extracted to {os.path.relpath(out, ROOT)}/")


def git(*args, cwd=None):
    subprocess.run(["git", *args], cwd=cwd, check=True, stdout=subprocess.DEVNULL)


def fetch_git(name, s):
    d = os.path.join(ROOT, name)
    if os.path.isdir(os.path.join(d, ".git")):
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=d, capture_output=True, text=True).stdout.strip()
        if head == s["commit"]:
            print(f"  at {s['commit'][:7]}: ok")
            return
    else:
        os.makedirs(d, exist_ok=True)
        git("init", "-q", cwd=d)
        git("remote", "add", "origin", s["url"], cwd=d)
    if s.get("sparse"):
        git("sparse-checkout", "set", *s["sparse"], cwd=d)
    print(f"  fetching {s['url']} @ {s['commit'][:7]}")
    git("fetch", "-q", "--depth", "1", "origin", s["commit"], cwd=d)
    git("checkout", "-q", "--detach", "FETCH_HEAD", cwd=d)
    print(f"  at {s['commit'][:7]}: ok")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true", help="also the non-core data sets")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("names", nargs="*", help="only these data sets")
    a = ap.parse_args()
    sets = [(n, s, fetch_zenodo) for n, s in ZENODO.items()] + [(n, s, fetch_git) for n, s in GIT.items()] + \
        [(n, s, fetch_zenodo_api) for n, s in ZENODO_API.items()]
    if a.list:
        for n, s, _ in sets:
            print(f"{n:32} {'core' if s['core'] else 'extra':5} {s.get('url') or 'zenodo ' + s['record']}")
        return
    for n, s, fn in sets:
        if (a.names and n not in a.names) or (not a.names and not a.all and not s["core"]):
            continue
        print(n)
        fn(n, s)
    print("Aralia (43 Open-PSA models) is committed under tests/models/aralia; the SFPA VM image and the\n"
          "full OpenPRA synthetic models (2.5 GB) are not fetched (see benchmarks/external/INDEX.md).")


if __name__ == "__main__":
    sys.exit(main())
