import importlib.util
import json
import os
import py_compile
import shutil
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import viridia_api as api_v2
import apply_fase1
from tests.helpers import make_core

STUB = os.path.join(os.path.dirname(__file__), "fixtures", "main_stub.py")


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class PatchAndApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.main = os.path.join(cls.tmp, "main.py")
        shutil.copy(STUB, cls.main)
        assert apply_fase1.main([cls.main]) == 0
        cls.mod = load_module(cls.main, "main_patched")
        cls.core, _ = make_core()
        api_v2.set_core(cls.core)
        from providers import CommonsProvider
        from tests.helpers import fake_http, happy_routes
        api_v2.commons_provider = CommonsProvider(http=fake_http(happy_routes()))
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), cls.mod.Handler)
        cls.base = "http://127.0.0.1:%d" % cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        api_v2.set_core(None)
        api_v2.commons_provider = None

    def req(self, path, body=None):
        r = Request(self.base + path, data=json.dumps(body).encode() if body is not None else None,
                    headers={"Content-Type": "application/json"})
        try:
            with urlopen(r, timeout=10) as resp:
                return resp.status, resp.read()
        except HTTPError as e:
            return e.code, e.read()

    def test_patch_compiles_and_backs_up(self):
        py_compile.compile(self.main, doraise=True)
        self.assertTrue(any(n.startswith("main_pre_fase1_") for n in os.listdir(os.path.join(self.tmp, "backups"))))

    def test_patch_idempotent(self):
        with open(self.main, encoding="utf-8") as f:
            before = f.read()
        self.assertEqual(apply_fase1.main([self.main]), 0)
        with open(self.main, encoding="utf-8") as f:
            self.assertEqual(before, f.read())

    def test_patch_aborts_when_anchor_missing(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "main.py")
        with open(STUB, encoding="utf-8") as f:
            src = f.read().replace('<button data-tab="records">Registros</button>', "")
        with open(p, "w", encoding="utf-8") as f:
            f.write(src)
        self.assertEqual(apply_fase1.main([p]), 1)
        with open(p, encoding="utf-8") as f:
            self.assertEqual(f.read(), src)
        self.assertFalse(os.path.exists(os.path.join(d, "backups")))

    def test_existing_routes_untouched(self):
        s, b = self.req("/health")
        self.assertEqual((s, json.loads(b)["version"]), (200, "5.1"))
        s, b = self.req("/api/observaciones", {"species": "x"})
        self.assertEqual(s, 201)
        self.assertEqual(self.req("/api/no-existe")[0], 404)

    def test_page_has_panel_and_real_status(self):
        s, b = self.req("/")
        html = b.decode()
        self.assertIn('id="research"', html)
        self.assertIn('data-tab="research"', html)
        self.assertIn("/interface/viridia_research.js", html)
        self.assertNotIn("GBIF: disponible", html)
        self.assertIn("provider_pills", html)

    def test_js_served(self):
        s, b = self.req("/interface/viridia_research.js")
        self.assertEqual(s, 200)
        self.assertIn(b"vResearch", b)

    def test_status_endpoint(self):
        s, b = self.req("/api/status")
        d = json.loads(b)
        self.assertEqual(s, 200)
        self.assertIn("openai", d)
        self.assertIn("plantnet", d)
        self.assertEqual(len(d["provider_pills"]), 3)

    def test_research_endpoint_and_memory_roundtrip(self):
        s, b = self.req("/api/research", {"query": "Helianthus annuus"})
        d = json.loads(b)
        self.assertEqual((s, d["status"]), (200, "complete"))
        s, b = self.req("/api/memoria?q=helianthus")
        items = json.loads(b)["items"]
        self.assertEqual(len(items), 1)
        s, b = self.req("/api/memoria/" + items[0]["id"])
        self.assertEqual(json.loads(b)["canonical_name"], "Helianthus annuus")
        self.assertEqual(self.req("/api/memoria/rec_inexistente")[0], 404)

    def test_research_empty_and_bad_json(self):
        s, b = self.req("/api/research", {"query": "  "})
        self.assertEqual(s, 400)
        self.assertIn("error", json.loads(b))
        r = Request(self.base + "/api/research", data=b"no json", headers={"Content-Type": "application/json"})
        with self.assertRaises(HTTPError) as cm:
            urlopen(r, timeout=10)
        self.assertEqual(cm.exception.code, 400)

    def test_visuals_contract_clean_and_images_only(self):
        s, b = self.req("/api/visuals?q=brocoli")
        d = json.loads(b)
        self.assertEqual(s, 200)
        self.assertEqual(d["source"], "Wikimedia Commons")
        self.assertEqual({"title", "thumb", "page", "artist", "license"}, set(d["items"][0]))
        self.assertEqual([i["title"] for i in d["items"]], ["A.jpg", "B.jpg"])
        self.assertNotIn("<", json.dumps(d))
