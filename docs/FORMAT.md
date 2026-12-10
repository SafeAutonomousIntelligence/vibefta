# Risk-MEF JSON — model format v1.0

*Open-PSA MEF concepts written as plain, human-readable JSON. It is not a new standard: it is the
MEF vocabulary in a JSON syntax. Principle: **simple but working**. The format is optimised
for people. Engine speed is the backend's concern, and a binary exchange format can be added later
if it is ever needed.*

Files are plain `*.json`. Layout is **never** stored; the editor always lays out automatically.

---

## 1. Example

```json
{
  "format": "risk-mef",
  "version": "1.0",
  "name": "Mobile robot",
  "description": "Loss of mission for a small mobile robot",
  "units": {"time": "h"},
  "missionTime": 1000,
  "top": "robot_fails",

  "parameters": {
    "lambda_motor":  5e-6,
    "lambda_sensor": {"value": 2e-5, "unit": "1/h", "uncertainty": "lognormal(mean=2e-5, ef=3)",
                      "source": "NPRD-2016, table 3-12"},
    "beta_sensor":   0.05
  },

  "basicEvents": {
    "motor_left":  {"label": "Left wheel motor fails", "rate": "lambda_motor"},
    "motor_right": {"label": "Right wheel motor fails", "rate": "lambda_motor"},
    "battery":     {"rate": 1e-5, "repairRate": 0.1},
    "software":    {"probability": 1e-4},
    "sensor_1": {}, "sensor_2": {}, "sensor_3": {}
  },

  "houseEvents": {
    "maintenance_mode": false
  },

  "gates": {
    "robot_fails":  {"label": "Robot loses mission",
                     "or": ["drive_fails", "sensing_lost", "software", "power_lost"]},
    "drive_fails":  {"or": ["motor_left", "motor_right"]},
    "sensing_lost": {"atleast": 2, "of": ["sensor_1", "sensor_2", "sensor_3"]},
    "power_lost":   {"and": ["battery", {"not": "maintenance_mode"}]}
  },

  "ccfGroups": {
    "sensors_ccf": {"model": "beta-factor",
                    "members": ["sensor_1", "sensor_2", "sensor_3"],
                    "rate": "lambda_sensor", "beta": "beta_sensor"}
  }
}
```

---

## 2. Top level

| Key | Required | Meaning |
|---|---|---|
| `format`, `version` | yes | `"risk-mef"`, `"1.0"` |
| `name`, `description` | no | free text |
| `units` | no | `{"time": "h"}` (default `h`). Rates are per time unit. |
| `missionTime` | no | default 1 time unit; the time used for point results |
| `top` | no | gate id, or list of gate ids. Default: gates that no other gate uses. |
| `parameters` | no | named numbers or expressions |
| `basicEvents` | no | primary failures |
| `houseEvents` | no | constants: `true` or `false` (or `{"label": "...", "state": true}`) |
| `gates` | yes | the fault tree logic (one flat map; any gate may use any other gate, which covers transfers) |
| `ccfGroups` | no | common cause failure groups |
| `$schema` | no | accepted and ignored (for editors that validate JSON against a schema) |

**Later sections** (event trees, dynamic gates, …) will be added as new
top-level keys when they are implemented. A reader refuses a file containing a top-level key it does
not know, with a clear error; it never silently ignores it.

**Names** (ids) may contain letters, digits, `_`, `-` and `.`. They are case-sensitive and must be
unique across parameters, events, gates and groups. Duplicate keys in a JSON object are an error.

---

## 3. Basic events

At most one way of quantification per event:

| Fields | Meaning | Unavailability q(t) |
|---|---|---|
| `"probability": E` | fixed or time-dependent probability (E may use `t`) | E |
| `"rate": E` | exponential lifetime, non-repairable | 1 − e^(−λt) |
| `"rate": E, "repairRate": E` | exponential, repairable | λ/(λ+μ)·(1 − e^(−(λ+μ)t)) |
| *(nothing)* | unquantified: allowed for cut-set listing, or as a CCF member | — |

- Optional fields: `label`, `description`, `source`, and `dormancy` (a factor kept for Galileo models with
  spare gates; static analysis ignores it).
- Other lifetime models use `probability` with a function from §6, e.g. `"probability": "weibull(scale=2e4, shape=1.5)"` or `"probability": "periodic_test(rate=1e-6, interval=8760)"`.
- A shorthand is allowed: a basic event given as a bare number means a probability: `"software": 1e-4`.

---

## 4. Gates

One operator key per gate. Inputs are names, or nested gates written inline.

| Gate | JSON |
|---|---|
| OR | `{"or": [a, b, …]}` |
| AND | `{"and": [a, b, …]}` |
| k-out-of-n | `{"atleast": k, "of": [a, b, …]}` |
| NOT | `{"not": a}` |
| XOR | `{"xor": [a, b]}` |
| NAND / NOR | `{"nand": [...]}`, `{"nor": [...]}` |
| IFF (equivalence) | `{"iff": [a, b]}` |

- Optional field: `label`.
- **Nested inline gates** are allowed: `{"and": ["battery", {"not": "maintenance_mode"}]}`. Open-PSA's anonymous formulas map to them.
- **Reserved for later** (dynamic fault trees): `pand`, `spare`, `fdep`, `seq`. Today they are refused with a clear message.

---

## 5. CCF groups

```json
"pumps_ccf": {"model": "alpha-factor", "members": ["pump_a", "pump_b", "pump_c"],
              "rate": "lambda_pump", "alpha": [0.95, 0.04, 0.01]}
```

