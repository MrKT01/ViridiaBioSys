"""Semillero: archivo de imágenes de semillas y de formas de reproducción, con procedencia."""
import base64
import binascii
import os
import re
import threading
from urllib.parse import urlparse

import config
from data import clean_query, new_id, normalize_key, now_iso, VALIDATION_AUTO
from memory import _atomic_write, _load

MODES = ("semilla", "espora", "esqueje", "bulbo", "rizoma", "tubérculo", "hijuelo", "división", "injerto", "acodo", "otro")
MAX_IMG = 4 * 1024 * 1024
ID_RE = re.compile(r"^sem_[0-9a-f]{12}$")


def wikimedia_url(u):
    """Normaliza (//host, http→https) y acepta solo URLs de *.wikimedia.org. Devuelve (url, host) o (None, host)."""
    u = str(u or "").strip()
    if u.startswith("//"):
        u = "https:" + u
    if u.startswith("http://"):
        u = "https://" + u[7:]
    try:
        host = (urlparse(u).hostname or "").lower()
    except ValueError:
        host = ""
    ok = u.startswith("https://") and (host == "wikimedia.org" or host.endswith(".wikimedia.org"))
    return (u if ok else None), host


class SemilleroError(ValueError):
    pass


def sniff_ext(b):
    if b[:3] == b"\xff\xd8\xff":
        return "jpg"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "webp"
    return None


def parse_data_url(s):
    if not isinstance(s, str) or len(s) > 6 * 1024 * 1024:
        raise SemilleroError("La imagen está vacía o supera el límite permitido.")
    m = re.match(r"^data:image/(?:jpeg|jpg|png|webp);base64,(.+)$", s, re.S)
    if not m:
        raise SemilleroError("La imagen debe ser JPEG, PNG o WEBP.")
    try:
        raw = base64.b64decode(m.group(1), validate=True)
    except (binascii.Error, ValueError):
        raise SemilleroError("La imagen está dañada (base64 inválido).")
    if len(raw) > MAX_IMG:
        raise SemilleroError("La imagen supera 4 MB.")
    return raw


