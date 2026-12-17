"""Reading the numbers: CPU, memory, GPU, temperatures, network, disks and battery come straight
from /proc and /sys, plus the small formatters that turn them into text.  Nothing here needs GTK."""
import os
import time

from settings import AMBER, DISKS, HOT, RED, WARN


# ── readers ──────────────────────────────────────────────────────────────────

def read(path, default=""):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


class Sensors:
    def __init__(self):
        self.prev_cpu = self._cpu_times()
        self.prev_net = None
        self.iface = None
        self.hwmon_temp = self._find_temp()
        self.gpu_temp_path = next((f"/sys/class/hwmon/{h}/temp1_input" for h in sorted(os.listdir("/sys/class/hwmon"))
                                   if read(f"/sys/class/hwmon/{h}/name") in ("amdgpu", "nouveau", "i915", "xe")), None)
        self.gpu_busy = next((f"/sys/class/drm/{c}/device/gpu_busy_percent"
                              for c in sorted(os.listdir("/sys/class/drm"))
                              if os.path.exists(f"/sys/class/drm/{c}/device/gpu_busy_percent")), None)
        self.battery = next((f"/sys/class/power_supply/{b}" for b in sorted(os.listdir("/sys/class/power_supply"))
                             if read(f"/sys/class/power_supply/{b}/type") == "Battery"
                             and read(f"/sys/class/power_supply/{b}/scope") != "Device"), None)

    @staticmethod
    def _cpu_times():
        f = read("/proc/stat").split("\n", 1)[0].split()[1:9]
        v = list(map(int, f))
        return sum(v), v[3] + v[4]

    @staticmethod
    def _find_temp():
        for h in sorted(os.listdir("/sys/class/hwmon")):
            if read(f"/sys/class/hwmon/{h}/name") in ("k10temp", "coretemp", "zenpower"):
                return f"/sys/class/hwmon/{h}/temp1_input"
        return "/sys/class/thermal/thermal_zone0/temp"

    def cpu(self):
        total, idle = self._cpu_times()
        pt, pi = self.prev_cpu
        self.prev_cpu = (total, idle)
        dt = total - pt
        return 0.0 if dt <= 0 else 100.0 * (dt - (idle - pi)) / dt

    @staticmethod
    def memory():
        m = {}
        for line in read("/proc/meminfo").splitlines():
            k, v = line.split(":", 1)
            m[k] = int(v.split()[0])
        total, avail = m["MemTotal"], m["MemAvailable"]
        return 100.0 * (total - avail) / total, (total - avail) / 1048576, total / 1048576

    def gpu(self):
        return float(read(self.gpu_busy, "0") or 0) if self.gpu_busy else None

    def gpu_temp(self):
        return int(read(self.gpu_temp_path, "0") or 0) / 1000 if self.gpu_temp_path else None

    def temp(self):
        return int(read(self.hwmon_temp, "0") or 0) / 1000

    def _default_iface(self):
        for line in read("/proc/net/route").splitlines()[1:]:
            parts = line.split()
            if len(parts) > 2 and parts[1] == "00000000":
                return parts[0]
        return None

    def network(self):
        iface = self._default_iface()
        if iface != self.iface:
            self.iface, self.prev_net = iface, None
        if not iface:
            return None, 0, 0
        now = time.monotonic()
        rx = int(read(f"/sys/class/net/{iface}/statistics/rx_bytes", "0"))
        tx = int(read(f"/sys/class/net/{iface}/statistics/tx_bytes", "0"))
        down = up = 0.0
        if self.prev_net:
            t, prx, ptx = self.prev_net
            dt = max(now - t, 1e-3)
            down, up = (rx - prx) / dt, (tx - ptx) / dt
        self.prev_net = (now, rx, tx)
        return iface, down, up

    @staticmethod
    def disks():
        out = []
        for mount, label in DISKS:
            if not os.path.ismount(mount):
                continue
            st = os.statvfs(mount)
            total = st.f_blocks * st.f_frsize
            used = total - st.f_bavail * st.f_frsize
            out.append((label, used, total))
        return out

    def battery_state(self):
        if not self.battery:
            return None
        cap = int(read(f"{self.battery}/capacity", "0") or 0)
        status = read(f"{self.battery}/status", "Unknown")
        power = int(read(f"{self.battery}/power_now", "0") or 0)
        energy = int(read(f"{self.battery}/energy_now", "0") or 0)
        full = int(read(f"{self.battery}/energy_full", "0") or 0)
        if not power:   # some batteries report charge (µAh) and current (µA) instead of energy and power
            power = int(read(f"{self.battery}/current_now", "0") or 0)
            energy = int(read(f"{self.battery}/charge_now", "0") or 0)
            full = int(read(f"{self.battery}/charge_full", "0") or 0)
        eta = None
        if power > 0:
            hours = energy / power if status == "Discharging" else (full - energy) / power if status == "Charging" else None
            if hours is not None and 0 < hours < 48:
                eta = hours
        return cap, status, eta


# ── formatting ───────────────────────────────────────────────────────────────

def human_rate(b):
    for unit in ("B/s", "KB/s", "MB/s", "GB/s"):
        if b < 1000 or unit == "GB/s":
            return f"{b:.0f} {unit}" if unit in ("B/s", "KB/s") else f"{b:.1f} {unit}"
        b /= 1000


def human_size(b):
    g = b / 1e9
    return f"{g / 1000:.1f} TB" if g >= 1000 else f"{g:.0f} GB"


def hm(hours):
    h, m = int(hours), int(round((hours - int(hours)) * 60))
    if m == 60:
        h, m = h + 1, 0
    return f"{h}h {m:02d}m" if h else f"{m}m"


def uptime():
    s = float(read("/proc/uptime", "0").split()[0])
    d, rem = divmod(int(s), 86400)
    h, m = rem // 3600, (rem % 3600) // 60
    return f"up {d}d {h}h" if d else f"up {h}h {m:02d}m"


def level_color(value, accent, warn=WARN, hot=HOT):
    if value >= hot:
        return RED
    if value >= warn:
        return AMBER
    return accent
