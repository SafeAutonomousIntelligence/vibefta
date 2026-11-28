# Robotics & technical-systems fault tree benchmarks

Published fault trees (FTs) for robots and other technical systems, written in Galileo format (`literature/*.dft`).
The public Aralia and FFORT sets come mostly from nuclear plants or textbooks. These models add robotics, automotive,
aerospace, rail, energy, process-plant and medical examples.

Every file starts with a `//` header that gives:

- the full citation, URL and the figures/tables used;
- a `type:` line (static or dynamic);
- the units and mission time;
- the reference results published in the source (top-event probability, number of minimal cut sets (MCS), importance);
- every assumption made during transcription.

**Read the header before using a model as ground truth.** Several sources mix computation methods (fuzzy, Petri-net or
Bayesian-network evaluation, rare-event sums), so the published top-event value is not always the exact Boolean value.

Every file was checked with a script: each name is defined exactly once, every child is defined, there are no cycles,
and every node except FDEP gates is reachable from the top event.

## Model table

Column notes:

- **BEs / Gates:** counts as parsed from the file. FDEP gates are counted as gates.
- **Gate types:** `vot` = k-of-n voting; `csp` / `wsp` / `hsp` = cold / warm / hot spare.
- **Origin:** *T* = transcribed from the paper for this suite; *F* = taken from the FFORT Galileo file with a header added.

### Robots

| File | Domain | BEs | Gates | Gate types | Static / dynamic | Source | Reference results (as published) | Origin |
|---|---|---|---|---|---|---|---|---|
| `uav_octocopter_uam_nasa2021` | UAV / UAM octocopter (8 rotors) | 529 | 495 | AND, OR, 2of8, 3of8 | static | Justin et al., NASA/CR-20210017185 (2021), App. C Fig. 6 | TOP 2.72446e-4 per flight hour (fh); 3of8 2.419e-4; 2of8 1.21469e-4 (published k-of-n values are min-cut upper bounds) | T |
| `uav_hexacopter_uam_nasa2021` | UAV / UAM hexacopter (6 rotors) | 399 | 373 | AND, OR, 2of6 | static | Justin et al., NASA/CR-20210017185 (2021), App. C Fig. 5 | TOP 9.835e-5 per fh; 2of6 6.5544e-5 (upper bound); rotor subtree reproduced exactly | T |
| `auv_polar_noh2023` | AUV under polar operation | 44 | 30 | AND, OR | static | Noh, Kang, Park, JMSE 11:1976 (2023), DOI 10.3390/jmse11101976 | Inherent part 1.79e-3 at 24 h; environment part 0.044 / 0.132 / 0.350 (good / moderate / bad) | T |
| `uav_loss_of_control_barbelian2017` | UAV loss of control | 11 | 5 | AND, OR | static | Barbelian & Balan, UPB Sci. Bull. D 79(1) (2017) | TOP 3.7555e-3; 10 MCS | T |
| `aero_mission_avionics_mas_dugan2001` | Mission avionics of an autonomous vehicle (path generation, obstacle and vehicle management) | 30 | 31 | AND, OR, CSP, FDEP | **dynamic** | Dugan & Assaf, ISSC 2001 | Galileo tool: 0.0776449 at t=1; Storm: 1.02223e-10 (discrepancy noted by FFORT) | F |

### Automotive / autonomous vehicles

| File | Domain | BEs | Gates | Gate types | Static / dynamic | Source | Reference results (as published) | Origin |
|---|---|---|---|---|---|---|---|---|
| `av_vgs8_ghadhab2019` | Automated-driving vehicle guidance (BMW), variant 8 | 99 | 95 | AND, OR, VOT, FDEP, SEQ | **dynamic** | Ghadhab et al., RESS 186 (2019), DOI 10.1016/j.ress.2019.02.005 | Unreliability 0.0171144 at 10⁴ h; MTTF 236681 h | F |
| `av_vgs1_ghadhab2019` | Automated-driving vehicle guidance, variant 1 | 73 | 65 | AND, OR, VOT, FDEP, SEQ | **dynamic** | Ghadhab et al. (2019) | Unreliability 0.0610406 at 10⁴ h; MTTF 39595 h | F |
| `ev_hv_drive_motor` | EV high-voltage drive motor (PMSM) | 17 | 5 | OR | static | Zheng et al., Mathematics 11:2378 (2023), DOI 10.3390/math11102378 | P(T) = 0.00878 | T |

