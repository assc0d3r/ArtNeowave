'use strict';

const $ = id => document.getElementById(id);
const state = { dnaLock:null, system:null, dashboard:null, stocks:[], current:null, currentDetail:null, motion:true, page:'command', metricRows:[], metricLimit:500, dcfSheetIndex:0, renderPageIndex:0, renderPageQuery:'', infographicIndex:0, density:'large', frontendBuild:'4.17-M3-WINDOWS-RESEARCH-IER-INGRESS-3.0.8', uploadedOhlc:{exchange:'NSE',symbol:'',ready:false,uploaded:[],missing:['1H','3H','1D','1W','1M']},market:null,referenceTimer:null,scenarioWaveSelection:null,scenarioWaveDisplay:true,chartTargetsDisplay:true,chartView:{start:null,end:null,hoverIndex:null,dragging:false,dragStartX:0,dragStartStart:null,dragStartEnd:null,suppressClick:false} };

const THEMES = [
  ['reference-replica','Reference Replica','Exact uploaded dark neon dashboard composition','#07101a','rgba(16,28,41,.96)','#00e8e8'],
  ['aurora-terrain','Aurora Terrain','Translucent cyan + lilac 3D intelligence instrument','#07111d','rgba(76,72,117,.72)','#2bd7df'],
  ['glass-intelligence','Glass Intelligence','Liquid glass + semantic NEOWAVE colour','#020407','rgba(8,16,24,.82)','#37e7ff'],
  ['liquid-monochrome','Liquid Monochrome','Bloom-inspired grayscale glass','#050505','rgba(255,255,255,.07)','#f2f2f2'],
  ['neon-terminal','Neon Terminal','AMOLED cyan + magenta instrumentation','#01030a','rgba(4,12,29,.85)','#00f0ff'],
  ['amoled-pro','AMOLED Pro','Near-black institutional terminal','#000000','rgba(10,10,10,.88)','#7fe8ff'],
  ['institutional-blue','Institutional Blue','Navy research terminal','#020816','rgba(7,21,43,.88)','#52b8ff'],
  ['emerald-grid','Emerald Grid','Black + emerald quant surface','#010806','rgba(5,26,19,.86)','#46ffc1'],
  ['amber-quant','Amber Quant','Warm black + amber analytics','#080602','rgba(30,21,6,.86)','#ffc95a'],
  ['crimson-edge','Crimson Edge','Graphite + crimson decision surface','#080204','rgba(31,7,16,.86)','#ff668f'],
  ['purple-quantum','Purple Quantum','Violet + electric research surface','#05020b','rgba(23,8,43,.86)','#b178ff'],
  ['institutional-light','Light Institutional','White/gray analyst research surface','#edf1f4','rgba(255,255,255,.88)','#0464d8']
];

function adminHeaders(){
  const token = sessionStorage.getItem('neowave-admin-token') || '';
  return token ? {'Authorization':`Bearer ${token}`} : {};
}
async function api(path, options={}){
  const headers = {'Accept':'application/json', ...(options.body ? {'Content-Type':'application/json'} : {}), ...adminHeaders(), ...(options.headers||{})};
  const res = await fetch(path,{...options,headers});
  const ct=res.headers.get('content-type')||''; const body=ct.includes('json') ? await res.json() : await res.text();
  if(!res.ok){ const e=new Error(body?.detail || body?.error || `HTTP ${res.status}`); e.status=res.status; e.body=body; throw e; }
  return body;
}
async function apiFile(path,file,options={}){
  const headers={'Accept':'application/json','Content-Type':file.type||'application/octet-stream','X-NEOWAVE-Filename':encodeURIComponent(file.name),...adminHeaders(),...(options.extraHeaders||{})};
  const res=await fetch(path,{method:'POST',headers,body:file});
  const ct=res.headers.get('content-type')||''; const body=ct.includes('json')?await res.json():await res.text();
  if(!res.ok){const e=new Error(body?.validation?.errors?.[0]||body?.detail||body?.error||`HTTP ${res.status}`);e.status=res.status;e.body=body;throw e;}
  return body;
}
function esc(v){ return String(v??'').replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c])); }
function num(v,d=0){ return Number.isFinite(Number(v)) ? Number(v).toFixed(d) : '—'; }
function score(v){ return Number.isFinite(Number(v)) ? Math.round(Number(v)) : null; }
function rupee(v){ return Number.isFinite(Number(v)) ? `₹${Number(v).toLocaleString('en-IN',{maximumFractionDigits:2})}` : '—'; }
function pct(v){ return Number.isFinite(Number(v)) ? `${Number(v)>=0?'+':''}${Number(v).toFixed(2)}%` : '—'; }
function dateTime(v){ if(!v) return '—'; const d=new Date(v); return Number.isNaN(+d)?String(v):d.toLocaleString('en-IN',{dateStyle:'medium',timeStyle:'short'}); }
function shortDate(v){ if(!v) return '—'; const d=new Date(v); return Number.isNaN(+d)?String(v):d.toLocaleDateString('en-IN',{day:'2-digit',month:'short',year:'2-digit'}); }
function toast(msg,type=''){ const t=$('toast'); t.textContent=msg; t.className=`toast ${type}`; t.classList.remove('hidden'); clearTimeout(toast.timer); toast.timer=setTimeout(()=>t.classList.add('hidden'),3600); }
function badgeStatus(v){ const s=String(v||'').toUpperCase(); if(s.includes('FAIL')) return 'fail'; if(s.includes('WARN')) return 'warning'; if(s.includes('DEPENDENCY')||s.includes('SOURCE_NOT_AVAILABLE')||s.includes('SUPPRESSED')||s.includes('NOT_EVALUATED')||s.includes('BLOCKED')) return 'blocked'; return 'pass'; }


function connectorStatusMeta(v, extra={}){
  const raw=String(v||extra.status||'SOURCE_NOT_AVAILABLE').toUpperCase();
  const dim=extra.status_dimensions || {};
  const suppressed=raw==='SUPPRESSED' || extra.display_status==='SUPPRESSED' || dim.suppressed===true;
  const evaluation=String(dim.evaluation_status || extra.status_before_suppression || (suppressed ? 'SOURCE_NOT_AVAILABLE' : raw)).toUpperCase();
  const computation=String(dim.computation_status || extra.computation_status || (evaluation==='COMPUTED_VALID'?'COMPUTED_VALID':'NOT_EVALUATED')).toUpperCase();
  const eligibility=String(dim.eligibility || extra.eligibility || (evaluation==='COMPUTED_VALID'?'ELIGIBLE':'SUPPRESSED')).toUpperCase();
  const display=String(dim.display_status || (suppressed?'SUPPRESSED':(evaluation==='COMPUTED_VALID'?'COMPUTED_VALID':evaluation))).toUpperCase();
  return {evaluation,computation,eligibility,display,suppressed,errors:dim.validation_errors||extra.validation_errors||[]};
}
function connectorBadge(meta){ const cls=meta.display==='COMPUTED_VALID'?'valid':meta.display==='SUPPRESSED'?'suppressed':'blocked'; return `<span class="connector-badge ${cls}">${esc(meta.display)}</span>`; }
function connectorModuleLabel(m){ return String(m||'').replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase()); }
function connectorSummaryCard(label,value,sub,cls=''){ return `<article class="connector-summary-card liquid-glass ${cls}"><span class="micro-label">${esc(label)}</span><strong>${esc(value)}</strong><small>${esc(sub)}</small></article>`; }
async function loadConnectors(){
  const ex=$('connectorExchange')?.value||state.currentDetail?.security?.exchange||'NSE';
  const sym=($('connectorSymbol')?.value||state.current?.symbol||'').trim().toUpperCase();
  if(!sym){ renderConnectors({exchange:ex,symbol:'',validation:{status:'DEPENDENCY_MISSING',outputs:{}},providers:{},registry:{},contract:{}}); return; }
  try{ const data=await api(`/api/intelligence/connectors?exchange=${encodeURIComponent(ex)}&symbol=${encodeURIComponent(sym)}`); renderConnectors(data); }catch(e){ toast(`Connector state: ${e.message}`,'bad'); }
}
function renderConnectors(data){
  const v=data.validation||{}; const outs=v.outputs||{}; const valid=(v.valid_modules||[]).length; const suppressed=(v.suppressed_modules||[]).length;
  setHTML('connectorSummary',[
    connectorSummaryCard('SYMBOL',data.symbol||'—',data.exchange||'—'),
    connectorSummaryCard('VALID MODULES',String(valid),`${suppressed} suppressed`,'good'),
    connectorSummaryCard('DNA LOCK',data.dna_lock?.version || state.dnaLock?.dna_lock_version || 'V4.17-M3','Immutable connector contract',data.dna_lock?.status==='PASS'?'good':'warn'),
    connectorSummaryCard('STRUCTURAL MUTATION','FALSE','Hard firewall preserved','warn')
  ].join('') + `<div class="connector-dna-strip"><b>DNA LOCKED</b><span>IDENTIFY → PROVIDER → RETRIEVE → VALIDATE → STATUS → COVERAGE → SUPPRESS/PROMOTE → PROVENANCE → RUNTIME</span><i>${esc(data.dna_lock?.status || state.dnaLock?.dna_lock_status || 'UNKNOWN')}</i></div>`);
  const modules=['sector_intelligence','financial','research_business','research_management','research_forensic','research_macro','research_catalyst','research_stress','research_valuation'];
  const providers=data.providers||{};
  const registry=data.registry?.providers||{};
  setHTML('connectorModules',modules.map(m=>{
    const o=outs[m]||{}; const meta=connectorStatusMeta(o.status,o); const family=m==='sector_intelligence'?'sector':m==='financial'?'financial':'research';
    const pset=registry[family]||{}; const options=Object.entries(pset).map(([k,s])=>`<option value="${esc(k)}">${esc(k.replaceAll('_',' '))}${s?.secret_env?' · ENV':''}</option>`).join('');
    const errors=(meta.errors||[]).slice(0,4).map(x=>`<li>${esc(x)}</li>`).join('');
    const uploadId=`connectorFile_${m}`;
    return `<article class="connector-card liquid-glass" data-connector-module="${m}"><div class="connector-card-head"><div><span class="micro-label">MODULE</span><h3>${esc(connectorModuleLabel(m))}</h3></div>${connectorBadge(meta)}</div><div class="connector-meta-grid"><div><span>Evaluation</span><b>${esc(meta.evaluation)}</b></div><div><span>Computation</span><b>${esc(meta.computation)}</b></div><div><span>Eligibility</span><b>${esc(meta.eligibility)}</b></div><div><span>Display</span><b>${esc(meta.display)}</b></div></div><div class="connector-field"><label>Provider</label><select class="connector-provider" data-module="${m}">${options||'<option>registry unavailable</option>'}</select><small>${esc(pset[Object.keys(pset)[0]]?.secret_env?`Credential via ${pset[Object.keys(pset)[0]].secret_env} (never stored)`: 'No secret stored by terminal')}</small></div><div class="connector-actions"><input id="${uploadId}" type="file" accept="application/json,.json"/><button class="small-cta connector-upload" data-module="${m}" data-input="${uploadId}">Validate + Store</button></div>${errors?`<div class="connector-errors"><span>VALIDATION ERRORS</span><ul>${errors}</ul></div>`:''}<div class="connector-provenance"><span>PROVENANCE</span><code>${esc(JSON.stringify(o.source_provenance||{},null,2))}</code></div></article>`;
  }).join(''));
  document.querySelectorAll('.connector-upload').forEach(btn=>btn.onclick=async()=>{ const file=$(btn.dataset.input)?.files?.[0]; const module=btn.dataset.module; if(!file){toast('Select a JSON payload first.','bad');return;} try{const payload=JSON.parse(await file.text()); await api(`/api/intelligence/connectors/${encodeURIComponent(data.exchange)}/${encodeURIComponent(data.symbol)}/${encodeURIComponent(module)}`,{method:'POST',body:JSON.stringify(payload)});toast(`${connectorModuleLabel(module)} validated and stored.`,'good');loadConnectors();}catch(e){toast(e.message,'bad');} });
  document.querySelectorAll('.connector-provider').forEach(sel=>{ const family=sel.dataset.module==='sector_intelligence'?'sector':sel.dataset.module==='financial'?'financial':'research'; const key=Object.keys((registry[family]||{}))[0]; if(key)sel.value=key; });
  setHTML('connectorCoverage',modules.map(m=>{const o=outs[m]||{};const meta=connectorStatusMeta(o.status,o); return `<div class="connector-coverage-item"><div><b>${esc(connectorModuleLabel(m))}</b><small>${esc((o.source_provenance||{}).source_name||'No source')}</small></div><div>${connectorBadge(meta)}</div></div>`}).join(''));
}

