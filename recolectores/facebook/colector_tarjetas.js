// Colector de tarjetas de Marketplace: hace scroll, acumula en sessionStorage('fb_cards') con orden de aparición.
// Se pega en javascript_tool reemplazando __SRC__ por la etiqueta de la búsqueda. Máx ~33 s por llamada.
// Se detiene si en las últimas 40 tarjetas nuevas no hay ninguna de Cali (resultados ya fuera de la zona).
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
await sleep(1500);
const all=JSON.parse(sessionStorage.getItem('fb_cards')||'{}');
let ord=+(sessionStorage.getItem('fb_ord')||'1000');
let nuevos=0, cali=0, seen=new Set(), ultimos=[];
const grab=()=>{for(const a of document.querySelectorAll('a[href*="/marketplace/item/"]')){const id=a.href.match(/item\/(\d+)/)?.[1]; if(!id||seen.has(id)) continue; seen.add(id); const lines=a.innerText.split('\n').map(s=>s.trim()).filter(Boolean); const esCali=lines[lines.length-1]==='Cali'; ultimos.push(esCali); if(!all[id]){nuevos++; if(esCali)cali++; all[id]={id,lines,img:a.querySelector('img')?.src||null,src:'__SRC__',ord:ord++};}} sessionStorage.setItem('fb_cards', JSON.stringify(all)); sessionStorage.setItem('fb_ord', String(ord));};
let counts=[]; const t0=Date.now(); let motivo='tiempo';
for(let i=0;i<40 && Date.now()-t0<33000;i++){grab();window.scrollTo(0,document.body.scrollHeight);await sleep(1500); counts.push(seen.size); if(i>5 && counts[i]==counts[i-5]){motivo='fin';break;} if(ultimos.length>60 && !ultimos.slice(-40).some(Boolean)){motivo='fuera_zona';break;}}
grab();
'__SRC__ vistos '+seen.size+' nuevos '+nuevos+' nuevosCali '+cali+' total '+Object.keys(all).length+' motivo '+motivo
