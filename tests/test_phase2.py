import base64
import json
import os
import tempfile
import unittest

from evaluation import (FeedbackStore, EvaluationStore, EvalRunner, compute_metrics, score, recommendations,
                        evaluate_case, load_cases)
from semillero import Semillero, SemilleroError, parse_data_url
from tests.helpers import *

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50
JPG = b"\xff\xd8\xff\xe0" + b"0" * 50
IMG = {"title": "Seed.jpg", "thumb": "https://upload.wikimedia.org/s.jpg", "page": "https://commons.wikimedia.org/wiki/File:Seed.jpg",
       "artist": "Ana", "license": "CC BY"}


class SemilleroTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.s = Semillero(os.path.join(d, "s.json"), os.path.join(d, "img"))
        self.d = d

    def test_reference_saved_with_provenance_and_dedup(self):
        e, created = self.s.add_reference("Zea mays", IMG, "semilla")
        self.assertTrue(created)
        self.assertEqual(e["state"], "secondary_reference")
        self.assertFalse(e["image"]["verified_species"])
        self.assertEqual(e["reproduction"], {"mode": "semilla", "state": "user_observation"})
        _, again = self.s.add_reference("zea  mays", IMG)
        self.assertFalse(again)
        self.assertEqual(len(self.s.list("zea")), 1)

    def test_reference_rejects_foreign_urls(self):
        for bad in ({**IMG, "thumb": "https://evil.com/x.jpg"}, {**IMG, "page": "http://x"}, None, {}):
            with self.assertRaises(SemilleroError):
                self.s.add_reference("Zea mays", bad)

    def test_no_reproduction_means_not_documented(self):
        e, _ = self.s.add_reference("Zea mays", IMG)
        self.assertIsNone(e["reproduction"])

    def test_invalid_inputs(self):
        with self.assertRaises(SemilleroError):
            self.s.add_reference("", IMG)
        with self.assertRaises(SemilleroError):
            self.s.add_reference("Zea mays", IMG, mode="magia")
        with self.assertRaises(SemilleroError):
            self.s.add_reference("Zea mays", IMG, note="x" * 501)

    def test_user_photo_roundtrip_persist_delete(self):
        e = self.s.add_user_photo("Zea mays", JPG, "semilla", "mi maíz")
        self.assertEqual(e["state"], "user_observation")
        self.assertTrue(os.path.exists(self.s.image_path(e["id"])))
        again = Semillero(self.s.path, self.s.img_dir)
        self.assertEqual(len(again.list()), 1)
        self.assertTrue(again.delete(e["id"]))
        self.assertEqual(again.list(), [])
        self.assertFalse(os.listdir(again.img_dir))
        self.assertFalse(again.delete(e["id"]))

    def test_user_photo_validation(self):
        with self.assertRaises(SemilleroError):
            self.s.add_user_photo("x y", b"<html>no es imagen</html>")
        with self.assertRaises(SemilleroError):
            self.s.add_user_photo("x y", JPG + b"0" * (4 * 1024 * 1024))
        self.assertIsNone(self.s.image_path("../../etc/passwd"))

    def test_data_url(self):
        ok = "data:image/png;base64," + base64.b64encode(PNG).decode()
        self.assertEqual(parse_data_url(ok), PNG)
        for bad in ("data:text/html;base64,AAAA", "data:image/png;base64,@@@", "", None):
            with self.assertRaises(SemilleroError):
                parse_data_url(bad)


def bench_core():
    def gmatch(url):
        return GBIF_MATCH if "Helianthus" in url else {"matchType": "NONE"}

    def wiki(url):
        return WIKI_MISSING if "generator=search" in url else (WIKI_OK if "Helianthus" in url else WIKI_MISSING)
    routes = [("/species/match", gmatch), ("/species/search", {"results": []}), ("/species/9206251", GBIF_DETAIL),
              ("es.wikipedia.org", wiki), ("commons", COMMONS_OK)]
    return make_core(routes)[0]