async function loadIerStatus(){
  const ex=$('ierExchange')?.value||'NSE';
  const sym=($('ierSymbol')?.value||'').trim().toUpperCase().replace(/[^A-Z0-9._-]/g,'');
  if(!sym){ if($('ierStatusBadge'))$('ierStatusBadge').textContent='SYMBOL REQUIRED'; if($('ierStatusGrid'))$('ierStatusGrid').innerHTML='<div class="empty-state">Enter the target NSE/BSE symbol.</div>'; return; }
  try{
    const d=await api(`/api/research/ier/${encodeURIComponent(ex)}/${encodeURIComponent(sym)}/status`);
    const badge=$('ierStatusBadge'); if(badge) badge.textContent=String(d.status||'SOURCE_NOT_AVAILABLE').replaceAll('_',' ');
    const rows=[['Target',`${d.exchange||ex}:${d.symbol||sym}`],['Current',d.current_present?'PRESENT':'NOT AVAILABLE'],['Prior',d.prior_present?'PRESENT':'NONE'],['Lock ID',d.lock_id||'—'],['Prior Lock',d.prior_lock_id||'—'],['Sections',d.memo_section_count||'—'],['Uploaded At',d.uploaded_at||'—'],['SHA-256',d.current_sha256||d.uploaded_source_sha256||'—']];
    if($('ierStatusGrid'))$('ierStatusGrid').innerHTML=rows.map(([k,v])=>`<div class="ier-status-item"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join('');
  }catch(e){ if($('ierStatusBadge'))$('ierStatusBadge').textContent='ERROR'; if($('ierStatusGrid'))$('ierStatusGrid').innerHTML=`<div class="run-error">${esc(e.body?.detail||e.message)}</div>`; }
}
async function uploadIerCanon(){
  const ex=$('ierExchange')?.value||'NSE';
  const sym=($('ierSymbol')?.value||'').trim().toUpperCase().replace(/[^A-Z0-9._-]/g,'');
  const file=$('ierCanonFile')?.files?.[0];
  const out=$('ierUploadResult');
  if(!sym){toast('Enter the target exchange + stock symbol first.','bad');return;}
  if(!file){toast('Select the IER canonical JSON or ZIP first.','bad');return;}
  if(out)out.textContent=`Uploading ${file.name} · ${(file.size/1024/1024).toFixed(2)} MB…\nTarget ${ex}:${sym}\nRunning stock-bound 33-section validation…`;
  try{
    const res=await apiFile(`/api/research/ier/${encodeURIComponent(ex)}/${encodeURIComponent(sym)}/upload`,file);
    if(out)out.textContent=JSON.stringify(res,null,2);
    toast(`IER canon locked for ${ex}:${sym}.`,'good');
    await loadIerStatus();
  }catch(e){ if(out)out.textContent=JSON.stringify(e.body||{error:e.message},null,2); toast(e.body?.error||e.message,'bad'); }
}
function clearIerCanon(){if($('ierCanonFile'))$('ierCanonFile').value='';if($('ierUploadResult'))$('ierUploadResult').textContent='Select a stock and canonical IER JSON/ZIP.';}

function showApp(page='command'){ $('landing').classList.add('hidden'); $('app').classList.remove('hidden'); $('app').setAttribute('aria-hidden','false'); navigate(page); }
function goHome(){ showApp('command'); }
function enforceCommandViewport(){
  const ids=['app'];
  if(state.page!=='command') return;
  for(const id of ids){const el=$(id); if(!el)continue; el.style.setProperty('position','fixed','important'); el.style.setProperty('inset','0','important'); el.style.setProperty('width','100vw','important'); el.style.setProperty('height','100vh','important'); el.style.setProperty('max-width','none','important'); el.style.setProperty('min-width','100vw','important'); el.style.setProperty('margin','0','important'); el.style.setProperty('padding','0','important'); el.style.setProperty('transform','none','important'); el.style.setProperty('overflow','hidden','important');}
  const ws=document.querySelector('.command-visual .workspace'); if(ws){ws.style.setProperty('position','fixed','important');ws.style.setProperty('inset','0','important');ws.style.setProperty('width','100vw','important');ws.style.setProperty('height','100vh','important');ws.style.setProperty('max-width','none','important');ws.style.setProperty('padding','0','important');ws.style.setProperty('margin','0','important');}
  const ps=document.querySelector('.command-visual .page-stack'); if(ps){ps.style.setProperty('position','fixed','important');ps.style.setProperty('inset','0','important');ps.style.setProperty('width','100vw','important');ps.style.setProperty('height','100vh','important');ps.style.setProperty('max-width','none','important');ps.style.setProperty('padding','0','important');}
  const cmd=document.querySelector('.reference-command.active'); if(cmd){cmd.style.setProperty('position','fixed','important');cmd.style.setProperty('inset','0','important');cmd.style.setProperty('width','100vw','important');cmd.style.setProperty('height','100vh','important');cmd.style.setProperty('max-width','none','important');cmd.style.setProperty('min-width','100vw','important');cmd.style.setProperty('z-index','999','important');}
}
function navigate(page){ state.page=page; document.body.classList.toggle('haruna-start',page==='command'); document.body.classList.toggle('command-visual',page==='command'); document.querySelectorAll('.page').forEach(p=>p.classList.toggle('active',p.dataset.page===page)); enforceCommandViewport(); document.querySelectorAll('.nav-item').forEach(n=>n.classList.toggle('active',n.dataset.page===page)); document.querySelectorAll('.ref-nav').forEach(n=>n.classList.toggle('active',n.dataset.pageLink===page)); const names={command:'Command Center',analyze:'Analyze',connectors:'Intelligence Connectors','ier-upload':'IER Canonical Research',library:'Stock Library',stock:state.current?`${state.current.symbol} Research`:'Stock Workspace',radar:'Market Radar',compare:'Compare',performance:'Performance',audit:'Audit',settings:'Settings'}; if($('topbarTitle'))$('topbarTitle').textContent=names[page]||'NEOWAVE'; if(page==='connectors') loadConnectors(); if(page==='ier-upload') loadIerStatus(); if(page==='library') loadLibrary(); if(page==='radar') renderRadar(); if(page==='compare') renderCompare(); if(page==='performance') loadPerformance(); if(page==='audit') loadAudit(); if(page==='command'){renderReferenceDashboard();clearTimeout(state.referenceTimer);state.referenceTimer=setInterval(()=>renderReferenceDashboard(true),30000);}else{clearTimeout(state.referenceTimer);} setTimeout(()=>{ enforceCommandViewport(); if(page==='stock') drawStockChart(); },100); }

function renderThemes(){
  const active=document.body.dataset.theme;
  const html=THEMES.map(([id,name,desc,bg,panel,accent])=>`<button class="theme-card ${id===active?'active':''}" data-theme-id="${id}"><span class="theme-preview" style="--preview-bg:${bg};--preview-panel:${panel};--preview-accent:${accent}"><i></i><i></i></span><h4>${name}</h4><p>${desc}</p></button>`).join('');
  ['themeGrid','settingsThemes'].forEach(id=>{ const el=$(id); if(!el)return; el.innerHTML=html; el.querySelectorAll('[data-theme-id]').forEach(b=>b.onclick=()=>applyTheme(b.dataset.themeId,true)); });
}
async function applyTheme(id,persist=false){ id='haruna-reference'; document.body.dataset.theme=id; localStorage.setItem('neowave-theme',id); renderThemes(); if(persist){ try{await api('/api/preferences',{method:'POST',body:JSON.stringify({user_key:'operator',theme:id,motion:state.motion})});}catch(e){} } setTimeout(()=>{if(state.page==='command')renderReferenceDashboard();drawStockChart();},80); }
function toggleMotion(force){ state.motion=typeof force==='boolean'?force:!state.motion; document.body.classList.toggle('reduce-motion',!state.motion); ['motionToggle','settingsMotion'].forEach(id=>{const el=$(id); if(el)el.classList.toggle('on',state.motion)}); localStorage.setItem('neowave-motion',state.motion?'1':'0'); }

function applyDensity(id='comfortable'){
  const allowed=['compact','comfortable','large']; id=allowed.includes(id)?id:'comfortable';
  state.density=id; document.body.dataset.density=id; localStorage.setItem('neowave-density',id);
  document.querySelectorAll('[data-density]').forEach(b=>b.classList.toggle('active',b.dataset.density===id));
}
async function boot(){
  console.info(`NEOWAVE frontend build ${state.frontendBuild}`);
  const initialTheme='haruna-reference'; localStorage.setItem('neowave-theme',initialTheme); applyTheme(initialTheme);
  const densityMigrated=localStorage.getItem('neowave-legibility-v18')==='1';
  let savedDensity=localStorage.getItem('neowave-density');
  if(!densityMigrated && (!savedDensity || savedDensity==='comfortable')) savedDensity='large';
  localStorage.setItem('neowave-legibility-v18','1');
  applyDensity(savedDensity||'large'); state.motion=localStorage.getItem('neowave-motion')!=='0'; toggleMotion(state.motion); renderThemes();
  let lastError=null;
  for(let attempt=1;attempt<=15;attempt++){
    try{
      const [system,dashboard]=await Promise.all([api('/api/system'),api('/api/dashboard')]);
      state.system=system; state.dashboard=dashboard; state.stocks=dashboard.recent||[]; state.dnaLock=system; if($('dnaLockBadge')) $('dnaLockBadge').innerHTML=`<span class="dna-lock-glyph">⬢</span><b>DNA / GOSPEL GUARDED</b><small>${esc(system.sde_engine||'SDE-1.0')}</small>`; if($('refEngineHash')) $('refEngineHash').textContent=String(system.sde_runtime_sha256||'—').slice(0,20)+'…';
      renderSystemHeader(); renderDashboard();
      if($('sidebarStatus')) $('sidebarStatus').textContent=system.dna_lock_status==='PASS'?'DNA LOCKED':'DNA LOCK DRIFT';
      if($('systemBadge')) $('systemBadge').innerHTML=`<span class="status-dot ${system.dna_lock_status==='FAIL'?'bad':''}"></span> ${system.dna_lock_status==='PASS'?'DNA LOCKED':'DNA DRIFT'}`;
      return;
    } catch(e){
      lastError=e;
      if($('sidebarStatus')) $('sidebarStatus').textContent=`Connecting… (${attempt}/15)`;
      if($('systemBadge')) $('systemBadge').innerHTML='<span class="status-dot"></span> CONNECTING';
      if(attempt<15) await new Promise(r=>setTimeout(r,800));
    }
  }
  if($('sidebarStatus')) $('sidebarStatus').textContent='Server unavailable';
  if($('systemBadge')) $('systemBadge').innerHTML='<span class="status-dot"></span> OFFLINE';
  toast(`NEOWAVE server unavailable. Start server.py; the terminal will retry automatically. ${lastError?.message||''}`,'bad');
}
function setText(id,value){ const el=$(id); if(el) el.textContent=value; return el; }
function setHTML(id,value){ const el=$(id); if(el) el.innerHTML=value; return el; }
function renderSystemHeader(){ const s=state.system||{}; const dnaOk=s.dna_lock_status==='PASS'; setText('sidebarVersion',`NEOWAVE ${s.dna_lock_version||String(s.canonical_contract||'').split('-')[0]||'4.17'}`); setText('sidebarStatus',dnaOk?'DNA LOCKED':`DNA LOCK ${s.dna_lock_status||'UNKNOWN'}`); setHTML('systemBadge',`<span class="status-dot ${dnaOk?'':'bad'}"></span> ${dnaOk?'DNA LOCKED':'DNA DRIFT'}`); setText('kpiContract',(s.canonical_contract||'—').replace('-FULLSTACK-EXECUTABLE','')); const bridge=$('bridgeStatus'); if(bridge){ const local=!!s.local_bridge_available, structural=!!s.structural_engine_configured; if(local&&structural){bridge.textContent='Bundled V4.17 local bridge + CSEA-1.0 canonical structural construction are available. RUN NEOWAVE performs OHLC → SDE → canonical structural construction → CH3–CH12 → SCG/MQG locally; LEVEL LOCK remains fail-closed until certification passes.'; bridge.className='bridge-status ok';} else if(local){bridge.textContent='Bundled V4.17 local bridge is ready, but no canonical structural engine is available. Structural lock remains correctly blocked.'; bridge.className='bridge-status warn';} else {bridge.textContent=s.engine_bridge_configured?'Engine bridge configured.':'Engine bridge is not configured. Import a FULLSTACK evidence ZIP or LOCKED_ANALYSIS V2.2.'; bridge.className=`bridge-status ${s.engine_bridge_configured?'ok':'warn'}`; } } }
function renderDashboard(){ const d=state.dashboard||{}; setText('kpiStocks',d.stocks||0); setText('libraryCount',d.stocks||0); setText('kpiHigh',d.high_confidence||0); setText('kpiDataQuality',Number.isFinite(Number(d.avg_data_quality))?`${Math.round(d.avg_data_quality)}%`:'—'); renderRecent(d.recent||[]); const gates=[['API / DB',100],['Contract',state.system?.canonical_contract?100:0],['Lock Validator',100],['Engine Bridge',state.system?.engine_bridge_configured?100:70]]; const health=Math.round(gates.reduce((a,x)=>a+x[1],0)/gates.length); const gauge=$('systemGauge'); if(gauge) gauge.style.setProperty('--value',health); setText('systemGaugeValue',health); setText('integrityBadge',state.system?.engine_bridge_configured?'READY':'INGEST'); setHTML('systemBars',gates.map(([n,v])=>`<div><span>${n}</span><b style="--p:${v}%"></b><em>${v}</em></div>`).join('')); drawHarunaDashboard(); }
function renderRecent(items){ const el=$('recentList'); if(!el)return; if(!items.length){el.innerHTML='<div class="empty-state">No saved stock locks yet.</div>';return;} el.innerHTML=items.slice(0,6).map(x=>`<div class="recent-item" data-stock="${esc(x.exchange)}:${esc(x.symbol)}"><b>${esc(x.symbol)}</b><span>${esc(x.structural_state||'UNRESOLVED')}</span><small>${shortDate(x.analysis_cutoff)}</small><em>${score(x.confidence)??'—'}</em></div>`).join(''); el.querySelectorAll('[data-stock]').forEach(r=>r.onclick=()=>openStock(...r.dataset.stock.split(':'))); }

async function loadLibrary(){ const q=encodeURIComponent($('librarySearch')?.value||''); const st=encodeURIComponent($('libraryFilter')?.value||''); const sort=encodeURIComponent($('librarySort')?.value||'recent'); try{ const res=await api(`/api/stocks?q=${q}&state=${st}&sort=${sort}`); state.stocks=res.items||[]; $('libraryCount').textContent=state.stocks.length; renderLibrary(); }catch(e){ $('libraryGrid').innerHTML=`<div class="empty-state">${esc(e.message)}</div>`; } }
function renderLibrary(){ const el=$('libraryGrid'); if(!state.stocks.length){el.innerHTML='<div class="empty-state">No saved analyses. Import a V2.2 lock or run the canonical engine.</div>';return;} el.innerHTML=state.stocks.map(x=>`<article class="library-card liquid-glass" data-stock="${esc(x.exchange)}:${esc(x.symbol)}"><div class="library-card-head"><div><span class="micro-label">${esc(x.exchange)}</span><h3>${esc(x.symbol)}</h3></div><button class="star">${x.favourite?'★':'☆'}</button></div><p>${esc(x.company||x.symbol)}</p><div class="library-state"><span>${esc(x.structural_state||'UNRESOLVED')}</span><b>${score(x.confidence)??'—'}</b></div><div class="library-meta"><span>${shortDate(x.analysis_cutoff)}</span><span>${x.delta?.status==='CHANGED'?'Δ changed':'locked'}</span></div><div class="validation">${esc(x.validation_status||'')}</div></article>`).join(''); el.querySelectorAll('[data-stock]').forEach(card=>{card.onclick=e=>{if(e.target.closest('.star'))return;openStock(...card.dataset.stock.split(':'))}; const star=card.querySelector('.star'); star.onclick=async()=>{const [ex,sym]=card.dataset.stock.split(':'); try{const res=await api(`/api/stocks/${ex}/${sym}/favorite`,{method:'POST',body:JSON.stringify({favourite:star.textContent!=='★'})});star.textContent=res.favourite?'★':'☆';}catch(e){toast(e.message,'bad')}}}); }

async function openStock(exchange,symbol){ try{ const detail=await api(`/api/stocks/${encodeURIComponent(exchange)}/${encodeURIComponent(symbol)}`); state.currentDetail=detail; state.current={...detail.security,...detail.latest}; renderStock(detail); navigate('stock'); }catch(e){toast(e.message,'bad');} }
function renderStock(detail){ const s=detail.security,a=detail.latest,raw=a.raw||{},fs=detail.fullstack||{}; $('stockExchange').textContent=s.exchange; $('stockName').textContent=s.company||s.symbol; $('stockSymbol').textContent=s.symbol; $('stockSector').textContent=s.sector||'Sector not recorded'; $('stockTimestamp').textContent=dateTime(a.analysis_cutoff); $('stockPrice').textContent=rupee(a.price); $('stockMove').textContent=pct(a.price_change_pct); $('stockMove').className=Number(a.price_change_pct)<0?'negative':''; $('favoriteBtn').textContent=`${s.favourite?'★':'☆'} Favourite`; const ident=a.structural_identity||raw.structural_identity||{}; $('structuralState').textContent=`${ident.identity||a.structural_state||'AMBIGUOUS'} · ${ident.status||'UNRESOLVED'}`; const conf=score(a.confidence); $('confidenceValue').textContent=conf??'—'; $('stockGauge').style.setProperty('--value',conf??0); $('evidenceScore').textContent=score(a.evidence_score)??'—'; $('qualityScore').textContent=score(a.data_quality_score)??'—'; $('executionScore').textContent=score(a.execution_score)??'—'; $('mtfScore').textContent=score(a.mtf_score)??'—'; $('stockChartTitle').textContent=`${s.symbol} · ${shortDate(a.analysis_cutoff)}`; renderGovernedStructural(a,raw); renderLevels(a.levels||{},raw); renderMTF(raw); renderDecision(a.levels||{},raw); renderEvidence(raw.next_evidence||a.next_evidence||[]); renderRules(raw.rule_ledger||[]); renderResearch(fs,raw); renderDCF(fs,raw); renderMetrics(raw,fs); renderRenderPlan(fs,raw); bindInfographicControls(); renderInfographicStudio(detail,fs,raw); state.chartView={start:null,end:null,hoverIndex:null,dragging:false,dragStartX:0,dragStartStart:null,dragStartEnd:null,suppressClick:false}; state.scenarioWaveSelection=null; renderScenarios(raw.scenario_registry||[],raw); renderChronology(detail.history||[]); renderAudit(a,raw,fs); $('rawLock').textContent=JSON.stringify(raw,null,2); drawStockChart(); }
function renderGovernedStructural(a,raw){ const ident=a.structural_identity||raw.structural_identity||{}, cert=a.certification||raw.governed_structural?.certification||ident.certification||{}, targets=a.governed_targets||raw.governed_targets||raw.governed_structural?.targets||{}, disclosure=a.disclosure||raw.structural_disclosure||raw.governed_structural?.disclosure||{}; const escText=v=>esc(String(v??'—')); $('formationIdentity').textContent=ident.identity||'AMBIGUOUS'; $('formationStatusBadge').textContent=ident.status||'UNRESOLVED'; $('formationEvidenceState').textContent=ident.evidence_state||'PENDING'; $('currentWaveState').textContent=[ident.wave,ident.wave_state].filter(Boolean).join(' · ')||'UNRESOLVED'; $('currentWaveDegree').textContent=ident.degree||'UNRESOLVED'; $('certificationState').textContent=cert.status||'BLOCKED'; $('levelLockState').textContent=a.level_lock_state||raw.governed_structural?.level_lock_state||'BLOCKED'; $('formationSource').textContent=ident.canonical_source||'Canonical structural source not recorded'; const list=targets.targets||[]; $('targetStateBadge').textContent=targets.status||'NOT APPLICABLE'; $('governedTargetList').innerHTML=list.length?list.map(t=>`<div class="governed-target"><div class="governed-target-head"><strong>${escText(t.target_id)}</strong><span class="badge ${String(t.target_state||'').includes('INVALID')?'warning':''}">${escText(t.target_state)}</span></div><small>${escText(t.zone_low)}${t.zone_high!=null&&t.zone_high!==t.zone_low?` → ${escText(t.zone_high)}`:''}</small><small>${escText(t.calculation_basis||'Source-authorized relationship required')}</small><div class="target-provenance">Rule ${escText(t.provenance?.rule_id||t.rule_id)} · Chapter ${escText(t.provenance?.chapter||t.chapter)} · NRVE ${escText(t.provenance?.nrve_status||t.nrve_status)} · provenance ${t.provenance_complete?'COMPLETE':'INCOMPLETE'}</div></div>`).join(''):'<div class="empty-state">No source-authorized developmental target record is available. The terminal will not invent a target from a generic Fibonacci assumption.</div>'; const why=(disclosure.why||[]).filter(x=>x.status&&x.status!=='UNTESTABLE'); const limits=disclosure.limitations||[]; $('structuralDisclosure').innerHTML=`<div class="disclosure-item"><b>Classification</b>${escText(ident.identity)} — ${escText(ident.status)} · evidence ${escText(ident.evidence_state)}</div><div class="disclosure-item"><b>Certification</b>${escText(cert.status)} · Level Lock ${escText(a.level_lock_state||'BLOCKED')} · BLOCKED is not FAILED.</div>${why.map(x=>`<div class="disclosure-item"><b>${escText(x.chapter)} · ${escText(x.status)}</b>${escText([...(x.hard_blockers||[]),...(x.holds||[])].join(' · ')||'Evidence recorded')}</div>`).join('')} ${(ident.alternatives?.alternate||[]).length?`<div class="disclosure-item"><b>Alternate interpretations</b>${ident.alternatives.alternate.map(x=>escText(`${x.pattern_family||x.label||'Alternate'} · ${x.lifecycle||''}`)).join(' · ')}</div>`:''} ${limits.map(x=>`<div class="disclosure-item"><b>Rule</b>${escText(x)}</div>`).join('')}`; }
function renderLevels(l,raw={}){ const locked=String(raw.level_lock_state||raw.governed_structural?.level_lock_state||'').toUpperCase()==='LOCKED'; const defs=[['BUY LOW',l.buy_low,''],['BUY HIGH',l.buy_high,''],['CONFIRM',l.confirmation,'confirm'],['INVALID',l.invalidation,'invalid'],['TARGET 1',l.target_1,'target'],['TARGET 2',l.target_2,'target'],['TARGET 3',l.target_3,'target']]; const hasAny=defs.some(([,v])=>v!=null && v!==''); $('levelsGrid').innerHTML=hasAny?defs.filter(([,v])=>v!=null && v!=='').map(([n,v,c])=>`<div class="level ${c}"><span>${n}</span><strong>${rupee(v)}</strong></div>`).join(''):'<div class="empty-state">No finalized levels. Developmental targets are shown separately above.</div>'; const head=document.getElementById('levelsLockBadge')||document.querySelector('.levels-panel .badge'); if(head)head.textContent=locked?'LOCKED':'BLOCKED'; }
function renderMTF(raw){ const bars=raw.completed_bar_manifest||[]; if(!bars.length){$('mtfTable').innerHTML='<div class="empty-state">No completed-bar manifest in lock.</div>';return;} $('mtfTable').innerHTML=`<div class="mtf-row head compact"><span>TF</span><span>LAST COMPLETED</span><span>DEVELOPING EXCLUDED</span></div>`+bars.map(b=>`<div class="mtf-row compact"><b>${esc(b.timeframe_id||'?')}</b><span>${esc(String(b.last_completed_bar||'—').slice(0,16))}</span><span class="${b.developing_bar_excluded===true?'on':''}">${b.developing_bar_excluded===true?'PASS':'FAIL'}</span></div>`).join(''); }
function renderDecision(l,raw){ const defs=[['BUY LOW',l.buy_low,''],['BUY HIGH',l.buy_high,''],['CONFIRM',l.confirmation,'confirm'],['TARGET 1',l.target_1,'target'],['TARGET 2',l.target_2,'target'],['TARGET 3',l.target_3,'target'],['INVALID',l.invalidation,'invalid']]; $('decisionLadder').innerHTML=defs.filter(x=>x[1]!=null).map(([n,v,c])=>`<div class="decision-step ${c}"><span>${n}</span><b>${rupee(v)}</b></div>`).join('')||'<div class="empty-state">No finalized levels are locked for this state.</div>'; $('decisionStateBadge').textContent=esc(String(raw.level_state_machine?.current_state||raw.governed_structural?.level_lock_state||'BLOCKED')); }
function renderEvidence(items){ const el=$('evidenceList'); if(!items.length){el.innerHTML='<div class="empty-state">No next-required-evidence conditions recorded.</div>';return;} el.innerHTML=items.map(x=>`<div class="evidence"><span class="plus">→</span><div><b>${esc(x.event||x.id||'Evidence')}</b><small> ${esc(x.timeframe||'')} ${esc(x.operator||'')} ${esc(x.threshold??'')}</small></div><small>${esc(x.effect||x.priority||'')}</small></div>`).join(''); }
function renderRules(rules){
  const el=$('ruleLedger');
  const rows=Array.isArray(rules)?rules:[];
  const guard=rows.find(r=>String(r?.rule_id||'').toUpperCase()==='STRUCTURAL_ENGINE_REQUIRED');
  if(guard){
    const evidence=guard.evidence?.reason||guard.evidence?.notes||guard.reason||'Canonical structural engine/provider did not emit a structural state.';
    el.innerHTML=`<div class="rule-gate-block">
      <div class="rule-gate-title">CANONICAL STRUCTURAL ENGINE NOT AVAILABLE</div>
      <div class="rule-gate-copy">The displayed record is a safety guard, not a NEOWAVE rule evaluation.</div>
      <div class="rule-gate-reason">${esc(evidence)}</div>
      <div class="rule-gate-meta"><span>Canonical rules evaluated</span><b>0</b></div>
      <div class="rule-gate-meta"><span>Structural lock</span><b>BLOCKED</b></div>
    </div>`;
    $('ruleBadge').textContent='ENGINE REQUIRED';
    return;
  }
  if(!rows.length){
    el.innerHTML='<div class="empty-state">No canonical rule ledger recorded.</div>';
    $('ruleBadge').textContent='NO DATA';
    return;
  }
  let fail=0,warn=0;
  el.innerHTML=rows.map(r=>{
    const st=String(r.status||r.result||'').toUpperCase();
    const cls=st.includes('FAIL')?'fail':st.includes('WARN')?'warning':'';
    if(cls==='fail')fail++; if(cls==='warning')warn++;
    return `<div class="rule-row ${cls}"><span>${esc(r.rule_id||r.family||'Rule')}</span><b>${esc(st||'RECORDED')}</b></div>`;
  }).join('');
  $('ruleBadge').textContent=fail?`${fail} FAIL`:warn?`${warn} WARN`:`${rows.length} RECORDED`;
}
function scalarEntries(obj,prefix='',depth=0,out=[]){ if(depth>4||!obj||typeof obj!=='object')return out; for(const [k,v] of Object.entries(obj)){ const key=prefix?`${prefix}.${k}`:k; if(v==null||['string','number','boolean'].includes(typeof v)){out.push([key,v]);} else if(!Array.isArray(v)&&typeof v==='object'&&out.length<5000) scalarEntries(v,key,depth+1,out); } return out; }
function flattenAll(obj,prefix='',out=[]){ if(out.length>=12000)return out; if(obj===null||obj===undefined){out.push([prefix,null]);return out;} if(['string','number','boolean'].includes(typeof obj)){out.push([prefix,obj]);return out;} if(Array.isArray(obj)){obj.forEach((v,i)=>flattenAll(v,`${prefix}[${i}]`,out));return out;} if(typeof obj==='object'){for(const [k,v] of Object.entries(obj)) flattenAll(v,prefix?`${prefix}.${k}`:k,out);} return out; }
function metricRowsFrom(raw,fs){
  const source=(fs?.metric_states&&Object.keys(fs.metric_states).length?fs.metric_states:fs?.runtime?.metric_runtime)||{};
  if(source&&Object.keys(source).length){return Object.entries(source).map(([path,m])=>({path,value:m?.value,status:m?.status||'RECORDED',eligible:m?.render_eligible,family:m?.family||path.split('.')[0],reason:m?.reason||''}));}
  return flattenAll(raw).map(([path,value])=>({path,value,status:'LOCKED_FIELD',eligible:null,family:path.split('.')[0],reason:''}));
}
function renderMetricTable(){ const q=($('metricSearch')?.value||'').toLowerCase(); const rows=state.metricRows.filter(r=>!q||`${r.path} ${r.value} ${r.status} ${r.family} ${r.reason}`.toLowerCase().includes(q)); const shown=rows.slice(0,state.metricLimit); $('metricCount').textContent=`${shown.length.toLocaleString()} / ${rows.length.toLocaleString()}`; $('metricMore').classList.toggle('hidden',shown.length>=rows.length); $('metricTable').innerHTML=shown.length?`<div class="metric-table-row metric-head"><b>METRIC PATH</b><b>VALUE</b><b>STATE</b><b>RENDER</b></div>`+shown.map(r=>`<div class="metric-table-row"><code>${esc(r.path)}</code><span>${esc(typeof r.value==='number'?num(r.value,4):r.value)}</span><span class="metric-state ${badgeStatus(r.status)}">${esc(r.status)}</span><span>${r.eligible===true?'ELIGIBLE':r.eligible===false?'SUPPRESSED':'—'}</span></div>`).join(''):'<div class="empty-state">No matching analytical fields.</div>'; }
function renderMetrics(raw,fs={}){ const runtimeFamilies=fs?.runtime?.families||{}; let families=[]; if(Object.keys(runtimeFamilies).length){ const order=['structural_discovery','structural','technical','volume','execution','risk_geometry','financial','research_business','research_management','research_forensic','research_macro','research_catalyst','research_stress','research_valuation','chapter3_runtime_rule_bridge','scores','conflicts']; families=order.filter(k=>runtimeFamilies[k]!=null).map(k=>[k.replaceAll('_',' ').toUpperCase(),runtimeFamilies[k]]); } else {families=[['Confidence',raw.confidence_card],['Participation',raw.participation_evidence?.metrics||raw.participation_evidence],['Data Acquisition',raw.data_acquisition?.timeframe_coverage||raw.data_acquisition],['Market Snapshot',raw.market_snapshot],['Forecast',raw.forecast_record?.projections||raw.forecast_record],['Validation',raw.validation]];} $('metricFamilyGrid').innerHTML=families.map(([name,obj])=>{const lines=flattenAll(obj||{}).filter(([k])=>k).slice(0,12); return `<article class="metric-card liquid-glass"><span class="micro-label">METRIC FAMILY</span><h3>${esc(name)}</h3><div class="metric-lines">${lines.length?lines.map(([k,v])=>`<div class="metric-line"><span>${esc(k.split('.').at(-1).replaceAll('_',' '))}</span><b>${esc(typeof v==='number'?num(v,2):v)}</b></div>`).join(''):'<div class="empty-state">Not available</div>'}</div></article>`}).join(''); state.metricRows=metricRowsFrom(raw,fs); state.metricLimit=500; if($('metricSearch'))$('metricSearch').value=''; renderMetricTable(); }
function formatResearchValue(v){if(typeof v==='number')return Math.abs(v)>=1000?Number(v).toLocaleString('en-IN',{maximumFractionDigits:2}):num(v,2);if(Array.isArray(v))return v.map(x=>typeof x==='object'?JSON.stringify(x):x).join(' · ');return v??'—';}
function renderResearch(fs={},raw={}){
  const cov=fs.coverage||raw.fullstack_runtime?.coverage||{};
  const ier=raw.institutional_equity_research_os||{};
  const rec=ier.research_record||{};
  const sections=Array.isArray(rec.sections)?rec.sections:[];
  const optionals=Array.isArray(ier.optional_module_record)?ier.optional_module_record:[];
  const cards=[
    ['RUNTIME METRICS',cov.total_runtime_metrics],
    ['RENDER ELIGIBLE',cov.render_eligible_metrics],
    ['IER 33 SECTIONS',rec.section_count||33],
    ['IER COVERAGE',Number.isFinite(Number(rec.coverage_pct))?`${Number(rec.coverage_pct).toFixed(2)}%`:null],
    ['OPTIONAL MODULES',optionals.length||13],
    ['IER QUALITY GATE',ier.quality_gate?.status||'NOT AVAILABLE']
  ];
  $('fullstackCoverageCards').innerHTML=cards.map(([n,v])=>`<article class="kpi liquid-glass"><span>${esc(n)}</span><strong>${esc(v??'—')}</strong><small>IER-OS 2.0 · supporting intelligence only</small></article>`).join('');

  $('ierRecordMeta').innerHTML=`<div class="ier-meta-chip"><span>ENGINE</span><b>${esc(ier.engine_version||'IER-OS-2.0')}</b></div><div class="ier-meta-chip"><span>FRAMEWORK</span><b>${esc(ier.framework_version||'ER-OS 2.0')}</b></div><div class="ier-meta-chip"><span>STRUCTURAL MUTATION</span><b>${ier.structural_mutation_allowed===false?'FALSE':'BLOCKED'}</b></div><div class="ier-meta-chip"><span>RESEARCH LOCK</span><b>${esc(ier.locked_research_record?.lock_status||'BLOCKED')}</b></div>`;
  $('ierVersionBadge').textContent=ier.engine_version||'IER-OS 2.0';
  $('ierOptionalBadge').textContent=`${optionals.length||13} MODULES`;

  $('ierMemoGrid').innerHTML=sections.length?sections.map(sec=>{
    const status=String(sec.status||'NOT_AVAILABLE');
    const cls=status==='COMPUTED_VALID'?'good':(status==='NOT_AVAILABLE'||status==='SOURCE_NOT_AVAILABLE'?'muted':'warning');
    return `<article class="ier-memo-card liquid-glass"><div class="ier-memo-top"><span class="ier-ordinal">${esc(sec.ordinal)}</span><span class="status-chip ${cls}">${esc(status)}</span></div><h4>${esc(sec.name)}</h4><small>${esc((sec.source_fields||[]).join(' · ')||'No explicit source field attached')}</small></article>`;
  }).join(''):'<div class="empty-state">IER-OS 2.0 research record not attached to this lock.</div>';

  $('ierOptionalGrid').innerHTML=optionals.length?optionals.map(mod=>{
    const status=String(mod.status||mod.display_status||'NOT_AVAILABLE');
    return `<div class="ier-optional-row"><div><b>${esc(String(mod.name||'').replaceAll('_',' '))}</b><small>${esc(mod.status_before_suppression||mod.computation_status||'STATUS NOT PROVIDED')}</small></div><span class="status-chip ${status==='COMPUTED_VALID'?'good':'muted'}">${esc(status)}</span></div>`;
  }).join(''):'<div class="empty-state">No optional IER modules returned.</div>';

  const families=fs?.runtime?.families||{};
  const names=['financial','research_business','research_management','research_forensic','research_macro','research_catalyst','research_stress','research_valuation','execution','risk_geometry','scores','conflicts'];
  const available=names.filter(k=>families[k]!=null);
  $('researchFamilyGrid').innerHTML=available.length?available.map(k=>{const lines=flattenAll(families[k]).filter(([p,v])=>p&&v!==null&&v!==undefined).slice(0,18);return `<article class="metric-card liquid-glass"><span class="micro-label">${esc(k.replaceAll('_',' ').toUpperCase())}</span><h3>${esc(families[k]?.classification||families[k]?.status||families[k]?.verdict||'ASSESSED')}</h3><div class="metric-lines">${lines.map(([p,v])=>`<div class="metric-line"><span>${esc(p.split('.').at(-1).replaceAll('_',' '))}</span><b>${esc(formatResearchValue(v))}</b></div>`).join('')}</div></article>`}).join(''):'<div class="empty-state">No M3 connector family runtime attached. The IER layer remains source-gated and fail-closed.</div>';
  $('researchStatusBadge').textContent=(sections.length||families)?'READ ONLY · IER V2 ATTACHED':'NO BUNDLE';
  const lim=fs.limitations||{};const unavailable=lim.unavailable_families||{};const na=lim.not_applicable_families||[];let limRows=Object.entries(unavailable).map(([k,v])=>`<div class="audit-line"><span>${esc(k.replaceAll('_',' '))}</span><b class="warning">${esc(v)}</b></div>`).join('');limRows+=na.map(k=>`<div class="audit-line"><span>${esc(String(k).replaceAll('_',' '))}</span><b>NOT APPLICABLE</b></div>`).join('');$('limitationsGrid').innerHTML=limRows||'<div class="empty-state">No source-gated limitations supplied.</div>';const arts=fs.artifacts||[];$('artifactList').innerHTML=arts.length?arts.map(a=>`<div class="artifact-row"><div><b>${esc(a.filename)}</b><small>${esc(a.artifact_type)} · ${(Number(a.size_bytes||0)/1024).toFixed(1)} KB · ${esc(String(a.sha256||'').slice(0,16))}…</small></div><a class="ghost-btn artifact-download" href="${esc(a.download_url)}">Download</a></div>`).join(''):'<div class="empty-state">No subordinate artifacts stored for this analysis.</div>';
}
function dcfDisplay(key,v){if(v==null)return '—';const k=String(key).toLowerCase();if(typeof v==='number'){if(k.includes('upside')||k.includes('wacc')||k.includes('growth')||k.includes('margin')||k.includes('terminal_value_over_ev')){const p=Math.abs(v)<=1.5?v*100:v;return `${p.toFixed(2)}%`;}if(k.includes('price')||k.includes('fair_value'))return rupee(v);if(k.includes('market_cap')||k.includes('net_debt'))return `₹${Number(v).toLocaleString('en-IN',{maximumFractionDigits:2})} Cr`;if(k.includes('ev_ebitda'))return `${Number(v).toFixed(2)}×`;return num(v,2);}return String(v);}
function renderDcfSheet(index){const fs=state.currentDetail?.fullstack||{};const sheets=fs?.dcf?.sheets||[];state.dcfSheetIndex=Math.max(0,Math.min(index,sheets.length-1));document.querySelectorAll('#dcfSheetTabs button').forEach((b,i)=>b.classList.toggle('active',i===state.dcfSheetIndex));const sheet=sheets[state.dcfSheetIndex];if(!sheet){$('dcfTable').innerHTML='<div class="empty-state">No parsed workbook sheets. DCF summary may still be available from the locked FULLSTACK record.</div>';return;}const rows=sheet.rows||[];$('dcfTable').innerHTML=`<table class="sheet-table">${rows.map((row,ri)=>`<tr>${(row||[]).map(v=>`<${ri===0?'th':'td'}>${esc(typeof v==='number'?Number(v).toLocaleString('en-IN',{maximumFractionDigits:4}):v??'')}</${ri===0?'th':'td'}>`).join('')}</tr>`).join('')}</table>`;}
function renderDCF(fs={},raw={}){const d=fs.dcf||{};let out={...(d.key_outputs||{})};const vr=raw?.forecast_record?.valuation_reference||{};const fallback={reference_price:vr.cmp,dcf_fair_value_per_share:vr.base_dcf_fair_value_per_share,dcf_upside_downside:Number.isFinite(Number(vr.base_dcf_upside_pct))?Number(vr.base_dcf_upside_pct)/100:null,wacc:Number.isFinite(Number(vr.wacc_pct))?Number(vr.wacc_pct)/100:null,terminal_growth:Number.isFinite(Number(vr.terminal_growth_pct))?Number(vr.terminal_growth_pct)/100:null,reverse_dcf_implied_fy31_ebitda_margin:Number.isFinite(Number(vr.reverse_dcf_implied_fy31_ebitda_margin_pct))?Number(vr.reverse_dcf_implied_fy31_ebitda_margin_pct)/100:null};for(const [k,v] of Object.entries(fallback))if(out[k]==null&&v!=null)out[k]=v;const preferred=['reference_price','dcf_fair_value_per_share','dcf_upside_downside','market_cap_cr','net_debt_cr','fy26_ev_ebitda','wacc','terminal_growth','terminal_value_over_ev','reverse_dcf_implied_fy31_ebitda_margin','reverse_dcf_implied_fy31_ebitda_margin_pct','current_stance','model_risk'];const dcfRows=preferred.filter(k=>out[k]!=null);$('dcfSummaryGrid').innerHTML=dcfRows.length?dcfRows.map(k=>`<article class="dcf-card liquid-glass"><span>${esc(k.replaceAll('_',' ').toUpperCase())}</span><strong>${esc(dcfDisplay(k,out[k]))}</strong></article>`).join(''):'<div class="dcf-empty-state"><div><b>FCFF DCF</b><span>NOT SUPPLIED</span><small>No five-year FCFF model or workbook evidence is attached to this analysis.</small></div><div><b>REVERSE DCF</b><span>NOT SUPPLIED</span><small>No reverse-DCF assumption set is attached; no implied-growth or margin inference is performed.</small></div><div><b>VALUATION SOURCE</b><span>NOT SUPPLIED</span><small>Attach a valuation model/workbook to populate this non-structural evidence layer.</small></div></div>';$('dcfStatusBadge').textContent=d.status||(dcfRows.length?'LOCK VALUES':'EVIDENCE NOT SUPPLIED');const sheets=d.sheets||[];$('dcfSheetTabs').innerHTML=sheets.map((sh,i)=>`<button class="${i===0?'active':''}">${esc(sh.title)}</button>`).join('');$('dcfSheetTabs').querySelectorAll('button').forEach((b,i)=>b.onclick=()=>renderDcfSheet(i));state.dcfSheetIndex=0;renderDcfSheet(0);}
const AIR_PANEL_TITLES={
  P01_MASTER_DECISION_DASHBOARD:'Master Decision Dashboard',
  P02_CANONICAL_NEOWAVE_STRUCTURE:'Canonical NEOWAVE Structure',
  P03_WAVE_QUALITY_RULE_INTEGRITY:'Wave Quality & Rule Integrity',
  P04_MTF_ALIGNMENT_LEVELS:'Multi-Timeframe Alignment & Levels',
  P05_PARTICIPATION_DELIVERY:'Participation & Delivery',
  P06_RS_BREAKOUT_AVWAP:'Relative Strength, Breakout & AVWAP',
  P07_VOLATILITY_MOMENTUM_FLOW:'Volatility, Momentum & Flow',
  P08_EXECUTION_RISK_GEOMETRY:'Execution & Risk Geometry',
  P09_BUSINESS_INDUSTRY_CAPACITY:'Business, Industry & Capacity',
  P10_FINANCIAL_QUALITY:'Financial Quality',
  P11_MANAGEMENT_FORENSIC_GOVERNANCE:'Management, Forensic & Governance',
  P12_MACRO_CATALYST_STRESS:'Macro, Catalysts & Stress',
  P13_VALUATION_SCENARIOS:'Valuation Scenarios',
  P14_CONFLICTS_OUTCOMES_DELTA:'Conflicts, Outcomes & Delta',
  P15_DERIVATIVES_ORDERFLOW_SHORT:'Derivatives, Order Flow & Short Interest',
  P16_DATA_COVERAGE_LIMITATIONS:'Data Coverage & Limitations'
};
function airPanelTitle(id){return AIR_PANEL_TITLES[id]||String(id||'Research Page').replace(/^P\d+_/,'').replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase());}
function airMetricSource(fs={}){const rp=fs.render_payload||{};const embedded=fs?.runtime?.render_payload||{};return rp.eligible_metric_values||embedded.eligible_metric_values||{};}
function airMetricMeta(fs={}){return (fs.metric_states&&Object.keys(fs.metric_states).length?fs.metric_states:fs?.runtime?.metric_runtime)||{};}
function airImportanceRank(v){return ({CRITICAL:0,HIGH:1,MEDIUM:2,LOW:3})[String(v||'').toUpperCase()]??4;}
function airPanelPathRelevant(panels,path){
  const ids=(panels||[]).join(' '),p=String(path||'').toLowerCase();if(!ids)return true;
  const rules=[
    [/P01_/,/(market\.|structural\.structural_|structural\.primary_|structural\.finalized_|hard_gates\.|scores\.|confidence|forecast_confidence|data_confidence|execution_quality)/],
    [/P02_/,/(structural\.|scenario|pattern|lifecycle|terminal|wave|endpoint|activation|invalidation)/],
    [/P03_/,/(wave|rule|integrity|efficien|compression|kaufman|adx|directional|atr_extension|swing|gap|candle|trend)/],
    [/P04_/,/(timeframes|finalized_structural_levels|recovery_gate|working_degree|sma|ema|prior_20|prior_55|distance_from|alignment|mtf)/],
    [/P06_/,/(relative|mansfield|rrg|(^|\.)rs|breakout|avwap|prior_20|prior_55|distance_from|swing_low_avwap)/],
    [/P07_/,/(volatil|atr|rsi|macd|roc|adx|mfi|cmf|obv|ad_line|volume|turnover|flow|zscore|percentile|up_down)/],
    [/P08_/,/(execution|risk_geometry|liquidity|slippage|spread|position|stop|reward|risk|drawdown)/],
    [/P09_/,/(research_business|sector_facts|capacity|utilization|volume_mt|industry|commission|realization|asset_turnover)/],
    [/P10_/,/(financial\.|revenue|ebit|margin|cfo|fcf|debt|equity|roic|croic|working|receivable|inventory|payable|accrual)/],
    [/P11_/,/(research_management|research_forensic|governance|promoter|pledge|audit|forensic|management)/],
    [/P12_/,/(research_macro|research_catalyst|research_stress|macro|catalyst|stress|policy|commodity|demand)/],
    [/P13_/,/(research_valuation|forecast|dcf|valuation|fair_value|wacc|terminal_growth|multiple|ev_ebitda|market_cap|reverse_dcf)/],
    [/P14_/,/(conflict|outcome|delta|change|prior_lock|forecast)/],
    [/P16_/,/(limitation|unavailable|coverage|source|suppressed|quality|missing|not_applicable)/]
  ];
  const applicable=rules.filter(([id])=>id.test(ids));if(!applicable.length)return true;return applicable.some(([,rx])=>rx.test(p));
}
function airFormatValue(path,v,meta={}){if(v===null||v===undefined)return '—';if(typeof v==='boolean')return v?'TRUE':'FALSE';if(typeof v==='number'){const p=String(path).toLowerCase(),unit=String(meta.unit||'').toLowerCase();if(unit.includes('%')||p.endsWith('_pct')||p.includes('.pct_'))return `${Number(v).toLocaleString('en-IN',{maximumFractionDigits:2})}%`;if(p.includes('price')||p.includes('fair_value')||p.includes('structural_invalidation')||p.includes('recovery_gate')||p.includes('reversal'))return `₹${Number(v).toLocaleString('en-IN',{maximumFractionDigits:2})}`;return Number(v).toLocaleString('en-IN',{maximumFractionDigits:4});}if(Array.isArray(v))return v.map(x=>typeof x==='object'?JSON.stringify(x):x).join(' · ');if(typeof v==='object')return JSON.stringify(v);return String(v);}
function airFamilyRows(family,fs={},raw={},panels=[],opts={}){
  const values=airMetricSource(fs),meta=airMetricMeta(fs);let rows=[];
  for(const [path,value] of Object.entries(values)){const m=meta[path]||{};const mf=m.family||path.split('.')[0];if(mf===family||path===family||path.startsWith(`${family}.`))rows.push({path,value,meta:m});}
  if(!rows.length){for(const [path,m] of Object.entries(meta)){const mf=m?.family||path.split('.')[0];if((mf===family||path.startsWith(`${family}.`))&&m?.render_eligible!==false)rows.push({path,value:m?.value,meta:m||{}});}}
  if(!rows.length&&family==='limitations'){for(const [path,value] of flattenAll(fs.limitations||{})){if(path)rows.push({path:`limitations.${path}`,value,meta:{family:'limitations',status:'SOURCE_GATED',render_eligible:true,importance:'HIGH'}});}}
  if(!rows.length&&family==='forecast'){for(const [path,value] of flattenAll(raw.forecast_record||{})){if(path)rows.push({path:`forecast.${path}`,value,meta:{family:'forecast',status:'LOCKED_FIELD',render_eligible:true}});}}
  if(!rows.length&&family==='hard_gates'){const obj=raw.hard_gates||raw.level_state_machine||{};for(const [path,value] of flattenAll(obj)){if(path)rows.push({path:`hard_gates.${path}`,value,meta:{family:'hard_gates',status:'LOCKED_FIELD',render_eligible:true}});}}
  if(!rows.length){const fam=fs?.runtime?.families?.[family];if(fam!=null){for(const [path,value] of flattenAll(fam)){if(path)rows.push({path:`${family}.${path}`,value,meta:{family,status:'RUNTIME_FIELD',render_eligible:true}});}}
  }
  const routed=rows.filter(r=>airPanelPathRelevant(panels,r.path));if(routed.length)rows=routed;
  const q=String((opts.query ?? state.renderPageQuery) || '').trim().toLowerCase();if(q)rows=rows.filter(r=>`${r.path} ${r.value} ${r.meta?.status||''} ${r.meta?.importance||''}`.toLowerCase().includes(q));
  rows.sort((a,b)=>airImportanceRank(a.meta?.importance)-airImportanceRank(b.meta?.importance)||a.path.localeCompare(b.path));
  const limit=opts.limit===undefined?96:opts.limit;return limit===Infinity?rows:rows.slice(0,limit);
}

function airMetricCard(r){const m=r.meta||{},eligible=m.render_eligible;return `<button class="air-metric ${eligible===false?'suppressed':''}" data-air-metric="${esc(r.path)}"><span>${esc(r.path.split('.').at(-1).replaceAll('_',' '))}</span><strong>${esc(airFormatValue(r.path,r.value,m))}</strong><small><i class="metric-state ${badgeStatus(m.status)}">${esc(m.status||'RECORDED')}</i>${m.importance?` · ${esc(m.importance)}`:''}</small></button>`;}
function renderAirPage(index){
  const fs=state.currentDetail?.fullstack||{},raw=state.currentDetail?.latest?.raw||{},plan=fs.page_plan||{},pages=plan.page_plan||[];if(!pages.length){$('airPageCanvas').innerHTML='<div class="empty-state">No explicit infographic page plan attached.</div>';return;}
  state.renderPageIndex=Math.max(0,Math.min(Number(index)||0,pages.length-1));const p=pages[state.renderPageIndex],families=p.families||[],panels=p.panels||[];
  document.querySelectorAll('[data-air-page]').forEach((b,i)=>b.classList.toggle('active',i===state.renderPageIndex));$('airPagePosition').textContent=`PAGE ${String(p.page_number??state.renderPageIndex+1).padStart(2,'0')} / ${String(pages.length).padStart(2,'0')}`;
  const panelHtml=panels.map(id=>`<span class="air-panel-chip">${esc(id)}</span>`).join('');let body='';
  for(const family of families){const rows=airFamilyRows(family,fs,raw,panels);body+=`<section class="air-family"><div class="air-family-head"><div><span class="micro-label">${esc(family.replaceAll('_',' ').toUpperCase())}</span><h4>${esc(family.replaceAll('_',' '))}</h4></div><span>${rows.length} fields</span></div><div class="air-metric-grid">${rows.length?rows.map(airMetricCard).join(''):'<div class="empty-state">No render-eligible values for this family. The page plan is preserved, but missing/source-gated data is not fabricated.</div>'}</div></section>`;}
  $('airPageCanvas').innerHTML=`<div class="air-page-hero"><div><span class="micro-label">AIR-1.0 · COMPOSITION MANIFEST</span><h2>${esc(panels.map(airPanelTitle).join(' + '))}</h2><p>Page ${esc(p.page_number??state.renderPageIndex+1)} is composed from ${families.length} declared metric ${families.length===1?'family':'families'}. Values come from the render payload; state/provenance comes from Metric Runtime States.</p></div><div class="air-page-tags">${panelHtml}</div></div>${body}`;
  $('airPrevPage').disabled=state.renderPageIndex<=0;$('airNextPage').disabled=state.renderPageIndex>=pages.length-1;
  $('airPageCanvas').querySelectorAll('[data-air-metric]').forEach(b=>b.onclick=()=>openAirMetric(b.dataset.airMetric));
}
function openAirMetric(path){const fs=state.currentDetail?.fullstack||{},values=airMetricSource(fs),meta=airMetricMeta(fs),m=meta[path]||{};let value=Object.prototype.hasOwnProperty.call(values,path)?values[path]:m.value;if(value===undefined){for(const fam of (fs.page_plan?.page_plan?.[state.renderPageIndex]?.families||[])){const r=airFamilyRows(fam,fs,state.currentDetail?.latest?.raw||{},fs.page_plan?.page_plan?.[state.renderPageIndex]?.panels||[]).find(x=>x.path===path);if(r){value=r.value;Object.assign(m,r.meta||{});break;}}}
  $('airDrawerPath').textContent=path;$('airDrawerValue').textContent=airFormatValue(path,value,m);const fields=[['Family',m.family||path.split('.')[0]],['Status',m.status||'RECORDED'],['Render eligible',m.render_eligible===true?'YES':m.render_eligible===false?'NO':'—'],['Importance',m.importance||'—'],['Unit',m.unit||'—'],['Source',typeof m.source==='object'?JSON.stringify(m.source):m.source||'—'],['Reason',m.reason||'—']];$('airDrawerMeta').innerHTML=fields.map(([k,v])=>`<div><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join('');$('airMetricDrawer').classList.remove('hidden');}
function closeAirMetric(){$('airMetricDrawer')?.classList.add('hidden');}
function renderRenderPlan(fs={},raw={}){
  const plan=fs.page_plan||{},pages=plan.page_plan||[],cov=fs.coverage||raw.fullstack_runtime?.coverage||{},eligible=plan.eligible_panels||raw.fullstack_runtime?.eligible_panels||[];
  $('renderPlanSummary').innerHTML=[['PAGES',plan.estimated_page_count??pages.length??raw.fullstack_runtime?.estimated_page_count],['ELIGIBLE PANELS',Array.isArray(eligible)?eligible.length:null],['RENDER METRICS',cov.render_eligible_metrics],['COVERAGE',Number.isFinite(Number(cov.coverage_pct))?`${Number(cov.coverage_pct).toFixed(2)}%`:null]].map(([n,v])=>`<article class="kpi liquid-glass"><span>${n}</span><strong>${esc(v??'—')}</strong><small>Automatic renderer contract</small></article>`).join('');
  $('renderPlanBadge').textContent=pages.length?`${pages.length} PAGES`:'NO PLAN';$('renderPagePlan').innerHTML=pages.length?pages.map((p,i)=>`<button class="render-page liquid-glass ${i===state.renderPageIndex?'active':''}" data-air-page="${i}"><span class="page-number">${String(p.page_number??'—').padStart(2,'0')}</span><div><b>${esc((p.panels||[]).map(airPanelTitle).join(' · ')||'Unnamed panel')}</b><small>${esc((p.families||[]).join(' / '))}</small></div></button>`).join(''):'<div class="empty-state">No explicit infographic page plan attached.</div>';
  $('renderPagePlan').querySelectorAll('[data-air-page]').forEach(b=>b.onclick=()=>renderAirPage(Number(b.dataset.airPage)));
  const suppressed=plan.suppressed_panels||[];$('airSuppressedPanels').innerHTML=suppressed.length?suppressed.map(x=>`<div class="audit-line"><span>${esc(airPanelTitle(x.panel_id))}</span><b class="warning">${esc(x.reason||'SUPPRESSED')}</b></div>`).join(''):'<div class="empty-state">No panels suppressed by AIR.</div>';
  const v=fs.bundle_validation||{};let rows=(v.checks||[]).map(c=>`<div class="audit-line"><span>${esc(c.check)}</span><b class="${badgeStatus(c.status)}">${esc(c.status)} · ${esc(c.detail)}</b></div>`).join('');rows+=(v.warnings||[]).map(w=>`<div class="audit-line"><span>WARNING</span><b class="warning">${esc(w)}</b></div>`).join('');$('bundleValidation').innerHTML=rows||'<div class="empty-state">No bundle validation record. This lock may have been imported through the canonical-lock-only path.</div>';
  state.renderPageIndex=Math.min(state.renderPageIndex,Math.max(0,pages.length-1));state.renderPageQuery='';if($('airMetricSearch'))$('airMetricSearch').value='';renderAirPage(state.renderPageIndex);
}

function infoHumanLabel(path){const leaf=String(path||'').split('.').at(-1)||String(path||'Metric');return leaf.replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase());}
function infoPickMetrics(fs={},detail={},patterns=[],limit=8){const values=airMetricSource(fs),meta=airMetricMeta(fs),rows=[];for(const [label,rx] of patterns){const hit=Object.entries(values).find(([k,v])=>rx.test(k));if(hit){rows.push({label,path:hit[0],value:hit[1],meta:meta[hit[0]]||{}});if(rows.length>=limit)break;}}return rows;}
function infoMetricBox(label,value,sub='',cls=''){return `<div class="info-metric-box ${cls}"><span>${esc(label)}</span><strong>${esc(value??'—')}</strong>${sub?`<small>${esc(sub)}</small>`:''}</div>`;}
function infoSpark(points=[],w=860,h=240){if(!Array.isArray(points)||points.length<2)return '<div class="poster-empty">No canonical chart series in this lock.</div>'; const min=Math.min(...points),max=Math.max(...points),range=max-min||1,pad=18; const coords=points.map((p,i)=>[pad+i*((w-pad*2)/(points.length-1)),h-pad-((p-min)/range)*(h-pad*2)]); const line=coords.map(([x,y])=>`${x},${y}`).join(' '); const area=`${pad},${h-pad} `+coords.map(([x,y])=>`${x},${y}`).join(' ')+` ${w-pad},${h-pad}`; return `<svg viewBox="0 0 ${w} ${h}" class="info-spark" preserveAspectRatio="none"><defs><linearGradient id="infoArea" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stop-color="#2b95ff" stop-opacity="0.48"/><stop offset="100%" stop-color="#2b95ff" stop-opacity="0.03"/></linearGradient></defs><rect x="0" y="0" width="${w}" height="${h}" rx="22" fill="#07294f"/><path d="M ${area}" fill="url(#infoArea)"/><polyline points="${line}" fill="none" stroke="#80f2ff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/></svg>`;}
function infographicEligibleRows(fs={}){
  const values=airMetricSource(fs),meta=airMetricMeta(fs),map=new Map();
  for(const [path,value] of Object.entries(values)){const m=meta[path]||{};if(m.render_eligible===false||value===undefined||value===null)continue;map.set(path,{path,value,meta:m});}
  for(const [path,m] of Object.entries(meta)){if(map.has(path)||m?.render_eligible===false||m?.value===undefined||m?.value===null)continue;const st=String(m?.status||'').toUpperCase();if(st.includes('NOT_AVAILABLE')||st.includes('INSUFFICIENT')||st.includes('UNTESTABLE')||st.includes('FAILED'))continue;map.set(path,{path,value:m.value,meta:m||{}});}
  return [...map.values()].sort((a,b)=>airImportanceRank(a.meta?.importance)-airImportanceRank(b.meta?.importance)||a.path.localeCompare(b.path));
}
function infographicAtlasPages(fs={}){
  const rows=infographicEligibleRows(fs),byFamily=new Map();
  for(const row of rows){const fam=row.meta?.family||row.path.split('.')[0]||'other';if(!byFamily.has(fam))byFamily.set(fam,[]);byFamily.get(fam).push(row);}
  const pages=[];let atlas=0;const CHUNK=30;
  for(const [family,items] of [...byFamily.entries()].sort(([a],[b])=>a.localeCompare(b))){const chunks=Math.max(1,Math.ceil(items.length/CHUNK));for(let i=0;i<chunks;i++){atlas++;pages.push({isAtlas:true,atlas_index:atlas,family,chunk_index:i+1,chunk_total:chunks,rows:items.slice(i*CHUNK,(i+1)*CHUNK),title:`Metric Atlas — ${family.replaceAll('_',' ')}`});}}
  return pages;
}
function infographicPages(fs={},raw={}){const air=(fs.page_plan?.page_plan||[]).map(p=>({...p,isMaster:false,isAtlas:false}));const master={page_number:0,panels:['MASTER_POSTER'],families:['structural','technical','financial','research_valuation','chapter3_runtime_rule_bridge','scores','conflicts'],isMaster:true,isAtlas:false,title:'Master Poster'};return [master,...air,...infographicAtlasPages(fs)];}
function infographicCoverageStats(fs={},raw={}){const eligible=infographicEligibleRows(fs),cov=fs.coverage||raw.fullstack_runtime?.coverage||{},atlas=infographicAtlasPages(fs);return {eligible:eligible.length,declared:cov.render_eligible_metrics,atlasPages:atlas.length,suppressed:cov.suppressed_metrics,coverage:eligible.length?100:0};}
function infographicHeader(detail={},raw={}){const s=detail.security||{},a=detail.latest||{};return `<header class="nw-poster-hero"><div><div class="nw-brand-mark">${esc(s.symbol||'NEO')}</div><div class="nw-hero-copy"><span class="nw-eyebrow">${esc((s.exchange||'NSE')+': '+(s.symbol||'—'))}</span><h1>${esc(s.company||s.symbol||'NEOWAVE Research Poster')}</h1><p>${esc(s.sector||'Institutional Research')} · Analysis cutoff ${esc(shortDate(a.analysis_cutoff))} · Canonical structural authority preserved.</p></div></div><div class="nw-hero-side"><div class="nw-callout">TRANSFORMING DATA INTO DECISION-GRADE RESEARCH</div><div class="nw-mini-list"><span>Structure</span><span>Fundamentals</span><span>Valuation</span><span>Risk</span></div></div></header>`;}
function buildMasterInfographic(detail={},fs={},raw={}){
  const latest=detail.latest||{}, cov=fs.coverage||raw.fullstack_runtime?.coverage||{}, levels=latest.levels||{}, series=extractSeries(raw,fs), cc=raw.confidence_card||{}, scenarios=(raw.scenario_registry||[]).slice().sort((a,b)=>(Number(a.rank)||999)-(Number(b.rank)||999)).slice(0,3), next=(raw.next_evidence||latest.next_evidence||[]).slice(0,5);
  const snapshot=[
    ['CMP',rupee(latest.price),pct(latest.price_change_pct)],
    ['Structural State',latest.structural_state||'UNRESOLVED','Canonical status'],
    ['Confidence',score(latest.confidence)!=null?`${score(latest.confidence)}/100`:'—','Structural interpretation'],
    ['Coverage',Number.isFinite(Number(cov.coverage_pct))?`${Number(cov.coverage_pct).toFixed(2)}%`:'—',`${cov.render_eligible_metrics??'—'} render-eligible metrics`],
    ['Data Quality',score(latest.data_quality_score)!=null?`${score(latest.data_quality_score)}%`:'—','Source confidence'],
    ['Execution',score(latest.execution_score)!=null?`${score(latest.execution_score)}%`:'—','Execution quality score']
  ];
  const ratioPatterns=[['P / E',/(^|\.)p_?e($|\.)|price_to_earnings/i],['P / B',/(^|\.)p_?b($|\.)|price_to_book/i],['ROE',/(^|\.)roe($|\.)/i],['ROCE',/(^|\.)roce($|\.)/i],['ROIC',/(^|\.)roic($|\.)/i],['Debt / Equity',/debt.*equity|debt_to_equity/i],['EBITDA Margin',/ebitda.*margin/i],['PAT Margin',/pat.*margin|net.*margin/i],['Current Ratio',/current_ratio/i],['Dividend Yield',/div.*yield/i]];
  const ratios=infoPickMetrics(fs,detail,ratioPatterns,8);
  const vr=raw?.forecast_record?.valuation_reference||{};
  const valuation=[
    ['DCF Fair Value', vr.base_dcf_fair_value_per_share!=null ? rupee(vr.base_dcf_fair_value_per_share) : '—', '5Y FCFF'],
    ['DCF Upside', vr.base_dcf_upside_pct!=null ? `${Number(vr.base_dcf_upside_pct).toFixed(2)}%` : '—', 'vs CMP'],
    ['WACC', vr.wacc_pct!=null ? `${Number(vr.wacc_pct).toFixed(2)}%` : '—', 'Discount rate'],
    ['Terminal Growth', vr.terminal_growth_pct!=null ? `${Number(vr.terminal_growth_pct).toFixed(2)}%` : '—', 'Steady-state'],
    ['Reverse DCF Margin', vr.reverse_dcf_implied_fy31_ebitda_margin_pct!=null ? `${Number(vr.reverse_dcf_implied_fy31_ebitda_margin_pct).toFixed(2)}%` : '—', 'FY31 EBITDA margin'],
    ['Structural Mutation', vr.structural_mutation_allowed===false?'DISABLED':'—','Firewall']
  ];
  const levelRows=[['Buy Low',rupee(levels.buy_low)],['Buy High',rupee(levels.buy_high)],['Confirmation',rupee(levels.confirmation)],['Target 1',rupee(levels.target_1)],['Target 2',rupee(levels.target_2)],['Target 3',rupee(levels.target_3)],['Invalidation',rupee(levels.invalidation)]];
  const highlights=['structural','technical','financial','research_valuation'].map(f=>({family:f,rows:airFamilyRows(f,fs,raw,['MASTER_POSTER'],{query:'',limit:6})})).filter(x=>x.rows.length);
  return `<div class="nw-poster master">${infographicHeader(detail,raw)}
    <section class="nw-band-grid">${snapshot.map(([a,b,c])=>infoMetricBox(a,b,c,a==='Structural State'?'emphasis':'' )).join('')}</section>
    <section class="nw-grid two-one"><article class="nw-card span2"><div class="nw-card-head"><span>NEOWAVE TECHNICAL ANALYSIS</span><h3>Canonical price context</h3></div>${infoSpark(series)}<div class="nw-chart-note">The chart uses only canonical series attached to this lock. The terminal does not synthesize price history.</div></article><article class="nw-card"><div class="nw-card-head"><span>MARKET SNAPSHOT</span><h3>Decision geometry</h3></div><div class="nw-level-grid">${levelRows.map(([a,b])=>`<div><span>${esc(a)}</span><b>${esc(b)}</b></div>`).join('')}</div></article></section>
    <section class="nw-grid three"><article class="nw-card"><div class="nw-card-head"><span>KEY RATIOS</span><h3>Calculated and available</h3></div><div class="nw-mini-metrics">${ratios.length?ratios.map(r=>infoMetricBox(r.label,airFormatValue(r.path,r.value,r.meta))).join(''):'<div class="poster-empty">Ratio metrics unavailable in this lock.</div>'}</div></article><article class="nw-card"><div class="nw-card-head"><span>VALUATION</span><h3>DCF & reverse DCF</h3></div><div class="nw-mini-metrics">${valuation.map(([a,b,c])=>infoMetricBox(a,b,c)).join('')}</div></article><article class="nw-card"><div class="nw-card-head"><span>CONFIDENCE CARD</span><h3>Evidence stack</h3></div><div class="nw-score-grid">${[['Structural',cc.structural_interpretation],['Evidence',cc.evidence_completeness],['Data',cc.data_confidence],['Forecast',cc.forecast_confidence],['Technical',cc.technical_confirmation_score],['Execution',cc.execution_quality_score]].map(([a,b])=>infoMetricBox(a,b!=null?`${Math.round(Number(b))}${String(a).includes('Technical')||String(a).includes('Execution')?'%':''}`:'—')).join('')}</div></article></section>
    <section class="nw-grid two"><article class="nw-card"><div class="nw-card-head"><span>SCENARIOS</span><h3>Current probabilistic outlook</h3></div><div class="nw-scenario-grid">${scenarios.length?scenarios.map((s,i)=>`<div class="nw-scenario ${i===0?'primary':''}"><span>${esc(s.classification||`RANK ${i+1}`)}</span><h4>${esc(s.label||s.pattern_family||'Scenario')}</h4><b>${Number.isFinite(Number(s.confidence))?`${num(s.confidence,0)}%`:'—'}</b><p>${esc(s.direction||'')} · ${esc(s.lifecycle||'')}</p></div>`).join(''):'<div class="poster-empty">No scenario registry recorded.</div>'}</div></article><article class="nw-card"><div class="nw-card-head"><span>NEXT REQUIRED EVIDENCE</span><h3>What changes the state</h3></div><div class="nw-bullet-list">${next.length?next.map(x=>`<div><b>${esc(x.event||x.id||'Evidence')}</b><span>${esc([x.timeframe,x.operator,x.threshold].filter(Boolean).join(' '))}</span><small>${esc(x.effect||'')}</small></div>`).join(''):'<div class="poster-empty">No next-evidence conditions recorded.</div>'}</div></article></section>
    <section class="nw-grid two">${highlights.map(g=>`<article class="nw-card"><div class="nw-card-head"><span>${esc(g.family.replaceAll('_',' ').toUpperCase())}</span><h3>${esc(g.family.replaceAll('_',' '))} highlights</h3></div><div class="nw-data-grid">${g.rows.map(r=>`<div class="nw-data-row"><span>${esc(infoHumanLabel(r.path))}</span><b>${esc(airFormatValue(r.path,r.value,r.meta))}</b><small>${esc(r.meta?.status||'RECORDED')}</small></div>`).join('')}</div></article>`).join('')}</section>
    <footer class="nw-poster-footer"><div><b>NEOWAVE Intelligence Terminal</b><span>All calculations shown are limited to available validated metrics. Missing or source-gated fields remain missing.</span></div><div class="nw-disclaimer">Educational and informational research display only. Valuation and supporting layers cannot mutate the canonical NEOWAVE structure.</div></footer>
  </div>`;
}
function buildFamilyPoster(page,detail={},fs={},raw={}){
  const families=page.families||[], panels=page.panels||[], pageNo=page.page_number||0; let all=[]; const sections=families.map(f=>{const rows=airFamilyRows(f,fs,raw,panels,{query:'',limit:Infinity}); all=all.concat(rows); return {family:f,rows};});
  const hero=all.slice(0,8);
  return `<div class="nw-poster inner-page">${infographicHeader(detail,raw)}<section class="nw-page-head"><div><span class="nw-eyebrow">PAGE ${String(pageNo).padStart(2,'0')}</span><h2>${esc((panels||[]).map(airPanelTitle).join(' · ')||page.title||'Research Poster')}</h2><p>Derived from ${families.length} declared metric ${families.length===1?'family':'families'} in INFOGRAPHIC_PAGE_PLAN.json.</p></div><div class="nw-page-tags">${(panels||[]).map(p=>`<span>${esc(p)}</span>`).join('')}</div></section><section class="nw-band-grid compact">${hero.length?hero.map(r=>infoMetricBox(infoHumanLabel(r.path),airFormatValue(r.path,r.value,r.meta),`${r.meta?.status||'RECORDED'}${r.meta?.importance?` · ${r.meta.importance}`:''}`)).join(''):'<div class="poster-empty">No eligible metrics routed to this page.</div>'}</section>${sections.map(sec=>`<section class="nw-card family-block"><div class="nw-card-head"><span>${esc(sec.family.replaceAll('_',' ').toUpperCase())}</span><h3>${esc(sec.family.replaceAll('_',' '))}</h3></div><div class="nw-data-grid all-metrics">${sec.rows.length?sec.rows.map(r=>`<div class="nw-data-row"><span>${esc(infoHumanLabel(r.path))}</span><b>${esc(airFormatValue(r.path,r.value,r.meta))}</b><small>${esc([r.meta?.status,r.meta?.importance,r.meta?.reason].filter(Boolean).join(' · '))}</small></div>`).join(''):'<div class="poster-empty">No render-eligible values for this family. Missing/source-gated fields remain undisplayed.</div>'}</div></section>`).join('')}<footer class="nw-poster-footer"><div><b>Poster coverage</b><span>${esc(String(all.length))} displayed fields across ${(families||[]).length} families.</span></div><div class="nw-disclaimer">Order and composition come from INFOGRAPHIC_PAGE_PLAN.json; values come from INFOGRAPHIC_RENDER_PAYLOAD and METRIC_RUNTIME_STATES.</div></footer></div>`;
}
function buildAtlasPoster(page,detail={},fs={},raw={}){
  const rows=page.rows||[],family=page.family||'metrics';
  return `<div class="nw-poster atlas-page">${infographicHeader(detail,raw)}<section class="nw-page-head"><div><span class="nw-eyebrow">METRIC ATLAS ${String(page.atlas_index).padStart(2,'0')}</span><h2>${esc(page.title||'Metric Atlas')}</h2><p>Complete render-eligible metric coverage · ${esc(family.replaceAll('_',' '))} · segment ${page.chunk_index}/${page.chunk_total}. These appendix posters guarantee that calculated available metrics are not omitted merely because an executive AIR panel is selective.</p></div><div class="nw-page-tags"><span>ALL AVAILABLE METRICS</span><span>${esc(String(rows.length))} FIELDS</span></div></section><section class="nw-card family-block"><div class="nw-card-head"><span>${esc(family.replaceAll('_',' ').toUpperCase())}</span><h3>Metric evidence atlas</h3></div><div class="nw-data-grid atlas-metrics">${rows.map(r=>`<div class="nw-data-row"><span>${esc(infoHumanLabel(r.path))}</span><b>${esc(airFormatValue(r.path,r.value,r.meta))}</b><small>${esc([r.meta?.status||'RECORDED',r.meta?.importance,r.meta?.unit].filter(Boolean).join(' · '))}</small><code>${esc(r.path)}</code></div>`).join('')}</div></section><footer class="nw-poster-footer"><div><b>Coverage guarantee</b><span>This page is generated from the union of render payload values and valid metric-runtime values.</span></div><div class="nw-disclaimer">Source-gated, suppressed, insufficient-history and unavailable fields are not fabricated. Canonical structure remains immutable.</div></footer></div>`;
}
function infographicPageHtml(page,detail={},fs={},raw={}){return page.isMaster?buildMasterInfographic(detail,fs,raw):page.isAtlas?buildAtlasPoster(page,detail,fs,raw):buildFamilyPoster(page,detail,fs,raw);}

function renderInfographicPage(index){
  const fs=state.currentDetail?.fullstack||{},raw=state.currentDetail?.latest?.raw||{},detail=state.currentDetail||{},pages=infographicPages(fs,raw),stage=$('infographicStage');if(!stage)return;if(!pages.length){stage.innerHTML='<div class="empty-state">No infographic page could be generated.</div>';return;}
  state.infographicIndex=Math.max(0,Math.min(Number(index)||0,pages.length-1));const page=pages[state.infographicIndex];
  $('infoPagePosition').textContent=page.isMaster?'MASTER POSTER':page.isAtlas?`METRIC ATLAS ${String(page.atlas_index).padStart(2,'0')}`:`AIR PAGE ${String(page.page_number).padStart(2,'0')} / ${String((fs.page_plan?.page_plan||[]).length).padStart(2,'0')}`;
  document.querySelectorAll('[data-info-page]').forEach((b,i)=>b.classList.toggle('active',i===state.infographicIndex));stage.innerHTML=infographicPageHtml(page,detail,fs,raw);$('infoPrev').disabled=state.infographicIndex<=0;$('infoNext').disabled=state.infographicIndex>=pages.length-1;
}
function renderInfographicStudio(detail={},fs={},raw={}){
  const rail=$('infoPageRail'),stage=$('infographicStage');
  if(!rail||!stage)return;
  try{
    const pages=infographicPages(fs,raw),stats=infographicCoverageStats(fs,raw),airCount=(fs.page_plan?.page_plan||[]).length;
    if($('infoCoverage'))$('infoCoverage').innerHTML=[['ELIGIBLE METRICS',stats.eligible,stats.declared!=null?`Contract declares ${stats.declared}`:'Validated available union'],['INFOGRAPHIC COVERAGE',`${stats.coverage.toFixed(0)}%`,'Metric Atlas coverage guarantee'],['AIR PAGES',airCount,'Executive research composition'],['ATLAS PAGES',stats.atlasPages,'Complete calculated-metric appendix'],['SUPPRESSED',stats.suppressed??'—','Explicitly excluded / source-gated']].map(([a,b,c])=>`<article class="info-coverage-card"><span>${esc(a)}</span><strong>${esc(b)}</strong><small>${esc(c)}</small></article>`).join('');
    rail.innerHTML=pages.map((p,i)=>`<button type="button" class="info-page-pill ${i===state.infographicIndex?'active':''}" data-info-page="${i}"><span>${p.isMaster?'M':p.isAtlas?`A${String(p.atlas_index).padStart(2,'0')}`:String(p.page_number).padStart(2,'0')}</span><b>${esc(p.isMaster?'Master Poster':p.isAtlas?`${p.title} ${p.chunk_index}/${p.chunk_total}`:(p.panels||[]).map(airPanelTitle).join(' · '))}</b></button>`).join('');
    state.infographicIndex=Math.min(state.infographicIndex,Math.max(0,pages.length-1));
    renderInfographicPage(state.infographicIndex);
    const st=$('infoRuntimeStatus'); if(st){st.textContent=`Infographic runtime v${state.frontendBuild} · READY · ${pages.length} posters · ${stats.eligible} eligible metrics`;st.className='info-runtime-status ready';}
  }catch(err){
    console.error('Infographic studio render failed',err);
    rail.innerHTML='<div class="empty-state">Infographic renderer failed to initialize. Reload once; if this persists, open Audit and check the browser console.</div>';
    stage.innerHTML=`<div class="empty-state">${esc(err?.message||'Infographic renderer error')}</div>`;
    const st=$('infoRuntimeStatus'); if(st){st.textContent=`Infographic runtime v${state.frontendBuild} · ERROR · ${err?.message||'unknown error'}`;st.className='info-runtime-status error';}
  }
}
function bindInfographicControls(){
  const map={infoPrev:()=>renderInfographicPage(state.infographicIndex-1),infoNext:()=>renderInfographicPage(state.infographicIndex+1),infoStandalone:()=>openInfographicWindow(false),infoPng:downloadCurrentInfographicPng,infoPrint:()=>openInfographicWindow(true),infoDownloadHtml:downloadInfographicHtml,infoDeckHtml:downloadFullDeckHtml,infoDeckPrint:printFullDeck,infoAllPng:exportAllInfographicPngs};
  for(const [id,fn] of Object.entries(map)){const el=$(id);if(!el)continue;el.onclick=fn;}
  const rail=$('infoPageRail');if(rail&&!rail.dataset.delegated){rail.addEventListener('click',e=>{const b=e.target.closest('[data-info-page]');if(!b)return;e.preventDefault();renderInfographicPage(Number(b.dataset.infoPage));});rail.dataset.delegated='1';}
}
function infographicDoc(title,bodyHtml,deck=false){const extra=`<style>body{margin:0;background:#eef4fb;font-family:Inter,Segoe UI,Arial,sans-serif}.standalone-wrap{padding:20px}.nw-poster{margin:0 auto}.deck-page{padding:20px;break-after:page}.deck-page:last-child{break-after:auto}@media print{.deck-page{padding:0}.nw-poster{page-break-after:always}}</style>`;return `<!doctype html><html><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/><title>${esc(title)}</title><link rel="stylesheet" href="/styles.css"/>${extra}</head><body><div class="standalone-wrap${deck?' deck':''}">${bodyHtml}</div></body></html>`;}
function currentInfographicTitle(page){if(page?.isMaster)return `${state.current?.symbol||'NEOWAVE'} Master Poster`;if(page?.isAtlas)return `${state.current?.symbol||'NEOWAVE'} Metric Atlas ${String(page.atlas_index).padStart(2,'0')}`;return `${state.current?.symbol||'NEOWAVE'} ${(page?.panels||[]).map(airPanelTitle).join(' ')}`;}
function openInfographicWindow(autoPrint=false){const stage=$('infographicStage');if(!stage||!stage.innerHTML.trim()){toast('No infographic page is available to export.','bad');return;}const fs=state.currentDetail?.fullstack||{},raw=state.currentDetail?.latest?.raw||{},pages=infographicPages(fs,raw),page=pages[state.infographicIndex]||{title:'Infographic'},title=currentInfographicTitle(page);const w=window.open('','_blank');if(!w){toast('Popup blocked by browser. Allow popups for export.','bad');return;}w.document.write(infographicDoc(title,stage.innerHTML));w.document.close();if(autoPrint){w.onload=()=>setTimeout(()=>w.print(),250);}}
function downloadInfographicHtml(){const stage=$('infographicStage');if(!stage||!stage.innerHTML.trim()){toast('No infographic page is available to download.','bad');return;}const fs=state.currentDetail?.fullstack||{},raw=state.currentDetail?.latest?.raw||{},page=infographicPages(fs,raw)[state.infographicIndex]||{},blob=new Blob([infographicDoc(currentInfographicTitle(page),stage.innerHTML)],{type:'text/html'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=`${(state.current?.symbol||'NEOWAVE').replace(/[^A-Z0-9_-]/ig,'_')}_infographic_${page.isMaster?'MASTER':page.isAtlas?`ATLAS_${String(page.atlas_index).padStart(2,'0')}`:String(page.page_number).padStart(2,'0')}.html`;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);}
function fullDeckHtml(){const fs=state.currentDetail?.fullstack||{},raw=state.currentDetail?.latest?.raw||{},detail=state.currentDetail||{},pages=infographicPages(fs,raw);return pages.map((p,i)=>`<section class="deck-page" data-deck-index="${i}">${infographicPageHtml(p,detail,fs,raw)}</section>`).join('');}
function downloadFullDeckHtml(){const body=fullDeckHtml();if(!body){toast('No infographic deck is available.','bad');return;}const title=`${state.current?.symbol||'NEOWAVE'} Full Infographic Deck`,blob=new Blob([infographicDoc(title,body,true)],{type:'text/html'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=`${(state.current?.symbol||'NEOWAVE').replace(/[^A-Z0-9_-]/ig,'_')}_FULL_INFOGRAPHIC_DECK.html`;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);}
function printFullDeck(){const body=fullDeckHtml();if(!body){toast('No infographic deck is available.','bad');return;}const w=window.open('','_blank');if(!w){toast('Popup blocked by browser. Allow popups for full-deck export.','bad');return;}w.document.write(infographicDoc(`${state.current?.symbol||'NEOWAVE'} Full Infographic Deck`,body,true));w.document.close();w.onload=()=>setTimeout(()=>w.print(),350);}
function svgEsc(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[c]));}
function svgWrap(v,max=34,lines=3){const words=String(v??'—').replace(/\s+/g,' ').trim().split(' '),out=[];let cur='';for(const w of words){if((cur+' '+w).trim().length>max&&cur){out.push(cur);cur=w;if(out.length>=lines-1)break;}else cur=(cur+' '+w).trim();}if(out.length<lines&&cur)out.push(cur);const used=out.join(' ').length;if(used<String(v??'').length&&out.length)out[out.length-1]=out[out.length-1].replace(/[.…]*$/,'')+'…';return out;}
function exportRowsForPage(page,detail={},fs={},raw={}){
  if(page?.isAtlas)return page.rows||[];
  if(page?.isMaster){const a=detail.latest||{},cov=fs.coverage||raw.fullstack_runtime?.coverage||{},cc=raw.confidence_card||{},vr=raw.forecast_record?.valuation_reference||{},manual=[
    ['market.current_price',a.price,{family:'market',status:'LOCKED',unit:'INR'}],['structural.state',a.structural_state,{family:'structural',status:'LOCKED'}],['scores.structural_confidence',a.confidence,{family:'scores',status:'LOCKED'}],['scores.data_quality',a.data_quality_score,{family:'scores',status:'LOCKED'}],['scores.evidence',a.evidence_score,{family:'scores',status:'LOCKED'}],['fullstack.coverage_pct',cov.coverage_pct,{family:'coverage',status:'COMPUTED_VALID',unit:'%'}],['fullstack.render_eligible_metrics',cov.render_eligible_metrics,{family:'coverage',status:'COMPUTED_VALID'}],['forecast.dcf_fair_value',vr.base_dcf_fair_value_per_share,{family:'research_valuation',status:'ASSESSED_VALID',unit:'INR'}],['forecast.dcf_upside_pct',vr.base_dcf_upside_pct,{family:'research_valuation',status:'ASSESSED_VALID',unit:'%'}],['forecast.wacc_pct',vr.wacc_pct,{family:'research_valuation',status:'ASSESSED_VALID',unit:'%'}],['forecast.terminal_growth_pct',vr.terminal_growth_pct,{family:'research_valuation',status:'ASSESSED_VALID',unit:'%'}],['forecast.reverse_dcf_margin_pct',vr.reverse_dcf_implied_fy31_ebitda_margin_pct,{family:'research_valuation',status:'ASSESSED_VALID',unit:'%'}],['confidence.technical',cc.technical_confirmation_score,{family:'scores',status:'COMPUTED_VALID',unit:'%'}],['confidence.execution',cc.execution_quality_score,{family:'scores',status:'COMPUTED_VALID',unit:'%'}]
  ].filter(x=>x[1]!==undefined&&x[1]!==null).map(([path,value,meta])=>({path,value,meta}));
    const extra=infographicEligibleRows(fs).filter(r=>!manual.some(m=>m.path===r.path)).slice(0,28);return [...manual,...extra];}
  const seen=new Set(),rows=[];for(const f of page?.families||[]){for(const r of airFamilyRows(f,fs,raw,page.panels||[],{query:'',limit:Infinity})){if(seen.has(r.path))continue;seen.add(r.path);rows.push(r);}}return rows;
}
function buildPosterSvg(page,detail={},fs={},raw={}){
  const rows=exportRowsForPage(page,detail,fs,raw),W=1600,cols=3,gap=24,margin=70,cardW=(W-margin*2-gap*(cols-1))/cols,cardH=128,headerH=360,rowCount=Math.ceil(Math.max(1,rows.length)/cols),H=headerH+rowCount*(cardH+gap)+180,title=page?.isMaster?'MASTER INSTITUTIONAL RESEARCH POSTER':page?.isAtlas?`${page.title||'METRIC ATLAS'} · ${page.chunk_index}/${page.chunk_total}`:(page?.panels||[]).map(airPanelTitle).join(' · ')||'NEOWAVE RESEARCH POSTER',symbol=detail.security?.symbol||'NEOWAVE',company=detail.security?.company||symbol,stateTxt=detail.latest?.structural_state||'UNRESOLVED',price=rupee(detail.latest?.price),cov=infographicCoverageStats(fs,raw);
  let cards='';rows.forEach((r,i)=>{const c=i%cols,rr=Math.floor(i/cols),x=margin+c*(cardW+gap),y=headerH+rr*(cardH+gap),label=infoHumanLabel(r.path),value=airFormatValue(r.path,r.value,r.meta||{}),status=[r.meta?.status,r.meta?.importance].filter(Boolean).join(' · ')||'RECORDED',ll=svgWrap(label,34,2),vl=svgWrap(value,28,2);cards+=`<g><rect x="${x}" y="${y}" width="${cardW}" height="${cardH}" rx="20" fill="url(#card)" stroke="#7ec9ff" stroke-opacity=".16"/><text x="${x+20}" y="${y+29}" fill="#79cfff" font-family="Arial,sans-serif" font-size="15" font-weight="700" letter-spacing="1">${ll.map((t,k)=>`<tspan x="${x+20}" dy="${k?18:0}">${svgEsc(t.toUpperCase())}</tspan>`).join('')}</text><text x="${x+20}" y="${y+72}" fill="#ffffff" font-family="Arial,sans-serif" font-size="25" font-weight="800">${vl.map((t,k)=>`<tspan x="${x+20}" dy="${k?27:0}">${svgEsc(t)}</tspan>`).join('')}</text><text x="${x+20}" y="${y+112}" fill="#9bb7d1" font-family="Arial,sans-serif" font-size="11">${svgEsc(status)}</text></g>`;});
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}"><defs><linearGradient id="bg" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#0d3765"/><stop offset=".52" stop-color="#072847"/><stop offset="1" stop-color="#04182e"/></linearGradient><linearGradient id="card" x1="0" x2="1" y1="0" y2="1"><stop offset="0" stop-color="#163f68"/><stop offset="1" stop-color="#0c2a49"/></linearGradient><linearGradient id="brand" x1="0" x2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#cceaff"/></linearGradient></defs><rect width="${W}" height="${H}" fill="url(#bg)"/><rect x="28" y="28" width="1544" height="${H-56}" rx="42" fill="none" stroke="#77c9ff" stroke-opacity=".25"/><rect x="${margin}" y="62" width="190" height="112" rx="24" fill="url(#brand)"/><text x="${margin+95}" y="132" text-anchor="middle" fill="#0c3158" font-family="Arial,sans-serif" font-size="42" font-weight="900">${svgEsc(symbol)}</text><text x="${margin+220}" y="96" fill="#7fd5ff" font-family="Arial,sans-serif" font-size="15" font-weight="700" letter-spacing="2">${svgEsc((detail.security?.exchange||'NSE')+': '+symbol)}</text><text x="${margin+220}" y="142" fill="#ffffff" font-family="Arial,sans-serif" font-size="44" font-weight="900">${svgEsc(svgWrap(company,42,1)[0])}</text><text x="${margin+220}" y="172" fill="#b9d0e3" font-family="Arial,sans-serif" font-size="14">NEOWAVE Intelligence Terminal · canonical structural authority preserved</text><text x="${margin}" y="232" fill="#ffd36b" font-family="Arial,sans-serif" font-size="14" font-weight="700" letter-spacing="2">${svgEsc(title.toUpperCase())}</text><text x="${margin}" y="275" fill="#ffffff" font-family="Arial,sans-serif" font-size="25" font-weight="800">${svgEsc(price)} · ${svgEsc(svgWrap(stateTxt,78,1)[0])}</text><text x="${margin}" y="309" fill="#a8c4dc" font-family="Arial,sans-serif" font-size="13">${svgEsc(`${rows.length} displayed metrics · ${cov.eligible} eligible metrics in complete pack · unavailable/source-gated values are not fabricated`)}</text>${cards}<line x1="${margin}" y1="${H-112}" x2="${W-margin}" y2="${H-112}" stroke="#76c9ff" stroke-opacity=".22"/><text x="${margin}" y="${H-72}" fill="#ffffff" font-family="Arial,sans-serif" font-size="16" font-weight="700">NEOWAVE COMPLETE METRICS INFOGRAPHIC PACK</text><text x="${margin}" y="${H-45}" fill="#9fb9d1" font-family="Arial,sans-serif" font-size="12">Presentation only. Supporting metrics, fundamentals and valuation cannot mutate locked structural state.</text></svg>`;
}
async function pagePngBlob(page,scale=2){const fs=state.currentDetail?.fullstack||{},raw=state.currentDetail?.latest?.raw||{},detail=state.currentDetail||{},svg=buildPosterSvg(page,detail,fs,raw),url=URL.createObjectURL(new Blob([svg],{type:'image/svg+xml;charset=utf-8'}));try{const img=await new Promise((resolve,reject)=>{const i=new Image();i.onload=()=>resolve(i);i.onerror=()=>reject(new Error('Browser could not rasterize vector poster'));i.src=url;});const W=Number(img.naturalWidth||1600),H=Number(img.naturalHeight||1200),canvas=document.createElement('canvas');canvas.width=Math.min(8192,Math.round(W*scale));canvas.height=Math.min(16384,Math.round(H*scale));const ctx=canvas.getContext('2d');ctx.fillStyle='#04182e';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(img,0,0,canvas.width,canvas.height);return await new Promise((resolve,reject)=>canvas.toBlob(b=>b?resolve(b):reject(new Error('PNG encoding failed')),'image/png'));}finally{URL.revokeObjectURL(url);}}
async function downloadCurrentInfographicPng(){const fs=state.currentDetail?.fullstack||{},raw=state.currentDetail?.latest?.raw||{},page=infographicPages(fs,raw)[state.infographicIndex];if(!page){toast('No infographic page is available.','bad');return;}try{toast('Rendering high-resolution PNG…');const blob=await pagePngBlob(page,2),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=`${(state.current?.symbol||'NEOWAVE').replace(/[^A-Z0-9_-]/ig,'_')}_${page.isMaster?'MASTER':page.isAtlas?`ATLAS_${String(page.atlas_index).padStart(2,'0')}`:`AIR_${String(page.page_number).padStart(2,'0')}`}.png`;a.click();setTimeout(()=>URL.revokeObjectURL(url),3000);toast('PNG exported.','good');}catch(e){toast(`PNG export failed: ${e.message}`,'bad');}}
async function exportAllInfographicPngs(){const fs=state.currentDetail?.fullstack||{},raw=state.currentDetail?.latest?.raw||{},pages=infographicPages(fs,raw);if(!pages.length){toast('No infographic pages are available.','bad');return;}toast(`Exporting ${pages.length} PNG pages. Browser may ask to allow multiple downloads.`);try{for(let i=0;i<pages.length;i++){const blob=await pagePngBlob(pages[i],1.5),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=`${(state.current?.symbol||'NEOWAVE').replace(/[^A-Z0-9_-]/ig,'_')}_${pages[i].isMaster?'MASTER':pages[i].isAtlas?`ATLAS_${String(pages[i].atlas_index).padStart(2,'0')}`:`AIR_${String(pages[i].page_number).padStart(2,'0')}`}.png`;a.click();setTimeout(()=>URL.revokeObjectURL(url),2500);await new Promise(r=>setTimeout(r,160));}toast(`${pages.length} PNG exports completed.`,'good');}catch(e){toast(`Batch PNG export stopped: ${e.message}`,'bad');}}

