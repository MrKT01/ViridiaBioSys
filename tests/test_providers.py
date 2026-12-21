import unittest

from providers import GBIFProvider, WikipediaProvider, CommonsProvider
from providers.base import ProviderError
from tests.helpers import *


class Gbif(unittest.TestCase):
    def test_exact(self):
        r = GBIFProvider(http=fake_http(happy_routes())).lookup("Helianthus annuus")
        self.assertEqual(r.status, "found")
        f = {c["field"]: c for c in r.claims}
        self.assertEqual(f["family"]["value"], "Asteraceae")
        self.assertEqual(f["family"]["state"], "verified_scientific")
        self.assertTrue(f["family"]["url"].endswith("/9206251"))
        self.assertIn("retrieved_at", f["family"])
        self.assertNotIn("accepted_name", f)

    def test_none(self):
        r = GBIFProvider(http=fake_http([("/species/match", {"matchType": "NONE"})])).lookup("zzz")
        self.assertEqual(r.status, "not_found")

    def test_http_error_and_timeout(self):
        for kind in ("http", "timeout", "network"):
            r = GBIFProvider(http=fake_http([("gbif", ProviderError(kind, "x"))])).lookup("a")
            self.assertEqual((r.status, r.error_kind), ("error", kind))

    def test_unexpected_exception_contained(self):
        r = GBIFProvider(http=fake_http([("gbif", KeyError("boom"))])).lookup("a")
        self.assertEqual(r.status, "error")

    def test_detail_failure_still_uses_match(self):
        routes = [("/species/match", GBIF_MATCH), ("/species/9206251", ProviderError("http", "HTTP 500"))]
        r = GBIFProvider(http=fake_http(routes)).lookup("Helianthus annuus")
        self.assertEqual(r.status, "found")

    def test_fuzzy_is_not_verified(self):
        m = dict(GBIF_MATCH, matchType="FUZZY")
        r = GBIFProvider(http=fake_http([("/species/match", m), ("/species/9206251", GBIF_DETAIL)])).lookup("Helianthus anuus")
        self.assertTrue(all(c["state"] == "secondary_reference" for c in r.claims))

    def test_incomplete_data_no_invention(self):
        m = {"usageKey": 1, "matchType": "EXACT", "canonicalName": "Foo bar"}
        r = GBIFProvider(http=fake_http([("/species/match", m), ("/species/1", {})])).lookup("Foo bar")
        fields = {c["field"] for c in r.claims}
        self.assertNotIn("family", fields)
        self.assertNotIn("kingdom", fields)


class GbifCommonName(unittest.TestCase):
    PAPA = {"results": [
        {"key": 1, "kingdom": "Animalia", "canonicalName": "Papa x", "vernacularNames": [{"vernacularName": "papa"}]},
        {"key": 2928552, "kingdom": "Plantae", "scientificName": "Solanum tuberosum L.", "canonicalName": "Solanum tuberosum",
         "rank": "SPECIES", "family": "Solanaceae", "taxonomicStatus": "ACCEPTED",
         "vernacularNames": [{"vernacularName": "Papa"}, {"vernacularName": "Potato"}]}]}

    def routes(self, match, results):
        return [("/species/match", match), ("/species/search", results), ("/species/2928552", {})]

    def test_common_name_resolves_when_match_none(self):
        r = GBIFProvider(http=fake_http(self.routes({"matchType": "NONE"}, self.PAPA))).lookup("papa")
        f = {c["field"]: c for c in r.claims}
        self.assertEqual(f["canonical_name"]["value"], "Solanum tuberosum")
        self.assertEqual(f["canonical_name"]["state"], "secondary_reference")
        self.assertIn("nombre común", f["canonical_name"]["note"])
        self.assertTrue(f["match_quality"]["value"].startswith("VERNACULAR"))

    def test_no_exact_vernacular_means_no_guess(self):
        res = {"results": [{"key": 9, "kingdom": "Plantae", "vernacularNames": [{"vernacularName": "papaya"}]}]}
        r = GBIFProvider(http=fake_http(self.routes({"matchType": "NONE"}, res))).lookup("papa")
        self.assertEqual(r.status, "not_found")

    def test_exact_scientific_match_skips_common_name_search(self):
        calls = []
        GBIFProvider(http=fake_http(happy_routes(), calls)).lookup("Helianthus annuus")
        self.assertFalse(any("/species/search" in u for u in calls))

    def test_search_failure_falls_back_to_original_result(self):
        routes = [("/species/match", {"matchType": "NONE"}), ("/species/search", ProviderError("http", "HTTP 500"))]
        self.assertEqual(GBIFProvider(http=fake_http(routes)).lookup("papa").status, "not_found")


