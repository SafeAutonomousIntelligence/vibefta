#!/bin/bash
# Waits until the splitting check (~/fta-splitcheck) has ended -- "queue end" in its runq.log, no runq.py process,
# no sc-* container -- and then starts the Coyan variants run (bench/server/coyanvar.sh) on the quiet machine.
# Start detached in ~/fta-coyanvar:
#   setsid nohup bash bench/server/coyanvar_after_split.sh > bench/results/coyanvar-srv/after_split.log 2>&1 < /dev/null &
cd "$(dirname "$0")/../.."
SPLIT=${SPLIT:-$HOME/fta-splitcheck}
echo "$(date '+%F %T') waiting for the splitting check to end (pid $$)"
while true; do
  if grep -q "queue end" "$SPLIT/runq.log" 2>/dev/null && ! pgrep -u "$(id -u)" -f "python3 runq.py" > /dev/null \
     && ! docker ps --format '{{.Names}}' | grep -q '^sc-'; then
    break
  fi
  sleep 60
done
echo "$(date '+%F %T') splitting check ended; waiting 120 s for the machine to settle"
sleep 120
echo "$(date '+%F %T') starting coyanvar.sh"
bash bench/server/coyanvar.sh >> bench/results/coyanvar-srv/coyanvar.log 2>&1
echo "$(date '+%F %T') coyanvar.sh ended rc=$?"
