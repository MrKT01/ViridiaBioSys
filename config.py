"""Configuración central de Viridia Core 1.0. Sin claves: las claves se leen del entorno en main.py."""
import os

VERSION = "ViridiaBioSys 6.0 · Sistema botánico integral"
ROOT = os.path.dirname(os.path.abspath(__file__))
DB_DIR = os.environ.get("VIRIDIA_DB_DIR", os.path.join(ROOT, "database"))
MEMORY_FILE = os.path.join(DB_DIR, "viridia_memory.json")
CACHE_FILE = os.path.join(DB_DIR, "species_cache.json")

USER_AGENT = "ViridiaBioSys/Core-1.0 (educational botanical project)"
PROVIDER_TIMEOUT = float(os.environ.get("VIRIDIA_PROVIDER_TIMEOUT", "10"))   # segundos por petición
GLOBAL_TIMEOUT = float(os.environ.get("VIRIDIA_GLOBAL_TIMEOUT", "25"))       # segundos por investigación
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_QUERY_LEN = 120
CACHE_TTL_HOURS = 24 * 7
CACHE_MAX_ENTRIES = 500
STALE_AFTER_DAYS = 90
MAX_CONSULTS_KEPT = 50
MAX_CHANGES_KEPT = 200

RETRIES = int(os.environ.get("VIRIDIA_RETRIES", "1"))          # reintentos ante 429/5xx/tiempo agotado
RETRY_DELAY = float(os.environ.get("VIRIDIA_RETRY_DELAY", "1.2"))
