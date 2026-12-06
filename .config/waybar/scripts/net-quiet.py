#!/usr/bin/env python3
"""Quiet network indicator for Waybar (custom/net): the icon stays still while the network is
fine and only changes, a little, when something is off.

  healthy                 the Wi-Fi icon (signal levels, WifiLevels font) and the SSID, or the
                          ethernet icon and the IP
  slow (ping > 150 ms)    the icon at ~60%, plus the ping in small text, only while it's slow
  packet loss (>= 20%)    a tiny dot beside the icon
  internet unreachable    the same dot in amber (the only colour it ever uses)
  offline                 the "off" icon, dimmed
  VPN carrying traffic    a 1 px underline (class "vpn", waybar/style.css)

Hover for the details: network, IP, speed down/up, ping to the router and to the internet (so
weak Wi-Fi and a slow provider can be told apart), packet loss, VPN.
Pings: the router and 1.1.1.1, once each every 4 s (tiny ICMP packets, nothing else is sent).
Runs continuously; Waybar reads one JSON line per second.
"""
import collections
import html
import json
import os
import re
import statistics
import subprocess
import sys
import threading
import time

INTERNET = "1.1.1.1"
SLOW_MS = 150          # median ping above this = slow
LOSS = 0.2             # share of the last 10 internet pings lost = packet loss
PING_EVERY = 4         # s
ACTIVITY = False       # a faint dot that flickers with traffic, like an old drive light
AMBER = "#f0aa50"
VIRTUAL = re.compile(r"^(lo|tun|tap|wg|tailscale|ppp|vpn|proton|nordlynx|docker|br-|veth|virbr)")

WIFI = ["<span font_family='WifiLevels' size='120%' rise='-1298' alpha='{dim}'></span><span font_family='WifiLevels' size='120%' rise='-1298' alpha='{lit}'></span>",
        "<span font_family='WifiLevels' size='120%' rise='-1298' alpha='{dim}'></span><span font_family='WifiLevels' size='120%' rise='-1298' alpha='{lit}'></span>",
        "<span font_family='WifiLevels' size='120%' rise='-1298' alpha='{lit}'></span>"]
ETHERNET = "<span font_family='tabler-icons' size='120%' rise='-1298' alpha='{lit}'>\U0000f09f</span>"        # Tabler network
WIFI_OFF = "<span font_family='tabler-icons' size='120%' rise='-1298' alpha='55%'>\U0000ecfa</span>"          # Tabler wifi-off
ETHERNET_OFF = "<span font_family='tabler-icons' size='120%' rise='-1298' alpha='55%'>\U0000f414</span>"      # Tabler network-off

lock = threading.Lock()
pings = {"router": None, "internet": collections.deque(maxlen=10)}  # rtt in ms, or None = lost


def sh(*cmd, timeout=2):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def ping(host):
    out = sh("ping", "-n", "-c1", "-W1", host, timeout=3)
    m = re.search(r"time=([\d.]+)", out)
    return float(m.group(1)) if m else None


def routes():
    """(physical default route or None, device that carries internet traffic)."""
    try:
        defaults = json.loads(sh("ip", "-j", "route", "show", "default") or "[]")
    except ValueError:
        defaults = []
    phys = sorted((r for r in defaults if not VIRTUAL.match(r.get("dev", ""))),
                  key=lambda r: r.get("metric", 0))
    try:
        via = (json.loads(sh("ip", "-j", "route", "get", INTERNET) or "[]") or [{}])[0].get("dev", "")
    except ValueError:
        via = ""
    return (phys[0] if phys else None), via


def pinger():
    while True:
        route, _ = routes()
        if route:
            gw = route.get("gateway")
            r = ping(gw) if gw else None
            i = ping(INTERNET)
            with lock:
                pings["router"] = r
                pings["internet"].append(i)
        else:
            with lock:
                pings["router"] = None
                pings["internet"].clear()
        time.sleep(PING_EVERY)


def counters(dev):
    for line in open("/proc/net/dev"):
        if line.strip().startswith(dev + ":"):
            f = line.split(":", 1)[1].split()
            return int(f[0]), int(f[8])
    return 0, 0


def signal(dev):
    for line in open("/proc/net/wireless"):
        if line.strip().startswith(dev + ":"):
            return min(100, int(float(line.split()[2]) * 100 / 70))
    return None


def rate(n):
    for unit in ("B/s", "KB/s", "MB/s", "GB/s"):
        if n < 1000:
            return f"{n:.0f} {unit}" if unit == "B/s" else f"{n:.1f} {unit}"
        n /= 1000
    return f"{n:.1f} TB/s"


