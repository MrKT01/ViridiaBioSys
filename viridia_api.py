"""Endpoints de Viridia Core, enganchados al servidor 5.1 sin tocar los contratos existentes."""
import json
import os
import re

import config
from data import normalize_key

_core = None
_services = {}
commons_provider = None  # inyectable en pruebas
STATIC_JS = ("viridia_research.js", "viridia_phase2.js")


def get_core():
    global _core
    if _core is None:
        from core import ViridiaCore
        _core = ViridiaCore()
    return _core


def set_core(core):
    global _core
    _core = core


def svc():
    """Servicios persistentes, inicializados individualmente para tolerar inyección parcial en pruebas."""
    if "sem" not in _services:
        from semillero import Semillero
        _services["sem"] = Semillero()
    if "morph" not in _services:
        from morphology import MorphologyStore
        _services["morph"] = MorphologyStore()
    if "fb" not in _services or "store" not in _services:
        from evaluation import FeedbackStore, EvaluationStore
        _services.setdefault("fb", FeedbackStore())
        _services.setdefault("store", EvaluationStore())
    if "runner" not in _services:
        from evaluation import EvalRunner
        _services["runner"] = EvalRunner(get_core(), _services["store"], _services["fb"], image_stats=lambda: _services["sem"].stats())
    return _services


def set_services(**kw):
    _services.clear()
    _services.update(kw)


def _commons():
    from providers import CommonsProvider
    return commons_provider or CommonsProvider()


def _summary(r):
    return {"id": r["id"], "canonical_name": r.get("canonical_name"), "updated_at": r.get("updated_at"),
            "claims": len(r["claims"]), "consults": len(r["consults"]), "validation_state": r["validation_state"]}


def _species_item(r):
    gb = {c["field"]: c["value"] for c in r["claims"] if c["provider"] == "gbif"}
    desc = next((c["value"] for c in r["claims"] if c["field"] == "description"), None)
    canon = r.get("canonical_name") or ""
    common = next((q for q in r["queries"] if normalize_key(q) != normalize_key(canon)), "")
    return {"name": canon, "common": common or "sin nombre común registrado", "family": gb.get("family") or "No documentada",
            "type": gb.get("rank") or "Taxón", "description": desc or "Sin descripción en las fuentes consultadas.",
            "cultivation": "No documentado en las fuentes consultadas.", "pH": None,
            "source": "Memoria científica de Viridia (GBIF / Wikipedia)", "record_id": r["id"]}


def _json_body(h):
    try:
        d = json.loads(h.body().decode("utf-8"))
        if isinstance(d, dict):
            return d
    except ValueError:
        pass
    h.send_json({"error": "Solicitud inválida: se esperaba JSON."}, 400)
    return None