### Aerospace

| File | Domain | BEs | Gates | Gate types | Static / dynamic | Source | Reference results (as published) | Origin |
|---|---|---|---|---|---|---|---|---|
| `aero_ema_actuator_li2016` | Aircraft electro-mechanical actuator | 20 | 15 | AND, OR, CSP, SEQ, FDEP (common cause) | **dynamic** | Li Ting et al., Autom. Control Comput. Sci. 50(2) (2016), DOI 10.3103/S0146411616020024 | Paper: 0.0209 at 10⁴ h; Storm: 0.012765 at 10⁴ h | F |
| `aero_fuel_distribution_afds` | Aircraft fuel distribution | 12 | 13 | AND, OR, PAND | **dynamic** | Kabir, Walker, Papadopoulos, Safety Sci. 105 (2018); data via arXiv:2411.09717 | 0.04992 at 100 h; 0.55645 at 500 h; 0.87519 at 1000 h | T |
| `aero_afdx_avionics_network` | A380 AFDX avionics network | 15 | 15 | AND, OR (paper's static equivalent of FDEP / HSP) | static | Gu, Zhang, Sui, Aerospace 11:631 (2024), DOI 10.3390/aerospace11080631 | 0.1665 at 1.5 h; 0.7174 at 9 h; 13 MCS | T |

### Rail

| File | Domain | BEs | Gates | Gate types | Static / dynamic | Source | Reference results (as published) | Origin |
|---|---|---|---|---|---|---|---|---|
| `rail_level_crossing_rc10_10_guck2014` | Railway level crossing (10 barriers, 10 sensor groups) | 93 | 61 | AND, OR, VOT, FDEP, PAND, WSP | **dynamic** | Guck et al., RAILWAYS 2012 (2014), DOI 10.4203/ccp.104.299 (scaling by FFORT) | Unreliability 0.38434932 at t=1; MTTF 1.5063 | F |
| `rail_ctcs3_onboard_spares` | CTCS-3 / ETCS-like train onboard unit | 24 | 20 | AND, OR, HSP, CSP | **dynamic** | Qi, Liu, Zhao, Sci. Rep. 16:21384 (2026), DOI 10.1038/s41598-026-52161-y | Weibull lifetime (shape 3.34, scale 22071 h) from a stochastic Petri-net simulation; not directly comparable. Rates ASSUMED as 1/MTTF | T |
| `rail_etcs_rbc_flammini2005` | ERTMS/ETCS Radio Block Centre | 14 | 8 | AND, OR, 2of3 | static (repairable) | Flammini et al., HASE 2005, DOI 10.1109/HASE.2005.26 | Unavailability 1.30e-6 to 3.39e-6 (SHARPE); Unreliability 2.23e-10 at 1 h | F |

### Energy

| File | Domain | BEs | Gates | Gate types | Static / dynamic | Source | Reference results (as published) | Origin |
|---|---|---|---|---|---|---|---|---|
| `wind_offshore_wt_marugan2016` | Offshore wind turbine | 105 | 69 | AND, OR | static | Pliego Marugán et al., Energies 9:46 (2016), DOI 10.3390/en9010046 | No numeric results published. **All probabilities ASSUMED.** 5 shared events | T |
| `grid_sel_pott_redundant_relays` | Transmission-line protection (POTT scheme, redundant relays) | 21 | 9 | AND, OR | static | Schweitzer et al., 24th WPRC (1997), SEL | TOP 1620e-6 (exact value reproduced) | T |
| `grid_sel_pott_zone1` | Transmission-line protection (POTT plus zone 1) | 19 | 9 | AND, OR | static | Schweitzer et al. (1997) | TOP 1660e-6 (rare-event sum; exact value 1.357e-3) | T |
| `grid_substation_fire_park2017` | Electrical fire in a substation | 17 | 8 | AND, OR | static | Park, Kim, Kim, J. KOSOS 32(1) (2017), DOI 10.14346/JKOSOS.2017.32.1.41 | TOP 1.422e-17 at t=1 h; 14 MCS | T |

### Process plant

| File | Domain | BEs | Gates | Gate types | Static / dynamic | Source | Reference results (as published) | Origin |
|---|---|---|---|---|---|---|---|---|
| `chem_methanol_tank_fire_ramezanifar2023` | Methanol storage-tank fire | 48 | 23 | AND, OR | static | Ramezanifar et al., PLoS ONE 18:e0282657 (2023), DOI 10.1371/journal.pone.0282657 | 812 MCS (238 of order 2, 409 of order 3, 165 of order 4); 0.258 per year from set pair analysis (SPA) | T |
| `chem_pipeline_failure_dong2005` | Oil/gas transmission pipeline | 44 | 25 | AND, OR | static | Dong & Yu, J. Loss Prev. Process Ind. 18 (2005), DOI 10.1016/j.jlp.2004.12.003 | TOP 0.0062555 | F (duplicate BE fixed) |
| `chem_storage_tank_yazdi2017` | Petrochemical storage tank | 22 | 13 | AND, OR | static | Yazdi et al., IJSAEM 8 (2017), DOI 10.1007/s13198-017-0583-y | Paper 0.8525; exact value 0.6796 | F |

### Medical

| File | Domain | BEs | Gates | Gate types | Static / dynamic | Source | Reference results (as published) | Origin |
|---|---|---|---|---|---|---|---|---|
| `med_cardiac_assist_boudali2005` | Cardiac assist device | 9 | 8 | AND, OR, WSP, CSP, PAND, FDEP | **dynamic** | Boudali & Dugan, RESS 87 (2005), DOI 10.1016/j.ress.2004.06.004 | 0.363501 at 10⁵ h | F |
| `med_oxygen_supply_yousofnejad2024` | Hospital medical-oxygen supply | 13 | 14 | AND, OR | static | Yousofnejad & Es'haghi, Heliyon 10:e34649 (2024) | Paper 2.741e-2 (intuitionistic-fuzzy FTA); Boolean value 4.43e-2. Best-effort transcription | T |

**Totals:** 23 models, 9 of them dynamic. The largest are the static UAM multicopter trees: 928 and 1024 nodes, with many
shared events.

### Data quality flags

- **Assumed parameters:**
  - `wind_offshore_wt_marugan2016`: all probabilities assumed.
  - `rail_ctcs3_onboard_spares`: Weibull parameters converted to exponential rates.
  - `aero_afdx_avionics_network`: events A and M set to lambda=0.
  - `chem_methanol_tank_fire_ramezanifar2023`: expert-elicitation scores used as probabilities.
- **Non-hour time units:** `rail_level_crossing_rc10_10_guck2014` uses FFORT time units, not hours.
- **Galileo extensions** that a plain static engine may need to ignore: `repair=` in `rail_etcs_rbc_flammini2005`, and
  `cov=` / `res=` in `aero_mission_avionics_mas_dugan2001`.
- **Shared rotor events in the UAM trees:** only the LV battery is shared across rotors. Sharing it this way reproduces
  the published single-rotor numbers.

### Coverage gaps

We found **no transcribable published fault tree with both gate structure and data** for these domains:

- industrial manipulators, cobots, surgical robots, AGVs/AMRs, humanoid or legged robots, exoskeletons;
- ROS software stacks, multi-robot fleets, planetary rovers;
- brake-by-wire, steer-by-wire, and lidar/camera/radar perception;
- data centers.

These papers exist, but the trees are only in figures we could not read or behind paywalls. Candidates worth obtaining
manually:

- Yan, Dunnett & Jackson, AGV FMECA + FTA (Loughborough); and Dunnett 2017 (AGV mission reliability, fault tree + Petri
  net).
- Codetta-Raiteri & Portinale, ExoMars rover power DFT (IEEE TSMC 2015).
- Electro-mechanical brake FTA, MDPI Actuators 13(9):346 (2024).
- Huang & Li, steer-by-wire fail-operational architecture, RESS 198 (2020).
- Dai & Kantarci, AV perception FTA with FIT values, arXiv:2504.08206.
- Müller & Strunz, Tier-IV data-center power and cooling, J. Eng. 2019, DOI 10.1049/joe.2018.5520.
- NASA/CR-20210017185 App. C Figs. 1–4: quadcopter electric / hybrid / turboshaft and hexacopter-collective trees.
  These can be transcribed the same way as the hexa/octocopter trees.
- Open-access PMC candidates not yet checked: PMC11582655 (autonomous braking FTA), PMC11098834 (train-control onboard),
  PMC8464785 (level crossing), PMC10873543 (EV fire).

The robotics gaps are what the generator below is meant to fill.

### Other machine-readable repositories

- **FFORT** (U. Twente), https://dftbenchmarks.utwente.nl/ffort/; git `https://dftbenchmarks.utwente.nl/public/ffort.git`.
  About 210 Galileo files in 26 families. The robotics-relevant families are included above (vgs, ema, rbc, rc, mas, cas,
  ogpf, st).
  - Not included: `cabinets` and `overfill` (they use DFTCalc inspection/maintenance extensions), and the textbook /
    computer models (hecs, ftpp, mcs, sf, pcs).
  - Parametric families (`rc`, `sf`, `ftpp`, `hecs`, `vgs` 1–8) are useful for scaling studies.
- **Storm** DFT examples: https://github.com/moves-rwth/storm, under `resources/examples/testfiles/dft`. These are mostly
  small synthetic test trees.
- **Open-PSA** model exchange format and the Aralia set (XML): https://github.com/open-psa. Mostly nuclear.

## Generator design

The goal is to synthesise large, *realistic* robotic-system fault trees: fleets of N robots, each built from
literature-grounded subsystem templates, with realistic redundancy, sharing and common-cause structure, and with failure
rates drawn from cited data ranges.

### 1. Hierarchy

```
TOP (mission failure)
 └─ fleet layer: k-of-N robots failed  (or "any robot causes a hazard" = OR over robots)
     ├─ shared infrastructure (one copy, referenced by every robot → shared subtrees):
     │    fleet manager / task allocator server, Wi-Fi/5G access points (m-of-n), map server,
     │    charging stations (k-of-n), GNSS reference / RTK base, safety PLC / zone controller
     └─ robot_i = OR(perception_i, localization_i, planning_i, actuation_i, power_i, comms_i, safety_i)
```

Each subsystem template follows a motif that appears in the published models:

| Subsystem | Template (gates) | Grounding in the literature |
|---|---|---|
| Perception | `2of3(lidar, camera, radar)` per sector, OR over sectors. Each sensor = OR(hardware, connector/cable, driver software). Fusion ECU in series | VGS (`vot` + FDEP on the ECU); Dai & Kantarci AV sensor set |
| Localization | AND(GNSS path, IMU/odometry path) for dead reckoning, plus a SEQ/PAND variant: GNSS lost *before* IMU drift exceeds bound | AUV navigation branch (USBL, DVL, IMU, depth); VGS SEQ gates |
| Planning / compute | Single compute module or 1+1 hot standby (`hsp`). Software as BEs (OS, middleware/ROS node crash, planner bug). FDEP from the power rail | MAS (software + spares); HECS; CTCS-3 onboard (`hsp` pairs) |
| Actuation | Wheeled robot: OR over drive units, each OR(motor, encoder, driver/ESC, gearbox, brake). Multicopter: k-of-n rotors (2of6, 3of8), each rotor a deep subtree. Arm: OR over joints (servo, encoder, harmonic drive, brake) | NASA UAM rotor subtree (≈60 gates per rotor); EMA (spares + CCF) |
| Power | Battery packs with `csp`/`wsp` spares or k-of-n packs; BMS; DC/DC; PDB; fuse/contactor. **Shared LV bus → FDEP over all avionics** | NASA UAM (LV battery shared across rotors); CAS (FDEP trigger) |
| Communications | OR(radio, antenna, link) with fallback AND(primary link, backup link). Fleet-level access points shared | RBC (GSM-R, WAN redundancy); AFDX (redundant networks) |
| Safety function | Demand-type branch: AND(hazard demand, OR(e-stop chain fails, safety scanner fails, safety PLC fails)), using IEC 61508 PFD-style probabilities | SEL protection trees; tank overfill (Hauptmanns) |

### 2. Sharing and common cause

- **Shared subtrees.** Make fleet infrastructure and per-robot buses single nodes referenced from many parents; this is
  what makes BDD/MCS analysis hard. Parameter `share_ratio` is the fraction of subsystem leaves that are drawn from a
  shared pool rather than created per robot.
- **Common-cause failure (CCF).** Use the beta-factor model:
  - IEC 61508-6 Annex D gives β ≈ 0.5–10 % for sensors and logic. NUREG/CR-5485 gives alpha/beta data for redundant groups.
  - For every redundant group (k-of-n sensors, battery packs, rotors of the same type), add a BE `CCF_group` with rate
    β·λ, ORed in at the group level. Equivalently (FFORT/EMA style), use `fdep` with the CCF event as the trigger.
  - Group types across robots of the same model: a firmware bug shared by all robots of a version gives one shared BE
    with a fleet-wide effect.
- **Repeated events across branches.** Inject the same BE into several subsystem templates (e.g. power rail into
  perception, compute and comms). The UAM trees show this pattern: one LV battery in every rotor branch.

### 3. Redundancy patterns (parameters)

| Pattern | Gate encoding |
|---|---|
| Rotor / leg / wheel tolerance | `k of n` with k = n − tolerated losses + 1 (wheels), or 2of6 / 3of8 multicopter conventions |
| Sensor voting | 2oo3 or 1oo2 |
| Standby compute and batteries | `hsp` / `wsp` / `csp`, with dormancy 0 / 0.1–0.5 / 1 |
| Fleet availability | ≥ M of N robots operational ⇒ top = `(N−M+1) of N` over robot-failure gates |
| Degraded-mode ordering | `pand` (e.g. backup link fails before primary); `seq` for ordered wear-out |

The generator emits **static** (AND/OR/VOT only) and **dynamic** (adds `hsp`/`csp`/`pand`/`fdep`/`seq`) variants of the
same system, so a tool can be benchmarked on both. Static variants map spares to AND, PAND to AND, and FDEP to OR-in at
the dependent's parent, as done by Gu et al. 2024.

### 4. Size scaling

- Per robot, subsystem templates give ≈ 80–150 BEs at "component" granularity, or ≈ 400–500 BEs at the UAM-rotor level
  of detail.
- Fleets with N = 10…1000 robots give 10³ to 10⁶ BEs.
- Control the depth (5–12 levels) and the fan-in (2–10; real trees show OR fan-in up to 8 and AND fan-in of 2–4).
- Emit Galileo `.dft` and Open-PSA XML.

### 5. Failure-rate ranges (per hour unless noted)

Sample λ log-uniformly within each range, or log-normally with an error factor of 3. Draw per-instance spread so that
identical components differ by ≤ ×3.

| Component class | λ range (/h) | Sources |
|---|---|---|
| Brushless DC / electric motor | 1e-7 – 1e-4 | NASA/CR-20210017185 Table 13: 9.24e-7 (NPRD-2016); Motahari Rad & Liscouët 2024 drone data: 1e-4 /fh; Noh 2023 AUV motor 3.33e-6 |
| ESC / motor driver | 1.6e-6 – 1e-3 | NASA UAM: 5.40e-6; Motahari Rad 2024: 1e-3 /fh (×100 derated airliner data) |
| Thruster (AUV) | 3.3e-5 | Noh et al. 2023 Table 5 |
| EMA / servo actuator | 1e-6 – 5.5e-5 | NASA UAM: 5.49e-5; fly-by-wire actuator 1e-6 /fh (Li et al. 2026, citing Domínguez-García) |
| Gearbox / harmonic drive / bearing | 4e-7 – 8e-5 | NASA UAM gearbox: 4.23e-7; Shi et al. 2025 bearing 7.99e-5, gearbox 1.56e-5; NSWC-11 mechanical handbook for physics-based values |
| Li-ion battery pack | 5e-6 – 1e-4 | NASA UAM: 5.61e-6 (HV), 1.01e-5 (LV); Motahari Rad 2024: 1e-4; Noh 2023: 2.4e-7 – 1e-6 |
| Flight / robot controller, ECU | 1e-7 – 5e-3 | Fly-by-wire computer 1e-7 – 2e-7 /fh; VGS ECUs 1e-7; consumer drone FC 5e-3 /fh (Motahari Rad 2024); MIL-HDBK-217F microcontroller 3.45e-6 (Imani 2022) |
| IMU / position sensor | 1.8e-7 – 2e-6 | NASA UAM electronic sensor 1.76e-7; fly-by-wire IMU 3e-7 – 4e-7; Noh 2023 IMU 2e-6 |
| GNSS / USBL / DVL | 1e-7 – 2e-6 | Noh 2023 (USBL 2e-6, DVL 1e-7); Dai & Kantarci GPS ≈ 6.9 FIT (illustrative) |
| Lidar / camera / radar | 5e-9 – 1e-5 | Dai & Kantarci: 5.7–6.9 FIT (illustrative priors); field lidar ≈ 10 % failure in 10 years (≈ 1.2e-6/h, secondary source); EPRD/NPRD optoelectronics |
| Connector / cable / harness | 1e-7 – 1e-5 | NASA UAM connection 1.39e-7; Noh 2023 connector/cable 5e-6; Park 2017 connector 1.26e-5, cable 1.09e-5 (NPRD-2011) |
| Contactor / fuse / relay / breaker | 1.5e-7 – 1e-5 | NASA UAM 1.49e-7; Park 2017 breaker 9.48e-6, relay 5.03e-6; IEEE Std 493 Gold Book |
| Software (OS, middleware, planner) | 1e-6 – 1e-3 | Treat as BE with a demand probability or rate. Field studies: Carlson & Murphy 2005 report UGV mean time between failures (MTBF) ≈ 24 h overall, with control/software a major share |
| Whole-robot field failure (calibration target) | 1e-3 – 1e-1 | Carlson & Murphy, IEEE T-RO 21(3) 2005 (UGV MTBF 6–24 h); Petritoli, Leccese, Ciani, Sensors 18:3171 (2018), UAV ≈ 1e-3 /fh; Steinbauer, RoboCup 2012 fault survey |
| Safety devices (e-stop chain, scanner, safety PLC) | PFD 1e-5 – 1e-2 per demand | IEC 61508-6 / IEC 62061 / ISO 13849-1 PFH bands; SINTEF PDS Data Handbook; Exida SERH |
| Hydraulics (pump, valve, line) | 1e-6 – 2.5e-5 | Shi et al. 2025: pump 1.02e-6, line 2.45e-5, valve 1.2e-6; OREDA |
| Pumps / valves / level sensors (process) | 2e-6 – 1.7e-3 | Edifor 2014 via Kabir 2018 fuel system; OREDA Handbook (6th ed., 2015) |

**Use the robot-level calibration targets.** After generating a robot instance, scale the rates so that the robot's
mean time to failure (MTTF) falls within published field values: about 10–1000 h for field mobile robots and UAVs, and
about 2e4–1e5 h for industrial manipulators. That keeps the synthetic trees realistic even when individual component
values are uncertain.

### 6. General failure-rate data sources

| Source | Coverage |
|---|---|
| **NPRD-2016 / FMD-2016** (Quanterion, successor of RAC NPRD-95/2011) | Non-electronic parts: motors, gears, bearings, valves, batteries, connectors. Includes failure-mode splits |
| **EPRD-2014** (Quanterion) | Electronic parts field data |
| **MIL-HDBK-217F Notice 2** (1995) | Electronic parts-count and stress models. Pessimistic for modern parts: SEL reports field relay MTBF > 100 years against ~20 years predicted |
| **IEC 61709 / SN 29500 / Telcordia SR-332 / FIDES 2009 / IEC TR 62380** | Electronic component reference rates and stress models |
| **NSWC-11** (Handbook of Reliability Prediction Procedures for Mechanical Equipment, 2011) | Physics-based models for gears, bearings, seals, springs and actuators |
| **OREDA Handbook** (SINTEF/DNV, 6th ed. 2015) | Offshore and process equipment, with confidence bounds |
| **SINTEF PDS Data Handbook** (2021 ed.) and **IEC 61508-6** | Dangerous-undetected rates, diagnostic coverage, β-factors for safety-instrumented systems |
| **Exida SERH** (Safety Equipment Reliability Handbook) | Sensors, logic solvers, final elements split by safe / dangerous failure mode |
| **IEEE Std 493-2007 (Gold Book)** | Industrial and commercial power equipment; data-center (7x24) data |
| **NUREG/CR-5485, NUREG/CR-6928** | CCF parameter estimation and generic component rates (nuclear, but widely reused) |
| **NASA/CR-20210017185** Table 13 | eVTOL/UAM components (motor, ESC, battery, EMA, cooling) from NPRD-2016, Boeing and MIL-217 |
| **Robot field studies** | Carlson & Murphy 2005 (UGVs); Dhillon, *Robot Reliability and Safety* (Springer, 1991) and Dhillon et al., J. Quality in Maintenance Eng. 8(3) (2002); Petritoli et al. 2018 (UAVs) |
