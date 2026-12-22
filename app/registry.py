"""Cadastro dinâmico: grava cada serviço na primeira vez que ele fica online."""
import json
import os
import time

from . import config

KINDS = ("container", "systemd", "processo")


def load():
    try:
        return json.loads(config.REGISTRY_FILE.read_text())
    except (OSError, ValueError):
        return {}


def _save(data):
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = config.REGISTRY_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    os.replace(tmp, config.REGISTRY_FILE)


def update(live):
    """Cadastra serviços online novos e mantém portas e origem atualizadas. Retorna o cadastro."""
    data = load()
    changed = False
    for s in live:
        if s["kind"] not in KINDS:
            continue
        entry = {"kind": s["kind"], "origin": s["origin"], "ports": s["ports"]}
        old = data.get(s["id"])
        if old is None:
            data[s["id"]] = {**entry, "first_seen": time.time()}
            changed = True
        elif any(old.get(k) != v for k, v in entry.items()):
            old.update(entry)
            changed = True
    if changed:
        _save(data)
    return data
