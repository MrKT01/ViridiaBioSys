"""Wikimedia Commons: fotografías de referencia con autoría y licencia. NO son evidencia anatómica.
Solo se devuelven archivos de imagen relacionados con plantas (por las categorías de Commons)."""
import html
import re
from urllib.parse import urlencode

from providers.base import Provider, ProviderError
from data import now_iso, normalize_key

API = "https://commons.wikimedia.org/w/api.php"
TAG = re.compile(r"<[^>]+>")
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".tif", ".tiff")
PLANT_WORDS = ("plant", "seed", "flower", "fruit", "tuber", "bulb", "rhizome", "vegetable", "botan", "flora", "crop", "cultivar",
               "orchid", "tree", "shrub", "leaf", "leaves", "herb", "cereal", "legume", "propagation", "cutting", "garden",
               "agricultur", "horticultur", "grain", "bean", "nut", "spice", "weed", "moss", "fern", "grass", "root", "stem",
               "potato", "tomato", "maize", "corn", "wheat", "rice", "cassava", "yam", "onion", "garlic", "carrot", "cacao",
               "coffee", "quinoa", "pepper", "sunflower", "lentil", "chickpea", "pea", "squash", "pumpkin", "banana", "orchid",
               "lily", "rose", "cactus", "succulent", "palm", "pine", "oak", "sedge", "algae", "mushroom")
NON_PLANT_WORDS = ("people", "person", "portrait", "automobile", " cars", "car ", "vehicle", "motor", "men ", "women", "building",
                   "logo", "flag", "map of", "football", "soccer", "music", "album", "film", "actor", "singer", "politician")


BINOMIAL_CAT = re.compile(r"^[A-Z][a-z]+ [a-z]{3,}\b")


def _text(v):
    return re.sub(r"\s+", " ", html.unescape(TAG.sub("", v or ""))).strip()


def relevance(categories, title, taxa=None):
    """'alta' si categorías o título nombran el taxón; 'media' si las categorías son botánicas; None si no hay relación."""
    cats = " | ".join(normalize_key(c) for c in categories) + " "
    t = normalize_key(title)
    for name in taxa or []:
        for tok in {normalize_key(name)} | {w for w in normalize_key(name).split() if len(w) >= 5}:
            if tok and (tok in cats or tok in t):
                return "alta"
    if any(w in cats for w in NON_PLANT_WORDS):
        return None
    if any(w in cats for w in PLANT_WORDS):
        return "media"
    if any(BINOMIAL_CAT.match(c) for c in categories):  # categoría con nombre científico (p. ej. «Helianthus annuus»)
        return "media"
    return None


class CommonsProvider(Provider):
    name = "commons"
    label = "Wikimedia Commons"
    limit = 6

    def search(self, term, limit=None, taxa=None):
        """Imágenes (no PDF ni libros) relacionadas con plantas; cada una con su 'relevance'."""
        limit = limit or self.limit
        qs = urlencode({
            "action": "query", "format": "json", "generator": "search", "gsrsearch": term,
            "gsrnamespace": 6, "gsrlimit": min(limit * 3, 50), "prop": "imageinfo|categories",
            "iiprop": "url|extmetadata", "iiurlwidth": 700, "cllimit": "max", "clshow": "!hidden",
        })
        d = self.get(API + "?" + qs)
        if not isinstance(d, dict):
            raise ProviderError("invalid_json", "Respuesta inesperada de Commons")
        pages = (d.get("query") or {}).get("pages") or {}
        if isinstance(pages, list):
            pages = dict(enumerate(pages))
        images = []
        for p in sorted(pages.values(), key=lambda p: p.get("index", 0)):
            ii = (p.get("imageinfo") or [{}])[0]
            meta = ii.get("extmetadata") or {}

            def val(k):
                x = meta.get(k)
                return _text(x.get("value")) if isinstance(x, dict) else ""

            thumb = ii.get("thumburl") or ii.get("url")
            title = (p.get("title") or "").replace("File:", "")
            if not thumb or not title.lower().endswith(IMAGE_EXT):
                continue
            cats = [(c.get("title") or "").replace("Category:", "") for c in p.get("categories") or []]
            rel = relevance(cats, title, taxa)
            if not rel:
                continue
            images.append({
                "title": title, "thumb": thumb, "page": ii.get("descriptionurl", ""),
                "artist": val("Artist") or val("Credit") or None, "license": val("LicenseShortName") or None,
                "provider": self.name, "retrieved_at": now_iso(), "kind": "fotografía de referencia",
                "relevance": rel, "state": "secondary_reference",
                "note": "Resultado de búsqueda: la especie en la imagen no está verificada y no constituye evidencia anatómica.",
            })
        images.sort(key=lambda i: 0 if i["relevance"] == "alta" else 1)
        return images[:limit]

    def _lookup(self, name):
        images = self.search(name, taxa=[name])
        if not images:
            return self.not_found("Commons no devolvió imágenes de plantas para ese nombre.")
        return self.found(images=images)
