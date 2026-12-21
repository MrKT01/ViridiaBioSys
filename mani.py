#!/usr/bin/env python3
# ViridiaBioSys v2.0 | Python 3.10+ | Solo biblioteca estándar
# Ejecutar: python main.py | Abrir: http://127.0.0.1:8000

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, quote
from urllib.request import Request, urlopen
from pathlib import Path
import json, threading, uuid

ROOT = Path(__file__).resolve().parent
DB = ROOT / "viridia_datos.json"
LOCK = threading.Lock()
VERSION = "2.0"

PLANTS = [
{"id":"aloe","nombre":"Aloe vera","cientifico":"Aloe vera (L.) Burm.f.","familia":"Asphodelaceae","tipo":"Suculenta","origen":"Península arábiga (origen ampliamente aceptado)","descripcion":"Planta suculenta de hojas carnosas dispuestas en roseta.","hojas":"Largas, carnosas, lanceoladas; margen con pequeños dientes.","tallo":"Muy corto o casi ausente en ejemplares jóvenes.","flores":"Inflorescencia en racimo; flores tubulares, generalmente amarillas o anaranjadas.","habitat":"Ambientes cálidos y secos; sustrato con buen drenaje.","nota":"Ficha introductoria; verificar rasgos del ejemplar observado."},
{"id":"hibisco","nombre":"Hibisco","cientifico":"Hibiscus rosa-sinensis L.","familia":"Malvaceae","tipo":"Arbusto ornamental","origen":"Asia tropical (origen exacto debatido)","descripcion":"Arbusto de hojas simples y flores grandes, vistosas y variables.","hojas":"Alternas, ovadas, margen aserrado y ápice agudo.","tallo":"Leñoso y ramificado.","flores":"Grandes, solitarias, con columna estaminal prominente.","habitat":"Climas cálidos; suelo fértil y drenante, buena iluminación.","nota":"Color y dimensiones varían entre cultivares."},
{"id":"monstera","nombre":"Costilla de Adán","cientifico":"Monstera deliciosa Liebm.","familia":"Araceae","tipo":"Trepadora hemiepífita","origen":"América Central","descripcion":"Planta tropical trepadora con hojas grandes que desarrollan fenestraciones.","hojas":"Alternas, grandes y cordadas; las adultas presentan cortes y perforaciones.","tallo":"Trepador, con nudos y raíces aéreas.","flores":"Espádice rodeado por una espata.","habitat":"Bosques tropicales húmedos; luz indirecta y humedad ambiental.","nota":"Las hojas juveniles pueden carecer de fenestraciones."},
{"id":"girasol","nombre":"Girasol","cientifico":"Helianthus annuus L.","familia":"Asteraceae","tipo":"Hierba anual","origen":"América del Norte","descripcion":"Hierba anual con capítulo floral compuesto por numerosas flores pequeñas.","hojas":"Generalmente alternas, pecioladas, ovadas a cordadas y ásperas.","tallo":"Erecto, robusto y generalmente áspero.","flores":"Capítulo con flores liguladas periféricas y tubulares centrales.","habitat":"Ambientes soleados; suelos bien drenados.","nota":"El capítulo joven puede presentar heliotropismo."},
{"id":"lavanda","nombre":"Lavanda","cientifico":"Lavandula angustifolia Mill.","familia":"Lamiaceae","tipo":"Subarbusto aromático","origen":"Región mediterránea","descripcion":"Subarbusto aromático con hojas estrechas y espigas florales.","hojas":"Lineares o lanceoladas, opuestas y aromáticas.","tallo":"Leñoso en la base, con ramas herbáceas.","flores":"Pequeñas, en espigas terminales, habitualmente violetas.","habitat":"Clima mediterráneo, exposición soleada y suelo drenante.","nota":"Rasgos varían según especie y cultivar."},
{"id":"tomate","nombre":"Tomate","cientifico":"Solanum lycopersicum L.","familia":"Solanaceae","tipo":"Hierba o subarbusto cultivado","origen":"América del Sur; domesticación en América","descripcion":"Planta cultivada por sus frutos; presenta hojas compuestas y tallos pubescentes.","hojas":"Alternas, compuestas, con folíolos lobulados.","tallo":"Herbáceo, ramificado y con tricomas.","flores":"Amarillas, generalmente agrupadas en inflorescencias.","habitat":"Cultivo en condiciones cálidas, luz abundante y riego controlado.","nota":"La forma de crecimiento depende de la variedad."},
{"id":"helecho","nombre":"Helecho espada","cientifico":"Nephrolepis exaltata (L.) Schott","familia":"Nephrolepidaceae","tipo":"Helecho","origen":"Regiones tropicales y subtropicales","descripcion":"Helecho ornamental con frondes arqueadas; se reproduce mediante esporas.","hojas":"Frondes pinnadas con numerosos pinnas.","tallo":"Rizoma corto; puede producir estolones.","flores":"No produce flores ni semillas; presenta soros con esporangios.","habitat":"Ambientes húmedos y luz filtrada.","nota":"La reproducción por esporas lo diferencia de plantas con flores."},
{"id":"albahaca","nombre":"Albahaca","cientifico":"Ocimum basilicum L.","familia":"Lamiaceae","tipo":"Hierba aromática","origen":"Asia tropical y África (historia de cultivo amplia)","descripcion":"Hierba aromática cultivada por sus hojas; tallos cuadrangulares.","hojas":"Opuestas, simples, ovaladas y aromáticas.","tallo":"Herbáceo, ramificado y de sección aproximadamente cuadrangular.","flores":"Pequeñas, agrupadas en verticilastros.","habitat":"Clima cálido, buena iluminación y sustrato drenante.","nota":"Existen numerosos cultivares con diferencias de aroma y morfología."}
]

