"""Evaluación y métrica de Viridia. Propone ajustes; nunca los aplica sola ni entrena nada."""
import json
import os
import threading
import time

import config
from data import now_iso, new_id, normalize_key
from memory import _atomic_write, _load

DEFAULT_CASES = os.path.join(config.ROOT, "datasets", "benchmark_es.json")
WEIGHTS = {"accuracy": 40, "false_positive_control": 15, "source_availability": 15, "speed": 10, "user_satisfaction": 10, "image_relevance": 10}
ISSUES = ("especie equivocada", "fotos irrelevantes", "datos incompletos", "demasiado lento", "otro")


def load_cases(path=None):
    with open(path or DEFAULT_CASES, "r", encoding="utf-8") as f:
        cases = json.load(f)["cases"]
    return [c for c in cases if isinstance(c.get("query"), str) and c["query"].strip()]


def evaluate_case(core, case):
    t0 = time.monotonic()
    r = core.research(case["query"], refresh=True, save=False)  # sin caché: mide el sistema real
    ms = int((time.monotonic() - t0) * 1000)
    provs = r.get("providers") or {}
    ok_ratio = (sum(1 for p in provs.values() if p["ok"]) / len(provs)) if provs else 0.0
    infra = r["status"] == "failed"  # todos los proveedores cayeron: no cuenta como acierto ni error
    expected = case.get("expected")
    got = r.get("canonical_name") if r.get("ok") else None
    if expected is None:
        correct = (not r.get("ok")) and not infra
    else:
        correct = bool(got) and normalize_key(got) in {normalize_key(e) for e in expected}
    return {"query": case["query"], "type": case.get("type", "scientific"), "expected": expected, "got": got,
            "status": r["status"], "correct": correct, "infra_failure": infra, "latency_ms": ms,
            "provider_ok_ratio": round(ok_ratio, 3), "providers": {n: p["ok"] for n, p in provs.items()},
            "resolved": bool(r.get("resolved_from"))}


def _rate(num, den):
    return round(num / den, 4) if den else None


def compute_metrics(results, feedback=None, image_stats=None):
    ev = [r for r in results if not r["infra_failure"]]
    pos = [r for r in ev if r["expected"] is not None]
    neg = [r for r in ev if r["expected"] is None]
    pos_found = [r for r in pos if r["got"]]
    by_type = {}
    for t in {r["type"] for r in pos}:
        sub = [r for r in pos if r["type"] == t]
        by_type[t] = _rate(sum(r["correct"] for r in sub), len(sub))
    prov = {}
    for r in results:
        for n, ok in r["providers"].items():
            a = prov.setdefault(n, [0, 0])
            a[0] += ok
            a[1] += 1
    lat = [r["latency_ms"] for r in results]
    res_used = [r for r in pos if r["resolved"]]
    m = {
        "cases_total": len(results), "cases_evaluated": len(ev), "infra_failures": len(results) - len(ev),
        "accuracy": _rate(sum(r["correct"] for r in pos), len(pos)),
        "coverage": _rate(len(pos_found), len(pos)),
        "precision_when_found": _rate(sum(r["correct"] for r in pos_found), len(pos_found)),
        "false_positive_rate": _rate(sum(not r["correct"] for r in neg), len(neg)),
        "accuracy_by_type": by_type,
        "resolver_accuracy": _rate(sum(r["correct"] for r in res_used), len(res_used)),
        "source_availability": _rate(sum(r["provider_ok_ratio"] for r in results), len(results)),
        "provider_ok_rate": {n: _rate(a, b) for n, (a, b) in prov.items()},
        "avg_latency_ms": int(sum(lat) / len(lat)) if lat else None,
        "max_latency_ms": max(lat) if lat else None,
        "user_satisfaction": (feedback or {}).get("satisfaction"),
        "user_feedback_n": (feedback or {}).get("n", 0),
        "image_precision": (image_stats or {}).get("precision"),
        "image_feedback_n": (image_stats or {}).get("n", 0),
    }
    return m


