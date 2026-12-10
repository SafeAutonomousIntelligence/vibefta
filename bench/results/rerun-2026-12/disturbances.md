# Rerun on the server: disturbances seen by the routine checks

One line per event: time window (CET), what, decision. Records overlapping a disturbance were rerun after the run (`rerun-main/`).

- 2026-12-02 23:01:24 (one 30-s sample): GPU 1 at 2 %, no user logged in, no foreign CPU process (load 8.01). Not a CPU disturbance; no rerun needed. Checked 2026-12-03 09:23.
- 2026-12-03 02:51:20 (one 30-s sample, window 02:50:50–02:51:50): root process unattended-upgrades at 100 % of one core (system auto-update; seen in the final run too). Real CPU disturbance: rerun every record whose job overlapped this window. Checked 2026-12-03 12:43.
- 2026-12-03 23:13:34 (one 30-s sample): GPU 1 at 2 %, no user, no foreign CPU process. Not a CPU disturbance; no rerun needed. Checked 2026-12-04 09:58.
- 2026-12-04 06:53:44 (one 30-s sample, window 06:53:14–06:54:14): root unattended-upgrades at 31.5 % of one core. CPU disturbance: rerun overlapping records. Checked 2026-12-04 09:58.
- 2026-12-04 08:26:11 (one 30-s sample, window 08:25:41–08:26:41): root unattended-upgrades at 100 % of one core. CPU disturbance: rerun overlapping records. Checked 2026-12-04 09:58.
- 2026-12-04 14:35:46 (one load sample): GPU utilisation 1 %, no foreign user or busy CPU process; back to 0 % by 14:43. Same as the earlier GPU blips; no rerun.
- 2026-12-05 06:53:24 (one 30-s sample, window 06:52:54–06:53:54): root unattended-upgrades at 100 % of one core. CPU disturbance: rerun overlapping records. Checked 2026-12-05 09:34.
- 2026-12-06 06:03:15 (one 30-s sample, window 06:02:45–06:03:45): root unattended-upgrades at 100 % of one core. CPU disturbance: rerun overlapping records. Checked 2026-12-06 11:47.
- 2026-12-06 17:06:28–17:16:24 (part check, 16 samples): GPU utilisation 1–2 %, no user, no foreign CPU process, load 4.1–4.3 as usual. Not a CPU disturbance; no rerun. Checked 2026-12-06 18:43.