def handle_get(h, path, q, extra=None):
    """Devuelve True si atendió la ruta."""
    core = get_core()
    if path == "/api/status":
        d = {"ok": True, "version": config.VERSION, "memory_records": core.memory.count(),
             "providers": core.health, "provider_pills": core.provider_pills(),
             "morphology_samples": len(svc()["morph"].list_samples())}
        d.update(extra or {})
        h.send_json(d)
        return True
    if path == "/api/especies":
        term = q.get("q", [""])[0]
        h.send_json({"items": [_species_item(r) for r in core.memory.find(term)][:50]})
        return True
    if path == "/api/visuals":
        term = q.get("q", ["plant anatomy"])[0].strip() or "plant anatomy"
        try:
            imgs = _commons().search(term, 12)
        except Exception as e:
            h.send_json({"error": "Wikimedia Commons: %s" % getattr(e, "message", e)}, 502)
            return True
        items = [{"title": i["title"], "thumb": i["thumb"], "page": i["page"],
                  "artist": i.get("artist") or "", "license": i.get("license") or ""} for i in imgs]
        h.send_json({"items": items, "source": "Wikimedia Commons"})
        return True
    if path == "/api/memoria":
        term = q.get("q", [""])[0]
        h.send_json({"items": [_summary(r) for r in core.memory.find(term)][:100]})
        return True
    if path.startswith("/api/memoria/"):
        rec = core.memory.get(path.rsplit("/", 1)[-1])
        h.send_json(rec if rec else {"error": "Registro no encontrado."}, 200 if rec else 404)
        return True
    if path == "/api/semillero":
        h.send_json({"items": svc()["sem"].list(q.get("q", [""])[0])})
        return True
    if path == "/api/morphology/library":
        h.send_json({"items": svc()["morph"].list_samples(q.get("q", [""])[0])})
        return True
    if path.startswith("/api/morphology/image/"):
        p = svc()["morph"].image_path(path.rsplit("/", 1)[-1])
        if not p:
            h.send_json({"error": "Fotografía no encontrada."}, 404)
            return True
        with open(p, "rb") as f: b = f.read()
        h.send_response(200); h.send_header("Content-Type", "image/jpeg")
        h.send_header("Content-Length", str(len(b))); h.end_headers(); h.wfile.write(b)
        return True
    if path.startswith("/api/semillero/img/"):
        p = svc()["sem"].image_path(path.rsplit("/", 1)[-1])
        if not p:
            h.send_json({"error": "Imagen no encontrada."}, 404)
            return True
        with open(p, "rb") as f:
            b = f.read()
        ctype = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[p.rsplit(".", 1)[-1]]
        h.send_response(200)
        h.send_header("Content-Type", ctype)
        h.send_header("Content-Length", str(len(b)))
        h.end_headers()
        h.wfile.write(b)
        return True
    if path == "/api/evaluar/estado":
        h.send_json(svc()["runner"].status())
        return True
    if path == "/api/evaluar/historial":
        runs = svc()["store"].runs()
        h.send_json({"items": [{"id": r["id"], "at": r["at"], "score": r["score"], "delta_vs_previous": r["delta_vs_previous"],
                                "accuracy": r["metrics"]["accuracy"], "avg_latency_ms": r["metrics"]["avg_latency_ms"]}
                               for r in reversed(runs)]})
        return True
    if path == "/api/feedback/resumen":
        h.send_json(svc()["fb"].summary())
        return True
    m = re.match(r"^/interface/([\w.]+\.js)$", path)
    if m and m.group(1) in STATIC_JS:
        with open(os.path.join(config.ROOT, "interface", m.group(1)), "rb") as f:
            b = f.read()
        h.send_response(200)
        h.send_header("Content-Type", "application/javascript; charset=utf-8")
        h.send_header("Content-Length", str(len(b)))
        h.end_headers()
        h.wfile.write(b)
        return True
    return False


def handle_post(h, path):
    if path == "/api/research":
        d = _json_body(h)
        if d is None:
            return True
        res = get_core().research(d.get("query"), refresh=bool(d.get("refresh")))
        h.send_json({"error": res["error"]}, 400) if res["status"] == "invalid_query" else h.send_json(res)
        return True
    handlers = {"/api/semillero/buscar": _sem_buscar, "/api/semillero/archivar": _sem_archivar, "/api/semillero/rechazar": _sem_rechazar,
                "/api/semillero/subir": _sem_subir, "/api/semillero/eliminar": _sem_eliminar,
                "/api/morphology/analyze": _morph_analyze, "/api/morphology/library": _morph_upload,
                "/api/morphology/associate": _morph_associate, "/api/morphology/correct": _morph_correct,
                "/api/evaluar": _eval_start, "/api/feedback": _feedback}
    fn = handlers.get(path)
    if not fn:
        return False
    d = _json_body(h)
    if d is None:
        return True
    try:
        h.send_json(fn(d))
    except ValueError as e:  # SemilleroError y validaciones
        h.send_json({"error": str(e)}, 400)
    except Exception as e:
        h.send_json({"error": "No se pudo completar: %s" % e}, 502)
    return True


def _sem_buscar(d):
    """Conecta el sistema: texto libre → taxón verificado (GBIF/Wikipedia) → imágenes de semilla o reproducción para elegir."""
    from data import clean_query
    from seedsearch import find_candidates
    ok, typed, err = clean_query(d.get("query"))
    if not ok:
        raise ValueError(err)
    core, sem = get_core(), svc()["sem"]
    taxon = core.identify(typed)
    name = taxon["canonical"] if taxon.get("ok") else typed
    items, used, calls = find_candidates(_commons(), taxon, typed, sem.rejected(name), sem.archived_thumbs(name))
    note = ("Elige con «Sí» o «No» si cada imagen corresponde a la semilla o forma de reproducción de esta planta. "
            "«Sí» la archiva; «No» no vuelve a mostrarse.")
    return {"species": name, "taxon": taxon, "items": items, "queries_used": used, "note": note,
            "confirmed": bool(taxon.get("ok"))}