| Model | Factor fields |
|---|---|
| `beta-factor` | `beta` |
| `MGL` | `factors: [β, γ, δ, …]` (levels 2..n) |
| `alpha-factor` | `alpha: [α1, …, αn]` (non-staggered testing; `"testing": "staggered"` optional) |
| `phi-factor` | `phi: [φ1, …, φn]` (must sum to 1) |

Factor lists may stop below the group size. The missing higher levels are zero, as in Open-PSA and
SCRAM. For example, MGL with only β, γ means that no event fails more than three members.

**Quantity.** Set either `rate` (exponential; time dependence by **rate scaling**,
q_k(t) = 1 − e^(−f_k·λ·t)) or `probability` (Open-PSA-style probability scaling).

**Members.** Members are ordinary basic events without their own quantification.

**Generated events.** The engine creates the CCF events and names them
`<group>/<member>` (independent part) and `<group>/<m1>+<m2>+…` (common cause part).
These names appear in cut sets and importance tables. Importance tables also list each member
itself, measured by conditioning on "member failed" (any of its events): `p` = P(member failed),
RAW = P(S | member failed)/P, FV = 1 − P(S | member working)/P.

---

## 6. Expressions

An expression `E` is a JSON number or a string formula:

- **Literals and names:** numbers (`5e-6`); parameter names; `t` = time (the mission time for point results, each point for curves).
- **Operators:** `+ - * / ^` and parentheses.
- **Functions:**
  - `exp`, `log`, `log10`, `sqrt`, `abs`, `min`, `max`;
  - `exponential(rate, t)`;
  - `weibull(scale=, shape=, t0=0)`;
  - `glm(gamma=, rate=, repair=)`;
  - `periodic_test(rate=, interval=, first=interval)`.
- **Distributions** (for uncertainty; their point value is the mean):
  - `lognormal(mean=, ef=)` or `lognormal(median=, ef=)`;
  - `normal(mean=, sd=)`, `uniform(min=, max=)`, `gamma(k=, theta=)`, `beta(a=, b=)`.
- **Parameters:**
  - a number or a string: `"lambda_motor": 5e-6`;
  - or an object: `{"value": …, "unit": …, "uncertainty": …, "source": …, "label": …}`.
- **Names containing `-` or `.`** are written in backticks inside formulas: `` `pump-a.rate` * 2 ``.

---

## 7. Import and export

| Format | Import | Export |
|---|---|---|
| Open-PSA MEF XML | fault trees, basic/house events, parameters, CCF groups, expressions | yes |
| Galileo (`.dft`) | static gates, `lambda`, `prob`; dynamic gates are recognised and refused | no |

`vibefta convert` writes Open-PSA XML for an output file ending in `.xml` and JSON otherwise. Anything that
cannot be represented is reported, never silently dropped.

---

## 8. Results file (written by the engine)

`vibefta analyze` writes a JSON report (or text with `--format text`). An abbreviated example, from
`vibefta analyze web/public/examples/robot.json --task probability,mcs,importance --top-k 2` (the model of
§1):

```json
{
  "tool": "VibeFTA 1.0.0",
  "model": "Mobile robot",
  "missionTime": 1000,
  "coherent": true,
  "results": [
    {"top": "robot_fails", "probability": {"value": 0.012175142788827751, "complement": 0.9878248572111722, "method": "exact"},
     "cutSets": {"count": "8", "rareEvent": 0.01223718099902283, "zbddNodes": 11, "byOrder": [0, 5, 3], "top": [
        {"p": 0.004987520807317687, "events": ["motor_right"]},
        {"p": 0.004987520807317687, "events": ["motor_left"]}]},
     "importance": {
       "motor_left": {"p": 0.004987520807317687, "birnbaum": 0.9927763499133783, "criticality": 0.40668867610731485, "fv": 0.40668867610731485, "dif": 0.4096478286804468, "raw": 82.13456033695374, "rrw": 1.685455779672384, "P1": 1.0000000000000002, "P0": 0.007223650086621872},
       "...": {}}}
  ],
  "stats": {"pdagGatesInput": 6, "pdagGates": 2, "pdagVars": 8, "modules": 1, "bddPeakNodes": 17, "circuitNodes": 10, "...": 0},
  "timingMs": {"instance": 0.015, "compile": 0.313, "evaluate": 0.007, "preprocess": 0.107, "bdd": 0.203, "...": 0},
  "diagnostics": []
}
```

- `results` has one entry per top event. `probability.method` is always `exact`; `complement` is 1 − P,
  computed without subtraction. If a tree does not fit into the node budget, the entry has `error` instead of
  `probability`.
- `cutSets` (task `mcs`): `count` as a decimal string (it can exceed 2^53), the rare-event sum, the number of
  cut sets by order (`byOrder[k]` = sets with k events), and the `--top-k` most probable sets.
- `importance` (task `importance`): per basic event, CCF event and CCF member: `p`, Birnbaum, criticality,
  Fussell-Vesely, DIF, RAW, RRW, and P with the event failed (`P1`) or working (`P0`).
- Other tasks add `curve` (`t`, `unavailability`, `frequency`), `pfdavg`, `mttf` and `uncertainty` to a result,
  and `gates` (probability of every named gate) at the top level.
- `stats` and `timingMs` describe the run (graph sizes, BDD sizes, times in ms); `diagnostics` lists problems
  found in the model.
