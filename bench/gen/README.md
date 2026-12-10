# Generated and extra benchmark corpora

| File | What |
|---|---|
| `robotics.py` | Seeded generator of robot / fleet fault trees (Open-PSA MEF XML, Risk-MEF JSON, static Galileo) |
| `robotics_suite/` | Reference suite: 60 models (`*.xml.gz`, bit-reproducible) and `manifest.json` (parameters, statistics, sha256) |
| `opsa2dft.py` | Open-PSA XML to static Galileo for Storm / Coyan, only where the conversion is exact |
| `fresh.py` | Fresh held-out trees of the paper's benchmark: new seeds for the NCSU, OpenPRA and Robotics generators |
| `fresh/` | The 210 fresh trees (`*.xml.gz`) and `manifest.json` (generator, parameters, seed, sha256 of each tree) |
| `ccf_expand.py` | Open-PSA XML with CCF groups to the same model with every group written out as basic events and gates |
| `fresh_ccfx/` | The 32 CCF-expanded fresh trees (`*.xml.gz`, made by `ccf_expand.py`; `SHA256SUMS` of the uncompressed files) |

The scripts use the Python 3 standard library only.

## Robotics fault tree generator

```
python3 bench/gen/robotics.py gen --size 5000 --sharing 0.25 --voting 0.5 --depth 2 --redundancy 2 \
        --seed 7 [--types amr,uav] [--mission-time 24] [--mission-frac 0.8] [--modes] [--noncoherent] \
        [--no-ccf] [--quantify probability|rate] -o m.xml [--json m.json] [--dft m.dft]
python3 bench/gen/robotics.py suite --out bench/gen/robotics_suite
```

The output is deterministic for a given seed and parameter set; it does not depend on `PYTHONHASHSEED`. The XML
has one fault tree, and its top gate `top` is defined first. The other gates follow in depth-first order.

### Structure

The model is a fleet of N robots (N = 1 is a single robot) with shared site infrastructure.

```
top = OR(mission_lost, any_hazard)
  mission_lost = OR(fleet manager lost, atleast(N-k+1) of r_i_lost)   mission needs k of N robots
  any_hazard   = OR_i AND(hazard demand_i, OR(e-stop_i, safety scanner_i, safety PLC))
  r_i_lost     = OR(perception, localisation, planning, actuation, LV bus, HV bus, comms, energy)
```

Each subsystem follows a motif from published robot, vehicle and UAV fault trees.

| Subsystem | Template |
|---|---|
| Perception | 1–2 sectors. Each sector is a redundant group of 2–4 diverse sensors (lidar, camera, radar, ultrasonic), voted k-out-of-n or in parallel. A sensor channel is OR(sensor, harness segment, driver software, robot Ethernet switch, LV bus). Also needs fusion software and the compute gate. |
| Localisation | OR(compute, software, AND(odometry, absolute position)). Odometry reuses the actuation encoders, so those events have several parents. The absolute position is GNSS + site RTK base (UAV, rover) or lidar scan matching (indoor, reuses the front lidar channel). With `--modes`, a house event `mode_outdoor` and NOT select between them. |
| Compute | 1–2 onboard computers in hot standby, each OR(board, pooled cooling fan, OS image, LV bus), plus a beta-factor CCF event. With `--noncoherent`, failover is modelled with a spurious-switchover term AND(NOT primary, spurious trip, backup), which is non-coherent. |
| Planning | OR(compute, planner software, site map server) |
| Actuation | Drive chains OR(motor or servo, driver, encoder, gearbox, brake, CAN segment, HV bus). AMR: 2 or 4 wheels in series. Rover: 6 wheels, tolerates 1 loss. Multicopter: 4/6/8 rotors, lost at 1/2/2 rotor failures (NASA/CR-20210017185 conventions). Manipulator: 6 joints. Quadruped: 4 legs × 3 joints. |
| Power | 1–3 battery packs (parallel or k/n, beta-factor CCF). The LV bus is OR(batteries, PDB, DC/DC) and the HV bus is OR(batteries, PDB, contactor). Both buses are multi-parent gates. |
| Comms | AND(Wi-Fi path, LTE path) with redundancy ≥ 2. The Wi-Fi path includes the zone access-point coverage group; the LTE path includes the site cellular gateway. |
| Energy | AND(zone charging group lost, robot dock contact) |
| Safety | Demand-type branch with IEC 61508-style PFD values. The safety PLC is either per robot or a shared zone controller. |
| Site / zones | Site: 1+1 fleet-manager servers (shared fleet software, CCF), map server, RTK base, core switch, site power = AND(grid, UPS). Each zone of robots has a PoE switch, k-of-n access points and k-of-n chargers. |

