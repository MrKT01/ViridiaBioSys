"""Viridia Core: coordinador de investigación. No depende de ningún LLM ni de claves."""
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import config
from data import clean_query, normalize_key, now_iso
from memory import ResearchMemory, JsonCache
from providers import default_providers
from providers.base import ProviderResult
from resolver import NameResolver

_DEFAULT = object()

CONTRASTABLE = ("family", "kingdom", "rank", "scientific_name", "canonical_name", "taxonomic_status")
PENDING_TOPICS = ("Anatomía y morfología", "Fisiología", "Ecología y distribución", "Condiciones de cultivo (pH, suelo)")
PENDING_NOTE = "No documentado: Viridia Core 1.0 no consulta literatura ni fuentes especializadas para este tema."


class ViridiaCore:
    def __init__(self, memory=None, cache=None, providers=None, resolver=_DEFAULT):
        self.memory = memory or ResearchMemory()
        self.cache = cache or JsonCache()
        self.providers = providers if providers is not None else default_providers()
        self.resolver = NameResolver() if resolver is _DEFAULT else resolver
        self._lock = threading.Lock()
        self.health = {p.name: {"label": p.label, "state": "unknown", "at": None, "error": None}
                       for p in self.providers}

    # ---- proveedores -------------------------------------------------
    def _set_health(self, name, r):
        bad = r.status == "error" or r.stale
        with self._lock:
            self.health[name] = {"label": self.health.get(name, {}).get("label", name),
                                 "state": "error" if bad else "ok", "at": now_iso(),
                                 "error": r.error if bad else None}

    def _run_provider(self, p, name, refresh):
        ck = "%s|%s" % (p.name, normalize_key(name))
        entry = self.cache.get(ck)
        if entry and not refresh and self.cache.is_fresh(entry):
            r = ProviderResult.from_dict(entry["result"])
            r.cached = True
            self._set_health(p.name, r)
            return r
        r = p.lookup(name)
        if r.status == "found":
            self.cache.set(ck, r.to_dict())
        elif r.status == "error" and entry:
            stale = ProviderResult.from_dict(entry["result"])
            stale.stale = stale.cached = True
            stale.error, stale.error_kind, stale.elapsed_ms = r.error, r.error_kind, r.elapsed_ms
            r = stale
        self._set_health(p.name, r)
        return r

    def _run_all(self, name, refresh):
        results = {}
        if not self.providers:
            return results
        ex = ThreadPoolExecutor(max_workers=len(self.providers))
        futs = {ex.submit(self._run_provider, p, name, refresh): p for p in self.providers}
        try:
            for f in as_completed(futs, timeout=config.GLOBAL_TIMEOUT):
                results[futs[f].name] = f.result()
        except Exception:
            pass  # tiempo global agotado: se completa abajo
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
        for p in self.providers:
            if p.name not in results:
                r = ProviderResult(p.name, "error", error="Tiempo global agotado", error_kind="timeout")
                self._set_health(p.name, r)
                results[p.name] = r
        return results

    # ---- análisis ----------------------------------------------------
    @staticmethod
    def _contrast(claims):
        """Marca 'multi_source' si varios proveedores coinciden y 'contradictory' si discrepan."""
        contradictions = []
        for field in CONTRASTABLE:
            group = [c for c in claims if c["field"] == field]
            providers = {c["provider"] for c in group}
            if len(providers) < 2:
                continue
            values = {normalize_key(c["value"]) for c in group}
            if len(values) == 1:
                for c in group:
                    c["state"] = "multi_source"
            else:
                contradictions.append({"field": field,
                                       "values": [{"provider": c["provider"], "value": c["value"], "url": c["url"]}
                                                  for c in group]})
                for c in group:
                    c["state"] = "contradictory"
        return contradictions

    @staticmethod
    def _warnings(claims, results):
        w = []
        by = {c["field"]: c for c in claims if c["provider"] == "gbif"}
        k = by.get("kingdom")
        if k and normalize_key(k["value"]) != "plantae":
            w.append("GBIF clasifica este taxón en el reino %s, no en Plantae." % k["value"])
        rank = by.get("rank")
        if rank and str(rank["value"]).upper() != "SPECIES":
            w.append("La coincidencia es de rango %s, no de especie." % rank["value"])
        mq = by.get("match_quality")
        if mq and not str(mq["value"]).startswith("EXACT"):
            w.append("Coincidencia taxonómica no exacta: confirma que sea el taxón que buscas.")
        for r in results.values():
            if r.stale:
                w.append("%s no respondió; se muestran datos antiguos de la caché." % r.provider)
        return w

    # ---- resolución de nombres comunes ------------------------------
    @staticmethod
    def _is_plant_exact(r, q=None):
        """Coincidencia confiable: exacta, planta, nombre ACEPTADO (no sinónimo) y, si lo escrito parece un nombre común
        (minúscula inicial), de rango especie. Evita que 'papa' se quede con un género de hepáticas."""
        if not r or r.status != "found" or r.stale:
            return False
        f = {c["field"]: c["value"] for c in r.claims}
        if not str(f.get("match_quality", "")).startswith("EXACT") or str(f.get("kingdom", "")).casefold() != "plantae":
            return False
        if f.get("taxonomic_status") and str(f["taxonomic_status"]).upper() != "ACCEPTED":
            return False
        if q and str(f.get("rank", "")).upper() != "SPECIES" and q[:1].islower():
            return False
        return True

    def _verify(self, name):
        gbif = next((p for p in self.providers if p.name == "gbif"), None)
        return bool(gbif) and self._is_plant_exact(self._run_provider(gbif, name, False), name)

    def _resolve(self, q):
        try:
            return self.resolver.resolve(q, self._verify) if self.resolver else None
        except Exception:
            return None

    # ---- API principal -----------------------------------------------
    def research(self, query, refresh=False, save=True):
        ok, q, err = clean_query(query)
        if not ok:
            return {"ok": False, "status": "invalid_query", "error": err, "query": query if isinstance(query, str) else ""}
        results = self._run_all(q, refresh)
        resolved = None
        g = results.get("gbif")
        if g is not None and g.status in ("found", "not_found") and not self._is_plant_exact(g, q):
            cand = self._resolve(q)
            if cand:
                results = self._run_all(cand["name"], refresh)
                resolved = dict(cand, query=q)
        summary, claims, images, replace = {}, [], [], set()
        for name, r in results.items():
            degraded = r.status == "error" or r.stale
            summary[name] = {"status": r.status, "ok": not degraded, "error": r.error if (degraded or r.status == "not_found") else None,
                             "elapsed_ms": r.elapsed_ms, "cached": r.cached, "stale": r.stale}
            if r.status == "found":
                claims.extend(dict(c) for c in r.claims)
                images.extend(dict(i) for i in r.images)
                if not r.stale:
                    replace.add(name)
        errors = [n for n, s in summary.items() if not s["ok"]]
        found_any = bool(claims)  # solo fotos no es un hallazgo: sin datos taxonómicos ni descripción no hay planta confirmada
        core_names = [n for n in summary if n in ("gbif", "wikipedia")] or list(summary)
        if not found_any:
            # Si GBIF o Wikipedia respondieron (aunque sea "no existe"), es "no encontrado", no una caída (Commons puede fallar aparte).
            status = "not_found" if (not errors or any(summary[n]["ok"] for n in core_names)) else "failed"
        else:
            status = "partial" if errors else "complete"
        out = {"ok": found_any, "status": status, "query": q, "canonical_name": None, "record_id": None,
               "created": False, "providers": summary, "claims": claims, "images": images,
               "contradictions": [], "pending": [], "warnings": [], "resolved_from": resolved,
               "retrieved_at": now_iso()}
        if not found_any:
            return out
        out["contradictions"] = self._contrast(claims)
        canon = next((c["value"] for c in claims if c["field"] == "canonical_name"), None)
        out["canonical_name"] = canon or q
        out["warnings"] = self._warnings(claims, results)
        if resolved:
            out["warnings"].insert(0, "«%s» se resolvió a %s mediante %s y se verificó en GBIF; confirma que sea la planta que buscabas."
                                   % (q, resolved["name"], resolved["via"]))
        out["pending"] = [{"topic": t, "state": "unknown", "note": PENDING_NOTE} for t in PENDING_TOPICS]
        consult = {"at": now_iso(), "query": q,
                   "ok": sorted(n for n, s in summary.items() if s["ok"]),
                   "failed": {n: s["error"] for n, s in summary.items() if not s["ok"]}}
        if not save:  # evaluaciones: no contaminan la memoria científica
            return out
        rec, created = self.memory.upsert(normalize_key(canon or q), canon, q, claims, images,
                                          out["contradictions"], consult, replace)
        out["record_id"], out["created"] = rec["id"], created
        return out

    def identify(self, query):
        """Texto libre → taxón verificado (sin guardar nada): {ok, canonical, rank, genus, family, resolved_from}."""
        from data import clean_query
        ok, q, err = clean_query(query)
        gbif = next((p for p in self.providers if p.name == "gbif"), None)
        if not ok or gbif is None:
            return {"ok": False, "query": query, "error": err}
        r, resolved = self._run_provider(gbif, q, False), None
        if r.status in ("found", "not_found") and not self._is_plant_exact(r, q):
            cand = self._resolve(q)
            if cand:
                r, resolved = self._run_provider(gbif, cand["name"], False), dict(cand, query=q)
        if r.status != "found":
            return {"ok": False, "query": q, "error": r.error}
        f = {c["field"]: c["value"] for c in r.claims}
        canon, rank = f.get("canonical_name"), str(f.get("rank", "")).upper()
        genus = canon.split()[0] if canon and rank in ("SPECIES", "SUBSPECIES", "VARIETY") else (canon if rank == "GENUS" else None)
        family = canon if rank == "FAMILY" else f.get("family")
        return {"ok": bool(canon), "query": q, "canonical": canon, "rank": rank, "genus": genus, "family": family,
                "kingdom": f.get("kingdom"), "exact": self._is_plant_exact(r, canon or q), "resolved_from": resolved}

    def provider_pills(self):
        names = {"unknown": "sin consultar aún", "ok": "última consulta correcta", "error": "última consulta falló"}
        with self._lock:
            return ["%s: %s" % (h["label"], names[h["state"]]) for h in self.health.values()]
