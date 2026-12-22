"""Containers (rodando e parados), redes, volumes e consumo, via SDK do Docker."""
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from .. import config

_STATS = {}


def _ts(s):
    try:
        d = datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
        return d.timestamp() if d.year > 1971 else None
    except (ValueError, TypeError):
        return None


def _ports(attrs):
    exposed = attrs.get("Config", {}).get("ExposedPorts") or {}
    live = attrs.get("NetworkSettings", {}).get("Ports") or {}
    bound = {**(attrs.get("HostConfig", {}).get("PortBindings") or {}), **{k: v for k, v in live.items() if v}}
    out, seen = [], set()
    for key in list(exposed) + [k for k in bound if k not in exposed]:
        cport, _, proto = key.partition("/")
        if proto not in ("", "tcp"):
            continue
        for b in bound.get(key) or [None]:
            hp = int(b["HostPort"]) if b and b.get("HostPort") else None
            if (hp, int(cport)) not in seen:
                seen.add((hp, int(cport)))
                out.append({"host": hp, "container": int(cport)})
    return sorted(out, key=lambda p: (p["host"] or 0, p["container"]))


def _stats(c):
    hit = _STATS.get(c.id)
    if hit and time.time() - hit[0] < config.STATS_TTL:
        return hit[1]
    try:
        s = c.stats(stream=False)
        cpu, pre = s["cpu_stats"], s["precpu_stats"]
        dc = cpu["cpu_usage"]["total_usage"] - pre["cpu_usage"]["total_usage"]
        ds = cpu.get("system_cpu_usage", 0) - pre.get("system_cpu_usage", 0)
        n = cpu.get("online_cpus") or len(cpu["cpu_usage"].get("percpu_usage") or [1])
        pct = dc / ds * n * 100 if ds > 0 and dc > 0 else 0.0
        mem = s.get("memory_stats", {})
        st = mem.get("stats", {})
        used = mem.get("usage", 0) - st.get("inactive_file", st.get("cache", 0))
        val = (pct, max(0, used) / 1048576)
    except Exception:  # o container pode sumir no meio da leitura
        val = (0.0, 0.0)
    _STATS[c.id] = (time.time(), val)
    return val


def collect():
    try:
        import docker
    except ImportError:
        return {"containers": [], "networks": [], "error": "Pacote 'docker' não instalado."}
    try:
        client = docker.from_env(timeout=8)
        raw = client.containers.list(all=True)
        nets = client.networks.list()
    except Exception as e:  # daemon parado, sem permissão no socket, etc.
        return {"containers": [], "networks": [], "error": f"Docker indisponível: {e}"}

    running = [c for c in raw if c.status == "running"]
    with ThreadPoolExecutor(max_workers=8) as ex:
        stats = dict(zip([c.id for c in running], ex.map(_stats, running)))

    containers = []
    for c in raw:
        a = c.attrs
        labels = a.get("Config", {}).get("Labels") or {}
        state = a.get("State", {})
        cpu, mem = stats.get(c.id, (0.0, 0.0))
        containers.append({
            "name": c.name, "full_id": c.id, "image": a.get("Config", {}).get("Image", ""),
            "running": c.status == "running", "pid": state.get("Pid") or None,
            "networks": {n: v.get("IPAddress", "") for n, v in (a["NetworkSettings"].get("Networks") or {}).items()},
            "ports": _ports(a), "cpu": cpu, "mem_mb": mem,
            "volumes": [f"{m.get('Name') or m.get('Source')} → {m.get('Destination')}" for m in a.get("Mounts", [])],
            "started_at": _ts(state.get("StartedAt")), "finished_at": _ts(state.get("FinishedAt")),
            "compose": {"dir": labels.get("com.docker.compose.project.working_dir"),
                        "service": labels.get("com.docker.compose.service")}
                       if labels.get("com.docker.compose.service") else None,
        })
    networks = []
    for n in nets:
        cfg = (n.attrs.get("IPAM", {}).get("Config") or [{}])[0]
        networks.append({"name": n.name, "driver": n.attrs.get("Driver", ""),
                         "subnet": cfg.get("Subnet"), "gateway": cfg.get("Gateway")})
    return {"containers": containers, "networks": networks, "error": None}
