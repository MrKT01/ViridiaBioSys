"""Contrato común de los proveedores. Un proveedor nunca lanza excepciones hacia el núcleo."""
import json
import socket
import time
from dataclasses import dataclass, field, asdict
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import config


class ProviderError(Exception):
    def __init__(self, kind, message, code=None):
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.code = code


def default_http(url, headers=None, timeout=None):
    """GET JSON con biblioteca estándar. Traduce todo fallo a ProviderError."""
    h = {"User-Agent": config.USER_AGENT, "Accept": "application/json"}
    h.update(headers or {})
    try:
        with urlopen(Request(url, headers=h), timeout=timeout or config.PROVIDER_TIMEOUT) as r:
            raw = r.read(config.MAX_RESPONSE_BYTES + 1)
    except HTTPError as e:
        raise ProviderError("http", "HTTP %s" % e.code, code=e.code) from e
    except (socket.timeout, TimeoutError) as e:
        raise ProviderError("timeout", "Tiempo de espera agotado") from e
    except URLError as e:
        if isinstance(e.reason, (socket.timeout, TimeoutError)):
            raise ProviderError("timeout", "Tiempo de espera agotado") from e
        raise ProviderError("network", "Sin conexión: %s" % e.reason) from e
    except OSError as e:
        raise ProviderError("network", "Error de red: %s" % e) from e
    if len(raw) > config.MAX_RESPONSE_BYTES:
        raise ProviderError("too_large", "Respuesta demasiado grande")
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except ValueError as e:
        raise ProviderError("invalid_json", "Respuesta no válida (JSON)") from e


@dataclass
class ProviderResult:
    provider: str
    status: str                      # found | not_found | error
    error: str = None
    error_kind: str = None
    claims: list = field(default_factory=list)
    images: list = field(default_factory=list)
    elapsed_ms: int = 0
    cached: bool = False
    stale: bool = False

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, d):
        return cls(**{k: d.get(k) for k in cls.__dataclass_fields__ if k in d})


class Provider:
    name = "base"
    label = "Base"

    def __init__(self, http=None, timeout=None):
        self._http = http or default_http
        self.timeout = timeout or config.PROVIDER_TIMEOUT

    def get(self, url, headers=None):
        """GET con un reintento ante tiempo agotado, fallo de red, 429 o 5xx (Wikimedia limita ráfagas)."""
        for attempt in range(config.RETRIES + 1):
            try:
                return self._http(url, headers, self.timeout)
            except ProviderError as e:
                retry = e.kind in ("timeout", "network") or (e.kind == "http" and e.code in (429, 500, 502, 503, 504))
                if not retry or attempt >= config.RETRIES:
                    raise
                time.sleep(config.RETRY_DELAY)

    def found(self, claims=None, images=None):
        return ProviderResult(self.name, "found", claims=[c for c in (claims or []) if c], images=images or [])

    def not_found(self, message=None):
        return ProviderResult(self.name, "not_found", error=message)

    def _lookup(self, name):
        raise NotImplementedError

    def lookup(self, name):
        t0 = time.monotonic()
        try:
            res = self._lookup(name)
        except ProviderError as e:
            res = ProviderResult(self.name, "error", error=e.message, error_kind=e.kind)
        except Exception as e:  # un proveedor jamás debe tumbar el núcleo
            res = ProviderResult(self.name, "error", error="Error inesperado: %s: %s" % (type(e).__name__, e),
                                 error_kind="unexpected")
        res.elapsed_ms = int((time.monotonic() - t0) * 1000)
        return res