def _morph_analyze(d):
    from semillero import parse_data_url
    raw = parse_data_url(d.get("data_url"))
    result = svc()["morph"].analyze(raw, d.get("organ", "auto"))
    return {"ok": True, **result, "interpretation": "Descriptores visuales orientativos; no constituyen identificación taxonómica."}


def _morph_associate(d):
    """Asocia candidatos morfológicos con investigación taxonómica y extractos de Wikipedia."""
    analysis_id=str(d.get("analysis_id", ""))
    analysis=svc()["morph"].data.get("analyses", {}).get(analysis_id)
    if not analysis:
        raise ValueError("Primero realiza un análisis morfológico válido.")
    matches=svc()["morph"].classify(analysis.get("features", {}), analysis.get("organ", "auto"), limit=4)
    names=[]
    for m in matches:
        if m["species"] not in names: names.append(m["species"])
    if d.get("candidate"):
        candidate=str(d["candidate"]).strip()
        if candidate and candidate not in names: names.insert(0,candidate)
    if not names:
        return {"ok":True,"candidates":[],"note":"No hay ejemplos etiquetados. Añade fotografías confirmadas a la biblioteca para iniciar la asociación."}
    evidence=[]
    for name in names[:4]:
        research=get_core().research(name, refresh=bool(d.get("refresh")), save=False)
        wiki=next((c for c in research.get("claims",[]) if c.get("provider")=="wikipedia" and c.get("field")=="description"),None)
        gbif=next((c for c in research.get("claims",[]) if c.get("provider")=="gbif" and c.get("field")=="canonical_name"),None)
        match=next((m for m in matches if normalize_key(m["species"])==normalize_key(name)),None)
        evidence.append({"candidate":name,"similarity":match.get("similarity") if match else None,
                         "examples":match.get("examples",0) if match else 0,
                         "canonical_name":gbif.get("value") if gbif else research.get("canonical_name"),
                         "wikipedia":wiki.get("value") if wiki else None,
                         "wikipedia_url":wiki.get("url") if wiki else None,
                         "research_status":research.get("status"),
                         "warning":"Wikipedia es una fuente enciclopédica secundaria; la coincidencia morfológica no confirma identidad."})
    return {"ok":True,"candidates":evidence,"method":"ranking morfológico local + contraste taxonómico GBIF/Wikipedia","note":"La asociación aporta evidencia textual y taxonómica; no convierte la similitud visual en probabilidad ni confirma especie por sí sola."}


def _morph_correct(d):
    result=svc()["morph"].correct_analysis(d.get("analysis_id"),d.get("corrected_species"),d.get("note", ""))
    return {"ok":True,**result}

def _morph_upload(d):
    from semillero import parse_data_url
    item = svc()["morph"].add_sample(d.get("species"), parse_data_url(d.get("data_url")),
                                      d.get("organ", "auto"), d.get("note", ""))
    return {"ok": True, "item": item, "note": "Ejemplo etiquetado por el usuario; se incorpora a la comparación morfológica local."}


def _sem_rechazar(d):
    return {"ok": svc()["sem"].reject(d.get("species"), d.get("thumb"))}


def _sem_archivar(d):
    e, created = svc()["sem"].add_reference(d.get("species"), d.get("image"), d.get("mode"), d.get("note"))
    return {"ok": True, "created": created, "item": e}


def _sem_subir(d):
    from semillero import parse_data_url
    e = svc()["sem"].add_user_photo(d.get("species"), parse_data_url(d.get("data_url")), d.get("mode"), d.get("note"))
    return {"ok": True, "item": e}


def _sem_eliminar(d):
    return {"ok": svc()["sem"].delete(str(d.get("id", "")))}


def _eval_start(d):
    started = svc()["runner"].start(limit=d.get("limit"))
    return {"ok": True, "started": started, "note": None if started else "Ya hay una evaluación en curso."}


def _feedback(d):
    item = svc()["fb"].add(d.get("rating"), d.get("issue"), d.get("record_id"), d.get("query"), d.get("canonical_name"))
    return {"ok": True, "item": item}
