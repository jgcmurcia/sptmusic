// Pruebas unitarias de las plantillas. No requieren navegador ni red.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const src = fs.readFileSync(path.join(__dirname, '../app/static/app.js'), 'utf8');
const parts = new Map();
const querySelector = key => {
  if (!parts.has(key)) parts.set(key, {innerHTML:'',hidden:false,showModal(){this.open=true}});
  return parts.get(key);
};
const context = vm.createContext({document:{querySelector},console});
const run = code => vm.runInContext(code,context);
run(fs.readFileSync(path.join(__dirname, '../app/static/discover.js'), 'utf8'));
run(src.slice(0,src.indexOf("$('#auth').addEventListener")));
const lib={
  time:1800000000,settings:{root:'/music',hours:12,aliases:[],writable:false},
  docs:[],tracks:[],folders:['.'],warnings:[],repeats:[],missing:[],shared:[],copies:[],
  pending:0,same:[],history:[],size:0,catalog:{text:'',rows:[]}
};
function allScreens(){
  run('S='+JSON.stringify(lib));
  for (const section of ['home','lists','copy','music','time','settings','catalog','broken','downloads']) {
    run("page='"+section+"';tab='';render()");
    assert.ok(querySelector('#body').innerHTML.length>25);
    for(const k of ['#head','#body','#sidebar']){
      assert.doesNotMatch(querySelector(k).innerHTML,/<script>|NaN|undefined/);
    }
  }
  for(const name of ['same','shared','copies','acoustic'])run("page='copy';tab='"+name+"';render()");
  for (const name of ['recent','logs','sync'])run("page='downloads';tab='"+name+"';render()");
  run("inventory();merge();textEditor('test.m3u','abc','manual','0')");
}
allScreens();
const item='Artista/<script>.m3u8';
const missing={path:item,fix:'Pop/a.mp3',raw:'b.mp3',kind:'missing',line:2};
lib.docs.push({path:item,entries:3,missing:1,repeated:1,external:0,modified:lib.time});
lib.missing.push(missing);
lib.repeats.push({...missing,first:1});
lib.tracks.push({path:'Pop/a.mp3',size:20,refs:1});
lib.catalog.rows.push({name:'<script>',folder:'Pop',url:'https://example.invalid/'});
lib.same.push({paths:[item,item],ordered:true,total:4});
lib.shared.push({paths:[item],track:'Pop/a.mp3'});
lib.copies.push({paths:[item],size:5,extra:5,sha:'a',links:0});
lib.acoustic={at:lib.time,total:2,done:2,skipped:0,rows:[{a:item,b:'B.mp3',seconds:120,score:95.1}]};
lib.integrations={gotify:{configured:true,message:'<script>'},navidrome:{configured:true,message:'Conectado',ok:true}};
lib.history.push({mode:'clean',id:'1',time:lib.time,path:item,added:0,removed:1,before:'x'});
allScreens();
run("page='copy';tab='acoustic';render()");
assert.doesNotMatch(querySelector('#body').innerHTML,/<script>|NaN|undefined/);
assert.match(querySelector('#body').innerHTML,/similitud/);
run("connectionGuide('gotify')");
assert.match(querySelector('#dialog').innerHTML,/conectar.sh gotify/);
run("detail={path:S.docs[0].path,entries:S.missing,encoding:'utf-8'};viewDetail()");
assert.match(querySelector('#dialog').innerHTML,/Reparar rutas/);
assert.match(run("marked('a\\nb','a','minus')"),/class="minus"/);
console.log('Plantillas en vacío y con datos, escape HTML, filtros y cuadros de diálogo correctos.');
