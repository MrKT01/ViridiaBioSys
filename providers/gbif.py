"""GBIF: resolución taxonómica (API pública https://api.gbif.org/v1/)."""
from urllib.parse import quote, urlencode

from providers.base import Provider, ProviderError
from data import make_claim, normalize_key

BASE = "https://api.gbif.org/v1"
BACKBONE = "d7dddbf4-2cf0-4f39-9b2a-bb099caae36c"  # GBIF Backbone Taxonomy


class GBIFProvider(Provider):
    name = "gbif"
    label = "GBIF"

    def _by_common_name(self, name):
        """Busca plantas cuyo nombre común (vernacular) coincide exactamente. No adivina: sin coincidencia exacta, None."""
        qs = urlencode({"q": name, "rank": "SPECIES", "status": "ACCEPTED", "limit": 20, "datasetKey": BACKBONE})
        d = self.get("%s/species/search?%s" % (BASE, qs))
        target = normalize_key(name)
        for r in (d.get("results") or []) if isinstance(d, dict) else []:
            if r.get("kingdom") != "Plantae" or not r.get("key"):
                continue
            if any(normalize_key(v.get("vernacularName")) == target for v in (r.get("vernacularNames") or [])):
                return {"usageKey": r["key"], "scientificName": r.get("scientificName"),
                        "canonicalName": r.get("canonicalName"), "rank": r.get("rank"),
                        "status": r.get("taxonomicStatus"), "kingdom": r.get("kingdom"),
                        "family": r.get("family"), "matchType": "VERNACULAR", "confidence": None}
        return None

    def _lookup(self, name):
        m = self.get("%s/species/match?name=%s" % (BASE, quote(name)))
        if not isinstance(m, dict):
            raise ProviderError("invalid_json", "Respuesta inesperada de GBIF")
        if m.get("matchType") in (None, "NONE", "FUZZY", "HIGHERRANK") or not m.get("usageKey"):
            try:
                alt = self._by_common_name(name)
            except ProviderError:
                alt = None
            if alt:
                m = alt
        key = m.get("usageKey")
        if not key or m.get("matchType") == "NONE":
            return self.not_found("GBIF no encontró una coincidencia taxonómica.")
        try:
            d = self.get("%s/species/%s" % (BASE, key))
            if not isinstance(d, dict):
                d = {}
        except ProviderError:
            d = {}  # el detalle es opcional; se usa solo la coincidencia
        match_type = m.get("matchType")
        conf = m.get("confidence")
        if match_type == "EXACT":
            state, level = "verified_scientific", "alta"
        elif match_type == "VERNACULAR":
            state, level = "secondary_reference", "media"
        elif match_type == "FUZZY":
            state, level = "secondary_reference", "media"
        else:
            state, level = "secondary_reference", "baja"
        url = "https://www.gbif.org/species/%s" % key
        method = "GBIF Backbone API: /species/match + /species/{key}"
        note = None if match_type == "EXACT" else "Coincidencia %s: revisar que sea el taxón buscado." % match_type
        if match_type == "VERNACULAR":
            note = "Resuelto a partir del nombre común «%s»: un nombre común puede designar varias especies; confirma cuál es." % name

        def c(field, value):
            return make_claim(field, value, self.name, url, method, state, level, note=note)

        status = d.get("taxonomicStatus") or m.get("status")
        claims = [
            c("scientific_name", d.get("scientificName") or m.get("scientificName")),
            c("canonical_name", d.get("canonicalName") or m.get("canonicalName")),
            c("rank", d.get("rank") or m.get("rank")),
            c("taxonomic_status", status),
            c("kingdom", d.get("kingdom") or m.get("kingdom")),
            c("family", d.get("family") or m.get("family")),
            c("gbif_key", key),
            c("match_quality", "%s (confianza %s/100)" % (match_type, conf) if conf is not None else match_type),
        ]
        if m.get("synonym") or str(status).upper() == "SYNONYM":
            claims.append(c("accepted_name", d.get("accepted")))
        return self.found(claims)