def read_db():
    if DB.exists():
        try:
            obj = json.loads(DB.read_text(encoding="utf-8"))
            if isinstance(obj, dict): return obj
        except (OSError, ValueError): pass
    obj = {"observaciones": []}
    write_db(obj)
    return obj

def write_db(obj):
    DB.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

def json_response(h, obj, status=200):
    body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    h.send_response(status)
    h.send_header("Content-Type", "application/json; charset=utf-8")
    h.send_header("Content-Length", str(len(body)))
    h.send_header("Cache-Control", "no-store")
    h.end_headers()
    h.wfile.write(body)

PAGE = r'''<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="theme-color" content="#102b20"><title>ViridiaBioSys</title>
<style>
:root{--forest:#102b20;--forest2:#183e2d;--leaf:#4e9b61;--paper:#f3f7f1;--ink:#20382b;--muted:#718176;--line:#dce7dc}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font-family:system-ui,Arial,sans-serif}button,input,textarea{font:inherit}button{cursor:pointer}
#intro{position:fixed;inset:0;z-index:20;background:radial-gradient(ellipse at center,#173c2a,#091b13 78%);display:grid;place-items:center;overflow:hidden;transition:opacity .8s,visibility .8s}#intro.done{opacity:0;visibility:hidden;pointer-events:none}#particles{position:absolute;width:100%;height:100%}.caption{position:absolute;top:calc(50% + 120px);color:#c6e4c8;letter-spacing:3px;font-size:10px;opacity:0;animation:fade 1s 2.4s forwards}@keyframes fade{to{opacity:.8}}#skip{position:absolute;bottom:25px;right:20px;background:#173c2a;color:#e4f2e5;border:1px solid #8cb99a66;border-radius:25px;padding:9px 14px;font-size:12px}
header{background:var(--forest);color:white;padding:16px max(18px,calc((100% - 1100px)/2));display:flex;justify-content:space-between;align-items:center;gap:10px}.brand{font-size:22px;font-weight:750}.brand small{display:block;font-size:9px;letter-spacing:2px;color:#b6d4bc;font-weight:500}.status{font-size:11px;color:#c3dfc7}
main{max-width:1100px;margin:auto;padding:20px 16px 50px}.hero{padding:8px 0 18px}.eyebrow{color:var(--leaf);font-size:11px;font-weight:800;letter-spacing:2px;text-transform:uppercase}h1{font-size:clamp(25px,5vw,36px);margin:7px 0;color:var(--forest)}.muted{color:var(--muted);font-size:13px;line-height:1.55}
nav{display:flex;gap:7px;overflow:auto;padding:4px 0 16px}nav button{white-space:nowrap;border:1px solid var(--line);background:#fff;color:#496252;border-radius:25px;padding:10px 14px;font-size:13px}nav button.active{background:var(--forest2);color:white}
.panel{display:none}.panel.active{display:block}.card{background:#fff;border:1px solid var(--line);border-radius:15px;padding:16px;margin-bottom:13px;box-shadow:0 5px 18px #183e2d08}h2{font-size:20px;color:var(--forest);margin:0 0 12px}h3{margin:0 0 5px;color:#294d36}
input,textarea{width:100%;border:1px solid #cddccd;border-radius:10px;padding:12px;background:white;color:var(--ink);outline-color:var(--leaf)}textarea{min-height:75px;resize:vertical}label{display:block;font-size:12px;font-weight:700;color:#4e6654;margin:11px 0 6px}.toolbar,.actions{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}.toolbar input{flex:1;min-width:180px}
.primary{background:var(--forest2);color:white;border:0;border-radius:10px;padding:11px 15px}.secondary{background:#eef5ed;color:#315b3c;border:1px solid #d4e3d2;border-radius:10px;padding:10px 13px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:11px}.species{border:1px solid var(--line);border-radius:13px;padding:14px;background:white}.latin{font-style:italic;color:#718176;font-size:13px}.tag{display:inline-block;border-radius:20px;background:#edf5eb;color:#426d4a;padding:4px 8px;font-size:11px;margin:7px 4px 0 0}.species button{margin-top:10px}
.detail-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:9px}.detail{background:#f5f8f3;border-radius:10px;padding:11px;font-size:13px}.detail b{display:block;font-size:10px;letter-spacing:1px;color:#6b806e;margin-bottom:5px;text-transform:uppercase}
.camera{background:#0b1710;border-radius:13px;min-height:190px;display:grid;place-items:center;color:#d6e8d8;overflow:hidden}video,#preview{width:100%;max-height:360px;object-fit:contain;display:none}#preview{background:#102b20}.notice{background:#f4f1e6;color:#68572e;padding:12px;border-radius:10px;font-size:12px;line-height:1.5;margin-top:12px}.result{border-bottom:1px solid var(--line);padding:12px 0}.result:last-child{border:0}footer{text-align:center;color:#849187;font-size:11px;padding:25px}
@media(max-width:600px){header{padding:14px 15px}.status{max-width:95px;text-align:right}main{padding:15px 12px 40px}.card{padding:13px}}
</style></head><body>
<div id="intro"><canvas id="particles"></canvas><div class="caption">SISTEMA DE INTELIGENCIA BOTÁNICA</div><button id="skip">Omitir animación</button></div>
<header><div class="brand">ViridiaBioSys<small>SISTEMA DE INTELIGENCIA BOTÁNICA</small></div><div class="status" id="connection">Servidor local · iniciando</div></header>
<main><section class="hero"><div class="eyebrow">Atlas botánico digital</div><h1>Exploración y conocimiento vegetal</h1><p class="muted">Consulta especies, registra observaciones, examina rasgos morfológicos y contrasta nombres científicos con un servicio taxonómico externo.</p></section>
<nav><button class="active" data-tab="enciclopedia">Enciclopedia</button><button data-tab="scanner">BioScanner</button><button data-tab="morfologia">Morfología</button><button data-tab="investigacion">Investigación</button><button data-tab="registros">Mis registros</button></nav>
<section class="panel active" id="enciclopedia"><div class="card"><h2>Enciclopedia de especies</h2><p class="muted">Busca por nombre común, científico o familia. Abre una ficha para consultar los rasgos documentados.</p><div class="toolbar"><input id="search" placeholder="Buscar especie o familia..."><button class="secondary" id="clear">Limpiar</button></div><div class="grid" id="plants"></div></div><div class="card" id="detail" hidden></div></section>
<section class="panel" id="scanner"><div class="card"><h2>BioScanner · captura de muestra</h2><p class="muted">Activa la cámara o selecciona una fotografía. Puedes revisar la imagen y asociarla a una observación. La identificación automática requiere integrar un modelo de visión entrenado.</p><div class="camera"><span id="camMessage">La cámara todavía no está activa.</span><video id="video" autoplay playsinline></video><canvas id="snap" hidden></canvas><img id="preview" alt="Vista previa de la muestra"></div><div class="actions"><button class="primary" id="start">Activar cámara</button><button class="secondary" id="capture" disabled>Capturar imagen</button><button class="secondary" id="stop" disabled>Detener cámara</button></div><label for="photo">O cargar una fotografía</label><input id="photo" type="file" accept="image/*" capture="environment"><p class="muted" id="photoStatus"></p></div><div class="card"><h2>Registrar muestra</h2><label for="sample">Nombre provisional o especie sospechada</label><input id="sample" placeholder="Ej.: planta del jardín"><label for="place">Lugar de observación</label><input id="place" placeholder="Ej.: La Serena, Chile"><label for="notes">Notas</label><textarea id="notes" placeholder="Describe el contexto y los rasgos visibles..."></textarea><button class="primary" id="saveSample">Guardar observación</button><p class="muted" id="sampleStatus"></p></div></section>
<section class="panel" id="morfologia"><div class="card"><h2>Ficha de morfología vegetal</h2><p class="muted">Registra únicamente lo que hayas observado. Los campos desconocidos quedan vacíos.</p><label for="mname">Especie o código de muestra</label><input id="mname" placeholder="Nombre o identificador"><div class="detail-grid"><div><label for="mleaf">Hojas</label><textarea id="mleaf" placeholder="Forma, margen, nervadura..."></textarea></div><div><label for="mstem">Tallo</label><textarea id="mstem" placeholder="Herbáceo, leñoso, sección..."></textarea></div><div><label for="mroot">Raíces</label><textarea id="mroot" placeholder="Pivotante, fasciculada..."></textarea></div><div><label for="mflower">Flores o estructuras reproductivas</label><textarea id="mflower" placeholder="Flores, conos, soros, frutos..."></textarea></div></div><label for="mother">Otras observaciones</label><textarea id="mother" placeholder="Medidas, fecha, desarrollo..."></textarea><button class="primary" id="saveMorph">Guardar ficha morfológica</button><p class="muted" id="morphStatus"></p></div></section>
<section class="panel" id="investigacion"><div class="card"><h2>Investigación taxonómica</h2><p class="muted">Consulta sugerencias de nombres científicos en GBIF. Requiere Internet; los resultados son referencias taxonómicas, no identificación visual.</p><div class="toolbar"><input id="query" placeholder="Ej.: Quercus robur, lavanda..."><button class="primary" id="research">Consultar GBIF</button></div><p class="muted" id="researchStatus"></p><div id="results"></div></div></section>
<section class="panel" id="registros"><div class="card"><h2>Mis registros de campo</h2><p class="muted">Observaciones y fichas morfológicas guardadas localmente en la carpeta del proyecto.</p><div id="records"></div></div></section></main>
<footer>ViridiaBioSys v2.0 · Registros locales en este dispositivo.</footer>
<script>
const $=id=>document.getElementById(id);let plants=[],stream=null,photoData=null;
function tab(id){document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.tab===id));document.querySelectorAll('.panel').forEach(p=>p.classList.toggle('active',p.id===id));if(id==='registros')loadRecords()}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>tab(b.dataset.tab));
async function loadPlants(){try{plants=await(await fetch('/api/especies')).json();renderPlants(plants);$('connection').textContent='Servidor local · conectado'}catch(e){$('plants').textContent='No se pudo cargar el catálogo.';$('connection').textContent='Error de conexión'}}
function renderPlants(list){$('plants').innerHTML='';if(!list.length){$('plants').textContent='No hay coincidencias.';return}list.forEach(p=>{let a=document.createElement('article');a.className='species';a.innerHTML='<h3></h3><div class="latin"></div><span class="tag"></span><p class="muted"></p><button class="secondary">Abrir ficha</button>';a.querySelector('h3').textContent=p.nombre;a.querySelector('.latin').textContent=p.cientifico;a.querySelector('.tag').textContent=p.familia;a.querySelector('p').textContent=p.descripcion;a.querySelector('button').onclick=()=>showDetail(p);$('plants').append(a)})}
function showDetail(p){let d=$('detail');d.hidden=false;d.innerHTML='<h2></h2><p class="latin"></p><p class="muted"></p><div class="detail-grid"></div>';d.querySelector('h2').textContent=p.nombre;d.querySelector('.latin').textContent=p.cientifico;d.querySelector('.muted').textContent=p.descripcion;let fields=[['Familia',p.familia],['Tipo',p.tipo],['Origen',p.origen],['Hojas',p.hojas],['Tallo',p.tallo],['Estructuras reproductivas',p.flores],['Hábitat',p.habitat],['Nota',p.nota]];fields.forEach(([k,v])=>{let x=document.createElement('div');x.className='detail';let b=document.createElement('b');b.textContent=k;let s=document.createElement('span');s.textContent=v||'Sin dato documentado';x.append(b,s);d.querySelector('.detail-grid').append(x)});d.scrollIntoView({behavior:'smooth'})}
$('search').oninput=()=>{let q=$('search').value.toLocaleLowerCase('es');renderPlants(plants.filter(p=>[p.nombre,p.cientifico,p.familia,p.tipo].join(' ').toLocaleLowerCase('es').includes(q)))};$('clear').onclick=()=>{$('search').value='';renderPlants(plants)};
async function startCamera(){try{stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false});$('video').srcObject=stream;$('video').style.display='block';$('preview').style.display='none';$('camMessage').style.display='none';$('capture').disabled=false;$('stop').disabled=false;$('start').disabled=true;$('photoStatus').textContent='Cámara activa.'}catch(e){$('photoStatus').textContent='No se pudo abrir la cámara. Revisa los permisos o carga una fotografía.'}}
function stopCamera(){if(stream)stream.getTracks().forEach(t=>t.stop());stream=null;$('video').srcObject=null;$('video').style.display='none';$('camMessage').style.display='block';$('camMessage').textContent='Cámara detenida.';$('capture').disabled=true;$('stop').disabled=true;$('start').disabled=false}
$('start').onclick=startCamera;$('stop').onclick=stopCamera;
$('capture').onclick=()=>{let v=$('video'),c=$('snap');if(!v.videoWidth)return;c.width=v.videoWidth;c.height=v.videoHeight;c.getContext('2d').drawImage(v,0,0);photoData=c.toDataURL('image/jpeg',.85);$('preview').src=photoData;$('preview').style.display='block';$('photoStatus').textContent='Imagen capturada. Puedes asociarla a una observación.'};
$('photo').onchange=e=>{let f=e.target.files[0];if(!f)return;if(!f.type.startsWith('image/'))return $('photoStatus').textContent='Selecciona una imagen.';let r=new FileReader();r.onload=()=>{photoData=r.result;$('preview').src=photoData;$('preview').style.display='block';$('video').style.display='none';$('camMessage').style.display='none';$('photoStatus').textContent='Fotografía cargada: '+f.name};r.readAsDataURL(f)};
async function save(obj,status){try{let r=await fetch('/api/observaciones',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(obj)}),d=await r.json();if(!r.ok)throw Error(d.error);status.textContent='Registro guardado · '+d.id;return true}catch(e){status.textContent='Error al guardar: '+e.message;return false}}
$('saveSample').onclick=async()=>{let n=$('sample').value.trim();if(!n)return $('sampleStatus').textContent='Escribe un nombre provisional.';if(await save({tipo:'Muestra BioScanner',nombre:n,lugar:$('place').value,notas:$('notes').value,fecha:new Date().toISOString()},$('sampleStatus'))){$('sample').value='';$('place').value='';$('notes').value='';photoData=null;$('preview').style.display='none';$('photo').value=''}};
$('saveMorph').onclick=async()=>{let n=$('mname').value.trim();if(!n)return $('morphStatus').textContent='Indica la especie o el código de muestra.';let obj={tipo:'Ficha morfológica',nombre:n,hojas:$('mleaf').value,tallo:$('mstem').value,raices:$('mroot').value,estructuras_reproductivas:$('mflower').value,notas:$('mother').value,fecha:new Date().toISOString()};if(await save(obj,$('morphStatus')))['mname','mleaf','mstem','mroot','mflower','mother'].forEach(id=>$(id).value='')};
async function loadRecords(){try{let a=await(await fetch('/api/observaciones')).json();$('records').innerHTML='';if(!a.length)return $('records').textContent='Todavía no hay registros guardados.';a.slice().reverse().forEach(x=>{let d=document.createElement('div');d.className='result';let h=document.createElement('h3');h.textContent=x.nombre+' · '+x.tipo;let p=document.createElement('p');p.className='muted';p.textContent=[x.lugar,x.fecha?new Date(x.fecha).toLocaleString('es-CL'):'',x.notas].filter(Boolean).join(' · ');d.append(h,p);$('records').append(d)})}catch(e){$('records').textContent='No se pudieron recuperar los registros.'}}
$('research').onclick=async()=>{let q=$('query').value.trim();if(!q)return $('researchStatus').textContent='Escribe un nombre para consultar.';$('researchStatus').textContent='Consultando GBIF...';$('results').innerHTML='';try{let r=await fetch('/api/gbif?q='+encodeURIComponent(q)),a=await r.json();if(!r.ok)throw Error(a.error);$('researchStatus').textContent=a.length?'Sugerencias taxonómicas de GBIF. Contrasta la información antes de utilizarla.':'No se encontraron sugerencias.';a.forEach(x=>{let d=document.createElement('div');d.className='result';let h=document.createElement('h3');h.textContent=x.scientificName||x.canonicalName||'Nombre no disponible';let p=document.createElement('p');p.className='muted';p.textContent=[x.rank,x.family,x.genus,x.status].filter(Boolean).join(' · ');d.append(h,p);$('results').append(d)})}catch(e){$('researchStatus').textContent='GBIF no está disponible: '+e.message+'. Comprueba Internet.'}};
loadPlants();
</script>
<script>
// Partículas verdes forman la marca; después aparece un brote que crece.
(()=>{const c=$('particles'),ctx=c.getContext('2d'),intro=$('intro');let w,h,pts=[],start=performance.now(),raf,done=false;
const rand=(a,b)=>a+Math.random()*(b-a);
function resize(){let d=Math.min(devicePixelRatio||1,2);w=innerWidth;h=innerHeight;c.width=w*d;c.height=h*d;ctx.setTransform(d,0,0,d,0,0);let off=document.createElement('canvas');off.width=w;off.height=h;let x=off.getContext('2d');x.font=`700 ${Math.min(70,w*.14)}px system-ui`;x.textAlign='center';x.textBaseline='middle';x.fillStyle='white';x.fillText('ViridiaBioSys',w/2,h*.42);let data=x.getImageData(0,0,w,h).data,targets=[];for(let y=0;y<h;y+=3)for(let xx=0;xx<w;xx+=3)if(data[(y*w+xx)*4+3]>100)targets.push({x:xx,y});pts=[];let n=Math.min(900,Math.floor(w*h/850));for(let i=0;i<n;i++){let t=targets[Math.floor(Math.random()*targets.length)]||{x:w/2,y:h/2};pts.push({x:rand(0,w),y:rand(0,h),tx:t.x,ty:t.y,r:rand(.7,1.8),p:rand(0,6.28),g:rand(125,205)})}}
function sprout(p){let cx=w/2,base=h*.79,sh=Math.min(h*.19,125)*p;ctx.save();ctx.lineCap='round';ctx.shadowColor='#6de68a';ctx.shadowBlur=14;ctx.strokeStyle='#73c982';ctx.lineWidth=Math.max(2,w*.006);ctx.beginPath();ctx.moveTo(cx,base);ctx.quadraticCurveTo(cx-8,base-sh*.5,cx,base-sh);ctx.stroke();if(p>.42){let a=Math.min(1,(p-.42)/.45),y=base-sh*.67;ctx.fillStyle='#58bd70';ctx.beginPath();ctx.ellipse(cx-18*a,y-10*a,22*a,9*a,-.48,0,Math.PI*2);ctx.ellipse(cx+18*a,y-22*a,22*a,9*a,.48,0,Math.PI*2);ctx.fill();ctx.strokeStyle='#b5edbd';ctx.lineWidth=1.2;ctx.beginPath();ctx.moveTo(cx,y);ctx.lineTo(cx-30*a,y-18*a);ctx.moveTo(cx,y-5*a);ctx.lineTo(cx+30*a,y-30*a);ctx.stroke()}if(p>.82){let a=Math.min(1,(p-.82)/.18);ctx.fillStyle='#9be4a6';ctx.beginPath();ctx.ellipse(cx,base-sh-5,7*a,12*a,0,0,Math.PI*2);ctx.fill()}ctx.restore()}
function frame(now){if(done)return;let t=(now-start)/1000;ctx.clearRect(0,0,w,h);let f=Math.max(0,Math.min(1,(t-.35)/1.8)),fade=Math.max(0,Math.min(1,(t-2.7)/.55));pts.forEach(p=>{let xx=p.x+(p.tx-p.x)*f,yy=p.y+(p.ty-p.y)*f+Math.sin(t*1.4+p.p)*3*(1-f);ctx.beginPath();ctx.fillStyle=`rgba(${70+p.g*.25},${p.g},${105+p.g*.35},${(.4+.5*(.5+.5*Math.sin(t*2+p.p)))*(1-fade*.82)})`;ctx.arc(xx,yy,p.r,0,Math.PI*2);ctx.fill()});sprout(Math.max(0,Math.min(1,(t-2.8)/1.75)));if(t>5){done=true;intro.classList.add('done');return}raf=requestAnimationFrame(frame)}
function skip(){done=true;cancelAnimationFrame(raf);intro.classList.add('done')}$('skip').onclick=skip;addEventListener('resize',resize);resize();raf=requestAnimationFrame(frame)})();
</script></body></html>'''

