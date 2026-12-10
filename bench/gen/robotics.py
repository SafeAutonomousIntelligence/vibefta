#!/usr/bin/env python3
"""Seeded generator of realistic fault trees for robotic and technical systems (Python 3, stdlib only).

A model is a fleet of N robots (N = 1 gives a single robot) plus shared site infrastructure. Each robot is
built from subsystem templates that follow motifs of published robot / vehicle / UAV fault trees
(see bench/gen/README.md):

  perception    sensor sectors; each sector is a redundant group of diverse sensors (lidar, camera, radar,
                ultrasonic), voted k-out-of-n or parallel; each sensor channel = OR(sensor, cable, driver
                software, LV power bus, robot Ethernet switch)
  localisation  AND(odometry path, absolute path) OR localisation software; odometry reuses the wheel/joint
                encoders of the actuation subtree; the absolute path is GNSS+RTK (outdoor) or lidar scan
                matching (indoor, reuses the front lidar channel); optional house event "outdoor mode"
  compute       1..2 onboard computers (hot standby), each OR(hardware, cooling fan, OS image, LV bus);
                beta-factor CCF event; optional non-coherent "spurious fail-over" pattern (NOT gate);
                the compute gate is referenced by perception, localisation, planning and comms
  planning      OR(compute, planner software, map server)
  actuation     per-wheel / per-joint / per-rotor drive chains OR(motor, driver, encoder, gearbox, brake)
                on a shared CAN segment and the HV bus; wheeled AMR (2 or 4 wheels), rover (6 wheels,
                tolerates 1 loss), multicopter (k-of-n rotors, 2of6 / 2of8 as in NASA/CR-20210017185),
                6-axis manipulator, quadruped (4 legs x 3 joints)
  power         battery packs (parallel or k/n, beta-factor CCF), LV and HV buses = OR(battery group,
                DC/DC, power distribution board, contactor); the buses are multi-parent gates
  comms         Wi-Fi path (radio, antenna, zone access-point coverage) and, with redundancy, an LTE path
                (modem, fleet cellular gateway)
  safety        hazard = AND(hazard demand, OR(e-stop chain, safety scanner, safety PLC)) with IEC 61508
                style PFD values; the safety PLC may be a shared zone controller

Fleet / system of systems: robots are grouped in zones (shared access points, PoE switch, chargers,
safety zone controller); the site has a 1+1 fleet-manager server, map server, RTK base, core switch and
site power (grid AND UPS). TOP = OR(mission lost, any robot hazard), mission lost = OR(fleet manager
lost, at least N-k+1 of N robots lost) for a mission that needs k of N robots.

Sharing (knob `sharing`, 0..1): software of the same robot type is shared by firmware cohorts (fewer
cohorts at higher sharing: common-mode software), harness segments / cooling fans / CAN segments are drawn
from robot-level pools, zones get larger, and chargers / safety controllers are shared. Together with the
buses and the compute gate this gives multi-parent gates and basic events at every level.

Failure data: rates per hour, sampled log-uniformly per robot type from the ranges in RATES (each instance
then varies by at most x3), converted to mission probabilities q = 1 - exp(-lambda*T); safety devices use
a probability of failure on demand. Per robot type the rates are calibrated so that the sum of the
robot's own component rates equals 1/MTTF, MTTF drawn from published field ranges (CALIBRATION).

usage:
  python3 bench/gen/robotics.py gen --size 5000 --sharing 0.25 --seed 7 -o model.xml [--json m.json] [--dft m.dft]
  python3 bench/gen/robotics.py suite --out bench/gen/robotics_suite   (gzipped XML + manifest.json)
"""
import argparse
import json
import math
import os
import random

