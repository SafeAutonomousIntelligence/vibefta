//! Replay driver: OxiDD 0.13.0, BCDD (BDD with complement edges), native Rust API.
//! docs/BDD_TRACES.md. Usage: oxidd-replay <trace[.gz]> [config=defaults|equal|tuned] [mem_mb=2048]
//! [cache_ratio=64]. OxiDD needs its node capacity up front (a hard limit; no default):
//!   defaults, equal  bdd-benchmark's sizing (src/oxidd/adapter.h): mem_mb split into inner nodes
//!                    (16 + 8/0.75 B each) and apply-cache entries (16 B) at 64 nodes per entry
//!   tuned            the same node capacity, apply cache = capacity / cache_ratio
//! Functions are dropped at `free` (OxiDD's reference counting); garbage collection by OxiDD's own
//! policy; no reordering; 1 thread.

use std::collections::{HashMap, HashSet};
use std::io::{BufRead, BufReader, Read};
use std::process::{Command, Stdio};
use std::time::Instant;

use oxidd::bcdd::BCDDFunction;
use oxidd::{
    BooleanFunction, Edge, Function, HasLevel, InnerNode, Manager, ManagerRef, Node,
};

#[derive(Clone, Copy)]
enum Op {
    Var,
    Const,
    Not,
    And,
    Or,
    Xor,
    Ite,
    Free,
}

#[derive(Clone, Copy)]
struct Ins {
    op: Op,
    r: u32,
    a: u32,
    b: u32,
    c: u32,
}

#[derive(Default)]
struct Module {
    inputs: Vec<(bool, u32, u32)>, // (is atom, atom or module, output)
    outputs: Vec<u32>,
}

enum RootKind {
    Const,
    Atom,
    Mod,
}

struct Root {
    kind: RootKind,
    a: u32,
    k: u32,
    neg: bool,
}

#[derive(Default)]
struct Trace {
    nvars: u32,
    nids: u32,
    ops: Vec<Ins>,
    modules: Vec<Module>,
    roots: Vec<Root>,
    counts: Vec<(u32, u32, u64, u64)>,
    atoms: HashMap<u32, (f64, f64)>,
    expect: Vec<(f64, f64)>,
    n_apply: usize,
}

fn die(msg: &str) -> ! {
    eprintln!("replay: {msg}");
    std::process::exit(3)
}

fn load(path: &str) -> Trace {
    let reader: Box<dyn Read> = if path.ends_with(".gz") {
        let child = Command::new("gzip")
            .args(["-dc", path])
            .stdout(Stdio::piped())
            .spawn()
            .unwrap_or_else(|_| die("cannot run gzip"));
        Box::new(child.stdout.unwrap())
    } else {
        Box::new(std::fs::File::open(path).unwrap_or_else(|_| die(&format!("cannot open {path}"))))
    };
    let mut t = Trace::default();
    let mut complete = false;
    let mut first = true;
    for line in BufReader::with_capacity(1 << 20, reader).lines() {
        let line = line.unwrap_or_else(|_| die("read error"));
        if first {
            if !line.starts_with("vibefta-bdd-trace 1") {
                die("not a vibefta-bdd-trace 1 file");
            }
            first = false;
            continue;
        }
        let w: Vec<&str> = line.split_whitespace().collect();
        if w.is_empty() || w[0].starts_with('#') {
            continue;
        }
        let n = |i: usize| -> u32 { w.get(i).and_then(|s| s.parse().ok()).unwrap_or_else(|| die(&line)) };
        let f = |i: usize| -> f64 { w.get(i).and_then(|s| s.parse().ok()).unwrap_or_else(|| die(&line)) };
        let mut ins = |op: Op, k: usize| {
            let r = n(1);
            if r != t.nids {
                die("ids must be dense and increasing");
            }
            t.nids = r + 1;
            let a = if k >= 1 { n(2) } else { 0 };
            let b = if k >= 2 { n(3) } else { 0 };
            let c = if k >= 3 { n(4) } else { 0 };
            t.ops.push(Ins { op, r, a, b, c });
        };
        match w[0] {
            "and" => { ins(Op::And, 2); t.n_apply += 1; }
            "or" => { ins(Op::Or, 2); t.n_apply += 1; }
            "free" => t.ops.push(Ins { op: Op::Free, r: 0, a: n(1), b: 0, c: 0 }),
            "const" => ins(Op::Const, 1),
            "var" => ins(Op::Var, 1),
            "not" => { ins(Op::Not, 1); t.n_apply += 1; }
            "ite" => { ins(Op::Ite, 3); t.n_apply += 1; }
            "xor" => { ins(Op::Xor, 2); t.n_apply += 1; }
            "vars" => t.nvars = n(1),
            "modules" | "end" => {}
            "module" => t.modules.push(Module::default()),
            "input" => {
                let m = t.modules.last_mut().unwrap_or_else(|| die("input outside a module"));
                if n(1) as usize != m.inputs.len() {
                    die("inputs must be listed by level");
                }
                if w[2] == "atom" {
                    m.inputs.push((true, n(3), 0));
                } else {
                    m.inputs.push((false, n(3), n(4)));
                }
            }
            "output" => {
                let id = n(2);
                t.modules.last_mut().unwrap().outputs.push(id);
            }
            "root" => {
                let r = match w[2] {
                    "const" => Root { kind: RootKind::Const, a: 0, k: 0, neg: n(3) == 0 },
                    "atom" => Root { kind: RootKind::Atom, a: n(3), k: 0, neg: n(4) == 1 },
                    _ => Root { kind: RootKind::Mod, a: n(3), k: n(4), neg: n(5) == 1 },
                };
                t.roots.push(r);
            }
            "nodes" => {
                let ce: u64 = w[3].parse().unwrap();
                let pl: u64 = w[4].parse().unwrap();
                t.counts.push((n(1), n(2), ce, pl));
            }
            "atom" => {
                t.atoms.insert(n(1), (f(2), f(3)));
            }
            "expect" => t.expect.push((f(2), f(3))),
            "end-trace" => complete = true,
            _ => die(&format!("unknown line: {line}")),
        }
    }
    if !complete {
        die("incomplete trace (no end-trace)");
    }
    t
}