def score(m):
    """Puntuación 0-100: suma ponderada de componentes disponibles, reponderada si falta alguno."""
    comp = {}
    if m["accuracy"] is not None:
        comp["accuracy"] = m["accuracy"]
    if m["false_positive_rate"] is not None:
        comp["false_positive_control"] = 1 - m["false_positive_rate"]
    if m["source_availability"] is not None:
        comp["source_availability"] = m["source_availability"]
    if m["avg_latency_ms"] is not None:
        comp["speed"] = max(0.0, min(1.0, (15000 - m["avg_latency_ms"]) / 11000))  # ≤4 s = 1; ≥15 s = 0
    if m["user_satisfaction"] is not None and m["user_feedback_n"] >= 5:
        comp["user_satisfaction"] = m["user_satisfaction"]
    if m.get("image_precision") is not None and m.get("image_feedback_n", 0) >= 5:
        comp["image_relevance"] = m["image_precision"]
    if not comp:
        return None, {}
    total_w = sum(WEIGHTS[k] for k in comp)
    value = sum(comp[k] * WEIGHTS[k] for k in comp) / total_w * 100
    return round(value, 1), {k: {"value": round(v, 3), "weight": WEIGHTS[k]} for k, v in comp.items()}


ISSUE_ADVICE = {
    "especie equivocada": "Revisar la resolución de nombres: mostrar candidatos para elegir en vez de aceptar el primero.",
    "fotos irrelevantes": "Buscar imágenes en Commons con el nombre científico resuelto y filtrar por categoría de la especie.",
    "datos incompletos": "Incorporar fuentes adicionales (POWO, literatura) para los campos que hoy salen 'no documentado'.",
    "demasiado lento": "Reducir tiempo de espera por proveedor o ampliar la caché.",
}


def recommendations(m, feedback=None):
    recs = []

    def add(area, evidence, proposal):
        recs.append({"area": area, "evidence": evidence, "proposal": proposal, "status": "propuesta: requiere tu aprobación"})
    t = m["accuracy_by_type"]
    if t.get("common") is not None and t["common"] < 0.7:
        add("Nombres comunes", "acierto %.0f%%" % (t["common"] * 100),
            "Añadir una segunda fuente de nombres comunes (p. ej. Wikidata) o mostrar candidatos para elegir.")
    if t.get("scientific") is not None and t["scientific"] < 0.9:
        add("Nombres científicos", "acierto %.0f%%" % (t["scientific"] * 100),
            "Revisar la coincidencia con GBIF (sinónimos, nombres aceptados) y añadir POWO como segunda fuente.")
    if m["false_positive_rate"]:
        add("Falsos positivos", "%.0f%% de las consultas absurdas devolvieron resultado" % (m["false_positive_rate"] * 100),
            "Endurecer la verificación: exigir GBIF exacto para aceptar un resultado como especie.")
    for n, rate in m["provider_ok_rate"].items():
        if rate is not None and rate < 0.9:
            add("Proveedor " + n, "respondió bien en %.0f%% de las consultas" % (rate * 100),
                "Aumentar el tiempo de espera o añadir un reintento para este proveedor.")
    if m["avg_latency_ms"] and m["avg_latency_ms"] > 8000:
        add("Velocidad", "promedio %.1f s por consulta" % (m["avg_latency_ms"] / 1000),
            "Ampliar la caché o consultar primero GBIF y el resto solo si hace falta.")
    for issue, n in sorted(((feedback or {}).get("by_issue") or {}).items(), key=lambda kv: -kv[1]):
        if n >= 2 and issue in ISSUE_ADVICE:
            add("Tus calificaciones: " + issue, "%d reportes" % n, ISSUE_ADVICE[issue])
    if m.get("image_precision") is not None and m.get("image_feedback_n", 0) >= 5 and m["image_precision"] < 0.6:
        add("Imágenes del semillero", "solo %.0f%% de las propuestas fueron aprobadas por ti" % (m["image_precision"] * 100),
            "Endurecer el filtro botánico de Commons y buscar primero con el nombre científico confirmado.")
    if m["infra_failures"]:
        add("Conexión", "%d casos sin ningún proveedor disponible (no cuentan en la puntuación)" % m["infra_failures"],
            "Repite la evaluación con mejor conexión.")
    if not recs:
        recs.append({"area": "Sin ajustes", "evidence": "ningún umbral superado", "status": "informativo",
                     "proposal": "Con estos casos no hay ajustes sugeridos. Añade casos más difíciles a datasets/benchmark_es.json."})
    return recs