class Semillero:
    def __init__(self, path=None, img_dir=None):
        self.path = path or os.path.join(config.DB_DIR, "semillero.json")
        self.img_dir = img_dir or os.path.join(config.DB_DIR, "semillero_img")
        self._lock = threading.RLock()
        self.data, _ = _load(self.path, {"entries": {}})
        self.data.setdefault("entries", {})
        self.data.setdefault("rejected", {})

    def _check(self, species, mode, note):
        ok, sp, err = clean_query(species)
        if not ok:
            raise SemilleroError(err)
        if mode in ("", None):
            mode = None
        elif mode not in MODES:
            raise SemilleroError("Forma de reproducción no válida.")
        note = (note or "").strip()
        if len(note) > 500:
            raise SemilleroError("La nota supera 500 caracteres.")
        return sp, mode, note

    def _base(self, sp, mode, note, kind, state):
        return {"id": new_id("sem"), "species": sp, "key": normalize_key(sp), "kind": kind, "state": state,
                "validation": VALIDATION_AUTO, "note": note, "created_at": now_iso(),
                "reproduction": {"mode": mode, "state": "user_observation"} if mode else None}

    def add_reference(self, species, image, mode=None, note=None):
        sp, mode, note = self._check(species, mode, note)
        if not isinstance(image, dict):
            raise SemilleroError("No llegó la imagen que quieres archivar.")
        thumb, th = wikimedia_url(image.get("thumb"))
        page, ph = wikimedia_url(image.get("page"))
        if not thumb:
            raise SemilleroError("La miniatura no es de Wikimedia (servidor: %s)." % (th or "vacío"))
        if not page:
            raise SemilleroError("La página de origen no es de Wikimedia (servidor: %s)." % (ph or "vacío"))
        with self._lock:
            key = normalize_key(sp)
            for e in self.data["entries"].values():
                if e["key"] == key and e.get("image", {}).get("thumb") == thumb:
                    return dict(e), False
            e = self._base(sp, mode, note, "referencia_externa", "secondary_reference")
            e["image"] = {"title": str(image.get("title", ""))[:200], "thumb": thumb, "page": page,
                          "matched_on": image.get("matched_on"), "kind_guess": image.get("kind_guess"),
                          "artist": image.get("artist"), "license": image.get("license"), "provider": "commons",
                          "verified_species": False,
                          "note": "Búsqueda por texto: la especie y el estado de la semilla no están verificados."}
            self.data["entries"][e["id"]] = e
            _atomic_write(self.path, self.data)
            return dict(e), True

    def add_user_photo(self, species, raw, mode=None, note=None):
        sp, mode, note = self._check(species, mode, note)
        if len(raw) > MAX_IMG:
            raise SemilleroError("La imagen supera 4 MB.")
        ext = sniff_ext(raw)
        if not ext:
            raise SemilleroError("Formato de imagen no reconocido.")
        with self._lock:
            e = self._base(sp, mode, note, "foto_usuario", "user_observation")
            os.makedirs(self.img_dir, exist_ok=True)
            fname = "%s.%s" % (e["id"], ext)
            tmp = os.path.join(self.img_dir, fname + ".tmp")
            with open(tmp, "wb") as f:
                f.write(raw)
            os.replace(tmp, os.path.join(self.img_dir, fname))
            e["image"] = {"file": fname, "provider": "usuario", "verified_species": False,
                          "note": "Foto del usuario: observación sin verificar por un especialista."}
            self.data["entries"][e["id"]] = e
            _atomic_write(self.path, self.data)
            return dict(e)

    def list(self, term=""):
        t = normalize_key(term)
        with self._lock:
            out = [dict(e) for e in self.data["entries"].values() if not t or t in e["key"]]
        return sorted(out, key=lambda e: e["created_at"], reverse=True)

    def delete(self, entry_id):
        with self._lock:
            e = self.data["entries"].pop(entry_id, None)
            if not e:
                return False
            f = e.get("image", {}).get("file")
            if f:
                try:
                    os.remove(os.path.join(self.img_dir, f))
                except OSError:
                    pass
            _atomic_write(self.path, self.data)
            return True

    def image_path(self, entry_id):
        if not ID_RE.match(entry_id or ""):
            return None
        with self._lock:
            f = (self.data["entries"].get(entry_id) or {}).get("image", {}).get("file")
        p = os.path.join(self.img_dir, f) if f else None
        return p if p and os.path.exists(p) else None

    def reject(self, species, thumb):
        """El usuario dice «esta no es». Se recuerda para no volver a mostrarla y para la métrica de relevancia."""
        ok, sp, err = clean_query(species)
        if not ok:
            raise SemilleroError(err)
        url, host = wikimedia_url(thumb)
        if not url:
            raise SemilleroError("Miniatura no válida.")
        with self._lock:
            lst = self.data["rejected"].setdefault(normalize_key(sp), [])
            if url not in lst:
                lst.append(url)
                self.data["rejected"][normalize_key(sp)] = lst[-300:]
                _atomic_write(self.path, self.data)
        return True

    def rejected(self, species):
        with self._lock:
            return set(self.data["rejected"].get(normalize_key(species), []))

    def archived_thumbs(self, species):
        k = normalize_key(species)
        with self._lock:
            return {e.get("image", {}).get("thumb") for e in self.data["entries"].values() if e["key"] == k}

    def stats(self):
        """Confirmadas vs rechazadas por el usuario entre las imágenes de referencia propuestas."""
        with self._lock:
            conf = sum(1 for e in self.data["entries"].values() if e["kind"] == "referencia_externa")
            rej = sum(len(v) for v in self.data["rejected"].values())
        n = conf + rej
        return {"confirmed": conf, "rejected": rej, "n": n, "precision": round(conf / n, 4) if n else None}
