#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
sha256sum -c SHA256SUMS
tmp=$(mktemp -d)
trap 'if [[ -d "$tmp" ]]; then stat "$tmp" >/dev/null && rm -r -- "$tmp"; fi' EXIT
unzip -q acceptance.zip -d "$tmp"
unzip -q transfer.zip -d "$tmp"
cp paired.py paired.zip "$tmp/"
cd "$tmp"
(cd acceptance && sha256sum --quiet -c SHA256SUMS && python3 -B recount.py && python3 -B admission.py)
python3 -B paired.py
(cd transfer && bash transfer_check.sh && python3 -B verify_observations.py)
