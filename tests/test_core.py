import unittest

from providers.base import ProviderError
from core import ViridiaCore
from tests.helpers import *


class CoreTests(unittest.TestCase):
    def test_correct_query(self):
        core, _ = make_core()
        r = core.research("Helianthus annuus")
        self.assertEqual((r["ok"], r["status"]), (True, "complete"))
        self.assertEqual(r["canonical_name"], "Helianthus annuus")
        self.assertTrue(r["created"] and r["record_id"])
        self.assertEqual(set(r["providers"]), {"gbif", "wikipedia", "commons"})
        for c in r["claims"]:
            for k in ("value", "provider", "url", "retrieved_at", "method", "confidence", "state", "validation"):
                self.assertIn(k, c)
        self.assertEqual(len(r["images"]), 2)
        self.assertEqual({p["topic"] for p in r["pending"]} >= {"Anatomía y morfología"}, True)
        self.assertTrue(all(p["state"] == "unknown" for p in r["pending"]))
        self.assertEqual(core.memory.count(), 1)

    def test_empty_and_invalid_queries(self):
        core, _ = make_core(calls=(calls := []))
        for q in ("", "   ", None, 5, "x" * 500, "a\x00b"):
            r = core.research(q)
            self.assertEqual(r["status"], "invalid_query", repr(q))
            self.assertFalse(r["ok"])
        self.assertEqual(calls, [])
        self.assertEqual(core.memory.count(), 0)

    def test_nonexistent_species(self):
        routes = [("/species/match", {"matchType": "NONE"}), ("wikipedia", WIKI_MISSING), ("commons", {"batchcomplete": ""})]
        core, _ = make_core(routes)
        r = core.research("Planta inexistentia")
        self.assertEqual((r["ok"], r["status"]), (False, "not_found"))
        self.assertEqual(core.memory.count(), 0)

    def test_connection_error_all_providers(self):
        err = ProviderError("network", "Sin conexión")
        core, _ = make_core([("gbif", err), ("wikipedia", err), ("commons", err)])
        r = core.research("Helianthus annuus")
        self.assertEqual((r["ok"], r["status"]), (False, "failed"))
        self.assertTrue(all(not p["ok"] and p["error"] for p in r["providers"].values()))
        self.assertEqual(core.memory.count(), 0)
        self.assertTrue(all("falló" in p for p in core.provider_pills()))

    def test_one_provider_down_still_works_and_names_it(self):
        routes = [("/species/match", GBIF_MATCH), ("/species/9206251", GBIF_DETAIL),
                  ("wikipedia", ProviderError("timeout", "Tiempo de espera agotado")), ("commons", COMMONS_OK)]
        core, _ = make_core(routes)
        r = core.research("Helianthus annuus")
        self.assertEqual((r["ok"], r["status"]), (True, "partial"))
        self.assertFalse(r["providers"]["wikipedia"]["ok"])
        self.assertIn("Tiempo", r["providers"]["wikipedia"]["error"])
        self.assertTrue(r["providers"]["gbif"]["ok"])
        self.assertEqual(core.memory.count(), 1)

    def test_gbif_down_uses_query_as_key_and_does_not_invent_taxonomy(self):
        routes = [("gbif", ProviderError("http", "HTTP 503")), ("wikipedia", WIKI_OK), ("commons", COMMONS_OK)]
        core, _ = make_core(routes)
        r = core.research("helianthus annuus")
        self.assertEqual(r["status"], "partial")
        self.assertNotIn("family", {c["field"] for c in r["claims"]})
        self.assertEqual(r["canonical_name"], "helianthus annuus")

    def test_incomplete_data(self):
        routes = [("/species/match", {"usageKey": 7, "matchType": "EXACT", "canonicalName": "Foo bar"}),
                  ("/species/7", {}), ("wikipedia", WIKI_MISSING), ("commons", {"batchcomplete": ""})]
        core, _ = make_core(routes)
        r = core.research("Foo bar")
        self.assertTrue(r["ok"])
        self.assertNotIn("family", {c["field"] for c in r["claims"]})

    def test_persistence_after_restart_and_retrieval(self):
        core, tmp = make_core()
        rid = core.research("Helianthus annuus")["record_id"]
        core2, _ = make_core(tmp=tmp)
        self.assertEqual(core2.memory.get(rid)["canonical_name"], "Helianthus annuus")
        self.assertEqual(len(core2.memory.find("annuus")), 1)

    def test_no_duplicates_on_repeat_and_alias_query(self):
        core, _ = make_core()
        a = core.research("Helianthus annuus")
        b = core.research("  HELIANTHUS   annuus ", refresh=True)
        self.assertEqual(a["record_id"], b["record_id"])
        self.assertFalse(b["created"])
        self.assertEqual(core.memory.count(), 1)
        rec = core.memory.get(a["record_id"])
        self.assertEqual(len(rec["consults"]), 2)
        self.assertEqual(len([c for c in rec["claims"] if c["field"] == "family"]), 1)

    def test_cache_hit_avoids_network(self):
        calls = []
        core, _ = make_core(calls=calls)
        core.research("Helianthus annuus")
        n = len(calls)
        r = core.research("Helianthus annuus")
        self.assertEqual(len(calls), n)
        self.assertTrue(all(p["cached"] for p in r["providers"].values()))

    def test_stale_cache_fallback_when_provider_fails(self):
        calls = []
        core, tmp = make_core(calls=calls, ttl_hours=0)  # caché siempre vencida
        core.research("Helianthus annuus")
        err = ProviderError("network", "Sin conexión")
        core2, _ = make_core([("gbif", err), ("wikipedia", WIKI_OK), ("commons", COMMONS_OK)], tmp=tmp, ttl_hours=0)
        r = core2.research("Helianthus annuus")
        self.assertEqual(r["status"], "partial")
        self.assertTrue(r["providers"]["gbif"]["stale"])
        self.assertFalse(r["providers"]["gbif"]["ok"])
        self.assertTrue(any("caché" in w for w in r["warnings"]))
        self.assertIn("family", {c["field"] for c in r["claims"]})

    def test_contradiction_and_multi_source(self):
        class P:  # proveedor falso que discrepa de GBIF
            name, label = "otro", "Otro"
            def __init__(self, fam): self.fam = fam
            def lookup(self, n):
                from data import make_claim
                from providers.base import ProviderResult
                return ProviderResult("otro", "found", claims=[make_claim("family", self.fam, "otro", "u", "m", "secondary_reference", "media")])
        for fam, expected in (("Compositae", "contradictory"), ("asteraceae", "multi_source")):
            core, _ = make_core()
            core.providers.append(P(fam))
            r = core.research("Helianthus annuus")
            states = {c["state"] for c in r["claims"] if c["field"] == "family"}
            self.assertEqual(states, {expected})
            self.assertEqual(len(r["contradictions"]), 1 if expected == "contradictory" else 0)

    def test_non_plant_warning(self):
        routes = [("/species/match", dict(GBIF_MATCH, kingdom="Animalia")), ("/species/9206251", dict(GBIF_DETAIL, kingdom="Animalia")),
                  ("wikipedia", WIKI_MISSING), ("commons", {"batchcomplete": ""})]
        r = make_core(routes)[0].research("Helianthus annuus")
        self.assertTrue(any("Animalia" in w for w in r["warnings"]))

    def test_global_timeout(self):
        import time, config
        class Slow:
            name, label = "lento", "Lento"
            def lookup(self, n):
                time.sleep(1.0)
        old, config.GLOBAL_TIMEOUT = config.GLOBAL_TIMEOUT, 0.2
        try:
            core, _ = make_core()
            core.providers.append(Slow())
            core.health["lento"] = {"label": "Lento", "state": "unknown", "at": None, "error": None}
            r = core.research("Helianthus annuus")
        finally:
            config.GLOBAL_TIMEOUT = old
        self.assertEqual(r["status"], "partial")
        self.assertIn("global", r["providers"]["lento"]["error"])


if __name__ == "__main__":
    unittest.main()
