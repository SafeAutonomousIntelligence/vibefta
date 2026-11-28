# Risk-MEF JSON — model format v1.0

*Open-PSA MEF concepts written as plain, human-readable JSON. It is not a new standard: it is the
MEF vocabulary in a JSON syntax. Principle: **simple but working** (AK47). The format is optimised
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

**Later sections** (event trees, dynamic gates, Bayesian networks for HCL, …) will be added as new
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

- Optional fields: `label`, `description`, `source`.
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
| Galileo (`.dft`) | static gates, `lambda`, `prob`; dynamic gates are recognised and refused | static subset |

Anything that cannot be represented is reported, never silently dropped.

---

## 8. Results file (written by the engine)

```json
{
  "tool": "fta 0.1.0",
  "model": "robot.json",
  "top": "robot_fails",
  "missionTime": 1000,
  "probability": {"value": 1.23e-3, "method": "exact"},
  "cutSets": {"count": 9, "cutoff": 1e-12, "list": [[["motor_left"], 4.99e-3], ["…"]]},
  "importance": {"motor_left": {"birnbaum": 0.98, "fv": 0.41, "raw": 812, "rrw": 1.7}},
  "warnings": []
}
```

`method` is one of `exact`, `truncated`, `bounded` or `estimated`. Numbers are never mixed between these classes.
