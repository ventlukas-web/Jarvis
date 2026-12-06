"""Live-Systemwerte für den Command-Center-HUD: CPU, RAM, GPU, Netzwerk."""
from __future__ import annotations
import shutil
import subprocess
import time

_last_net = None
_last_t = None
_nvidia = shutil.which("nvidia-smi")


def _gpu() -> dict:
    if not _nvidia:
        return {}
    try:
        out = subprocess.run(
            [_nvidia, "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=2).stdout.strip().splitlines()
        if not out:
            return {}
        util, used, total, temp = [x.strip() for x in out[0].split(",")]
        return {"gpu": float(util), "gpu_mem_used": float(used), "gpu_mem_total": float(total), "gpu_temp": float(temp)}
    except Exception:
        return {}


def sample() -> dict:
    global _last_net, _last_t
    import psutil
    vm = psutil.virtual_memory()
    data = {
        "cpu": psutil.cpu_percent(interval=None),
        "ram": vm.percent,
        "ram_used": round(vm.used / 1e9, 1),
        "ram_total": round(vm.total / 1e9, 1),
    }
    try:
        b = psutil.sensors_battery()
        if b:
            data["battery"] = round(b.percent)
            data["charging"] = bool(b.power_plugged)
    except Exception:
        pass
    # Netzwerk: MB/s seit letztem Aufruf
    now = time.time()
    net = psutil.net_io_counters()
    if _last_net is not None and _last_t is not None and now > _last_t:
        dt = now - _last_t
        data["net_down"] = round(max(0, (net.bytes_recv - _last_net.bytes_recv)) / dt / 1e6, 2)
        data["net_up"] = round(max(0, (net.bytes_sent - _last_net.bytes_sent)) / dt / 1e6, 2)
    _last_net, _last_t = net, now
    data.update(_gpu())
    return data
