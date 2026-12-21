import unittest

from core import ViridiaCore
from resolver import NameResolver
from tests.helpers import *

SOL = {"usageKey": 2928552, "scientificName": "Solanum tuberosum L.", "canonicalName": "Solanum tuberosum", "rank": "SPECIES",
       "status": "ACCEPTED", "confidence": 99, "matchType": "EXACT", "kingdom": "Plantae", "family": "Solanaceae"}
RESOLVE = {"query": {"pages": {
    "11": {"title": "Papa (desambiguación)", "index": 1, "extract": "Papa puede referirse a: Las plantas, el Papa."},
    "10": {"title": "Solanum tuberosum", "index": 2, "fullurl": "https://es.wikipedia.org/wiki/Solanum_tuberosum",
           "extract": "La papa o patata (Solanum tuberosum) es una planta herbácea."}}}}


def papa_routes():
    def gmatch(url):
        return SOL if "Solanum%20tuberosum" in url else {"matchType": "NONE"}

    def wiki(url):
        return RESOLVE if "generator=search" in url else WIKI_OK
    return [("/species/match", gmatch), ("/species/search", {"results": []}), ("/species/2928552", {}),
            ("es.wikipedia.org", wiki), ("commons", COMMONS_OK)]


class ResolverTests(unittest.TestCase):
    def test_skips_junk_candidates_and_returns_verified(self):
        r = NameResolver(http=fake_http(papa_routes())).resolve("papa", lambda n: n == "Solanum tuberosum")
        self.assertEqual(r["name"], "Solanum tuberosum")
        self.assertEqual(r["verified_in"], "GBIF")

    def test_nothing_verified_returns_none(self):
        self.assertIsNone(NameResolver(http=fake_http(papa_routes())).resolve("papa", lambda n: False))

    def test_wikipedia_down_returns_none(self):
        res = NameResolver(http=fake_http([("wikipedia", ProviderError("network", "x"))])).resolve("papa", lambda n: True)
        self.assertIsNone(res)

    def test_bounded_checks(self):
        calls = []
        NameResolver(http=fake_http(papa_routes())).resolve("papa", lambda n: calls.append(n) or False)
        self.assertLessEqual(len(calls), NameResolver.max_checks)


class CoreResolution(unittest.TestCase):
    def test_common_name_resolves_and_is_findable(self):
        core, _ = make_core(papa_routes())
        r = core.research("papa")
        self.assertEqual((r["ok"], r["canonical_name"]), (True, "Solanum tuberosum"))
        self.assertEqual(r["resolved_from"]["query"], "papa")
        self.assertTrue(any("«papa»" in w for w in r["warnings"]))
        self.assertEqual(len(core.memory.find("papa")), 1)
        self.assertEqual(len(core.memory.find("solanum")), 1)

    def test_scientific_exact_plant_does_not_call_resolver(self):
        calls = []
        core, _ = make_core(calls=calls)
        r = core.research("Helianthus annuus")
        self.assertIsNone(r["resolved_from"])
        self.assertFalse(any("es.wikipedia.org" in u and "generator=search" in u for u in calls))

    def test_unresolvable_stays_not_found(self):
        routes = [("/species/match", {"matchType": "NONE"}), ("/species/search", {"results": []}),
                  ("wikipedia", WIKI_MISSING), ("commons", {"batchcomplete": ""})]
        core, _ = make_core(routes)
        r = core.research("zzzxqk")
        self.assertEqual(r["status"], "not_found")
        self.assertEqual(core.memory.count(), 0)

    def test_gbif_down_skips_resolver(self):
        calls = []
        routes = [("gbif", ProviderError("network", "x")), ("wikipedia", WIKI_OK), ("commons", COMMONS_OK)]
        core, _ = make_core(routes, calls=calls)
        core.research("papa")
        self.assertFalse(any("es.wikipedia.org" in u and "generator=search" in u for u in calls))


class PapaGenusRegression(unittest.TestCase):
    """Caso real: GBIF devuelve el género de hepáticas 'Papa' (sinónimo) para la palabra 'papa'."""
    def routes(self):
        genus = {"usageKey": 3229801, "scientificName": "Papa Gray", "canonicalName": "Papa", "rank": "GENUS",
                 "status": "SYNONYM", "confidence": 93, "matchType": "EXACT", "kingdom": "Plantae", "family": "Pelliaceae"}

        def gmatch(url):
            return SOL if "Solanum%20tuberosum" in url else genus
        base = papa_routes()
        return [("/species/match", gmatch), ("/species/3229801", {"taxonomicStatus": "SYNONYM", "rank": "GENUS", "accepted": "Pellia Raddi"})] + base[1:]

    def test_papa_resolves_to_potato_not_liverwort(self):
        r = make_core(self.routes())[0].research("papa")
        self.assertEqual(r["canonical_name"], "Solanum tuberosum")
        self.assertIsNotNone(r["resolved_from"])

    def test_synonym_genus_falls_back_if_nothing_verified(self):
        routes = [("/species/match", self.routes()[0][1]), ("/species/3229801", {}), ("/species/search", {"results": []}),
                  ("wikipedia", WIKI_MISSING), ("commons", {"batchcomplete": ""})]
        r = make_core(routes)[0].research("papa")
        self.assertEqual(r["canonical_name"], "Papa")  # no empeora: se conserva el resultado original, con advertencias
        self.assertTrue(r["warnings"])

    def test_capitalized_accepted_genus_is_kept(self):
        genus = {"usageKey": 5, "canonicalName": "Cannabis", "rank": "GENUS", "status": "ACCEPTED", "confidence": 99,
                 "matchType": "EXACT", "kingdom": "Plantae", "family": "Cannabaceae"}
        calls = []
        core, _ = make_core([("/species/match", genus), ("/species/5", {}), ("wikipedia", WIKI_MISSING), ("commons", COMMONS_OK)], calls=calls)
        r = core.research("Cannabis")
        self.assertEqual(r["canonical_name"], "Cannabis")
        self.assertFalse(any("es.wikipedia.org" in u and "generator=search" in u for u in calls))