def main():
    threading.Thread(target=pinger, daemon=True).start()
    last, last_t, name, name_t = None, time.monotonic(), "", 0.0
    while True:
        route, via = routes()
        dev = route.get("dev") if route else None
        wifi = bool(dev) and os.path.isdir(f"/sys/class/net/{dev}/wireless")
        up = bool(dev) and open(f"/sys/class/net/{dev}/operstate").read().strip() in ("up", "unknown")
        now = time.monotonic()
        down_rate = up_rate = 0.0
        if dev:
            c = counters(dev)
            if last and last[0] == dev:
                dt = max(now - last_t, 0.1)
                down_rate, up_rate = (c[0] - last[1][0]) / dt, (c[1] - last[1][1]) / dt
            last, last_t = (dev, c), now
            if now - name_t > 10:
                name = ""
                if os.path.isdir(f"/sys/class/net/{dev}/wireless"):   # the network's real SSID
                    for line in sh("nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi", "list", "--rescan", "no").splitlines():
                        if line.startswith("yes:"):
                            name = line[4:].replace("\\:", ":")
                            break
                name = name or sh("nmcli", "-t", "-g", "GENERAL.CONNECTION", "dev", "show", dev).strip()
                name_t = now
        with lock:
            router = pings["router"]
            inet = list(pings["internet"])
        ok = [x for x in inet if x is not None]
        lost = (len(inet) - len(ok)) / len(inet) if len(inet) >= 5 else 0.0
        unreachable = len(inet) >= 2 and inet[-1] is None and inet[-2] is None
        recent = [x for x in inet[-3:] if x is not None]
        latency = statistics.median(recent) if recent else None
        slow = latency is not None and latency > SLOW_MS and not unreachable
        vpn = bool(via) and VIRTUAL.match(via) is not None and via != dev
        sig = signal(dev) if wifi else None

        classes = []
        if not route or not up:
            text = ETHERNET_OFF if dev and not wifi else WIFI_OFF
            classes.append("offline")
        else:
            lit, dim = ("60%", "21%") if slow else ("100%", "35%")
            if wifi:
                level = 0 if (sig or 0) <= 33 else 1 if sig <= 66 else 2
                text = WIFI[level].format(lit=lit, dim=dim) + ("  " + html.escape(name) if name else "")
            else:
                text = ETHERNET.format(lit=lit) + "  " + html.escape(route.get("prefsrc", ""))
            if unreachable:
                text += f"<span foreground='{AMBER}' size='x-small' rise='3pt'> ●</span>"
                classes.append("unreachable")
            elif lost >= LOSS:
                text += "<span alpha='55%' size='x-small' rise='3pt'> ●</span>"
                classes.append("loss")
            if slow:
                text += f"<span alpha='60%' size='small'>  {latency:.0f}ms</span>"
                classes.append("slow")
            if ACTIVITY and down_rate + up_rate > 50_000:
                text += "<span alpha='45%' size='x-small'>  ·</span>"
            if vpn:
                classes.append("vpn")

        # tooltip
        tip = []
        if not route or not up:
            tip.append("Offline")
        else:
            kind = f"Wi-Fi {sig}%" if wifi and sig is not None else "Wi-Fi" if wifi else "Ethernet"
            tip.append(f"<b>{html.escape(name or dev)}</b>  ·  {kind}")
            tip.append(f"{route.get('prefsrc', '')} on {dev}")
            tip.append(f"↓ {rate(down_rate)}    ↑ {rate(up_rate)}")
            r = f"{router:.0f} ms" if router is not None else "no reply"
            i = f"{latency:.0f} ms" if latency is not None else ("no reply" if inet else "…")
            tip.append(f"Ping  router {r}  ·  internet {i}")
            if len(inet) >= 5:
                tip.append(f"Loss  {lost:.0%} of the last {len(inet)}")
            if vpn:
                tip.append(f"VPN  through {via}")
            if unreachable and router is not None:
                tip.append(f"<span foreground='{AMBER}'>The internet isn't answering; the Wi-Fi/router is fine</span>")
            elif unreachable:
                tip.append(f"<span foreground='{AMBER}'>Nothing answers, not even the router</span>")
            elif slow and router is not None and router > SLOW_MS:
                tip.append("Slow: the router itself is slow to answer (weak Wi-Fi?)")
            elif slow:
                tip.append("Slow: the router is fine, the connection beyond it isn't")
        tip.append("<span size='small' alpha='45%'>click  networks   ·   right-click  connections</span>")
        print(json.dumps({"text": text, "tooltip": "\n".join(tip), "class": classes or ["ok"]}), flush=True)
        time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except (BrokenPipeError, KeyboardInterrupt):
        sys.exit(0)
