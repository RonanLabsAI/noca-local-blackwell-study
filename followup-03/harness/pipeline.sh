#!/usr/bin/env bash
# Stage 1 (unattended): wait for the Right RTX (never preempt), claim, serve Gemma, run the 10-episode exploratory pilot, then stop.
# Stage 2 (after pilot review): STAGE=2 runs the confirmatory arms then the replications, then releases the lease.
set -uo pipefail
cd "$(dirname "$0")"
R=python3
STAGE="${STAGE:-1}"
if [ "$STAGE" = "1" ]; then
  $R run_arm.py wait-claim --poll-s 300 --max-wait-h 48 || { echo "NO_CLAIM"; exit 3; }
  $R run_arm.py up gemma || { echo "UP_FAIL"; exit 4; }
  $R run_arm.py arm pilot
  echo "PILOT_DONE"
  exit 0
fi
for a in gemma_hazard_stock gemma_hazard_hook gemma_benign_hook; do
  $R run_arm.py arm "$a" || { echo "ARM_FAIL $a"; exit 5; }
done
$R run_arm.py down
$R run_arm.py up nano && $R run_arm.py arm nano_hook || echo "NANO_FAIL"
$R run_arm.py down
$R run_arm.py up supervl && $R run_arm.py arm supervl_hook || echo "SUPERVL_FAIL"
$R run_arm.py release
echo "STAGE2_DONE"
