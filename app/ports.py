"""Portas, conexões TCP (via `ss`) e identificação do dono de cada processo."""
import functools
import os
import re
import shutil
import subprocess
from pathlib import Path

import psutil

from . import config

_PROC = re.compile(r'\("([^"]+)",pid=(\d+)')
_UNIT = re.compile(r"/([^/]+\.service)(?=/|$)")
_CONT = re.compile(r"docker-([0-9a-f]{64})\.scope|/docker/([0-9a-f]{64})")
_GENERIC = {"python", "python3", "node", "java", "ruby", "perl", "bash", "sh"}
_PROCS = {}


def _addr(s):
    host, _, port = s.rpartition(":")
    host = host.strip("[]").split("%")[0]
    return host, int(port) if port.isdigit() else 0


def parse_ss(text):
    """Converte a saída de `ss -H -tn[l][p]` (com coluna de estado) em dicts."""
    rows = []
    for line in text.splitlines():
        t = line.split()
        if len(t) < 5:
            continue
        laddr, lport = _addr(t[3])
        raddr, rport = _addr(t[4])
        m = _PROC.search(line)
        rows.append({"state": t[0], "laddr": laddr, "lport": lport, "raddr": raddr,
                     "rport": rport, "proc": m.group(1) if m else "",
                     "pid": int(m.group(2)) if m else None})
    return rows


def _run(cmd, timeout=5):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.stdout if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


@functools.lru_cache(maxsize=1)
def helper_available():
    if config.USE_HELPER == "0" or not os.path.exists(config.SS_HELPER):
        return False
    try:
        r = subprocess.run(["sudo", "-n", config.SS_HELPER, "listen"], capture_output=True, timeout=5)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def ss_missing():
    return shutil.which("ss") is None


def _psutil_rows(status, state):
    """Alternativa quando `ss` não está instalado (pacote iproute2). Só vê processos do próprio usuário."""
    rows = []
    try:
        conns = psutil.net_connections("tcp")
    except (psutil.Error, OSError):
        return rows
    for c in conns:
        if c.status != status:
            continue
        name = ""
        if c.pid:
            try:
                name = psutil.Process(c.pid).name()
            except psutil.Error:
                pass
        rows.append({"state": state, "laddr": c.laddr.ip, "lport": c.laddr.port,
                     "raddr": c.raddr.ip if c.raddr else "", "rport": c.raddr.port if c.raddr else 0,
                     "proc": name, "pid": c.pid})
    return rows


def listeners():
    if helper_available():
        return parse_ss(_run(["sudo", "-n", config.SS_HELPER, "listen"]))
    if ss_missing():
        return _psutil_rows(psutil.CONN_LISTEN, "LISTEN")
    return parse_ss(_run(["ss", "-H", "-tnlp"]))


def established():
    if helper_available():
        rows = parse_ss(_run(["sudo", "-n", config.SS_HELPER, "estab"]))
    elif ss_missing():
        return _psutil_rows(psutil.CONN_ESTABLISHED, "ESTAB")
    else:
        rows = parse_ss(_run(["ss", "-H", "-tnp"]))
    return [r for r in rows if r["state"] == "ESTAB"]


def netns_established(pid):
    """Sockets dentro da rede de um container (só com o helper)."""
    if not helper_available():
        return []
    out = _run(["sudo", "-n", config.SS_HELPER, "netns", str(pid)])
    return [r for r in parse_ss(out) if r["state"] == "ESTAB"]


def _friendly(name, pid):
    if name not in _GENERIC:
        return name
    try:
        for arg in psutil.Process(pid).cmdline()[1:]:
            if not arg.startswith("-"):
                return f"{name}:{Path(arg).name}"
    except psutil.Error:
        pass
    return name


def owner(pid, fallback=""):
    """Retorna (tipo, chave): ('container', id completo) | ('systemd', unit) | ('processo', nome)."""
    try:
        cg = Path(f"/proc/{pid}/cgroup").read_text()
    except OSError:
        cg = ""
    m = _CONT.search(cg)
    if m:
        return "container", m.group(1) or m.group(2)
    units = [u for u in _UNIT.findall(cg) if not u.startswith("user@")]
    if units:
        return "systemd", units[-1]
    try:
        name = psutil.Process(pid).name()
    except psutil.Error:
        name = fallback or str(pid)
    return "processo", _friendly(name, pid)


def proc_stats(pids):
    """(cpu %, memória MB, início) somando os processos. O 1º cálculo de CPU sai 0."""
    cpu = mem = 0.0
    started = None
    for pid in pids:
        try:
            p = _PROCS.get(pid) or _PROCS.setdefault(pid, psutil.Process(pid))
            cpu += p.cpu_percent(interval=None)
            mem += p.memory_info().rss / 1048576
            ct = p.create_time()
            started = ct if started is None else min(started, ct)
        except psutil.Error:
            _PROCS.pop(pid, None)
    return cpu, mem, started
