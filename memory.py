"""Memoria científica persistente (JSON atómico) y caché de proveedores."""
import json
import os
import threading
import time
from datetime import datetime, timezone

import config
from data import now_iso, new_id, normalize_key


def _atomic_write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _load(path, default):
    """Carga JSON. Si está corrupto lo aparta (no lo borra) y devuelve (default, True)."""
    if not os.path.exists(path):
        return default, False
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("estructura inesperada")
        return data, False
    except (ValueError, OSError):
        try:
            os.replace(path, "%s.corrupto-%s" % (path, time.strftime("%Y%m%d-%H%M%S")))
        except OSError:
            pass
        return default, True


def _age_days(iso):
    try:
        t = datetime.fromisoformat(iso)
        return (datetime.now(timezone.utc) - t).total_seconds() / 86400
    except (TypeError, ValueError):
        return float("inf")


class ResearchMemory:
    """Una ficha por taxón (clave normalizada). Reinvestigar actualiza, no duplica."""

    def __init__(self, path=None):
        self.path = path or config.MEMORY_FILE
        self._lock = threading.RLock()
        self.data, self.recovered = _load(self.path, {"schema": 1, "records": {}})
        self.data.setdefault("records", {})

    def _save(self):
        _atomic_write(self.path, self.data)

    def count(self):
        return len(self.data["records"])

    def get(self, record_id):
        with self._lock:
            r = self.data["records"].get(record_id)
            return json.loads(json.dumps(r)) if r else None

    def _by_key(self, key):
        return next((r for r in self.data["records"].values() if r["key"] == key), None)

    def upsert(self, key, canonical, query, claims, images, contradictions, consult, replace_providers):
        """Crea o actualiza la ficha. Solo reemplaza datos de proveedores que respondieron bien ahora;
        los datos de proveedores que fallaron se conservan. Devuelve (copia_del_registro, creado)."""
        with self._lock:
            rec = self._by_key(key)
            created = rec is None
            if created:
                rec = {"id": new_id("rec"), "key": key, "created_at": now_iso(), "queries": [],
                       "claims": [], "images": [], "changes": [], "consults": [],
                       "validation_state": "automatico_sin_revision_humana"}
                self.data["records"][rec["id"]] = rec
            rec["canonical_name"] = canonical or rec.get("canonical_name") or query
            if query not in rec["queries"]:
                rec["queries"].append(query)
            old = {(c["provider"], c["field"]): c for c in rec["claims"]}
            for c in claims:
                prev = old.get((c["provider"], c["field"]))
                if prev is not None and prev["value"] != c["value"]:
                    rec["changes"].append({"at": now_iso(), "provider": c["provider"], "field": c["field"],
                                           "old": prev["value"], "new": c["value"]})
            keep = [c for c in rec["claims"] if c["provider"] not in replace_providers]
            rec["claims"] = keep + claims
            rec["images"] = [i for i in rec["images"] if i.get("provider") not in replace_providers] + images
            rec["contradictions"] = contradictions
            rec["consults"].append(consult)
            rec["consults"] = rec["consults"][-config.MAX_CONSULTS_KEPT:]
            rec["changes"] = rec["changes"][-config.MAX_CHANGES_KEPT:]
            rec["updated_at"] = now_iso()
            self._save()
            return json.loads(json.dumps(rec)), created

    def find(self, term):
        """Búsqueda por nombre consultado, canónico o sinónimo/nombre aceptado registrado."""
        t = normalize_key(term)
        with self._lock:
            out = []
            for r in self.data["records"].values():
                names = [r["key"], normalize_key(r.get("canonical_name"))] + [normalize_key(q) for q in r["queries"]]
                names += [normalize_key(c["value"]) for c in r["claims"] if c["field"] == "accepted_name"]
                if not t or any(t in n for n in names):
                    out.append(r)
            out.sort(key=lambda r: r.get("updated_at", ""), reverse=True)
            return json.loads(json.dumps(out))

    def stale_records(self, days=None):
        days = config.STALE_AFTER_DAYS if days is None else days
        with self._lock:
            return [r["id"] for r in self.data["records"].values() if _age_days(r.get("updated_at")) > days]


class JsonCache:
    """Caché de resultados de proveedores (TTL). Permite servir datos antiguos si un proveedor cae."""

    def __init__(self, path=None, ttl_hours=None):
        self.path = path or config.CACHE_FILE
        self.ttl = (ttl_hours if ttl_hours is not None else config.CACHE_TTL_HOURS) * 3600
        self._lock = threading.RLock()
        self.data, _ = _load(self.path, {"entries": {}})
        self.data.setdefault("entries", {})

    def get(self, key):
        with self._lock:
            e = self.data["entries"].get(key)
            return json.loads(json.dumps(e)) if e else None

    def is_fresh(self, entry):
        return (time.time() - entry.get("ts", 0)) <= self.ttl

    def set(self, key, result_dict):
        with self._lock:
            self.data["entries"][key] = {"ts": time.time(), "at": now_iso(), "result": result_dict}
            if len(self.data["entries"]) > config.CACHE_MAX_ENTRIES:
                oldest = sorted(self.data["entries"].items(), key=lambda kv: kv[1].get("ts", 0))
                for k, _ in oldest[:len(oldest) - config.CACHE_MAX_ENTRIES]:
                    del self.data["entries"][k]
            try:
                _atomic_write(self.path, self.data)
            except OSError:
                pass  # la caché es opcional: un fallo de disco no debe romper la consulta
