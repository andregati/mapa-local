"""Alertas: conflito de portas do host e serviços que caíram recentemente."""
from . import config


def compute(services, now):
    by_port = {}
    for s in services:
        for p in s["ports"]:
            if p.get("host"):
                by_port.setdefault(p["host"], []).append(s)

    conflicts = []
    for port, group in sorted(by_port.items()):
        online = sorted({s["id"] for s in group if s["online"]})
        blocked = sorted({s["id"] for s in group if not s["online"] and s["kind"] == "container"})
        if len(online) > 1:
            conflicts.append({"port": port, "level": "conflict", "online": online, "blocked": blocked})
        elif online and blocked:  # um container parado não conseguiria subir: a porta está ocupada
            conflicts.append({"port": port, "level": "blocked", "online": online, "blocked": blocked})

    window = config.DOWN_WINDOW_H * 3600
    down = [{"id": s["id"], "ts": s["events"][0]["ts"]}
            for s in services
            if not s["online"] and s["events"] and s["events"][0]["event"] == "c"
            and now - s["events"][0]["ts"] < window]
    down.sort(key=lambda d: -d["ts"])
    return {"conflicts": conflicts, "down": down, "down_window_h": config.DOWN_WINDOW_H}
