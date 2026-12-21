#!/usr/bin/env python3
# Réplica reducida de main.py 5.1: conserva literalmente los puntos de anclaje del original.
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, quote
import json, os, time, uuid, mimetypes

OPENAI_KEY = ""
PLANTNET_KEY = ""
SPECIES = [
 {"name":"Aloe vera","common":"Sábila","family":"Asphodelaceae","type":"Suculenta","description":"x","cultivation":"y","pH":None,"source":"GBIF / Wikimedia Commons"},
 {"name":"Helianthus annuus","common":"Girasol","family":"Asteraceae","type":"Herbácea anual","description":"x","cultivation":"y","pH":None,"source":"GBIF / Wikimedia Commons"}
]
PAGE = r'''<!doctype html>
<html lang="es"><body>
<div class="result"><b>08</b><br><span class="muted">especies iniciales</span></div>
<div class="status" id="status"><span class="pill">Comprobando servicios…</span></div>
<nav id="nav">
<button data-tab="ai">BioIntelligence</button><button data-tab="records">Registros</button>
</nav>
<main>
<section id="records" class="tab hidden"><div class="panel"><h2>Registros locales</h2></div></section>
</main>
<script>
function esc(s){return String(s??'')}
async function status(){try{let s=await api('/api/status');document.getElementById('status').innerHTML=`<span class="pill">GBIF: disponible</span><span class="pill">Wikipedia/Commons: disponible</span><span class="pill">Pl@ntNet: ${s.plantnet?'configurada':'sin clave'}</span><span class="pill">IA: ${s.openai?'configurada':'sin clave'}</span>`}catch(e){}}
status();
</script></body></html>'''

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): pass
    def send_json(self, data, status=200):
        raw=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status); self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(raw))); self.send_header("Access-Control-Allow-Origin","null"); self.end_headers(); self.wfile.write(raw)
    def body(self):
        n=int(self.headers.get("Content-Length","0"))
        return self.rfile.read(min(n,12*1024*1024))
    def do_GET(self):
        u=urlparse(self.path); q=parse_qs(u.query)
        if u.path=="/":
            b=PAGE.encode(); self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b); return
        try:
            if u.path=="/health": return self.send_json({"ok":True,"app":"ViridiaBioSys","version":"5.1"})
            return self.send_json({"error":"Ruta no encontrada."},404)
        except Exception as e: return self.send_json({"error":"No se pudo completar la consulta: "+str(e)},502)
    def do_POST(self):
        try:
            if self.path=="/api/observaciones":
                d=json.loads(self.body().decode()); return self.send_json({"ok":True,"item":d},201)
            return self.send_json({"error":"Ruta no encontrada."},404)
        except Exception as e: return self.send_json({"error":"Error al procesar la solicitud: "+str(e)},400)

if __name__=="__main__":
    ThreadingHTTPServer(("127.0.0.1",8000),Handler).serve_forever()
