// Extractor del detalle de un aviso de Marketplace (se guarda en sessionStorage.fb_ext y se ejecuta con AsyncFunction).
// 1) espera a que cargue el aviso, 2) expande "Ver más" de la descripción, 3) extrae y parsea campos,
// 4) guarda en sessionStorage.fb_det[id], 5) navega al siguiente id de sessionStorage.fb_queue.
// No devuelve URLs ni nombres de personas: el vendedor se clasifica aquí (nombre solo si parece inmobiliaria).
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const last=sessionStorage.getItem('fb_last');
let id=null;
for(let k=0;k<40;k++){ id=(location.pathname.match(/item\/(\d+)/)||[])[1]; if(id && id!==last && document.querySelector('h1')) break; await sleep(250); }
if(!id || id===last) return 'ESPERA';
if(/checkpoint|login/.test(location.pathname)) return 'BLOQUEO';
const main=document.querySelector('div[role="main"]')||document.body;
let h1=null;
for(let k=0;k<24;k++){ h1=[...main.querySelectorAll('h1')].find(h=>h.innerText.trim()); if(h1 && /Información del vendedor|Detalles del vendedor|Descripción/.test(main.innerText)) break; await sleep(250); }
if(h1){ const vm=[...main.querySelectorAll('[role="button"]')].filter(b=>b.innerText.trim()==='Ver más' && (h1.compareDocumentPosition(b)&4)); if(vm[0]){ vm[0].click(); await sleep(500);} }
const titulo=h1?h1.innerText.trim():null;
let t=main.innerText; const i0=titulo?t.indexOf(titulo):0; t=t.slice(Math.max(0,i0));
for(const stop of ['Destacados de hoy','Envía un mensaje al vendedor','Productos patrocinados','Productos relacionados']){ const j=t.indexOf(stop); if(j>0) t=t.slice(0,j); }
const L=t.split('\n').map(s=>s.trim()).filter(Boolean);
const idx=s=>L.findIndex(l=>l===s);
const precio=L.find(l=>/^\$\s?[\d .]+/.test(l))||null;
const pub=L.find(l=>/^Publicad[ao]\b/i.test(l))||null;
let det=[]; const di=idx('Detalles de la unidad'); if(di>=0){ for(let k=di+1;k<L.length && !/^(Ubicación de la propiedad|Descripción|Información del vendedor)/.test(L[k]);k++) det.push(L[k]); }
let loc=null; const ui=L.findIndex(l=>/^Ubicación de la propiedad/.test(l)); if(ui>=0) loc=L[ui+1]||null;
let desc=''; let dsi=idx('Descripción'); if(dsi<0) dsi=idx('Detalles');
const vi=L.findIndex(l=>/^Información del vendedor|^Detalles del vendedor/.test(l));
if(dsi>=0){ desc=L.slice(dsi+1, vi>dsi?vi:undefined).filter(l=>!/^(Ver más|Ver menos|Ver traducción)$/.test(l)).join(' '); }
let vend=null; const vdi=idx('Detalles del vendedor'); if(vdi>=0) vend=L[vdi+1]||null;
const esNegocio=vend && /inmobiliar|inmuebles|bienes ra|propiedad|real ?estate|realty|arrendamient|finca ?ra|house|home|hogar|asesor|grupo|s\.?a\.?s\b|ltda|inversiones|inmo|broker|rentas|alquileres|vivienda|constructora|consultor/i.test(vend);
const full=(titulo+' \n '+det.join(' \n ')+' \n '+desc).toLowerCase();
const W={un:1,una:1,uno:1,dos:2,tres:3,cuatro:4,cinco:5,seis:6};
const num=s=>s==null?null:(W[s]!=null?W[s]:parseInt(s,10));
const dj=det.join(' | ').toLowerCase();
let hab=null,ban=null,area=null;
let m=dj.match(/(\d+)\s*habitaci/); if(m) hab=+m[1];
if(hab==null){ m=full.match(/\b(\d|dos|tres|cuatro|cinco)\s*(?:habitaciones|habitaci[oó]n|alcobas?|cuartos|dormitorios|habs?\b\.?)/); if(m) hab=num(m[1]); }
m=dj.match(/(\d+)\s*baño/); if(m) ban=+m[1];
if(ban==null){ m=full.match(/\b(\d|un|una|dos|tres|cuatro)\s*baños?\b/); if(m) ban=num(m[1]); }
m=dj.match(/(\d+)\s*metros cuadrados/); if(m) area=+m[1];
if(area==null){ m=full.match(/\b(\d{2,3}(?:[.,]\d+)?)\s*(?:m2|m²|mts2|mts|mt2|metros)/); if(m) area=parseFloat(m[1].replace(',','.')); }
let admin=null; m=full.match(/admin(?:istraci[oó]n|\.)?\s*(?:de|:|\$|por|valor|es)?\s*(?:de\s*)?\$?\s*([\d][\d.,']{3,})/); if(m){ const v=parseInt(m[1].replace(/[.,']/g,''),10); if(v>=20000 && v<=1500000) admin=v; }
let adminInc=null;
if(/(incluye|incluida|incluido|con|más|mas|incluid[ao] la)\s*(la\s*)?administraci|administraci[oó]n\s*incluid|admin\.?\s*incluid|incluye\s*admin/.test(full)) adminInc=/(más|mas)\s*(la\s*)?administraci/.test(full)?false:true;
if(/\+\s*admin|no incluye (la )?admin|administraci[oó]n aparte|sin administraci[oó]n incluida/.test(full)) adminInc=false;
let estrato=null; m=full.match(/estrato\s*:?\s*(\d)/); if(m) estrato=+m[1];
let parq=null; m=full.match(/\b(\d|dos|un|uno)\s*parqueaderos?\b/); if(m) parq=num(m[1]); else if(/parqueadero\s*(privado|propio|cubierto|asignado|independiente|exclusivo)/.test(full)) parq=1;
let tipo=null; const d0=(det[0]||'').toLowerCase();
if(/habitación|solo habitaci/.test(d0)) tipo='habitacion'; else if(/apartamento|departamento|condominio/.test(d0)) tipo='apartamento'; else if(/casa|townhouse/.test(d0)) tipo='casa';
if(!tipo){ const tl=(titulo||'').toLowerCase(); if(/apartaestudio|aparta estudio|apto\.? ?estudio/.test(tl)) tipo='apartaestudio'; else if(/\bcasa\b/.test(tl)) tipo='casa'; else if(/apartamento|apto|departamento|dpto|apartame/.test(tl)) tipo='apartamento'; else if(/\bcasa\b/.test(full)) tipo='casa'; else if(/apartamento|apto\b/.test(full)) tipo='apartamento'; }
const flags=[]; if(/por d[ií]as|por noche|vacacional|temporada|\bnoche\b/.test(full)) flags.push('dias'); if(/\bventa\b|se vende|vendo\b/.test(full)) flags.push('venta'); if(/jamund|yumbo|palmira|candelaria|guabinas/.test(full)) flags.push('otro_mpio'); if(/inmobiliaria/.test(full)) flags.push('txt_inmo'); if(/amoblad/.test(full)) flags.push('amoblado'); if(/roomie|compartir apartamento|alquilo habitaci|habitaci[oó]n disponible/.test(full)) flags.push('habitacion'); if(/alquilad[ao]\b|ya se arrend|arrendado/.test(full)) flags.push('alquilado');
const rec={id,titulo,precio,pub,det:det.join(' | '),loc,desc:desc.replace(/\s+/g,' ').trim().slice(0,400),vend:esNegocio?vend:(vend?'particular':null),hab,ban,area,admin,adminInc,estrato,parq,tipo,flags:flags.join(','),dlen:desc.length};
const D=JSON.parse(sessionStorage.getItem('fb_det')||'{}'); D[id]=rec; sessionStorage.setItem('fb_det',JSON.stringify(D)); sessionStorage.setItem('fb_last',id);
const Q=JSON.parse(sessionStorage.getItem('fb_queue')||'[]'); const next=Q.shift(); sessionStorage.setItem('fb_queue',JSON.stringify(Q));
if(next){ setTimeout(()=>{location.href='/marketplace/item/'+next+'/';},30); }
return 'ok n='+Object.keys(D).length+' cola='+Q.length+' hab='+hab+' '+(pub||'sinfecha').slice(0,40)+' '+(loc||'')+' '+flags.join(',');