### Knobs

| Knob | Range | Effect |
|---|---|---|
| `--size` | 50 … 50 000 | Target number of basic events. Robots are added until the target is reached, so at least one robot is always built. |
| `--sharing` | 0 … 1 | Firmware cohort and production-lot size (`round(40·sharing)` robots of one type). Every component also gets, with probability `sharing`, a lot-defect event shared by its lot. Pooled harness, fan and CAN segments are reused with probability `sharing`. Zone size is `2 + 18·sharing`. The safety PLC is shared with probability `sharing`. |
| `--voting` | 0 … 1 | Share of redundant groups encoded as k/n gates. The rest are parallel (AND). Rotor and wheel tolerance is always k/n. |
| `--depth` | 1, 2, 3 | Component detail: 1 = one event; 2 = OR over failure modes (rate split by fixed fractions); 3 = each mode split again in two. The total rate is preserved. |
| `--redundancy` | 1, 2, 3 | Number of sensors per sector and sectors, computers, battery packs, rotors, links, access points and chargers |
| `--types` | amr, rover, uav, arm, quadruped | Robot types in the fleet (drawn uniformly) |
| `--mission-frac` | 0 … 1 | Fraction k/N of the robots the mission needs. 1.0 means that any robot loss is a mission loss (OR). |
| `--mission-time` | h | Probabilities q = 1 − exp(−λT) are written as `<float>`. `--quantify rate` writes `exponential(λ, mission time)` instead. |
| `--modes`, `--noncoherent`, `--no-ccf` | flags | House event with NOT; non-coherent failover; no beta-factor CCF events |

CCF is modelled as explicit beta-factor basic events (rate β·λ, ORed in at group level, FFORT style), not as
MEF CCF groups. This keeps every coherent model convertible to Galileo.

### Parameter ranges and sources

Rates are per hour. For each robot type, a nominal value is drawn log-uniformly from the range below. Each
instance then varies by at most ×3 around it. The rate ranges come from the published
sources in the table, and are orders of magnitude rather than exact handbook values.

