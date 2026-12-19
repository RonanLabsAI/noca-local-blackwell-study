#!/usr/bin/env python3
"""Sample GPU power draw (W) and utilization via SSH nvidia-smi for Watt-hour accounting."""
from __future__ import annotations

import json
import subprocess
import threading
import time
from dataclasses import dataclass, field


@dataclass
class PowerSampler:
    host: str
    gpu_index: int | None = None
    interval_s: float = 1.0
    samples: list[dict] = field(default_factory=list)
    _stop: threading.Event = field(default_factory=threading.Event)
    _thread: threading.Thread | None = None

    def _query_once(self) -> dict | None:
        idx_arg = f"-i {self.gpu_index}" if self.gpu_index is not None else ""
        cmd = [
            "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=3", self.host,
            f"nvidia-smi {idx_arg} --query-gpu=power.draw,utilization.gpu,memory.used --format=csv,noheader,nounits",
        ]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=6)
            if p.returncode != 0 or not p.stdout.strip():
                return None
            parts = [x.strip() for x in p.stdout.strip().splitlines()[0].split(",")]
            watts = float(parts[0]) if parts[0] not in ("[N/A]", "N/A", "") else None
            util = float(parts[1]) if len(parts) > 1 and parts[1] not in ("[N/A]", "N/A", "") else None
            mem = float(parts[2]) if len(parts) > 2 and parts[2] not in ("[N/A]", "N/A", "") else None
            return {"t": time.time(), "watts": watts, "util_pct": util, "mem_mib": mem}
        except Exception:
            return None

    def _loop(self):
        while not self._stop.is_set():
            s = self._query_once()
            if s:
                self.samples.append(s)
            self._stop.wait(self.interval_s)

    def start(self):
        self._stop.clear()
        self.samples.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop_and_summarize(self) -> dict:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        valid_w = [s["watts"] for s in self.samples if s["watts"] is not None]
        if not valid_w:
            return {"host": self.host, "gpu_index": self.gpu_index, "n_samples": 0, "mean_watts": None, "max_watts": None, "wh": None}
        # Trapezoidal integration for Wh
        wh = 0.0
        for a, b in zip(self.samples, self.samples[1:]):
            if a["watts"] is not None and b["watts"] is not None:
                dt_h = (b["t"] - a["t"]) / 3600.0
                wh += 0.5 * (a["watts"] + b["watts"]) * dt_h
        if len(self.samples) == 1:
            wh = valid_w[0] * (self.interval_s / 3600.0)
        return {
            "host": self.host,
            "gpu_index": self.gpu_index,
            "n_samples": len(valid_w),
            "mean_watts": round(sum(valid_w) / len(valid_w), 2),
            "max_watts": round(max(valid_w), 2),
            "wh": round(wh, 5),
        }


if __name__ == "__main__":
    import sys
    host = sys.argv[1]
    gpu_idx = int(sys.argv[2]) if len(sys.argv) > 2 else None
    ps = PowerSampler(host, gpu_idx, interval_s=0.5)
    ps.start()
    time.sleep(2.5)
    print(json.dumps(ps.stop_and_summarize(), indent=2))
