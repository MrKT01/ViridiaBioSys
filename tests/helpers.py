import os
import tempfile

from core import ViridiaCore
from memory import ResearchMemory, JsonCache
from providers import GBIFProvider, WikipediaProvider, CommonsProvider
from providers.base import ProviderError
from resolver import NameResolver

GBIF_MATCH = {"usageKey": 9206251, "scientificName": "Helianthus annuus L.", "canonicalName": "Helianthus annuus",
              "rank": "SPECIES", "status": "ACCEPTED", "confidence": 99, "matchType": "EXACT",
              "kingdom": "Plantae", "family": "Asteraceae", "synonym": False}
GBIF_DETAIL = {"key": 9206251, "scientificName": "Helianthus annuus L.", "canonicalName": "Helianthus annuus",
               "rank": "SPECIES", "taxonomicStatus": "ACCEPTED", "family": "Asteraceae", "kingdom": "Plantae"}
WIKI_OK = {"query": {"pages": {"123": {"title": "Helianthus annuus", "extract": "El girasol es una planta anual.",
                                        "fullurl": "https://es.wikipedia.org/wiki/Helianthus_annuus"}}}}
WIKI_MISSING = {"query": {"pages": {"-1": {"title": "Zzz", "missing": ""}}}}
COMMONS_OK = {"query": {"pages": {
    "2": {"title": "File:B.jpg", "index": 2, "categories": [{"title": "Category:Helianthus annuus"}], "imageinfo": [{"thumburl": "https://upload.wikimedia.org/b.jpg", "descriptionurl": "https://commons.wikimedia.org/wiki/File:B.jpg",
                                                             "extmetadata": {"Artist": {"value": "<a href='x'>Ana &amp; Co</a>"}, "LicenseShortName": {"value": "CC BY-SA 4.0"}}}]},
    "4": {"title": "File:Coche.jpg", "index": 4, "categories": [{"title": "Category:Automobiles of Mexico"}, {"title": "Category:Orquídea (car)"}],
          "imageinfo": [{"thumburl": "https://upload.wikimedia.org/c.jpg", "descriptionurl": "https://commons.wikimedia.org/wiki/File:Coche.jpg", "extmetadata": {}}]},
    "5": {"title": "File:Persona.jpg", "index": 5, "categories": [{"title": "Category:People of Peru"}],
          "imageinfo": [{"thumburl": "https://upload.wikimedia.org/p.jpg", "descriptionurl": "https://commons.wikimedia.org/wiki/File:Persona.jpg", "extmetadata": {}}]},
    "3": {"title": "File:Libro.pdf", "index": 3, "imageinfo": [{"thumburl": "https://upload.wikimedia.org/l.jpg", "descriptionurl": "https://commons.wikimedia.org/wiki/File:Libro.pdf", "extmetadata": {"Artist": {"value": "<div class=\"fn value\">Cecil</div>"}}}]},
    "1": {"title": "File:A.jpg", "index": 1, "categories": [{"title": "Category:Sunflower seeds"}], "imageinfo": [{"thumburl": "https://upload.wikimedia.org/a.jpg", "descriptionurl": "https://commons.wikimedia.org/wiki/File:A.jpg", "extmetadata": {}}]}}}}


def fake_http(routes, calls=None):
    """routes: lista de (subcadena_url, respuesta | excepción | callable)."""
    def http(url, headers=None, timeout=None):
        if calls is not None:
            calls.append(url)
        for sub, resp in routes:
            if sub in url:
                if isinstance(resp, Exception):
                    raise resp
                return resp(url) if callable(resp) else resp
        raise ProviderError("network", "ruta sin simular: " + url)
    return http


def happy_routes():
    return [("/species/match", GBIF_MATCH), ("/species/9206251", GBIF_DETAIL),
            ("es.wikipedia.org", WIKI_OK), ("commons.wikimedia.org", COMMONS_OK)]


def make_core(routes=None, tmp=None, calls=None, ttl_hours=None):
    tmp = tmp or tempfile.mkdtemp(prefix="viridia_test_")
    http = fake_http(routes if routes is not None else happy_routes(), calls)
    provs = [GBIFProvider(http=http), WikipediaProvider(http=http), CommonsProvider(http=http)]
    core = ViridiaCore(memory=ResearchMemory(os.path.join(tmp, "m.json")),
                       cache=JsonCache(os.path.join(tmp, "c.json"), ttl_hours=ttl_hours), providers=provs,
                       resolver=NameResolver(http=http))
    return core, tmp
