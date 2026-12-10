# VibeFTA

VibeFTA is an open-source tool for exact static fault tree analysis with a browser editor and a command-line
interface. It computes the exact probability of the top event, minimal cut sets and importance measures.

This is research software, provided as is, without warranty of any kind (see `LICENSE`).

## What it is

A fault tree describes how a system can fail. The top event is the failure you care about, for example "the
robot loses its mission". Gates (AND, OR, k-out-of-n, ...) combine lower events, down to basic events such as
"motor fails", each with a probability. Safety engineers use fault trees to show that a failure is rare enough
and to find the parts that matter most. Many tools give only an approximation of the top-event probability,
such as the sum over the minimal cut sets. The approximation is usually close, but it can be off when events
are likely or when the tree contains negations, and you cannot tell how far off without the exact value.
VibeFTA computes the exact value with binary decision diagrams (BDDs).

VibeFTA 1.0:

- reads Open-PSA MEF XML, Galileo (`.dft`, static gates only) and its own JSON format (`docs/FORMAT.md`);
- handles AND, OR, k-out-of-n, NOT, NAND, NOR and XOR gates, house events and common-cause failure (CCF)
  groups;
- computes the top-event probability, minimal cut sets and importance measures (Birnbaum, Fussell-Vesely, RAW,
  RRW), and a few related quantities (`vibefta analyze --help`).

VibeFTA was written by the AI coding assistant Claude Opus 5.5 under the author's direction. It builds on
methods that many authors published over decades: simplification, modules, ordering heuristics and BDDs. The
author set the requirements, reviewed the results and decided on the design; the assistant wrote the code, the
tests and the benchmark scripts.

## Quick start

With Docker, no local toolchain needed. Build the development image once, then build VibeFTA in it:

```sh
docker build -f docker/dev.Dockerfile -t fta-dev docker
docker run --rm -v "$PWD":/work -w /work fta-dev sh -c 'cmake --preset release && cmake --build --preset release'
docker run --rm -v "$PWD":/work -w /work fta-dev ./build/release/vibefta --help
```

With a local toolchain (CMake 3.20 or later, Ninja, clang with C++20, ccache), use the CMake presets:

```sh
cmake --preset release
cmake --build --preset release
./build/release/vibefta --help
```

Presets: `release`, `dev` (debug), `asan` (address and undefined-behaviour sanitizers), and `engines`
(optional external BDD libraries, see `docs/ENGINES.md`).

## Examples

VibeFTA has four subcommands: `validate`, `info`, `convert` and `analyze`. The examples use a tree from the
Aralia set in `tests/models`. In Docker, put `docker run --rm -v "$PWD":/work -w /work fta-dev` in front of each
command.

Check a model:

```sh
./build/release/vibefta validate tests/models/aralia/chinese.xml
```

Compute the top-event probability and the three most probable minimal cut sets:

```sh
./build/release/vibefta analyze tests/models/aralia/chinese.xml --task probability,mcs --top-k 3 --format text
```

```text
r1                       P = 0.001170581811   (exact, mission time 1)

r1:
  minimal cut sets: 392, rare-event sum 0.00120026
    1.0000e-04  e3 * e7
    1.0000e-04  e2 * e7
    1.0000e-04  e3 * e6

PDAG 22 -> 23 gates, 25 vars, 3 modules; BDD peak 93 nodes, circuit 56 nodes
time: instance 0.959 ms, compile 0.780 ms (preprocess 0.465 ms), evaluate 0.005 ms
```

The exact probability is 0.00117; the sum over the 392 cut sets, a common approximation, gives 0.00120.

Importance measures, and a conversion to the JSON format:

```sh
./build/release/vibefta analyze tests/models/aralia/chinese.xml --task probability,importance --format text
./build/release/vibefta convert tests/models/aralia/chinese.xml chinese.json
```

Without `--format text`, `analyze` writes a JSON report.

## Browser editor

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/editor-dark.png">
  <img alt="The VibeFTA browser editor with a small mobile-robot fault tree: outline on the left, the drawn tree in the middle, model properties on the right, and the results (exact probability, minimal cut sets, importance) at the bottom." src="docs/img/editor-light.png">
</picture>

The editor in `web/` draws a fault tree and lets you edit it. It runs the same engine, compiled to
WebAssembly, in your browser; no server is needed and the model stays on your machine.

- Keyboard first: select a node, press `O`, `A` or `K` to add an OR, AND or k-out-of-n gate, `B` for a basic
  event, type the label, press `Enter`. `?` lists all keys.