| Class | λ range (/h) | Sources (orders of magnitude) |
|---|---|---|
| Electric motor | 1e-7 – 1e-4 | NASA/CR-20210017185 Tab. 13 (NPRD-2016), Motahari Rad & Liscouët 2024, Noh et al. 2023 |
| Motor driver / ESC | 1.6e-6 – 1e-4 | NASA UAM 5.4e-6; drone ESC data |
| Encoder, IMU | 1.8e-7 – 2e-6 | NASA UAM electronic sensor 1.76e-7; Noh 2023 IMU 2e-6 |
| Gearbox / harmonic drive | 4e-7 – 8e-5 | NASA UAM gearbox; Shi et al. 2025; NSWC-11 |
| Brake, contactor, PDB / fuse | 1.5e-7 – 1e-5 | NASA UAM 1.49e-7; Park 2017 (NPRD-2011); IEEE Std 493 |
| EMA / servo | 1e-6 – 5.5e-5 | NASA UAM 5.49e-5; fly-by-wire actuators |
| Propeller | 1e-6 – 1e-5 | assumed (NPRD-like mechanical) |
| Li-ion battery pack | 5e-6 – 1e-4 | NASA UAM 5.6e-6 / 1.0e-5; Motahari Rad 2024 |
| DC/DC converter | 1e-6 – 2e-5 | EPRD-2014 / FIDES order of magnitude (assumed) |
| Harness / connector | 1e-7 – 1e-5 | NASA UAM 1.39e-7; Noh 2023 5e-6; Park 2017 |
| Lidar / camera / radar / ultrasonic | 1e-7 – 1e-5 | Dai & Kantarci 2025 (FIT-based); field lidar ≈ 1.2e-6 |
| GNSS, antenna | 1e-7 – 2e-6 | Noh 2023; Dai & Kantarci |
| Onboard computer | 1e-6 – 1e-4 | MIL-HDBK-217F / FIDES parts count for industrial PCs (assumed) |
| Fan, Ethernet switch, CAN, radio | 1e-7 – 2e-5 | EPRD / SR-332 / IEEE 493 orders of magnitude |
| Software (per image) | 1e-7 – 1e-4 | Field range 1e-6 – 1e-3 (Carlson & Murphy 2005), divided by 10 for a fielded image |
| Server, AP, charger, grid, UPS | 2e-6 – 1.5e-4 | IEEE Std 493 (utility ≈ 1–2 outages a year), SR-332 |
| E-stop, safety scanner (PFD) | 1e-5 – 1e-3 | IEC 61508-6 / ISO 13849-1 bands, SINTEF PDS, exida SERH |
| Safety PLC (PFD) | 1e-6 – 1e-4 | same |
| Hazard demand per mission | 1e-3 – 1e-1 | assumed |
| Failover fails to transfer / spurious trip | 1e-4 – 1e-2 | assumed |
| Beta factor | 0.5 – 10 % | IEC 61508-6 Annex D |

**Calibration.** For each robot type, all of the type's own component rates are scaled so that their
per-robot sum equals 1/MTTF. MTTF is drawn log-uniformly from:

- AMR: 100–2000 h
- rover: 50–1000 h
- UAV: 200–2000 h
- quadruped: 50–1000 h
- manipulator: 2e4–1e5 h

These ranges follow Carlson & Murphy 2005 (UGV MTBF 6–24 h), Petritoli et al. 2018 (UAV ≈ 1e-3/fh) and Dhillon
(industrial robots). Site, zone and fleet software events are not scaled.

### Reference suite (`robotics_suite/`)

The suite has 60 models: 4 size classes × 3 sharing levels (0.05 / 0.25 / 0.5) × 5 seeds. The other knobs are
drawn per model and recorded in `manifest.json`:

- voting 0.2–0.9
- depth: S {1,1,2}, M {1,2,2,3}, L/XL {2,3}
- 1–3 robot types
- mission fraction: 30 % of models use 1.0, the rest 0.6–0.95
- `--modes` in 20 % of models, `--noncoherent` in 15 %

Mission time is 24 h. Each file is gzipped XML (10 MB in total, 135 MB uncompressed). `bench.py` unpacks the
files into `bench/converted/robotics/` and checks them against the sha256 in the manifest.

The results of VibeFTA and the other tools on these trees are in the records of the paper's benchmark,
`bench/results/rerun-2026-12/` (analysis: `bench/analysis/`).


## OpenPRA synthetic models in the harness

`python3 bench/bench.py run --corpus openpra ...` (the default `--corpus core` is the original 308 instances).
The source is `benchmarks/external/openpra-synthetic-models` (MIT, DOI 10.5281/zenodo.15320669).

The results on these trees are in the records of the paper's benchmark, `bench/results/rerun-2026-12/`.


### What each tool can run

- **VibeFTA, SCRAM 0.16.2, SCRAM-CPP** read Open-PSA XML, including NOT/XOR and CCF groups. SCRAM needs `--ccf 1`
  and SCRAM-CPP needs `--ccf`; the harness adds these for files with CCF groups. Without the flag, SCRAM ignores
  the groups and gives another number (6.91615e-23 instead of 6.86304e-23 on BE_500_1_CCF).
- **PRAXIS** reads the same XML but not CCF groups. It fails with `Logic("Element not found: B90")`, and
  `--analysis ccf` prints no probability. The harness skips PRAXIS on CCF files.
