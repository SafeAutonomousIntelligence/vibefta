# Generated and extra benchmark corpora

| File | What |
|---|---|
| `robotics.py` | Seeded generator of robot / fleet fault trees (Open-PSA MEF XML, Risk-MEF JSON, static Galileo) |
| `robotics_suite/` | Reference suite: 60 models (`*.xml.gz`, bit-reproducible) and `manifest.json` (parameters, statistics, sha256) |
| `opsa2dft.py` | Open-PSA XML to static Galileo for Storm / Coyan, only where the conversion is exact |

Both scripts use the Python 3 standard library only.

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

Each subsystem follows a motif from published robot, vehicle and UAV trees (see `benchmarks/robotics/README.md`).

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
instance then varies by at most ×3 around it. The rate ranges come from the survey in
`benchmarks/robotics/README.md` §5–6, and are orders of magnitude rather than exact handbook values.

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

Statistics and results (`bench/results/robotics-fta`):

- Cold exact probability, mission time 1 = the stored probabilities, timeout 60 s, memory 7 GB, 1 thread.
- fta ran alone on core 5. SCRAM 0.16.2 (core 6) and Storm 2.0 (core 7, 42 coherent models through
  `opsa2dft.py`) ran concurrently in separate containers.
- "Shared BE refs" is the share of basic-event references that point to events with more than one parent.
- No tool disagreed on any model that two or more tools solved.

| class | sharing | trees | BE | gates | robots | shared BE refs | house/NOT | fta solved | fta median s | SCRAM solved | SCRAM median s | Storm solved |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S | low (0.05) | 5 | 97–254 | 65–132 | 1–3 | 0%–20% | 1 | 5/5 | 0.008 | 5/5 | 0.135 | 4/4 |
|  | mid (0.25) | 5 | 80–197 | 63–126 | 1–2 | 4%–34% | 2 | 5/5 | 0.006 | 5/5 | 0.101 | 3/3 |
|  | high (0.5) | 5 | 83–212 | 68–168 | 1–3 | 10%–44% | 1 | 5/5 | 0.006 | 5/5 | 0.093 | 4/4 |
| S | **all** | 15 | 80–254 | 63–168 | 1–3 | 0%–44% | 4 | 15/15 | 0.006 | 15/15 | 0.107 | 11/11 |
| M | low (0.05) | 5 | 913–2936 | 591–1930 | 5–20 | 4%–8% | 2 | 5/5 | 0.219 | 4/5 | 0.150 | 3/3 |
|  | mid (0.25) | 5 | 497–2305 | 317–1934 | 3–10 | 8%–15% | 1 | 4/5 | 0.501 | 4/5 | 0.134 | 3/4 |
|  | high (0.5) | 5 | 470–1652 | 435–1779 | 4–26 | 10%–47% | 0 | 4/5 | 0.308 | 4/5 | 0.071 | 2/5 |
| M | **all** | 15 | 470–2936 | 317–1934 | 3–26 | 4%–47% | 3 | 13/15 | 0.219 | 12/15 | 0.110 | 8/12 |
| L | low (0.05) | 5 | 3294–13674 | 2608–11101 | 13–70 | 3%–6% | 1 | 4/5 | 1.133 | 3/5 | 0.358 | 2/4 |
|  | mid (0.25) | 5 | 7127–11483 | 5423–9314 | 22–83 | 8%–16% | 4 | 0/5 | – | 0/5 | – | 0/1 |
|  | high (0.5) | 5 | 5169–13767 | 3382–11298 | 18–45 | 10%–22% | 1 | 1/5 | 7.912 | 1/5 | 10.018 | 0/4 |
| L | **all** | 15 | 3294–13767 | 2608–11298 | 13–83 | 3%–22% | 6 | 5/15 | 1.793 | 4/15 | 0.395 | 2/9 |
| XL | low (0.05) | 5 | 15175–38266 | 9383–28479 | 77–405 | 4%–7% | 2 | 3/5 | 7.781 | 1/5 | 2.383 | 0/3 |
|  | mid (0.25) | 5 | 17211–35691 | 10848–27277 | 93–250 | 8%–15% | 3 | 0/5 | – | 0/5 | – | 0/2 |
|  | high (0.5) | 5 | 26747–47043 | 18705–39597 | 162–289 | 13%–23% | 0 | 0/5 | – | 0/5 | – | 0/5 |
| XL | **all** | 15 | 15175–47043 | 9383–39597 | 77–405 | 4%–23% | 5 | 3/15 | 7.781 | 1/15 | 2.383 | 0/10 |
| ALL | | 60 | | | | | 18 | 36/60 | 0.051 | 32/60 | 0.116 | 21/42 |

How fta failed on the 24 unsolved models:

- 9 hit the BDD node budget (5e7 nodes)
- 10 were killed by the Docker VM's memory limit at 2.2–3.5 GB RSS. The VM has 7.65 GB, shared with other
  containers.
- 5 timed out

What makes the models hard is coupling between robots, not size:

- a fleet-level k-of-N (or OR) over robots that share zone, cohort-software and production-lot events
- a single robot is always easy

