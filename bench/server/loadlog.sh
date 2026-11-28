#!/bin/bash
# Machine-load record for timing runs on the shared server.
#   bench/server/loadlog.sh snapshot          one snapshot to stdout (who, uptime, GPUs, top, foreign processes)
#   bench/server/loadlog.sh idle              idle % of all 32 CPUs over a 1-s sample
#   bench/server/loadlog.sh watch OUT [SEC]   one line every SEC s (default 30) until killed:
#       time  load1  logged-in users  GPU util %  foreign busy processes (user:cpu%:command)
# "Foreign busy" = a process of another user with > 20 % CPU over a 1-s top sample. All our containers run
# with --user <our uid>, so their processes count as ours; Docker's own daemons (root) are not counted.
ME=$(id -un)
foreign() {
  LC_ALL=C top -b -n 2 -d 1 -w 512 | awk -v me="$ME" '
    /^top -/ {frame++}
    frame == 2 && $1 ~ /^[0-9]+$/ && $9 + 0 > 20 && $2 != me && $12 !~ /^(dockerd|containerd|containerd-shim.*|runc|docker-proxy|top)$/ \
      {printf "%s:%s:%s ", $2, $9, $12}'
}
gpu() { nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits 2>/dev/null | tr '\n' '/'; }
if [ "$1" = idle ]; then   # idle % of all CPUs over a 1-s sample (top's second frame)
  LC_ALL=C top -b -n 2 -d 1 | awk -F'[ ,]+' '/^%Cpu/ {n++; if (n == 2) for (i = 1; i < NF; i++) if ($(i+1) == "id") print $i}'
  exit 0
fi
if [ "$1" = snapshot ]; then
  date '+%F %T'; who; uptime
  nvidia-smi --query-gpu=index,utilization.gpu,memory.used --format=csv,noheader 2>/dev/null
  top -bn1 -w 512 | head -15
  echo "foreign busy processes: $(foreign)"
  exit 0
fi
OUT=$2; SEC=${3:-30}
while true; do
  printf '%s\t%s\t%s\t%s\t%s\n' "$(date '+%F %T')" "$(cut -d' ' -f1 /proc/loadavg)" \
    "$(who | awk '{print $1}' | sort -u | tr '\n' ',')" "$(gpu)" "$(foreign)" >> "$OUT"
  sleep "$SEC"
done
