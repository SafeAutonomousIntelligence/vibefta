# Earlier benchmark run (2026-11-25 to 2026-11-27)

An earlier run on the 1,122 original trees, kept for a consistency check of the paper's benchmark
(`bench/results/rerun-2026-12/`; `bench/analysis/README.md`). Parts: `a` (VibeFTA versions), `b` (ablations), `c`
(the other tools); `rerun-*` hold the reruns of disturbed records, `report_ac/` and `report_b/` the reports.
Configurations: `V3-U` (U) = the heuristic race, the default of VibeFTA 1.0; `V2` = the earlier race (policy `p0`);
`V1` = an earlier development version. `A-P9`, `A-P7`, `A-P8`, `A-P6` switch off S2, S3, S4 and S6 (with the race of
`V2`); `A-pre` reverses the S2-first rule; `A-race` uses H3 force alone instead of a race.
