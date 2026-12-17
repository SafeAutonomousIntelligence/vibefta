"""Rules of the rerun analysis: loading the records, disturbances, the 2-of-3 decision and the adjudication.

The rules are those of the final run 2026-11-25..28 (bench/server/final_report.py, final_report_b.py and
the adjudication script of the first analysis), applied to the one-queue rerun of 2026-12-02..07 (records in
bench/results/rerun-2026-12):

- 60 s / 6 GiB; solved = solved in >= 2 of 3 repetitions, time = median of the solved repetitions; a
  configuration that runs in one repetition only (scram-size; ablation verification trees) needs 1 of 1;
- compute time = each tool's own clock (record field compute_s, from bench.py phases_one; VibeFTA
  timingMs.analysis; XFTA the sum of its verbose running times, 10 ms steps: 0.00 s means < 10 ms);
- disturbance (plan section 5 of the final run): a tree-repetition (the whole unit: all configurations of the
  tree in that repetition) is discarded if one of its records overlaps a foreign-load window or a record's wall
  time exceeds the limit + 30 s. Windows: load.tsv samples with a foreign process (column 5; +-30 s), plus the
  windows of bench/results/rerun-2026-12/disturbances.md marked for a rerun; an entry there that says "no rerun" overrides a
  load.tsv sample in its window. Discarded units are replaced by their rerun (<root>/rerun-<part>/, the same
  runner and settings), if the rerun has all configurations of the unit and is itself undisturbed;
- reference value of (configuration X, tree t) = a value on which >= 2 solver families other than X's family
  agree (relative difference <= 1e-4); families: VibeFTA (all its configurations), SCRAM (SCRAM, SCRAM-CPP),
  PRAXIS (both settings), Storm-dft, Coyan (GPMC, d4), XFTA. Among agreeing values the one of the family that
  prints most digits is the reference. A returned value is 'within' (<= 1e-4), 'underflow' (0 for a positive
  reference: XFTA's single precision), 'disagree', or 'noref'; accepted = within or noref; only accepted values
  count as solved ('wrong' = underflow or disagree);
- Storm-dft's error 'BDD Unique table full' counts as out of memory: Sylvan's node table is sized from the
  memory limit (--sylvan:maxmem) and cannot grow beyond it.
"""
import collections as C
import gzip
import json
import math
import os
import re
from datetime import datetime, timedelta

import numpy as np

LIMIT = 60.0
STALL = 30.0
REL_TOL = 1e-4
XFTA_RES = 0.01          # s, XFTA's clock step
FOREIGN_PAD = 30.0       # s around a 30-s load sample

FAMILY = {'vibefta': 'VibeFTA', 'scram': 'SCRAM', 'scram-cpp': 'SCRAM', 'praxis': 'PRAXIS',
          'praxis-best': 'PRAXIS', 'storm-t': 'Storm-dft', 'coyan': 'Coyan', 'coyan-d4': 'Coyan', 'xfta': 'XFTA'}
PREC = ['VibeFTA', 'PRAXIS', 'Coyan', 'Storm-dft', 'SCRAM', 'XFTA']   # printed digits, most first
NOT_VOTING = {'scram-size'}   # SCRAM with a debug log, repetition 1 only: same binary as 'scram', not a vote

ORIGINAL = ['core', 'wang200', 'ncsu', 'openpra', 'robotics']
SETS = ['original', 'ccfx', 'fresh']
SET_OF_CORPUS = {**{k: 'original' for k in ORIGINAL}, 'rerun-ccfx': 'ccfx', 'rerun-fresh': 'fresh'}
SET_NAME = {'original': 'original', 'ccfx': 'CCF-expanded', 'fresh': 'fresh'}
CORPUS_NAME = {'core': 'core', 'wang200': 'Wang', 'ncsu': 'NCSU', 'openpra': 'OpenPRA', 'robotics': 'robotics',
               'rerun-ccfx': 'CCF-expanded', 'rerun-fresh': 'fresh'}
BINS = [(0, 300, '< 300'), (300, 1000, '300–999'), (1000, float('inf'), '>= 1000')]   # basic events, half-open