function scenarioDisplayKey(s){ const e=(s.endpoints||[]).map(x=>`${x?.index??''}:${x?.timestamp??''}:${x?.price??''}`).join('|'); return [s.candidate_id||'',s.pattern_family||'',s.timeframe||'',e].join('::'); }
function scenarioWaveLabels(s){ const fam=String(s?.pattern_family||'').toUpperCase(); const m=s?.wave_map; if(m&&Array.isArray(m.labels)&&m.labels.length)return m.labels; const n=Number(s?.leg_count||s?.wave_map?.leg_count||s?.endpoints?.length-1||0); if(fam==='IMPULSE')return Array.from({length:Math.min(5,n)},(_,i)=>`W${i+1}`); if(['ZIGZAG','FLAT'].includes(fam))return ['A','B','C'].slice(0,n); if(fam==='TRIANGLE')return ['A','B','C','D','E'].slice(0,n); if(fam==='DIAMETRIC')return ['A','B','C','D','E','F','G'].slice(0,n); if(fam==='SYMMETRICAL')return ['A','B','C','D','E','F','G','H','I'].slice(0,n); return ['W','X','Y','X2','Z'].slice(0,n).concat(Array.from({length:Math.max(0,n-5)},(_,i)=>`L${i+6}`)); }
function scenarioWavePoints(s){
  const legs=Array.isArray(s?.wave_map?.legs)&&s.wave_map.legs.length?s.wave_map.legs.filter(x=>x&&typeof x==='object'):[];
  if(legs.length){
    const first=legs[0]?.start&&typeof legs[0].start==='object'?{...legs[0].start,label:'START',ordinal:0}:null;
    return [first,...legs.map((leg,i)=>leg?.end&&typeof leg.end==='object'?{...leg.end,label:String(leg.label||`L${i+1}`),ordinal:i+1}:null)].filter(Boolean);
  }
  const eps=Array.isArray(s?.endpoints)?s.endpoints:[];
  const labels=scenarioWaveLabels(s);
  return eps.filter(x=>x&&typeof x==='object').map((ep,i)=>({...ep,label:i?String(labels[i-1]||`P${i}`):'START',ordinal:i}));
}
function scenarioWaveLegs(s){
  const legs=Array.isArray(s?.wave_map?.legs)&&s.wave_map.legs.length?s.wave_map.legs.filter(x=>x&&typeof x==='object'):[];
  if(legs.length)return legs;
  const eps=Array.isArray(s?.endpoints)?s.endpoints:[]; const labels=scenarioWaveLabels(s);
  return eps.slice(0,-1).map((start,i)=>({label:String(labels[i]||`L${i+1}`),start,end:eps[i+1]}));
}
function scenarioTimeText(v){
  const raw=String(v??'').trim(); if(!raw)return 'TIME UNAVAILABLE';
  return raw.replace('T',' ').replace(/\.\d{1,6}(?=[+Z]|$)/,'');
}
function scenarioPriceText(v){ const n=Number(v); return Number.isFinite(n)?`₹${n.toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2})}`:'PRICE UNAVAILABLE'; }
function scenarioWaveLedgerMarkup(s){
  const rows=scenarioWaveLegs(s);
  if(!rows.length)return '<div class="scenario-wave-ledger-empty">No canonical wave price/time coordinates recorded.</div>';
  return `<div class="scenario-wave-ledger"><div class="scenario-wave-ledger-head"><span>WAVE</span><span>START · PRICE / TIME</span><span>END · PRICE / TIME</span></div>${rows.slice(0,20).map((leg,i)=>{const a=leg.start&&typeof leg.start==='object'?leg.start:{};const b=leg.end&&typeof leg.end==='object'?leg.end:{};return `<div class="scenario-wave-ledger-row"><b>${esc(String(leg.label||`L${i+1}`))}</b><span>${esc(scenarioPriceText(a.price??a.value))}<small>${esc(scenarioTimeText(a.timestamp||a.date||a.time))}</small></span><span>${esc(scenarioPriceText(b.price??b.value))}<small>${esc(scenarioTimeText(b.timestamp||b.date||b.time))}</small></span></div>`}).join('')}</div>`;
}
function scenarioWaveChipLegSummary(s){
  const rows=scenarioWaveLegs(s);
  if(!rows.length)return '<small class="scenario-wave-chip-coordinate-summary">No canonical wave-leg coordinates attached.</small>';
  return `<small class="scenario-wave-chip-coordinate-summary">${rows.map((leg,i)=>{const end=leg.end&&typeof leg.end==='object'?leg.end:{};const label=String(leg.label||`L${i+1}`);return `${esc(label)} ${esc(scenarioPriceText(end.price??end.value))} @ ${esc(scenarioTimeText(end.timestamp||end.date||end.time))}`}).join(' · ')}</small>`;
}
function scenarioWaveChipLegDetails(s){
  const rows=scenarioWaveLegs(s);
  if(!rows.length)return '<p class="muted">No canonical wave price/time coordinates recorded.</p>';
  return `<details class="scenario-wave-chip-details"><summary>Open every leg's price + occurrence time (${rows.length})</summary><div class="scenario-wave-ledger">${rows.slice(0,20).map((leg,i)=>{const a=leg.start&&typeof leg.start==='object'?leg.start:{};const b=leg.end&&typeof leg.end==='object'?leg.end:{};return `<div class="scenario-wave-ledger-row"><b>${esc(String(leg.label||`L${i+1}`))}</b><span>${esc(scenarioPriceText(a.price??a.value))}<small>${esc(scenarioTimeText(a.timestamp||a.date||a.time))}</small></span><span>${esc(scenarioPriceText(b.price??b.value))}<small>${esc(scenarioTimeText(b.timestamp||b.date||b.time))}</small></span></div>`}).join('')}</div></details>`;
}
function normalizedScenarioRows(items){ const seen=new Map(),dupes=[]; for(const raw of (Array.isArray(items)?items:[])){ const s={...raw}; const key=scenarioDisplayKey(s); if(seen.has(key)){dupes.push(s); continue;} s._displayKey=key; seen.set(key,s); } return {rows:[...seen.values()],duplicateCount:dupes.length}; }
function scenarioWaveFingerprint(s){
  const family=String(s?.pattern_family||'UNKNOWN').toUpperCase();
  const tf=String(s?.timeframe||s?.source_timeframe||'').toUpperCase();
  const legs=scenarioWaveLegs(s);
  const coords=legs.map(leg=>[leg.label,leg.start?.timestamp||leg.start?.date||'',Number(leg.start?.price??leg.start?.value),leg.end?.timestamp||leg.end?.date||'',Number(leg.end?.price??leg.end?.value)].join(':')).join('|');
  return `${family}::${tf}::${coords}`;
}
function scenarioWaveMapKey(s){return `WAVEMAP::${scenarioWaveFingerprint(s)}`;}
function renderScenarioWaveToolbar(items){
  const targets=['scenarioWaveToolbar','scenarioWaveToolbarExpanded','scenarioWaveToolbarFullscreen'].map($).filter(Boolean); if(!targets.length)return;
  const base=normalizedScenarioRows(items); const byGeometry=new Map(); let geometryDuplicates=0;
  for(const s of base.rows){
    if(String(s.classification||'').toUpperCase()==='REJECTED')continue;
    const key=scenarioWaveMapKey(s); if(byGeometry.has(key)){geometryDuplicates++;continue;} byGeometry.set(key,{...s,_waveMapKey:key});
  }
  const candidates=[...byGeometry.values()]; const duplicateCount=base.duplicateCount+geometryDuplicates;
  if(state.scenarioWaveSelection===null){state.scenarioWaveSelection=new Set(candidates.map(s=>s._waveMapKey));}
  else state.scenarioWaveSelection=new Set([...state.scenarioWaveSelection].filter(k=>candidates.some(s=>s._waveMapKey===k)));
  const allActive=candidates.length && candidates.every(s=>state.scenarioWaveSelection.has(s._waveMapKey));
  const chips=candidates.map((s,i)=>{const fam=String(s.pattern_family||'').toUpperCase();const labels=scenarioWaveLabels(s);const pts=scenarioWavePoints(s);const terminal=pts.length?pts[pts.length-1]:null;const terminalText=terminal?`${scenarioPriceText(terminal.price??terminal.value)} · ${scenarioTimeText(terminal.timestamp||terminal.date||terminal.time)}`:'Terminal coordinate unavailable';const on=state.scenarioWaveSelection.has(s._waveMapKey);return `<article class="scenario-wave-chip-wrap"><button class="scenario-wave-chip ${on?'on':''}" data-scenario-wave="${esc(s._waveMapKey)}"><span>${esc(s.classification||`RANK ${s.rank??i+1}`)}</span><b>${esc(fam||'SCENARIO')}</b><small>${labels.length?esc(labels.join(' · ')):'NO WAVE MAP'}</small>${scenarioWaveChipLegSummary(s)}<small class="scenario-wave-chip-terminal">TERMINAL ${esc(terminalText)}</small></button>${scenarioWaveChipLegDetails(s)}</article>`}).join('');
  const markup=`<div class="scenario-wave-head"><div><span class="micro-label">SCENARIO WAVE MAP</span><b>Unique provisional wave maps · per-leg prices and occurrence times expandable</b><small>Each distinct geometry is retained; identical geometry records are collapsed. Scenario-local display only · never certification.</small></div><div class="scenario-wave-actions"><button class="ghost-btn" data-scenario-wave-all>${allActive?'Hide All':'Show All'}</button><label><input data-scenario-wave-toggle type="checkbox" ${state.scenarioWaveDisplay?'checked':''}/> Chart overlay</label></div></div><div class="scenario-wave-chips">${chips||'<span class="muted">No non-rejected scenario wave maps recorded.</span>'}</div>${duplicateCount?`<div class="scenario-wave-note">${duplicateCount} duplicate scenario/map record${duplicateCount===1?'':'s'} collapsed from the presentation view; raw registry remains unchanged.</div>`:''}`;
  targets.forEach(el=>{el.innerHTML=markup;el.querySelectorAll('[data-scenario-wave]').forEach(btn=>btn.onclick=()=>{const k=btn.dataset.scenarioWave;if(state.scenarioWaveSelection.has(k))state.scenarioWaveSelection.delete(k);else state.scenarioWaveSelection.add(k);renderScenarioWaveToolbar(items);drawStockChart();}); const all=el.querySelector('[data-scenario-wave-all]'); if(all)all.onclick=()=>{if(allActive)state.scenarioWaveSelection=new Set();else state.scenarioWaveSelection=new Set(candidates.map(s=>s._waveMapKey));renderScenarioWaveToolbar(items);drawStockChart();}; const toggle=el.querySelector('[data-scenario-wave-toggle]'); if(toggle)toggle.onchange=()=>{state.scenarioWaveDisplay=toggle.checked;targets.forEach(t=>{const o=t.querySelector('[data-scenario-wave-toggle]');if(o)o.checked=state.scenarioWaveDisplay;});drawStockChart();};});
}
function mfeScenarioSummaryMarkup(s){ const mfe=s?.mfe_15m||{}; const res=mfe?.scenario_resolution||{}; const b=res?.roles?.PRIMARY; if(!b)return ''; const target=b.target&&Number.isFinite(Number(b.target.low))?`${scenarioPriceText(b.target.low)}–${scenarioPriceText(b.target.high)}`:'—'; const inv=b.invalidation_zone&&Number.isFinite(Number(b.invalidation_zone.low))?`${scenarioPriceText(b.invalidation_zone.low)}–${scenarioPriceText(b.invalidation_zone.high)}`:'—'; const pct=Number.isFinite(Number(b.probability))?`${Number(b.probability).toFixed(0)}%`:'—'; return `<div class="scenario-mfe-mini"><div><span>MFE-15M PRIMARY</span><b>${esc(String(pct))} · ${esc(String(b.structural_status||'PROVISIONAL'))}</b></div><div><span>CURRENT LEG</span><b>${esc(String(b.current_leg||'—'))}</b></div><div><span>NEXT EVENT</span><b>${esc(String(b.next_event||'—').replaceAll('_',' '))}</b></div><div><span>TARGET · INVALIDATION</span><b>${esc(String(target))} · ${esc(String(inv))}</b></div></div>`; }
function runtimeOutputFilename(kind){ const map={report:'LOCAL_NEOWAVE_DETAILED_REPORT.md',pine:'TRADINGVIEW_NEOWAVE_SCENARIOS_V6.pine',chatgpt:'CHATGPT_SCENARIO_MIN.json',pineSelected:$('pineScriptChoice')?.value||'TRADINGVIEW_NEOWAVE_SCENARIOS_V6.pine'};return map[kind]||kind; }
async function downloadRuntimeOutput(kind){ const id=state.currentDetail?.latest?.id;if(!id){toast('No current analysis is loaded.','bad');return;} const fn=runtimeOutputFilename(kind);try{const res=await fetch(`/api/analyses/${encodeURIComponent(id)}/runtime-output/${encodeURIComponent(fn)}`,{cache:'no-store'});if(!res.ok)throw new Error(`HTTP ${res.status}`);const blob=await res.blob(),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=fn;a.click();setTimeout(()=>URL.revokeObjectURL(url),1500);toast(`${kind.toUpperCase()} output downloaded.`,'good');}catch(e){toast(`Runtime output unavailable: ${e.message}`,'bad');}}
async function loadDetailedRuntimeReport(){ const id=state.currentDetail?.latest?.id,out=$('detailedRuntimeReport');if(!id||!out){toast('No current analysis is loaded.','bad');return;}out.textContent='Loading local runtime report…';try{const r=await fetch(`/api/analyses/${encodeURIComponent(id)}/runtime-output/${encodeURIComponent(runtimeOutputFilename('report'))}`,{cache:'no-store'});if(!r.ok)throw new Error(`HTTP ${r.status}`);out.textContent=await r.text();}catch(e){out.textContent=`Report unavailable: ${e.message}`;toast(e.message,'bad');}}
async function loadSelectedPineScript(){const id=state.currentDetail?.latest?.id,fn=runtimeOutputFilename('pineSelected'),box=$('pineScriptSourceBox'),meta=$('pineScriptSourceMeta');if(!id||!box){toast('No current analysis is loaded.','bad');return;}box.value='Loading Pine source…';try{const r=await fetch(`/api/analyses/${encodeURIComponent(id)}/runtime-output/${encodeURIComponent(fn)}?view=1`,{cache:'no-store'});if(!r.ok)throw new Error(`HTTP ${r.status}`);const source=await r.text();box.value=source;if(meta)meta.textContent=`${fn} · ${source.length.toLocaleString()} characters · loaded from current analysis artifacts · native TradingView compile status is not inferred`;toast('Pine source loaded. You can copy it directly.','good');}catch(e){box.value='';if(meta)meta.textContent=`Source unavailable: ${e.message}`;toast(`Pine source unavailable: ${e.message}`,'bad');}}
async function copySelectedPineScript(){const box=$('pineScriptSourceBox');if(!box)return;if(!box.value.trim()||box.value.startsWith('Loading Pine source'))await loadSelectedPineScript();const value=$('pineScriptSourceBox')?.value||'';if(!value.trim()||value.startsWith('Loading Pine source'))return;try{await navigator.clipboard.writeText(value);toast('Pine source copied to clipboard.','good');}catch(e){box.focus();box.select();toast('Clipboard permission unavailable. Source is selected; press Ctrl+C.','bad');}}