/// (P, Q) by the memoised traversal of trace.hpp: P = p*P(then) + q*P(else), complement swaps.
fn prob<M: Manager>(
    m: &M,
    e: oxidd::util::Ref<'_, M::Edge>,
    inp: &[(f64, f64)],
    memo: &mut HashMap<usize, (f64, f64)>,
) -> (f64, f64)
where
    M::InnerNode: HasLevel,
{
    let complemented = e.tag() != M::EdgeTag::default();
    let mut r = match m.get_node(e) {
        Node::Terminal(_) => (1.0, 0.0), // the only BCDD terminal is TRUE
        Node::Inner(node) => {
            let id = e.node_id();
            if let Some(v) = memo.get(&id) {
                *v
            } else {
                let lvl = node.level() as usize;
                let (pt, qt) = prob(m, node.child(0), inp, memo);
                let (pe, qe) = prob(m, node.child(1), inp, memo);
                let (px, qx) = inp[lvl];
                let v = (px * pt + qx * pe, px * qt + qx * qe);
                memo.insert(id, v);
                v
            }
        }
    };
    if complemented {
        std::mem::swap(&mut r.0, &mut r.1);
    }
    r
}

fn count<M: Manager>(m: &M, e: oxidd::util::Ref<'_, M::Edge>, seen: &mut HashSet<usize>) {
    if let Node::Inner(node) = m.get_node(e) {
        if seen.insert(e.node_id()) {
            count(m, node.child(0), seen);
            count(m, node.child(1), seen);
        }
    }
}

