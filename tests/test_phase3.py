import os
import tempfile
import unittest

from providers import CommonsProvider
from providers.base import ProviderError
from semillero import Semillero, SemilleroError, wikimedia_url
from seedsearch import find_candidates
from evaluation import compute_metrics, score, recommendations
from tests.helpers import *

SOL = {"usageKey": 2928552, "canonicalName": "Solanum tuberosum", "rank": "SPECIES", "status": "ACCEPTED", "confidence": 99,
       "matchType": "EXACT", "kingdom": "Plantae", "family": "Solanaceae"}


def img(title, cats, n):
    return {"title": "File:%s" % title, "index": n, "categories": [{"title": "Category:%s" % c} for c in cats],
            "imageinfo": [{"thumburl": "https://upload.wikimedia.org/%s" % title, "descriptionurl": "https://commons.wikimedia.org/wiki/File:%s" % title, "extmetadata": {}}]}


def commons_by_term(table):
    """table: {subcadena_de_consulta: [páginas]}"""
    def http(url, h=None, t=None):
        for sub, pages in table.items():
            if sub in url:
                return {"query": {"pages": {str(i): p for i, p in enumerate(pages)}}}
        return {"batchcomplete": ""}
    return CommonsProvider(http=http)


class SeedSearch(unittest.TestCase):
    TAXON = {"ok": True, "canonical": "Solanum tuberosum", "rank": "SPECIES", "genus": "Solanum", "family": "Solanaceae"}

    def test_falls_back_species_to_genus_to_family(self):
        c = commons_by_term({"Solanum+tuberosum": [], "Solanum+seeds": [img("Solanum_seeds.jpg", ["Solanum"], 1)],
                             "Solanaceae+seeds": [img("Solanaceae_seed.jpg", ["Solanaceae"], 1)]})
        out, used, calls = find_candidates(c, self.TAXON, "papa")
        self.assertEqual([i["matched_on"] for i in out], ["género", "familia"])
        self.assertLessEqual(calls, 6)

    def test_tubers_are_offered_for_potato(self):
        c = commons_by_term({"Solanum+tuberosum+tuber": [img("Potato_tubers.jpg", ["Potatoes"], 1)]})
        out, _, _ = find_candidates(c, self.TAXON, "papa")
        self.assertEqual((out[0]["kind_guess"], out[0]["matched_on"]), ("tubérculo", "especie"))

    def test_orchid_family_level(self):
        taxon = {"ok": True, "canonical": "Orchidaceae", "rank": "FAMILY", "genus": None, "family": "Orchidaceae"}
        c = commons_by_term({"Orchidaceae+seeds": [img("Orchid_seeds.jpg", ["Orchidaceae"], 1), img("Auto.jpg", ["Automobiles"], 2)]})
        out, _, _ = find_candidates(c, taxon, "orquídea")
        self.assertEqual([i["title"] for i in out], ["Orchid_seeds.jpg"])

    def test_people_cars_removed_and_rejected_or_archived_hidden(self):
        pages = [img("A.jpg", ["Sunflower seeds"], 1), img("Persona.jpg", ["People"], 2), img("B.jpg", ["Seeds"], 3)]
        c = commons_by_term({"seeds": pages})
        t = {"ok": True, "canonical": "Helianthus annuus", "rank": "SPECIES", "genus": "Helianthus", "family": "Asteraceae"}
        out, _, _ = find_candidates(c, t, "girasol", rejected={"https://upload.wikimedia.org/A.jpg"})
        self.assertEqual([i["title"] for i in out], ["B.jpg"])

    def test_unconfirmed_plant_searches_typed_text(self):
        c = commons_by_term({"zzz+seeds": [img("Z.jpg", ["Seeds"], 1)]})
        out, used, _ = find_candidates(c, {"ok": False}, "zzz")
        self.assertEqual(len(out), 1)
        self.assertTrue(used[0].startswith("zzz"))

    def test_commons_failure_does_not_crash(self):
        def http(*a, **k):
            raise ProviderError("network", "x")
        out, used, calls = find_candidates(CommonsProvider(http=http), self.TAXON, "papa")
        self.assertEqual((out, used), ([], []))