function copyChatgptScenario(){ const v=$('chatgptScenarioMin')?.value||'';if(!v)return; navigator.clipboard?.writeText(v).then(()=>toast('Compact scenario JSON copied to clipboard.','good')).catch(()=>toast('Clipboard unavailable. Select and copy the JSON manually.','bad')); }
function renderRuntimeOutputs(raw={}){ const ro=raw?.runtime_outputs||{};const txt=String(ro.chatgpt_scenario_min||'');const box=$('chatgptScenarioMin');if(box)box.value=txt;const meta=$('chatgptScenarioMeta');if(meta)meta.textContent=txt?`${txt.length}/999 characters · top 3 scenarios · presentation-only · structural mutation forbidden`:'Compact top-3 scenario JSON was not emitted.'; }
function currentMinorCandidatePayload(raw={}) {
  const roots = [
    raw?.subwave_analysis,
    raw?.runtime_core_result?.subwave_analysis,
    raw?.families?.subwave_analysis,
    raw?.dashboard_data?.subwave_analysis,
    raw?.dashboard_data?.families?.subwave_analysis,
    raw?.runtime_core_result?.families?.subwave_analysis,
    raw?.SUBWAVE_ANALYSIS,
  ];
  for (const root of roots) {
    const minor = root?.current_leg_structural_candidates;
    if (minor && Array.isArray(minor.candidates)) return minor;
  }
  const direct = [raw?.current_leg_structural_candidates, raw?.runtime_core_result?.current_leg_structural_candidates]
    .find(x => x && Array.isArray(x.candidates));
  return direct || null;
}
function mfeMinorCandidateMarkup(minor, tf, expanded=false) {
  const rows = Array.isArray(minor?.candidates) ? minor.candidates.filter(x => x && typeof x === 'object') : [];
  const displayPolicy = minorCandidateDisplayPolicy(rows);
  const historicalOnly = Boolean(minor?.historical_only) || String(minor?.status||'').startsWith('HISTORICAL_ONLY');
  const rowsSorted = [...rows].sort(minorCandidateSort);
  const families = ['ZIGZAG','FLAT','DOUBLE_CORRECTION','TRIPLE_CORRECTION','TRIANGLE','DIAMETRIC','SYMMETRICAL'];
  const familyNames = {ZIGZAG:'Zigzag A-B-C',FLAT:'Flat A-B-C',DOUBLE_CORRECTION:'Double correction W-X-Y',TRIPLE_CORRECTION:'Triple correction W-X-Y-X-Z',TRIANGLE:'Triangle A-B-C-D-E',DIAMETRIC:'Diametric A-B-C-D-E-F-G',SYMMETRICAL:'Symmetrical A-B-C-D-E-F-G-H-I'};
  const best = displayPolicy.surfaced;
  const shortCards = best.map(c => {
    const fam=String(c.pattern_family||'UNKNOWN').toUpperCase();
    const adj=String(c.adjudication?.status||'UNDERDETERMINED').replaceAll('_',' ');
    const geom=String(c.geometry_audit?.status||'NOT EVALUATED').replaceAll('_',' ');
    const weight=minorCandidateWeight(c); const pct=weight!==null?`${weight.toFixed(2)}% relative weight`:'weight unavailable';
    const waves=(Array.isArray(c.waves)?c.waves:[]).map(w=>`${String(w.label||'?')}: ${scenarioPriceText(w.start?.price)} → ${scenarioPriceText(w.end?.price)}`).join(' · ');
    const proj=c.micro_leg_forecast?.candidate_completion_projection||{};
    const target=historicalOnly?'WITHHELD · STALE 15M SOURCE':proj.target&&Number.isFinite(Number(proj.target.low))?`${scenarioPriceText(proj.target.low)}–${scenarioPriceText(proj.target.high)}`:`Target withheld (${String(proj.status||'UNAVAILABLE').replaceAll('_',' ').toLowerCase()})`;
    return `<article class="mfe-minor-family ${historicalOnly?'is-historical-only':''}" tabindex="0" role="button" data-minor-candidate-open="${esc(String(c.candidate_id||'UNASSIGNED'))}" title="Click or press Enter to inspect this candidate full-screen"><div class="mfe-minor-family-head"><b>${esc(familyNames[fam]||fam)}</b><span>${esc(pct)}</span></div><div class="mfe-minor-family-meta"><code>${esc(String(c.candidate_id||'UNASSIGNED'))}</code><span>${esc(adj)} · geometry ${esc(geom)}</span></div><p>${esc(waves||'Wave endpoints unavailable')}</p><small>${historicalOnly?'Historical wave map only. Refresh 15M OHLC to enable target/time forecasts.':`Terminal envelope: ${target} · 15M-source candidate · not certified`}</small></article>`;
  }).join('');
  const details = rowsSorted.map(c => {
    const fam=String(c.pattern_family||'UNKNOWN').toUpperCase();
    const adj=String(c.adjudication?.status||'UNDERDETERMINED').replaceAll('_',' ');
    const geom=String(c.geometry_audit?.status||'NOT EVALUATED').replaceAll('_',' ');
    const weight=minorCandidateWeight(c); const pct=weight!==null?`${weight.toFixed(2)}%`:'N/A';
    const form=String(c.display_form||({ZIGZAG:'A-B-C',FLAT:'A-B-C',DOUBLE_CORRECTION:'W-X-Y',TRIPLE_CORRECTION:'W-X-Y-X-Z',TRIANGLE:'A-B-C-D-E',DIAMETRIC:'A-B-C-D-E-F-G',SYMMETRICAL:'A-B-C-D-E-F-G-H-I'}[fam]||fam));
    const waves=(Array.isArray(c.waves)?c.waves:[]).map(w=>{
      const a=w.start||{}, b=w.end||{};
      return `<div class="mfe-minor-wave"><b>${esc(String(w.label||'?'))}</b><span>${esc(scenarioPriceText(a.price))}<small>${esc(scenarioTimeText(a.timestamp||a.date))}</small></span><i>→</i><span>${esc(scenarioPriceText(b.price))}<small>${esc(scenarioTimeText(b.timestamp||b.date))}</small></span></div>`;
    }).join('');
    const proj=c.micro_leg_forecast?.candidate_completion_projection||{};
    const target=historicalOnly?'WITHHELD · STALE 15M SOURCE':proj.target&&Number.isFinite(Number(proj.target.low))?`${scenarioPriceText(proj.target.low)}–${scenarioPriceText(proj.target.high)}`:'WITHHELD / UNAVAILABLE';
    const tw=proj.time_window||{};
    const inv=historicalOnly?'WITHHELD · STALE SOURCE':proj.invalidation&&Number.isFinite(Number(proj.invalidation.price))?scenarioPriceText(proj.invalidation.price):'UNAVAILABLE';
    const nested=c.nested_hypothesis_audit||{};
    const nestedRows=(Array.isArray(nested.slots)?nested.slots:[]).flatMap(slot=>(Array.isArray(slot?.candidate_alternatives)?slot.candidate_alternatives:[]));
    const nestedText=nestedRows.length?`${nestedRows.length} nested hypotheses generated`:String(nested.status||'nested alternatives unavailable').replaceAll('_',' ');
    return `<article class="mfe-minor-candidate" tabindex="0" role="button" data-minor-candidate-open="${esc(String(c.candidate_id||'UNASSIGNED'))}" title="Click or press Enter to inspect this candidate full-screen"><div class="mfe-minor-candidate-head"><span>RANK ${esc(String(c.rank??'—'))} · ${esc(fam)} · ${esc(form)}</span><b>${esc(pct)} relative weight</b></div><code>${esc(String(c.candidate_id||'UNASSIGNED'))}</code><div class="mfe-minor-candidate-status">${esc(adj)} · geometry ${esc(geom)} · calibration ${esc(String(c.calibration_status||'NOT CALIBRATED').replaceAll('_',' '))}</div><div class="mfe-minor-waves">${waves||'<span class="muted">No valid drawable endpoint pairs supplied.</span>'}</div><div class="mfe-minor-forecast"><span>Pattern-conditioned terminal envelope</span><b>${esc(target)}</b><small>ETA ${esc(String(tw.start||'WITHHELD'))} → ${esc(String(tw.end||'WITHHELD'))} · invalidation ${esc(inv)}</small><small>${esc(nestedText)} · no certification / no Level Lock authority</small></div></article>`;
  }).join('');
  const status=String(minor?.status||'CANDIDATE_SET_NOT_AVAILABLE').replaceAll('_',' ');
  const source=String(minor?.candidate_source_timeframe||minor?.source_timeframe||'UNAVAILABLE');
  const parentTf=String(minor?.parent_timeframe||'UNRESOLVED');
  const sourceAudit=minor?.source_trace_audit&&typeof minor.source_trace_audit==='object'?minor.source_trace_audit:{};
  const freshness=minor?.source_data_freshness&&typeof minor.source_data_freshness==='object'?minor.source_data_freshness:{};
  const reason=String(sourceAudit.reason||freshness.reason||minor?.historical_only_reason||minor?.reason||'No source-gate reason was recorded.');
  const familyAudit=Array.isArray(minor?.family_generation_audit)?minor.family_generation_audit:[];
  const familyOrder=[['ZIGZAG','A-B-C'],['FLAT','A-B-C'],['DOUBLE_CORRECTION','W-X-Y'],['TRIPLE_CORRECTION','W-X-Y-X-Z'],['TRIANGLE','A-B-C-D-E'],['DIAMETRIC','A-B-C-D-E-F-G'],['SYMMETRICAL','A-B-C-D-E-F-G-H-I']];
  const generationAttempted=Boolean(sourceAudit.generation_attempted??minor?.candidate_generation?.generation_attempted);
  const familyRows=familyOrder.map(([name,form])=>familyAudit.find(x=>String(x.pattern_family||'').toUpperCase()===name)||({pattern_family:name,display_form:form,family_status:generationAttempted?'NOT_GENERATED_NO_FAMILY_RESULT':'NOT_GENERATED_SOURCE_NOT_ELIGIBLE',generated_candidate_count:0,returned_candidate_count:0,reason:generationAttempted?'Generator completed without emitting a family-level audit row; treat this as a release integrity defect.':reason}));
  const familyGateRows=familyRows.map(x=>`<div class="minor-family-audit-row"><b>${esc(String(x.pattern_family||'UNKNOWN'))} · ${esc(String(x.display_form||''))}</b><span>${esc(String(x.family_status||'NOT_REPORTED').replaceAll('_',' '))}</span><span>Generated ${esc(String(x.generated_candidate_count??0))} · returned ${esc(String(x.returned_candidate_count??0))} · rejected ${esc(String(x.rejected_geometry_count??0))}</span><small>${esc(String(x.reason||'No family-specific reason supplied.'))}</small></div>`).join('');
  const noRowsContent=minor
    ? `<div class="empty-state"><b>0 hypotheses generated after evaluating the attached source.</b><p>Source gate: ${esc(status)}. Candidate source: ${esc(source)} · parent timeframe: ${esc(parentTf)}. ${esc(reason)}</p><p>Candidate generation attempted: ${esc(String(sourceAudit.generation_attempted??minor?.candidate_generation?.generation_attempted??'NOT RECORDED'))}. Connected swings evaluated: ${esc(String(minor?.connected_swing_count??'NOT EVALUATED'))}.</p>${familyGateRows?`<div class="minor-family-audit-list"><h4>Family-by-family generation audit</h4>${familyGateRows}</div>`:''}<p>Higher-timeframe substitution is forbidden. MFE reconciliation status is independent of the 15M corrective-candidate registry.</p></div>`
    : `<div class="empty-state">No minor corrective candidate registry is attached to the analysis payload. This is a payload-transport problem, not evidence that candidate families were rejected. Inspect the source report/manifest and rerun if the registry should be present.</div>`;
  const content=rows.length?`${shortCards}<details class="mfe-minor-all" ${expanded?'open':''}><summary>FULL AUDIT REGISTRY · ${rows.length} records (expand/collapse)</summary><p class="muted">Default cards use retained-set relative weight strictly greater than 7%, or the top three non-rejected candidates when none qualify. The complete registry is preserved here.</p><div class="mfe-minor-candidate-list">${details}</div></details>`:noRowsContent;
  return `<section class="mfe-minor-candidates"><div class="mfe-minor-head"><div><span class="micro-label">MINOR CORRECTIVE CANDIDATES · SHARED 15M SOURCE REGISTRY</span><b>${esc(String(rows.length))} hypotheses · ${esc(String(displayPolicy.surfaced.length))} shortlisted · candidate source ${esc(source)} · parent TF ${esc(parentTf)}</b><small>Separate, non-certifying candidate set. These family weights are not included in the MFE branch-resolution denominator.</small>${historicalOnly?`<p class="minor-stale-source-warning"><b>HISTORICAL GEOMETRY ONLY · CURRENT FORECASTS BLOCKED.</b> ${esc(reason)} Refresh 15M OHLC to enable current child-wave projections.</p>`:''}</div><span class="badge">${esc(status)}</span></div><div class="mfe-minor-family-grid">${content}</div></section>`;
}
function renderMfe15mPanel(raw={}){
  const el=$("mfe15mPanel"); if(!el)return;
  const mtf=raw?.mfe_mtf || raw?.families?.mfe_mtf || raw?.dashboard_data?.families?.mfe_mtf || raw?.runtime_core_result?.families?.mfe_mtf || {};
  let tfMap=mtf?.timeframes||{};
  const legacy=raw?.mfe_15m || raw?.families?.mfe_15m || raw?.dashboard_data?.families?.mfe_15m || raw?.runtime_core_result?.families?.mfe_15m || {};
  if(!Object.keys(tfMap).length && legacy?.timeframe){ tfMap={ [String(legacy.timeframe).toUpperCase()]: legacy }; }
  const timeframes=["15M","1H","3H","1D"];
  const available=timeframes.filter(tf=>tfMap?.[tf]);
  const minor=currentMinorCandidatePayload(raw);
  if(!available.length && !legacy?.scenario_resolution?.status && !minor){el.innerHTML="";return;}
  const tfMarkup=(tf,out)=>{
    const resolution=out?.scenario_resolution||{}; const roles=resolution?.roles||{}; const candidateMarkup=mfeMinorCandidateMarkup(minor,tf,false);
    const status=String(out?.status||"LIMITED").replaceAll("_"," ");
    const cards=[roles.PRIMARY,roles.ALTERNATE,roles.INVALIDATION_THIRD_BRANCH].filter(Boolean).map(b=>{
      const role=String(b.role||"BRANCH").replaceAll("_"," ");
      const pct=Number.isFinite(Number(b.probability))?`${Number(b.probability).toFixed(0)}%`:'NOT SCORED';
      const target=b.target&&Number.isFinite(Number(b.target.low))?`${scenarioPriceText(b.target.low)}–${scenarioPriceText(b.target.high)}`:'—';
      const inv=b.invalidation_zone&&Number.isFinite(Number(b.invalidation_zone.low))?`${scenarioPriceText(b.invalidation_zone.low)}–${scenarioPriceText(b.invalidation_zone.high)}`:'—';
      const time=b.time_window?.text||'TIME UNAVAILABLE';
      const covered=Array.isArray(b.covered_scenarios)&&b.covered_scenarios.length?b.covered_scenarios.join(', '):b.scenario_id||'—';
      const geom=Array.isArray(b.micro_wave_points)?b.micro_wave_points.length:0;
      return `<article class="mfe-branch ${role.toLowerCase().replaceAll(' ','-')}" tabindex="0" role="button" data-minor-candidate-open="${esc(String(b.scenario_id||`${tf}-${role}`))}" title="Click or press Enter to inspect this forecast full-screen"><span class="micro-label">${esc(role)}</span><div class="mfe-percent">${esc(pct)}</div><div class="mfe-grid"><div><span>Structural Scenario</span><b>${esc(String(b.scenario_id||'—'))} · ${esc(String(b.structural_status||'PROVISIONAL'))}</b></div><div><span>Covered Scenarios</span><b>${esc(String(covered))}</b></div><div><span>Current Leg</span><b>${esc(String(b.current_leg||'—'))}</b></div><div><span>Next Event</span><b>${esc(String(b.next_event||'—').replaceAll('_',' '))}</b></div><div><span>Target Zone</span><b>${esc(target)}</b></div><div><span>Invalidation Zone</span><b>${esc(inv)}</b></div><div><span>Time Window</span><b>${esc(time)}</b></div><div><span>Trigger</span><b>${esc(String(b.trigger||b.invalidation_trigger||b.confirmation_trigger||'—'))}</b></div><div><span>Micro Wave Points</span><b>${esc(String(geom))} price/time points</b></div></div></article>`;
    }).join('');
    return `<section class="mfe-mtf-timeframe"><div class="mfe-mtf-head"><div><span class="micro-label">${esc(tf)} MFE</span><b>${esc(status)}</b></div><span class="badge">${esc(String(resolution?.probability_sum??0))}% RESOLVED · STRUCTURAL MFE ROLES</span></div><div class="mfe-branch-grid">${cards||'<div class="empty-state">No active MFE role resolution for this timeframe. The independent 15M-source candidate set remains available below and is not suppressed by this MFE status.</div>'}</div>${candidateMarkup}</section>`;
  };
  const body=available.map(tf=>tfMarkup(tf,tfMap[tf])).join('');
  const active=Array.isArray(mtf.active_timeframes)?mtf.active_timeframes:available;
  el.innerHTML=`<section class="full-panel liquid-glass-strong mfe15m-panel"><div class="panel-head"><div><span class="micro-label">MFE-MTF · 15M-FIRST MULTI-TIMEFRAME MICRO ANALYSIS</span><h3>15M · 1H · 3H · 1D scenarios with target + invalidation zones and corrective alternatives</h3><p class="muted">MFE PRIMARY/ALTERNATE role weights are structurally ranked MFE branches. The independently generated 15M minor Zigzag, Flat, Double/Triple Correction, Triangle, Diametric and Symmetrical registry is displayed separately inside each active timeframe panel; all panels reference the same source registry, weights never enter the MFE role denominator, and none of its counts are certified.</p></div><div class="chart-head-actions"><span class="badge">${esc(String(active.length))} TF ACTIVE</span><span class="badge">CANDIDATE EVIDENCE ONLY</span></div></div><div class="mfe-meta"><span>ACTIVE TIMEFRAMES <b>${esc(active.join(' · ')||'NONE')}</b></span><span>METHOD <b>${esc(String(mtf?.engine||'MFE-MTF-1.0'))}</b></span><span>CALIBRATION <b>${esc(String(mtf?.timeframes?.['15M']?.calibration_status||legacy.calibration_status||'UNSPECIFIED').replaceAll('_',' '))}</b></span><span>INVALIDATION ZONES <b>ENABLED</b></span></div>${body||'<div class="empty-state">MFE-MTF role outputs unavailable. The independent 15M candidate registry is preserved separately.</div>'}<div class="mfe-footer"><span>Candidate targets are provisional ranges; withheld targets stay withheld. MFE resolution is not candidate-family calibration.</span><span>Structural mutation: <b>FORBIDDEN</b></span></div></section>`;
  bindMinorCandidateCards(el);
}
function minorCandidateWeight(c){
  const value=c?.candidate_probability_pct??c?.retained_set_relative_weight_pct;
  const n=Number(value); return Number.isFinite(n)?n:null;
}
function minorCandidateRejected(c){
  const a=String(c?.adjudication?.status||'').toUpperCase();
  const g=String(c?.geometry_audit?.status||'').toUpperCase();
  return a.includes('REJECTED')||a.startsWith('FAIL')||g.startsWith('FAIL')||g.startsWith('REJECT');
}
function minorCandidateSort(a,b){
  const wa=minorCandidateWeight(a),wb=minorCandidateWeight(b);
  return (wb??-1)-(wa??-1)||(Number(a?.rank)||999999)-(Number(b?.rank)||999999)||String(a?.candidate_id||'').localeCompare(String(b?.candidate_id||''));
}
function minorCandidateDisplayPolicy(rows){
  const ordered=[...rows].sort(minorCandidateSort);
  const nonRejected=ordered.filter(c=>!minorCandidateRejected(c));
  const pool=nonRejected.length?nonRejected:ordered;
  // Rejected geometry remains in audit even if all candidates are rejected.
  const qualified=nonRejected.length?pool.filter(c=>minorCandidateWeight(c)!==null&&minorCandidateWeight(c)>7):[];
  const fallback=qualified.length===0;
  const surfaced=fallback?pool.slice(0,3):qualified;
  const ids=new Set(surfaced.map(c=>String(c.candidate_id||'')));
  return {ordered,surfaced,remainder:ordered.filter(c=>!ids.has(String(c.candidate_id||''))),fallback,auditOnly:nonRejected.length===0};
}
function minorCorrectiveScenarioCardsMarkup(raw={}) {
  const minor=currentMinorCandidatePayload(raw);
  const rows=Array.isArray(minor?.candidates)?minor.candidates.filter(x=>x&&typeof x==='object') : [];
  if(!rows.length) {
    if(!minor) return `<section class="minor-corrective-scenarios"><div class="minor-corrective-head"><div><span class="micro-label">MINOR CORRECTIVE SCENARIOS</span><h3>Candidate payload missing</h3><p>No candidate registry is attached. This is a payload-transport/runtime artifact issue, not evidence that candidate families were rejected.</p></div></div></section>`;
    const stat=String(minor.status||'NO_CANDIDATES').replaceAll('_',' '), source=String(minor.candidate_source_timeframe||minor.source_timeframe||'UNKNOWN'), parent=String(minor.parent_timeframe||'UNRESOLVED'), gate=minor.source_trace_audit||{}, fresh=minor.source_data_freshness||{}, gen=minor.candidate_generation||{};
    const order=[['ZIGZAG','A-B-C'],['FLAT','A-B-C'],['DOUBLE_CORRECTION','W-X-Y'],['TRIPLE_CORRECTION','W-X-Y-X-Z'],['TRIANGLE','A-B-C-D-E'],['DIAMETRIC','A-B-C-D-E-F-G'],['SYMMETRICAL','A-B-C-D-E-F-G-H-I']], audit=Array.isArray(minor.family_generation_audit)?minor.family_generation_audit:[];
    const auditRows=order.map(([fam,form])=>{const a=audit.find(x=>String(x.pattern_family||'').toUpperCase()===fam)||{};return `<div class="minor-family-audit-row"><b>${esc(fam)} · ${esc(form)}</b><span>${esc(String(a.family_status||'NOT_GENERATED_SOURCE_NOT_ELIGIBLE').replaceAll('_',' '))}</span><span>Generated ${esc(String(a.generated_candidate_count??0))} · returned ${esc(String(a.returned_candidate_count??0))}</span><small>${esc(String(a.reason||gate.reason||fresh.reason||'Family-level reason was not supplied.'))}</small></div>`;}).join('');
    const hist=Boolean(minor.historical_only)||stat.startsWith('HISTORICAL ONLY');
    return `<section class="minor-corrective-scenarios"><div class="minor-corrective-head"><div><span class="micro-label">MINOR CORRECTIVE SCENARIOS · AUDIT</span><h3>0 hypotheses generated · ${esc(stat)}</h3><p>Source ${esc(source)} · parent ${esc(parent)} · connected swings ${esc(String(minor.connected_swing_count??'NOT EVALUATED'))} · generation attempted ${esc(String(gate.generation_attempted??gen.generation_attempted??false))}.</p>${hist?`<p class="minor-stale-source-warning"><b>HISTORICAL GEOMETRY ONLY.</b> No current target, invalidation, or ETA is permitted from stale 15M OHLC.</p>`:''}</div></div><div class="minor-family-audit-list">${auditRows}</div><p class="minor-corrective-foot">No candidate coordinates or probabilities are fabricated. Higher-timeframe substitution is forbidden.</p></section>`;
  }
  const {ordered,surfaced,remainder,fallback,auditOnly}=minorCandidateDisplayPolicy(rows);
  const formNames={ZIGZAG:'A-B-C Zigzag',FLAT:'A-B-C Flat',DOUBLE_CORRECTION:'W-X-Y Double Correction',TRIPLE_CORRECTION:'W-X-Y-X-Z Triple Correction',TRIANGLE:'A-B-C-D-E Triangle',DIAMETRIC:'A-B-C-D-E-F-G Diametric',SYMMETRICAL:'A-B-C-D-E-F-G-H-I Symmetrical'};
  const candidateCard=(c,displayRank,compact=true)=>{
    const id=String(c.candidate_id||'UNASSIGNED');
    const family=String(c.pattern_family||'UNKNOWN').toUpperCase();
    const form=String(c.display_form||formNames[family]||family);
    const adj=String(c.adjudication?.status||'UNDERDETERMINED').replaceAll('_',' ');
    const geom=String(c.geometry_audit?.status||'NOT EVALUATED').replaceAll('_',' ');
    const w=minorCandidateWeight(c);
    const weight=w===null?'N/A':`${w.toFixed(2)}%`;
    const familyWeight=Number.isFinite(Number(c.family_probability_pct))?`${Number(c.family_probability_pct).toFixed(2)}%`:'N/A';
    const waveRows=(Array.isArray(c.waves)?c.waves:[]).map(wave=>{
      const a=wave.start||{},b=wave.end||{};
      return `<div class="minor-scenario-wave"><b>${esc(String(wave.label||'?'))}</b><span>${esc(scenarioPriceText(a.price))}<small>${esc(scenarioTimeText(a.timestamp||a.date))}</small></span><i>→</i><span>${esc(scenarioPriceText(b.price))}<small>${esc(scenarioTimeText(b.timestamp||b.date))}</small></span></div>`;
    }).join('');
    const historicalOnly=Boolean(minor?.historical_only)||String(minor?.status||'').startsWith('HISTORICAL_ONLY');
    const proj=c.micro_leg_forecast?.candidate_completion_projection||{};
    const target=historicalOnly?'WITHHELD · STALE 15M SOURCE — HISTORICAL GEOMETRY ONLY':proj.target&&Number.isFinite(Number(proj.target.low))?`${scenarioPriceText(proj.target.low)}–${scenarioPriceText(proj.target.high)}`:`WITHHELD · ${String(proj.status||'TARGET UNAVAILABLE').replaceAll('_',' ')}`;
    const tw=proj.time_window||{};
    const eta=historicalOnly?'WITHHELD · REFRESH 15M OHLC':tw.start&&tw.end?`${scenarioTimeText(tw.start)} → ${scenarioTimeText(tw.end)}`:'ETA WITHHELD';
    const inv=historicalOnly?'WITHHELD · STALE SOURCE':proj.invalidation&&Number.isFinite(Number(proj.invalidation.price))?`${scenarioPriceText(proj.invalidation.price)} · ${String(proj.invalidation.trigger||'CANDIDATE-LOCAL').replaceAll('_',' ')}`:'UNAVAILABLE';
    const nested=c.nested_hypothesis_audit||{};
    const nestedList=(Array.isArray(nested.slots)?nested.slots:[]).flatMap(slot=>Array.isArray(slot?.candidate_alternatives)?slot.candidate_alternatives:[]);
    const nestedLabel=nestedList.length?`${nestedList.length} nested alternatives generated`:String(nested.status||'NESTED AUDIT UNAVAILABLE').replaceAll('_',' ');
    const rejected=minorCandidateRejected(c);
    const flags=[historicalOnly?'HISTORICAL ONLY · FORECASTS BLOCKED':rejected?'GEOMETRY REJECTED':adj,`Geometry ${geom}`,`Family weight ${familyWeight}`,c.includes_developing_swing?'Includes developing swing':'Completed inputs only'];
    return `<article class="minor-scenario-card ${rejected?'is-rejected':''} ${historicalOnly?'is-historical-only':''}" tabindex="0" role="button" aria-label="Open ${esc(form)} scenario detail" data-minor-candidate-open="${esc(id)}" title="Click or press Enter to open the readable detail view"><div class="minor-scenario-card-head"><div><span class="micro-label">DISPLAY #${displayRank} · ${esc(family)} · SOURCE RANK ${esc(String(c.rank??'—'))}</span><h4>${esc(form)}</h4></div><div class="minor-scenario-weight">${esc(weight)}<small>retained-set relative weight · uncalibrated</small></div></div><code>${esc(id)}</code><div class="minor-scenario-status">${flags.map(flag=>`<span>${esc(flag)}</span>`).join('')}</div><div class="minor-scenario-waves">${waveRows||'<span class="muted">No drawable wave endpoints supplied.</span>'}</div><div class="minor-scenario-target"><span>${historicalOnly?'CURRENT PROJECTION STATUS':'Pattern-conditioned terminal envelope · advisory only'}</span><b>${esc(target)}</b><small>${esc(eta)}</small><small>Invalidation ${esc(inv)}</small><small>${esc(nestedLabel)} · empirical probability unavailable · no certification / no Level Lock authority</small></div><div class="minor-scenario-open-hint">Click to enlarge · hover to preview</div></article>`;
  };
  const surfacedCards=surfaced.map((c,i)=>candidateCard(c,i+1)).join('');
  const remainderCards=remainder.map((c,i)=>candidateCard(c,surfaced.length+i+1)).join('');
  const auditRows=(Array.isArray(minor.family_generation_audit)?minor.family_generation_audit:[]).map(x=>`<div class="minor-family-audit-row"><b>${esc(String(x.pattern_family||'UNKNOWN'))} · ${esc(String(x.display_form||''))}</b><span>${esc(String(x.family_status||'NOT_REPORTED').replaceAll('_',' '))}</span><span>Generated ${esc(String(x.generated_candidate_count??0))} · returned ${esc(String(x.returned_candidate_count??0))} · underdetermined ${esc(String(x.underdetermined_count??0))} · rejected ${esc(String(x.rejected_geometry_count??0))}</span><small>${esc(String(x.reason||'No family-specific reason supplied.'))}</small></div>`).join('');
  const historicalOnly=Boolean(minor?.historical_only)||String(minor?.status||'').startsWith('HISTORICAL_ONLY');
  const policyText=fallback?(auditOnly?'No non-rejected candidates available; showing top 3 as AUDIT-ONLY.':'No non-rejected candidate has relative weight >7%; showing the top 3.'):'Showing all non-rejected candidates with retained-set relative weight strictly greater than 7%.';
  const sourceReason=String(minor?.historical_only_reason||minor?.source_trace_audit?.reason||minor?.forecast_freshness?.reason||'');
  return `<section class="minor-corrective-scenarios"><div class="minor-corrective-head"><div><span class="micro-label">MINOR CORRECTIVE SCENARIOS · WEIGHT-RANKED</span><h3>${surfaced.length} shortlisted · ${rows.length} generated candidates</h3><p>Global descending retained-set relative weight; ${esc(policyText)} Weights are heuristic ranking weights, not empirical probabilities. Click or keyboard-open any card to inspect it at a larger size.</p>${historicalOnly?`<p class="minor-stale-source-warning"><b>HISTORICAL GEOMETRY ONLY.</b> ${esc(sourceReason)} Current target, invalidation and ETA projections are withheld until fresh 15M OHLC is loaded.</p>`:''}</div><span class="badge">${esc(String(minor.status||'CANDIDATE SET').replaceAll('_',' '))}</span></div><div class="minor-corrective-meta"><span>Source timeframe <b>${esc(String(minor.source_timeframe||'15M'))}</b></span><span>Parent timeframe <b>${esc(String(minor.parent_timeframe||'UNRESOLVED'))}</b></span><span>Analysis cutoff <b>${esc(String(minor.analysis_cutoff||raw?.analysis_cutoff||'UNKNOWN'))}</b></span><span>Connected swings <b>${esc(String(minor.connected_swing_count??'NOT EVALUATED'))}</b></span><span>Empirical calibration <b>NOT AVAILABLE</b></span></div><div class="minor-corrective-grid">${surfacedCards}</div>${remainder.length?`<details class="minor-candidate-audit-remainder"><summary>Open audit remainder (${remainder.length}) — low-weight, rejected, or non-shortlisted candidates</summary><p>These records remain available for completeness but are hidden from the default visual shortlist. They have not been deleted or reweighted.</p><div class="minor-corrective-grid">${remainderCards}</div></details>`:''}<details class="minor-family-audit" ${historicalOnly?'open':''}><summary>Family-by-family generation audit · ${(Array.isArray(minor.family_generation_audit)?minor.family_generation_audit.length:0)} families</summary><div class="minor-family-audit-list">${auditRows||'<p>No family audit was attached to the payload.</p>'}</div></details><p class="minor-corrective-foot">Geometry-rejected and underdetermined candidates remain in the audit remainder with status labels. Missing lower-degree subdivisions are unavailable, not invented. Candidate display has no effect on structural identity, certification, or Level Lock.</p></section>`;
}
function openMinorCandidateFullscreen(card){
  const modal=$('minorCandidateFullscreenModal'); const body=$('minorCandidateFullscreenBody');
  if(!modal||!body||!card)return;
  const clone=card.cloneNode(true); clone.removeAttribute('tabindex'); clone.removeAttribute('role'); clone.removeAttribute('data-minor-candidate-open'); clone.removeAttribute('title');
  body.replaceChildren(clone);
  const heading=$('minorCandidateFullscreenTitle'); if(heading)heading.textContent=clone.querySelector('h4, h3')?.textContent||clone.querySelector('.micro-label')?.textContent||clone.querySelector('.mfe-minor-family-head b')?.textContent||'Scenario detail';
  modal.classList.remove('hidden'); modal.setAttribute('aria-hidden','false'); document.body.classList.add('minor-candidate-modal-open'); $('minorCandidateFullscreenClose')?.focus();
}
function closeMinorCandidateFullscreen(){
  const modal=$('minorCandidateFullscreenModal'); if(!modal||modal.classList.contains('hidden'))return;
  modal.classList.add('hidden'); modal.setAttribute('aria-hidden','true'); document.body.classList.remove('minor-candidate-modal-open');
}
function bindMinorCandidateCards(root=document){
  root.querySelectorAll('[data-minor-candidate-open]').forEach(card=>{
    card.onclick=()=>openMinorCandidateFullscreen(card);
    card.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();openMinorCandidateFullscreen(card);}};
  });
}

