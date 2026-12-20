import { host, useQuery, useValue, ROUTES_AREA, SIDEBAR_NAV_AREA, PALETTE_AREA } from '@hermes/plugin-sdk';
import { createElement as el, useEffect, useRef, useState } from 'react';

const ID = 'dotnet-path-guard';
const route = '/dotnet-path-guard';
const tone = { Healthy:'success', Changed:'warning', Danger:'danger', Paused:'warning', Unavailable:'text-secondary' };
const symbol = { Healthy:'✓', Changed:'△', Danger:'!', Paused:'Ⅱ', Unavailable:'?' };
const help = {
  Healthy:'Both PATH values match the baseline at load. Existing entries are not verified.',
  Changed:'PATH changed. Review recent installations and edits.',
  Danger:'Potential PATH problem. Review the highlighted counts below.',
  Paused:'PATH matches again. An earlier change or read failure still needs review.',
  Unavailable:'Cannot verify Windows PATH. Check the local connection, plugin and permissions.'
};
const count = n => Number.isSafeInteger(n) && n >= 0;
const time = n => new Date(n).toLocaleTimeString();
function observedAt(n) {
  const day = new Date(n);
  return day.toDateString() === new Date().toDateString() ? time(n) : `${day.toLocaleDateString()} ${time(n)}`;
}
const color = state => `var(--ui-${tone[state]})`;
const muted = {color:'var(--ui-text-secondary)'};
const edge = '1px solid var(--ui-stroke-secondary)';

function validRow(r, i) {
  if (!r || !['Healthy','Changed','Danger'].includes(r.state) ||
      !['length','baseline','entries','duplicates','added','removed','tools'].every(k=>count(r[k])) ||
      typeof r.present !== 'boolean' || typeof r.changed !== 'boolean') return false;
  if ((!r.present && (r.length || r.entries)) || r.entries > r.length ||
      r.tools > r.entries || r.added > r.entries || r.removed > r.baseline ||
      r.duplicates > Math.max(0,r.entries-1)) return false;
  if (!r.changed && (r.added || r.removed || r.length !== r.baseline)) return false;
  const danger = r.duplicates > 0 || r.length-r.baseline >= 256 || (!r.entries && (i===1 || r.present));
  if (r.state === 'Danger') return danger || (r.changed && r.tools > 1);
  return !danger && r.changed === (r.state === 'Changed');
}
function valid(x) {
  if (!x || typeof x.state !== 'string' || !Object.hasOwn(tone,x.state) || !count(x.checked) ||
      x.checked > Date.now()+1000 || Date.now()-x.checked >= 60000 ||
      !['monitor','protected'].includes(x.mode) || typeof x.paused !== 'boolean' ||
      (x.paused && x.mode === 'monitor') || !Array.isArray(x.rows) || !Array.isArray(x.history) ||
      x.history.length>8 || !x.history.every(e=>e && count(e.at) && e.at<=8640000000000000 &&
        typeof e.state === 'string' && Object.hasOwn(tone,e.state) &&
        Array.isArray(e.lengths) && [0,2].includes(e.lengths.length) && e.lengths.every(count))) return false;
  if (x.state === 'Unavailable') return x.rows.length === 0;
  if (x.rows.length !== 2 || !x.rows.every(validRow)) return false;
  const changed = x.rows.some(r=>r.changed);
  if (changed && x.mode === 'protected' && !x.paused) return false;
  const expected = x.rows.some(r=>r.state === 'Danger') ? 'Danger' : changed ? 'Changed' : x.paused ? 'Paused' : 'Healthy';
  return x.state === expected;
}