NAME = {'V': 'VibeFTA', 'A-P9': 'P9 off', 'A-P6': 'P6 off', 'A-P7': 'P7 off', 'A-P8': 'P8 off',
        'A-pre': 'round-1 preprocessing', 'O-rsloan-span': 'rsloan-span only', 'O-dfs': 'dfs only',
        'O-sloan': 'sloan only', 'O-dfs-shared-first': 'dfs-shared-first only', 'O-force': 'force only',
        'O-force-span': 'force-span only', 'S-topo': 'SCRAM order (topo)', 'scram': 'SCRAM',
        'scram-cpp': 'SCRAM-CPP', 'praxis': 'PRAXIS', 'praxis-best': 'PRAXIS (dfs-scram)', 'storm-t': 'Storm-dft',
        'coyan': 'Coyan', 'coyan-d4': 'Coyan (d4)', 'xfta': 'XFTA', 'scram-size': 'SCRAM (BDD size log)'}
COMPETITORS = ['scram', 'scram-cpp', 'praxis', 'praxis-best', 'storm-t', 'coyan', 'coyan-d4', 'xfta']
MAIN = ['V', 'scram', 'scram-cpp', 'praxis', 'storm-t', 'coyan', 'xfta']        # columns of the paper
ABLATIONS = ['A-P9', 'A-P6', 'A-P7', 'A-P8', 'A-pre']
ORDERS = ['O-rsloan-span', 'O-dfs', 'O-sloan', 'O-dfs-shared-first', 'O-force', 'O-force-span']
SKIP_FILES = {'filler', 'warmup', 'startup', 'invocations', 'adaptive-skipped', 'infra'}


def close(a, b, tol=REL_TOL):
    return a == b or abs(a - b) <= tol * max(abs(a), abs(b))


def size_bin(n):
    for i, (lo, hi, _) in enumerate(BINS):
        if lo <= n < hi:
            return i


def family_of_tree(t):
    """Generator family for the clustered bootstrap: the directory part of the tree id."""
    return t.split('/')[0]


def group_of_tree(t):
    """Matching group of a tree for original vs fresh (None: no fresh counterpart)."""
    d = family_of_tree(t)
    base = d[len('fresh-'):] if d.startswith('fresh-') else d
    if base == 'ncsu':
        return 'ncsu-ccf' if t.split('/')[1].startswith('ccf') else 'ncsu'
    if base in ('ncsu-ccf', 'openpra-c1', 'openpra-c7', 'openpra-2to100k', 'openpra-voter', 'openpra-ccf',
                'robotics-S', 'robotics-M', 'robotics-L', 'robotics-XL'):
        return base
    if d.startswith('ccfx-'):
        return 'ccfx'
    return None


def ccfx_original(t):
    """Id of the original tree of a CCF-expanded tree (ccfx-<dir>/<name> -> <dir>/<name>)."""
    return t[len('ccfx-'):] if t.startswith('ccfx-') else None


# ------------------------------------------------------------------ disturbance windows
def parse_disturbances(md_path, tz):
    """Entries of bench/results/rerun-2026-12/disturbances.md: one line per event, '- YYYY-MM-DD HH:MM:SS ... (window
    HH:MM:SS–HH:MM:SS) ... decision'. Returns [(t0, t1, text, rerun: bool)]."""
    out = []
    if not md_path or not os.path.exists(md_path):
        return out
    for line in open(md_path, encoding='utf-8'):
        m = re.match(r'\s*-\s*(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d)', line)
        if not m:
            continue
        day = m.group(1)
        t = datetime.strptime(day + ' ' + m.group(2), '%Y-%m-%d %H:%M:%S').replace(tzinfo=tz).timestamp()
        w = re.search(r'window (\d\d:\d\d:\d\d)\s*[–-]\s*(\d\d:\d\d:\d\d)', line)
        if w:
            t0 = datetime.strptime(day + ' ' + w.group(1), '%Y-%m-%d %H:%M:%S').replace(tzinfo=tz).timestamp()
            t1 = datetime.strptime(day + ' ' + w.group(2), '%Y-%m-%d %H:%M:%S').replace(tzinfo=tz).timestamp()
            if t1 < t0:
                t1 += 86400
        else:
            t0, t1 = t - FOREIGN_PAD, t + FOREIGN_PAD
        low = line.lower()
        rerun = ('no rerun' not in low) and ('rerun' in low)
        out.append((t0, t1, line.strip()[2:], rerun))
    return out


