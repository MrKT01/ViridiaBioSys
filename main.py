#!/usr/bin/env python3
# ViridiaBioSys 6.0 — servidor local y arquitectura botánica integrada.
# Ejecutar: python main.py
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, quote
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
import json, os, time, uuid, mimetypes
try:
    import viridia_api
except Exception as _viridia_err:
    viridia_api = None
    print('Aviso: Viridia Core no se cargó:', _viridia_err)

HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8000"))
ROOT = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(ROOT, "viridia_datos.json")
OPENAI_KEY = os.environ.get("OPENAI_API_KEY", "")
PLANTNET_KEY = os.environ.get("PLANTNET_API_KEY", "")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4.1-mini")

SPECIES = []  # Fase 2: catálogo dinámico (ver viridia_api.py, /api/especies)

def load_db():
    try:
        with open(DB, "r", encoding="utf-8") as f: data = json.load(f)
        if not isinstance(data, dict): data = {}
        if not isinstance(data.get("observations"), list):
            legacy = data.get("observaciones")
            data["observations"] = legacy if isinstance(legacy, list) else []
        return data
    except Exception: return {"observations":[]}

def save_db(data):
    tmp = DB + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DB)

def fetch_json(url, headers=None, data=None, timeout=18):
    req = Request(url, headers=headers or {}, data=data)
    with urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))

