// Render the shipped module with a minimal host; this is not Electron.
const fs = require('node:fs');
const path = require('node:path');
const {test} = require('node:test');
const assert = require('node:assert/strict');
const source = path.resolve(__dirname, '../desktop/plugin.js');
function harness() {
  const ui = {}, alerts = [];
  const host = {state:{profile:'default', gatewayProfile:'default', connectionId:'local'},
    notify: message => alerts.push(message), navigate: path => { ui.path = path; }};
  const query = {refetch(){ ui.clicked = true; }};
  const el = (type, props, ...children) => typeof type === 'function' ? type(props) : {type,props,children};
  const last = {current:null};
  const api = {host, el, useRef:()=>last, useEffect:f=>{ f(); }, useValue:x=>x,
    useQuery:options=>{ ui.options=options; return query; },
    useState:x=>[x,()=>{ui.expired=true;}],
    setTimeout:(work,ms)=>{ui.timer={work,ms};return 1;}, clearTimeout:()=>{},
    ROUTES_AREA:'routes', SIDEBAR_NAV_AREA:'rail', PALETTE_AREA:'palette'};
  assert.ok(fs.existsSync(source), 'missing packaged desktop view');
  const code = fs.readFileSync(source,'utf8').replace(/^import .*$/gm,'').replace('export default', 'return');
  const plugin = Function(...Object.keys(api), code)(...Object.values(api));
  assert.equal(plugin.id, 'dotnet-path-guard');
  plugin.register({register:x=>{ui[x.area]=x;}});
  const draw=()=>ui.routes.render();
  return {host,query,ui,draw,alerts,view:()=>JSON.stringify(draw())};
}
function sample() {
  const row = {state:'Healthy', changed:false, present:true, length:7, baseline:7,
    entries:2, tools:0, duplicates:0, added:0, removed:0};
  return {state:'Healthy', mode:'protected', paused:false, checked:Date.now(), rows:[row, {...row}], history:[]};
}
test('discoverable from the rail and command palette; queries only its own local RPC', async()=>{
  const {host,query,ui,draw,view}=harness();
  assert.equal(ui.rail.data.label,'PATH Health');
  assert.equal(ui.rail.data.path,ui.routes.data.path);
  ui.palette.data.run(); assert.equal(ui.path,ui.rail.data.path);
  view(); assert.equal(ui.options.refetchInterval,30000);
  host.request=async (method,params)=>{assert.equal(method,'plugin.dotnet-path-guard.health');
    assert.deepEqual(params,{}); return sample();};
  query.data=await ui.options.queryFn();
  assert.match(view(),/Healthy/);
  function click(node){if(!node || typeof node!=='object')return;
    if(node.type==='button')node.props.onClick();else (node.children||[]).forEach(click);}
  click(draw()); assert.equal(ui.clicked,true);
  host.state.connectionId='other';assert.doesNotMatch(view(),/Healthy/);assert.equal(ui.options.enabled,false);
});
test('errors, stale samples and invalid results never get a green reading',async()=>{
  const {host,ui,query,view}=harness();query.data=sample();query.isError=true;
  assert.doesNotMatch(view(),/Healthy/);query.isError=false;query.data.checked-=65000;
  assert.doesNotMatch(view(),/Healthy/);
  for(const bad of [null,{}, {...sample(),paused:true}, {...sample(),rows:[]},
    {...sample(), rows:[sample().rows[0],{...sample().rows[0],changed:true}]}]){
    host.request=async()=>bad; await assert.rejects(ui.options.queryFn());
  }
});
test('count-based change inspector, pause and history; no repeated toast for same warning',()=>{
  const {query,view,alerts}=harness();const data=query.data=sample();
  data.state='Danger';data.paused=true;Object.assign(data.rows[1],{changed:true,state:'Danger',length:11,entries:4,duplicates:2,added:3,removed:1});
  data.history=[{state:'Danger',lengths:[7,11],at:data.checked}];
  const v=view();assert.match(v,/Danger/);assert.match(v,/paused/i);assert.match(v,/3 added/);assert.match(v,/1 removed/);
  view();assert.equal(alerts.length,1);
  query.data={...sample(),mode:'monitor'};assert.match(view(),/Monitor only/);
  query.data={...sample(),state:'Paused',paused:true};assert.match(view(),/Paused/);
});

test('rejects false healthy, missing machine and fake change records',async()=>{
  const {host,ui,view}=harness();view();
  for(const alter of [x=>{x.rows[1].present=false;},x=>{x.rows[1].entries=0;},
    x=>{x.rows[0].tools=999;},x=>{x.history=[{state:['Danger'],at:123,lengths:[]}];}]){
    const x=sample();alter(x);host.request=async()=>x;await assert.rejects(ui.options.queryFn());
  }
});

test('inconsistent values never masquerade as a good sample',async()=>{
  const {host,view,ui}=harness();view();
  for (const patch of [{present:false},{length:0,baseline:0},{entries:18},
    {state:'Danger',duplicates:2},{state:'Changed',changed:false}]) {
    const x=sample(); Object.assign(x.rows[0],patch);
    if(patch.state) x.state=patch.state;
    host.request=async()=>x;
    await assert.rejects(ui.options.queryFn());
  }
});

test('request timeout, fresh deadline and one warning per outage',async()=>{
  const {host,ui,query,view,alerts}=harness();view();
  host.request=()=>new Promise(()=>{});
  const hung=ui.options.queryFn();
  assert.equal(ui.timer?.ms,5000);ui.timer.work();await assert.rejects(hung);
  query.isError=true;view();view();assert.equal(alerts.length,1);
  query.isError=false;query.data=sample();query.data.checked-=49000;
  assert.match(view(),/Healthy/);assert.ok(ui.timer.ms>0 && ui.timer.ms<=11001);
  ui.timer.work();assert.ok(ui.expired);
  query.isError=true;view();assert.equal(alerts.length,2);
});

test('plain language, status symbols and action even when PATH matches again',()=>{
  const {view,query}=harness();query.data=sample();
  assert.match(view(),/✓ Healthy/);assert.match(view(),/No changes observed/);
  query.data.paused=true;query.data.state='Paused';
  assert.match(view(),/outside the agent/);
  assert.match(view(),/sharing this plugin instance/);
});

test('single counts use singular labels',()=>{
  const {view,query}=harness();query.data=sample();
  Object.assign(query.data.rows[0],{entries:1,tools:1,length:24,baseline:24});
  Object.assign(query.data.rows[1],{state:'Danger',duplicates:1});
  query.data.state='Danger';
  const v=view();assert.match(v,/1 entry ·/);assert.match(v,/1 \.NET tools path"/);
  assert.match(v,/1 duplicate"/);assert.doesNotMatch(v,/1 duplicates/);
});

test('a new pause deserves a notice even during an existing warning; date older events',()=>{
  const {query,view,alerts}=harness();const x=query.data=sample();
  Object.assign(x.rows[1],{state:'Danger',duplicates:1});x.state='Danger';
  view();view();assert.equal(alerts.length,1);
  Object.assign(x.rows[0],{changed:true,state:'Changed'});x.paused=true;
  const earlier=Date.now()-2*86400000;
  x.history=[{state:'Danger',at:earlier,lengths:[7,7]}];
  const shown=view();view();assert.equal(alerts.length,2);
  assert.match(alerts[1].message,/calls are paused/);
  assert.ok(shown.includes(new Date(earlier).toLocaleDateString()));
});