class FeedbackStore:
    """Calificaciones del usuario. Son opiniones: no se usan como etiquetas verdaderas."""
    def __init__(self, path=None):
        self.path = path or os.path.join(config.DB_DIR, "feedback.json")
        self._lock = threading.RLock()
        self.data, _ = _load(self.path, {"items": []})
        self.data.setdefault("items", [])

    def add(self, rating, issue=None, record_id=None, query=None, canonical_name=None):
        if rating not in ("up", "down"):
            raise ValueError("La calificación debe ser 'up' o 'down'.")
        if rating == "down" and issue not in ISSUES:
            raise ValueError("Indica qué falló.")
        item = {"id": new_id("fb"), "at": now_iso(), "rating": rating, "issue": issue if rating == "down" else None,
                "record_id": record_id, "query": str(query or "")[:120], "canonical_name": canonical_name,
                "label_status": "opinion_del_usuario_sin_verificar"}
        with self._lock:
            self.data["items"].append(item)
            self.data["items"] = self.data["items"][-2000:]
            _atomic_write(self.path, self.data)
        return item

    def summary(self):
        with self._lock:
            items = list(self.data["items"])
        up = sum(1 for i in items if i["rating"] == "up")
        issues = {}
        for i in items:
            if i["issue"]:
                issues[i["issue"]] = issues.get(i["issue"], 0) + 1
        return {"n": len(items), "up": up, "down": len(items) - up, "by_issue": issues,
                "satisfaction": _rate(up, len(items))}


class EvaluationStore:
    def __init__(self, path=None):
        self.path = path or os.path.join(config.DB_DIR, "evaluations.json")
        self._lock = threading.RLock()
        self.data, _ = _load(self.path, {"runs": []})
        self.data.setdefault("runs", [])

    def add(self, run):
        with self._lock:
            self.data["runs"].append(run)
            self.data["runs"] = self.data["runs"][-30:]
            _atomic_write(self.path, self.data)

    def runs(self):
        with self._lock:
            return list(self.data["runs"])


class EvalRunner:
    def __init__(self, core, store, feedback, cases_path=None, image_stats=None):
        self.core, self.store, self.feedback = core, store, feedback
        self.image_stats = image_stats
        self.cases_path = cases_path
        self._lock = threading.Lock()
        self._state = {"running": False, "done": 0, "total": 0, "current": None, "error": None, "result": None}

    def status(self):
        with self._lock:
            return dict(self._state)

    def start(self, limit=None, blocking=False):
        with self._lock:
            if self._state["running"]:
                return False
            self._state = {"running": True, "done": 0, "total": 0, "current": None, "error": None, "result": None}
        if blocking:
            self._run(limit)
        else:
            threading.Thread(target=self._run, args=(limit,), daemon=True).start()
        return True

    def _set(self, **kw):
        with self._lock:
            self._state.update(kw)

    def _run(self, limit):
        try:
            cases = load_cases(self.cases_path)
            if limit:
                cases = cases[:int(limit)]
            self._set(total=len(cases))
            results = []
            for i, c in enumerate(cases):
                self._set(current=c["query"])
                results.append(evaluate_case(self.core, c))
                self._set(done=i + 1)
            fb = self.feedback.summary()
            m = compute_metrics(results, fb, self.image_stats() if self.image_stats else None)
            sc, comp = score(m)
            prev = next((r for r in reversed(self.store.runs()) if r.get("score") is not None), None)
            run = {"id": new_id("ev"), "at": now_iso(), "version": config.VERSION, "metrics": m, "score": sc,
                   "components": comp, "delta_vs_previous": round(sc - prev["score"], 1) if (sc is not None and prev) else None,
                   "recommendations": recommendations(m, fb), "cases": results}
            self.store.add(run)
            self._set(result=run)
        except Exception as e:
            self._set(error="%s: %s" % (type(e).__name__, e))
        finally:
            self._set(running=False, current=None)
