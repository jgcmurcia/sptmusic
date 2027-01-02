'use strict';

// El navegador solo devuelve identificadores de filas al confirmar. No decide rutas ni permisos.
const Direct=(()=>{
  let input={},view=null,chosen=new Set(),offset=0,waiting=null;
  const count=40;
  const kinds={track:'Canción',album:'Álbum',playlist:'Playlist'};
  const eligible=r=>r.status==='ready'||r.status==='failed';
  const parse=raw=>/^https:\/\/open\.spotify\.com\/(?:intl-[a-zA-Z]{2}\/)?(track|album|playlist)\/([a-zA-Z0-9]{22})\/?(?:[?#][^\s|]*)?$/.exec(raw.trim());
  function open(again=false){
    if(view)close();
    if(!again)input={url:'',folder:page==='downloads'&&q.endsWith('/')?q.slice(0,-1):''};
    view=null;
    const folders=[...new Set([...S.folders,...getDl().manifests.map(m=>m.folder)])]
      .filter(f=>f&&!f.includes('/')&&!/^[.#$-]/.test(f)&&f!=='@eaDir').sort((a,b)=>a.localeCompare(b,'es'));
    const create=input.folder&&!folders.includes(input.folder);
    modal('Pegar enlace',`<div class="stack direct">
      <label>Enlace de Spotify<input id="directUrl" type="url" autocomplete="off" spellcheck="false" placeholder="Canción, álbum o playlist" value="${esc(input.url)}"></label>
      <small id="directHint" role="status"></small>
      <label>Carpeta de destino<select id="directFolder"><option value="">Elige una carpeta</option>
        <option value="/new" ${create?'selected':''}>＋ Nueva carpeta</option>
        ${folders.map(f=>`<option value="${esc(f)}" ${f===input.folder?'selected':''}>${esc(f)}</option>`).join('')}</select></label>
      <label id="directNewLabel" ${create?'':'hidden'}>Nombre de carpeta<input id="directNew" maxlength="255" value="${create?esc(input.folder):''}" placeholder="Ej. Mis grabaciones"></label>
      <p class="note">Buscaremos la ficha en tus inventarios o consultaremos los metadatos con spotDL. Revisar el enlace no modifica el catálogo, las listas ni el audio.</p>
    </div>`,closeBtn()+btn('directPreview','Revisar enlace','scan','','primary'));
    detect();
    $('#directUrl').focus();
  }
  function detect(){
    const raw=$('#directUrl').value,match=parse(raw);
    $('#directHint').textContent=!raw?'Usa un enlace de open.spotify.com.':match?
      kinds[match[1]]+' · Enlace reconocido':'Usa la URL completa de una canción, álbum o playlist de Spotify.';
    if(!match||$('#directFolder').value)return;
    const [,kind,id]=match,dl=getDl();
    const folders=new Set(dl.manifests.filter(m=>m.url==='https://open.spotify.com/'+kind+'/'+id).map(m=>m.folder));
    if(kind==='track')dl.rows.filter(r=>r.trackId===id).forEach(r=>folders.add(dir(r.key)));
    if(folders.size===1)$('#directFolder').value=[...folders][0];
  }
  async function preview(target){
    const sel=$('#directFolder').value;
    input={url:$('#directUrl').value.trim(),folder:sel==='/new'?$('#directNew').value.trim():sel};
    if(!parse(input.url))throw Error('Revisa el enlace de Spotify.');
    if(!input.folder)throw Error('Elige o escribe el nombre de una carpeta.');
    target.disabled=true;
    const op=waiting={};
    try{
      const data=await api('linkPreview',input);
      op.ref=data.ref;
      if(waiting!==op||!dialog.open){
        await api('linkDiscard',{ref:op.ref}).catch(()=>{});
        return;
      }
      modal('Comprobando la carpeta',`<div class="stack direct"><b class="wrap">${esc(input.folder)}</b>
        <div class="row">${icon('scan','spin')}<span id="directTime" role="status">Comprobando el inventario…</span></div>
        <p>La vista previa se prepara sin descargar audio.</p></div>`,btn('close','Detener','time'));
      while(waiting===op&&dialog.open){
        const result=await api('linkPreview?ref='+encodeURIComponent(op.ref));
        if(waiting!==op||!dialog.open)return;
        if(!result.pending){
          waiting=null;
          inventoryProgress(null);
          view=result;
          chosen=new Set();
          offset=0;
          const ready=view.rows.filter(eligible);
          if(ready.length===1)chosen.add(ready[0].id);
          review();
          return;
        }
        const inv=result.inventory;
        if(inv)$('#directTime').textContent='Consultando · '+elapsedTime(inv.elapsed)+' de '+elapsedTime(inv.limit);
        await new Promise(resolve=>setTimeout(resolve,750));
      }
    }catch(error){
      if(waiting!==op||!dialog.open)return;
      waiting=null;
      if(op.ref)inventoryProgress(null);
      open(true);
      throw error;
    }finally{target.disabled=false}
  }
  function close(){
    const ref=waiting?.ref||view?.ref;
    waiting=null;
    view=null;
    chosen.clear();
    if(ref)api('linkDiscard',{ref}).catch(()=>{});
  }
  function review(){
    const d=view,once=d.rows.find(r=>r.canConfirm);
    const ready=d.rows.filter(eligible);
    const writable=S.settings.writable;
    const rows=[...ready,...d.rows.filter(r=>!eligible(r))];
    const pageRows=rows.slice(offset,offset+count);
    const reason=r=>r.canConfirm?'Confirmación individual':r.source==='local'?'Copia de entrada':r.reason||r.source;
    const note=!writable?notice('La biblioteca está en modo de solo lectura.','alert'):
      once?`<label class="mass"><input type="checkbox" id="directOwn">Confirmo que esta grabación es propia o de dominio público y puedo descargarla una vez.</label>`:
      rows.length>ready.length?notice('Solo se procesan copias locales o pistas propias o de dominio público autorizadas en el servidor. Las demás quedan fuera del lote.'):'';
    const list=rows.length?`<div class="direct-rows">
        ${ready.length>1&&writable?`<div class="spread phone"><small>Máximo ${n(d.limit)} por lote</small>${btn('directAll',chosen.size?'Desmarcar':'Marcar '+n(Math.min(ready.length,d.limit)),'','','link small')}</div>`:''}
        ${pageRows.map(r=>`<label class="direct-item">${eligible(r)&&writable?`<input type="checkbox" class="directPick" value="${esc(r.id)}" ${chosen.has(r.id)?'checked':''}>`:icon('music')}
          <span class="grow wrap"><b>${esc(file(r.key))}</b><small>${esc(reason(r))}</small></span></label>`).join('')}
        ${rows.length>count?`<div class="spread"><small>${n(offset+1)}–${n(offset+pageRows.length)} de ${n(rows.length)}</small><div class="row">
          ${offset?btn('directPage','Anterior','prev',offset-count,'outline small'):''}${offset+count<rows.length?btn('directPage','Siguiente','next',offset+count,'outline small'):''}
        </div></div>`:''}</div>`:
        notice(d.found===d.total?'Todas las pistas están en esta carpeta. No hace falta descargar nada.':'No se han identificado pistas nuevas.');
    modal('Revisar descarga',`<div class="stack direct">
      <div class="row">${cover(d.folder)}<div class="grow wrap"><b>${esc(d.folder)}</b><small>${kinds[d.kind]} · ${d.cached?'Inventario guardado':'Consulta de spotDL'}</small></div></div>
      <div class="direct-counts"><div><b>${n(d.total)}</b>Referencias</div><div><b>${n(d.found)}</b>En disco</div><div><b>${n(ready.length+(once?1:0))}</b>Disponibles</div></div>
      ${d.unknown?notice(n(d.unknown)+' sin identificar. Se omitirán.','alert'):''}${note}${list}
      <small>Los archivos existentes se conservan. Puedes consultar el resultado en Actividad.</small></div>`,
      btn('directBack','Volver','prev','','outline')+(writable&&(once||ready.length)?btn('directApply','Descargar','download','','primary'):closeBtn()));
    update();
    $('#dialog .modalbody').scrollTop=0;
  }
  function update(){
    const button=$('[data-act=directApply]');
    if(!button)return;
    const once=$('#directOwn');
    button.disabled=once?!once.checked:!chosen.size;
    button.textContent=once?'Descargar una vez':'Iniciar ('+n(chosen.size)+')';
    const all=$('[data-act=directAll]');
    if(all)all.textContent=chosen.size?'Desmarcar':'Marcar '+n(Math.min(view.limit,view.rows.filter(eligible).length));
  }
  function change(el){
    if(el.id==='directFolder'){
      $('#directNewLabel').hidden=el.value!=='/new';
      if(el.value==='/new')$('#directNew').focus();
    }else if(el.classList.contains('directPick')){
      if(el.checked&&chosen.size>=view.limit){
        el.checked=false;
        toast('El lote admite hasta '+n(view.limit)+' pistas.');
      }else if(el.checked)chosen.add(el.value);
      else chosen.delete(el.value);
      update();
    }else if(el.id==='directOwn')update();
  }
  async function apply(target){
    const once=$('#directOwn')?.checked;
    const ids=once?[view.rows.find(r=>r.canConfirm).id]:[...chosen];
    if(!ids.length)return;
    target.disabled=true;
    try{
      await api('linkApply',{ref:view.ref,ids,own:!!once,confirm:true});
      view=null;
      dialog.close();
      go('downloads','recent');
      await refresh();
    }finally{target.disabled=false}
  }
  function all(){
    chosen=chosen.size?new Set():new Set(view.rows.filter(eligible).slice(0,view.limit).map(r=>r.id));
    offset=0;review();
  }
  function turn(value){offset=Number(value);review()}
  return {open,detect,preview,change,apply,close,all,turn};
})();
