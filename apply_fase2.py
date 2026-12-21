#!/usr/bin/env python3
"""Parche de Fase 2 sobre main.py (requiere el parche de Fase 1 ya aplicado).
Quita las 8 especies fijas, hace dinámico el contador de Inicio y añade las pestañas Semillero y Evaluación.
Copia de seguridad automática; todo o nada; idempotente. Uso: python apply_fase2.py [main.py] [--dry-run]"""
import os
import re
import shutil
import sys
import time

MARK = "viridia_phase2.js"
NAV = '<button data-tab="semillero">Semillero</button><button data-tab="evalsec">Evaluación</button>'
SECTIONS = (
    '<section id="semillero" class="tab hidden"><div class="panel"><h2>Semillero</h2>'
    '<p class="muted">Archivo de imágenes de semillas y de formas de reproducción. Las imágenes de Commons se archivan como referencia sin verificar; '
    'tus fotos se guardan como observación tuya. La forma de reproducción solo aparece si tú la indicas; si no, figura como no documentada.</p>'
    '<input id="semq" placeholder="Especie (nombre científico o común)"><div id="semmodebox"></div>'
    '<button class="action" onclick="vSemBuscar()">Buscar imágenes de semillas</button><div id="semcands"></div></div>'
    '<div class="panel"><h2>Subir mi propia foto</h2><input id="semfile" type="file" accept="image/*" capture="environment">'
    '<input id="semsp" placeholder="Especie"><div id="semmode2box"></div><input id="semnote" placeholder="Nota (opcional)">'
    '<button class="action" onclick="vSemSubir()">Archivar foto</button><div id="semupout"></div></div>'
    '<div class="panel"><h2>Archivo del semillero</h2><input id="semfilter" placeholder="Filtrar por especie">'
    '<button class="action secondary" onclick="vSemListar()">Ver archivo</button><div id="semlist"></div></div></section>\n'
    '<section id="evalsec" class="tab hidden"><div class="panel"><h2>Evaluación del sistema</h2>'
    '<p class="muted">Prueba el sistema con casos de respuesta conocida (datasets/benchmark_es.json), calcula una puntuación de 0 a 100 y propone ajustes. '
    'Las propuestas requieren tu aprobación: el sistema no se modifica solo. Tarda uno o dos minutos y necesita conexión.</p>'
    '<button class="action" onclick="vEvalStart()">Ejecutar evaluación</button> '
    '<button class="action secondary" onclick="vEvalHistory()">Historial</button><div id="evalout"></div></div>'
    '<div class="panel"><h2>Tus calificaciones</h2><button class="action secondary" onclick="vFbSummary()">Ver resumen</button><div id="fbsummary"></div></div></section>\n'
)


def build_edits():
    return [
        ("especies fijas", re.compile(r"^SPECIES = \[\n.*?^\]\n", re.S | re.M),
         lambda m: "SPECIES = []  # Fase 2: catálogo dinámico (ver viridia_api.py, /api/especies)\n"),
        ("contador", re.compile(re.escape('<div class="result"><b>08</b><br><span class="muted">especies iniciales</span></div>')),
         lambda m: '<div class="result"><b id="vcount">0</b><br><span class="muted">plantas en memoria</span></div>'),
        ("pestañas", re.compile(re.escape('<button data-tab="research">Investigación</button>')), lambda m: m.group(0) + NAV),
        ("secciones", re.compile(re.escape('<section id="records" class="tab hidden">')), lambda m: SECTIONS + m.group(0)),
        ("script", re.compile(re.escape('<script src="/interface/viridia_research.js"></script>')),
         lambda m: m.group(0) + '<script src="/interface/viridia_phase2.js"></script>'),
    ]


def patch_source(src):
    if MARK in src:
        return src, "ya aplicado"
    if "viridia_api" not in src:
        return None, "falta el parche de Fase 1 (apply_fase1.py)"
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
        print("main.py ya contiene el parche de Fase 2. Nada que hacer.")
        return 0
    if dry:
        print("Dry-run correcto: los 5 puntos de anclaje existen y el resultado compila. No se escribió nada.")
        return 0
    bdir = os.path.join(os.path.dirname(path), "backups")
    os.makedirs(bdir, exist_ok=True)
    backup = os.path.join(bdir, "main_pre_fase2_%s.py" % time.strftime("%Y%m%d_%H%M%S"))
    shutil.copy2(path, backup)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(new)
    os.replace(tmp, path)
    print("Parche de Fase 2 aplicado. Copia de seguridad:", backup)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
