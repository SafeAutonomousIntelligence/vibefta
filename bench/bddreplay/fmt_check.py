"""fmt_check.py <old vibefta> <new vibefta>: converts every corpus file of tests/oracle/load_corpora.py to
.json and .xml with both binaries and compares the bytes (io::fmt_number writes every number of both
writers). Run from the repository root with benchmarks/external present."""
import glob, hashlib, json, os, subprocess, sys, tempfile

sys.path.insert(0, "tests/oracle")
from load_corpora import CORPORA  # noqa: E402

old, new = sys.argv[1], sys.argv[2]
tmp = tempfile.mkdtemp()
n = same = diff = fail = 0
for name, pattern, _ in CORPORA:
    for f in sorted(glob.glob(pattern, recursive=True)):
        for ext in (".json", ".xml"):
            outs = []
            for b, tag in ((old, "o"), (new, "n")):
                o = os.path.join(tmp, tag + ext)
                if os.path.exists(o):
                    os.remove(o)
                p = subprocess.run([b, "convert", f, o], capture_output=True, timeout=120)
                outs.append(open(o, "rb").read() if p.returncode == 0 and os.path.exists(o) else b"FAIL" + p.stderr[-200:])
            n += 1
            if outs[0] == outs[1]:
                same += 1
                fail += outs[0].startswith(b"FAIL")
            else:
                diff += 1
                print("DIFF", f, ext)
print("conversions=%d identical=%d (both failed: %d) different=%d" % (n, same, fail, diff))