PAGE = r'''<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ViridiaBioSys</title>
<style>
:root{--forest:#173d2d;--leaf:#477b51;--mint:#e7f0e7;--paper:#f7faf6;--earth:#a77b50;--ink:#1d3025}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:15px system-ui, sans-serif}
header{background:linear-gradient(120deg,#173d2d,#477b51);color:white;padding:20px 17px 16px}
.brand{font-size:24px;font-weight:800;letter-spacing:.2px}.sub{opacity:.88;font-size:12px;margin-top:3px}
.status{display:flex;gap:7px;flex-wrap:wrap;margin-top:12px}.pill{background:#ffffff20;border:1px solid #ffffff55;border-radius:30px;padding:5px 9px;font-size:11px}
nav{display:flex;overflow:auto;gap:7px;padding:10px;background:white;position:sticky;top:0;z-index:3;border-bottom:1px solid #dce7dc}
nav button{white-space:nowrap;border:0;border-radius:20px;background:#edf3ed;padding:9px 12px;color:#254832;font-weight:650}
nav button.active{background:var(--forest);color:white}
main{max-width:850px;margin:auto;padding:15px}.panel{background:white;border:1px solid #e0e9df;border-radius:16px;padding:15px;margin:0 0 13px;box-shadow:0 3px 12px #163d2d0a}
h2{font-size:19px;margin:0 0 10px;color:var(--forest)}h3{font-size:15px;margin:12px 0 6px;color:var(--forest)}
p{line-height:1.5;margin:7px 0}.muted{color:#68786c;font-size:12px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:9px}
input,select,textarea{width:100%;padding:11px;border:1px solid #cbd9cb;border-radius:10px;background:#fff;font:inherit;margin:5px 0 10px}
textarea{min-height:85px;resize:vertical}button.action{border:0;background:var(--leaf);color:white;padding:10px 14px;border-radius:10px;font-weight:700}
button.secondary{background:#edf3ed;color:#254832}.species{border:1px solid #e0e9df;border-radius:12px;padding:12px;margin:8px 0}
.species button{margin-top:7px}.tag{display:inline-block;background:var(--mint);padding:3px 8px;border-radius:20px;font-size:11px;margin:2px}
img.plate{width:100%;max-height:310px;object-fit:contain;background:#f3f6f1;border-radius:10px;margin-top:8px}.scan-preview{display:block;max-width:100%;max-height:320px;object-fit:contain;margin:8px auto;border-radius:12px;background:#f3f6f1}.metric{border:1px solid #e0e9df;border-radius:10px;padding:9px;margin:7px 0}.metric small{display:block;color:#68786c;margin-top:3px}.stage{padding:7px 10px;border-left:3px solid #477b51;background:#f6faf5;margin:6px 0}
.result{border-left:3px solid var(--leaf);padding:8px 11px;margin:8px 0;background:#f6faf5}
.hidden{display:none}.error{color:#9b342b}.ok{color:#27643b}
footer{text-align:center;padding:20px;color:#728075;font-size:11px}
#intro{position:fixed;inset:0;background:#173d2d;z-index:10;color:white;display:flex;align-items:center;justify-content:center;flex-direction:column;transition:opacity .35s}
#intro .seed{font-size:42px;animation:sprout 1s ease-out}#intro small{margin-top:8px;letter-spacing:2px}
@keyframes sprout{0%{transform:scale(.4) rotate(-20deg);opacity:0}70%{transform:scale(1.12)}100%{transform:scale(1);opacity:1}}
@media(min-width:700px){main{padding:22px}.panel{padding:19px}}
</style></head><body>
<div id="intro"><div class="seed">🌱</div><div class="brand">ViridiaBioSys</div><small>INTELIGENCIA BOTÁNICA</small><button class="action" style="margin-top:22px" onclick="closeIntro()">Entrar</button></div>
<header><div class="brand">🌿 ViridiaBioSys</div><div class="sub">Sistema de Inteligencia Botánica · Enciclopedia híbrida</div><div class="status" id="status"><span class="pill">Comprobando servicios…</span></div></header>
<nav id="nav">
<button class="active" data-tab="home">Inicio</button><button data-tab="ency">Enciclopedia</button><button data-tab="scanner">BioScanner</button><button data-tab="morph">BioMorph</button><button data-tab="cult">Suelo y cultivo</button><button data-tab="growth">Crecimiento</button><button data-tab="ai">BioIntelligence</button><button data-tab="research">Investigación</button><button data-tab="semillero">Semillero</button><button data-tab="evalsec">Evaluación</button><button data-tab="records">Registros</button>
</nav>
<main>
<section id="home" class="tab">
<div class="panel"><h2>Centro botánico</h2><p>Consulta especies, busca referencias visuales anatómicas, registra observaciones y solicita análisis asistido por IA cuando la API esté configurada.</p><div class="grid"><div class="result"><b id="vcount">0</b><br><span class="muted">plantas en memoria</span></div><div class="result"><b>GBIF</b><br><span class="muted">taxonomía consultable</span></div><div class="result"><b>Commons</b><br><span class="muted">imágenes con licencia</span></div></div></div>
<div class="panel"><h2>Buscar una especie</h2><input id="quick" placeholder="Ej. Aloe vera o Monstera deliciosa"><button class="action" onclick="searchSpecies('quick')">Consultar</button><div id="quickout"></div></div>
<div class="panel"><h2>Integridad científica</h2><p>Los datos no verificados se muestran como desconocidos. Las ilustraciones genéricas se identifican como referencias generales y no como anatomía exacta de una especie.</p></div>
</section>
<section id="ency" class="tab hidden"><div class="panel"><h2>Enciclopedia botánica</h2><input id="speciesq" placeholder="Nombre común o científico"><button class="action" onclick="searchSpecies('speciesq')">Buscar</button><div id="speciesout"></div></div><div class="panel"><h2>Taxonomía externa · GBIF</h2><input id="gbifq" placeholder="Nombre científico"><button class="action" onclick="gbif()">Consultar GBIF</button><div id="gbifout"></div></div></section>
<section id="scanner" class="tab hidden">
<div class="panel"><h2>BioScanner · Biometría morfológica</h2><p class="muted">Extrae descriptores aproximados de color, geometría, proporciones y textura. No confunde esos indicadores con anatomía microscópica ni identificación taxonómica.</p>
<label for="plantimage"><b>Elegir fotografía del almacenamiento</b></label><input id="plantimage" type="file" accept="image/jpeg,image/png,image/webp"><label for="plantcamera"><b>O tomar fotografía ahora</b></label><input id="plantcamera" type="file" accept="image/*" capture="environment"><p class="muted">En Android se abrirá el selector del teléfono. Puedes elegir una imagen de Descargas, Imágenes, Galería o Google Fotos según las aplicaciones disponibles. Viridia solo recibe la foto que selecciones.</p><div id="scanpreview"></div><select id="organ"><option value="auto">Órgano automático</option><option value="leaf">Hoja</option><option value="flower">Flor</option><option value="fruit">Fruto</option><option value="bark">Corteza</option><option value="root">Raíz</option><option value="stem">Tallo</option><option value="seed">Semilla</option></select>
<input id="morphcandidate" placeholder="Especie candidata (opcional; para contrastar con Wikipedia)"><button class="action" onclick="morphAnalyze()">Analizar patrones</button> <button class="action secondary" onclick="morphAssociate()">Asociar especie con Wikipedia + GBIF</button> <button class="action secondary" onclick="identify()">Identificar con Pl@ntNet</button><div id="scanout"></div></div>
<div class="panel"><h2>Biblioteca morfológica propia</h2><p class="muted">Sube fotografías etiquetadas con una especie para construir un conjunto de ejemplos local. Cada ejemplo podrá compararse con nuevas imágenes. Etiqueta solo cuando conozcas la especie.</p>
<label for="morphfile"><b>Fotografía de referencia</b></label><input id="morphfile" type="file" accept="image/jpeg,image/png,image/webp"><div id="morphpreview"></div><input id="morphspecies" placeholder="Nombre científico o común confirmado"><input id="morphnote" placeholder="Nota de campo (opcional)"><button class="action" onclick="morphUpload()">Guardar fotografía etiquetada</button> <button class="action secondary" onclick="morphList()">Ver biblioteca</button><div id="morphlib"></div></div></section>
<section id="morph" class="tab hidden"><div class="panel"><h2>BioMorph · Anatomía y morfología</h2><p>Busca láminas y fotografías en Wikimedia Commons. Se muestra autoría, licencia y enlace original cuando esos metadatos están disponibles.</p><input id="morphq" placeholder="Ej. Monstera deliciosa leaf anatomy"><select id="organq"><option>plant anatomy</option><option>root anatomy cross section</option><option>stem cross section</option><option>leaf cross section</option><option>flower anatomy</option><option>plant morphology illustration</option></select><button class="action" onclick="visuals()">Buscar láminas</button><div id="visualout"></div></div></section>
<section id="cult" class="tab hidden"><div class="panel"><h2>Suelo y cultivo</h2><input id="cultq" placeholder="Especie"><button class="action" onclick="cultivation()">Consultar ficha</button><div id="cultout"></div><p class="muted">pH, profundidad y espaciamiento no se completan con valores inventados: deben proceder de una fuente específica.</p></div></section>
<section id="growth" class="tab hidden"><div class="panel"><h2>Seguimiento de crecimiento</h2><p>Registra mediciones reales para observar la evolución de tu planta.</p><input id="gname" placeholder="Nombre o especie"><input id="gheight" type="number" min="0" step="0.1" placeholder="Altura en cm"><input id="gnotes" placeholder="Observaciones (opcional)"><button class="action" onclick="saveGrowth()">Guardar medición</button><div id="growthout"></div></div></section>
<section id="ai" class="tab hidden"><div class="panel"><h2>BioIntelligence · Asistente multimodal y voz</h2><p class="muted">El asistente interpreta preguntas y descriptores morfológicos mediante el modelo configurado. La entrada por micrófono y la lectura usan las funciones de voz del navegador; requieren permiso y compatibilidad del dispositivo.</p><textarea id="question" placeholder="Pregunta sobre morfología, taxonomía, síntomas o cultivo…"></textarea><button class="action" onclick="askAI()">Analizar</button> <button class="action secondary" onclick="voiceChat()">🎙 Conversar por voz</button> <button class="action secondary" onclick="startVoiceInput()">Dictar texto</button> <button class="action secondary" onclick="stopVoiceInput()">Detener micrófono</button> <button class="action secondary" onclick="stopVoiceOutput()">Detener voz</button><div id="voicestatus" class="muted"></div><div id="aiout"></div></div></section>
<section id="research" class="tab hidden"><div class="panel"><h2>Investigación · Viridia Core</h2><p class="muted">Consulta varios proveedores en paralelo (GBIF, Wikipedia, Commons), muestra la procedencia de cada dato y guarda la investigación en la memoria científica. Lo que ninguna fuente documenta se muestra como pendiente.</p><input id="rq" placeholder="Ej. Helianthus annuus"><button class="action" onclick="vResearch()">Investigar</button><div id="rout"></div></div><div class="panel"><h2>Memoria científica</h2><input id="mq" placeholder="Filtrar por especie (vacío = recientes)"><button class="action" onclick="vMemSearch()">Buscar en memoria</button><div id="mout"></div></div></section>
<section id="semillero" class="tab hidden"><div class="panel"><h2>Semillero</h2><p class="muted">Archivo de imágenes de semillas y de formas de reproducción. Las imágenes de Commons se archivan como referencia sin verificar; tus fotos se guardan como observación tuya. La forma de reproducción solo aparece si tú la indicas; si no, figura como no documentada.</p><input id="semq" placeholder="Especie (nombre científico o común)"><div id="semmodebox"></div><button class="action" onclick="vSemBuscar()">Buscar imágenes de semillas</button><div id="semcands"></div></div><div class="panel"><h2>Subir mi propia foto</h2><input id="semfile" type="file" accept="image/*" capture="environment"><input id="semsp" placeholder="Especie"><div id="semmode2box"></div><input id="semnote" placeholder="Nota (opcional)"><button class="action" onclick="vSemSubir()">Archivar foto</button><div id="semupout"></div></div><div class="panel"><h2>Archivo del semillero</h2><input id="semfilter" placeholder="Filtrar por especie"><button class="action secondary" onclick="vSemListar()">Ver archivo</button><div id="semlist"></div></div></section>
<section id="evalsec" class="tab hidden"><div class="panel"><h2>Evaluación del sistema</h2><p class="muted">Prueba el sistema con casos de respuesta conocida (datasets/benchmark_es.json), calcula una puntuación de 0 a 100 y propone ajustes. Las propuestas requieren tu aprobación: el sistema no se modifica solo. Tarda uno o dos minutos y necesita conexión.</p><button class="action" onclick="vEvalStart()">Ejecutar evaluación</button> <button class="action secondary" onclick="vEvalHistory()">Historial</button><div id="evalout"></div></div><div class="panel"><h2>Tus calificaciones</h2><button class="action secondary" onclick="vFbSummary()">Ver resumen</button><div id="fbsummary"></div></div></section>
<section id="records" class="tab hidden"><div class="panel"><h2>Registros locales</h2><p>Las observaciones se guardan en viridia_datos.json en el directorio del proyecto.</p><div id="recordsout"></div><button class="action secondary" onclick="loadRecords()">Actualizar registros</button></div></section>
</main><footer>ViridiaBioSys 6.0 · Datos externos sujetos a disponibilidad · No sustituye diagnóstico botánico experto</footer>
<script>
function closeIntro(){let e=document.getElementById('intro');e.style.opacity='0';setTimeout(()=>e.remove(),380)}
setTimeout(()=>{if(document.getElementById('intro'))closeIntro()},1800);
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{document.querySelectorAll('nav button').forEach(x=>x.classList.remove('active'));b.classList.add('active');document.querySelectorAll('.tab').forEach(x=>x.classList.add('hidden'));document.getElementById(b.dataset.tab).classList.remove('hidden');if(b.dataset.tab==='records')loadRecords()});
async function api(path,opts){let r=await fetch(path,opts);let j=await r.json();if(!r.ok)throw Error(j.error||'Error del servidor');return j}
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function status(){try{let s=await api('/api/status');document.getElementById('status').innerHTML=`${(s.provider_pills||[]).map(p=>'<span class="pill">'+esc(p)+'</span>').join('')}<span class="pill">Pl@ntNet: ${s.plantnet?'configurada':'sin clave'}</span><span class="pill">IA: ${s.openai?'configurada':'sin clave'}</span><span class="pill">Muestras morfológicas: ${s.morphology_samples??0}</span>`}catch(e){document.getElementById('status').textContent='No se pudo comprobar el servidor'}}
async function searchSpecies(id){let q=document.getElementById(id).value.trim(),out=id==='quick'?'quickout':'speciesout';if(!q)return;try{let d=await api('/api/especies?q='+encodeURIComponent(q));document.getElementById(out).innerHTML=d.items.map(s=>`<div class="species"><b>${esc(s.name)}</b> · ${esc(s.common)}<br><span class="tag">${esc(s.family)}</span><span class="tag">${esc(s.type)}</span><p>${esc(s.description)}</p><button class="action secondary" onclick="document.getElementById('cultq').value='${esc(s.name)}';cultivation()">Ficha de cultivo</button><button class="action secondary" onclick="document.getElementById('morphq').value='${esc(s.name)}';visuals()">Ver anatomía</button></div>`).join('')||'Sin coincidencias.'}catch(e){document.getElementById(out).textContent=e.message}}
async function gbif(){let q=document.getElementById('gbifq').value.trim();if(!q)return;let o=document.getElementById('gbifout');o.textContent='Consultando GBIF…';try{let d=await api('/api/gbif?q='+encodeURIComponent(q));o.innerHTML=`<div class="result"><b>${esc(d.scientificName||q)}</b><p>Rango: ${esc(d.rank||'No informado')} · Familia: ${esc(d.family||'No informada')}</p><p>Estado: ${esc(d.status||'No informado')} · Clave GBIF: ${esc(d.key||'—')}</p><a href="${esc(d.url)}" target="_blank">Abrir registro GBIF</a></div>`}catch(e){o.textContent=e.message}}
async function visuals(){let q=document.getElementById('morphq').value.trim(),organ=document.getElementById('organq').value,o=document.getElementById('visualout');if(!q)q='plant';o.textContent='Buscando material visual…';try{let d=await api('/api/visuals?q='+encodeURIComponent(q+' '+organ));o.innerHTML=d.items.map(x=>`<div class="species"><b>${esc(x.title)}</b><img class="plate" src="${esc(x.thumb)}" loading="lazy"><p class="muted">Autoría: ${esc(x.artist||'No indicada')} · Licencia: ${esc(x.license||'Consultar archivo')}</p><p><a href="${esc(x.page)}" target="_blank">Ver archivo y condiciones de uso</a></p></div>`).join('')||'No se encontraron imágenes. Prueba el nombre científico o un término anatómico más general.'}catch(e){o.textContent=e.message}}
async function cultivation(){let q=document.getElementById('cultq').value.trim(),o=document.getElementById('cultout');if(!q)return;try{let d=await api('/api/especies?q='+encodeURIComponent(q));if(!d.items.length){o.textContent='No hay ficha local para esa especie. Busca primero en la enciclopedia.';return}let s=d.items[0];o.innerHTML=`<div class="result"><b>${esc(s.name)} (${esc(s.common)})</b><p>${esc(s.cultivation)}</p><p>pH específico: <b>No verificado</b></p><p>Profundidad de siembra: <b>No verificada</b></p><p>Espaciamiento: <b>No verificado</b></p><span class="muted">Ficha orientativa; valida las condiciones según cultivar, clima y fuente técnica.</span></div>`}catch(e){o.textContent=e.message}}
async function identify(){let f=document.getElementById('plantimage').files[0],o=document.getElementById('scanout');if(!f){o.textContent='Selecciona una fotografía primero.';return}o.textContent='Analizando imagen…';let fd=new FormData();fd.append('image',f);fd.append('organ',document.getElementById('organ').value);try{let d=await api('/api/identify',{method:'POST',body:fd});o.innerHTML=d.results.map(x=>`<div class="result"><b>${esc(x.name)}</b> · ${Math.round(x.score*100)}%<p>${esc(x.common||'Nombre común no disponible')}</p></div>`).join('')||'Sin resultados'}catch(e){o.textContent=e.message}}
async function imageData(file){return new Promise((resolve,reject)=>{const r=new FileReader();r.onerror=()=>reject(Error('No se pudo leer la fotografía.'));r.onload=()=>{const im=new Image();im.onerror=()=>reject(Error('La imagen no es válida.'));im.onload=()=>{const scale=Math.min(1,1600/Math.max(im.width,im.height));const c=document.createElement('canvas');c.width=Math.max(1,Math.round(im.width*scale));c.height=Math.max(1,Math.round(im.height*scale));c.getContext('2d').drawImage(im,0,0,c.width,c.height);resolve(c.toDataURL('image/jpeg',0.88))};im.src=r.result};r.readAsDataURL(file)})}
function featureHtml(f){
 const info=[
 ['green_pixel_ratio','Píxeles verdosos','Fracción de píxeles que cumplen una regla RGB (G > R×1,08; G > B×1,03; G > 45). No detecta clorofila ni distingue hoja de fondo verde.'],
 ['mean_red','Rojo medio','Promedio del canal rojo en toda la imagen, normalizado entre 0 y 1.'],
 ['mean_green','Verde medio','Promedio del canal verde en toda la imagen, normalizado entre 0 y 1.'],
 ['mean_blue','Azul medio','Promedio del canal azul en toda la imagen, normalizado entre 0 y 1.'],
 ['mean_saturation','Saturación media','Intensidad cromática aproximada calculada desde RGB; depende de cámara, luz y balance de blancos.'],
 ['mean_brightness','Luminosidad media','Promedio del canal más intenso por píxel; no es una medición física de iluminación.'],
 ['green_bbox_aspect_ratio','Relación ancho/alto de región verde','Ancho del rectángulo que contiene los píxeles verdosos dividido por su alto.'],
 ['green_bbox_fill','Ocupación del rectángulo verde','Proporción de píxeles verdosos dentro de ese rectángulo delimitador.'],
 ['green_shape_circularity','Circularidad aproximada','4π×área/perímetro² de la máscara verde. Cerca de 1 indica forma compacta; bordes pixelados afectan el valor.'],
 ['green_center_x','Centro horizontal de región verde','Posición relativa del centro de la región verde en la imagen (0 izquierda, 1 derecha).'],
 ['green_center_y','Centro vertical de región verde','Posición relativa del centro de la región verde (0 arriba, 1 abajo).'],
 ['edge_density','Densidad de bordes','Promedio de respuesta del filtro FIND_EDGES en escala de grises. No cuenta nervaduras botánicas.'],
 ['image_aspect_ratio','Relación de aspecto de foto','Ancho original dividido por alto original.']
 ];
 return info.map(([k,label,desc])=>`<div class="metric"><b>${label}</b>: ${esc(f[k]??'—')}<small>${desc}</small></div>`).join('');
}
function showSelectedImage(inputId,targetId){
 const f=document.getElementById(inputId).files[0],o=document.getElementById(targetId);
 if(!f){o.innerHTML='';return}
 if(!/^image\/(jpeg|png|webp)$/.test(f.type)){o.textContent='Formato no compatible. Elige JPEG, PNG o WEBP.';return}
 if(f.size>12*1024*1024){o.textContent='La foto supera 12 MB. Elige una imagen más pequeña.';return}
 const u=URL.createObjectURL(f);o.innerHTML=`<img class="scan-preview" alt="Vista previa de la fotografía seleccionada" src="${u}"><p class="muted">${esc(f.name)} · ${(f.size/1024/1024).toFixed(2)} MB</p>`;
}
document.getElementById('plantimage').addEventListener('change',()=>showSelectedImage('plantimage','scanpreview'));
document.getElementById('plantcamera').addEventListener('change',()=>{const c=document.getElementById('plantcamera').files[0];if(c){const dt=new DataTransfer();dt.items.add(c);document.getElementById('plantimage').files=dt.files;showSelectedImage('plantimage','scanpreview')}});
document.getElementById('morphfile').addEventListener('change',()=>showSelectedImage('morphfile','morphpreview'));
async function morphAnalyze(){
 const f=document.getElementById('plantimage').files[0],o=document.getElementById('scanout');
 if(!f){o.textContent='Selecciona una fotografía del teléfono primero.';return}
 o.innerHTML='<div class="stage">1/4 · Leyendo y normalizando la imagen…</div>';
 try{
  const image_data_url=await imageData(f);
  o.innerHTML+='<div class="stage">2/4 · Midiendo color, región verdosa, geometría y textura…</div>';
  const d=await api('/api/morphology/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({data_url:image_data_url,organ:document.getElementById('organ').value})});
  window.lastMorph=d;window.lastMorphImageData=image_data_url;
  o.innerHTML='<div class="result"><b>Análisis '+esc(d.id)+'</b><p>'+esc(d.interpretation)+'</p></div>'+
   '<div class="stage">3/4 · Descriptores extraídos. Revisa qué midió el sistema:</div>'+
   '<h3>Qué partes de la fotografía considera</h3>'+
   '<div class="metric"><b>Color global</b><small>RGB, saturación y luminosidad en toda la imagen.</small></div>'+
   '<div class="metric"><b>Región verdosa</b><small>Busca píxeles con predominio del canal verde y calcula su distribución y contorno aproximado. Es una máscara heurística, no segmentación botánica validada.</small></div>'+
   '<div class="metric"><b>Geometría</b><small>Calcula proporción ancho/alto, ocupación, circularidad aproximada y centro de la región detectada.</small></div>'+
   '<div class="metric"><b>Textura</b><small>Aplica un filtro de bordes a escala de grises. No identifica nervaduras, tricomas, estomas ni tejidos.</small></div>'+
   '<h3>Mediciones obtenidas</h3>'+featureHtml(d.features)+
   '<div class="stage">4/4 · Comparación con tus fotografías etiquetadas:</div>';
  o.innerHTML+=d.matches.length?d.matches.map(x=>`<div class="result"><b>${esc(x.species)}</b> · similitud relativa ${Math.round(x.similarity*100)}% · ${x.examples} ejemplo(s) · distancia ${esc(x.distance)}</div>`).join(''):'<p class="muted">Biblioteca vacía o sin ejemplos compatibles. Añade fotografías de especies confirmadas y del mismo órgano para comparar.</p>';
  o.innerHTML+='<h3>Limitaciones del análisis</h3><p class="muted">'+(d.notes||[]).map(esc).join(' ')+'</p><p class="muted">La similitud es una distancia matemática relativa, no una probabilidad de que la especie sea correcta. El fondo, la iluminación, la escala, la orientación y el órgano fotografiado influyen.</p>'+
   '<button class="action" onclick="morphAssociate()">Asociar con conocimiento Wikipedia + GBIF</button> <button class="action secondary" onclick="morphAsk()">Interpretar con BioIntelligence</button> <button class="action secondary" onclick="morphSaveScanned()">Guardar esta foto en biblioteca</button><div class="metric"><b>¿La identificación fue incorrecta?</b><small>Escribe el nombre correcto. La fotografía y sus descriptores se guardarán como nuevo ejemplo etiquetado para futuras comparaciones.</small><input id="morphcorrection" placeholder="Especie correcta (nombre común o científico)"><input id="morphcorrectionnote" placeholder="Qué se confundió (opcional)"><button class="action" onclick="morphCorrect()">Corregir identificación y aprender ejemplo</button><div id="morphfeedback"></div></div>';
 }catch(e){o.innerHTML='<p class="error">'+esc(e.message)+'</p>'}
}
async function morphAssociate(){
 const o=document.getElementById('scanout');if(!window.lastMorph){o.textContent='Primero analiza una fotografía.';return}
 o.insertAdjacentHTML('beforeend','<div class="stage">Asociando descriptores con ejemplos etiquetados y consultando GBIF/Wikipedia…</div>');
 try{const d=await api('/api/morphology/associate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({analysis_id:window.lastMorph.id,candidate:document.getElementById('morphcandidate').value.trim()})});
 let html='<h3>Asociación de especie y conocimiento externo</h3><p class="muted">'+esc(d.note||'')+'</p>';
 html+=(d.candidates||[]).map(c=>'<div class="result"><b>'+esc(c.canonical_name||c.candidate)+'</b>'+(c.similarity!==null&&c.similarity!==undefined?' · similitud local '+Math.round(c.similarity*100)+'%':'')+' · '+esc(c.examples)+' ejemplo(s)'+(c.wikipedia?'<p>'+esc(c.wikipedia)+'</p>':'<p>Wikipedia no devolvió descripción.</p>')+(c.wikipedia_url?'<a target="_blank" rel="noopener" href="'+esc(c.wikipedia_url)+'">Consultar artículo</a>':'')+'<p class="muted">'+esc(c.warning)+'</p></div>').join('')||'<p>No hay candidatos: etiqueta algunas fotografías primero.</p>';
 o.insertAdjacentHTML('beforeend',html);
 }catch(e){o.insertAdjacentHTML('beforeend','<p class="error">'+esc(e.message)+'</p>')}
}
async function morphCorrect(){
 const sp=document.getElementById('morphcorrection').value.trim(),note=document.getElementById('morphcorrectionnote').value.trim(),o=document.getElementById('morphfeedback');
 if(!window.lastMorph){o.textContent='No hay análisis activo.';return}if(!sp){o.textContent='Escribe la especie correcta.';return}
 o.textContent='Guardando corrección…';try{const d=await api('/api/morphology/correct',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({analysis_id:window.lastMorph.id,corrected_species:sp,note})});o.textContent=d.message+' Ejemplos etiquetados: '+d.feedback_count+'.';await morphList()}catch(e){o.textContent=e.message}
}
async function morphAsk(){if(!window.lastMorph)return;document.getElementById('question').value='Interpreta con cautela este análisis morfológico. Explica qué descriptores son útiles, qué limitaciones tienen y qué observaciones adicionales permitirían diferenciar especies. No inventes una identificación. Datos: '+JSON.stringify({organ:window.lastMorph.organ,features:window.lastMorph.features,candidates:window.lastMorph.matches});document.querySelector('nav button[data-tab="ai"]').click();await askAI()}
async function morphSaveScanned(){const sp=document.getElementById('morphspecies').value.trim(),o=document.getElementById('scanout');if(!window.lastMorphImageData){o.textContent='Primero analiza una fotografía.';return}if(!sp){o.textContent='Escribe la especie confirmada en el campo de la Biblioteca morfológica.';return}try{await api('/api/morphology/library',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({data_url:window.lastMorphImageData,species:sp,organ:document.getElementById('organ').value,note:'Guardada desde BioScanner tras análisis morfológico'})});o.insertAdjacentHTML('beforeend','<p class=\"ok\">Fotografía añadida a la biblioteca etiquetada.</p>');await morphList()}catch(e){o.insertAdjacentHTML('beforeend','<p class=\"error\">'+esc(e.message)+'</p>')}}
async function morphUpload(){const f=document.getElementById('morphfile').files[0],sp=document.getElementById('morphspecies').value.trim(),o=document.getElementById('morphlib');if(!f||!sp){o.textContent='Selecciona una fotografía e indica la especie.';return}o.textContent='Guardando ejemplo…';try{const d=await api('/api/morphology/library',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({data_url:await imageData(f),species:sp,organ:document.getElementById('organ').value,note:document.getElementById('morphnote').value})});o.textContent='Fotografía guardada y etiquetada. Ya participa en la comparación local.';await morphList()}catch(e){o.textContent=e.message}}
async function morphList(){const o=document.getElementById('morphlib');try{const d=await api('/api/morphology/library');o.innerHTML=d.items.map(x=>`<div class="species"><b>${esc(x.species)}</b> <span class="tag">${esc(x.organ)}</span><img class="plate" src="/api/morphology/image/${encodeURIComponent(x.id)}" loading="lazy"><p class="muted">${esc(x.created_at)} · ${esc(x.note||'Sin nota')}</p></div>`).join('')||'La biblioteca está vacía.'}catch(e){o.textContent=e.message}}
let voiceRecognition=null;
function startVoiceInput(){const SR=window.SpeechRecognition||window.webkitSpeechRecognition,o=document.getElementById('voicestatus');if(!SR){o.textContent='Este navegador no ofrece reconocimiento de voz. Puedes escribir la consulta.';return}try{if(voiceRecognition)voiceRecognition.stop();voiceRecognition=new SR();voiceRecognition.lang='es-CL';voiceRecognition.interimResults=true;voiceRecognition.continuous=false;voiceRecognition.onresult=e=>{let t='';for(let i=e.resultIndex;i<e.results.length;i++)t+=e.results[i][0].transcript;document.getElementById('question').value=t};voiceRecognition.onerror=e=>o.textContent='Micrófono: '+e.error;voiceRecognition.onend=()=>{if(!o.textContent.startsWith('Micrófono:'))o.textContent='Dictado finalizado.'};o.textContent='Solicitando permiso del micrófono…';voiceRecognition.start()}catch(e){o.textContent='No se pudo iniciar el micrófono: '+e.message}}
function stopVoiceInput(){if(voiceRecognition){voiceRecognition.stop();voiceRecognition=null}document.getElementById('voicestatus').textContent='Micrófono detenido.'}
function stopVoiceOutput(){if('speechSynthesis'in window)speechSynthesis.cancel()}
function voiceChat(){const SR=window.SpeechRecognition||window.webkitSpeechRecognition,o=document.getElementById('voicestatus');if(!SR){o.textContent='Reconocimiento de voz no compatible; usa Dictar texto o escribe.';return}try{if(voiceRecognition)voiceRecognition.stop();voiceRecognition=new SR();document.getElementById('question').value='';voiceRecognition.lang='es-CL';voiceRecognition.continuous=false;voiceRecognition.interimResults=false;voiceRecognition.onresult=e=>{document.getElementById('question').value=e.results[0][0].transcript;o.textContent='Consulta reconocida. Procesando respuesta…'};voiceRecognition.onerror=e=>o.textContent='Micrófono: '+e.error;voiceRecognition.onend=()=>{if(document.getElementById('question').value.trim())askAI(true)};o.textContent='Escuchando… habla ahora.';voiceRecognition.start()}catch(e){o.textContent='No se pudo iniciar la conversación por voz: '+e.message}}
function speakAnswer(t){if(!('speechSynthesis'in window)){document.getElementById('voicestatus').textContent='Síntesis de voz no disponible.';return}speechSynthesis.cancel();const u=new SpeechSynthesisUtterance(t);u.lang='es-CL';const v=speechSynthesis.getVoices().find(x=>/^es(-|_)/i.test(x.lang));if(v)u.voice=v;speechSynthesis.speak(u)}
async function saveGrowth(){let name=document.getElementById('gname').value.trim(),height=document.getElementById('gheight').value,notes=document.getElementById('gnotes').value;if(!name||height===''){alert('Indica especie y altura.');return}try{await api('/api/observaciones',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({species:name,height:Number(height),notes:notes,type:'crecimiento'})});document.getElementById('growthout').textContent='Medición guardada.';loadRecords()}catch(e){document.getElementById('growthout').textContent=e.message}}
async function loadRecords(){let o=document.getElementById('recordsout');try{let d=await api('/api/observaciones');o.innerHTML=d.items.map(x=>`<div class="result"><b>${esc(x.species)}</b> · ${esc(x.type||'observación')} · ${esc(x.date)}<p>${x.height!==undefined?'Altura: '+esc(x.height)+' cm · ':''}${esc(x.notes||'')}</p></div>`).join('')||'Aún no hay registros.'}catch(e){o.textContent=e.message}}
async function askAI(speak=false){let q=document.getElementById('question').value.trim(),o=document.getElementById('aiout');if(!q)return;o.textContent='Procesando consulta…';try{let d=await api('/api/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q,image_data_url:window.lastMorphImageData||null})});window.lastMorphImageData=null;o.innerHTML='<div class="result">'+esc(d.answer).replace(/\n/g,'<br>')+'</div><button class="action secondary" id="speakanswer">🔊 Escuchar respuesta</button>';document.getElementById('speakanswer').onclick=()=>speakAnswer(d.answer);if(speak)speakAnswer(d.answer)}catch(e){o.textContent=e.message}}
status();
</script><script src="/interface/viridia_research.js"></script><script src="/interface/viridia_phase2.js"></script></body></html>'''

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): print("%s - %s" % (self.address_string(), fmt % args))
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
            if viridia_api and viridia_api.handle_get(self,u.path,q,{"openai":bool(OPENAI_KEY),"plantnet":bool(PLANTNET_KEY)}): return
            if u.path=="/health": return self.send_json({"ok":True,"app":"ViridiaBioSys","version":"5.1"})
            if u.path=="/api/status": return self.send_json({"ok":True,"openai":bool(OPENAI_KEY),"plantnet":bool(PLANTNET_KEY),"gbif":True,"commons":True})
            if u.path=="/api/especies":
                term=q.get("q",[""])[0].lower()
                items=[s for s in SPECIES if term in s["name"].lower() or term in s["common"].lower() or term in s["family"].lower()]
                return self.send_json({"items":items})
            if u.path=="/api/observaciones": return self.send_json({"items":load_db()["observations"]})
            if u.path=="/api/gbif":
                name=q.get("q",[""])[0].strip()
                if not name: return self.send_json({"error":"Indica un nombre científico."},400)
                match=fetch_json("https://api.gbif.org/v1/species/match?name="+quote(name))
                key=match.get("usageKey")
                if not key: return self.send_json({"error":"GBIF no encontró una coincidencia taxonómica."},404)
                d=fetch_json("https://api.gbif.org/v1/species/"+str(key))
                return self.send_json({"scientificName":d.get("scientificName"),"rank":d.get("rank"),"family":d.get("family"),"status":d.get("taxonomicStatus"),"key":key,"url":"https://www.gbif.org/species/"+str(key)})
            if u.path=="/api/visuals":
                term=q.get("q",["plant anatomy"])[0]
                apiurl=("https://commons.wikimedia.org/w/api.php?action=query&generator=search&gsrsearch="+quote(term)+"&gsrnamespace=6&gsrlimit=12&prop=imageinfo&iiprop=url|extmetadata&iiurlwidth=700&format=json")
                d=fetch_json(apiurl,{"User-Agent":"ViridiaBioSys/5.1 (educational botanical project)"})
                pages=d.get("query",{}).get("pages",{}); items=[]
                for p in pages.values():
                    ii=(p.get("imageinfo") or [{}])[0]; meta=ii.get("extmetadata",{})
                    def val(k):
                        x=meta.get(k,{})
                        return x.get("value","") if isinstance(x,dict) else ""
                    items.append({"title":p.get("title","").replace("File:",""),"thumb":ii.get("thumburl") or ii.get("url",""),"page":ii.get("descriptionurl",""),"artist":val("Artist") or val("Credit"),"license":val("LicenseShortName")})
                return self.send_json({"items":items,"source":"Wikimedia Commons"})
            return self.send_json({"error":"Ruta no encontrada."},404)
        except HTTPError as e: return self.send_json({"error":"Servicio externo respondió HTTP "+str(e.code)},502)
        except Exception as e: return self.send_json({"error":"No se pudo completar la consulta: "+str(e)},502)
    def do_POST(self):
        try:
            if viridia_api and viridia_api.handle_post(self,self.path.split('?')[0]): return
            if self.path=="/api/observaciones":
                d=json.loads(self.body().decode()); item={"id":str(uuid.uuid4()),"date":time.strftime("%Y-%m-%d %H:%M"),"species":str(d.get("species","Sin identificar")),"type":d.get("type","observación"),"notes":str(d.get("notes",""))}
                if "height" in d: item["height"]=float(d["height"])
                db=load_db(); db["observations"].append(item); save_db(db); return self.send_json({"ok":True,"item":item},201)
            if self.path=="/api/identify":
                if not PLANTNET_KEY: return self.send_json({"error":"Pl@ntNet no está configurada. Define PLANTNET_API_KEY en Termux y reinicia el servidor."},503)
                content=self.body(); ctype=self.headers.get("Content-Type","")
                boundary=ctype.split("boundary=")[-1].encode()
                parts=content.split(b"--"+boundary)
                imagepart=next((p for p in parts if b'name="image"' in p),None)
                if not imagepart: return self.send_json({"error":"No se recibió la imagen."},400)
                head, data=imagepart.split(b"\r\n\r\n",1); data=data.rsplit(b"\r\n",1)[0]
                filename="plant.jpg"
                import re
                m=re.search(br'filename="([^"]+)"',head)
                if m: filename=m.group(1).decode("utf-8","ignore")
                organ=next((p.split(b"\r\n\r\n",1)[1].split(b"\r\n",1)[0].decode() for p in parts if b'name="organ"' in p and b"\r\n\r\n" in p),"auto")
                import mimetypes
                mime=mimetypes.guess_type(filename)[0] or "image/jpeg"
                b="----Viridia"+uuid.uuid4().hex
                payload=(f"--{b}\r\nContent-Disposition: form-data; name=\"organs\"\r\n\r\n{organ}\r\n--{b}\r\nContent-Disposition: form-data; name=\"images\"; filename=\"{filename}\"\r\nContent-Type: {mime}\r\n\r\n").encode()+data+f"\r\n--{b}--\r\n".encode()
                url="https://my-api.plantnet.org/v2/identify/all?api-key="+quote(PLANTNET_KEY)
                d=fetch_json(url,{"Content-Type":"multipart/form-data; boundary="+b,"User-Agent":"ViridiaBioSys/5.1"},payload,timeout=45)
                results=[]
                for x in d.get("results",[])[:8]:
                    species=x.get("species",{}); results.append({"name":species.get("scientificNameWithoutAuthor") or species.get("scientificName","No identificado"),"common":", ".join(species.get("commonNames",[])[:3]),"score":x.get("score",0)})
                return self.send_json({"results":results})
            if self.path=="/api/ask":
                if not OPENAI_KEY: return self.send_json({"error":"No hay OPENAI_API_KEY configurada. La suscripción gratuita de ChatGPT no incluye automáticamente saldo de API."},503)
                d=json.loads(self.body().decode()); question=str(d.get("question","")).strip()
                if not question: return self.send_json({"error":"Escribe una pregunta."},400)
                image_url=d.get("image_data_url")
                if image_url and (not isinstance(image_url,str) or not image_url.startswith(("data:image/jpeg;base64,","data:image/png;base64,","data:image/webp;base64,")) or len(image_url)>6*1024*1024):
                    return self.send_json({"error":"Imagen no válida o demasiado grande para el análisis visual."},400)
                user_content=[{"type":"input_text","text":question}]
                if image_url: user_content.append({"type":"input_image","image_url":image_url,"detail":"high"})
                payload=json.dumps({"model":OPENAI_MODEL,"input":[{"role":"system","content":"Eres un asistente de botánica. Analiza rasgos visuales observables y distingue observación de inferencia. No afirmes especie, nervaduras, anatomía interna ni parámetros de cultivo sin evidencia. Expón incertidumbre, limitaciones de iluminación, escala y perspectiva, y solicita vistas adicionales cuando proceda."},{"role":"user","content":user_content}]}).encode()
                out=fetch_json("https://api.openai.com/v1/responses",{"Authorization":"Bearer "+OPENAI_KEY,"Content-Type":"application/json"},payload,timeout=50)
                answer=out.get("output_text")
                if not answer:
                    answer=" ".join(c.get("text","") for item in out.get("output",[]) for c in item.get("content",[]) if c.get("type")=="output_text")
                return self.send_json({"answer":answer or "La API no devolvió texto."})
            return self.send_json({"error":"Ruta no encontrada."},404)
        except HTTPError as e:
            try: msg=e.read().decode("utf-8","replace")[:500]
            except Exception: msg=str(e)
            # Nunca devolver credenciales que un proveedor pudiera repetir en su mensaje de error.
            if OPENAI_KEY: msg=msg.replace(OPENAI_KEY,"[CLAVE OCULTA]")
            if PLANTNET_KEY: msg=msg.replace(PLANTNET_KEY,"[CLAVE OCULTA]")
            msg=re.sub(r"(sk-[A-Za-z0-9_-]{8})[A-Za-z0-9_-]+",r"\1[OCULTA]",msg)
            return self.send_json({"error":"Error del servicio externo: "+msg},502)
        except Exception as e: return self.send_json({"error":"Error al procesar la solicitud: "+str(e)},400)

if __name__=="__main__":
    print("ViridiaBioSys 6.0")
    print("Abre en tu navegador: http://127.0.0.1:"+str(PORT))
    print("Para detener: CTRL+C")
    ThreadingHTTPServer((HOST,PORT),Handler).serve_forever()