# ------------------------------------------------------------------ data
# Failure-rate ranges (per hour). Sources (orders of magnitude, see bench/gen/README.md):
#   NASA/CR-20210017185 Table 13 (NPRD-2016 / MIL-HDBK-217F values for eVTOL parts), NPRD-2016/FMD-2016,
#   EPRD-2014, FIDES 2009 / IEC 61709 orders of magnitude for electronics, IEEE Std 493 (power, switches),
#   Noh et al. JMSE 2023 (AUV parts), Motahari Rad & Liscouet 2024 (drone parts), Dai & Kantarci 2025
#   (perception sensors), Carlson & Murphy 2005 (UGV field failures; software share).
# kind: (lambda_min, lambda_max, failure modes with rate fractions [FMD-2016-like splits, assumed])
RATES = {
    "motor":     (1e-7, 1e-4, [("winding", .35), ("bearing", .40), ("hall", .25)]),
    "driver":    (1.6e-6, 1e-4, [("power_stage", .55), ("gate_drive", .25), ("firmware", .20)]),
    "encoder":   (1.8e-7, 2e-6, [("optics", .6), ("electronics", .4)]),
    "gearbox":   (4e-7, 8e-5, [("gear", .5), ("bearing", .35), ("seal", .15)]),
    "brake":     (1.5e-7, 1e-5, [("coil", .5), ("friction", .5)]),
    "servo":     (1e-6, 5.5e-5, [("motor", .5), ("electronics", .3), ("gear", .2)]),
    "propeller": (1e-6, 1e-5, [("blade", .7), ("hub", .3)]),
    "battery":   (5e-6, 1e-4, [("cells", .6), ("bms", .3), ("connector", .1)]),
    "dcdc":      (1e-6, 2e-5, [("power_stage", .6), ("control", .4)]),
    "pdb":       (1.5e-7, 1e-5, [("busbar", .3), ("fuse", .7)]),
    "contactor": (1.5e-7, 1e-5, [("fails_open", .7), ("coil", .3)]),
    "cable":     (1e-7, 1e-5, [("connector", .6), ("harness", .4)]),
    "lidar":     (1e-7, 1e-5, [("laser", .4), ("motor", .3), ("electronics", .3)]),
    "camera":    (1e-7, 5e-6, [("sensor", .5), ("lens", .2), ("electronics", .3)]),
    "radar":     (1e-7, 5e-6, [("rf_front", .5), ("electronics", .5)]),
    "ultrasonic": (1e-7, 5e-6, [("transducer", .6), ("electronics", .4)]),
    "imu":       (1.8e-7, 2e-6, [("gyro", .5), ("accel", .3), ("electronics", .2)]),
    "gnss":      (1e-7, 2e-6, [("receiver", .7), ("clock", .3)]),
    "antenna":   (1e-7, 2e-6, [("element", .5), ("feed", .5)]),
    "computer":  (1e-6, 1e-4, [("cpu_board", .5), ("storage", .3), ("psu", .2)]),
    "fan":       (1e-6, 2e-5, [("bearing", .7), ("motor", .3)]),
    "ethswitch": (1e-6, 1e-5, [("asic", .6), ("psu", .4)]),
    "canbus":    (1e-7, 2e-6, [("transceiver", .6), ("termination", .4)]),
    "radio":     (1e-6, 2e-5, [("rf", .5), ("baseband", .5)]),
    "sw":        (1e-6, 1e-3, [("crash", .6), ("hang", .4)]),
    "server":    (1e-5, 1e-4, [("hardware", .6), ("os", .4)]),
    "ap":        (2e-6, 2e-5, [("radio", .6), ("psu", .4)]),
    "charger":   (5e-6, 5e-5, [("power_unit", .7), ("contacts", .3)]),
    "grid":      (1e-5, 1.5e-4, [("outage", 1.0)]),
    "ups":       (5e-6, 5e-5, [("battery", .6), ("inverter", .4)]),
}
# Probability of failure on demand (per demand) and hazard demand per mission (IEC 61508-6 / ISO 13849-1
# PFH/PFD bands, SINTEF PDS data handbook, exida SERH orders of magnitude).
PFD = {
    "estop": (1e-5, 1e-3), "safety_scanner": (1e-5, 1e-3), "safety_plc": (1e-6, 1e-4),
    "hazard_demand": (1e-3, 1e-1), "fto": (1e-4, 1e-2), "spurious": (1e-4, 1e-2),
}
# Beta factors (IEC 61508-6 Annex D: 0.5 % .. 10 %).
BETA = (0.005, 0.10)
# Robot MTTF calibration targets in hours (Carlson & Murphy 2005: UGV MTBF 6..24 h; Petritoli et al. 2018:
# UAV ~1e-3 /fh; industrial manipulators 2e4..1e5 h, Dhillon 1991/2002).
CALIBRATION = {"amr": (100, 2000), "rover": (50, 1000), "uav": (200, 2000), "arm": (20000, 100000),
               "quadruped": (50, 1000)}
ROBOT_TYPES = list(CALIBRATION)


def log_uniform(r, lo, hi):
    return math.exp(r.uniform(math.log(lo), math.log(hi)))


# ------------------------------------------------------------------ model
class Model:
    def __init__(self):
        self.gates = {}   # name -> [op, k, children]; op in or/and/atleast/not
        self.bes = {}     # name -> {"lam": rate or None, "q": probability (for PFD events), "owner": type}
        self.house = {}   # name -> bool

    def gate(self, name, op, children, k=None):
        assert name not in self.gates and name not in self.bes, name
        children = list(dict.fromkeys(children))  # no duplicate inputs
        if op in ("or", "and") and len(children) == 1:
            return children[0]
        if op == "atleast":
            if k <= 1:
                op, k = "or", None
            elif k >= len(children):
                op, k = "and", None
        self.gates[name] = [op, k, children]
        return name

    def be(self, name, lam=None, q=None, owner=None):
        assert name not in self.bes and name not in self.gates, name
        self.bes[name] = {"lam": lam, "q": q, "owner": owner}
        return name