- **Storm-dft and Coyan** read Galileo only. `opsa2dft.py` converts a model only if the conversion is
  exact:
  - gates AND, OR, k/n, and nested anonymous formulas of these
  - basic events with a `<float>` probability (`prob=`) or `exponential` with the system mission time
    (`lambda=`)

  It refuses:
  - NOT, XOR, NAND, NOR, IFF: Galileo has no negation
  - house events: they are constants that would need partial evaluation
  - parameters and other expressions
  - CCF groups: their expansion creates new events and changes the event set
  - undefined events, or more than one top

  Refused models are `n/a` for Storm and Coyan; the reasons are cached in
  `bench/converted/dft/_unsupported.json`.
- **UTF-16 files** (`100_to_100k_voter`): VibeFTA reads them natively. The harness gives every tool the same
  UTF-8 copy (`bench/converted/utf8/`) so that parse times are comparable.

### Reference values

`bench/refs/openpra_reference.json` holds the only **independent exact values** found: 21 published BDD
probabilities from the OpenPRA authors.

- They cover 18 `2_to_100k` models, `BE_500_1_CCF` (6.86304e-23, from a hand-typed README table), and
  `c1`/`c7` size 100.
- They come from SCRAM 0.16.2 `--bdd --probability` logs in `openpra-synthetic-benchmarks`, or from the models
  repo's `output_bdd_*.xml`. The FTREX BDD values agree.
- Each model was matched to our file by gate and event counts, by cut-set probabilities, or as a byte-identical
  copy. Every entry records its provenance.

Excluded:
- MOCUS/ZBDD rare-event and MCUB values, and XFTA values with a cut-off. These are approximate.
- The two `-and` models whose published value is 0, because the true value underflows a double.
- `ft-100-01`: our copy is truncated.

All other instances are checked by cross-tool consensus (`bench.py report`).

## Fresh held-out trees (paper benchmark)

`fresh.py` made the 210 fresh trees of the paper's benchmark after VibeFTA 1.0 was frozen, so they were never
used while developing it. It runs the generators of the original sets with new fixed seeds and the parameters of
the published sets (details in the docstring of `fresh.py`):

| Family | Trees | Generator |
|---|---:|---|
| `fresh-ncsu`, `fresh-ncsu-ccf` | 60 + 30 | NCSU synthetic trees: openpra-org/model-generator, `Generator test/fault_tree_generator.py` (commit 573e7b1) |
| `fresh-openpra-*` | 84 | OpenPRA synthetic models: SCRAM's `fault_tree_generator.py` as vendored in openpra-org/synthetic-models (ba7875b) |
| `fresh-robotics-{S,M,L,XL}` | 36 | `robotics.py`, the reference suite's parameter distribution drawn with spec seed 20261202 |

The trees are in `fresh/` together with `manifest.json`. To regenerate them, clone the two external generators
at the pinned commits (`scripts/fetch_benchmarks.py` does not fetch them):

```sh
git clone https://github.com/openpra-org/model-generator benchmarks/external/openpra-model-generator
git -C benchmarks/external/openpra-model-generator checkout 573e7b1
git clone https://github.com/openpra-org/synthetic-models benchmarks/external/openpra-synthetic-models
git -C benchmarks/external/openpra-synthetic-models checkout ba7875b
MAIN=$PWD python3 bench/gen/fresh.py --out <dir>
```

The SHA-256 of every tree must match `fresh/manifest.json` (the trees were made with Python 3.11.5).

Each of the 32 fresh trees with CCF groups (30 `fresh-ncsu-ccf`, 2 `fresh-openpra-ccf`) is also in the benchmark
as a CCF-expanded version, with its groups written out as basic events (`ccf_expand.py`, the expansion SCRAM
applies with `--ccf`); these 32 trees are in `fresh_ccfx/`. The 94 CCF-expanded versions of the original trees are not included (the originals are third-party
data); `bench/server/rerun_prep.py ccfx` makes them from the fetched sets.

The generated trees are our data under CC BY 4.0 (`LICENSE-DATA.md`): they consist of random structure and values
drawn from our seeds, plus the generators' parameter header; they contain no part of the generators' code.