function renderScenarios(items,raw={}){ const el=$('scenarioGrid'); const {rows,duplicateCount}=normalizedScenarioRows(items); renderRuntimeOutputs(raw); renderMfe15mPanel(raw); renderScenarioWaveToolbar(rows); const cert=((raw.governed_structural_state||raw.governed_structure||raw.structural_governance||{}).certification||raw.certification||{}); const certStatus=String(cert.status||'BLOCKED').toUpperCase(); const allTargets=governedChartTargets(raw); const sorted=[...rows].sort((a,b)=>(Number(a.rank)||999)-(Number(b.rank)||999)); const structuralCards=sorted.map((s,i)=>{const cls=String(s.classification||'').toLowerCase(); const cardClass=cls.includes('primary')||i===0?'primary':cls.includes('reject')?'rejected':'alternate'; const labels=scenarioWaveLabels(s); const promotion=(s.promotion_conditions||[]); const rejection=(s.rejection_conditions||[]); const status=String(s.lifecycle||'UNRESOLVED').replaceAll('_',' '); const scenarioCert=String(s.certification_status||((String(s.lifecycle||'').toUpperCase().startsWith('PROVISIONAL'))?'PENDING':certStatus)).toUpperCase(); const scored=Number.isFinite(Number(s.confidence))&&Number(s.confidence)>0; const certainty=scored?`${num(s.confidence,0)}%`:'NOT SCORED'; const sid=s.id||s.scenario_id||s.candidate_id||''; const targetRows=allTargets.filter(t=>!t.scenario||String(t.scenario)===String(sid)).slice(0,3); const targetText=targetRows.length?targetRows.map(t=>t.low===t.high?num(t.low,2):`${num(t.low,2)}–${num(t.high,2)}`).join(' · '):'No governed target'; return `<article class="scenario-card liquid-glass ${cardClass}" tabindex="0" role="button" aria-label="Open ${esc(s.label||s.pattern_family||'Scenario')} detail" data-minor-candidate-open="${esc(String(sid))}" title="Click or press Enter to open the readable detail view"><span class="micro-label">${esc(s.classification||`RANK ${s.rank??i+1}`)}</span><h3>${esc(s.label||s.pattern_family||'Scenario')}</h3><div class="scenario-percent ${scored?'':'notscored'}">${certainty}</div><p>${esc(s.direction||'UNKNOWN')} · ${esc(status)}</p><div class="scenario-wave-sequence"><span>WAVE MAP</span><b>${labels.length?esc(labels.join(' → ')):'UNRESOLVED'}</b><small>${labels.length?`${labels.length} structural legs · scenario-local`: 'No provisional count exposed'}</small></div>${scenarioWaveLedgerMarkup(s)}${mfeScenarioSummaryMarkup(s)}<div class="scenario-target-preview"><span>PROPOSED TARGET</span><b>${esc(targetText)}</b><small>${targetRows.length?esc(targetRows[0].state):'NOT AVAILABLE'}</small></div><div class="scenario-status-grid"><div><span>Certification</span><b class="blocked-text">${esc(scenarioCert)}</b></div><div><span>Identity mutation</span><b>FORBIDDEN</b></div></div><div class="scenario-condition">${promotion.length?`<section><strong>PROMOTION IF</strong>${promotion.slice(0,6).map(c=>`<div>${esc(typeof c==='string'?c:JSON.stringify(c))}</div>`).join('')}</section>`:''}${rejection.length?`<section><strong>REJECTION IF</strong>${rejection.slice(0,6).map(c=>`<div>${esc(typeof c==='string'?c:JSON.stringify(c))}</div>`).join('')}</section>`:''}${!promotion.length&&!rejection.length?'<div>No downstream conditions recorded.</div>':''}</div></article>`}).join(''); if(!rows.length && !currentMinorCandidatePayload(raw)){el.innerHTML='<div class="empty-state">No structural or minor corrective scenarios recorded.</div>';return;} el.innerHTML=structuralCards+minorCorrectiveScenarioCardsMarkup(raw); bindMinorCandidateCards(el); if(duplicateCount){el.insertAdjacentHTML('afterbegin',`<div class="scenario-dedup-banner">${duplicateCount} duplicate scenario record${duplicateCount===1?'':'s'} collapsed for readability. Open Raw Lock/Audit for the immutable source record.</div>`);} }
function renderChronology(history){ const el=$('chronologyTimeline'); if(!history.length){el.innerHTML='<div class="empty-state">No historical locks.</div>';return;} el.innerHTML=history.map((h,i)=>{const changes=h.delta?.changes||[]; return `<div class="chrono-item"><strong>${shortDate(h.analysis_cutoff)} · ${esc(h.formation||h.structural_state||'UNRESOLVED')} · ${esc(h.formation_status||'')}</strong>${h.is_latest?'<span class="delta-chip">LATEST</span>':''}<p>Confidence ${score(h.confidence)??'—'} · Lock ${esc(h.lock_id||h.id)} · Validation ${esc(h.validation_status||'')}</p>${changes.length?`<p>${changes.slice(0,5).map(c=>`${esc(c.field)}: ${esc(c.before)} → ${esc(c.after)}`).join(' · ')}</p>`:''}</div>`}).join(''); }
function renderAudit(a,raw,fs={}){ const lock=raw.lock||{}; const lines={Analysis:a.id,'Lock ID':a.lock_id||lock.current_lock_id,'Payload SHA-256':a.source_hash,'Schema':a.schema_version,'Engine':`${a.engine_name} ${a.engine_version}`,'Validation':a.validation_status,'Prior lock':a.prior_analysis_id||'None','FULLSTACK Bundle':fs.available?`${fs.artifacts?.length||0} artifacts · ${fs.bundle_validation?.status||'RECORDED'}`:'Not attached','Imported':a.imported_at}; $('lockMetadata').innerHTML=Object.entries(lines).map(([k,val])=>`<div class="audit-line"><span>${esc(k)}</span><b>${esc(val??'—')}</b></div>`).join(''); $('auditJourney').innerHTML=(a.events||[]).map(e=>`<div class="audit-line"><span>${String(e.ordinal).padStart(2,'0')} · ${esc(e.stage)}</span><b class="${badgeStatus(e.status)}">${esc(e.status)}</b></div>`).join('')||'<div class="empty-state">No run events.</div>'; }

