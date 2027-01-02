'use strict';
const $=s=>document.querySelector(s), dialog=$('#dialog');
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const n=x=>Number(x).toLocaleString('es-ES',{useGrouping:'always'});
const size=b=>{let i=0;while(b>=1024&&i<4){i++;b/=1024}return b.toLocaleString('es-ES',{maximumFractionDigits:1})+' '+['B','KB','MB','GB','TB'][i]};
const fmt=t=>new Date(t*1000).toLocaleString('es-ES',{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'});
const file=p=>p.split('/').pop(), dir=p=>p.includes('/')?p.slice(0,p.lastIndexOf('/')):'Raíz de la biblioteca';
const label=p=>file(p).replace(/\.m3u8?$/i,'');
const modes={archive:'Retirar lista',manual:'Edición manual',clean:'Quitar repetidas',prune:'Quitar rutas rotas',fix:'Reparar rutas',inventory:'Generar inventario',merge:'Combinar listas',create:'Nueva lista',catalog:'Editar catálogo',restore:'Restauración'};
const icons={
 discover:'M12 2l2.8 7.2L22 12l-7.2 2.8L12 22l-2.8-7.2L2 12l7.2-2.8z M20 2v4m-2-2h4',
 trash:'M3 6h18 M9 5V3h6v2 M6 6l1 15h10l1-15 M10 10v7m4-7v7',
 waves:'M3 10v4M7 6v12M11 3v18M15 8v8M19 5v14M23 11v2',
 bell:'M9 20q3 4 6 0M5 10a7 7 0 0 1 14 0v5l2 3H3l2-3z',
 downloads:'M12 3v12m-5-5 5 5 5-5 M4 15v5h16v-5',
 moon:'M20 14A9 9 0 0 1 10 3a9 9 0 1 0 10 11z',
 sun:'M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
 home:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 lists:'M3 5h16M3 10h10M3 15h6M18 18V9l4-1M18 18a3 2.5 0 1 1-6 0 3 2.5 0 1 1 6 0',
 music:'M9 17V5l12-2v12 M9 17a3.5 3 0 1 1-7 0 3.5 3 0 0 1 7 0 M21 15a3.5 3 0 1 1-7 0 3.5 3 0 0 1 7 0',
 copy:'M10 8h9q2 0 2 2v9q0 2-2 2h-9q-2 0-2-2v-9q0-2 2-2z M5 16q-2 0-2-2V5q0-2 2-2h9q2 0 2 2',
 broken:'M9 15l-1 1M9.5 5.5l-2-3M5.5 9.5l-3-2M14.5 18.5l2 3M18.5 14.5l3 2 M15 12l4-4a3.5 3.5 0 0 0-5-5l-3 3M9 12l-4 4a3.5 3.5 0 0 0 5 5l3-3',
 catalog:'M3 5h7l2 3h9v12H3z M8 14h8M12 11v6',
 time:'M3 4v5h5 M3.5 9a9 9 0 1 1 1 9M12 7v5l3 2',
 settings:'M3 6h4m4 0h10M3 12h10m4 0h4M3 18h3m4 0h11 M7 6a2 2 0 1 0 4 0a2 2 0 1 0-4 0M13 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0M6 18a2 2 0 1 0 4 0a2 2 0 1 0-4 0',
 scan:'M21 11a9 9 0 0 0-16-5L3 9m0-6v6h6M3 13a9 9 0 0 0 16 5l2-3m0 6v-6h-6',
 next:'M9 6l6 6-6 6',prev:'M15 6l-6 6 6 6',arrow:'M4 12h16m-6-6 6 6-6 6',close:'M6 6l12 12M18 6 6 18',
 plus:'M12 5v14M5 12h14',menu:'M3 5h18M3 12h18M3 19h18',search:'M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0m-2 6 5 5',
 out:'M10 4H4v16h6M9 12h12m-5-5 5 5-5 5',download:'M12 3v12m-5-5 5 5 5-5 M4 15v5h16v-5',
 check:'M4 12l5 5L20 6',merge:'M4 4v3q0 5 8 5h8M4 20v-3q0-5 8-5m3-5 5 5-5 5',
 edit:'M4 16 16 4l4 4-12 12H4z M13 7l4 4',shield:'M12 3 4 6v6q0 5 8 9 8-4 8-9V6zM9 12l2 2 4-4',
 folder:'M3 5h7l2 3h9v12H3z',disc:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0M6 12q0-5 6-6'
};
const icon=(name,cl='')=>`<svg class="i ${cl}" viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[name]}"/></svg>`;
const box=(i,c='')=>`<span class="iconbox ${c}">${icon(i)}</span>`;
const act=(a,v='')=>`data-act="${a}" data-val="${esc(v)}"`;
const btn=(a,t,i='',v='',cl='outline')=>`<button type="button" aria-label="${esc(t)}" class="${cl}" ${act(a,v)}>${i?icon(i):''}${esc(t)}</button>`;
const closeBtn=()=>btn('close','Cerrar');
const dot=c=>`<span class="dot" style="background:${c}"></span>`;
const chip=(txt,cl='gray')=>`<span class="chip ${cl}">${esc(txt)}</span>`;
const quick=(i,t,a,v,c='')=>`<button class="quick" ${act(a,v)}>${box(i,c)}${t}${icon('next','push')}</button>`;
const empty=(title,desc='',i='check',button='')=>`<div class="empty">${box(i)}<h3>${esc(title)}</h3><p>${esc(desc)}</p>${button}</div>`;
const panel=(title,x,actions='')=>`<section class="panel"><div class="title"><h2>${title}</h2>${actions}</div>${x}</section>`;
const notice=(t,c='')=>`<div class="notice ${c}">${esc(t)}</div>`;
const pathBtn=p=>btn('detail',p,'',p,'link');
const skey=s=>s.toLocaleLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'');
const waves=`<svg class="wave" viewBox="0 0 150 100" preserveAspectRatio="none" aria-hidden="true">${Array.from({length:18},(_,i)=>`<path fill="none" stroke="#fff" opacity=".6" stroke-width=".8" d="M-5 ${94+i*1.6} C55 ${90-i*4},82 ${120-i*7},160 ${5+i*4}"/>`).join('')}</svg>`;
function cover(path){
  let h=0;for(let x of path)h=(h*31+x.codePointAt(0))>>>0;
  let [a,b,c]=[['#17255d','#cae9ff','#597ef1'],['#ed643e','#ffdb78','#ac3142'],['#6631a3','#e9b5ed','#9c6fdb'],['#0b5c65','#a2efd5','#24a78c'],['#e78a32','#fff1b7','#953d27'],['#183a52','#a8f3fa','#309bb7'],['#c7427a','#ffd8bd','#ec8395']][h%7];
  const art=[`<circle cx="24" cy="18" r="13" fill="${b}"/><path d="M-2 24L12 14 29 32 41 22V42H-2" fill="${c}"/><path d="M0 37L24 25 42 39V42H0" fill="${a}"/>`,
    Array.from({length:9},(_,i)=>`<circle cx="29" cy="30" r="${i*4.8}" fill="none" stroke="${i%2?b:c}" stroke-width="2.8"/>`).join(''),
    `<circle cx="7" cy="5" r="22" fill="${c}"/><circle cx="30" cy="30" r="17" fill="${b}"/><circle cx="25" cy="18" r="10" fill="${a}"/>`,
    Array.from({length:9},(_,i)=>`<path d="M-4 ${i*5+13} Q10 ${i*5-19} 25 ${i*5}T49 ${i*5-8}" stroke="${i%2?b:c}" stroke-width="3" fill="none"/>`).join('')];
  return `<svg class="cover" viewBox="0 0 40 40" aria-hidden="true"><rect width="40" height="40" fill="${a}"/>${art[(h>>5&3)]}</svg>`;
}
let S=null,page='home',tab='',q='',filter='',num=0,detail=null,copyPlan=null,preview=null,toastTimer,loading=false;
let dq='',df='',dn=0;
const routes={discover:'Descubrir',home:'Biblioteca',downloads:'Descargas',lists:'Listas M3U',music:'Archivos de audio',copy:'Duplicados',broken:'Rutas rotas',catalog:'Catálogo Spotify',time:'Historial',settings:'Configuración'};
const totals=()=>[S.docs.length,S.tracks.length,S.repeats.length,S.missing.length];
function nav(){
  $('#dock').innerHTML=[['home','Inicio'],['lists','Listas'],['downloads','Descargas'],['copy','Duplicados'],['menu','Más']].map(([key,title])=>`<button class="${page===key?'active':''}" ${act(key==='menu'?'menu':'go',key)}>${icon(key)}<span>${title}</span></button>`).join('');
  const item=k=>`<button class="${page===k?'active':''}" ${act('go',k)}><span class="nav-icon ni-${k}">${icon(k)}</span>${routes[k]}${k==='copy'&&S.repeats.length?`<span class="badge yellow">${n(S.repeats.length)}</span>`:k==='broken'&&S.missing.length?`<span class="badge red">${n(S.missing.length)}</span>`:''}</button>`;
  $('#sidebar').innerHTML=`<div class="brand"><img width="37" src="/mark.svg" alt="">SPT Music</div><nav><div class="navlabel">Mi música</div>${['home','discover','downloads','lists','music','copy','broken'].map(item).join('')}<div class="navlabel">Gestión</div>${['catalog','time','settings'].map(item).join('')}</nav><div class="spacer"></div>${btn('theme','Cambiar apariencia','moon','','navout')}<div class="disk"><div class="row">${dot('#17b280')}<b>Biblioteca local</b></div><small>${esc(S.settings.root)}</small>${chip(S.settings.writable?'Escritura activa':'Solo lectura',S.settings.writable?'yellow':'blue')}</div>${btn('logout','Cerrar sesión','out','','navout')}`;
}
function header(){
  const titles={
    discover:'Encuentra artistas en tu música y consulta sus últimos lanzamientos.',
    downloads:'Supervisa spotDL, comprueba los archivos y programa los reintentos.',
    home:`Último análisis · ${fmt(S.time)}`,
    lists:'Consulta, crea y corrige tus listas de reproducción.',
    music:`${n(S.tracks.length)} archivos locales · ${size(S.size)}`,
    copy:'Distingue repeticiones, coincidencias entre listas y copias físicas.',
    broken:'Revisa las entradas que no apuntan a un archivo local conocido.',
    catalog:'Playlists, artistas, álbumes y canciones. Sigue los lanzamientos de tus artistas.',
    time:'Versiones anteriores y cambios guardados desde SPT Music.',
    settings:'Conexiones, permisos y estado del último análisis.'
  };
  const actions={
    discover:btn('readTags','Leer etiquetas','scan')+btn('showMcp','Conectar MCP','waves','','primary'),
    downloads:btn('directOpen','Pegar enlace','plus','','primary')+btn('schedule','Programar','time')+btn('retry','Descargar lote','download'),
    lists:btn('merge','Combinar','merge')+btn('new','Nueva lista','plus','','primary'),
    music:btn('inventory','Generar inventario','lists','','primary'),
    copy:btn('csv','Informe CSV','download')+btn('deep','Verificar audio','shield','','primary'),
    broken:btn('csv','Informe CSV','download'),
    catalog:btn('config','Editar catálogo','edit')+btn('newcat','Añadir al catálogo','plus','','primary')
  };
  $('#head').innerHTML=`<div><h1>${routes[page]}</h1><p>${titles[page]}</p></div><div class="actions">${actions[page]??btn('scan','Analizar biblioteca','scan','','primary')}</div>`;
}
const state=d=>d.missing?'bad':d.repeated?'dup':d.external||!d.entries?'ext':'ok';
function statusChip(d){
  return ({bad:chip('Rutas rotas','red'),dup:chip('Duplicados','yellow'),ext:chip(d.entries?'Externas':'Vacía'),ok:chip('Correcta','green')})[state(d)];
}
function listTable(arr,full){
  if(!arr.length)return empty('Sin listas que mostrar',S.docs.length?'Prueba con otros filtros.':'Comprueba el volumen de música o genera una lista a partir de una carpeta.','lists',!S.docs.length?btn('inventory','Generar inventario','plus'):'');
  return `<table><thead><tr><th>Nombre</th><th class="mhide" style="width:76px">Pistas</th>${full?'<th class="mhide" style="width:120px">Repetidas</th><th class="optional" style="width:145px">Modificación</th>':''}<th style="width:109px">Estado</th><th class="mhide" style="width:42px"></th></tr></thead><tbody>${arr.map(d=>`<tr ${act('detail',d.path)} tabindex="0"><td><div class="row">${cover(d.path)}<div class="grow" title="${esc(d.path)}"><b class="truncate">${esc(label(d.path))}</b><span class="path truncate">${esc(d.local?'Inventario local':dir(d.path))} · ${n(d.entries)} pistas</span></div></div></td><td class="mhide">${n(d.entries)}</td>${full?`<td class="mhide">${n(d.repeated)}</td><td class="optional muted">${fmt(d.modified)}</td>`:''}<td>${statusChip(d)}</td><td class="mhide">${icon('next')}</td></tr>`).join('')}</tbody></table>`;
}
const getDl=()=>S.downloads||{rows:[],events:[],warnings:[],manifests:[],counts:{},logs:[],config:{enabled:false},zone:'Europe/Madrid'};
function downloadsOverview(){
  const dl=getDl(), available=dl.manifests.reduce((a,m)=>a+m.found,0), expected=dl.manifests.reduce((a,m)=>a+m.total,0);
  const queued=(dl.counts.ready||0)+(dl.counts.failed||0), errors=(dl.counts.failed||0)+(dl.counts.stopped||0);
  const synced=expected?Math.round(100*available/expected):null;
  return {dl,available,expected,queued,errors,synced};
}
function when(ts,zone){
  return ts?new Date(ts*1000).toLocaleString('es-ES',{weekday:'short',hour:'2-digit',minute:'2-digit',day:'numeric',month:'short',timeZone:zone}):'En pausa'
}
function dial(pct){
  return `<div class="dial" style="--pct:${pct??0}%"><b>${pct==null?'–':pct+'%'}</b></div>`;
}
function downloadCard(){
  const {dl,available,expected,queued,synced}=downloadsOverview();
  return `<section class="panel dc">
    <div class="spread"><div class="row"><i class="symbol">${icon('download')}</i><h2>Descargas</h2></div>${btn('go','Ver cola','next','downloads','link reverse')}</div>
    <div class="row dialrow">${dial(synced)}<div><strong>${expected?`${n(available)} de ${n(expected)}`:n(S.tracks.length)+' archivos'}</strong><p>${expected?'Pistas de spotDL en disco':'Sin referencia de spotDL'}</p></div></div>
    <div class="spread dfoot"><span>${n(dl.rows.length)} en cola</span><span class="muted">${queued?queued+' para reintentar':dl.next?esc(when(dl.next,dl.zone)):'Sin lote activo'}</span></div>
  </section>`;
}
function recordArt(){
  const grooves=Array.from({length:36},(_,i)=>`<circle cx="170" cy="170" r="${62+2.85*i}" fill="none" stroke="#fff" stroke-opacity="${i%7===1?.26:.095}" stroke-width="${i%7===1?1.3:.7}"/>`).join('');
  return `<div class="record" aria-hidden="true"><svg viewBox="0 0 340 340"><defs>
    <linearGradient id="label" x2="1" y2="1"><stop stop-color="#ffb28e"/><stop offset=".5" stop-color="#ff385d"/><stop offset="1" stop-color="#b10257"/></linearGradient>
    <linearGradient id="gloss" x1="0" x2="1" y1=".9" y2="0"><stop stop-color="#000" stop-opacity=".5"/><stop offset=".34" stop-color="#703580" stop-opacity=".12"/><stop offset=".49" stop-color="#ffd8ed" stop-opacity=".17"/><stop offset=".6" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#ff838e" stop-opacity=".22"/></linearGradient>
    </defs><circle cx="170" cy="170" r="168" fill="url(#gloss)" stroke="#ffdefa" stroke-opacity=".35" stroke-width="2"/>${grooves}
    <circle cx="170" cy="170" r="58" fill="url(#label)"/><circle cx="170" cy="170" r="46" stroke="#fff" stroke-opacity=".6" fill="none"/>
    <path d="M137 153q33-38 66 0M137 187q33 38 66 0" fill="none" stroke="#fff" stroke-width="4" stroke-dasharray="2 3" opacity=".8"/>
    <circle cx="170" cy="170" r="8" fill="#211528" stroke="#ffcfbb" stroke-width="2"/></svg></div>`;
}
function home(){
  const [a,b,c,d]=totals();
  const recent=[...S.docs].sort((a,b)=>b.modified-a.modified).slice(0,7);
  const health=[['ok','Correctas','#30c79a'],['dup','Con duplicados','#ffb33a'],['bad','Con rutas rotas','#ff4163'],['ext','Externas o vacías','#969bb1']].map(([key,title,clr])=>({key,title,clr,count:S.docs.filter(x=>state(x)===key).length}));
  const status=`<div class="statusline">${health.filter(x=>x.count).map(x=>`<i style="background:${x.clr};flex:${x.count}"></i>`).join('')}</div>
    <div class="legend">${health.filter(x=>x.key!='ext'||x.count).map(x=>`<div class="spread"><div class="row">${dot(x.clr)}${x.title}</div><b>${n(x.count)}</b></div>`).join('')}</div>`;
  const mini=(k,v,t)=>`<button ${act('go',k)}><strong>${n(v)}</strong><span>${t}</span></button>`;
  const feature=`<section class="library-hero">${recordArt()}<div class="hero-copy"><div class="eyebrow">${icon('music')} Colección local</div>
    <button class="hero-amount" ${act('go','music')}>${n(b)}</button>
    <p>Archivos de audio · ${size(S.size)}</p></div>
    <div class="mini-stats">${mini('lists',a,'Listas M3U')}${mini('copy',c,'Duplicados')}${mini('broken',d,'Rutas rotas')}</div></section>`;
  const links=quick('plus','Crear una lista','new','','red')+quick('merge','Combinar listas','merge','','blue')+quick('shield','Verificar audio','deep','','green')+quick('time','Programar reintentos','schedule','','yellow');
  return `${S.warnings.length?notice(n(S.warnings.length)+' avisos de lectura. Consulta Configuración.','alert'):''}<div class="layouts topcards">${feature}${downloadCard()}</div>
    <div class="layouts">${panel('Listas recientes',listTable(recent,false),btn('go','Ver todas','next','lists','link reverse'))}
    <div class="stack">${panel('Estado de las listas',status)}<section class="panel"><div class="title quickTitle"><h2>Acciones rápidas</h2></div>${links}</section></div></div>`;
}
function logRows(dl){
  return dl.logs.length?groups(dl.logs,l=>`<div class="spread phone"><b>${esc(l.name)}</b><small>${fmt(l.time)}</small></div><p>${l.done} descargadas · ${l.skipped} omitidas · ${l.errors} mensajes de error${l.partial?' · Últimos 256 KB':''}</p>`):empty('Todavía no hay registros','Se leerán los registros de la consola y los que importes.','time');
}
function downloadScreen(){
  const {dl,available,expected,queued,synced}=downloadsOverview(),cfg=dl.config;
  const lines=`<div class="overview-grid">
    <article class="panel dlstat"><span>${expected?'En disco · spotDL':'Archivos locales'}</span><strong>${expected?n(available)+' <em>/ '+n(expected)+'</em>':n(S.tracks.length)}</strong>${expected?'':'<small>Sin referencia de spotDL</small>'}<div class="bar"><i style="width:${synced||0}%"></i></div></article>
    <article class="panel dlstat"><span>Para reintentar</span><strong>${n(queued)}</strong><small>${n(dl.counts.blocked||0)} por revisar · ${n(dl.counts.stopped||0)} agotadas</small></article>
    <button class="panel dlstat" ${act('schedule')}><span>${icon('time')} Próxima revisión</span><b>${esc(when(dl.next,dl.zone))}</b><small>${esc(dl.zone)} · ${esc(cfg.cron||'')}</small></button>
    </div>`;
  const matches=dl.manifests.flatMap(m=>m.matches||[]);
  const top=tabs([['','Pendientes · '+n(dl.rows.length)],['sync','Carpetas · '+n(dl.manifests.length)],['matched','Coincidencias · '+n(matches.length)],['recent','Actividad'],['logs','Registros de spotDL']]);
  let body='',note='';
  if(!tab){
    const labels={ready:'Preparada',failed:'Error',blocked:'Revisar',stopped:'Pausada'};
    const colors={ready:'green',failed:'red',blocked:'gray',stopped:'yellow'};
    const rows=dl.rows.filter(r=>has(r.key+' '+r.origins.join(' ')+' '+(r.lastError||''))&&
      (!filter||r.status===filter||filter==='attempted'&&r.lastError)).sort((a,b)=>(b.at||0)-(a.at||0));
    note=`<div class="row phone dl-info">${chip(dl.engine?'spotDL instalado':'Motor opcional sin instalar',dl.engine?'green':'gray')}${btn('guide','Cómo funciona','','','link')+btn('showSources','Ver carpetas','folder','','outline small')}</div>`;
    body=search({'':'Todos los estados',attempted:'Con último error',...labels},false,'Buscar canción, lista o error…')+(rows.length?groupPages(rows,r=>`<div class="spread phone">
      <div class="row grow">${cover(r.key)}<div class="grow"><b class="wrap">${esc(file(r.key))}</b><p class="wrap">${esc(dir(r.key))} · ${esc(r.source||r.origins[0])} · ${n(r.attempts)}/${cfg.attempts} intentos</p>
        ${r.lastError?`<div class="track-error wrap"><strong>Último error · ${fmt(r.at)}</strong>${esc(r.lastError)}</div>`:''}
        ${r.reason&&r.reason!==r.lastError?`<small class="wrap">${esc(r.canConfirm?'Sin permiso para reintentos automáticos':r.reason)}</small>`:''}${r.trackId?`<small class="track-ref">ID · ${esc(r.trackId)}</small>`:''}</div></div>
      <div class="row">${chip(labels[r.status],colors[r.status])}${r.canConfirm?btn('ownTrack','Descargar','download',r.id,'outline small'):r.status!=='blocked'?btn('retry',r.status==='ready'?'Descargar':'Reintentar','download',r.id,'outline small'):''}</div></div>`):empty(dl.rows.length?'Sin resultados':'Sin pistas pendientes',dl.rows.length?'Prueba otro filtro.':dl.manifests.some(m=>m.total==null)?'Hay carpetas sin referencia. Consulta sus inventarios para conocer las ausencias.':'Las pistas conocidas de tus listas no tienen descargas pendientes.','check'));
  }else if(tab==='matched'){
    const rows=matches.filter(m=>has(m.title+' '+m.path)&&(!filter||filter===m.via));
    note=notice('Estas pistas ya cuentan como encontradas. El nombre difiere de la referencia, pero coincide el título completo y el artista principal en la misma carpeta.');
    body=search({'':'Todos los criterios',Nombre:'Por nombre',Etiquetas:'Por etiquetas'},false,'Buscar pista o carpeta…')+
      (rows.length?groupPages(rows,m=>`<div class="spread phone local-match">
        <div class="row grow">${cover(m.path)}<div class="grow">
          <small class="wrap">${esc(dir(m.path))} · Referencia</small><b class="wrap">${esc(m.title)}</b>
          <p class="wrap">${icon('check')} ${esc(file(m.path))}${m.copies>1?' · '+n(m.copies)+' copias':''}</p>
        </div></div>${chip(m.via,'green')}</div>`):
      empty(matches.length?'Sin resultados':'Sin coincidencias adicionales',matches.length?'Prueba otro filtro.':'Aquí aparecerán las coincidencias por colaboradores, orden del nombre o etiquetas de audio.','check'));
  }else if(tab==='sync'){
    body=sourceRows(dl);
    const tracked=dl.manifests.filter(m=>m.total!=null).length;
    note=notice(n(tracked)+' de '+n(dl.manifests.length)+' carpetas con referencia. La fracción indica pistas encontradas y esperadas. El recuento de archivos incluye todas las copias.');
  }else if(tab==='logs'){
    body=`<div id="logEntries">${logRows(dl)}</div>`;
    note=notice('Resumen de los últimos 12 registros. Se actualiza cada 6 segundos. Un mensaje de error puede repetirse varias veces por pista.');
  }else{
    body=dl.events.length?groupPages(dl.events,e=>`<div class="spread phone"><div><b>${esc(e.path||'Revisión')}</b><p>${esc(e.message)}</p><small>${fmt(e.at)} · ${e.origin==='cron'?'Programada':'Manual'}</small></div>${chip(({ok:'Recuperada',cancel:'Cancelada',idle:'Sin cambios',error:'Error',inventory:'Inventario',notice:'Revisar'})[e.result],['ok','inventory'].includes(e.result)?'green':['notice','error'].includes(e.result)?'red':'gray')}</div>`):empty('Sin actividad','Aquí aparecerán los resultados de los lotes manuales y programados.','time');
  }
  return lines+dl.warnings.map(x=>notice(x,'alert')).join('')+top+note+`<div class="panel">${body}</div>`;
}
function scheduleDialog(){
  const dl=getDl(),c=dl.config;
  modal('Programar reintentos',`<div class="stack">
    <label class="spread setting-line">Activar cron<input type="checkbox" class="switch" id="enabled" ${c.enabled?'checked':''} ${!S.settings.writable?'disabled':''}></label>
    ${!S.settings.writable?notice('Activa la escritura en el servidor para habilitar la recuperación.','alert'):''}
    <label>Horario · ${esc(dl.zone)}<input id="cron" spellcheck="false" value="${esc(c.cron)}"></label>
    <div class="actions">${btn('preset','Diario · 04:00','','0 4 * * *','small outline')}${btn('preset','Cada 6 horas','','0 */6 * * *','small outline')}${btn('preset','Domingo · 05:30','','30 5 * * 0','small outline')}</div>
    <p class="note">Minuto, hora, día del mes, mes y día de la semana. El domingo es 0 o 7.</p>
    <div class="split"><div><label>Pistas por lote<input type="number" id="limit" min="1" max="50" value="${c.limit}"></label></div><div><label>Intentos por pista<input id="attempts" type="number" min="1" max="10" value="${c.attempts}"></label></div></div>
    <p class="note">Los lotes revisan únicamente las ausencias con una fuente autorizada. Las pistas que superen el límite quedarán en pausa hasta que las reintentes manualmente.</p>
    </div>`,closeBtn()+btn('saveCron','Guardar horario','check','','primary'));
}
const folderJobs=(dl,f)=>dl.rows.filter(r=>r.key.startsWith(f+'/'));
const readyJobs=(dl,f)=>folderJobs(dl,f).filter(r=>['ready','failed'].includes(r.status)).slice(0,dl.config.limit);
const sourceKinds={artist:'Artista',playlist:'Playlist',track:'Canción',album:'Álbum'};
function sourceRows(dl){
  const rows=dl.manifests.filter(m=>has(m.folder+' '+m.source+' '+m.via)&&
    (!filter||filter==='local'&&m.total==null||filter==='known'&&m.total!=null||filter==='missing'&&m.missing||filter==='links'&&m.url));
  return search({'':'Todas las carpetas',known:'Con referencia',local:'Sin referencia',missing:'Con ausencias',links:'Con enlace de Spotify'},false,'Buscar carpeta u origen…')+
    (dl.manifests.length?groupPages(rows,m=>{
      const f=m.folder, known=m.total!=null, pending=folderJobs(dl,f).length, ready=readyJobs(dl,f).length;
      const origin=[m.source,m.via,m.kind?sourceKinds[m.kind]:'',m.time?fmt(m.time):''].filter(Boolean).join(' · ');
      const detail=[n(m.files)+(m.files===1?' archivo':' archivos'),m.emptyList?'M3U vacía':'',known?n(m.missing)+' ausentes':'',m.review?n(m.review)+' por revisar':'',m.unknown?n(m.unknown)+' sin identificar':''].filter(Boolean).join(' · ');
      return `<div class="source-line">
        <div class="row grow">${cover(f)}<div class="grow"><b class="wrap">${esc(f)}</b><p>${esc(origin)}</p></div></div>
        <div class="source-count">${known?chip(n(m.found)+' / '+n(m.total),m.found===m.total&&m.total?'green':'yellow'):chip('Sin referencia')}<small>${esc(detail)}</small></div>
        <div class="source-actions">
        ${m.url&&dl.engine?btn('fetchInventory','Actualizar inventario','scan',f,'outline small'):''}
        ${m.matches?.length?btn('folderMatches','Coincidencias ('+n(m.matches.length)+')','check',f,'link small'):''}
        ${pending?btn('folderQueue','Pendientes ('+n(pending)+')','next',f,'link small'):''}
        ${ready?btn('folderDownload','Descargar ('+n(ready)+')','download',f,'primary small'):''}
        ${m.files?btn('inventory','M3U','lists',f,'outline small'):''}
        ${m.files>1?btn('folderCopies','Comparar','copy',f,'outline small'):''}
        </div>${sourceResult(dl,f)}</div>`;
    }):empty('Sin carpetas','Añade una referencia en Catálogo Spotify o analiza tu biblioteca local.','folder',btn('go','Catálogo Spotify','next','catalog')));
}
let jobRequest=null;
function inventoryDialog(folder){
  if(activeInventory){toast('Consulta en curso · '+activeInventory.folder);return}
  const m=getDl().manifests.find(m=>m.folder===folder);
  if(!m?.url)return;
  jobRequest={folder,url:m.url,confirm:true};
  modal('Actualizar inventario',`<div class="stack"><b class="wrap">${esc(folder)} · ${esc(sourceKinds[m.kind])}</b>
    <p>Solo se consultarán metadatos. spotDL recibirá este enlace y buscará las pistas en Spotify.</p>
    <p class="wrap">${esc(m.url)}</p>${m.kind==='artist'?notice('Un artista puede tener muchos lanzamientos. La consulta puede tardar varios minutos o devolver resultados parciales.','alert'):''}
    <p>La consulta se ejecuta en segundo plano. Puedes detenerla en cualquier momento. Límite de espera · ${elapsedTime(getDl().metadataTimeout||300)}.</p>
    <p>La referencia anterior se conserva si falla la consulta. Tu música y tus M3U seguirán intactas.</p></div>`,
    closeBtn()+btn('submitInventory','Consultar','scan','','primary'));
}
function folderDialog(folder){
  const rows=readyJobs(getDl(),folder);
  if(!rows.length)return;
  jobRequest={folder,ids:rows.map(r=>r.id),confirm:true};
  modal('Descargar en '+folder,`<div class="stack"><p>Se comprobará otra vez la carpeta. Se procesarán solo estas pistas autorizadas y copias locales. Se conservarán los archivos existentes.</p>
    ${groups(rows,r=>`<b class="wrap">${esc(file(r.key))}</b><p>${esc(r.source)}</p>`)}</div>`,
    closeBtn()+btn('submitFolder','Iniciar lote','download','','primary'));
}
function ownDialog(id){
  const r=getDl().rows.find(x=>x.id===id&&x.canConfirm);
  if(!r)return;
  jobRequest={id,track:r.trackId,own:true,confirm:true};
  modal('Descargar una pista',`<div class="stack"><b class="wrap">${esc(r.key)}</b><p>Identificador de Spotify · ${esc(r.trackId)}</p>
    <label class="mass"><input type="checkbox" id="ownCheck">Confirmo que esta grabación es propia o de dominio público y puedo descargarla.</label>
    <p>Esta autorización solo sirve para este intento. Los reintentos programados requieren autorización en el servidor.</p></div>`,
    closeBtn()+'<button class="primary" data-act="submitOnce" disabled>Descargar una vez</button>');
}
async function submitRequest(a,target){
  const body=jobRequest;
  if(!body||a==='submitOnce'&&!$('#ownCheck')?.checked)return;
  target.disabled=true;
  try{
    await api(a==='submitInventory'?'inventory':'download',body);
    dialog.close();jobRequest=null;
    await refresh();
  }finally{target.disabled=false}
}
function guide(){
  const dl=getDl();
  modal('Tus fuentes de música',`<div class="stack">
    <h3>1. Revisa las carpetas</h3><p>Se leen el catálogo, los enlaces url.txt y los estados .spotdl. Los archivos locales por sí solos no indican cuántas pistas faltan. Abre Carpetas y pulsa Actualizar inventario para consultar un enlace.</p>
    <h3>2. Recupera tus pistas</h3><p>Las copias de <code>datos/entrada/</code> tienen prioridad. Conserva la ruta y el nombre de destino. Las pistas con una alternativa en disco se reservan para revisión.</p>
    <h3>3. Decide qué se puede descargar</h3><p>${dl.engine?'spotDL está instalado.':'La imagen actual no incluye spotDL.'} Para lotes y cron, añade en <code>datos/permitidos.txt</code> un identificador de pista por línea, solo para grabaciones propias o de dominio público. Una URL de Spotify por sí sola no concede permiso.</p>
    ${dl.webConsent?'<p>Puedes confirmar una pista propia o de dominio público para un intento desde Pendientes.</p>':''}
    ${S.settings.writable?'':notice('La biblioteca está en modo de solo lectura.','alert')}
    </div>`,closeBtn()+btn('showSources','Ver carpetas','folder','','primary'));
}

const has=(x,key=q)=>!key||skey(x).includes(skey(key));
function search(options={},modal=false,ph='Buscar…'){
  const id=modal?'d':'',current=modal?df:filter;
  return `<div class="tools"><label class="search">${icon('search')}<input id="${id}query" aria-label="Buscar" type="search" placeholder="${ph}" value="${esc(modal?dq:q)}"></label>${Object.keys(options).length?`<select aria-label="Filtrar" id="${id}filter">${Object.entries(options).map(([v,t])=>`<option value="${v}" ${current===v?'selected':''}>${t}</option>`).join('')}</select>`:''}</div>`;
}
function paged(arr,render,modal=false){
  const limit=modal?35:30, id=modal?'dpage':'page';
  let p=Math.min(modal?dn:num,Math.max(0,Math.ceil(arr.length/limit)-1));
  if(!arr.length)return empty('Sin resultados','No hay elementos para esta selección.','search');
  return render(arr.slice(p*limit,(p+1)*limit))+`<div class="pagination"><span>${n(p*limit+1)}–${n(Math.min(arr.length,(p+1)*limit))} de ${n(arr.length)}</span><div class="row">${p?btn(id,'Anterior','prev',p-1,'small'):''}${(p+1)*limit<arr.length?btn(id,'Siguiente','next',p+1,'small'):''}</div></div>`;
}
const groups=(arr,fn)=>arr.map((r,i)=>`<div class="group">${fn(r,i)}</div>`).join('');
const groupPages=(arr,fn)=>paged(arr,x=>groups(x,fn));
function tabs(rows){
  return '<div class="tabs">'+rows.map(([v,t])=>btn('tab',t,'',v,tab===v?'on':'')).join('')+'</div>';
}
function issueRows(rows){
  return groupPages(rows.filter(x=>has(x.path+' '+x.raw)&&(!filter||(filter==='fix'?!!x.fix:!x.fix))),x=>`<div class="spread phone"><b>${esc(x.raw)}</b>${pathBtn(x.path)}</div><p>Línea ${x.line}${page==='broken'?(x.fix?' · Sugerencia → '+esc(x.fix):' · Sin coincidencia única'):' · Primera aparición en la línea '+x.first}</p>`);
}
function soundPanel(){
  const m=S.acoustic||{rows:[],done:0,total:0,skipped:0};
  const meters=[['Huellas',n(m.done)+' / '+n(m.total)],['Posibles copias',n(m.rows.length)],['Omitidos',n(m.skipped)]];
  const art=Array.from({length:42},(_,i)=>'<i style="height:'+Math.round(13+57*Math.abs(Math.sin(.42*i)*Math.cos(.15*i))+17*Math.abs(Math.cos(i)))+'%"></i>').join('');
  const summary=`<section class="sound-banner"><div class="sound-top"><div><small>CHROMAPRINT · LOCAL</small><h2>Huellas de audio</h2><p>${m.at?'Último informe · '+fmt(m.at):'Compara grabaciones en distintos formatos'}</p></div><div class="sound-art" aria-hidden="true">${art}</div></div><div class="sound-numbers">${meters.map(([k,v])=>`<div><b>${v}</b><span>${k}</span></div>`).join('')}</div></section>`;
  const detail=path=>`<div class="row sound-track">${cover(path)}<div class="grow wrap"><b>${esc(file(path))}</b><p>${esc(dir(path))}</p></div></div>`;
  const rows=m.rows.filter(r=>has(r.a+' '+r.b));
  return `<div class="stack">${summary}
    <section class="panel pad"><div class="spread phone"><div class="grow"><h2>Comparar grabaciones</h2><p class="gap">Desde 20 segundos de audio. Se analiza una pista cada vez y se reutilizan las huellas guardadas.</p></div>${btn('audioInfo',m.paused?'Reanudar análisis':'Analizar huellas','waves','','primary')}</div>
    ${m.paused?'<div class="gap">'+notice('Análisis detenido. Se conserva el último informe completo.','alert')+'</div>':''}
    ${m.skipped?'<p class="note gap">Se han omitido archivos cortos, sin señal suficiente o que FFmpeg no ha podido leer.</p>':''}</section>
    <section class="panel">${m.rows.length?search({},false,'Buscar por canción o carpeta…')+groupPages(rows,r=>`<div class="spread"><b>${Math.floor(r.seconds/60)} min ${r.seconds%60} s</b>${chip(n(r.score)+' % de similitud','blue')}</div>${detail(r.a)}${detail(r.b)}`):empty(m.at?'Sin coincidencias en el último informe':'Todavía no hay resultados','Revisa aquí las parejas similares. Ningún audio se elimina ni se modifica.','waves')}</section>
    ${notice('El porcentaje compara bits de las huellas, no indica la probabilidad de que dos pistas sean idénticas. Revisa cada pareja antes de decidir.')}</div>`;
}
function integrationCards(){
  const card=(key,label,text)=>{
    const info=S.integrations?.[key]||{configured:false,message:'Sin configurar'};
    const ready=info.configured, nav=key==='navidrome';
    return `<section class="panel pad connection"><div class="spread"><div class="row">${box(nav?'waves':'bell',nav?'blue':'red')}<h2>${label}</h2></div>${chip(!ready?'Sin conectar':info.ok===false?'Revisar':info.ok?'Conectado':'Configurado',info.ok?'green':info.ok===false?'yellow':'gray')}</div>
      <p>${text}</p>
      <div class="connection-bottom">
        ${ready||info.ok===false?`<p class="note" role="status">${esc(info.message)}${info.at?' · '+fmt(info.at):''}</p>`:''}
        <div class="actions">${ready?btn('connectionTest',nav?'Comprobar':'Enviar prueba',nav?'check':'bell',key,'outline small')+(nav?btn('connectionScan','Reescanear','scan',key,'outline small'):''):''}${btn('connectionGuide',ready?'Ajustes':'Conectar',ready?'settings':'plus',key,ready?'small':'primary small')}</div>
      </div></section>`;
  };
  return '<div class="connection-grid">'+card('navidrome','Navidrome','Actualiza tu servidor de música cuando se detecten cambios en el audio o las listas.')+card('gotify','Gotify','Recibe un aviso con las pistas recuperadas, fallidas y canceladas de cada lote.')+'</div>';
}
function connectionGuide(key){
  const nav=key==='navidrome', label=nav?'Navidrome':'Gotify';
  modal('Conectar '+label,`<div class="stack"><p>Ejecuta este comando en la carpeta de SPT Music en el servidor.</p>
    <code class="connection-command">bash conectar.sh ${key}</code>
    <p>Introduce la URL base accesible desde Docker y ${nav?'una clave de reproductor de un administrador. Para versiones anteriores puedes usar el usuario y la contraseña.':'el token de una aplicación de Gotify creada para SPT Music.'}</p>
    <p>Recarga el panel y pulsa <b>${nav?'Comprobar':'Enviar prueba'}</b>. La conexión automática queda activa al guardar las credenciales.</p>
    <p class="note">Para desconectar el servicio, añade <code>--desconectar</code> al comando.</p></div>`,closeBtn()+btn('reload','Recargar','scan','','primary'));
}
function duplicates(){
  const picker=tabs([['review','Por calidad'],['','Entradas · '+n(S.repeats.length)],['same','Listas iguales · '+n(S.same.length)],['shared','Compartidas · '+n(S.shared.length)],['copies','Archivos idénticos · '+n(S.copies.length)],['acoustic','Huellas de audio · '+n(S.acoustic?.rows.length||0)]]);
  if(tab==='review')return picker+Review.render();
  if(tab==='acoustic')return picker+soundPanel();
  let subtitle,body='';
  if(!tab){
    subtitle='Dentro de cada lista se conserva la primera referencia a cada ruta. Las demás se pueden revisar antes de quitarlas.';
    const count=S.docs.filter(d=>d.repeated&&!d.custom).length;
    body=(count?'<div class="group spread phone"><p>Solo listas con repeticiones y sin directivas especiales. Se mantienen las carpetas.</p>'+btn('cleanZip','Exportar ZIP ('+count+')','download','','outline small shrink')+'</div>':'')+issueRows(S.repeats);
  }else if(tab==='same'){
    subtitle='Listas con las mismas rutas locales y el mismo número de apariciones. Se excluyen las que tienen entradas externas o rotas.';
    body=groupPages(S.same.filter(g=>has(g.paths.join(' '))),g=>`<div class="spread"><b>${n(g.total)} pistas</b>${chip(g.ordered?'Mismo orden':'Distinto orden','blue')}</div>${g.paths.map(p=>'<div>'+pathBtn(p)+'</div>').join('')}`);
  }else if(tab==='shared'){
    subtitle='Una canción puede formar parte de varias listas. Estas coincidencias son informativas y no se quitan al limpiar.';
    body=groupPages(S.shared.filter(g=>has(g.track+' '+g.paths.join(' '))),g=>`<b>${esc(g.track)}</b><div>${g.paths.map(pathBtn).join(' ')}</div>`);
  }else{
    subtitle=`Se comparan archivos no vacíos del mismo tamaño mediante SHA-256. ${n(S.pending)} pendientes. Tamaño lógico adicional sin contar enlaces físicos: ${size(S.copies.reduce((t,c)=>t+c.extra,0))}. No se borra audio.`;
    body=(S.pending?'<div class="group">'+btn('deep','Verificar ahora','shield','','primary')+'</div>':'')+groupPages(S.copies.filter(g=>has(g.paths.join(' '))),g=>`<div class="spread"><b>${size(g.size)} por archivo</b>${chip(g.links?g.links+' enlaces físicos':'Copia exacta','blue')}</div>${g.paths.map(x=>`<p>${esc(x)}</p>`).join('')}<small>SHA-256 · ${g.sha}</small>`);
  }
  return picker+notice(subtitle)+`<section class="panel">${search()}${body}</section>`;
}
function settings(){
  const cfg=S.settings;
  const access=`<section class="panel pad">
    <div class="spread phone"><h2>Permisos de la biblioteca</h2>${chip(cfg.writable?'Escritura habilitada':'Solo lectura',cfg.writable?'green':'gray')}</div>
    <p class="gap">El contenedor utiliza UID ${esc(cfg.uid)} y GID ${esc(cfg.gid)}. Los permisos pueden variar entre carpetas.</p>
    ${cfg.writable?`<div class="row phone gap"><div class="grow">${folders('.','probeFolder')}</div>${btn('probe','Probar escritura','shield','','outline')}</div>
    <p class="note gap">La prueba utiliza archivos temporales. Las listas y la música permanecen intactas.</p>
    <div id="probeResult" role="status" aria-live="polite"></div>`:`<p class="note gap">Para activar la escritura, ejecuta <code>bash permisos.sh escritura</code> en el servidor.</p>`}
    </section>`;
  return `<div class="stack">${integrationCards()}${access}<section class="panel pad"><h2>Biblioteca local</h2><dl class="settings"><dt>Carpeta del servidor</dt><dd>${esc(cfg.root)}</dd><dt>Volumen Docker</dt><dd>/music · ${cfg.writable?'Lectura y escritura':'Solo lectura'}</dd><dt>Prefijos reconocidos</dt><dd>${esc(['/music',...cfg.aliases].join(' · '))}</dd><dt>Análisis ligero</dt><dd>${cfg.hours?'Al arrancar y cada '+cfg.hours+' h':'Solo al arrancar'}</dd><dt>Última lectura</dt><dd>${fmt(S.time)}</dd><dt>Caché de audio</dt><dd>${n(S.pending)} archivos pendientes de comparar</dd></dl>${notice('La configuración se lee al iniciar el contenedor. Cambia las rutas y el intervalo en .env. Para cambiar el acceso a la música, usa permisos.sh en el servidor.')}<div class="actions">${btn('deep','Verificar audio','shield')}${btn('inventory','Generar inventario','lists')}${btn('csv','Informe CSV','download')}</div></section>${panel('Avisos de lectura · '+n(S.warnings.length),S.warnings.length?groups(S.warnings,x=>esc(x)):empty('Sin avisos de lectura'))}</div>`;
}
function renderBody(){
  let x='';
  if(page==='home')x=home();
  if(page==='discover')x=Discover.render();
  if(page==='downloads')x=downloadScreen();
  if(page==='lists'){
    const arr=S.docs.filter(d=>has(d.path)&&(!filter||({ok:state(d)==='ok',dup:d.repeated,bad:d.missing,ext:d.external,local:d.local})[filter]));
    x=`<section class="panel">${search({'':'Todas las listas',ok:'Correctas',dup:'Con duplicados',bad:'Con rutas rotas',ext:'Con entradas externas',local:'Inventarios'},false,'Buscar por nombre o carpeta…')}${arr.length?paged(arr,a=>listTable(a,true)):listTable([],true)}</section>`;
  }
  if(page==='music'){
    const arr=S.tracks.filter(t=>has(t.path)&&(!filter||(filter==='none'?t.refs===0:filter==='shared'?t.refs>1:!t.size)));
    x=`<section class="panel">${search({'':'Todos los archivos',none:'Sin lista',shared:'En varias listas',empty:'Vacíos'},false,'Buscar archivo o carpeta…')}${groupPages(arr,t=>`<div class="spread"><div class="row grow">${box('music')}<div class="grow"><b>${esc(file(t.path))}</b><p>${esc(dir(t.path))} · ${size(t.size)}</p></div></div>${chip(t.refs+' listas',t.refs?'blue':'gray')}</div>`)}</section>`;
  }
  if(page==='copy')x=duplicates();
  if(page==='broken')x=notice('Se propone una ruta cuando solo hay una coincidencia por nombre. Confirma la canción en la vista previa. Las URL y rutas fuera de la biblioteca se dejan aparte.')+`<section class="panel">${search({'':'Todas las incidencias',fix:'Con sugerencia',no:'Sin sugerencia'})}${issueRows(S.missing)}</section>`;
  if(page==='catalog')x=Catalog.render();
  if(page==='time')x=`<section class="panel">${S.history.length?groupPages(S.history,h=>`<div class="spread phone"><div><b>${esc(h.path==='@catalog'?'playlists.txt':h.path)}</b><p>${fmt(h.time)} · ${modes[h.mode]} · +${h.added} / −${h.removed}</p></div>${h.before?btn('restore','Ver copia','time',h.id,'outline small'):chip('Creación')}</div>`):empty('Aún no hay cambios','Al sustituir una lista o el catálogo, podrás recuperar aquí su contenido anterior.','time')}</section>`;
  if(page==='settings')x=settings();
  $('#body').innerHTML=x;
  if(page==='copy'&&tab==='review')Review.markPartial();
}
function render(){if(!S)return;nav();header();renderBody()}
function go(p,t=''){page=p;tab=t;q=filter='';num=0;document.body.classList.remove('menu');render();window.scrollTo(0,0)}
function toast(t){
  if(dialog.open&&$('#modalError')){$('#modalError').textContent=t;return}
  clearTimeout(toastTimer);$('#toast').textContent=t;$('#toast').hidden=false;toastTimer=setTimeout(()=>$('#toast').hidden=true,5500);
}
function modal(title,body,actions=''){
  dialog.innerHTML=`<div class="title"><h2 id="modalTitle">${esc(title)}</h2><button aria-label="Cerrar" class="plain" data-act="close">${icon('close')}</button></div><div class="modalbody">${body}</div><div role="alert" id="modalError"></div><div class="foot">${actions||closeBtn()}</div>`;
  if(!dialog.open)dialog.showModal();
}
function saveText(name,txt,type='text/plain'){
  const link=document.createElement('a'),url=URL.createObjectURL(txt instanceof Blob?txt:new Blob([txt],{type:type+';charset=utf-8'}));
  link.href=url;link.download=name;link.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
}
function csv(){
  const rows=[['Tipo','Lista o archivo','Línea','Referencia','Detalle']];
  S.repeats.forEach(x=>rows.push(['Repetida',x.path,x.line,x.raw,'Primera en '+x.first]));
  S.missing.forEach(x=>rows.push(['Rota',x.path,x.line,x.raw,x.fix]));
  S.same.forEach(x=>x.paths.forEach(p=>rows.push(['Lista igual',p,'',x.paths[0],x.ordered?'Mismo orden':'Otro orden'])));
  S.acoustic?.rows.forEach(x=>rows.push(['Huella de audio',x.a,'',x.b,x.score+' %']));
  S.copies.forEach(x=>x.paths.forEach(p=>rows.push(['SHA-256',p,'',x.sha,x.size])));
  S.shared.forEach(x=>rows.push(['Compartida',x.track,'',x.paths.join(' | '),x.paths.length]));
  S.tracks.filter(x=>!x.refs).forEach(x=>rows.push(['Sin lista',x.path,'','',x.size]));
  const quote=x=>'"'+String(x).replace(/^[\s]*[=@+\-]/,s=>"'"+s).replaceAll('"','""')+'"';
  saveText('compas-informe.csv','\ufeff'+rows.map(row=>row.map(quote).join(';')).join('\r\n'),'text/csv');
}
function detailRows(){
  const arr=detail.entries.filter(e=>has(e.raw,dq)&&(!df||(df==='dup'?e.first:df==='external'?['url','external'].includes(e.kind):e.kind===df)));
  $('#entries').innerHTML=paged(arr,a=>groups(a,e=>`<div class="spread phone"><div class="row grow"><small>${e.line}</small><div class="grow"><b>${esc(e.raw)}</b>${e.fix?`<p>Sugerencia → ${esc(e.fix)}</p>`:''}</div></div><div class="row">${e.first?chip('Repite la línea '+e.first,'yellow'):''}${e.kind==='missing'?chip('No encontrada','red'):e.kind!=='ok'?chip('Externa'):''}</div></div>`),true);
}
function viewDetail(){
  const d=detail;dq=df='';dn=0;
  let actions=btn('saveDetail','Descargar','download')+btn('edit','Editar','edit');
  if(!d.custom){
    actions+=btn('listReview','Comparar versiones','copy',d.path,'primary');
    if(d.entries.some(x=>x.kind==='missing'))actions+=btn('transform','Quitar rotas','','prune');
    if(d.entries.some(x=>x.fix))actions+=btn('transform','Reparar rutas','','fix');
    if(d.entries.some(x=>x.first))actions+=btn('transform','Quitar repetidas','copy','clean','primary');
  }
  if(S.settings.writable)actions+=btn('archiveList','Retirar lista','trash',d.path,'outline remove');
  modal(file(d.path),`<p class="wrap">${esc(d.path)} · ${n(d.entries.length)} entradas · ${d.encoding.toUpperCase()}</p>${d.custom?notice('La lista tiene directivas especiales. Usa el editor manual.'):''}${search({'':'Todas las entradas',dup:'Duplicadas',missing:'Rutas rotas',external:'Externas'},true,'Buscar una pista…')}<div id="entries"></div>`,actions);
  detailRows();
}
function textEditor(path,text,mode,rev){
  const cat=mode==='catalog',create=mode==='create';
  const fields=create?'<label>Ruta de destino<input id="name" placeholder="Mi lista.m3u8" value="Mi lista.m3u8"></label>':'';
  const note=cat?'Una línea por referencia con nombre|URL|carpeta. Admite playlist, artista, álbum y canción. La carpeta es opcional. Se edita la copia de /data.':'Usa una ruta por línea, relativa a la ubicación de la lista. Puedes reordenar las líneas y conservar los bloques #EXTINF.';
  modal(cat?'Editar catálogo':create?'Nueva lista':file(path),`<div class="stack">${fields}<p class="note wrap">${note}</p><label>Importar texto desde un archivo<input id="import" type="file" accept=".txt,.m3u,.m3u8"></label><label>${cat?'playlists.txt':'Contenido de la lista'}<textarea spellcheck="false" id="text">${esc(text)}</textarea></label>${cat?btn('defaults','Cargar plantilla de ejemplo','catalog'):''}</div>`,closeBtn()+btn('planText','Revisar cambios','check','','primary'));
  copyPlan={mode,path,rev};
}
function folders(selected,id='folder'){
  return `<label>Carpeta<select id="${id}">${S.folders.map(p=>`<option value="${esc(p)}" ${p===selected?'selected':''}>${p==='.'?'Toda la biblioteca':esc(p)}</option>`).join('')}</select></label>`;
}
function inventory(selected){
  modal('Inventario local',`<div class="stack">${folders(selected||'.')}<p>Se incluyen las subcarpetas y se ordenan las rutas por nombre. El archivo termina en <b>.local.m3u</b> y se mantiene separado de la lista ordenada.</p></div>`,closeBtn()+btn('planInventory','Ver inventario','lists','','primary'));
}
function merge(){
  modal('Combinar listas',`<div class="stack"><label>Nombre y ruta de la nueva lista<input id="name" value="Combinada.m3u8"></label><p>Se conserva la primera aparición de cada pista en el orden que se muestra. Solo se admiten listas locales sin incidencias externas ni rutas rotas.</p><div class="choices">${S.docs.map(d=>`<label class="check"><input type="checkbox" class="source" value="${esc(d.path)}" ${d.external||d.missing||d.custom?'disabled':''}>${esc(d.path)}</label>`).join('')}</div></div>`,closeBtn()+btn('planMerge','Ver combinación','merge','','primary'));
}

function marked(t,other,style){
  const count=new Map();
  for(let l of other.split('\n'))count.set(l,(count.get(l)||0)+1);
  const lines=t.split('\n');
  return lines.slice(0,2000).map(l=>{
    if(count.get(l)){count.set(l,count.get(l)-1);return esc(l)+'\n'}
    return `<span class="${style}">${esc(l)||' '}</span>`;
  }).join('')+(lines.length>2000?'… Vista limitada a 2000 líneas. Descarga el archivo completo.':'');
}
async function plan(data){
  const v=await api('preview',data);preview=v;copyPlan=data;
  let info=v.exists?'Se guardará una copia de la versión anterior.':'Se creará un archivo nuevo.';
  if(!v.canWrite)info='Música en solo lectura. Puedes descargar el resultado en UTF-8 y revisar los cambios sin modificar el servidor.';
  if(!v.changed)info='El resultado coincide con el contenido actual.';
  if(v.mode==='archive')info='Se retirará solo la M3U. Podrás recuperarla desde Historial. Se conserva todo el audio.';
  if(v.mode==='prune')info='Se quitarán todas las referencias marcadas como rotas, incluidas las que tengan sugerencias. '+info;
  const stats=v.path==='@catalog'?'':`<p>${n(v.entries)} entradas · ${n(v.repeated)} repetidas · ${n(v.missing)} rotas · ${n(v.external)} externas</p>`;
  const diff=`<div class="split"><div><b>Original · −${n(v.removed)}</b><pre>${marked(v.before,v.after,'minus')}</pre></div><div><b>Resultado · +${n(v.added)}</b><pre>${marked(v.after,v.before,'plus')}</pre></div></div>`;
  let buttons=btn('backPlan','Volver','prev')+btn('export','Descargar','download');
  if(v.changed&&v.canWrite)buttons+=btn('apply',v.mode==='archive'?'Confirmar retirada':v.exists?'Guardar cambios':'Crear archivo','check','','primary');
  modal(modes[v.mode],`<div class="stack"><b class="wrap">${esc(v.path==='@catalog'?'playlists.txt':v.path)}</b>${stats}${notice(info,v.mode==='prune'?'alert':'')}${diff}</div>`,buttons);
}
async function api(name,body){
  const opt=body?{method:'POST',headers:{'Content-Type':'application/json','X-Compas':'1'},body:JSON.stringify(body)}:{};
  const r=await fetch('/api/'+name,opt);
  if(r.status===401){showLogin();throw Error(name==='login'?'Clave incorrecta.':'Inicia sesión.')}
  const x=await r.json();if(!r.ok)throw Error(x.error||'No se pudo completar la operación.');return x;
}
function showLogin(){
  inventoryProgress(null);Discover.reset(true);S=null;dialog.close();$('#app').hidden=true;$('#login').hidden=false;$('#password').focus();
}
let activeInventory=null;
function elapsedTime(s){
  const digits=v=>String(v).padStart(2,'0');
  return digits(Math.floor(s/60))+':'+digits(s%60);
}
function inventoryProgress(inv){
  activeInventory=inv||null;
  const panel=$('#inventoryProgress');
  panel.hidden=!inv;
  if(!inv){panel.innerHTML='';return}
  panel.innerHTML=`${icon('scan','spin')}<div class="grow"><b>${inv.stopping?'Deteniendo consulta':'Consultando inventario'} · ${esc(inv.folder)}</b>
    <small>Tiempo ${elapsedTime(inv.elapsed)} de ${elapsedTime(inv.limit)} · Puedes seguir usando la biblioteca</small></div>
    ${inv.stopping?'':btn('stopInventory','Detener','','','small outline')}`;
}
function sourceResult(dl,folder){
  const last=dl.events.find(e=>e.path===folder&&['notice','inventory','cancel'].includes(e.result));
  if(!last||last.result==='inventory')return '';
  return `<div class="last-query">${icon('time')}<span>${fmt(last.at)} · ${esc(last.message)}</span></div>`;
}
function progress(st){
  inventoryProgress(st.inventory);
  let p=st.progress;$('#progress').hidden=!st.busy;
  if(st.busy)$('#progress').innerHTML=icon('scan','spin')+esc(p.label||'Analizando…')+(p.total?` · ${n(p.count)} / ${n(p.total)}`:'')+(st.acoustic?btn('audioStop','Detener','','','small outline push'):st.current?`<span class="truncate">${esc(st.current)}</span>${btn('cancelJob','Detener','','','small outline push')}`:'');
}
async function refresh(){
  if(loading)return;
  loading=true;
  try{
    let st=await api('status');
    $('#login').hidden=true;$('#app').hidden=false;
    do{
      progress(st);
      if(!st.busy)break;
      await new Promise(r=>setTimeout(r,600));
      st=await api('status');
    }while(true);
    if(st.version){S=await api('state');Discover.reset();render()}
    if(st.error){
      if(!S)$('#body').innerHTML=empty('No se pudo leer la biblioteca',st.error,'broken',btn('scan','Reintentar','scan'));
      else toast(st.error);
    }
  }finally{loading=false}
}
async function action(a,v,target){
  if(Discover.handles(a))return Discover.action(a,v,target);
  switch(a){
    case 'watchArtist':Catalog.watch(v);break;
    case 'watchFilter':q='';filter='following';num=0;renderBody();break;
    case 'watchStart':case 'watchCheck':case 'watchSeen':case 'watchStop':await Catalog.follow(a.slice(5).toLowerCase(),v,target);break;
    case 'editCat':case 'newcat':Catalog.edit(v);break;
    case 'dropCat':case 'planCat':await Catalog.planChange(a,v);break;
    case 'archiveList':await plan({mode:'archive',path:detail.path,rev:detail.rev,confirmArchive:true});break;
    case 'connectionGuide':connectionGuide(v);break;
    case 'reload':dialog.close();await refresh();break;
    case 'connectionTest':case 'connectionScan':{
      target.disabled=true;target.textContent='Conectando…';
      try{
        const result=await api('integration',{name:v,mode:a==='connectionScan'?'scan':'test'});
        await refresh();toast(result.message);
      }finally{if(target.isConnected)renderBody()}
      break;
    }
    case 'audioInfo':
      modal('Analizar huellas de audio','<div class="stack"><p>Chromaprint comparará hasta dos minutos de cada pista en el servidor. La primera pasada puede tardar y aumenta la actividad de disco y CPU.</p><p>Puedes detener el análisis y continuar más tarde. Las coincidencias son orientativas y requieren revisión manual.</p></div>',closeBtn()+btn('audioStart','Empezar','waves','','primary'));break;
    case 'audioStart':await api('acoustic',{});dialog.close();await refresh();break;
    case 'audioStop':await api('stopAudio',{});target.disabled=true;toast('Se detendrá al terminar el archivo actual.');break;
    case 'probe':{
      const selector=$('#probeFolder'),output=$('#probeResult');
      selector.disabled=target.disabled=true;
      output.textContent='Comprobando permisos…';
      try{
        const check=await api('probe',{folder:selector.value});
        output.innerHTML=`<div class="gap">${notice((check.folder==='.'?'Raíz':check.folder)+' · '+check.message,check.ok?'':'alert')}</div>`;
        output.dataset.ok=String(check.ok);
      }catch(err){
        output.textContent=err.message;
      }finally{selector.disabled=target.disabled=false}
      break;
    }
    case 'theme':{
      const root=document.documentElement;
      const dark=root.dataset.theme?root.dataset.theme==='dark':matchMedia('(prefers-color-scheme: dark)').matches;
      root.dataset.theme=dark?'light':'dark';
      localStorage.setItem('appearance',root.dataset.theme);break;
    }
    case 'schedule':scheduleDialog();break;
    case 'directOpen':Direct.open();break;
    case 'directBack':Direct.open(true);break;
    case 'directPreview':await Direct.preview(target);break;
    case 'directApply':await Direct.apply(target);break;
    case 'directAll':Direct.all();break;
    case 'directPage':Direct.turn(v);break;
    case 'guide':guide();break;
    case 'showSources':dialog.close();go('downloads','sync');break;
    case 'folderQueue':go('downloads');q=v+'/';renderBody();break;
    case 'folderMatches':go('downloads','matched');q=v+'/';renderBody();break;
    case 'folderCopies':await Review.open({folder:v});break;
    case 'fetchInventory':inventoryDialog(v);break;
    case 'folderDownload':folderDialog(v);break;
    case 'ownTrack':ownDialog(v);break;
    case 'submitFolder':case 'submitOnce':case 'submitInventory':await submitRequest(a,target);break;
    case 'preset':$('#cron').value=v;break;
    case 'saveCron':
      await api('configure',{enabled:$('#enabled').checked,cron:$('#cron').value.trim(),attempts:Number($('#attempts').value),limit:Number($('#limit').value)});
      dialog.close();await refresh();toast('Horario actualizado.');break;
    case 'retry':{
      const dl=getDl(),item=v?dl.rows.find(r=>r.id===v):null;
      const count=item?1:Math.min(dl.config.limit,downloadsOverview().queued);
      if(!S.settings.writable||!count){guide();break}
      const note=item?item.key:`Se procesarán hasta ${count} pistas disponibles, de una en una.`;
      modal('Confirmar recuperación',`<div class="stack"><b class="wrap">${esc(note)}</b><p>Se comprobará la biblioteca otra vez. Solo se crearán archivos ausentes desde tu carpeta de entrada o las pistas de spotDL que hayas autorizado en el servidor.</p></div>`,closeBtn()+btn('confirmRetry','Iniciar ahora','download',v,'primary'));break;
    }
    case 'confirmRetry':await api('retry',v?{id:v}:{});dialog.close();await refresh();break;
    case 'stopInventory':await api('stopInventory',{});inventoryProgress((await api('status')).inventory);break;
    case 'cancelJob':await api('cancel',{});toast('Se está deteniendo el lote.');break;
    case 'menu':document.body.classList.toggle('menu');break;
    case 'go':go(v);break;
    case 'tab':if(page==='copy'&&v==='review')await Review.open();else go(page,v);break;
    case 'listReview':await Review.open({list:v});break;
    case 'reviewMode':Review.mode(v);break;
    case 'reloadReview':await Review.reload();break;
    case 'keepVersion':Review.choose(v);break;
    case 'clearReview':Review.clear();break;
    case 'reviewOne':await Review.preview(v);break;
    case 'reviewBatch':await Review.preview();break;
    case 'commitReview':await Review.commit(target);break;
    case 'trashHistory':Review.history();break;
    case 'undoReview':Review.undo(v);break;
    case 'page':num=Number(v);renderBody();window.scrollTo(0,0);break;
    case 'dpage':dn=Number(v);detailRows();$('.modalbody').scrollTop=0;break;
    case 'close':dialog.close();break;
    case 'logout':await api('logout',{});location.reload();break;
    case 'scan':case 'doDeep':dialog.close();await api('scan',{deep:a==='doDeep'});await refresh();break;
    case 'deep':modal('Verificar archivos de audio','<p>Se leerán los archivos del mismo tamaño que no estén en caché. Los archivos grandes pueden tardar. Los resultados se verán en Duplicados → Archivos idénticos.</p>',closeBtn()+btn('doDeep','Iniciar verificación','shield','','primary'));break;
    case 'detail':detail=await api('detail?path='+encodeURIComponent(v));viewDetail();break;
    case 'saveDetail':saveText(file(detail.path),detail.text);break;
    case 'edit':textEditor(detail.path,detail.text,'manual',detail.rev);break;
    case 'new':textEditor('','#EXTM3U\n','create','');break;
    case 'config':textEditor('@catalog',S.catalog.text,'catalog',S.catalog.rev);break;
    case 'defaults':$('#text').value=(await api('defaults')).text;break;
    case 'inventory':inventory(v);break;
    case 'planInventory':{
      const f=$('#folder').value;await plan({mode:'inventory',path:f==='.'?'Biblioteca.local.m3u':f+'/'+file(f)+'.local.m3u'});break;
    }
    case 'merge':merge();break;
    case 'planMerge':await plan({mode:'merge',path:$('#name').value.trim(),paths:[...document.querySelectorAll('.source:checked')].map(e=>e.value)});break;
    case 'planText':await plan({...copyPlan,path:$('#name')?.value.trim()||copyPlan.path,text:$('#text').value});break;
    case 'transform':await plan({path:detail.path,mode:v,rev:detail.rev});break;
    case 'restore':await plan({path:S.history.find(x=>x.id===v).path,mode:'restore',id:v});break;
    case 'backPlan':
      if(['catalog','manual','create'].includes(copyPlan.mode)){
        textEditor(copyPlan.path,copyPlan.text,copyPlan.mode,copyPlan.rev);
        if($('#name'))$('#name').value=copyPlan.path;
      }else if(['clean','fix','prune','archive'].includes(copyPlan.mode))viewDetail();
      else if(copyPlan.mode==='inventory')inventory(copyPlan.path.includes('/')?dir(copyPlan.path):'.');
      else if(copyPlan.mode==='merge'){
        merge();$('#name').value=copyPlan.path;document.querySelectorAll('.source').forEach(e=>e.checked=copyPlan.paths.includes(e.value));
      }else dialog.close();break;
    case 'export':saveText(preview.path==='@catalog'?'playlists.txt':file(preview.path),preview.after);break;
    case 'apply':
      target.disabled=true;target.textContent='Guardando…';
      try{await api('apply',{...copyPlan,sign:preview.sign});dialog.close();await refresh();toast('Cambios guardados. Consulta el historial para ver el detalle.')}
      finally{target.disabled=false;target.textContent='Guardar cambios'}break;
    case 'cleanZip':{
      const response=await fetch('/api/clean.zip');
      if(!response.ok)throw Error((await response.json()).error);
      saveText('listas-limpias.zip',await response.blob(),'application/zip');break;
    }
    case 'csv':csv();break;
  }
}
$('#auth').addEventListener('submit',async e=>{
  e.preventDefault();$('#authError').textContent='';
  try{await api('login',{password:$('#password').value});$('#password').value='';await refresh()}
  catch(err){$('#authError').textContent=err.message}
});
document.addEventListener('click',e=>{
  const target=e.target.closest('[data-act]');if(!target)return;
  if($('#modalError'))$('#modalError').textContent='';
  action(target.dataset.act,target.dataset.val,target).catch(err=>toast(err.message));
});
document.addEventListener('keydown',e=>{
  if(e.target.matches('tr[data-act]')&&['Enter',' '].includes(e.key)){e.preventDefault();e.target.click()}
  if(e.key==='Escape')document.body.classList.remove('menu');
});
dialog.addEventListener('close',()=>{if(!dialog.open)Direct.close()});
document.addEventListener('input',e=>{
  const el=e.target;
  if(el.id==='directUrl'){Direct.detect();return}
  if(el.id==='catUrl'){Catalog.detect();return}
  if(el.id==='artistQuery'){Discover.search(el.value);return}
  if(el.id==='query'||el.id==='filter'){
    if(el.id==='query')q=el.value;else filter=el.value;
    const pos=el.selectionStart;num=0;renderBody();const updated=$('#'+el.id);updated.focus({preventScroll:true});
    if(pos!=null)updated.setSelectionRange(pos,pos);
  }
  if(el.id==='dquery'||el.id==='dfilter'){if(el.id==='dquery')dq=el.value;else df=el.value;dn=0;detailRows()}
});
document.addEventListener('change',async e=>{
  if(e.target.closest('.direct')){Direct.change(e.target);return}
  if(e.target.id==='ownCheck'){$('[data-act=submitOnce]').disabled=!e.target.checked;return}
  if(e.target.matches('.cat-pick,#allCats')){Catalog.pick(e.target);return}
  if(e.target.id==='qualityScope'){await Review.scope(e.target.value);return}
  if(e.target.id==='pickAll'||e.target.classList.contains('pick-group')){Review.pick(e.target);return}
  if(e.target.matches('.ack-review')){$('[data-act=commitReview]').disabled=!!$('#dialog .ack-review:not(:checked)');return}
  if(e.target.id==='probeFolder'){$('#probeResult').replaceChildren();delete $('#probeResult').dataset.ok}
  if(e.target.id!=='import'||!e.target.files[0])return;
  try{
    const f=e.target.files[0];if(f.size>8388608)throw Error('Archivo demasiado grande.');
    const data=await f.arrayBuffer();let text;
    try{text=new TextDecoder('utf-8',{fatal:true}).decode(data)}catch{text=new TextDecoder('windows-1252').decode(data)}
    $('#text').value=text;if($('#name'))$('#name').value=f.name;
  }catch(err){toast(err.message)}
});
$('#hamburger').innerHTML=icon('menu');
try{document.documentElement.dataset.theme=localStorage.getItem('appearance')||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light')}catch{}
setInterval(async()=>{
  if(loading||!S||page!=='downloads'||tab!=='logs'||document.hidden)return;
  try{
    const live=await api('logs');
    if($('#logEntries')){S.downloads.logs=live.logs;$('#logEntries').innerHTML=logRows(S.downloads)}
  }catch(err){if(!$('#login').hidden)return;toast(err.message)}
},6000);
refresh().catch(e=>{if($('#login').hidden)toast(e.message)});
let statusTick=0;
setInterval(async()=>{
  if(loading||!S||dialog.open||document.hidden)return;
  if(!activeInventory&&++statusTick%3!==0)return;
  try{
    const st=await api('status');
    if(!S)return;
    const finished=activeInventory&&!st.inventory?activeInventory.folder:'';
    inventoryProgress(st.inventory);
    if(st.busy||st.version!==S.version||finished)await refresh();
    if(finished&&S){
      const event=getDl().events.find(e=>e.path===finished);
      if(event)toast(finished+' · '+event.message);
    }
  }catch(e){if($('#login').hidden)toast(e.message)}
},2000);