class SemilleroRobust(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.s = Semillero(os.path.join(d, "s.json"), os.path.join(d, "i"))

    def test_realistic_commons_urls_accepted(self):
        real = {"title": "x.jpg", "thumb": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/X.jpg/700px-X.jpg",
                "page": "https://commons.wikimedia.org/wiki/File:X.jpg"}
        self.assertTrue(self.s.add_reference("Zea mays", real)[1])

    def test_url_variants_normalized(self):
        self.assertEqual(wikimedia_url("//upload.wikimedia.org/a.jpg")[0], "https://upload.wikimedia.org/a.jpg")
        self.assertEqual(wikimedia_url("http://commons.m.wikimedia.org/wiki/File:A")[0], "https://commons.m.wikimedia.org/wiki/File:A")
        for bad in ("https://evil.com/wikimedia.org/a.jpg", "https://wikimedia.org.evil.com/a", "ftp://upload.wikimedia.org/a", ""):
            self.assertIsNone(wikimedia_url(bad)[0])

    def test_error_names_the_failing_field(self):
        with self.assertRaises(SemilleroError) as cm:
            self.s.add_reference("Zea mays", {"thumb": "https://evil.com/x", "page": "https://commons.wikimedia.org/wiki/F"})
        self.assertIn("miniatura", str(cm.exception))
        self.assertIn("evil.com", str(cm.exception))

    def test_reject_persists_and_feeds_stats(self):
        t = "https://upload.wikimedia.org/a.jpg"
        self.s.reject("Zea mays", t)
        self.s.reject("zea  mays", t)
        again = Semillero(self.s.path, self.s.img_dir)
        self.assertEqual(again.rejected("Zea mays"), {t})
        self.s.add_reference("Zea mays", {"title": "b", "thumb": "https://upload.wikimedia.org/b.jpg", "page": "https://commons.wikimedia.org/wiki/File:b"})
        st = self.s.stats()
        self.assertEqual((st["confirmed"], st["rejected"], st["precision"]), (1, 1, 0.5))

    def test_tuber_mode_allowed(self):
        e, _ = self.s.add_reference("Solanum tuberosum", {"title": "t", "thumb": "https://upload.wikimedia.org/t.jpg",
                                                          "page": "https://commons.wikimedia.org/wiki/File:t"}, "tubérculo")
        self.assertEqual(e["reproduction"]["mode"], "tubérculo")


class IdentifyAndStatus(unittest.TestCase):
    def test_identify_common_name_for_seed_search(self):
        def gmatch(url):
            return SOL if "Solanum%20tuberosum" in url else {"matchType": "NONE"}

        def wiki(url):
            if "wikidata" in url:
                return {"entities": {}}
            return {"query": {"pages": {"1": {"title": "Solanum tuberosum", "index": 1, "extract": "La papa (Solanum tuberosum) es una planta."}}}}
        routes = [("/species/match", gmatch), ("/species/search", {"results": []}), ("/species/2928552", {}),
                  ("wikipedia.org", wiki), ("wikidata.org", wiki), ("commons", {"batchcomplete": ""})]
        core, _ = make_core(routes)
        t = core.identify("papa")
        self.assertEqual((t["ok"], t["canonical"], t["genus"], t["family"]), (True, "Solanum tuberosum", "Solanum", "Solanaceae"))
        self.assertEqual(t["resolved_from"]["query"], "papa")
        self.assertEqual(core.memory.count(), 0)  # identificar no guarda nada

    def test_identify_unknown_and_invalid(self):
        core, _ = make_core([("/species/match", {"matchType": "NONE"}), ("/species/search", {"results": []}),
                             ("wikipedia.org", {"query": {"pages": {}}}), ("wikidata.org", {}), ("commons", {})])
        self.assertFalse(core.identify("zzzxqk")["ok"])
        self.assertFalse(core.identify("")["ok"])

    def test_commons_down_but_gbif_says_not_found_is_not_a_failure(self):
        routes = [("/species/match", {"matchType": "NONE"}), ("/species/search", {"results": []}),
                  ("wikipedia.org", {"query": {"pages": {}}}), ("wikidata.org", {}),
                  ("commons", ProviderError("http", "HTTP 429", code=429))]
        r = make_core(routes)[0].research("xqzvkwj")
        self.assertEqual(r["status"], "not_found")

    def test_all_down_is_still_failed(self):
        err = ProviderError("network", "x")
        r = make_core([("gbif", err), ("wikipedia", err), ("commons", err)])[0].research("papa")
        self.assertEqual(r["status"], "failed")


class ImageMetric(unittest.TestCase):
    BASE = [{"query": "a", "type": "scientific", "expected": ["A"], "got": "A", "status": "complete", "correct": True,
             "infra_failure": False, "latency_ms": 1000, "provider_ok_ratio": 1.0, "providers": {"gbif": True}, "resolved": False}]

    def test_image_precision_component_and_advice(self):
        m = compute_metrics(self.BASE, None, {"precision": 0.4, "n": 10})
        sc, comp = score(m)
        self.assertIn("image_relevance", comp)
        self.assertLess(sc, 100)
        self.assertTrue(any(r["area"] == "Imágenes del semillero" for r in recommendations(m)))

    def test_image_component_needs_enough_feedback(self):
        m = compute_metrics(self.BASE, None, {"precision": 0.0, "n": 2})
        self.assertNotIn("image_relevance", score(m)[1])