function extractBars(raw,fs={}){
  const canonical=fs?.price_series?.bars;
  if(Array.isArray(canonical)&&canonical.length>=3){return canonical.map(x=>({timestamp:x.timestamp??x.date??'',open:Number(x.open),high:Number(x.high),low:Number(x.low),close:Number(x.close),volume:Number.isFinite(Number(x.volume))?Number(x.volume):null})).filter(x=>[x.open,x.high,x.low,x.close].every(Number.isFinite));}
  const candidates=[raw?.market_snapshot?.chart_series,raw?.market_snapshot?.canonical_daily?.series,raw?.chart_generation?.series,raw?.market_snapshot?.canonical_daily?.bars];
  for(const c of candidates){if(Array.isArray(c)&&c.length>=3&&typeof c[0]==='object'){const bars=c.map(x=>({timestamp:x.timestamp??x.date??x.Date??'',open:Number(x.open??x.Open??x.close??x.Close??x.value),high:Number(x.high??x.High??x.close??x.Close??x.value),low:Number(x.low??x.Low??x.close??x.Close??x.value),close:Number(x.close??x.Close??x.value),volume:Number.isFinite(Number(x.volume??x.Volume))?Number(x.volume??x.Volume):null})).filter(x=>[x.open,x.high,x.low,x.close].every(Number.isFinite));if(bars.length>=3)return bars;}}
  return [];
}
function extractSeries(raw,fs={}){ const bars=extractBars(raw,fs); if(bars.length>=3)return bars.map(x=>x.close); const candidates=[raw?.market_snapshot?.chart_series,raw?.market_snapshot?.canonical_daily?.series,raw?.chart_generation?.series,raw?.market_snapshot?.canonical_daily?.bars]; for(const c of candidates){ if(Array.isArray(c)&&c.length>=3){ const vals=c.map(x=>Number(typeof x==='number'?x:(x.close??x.Close??x.value))).filter(Number.isFinite); if(vals.length>=3)return vals; } } return []; }
function drawLineChart(canvas,points,secondary=false){
  if(!canvas||canvas.offsetParent===null||points.length<2)return;
  const ctx=canvas.getContext('2d'),dpr=window.devicePixelRatio||1,w=canvas.clientWidth,h=+canvas.getAttribute('height');
  canvas.width=Math.max(1,w*dpr); canvas.height=h*dpr; ctx.scale(dpr,dpr); ctx.clearRect(0,0,w,h);
  const css=getComputedStyle(document.body),grid=css.getPropertyValue('--chart-grid').trim(),accent=css.getPropertyValue('--accent').trim(),sec=css.getPropertyValue('--secondary').trim();
  ctx.save();
  ctx.strokeStyle=grid; ctx.lineWidth=1;
  for(let i=1;i<6;i++){ctx.beginPath();ctx.moveTo(0,h*i/6);ctx.lineTo(w,h*i/6);ctx.stroke()}
  for(let i=1;i<10;i++){ctx.globalAlpha=.30;ctx.beginPath();ctx.moveTo(w*i/10,0);ctx.lineTo(w*i/10,h);ctx.stroke()}
  ctx.globalAlpha=1;
  const min=Math.min(...points),max=Math.max(...points),pad=26,range=max-min||1;
  const xy=points.map((p,i)=>[pad+i*(w-pad*2)/(points.length-1),h-pad-(p-min)/range*(h-pad*2)]);
  const path=(offsetY=0)=>{ctx.beginPath();xy.forEach(([x,y],i)=>i?ctx.lineTo(x,y+offsetY):ctx.moveTo(x,y+offsetY));};
  // Data-grounded depth extrusion: repeated offsets of the same series create the terrain/ridge effect.
  for(let layer=8;layer>=1;layer--){path(layer*4.2);ctx.strokeStyle=layer%2?sec:accent;ctx.globalAlpha=.025+(8-layer)*.008;ctx.lineWidth=1.25;ctx.stroke();}
  ctx.globalAlpha=.16; path(0); ctx.lineTo(xy[xy.length-1][0],h-pad); ctx.lineTo(xy[0][0],h-pad); ctx.closePath();
  const fill=ctx.createLinearGradient(0,pad,0,h); fill.addColorStop(0,accent); fill.addColorStop(.55,sec); fill.addColorStop(1,'rgba(0,0,0,0)'); ctx.fillStyle=fill; ctx.fill();
  ctx.globalAlpha=1; path(0); ctx.strokeStyle=accent; ctx.lineWidth=2.4; ctx.shadowColor=accent; ctx.shadowBlur=18; ctx.stroke(); ctx.shadowBlur=0;
  xy.forEach(([x,y],i)=>{if(i===0||i===xy.length-1||i%Math.max(1,Math.floor(xy.length/7))===0){ctx.beginPath();ctx.arc(x,y,2.1,0,Math.PI*2);ctx.fillStyle=accent;ctx.globalAlpha=.76;ctx.fill();}});ctx.globalAlpha=1;
  if(secondary){ctx.beginPath();xy.forEach(([x,y],i)=>{const sy=h*.78-(y-h*.5)*.24;i?ctx.lineTo(x,sy):ctx.moveTo(x,sy)});ctx.strokeStyle=sec;ctx.globalAlpha=.7;ctx.lineWidth=1.3;ctx.stroke();ctx.globalAlpha=1;}
  ctx.restore();
}

function scenarioEndpointPoint(ep,src,baseIndex,padL,plotW,step,py){
  if(!ep||!Array.isArray(src)||!src.length)return null;
  let pos=null;
  const rawIndex=Number(ep.index);
  if(Number.isFinite(rawIndex)) pos=rawIndex-baseIndex;
  if(pos===null||pos<-0.5||pos>src.length-.5){
    const ts=String(ep.timestamp||ep.date||'');
    if(ts){ const hit=src.findIndex(b=>String(b.timestamp||b.date||'').slice(0,16)===ts.slice(0,16)); if(hit>=0)pos=hit; }
  }
  const price=Number(ep.price??ep.value??ep.end_price??ep.close);
  if(!Number.isFinite(pos)||!Number.isFinite(price)||pos<-.5||pos>src.length-.5)return null;
  const p=Math.max(0,Math.min(src.length-1,pos));
  return {x:padL+step*(p+.5),y:py(price),index:p,price,globalIndex:baseIndex+Math.round(p),timestamp:ep.timestamp||ep.date||src[p]?.timestamp||''};
}
function governedChartTargets(raw={}){
  const block=raw.governed_targets||raw.governed_structural?.targets||raw.governed_structure?.targets||{};
  const list=Array.isArray(block?.targets)?block.targets:Array.isArray(block)?block:[];
  const governed=list.filter(t=>{
    const state=String(t?.target_state||t?.status||'').toUpperCase();
    return Number.isFinite(Number(t?.zone_low??t?.low??t?.value)) && Number.isFinite(Number(t?.zone_high??t?.high??t?.value)) && !/(INVALID|UNTESTABLE|NOT_APPLICABLE|FAILED)/.test(state);
  }).map(t=>({
    id:t.target_id||t.id||'TARGET',
    low:Number(t.zone_low??t.low??t.value),
    high:Number(t.zone_high??t.high??t.value),
    state:String(t.target_state||t.status||'TARGET_CALCULATED').toUpperCase(),
    wave:t.wave||'',
    rule:t.provenance?.rule_id||t.rule_id||'',
    basis:t.calculation_basis||t.basis||'',
    scenario:t.scenario_id||t.provenance?.scenario_id||'',
    activation:t.activation_condition||'',
    invalidation:t.invalidation_condition||'',
    source_kind:'GOVERNED_TARGET'
  }));
  if(governed.length)return governed;
  // Forecast may expose a downstream conditional projection. It is displayed as a
  // PROPOSED TARGET, never as a structural target, and never feeds back into identity.
  const fr=raw.forecast_record||{};
  const status=String(fr.forecast_status||'').toUpperCase();
  const proj=fr.projections||{};
  if(status && status!=='UNAVAILABLE' && proj && typeof proj==='object') {
    return Object.entries(proj).filter(([k,v])=>/^target(?:_[0-9]+)?$/i.test(k)&&Number.isFinite(Number(v))).map(([k,v])=>({
      id:`PROPOSED ${String(k).replace(/_/g,' ').toUpperCase()}`, low:Number(v), high:Number(v),
      state:'PROPOSED_FORECAST_TARGET', wave:'', rule:'FORECAST', basis:'Governed forecast projection', scenario:fr.scenario_id||'', activation:'FORECAST_CONDITIONAL', invalidation:'FORECAST_INVALIDATION', source_kind:'FORECAST_PROJECTION'
    }));
  }
  return [];
}
function drawScenarioWaveOverlay(ctx,src,scenarios,dims){
  if(!state.scenarioWaveDisplay||!Array.isArray(scenarios)||!scenarios.length)return;
  const {padL,plotW,step,py,baseIndex,priceBottom}=dims; const css=getComputedStyle(document.body); const accent=css.getPropertyValue('--accent').trim()||'#f0b429'; const secondary=css.getPropertyValue('--secondary').trim()||'#0aa6b6'; const muted=css.getPropertyValue('--text-60').trim()||'rgba(255,255,255,.6)';
  const visible=scenarios.filter(s=>String(s.classification||'').toUpperCase()!=='REJECTED' && state.scenarioWaveSelection?.has(scenarioWaveMapKey(s)));
  visible.forEach((s,si)=>{
    const legs=Array.isArray(s?.wave_map?.legs)&&s.wave_map.legs.length?s.wave_map.legs:[]; const endpoints=Array.isArray(s.endpoints)?s.endpoints:[];
    const mapLegs=legs.length?legs:endpoints.slice(0,-1).map((ep,i)=>({label:scenarioWaveLabels(s)[i]||`L${i+1}`,start:ep,end:endpoints[i+1]})); if(!mapLegs.length)return;
    const isPrimary=String(s.classification||'').toUpperCase()==='PRIMARY'; const active=isPrimary; const color=active?accent:secondary; const alpha=active?.9:.38; const lw=active?2.8:1.55;
    ctx.save(); ctx.strokeStyle=color; ctx.lineWidth=lw; ctx.globalAlpha=alpha; ctx.setLineDash(active?[]:[7,5]);
    let drew=false;
    mapLegs.forEach(leg=>{const a=scenarioEndpointPoint(leg.start,src,baseIndex,padL,plotW,step,py),b=scenarioEndpointPoint(leg.end,src,baseIndex,padL,plotW,step,py); if(!a||!b)return; ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();drew=true;});
    ctx.setLineDash([]); ctx.globalAlpha=1;
    if(drew){
      ctx.font='700 10px Inter,system-ui,sans-serif';
      mapLegs.forEach((leg,li)=>{
        const b=scenarioEndpointPoint(leg.end,src,baseIndex,padL,plotW,step,py); if(!b)return;
        const label=String(leg.label||scenarioWaveLabels(s)[li]||`L${li+1}`); const value=Number.isFinite(b.price)?` ${b.price.toLocaleString('en-IN',{maximumFractionDigits:2})}`:'';
        const text=`${label} · ${value.replace(/^ /,'')}`.trim(); const tw=ctx.measureText(text).width+14; const ox=(si%3)*2;
        let lx=b.x-tw/2, ly=b.y-18-((li%2)*18)-ox; lx=Math.max(padL,Math.min(padL+plotW-tw,lx)); ly=Math.max(22,Math.min(priceBottom-4,ly));
        ctx.fillStyle=active?'rgba(255,255,255,.96)':'rgba(8,14,20,.92)';ctx.globalAlpha=.96;ctx.fillRect(lx,ly,tw,18);ctx.strokeStyle=color;ctx.globalAlpha=active?.9:.42;ctx.strokeRect(lx,ly,tw,18);ctx.fillStyle=active?'#121212':muted;ctx.globalAlpha=1;ctx.fillText(text,lx+7,ly+12);
        // Numeric endpoint node: always visible, not merely tooltip-only.
        ctx.beginPath();ctx.arc(b.x,b.y,3.7,0,Math.PI*2);ctx.fillStyle=color;ctx.globalAlpha=.98;ctx.fill();ctx.strokeStyle='rgba(255,255,255,.92)';ctx.lineWidth=1.2;ctx.stroke();
      });
      ctx.fillStyle=color;ctx.globalAlpha=active?.92:.52;ctx.font='700 11px Inter,system-ui,sans-serif';const fam=String(s.pattern_family||'SCENARIO').toUpperCase();const seq=scenarioWaveLabels(s).join('→');const legend=`${s.classification||'ALTERNATE'} · ${fam} · ${seq}`;ctx.fillText(legend,padL+8,25+si*16);ctx.globalAlpha=1;
    }
    ctx.restore();
  });
}
function drawTargetOverlay(ctx,targets,dims){
  if(!state.chartTargetsDisplay||!Array.isArray(targets)||!targets.length)return;
  const {padL,plotW,py}=dims; const css=getComputedStyle(document.body); const accent=css.getPropertyValue('--accent').trim()||'#f0b429';
  targets.slice(0,6).forEach((t,i)=>{
    const lo=Number(t.low),hi=Number(t.high); if(!Number.isFinite(lo)||!Number.isFinite(hi))return;
    const y1=py(Math.max(lo,hi)),y2=py(Math.min(lo,hi)); const top=Math.min(y1,y2),bot=Math.max(y1,y2);
    ctx.save(); ctx.globalAlpha=.10;ctx.fillStyle=accent;ctx.fillRect(padL,top,plotW,Math.max(2,bot-top));ctx.globalAlpha=.72;ctx.strokeStyle=accent;ctx.lineWidth=1.2;ctx.setLineDash([5,5]);ctx.beginPath();ctx.moveTo(padL,top);ctx.lineTo(padL+plotW,top);ctx.stroke();if(Math.abs(bot-top)>1){ctx.beginPath();ctx.moveTo(padL,bot);ctx.lineTo(padL+plotW,bot);ctx.stroke();}ctx.setLineDash([]);
    const prefix=t.source_kind==='FORECAST_PROJECTION'?'PROPOSED TARGET':t.state==='TARGET_ACTIVE'?'ACTIVE TARGET':t.state==='TARGET_CONFIRMED'?'CONFIRMED TARGET':'GOVERNED TARGET'; const label=(t.high!==t.low)?`${prefix} · ${lo.toLocaleString('en-IN',{maximumFractionDigits:2})}–${hi.toLocaleString('en-IN',{maximumFractionDigits:2})}`:`${prefix} · ${lo.toLocaleString('en-IN',{maximumFractionDigits:2})}`;
    ctx.font='700 10px Inter,system-ui,sans-serif';const tw=ctx.measureText(label).width+12;const ly=Math.max(16,top-14);ctx.globalAlpha=.94;ctx.fillStyle='rgba(8,14,20,.92)';ctx.fillRect(padL+8,ly,tw,16);ctx.strokeStyle=accent;ctx.globalAlpha=.78;ctx.strokeRect(padL+8,ly,tw,16);ctx.globalAlpha=1;ctx.fillStyle='#ffe9ae';ctx.fillText(label,padL+14,ly+11);
    ctx.restore();
  });
}
function chartViewport(total){
  if(!total)return {start:0,end:0};
  let end=Number.isFinite(state.chartView.end)?state.chartView.end:total;
  let start=Number.isFinite(state.chartView.start)?state.chartView.start:0;
  end=Math.max(3,Math.min(total,end)); start=Math.max(0,Math.min(start,end-3));
  if(end-start>total)start=0,end=total;
  state.chartView.start=start;state.chartView.end=end;return {start,end};
}
function resetChartView(){state.chartView.start=null;state.chartView.end=null;state.chartView.hoverIndex=null;state.chartView.suppressClick=false;drawStockChart();drawFullscreenChart();}
function renderChartHover(canvas,bars,view,dims,event,fullscreen=false){
  const out=$(fullscreen?'chartFsHoverReadout':'chartHoverReadout');if(!out)return;
  const rect=canvas.getBoundingClientRect();const x=event.clientX-rect.left;const {start,end}=view;const count=end-start;const step=dims.plotW/count;const p=Math.floor((x-dims.padL)/step);if(p<0||p>=count){out.classList.add('hidden');return;}const global=start+p;const b=bars[global];if(!b){out.classList.add('hidden');return;}
  const y=event.clientY-rect.top;const px=dims.padL+step*(p+.5);out.style.left=`${Math.max(8,Math.min(rect.width-260,px+12))}px`;out.style.top=`${Math.max(8,Math.min(rect.height-100,y+12))}px`;
  const lines=[`<b>${esc(String(b.timestamp||b.date||'').slice(0,19))}</b>`,`O ${num(b.open,2)} · H ${num(b.high,2)}`,`L ${num(b.low,2)} · C ${num(b.close,2)}`];
  const scenarios=normalizedScenarioRows(state.currentDetail?.latest?.raw?.scenario_registry||state.currentDetail?.latest?.raw?.scenarios||[]).rows;
  scenarios.filter(s=>state.scenarioWaveSelection?.has(scenarioWaveMapKey(s))&&String(s.classification||'').toUpperCase()!=='REJECTED').forEach(s=>{
    const legs=Array.isArray(s?.wave_map?.legs)&&s.wave_map.legs.length?s.wave_map.legs:[];const endpoints=Array.isArray(s.endpoints)?s.endpoints:[];const maps=legs.length?legs:endpoints.map((ep,i)=>({label:scenarioWaveLabels(s)[i],end:ep}));
    const hit=maps.find(m=>{const e=m.end;const idx=Number(e?.index);return Number.isFinite(idx)?idx===global:String(e?.timestamp||e?.date||'').slice(0,16)===String(b.timestamp||b.date||'').slice(0,16)});if(hit)lines.push(`<span class="wave-hit">${esc(String(hit.label||'WAVE'))} ${esc(scenarioPriceText(hit.end?.price??hit.end?.value))} · ${esc(scenarioTimeText(hit.end?.timestamp||hit.end?.date||b.timestamp||b.date))}</span>`);
  });
  const targets=governedChartTargets(state.currentDetail?.latest?.raw||{});targets.filter(t=>Number(b.low)<=t.high&&Number(b.high)>=t.low).forEach(t=>lines.push(`<span class="target-hit">${esc(t.id)} ${num(t.low,2)}–${num(t.high,2)} · ${esc(t.state)}</span>`));
  out.innerHTML=lines.join('<br>');out.classList.remove('hidden');
}
function drawInteractivePriceChart(canvas,bars,{fullscreen=false}={}){
  if(!canvas||!Array.isArray(bars)||bars.length<3||canvas.offsetParent===null)return;
  const view=chartViewport(bars.length);const src=bars.slice(view.start,view.end);const ctx=canvas.getContext('2d'),dpr=window.devicePixelRatio||1,w=Math.max(320,canvas.clientWidth||canvas.width/dpr||900),h=Math.max(fullscreen?520:320,Number(canvas.getAttribute('height'))||420);canvas.width=Math.floor(w*dpr);canvas.height=Math.floor(h*dpr);ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);
  const css=getComputedStyle(document.body),grid=css.getPropertyValue('--chart-grid').trim()||'rgba(255,255,255,.08)',accent=css.getPropertyValue('--accent').trim()||'#f0b429',secondary=css.getPropertyValue('--secondary').trim()||'#0aa6b6';
  const padL=72,padR=26,padT=26,volH=Math.max(70,h*.19),priceBottom=h-volH-32,plotW=w-padL-padR,plotH=priceBottom-padT,targets=governedChartTargets(state.currentDetail?.latest?.raw||{});
  const highs=src.map(x=>Number(x.high)).filter(Number.isFinite),lows=src.map(x=>Number(x.low)).filter(Number.isFinite);if(!highs.length||!lows.length)return;let min=Math.min(...lows),max=Math.max(...highs);if(state.chartTargetsDisplay&&targets.length){targets.forEach(t=>{min=Math.min(min,t.low,t.high);max=Math.max(max,t.low,t.high);});}const extra=(max-min||1)*.055;min-=extra;max+=extra;const range=max-min||1;const py=v=>padT+(max-v)/range*plotH,step=plotW/src.length,bodyW=Math.max(1.8,Math.min(11,step*.62));
  ctx.save();ctx.font='11px Inter,system-ui,sans-serif';ctx.fillStyle='rgba(255,255,255,.56)';ctx.strokeStyle=grid;ctx.lineWidth=1;
  for(let i=0;i<=6;i++){const y=padT+plotH*i/6;ctx.globalAlpha=.62;ctx.beginPath();ctx.moveTo(padL,y);ctx.lineTo(w-padR,y);ctx.stroke();ctx.globalAlpha=1;const val=max-(range*i/6);ctx.fillText(val.toLocaleString('en-IN',{maximumFractionDigits:2}),8,y+4);}
  for(let i=0;i<=8;i++){const x=padL+plotW*i/8;ctx.globalAlpha=.25;ctx.beginPath();ctx.moveTo(x,padT);ctx.lineTo(x,priceBottom);ctx.stroke();ctx.globalAlpha=1;}
  const vols=src.map(x=>Number(x.volume)||0),maxVol=Math.max(...vols,1);src.forEach((b,i)=>{const x=padL+step*(i+.5),up=b.close>=b.open,color=up?accent:'#e24a2a',yo=py(b.open),yc=py(b.close),yh=py(b.high),yl=py(b.low);ctx.strokeStyle=color;ctx.globalAlpha=.82;ctx.beginPath();ctx.moveTo(x,yh);ctx.lineTo(x,yl);ctx.stroke();ctx.globalAlpha=.96;ctx.fillStyle=color;const top=Math.min(yo,yc),bh=Math.max(1.4,Math.abs(yc-yo));ctx.fillRect(x-bodyW/2,top,bodyW,bh);if(b.volume!=null){const vh=(Number(b.volume)||0)/maxVol*(volH-18);ctx.globalAlpha=.36;ctx.fillRect(x-bodyW/2,h-10-vh,bodyW,vh);}ctx.globalAlpha=1;});
  ctx.beginPath();src.forEach((b,i)=>{const x=padL+step*(i+.5),y=py(b.close);i?ctx.lineTo(x,y):ctx.moveTo(x,y)});ctx.strokeStyle=secondary;ctx.lineWidth=1.5;ctx.globalAlpha=.76;ctx.stroke();ctx.globalAlpha=1;
  drawTargetOverlay(ctx,targets,{padL,plotW,py,priceBottom});
  const scenarios=normalizedScenarioRows(state.currentDetail?.latest?.raw?.scenario_registry||state.currentDetail?.latest?.raw?.scenarios||[]).rows;drawScenarioWaveOverlay(ctx,src,scenarios,{padL,plotW,step,py,baseIndex:view.start,priceBottom});
  const last=src[src.length-1],ly=py(last.close);ctx.setLineDash([5,5]);ctx.strokeStyle=accent;ctx.globalAlpha=.7;ctx.beginPath();ctx.moveTo(padL,ly);ctx.lineTo(w-padR,ly);ctx.stroke();ctx.setLineDash([]);ctx.globalAlpha=1;const lastLabel=`${Number(last.close).toLocaleString('en-IN',{maximumFractionDigits:2})}`;ctx.font='700 11px Inter,system-ui,sans-serif';const tw=ctx.measureText(lastLabel).width+14;ctx.fillStyle=accent;ctx.fillRect(w-padR-tw,ly-10,tw,20);ctx.fillStyle='#121212';ctx.fillText(lastLabel,w-padR-tw+7,ly+4);
  ctx.fillStyle='rgba(255,255,255,.48)';ctx.font='10px Inter,system-ui,sans-serif';for(let i=0;i<=6;i++){const idx=Math.min(src.length-1,Math.round((src.length-1)*i/6)),b=src[idx],x=padL+step*(idx+.5),t=String(b.timestamp||b.date||'').replace('T',' ').slice(0,10);ctx.fillText(t,Math.max(padL,Math.min(w-padR-70,x-28)),priceBottom+20);}ctx.fillStyle='rgba(255,255,255,.42)';ctx.fillText('VOLUME',padL,h-7);
  if(Number.isFinite(state.chartView.hoverIndex)&&state.chartView.hoverIndex>=view.start&&state.chartView.hoverIndex<view.end){const hi=state.chartView.hoverIndex-view.start,hx=padL+step*(hi+.5);ctx.strokeStyle='rgba(255,255,255,.35)';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(hx,padT);ctx.lineTo(hx,priceBottom);ctx.stroke();ctx.beginPath();ctx.arc(hx,py(src[hi].close),4,0,Math.PI*2);ctx.fillStyle='#fff';ctx.fill();}
  ctx.restore();
  const stateEl=$('chartFullscreenState');if(fullscreen&&stateEl)stateEl.textContent=`Bars ${view.start+1}–${view.end} / ${bars.length} · ${targets.length?'Governed targets visible':'No governed targets'} · Wave values visible`;
}
function drawCandlestickChart(canvas,bars,opts={}){drawInteractivePriceChart(canvas,bars,opts);}
function bindChartCanvas(canvas,fullscreen=false){
  if(!canvas||canvas.dataset.bound==='1')return;canvas.dataset.bound='1';canvas.style.touchAction='none';
  canvas.addEventListener('mousemove',e=>{if(state.chartView.dragging){const rect=canvas.getBoundingClientRect(),dx=e.clientX-(state.chartView.dragStartX||e.clientX),view=state.chartView,span=(view.dragStartEnd??chartViewport(extractBars(state.currentDetail?.latest?.raw||{},state.currentDetail?.fullstack||{}).length).end)-(view.dragStartStart??0),bars=extractBars(state.currentDetail?.latest?.raw||{},state.currentDetail?.fullstack||{});const plotW=Math.max(1,canvas.clientWidth-98);const shift=Math.round(dx/plotW*span);state.chartView.start=Math.max(0,(view.dragStartStart??0)-shift);state.chartView.end=Math.min(bars.length,(view.dragStartEnd??bars.length)-shift);drawStockChart();drawFullscreenChart();return;}const bars=extractBars(state.currentDetail?.latest?.raw||{},state.currentDetail?.fullstack||{});if(bars.length<3)return;const rect=canvas.getBoundingClientRect(),x=e.clientX-rect.left;const view=chartViewport(bars.length),step=(canvas.clientWidth-98)/Math.max(1,view.end-view.start),idx=view.start+Math.floor((x-72)/step);state.chartView.hoverIndex=Math.max(view.start,Math.min(view.end-1,idx));renderChartHover(canvas,bars,view,{padL:72,plotW:canvas.clientWidth-98},e,fullscreen);drawStockChart();drawFullscreenChart();});
  canvas.addEventListener('mouseleave',()=>{state.chartView.hoverIndex=null;const out=$(fullscreen?'chartFsHoverReadout':'chartHoverReadout');if(out)out.classList.add('hidden');drawStockChart();drawFullscreenChart();});
  canvas.addEventListener('pointerdown',e=>{state.chartView.dragging=true;state.chartView.dragStartX=e.clientX;const v=chartViewport(extractBars(state.currentDetail?.latest?.raw||{},state.currentDetail?.fullstack||{}).length);state.chartView.dragStartStart=v.start;state.chartView.dragStartEnd=v.end;canvas.setPointerCapture?.(e.pointerId);});
  canvas.addEventListener('pointerup',e=>{if(state.chartView.dragging){const moved=Math.abs(e.clientX-(state.chartView.dragStartX||e.clientX));state.chartView.dragging=false;if(moved>5)state.chartView.suppressClick=true;canvas.releasePointerCapture?.(e.pointerId);}});
  canvas.addEventListener('click',()=>{if(state.chartView.suppressClick){state.chartView.suppressClick=false;return;}if(!fullscreen)openChartFullscreen();});
  canvas.addEventListener('wheel',e=>{e.preventDefault();const bars=extractBars(state.currentDetail?.latest?.raw||{},state.currentDetail?.fullstack||{});if(bars.length<3)return;const v=chartViewport(bars.length),delta=e.deltaY>0?1.18:.84,span=Math.max(30,Math.round((v.end-v.start)*delta)),rect=canvas.getBoundingClientRect(),x=e.clientX-rect.left,plotW=canvas.clientWidth-98,ratio=Math.max(0,Math.min(1,(x-72)/plotW)),center=v.start+Math.round((v.end-v.start)*ratio),start=Math.max(0,center-Math.round(span*ratio)),end=Math.min(bars.length,start+span);state.chartView.start=start;state.chartView.end=end;state.chartView.hoverIndex=Math.max(start,Math.min(end-1,state.chartView.hoverIndex??center));drawStockChart();drawFullscreenChart();},{passive:false});
}
function drawFullscreenChart(){const modal=$('chartFullscreenModal');if(!modal||modal.classList.contains('hidden')||!state.currentDetail)return;const bars=extractBars(state.currentDetail.latest?.raw||{},state.currentDetail.fullstack||{});if(bars.length>=3)drawInteractivePriceChart($('stockChartFullscreen'),bars,{fullscreen:true});}
function openChartFullscreen(){const modal=$('chartFullscreenModal');if(!modal||!state.currentDetail)return;const s=state.currentDetail.security,a=state.currentDetail.latest;modal.classList.remove('hidden');modal.setAttribute('aria-hidden','false');document.body.classList.add('chart-fullscreen-open');$('chartFullscreenTitle').textContent=`${s.exchange||'NSE'}:${s.symbol||''} · ${a.analysis_cutoff?shortDate(a.analysis_cutoff):''}`;$('chartFullscreenMeta').textContent=`${a.structural_state||'STRUCTURE'} · wheel zoom · drag pan · hover values · governed targets`;if($('chartFsTargetToggle'))$('chartFsTargetToggle').checked=state.chartTargetsDisplay;renderScenarioWaveToolbar(state.currentDetail.latest?.raw?.scenario_registry||[]);requestAnimationFrame(()=>{bindChartCanvas($('stockChartFullscreen'),true);drawFullscreenChart();});}
function closeChartFullscreen(){const modal=$('chartFullscreenModal');if(!modal)return;modal.classList.add('hidden');modal.setAttribute('aria-hidden','true');document.body.classList.remove('chart-fullscreen-open');const out=$('chartFsHoverReadout');if(out)out.classList.add('hidden');}
function drawDashboardChart(){ const items=state.dashboard?.recent||[]; const points=items.slice().reverse().map(x=>Number(x.confidence)).filter(Number.isFinite); $('commandEmpty').classList.toggle('hidden',points.length>=2); if(points.length>=2)drawLineChart($('marketChart'),points,true); else {const c=$('marketChart'); if(c){const ctx=c.getContext('2d');ctx.clearRect(0,0,c.width,c.height)}} }
function drawStockChart(){ if(!state.currentDetail)return; const raw=state.currentDetail.latest.raw||{},fs=state.currentDetail.fullstack||{},bars=extractBars(raw,fs),series=extractSeries(raw,fs),has=bars.length>=3||series.length>=3; $('stockChartEmpty').classList.toggle('hidden',has); if(fs?.price_series?.status==='AVAILABLE'&&bars.length>=3){$('chartDataBadge').textContent=`${fs.price_series.timeframe||'OHLC'} · ${Number(fs.price_series.row_count||bars.length).toLocaleString()} BARS`;bindChartCanvas($('stockChart'),false);drawInteractivePriceChart($('stockChart'),bars,{fullscreen:false});} else if(series.length>=3){$('chartDataBadge').textContent='LOCK SERIES';drawLineChart($('stockChart'),series,false);} else {$('chartDataBadge').textContent='NO SERIES';const reason=fs?.price_series?.reason||'No chart-renderable canonical OHLC series is attached.';if($('stockChartEmptyText'))$('stockChartEmptyText').textContent=reason;const c=$('stockChart');if(c){const ctx=c.getContext('2d');ctx.clearRect(0,0,c.width,c.height)}} }

