"""Tipos y utilidades de datos: estados de evidencia, consultas, afirmaciones (claims)."""
import re
import unicodedata
import uuid
from datetime import datetime, timezone

import config

STATES = {
    "verified_scientific": "Verificado mediante fuente científica",
    "multi_source": "Respaldado por varias fuentes",
    "secondary_reference": "Información de referencia secundaria",
    "model_prediction": "Resultado de un modelo predictivo",
    "user_observation": "Observación del usuario",
    "contradictory": "Información contradictoria",
    "unknown": "Desconocido o pendiente de investigación",
}
VALIDATION_AUTO = "automatico_sin_revision_humana"
CONFIDENCE_LEVELS = ("alta", "media", "baja", None)


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix="rec"):
    return "%s_%s" % (prefix, uuid.uuid4().hex[:12])


def normalize_key(text):
    """Minúsculas, sin acentos, espacios colapsados. Base para claves y comparaciones."""
    t = unicodedata.normalize("NFKD", str(text if text is not None else ""))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().casefold()


def clean_query(raw):
    """Devuelve (ok, consulta_limpia, error)."""
    if not isinstance(raw, str):
        return False, "", "La consulta debe ser texto."
    q = re.sub(r"\s+", " ", raw).strip()
    if not q:
        return False, "", "Indica el nombre de una especie."
    if len(q) > config.MAX_QUERY_LEN:
        return False, "", "La consulta supera %d caracteres." % config.MAX_QUERY_LEN
    if any(unicodedata.category(c).startswith("C") for c in q):
        return False, "", "La consulta contiene caracteres no válidos."
    return True, q, None


def make_claim(field, value, provider, url, method, state, confidence, note=None, published_at=None):
    """Afirmación con procedencia completa. Devuelve None si no hay valor (nunca se rellena con inventos)."""
    if value is None or value == "" or value == []:
        return None
    if state not in STATES:
        raise ValueError("Estado de evidencia desconocido: %r" % state)
    if confidence not in CONFIDENCE_LEVELS:
        raise ValueError("Nivel de confianza inválido: %r" % confidence)
    return {
        "field": field,
        "value": value,
        "provider": provider,
        "url": url,
        "retrieved_at": now_iso(),
        "published_at": published_at,
        "method": method,
        "confidence": confidence,
        "state": state,
        "validation": VALIDATION_AUTO,
        "note": note,
    }
