"""Lê docker-compose.yml para descobrir as relações depends_on."""
from pathlib import Path

import yaml

FILES = ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml")


def _services(folder):
    for name in FILES:
        f = folder / name
        if f.is_file():
            try:
                doc = yaml.safe_load(f.read_text()) or {}
            except (OSError, yaml.YAMLError):
                return {}
            svcs = doc.get("services") if isinstance(doc, dict) else None
            return svcs if isinstance(svcs, dict) else {}
    return {}


def dependencies(containers, extra_dirs):
    """Conjunto de (container_dependente, container_dependência)."""
    by_label = {(c["compose"]["dir"], c["compose"]["service"]): c["name"]
                for c in containers if c["compose"] and c["compose"]["dir"]}
    names = {c["name"] for c in containers}
    dirs = {d for d, _ in by_label} | {str(p) for p in extra_dirs}
    edges = set()
    for d in sorted(dirs):
        svcs = _services(Path(d))

        def resolve(svc, d=d, svcs=svcs):
            hit = by_label.get((d, svc))
            if hit:
                return hit
            cn = (svcs.get(svc) or {}).get("container_name")
            return cn if cn in names else None

        for svc, conf in svcs.items():
            dep = (conf or {}).get("depends_on") or []
            src = resolve(svc)
            for dn in (list(dep) if isinstance(dep, (list, dict)) else []):
                dst = resolve(dn)
                if src and dst:
                    edges.add((src, dst))
    return edges