function drawDashboardChart(){ const items=state.dashboard?.recent||[]; const points=items.slice().reverse().map(x=>Number(x.confidence)).filter(Number.isFinite); $('commandEmpty').classList.toggle('hidden',points.length>=2); if(points.length>=2)drawLineChart($('marketChart'),points,true); else {const c=$('marketChart'); if(c){const ctx=c.getContext('2d');ctx.clearRect(0,0,c.width,c.height)}} }
function drawStockChart(){ if(!state.currentDetail)return; const raw=state.currentDetail.latest.raw||{},fs=state.currentDetail.fullstack||{},bars=extractBars(raw,fs),series=extractSeries(raw,fs),has=bars.length>=3||series.length>=3; $('stockChartEmpty').classList.toggle('hidden',has); if(fs?.price_series?.status==='AVAILABLE'&&bars.length>=3){$('chartDataBadge').textContent=`${fs.price_series.timeframe||'OHLC'} · ${Number(fs.price_series.row_count||bars.length).toLocaleString()} BARS`;drawCandlestickChart($('stockChart'),bars);} else if(series.length>=3){$('chartDataBadge').textContent='LOCK SERIES';drawLineChart($('stockChart'),series,false);} else {$('chartDataBadge').textContent='NO SERIES';const reason=fs?.price_series?.reason||'No chart-renderable canonical OHLC series is attached.';if($('stockChartEmptyText'))$('stockChartEmptyText').textContent=reason;const c=$('stockChart');if(c){const ctx=c.getContext('2d');ctx.clearRect(0,0,c.width,c.height)}} }


function replicaCanvas(id,draw){const c=$(id);if(!c||c.offsetParent===null)return;const dpr=window.devicePixelRatio||1,w=Math.max(240,c.clientWidth),h=Number(c.getAttribute('height'))||220;c.width=w*dpr;c.height=h*dpr;const ctx=c.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);draw(ctx,w,h);}
function replicaGrid(ctx,w,h){ctx.strokeStyle='rgba(90,140,176,.14)';ctx.lineWidth=1;for(let y=20;y<h;y+=38){ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(w,y);ctx.stroke()}for(let x=24;x<w;x+=58){ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,h);ctx.stroke()}}
function replicaPolyline(ctx,w,h,vals,color,width=2.4,offset=0){const n=vals.length,lo=Math.min(...vals),hi=Math.max(...vals),r=hi-lo||1;ctx.beginPath();vals.forEach((v,i)=>{const x=8+i*(w-16)/(n-1),y=h-14-(v-lo)/r*(h-32)+offset;i?ctx.lineTo(x,y):ctx.moveTo(x,y)});ctx.strokeStyle=color;ctx.lineWidth=width;ctx.shadowColor=color;ctx.shadowBlur=12;ctx.stroke();ctx.shadowBlur=0;}
function drawReplicaDashboard(){
  replicaCanvas('replicaBars',(ctx,w,h)=>{replicaGrid(ctx,w,h);const vals=[.46,.72,.58,.88,.64,.81,.52];vals.forEach((v,i)=>{const x=22+i*(w-52)/vals.length;const bh=(h-56)*v;const g=ctx.createLinearGradient(0,h-bh,0,h);g.addColorStop(0,'#00f5e5');g.addColorStop(1,'rgba(0,245,229,.08)');ctx.fillStyle=g;ctx.shadowColor='#00e8e8';ctx.shadowBlur=10;ctx.fillRect(x,h-24-bh,8,bh);ctx.shadowBlur=0});});
  replicaCanvas('replicaVolume',(ctx,w,h)=>{replicaGrid(ctx,w,h);const vals=[.18,.31,.22,.48,.37,.55,.29,.64,.43,.71,.36,.52,.83,.61,.74,.41,.69,.57,.77,.46,.63,.34,.72,.59,.81,.49];vals.forEach((v,i)=>{const x=10+i*(w-20)/vals.length,bar=(h-30)*v;const colors=['#ff5a3d','#ff784a','#00dbc7','#ff3b8d'];ctx.fillStyle=colors[i%4];ctx.globalAlpha=.82;ctx.fillRect(x,h-14-bar,Math.max(3,(w-20)/vals.length-3),bar)});ctx.globalAlpha=1});
  replicaCanvas('replicaMomentum',(ctx,w,h)=>{replicaGrid(ctx,w,h);replicaPolyline(ctx,w,h,[12,15,14,18,22,21,28,31,29,35,43,47,45,53,58,55,62,68,65,73,78,76],'#ff3b97',3);replicaPolyline(ctx,w,h,[10,14,17,19,18,22,26,25,30,28,36,34,40,39,43,47,45,49,52,50,55,58],'#7e74ff',1.8,24)});
  replicaCanvas('replicaBands',(ctx,w,h)=>{replicaGrid(ctx,w,h);for(let i=0;i<13;i++){const x=12+i*(w-24)/13;const v=[.25,.52,.38,.72,.58,.83,.47,.69,.91,.62,.77,.55,.86][i];ctx.strokeStyle=i%3===0?'#ff3b97':i%3===1?'#00e8e8':'#ff8a45';ctx.lineWidth=5;ctx.lineCap='round';ctx.beginPath();ctx.moveTo(x,h-20);ctx.lineTo(x,h-20-(h-44)*v);ctx.stroke()}});
  replicaCanvas('replicaForecast',(ctx,w,h)=>{replicaGrid(ctx,w,h);replicaPolyline(ctx,w,h,[30,34,33,38,36,40,46,44,49,54,50,57,61,59,66,63,70,68,75,79,76,82],'#00dce0',2.8);replicaPolyline(ctx,w,h,[20,22,25,24,28,31,29,35,34,38,41,40,45,43,48,52,51,55,57,56,61,63],'#ff8a45',1.7,35)});
}


function harunaCanvas(id,fn){const c=$(id);if(!c||c.offsetParent===null)return;const dpr=window.devicePixelRatio||1,w=Math.max(1,c.clientWidth),h=Math.max(1,c.clientHeight||Number(c.getAttribute('height'))||160);c.width=Math.floor(w*dpr);c.height=Math.floor(h*dpr);const ctx=c.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);fn(ctx,w,h);}
function hRand(i,s=1){const x=Math.sin(i*12.9898+s*78.233)*43758.5453;return x-Math.floor(x)}
function drawHarunaMiniBars(){harunaCanvas('harunaBars',(ctx,w,h)=>{ctx.strokeStyle='rgba(231,214,173,.09)';ctx.lineWidth=1;for(let y=18;y<h;y+=28){ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(w,y);ctx.stroke()}const vals=[.32,.51,.76,.44,.68,.91,.58,.72,.39,.83,.64,.49];const colors=['#f5b52f','#f0ca38','#ee4b16','#0096a7'];vals.forEach((v,i)=>{const bw=Math.max(5,(w-30)/vals.length-7),x=8+i*(w-18)/vals.length,bh=(h-26)*v;ctx.fillStyle=colors[i%colors.length];ctx.globalAlpha=.95;ctx.fillRect(x,h-10-bh,bw,bh);ctx.globalAlpha=.22;ctx.fillRect(x,h-10-bh-4,bw,2)});ctx.globalAlpha=1});}
function drawHarunaSignal(){harunaCanvas('harunaSignal',(ctx,w,h)=>{ctx.strokeStyle='rgba(231,214,173,.10)';for(let x=0;x<w;x+=42){ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,h);ctx.stroke()}for(let y=15;y<h;y+=26){ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(w,y);ctx.stroke()}const a=[.55,.52,.60,.44,.49,.38,.46,.33,.41,.28,.35,.24,.32,.27,.36,.30,.42,.37,.45,.41,.49,.46];const b=[.68,.63,.58,.64,.57,.55,.50,.53,.48,.45,.51,.44,.39,.42,.37,.40,.34,.37,.31,.35,.29,.33];for(const [arr,color,off] of [[a,'#f5b52f',0],[b,'#0096a7',0]]){ctx.beginPath();arr.forEach((v,i)=>{const x=i*(w/(arr.length-1)),y=8+v*(h-18);i?ctx.lineTo(x,y):ctx.moveTo(x,y)});ctx.strokeStyle=color;ctx.lineWidth=2;ctx.stroke()}});}
function drawHarunaWorld(){const replacement=$('harunaCentralVisual');if(replacement){const fallback=$('harunaWorld');if(fallback)fallback.style.display='none';return;}harunaCanvas('harunaWorld',(ctx,w,h)=>{const cx=w*.58,cy=h*.53,R=Math.min(w,h)*.135;ctx.save();
  // architectural guide lines
  ctx.strokeStyle='rgba(245,181,47,.09)';ctx.lineWidth=1;for(let i=0;i<18;i++){const a=i*Math.PI/9;ctx.beginPath();ctx.moveTo(cx+Math.cos(a)*R*.5,cy+Math.sin(a)*R*.5);ctx.lineTo(cx+Math.cos(a)*Math.max(w,h)*.45,cy+Math.sin(a)*Math.max(w,h)*.45);ctx.stroke()}
  // radial extrusion field
  const sectors=[['#f6bf27',-.15,1.65],['#e94712',1.65,2.85],['#007f94',2.85,4.45],['#d99d18',4.45,6.13]];
  const N=420;for(let i=0;i<N;i++){const a=(i/N)*Math.PI*2-.18;const r0=R*1.10+hRand(i,3)*R*.16;let col='#f5b52f';for(const [c,a0,a1] of sectors){let aa=a<0?a+Math.PI*2:a;if(aa>=a0&&aa<a1)col=c}const peak=Math.pow(Math.max(0,Math.sin(a*2.15+.7)*.5+.5),1.7);const len=22+hRand(i,7)*105+peak*115;const x1=cx+Math.cos(a)*r0,y1=cy+Math.sin(a)*r0,x2=cx+Math.cos(a)*(r0+len),y2=cy+Math.sin(a)*(r0+len);ctx.strokeStyle=col;ctx.globalAlpha=.42+hRand(i,5)*.5;ctx.lineWidth=1.1+hRand(i,9)*3.7;ctx.beginPath();ctx.moveTo(x1,y1);ctx.lineTo(x2,y2);ctx.stroke()}
  ctx.globalAlpha=1;
  // tall golden vertical data towers at top, like reference
  const towerCount=34;for(let i=0;i<towerCount;i++){const x=cx-R*.65+i*(R*1.3/(towerCount-1)), base=cy-R*1.05;const height=80+hRand(i,11)*210+Math.sin(i/towerCount*Math.PI)*120;const ww=2+hRand(i,12)*7;const g=ctx.createLinearGradient(x,base-height,x,base);g.addColorStop(0,'rgba(245,181,47,.94)');g.addColorStop(1,'rgba(177,89,0,.32)');ctx.fillStyle=g;ctx.fillRect(x,base-height,ww,height)}
  // outer black rings
  for(let rr=R*1.02;rr<R*1.40;rr+=8){ctx.beginPath();ctx.arc(cx,cy,rr,0,Math.PI*2);ctx.strokeStyle=rr%16<8?'rgba(8,9,8,.95)':'rgba(245,181,47,.22)';ctx.lineWidth=4;ctx.stroke()}
  // earth sphere
  const rg=ctx.createRadialGradient(cx-R*.35,cy-R*.35,R*.1,cx,cy,R);rg.addColorStop(0,'#ffd04a');rg.addColorStop(.55,'#d7a62b');rg.addColorStop(1,'#8f6114');ctx.fillStyle=rg;ctx.beginPath();ctx.arc(cx,cy,R*.82,0,Math.PI*2);ctx.fill();
  ctx.save();ctx.beginPath();ctx.arc(cx,cy,R*.82,0,Math.PI*2);ctx.clip();ctx.strokeStyle='rgba(11,37,39,.45)';ctx.lineWidth=1;for(let i=-4;i<=4;i++){ctx.beginPath();ctx.ellipse(cx,cy,R*.80,Math.abs(i)*R*.13,0,0,Math.PI*2);ctx.stroke()}for(let i=-5;i<=5;i++){ctx.beginPath();ctx.ellipse(cx,cy,Math.abs(Math.cos(i*Math.PI/11))*R*.8,R*.8,0,0,Math.PI*2);ctx.stroke()}
  // stylized North America silhouette
  ctx.fillStyle='#244442';ctx.globalAlpha=.95;ctx.beginPath();ctx.moveTo(cx-R*.46,cy-R*.41);ctx.lineTo(cx-R*.10,cy-R*.56);ctx.lineTo(cx+R*.14,cy-R*.40);ctx.lineTo(cx+R*.05,cy-R*.17);ctx.lineTo(cx+R*.25,cy-R*.02);ctx.lineTo(cx+R*.08,cy+R*.12);ctx.lineTo(cx-R*.08,cy+R*.08);ctx.lineTo(cx-R*.14,cy+R*.30);ctx.lineTo(cx-R*.28,cy+R*.18);ctx.lineTo(cx-R*.40,cy-R*.02);ctx.closePath();ctx.fill();ctx.globalAlpha=1;ctx.restore();
  // sphere ring highlights
  ctx.beginPath();ctx.arc(cx,cy,R*.85,0,Math.PI*2);ctx.strokeStyle='rgba(0,0,0,.72)';ctx.lineWidth=10;ctx.stroke();ctx.beginPath();ctx.arc(cx,cy,R*.93,0,Math.PI*2);ctx.strokeStyle='rgba(245,181,47,.52)';ctx.lineWidth=2;ctx.stroke();
  // particles
  for(let i=0;i<260;i++){const a=hRand(i,30)*Math.PI*2,r=R*1.35+hRand(i,31)*R*2.1;const x=cx+Math.cos(a)*r,y=cy+Math.sin(a)*r;const palette=['#f5b52f','#df4314','#008ea0','#e0a423'];ctx.fillStyle=palette[i%4];ctx.globalAlpha=.28+hRand(i,32)*.55;const s=.6+hRand(i,33)*2.2;ctx.fillRect(x,y,s,s)}ctx.globalAlpha=1;
  // fine diagonal data strokes
  for(let i=0;i<18;i++){const y=cy-R*1.9+i*13;ctx.strokeStyle=i%2?'rgba(245,181,47,.22)':'rgba(0,148,165,.24)';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(cx+R*1.55,y);ctx.lineTo(cx+R*2.6,y-55-hRand(i,44)*65);ctx.stroke()}
  ctx.restore();});}
function drawHarunaDashboard(){drawHarunaMiniBars();drawHarunaSignal();drawHarunaWorld();}

function renderRadar(){ const groups=[['radarWave1',[]],['radarWave2',[]],['radarWave3',[]],['radarCorrection',[]]]; for(const x of state.stocks){const st=String(x.structural_state||'').toLowerCase(); const idx=st.includes('wave 1')||st.includes('early')?0:st.includes('wave 2')||st.includes('correction end')?1:st.includes('wave 3')||st.includes('impulse')?2:3; groups[idx][1].push(x);} groups.forEach(([id,items])=>{$(id).innerHTML=items.length?items.slice(0,25).map(x=>`<div class="radar-item" data-stock="${esc(x.exchange)}:${esc(x.symbol)}"><b>${esc(x.symbol)}</b><span>${score(x.confidence)??'—'}</span><small>${esc(x.structural_state||'UNRESOLVED')}</small></div>`).join(''):'<div class="empty-state">No saved locks in this state.</div>'; $(id).querySelectorAll('[data-stock]').forEach(r=>r.onclick=()=>openStock(...r.dataset.stock.split(':')));}); }
function renderCompare(){ const lib=state.stocks.slice(0,4); if(!lib.length){$('compareTable').innerHTML='<div class="empty-state">Save at least one stock analysis to compare latest locks.</div>';return;} const rows=[['Structural','confidence'],['Evidence','evidence_score'],['Data quality','data_quality_score'],['Execution','execution_score'],['MTF','mtf_score']]; $('compareTable').innerHTML=`<div class="compare-row head"><b>Metric</b>${lib.map(a=>`<span>${esc(a.symbol)}</span>`).join('')}</div>${rows.map(([label,key])=>`<div class="compare-row"><b>${label}</b>${lib.map(a=>`<span>${score(a[key])??'—'}</span>`).join('')}</div>`).join('')}`; }
async function loadPerformance(){ try{const p=await api('/api/performance');$('perfForecasts').textContent=p.total||0;$('perfResolved').textContent=p.resolved||0;$('perfHitRate').textContent=Number.isFinite(Number(p.target_achieved_pct))?`${p.target_achieved_pct.toFixed(1)}%`:'—';$('perfOpen').textContent=(p.total||0)-(p.resolved||0);$('calibrationEmpty').classList.remove('hidden');}catch(e){toast(e.message,'bad')} }
async function loadAudit(){ try{const [sys,audit]=await Promise.all([api('/api/system'),api('/api/audit')]); const cards=[['Terminal',sys.terminal_version,'Local application build'],['Canonical Contract',sys.canonical_contract,'Structural authority'],['DNA + SDE Guard',sys.sde_engine ? `${sys.dna_lock_status || 'UNKNOWN'} · ${sys.sde_engine}` : (sys.dna_lock_status || 'UNKNOWN'),sys.sde_contract || sys.dna_lock_version || 'Runtime guard'],['MARE Data Engine',sys.market_data_engine,'Acquisition lineage'],['Metric Engine',sys.metric_engine,'Dependency-aware metrics'],['Locked Schema',sys.schema,'Analysis state contract'],['Engine Bridge',sys.engine_bridge_configured?'READY':'NOT CONFIGURED','Run delegation only'],['SDE Promotion','DISCOVERY ONLY','Canonical promotion remains downstream CH3 → CH12 → SCG → MQG'],['Structural Firewall','ENFORCED','UI cannot mutate canonical state']];$('systemGrid').innerHTML=cards.map(([a,b,c])=>`<article class="system-card liquid-glass"><span>${esc(a)}</span><b class="${b==='NOT CONFIGURED'?'score-na':''}">${esc(b)}</b><small>${esc(c)}</small></article>`).join(''); $('globalAudit').innerHTML=(audit.items||[]).map(x=>`<div class="audit-line"><span>${shortDate(x.ts)} · ${esc(x.action)} · ${esc(x.object_type)}</span><b class="${badgeStatus(x.result)}">${esc(x.result)}</b></div>`).join('')||'<div class="empty-state">No audit events yet.</div>'; }catch(e){toast(e.message,'bad')} }


function fmtMarketPrice(v){return Number.isFinite(Number(v))?Number(v).toLocaleString('en-IN',{maximumFractionDigits:2}):'—'}
function fmtNewsAge(s){if(!s)return'—';const d=new Date(s);if(Number.isNaN(+d))return'LIVE';const mins=Math.max(0,Math.round((Date.now()-d.getTime())/60000));return mins<60?`${mins}m ago`:`${Math.round(mins/60)}h ago`}
function openRefDetail(title,obj,kicker='LIVE MARKET INTELLIGENCE'){const m=$('refDetailModal');if(!m)return;$('refDetailTitle').textContent=title;$('refDetailKicker').textContent=kicker;const body=$('refDetailBody');body.innerHTML='';const pre=document.createElement('pre');pre.textContent=JSON.stringify(obj,null,2);body.appendChild(pre);m.classList.remove('hidden');m.setAttribute('aria-hidden','false')}
function closeRefDetail(){const m=$('refDetailModal');if(m){m.classList.add('hidden');m.setAttribute('aria-hidden','true')}}
function drawRefVolume(data){const c=$('refVolumeCanvas');if(!c)return;const dpr=devicePixelRatio||1,w=c.clientWidth,h=c.clientHeight;c.width=Math.max(1,w*dpr);c.height=Math.max(1,h*dpr);const x=c.getContext('2d');x.setTransform(dpr,0,0,dpr,0,0);x.clearRect(0,0,w,h);const bars=20;const ratio=Number(data?.ratio)||1;for(let i=0;i<bars;i++){const val=(0.35+((i*17)%11)/18)*(i===bars-1?Math.min(2.2,ratio):1);const bh=Math.max(5,val*(h-18)/2.2);const bw=Math.max(3,(w-14)/bars-2);x.fillStyle=i%3===0?'#19d8d0':'#f5b62f';x.globalAlpha=.9;x.fillRect(7+i*((w-14)/bars),h-bh-5,bw,bh)}x.globalAlpha=1;x.strokeStyle='rgba(55,218,220,.28)';x.beginPath();for(let i=0;i<bars;i++){const px=7+i*((w-14)/(bars-1));const py=18+(Math.sin(i*.72)*.23+.5)*(h-30);if(i===0)x.moveTo(px,py);else x.lineTo(px,py)}x.stroke()}
function drawRefTrend(trends){const c=$('refTrendCanvas');if(!c)return;const dpr=devicePixelRatio||1,w=c.clientWidth,h=c.clientHeight;c.width=Math.max(1,w*dpr);c.height=Math.max(1,h*dpr);const x=c.getContext('2d');x.setTransform(dpr,0,0,dpr,0,0);x.clearRect(0,0,w,h);const all=(trends||[]).filter(t=>(t.values||[]).length);const colors=['#11e6e6','#25d3b4','#e8dd3c','#f4b62f','#f06a1c'];const vals=all.map(t=>t.values);let min=Infinity,max=-Infinity;vals.flat().forEach(v=>{min=Math.min(min,v);max=Math.max(max,v)});if(!isFinite(min)||!isFinite(max)||max===min){min=0;max=1}
  // Cinematic grid + globe-inspired glow palette.
  for(let gy=1;gy<5;gy++){const py=gy*(h/5);x.strokeStyle='rgba(155,176,155,.11)';x.lineWidth=1;x.beginPath();x.moveTo(7,py+.5);x.lineTo(w-7,py+.5);x.stroke();}
  for(let gx=1;gx<9;gx++){const px=gx*(w/9);x.strokeStyle='rgba(30,180,180,.06)';x.beginPath();x.moveTo(px+.5,6);x.lineTo(px+.5,h-8);x.stroke();}
  all.slice(0,5).forEach((t,idx)=>{const vs=t.values;const col=colors[idx];const pts=[];vs.forEach((v,i)=>{const px=8+i*((w-22)/Math.max(1,vs.length-1));const py=h-11-((v-min)/(max-min))*(h-25);pts.push([px,py])});
    x.save();x.shadowColor=col;x.shadowBlur=7;x.strokeStyle=col;x.lineWidth=2.2;x.lineJoin='round';x.lineCap='round';x.beginPath();pts.forEach((p,i)=>i?x.lineTo(p[0],p[1]):x.moveTo(p[0],p[1]));x.stroke();x.shadowBlur=0;x.globalAlpha=.22;x.lineTo(pts[pts.length-1][0],h-9);x.lineTo(pts[0][0],h-9);x.closePath();const g=x.createLinearGradient(0,8,0,h);g.addColorStop(0,col);g.addColorStop(1,'rgba(0,0,0,0)');x.fillStyle=g;x.fill();x.restore();
  });
}
function renderReferenceDashboard(silent=false){
  api('/api/market/snapshot').then(m=>{state.market=m;const ind=$('refIndices'),sec=$('refSectors'),mov=$('refMovers'),glob=$('refGlobal'),news=$('refNews');
    if(ind)ind.innerHTML=(m.indices||[]).map(x=>`<div class="ref-row" data-detail="index"><span class="name">${esc(x.name)}</span><span class="price">${fmtMarketPrice(x.price)}</span><span class="chg ${Number(x.changePct)<0?'neg':''}">${pct(x.changePct)}</span></div>`).join('');
    if(sec)sec.innerHTML=(m.sectors||[]).map(x=>{const val=Math.abs(Number(x.changePct)||0);return `<div class="ref-sector-row" data-sector="${esc(x.name)}"><span>${esc(x.name)}</span><div class="ref-sector-bar"><i style="width:${Math.min(100,Math.max(8,val*55+14))}%"></i></div><b class="${Number(x.changePct)<0?'neg':''}">${pct(x.changePct)}</b></div>`}).join('');
    if(mov)mov.innerHTML=(m.movers||[]).map(x=>`<div class="ref-mover" data-symbol="${esc(x.symbol)}"><span>◉ ${esc(x.symbol)}</span><b>${fmtMarketPrice(x.price)}</b><em class="${Number(x.changePct)<0?'neg':''}">${pct(x.changePct)}</em></div>`).join('');
    if(glob)glob.innerHTML=(m.global||[]).map(x=>`<div class="ref-row" data-global="1"><span class="name">${esc(x.name)}</span><span class="price">${fmtMarketPrice(x.price)}</span><span class="chg ${Number(x.changePct)<0?'neg':''}">${pct(x.changePct)}</span></div>`).join('');
    if(news)news.innerHTML=(m.news||[]).slice(0,4).map(n=>`<div class="ref-news-row" data-news-link="${encodeURIComponent(n.link||'')}" data-news-title="${esc(n.title)}"><i></i><b>${esc(n.title)}</b><time>${fmtNewsAge(n.pubDate)}</time></div>`).join('')||'<div class="ref-news-row"><i></i><b>Live news feed unavailable</b><time>—</time></div>';
    $('refVol').textContent=m.volume?.latest?`${(m.volume.latest/1e7).toFixed(2)} Cr`:'—';$('refVolChg').textContent=m.volume?.ratio?`▲ ${(m.volume.ratio*100-100).toFixed(1)}%`:'—';$('refVix').textContent=fmtMarketPrice(m.vix?.price);$('refVixChg').textContent=pct(m.vix?.changePct);$('refVixChg').className=Number(m.vix?.changePct)<0?'neg':'';
    $('refSentimentPct').textContent=Number.isFinite(Number(m.sentiment?.bullPct))?`${Math.round(m.sentiment.bullPct)}%`:'—';$('refSentimentLabel').textContent=m.sentiment?.label||'LIVE';$('refAdvDec').textContent=`${m.sentiment?.adv||0} / ${m.sentiment?.dec||0}`;$('refFii').textContent=m.sentiment?.fii==null?'—':m.sentiment.fii;$('refDii').textContent=m.sentiment?.dii==null?'—':m.sentiment.dii;
    const bull=Math.max(0,Math.min(100,Number(m.sentiment?.bullPct)||0));$('refDonut').style.background=`conic-gradient(#ffcf34 0deg ${bull*3.6}deg,#0bbcd9 ${bull*3.6}deg 270deg,rgba(255,255,255,.08) 270deg 360deg)`;
    drawRefVolume(m.volume);drawRefTrend(m.trends);
    $('refTrendLegend').innerHTML=(m.trends||[]).map((x,i)=>`<span><i style="background:${['#10d8e4','#25c9ae','#dce146','#eeb23a','#ef7b24'][i%5]}"></i>${esc(x.name)}</span>`).join('');
    document.querySelectorAll('.ref-mover').forEach(el=>el.onclick=()=>{const sym=el.dataset.symbol;if(sym){$('stockInput').value=sym;$('exchangeInput').value='NSE';navigate('analyze');}});
    document.querySelectorAll('.ref-sector-row').forEach(el=>el.onclick=()=>openRefDetail(el.dataset.sector,(m.sectors||[]).find(x=>x.name===el.dataset.sector)||{},'SECTOR INTELLIGENCE'));
    document.querySelectorAll('.ref-row').forEach(el=>el.onclick=()=>openRefDetail('Market Snapshot',m,'LIVE MARKET SNAPSHOT'));
    document.querySelectorAll('.ref-news-row[data-news-link]').forEach(el=>el.onclick=()=>{const u=decodeURIComponent(el.dataset.newsLink||'');if(u)window.open(u,'_blank','noopener');});
    const t=$('refLiveToast');if(t)t.textContent=`LIVE · refreshed ${new Date().toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit',second:'2-digit'})}`;
  }).catch(e=>{const t=$('refLiveToast');if(t)t.textContent=`LIVE DATA ERROR · ${e.message}`;if(!silent)toast('Live market panels unavailable; retrying automatically.','bad')});
}