**Open problem:** `robo_L_low_1` (38 robots, mission needs all 38, so it is an OR over the robots). SCRAM solves
it in 0.33 s; fta exceeds its node budget after 27 s. The same happens with a smaller model:

```
robotics.py gen --size 1000 --sharing 0.5 --depth 1 --seed 1 --mission-frac 1.0
```

SCRAM solves that one in 0.11 s, and fta runs out of memory.

Four models are solved by fta only: `robo_L_low_0`, `robo_L_low_2`, `robo_XL_low_0` and `robo_XL_low_3`.


## OpenPRA synthetic models in the harness

`python3 bench/bench.py run --corpus openpra ...` (the default `--corpus core` is the original 308 instances).
The source is `benchmarks/external/openpra-synthetic-models` (MIT, DOI 10.5281/zenodo.15320669).

Results are in `bench/results/openpra-fta` (cold track, timeout 60 s, 1 thread).

- The runs are fta (core 8), SCRAM (core 6), Storm (core 7), and smoke runs of SCRAM-CPP, PRAXIS and Coyan on
  1to5k/voter/ccf (cores 4 and 9). They ran concurrently, one container per tool.
- The SCRAM column covers only the first 201 instances: of c7, only sizes 100–400 were run when the table was
  made.
- BE and gates are the `define-*` counts in the file. CCF members are defined inside the CCF group and are not
  counted.
- `1to50k` lists only the 5 sizes that `1to5k` lacks. The same-named files in the two folders are byte-identical.

| family | files | BE | gates | MB | features | Galileo (Storm/Coyan) | vibefta validate | fta solved / median s | SCRAM | Storm |
|---|---|---|---|---|---|---|---|---|---|---|
| openpra-1to5k | 24 | 2–10000 | 1–5000 | 6 | AND/OR | 24/24 | 24/24 | 24/24 / 0.09 | 24/24 | 24/24 |
| openpra-1to50k | 5 | 20000–100000 | 10000–50000 | 43 | AND/OR | 5/5 | 5/5 | 5/5 / 4.76 | 1/5 | 1/5 |
| openpra-2to100k | 50 | 2–100000 | 1–93852 | 226 | AND/OR | 49/50 | 49/50 | 20/50 / 0.03 | 23/50 | 20/49 |
| openpra-voter | 8 | 100–100000 | 56–54249 | 79 | K/N, NOT, UTF-16, XOR | 4/8 | 8/8 | 2/8 / 0.02 | 2/8 | 1/4 |
| openpra-ccf | 8 | 477–750 | 89–215 | 1 | CCF, K/N | 4/8 | 8/8 | 6/8 / 5.20 | 4/8 | 0/4 |
| openpra-c1 | 99 | 100–5000 | 57–3035 | 44 | K/N | 99/99 | 99/99 | 4/99 / 0.32 | 4/99 | 3/99 |
| openpra-c7 | 99 | 100–5000 | 57–3035 | 44 | K/N | 99/99 | 99/99 | 5/99 / 0.24 | 4/7 | 2/99 |

**Correctness.** No tool disagrees with another tool or with a reference on any instance.

- fta matches 20 of the 21 published exact values. The one it misses is `BE_500_1_CCF`, which timed out.
- SCRAM matches all 21.

**Failures.**

- vibefta validate: the only failure is `2_to_100k/ft-100-01.xml`, with `E-UNDEFINED gate 'root' uses undefined
  event 'G4'`. The file is truncated in the source repository: 43 of 54 gates are present.
- No Galileo version, so Storm and Coyan cannot run these:
  - the 4 voter `*-all` files (NOT/XOR)
  - the 4 CCF files (`BE_500_1_CCF`, `BE_550_1`, `BE_600_1`, `BE_750_1_CCF`; note that `BE_550_1` and
    `BE_600_1` contain CCF groups despite their names)
  - `ft-100-01`

**Where other tools beat fta:**

| Instance | Other tools | fta |
|---|---|---|
| `2to100k/ft-100000-01-or` | SCRAM 3.3 s | timeout |
| `2to100k/ft-100000-01-and` | SCRAM 3.0 s | timeout |
| `2to100k/ft-1000-01` | SCRAM 55 s | timeout |
| `ccf/BE_500_1_CCF` | SCRAM 0.64 s, SCRAM-CPP 0.95 s | timeout |

**fta only:** `1to50k` 20000–50000 gates, `BE_600_1`, `BE_750_1`, `BE_750_1_CCF` and `c7_350`.

**Memory.** "Killed" (rc −9) results come from the Docker VM, which has 7.65 GB shared with other running
containers. Processes were killed at about 2–4 GB RSS, so these failures depend on the environment, not only on
the tool.


### What each tool can run

- **fta, SCRAM 0.16.2, SCRAM-CPP** read Open-PSA XML, including NOT/XOR and CCF groups. SCRAM needs `--ccf 1`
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
- **UTF-16 files** (`100_to_100k_voter`): fta reads them natively. The harness gives every tool the same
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
