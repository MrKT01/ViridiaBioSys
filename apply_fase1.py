#!/usr/bin/env python3
"""Aplica el parche mínimo de Fase 1 a main.py (5.1). Hace copia de seguridad, es idempotente
y aborta sin escribir nada si algún punto de anclaje no se encuentra exactamente una vez.
Uso: python apply_fase1.py [ruta/main.py] [--dry-run]"""
import os
import re
import shutil
import sys
import time

MARK = "viridia_api"

NAV = '<button data-tab="research">Investigación</button>'
SECTION = (
    '<section id="research" class="tab hidden"><div class="panel"><h2>Investigación · Viridia Core</h2>'
    '<p class="muted">Consulta varios proveedores en paralelo (GBIF, Wikipedia, Commons), muestra la procedencia de cada dato '
    'y guarda la investigación en la memoria científica. Lo que ninguna fuente documenta se muestra como pendiente.</p>'
    '<input id="rq" placeholder="Ej. Helianthus annuus"><button class="action" onclick="vResearch()">Investigar</button>'
    '<div id="rout"></div></div>'
    '<div class="panel"><h2>Memoria científica</h2><input id="mq" placeholder="Filtrar por especie (vacío = recientes)">'
    '<button class="action" onclick="vMemSearch()">Buscar en memoria</button><div id="mout"></div></div></section>\n'
)
PILLS = ("${(s.provider_pills||[]).map(p=>'<span class=\"pill\">'+esc(p)+'</span>').join('')}")


def build_edits():
    def imp(m):
        return (m.group(1) + "\ntry:\n    import viridia_api\nexcept Exception as _viridia_err:\n"
                "    viridia_api = None\n    print('Aviso: Viridia Core no se cargó:', _viridia_err)")

    def get_hook(m):
        i1, i2 = m.group("i1"), m.group("i2")
        return ('%stry:\n%sif viridia_api and viridia_api.handle_get(self,u.path,q,'
                '{"openai":bool(OPENAI_KEY),"plantnet":bool(PLANTNET_KEY)}): return\n%sif u.path=="/health":'
                % (i1, i2, i2))

    def post_hook(m):
        ind = m.group("i")
        return (m.group("head") + ind + "if viridia_api and viridia_api.handle_post(self,self.path.split('?')[0]): return\n"
                + ind + 'if self.path=="/api/observaciones":')

    return [
        ("import", re.compile(r"^(import json, os, time, uuid, mimetypes)[ \t]*$", re.M), imp),
        ("hook GET", re.compile(r'(?P<i1>[ \t]*)try:\n(?P<i2>[ \t]*)if u\.path=="/health":'), get_hook),
        ("hook POST", re.compile(r'(?P<head>def do_POST\(self\):\n[ \t]*try:\n)(?P<i>[ \t]*)if self\.path=="/api/observaciones":'), post_hook),
        ("pestaña", re.compile(re.escape('<button data-tab="records">Registros</button>')), lambda m: NAV + m.group(0)),
        ("sección", re.compile(re.escape('<section id="records" class="tab hidden">')), lambda m: SECTION + m.group(0)),
        ("estado real", re.compile(re.escape('<span class="pill">GBIF: disponible</span><span class="pill">Wikipedia/Commons: disponible</span>')),
         lambda m: PILLS),
        ("script", re.compile(r"(status\(\);\s*</script>)(</body></html>)"),
         lambda m: m.group(1) + '<script src="/interface/viridia_research.js"></script>' + m.group(2)),
    ]


def patch_source(src):
    """Devuelve (nuevo_texto, error). Todo o nada."""
    if MARK in src:
        return src, "ya aplicado"
    for name, pat, fn in build_edits():
        n = len(pat.findall(src))
        if n != 1:
            return None, "punto de anclaje '%s' encontrado %d veces (se esperaba 1)" % (name, n)
        src = pat.sub(fn, src, count=1)
    try:
        compile(src, "main.py", "exec")
    except SyntaxError as e:
        return None, "el resultado no compila: %s" % e
    return src, None


def main(argv):
    dry = "--dry-run" in argv
    args = [a for a in argv if not a.startswith("--")]
    path = os.path.abspath(args[0]) if args else os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")
    with open(path, "r", encoding="utf-8") as f:
        src = f.read()
    new, err = patch_source(src)
    if new is None:
        print("ABORTADO, main.py no se modificó:", err)
        return 1
    if err == "ya aplicado":
        print("main.py ya contiene el parche. Nada que hacer.")
        return 0
    if dry:
        print("Dry-run correcto: los 7 puntos de anclaje existen y el resultado compila. No se escribió nada.")
        return 0
    bdir = os.path.join(os.path.dirname(path), "backups")
    os.makedirs(bdir, exist_ok=True)
    backup = os.path.join(bdir, "main_pre_fase1_%s.py" % time.strftime("%Y%m%d_%H%M%S"))
    shutil.copy2(path, backup)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(new)
    os.replace(tmp, path)
    print("Parche aplicado. Copia de seguridad:", backup)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