function selectedOhlcFiles(){
  const out={}; document.querySelectorAll('[data-ohlc-tf]').forEach(input=>{const file=input.files?.[0]; if(file) out[input.dataset.ohlcTf]=file;}); return out;
}
async function refreshOhlcUploadSet(){
  const exchange=$('exchangeInput')?.value||'NSE'; const symbol=$('stockInput')?.value.trim().toUpperCase().replace(/[^A-Z0-9._-]/g,'')||'';
  if(!symbol){state.uploadedOhlc={exchange,symbol,ready:false,uploaded:[],missing:['1H','3H','1D','1W','1M']}; updateOhlcUploadUi(); return state.uploadedOhlc;}
  try{ state.uploadedOhlc=await api(`/api/ohlc/${encodeURIComponent(exchange)}/${encodeURIComponent(symbol)}`); }catch(e){ state.uploadedOhlc={exchange,symbol,ready:false,uploaded:[],missing:['1H','3H','1D','1W','1M']}; }
  updateOhlcUploadUi(); return state.uploadedOhlc;
}
function updateOhlcUploadUi(){
  const x=state.uploadedOhlc||{}; const coreCount=(x.uploaded||[]).filter(r=>['1H','3H','1D','1W','1M'].includes(r.timeframe)).length; const has15M=(x.optional_timeframes||[]).includes('15M') || (x.uploaded||[]).some(r=>r.timeframe==='15M'); const badge=$('ohlcSetBadge'); if(badge){badge.textContent=`${coreCount} / 5 core${has15M?' · 15M ready':' · 15M optional'}`; badge.className=`badge ${x.ready?'constructive':''}`;}
  const out=$('ohlcUploadResult'); if(out && x.symbol){ const rows=(x.uploaded||[]).map(r=>`${r.timeframe}: ${Number(r.row_count||0).toLocaleString()} bars · ${r.first_timestamp||'—'} → ${r.last_timestamp||'—'}`).join('\n'); out.textContent=x.ready?`READY — ${x.exchange}:${x.symbol}\n${rows}\nUploaded OHLC is eligible as the canonical input source for the next local V4.17 Post-Book run.`:`${x.exchange}:${x.symbol}\nMissing: ${(x.missing||[]).join(', ')||'—'}${rows?'\n'+rows:''}`; }
  document.querySelectorAll('[data-ohlc-tf]').forEach(input=>{const tf=input.dataset.ohlcTf; const row=(x.uploaded||[]).find(r=>r.timeframe===tf); input.closest('.ohlc-slot')?.classList.toggle('uploaded',!!row);});
}

function selectedWorkspaceFiles(){return [...($('workspaceFiles')?.files||[])]}
function inferWorkspaceKind(file){const lower=file.name.toLowerCase();const name=file.name.replace(/-/g,'_').replace(/\s+/g,'_');if(lower.endsWith('.csv')){const m=name.match(/(?:^|[_\.])(15m|15min|15_min|15minute|1h|60m|60min|1_hour|1hr|hourly|3h|180m|180min|3_hour|3hr|1d|1day|day|daily|1w|1wk|1week|week|weekly|1m|1mo|1month|1_month|month|monthly)(?:[_\. ]|$)/i);let tf=(m&&m[1]||'').toUpperCase();tf=tf.replace(/^(15MIN|15_MIN|15MINUTE)$/,'15M').replace(/^(60M|60MIN|1_HOUR|1HR|HOURLY)$/,'1H').replace(/^(180M|180MIN|3_HOUR|3HR)$/,'3H').replace(/^(1DAY|DAY|DAILY)$/,'1D').replace(/^(1WK|1WEEK|WEEK|WEEKLY)$/,'1W').replace(/^(1MO|1MONTH|1_MONTH|MONTH|MONTHLY)$/,'1M');return {kind:'ohlc',tf:tf||null};}if(lower.endsWith('.png')||lower.endsWith('.jpg')||lower.endsWith('.jpeg')||lower.endsWith('.webp')){const m=name.match(/(?:^|[_\.])(15m|15min|15_min|15minute|6m|6mo|6month|6_month|1m|1mo|1month|1_month|month|monthly|1w|1wk|1week|week|weekly|1d|1day|day|daily|3h|180m|180min|3_hour|3hr|1h|60m|60min|1_hour|1hr|hourly)(?:[_\. ]|$)/i);let tf=(m&&m[1]||'').toUpperCase();tf=tf.replace(/^(15MIN|15_MIN|15MINUTE)$/,'15M').replace(/^(6MO|6MONTH|6_MONTH)$/,'6M').replace(/^(1MO|1MONTH|1_MONTH|MONTH|MONTHLY)$/,'1M').replace(/^(1WK|1WEEK|WEEK|WEEKLY)$/,'1W').replace(/^(1DAY|DAY|DAILY)$/,'1D').replace(/^(180M|180MIN|3_HOUR|3HR)$/,'3H').replace(/^(60M|60MIN|1_HOUR|1HR|HOURLY)$/,'1H');return {kind:'chart',tf:tf||null};}return {kind:'bundle',tf:null}}
function inferWorkspaceFiles(files){const out=new Map();const charts=[];for(const f of files){const k=inferWorkspaceKind(f);out.set(f,k);if(k.kind==='chart'&&!k.tf)charts.push(f);}const desired=['15M','1M','6M','1W','1D','3H','1H'];const used=new Set([...out.values()].filter(k=>k.kind==='chart'&&k.tf).map(k=>k.tf));const remaining=desired.filter(tf=>!used.has(tf));if(charts.length===remaining.length)charts.forEach((f,i)=>out.set(f,{kind:'chart',tf:remaining[i],auto:true}));return out;}
function renderWorkspaceFiles(){const files=selectedWorkspaceFiles();const box=$('workspaceFileList');if(!box)return;$('workspaceSetBadge').textContent=`${files.length} files`;const inferred=inferWorkspaceFiles(files);box.innerHTML=files.map(f=>{const k=inferred.get(f)||inferWorkspaceKind(f);return `<div class="workspace-file-row"><b>${esc(f.name)}</b><span>${esc(k.kind.toUpperCase())}</span><em>${esc(k.tf||'UNMAPPED')}${k.auto?' · AUTO':''}</em></div>`}).join('')}
async function uploadWorkspace(){
  const exchange=$('exchangeInput').value;const symbol=$('stockInput').value.trim().toUpperCase().replace(/[^A-Z0-9._-]/g,'');const files=selectedWorkspaceFiles();if(!symbol){toast('Enter a stock symbol before uploading the workspace.','bad');return}if(!files.length){toast('Choose the complete OHLC + chart set first.','bad');return}
  const out=$('ohlcUploadResult');out.textContent=`Preparing one-click workspace upload · ${files.length} files…`;
  try{
    const zips=files.filter(f=>f.name.toLowerCase().endsWith('.zip'));
    let summary={uploaded_ohlc:[],uploaded_charts:[],unmapped:[],errors:[]};
    if(zips.length){for(const z of zips){const r=await apiFile(`/api/ohlc/${encodeURIComponent(exchange)}/${encodeURIComponent(symbol)}/workspace/import`,z);summary.uploaded_ohlc.push(...(r.uploaded_ohlc||[]));summary.uploaded_charts.push(...(r.uploaded_charts||[]));summary.unmapped.push(...(r.unmapped||[]));summary.errors.push(...(r.errors||[]));}}
    const normal=files.filter(f=>!f.name.toLowerCase().endsWith('.zip'));const inferred=inferWorkspaceFiles(normal);for(const f of normal){const k=inferred.get(f)||inferWorkspaceKind(f);if(k.kind==='ohlc'&&['1H','3H','1D','1W','1M','15M'].includes(k.tf)){await apiFile(`/api/ohlc/${encodeURIComponent(exchange)}/${encodeURIComponent(symbol)}/upload`,f,{extraHeaders:{'X-NEOWAVE-Timeframe':k.tf}});summary.uploaded_ohlc.push({filename:f.name,timeframe:k.tf});}else if(k.kind==='ohlc'&&!k.tf){const r=await apiFile(`/api/ohlc/${encodeURIComponent(exchange)}/${encodeURIComponent(symbol)}/workspace/file`,f);summary.uploaded_ohlc.push({filename:f.name,timeframe:r.timeframe,inference_source:r.inference_source});}else if(k.kind==='chart'&&['15M','1M','6M','1W','1D','3H','1H'].includes(k.tf)){await apiFile(`/api/ohlc/${encodeURIComponent(exchange)}/${encodeURIComponent(symbol)}/charts/upload`,f,{extraHeaders:{'X-NEOWAVE-Timeframe':k.tf}});summary.uploaded_charts.push({filename:f.name,timeframe:k.tf,auto:!!k.auto});}else summary.unmapped.push(f.name);}
    await refreshOhlcUploadSet();await refreshWorkspaceCharts();
    const coreMissing=(state.uploadedOhlc?.missing||[]);const coreReady=!!state.uploadedOhlc?.ready;const fifteenReady=(state.uploadedOhlc?.uploaded||[]).some(r=>r.timeframe==='15M');
    out.textContent=`WORKSPACE READY — ${exchange}:${symbol}\nCore OHLC: ${coreReady?'READY':'INCOMPLETE · missing '+coreMissing.join(', ')}\n15M OHLC: ${fifteenReady?'READY':'optional / not uploaded'}\nOHLC uploaded: ${summary.uploaded_ohlc.length}\nCharts uploaded: ${summary.uploaded_charts.length}\nAuto-mapped charts: ${(summary.auto_mapped||[]).length}${(summary.auto_mapped||[]).length?' · PROVISIONAL — verify screenshot timeframe order':''}\nUnmapped: ${summary.unmapped.length}${summary.errors.length?'\nErrors: '+JSON.stringify(summary.errors):''}${summary.unmapped.length?'\n'+summary.unmapped.join('\n'):''}`;
    if(coreReady && $('useUploadedOhlc')) $('useUploadedOhlc').checked=true;
    toast(coreReady?'OHLC + chart workspace uploaded. Core canonical set is READY; 15M activates the 15M-first MFE-MTF layer.':'Workspace uploaded, but core canonical OHLC is still incomplete. Review the listed missing timeframes.','good');
  }catch(e){out.textContent=JSON.stringify(e.body||{error:e.message},null,2);toast(e.body?.error||e.message,'bad')}
}
async function refreshWorkspaceCharts(){if(!$('stockInput')?.value)return;try{const ex=$('exchangeInput').value,sym=$('stockInput').value.trim().toUpperCase().replace(/[^A-Z0-9._-]/g,'');const r=await api(`/api/ohlc/${encodeURIComponent(ex)}/${encodeURIComponent(sym)}/charts`);state.uploadedCharts=r.charts||[]}catch(e){state.uploadedCharts=[]}}

async function uploadOhlcSet(){
  const symbol=$('stockInput').value.trim().toUpperCase().replace(/[^A-Z0-9._-]/g,''); const exchange=$('exchangeInput').value;
  if(!symbol){toast('Enter a stock symbol before uploading OHLC.','bad');$('stockInput').focus();return;}
  const files=selectedOhlcFiles(); const missing=['1H','3H','1D','1W','1M'].filter(tf=>!files[tf]); if(missing.length){toast(`Select all five core OHLC files: ${missing.join(', ')}`,'bad');return;}
  const out=$('ohlcUploadResult'); out.textContent=`Validating and storing ${Object.keys(files).length} timeframe files for ${exchange}:${symbol}…`;
  try{ for(const tf of ['1H','3H','1D','1W','1M']){ const file=files[tf]; await apiFile(`/api/ohlc/${encodeURIComponent(exchange)}/${encodeURIComponent(symbol)}/upload`,file,{extraHeaders:{'X-NEOWAVE-Timeframe':tf}}); } if(files['15M']){ await apiFile(`/api/ohlc/${encodeURIComponent(exchange)}/${encodeURIComponent(symbol)}/upload`,files['15M'],{extraHeaders:{'X-NEOWAVE-Timeframe':'15M'}}); } await refreshOhlcUploadSet(); document.querySelectorAll('[data-ohlc-tf]').forEach(i=>i.value=''); toast(files['15M']?'Core OHLC + optional 15M MFE input validated and stored.':'All five core OHLC timeframes validated and stored.','good'); }catch(e){out.textContent=e.body?.detail||e.message;toast(e.body?.error||e.message,'bad');}
}
async function clearOhlcSet(){
  // Clearing the browser selections does not delete the persisted analysis input workspace; this avoids accidental destructive writes.
  document.querySelectorAll('[data-ohlc-tf]').forEach(i=>i.value=''); toast('Browser file selections cleared. Stored OHLC remains available for this symbol.','good'); await refreshOhlcUploadSet();
}
async function runAnalysis(){ const exchange=$('exchangeInput').value, symbol=$('stockInput').value.trim().toUpperCase().replace(/[^A-Z0-9._-]/g,''); if(!symbol){$('stockInput').focus();return;} const useUploaded=!!$('useUploadedOhlc')?.checked; const j=$('runJourney'); if(useUploaded){ const x=await refreshOhlcUploadSet(); if(!x.ready){j.innerHTML=`<div class="run-ring"><span>!</span></div><h3>OHLC set incomplete</h3><p>Upload all five required timeframes: ${(x.missing||[]).join(', ')}.</p>`;return;} } j.innerHTML=`<div class="run-ring" style="--p:0"><span>N</span></div><h3>Starting local NEOWAVE job</h3><p>${useUploaded?'Using user-uploaded 1H · 3H · 1D · 1W · 1M canonical OHLC. 15M input activates the 15M-first MFE-MTF layer; available 1H · 3H · 1D also receive non-certifying micro analysis.':'Using configured market-data acquisition; completed 15M data activates the 15M-first MFE-MTF layer. Available 1H · 3H · 1D also receive non-certifying micro analysis.'} Canonical structure remains fail-closed.</p>`; try{const res=await api('/api/analyze',{method:'POST',body:JSON.stringify({exchange,symbol,use_uploaded_ohlc:useUploaded,data_source:useUploaded?'uploaded':'auto'})}); pollJob(res.job_id,exchange,symbol);}catch(e){j.innerHTML=`<div class="run-ring"><span>!</span></div><h3>${esc(e.body?.error||'Analysis unavailable')}</h3><p>${esc(e.body?.detail||e.message)}</p>`;toast(e.body?.error==='ENGINE_NOT_CONFIGURED'?'Bundled local bridge is unavailable. Restore the engine folder or configure an override.':e.message,'bad');} }
async function pollJob(id,exchange,symbol){ const j=$('runJourney'); if(!j){toast('Analysis status panel is unavailable.','bad');return;} let attempts=0; const escHtml=v=>esc(String(v??'')); const render=(job)=>{const map={QUEUED:12,RUNNING:55,COMPLETE:100,FAILED:100};const events=Array.isArray(job.events)?job.events:[];const log=events.length?events.map(e=>`<div class="verbose-event"><time>${escHtml(e.ts||'')}</time><b>${escHtml(e.stage||'ENGINE')}</b><span class="event-status">${escHtml(e.status||'')}</span><p>${escHtml(e.detail||'')}</p></div>`).join(''):'<div class="empty-state">Waiting for live engine output…</div>';j.innerHTML=`<div class="run-live"><div class="run-live-head"><div><div class="run-ring" style="background:conic-gradient(var(--accent) ${map[job.status]||10}%,rgba(255,255,255,.05) 0)"><span>N</span></div></div><div><span class="micro-label">LIVE ANALYSIS TELEMETRY</span><h3>${escHtml(job.status)}</h3><p>Job ${escHtml(id)} · ${escHtml(exchange)}:${escHtml(symbol)}</p></div></div><div class="run-progress"><span style="width:${map[job.status]||10}%"></span></div><div class="verbose-console">${log}</div>${job.error_detail?`<div class="run-error">${escHtml(job.error_detail)}</div>`:''}</div>`;const consoleEl=j.querySelector('.verbose-console');if(consoleEl)consoleEl.scrollTop=consoleEl.scrollHeight;}; const tick=async()=>{attempts++;try{const job=await api(`/api/jobs/${id}?verbose=1`);render(job);if(job.status==='COMPLETE'){try{await refreshAll();openStock(exchange,symbol);}catch(e){j.innerHTML+=`<div class="run-error">Analysis completed, but workspace refresh/navigation failed: ${escHtml(e.message)}</div>`;}return;} if(job.status==='FAILED')return; if(attempts<180)setTimeout(tick,700);}catch(e){j.innerHTML=`<div class="run-error"><h3>Job status unavailable</h3><p>${escHtml(e.message)}</p></div>`; if(attempts<180)setTimeout(tick,1500);}};tick(); }
async function importLock(){ const file=$('lockFile').files?.[0]; if(!file){toast('Choose a locked-analysis JSON file first.','bad');return;} $('importResult').textContent='Reading and validating lock…'; try{const text=await file.text();const payload=JSON.parse(text);const res=await api('/api/analyses/import',{method:'POST',body:JSON.stringify({payload})});$('importResult').textContent=JSON.stringify({analysis_id:res.analysis_id,duplicate:res.duplicate,validation:res.validation,delta:res.delta},null,2);toast(res.duplicate?'Lock already exists; opened existing analysis.':'Locked analysis imported and saved.','good');await refreshAll();const s=res.summary;if(s?.exchange&&s?.symbol)openStock(s.exchange,s.symbol);}catch(e){$('importResult').textContent=JSON.stringify(e.body||{error:e.message},null,2);toast(e.body?.error||e.message,'bad');} }
async function importFullstackBundle(){ const file=$('bundleFile').files?.[0]; if(!file){toast('Choose a FULLSTACK ZIP or canonical JSON first.','bad');return;} const out=$('bundleImportResult'); out.textContent=`Uploading ${file.name} · ${(file.size/1024/1024).toFixed(2)} MB…\nValidating canonical locks, hashes and supporting-layer firewall…`; try{const res=await apiFile('/api/bundles/import',file); out.textContent=JSON.stringify({analysis_id:res.analysis_id,artifact_count:res.artifact_count,locks_imported:(res.locks_imported||[]).map(x=>({file:x.file,analysis_id:x.analysis_id,duplicate:x.duplicate,delta:x.delta?.status})),coverage:res.coverage,dcf_status:res.dcf_status,bundle_validation:res.bundle_validation},null,2); toast(`FULLSTACK bundle imported: ${res.artifact_count} artifacts.`,'good'); await refreshAll(); const x=res.summary; if(x?.exchange&&x?.symbol)openStock(x.exchange,x.symbol);}catch(e){out.textContent=JSON.stringify(e.body||{error:e.message},null,2);toast(e.body?.error||e.message,'bad');} }

async function attachCanonicalOhlc(){
  const file=$('ohlcFile')?.files?.[0]; if(!file||!state.currentDetail){toast('Choose a canonical OHLC CSV first.','bad');return;}
  const analysisId=state.currentDetail.latest?.id;if(!analysisId){toast('No current analysis ID.','bad');return;}
  const out=$('ohlcAttachResult');if(out)out.textContent=`Verifying ${file.name} against the lock manifest…`;
  try{const res=await apiFile(`/api/analyses/${encodeURIComponent(analysisId)}/ohlc/import`,file);if(out)out.textContent=`Attached ${res.price_series?.timeframe||'OHLC'} · ${Number(res.price_series?.row_count||0).toLocaleString()} verified bars.`;toast('Canonical OHLC attached; chart restored.','good');const s=state.currentDetail.security;await openStock(s.exchange,s.symbol);}catch(e){if(out)out.textContent=e.body?.detail||e.message;toast(e.body?.detail||e.message,'bad');}
}
async function refreshAll(){ const d=await api('/api/dashboard');state.dashboard=d;state.stocks=d.recent||[];renderDashboard();await loadLibrary(); }
function exportLibrary(){ const blob=new Blob([JSON.stringify({exported_at:new Date().toISOString(),items:state.stocks},null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='neowave-stock-library-index.json';a.click();URL.revokeObjectURL(url); }

function activateStockTab(tab){
  const btn=[...document.querySelectorAll('#stockTabs button')].find(b=>b.dataset.stocktab===tab);
  if(!btn)return false;
  document.querySelectorAll('#stockTabs button').forEach(b=>b.classList.toggle('active',b===btn));
  document.querySelectorAll('.stock-tab').forEach(t=>t.classList.toggle('active',t.dataset.stocktab===tab));
  if(tab==='infographics'&&state.currentDetail){bindInfographicControls();renderInfographicStudio(state.currentDetail,state.currentDetail.fullstack||{},state.currentDetail.latest?.raw||{});}
  return true;
}
async function jumpToLatestStockTab(tab){
  try{
    if(!state.currentDetail){
      const latest=(state.dashboard?.recent||state.stocks||[])[0];
      if(!latest?.exchange||!latest?.symbol){navigate('library');toast('Import or open a stock analysis first.','bad');return;}
      await openStock(latest.exchange,latest.symbol);
    }else{navigate('stock');}
    if(!activateStockTab(tab)){toast('Requested research workspace is unavailable.','bad');return;}
    requestAnimationFrame(()=>document.querySelector('.stock-header')?.scrollIntoView({behavior:'smooth',block:'start'}));
  }catch(e){toast(e.message||'Unable to open research workspace.','bad');}
}

function wire(){
  document.querySelectorAll('[data-action]').forEach(el=>el.onclick=()=>{const a=el.dataset.action;if(a==='enter-terminal')showApp('command');if(a==='enter-analyze')showApp('analyze');if(a==='open-library')showApp('library');if(a==='go-home')goHome();if(a==='open-theme'){$('themeModal').classList.remove('hidden');$('themeModal').setAttribute('aria-hidden','false')}if(a==='close-theme'){$('themeModal').classList.add('hidden');$('themeModal').setAttribute('aria-hidden','true')}});
  document.querySelectorAll('.nav-item').forEach(el=>el.onclick=()=>navigate(el.dataset.page));document.querySelectorAll('[data-page-link]').forEach(el=>el.onclick=()=>navigate(el.dataset.pageLink));document.querySelectorAll('[data-stocktab-jump]').forEach(el=>el.onclick=()=>jumpToLatestStockTab(el.dataset.stocktabJump));
  if($('ohlcFile'))$('ohlcFile').onchange=attachCanonicalOhlc; if($('workspaceFiles'))$('workspaceFiles').onchange=renderWorkspaceFiles; if($('uploadWorkspaceBtn'))$('uploadWorkspaceBtn').onclick=uploadWorkspace; if($('clearWorkspaceBtn'))$('clearWorkspaceBtn').onclick=()=>{if($('workspaceFiles'))$('workspaceFiles').value='';renderWorkspaceFiles()}; $('runBtn').onclick=runAnalysis;$('stockInput').onkeydown=e=>{if(e.key==='Enter')runAnalysis()};$('stockInput').onblur=refreshOhlcUploadSet;$('exchangeInput').onchange=()=>{refreshOhlcUploadSet();refreshWorkspaceCharts()};$('uploadOhlcBtn').onclick=uploadOhlcSet;$('clearOhlcBtn').onclick=clearOhlcSet;$('importBtn').onclick=importLock;$('bundleImportBtn').onclick=importFullstackBundle;$('librarySearch').oninput=debounce(loadLibrary,250);$('libraryFilter').oninput=debounce(loadLibrary,250);$('librarySort').onchange=loadLibrary;$('exportLibrary').onclick=exportLibrary;
  if($('connectorRefresh'))$('connectorRefresh').onclick=loadConnectors; if($('ierLoadStatus'))$('ierLoadStatus').onclick=loadIerStatus; if($('ierStatusRefresh'))$('ierStatusRefresh').onclick=loadIerStatus; if($('ierUploadBtn'))$('ierUploadBtn').onclick=uploadIerCanon; if($('ierClearBtn'))$('ierClearBtn').onclick=clearIerCanon; if($('ierSymbol'))$('ierSymbol').onkeydown=e=>{if(e.key==='Enter')loadIerStatus();};  if($('connectorReset'))$('connectorReset').onclick=async()=>{const ex=$('connectorExchange')?.value||'NSE';const sym=($('connectorSymbol')?.value||'').trim().toUpperCase();if(!sym)return;try{await api(`/api/intelligence/connectors/${ex}/${sym}/reset`,{method:'POST'});toast('Connector inputs reset.','good');loadConnectors();}catch(e){toast(e.message,'bad')}}; if($('connectorSymbol'))$('connectorSymbol').onkeydown=e=>{if(e.key==='Enter')loadConnectors()};
  $('motionToggle').onclick=()=>toggleMotion();$('settingsMotion').onclick=()=>toggleMotion(); document.querySelectorAll('[data-density]').forEach(b=>b.onclick=()=>applyDensity(b.dataset.density));$('adminToken').value=sessionStorage.getItem('neowave-admin-token')||'';$('adminToken').oninput=e=>sessionStorage.setItem('neowave-admin-token',e.target.value.trim());
  $('favoriteBtn').onclick=async()=>{if(!state.current)return;const s=state.currentDetail.security;try{const res=await api(`/api/stocks/${s.exchange}/${s.symbol}/favorite`,{method:'POST',body:JSON.stringify({favourite:!s.favourite})});s.favourite=res.favourite;$('favoriteBtn').textContent=`${res.favourite?'★':'☆'} Favourite`;toast('Favourite preference saved.','good')}catch(e){toast(e.message,'bad')}};
  $('rerunBtn').onclick=()=>{if(!state.currentDetail)return;$('exchangeInput').value=state.currentDetail.security.exchange;$('stockInput').value=state.currentDetail.security.symbol;navigate('analyze')};
  $('copyRawBtn').onclick=async()=>{try{await navigator.clipboard.writeText($('rawLock').textContent);toast('Locked JSON copied.','good')}catch(e){toast('Clipboard unavailable.','bad')}}; $('metricSearch').oninput=debounce(renderMetricTable,120); $('metricMore').onclick=()=>{state.metricLimit+=500;renderMetricTable()};
  $('airPrevPage').onclick=()=>renderAirPage(state.renderPageIndex-1); $('airNextPage').onclick=()=>renderAirPage(state.renderPageIndex+1); $('airMetricSearch').oninput=debounce(e=>{state.renderPageQuery=e.target.value;renderAirPage(state.renderPageIndex)},100); $('airDrawerClose').onclick=closeAirMetric;
  document.querySelectorAll('[data-ref-close]').forEach(el=>el.onclick=closeRefDetail); document.querySelectorAll('[data-ref-action]').forEach(el=>el.onclick=()=>renderReferenceDashboard()); if($('refMarketOpen'))$('refMarketOpen').onclick=()=>openRefDetail('Market Status',state.market||{},'LIVE MARKET'); if($('refExchange'))$('refExchange').onclick=()=>openRefDetail('Exchange Feed',{exchange:'NSE',source:'NSE + Yahoo Finance',updated_at:state.market?.updatedAt||null},'DATA SOURCE'); if($('refBell'))$('refBell').onclick=()=>openRefDetail('Live Terminal Status',{updated_at:state.market?.updatedAt||null,sources:state.market?.sources||{},engine:state.system?.engine_release||null,sde:state.system?.sde_contract||null,sde_runtime_sha256:state.system?.sde_runtime_sha256||null},'TERMINAL STATUS');
  bindInfographicControls();
  bindChartCanvas($('stockChart'),false);
  if($('chartFullscreenBtn'))$('chartFullscreenBtn').onclick=openChartFullscreen;
  if($('chartResetBtn'))$('chartResetBtn').onclick=resetChartView;
  if($('minorCandidateFullscreenClose'))$('minorCandidateFullscreenClose').onclick=closeMinorCandidateFullscreen; if($('minorCandidateFullscreenBackdrop'))$('minorCandidateFullscreenBackdrop').onclick=closeMinorCandidateFullscreen;
  if($('chartFullscreenClose'))$('chartFullscreenClose').onclick=closeChartFullscreen;
  if($('chartFullscreenBackdrop'))$('chartFullscreenBackdrop').onclick=closeChartFullscreen;
  if($('chartFsReset'))$('chartFsReset').onclick=resetChartView;
  if($('chartTargetToggle'))$('chartTargetToggle').onchange=e=>{state.chartTargetsDisplay=e.target.checked;if($('chartFsTargetToggle'))$('chartFsTargetToggle').checked=state.chartTargetsDisplay;drawStockChart();drawFullscreenChart();};
  if($('chartFsTargetToggle'))$('chartFsTargetToggle').onchange=e=>{state.chartTargetsDisplay=e.target.checked;if($('chartTargetToggle'))$('chartTargetToggle').checked=state.chartTargetsDisplay;drawStockChart();drawFullscreenChart();};
  document.addEventListener('keydown',e=>{if(e.key==='Escape'){closeChartFullscreen();closeMinorCandidateFullscreen();}if(e.key==='f'&&!e.ctrlKey&&!e.metaKey&&state.currentDetail)openChartFullscreen();});
  document.querySelectorAll('#stockTabs button').forEach(btn=>btn.onclick=()=>activateStockTab(btn.dataset.stocktab));
  if($('copyChatgptScenarioBtn'))$('copyChatgptScenarioBtn').onclick=copyChatgptScenario; if($('downloadChatgptScenarioBtn'))$('downloadChatgptScenarioBtn').onclick=()=>downloadRuntimeOutput('chatgpt'); if($('downloadPineScenarioBtn'))$('downloadPineScenarioBtn').onclick=()=>downloadRuntimeOutput('pine'); if($('downloadDetailedReportBtn'))$('downloadDetailedReportBtn').onclick=()=>downloadRuntimeOutput('report'); if($('loadDetailedReportBtn'))$('loadDetailedReportBtn').onclick=loadDetailedRuntimeReport; if($('copyDetailedReportBtn'))$('copyDetailedReportBtn').onclick=()=>navigator.clipboard?.writeText($('detailedRuntimeReport')?.textContent||'').then(()=>toast('Detailed report copied.','good')).catch(()=>toast('Clipboard unavailable.','bad')); if($('loadPineSourceBtn'))$('loadPineSourceBtn').onclick=loadSelectedPineScript; if($('copyPineSourceBtn'))$('copyPineSourceBtn').onclick=copySelectedPineScript; if($('downloadSelectedPineBtn'))$('downloadSelectedPineBtn').onclick=()=>downloadRuntimeOutput('pineSelected'); if($('pineScriptChoice'))$('pineScriptChoice').onchange=()=>{if($('pineScriptSourceBox'))$('pineScriptSourceBox').value='';if($('pineScriptSourceMeta'))$('pineScriptSourceMeta').textContent='Selection changed. Click Load source to retrieve this exact script.'};
  window.addEventListener('resize',debounce(()=>{if(state.page==='command'){drawRefVolume(state.market?.volume||{});drawRefTrend(state.market?.trends||[]);}drawStockChart();drawFullscreenChart();},100));
}
function debounce(fn,ms){let t;return(...args)=>{clearTimeout(t);t=setTimeout(()=>fn(...args),ms)}}

document.addEventListener('DOMContentLoaded',()=>{wire();boot();});
