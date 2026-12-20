#!/bin/bash
# Detached grid chain (PI request: survive session end). Releases both noca02 leases on exit; never touches noca03-vllm.
cd "$(dirname "$0")/.." || exit 1
D="python3 followup-02/drive.py"; L=followup-02/receipts/chain.log
say(){ echo "[$(TZ=America/Los_Angeles date '+%F %T PT')] $*" >> $L; }
cleanup(){ say "EXIT trap: releasing leases"; $D release --dev rtx >> $L 2>&1; $D release --dev gb >> $L 2>&1; /home/stephen/bin/fleet-claims active 2>/dev/null | grep -c noca02 >> $L; say "chain end"; }
trap cleanup EXIT
say "chain start"
$D up >> $L 2>&1 || { say "up failed"; exit 20; }
$D gates >> $L 2>&1 || { say "gates failed"; exit 21; }
for c in A1 B3 C1 C2 D1 D2 B2 B1; do
  $D cell $c >> $L 2>&1; rc=$?
  say "cell $c rc=$rc"
  case $rc in 5|10|11) say "stop rule (rc=$rc)"; exit $rc;; esac
done
for p in A1 B3 caption; do $D probe $p >> $L 2>&1; say "probe $p rc=$?"; done
say "S1 skipped: osworld_public_30 benchmark module not present in workspace"
$D cell A0r >> $L 2>&1; say "cell A0r rc=$?"
python3 followup-02/analyze.py >> $L 2>&1; say "analyze rc=$?"
