"""Histórico de subiu/caiu em SQLite. event: 's' = subiu, 'c' = caiu."""
import sqlite3

from . import config

_ready = False


def _db():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(config.HISTORY_DB, timeout=5)


def init():
    global _ready
    if _ready:
        return
    with _db() as db:
        db.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, service TEXT NOT NULL, "
                   "event TEXT NOT NULL, ts REAL NOT NULL)")
        db.execute("CREATE INDEX IF NOT EXISTS ix_events ON events(service, ts)")
        db.execute("CREATE TABLE IF NOT EXISTS state (service TEXT PRIMARY KEY, online INTEGER NOT NULL)")
    _ready = True


def record(services, now):
    """Compara o estado atual com o último conhecido e grava as mudanças."""
    init()
    with _db() as db:
        known = dict(db.execute("SELECT service, online FROM state"))
        for s in services:
            cur = 1 if s["online"] else 0
            prev = known.get(s["id"])
            if prev == cur:
                continue
            if prev is None:  # primeira vez que vemos: usa a data real de início/fim quando existe
                ts = (s.get("started_at") if cur else s.get("finished_at")) or now
            else:
                ts = now
            db.execute("INSERT INTO events (service, event, ts) VALUES (?, ?, ?)", (s["id"], "s" if cur else "c", ts))
            db.execute("INSERT OR REPLACE INTO state (service, online) VALUES (?, ?)", (s["id"], cur))


def events_by_service(limit=4):
    """{serviço: [{event, ts}, ...]} do mais novo para o mais antigo."""
    init()
    out = {}
    with _db() as db:
        for service, event, ts in db.execute("SELECT service, event, ts FROM events ORDER BY ts DESC"):
            lst = out.setdefault(service, [])
            if len(lst) < limit:
                lst.append({"event": event, "ts": ts})
    return out


def recent(limit=7):
    init()
    with _db() as db:
        rows = db.execute("SELECT service, event, ts FROM events ORDER BY ts DESC LIMIT ?", (limit,)).fetchall()
    return [{"service": s, "event": e, "ts": t} for s, e, t in rows]