class PlantBias(unittest.TestCase):
    def test_searches_with_planta_first_and_records_trace(self):
        urls = []

        def wiki(url):
            urls.append(url)
            if "titles=" in url:
                return {"query": {"pages": {"-1": {"title": "papa", "missing": ""}}}}
            return RESOLVE if "planta" in url else {"query": {"pages": {"1": {"title": "Papa (pontífice)", "index": 1, "extract": "El Papa es el obispo de Roma."}}}}
        r = NameResolver(http=fake_http([("es.wikipedia.org", wiki)]))
        res = r.resolve("papa", lambda n: n == "Solanum tuberosum")
        self.assertEqual(res["name"], "Solanum tuberosum")
        self.assertTrue(any("papa+planta" in u for u in urls))
        self.assertEqual(r.trace[0]["etapa"], "título")
        self.assertEqual(r.trace[1]["consulta"], "papa planta")

    def test_falls_back_to_plain_query(self):
        def wiki(url):
            return RESOLVE if ("generator=search" in url and "planta" not in url) else {"query": {"pages": {}}}
        res = NameResolver(http=fake_http([("es.wikipedia.org", wiki)])).resolve("papa", lambda n: n == "Solanum tuberosum")
        self.assertEqual(res["name"], "Solanum tuberosum")

    def test_trace_records_errors(self):
        r = NameResolver(http=fake_http([("wikipedia", ProviderError("network", "sin red"))]))
        self.assertIsNone(r.resolve("papa", lambda n: True))
        self.assertTrue(all("error" in t for t in r.trace))


class ResolverV2(unittest.TestCase):
    def test_title_lookup_with_wikidata_taxon(self):
        """'quinua' → artículo (redirección) → Wikidata P225 → Chenopodium quinoa, sin depender de la búsqueda."""
        def wiki(url):
            if "wikidata.org" in url:
                return {"entities": {"Q1": {"claims": {"P225": [{"mainsnak": {"datavalue": {"value": "Chenopodium quinoa"}}}]}}}}
            return {"query": {"pages": {"7": {"title": "Chenopodium quinoa", "extract": "La quinua es un pseudocereal.",
                                              "pageprops": {"wikibase_item": "Q1"}, "fullurl": "u"}}}}
        r = NameResolver(http=fake_http([("wikipedia.org", wiki), ("wikidata.org", wiki)]))
        res = r.resolve("quinua", lambda n: n == "Chenopodium quinoa")
        self.assertEqual(res["name"], "Chenopodium quinoa")
        self.assertIn("Wikidata", res["via"])
        self.assertEqual(len(r.trace), 1)

    def test_family_name_from_extract_for_orchids(self):
        def wiki(url):
            return {"query": {"pages": {"3": {"title": "Orchidaceae", "extract": "Las orquídeas (Orchidaceae) son una familia de plantas."}}}}
        res = NameResolver(http=fake_http([("wikipedia.org", wiki)])).resolve("orquídea", lambda n: n == "Orchidaceae")
        self.assertEqual(res["name"], "Orchidaceae")

    def test_exact_title_page_is_tried_first(self):
        def wiki(url):
            return {"query": {"pages": {
                "1": {"title": "Polylepis weberbaueri", "index": 1, "extract": "árbol llamado quinual"},
                "2": {"title": "Quinua", "index": 2, "extract": "(Chenopodium quinoa) es un pseudocereal."}}}}
        order = []
        NameResolver(http=fake_http([("wikipedia.org", wiki)])).resolve("quinua", lambda n: order.append(n) or n == "Chenopodium quinoa")
        self.assertEqual(order[0], "Chenopodium quinoa")

    def test_disambiguation_pages_are_ignored(self):
        def wiki(url):
            return {"query": {"pages": {"3": {"title": "Papa", "extract": "Papa (Solanum tuberosum) puede referirse a", "pageprops": {"disambiguation": ""}}}}}
        self.assertIsNone(NameResolver(http=fake_http([("wikipedia.org", wiki)])).resolve("papa", lambda n: True))
