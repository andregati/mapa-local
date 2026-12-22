"""Combina três fontes de conexão: TCP real, depends_on e rede Docker em comum."""
import itertools
from concurrent.futures import ThreadPoolExecutor

from . import ports

EPHEMERAL = 32768  # início da faixa de portas efêmeras do Linux
DEFAULT_NETS = ("bridge", "host", "none")


def _client_rows(rows):
    """Só o lado cliente (porta local efêmera, remota não): evita arestas invertidas."""
    return [r for r in rows if r["state"] == "ESTAB" and r["lport"] >= EPHEMERAL > r["rport"]]


def tcp_edges(established, containers, pid_service, ip_index, host_ips, host_port_index):
    """Pares (origem, destino) vistos em conexões TCP estabelecidas agora."""
    edges = set()

    def resolve(ip, port):
        if ip in ip_index:
            return ip_index[ip]
        if ip in host_ips:
            return host_port_index.get(port)
        return None

    for r in _client_rows(established):
        src = pid_service(r["pid"], r["proc"])
        dst = resolve(r["raddr"], r["rport"])
        if src and dst and src != dst:
            edges.add((src, dst))

    if ports.helper_available():  # tráfego entre containers só é visível dentro da rede de cada um
        running = [c for c in containers if c["running"] and c["pid"]]
        with ThreadPoolExecutor(max_workers=8) as ex:
            for c, rows in zip(running, ex.map(lambda c: ports.netns_established(c["pid"]), running)):
                for r in _client_rows(rows):
                    dst = resolve(r["raddr"], r["rport"])
                    if dst and dst != c["name"]:
                        edges.add((c["name"], dst))
    return edges


def build(tcp, deps, containers):
    order = ("tcp", "dep", "net")
    edges = {}

    def add(a, b, kind):
        e = edges.setdefault(frozenset((a, b)), {"src": a, "dst": b, "types": set()})
        e["types"].add(kind)

    for a, b in sorted(tcp):
        add(a, b, "tcp")
    for a, b in sorted(deps):
        add(a, b, "dep")
    shared = {}
    for c in containers:
        for n in c["networks"]:
            if n not in DEFAULT_NETS:
                shared.setdefault(n, []).append(c["name"])
    for names in shared.values():
        for a, b in itertools.combinations(sorted(names), 2):
            add(a, b, "net")
    return [{"src": e["src"], "dst": e["dst"], "types": [t for t in order if t in e["types"]]}
            for e in edges.values()]