fn main() {
    let argv: Vec<String> = std::env::args().collect();
    if argv.len() < 2 {
        die("usage: oxidd-replay <trace[.gz]> [config=...] [key=value ...]");
    }
    let mut kv: HashMap<String, String> = HashMap::new();
    for a in &argv[2..] {
        let (k, v) = a.split_once('=').unwrap_or_else(|| die("expected key=value"));
        kv.insert(k.to_string(), v.to_string());
    }
    let num = |k: &str, d: f64| -> f64 { kv.get(k).and_then(|s| s.parse().ok()).unwrap_or(d) };
    let t = load(&argv[1]);
    let mut config = kv.get("config").cloned().unwrap_or_else(|| "defaults".into());
    // bdd-benchmark's compute_init_size(3)
    let mem = (num("mem_mb", 2048.0) as usize) << 20;
    let bytes_per_node = 16.0 + 8.0 / 0.75;
    let bytes_per_cache_entry = 4.0 + 4.0 * 3.0;
    let ratio = 64.0;
    let x = (mem as f64 / ((bytes_per_node * ratio + bytes_per_cache_entry) / ratio)) as usize;
    let capacity = x.min((1usize << 32) - 2);
    let mut cache = x / 64;
    if config == "tuned" {
        let cr = num("cache_ratio", 64.0) as usize;
        cache = capacity / cr;
        config = format!("tuned cache_ratio={cr}");
    }

    let c0 = Instant::now();
    let mref = oxidd::bcdd::new_manager(capacity, cache, 1);
    mref.with_manager_exclusive(|m| {
        m.add_vars(t.nvars.max(1));
    });
    let c1 = Instant::now();
    let init_ms = (c1 - c0).as_secs_f64() * 1e3;

    let mut val: Vec<Option<BCDDFunction>> = vec![None; t.nids as usize];
    let mut error = String::new();
    {
        for x in &t.ops {
            let r = match x.op {
                Op::Var => mref.with_manager_shared(|m| BCDDFunction::var(m, x.a)),
                Op::Const => Ok(mref.with_manager_shared(|m| if x.a != 0 { BCDDFunction::t(m) } else { BCDDFunction::f(m) })),
                Op::Not => val[x.a as usize].as_ref().unwrap().not(),
                Op::And => val[x.a as usize].as_ref().unwrap().and(val[x.b as usize].as_ref().unwrap()),
                Op::Or => val[x.a as usize].as_ref().unwrap().or(val[x.b as usize].as_ref().unwrap()),
                Op::Xor => val[x.a as usize].as_ref().unwrap().xor(val[x.b as usize].as_ref().unwrap()),
                Op::Ite => val[x.a as usize]
                    .as_ref()
                    .unwrap()
                    .ite(val[x.b as usize].as_ref().unwrap(), val[x.c as usize].as_ref().unwrap()),
                Op::Free => {
                    val[x.a as usize] = None;
                    continue;
                }
            };
            match r {
                Ok(f) => val[x.r as usize] = Some(f),
                Err(_) => {
                    error = "memory".into();
                    break;
                }
            }
        }
    }
    let build_ms = c1.elapsed().as_secs_f64() * 1e3;

    let mut prob_ms = 0.0;
    let mut max_rel_err = 0.0f64;
    let mut mismatch = 0;
    let ok;
    if error.is_empty() {
        // node counts
        for &(m, k, ce, _) in &t.counts {
            let f = val[t.modules[m as usize].outputs[k as usize] as usize].as_ref().unwrap();
            let n = f.with_manager_shared(|man, e| {
                let mut seen = HashSet::new();
                count(man, e, &mut seen);
                seen.len() as u64
            });
            if n != ce {
                if mismatch == 0 {
                    eprintln!("node count mismatch module {m} output {k}: {n} vs reference {ce}");
                }
                mismatch += 1;
            }
        }
        // probabilities (timed separately)
        let p0 = Instant::now();
        let mut vals: Vec<Vec<(f64, f64)>> = Vec::new();
        for md in &t.modules {
            let inp: Vec<(f64, f64)> = md
                .inputs
                .iter()
                .map(|&(atom, a, k)| if atom { t.atoms[&a] } else { vals[a as usize][k as usize] })
                .collect();
            let mut memo = HashMap::new();
            let mut out = Vec::new();
            for &id in &md.outputs {
                let f = val[id as usize].as_ref().unwrap();
                out.push(f.with_manager_shared(|man, e| prob(man, e, &inp, &mut memo)));
            }
            vals.push(out);
        }
        prob_ms = p0.elapsed().as_secs_f64() * 1e3;
        for (r, rt) in t.roots.iter().enumerate() {
            if r >= t.expect.len() {
                break;
            }
            let mut v = match rt.kind {
                RootKind::Const => (1.0, 0.0),
                RootKind::Atom => t.atoms[&rt.a],
                RootKind::Mod => vals[rt.a as usize][rt.k as usize],
            };
            if rt.neg {
                std::mem::swap(&mut v.0, &mut v.1);
            }
            let p = t.expect[r].0;
            let err = if p == v.0 { 0.0 } else { (v.0 - p).abs() / p.abs().max(1e-300) };
            max_rel_err = max_rel_err.max(err);
        }
        ok = mismatch == 0 && max_rel_err <= 1e-12;
        if !ok {
            error = "wrong".into();
        }
    } else {
        ok = false;
    }
    let inner = mref.with_manager_shared(|m| m.num_inner_nodes());
    let rss_mb = {
        // peak RSS (VmHWM) from /proc
        let mut s = String::new();
        let _ = std::fs::File::open("/proc/self/status").and_then(|mut f| f.read_to_string(&mut s));
        s.lines()
            .find(|l| l.starts_with("VmHWM:"))
            .and_then(|l| l.split_whitespace().nth(1))
            .and_then(|v| v.parse::<f64>().ok())
            .map(|kb| kb / 1024.0)
            .unwrap_or(0.0)
    };
    println!(
        "{{\"lib\": \"oxidd\", \"config\": \"{}\", \"status\": \"{}\", \"init_ms\": {:.6}, \"build_ms\": {:.6}, \
         \"prob_ms\": {:.6}, \"ops\": {}, \"apply_ops\": {}, \"peak_nodes\": 0, \"max_rel_err\": {:.3e}, \
         \"count_mismatch\": {}, \"rss_mb\": {:.1}, \"inner_nodes_end\": {}, \"capacity\": {}, \"cache\": {}}}",
        config,
        if ok { "ok" } else { &error },
        init_ms,
        build_ms,
        prob_ms,
        t.ops.len(),
        t.n_apply,
        max_rel_err,
        mismatch,
        rss_mb,
        inner,
        capacity,
        cache
    );
    std::process::exit(if ok { 0 } else { 1 });
}