def load_windows(part_dir, tz, md_entries):
    """Foreign-load windows of one part: load.tsv samples with a foreign process (+-30 s), minus those an md entry
    marks 'no rerun', plus the md windows marked for a rerun. Returns (windows, notes)."""
    wins, notes = [], []
    p = os.path.join(part_dir, 'load.tsv')
    if os.path.exists(p):
        for l in open(p):
            f = l.rstrip('\n').split('\t')
            if len(f) >= 5 and f[4].strip():
                t = datetime.strptime(f[0], '%Y-%m-%d %H:%M:%S').replace(tzinfo=tz).timestamp()
                veto = [e for e in md_entries if not e[3] and e[0] - 1 <= t <= e[1] + 1]
                if veto:
                    notes.append('load.tsv %s (%s): not a disturbance per rerun_disturbances.md' % (f[0], f[4].strip()))
                    continue
                wins.append((t - FOREIGN_PAD, t + FOREIGN_PAD, 'load.tsv %s %s' % (f[0], f[4].strip())))
    for t0, t1, text, rerun in md_entries:
        if rerun:
            wins.append((t0, t1, 'rerun_disturbances.md: ' + text[:80]))
    return wins, notes


# ------------------------------------------------------------------ records
def exists(p):
    """p or its gzip copy p.gz exists (the released records are gzip-compressed)."""
    return os.path.exists(p) or os.path.exists(p + '.gz')


def ropen(p):
    """Open a text file for reading, or its gzip copy p.gz if p does not exist."""
    if not os.path.exists(p) and os.path.exists(p + '.gz'):
        return gzip.open(p + '.gz', 'rt', encoding='utf-8')
    return open(p, encoding='utf-8')


def read_jsonl(p):
    out = []
    if exists(p):
        for l in ropen(p):
            l = l.strip()
            if l:
                out.append(json.loads(l))
    return out


