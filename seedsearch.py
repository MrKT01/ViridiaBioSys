"""Búsqueda de imágenes de semilla / forma de reproducción para CUALQUIER planta (semillas, tubérculos, bulbos, orquídeas...).
Va de lo específico a lo general (especie → género → familia) y etiqueta de dónde viene cada propuesta; el usuario decide."""
MAX_CALLS = 6
WANT = 8

# (nivel, término de búsqueda, forma de reproducción probable)
PLAN = [("especie", "seeds", "semilla"), ("especie", "seed", "semilla"), ("especie", "tuber", "tubérculo"),
        ("especie", "propagation", "esqueje"), ("género", "seeds", "semilla"), ("familia", "seeds", "semilla"),
        ("género", "tuber", "tubérculo"), ("familia", "seed capsule", "semilla")]


def find_candidates(commons, taxon, typed, rejected=(), archived=(), want=WANT):
    """taxon: dict de core.identify (o None). typed: texto del usuario. Devuelve (candidatos, nombres_usados, llamadas)."""
    names = {}
    if taxon and taxon.get("ok"):
        rank = taxon.get("rank")
        if rank in ("SPECIES", "SUBSPECIES", "VARIETY"):
            names["especie"] = taxon["canonical"]
        elif rank == "GENUS":
            names["especie"] = taxon["canonical"]  # buscamos el género como si fuera el nivel principal
        elif rank == "FAMILY":
            names["especie"] = taxon["canonical"]
        if taxon.get("genus"):
            names["género"] = taxon["genus"]
        if taxon.get("family"):
            names["familia"] = taxon["family"]
    else:
        names["especie"] = typed  # sin confirmar en GBIF: se busca el texto tal cual (más ruido, el filtro botánico sigue activo)
    seen = set(rejected) | set(archived)
    out, calls, used = [], 0, []
    taxa_all = [n for n in names.values() if n]
    for level, term, kind in PLAN:
        name = names.get(level)
        if not name or (level != "especie" and name == names.get("especie")):
            continue
        if len(out) >= want or calls >= MAX_CALLS:
            break
        calls += 1
        try:
            imgs = commons.search("%s %s" % (name, term), 8, taxa=[name] if level != "especie" else taxa_all)
        except Exception:
            continue
        used.append("%s %s" % (name, term))
        for i in imgs:
            if i["thumb"] in seen:
                continue
            seen.add(i["thumb"])
            out.append(dict(i, matched_on=level, kind_guess=kind, query_used="%s %s" % (name, term)))
    return out[:want + 2], used, calls
