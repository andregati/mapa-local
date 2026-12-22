"""Configuração. Qualquer valor pode ser sobrescrito por variável de ambiente."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("MAPA_DATA_DIR", BASE_DIR / "data"))
REGISTRY_FILE = DATA_DIR / "registry.json"
HISTORY_DB = DATA_DIR / "history.db"

# Servidor (escuta na rede local, conforme escolhido).
HOST = os.environ.get("MAPA_HOST", "0.0.0.0")
PORT = int(os.environ.get("MAPA_PORT", "8765"))

# Se definido, a API exige o cabeçalho X-Token (ou abra a página com ?token=...).
TOKEN = os.environ.get("MAPA_TOKEN", "")

# Pastas extras com docker-compose.yml, além das descobertas pelos labels dos containers.
# Exemplo: Path("~/projetos/minha-stack")
EXTRA_COMPOSE_DIRS = [
    # Path("~/projetos/minha-stack"),
] + [Path(p) for p in os.environ.get("MAPA_COMPOSE_DIRS", "").split(":") if p]
EXTRA_COMPOSE_DIRS = [p.expanduser() for p in EXTRA_COMPOSE_DIRS]

# Helper opcional via sudo (scripts/mapa-ss). "0" desativa; qualquer outro valor testa e usa se funcionar.
SS_HELPER = os.environ.get("MAPA_SS_HELPER", "/usr/local/bin/mapa-ss")
USE_HELPER = os.environ.get("MAPA_USE_HELPER", "auto")

DOWN_WINDOW_H = int(os.environ.get("MAPA_DOWN_WINDOW_H", "72"))  # janela do alerta "caiu"
CACHE_SECONDS = float(os.environ.get("MAPA_CACHE_SECONDS", "1"))
STATS_TTL = float(os.environ.get("MAPA_STATS_TTL", "4"))  # reaproveita CPU/mem dos containers