function pathCard(row, i) {
  const diff = row.length - row.baseline;
  const risk = row.state === 'Danger';
  const signal = risk ? {color:color('Danger'),fontWeight:600} : {};
  const name = i ? 'System PATH' : 'User PATH';
  return el('section',{key:i,'aria-label':name,style:{border:edge,borderRadius:12,padding:16,minWidth:0}},
    el('div',{style:{display:'flex',justifyContent:'space-between',flexWrap:'wrap',gap:6}},
      el('strong',null,name),
      el('span',{style:{color:color(row.state)}},row.state)),
    el('div',{style:{fontSize:26,fontWeight:600,marginTop:10,...(!row.entries && risk ? signal : {})}},
      row.present ? `${row.length} chars` : 'Not set'),
    el('div',{style:diff>=256 ? signal : muted},`At load: ${row.baseline} · ${diff>0?'+':''}${diff} chars`),
    el('div',{style:{marginTop:12}},`${row.entries} ${row.entries===1?'entry':'entries'} · `,
      el('span',{style:row.tools>1 ? signal : {}},`${row.tools} .NET tools path${row.tools===1?'':'s'}`)),
    el('div',null,`${row.added} added · ${row.removed} removed · `,
      el('span',{style:row.duplicates ? signal : {}},`${row.duplicates} duplicate${row.duplicates===1?'':'s'}`)),
    row.changed && !row.added && !row.removed && el('div',{style:muted},'Order, text, type or presence changed.'));
}
function View() {
  const connection = useValue(host.state.connectionId);
  const profile = useValue(host.state.profile);
  const gateway = useValue(host.state.gatewayProfile);
  const local = connection === 'local' && !!profile && profile === gateway;
  const q = useQuery({queryKey:[ID,'health',connection,profile,gateway],enabled:local,
    queryFn:async()=>{
      let timer;
      try {
        const timeout = new Promise((_, reject)=>{
          timer = setTimeout(()=>reject(Error('PATH reading timed out')),5000);
        });
        const x = await Promise.race([host.request(`plugin.${ID}.health`,{}),timeout]);
        if (!valid(x)) throw Error('Invalid PATH reading');
        return x;
      } finally {
        clearTimeout(timer);
      }
    }, retry:false, gcTime:0, staleTime:55000, refetchOnMount:'always',refetchInterval:30000});
  const [, refresh] = useState(0);
  const stamp = q.data?.checked;
  useEffect(()=>{
    if (!local || !count(stamp)) return;
    const remaining = stamp + 60000 - Date.now();
    if (remaining <= 0) return;
    const deadline = setTimeout(()=>refresh(n=>n+1),remaining+1);
    return ()=>clearTimeout(deadline);
  },[local,stamp]);
  const data = local && !q.isError && !q.isPaused && !q.isStale && valid(q.data) ? q.data : null;
  const state = data?.state || 'Unavailable';
  const paused = !!data?.paused;
  const last = useRef(null);
  useEffect(()=>{
    const issue = local && (data || q.isError || q.isPaused || stamp) && state !== 'Healthy' ? `${state}:${paused}` : null;
    if (issue && last.current !== issue) {
      const notice = paused ? ' New terminal and execute_code calls are paused.' : '';
      host.notify({kind:'info',message:`PATH Health: ${state}.${notice} ${help[state]}`});
    }
    last.current = issue;
  },[state,paused,!!data,local,q.isError,q.isPaused,stamp]);
  const checking = q.isFetching && !data;
  return el('main',{style:{height:'100%',overflow:'auto',overflowWrap:'anywhere',boxSizing:'border-box',padding:'clamp(14px,4vw,40px)',lineHeight:1.6,fontVariantNumeric:'tabular-nums'}},
    el('div',{style:{maxWidth:870,margin:'0 auto'}},
      el('div',{style:{display:'flex',gap:12,alignItems:'center',justifyContent:'space-between',flexWrap:'wrap'}},
        el('h1',{style:{fontWeight:650,fontSize:22}},'PATH Health'),
        el('button',{type:'button',onClick:()=>q.refetch(),disabled:!local||q.isFetching,
          style:{padding:'8px 16px',border:edge,borderRadius:8,fontWeight:600,color:'var(--ui-accent)',cursor:local&&!q.isFetching?'pointer':'default'}},q.isFetching?'Checking…':'Check now')),
      el('div',{style:muted},local?'Local gateway · ':'',data ? (data.mode==='monitor'?'Monitor only':'Protected mode') : 'Mode unverified',
        data && data.rows.length>0 ? ` · Checked ${time(data.checked)}` : ''),
      el('section',{role:'status',style:{margin:'20px 0',borderLeft:`3px solid ${color(state)}`,paddingLeft:15}},
        el('strong',{style:{fontSize:18,color:color(state)}},checking?'Checking…':`${symbol[state]} ${state}`),
        el('div',null,!local?'Select a local chat using the gateway profile.':checking?'Reading Windows PATH…':help[state]),
        data?.paused && el('strong',null,'New terminal and execute_code calls are paused across sessions sharing this plugin instance. Review both PATHs outside the agent before reloading.'),
        data?.mode==='monitor' && el('div',null,'No blocking or SDK override in this mode.')),
      el('div',{style:{display:'grid',gap:14,gridTemplateColumns:'repeat(auto-fit,minmax(min(100%,270px),1fr))'}},
        ...(data?.rows || []).map(pathCard)),
      data && el('section',{style:{marginTop:20}},el('strong',null,'Recent changes · since load'),
        data.history.length ? data.history.map((e,i)=>el('div',{key:i,style:{borderBottom:edge,padding:'6px 0'}},
          `${observedAt(e.at)} · ${e.state}`,e.lengths.length?` · User ${e.lengths[0]} / System ${e.lengths[1]} chars`:'')) :
          el('div',{style:muted},'No changes observed since registration.')),
      el('div',{style:{...muted,marginTop:18}},'30s refresh while open · No PATH edits · Reloading resets the baseline and history.')));
}
export default {
  id:ID, name:'.NET PATH Guard', register(ctx) {
    ctx.register({id:'health',area:ROUTES_AREA,data:{path:route},render:()=>el(View,{})});
    ctx.register({id:'nav',area:SIDEBAR_NAV_AREA,data:{path:route,label:'PATH Health',codicon:'shield'}});
    ctx.register({id:'open',area:PALETTE_AREA,data:{label:'Open PATH Health',keywords:['guard','dotnet'],run:()=>host.navigate(route)}});
  }
};