class EvaluationTests(unittest.TestCase):
    CASES = [{"query": "Helianthus annuus", "expected": ["Helianthus annuus"], "type": "scientific"},
             {"query": "Planta falsa", "expected": ["Solanum tuberosum"], "type": "common"},
             {"query": "xqzvkwj", "expected": None, "type": "negative"}]

    def results(self):
        core = bench_core()
        return [evaluate_case(core, c) for c in self.CASES]

    def test_case_scoring(self):
        r = self.results()
        self.assertTrue(r[0]["correct"])
        self.assertFalse(r[1]["correct"])
        self.assertTrue(r[2]["correct"])  # consulta absurda sin resultado = acierto

    def test_evaluation_does_not_pollute_memory(self):
        core = bench_core()
        evaluate_case(core, self.CASES[0])
        self.assertEqual(core.memory.count(), 0)

    def test_metrics_score_and_recommendations(self):
        m = compute_metrics(self.results())
        self.assertEqual(m["accuracy"], 0.5)
        self.assertEqual(m["false_positive_rate"], 0.0)
        self.assertEqual(m["accuracy_by_type"], {"scientific": 1.0, "common": 0.0})
        sc, comp = score(m)
        self.assertTrue(0 < sc < 100)
        self.assertNotIn("user_satisfaction", comp)  # sin calificaciones suficientes
        areas = [r["area"] for r in recommendations(m)]
        self.assertIn("Nombres comunes", areas)
        self.assertTrue(all("aprobación" in r["status"] or r["status"] == "informativo" for r in recommendations(m)))

    def test_perfect_system_gets_no_adjustments(self):
        m = compute_metrics([{"query": "a", "type": "scientific", "expected": ["A"], "got": "A", "status": "complete", "correct": True,
                              "infra_failure": False, "latency_ms": 1000, "provider_ok_ratio": 1.0, "providers": {"gbif": True},
                              "resolved": False}])
        self.assertEqual(score(m)[0], 100.0)
        self.assertEqual(recommendations(m)[0]["area"], "Sin ajustes")

    def test_infra_failures_excluded(self):
        r = {"query": "a", "type": "scientific", "expected": ["A"], "got": None, "status": "failed", "correct": False,
             "infra_failure": True, "latency_ms": 100, "provider_ok_ratio": 0.0, "providers": {"gbif": False}, "resolved": False}
        m = compute_metrics([r])
        self.assertEqual((m["accuracy"], m["infra_failures"]), (None, 1))
        self.assertTrue(any(x["area"] == "Conexión" for x in recommendations(m)))

    def test_feedback_validation_and_summary(self):
        fb = FeedbackStore(os.path.join(tempfile.mkdtemp(), "f.json"))
        with self.assertRaises(ValueError):
            fb.add("meh")
        with self.assertRaises(ValueError):
            fb.add("down")
        fb.add("up")
        i = fb.add("down", "fotos irrelevantes", query="papa")
        self.assertEqual(i["label_status"], "opinion_del_usuario_sin_verificar")
        s = fb.summary()
        self.assertEqual((s["n"], s["up"], s["satisfaction"]), (2, 1, 0.5))
        self.assertEqual(s["by_issue"], {"fotos irrelevantes": 1})

    def test_issue_feedback_drives_recommendation(self):
        m = compute_metrics(self.results())
        recs = recommendations(m, {"by_issue": {"fotos irrelevantes": 3}, "satisfaction": 0.4, "n": 6})
        self.assertTrue(any("fotos irrelevantes" in r["area"] for r in recs))

    def test_runner_end_to_end_and_delta(self):
        d = tempfile.mkdtemp()
        cp = os.path.join(d, "cases.json")
        with open(cp, "w", encoding="utf-8") as f:
            json.dump({"cases": self.CASES}, f)
        store = EvaluationStore(os.path.join(d, "e.json"))
        runner = EvalRunner(bench_core(), store, FeedbackStore(os.path.join(d, "f.json")), cp)
        self.assertTrue(runner.start(blocking=True))
        st = runner.status()
        self.assertFalse(st["running"])
        self.assertIsNone(st["error"])
        self.assertEqual(st["done"], 3)
        self.assertIsNone(st["result"]["delta_vs_previous"])
        runner.start(blocking=True)
        self.assertEqual(runner.status()["result"]["delta_vs_previous"], 0.0)
        self.assertEqual(len(EvaluationStore(store.path).runs()), 2)

    def test_default_benchmark_is_valid(self):
        cases = load_cases()
        self.assertGreaterEqual(len(cases), 15)
        self.assertTrue(any(c["expected"] is None for c in cases))
        self.assertTrue(all(c["type"] in ("scientific", "common", "negative") for c in cases))
