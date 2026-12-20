#!/usr/bin/env bash
# Poll every 10 min; claim the GB300 only when unleased AND <500 MiB used. Never preempts.
cd /home/stephen/projects/worktrees/noca-02-kv-compaction
while true; do
  used=$(ssh -o BatchMode=yes station-right "nvidia-smi -i GPU-832a1d0d-afa0-df57-97f4-ae0fe6d69d2b --query-gpu=memory.used --format=csv,noheader,nounits" 2>/dev/null | tr -d ' ')
  held=$(/home/stephen/bin/fleet-claims active | python3 -c "
import json,sys
print(sum(1 for l in json.load(sys.stdin) if 'GPU-832a1d0d-afa0-df57-97f4-ae0fe6d69d2b' in (l.get('resource_ids') or [])+(l.get('gpu_uuids') or []) and not l['lease_id'].startswith('noca02-')))")
  echo "$(date -u +%T) gb300 used=${used}MiB other_leases=${held}" >> followup-02/receipts/wait-gb.log
  if [ "$held" = "0" ] && [ -n "$used" ] && [ "$used" -lt 500 ]; then
    python3 followup-02/drive.py claim --dev gb && echo CLAIMED >> followup-02/receipts/wait-gb.log && exit 0
  fi
  sleep 600
done
