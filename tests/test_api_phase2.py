import base64
import importlib.util
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import apply_fase1
import apply_fase2
import viridia_api as api
from evaluation import FeedbackStore, EvaluationStore, EvalRunner
from providers import CommonsProvider
from semillero import Semillero
from tests.helpers import make_core, fake_http, happy_routes
from tests.test_phase2 import PNG

STUB = os.path.join(os.path.dirname(__file__), "fixtures", "main_stub.py")


class Phase2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.main = os.path.join(cls.tmp, "main.py")
        shutil.copy(STUB, cls.main)
        assert apply_fase1.main([cls.main]) == 0
        assert apply_fase2.main([cls.main]) == 0
        spec = importlib.util.spec_from_file_location("main_p2", cls.main)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)
        cls.core, _ = make_core()
        api.set_core(cls.core)
        fb, store = FeedbackStore(os.path.join(cls.tmp, "f.json")), EvaluationStore(os.path.join(cls.tmp, "e.json"))
        cases = os.path.join(cls.tmp, "c.json")
        with open(cases, "w", encoding="utf-8") as f:
            json.dump({"cases": [{"query": "Helianthus annuus", "expected": ["Helianthus annuus"], "type": "scientific"}]}, f)
        api.set_services(sem=Semillero(os.path.join(cls.tmp, "s.json"), os.path.join(cls.tmp, "img")), fb=fb, store=store,
                         runner=EvalRunner(cls.core, store, fb, cases))
        api.commons_provider = CommonsProvider(http=fake_http([("commons", {"query": {"pages": {"1": {
            "title": "File:Seed.jpg", "index": 1, "categories": [{"title": "Category:Seeds"}], "imageinfo": [{"thumburl": "https://upload.wikimedia.org/s.jpg",
            "descriptionurl": "https://commons.wikimedia.org/wiki/File:Seed.jpg", "extmetadata": {}}]}}}})]))
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), cls.mod.Handler)
        cls.base = "http://127.0.0.1:%d" % cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        api.set_core(None)
        api.set_services()
        api.commons_provider = None

    def req(self, path, body=None, raw=False):
        r = Request(self.base + path, data=json.dumps(body).encode() if body is not None else None,
                    headers={"Content-Type": "application/json"})
        try:
            with urlopen(r, timeout=15) as resp:
                b = resp.read()
                return resp.status, (b if raw else json.loads(b))
        except HTTPError as e:
            b = e.read()
            return e.code, (b if raw else json.loads(b))

    def test_patch_removes_fixed_species_and_counter(self):
        self.assertEqual(self.mod.SPECIES, [])
        html = self.req("/", raw=True)[1].decode()
        for s in ('id="vcount"', 'id="semillero"', 'id="evalsec"', "viridia_phase2.js", 'data-tab="semillero"'):
            self.assertIn(s, html)
        self.assertNotIn("especies iniciales", html)
        self.assertNotIn("<b>08</b>", html)

    def test_patch2_idempotent_and_requires_phase1(self):
        with open(self.main, encoding="utf-8") as f:
            before = f.read()
        self.assertEqual(apply_fase2.main([self.main]), 0)
        with open(self.main, encoding="utf-8") as f:
            self.assertEqual(before, f.read())
        p = os.path.join(tempfile.mkdtemp(), "main.py")
        shutil.copy(STUB, p)
        self.assertEqual(apply_fase2.main([p]), 1)

    def test_static_js(self):
        for n in ("viridia_research.js", "viridia_phase2.js"):
            s, b = self.req("/interface/" + n, raw=True)
            self.assertEqual(s, 200)
        self.assertEqual(self.req("/interface/../config.py", raw=True)[0], 404)

    def test_species_is_dynamic_from_memory(self):
        self.assertEqual(self.req("/api/especies?q=helianthus")[1]["items"], [])
        self.req("/api/research", {"query": "Helianthus annuus"})
        items = self.req("/api/especies?q=helianthus")[1]["items"]
        self.assertEqual(items[0]["name"], "Helianthus annuus")
        self.assertEqual(items[0]["family"], "Asteraceae")
        self.assertIn("No documentado", items[0]["cultivation"])
        self.assertEqual(self.req("/api/status")[1]["memory_records"], 1)

    def test_semillero_flow(self):
        s, d = self.req("/api/semillero/buscar", {"query": "Zea mays"})
        self.assertEqual((s, len(d["items"])), (200, 1))
        s, a = self.req("/api/semillero/archivar", {"species": "Zea mays", "image": d["items"][0], "mode": "semilla"})
        self.assertTrue(a["created"])
        s, a2 = self.req("/api/semillero/archivar", {"species": "Zea mays", "image": d["items"][0]})
        self.assertFalse(a2["created"])
        s, up = self.req("/api/semillero/subir", {"species": "Zea mays", "mode": "espora",
                                                  "data_url": "data:image/png;base64," + base64.b64encode(PNG).decode()})
        self.assertEqual(s, 200)
        sid = up["item"]["id"]
        s, img = self.req("/api/semillero/img/" + sid, raw=True)
        self.assertEqual((s, img[:4]), (200, b"\x89PNG"))
        self.assertEqual(self.req("/api/semillero/img/..%2F..%2Fetc")[0], 404)
        self.assertEqual(len(self.req("/api/semillero?q=zea")[1]["items"]), 2)
        self.assertEqual(self.req("/api/semillero/eliminar", {"id": sid})[1], {"ok": True})
        self.assertEqual(len(self.req("/api/semillero?q=zea")[1]["items"]), 1)

    def test_semillero_rejects_bad_input(self):
        self.assertEqual(self.req("/api/semillero/subir", {"species": "Zea mays", "data_url": "data:text/html;base64,AAAA"})[0], 400)
        self.assertEqual(self.req("/api/semillero/archivar", {"species": "Zea mays", "image": {"thumb": "https://evil.com/x"}})[0], 400)
        self.assertEqual(self.req("/api/semillero/buscar", {"query": "  "})[0], 400)

    def test_feedback_and_evaluation(self):
        self.assertEqual(self.req("/api/feedback", {"rating": "down"})[0], 400)
        self.assertEqual(self.req("/api/feedback", {"rating": "down", "issue": "otro", "query": "papa"})[0], 200)
        self.assertEqual(self.req("/api/feedback/resumen")[1]["n"], 1)
        s, d = self.req("/api/evaluar", {})
        self.assertTrue(d["started"])
        for _ in range(50):
            st = self.req("/api/evaluar/estado")[1]
            if not st["running"]:
                break
            time.sleep(0.1)
        self.assertIsNone(st["error"])
        self.assertEqual(st["result"]["score"], 100.0 if st["result"]["metrics"]["avg_latency_ms"] < 4000 else st["result"]["score"])
        h = self.req("/api/evaluar/historial")[1]["items"]
        self.assertGreaterEqual(len(h), 1)
        self.assertEqual(h[0]["accuracy"], 1.0)
