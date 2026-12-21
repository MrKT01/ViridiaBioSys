"""Wikipedia en español (API de acciones). Fuente enciclopédica secundaria, no científica primaria."""
from urllib.parse import urlencode

from providers.base import Provider, ProviderError
from data import make_claim

API = "https://es.wikipedia.org/w/api.php"


class WikipediaProvider(Provider):
    name = "wikipedia"
    label = "Wikipedia"

    def _lookup(self, name):
        qs = urlencode({
            "action": "query", "format": "json", "redirects": 1, "titles": name,
            "prop": "extracts|info|pageprops", "exintro": 1, "explaintext": 1, "exchars": 700,
            "inprop": "url", "ppprop": "disambiguation",
        })
        d = self.get(API + "?" + qs)
        if not isinstance(d, dict):
            raise ProviderError("invalid_json", "Respuesta inesperada de Wikipedia")
        pages = (d.get("query") or {}).get("pages") or {}
        if isinstance(pages, list):
            pages = dict(enumerate(pages))
        page = next(iter(pages.values()), None)
        if not page or "missing" in page or "invalid" in page:
            return self.not_found("Sin artículo con ese título en es.wikipedia.org.")
        if "disambiguation" in (page.get("pageprops") or {}):
            return self.not_found("El título lleva a una página de desambiguación.")
        extract = (page.get("extract") or "").strip()
        if not extract:
            return self.not_found("El artículo no tiene resumen.")
        claim = make_claim(
            "description", extract, self.name, page.get("fullurl"),
            "Wikipedia action API: prop=extracts (introducción, texto plano)",
            "secondary_reference", "media",
            note="Referencia enciclopédica secundaria; no es fuente científica primaria. Texto bajo licencia CC BY-SA.",
        )
        return self.found([claim])