class Wiki(unittest.TestCase):
    def test_found(self):
        r = WikipediaProvider(http=fake_http(happy_routes())).lookup("Helianthus annuus")
        self.assertEqual(r.claims[0]["state"], "secondary_reference")

    def test_missing(self):
        self.assertEqual(WikipediaProvider(http=fake_http([("wikipedia", WIKI_MISSING)])).lookup("Zzz").status, "not_found")

    def test_disambiguation(self):
        d = {"query": {"pages": {"5": {"title": "X", "extract": "x", "pageprops": {"disambiguation": ""}}}}}
        self.assertEqual(WikipediaProvider(http=fake_http([("wikipedia", d)])).lookup("X").status, "not_found")


class Commons(unittest.TestCase):
    def test_order_and_cleaning(self):
        r = CommonsProvider(http=fake_http(happy_routes())).lookup("Helianthus annuus")
        self.assertEqual([i["title"] for i in r.images], ["B.jpg", "A.jpg"])  # la de relevancia alta (taxón en la categoría) va primero
        self.assertEqual(r.images[0]["artist"], "Ana & Co")
        self.assertIsNone(r.images[1]["license"])
        self.assertEqual(r.images[0]["kind"], "fotografía de referencia")

    def test_empty(self):
        self.assertEqual(CommonsProvider(http=fake_http([("commons", {"batchcomplete": ""})])).lookup("x").status, "not_found")

    def test_pdf_files_are_discarded(self):
        imgs = CommonsProvider(http=fake_http(happy_routes())).search("x", 12)
        self.assertNotIn("Libro.pdf", [i["title"] for i in imgs])
        self.assertEqual(len(imgs), 2)


class CommonsRelevance(unittest.TestCase):
    def test_people_and_cars_are_dropped(self):
        imgs = CommonsProvider(http=fake_http(happy_routes())).search("orquidea", 12, taxa=["Orchidaceae"])
        titles = [i["title"] for i in imgs]
        self.assertNotIn("Coche.jpg", titles)
        self.assertNotIn("Persona.jpg", titles)

    def test_taxon_in_category_beats_exclusion_words(self):
        from providers.commons import relevance
        self.assertEqual(relevance(["Orchidaceae", "People with orchids"], "x.jpg", ["Orchidaceae"]), "alta")
        self.assertIsNone(relevance(["Automobiles of Mexico"], "Orquidea.jpg", ["Orchidaceae"]))
        self.assertIsNone(relevance([], "x.jpg", ["Zea mays"]))
        self.assertEqual(relevance(["Seeds"], "x.jpg"), "media")
        self.assertEqual(relevance(["Helianthus annuus"], "x.jpg"), "media")

    def test_retry_on_429_then_success(self):
        calls = []

        def http(url, h=None, t=None):
            calls.append(url)
            if len(calls) == 1:
                raise ProviderError("http", "HTTP 429", code=429)
            return happy_routes()[3][1]
        self.assertEqual(CommonsProvider(http=http).lookup("x").status, "found")
        self.assertEqual(len(calls), 2)

    def test_no_retry_on_404(self):
        calls = []

        def http(url, h=None, t=None):
            calls.append(url)
            raise ProviderError("http", "HTTP 404", code=404)
        CommonsProvider(http=http).lookup("x")
        self.assertEqual(len(calls), 1)