- The tree is laid out automatically after every edit; layouts are never stored in model files.
- Basic events, parameters and house events appear as tables. You can paste blocks from a spreadsheet.
- A CCF group editor, a list of problems, and the results: exact probability, minimal cut sets, importance.

Run it with Docker from the repository root:

```sh
docker run --rm -v "$PWD":/work -w /work/web fta-dev npm install    # once
scripts/build_wasm.sh                                                # engine as WebAssembly (Emscripten image)
docker run -d --name fta-web -p 5173:5173 -v "$PWD":/work -w /work/web fta-dev npm run dev
# open http://localhost:5173, then stop it with: docker rm -f fta-web
```

The browser build has a limit of 16 million BDD nodes per module; use the command line for larger trees.
More in `web/README.md`.

## How it works

VibeFTA works in six steps. The design is described in [`docs/DESIGN.md`](docs/DESIGN.md) and in the paper.

1. **Read** the tree and write CCF groups out as ordinary basic events.
2. **Simplify** the tree with six known rewrites (S1-S6), for example merging nested gates of the same type and
   Boolean optimization, which removes repeated occurrences of shared events.
3. **Find modules**: independent subtrees. Each module gets its own small BDD.
4. **Order** the variables of each module. The size of a BDD depends heavily on this order. VibeFTA has six
   ordering heuristics (H1-H6); one of them, rsloan-span (H6), is new.
5. **Build** each module's BDD with a "heuristic race". The heuristics are tried one after another under a small
   limit on the number of BDD nodes. If none finishes, the most promising ones continue with larger limits.
   All decisions depend on counts, not on time, so the result does not depend on the machine.
6. **Evaluate** the probability in one pass over the finished BDDs, without subtraction, so that very small
   probabilities keep their precision.

## Benchmark

We tested VibeFTA on 1,458 fault trees in three groups:

| Group | Trees | What |
|---|---:|---|
| Original | 1,122 | Core 308 (published trees of earlier studies), OpenPRA 293, NCSU 261, Wang 200, Robotics 60 |
| Fresh | 210 | new seeds of the NCSU, OpenPRA and Robotics generators, not used while developing VibeFTA |
| CCF-expanded | 126 | 94 original and 32 fresh trees, with their CCF groups written out as basic events |

Each tree had 60 s and 6 GiB, and each run was repeated three times. VibeFTA solved 904 of the 1,458 trees:
730 of 1,122 original, 84 of 210 fresh and 90 of 126 CCF-expanded. Size matters most:

| Basic events | Solved | Median compute time of the solved trees |
|---|---:|---:|
| below 300 | 408 of 409 | 0.6 ms |
| 300 to 999 | 333 of 437 | 13 ms |
| 1,000 and more | 163 of 612 | 164 ms |

![VibeFTA compute time per fault tree against the number of basic events; unsolved trees are marked at the top.](docs/img/benchmark.png)

The Core, OpenPRA, NCSU and Wang sets come from other authors and are not included here;
`scripts/fetch_benchmarks.py` downloads them from pinned sources into `benchmarks/external/`. The Robotics set
is ours: the generator is `bench/gen/robotics.py` and the 60 trees are in `bench/gen/robotics_suite/` (see
`bench/gen/README.md`). The fresh trees are in `bench/gen/fresh/` (generator `bench/gen/fresh.py`) and the
CCF-expanded fresh trees in `bench/gen/fresh_ccfx/`.

The raw records of the benchmark are in `bench/results/rerun-2026-12/`. The scripts in `bench/analysis/` compute
all its numbers, tables and figures from them (`bench/analysis/README.md`):

```sh
docker run --rm -v "$PWD":/work -w /work fta-dev python3 bench/analysis/analyze.py
```

## Tests

```sh
docker run --rm -v "$PWD":/work -w /work fta-dev scripts/check.sh
```

This builds the debug, sanitizer and release configurations and runs the unit tests, differential tests
against a separate Python program that enumerates all states, and the published Aralia reference values. The
web editor has its own tests (`web/README.md`).

## Licences

- Code: Apache License 2.0 (`LICENSE`).
- Our data (benchmark records, generated Robotics and fresh trees, tree lists): CC BY 4.0 (`LICENSE-DATA.md`).
- The Aralia models in `tests/models/aralia` are CC BY-SA 4.0.
- Third-party components and their licences: `THIRD_PARTY.md`.

## Citation

See `CITATION.cff`. A paper describing VibeFTA and its benchmark is in preparation; its reference will be added
here when it is published.
