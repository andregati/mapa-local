"""Servidor FastAPI: /api/snapshot + front-end estático."""
import asyncio
import hmac
import threading
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config, snapshot

app = FastAPI(title="Mapa local de serviços")
_lock = threading.Lock()
_cache = {"t": 0.0, "data": None}


@app.middleware("http")
async def require_token(request: Request, call_next):
    if config.TOKEN and request.url.path.startswith("/api/"):
        if not hmac.compare_digest(request.headers.get("x-token", ""), config.TOKEN):
            return JSONResponse({"detail": "token inválido"}, status_code=401)
    return await call_next(request)


def _cached_snapshot():
    with _lock:  # uma coleta por vez; chamadas muito próximas reaproveitam o resultado
        if _cache["data"] and time.time() - _cache["t"] < config.CACHE_SECONDS:
            return _cache["data"]
        _cache.update(t=time.time(), data=snapshot.build_snapshot())
        return _cache["data"]


@app.get("/api/snapshot")
async def api_snapshot():
    return await asyncio.to_thread(_cached_snapshot)


@app.get("/api/health")
async def api_health():
    return {"ok": True}


app.mount("/", StaticFiles(directory=config.BASE_DIR / "static", html=True), name="static")
