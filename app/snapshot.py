"""Orquestra os coletores e monta o JSON que o front-end consome."""
import ipaddress
import platform
import socket
import time

import psutil

from . import alerts, config, connections, history, ports, registry
from .collectors import compose, systemd
from .collectors import docker as docker_collector

TINTS = ["blue", "aqua", "green", "magenta"]
ANY_ADDR = {"0.0.0.0", "::", "*", ""}


def _host_info():
    ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))  # não envia nada; só descobre a rota de saída
        ip = s.getsockname()[0]
        s.close()
    except OSError:
        pass
    cidr = None
    for addrs in psutil.net_if_addrs().values():
        for a in addrs:
            if a.family == socket.AF_INET and a.address == ip and a.netmask:
                cidr = str(ipaddress.ip_network(f"{ip}/{a.netmask}", strict=False))
    try:
        os_name = platform.freedesktop_os_release().get("PRETTY_NAME", "Linux")
    except (OSError, AttributeError):
        os_name = platform.system()
    return {"name": socket.gethostname(), "os": os_name, "ip": ip, "cidr": cidr}


def _primary_net(c):
    nets = list(c["networks"])
    if not nets:
        return "none"
    user = [n for n in sorted(nets) if n not in connections.DEFAULT_NETS]
    return user[0] if user else nets[0]


def _svc(sid, kind, origin, ip, ports_, online, group, cpu=0.0, mem=0.0, volumes=None,
         networks=None, started_at=None, finished_at=None):
    return {"id": sid, "kind": kind, "origin": origin, "ip": ip, "ports": ports_, "online": online,
            "group": group, "cpu": cpu, "mem_mb": mem, "volumes": volumes or [],
            "networks": networks or [], "started_at": started_at, "finished_at": finished_at}


def build_snapshot():
    now = time.time()
    warnings = []
    host = _host_info()
    host_ips = {"127.0.0.1", "0.0.0.0"} | {a.address for addrs in psutil.net_if_addrs().values()
                                           for a in addrs if a.family == socket.AF_INET}

    dk = docker_collector.collect()
    if dk["error"]:
        warnings.append(dk["error"])
    containers = dk["containers"]
    net_meta = {n["name"]: n for n in dk["networks"]}
    host_ips |= {n["gateway"] for n in dk["networks"] if n["gateway"]}

    if ports.ss_missing():
        warnings.append("Comando 'ss' não encontrado (instale o pacote iproute2). Usando psutil, que enxerga "
                        "apenas processos do seu usuário.")
    if not ports.helper_available():
        warnings.append("Helper sudo (mapa-ss) não encontrado: o app só vê conexões de processos do seu "
                        "usuário e não enxerga o tráfego entre containers. Veja o README.")

    services, groups = {}, {}

    def ensure_group(gid, name, subtitle, tint):
        groups.setdefault(gid, {"id": gid, "name": name, "subtitle": subtitle, "tint": tint})

    # --- containers (rodando e parados)
    prim = {c["name"]: _primary_net(c) for c in containers}
    tint_of = {n: TINTS[i % len(TINTS)] for i, n in
               enumerate(sorted({p for p in prim.values() if p not in ("host", "none")}))}
    for c in containers:
        pn = prim[c["name"]]
        if pn == "host":
            gid = "host"
            ensure_group("host", "Host", f"systemd e processos · {host['ip']}", "violet")
        else:
            gid = f"net:{pn}"
            m = net_meta.get(pn, {})
            sub = f"{m.get('driver', '—')} · {m['subnet']}" if m.get("subnet") else m.get("driver", "sem rede")
            ensure_group(gid, pn, sub, tint_of.get(pn, "blue"))
        ip = host["ip"] if pn == "host" else (c["networks"].get(pn) or "—")
        services[c["name"]] = _svc(c["name"], "container", c["image"], ip, c["ports"], c["running"], gid,
                                   c["cpu"], c["mem_mb"], c["volumes"], sorted(c["networks"]),
                                   c["started_at"], c["finished_at"])

    # --- processos e units systemd que escutam portas no host
    cid2name = {c["full_id"]: c["name"] for c in containers}
    owners = {}
    for r in ports.listeners():
        if not r["pid"] or r["proc"] == "docker-proxy":  # docker-proxy já aparece pelos dados do Docker
            continue
        kind, key = ports.owner(r["pid"], r["proc"])
        if kind == "container":
            continue
        e = owners.setdefault((kind, key), {"pids": set(), "ports": set(), "addr": r["laddr"]})
        e["pids"].add(r["pid"])
        e["ports"].add(r["lport"])
    ids = {}
    for (kind, key), e in sorted(owners.items()):
        sid = f"{key} (host)" if key in services else key
        ids[(kind, key)] = sid
        cpu, mem, started = ports.proc_stats(e["pids"])
        ip = host["ip"] if e["addr"] in ANY_ADDR else e["addr"]
        ensure_group("host", "Host", f"systemd e processos · {host['ip']}", "violet")
        services[sid] = _svc(sid, kind, "systemd" if kind == "systemd" else "processo", ip,
                             [{"host": p, "container": None} for p in sorted(e["ports"])], True, "host",
                             cpu, mem, started_at=started)

    # --- cadastro: grava o que está online e traz de volta o que ficou fora do ar
    reg = registry.update([s for s in services.values() if s["online"]])
    units = systemd.unit_states()
    for sid, e in reg.items():
        if sid in services:
            continue
        state = units.get(sid) if e["kind"] == "systemd" else None
        if state is not None:
            ensure_group("host", "Host", f"systemd e processos · {host['ip']}", "violet")
            services[sid] = _svc(sid, "systemd", "systemd", "—", e.get("ports", []), state == "active", "host")
        else:
            ensure_group("cad", "Cadastro", "vistos antes, hoje fora do ar", "yellow")
            services[sid] = _svc(sid, "cadastro", f"visto como {e['kind']}", "—", e.get("ports", []), False, "cad")

    # --- histórico
    svc_list = list(services.values())
    history.record(svc_list, now)
    ev = history.events_by_service()
    for s in svc_list:
        s["events"] = ev.get(s["id"], [])

    # --- conexões
    def pid_service(pid, name, _cache={}):
        if not pid or name == "docker-proxy":
            return None
        if pid not in _cache or len(_cache) > 5000:
            kind, key = ports.owner(pid, name)
            _cache[pid] = cid2name.get(key) if kind == "container" else ids.get((kind, key))
        return _cache[pid]

    ip_index = {ip: c["name"] for c in containers if c["running"] for ip in c["networks"].values() if ip}
    host_port_index = {p["host"]: s["id"] for s in svc_list if s["online"] for p in s["ports"] if p.get("host")}
    tcp = connections.tcp_edges(ports.established(), containers, pid_service, ip_index, host_ips, host_port_index)
    deps = compose.dependencies(containers, config.EXTRA_COMPOSE_DIRS)
    conns = connections.build(tcp, deps, containers)

    order = sorted(groups.values(), key=lambda g: (g["id"] == "cad", g["id"] == "host", g["name"]))
    return {"generated_at": now, "host": host, "warnings": warnings, "groups": order, "services": svc_list,
            "connections": conns, "alerts": alerts.compute(svc_list, now), "history": history.recent(7),
            "helper": ports.helper_available()}
