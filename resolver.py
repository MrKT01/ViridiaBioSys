"""Resuelve texto libre (nombre común, frase, variante) a un taxón VERIFICADO.
Wikipedia (es) y Wikidata proponen candidatos; GBIF decide: solo se acepta lo que GBIF confirma como planta."""
import re
from urllib.parse import urlencode

from providers.base import ProviderError, default_http
from data import normalize_key
import config

API = "https://es.wikipedia.org/w/api.php"
WIKIDATA = "https://www.wikidata.org/w/api.php"
BINOMIAL = r"[A-Z][a-z]{2,} [a-z]{3,}"
IS_BINOMIAL = re.compile(r"^%s$" % BINOMIAL)
PAREN = re.compile(r"\(\s*(?:o |también |sinónimos? )?(%s)(?:\s+(?:subsp|var|f)\.\s+[a-z]+)?" % BINOMIAL)
GENERIC = re.compile(r"\b(%s)\b" % BINOMIAL)
FAMILY = re.compile(r"\b([A-Z][a-z]{3,}aceae)\b")
PROPS = {"prop": "extracts|info|pageprops", "exintro": 1, "explaintext": 1, "exchars": 500, "inprop": "url",
         "ppprop": "disambiguation|wikibase_item"}


class NameResolver:
    max_pages = 5
    max_checks = 8

    def __init__(self, http=None):
        self._http = http or default_http
        self.trace = []  # diagnóstico de la última resolución

    def _get(self, url):
        d = self._http(url, None, config.PROVIDER_TIMEOUT)
        return d if isinstance(d, dict) else {}

    @staticmethod
    def _norm_pages(d):
        pages = (d.get("query") or {}).get("pages") or {}
        if isinstance(pages, list):
            pages = dict(enumerate(pages))
        return [p for p in pages.values() if "missing" not in p and "invalid" not in p]

    def _pages_title(self, q):
        qs = urlencode(dict(PROPS, action="query", format="json", titles=q, redirects=1, exlimit=1))
        return self._norm_pages(self._get(API + "?" + qs))

    def _pages_search(self, q):
        qs = urlencode(dict(PROPS, action="query", format="json", generator="search", gsrsearch=q, gsrnamespace=0,
                            gsrlimit=self.max_pages, exlimit=self.max_pages))
        return sorted(self._norm_pages(self._get(API + "?" + qs)), key=lambda p: p.get("index", 0))

    def _wikidata_taxa(self, qids):
        """Wikidata P225 = nombre científico del taxón al que corresponde el artículo."""
        qids = [q for q in qids if q]
        if not qids:
            return {}
        qs = urlencode({"action": "wbgetentities", "ids": "|".join(qids), "props": "claims", "format": "json"})
        out = {}
        for qid, ent in (self._get(WIKIDATA + "?" + qs).get("entities") or {}).items():
            try:
                out[qid] = ent["claims"]["P225"][0]["mainsnak"]["datavalue"]["value"]
            except (KeyError, IndexError, TypeError):
                pass
        return out

    @staticmethod
    def _candidates(page, wd_name=None):
        out = [wd_name] if wd_name else []
        title = page.get("title") or ""
        if IS_BINOMIAL.match(title):
            out.append(title)
        text = page.get("extract") or ""
        out += PAREN.findall(text)
        out += FAMILY.findall(text)
        out += GENERIC.findall(text[:300])
        seen, uniq = set(), []
        for c in out:
            if c and c not in seen:
                seen.add(c)
                uniq.append(c)
        return uniq

    def resolve(self, query, verify):
        """verify(nombre) -> True si GBIF lo confirma como planta. Devuelve dict o None. Nunca lanza.
        Orden: título exacto del artículo (con redirecciones), «<consulta> planta» y la consulta tal cual."""
        trace = self.trace = []
        stages = [("título", query, self._pages_title)]
        if "planta" not in query.lower():
            stages.append(("búsqueda", query + " planta", self._pages_search))
        stages.append(("búsqueda", query, self._pages_search))
        checks = 0
        for kind, q, fetch in stages:
            t = {"etapa": kind, "consulta": q, "pages": []}
            trace.append(t)
            try:
                pages = [p for p in fetch(q) if "disambiguation" not in (p.get("pageprops") or {})]
            except (ProviderError, ValueError) as e:
                t["error"] = str(e)
                continue
            pages.sort(key=lambda p: 0 if normalize_key(p.get("title")) == normalize_key(query) else 1)
            pages = pages[:self.max_pages]
            try:
                wd = self._wikidata_taxa([(p.get("pageprops") or {}).get("wikibase_item") for p in pages[:4]])
            except (ProviderError, ValueError):
                wd = {}
            for page in pages:
                entry = {"title": page.get("title"), "candidates": []}
                t["pages"].append(entry)
                for name in self._candidates(page, wd.get((page.get("pageprops") or {}).get("wikibase_item"))):
                    if checks >= self.max_checks:
                        return None
                    checks += 1
                    ok = verify(name)
                    entry["candidates"].append([name, ok])
                    if ok:
                        return {"name": name, "via": "Wikipedia (es)" + (" + Wikidata" if wd else ""), "title": page.get("title"),
                                "url": page.get("fullurl"), "verified_in": "GBIF"}
        return None