class Handler(BaseHTTPRequestHandler):
    def send_bytes(self, body, kind="application/json; charset=utf-8", status=200):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = urlparse(self.path)
        if p.path in ("/", "/index.html"):
            return self.send_bytes(PAGE.encode("utf-8"), "text/html; charset=utf-8")
        if p.path == "/health":
            return json_response(self, {"estado":"correcto","aplicacion":"ViridiaBioSys","version":VERSION})
        if p.path == "/api/especies":
            return json_response(self, PLANTS)
        if p.path == "/api/observaciones":
            with LOCK: records = read_db().get("observaciones", [])
            return json_response(self, records)
        if p.path == "/api/gbif":
            q = parse_qs(p.query).get("q", [""])[0].strip()
            if not q: return json_response(self, {"error":"Falta el término de búsqueda"}, 400)
            try:
                req = Request("https://api.gbif.org/v1/species/suggest?q=" + quote(q), headers={"User-Agent":"ViridiaBioSys/2.0"})
                with urlopen(req, timeout=12) as r: data = json.loads(r.read().decode("utf-8"))
                fields = ("scientificName","canonicalName","rank","family","genus","status")
                return json_response(self, [{k:x.get(k) for k in fields} for x in data[:15]])
            except Exception as e:
                return json_response(self, {"error":"Servicio externo no disponible: "+str(e)}, 502)
        return json_response(self, {"error":"Ruta no encontrada"}, 404)

    def do_POST(self):
        if urlparse(self.path).path != "/api/observaciones":
            return json_response(self, {"error":"Ruta no encontrada"}, 404)
        try:
            n = int(self.headers.get("Content-Length","0"))
            if n <= 0 or n > 1000000: return json_response(self, {"error":"Tamaño de solicitud no válido"}, 413)
            item = json.loads(self.rfile.read(n).decode("utf-8"))
            if not isinstance(item, dict) or not item.get("nombre"):
                return json_response(self, {"error":"El registro necesita un nombre"}, 400)
            item["id"] = str(uuid.uuid4())[:8]
            with LOCK:
                db = read_db()
                db.setdefault("observaciones", []).append(item)
                write_db(db)
            return json_response(self, {"guardado":True,"id":item["id"]}, 201)
        except (ValueError, UnicodeDecodeError):
            return json_response(self, {"error":"JSON no válido"}, 400)
        except OSError as e:
            return json_response(self, {"error":"No se pudo guardar: "+str(e)}, 500)

    def log_message(self, fmt, *args):
        print("[ViridiaBioSys] " + (fmt % args))

def main():
    server = ThreadingHTTPServer(("0.0.0.0",8000), Handler)
    print("="*44)
    print(" VIRIDIABIOSYS v"+VERSION)
    print(" Sistema de Inteligencia Botanica")
    print(" http://127.0.0.1:8000")
    print(" Detener: CTRL + C")
    print("="*44)
    try: server.serve_forever()
    except KeyboardInterrupt: print("\\nServidor detenido.")
    finally: server.server_close()

if __name__ == "__main__":
    main()
