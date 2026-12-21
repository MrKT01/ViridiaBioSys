(function(){
const STATE={verified_scientific:'Verificado (fuente científica)',multi_source:'Varias fuentes concuerdan',secondary_reference:'Referencia secundaria',model_prediction:'Predicción de modelo',user_observation:'Observación del usuario',contradictory:'Contradictorio',unknown:'Desconocido'};
const STATUS={complete:'Investigación completa',partial:'Investigación parcial: algún proveedor falló',not_found:'Sin coincidencias en las fuentes consultadas',failed:'Fallaron todos los proveedores'};
const FIELD={scientific_name:'Nombre científico',canonical_name:'Nombre canónico',rank:'Rango',family:'Familia',kingdom:'Reino',taxonomic_status:'Estado taxonómico',accepted_name:'Nombre aceptado',gbif_key:'Clave GBIF',match_quality:'Calidad de coincidencia',description:'Descripción'};
function link(u,t){return /^https?:\/\//i.test(u||'')?'<a href="'+esc(u)+'" target="_blank" rel="noopener">'+esc(t)+'</a>':''}
function claimHtml(c){return '<div class="result"><b>'+esc(FIELD[c.field]||c.field)+'</b>: '+esc(c.value)+'<br><span class="tag">'+esc(STATE[c.state]||c.state)+'</span><span class="tag">confianza: '+esc(c.confidence||'no aplica')+'</span><br><span class="muted">'+esc(c.provider)+' · consultado '+esc(c.retrieved_at)+' · '+link(c.url,'fuente')+'</span>'+(c.note?'<br><span class="muted">'+esc(c.note)+'</span>':'')+'</div>'}
function imgHtml(i){return '<div class="species"><b>'+esc(i.title)+'</b><img class="plate" src="'+esc(i.thumb)+'" loading="lazy"><p class="muted">'+esc(i.kind)+' · Autoría: '+esc(i.artist||'No indicada')+' · Licencia: '+esc(i.license||'Consultar archivo')+' · '+link(i.page,'archivo original')+'</p><p class="muted">'+esc(i.note)+'</p></div>'}
function render(d){
 let h='<div class="result"><b>'+esc(d.canonical_name||d.query)+'</b><p>'+esc(STATUS[d.status]||d.status)+(d.record_id?' · registro '+esc(d.record_id)+(d.created?' (nuevo)':' (actualizado)'):' · no se guardó')+'</p></div>';
 if(d.resolved_from){h+='<div class="result">Resuelto: «'+esc(d.resolved_from.query)+'» → <b>'+esc(d.resolved_from.name)+'</b><br><span class="muted">propuesto por '+esc(d.resolved_from.via)+' ('+esc(d.resolved_from.title)+') y confirmado como planta en '+esc(d.resolved_from.verified_in)+'</span></div>'}
 (d.warnings||[]).forEach(w=>{h+='<div class="result"><span class="error">'+esc(w)+'</span></div>'});
 h+='<h3>Proveedores</h3>'+Object.entries(d.providers||{}).map(([n,p])=>'<div class="result"><b>'+esc(n)+'</b>: '+(!p.ok?'<span class="error">'+esc(p.error||'falló')+'</span>':(p.status==='not_found'?'<span class="muted">sin resultados</span>':'<span class="ok">respondió</span>'))+(p.stale?' · datos antiguos de caché':(p.cached?' · desde caché':''))+' · '+esc(p.elapsed_ms)+' ms</div>').join('');
 if((d.contradictions||[]).length){h+='<h3>Contradicciones</h3>'+d.contradictions.map(c=>'<div class="result"><b>'+esc(FIELD[c.field]||c.field)+'</b>: '+c.values.map(v=>esc(v.provider)+' = '+esc(v.value)).join(' · ')+'</div>').join('')}
 if((d.claims||[]).length)h+='<h3>Datos y procedencia</h3>'+d.claims.map(claimHtml).join('');
 if((d.images||[]).length)h+='<h3>Imágenes de referencia</h3>'+d.images.map(imgHtml).join('');
 if((d.pending||[]).length)h+='<h3>Pendiente de investigación</h3>'+d.pending.map(p=>'<div class="result"><b>'+esc(p.topic)+'</b>: <span class="muted">'+esc(p.note)+'</span></div>').join('');
 return h}
window.vRender=render;
window.vResearch=async function(){
 const q=document.getElementById('rq').value.trim(),o=document.getElementById('rout');
 if(!q){o.textContent='Indica el nombre de una especie.';return}
 o.textContent='Consultando proveedores…';
 try{const d=await api('/api/research',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:q})});window.vLast=d;o.innerHTML=render(d);if(window.vAfterResearch)window.vAfterResearch(o,d);if(typeof status==='function')status()}catch(e){o.textContent=e.message}};
window.vMemSearch=async function(){
 const q=document.getElementById('mq').value.trim(),o=document.getElementById('mout');
 try{const d=await api('/api/memoria?q='+encodeURIComponent(q));
  o.innerHTML=d.items.map(r=>'<div class="result"><b>'+esc(r.canonical_name)+'</b><br><span class="muted">'+esc(r.updated_at)+' · '+esc(r.claims)+' datos · '+esc(r.consults)+' consultas · '+esc(r.validation_state)+'</span><br><button class="action secondary" onclick="vMemOpen(\''+esc(r.id)+'\')">Ver ficha</button></div>').join('')||'La memoria no tiene registros que coincidan.'}catch(e){o.textContent=e.message}};
window.vMemOpen=async function(id){
 const o=document.getElementById('mout');
 try{const r=await api('/api/memoria/'+encodeURIComponent(id));
  o.innerHTML='<div class="result"><b>'+esc(r.canonical_name)+'</b><p class="muted">Creado '+esc(r.created_at)+' · actualizado '+esc(r.updated_at)+' · consultas: '+esc(r.consults.length)+' · cambios detectados: '+esc(r.changes.length)+'</p></div>'+r.claims.map(claimHtml).join('')+r.images.map(imgHtml).join('')+'<button class="action secondary" onclick="vMemSearch()">Volver al listado</button>'}catch(e){o.textContent=e.message}};
const origSearch=window.searchSpecies;
window.searchSpecies=async function(id){
 const q=document.getElementById(id).value.trim(),out=document.getElementById(id==='quick'?'quickout':'speciesout');
 if(!q)return;
 await origSearch(id);
 if(out.textContent.trim()!=='Sin coincidencias.')return;
 out.innerHTML='<p class="muted">No está entre las 8 especies locales. Consultando fuentes científicas…</p>';
 try{const d=await api('/api/research',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:q})});
  out.innerHTML='<p class="muted">Resultado de Viridia Core (fuentes externas, guardado en la memoria científica):</p>'+render(d);if(typeof status==='function')status()}catch(e){out.textContent=e.message}};
})();
