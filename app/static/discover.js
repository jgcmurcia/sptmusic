'use strict';

const Catalog=(()=>{
  let revision=null, selected=new Set();
  const matches=r=>has([r.name,r.folder,r.url].join(' '));
  function render(){
    const c=S.catalog;
    if(revision!==c.rev){selected.clear();revision=c.rev}
    const rows=c.rows.filter(matches);
    const top=notice('Quitar una playlist del catálogo conserva sus carpetas, sus listas M3U y la música. Puedes deshacer los cambios en Historial.');
    if(c.error)return top+notice(c.error,'alert');
    if(!c.rows.length)return top+empty('El catálogo está vacío','Importa playlists.txt o añade tu primera playlist.','catalog',btn('config','Importar catálogo','plus'));
    const full=rows.length&&rows.every(r=>selected.has(r.name));
    return top+`<section class="panel cat-rows">${search({},false,'Buscar por lista o carpeta…')}
      <div class="spread cat-tools"><label class="mass"><input type="checkbox" id="allCats" ${full?'checked':''} ${rows.length?'':'disabled'}>Marcar ${q?'resultados':'todas'} (${n(rows.length)})</label>
      ${selected.size?btn('dropCat','Quitar selección ('+n(selected.size)+')','trash','','outline small remove'):''}</div>
      ${groupPages(rows,r=>`<div class="spread phone"><label class="row grow"><input type="checkbox" class="cat-pick" value="${esc(r.name)}" ${selected.has(r.name)?'checked':''}><span class="grow wrap"><b>${esc(r.name)}</b> ${r.duplicate?chip('URL repetida','yellow'):''}<small>${esc(r.folder)} · ${esc(r.url.split('?')[0])}</small></span></label>
        <div class="row cat-actions">${S.folders.includes(r.folder)?btn('inventory','Inventario','lists',r.folder,'outline small'):chip('Carpeta ausente')}${btn('editCat','Editar','edit',r.name,'outline small')}${btn('dropCat','Quitar','trash',r.name,'link small remove')}</div></div>`)}</section>`;
  }
  function pick(el){
    const choices=el.id==='allCats'?S.catalog.rows.filter(matches).map(r=>r.name):[el.value];
    choices.forEach(name=>el.checked?selected.add(name):selected.delete(name));
    renderBody();
  }
  function edit(name){
    const r=S.catalog.rows.find(row=>row.name===name);
    modal(r?'Editar playlist':'Añadir playlist',`<div class="stack"><label>Nombre<input id="catName" value="${esc(r?.name)}"></label><label>URL de Spotify<input id="catUrl" placeholder="https://open.spotify.com/playlist/…" value="${esc(r?.url)}"></label><label>Carpeta opcional<input id="catFolder" placeholder="Se usará el nombre" value="${esc(r?.folder)}"></label><p>La carpeta es una referencia. Editarla no mueve archivos.</p></div>`,
      closeBtn()+btn('planCat','Revisar cambios','check',name,'primary'));
  }
  async function planChange(action,old){
    const c=S.catalog,remove=action==='dropCat',targets=old?new Set([old]):selected;
    const lines=c.text.split('\n');
    const locate=line=>line.trim()&&!line.trimStart().startsWith('#')?line.split('|')[0]:'';
    let text;
    if(remove){
      if(!targets.size)throw Error('Selecciona al menos una playlist.');
      text=lines.filter(line=>!targets.has(locate(line))).join('\n');
    }else{
      const fields=['#catName','#catUrl','#catFolder'].map(k=>$(k).value.trim());
      if(!fields[0]||fields[0].startsWith('#')||fields.some(x=>/[|\r\n]/.test(x)))throw Error('Revisa el nombre, la URL y la carpeta.');
      const [name,url,folder]=fields;
      const clean=url.split(/[?#]/)[0].replace(/\/$/,'').replace(/\.com\/intl-[a-z]{2}\//i,'.com/');
      if(!/^https:\/\/open\.spotify\.com\/playlist\/[A-Za-z0-9]+$/.test(clean))throw Error('Introduce un enlace de playlist de Spotify.');
      const row=[name,clean,folder||name].join('|');
      text=old?lines.map(l=>locate(l)===old?row:l).join('\n'):c.text+(c.text&&!c.text.endsWith('\n')?'\n':'')+row+'\n';
    }
    await plan({mode:'catalog',path:'@catalog',rev:c.rev,text});
  }
  return {render,edit,pick,planChange};
})();

const Discover=(()=>{
  let data=null,asked=false,query='',error='',seq=0,timer,approval=null;
  const handles=a=>['artist','readTags','startTags','artistLoad','artistMix','askArtist','sendArtist','showMcp','revokeMcp'].includes(a);
  function reset(all=false){
    seq++;clearTimeout(timer);approval=null;asked=false;data=null;error='';
    if(all)query='';
  }
  async function load(name='',options={}){
    const id=++seq;
    asked=true;
    try{
      const reply=await api('discover',{query,name,...options});
      if(id!==seq||!S)return;
      data=reply;error='';
    }catch(e){if(id!==seq)return;error=e.message;data=null}
    if(page==='discover'&&S){
      const active=document.activeElement?.id==='artistQuery';
      const pos=active?$('#artistQuery').selectionStart:null;
      renderBody();
      if(active){$('#artistQuery').focus({preventScroll:true});$('#artistQuery').setSelectionRange(pos,pos)}
    }
  }
  function searchArtist(s){
    query=s;seq++;clearTimeout(timer);
    timer=setTimeout(()=>load(),240);
  }
  function source(kind,title,sub){
    const ai=kind==='ai', response=data[kind];
    const label=ai?(data.model?'Sugerir artistas':'Configurar'):'Consultar';
    let rows='';
    if(response){
      rows=response.items.map(r=>ai?`<div class="group"><b>${esc(r.name)}</b><p>${esc(r.why)}</p></div>`:
        `<div class="group"><a href="${esc(r.url)}" target="_blank" rel="noreferrer noopener">${esc(r.title)} ↗</a><p>${esc(r.date)} · ${esc(r.kind)}</p></div>`).join('');
      if(!rows)rows=notice(ai?'Sin sugerencias nuevas para este perfil.':'Sin lanzamientos con fecha completa para este nombre.');
    }
    return `<section class="panel source-card"><div class="title"><h2>${title}</h2>${response?chip('Guardado · '+fmt(response.at),'blue'):btn('askArtist',label,'',kind,'outline small')}</div><p>${esc(sub)}</p>${rows}</section>`;
  }
  function render(){
    if(!asked)load();
    const search=`<div class="tools artist-tools"><label class="search">${icon('search')}<input type="search" id="artistQuery" maxlength="90" value="${esc(query)}" placeholder="Buscar artista…" aria-label="Buscar artista"></label>${btn('artistLoad','Actualizar','scan','','outline small')}</div>`;
    if(error)return search+notice(error,'alert');
    if(!data)return search+notice('Organizando tu música…');
    if(!data.focus)return search+empty(data.total?'Sin coincidencias':'Aún no se reconocen artistas',data.total?'Prueba otro nombre.':'Se usa el formato «Título - Artista». Pulsa Leer etiquetas para buscar artistas y compositores dentro de los archivos.','disc');
    const f=data.focus;
    const activeFirst=[f,...data.artists.filter(a=>a.name!==f.name)];
    const choices=activeFirst.map(a=>`<button class="artist-chip" aria-pressed="${f.name===a.name}" ${act('artist',a.name)}>${esc(a.name)} <span>${n(a.count)}</span></button>`).join('');
    const cause=r=>r.joint?n(r.joint)+' en colaboración':n(r.shared)+' coincidencias en listas o carpetas';
    const similar=data.related.map(r=>`<button class="artist-peer" ${act('artist',r.name)}>${cover(r.name)}<span class="grow"><b>${esc(r.name)}</b><small>${cause(r)}</small></span>${icon('next')}</button>`).join('');
    return `<section class="panel discover-top">${search}<div class="artist-strip">${choices}</div><small>${n(data.artists.length)} de ${n(data.matches)} artistas · ${n(data.identified)} archivos identificados · ${n(data.tagged)} por etiqueta</small></section>
      <section class="artist-hero"><div class="artist-led">${icon('waves')} EN TU BIBLIOTECA</div><h2>${esc(f.name)}</h2><p>${n(f.count)} ${f.count===1?'pista única':'pistas únicas'}</p><div class="artist-buttons">${btn('artistMix','Crear M3U · '+data.songs.length,'plus','','mix-button')}${btn('askArtist','Resumen MCP','waves','share','mix-alt')}</div><div class="artist-art">${waves}</div></section>
      <div class="artist-layout"><section class="panel"><div class="title"><h2>Relacionados</h2>${chip('Local','green')}</div>${similar||notice('Este artista no comparte listas ni carpetas con otros artistas.')}</section>
      <section class="panel"><div class="title"><h2>Tu selección</h2>${chip('Hasta 20 pistas')}</div><div class="artist-songs">${data.songs.map((t,i)=>`<div class="group row"><small>${i+1}</small>${cover(t)}<b>${esc(t)}</b></div>`).join('')}</div></section></div>
      <div class="artist-layout">${source('news','Novedades','MusicBrainz · Últimos 90 días. Puede haber artistas con el mismo nombre.') }${source('ai','Para ti','OpenRouter · Ideas de artistas afines. Las sugerencias de IA pueden contener errores.')}</div>`;
  }
  function mcp(){
    modal('Conectar MCP',`<div class="stack"><p>Conecta un cliente MCP local por entrada y salida estándar. Solo podrá consultar el último resumen autorizado durante 24 horas. El cliente podría enviarlo al modelo que uses.</p>
    <pre>${esc(JSON.stringify({mcpServers:{sptmusic:{command:'docker',args:['exec','-i','sptmusic','python','-I','/app/music_mcp.py']}}},null,2))}</pre>
    <p>Ejecuta el cliente en el servidor con acceso a Docker. No publiques el socket de Docker.</p>${notice(data?.shared?'Hay un resumen guardado. Puedes retirarlo en cualquier momento.':'Selecciona un artista y pulsa Resumen MCP para autorizar el acceso.')}</div>`,
    closeBtn()+(data?.shared?btn('revokeMcp','Retirar resumen','trash','','outline remove'):''));
  }
  const context=kind=>kind==='news'?[data.focus.name]:data.context;
  function ask(kind){
    // Una búsqueda que aún esté en curso nunca debe sustituir los nombres de la confirmación.
    clearTimeout(timer);seq++;approval=null;
    if(!data?.focus)return;
    if(kind==='ai'&&!data.model){
      modal('Configurar OpenRouter',`<div class="stack"><p>Ejecuta este comando en el servidor e introduce la clave cuando se te pida. Al terminar pulsa Actualizar.</p><pre>docker exec -it sptmusic python /app/openrouter_config.py</pre>${notice('Utiliza una clave con tope de gasto. Máximo 6 consultas por periodo de 24 horas. El modelo elegido debe admitir salidas estructuradas.')}</div>`);
      return;
    }
    const titles={share:'Compartir resumen con MCP',news:'Consultar MusicBrainz',ai:'Consultar OpenRouter'};
    const desc={news:'MusicBrainz recibirá solo el nombre del artista y el intervalo de fechas.',ai:'OpenRouter y el proveedor del modelo recibirán estos nombres. La consulta puede consumir saldo. Modelo '+data.model,
      share:'Sustituye el resumen local durante 24 horas. Incluye estos nombres y los resultados de novedades e IA que ya ves para el artista. No concede escritura.'};
    approval={name:data.focus.name,query,action:kind,context:[...context(kind)],model:data.model,confirm:true};
    modal(titles[kind],`<div class="stack"><p>${esc(desc[kind])}</p><div class="artist-strip">${context(kind).map(a=>chip(a,'blue')).join('')}</div>${notice('Se excluyen archivos, rutas, claves y listas privadas.')}</div>`,
      closeBtn()+btn('sendArtist',kind==='share'?'Autorizar resumen':'Confirmar consulta','check',kind,'primary'));
  }
  async function action(a,v,target){
    if(a==='readTags')return modal('Leer etiquetas de artista',notice('Se leerán localmente las etiquetas de artista y compositor de cada archivo pendiente, de uno en uno. El primer análisis puede tardar y aplazar trabajos programados. Puedes detenerlo y continuar después.'),closeBtn()+btn('startTags','Iniciar lectura','scan','','primary'));
    if(a==='startTags'){dialog.close();await api('readTags',{confirm:true});return refresh()}
    if(a==='showMcp')return mcp();
    if(a==='revokeMcp'){await api('discover',{action:'unshare',confirm:true});dialog.close();return load(data?.focus?.name)}
    if(a==='artistLoad'){clearTimeout(timer);return load()}
    if(a==='artist'){clearTimeout(timer);query='';return load(v)}
    if(a==='artistMix'){
      const name=data.focus.name.replace(/[\\/:*?"<>|]/g,'-');
      textEditor('',data.mix,'create','');$('#name').value='Selección - '+name+'.m3u8';return;
    }
    if(a==='askArtist')return ask(v);
    if(a==='sendArtist'){
      if(!approval||approval.action!==v)throw Error('Abre de nuevo la vista previa.');
      const id=++seq;
      target.disabled=true;target.textContent='Procesando…';
      try{
        const reply=await api('discover',approval);
        if(id!==seq||!S)return;
        data=reply;approval=null;
        if(target.isConnected)dialog.close();
        if(page==='discover')renderBody();
        if(v==='share')toast('Resumen disponible para MCP durante 24 horas.');
        else if(page==='discover')document.querySelectorAll('.source-card')[v==='news'?0:1]?.scrollIntoView({block:'center'});
      }finally{target.disabled=false;target.textContent='Reintentar'}
    }
  }
  return {render,handles,action,reset,search:searchArtist};
})();