class Part:
    """Records of one part (main or check) with the disturbance rule and reruns applied."""

    def __init__(self, part_dir, md_path=None, rerun_dir=None, limit=None):
        self.dir = part_dir
        self.J = json.load(ropen(os.path.join(part_dir, 'jobs.json')))
        self.limit = float(limit or self.J.get('timeout', LIMIT))
        self.configs = [c['name'] for c in self.J['configs']]
        self.tool = {c['name']: c['tool'] for c in self.J['configs']}
        self.trees = [t['id'] for t in self.J['trees']]
        self.corpus = {t['id']: t['corpus'] for t in self.J['trees']}
        self.specs = self.J['specs']
        self.expected = C.defaultdict(set)            # (cfg, tree) -> reps scheduled
        for u in self.J['units']:
            for c in u['order']:
                self.expected[(c, u['tree'])].add(u['rep'])
        self.nexpected = sum(len(v) for v in self.expected.values())
        self.recs = {c: C.defaultdict(dict) for c in self.configs}
        self.dups = 0
        for c in self.configs:
            for r in read_jsonl(os.path.join(part_dir, c + '.jsonl')):
                if r['rep'] in self.recs[c][r['tree']]:
                    self.dups += 1
                self.recs[c][r['tree']][r['rep']] = r
        self.nrecords = sum(len(x) for c in self.configs for x in self.recs[c].values())
        any_rec = next((r for c in self.configs for t in self.recs[c] for r in self.recs[c][t].values()), None)
        self.tz = datetime.fromisoformat(any_rec['start']).tzinfo if any_rec else \
            datetime.now().astimezone().tzinfo
        self.md = parse_disturbances(md_path, self.tz)
        self.windows, self.window_notes = load_windows(part_dir, self.tz, self.md)
        self.disturbed = self._disturbed(self.recs, self.windows)        # (tree, rep) -> reasons
        self.flagged = {k: set(v) for k, v in self.disturbed.items()}   # before reruns (for the report)
        self.replaced = set()
        self.rerun_dir = rerun_dir
        if rerun_dir and os.path.isdir(rerun_dir):
            self._apply_reruns(rerun_dir, md_path)

    def _disturbed(self, recs, windows):
        d = {}
        for c in recs:
            for t, reps in recs[c].items():
                for rep, r in reps.items():
                    for a, b, why in windows:
                        if r['t_start'] < b and r['t_end'] > a:
                            d.setdefault((t, rep), set()).add('foreign load: ' + why)
                    if r['wall_s'] > self.limit + STALL:
                        d.setdefault((t, rep), set()).add('stall: %s wall %.0f s' % (c, r['wall_s']))
        return d

    def _apply_reruns(self, rr, md_path):
        new = {c: C.defaultdict(dict) for c in self.configs}
        for c in self.configs:
            for r in read_jsonl(os.path.join(rr, c + '.jsonl')):
                new[c][r['tree']][r['rep']] = dict(r, rerun=True)
        rwin, _ = load_windows(rr, self.tz, self.md)
        bad = self._disturbed(new, rwin)
        for key in list(self.disturbed):
            t, rep = key
            if key in bad:
                continue
            have = [c for c in self.configs if rep in self.recs[c].get(t, {})]
            if have and all(rep in new[c].get(t, {}) for c in have):
                for c in have:
                    self.recs[c][t][rep] = new[c][t][rep]
                self.replaced.add(key)
                del self.disturbed[key]

    # -------------------------------------------------------------- views
    def records(self, c, t):
        """Undisturbed records of (c, t): {rep: record}."""
        return {rep: r for rep, r in self.recs[c].get(t, {}).items() if (t, rep) not in self.disturbed}

    def all_records(self, c):
        for t, reps in self.recs[c].items():
            for rep, r in reps.items():
                if (t, rep) not in self.disturbed:
                    yield t, rep, r

    def rerun_units(self):
        """Units (tree, rep) to rerun: the disturbed ones not yet replaced, with their configurations in order."""
        units = [u for u in self.J['units'] if (u['tree'], u['rep']) in self.disturbed]
        return units


def fail_class(r):
    reason = str(r.get('reason') or '')
    if r['status'] == 'error' and reason.startswith('node budget'):
        return 'budget'
    if r['status'] == 'error' and 'Unique table full' in reason:
        return 'memory'   # Storm (Sylvan): its node table, sized to the memory limit, is full = out of memory
    return r['status']


