(function(){
const MODES=['semilla','espora','esqueje','bulbo','rizoma','tubérculo','hijuelo','división','injerto','acodo','otro'];
const ISSUES=['especie equivocada','fotos irrelevantes','datos incompletos','demasiado lento','otro'];
const $=id=>document.getElementById(id);
const post=(p,b)=>api(p,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b||{})});
function pct(x){return x==null?'sin datos':Math.round(x*100)+'%'}
function link(u,t){return /^https?:\/\//i.test(u||'')?'<a href="'+esc(u)+'" target="_blank" rel="noopener">'+esc(t)+'</a>':''}

/* ---------- contador real ---------- */
window.vCount=async function(){try{const s=await api('/api/status');const e=$('vcount');if(e)e.textContent=s.memory_records}catch(e){}};

/* ---------- voz (síntesis del sistema, sin descargar modelos) ---------- */
window.vChunks=function(text,max){max=max||180;const parts=String(text).replace(/\s+/g,' ').match(/[^.!?;]+[.!?;]?/g)||[];const out=[];let cur='';
 for(const p of parts){if((cur+p).length>max&&cur){out.push(cur.trim());cur=''}
  if(p.length>max){for(let i=0;i<p.length;i+=max)out.push(p.slice(i,i+max).trim())}else cur+=p}
 if(cur.trim())out.push(cur.trim());return out.filter(Boolean)};
window.vSpeak=function(text,msgId){
 const m=msgId&&$(msgId);
 if(!('speechSynthesis' in window)||typeof SpeechSynthesisUtterance==='undefined'){if(m)m.textContent='Este navegador no tiene síntesis de voz.';return false}
 speechSynthesis.cancel();
 const voices=speechSynthesis.getVoices();const v=voices.find(x=>/^es[-_]/i.test(x.lang))||voices.find(x=>/^es/i.test(x.lang));
 const rate=Number(($('vrate')||{}).value)||1;
 vChunks(text).forEach(c=>{const u=new SpeechSynthesisUtterance(c);u.lang=v?v.lang:'es-ES';if(v)u.voice=v;u.rate=rate;speechSynthesis.speak(u)});
 if(m)m.textContent=v?'Leyendo con la voz «'+v.name+'».':'No hay voz en español instalada; se usa la predeterminada. Instálala en Ajustes de Android → Salida de texto a voz.';
 return true};
window.vStop=function(){if('speechSynthesis' in window)speechSynthesis.cancel()};
const FIELDN={family:'familia',kingdom:'reino',rank:'rango',taxonomic_status:'estado taxonómico'};
window.vTextFromResearch=function(d){
 if(!d)return 'No hay resultado para leer.';
 const t=[];const name=d.canonical_name||d.query;
 t.push('Resultado para '+name+'.');
 if(d.resolved_from)t.push('Se interpretó «'+d.resolved_from.query+'» como '+d.resolved_from.name+', confirmado en GBIF.');
 const st={complete:'La investigación está completa.',partial:'La investigación es parcial porque algún proveedor falló.',not_found:'No se encontraron coincidencias.',failed:'Fallaron todos los proveedores.'};
 t.push(st[d.status]||'');
 (d.claims||[]).filter(c=>FIELDN[c.field]).forEach(c=>t.push(FIELDN[c.field]+': '+c.value+'.'));
 const desc=(d.claims||[]).find(c=>c.field==='description');if(desc)t.push('Según Wikipedia: '+String(desc.value).slice(0,350));
 (d.warnings||[]).forEach(w=>t.push('Aviso: '+w));
 if((d.pending||[]).length)t.push('Pendiente de investigación: '+d.pending.map(p=>p.topic).join(', ')+'.');
 return t.filter(Boolean).join(' ')};

/* ---------- calificación + voz tras investigar ---------- */
window.vAfterResearch=function(o,d){
 const box=document.createElement('div');box.className='panel';
 box.innerHTML='<h3>Calificar y escuchar</h3><p class="muted">Tu calificación sirve para evaluar el sistema; no se toma como verdad científica.</p>'
 +'<button class="action secondary" id="fbup">Resultado correcto</button> <button class="action secondary" id="fbdown">Resultado incorrecto</button>'
 +'<select id="fbissue" class="hidden">'+ISSUES.map(i=>'<option>'+esc(i)+'</option>').join('')+'</select><button class="action hidden" id="fbsend">Enviar</button><div id="fbout" class="muted"></div>'
 +'<hr><select id="vrate"><option value="0.8">Voz lenta</option><option value="1" selected>Voz normal</option><option value="1.25">Voz rápida</option></select>'
 +'<button class="action" id="vread">Leer resultado</button> <button class="action secondary" id="vstop">Detener</button><div id="vvoicemsg" class="muted"></div>'
 +'<hr><button class="action" id="vtoseed">Ver semilla o forma de reproducción de esta planta</button>';
 o.insertBefore(box,o.firstChild);
 const send=async(rating,issue)=>{try{await post('/api/feedback',{rating,issue,record_id:d.record_id,query:d.query,canonical_name:d.canonical_name});$('fbout').textContent='Gracias, calificación registrada.'}catch(e){$('fbout').textContent=e.message}};
 $('fbup').onclick=()=>send('up');
 $('fbdown').onclick=()=>{$('fbissue').classList.remove('hidden');$('fbsend').classList.remove('hidden')};
 $('fbsend').onclick=()=>send('down',$('fbissue').value);
 $('vread').onclick=()=>vSpeak(vTextFromResearch(d),'vvoicemsg');
 $('vstop').onclick=vStop;
 $('vtoseed').onclick=()=>vSemDesde(d.canonical_name||d.query);
 vCount()};

/* ---------- Semillero ---------- */
function modeSelect(id){return '<select id="'+id+'"><option value="">Forma de reproducción (opcional)</option>'+MODES.map(m=>'<option>'+esc(m)+'</option>').join('')+'</select>'}
window.vSemInit=function(){const a=$('semmodebox'),b=$('semmode2box');if(a&&!a.innerHTML)a.innerHTML=modeSelect('semmodeA');if(b&&!b.innerHTML)b.innerHTML=modeSelect('semmodeB')};
const LEVEL={especie:'la misma planta',género:'otra especie del mismo género',familia:'otra planta de la misma familia'};
function candHtml(i,k){return '<div class="species" id="semc'+k+'"><b>'+esc(i.title)+'</b><img class="plate" src="'+esc(i.thumb)+'" loading="lazy">'
 +'<p><span class="tag">Corresponde a: '+esc(LEVEL[i.matched_on]||i.matched_on)+'</span><span class="tag">Tipo probable: '+esc(i.kind_guess)+'</span><span class="tag">Relación con plantas: '+esc(i.relevance)+'</span></p>'
 +'<p class="muted">Autoría: '+esc(i.artist||'No indicada')+' · Licencia: '+esc(i.license||'Consultar archivo')+' · '+link(i.page,'archivo original')+'</p>'
 +'<button class="action" onclick="vSemSi('+k+')">Sí, es correcta</button> <button class="action secondary" onclick="vSemNo('+k+')">No es</button></div>'}
window.vSemBuscar=async function(){
 vSemInit();const q=$('semq').value.trim(),o=$('semcands');if(!q){o.textContent='Indica una planta.';return}
 o.textContent='Identificando la planta y buscando semillas o formas de reproducción…';
 try{const d=await post('/api/semillero/buscar',{query:q});window.vSemCands=d.items;window.vSemSpecies=d.species;
  const t=d.taxon||{};
  let h='<div class="result">'+(d.confirmed?'Interpretado como <b>'+esc(d.species)+'</b>'+(t.resolved_from?' (desde «'+esc(t.resolved_from.query)+'», confirmado en GBIF)':' (confirmado en GBIF)')+(t.family?' · familia '+esc(t.family):''):'<span class="error">No pude confirmar esa planta en GBIF; busqué el texto tal cual y puede haber imágenes de otra cosa.</span>')+'</div>';
  h+='<p class="muted">'+esc(d.note)+'</p>';
  h+=d.items.length?d.items.map(candHtml).join(''):'<div class="result">No encontré imágenes de plantas para esta búsqueda. Prueba con el nombre científico, o sube tu propia foto abajo.</div>';
  o.innerHTML=h}catch(e){o.textContent=e.message}};
window.vSemSi=async function(k){
 const i=(window.vSemCands||[])[k];if(!i)return;const mode=($('semmodeA')||{}).value||i.kind_guess||'';const card=$('semc'+k);
 try{const d=await post('/api/semillero/archivar',{species:window.vSemSpecies,image:i,mode,note:''});card.innerHTML='<div class="result ok">'+(d.created?'Archivada en el semillero.':'Ya estaba archivada.')+'</div>';vSemListar()}catch(e){card.insertAdjacentHTML('afterbegin','<div class="result error">'+esc(e.message)+'</div>')}};
window.vSemNo=async function(k){
 const i=(window.vSemCands||[])[k];if(!i)return;const card=$('semc'+k);
 try{await post('/api/semillero/rechazar',{species:window.vSemSpecies,thumb:i.thumb});card.innerHTML='<div class="result muted">Descartada: no volverá a aparecer para esta planta.</div>'}catch(e){card.insertAdjacentHTML('afterbegin','<div class="result error">'+esc(e.message)+'</div>')}};
window.vSemDesde=function(name){
 const tab=document.querySelector('nav button[data-tab="semillero"]');if(tab)tab.click();
 vSemInit();$('semq').value=name;vSemBuscar();window.scrollTo(0,0)};
function resize(file){return new Promise((res,rej)=>{const r=new FileReader();r.onerror=()=>rej(Error('No se pudo leer la imagen.'));
 r.onload=()=>{const img=new Image();img.onerror=()=>rej(Error('Imagen no válida.'));
  img.onload=()=>{const s=Math.min(1,1280/Math.max(img.width,img.height));const c=document.createElement('canvas');c.width=Math.round(img.width*s);c.height=Math.round(img.height*s);c.getContext('2d').drawImage(img,0,0,c.width,c.height);res(c.toDataURL('image/jpeg',0.85))};img.src=r.result};r.readAsDataURL(file)})}
window.vSemSubir=async function(){
 vSemInit();const f=$('semfile').files[0],sp=$('semsp').value.trim(),o=$('semupout');
 if(!f||!sp){o.textContent='Elige una foto e indica la especie.';return}
 o.textContent='Procesando…';
 try{const data_url=await resize(f);await post('/api/semillero/subir',{species:sp,data_url,mode:$('semmodeB').value,note:$('semnote').value});o.innerHTML='<span class="ok">Foto archivada como observación tuya (sin verificar).</span>';vSemListar()}catch(e){o.textContent=e.message}};
window.vSemListar=async function(){
 const o=$('semlist'),q=($('semfilter')||{}).value||'';
 try{const d=await api('/api/semillero?q='+encodeURIComponent(q));
  o.innerHTML=d.items.map(e=>{const im=e.image||{};const src=e.kind==='foto_usuario'?'/api/semillero/img/'+encodeURIComponent(e.id):im.thumb;
   return '<div class="species"><b>'+esc(e.species)+'</b> <span class="tag">'+esc(e.kind==='foto_usuario'?'Foto del usuario':'Referencia de Commons')+'</span><span class="tag">'+esc(e.state==='user_observation'?'Observación del usuario':'Referencia secundaria')+'</span><img class="plate" src="'+esc(src)+'" loading="lazy"><p class="muted">'+(e.reproduction?'Reproducción: <b>'+esc(e.reproduction.mode)+'</b> (observación del usuario)':'Forma de reproducción: no documentada')+(e.note?' · '+esc(e.note):'')+'</p><p class="muted">'+esc(im.note||'')+(im.artist?' Autoría: '+esc(im.artist)+'.':'')+(im.license?' Licencia: '+esc(im.license)+'.':'')+' '+link(im.page,'archivo original')+'</p><button class="action secondary" onclick="vSemEliminar(\''+esc(e.id)+'\')">Eliminar</button></div>'}).join('')||'El semillero aún no tiene archivos.'}catch(e){o.textContent=e.message}};
window.vSemEliminar=async function(id){try{await post('/api/semillero/eliminar',{id});vSemListar()}catch(e){$('semlist').textContent=e.message}};

/* ---------- Evaluación ---------- */
const COMP={accuracy:'Acierto',false_positive_control:'Control de falsos positivos',source_availability:'Disponibilidad de fuentes',speed:'Velocidad',user_satisfaction:'Tu satisfacción'};
function evalHtml(r){
 const m=r.metrics;let h='<div class="result"><b>Puntuación: '+esc(r.score==null?'sin datos':r.score+' / 100')+'</b>'+(r.delta_vs_previous!=null?'<br><span class="muted">'+(r.delta_vs_previous>=0?'+':'')+esc(r.delta_vs_previous)+' respecto a la evaluación anterior</span>':'')+'<br><span class="muted">'+esc(r.at)+' · '+esc(m.cases_evaluated)+' de '+esc(m.cases_total)+' casos evaluados</span></div>';
 h+='<h3>Componentes</h3>'+Object.entries(r.components||{}).map(([k,v])=>'<div class="result">'+esc(COMP[k]||k)+': <b>'+Math.round(v.value*100)+'%</b> <span class="muted">(peso '+esc(v.weight)+')</span></div>').join('');
 h+='<h3>Métricas</h3><div class="result">Acierto: '+pct(m.accuracy)+' · Cobertura: '+pct(m.coverage)+' · Precisión al encontrar: '+pct(m.precision_when_found)+'<br>Falsos positivos: '+pct(m.false_positive_rate)+' · Resolución de nombres comunes: '+pct(m.resolver_accuracy)+'<br>Por tipo: '+Object.entries(m.accuracy_by_type).map(([k,v])=>esc(k)+' '+pct(v)).join(' · ')+'<br>Latencia media: '+(m.avg_latency_ms==null?'sin datos':(m.avg_latency_ms/1000).toFixed(1)+' s')+' · Proveedores: '+Object.entries(m.provider_ok_rate).map(([k,v])=>esc(k)+' '+pct(v)).join(' · ')+'</div>';
 h+='<h3>Qué ajustar (propuestas)</h3>'+r.recommendations.map(x=>'<div class="result"><b>'+esc(x.area)+'</b> <span class="muted">('+esc(x.evidence)+')</span><p>'+esc(x.proposal)+'</p><span class="muted">'+esc(x.status)+'</span></div>').join('');
 h+='<h3>Casos</h3>'+r.cases.map(c=>'<div class="result"><b>'+esc(c.query)+'</b> → '+esc(c.got||'sin resultado')+' <span class="'+(c.infra_failure?'muted':(c.correct?'ok':'error'))+'">'+(c.infra_failure?'sin conexión':(c.correct?'correcto':'incorrecto'))+'</span><br><span class="muted">esperado: '+esc(c.expected?c.expected.join(' / '):'ningún resultado')+' · '+esc(c.latency_ms)+' ms</span></div>').join('');
 return h+'<button class="action" id="evread">Leer resumen</button> <button class="action secondary" onclick="vStop()">Detener</button><div id="evvoice" class="muted"></div>'}
window.vEvalText=function(r){const m=r.metrics;return 'Puntuación del sistema: '+(r.score==null?'sin datos':Math.round(r.score)+' de 100')+'. Acierto '+pct(m.accuracy)+'. Falsos positivos '+pct(m.false_positive_rate)+'. '+r.recommendations.map(x=>x.area+': '+x.proposal).join(' ')};
let poll=null;
window.vEvalStart=async function(){
 const o=$('evalout');o.textContent='Iniciando…';
 try{const d=await post('/api/evaluar',{});if(!d.started)o.textContent=d.note;
  clearInterval(poll);poll=setInterval(async()=>{try{const s=await api('/api/evaluar/estado');
   if(s.running){o.innerHTML='<div class="result">Evaluando '+esc(s.done)+' de '+esc(s.total)+(s.current?' · '+esc(s.current):'')+'…</div>';return}
   clearInterval(poll);
   if(s.error){o.innerHTML='<div class="result error">'+esc(s.error)+'</div>';return}
   if(s.result){o.innerHTML=evalHtml(s.result);$('evread').onclick=()=>vSpeak(vEvalText(s.result),'evvoice')}}catch(e){clearInterval(poll);o.textContent=e.message}},2000)}catch(e){o.textContent=e.message}};
window.vEvalHistory=async function(){const o=$('evalout');try{const d=await api('/api/evaluar/historial');o.innerHTML=d.items.map(r=>'<div class="result"><b>'+esc(r.score==null?'sin datos':r.score)+'</b> / 100 · '+esc(r.at)+'<br><span class="muted">acierto '+pct(r.accuracy)+' · '+(r.avg_latency_ms==null?'':(r.avg_latency_ms/1000).toFixed(1)+' s')+(r.delta_vs_previous!=null?' · cambio '+esc(r.delta_vs_previous):'')+'</span></div>').join('')||'Aún no hay evaluaciones.'}catch(e){o.textContent=e.message}};
window.vFbSummary=async function(){const o=$('fbsummary');try{const s=await api('/api/feedback/resumen');o.innerHTML='<div class="result">Calificaciones: '+esc(s.n)+' · correctas '+esc(s.up)+' · incorrectas '+esc(s.down)+' · satisfacción '+pct(s.satisfaction)+'<br><span class="muted">'+Object.entries(s.by_issue).map(([k,v])=>esc(k)+': '+esc(v)).join(' · ')+'</span></div>'}catch(e){o.textContent=e.message}};

vCount();vSemInit();
})();
