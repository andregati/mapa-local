"""Estado das units systemd (usado para serviços cadastrados que pararam)."""
import subprocess


def unit_states():
    try:
        r = subprocess.run(
            ["systemctl", "list-units", "--type=service", "--all", "--plain", "--no-legend", "--no-pager"],
            capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return {}
    out = {}
    for line in r.stdout.splitlines():
        t = line.split()
        if t and t[0] in ("●", "*", "○", "×"):
            t = t[1:]
        if len(t) >= 3 and t[1] != "not-found":
            out[t[0]] = t[2]
    return out