def decide(recs, nexp, interim=False):
    """Outcome of one configuration on one tree from its undisturbed records {rep: rec} and the number of
    scheduled repetitions. need = 2 of 3 (1 of 1 for single-repetition configurations)."""
    rs = list(recs.values())
    need = 2 if nexp >= 3 else 1
    sol = [r for r in rs if r['status'] == 'solved']
    bad = [fail_class(r) for r in rs if r['status'] != 'solved']
    out = {'nrec': len(rs), 'nsolved': len(sol)}
    if len(sol) >= need or (interim and sol and len(sol) >= len(bad)):
        ct = [r['compute_s'] for r in sol]
        out.update(status='solved', compute=float(np.median(ct)),
                   wall=float(np.median([r['wall_s'] for r in sol])),
                   cpu=float(np.median([r['cpu_s'] for r in sol])),
                   prob=float(np.median([r['prob'] for r in sol])),
                   rss_kb=float(np.median([r['maxrss_kb'] for r in sol])),
                   interim=len(sol) < need)
        st = [r.get('stats') for r in sol if r.get('stats')]
        if st:
            out['stats'] = {k: float(np.median([s[k] for s in st if isinstance(s.get(k), (int, float))]))
                            for k in ('bddPeakNodes', 'circuitNodes', 'bddNodesCreated', 'raceNodesCreated')
                            if any(isinstance(s.get(k), (int, float)) for s in st)}
        tt = [r.get('t') for r in sol if r.get('t')]
        if tt:   # phase times of the solved repetition with the median compute time
            srt = sorted(sol, key=lambda r: r['compute_s'])
            out['t'] = srt[(len(srt) - 1) // 2].get('t')
        for k in ('bdd_vertices_created', 'bdd_ite'):
            v = [r.get(k) for r in sol if r.get(k) is not None]
            if v:
                out[k] = float(np.median(v))
        return out
    if len(bad) >= nexp - need + 1 or (interim and bad):
        cnt = C.Counter(bad)
        k = max(cnt, key=lambda k: (cnt[k], {'timeout': 4, 'memory': 3, 'budget': 2, 'error': 1}.get(k, 0)))
        out['status'] = 'error' if k == 'budget' else k
        out['budget'] = k == 'budget'
        out['interim'] = len(bad) < nexp - need + 1
        reasons = C.Counter(str(r.get('reason'))[:80] for r in rs if fail_class(r) == k)
        out['reason'] = reasons.most_common(1)[0][0] if reasons else None
        return out
    out['status'] = 'missing' if not rs else 'pending'
    return out


class Run:
    """Decided and adjudicated outcomes of one part: A[cfg][tree] = row."""

    def __init__(self, part, interim=False, tol=REL_TOL, size=None):
        self.p = part
        self.interim = interim
        self.tol = tol
        self.trees = part.trees
        self.corpus = part.corpus
        self.size = size or {}
        self.cfgs = part.configs
        self.A = {c: {} for c in self.cfgs}
        for c in self.cfgs:
            for t in self.trees:
                if part.specs[t].get(c) is None:
                    self.A[c][t] = {'status': 'n/a' if self.family(c) != 'VibeFTA' else 'not run'}
                    continue
                nexp = len(part.expected.get((c, t), ()))
                if nexp == 0:
                    self.A[c][t] = {'status': 'not run'}
                    continue
                d = decide(part.records(c, t), nexp, interim)
                d['nexp'] = nexp
                self.A[c][t] = d
        if os.environ.get('COYAN_N') and 'coyan' in self.cfgs:
            self._coyan_n(os.environ['COYAN_N'])
        self._ref_cache = {}
        self.conflicts = []
        for c in self.cfgs:
            for t in self.trees:
                self._adjudicate(c, t)

    def _coyan_n(self, d):
        """Opt-in (env COYAN_N = records folder of the Coyan-variant run, bench/results/coyanvar-srv/main): replace
        the rows of 'coyan' (default settings) by Coyan with -n / --negate-or. Outcome: the same 2-of-3 rule over
        the three repetitions of that run (no tree-repetition of it was disturbed). Time: repetition 3 if solved
        there, else the median: in repetitions 1 and 2 most neighbouring slots ran long Coyan jobs and Coyan's clock
        includes up to ~1 s of waiting off the CPU; repetition 3 ran only short jobs (default Coyan there: 0.993x
        the rerun's time, geomean over 451 trees). Coyan -n is then also the Coyan family's vote in the
        cross-check of every tool."""
        recs = C.defaultdict(dict)
        for r in read_jsonl(os.path.join(d, 'coyan-n.jsonl')):
            recs[r['tree']][r['rep']] = r
        self.coyan_n = {'dir': d, 'rep3_time': 0, 'median_time': 0}
        for t in self.trees:
            if self.A['coyan'][t].get('status') in ('n/a', 'not run'):
                continue
            row = decide(recs.get(t, {}), 3)
            row['nexp'] = 3
            r3 = recs.get(t, {}).get(3)
            if row['status'] == 'solved':
                if r3 and r3['status'] == 'solved':
                    row.update(compute=r3['compute_s'], wall=r3['wall_s'], cpu=r3['cpu_s'], time_src='rep3')
                    self.coyan_n['rep3_time'] += 1
                else:
                    row['time_src'] = 'median'
                    self.coyan_n['median_time'] += 1
            self.A['coyan'][t] = row

    def family(self, c):
        return FAMILY.get(self.p.tool[c], self.p.tool[c])

    def returned(self, c, t):
        return self.A[c][t]['status'] == 'solved'

    def reference(self, t, exclude_family):
        key = (t, exclude_family)
        if key in self._ref_cache:
            return self._ref_cache[key]
        vals = [(self.family(c), self.A[c][t]['prob']) for c in self.cfgs
                if self.p.tool[c] not in NOT_VOTING and self.family(c) != exclude_family and self.returned(c, t)]
        cands = []
        for fam, v in vals:
            sup = {f for f, w in vals if close(v, w, self.tol)}
            if len(sup) >= 2:
                cands.append((PREC.index(fam) if fam in PREC else 99, v, tuple(sorted(sup))))
        res = None
        if cands:
            cands.sort()
            best = cands[0]
            if any(not close(best[1], v, self.tol) for _, v, _ in cands):
                self.conflicts.append((t, exclude_family, [(f, v) for _, v, f in cands]))
            res = (best[1], best[2])
        self._ref_cache[key] = res
        return res

    def _adjudicate(self, c, t):
        row = self.A[c][t]
        if row['status'] != 'solved':
            row['outcome'] = row['status']
            return
        p = row['prob']
        if self.p.tool[c] == 'xfta':
            row['xfta_zero'] = row['compute'] < XFTA_RES / 2
        ref = self.reference(t, self.family(c))
        if ref is None:
            row['outcome'] = 'noref'
            return
        r, fams = ref
        row['ref'], row['ref_families'] = r, '+'.join(fams)
        err = abs(p - r) / abs(r) if r != 0 else (0.0 if p == 0 else float('inf'))
        row['rel_err'] = err
        if err <= self.tol:
            row['outcome'] = 'within'
        elif p == 0 and r > 0:
            row['outcome'] = 'underflow'
        else:
            row['outcome'] = 'disagree'

    # -------------------------------------------------------------- views
    def accepted(self, c, t):
        return self.A[c][t].get('outcome') in ('within', 'noref')

    def outcome(self, c, t):
        """Paper outcome: solved, wrong, timeout, memory, error, n/a, not run, pending, missing."""
        o = self.A[c][t]['outcome']
        if o in ('within', 'noref'):
            return 'solved'
        if o in ('underflow', 'disagree'):
            return 'wrong'
        return o

    def time(self, c, t, key='compute'):
        return self.A[c][t][key]

    def solved_set(self, c, trees=None):
        return {t for t in (trees if trees is not None else self.trees) if self.accepted(c, t)}

    def set_of(self, t):
        return SET_OF_CORPUS[self.corpus[t]]

    def trees_in(self, s):
        return [t for t in self.trees if self.set_of(t) == s]


# ------------------------------------------------------------------ statistics
def gm_ci(x, B=2000, seed=1, clusters=None):
    """Geometric mean of ratios with a 95 % percentile bootstrap CI (resampling trees, or whole clusters)."""
    lx = np.log(np.asarray(x, float))
    rng = np.random.default_rng(seed)
    if clusters is None:
        bs = lx[rng.integers(0, len(lx), (B, len(lx)))].mean(axis=1)
    else:
        groups = C.defaultdict(list)
        for v, g in zip(lx, clusters):
            groups[g].append(v)
        G = list(groups.values())
        sums = np.array([sum(g) for g in G])
        cnts = np.array([len(g) for g in G])
        pick = rng.integers(0, len(G), (B, len(G)))
        bs = sums[pick].sum(axis=1) / cnts[pick].sum(axis=1)
    return math.exp(lx.mean()), math.exp(np.percentile(bs, 2.5)), math.exp(np.percentile(bs, 97.5))


def ratio(run, a, b, trees, key='compute', clusters=None, min_n=3):
    """GM of time(a)/time(b) over the trees both accept (XFTA only where its clock shows >= 10 ms).
    Returns dict(gm, lo, hi, n) or None."""
    com = [t for t in trees if run.accepted(a, t) and run.accepted(b, t)]
    for c in (a, b):
        if run.p.tool[c] == 'xfta' and key == 'compute':
            com = [t for t in com if run.time(c, t, key) >= XFTA_RES]
    com = [t for t in com if run.time(a, t, key) > 0 and run.time(b, t, key) > 0]
    if len(com) < min_n:
        return None
    cl = [clusters(t) for t in com] if clusters else None
    g, lo, hi = gm_ci([run.time(a, t, key) / run.time(b, t, key) for t in com], clusters=cl)
    return {'gm': g, 'lo': lo, 'hi': hi, 'n': len(com)}