class Gen:
    def __init__(self, seed=1, size=500, sharing=0.2, voting=0.5, depth=2, redundancy=2, types=None,
                 mission_time=24.0, mission_frac=0.8, modes=False, noncoherent=False, ccf=True):
        self.r = random.Random(seed)
        self.p = dict(seed=seed, size=size, sharing=sharing, voting=voting, depth=depth, redundancy=redundancy,
                      types=types, mission_time=mission_time, mission_frac=mission_frac, modes=modes,
                      noncoherent=noncoherent, ccf=ccf)
        self.m = Model()
        self.types = types or ROBOT_TYPES
        self.nominal = {}   # (robot type, kind) -> nominal lambda
        self.pools = {}     # pool key -> list of node names
        self.owner = None   # robot type that owns the BEs being created (calibration)

    # ---------------------------------------------------------- helpers
    def chance(self, p):
        return self.r.random() < p

    def lam(self, kind):
        key = (self.owner or "site", kind)
        if key not in self.nominal:
            lo, hi, _ = RATES[kind]
            self.nominal[key] = log_uniform(self.r, lo, hi)
        return self.nominal[key] * math.exp(self.r.uniform(-0.5, 0.5) * math.log(3))  # instance spread <= x3

    def component(self, name, kind):
        """A component as one BE (depth 1), OR over its failure modes (depth 2) or two levels (depth 3)."""
        lam = self.lam(kind)
        depth = self.p["depth"]
        modes = RATES[kind][2]
        lot = self.lot_defect(kind)
        if depth <= 1 or len(modes) == 1:
            b = self.m.be(name if not lot else name + "_hw", lam=lam, owner=self.owner)
            return self.m.gate(name, "or", [b, lot]) if lot else b
        kids = [lot] if lot else []
        for mode, frac in modes:
            if depth >= 3:
                a = self.r.uniform(0.3, 0.7)
                sub = [self.m.be(f"{name}_{mode}_{s}", lam=lam * frac * f, owner=self.owner)
                       for s, f in (("a", a), ("b", 1 - a))]
                kids.append(self.m.gate(f"{name}_{mode}", "or", sub))
            else:
                kids.append(self.m.be(f"{name}_{mode}", lam=lam * frac, owner=self.owner))
        return self.m.gate(name, "or", kids)

    def lot_defect(self, kind):
        """With probability `sharing`, a robot component also fails by a defect of its production lot: one BE
        per (robot type, kind, lot) shared by all robots of the lot (common-cause-like, beta * lambda)."""
        if self.owner is None or not self.chance(self.p["sharing"]):
            return None
        name = f"lot_{self.owner}_{kind}_{self.cur_robot // self.lot_size}"
        if name not in self.m.bes:
            saved, self.owner = self.owner, None
            self.m.be(name, lam=self.r.uniform(*BETA) * self.lam(kind))
            self.owner = saved
        return name

    def pfd(self, name, kind):
        return self.m.be(name, q=log_uniform(self.r, *PFD[kind]), owner=None)

    def pooled(self, key, make, p=None):
        """Reuse an existing node of the pool with probability `sharing` (multi-parent node), else make one."""
        pool = self.pools.setdefault(key, [])
        if pool and self.chance(self.p["sharing"] if p is None else p):
            return self.r.choice(pool)
        node = make(len(pool))
        pool.append(node)
        return node

    def software(self, rtype, robot, what):
        """Software of a robot type: one BE per firmware cohort (shared by all robots of the cohort)."""
        cohort = self.cur_robot // self.lot_size
        name = f"sw_{rtype}_c{cohort}_{what}"
        if name not in self.m.bes and name not in self.m.gates:
            saved, self.owner = self.owner, None  # cohort software is not scaled per robot
            lo, hi, _ = RATES["sw"]
            self.m.be(name, lam=log_uniform(self.r, lo, hi) / 10)  # mature, field-tested image
            self.owner = saved
        return name

    def redundant(self, name, members, need, ccf_kind=None):
        """Group that works while `need` members work. k/n gate with probability `voting`, else parallel
        redundancy (AND: works while one member works). Adds a beta-factor CCF event for identical members."""
        n = len(members)
        if n == 1:
            g = members[0]
        elif self.chance(self.p["voting"]):
            g = self.m.gate(name if not (ccf_kind and self.p["ccf"]) else name + "_ind", "atleast", members,
                            k=n - need + 1)
        else:
            g = self.m.gate(name if not (ccf_kind and self.p["ccf"]) else name + "_ind", "and", members)
        if ccf_kind and self.p["ccf"] and n > 1:
            beta = self.r.uniform(*BETA)
            c = self.m.be(name + "_ccf", lam=beta * self.lam(ccf_kind), owner=self.owner)
            g = self.m.gate(name, "or", [g, c])
        return g

    # ---------------------------------------------------------- site and zones
    def site(self):
        m, red = self.m, self.p["redundancy"]
        self.owner = None
        grid = self.component("site_grid", "grid")
        ups = self.component("site_ups", "ups")
        self.site_power = m.gate("site_power_lost", "and", [grid, ups])
        self.core_switch = self.component("site_core_switch", "ethswitch")
        fleet_sw = self.m.be("site_fleet_mgr_sw", lam=log_uniform(self.r, *RATES["sw"][:2]) / 10)
        servers = [m.gate(f"site_srv{i}_lost", "or", [self.component(f"site_srv{i}", "server"), self.site_power,
                                                      self.core_switch])
                   for i in range(1 + (red >= 2))]
        srv = self.redundant("site_servers_lost", servers, 1, ccf_kind="server")
        self.fleet_mgr = m.gate("site_fleet_mgr_lost", "or", [srv, fleet_sw])
        self.map_server = m.gate("site_map_srv_lost", "or", [self.component("site_map_srv", "server"),
                                                             self.site_power])
        self.rtk = m.gate("site_rtk_lost", "or", [self.component("site_rtk_gnss", "gnss"),
                                                  self.component("site_rtk_radio", "radio"), self.site_power])
        self.cell_gw = self.component("site_cell_gw", "radio")
        self.zones = {}
        if self.p["modes"]:
            m.house["mode_outdoor"] = self.chance(0.5)

    def zone(self, z):
        if z in self.zones:
            return self.zones[z]
        m, red = self.m, self.p["redundancy"]
        saved, self.owner = self.owner, None
        poe = self.component(f"z{z}_poe_switch", "ethswitch")
        n_ap = 1 + red
        aps = [m.gate(f"z{z}_ap{i}_lost", "or", [self.component(f"z{z}_ap{i}", "ap"), poe, self.core_switch])
               for i in range(n_ap)]
        wifi = self.redundant(f"z{z}_wifi_lost", aps, max(1, n_ap - 1), ccf_kind="ap")
        n_ch = 1 + red
        chs = [m.gate(f"z{z}_charger{i}_lost", "or", [self.component(f"z{z}_charger{i}", "charger"),
                                                      self.site_power]) for i in range(n_ch)]
        charging = self.redundant(f"z{z}_charging_lost", chs, max(1, n_ch // 2))
        plc = self.pfd(f"z{z}_safety_plc", "safety_plc")
        self.owner = saved
        self.zones[z] = {"wifi": wifi, "charging": charging, "plc": plc}
        return self.zones[z]

    # ---------------------------------------------------------- robot
    def robot(self, i, rtype, zone):
        m, red, R = self.m, self.p["redundancy"], f"r{i}"
        self.owner = rtype
        Z = self.zone(zone)
        # power ------------------------------------------------------------------
        n_bat = 1 + (red >= 2) + (red >= 3 and rtype in ("uav", "rover"))
        bats = [self.component(f"{R}_bat{j}", "battery") for j in range(n_bat)]
        bat = self.redundant(f"{R}_batteries_lost", bats, max(1, n_bat - 1), ccf_kind="battery")
        pdb = self.component(f"{R}_pdb", "pdb")
        lv = m.gate(f"{R}_lv_bus_lost", "or", [bat, pdb, self.component(f"{R}_dcdc_lv", "dcdc")])
        hv = m.gate(f"{R}_hv_bus_lost", "or", [bat, pdb, self.component(f"{R}_contactor", "contactor")])
        eth = m.gate(f"{R}_eth_lost", "or", [self.component(f"{R}_eth_switch", "ethswitch"), lv])

        def cable(tag):
            return self.pooled(f"{R}_harness", lambda n: self.component(f"{R}_harness{n}", "cable"))

        # compute ----------------------------------------------------------------
        def computer(j):
            fan = self.pooled(f"{R}_fans", lambda n: self.component(f"{R}_fan{n}", "fan"))
            return m.gate(f"{R}_cpu{j}_lost", "or", [self.component(f"{R}_cpu{j}", "computer"), fan, lv,
                                                     self.software(rtype, i, "os")])
        n_cpu = 1 + (red >= 2)
        cpus = [computer(j) for j in range(n_cpu)]
        if n_cpu == 2 and self.p["noncoherent"] and self.chance(0.5):
            # hot standby with switch-over: lost if primary fails and (backup fails or transfer fails), or if
            # a spurious switch-over happens while the primary works and the backup is failed (non-coherent)
            fto, spur = self.pfd(f"{R}_failover_fto", "fto"), self.pfd(f"{R}_failover_spurious", "spurious")
            g1 = m.gate(f"{R}_failover_primary", "and", [cpus[0], m.gate(f"{R}_failover_backup", "or",
                                                                         [cpus[1], fto])])
            g2 = m.gate(f"{R}_failover_spurious_trip", "and", [f"!{cpus[0]}", spur, cpus[1]])
            compute = m.gate(f"{R}_compute_lost", "or", [g1, g2])
        else:
            compute = self.redundant(f"{R}_compute_lost", cpus, 1, ccf_kind="computer")
        # actuation ---------------------------------------------------------------
        enc = []
        def can_seg():
            return self.pooled(f"{R}_can", lambda n: self.component(f"{R}_can{n}", "canbus"))

        def drive(name, parts):
            kids = [self.component(f"{name}_{p}", p) for p in parts]
            enc.extend(k for k in kids if k.endswith("_encoder"))
            return m.gate(f"{name}_lost", "or", kids + [can_seg(), hv])
        if rtype == "amr":
            n_w = 2 if red < 3 else 4
            chains = [drive(f"{R}_w{j}", ["motor", "driver", "encoder", "gearbox", "brake"]) for j in range(n_w)]
            act = m.gate(f"{R}_drive_lost", "or", chains)
        elif rtype == "rover":
            chains = [drive(f"{R}_w{j}", ["motor", "driver", "encoder", "gearbox"]) for j in range(6)]
            act = m.gate(f"{R}_drive_lost", "atleast", chains, k=2)
        elif rtype == "uav":
            n_rot, k = {1: (4, 1), 2: (6, 2), 3: (8, 2)}[red]
            chains = [drive(f"{R}_rot{j}", ["motor", "driver", "propeller"]) for j in range(n_rot)]
            act = m.gate(f"{R}_rotors_lost", "atleast", chains, k=k)
            enc.append(self.component(f"{R}_imu_aux", "imu"))
        elif rtype == "arm":
            chains = [drive(f"{R}_j{j}", ["servo", "driver", "encoder", "gearbox", "brake"]) for j in range(6)]
            act = m.gate(f"{R}_arm_lost", "or", chains)
        else:  # quadruped
            legs = [m.gate(f"{R}_leg{l}_lost", "or",
                           [drive(f"{R}_leg{l}_j{j}", ["motor", "driver", "encoder", "gearbox"]) for j in range(3)])
                    for l in range(4)]
            act = m.gate(f"{R}_legs_lost", "or", legs)
        # perception ---------------------------------------------------------------
        kinds = ["lidar", "camera", "radar", "ultrasonic"][: 1 + red]
        n_sec = 1 if rtype == "arm" else 1 + (red >= 2)
        sectors, channels = [], {}
        for s in range(n_sec):
            chans = []
            for kd in kinds:
                c = m.gate(f"{R}_s{s}_{kd}_lost", "or", [self.component(f"{R}_s{s}_{kd}", kd), cable(kd), eth,
                                                          self.software(rtype, i, f"drv_{kd}")])
                chans.append(c)
                channels[(s, kd)] = c
            sectors.append(self.redundant(f"{R}_s{s}_sensing_lost", chans, (len(chans) + 1) // 2))
        perception = m.gate(f"{R}_perception_lost", "or",
                            sectors + [compute, self.software(rtype, i, "perception")])
        # localisation -------------------------------------------------------------
        odo = m.gate(f"{R}_odometry_lost", "or", [self.component(f"{R}_imu", "imu")] + enc[:2])
        gnss = m.gate(f"{R}_gnss_lost", "or", [self.component(f"{R}_gnss", "gnss"),
                                               self.component(f"{R}_gnss_ant", "antenna"), self.rtk])
        scan = m.gate(f"{R}_scanmatch_lost", "or", [channels[(0, "lidar")], self.software(rtype, i, "scanmatch")])
        if rtype == "arm":
            absolute = None
        elif self.p["modes"]:
            absolute = m.gate(f"{R}_absolute_lost", "or",
                              [m.gate(f"{R}_abs_outdoor", "and", ["mode_outdoor", gnss]),
                               m.gate(f"{R}_abs_indoor", "and", ["!mode_outdoor", scan])])
        else:
            absolute = gnss if rtype in ("uav", "rover") else scan
        parts = [compute, self.software(rtype, i, "localisation")]
        if absolute:
            parts.append(m.gate(f"{R}_position_lost", "and", [odo, absolute]))
        else:
            parts.append(odo)
        localisation = m.gate(f"{R}_localisation_lost", "or", parts)
        planning = m.gate(f"{R}_planning_lost", "or", [compute, self.software(rtype, i, "planner"),
                                                       self.map_server])
        # comms ----------------------------------------------------------------------
        wifi = m.gate(f"{R}_wifi_lost", "or", [self.component(f"{R}_wifi_radio", "radio"),
                                               self.component(f"{R}_wifi_ant", "antenna"), Z["wifi"], lv])
        paths = [wifi]
        if red >= 2:
            paths.append(m.gate(f"{R}_lte_lost", "or", [self.component(f"{R}_lte_modem", "radio"),
                                                        self.cell_gw, lv]))
        comms = m.gate(f"{R}_comms_lost", "or", [m.gate(f"{R}_links_lost", "and", paths), compute])
        energy = m.gate(f"{R}_energy_lost", "and", [Z["charging"], self.component(f"{R}_dock", "contactor")])
        lost = m.gate(f"{R}_lost", "or", [perception, localisation, planning, act, lv, hv, comms, energy])
        # safety -----------------------------------------------------------------------
        plc = Z["plc"] if self.chance(self.p["sharing"]) else self.pfd(f"{R}_safety_plc", "safety_plc")
        prot = m.gate(f"{R}_protection_fails", "or", [self.pfd(f"{R}_estop", "estop"),
                                                      self.pfd(f"{R}_safety_scanner", "safety_scanner"), plc])
        hazard = m.gate(f"{R}_hazard", "and", [self.pfd(f"{R}_hazard_demand", "hazard_demand"), prot])
        self.owner = None
        return lost, hazard

    # ---------------------------------------------------------- fleet
    def build(self):
        r, p = self.r, self.p
        self.site()
        target = p["size"]
        robots, hazards = [], []
        sharing = p["sharing"]
        zone_size = max(2, round(2 + sharing * 18))
        # cohort count per type: estimated fleet size is not known up front, so cohorts are assigned lazily:
        # a new cohort starts every `cohort_size` robots of a type
        cohort_size = max(1, round(sharing * 40))
        counts = {}
        i = 0
        while i == 0 or len(self.m.bes) < target:
            rtype = r.choice(self.types)
            counts[rtype] = counts.get(rtype, 0) + 1
            self.cur_robot, self.lot_size = counts[rtype] - 1, cohort_size
            lost, hz = self.robot(i, rtype, i // zone_size)
            robots.append(lost)
            hazards.append(hz)
            i += 1
        self.calibrate(counts)
        n = len(robots)
        need = max(1, math.ceil(p["mission_frac"] * n))
        fleet = robots[0] if n == 1 else self.m.gate("fleet_robots_lost", "atleast", robots, k=n - need + 1)
        mission = self.m.gate("mission_lost", "or", [self.fleet_mgr, fleet])
        hazard = self.m.gate("any_hazard", "or", hazards)
        self.m.gate("top", "or", [mission, hazard])
        self.info = {"robots": n, "need": need, "zones": len(self.zones), "zone_size": zone_size,
                     "types": {t: counts[t] for t in sorted(counts)}, "mttf_h": self.mttf}
        return self.m

    def calibrate(self, counts):
        """Scale each robot type's own component rates so that their sum per robot is 1/MTTF_target
        (target drawn once per type from CALIBRATION). Site, zone and cohort software events are not scaled."""
        sums = {}
        for b in self.m.bes.values():
            if b["owner"] and b["lam"]:
                sums[b["owner"]] = sums.get(b["owner"], 0) + b["lam"]
        self.mttf = {}
        for rtype in sorted(sums):
            mttf = log_uniform(self.r, *CALIBRATION[rtype])
            f = (1.0 / mttf) / (sums[rtype] / counts[rtype])
            self.mttf[rtype] = round(mttf, 1)
            for b in self.m.bes.values():
                if b["owner"] == rtype and b["lam"]:
                    b["lam"] *= f


# ------------------------------------------------------------------ writers
def probability(b, T):
    return b["q"] if b["lam"] is None else -math.expm1(-b["lam"] * T)


def ordered_gates(m, top="top"):
    """Gates in depth-first order from the top (top first); all gates are reachable by construction."""
    seen, out, stack = set(), [], [top]
    while stack:
        g = stack.pop()
        if g in seen:
            continue
        seen.add(g)
        out.append(g)
        for c in reversed(m.gates[g][2]):
            c = c.lstrip("!")
            if c in m.gates and c not in seen:
                stack.append(c)
    return out


def safe_name(name):
    """Open-PSA names: no '.', no '--' (SCRAM's schema rejects them)."""
    out = "".join(c if c.isalnum() or c in "_-" else "_" for c in name)
    while "--" in out:
        out = out.replace("--", "-")
    return out


def open_out(path):
    if path.endswith(".gz"):
        import gzip
        return gzip.GzipFile(path, "wb", mtime=0)  # deterministic bytes
    return open(path, "wb")


def write_opsa(m, path, name, T, quantify="probability", comment=""):
    def ref(c):
        neg = c.startswith("!")
        c = c.lstrip("!")
        t = "gate" if c in m.gates else "house-event" if c in m.house else "basic-event"
        s = f'<{t} name="{c}"/>'
        return f"<not>{s}</not>" if neg else s
    lines = ['<?xml version="1.0" encoding="UTF-8"?>']
    if comment:
        lines.append(f"<!-- {comment} -->")
    lines += ["<opsa-mef>", f'<define-fault-tree name="{safe_name(name)}">']
    for g in ordered_gates(m):
        op, k, kids = m.gates[g]
        head = f'<atleast min="{k}">' if op == "atleast" else f"<{op}>"
        lines.append(f'<define-gate name="{g}">{head}{"".join(ref(c) for c in kids)}</{op}></define-gate>')
    lines += ["</define-fault-tree>", "<model-data>"]
    for b, d in m.bes.items():
        if quantify == "rate" and d["lam"] is not None:
            v = (f'<exponential><float value="{d["lam"]:.4g}"/><system-mission-time/></exponential>')
        else:
            v = f'<float value="{probability(d, T):.6g}"/>'
        lines.append(f'<define-basic-event name="{b}">{v}</define-basic-event>')
    for h, v in m.house.items():
        lines.append(f'<define-house-event name="{h}"><constant value="{"true" if v else "false"}"/>'
                     "</define-house-event>")
    lines += ["</model-data>", "</opsa-mef>"]
    with open_out(path) as f:
        f.write(("\n".join(lines) + "\n").encode())


def write_json(m, path, name, T, quantify="probability", description=""):
    def ref(c):
        return {"not": c[1:]} if c.startswith("!") else c
    gates = {}
    for g in ordered_gates(m):
        op, k, kids = m.gates[g]
        gates[g] = {"atleast": k, "of": [ref(c) for c in kids]} if op == "atleast" else {op: [ref(c) for c in kids]}
    bes = {}
    for b, d in m.bes.items():
        if quantify == "rate" and d["lam"] is not None:
            bes[b] = {"rate": float(f"{d['lam']:.4g}")}
        else:
            bes[b] = {"probability": float(f"{probability(d, T):.6g}")}
    doc = {"format": "risk-mef", "version": "1.0", "name": name, "description": description,
           "units": {"time": "h"}, "missionTime": T, "top": "top", "basicEvents": bes,
           "houseEvents": dict(m.house), "gates": gates}
    with open(path, "w") as f:
        json.dump(doc, f, indent=0)
        f.write("\n")


def coherent(m):
    return not m.house and not any(c.startswith("!") for g in m.gates.values() for c in g[2])


def write_dft(m, path, T):
    """Static Galileo (Storm-dft / Coyan): only for coherent models without house events."""
    assert coherent(m)
    lines = ['toplevel "top";']
    for g in ordered_gates(m):
        op, k, kids = m.gates[g]
        o = f"{k}of{len(kids)}" if op == "atleast" else op
        lines.append(f'"{g}" {o} ' + " ".join(f'"{c}"' for c in kids) + ";")
    for b, d in m.bes.items():
        lines.append(f'"{b}" prob={probability(d, T):.6g};')
    with open_out(path) as f:
        f.write(("\n".join(lines) + "\n").encode())


# ------------------------------------------------------------------ stats
def stats(m):
    parents = {}
    for g, (op, k, kids) in m.gates.items():
        for c in kids:
            c = c.lstrip("!")
            parents[c] = parents.get(c, 0) + 1
    ops = {}
    for op, k, kids in m.gates.values():
        ops[op] = ops.get(op, 0) + 1
    shared_be = sum(1 for b in m.bes if parents.get(b, 0) > 1)
    shared_be_refs = sum(parents.get(b, 0) for b in m.bes if parents.get(b, 0) > 1)
    shared_g = sum(1 for g in m.gates if parents.get(g, 0) > 1)
    # depth (longest path from top)
    depth = {}
    for g in reversed(ordered_gates(m)):
        depth[g] = 1 + max([depth.get(c.lstrip("!"), 0) for c in m.gates[g][2]])
    nots = sum(1 for g in m.gates.values() for c in g[2] if c.startswith("!"))
    return {"basic_events": len(m.bes), "gates": len(m.gates), "house_events": len(m.house), "ops": ops,
            "not_inputs": nots, "multi_parent_be": shared_be, "multi_parent_gates": shared_g,
            "multi_parent_ratio": round((shared_be + shared_g) / max(1, len(m.bes) + len(m.gates)), 4),
            "shared_be_ref_share": round(shared_be_refs / max(1, sum(parents.get(b, 0) for b in m.bes)), 4),
            "depth": depth["top"], "coherent": coherent(m)}


def generate(**kw):
    g = Gen(**kw)
    return g, g.build()


# ------------------------------------------------------------------ suite
CLASSES = {"S": (50, 300), "M": (300, 3000), "L": (3000, 15000), "XL": (15000, 50000)}
SHARING = {"low": 0.05, "mid": 0.25, "high": 0.5}
PER_CELL = 5


def suite_specs(per_cell=PER_CELL, mission_time=24.0, spec_seed=20261106):
    """The parameter sets of the reference suite (deterministic; spec_seed 20261106 = the reference suite,
    another value gives another draw of the same distribution, e.g. the fresh trees of bench/gen/fresh.py)."""
    rs = random.Random(spec_seed)
    specs = []
    for cls, (lo, hi) in CLASSES.items():
        for lvl, sh in SHARING.items():
            for j in range(per_cell):
                kw = dict(seed=rs.randrange(1 << 30), size=int(round(log_uniform(rs, lo, hi))), sharing=sh,
                          voting=round(rs.uniform(0.2, 0.9), 2),
                          depth=rs.choice({"S": [1, 1, 2], "M": [1, 2, 2, 3]}.get(cls, [2, 3])),
                          redundancy=rs.choice([1, 1, 2] if cls == "S" else [1, 2, 2, 3]),
                          types=sorted(rs.sample(ROBOT_TYPES, rs.randint(1, 3))), mission_time=mission_time,
                          mission_frac=1.0 if rs.random() < 0.3 else round(rs.uniform(0.6, 0.95), 2),
                          modes=False, noncoherent=False)
                u = rs.random()
                if u < 0.2:
                    kw["modes"] = True
                elif u < 0.35:
                    kw["noncoherent"] = True
                    kw["redundancy"] = max(2, kw["redundancy"])
                specs.append((f"robo_{cls}_{lvl}_{j}", cls, lvl, kw))
    return specs


def suite(out, per_cell=PER_CELL, mission_time=24.0):
    """Write the suite as gzipped Open-PSA XML (bit-reproducible) plus manifest.json. Galileo versions of the
    coherent models are made by bench/gen/opsa2dft.py when a harness needs them."""
    import hashlib
    os.makedirs(out, exist_ok=True)
    manifest = {"generator": "bench/gen/robotics.py suite", "mission_time_h": mission_time,
                "quantification": "q = 1 - exp(-lambda * mission_time) as <float>; PFD events as given",
                "classes_target_basic_events": CLASSES, "sharing_levels": SHARING, "models": []}
    for name, cls, lvl, kw in suite_specs(per_cell, mission_time):
        g, m = generate(**kw)
        st = stats(m)
        desc = f"generated by bench/gen/robotics.py {json.dumps(kw, sort_keys=True)}"
        path = os.path.join(out, name + ".xml.gz")
        write_opsa(m, path, name, mission_time, comment=desc)
        import gzip
        raw = gzip.open(path).read()
        manifest["models"].append({"name": name, "file": name + ".xml.gz", "class": cls, "sharing_level": lvl,
                                   "params": kw, "fleet": g.info, "stats": st, "xml_bytes": len(raw),
                                   "xml_sha256": hashlib.sha256(raw).hexdigest(), "top": "top"})
        print(f"{name}: {st['basic_events']} BE, {st['gates']} gates, robots {g.info['robots']}, "
              f"shared BE refs {st['shared_be_ref_share']}", flush=True)
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
        f.write("\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("gen", help="generate one model")
    a.add_argument("--size", type=int, default=500, help="target number of basic events (>= one robot)")
    a.add_argument("--sharing", type=float, default=0.2, help="0..1: software cohorts, pooled parts, zone size")
    a.add_argument("--voting", type=float, default=0.5, help="0..1: share of redundant groups as k/n gates")
    a.add_argument("--depth", type=int, default=2, choices=[1, 2, 3], help="component detail levels")
    a.add_argument("--redundancy", type=int, default=2, choices=[1, 2, 3])
    a.add_argument("--types", default="", help=f"comma list of {','.join(ROBOT_TYPES)} (default: all)")
    a.add_argument("--mission-time", type=float, default=24.0, help="hours (probabilities q = 1-exp(-lambda T))")
    a.add_argument("--mission-frac", type=float, default=0.8, help="fraction of robots the mission needs")
    a.add_argument("--modes", action="store_true", help="house event outdoor/indoor (with NOT)")
    a.add_argument("--noncoherent", action="store_true", help="spurious fail-over pattern (NOT of a gate)")
    a.add_argument("--no-ccf", action="store_true", help="no beta-factor CCF events")
    a.add_argument("--quantify", default="probability", choices=["probability", "rate"])
    a.add_argument("--seed", type=int, default=1)
    a.add_argument("-o", "--output", required=True, help="Open-PSA MEF XML")
    a.add_argument("--json", help="also write Risk-MEF JSON")
    a.add_argument("--dft", help="also write static Galileo (coherent models only)")
    s = sub.add_parser("suite", help="generate the reference suite")
    s.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "robotics_suite"))
    s.add_argument("--per-cell", type=int, default=PER_CELL)
    args = ap.parse_args()
    if args.cmd == "suite":
        suite(args.out, args.per_cell)
        return
    kw = dict(seed=args.seed, size=args.size, sharing=args.sharing, voting=args.voting, depth=args.depth,
              redundancy=args.redundancy, types=args.types.split(",") if args.types else None,
              mission_time=args.mission_time, mission_frac=args.mission_frac, modes=args.modes,
              noncoherent=args.noncoherent, ccf=not args.no_ccf)
    g, m = generate(**kw)
    name = os.path.splitext(os.path.basename(args.output))[0]
    desc = f"generated by bench/gen/robotics.py {json.dumps(kw, sort_keys=True)}"
    write_opsa(m, args.output, name, args.mission_time, args.quantify, comment=desc)
    if args.json:
        write_json(m, args.json, name, args.mission_time, args.quantify, description=desc)
    if args.dft:
        if not coherent(m):
            raise SystemExit("--dft: model has house events or NOT gates (Galileo has no equivalent)")
        write_dft(m, args.dft, args.mission_time)
    print(json.dumps({"fleet": g.info, "stats": stats(m)}))


if __name__ == "__main__":
    main()
