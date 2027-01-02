'use strict';
// El servidor valida de nuevo los grupos y las rutas al confirmar la vista previa.
const Review=(()=>{
  let model=null, receipt=null, sending=false;
  const active=()=>page==='copy'&&tab==='review';
  const proof={repeat:'Ruta repetida',sound:'Huellas similares',exact:'Copia exacta',name:'Mismo nombre',different:'Versiones distintas',unknown:'Audio sin verificar'};
  const available=r=>r.manual||(!['different','unknown'].includes(r.proof)&&(!model.disk||r.proof!=='name'));
  const modifies=r=>model.disk||r.proof==='repeat'||r.items.some((x,i)=>x.refs>0&&i!==r.keep||x.count>1);
  const ok=r=>!r.manual&&available(r)&&modifies(r);
  const canReview=r=>r.keep>=0&&available(r)&&modifies(r);
  const searchRows=()=>model.rows.filter(r=>has(r.items.map(i=>i.path).join(' ')));
  const selected=()=>model.rows.filter(r=>r.selected&&ok(r));
  const statsFile=(x)=>{
    const t=Math.round(x.seconds);
    const parts=[x.seconds?Math.floor(t/60)+':'+String(t%60).padStart(2,'0'):'Duración desconocida'];
    if(x.bits)parts.push(n(x.bits)+' bits');
    if(x.hz)parts.push(n(x.hz/1000)+' kHz');
    if(x.rate)parts.push(n(x.rate)+' kbps');
    return parts.join(' · ');
  };
  function tile(r,x,i){
    const keep=available(r)&&r.keep===i;
    const label=keep?'Conservar':'Elegir esta copia';
    return `<button class="version-tile ${keep?'kept':''}" ${act('keepVersion',r.id+'-'+i)} aria-pressed="${keep}" aria-label="${label} · ${esc(file(x.path))}" ${available(r)?'':'disabled'}>
      <span class="version-id">${cover(x.path)}<span class="grow"><b>${esc((x.codec||x.path.split('.').pop()).toUpperCase())}</b><small>${size(x.size)}${x.count>1?' · '+n(x.count)+' entradas':''}</small></span>${!i&&!r.manual&&available(r)?chip('Sugerida','green'):''}</span>
      <span class="version-file">${esc(file(x.path))}</span><small>${statsFile(x)}${model.scope.list&&!x.count?' · En disco, fuera de la lista':''}</small>
      <span class="version-radio">${keep?icon('check'):'<i></i>'}${available(r)?label:'Revisar audio'}</span>
    </button>`;
  }
  function card(r){
    const enabled=ok(r);
    let hint=model.disk?'Las demás copias irán a la papelera.':'Se actualizarán las M3U y se conservará el audio.';
    if(r.proof==='repeat')hint='Se conservará la primera aparición.';
    if(!available(r))hint=model.disk&&r.proof==='name'?'Analiza las huellas o verifica los archivos antes de moverlos.':'Grupo excluido de la limpieza.';
    else if(!modifies(r))hint=r.items.some(i=>i.refs)?'Las listas ya usan la copia elegida.':'Ninguna lista hace referencia a estas copias.';
    else if(r.manual)hint='Duraciones distintas. Elige la copia a conservar y revisa solo este grupo.';
    if(r.inverted)hint='Artista y título en orden inverso. '+hint;
    return `<article data-group="${r.id}" class="panel review-card ${r.selected?'picked':''}">
      <div class="review-heading"><label><input type="checkbox" class="pick-group" data-groupid="${r.id}" ${r.selected?'checked':''} ${enabled?'':'disabled'}><span><b>${esc(r.title)}</b><small>${esc(dir(r.items[0].path))}</small></span></label>
      ${chip(r.manual?'Solo individual':r.inverted&&r.proof==='name'?'Orden inverso':proof[r.proof],!enabled?'yellow':r.proof==='name'?'gray':'blue')}</div>
      <div class="versions">${r.items.map((x,i)=>tile(r,x,i)).join('')}</div>
      <div class="review-bottom"><small>${hint}</small>${canReview(r)?btn('reviewOne','Revisar grupo','next',r.id,'link small'):''}</div>
    </article>`;
  }
  function tools(){
    const all=searchRows(), visible=all.filter(ok);
    const count=visible.filter(x=>x.selected).length, total=selected().length;
    const rest=all.length-visible.length;
    return `<label class="mass"><input type="checkbox" id="pickAll" ${visible.length&&count===visible.length?'checked':''} ${visible.length?'':'disabled'}>Marcar ${q?'resultados':'todos'} (${n(visible.length)})</label>${rest?`<small>${n(rest)} fuera del lote</small>`:''}
      <div class="row">${total?btn('clearReview','Desmarcar','','','link small'):''}<button class="primary" ${act('reviewBatch')} ${total?'':'disabled'}>Revisar (${n(total)})</button></div>`;
  }
  function toolbar(){
    const bar=$('#reviewTools');
    if(!bar)return;
    bar.innerHTML=tools();
    markPartial();
  }
  function markPartial(){
    const el=$('#pickAll');
    if(el&&!el.checked)el.indeterminate=searchRows().some(r=>r.selected&&ok(r));
  }
  function render(){
    if(!model)return '';
    const m=model,scope=m.scope;
    const dropdown=`<select id="qualityScope" aria-label="Lista o carpeta"><option value="">Todas las carpetas</option>
      <optgroup label="Por lista">${S.docs.filter(d=>!d.custom).map(d=>`<option value="l${esc(d.path)}" ${scope.list===d.path?'selected':''}>${esc(d.path)}</option>`).join('')}</optgroup>
      <optgroup label="Por carpeta">${S.folders.map(f=>`<option value="f${esc(f)}" ${scope.folder===f?'selected':''}>${esc(f==='.'?'Raíz':f)}</option>`).join('')}</optgroup></select>`;
    const top=`<section class="panel review-config"><div class="review-line"><div><h2>Comparar versiones</h2><p>Elige una copia por grupo. Se sugieren formatos sin pérdida y después el mayor bitrate.</p></div>${btn('trashHistory','Papelera e historial','time','','outline small')}</div>
      <div class="review-line">${dropdown}<div class="review-mode"><button ${act('reviewMode','lists')} aria-pressed="${!m.disk}">Solo listas</button><button ${act('reviewMode','disk')} aria-pressed="${m.disk}">Listas y disco</button></div></div></section>`;
    if(m.error)return top+notice(m.error,'alert')+btn('reloadReview','Reintentar','scan');
    if(m.busy)return top+`<div class="review-progress">${icon('scan','spin')} Leyendo los formatos y la duración… ${m.total?n(m.rows.length)+' / '+n(m.total):''}</div>`;
    if(!m.rows.length)return top+empty('Sin grupos para revisar','Se comparan títulos y artistas en ambos órdenes dentro de una carpeta. Elige otra lista o carpeta.','check');
    const info=m.disk?'Se actualizarán las M3U afectadas. Las copias verificadas pueden ir a la papelera. Las duraciones distintas requieren una decisión individual.':scope.list?'Solo cambiará esta lista. Se propone el FLAC de la misma carpeta aunque la lista solo incluya el MP3.':'Se sustituirán las rutas por la copia elegida, aunque solo aparezca el MP3. Los archivos de audio se conservan.';
    return top+notice(info,m.disk?'alert':'')+`<div class="review-search">${search({},false,'Filtrar por título, carpeta o formato…')}</div>
      <div id="reviewTools">${tools()}</div><div class="review-cards">${paged(searchRows(),arr=>arr.map(card).join(''))}</div>`;
  }
  async function open(scope={},preserve=null){
    if(dialog.open)dialog.close();
    const m=model={scope,rows:[],busy:true,disk:preserve?.disk||false,error:'',total:0,rev:''};
    go('copy','review');
    const prior=new Map(preserve?.rows.map(r=>[r.id,r])||[]);
    try{
      do{
        const data=await api('compare',{scope,offset:m.rows.length});
        if(model!==m||!active())return;
        if(m.rows.length&&(data.total!==m.total||data.rev!==m.rev))throw Error('La selección ha cambiado. Repite el análisis.');
        m.total=data.total;m.rev=data.rev;
        for(const row of data.rows){
          const old=prior.get(row.id);
          const choice=old?.items[old.keep]?.path;
          row.keep=row.manual?-1:Math.max(0,row.items.findIndex(x=>x.path===choice));
          row.selected=!!old?.selected&&ok(row);
          m.rows.push(row);
        }
        if(!data.rows.length)break;
        const loading=$('.review-progress');
        if(loading)loading.textContent='Comparando versiones · '+n(m.rows.length)+' / '+n(m.total);
      }while(m.rows.length<m.total);
    }catch(error){m.error=error.message}
    m.busy=false;
    if(active()&&m===model){renderBody();markPartial()}
  }
  function mode(value){
    if(model.disk===(value==='disk'))return;
    model.disk=value==='disk';
    for(const row of model.rows){row.selected=false;if(row.manual)row.keep=-1}
    renderBody();markPartial();
  }
  function choose(value){
    const [id,i]=value.split('-'), row=model.rows.find(r=>r.id===id);
    if(!row||!available(row)||!row.items[Number(i)])return;
    row.keep=Number(i);
    if(!ok(row))row.selected=false;
    toolbar();
    const node=$('[data-group="'+id+'"]');
    node.outerHTML=card(row);
    $('[data-act=keepVersion][data-val="'+value+'"]').focus({preventScroll:true});
  }
  function pick(el){
    if(el.id==='pickAll'){
      for(const row of searchRows())if(ok(row))row.selected=el.checked;
      document.querySelectorAll('.pick-group:enabled').forEach(box=>{
        box.checked=el.checked;box.closest('article').classList.toggle('picked',el.checked);
      });
      toolbar();
    }else if(el.classList.contains('pick-group')){
      const row=model.rows.find(r=>r.id===el.dataset.groupid);
      row.selected=el.checked&&ok(row);
      el.closest('article').classList.toggle('picked',row.selected);
      toolbar();
    }
  }
  async function preview(id){
    const m=model,rows=id?m.rows.filter(r=>r.id===id&&canReview(r)):selected();
    if(!rows.length)return;
    const body={scope:m.scope,rev:m.rev,disk:m.disk,selected:Object.fromEntries(rows.map(r=>[r.id,r.items[r.keep].path]))};
    if(id&&rows[0].manual)body.manual=id;
    const result=await api('qualityPreview',body);
    if(m!==model||!active()||body.disk!==m.disk||rows.some(r=>r.items[r.keep]?.path!==body.selected[r.id]))return;
    const disk=result.files.length>0;
    const note=result.skipped.length?notice('Listas omitidas por errores de lectura o formato especial · '+result.skipped.join(' · '),'alert'):'';
    if(!disk&&!result.lists.length){
      receipt=null;
      modal('Sin cambios en las listas',notice('Las listas ya usan la copia elegida o no incluyen estos archivos. La opción Listas y disco permite revisar las copias físicas.')+note);
      return;
    }
    receipt={body:{...body,sign:result.sign},model:m};
    const lists=result.lists.map(l=>`<div class="group"><b>${esc(l.path)}</b><p>${n(l.removed)} entradas retiradas · ${n(l.updates)} rutas sustituidas</p></div>`).join('');
    const affected=new Set(result.changedFiles);
    const chosen=new Set(result.applied);
    const choices=rows.filter(r=>chosen.has(r.id)).map(r=>`<div class="group"><b>Conservar · ${esc(r.items[r.keep].path)}</b>${r.items.filter((x,i)=>i!==r.keep&&(disk||affected.has(x.path))).map(x=>`<p>${disk?'Papelera':'Retirar de listas'} · ${esc(x.path)}</p>`).join('')}</div>`).join('');
    const total=chosen.size;
    modal('Revisar cambios',`<div class="stack"><b>${n(total)} ${total===1?'grupo':'grupos'} · ${n(result.lists.length)} ${result.lists.length===1?'lista':'listas'} · ${n(result.removed)} entradas menos</b>
      <div class="impact"><div><strong>${n(result.updates)}</strong><small>Rutas sustituidas</small></div><div><strong>${n(result.files.length)}</strong><small>Archivos a papelera</small></div><div><strong>${size(result.size)}</strong><small>Espacio recuperable</small></div></div>
      ${notice(disk?'Los archivos seguirán ocupando espacio hasta que los retires definitivamente. Se guardará una copia de las listas.':'Solo se guardarán las listas con cambios. No se moverá ningún archivo de audio.',disk?'alert':'')}
      ${note}${total<rows.length?notice(n(rows.length-total)+' grupos sin cambios se quedan fuera del lote.'):''}
      ${rows.some(r=>r.proof==='name')?notice('Hay coincidencias por nombre y duración sin verificar por huella. Revisa las versiones.','alert'):''}
      ${body.manual?notice('Las duraciones difieren en más de 3 segundos. Pueden ser grabaciones distintas. Revisa tu elección antes de continuar.','alert'):''}
      <section class="panel">${choices}</section>${lists?'<h3>Listas afectadas</h3><section class="panel">'+lists+'</section>':''}
      ${body.manual?'<label class="mass"><input class="ack-review" id="ackDifferent" type="checkbox">He revisado las duraciones y quiero conservar la versión seleccionada.</label>':''}
      ${disk?'<label class="mass"><input class="ack-review" id="ackTrash" type="checkbox">Confirmo el traslado de los archivos indicados</label>':''}</div>`,
      btn('close','Volver')+btn('commitReview',disk?'Mover a la papelera':'Guardar listas','check','','primary'));
    if(disk||body.manual)$('[data-act=commitReview]').disabled=true;
  }
  function history(){
    const batches=S.batches||[];
    modal('Papelera e historial',`<div class="stack">${notice('Puedes deshacer un lote completo si nadie ha cambiado los destinos. Se restauran las listas y el audio. La papelera no se vacía sola.')}
      <section class="panel">${batches.length?groups(batches,b=>`<div class="spread phone"><div class="grow wrap"><b>${fmt(b.at)} · ${n(b.groups)} ${b.groups===1?'grupo':'grupos'}</b><p>${esc(b.example)}</p><p>${n(b.lists)} listas · ${n(b.files)} archivos · ${size(b.size)}</p></div>${b.state==='restored'?chip('Restaurado','green'):btn('undoReview',b.state==='saved'?'Deshacer':'Recuperar','time',b.id,'outline small')}</div>`):empty('Todavía no hay lotes','Aquí aparecerán los cambios de la comparación de versiones.')}</section></div>`);
  }
  function undo(id){
    const batch=S.batches.find(b=>b.id===id);
    receipt={body:{restore:id},model:null};
    modal('Restaurar lote',notice('Se recuperarán las versiones previas de '+n(batch.lists)+' listas y '+n(batch.files)+' archivos de audio.'),btn('trashHistory','Volver')+btn('commitReview','Restaurar lote','time','','primary'));
  }
  async function commit(target){
    if(sending||!receipt||$('#dialog .ack-review:not(:checked)'))return;
    const {body,model:m}=receipt;
    sending=true;target.disabled=true;target.textContent='Guardando…';
    try{
      await api('qualityApply',{...body,confirmTrash:!!$('#ackTrash')?.checked,confirmDifferent:!!$('#ackDifferent')?.checked});
      receipt=null;
      dialog.close();
      if(m)for(const r of m.rows)if(body.selected[r.id])r.selected=false;
      await refresh();
      if(active())await open(model.scope,model);
      toast(body.restore?'Lote restaurado.':'Cambios guardados. Puedes deshacerlos en Papelera e historial.');
    }finally{sending=false;target.disabled=false;target.textContent='Confirmar cambios'}
  }
  function scope(value){
    return open(value.startsWith('l')?{list:value.slice(1)}:value.startsWith('f')?{folder:value.slice(1)}:{});
  }
  function clear(){model.rows.forEach(r=>r.selected=false);renderBody()}
  return {render,open,mode,choose,scope,clear,pick,preview,history,undo,commit,markPartial,
          reload:()=>open(model?.scope||{},model)};
})();
