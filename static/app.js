'use strict';
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const main=$('#main'), dialog=$('#dialog');
const usage='<a target="_blank" rel="noreferrer" href="https://chatgpt.com/settings/usage">Manage usage ↗</a>';
const icons={Roadmap:'M4 20V4m0 2 5-2 6 2 5-2v10l-5 2-6-2-5 2M9 4v10m6-8v10',
Evidence:'M4 3h12v15H4zM8 7h4m-4 4h5m7-5v15H7',
Week:'M3 5h18v16H3zM7 3v4m10-4v4M3 10h18m-13 5 3 3 5-5',
Strategy:'M3 19h18M5 15l4-5 4 3 7-9m-6 0h6v6',
Profile:'M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2z',
Finance:'M3 20h18M5 16v-4h3v4m3 0V8h3v8m3 0V4h3v12',
Activity:'M2 12h5l3-8 4 16 3-8h5',
Models:'M12 3 2 8l10 5 10-5zM2 12l10 5 10-5M2 16l10 5 10-5',
plus:'M12 5v14M5 12h14',update:'M4 10a8 8 0 1 1 1 7M4 4v6h6',
close:'M6 6l12 12M18 6 6 18'};
const icon=name=>`<svg aria-hidden="true" class="ico" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linejoin="round" stroke-linecap="round"><path d="${icons[name]}"/></svg>`;
const art=`<svg class="art" viewBox="0 0 420 220" preserveAspectRatio="xMaxYMax slice" aria-hidden="true">
<circle cx="348" cy="67" r="34" fill="#e9d9a3" opacity=".95"/>
<path fill="#d4e8d6" d="M0 220Q109 180 190 98T320 88T420 35V220"/>
<path fill="#b9dbc8" d="M25 220Q80 205 198 148T295 121T420 67V220"/>
<path fill="#99cab8" d="M82 220Q138 196 236 181T367 133T420 105V220"/>
<path fill="#65a995" d="M175 220Q227 201 267 203T367 166T420 148V220"/>
<path fill="#397d70" d="M290 220Q367 202 420 175V220"/>
<path d="M114 212C144 195 315 171 323 134S285 111 306 88" fill="none" stroke="#fff" stroke-dasharray="4 5" stroke-width="2"/>
<g fill="#18644e" stroke="#fff" stroke-width="2.5"><circle cx="206" cy="188" r="4"/><circle cx="318" cy="144" r="4"/><circle cx="306" cy="88" r="5"/></g></svg>`;
let state,section='Roadmap',scope='',day=0,search='',filter='',archived=false,cursors=[0],timer;
let draftRequest=null,returnAction=null,aiPrompt='',aiProfile='',sourceRecord='',sampled=false;
const h=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const param=x=>encodeURIComponent(x);
const dateText=(v,opts={weekday:'long',month:'short',day:'numeric'})=>new Date(v+'T12:00:00').toLocaleDateString('en-US',opts);
const clock=m=>[Math.floor(m/60)%24,m%60].map(x=>String(x).padStart(2,'0')).join(':');
const dateTime=t=>new Date(t*1000).toLocaleString('en-US',{timeZone:'America/Lima'});
const mins=s=>s.split(':').map(Number).reduce((a,b)=>60*a+b);
const goal=()=>state.goals.find(g=>g.id===scope);
const tag=(text,style='')=>`<span class="tag ${style}">${h(text)}</span>`;
const btn=(label,act,val='',type='')=>`<button type="button" class="${type}" data-act="${act}" data-val="${h(val)}">${label}</button>`;
const opt=(k,name,current)=>`<option value="${h(k)}" ${k==current?'selected':''}>${h(name)}</option>`;
const field=(name,label,value='',attrs='')=>`<label>${h(label)}<input name="${name}" value="${h(value)}" ${attrs}></label>`;
const textfield=(name,label,value='',lines=3,attrs='')=>`<label>${h(label)}<textarea name="${name}" rows="${lines}" ${attrs}>${h(value)}</textarea></label>`;
const select=(name,label,options)=>`<label>${h(label)}<select name="${name}">${options}</select></label>`;
const names=()=>state.goals.map(g=>opt(g.id,g.config.title,scope)).join('');
const title=(label,tools='')=>`<div class="spread"><h1>${label}</h1><div class="toolbar">${tools}</div></div>`;
const ids=()=>Array.from(crypto.getRandomValues(new Uint8Array(10)),n=>n.toString(16).padStart(2,'0')).join('');
function toast(message){
  clearTimeout(timer);const n=$('#notice');n.textContent=message;n.hidden=false;
  timer=setTimeout(()=>n.hidden=true,4500);
}
function error(e){
  const message=e.message||String(e);
  if(dialog.open){
    $('#error').innerHTML=h(message)+(e.status===429?' · '+usage:'');
    $('#error').scrollIntoView({block:'nearest'});
  }else toast(message);
}
async function api(url,data,raw=false){
  const options={headers:{'X-Planner':'local'}};
  if(data!==undefined){options.method='POST';options.body=raw?data:JSON.stringify(data);
    if(!raw) options.headers['Content-Type']='application/json';}
  const r=await fetch('/api/'+url,options);
  const a=await r.json();
  if(!r.ok){let err=new Error(a.error||'Request failed.');err.status=r.status;throw err;}
  return a;
}
function modal(name,content,actions='',form=''){
  dialog.innerHTML=`<form id="modalForm" data-form="${form}"><div class="head"><h2>${h(name)}</h2><button type="button" class="small" aria-label="Close" data-act="close">${icon('close')}</button></div><div role="alert" id="error"></div>
  <div class="inner stack">${content}</div>${actions?`<div class="foot">${actions}</div>`:''}</form>`;
  if(!dialog.open) dialog.showModal();
  dialog.scrollTop=0;
}
const save=(name='Preview impact')=>btn('Cancel','close')+`<button type="submit" class="main">${h(name)}</button>`;
function currentTask(k){return state.tasks.find(t=>t.key===k)}
function taskrow(t,time='',showBranch=false){
  const disabled=t.after.some(k=>!currentTask(k)?.done);
  const b=state.goals.find(g=>g.id===t.key.split(':')[0]);
  return `<div class="row"><div class="task ${t.done?'finished':''}"><label>
  <input type="checkbox" data-done="${h(t.key)}" ${t.done?'checked':''} ${disabled&&!t.done?'disabled':''}>
  <span>${h(t.title)}${showBranch?`<br><small>${h(b?.config.title)}</small>`:''}${disabled&&!t.done?'<br><small>Waiting on preceding work</small>':''}</span></label></div>
  <span class="time">${h(time||t.minutes+' min')}</span>${section==='Week'&&!t.done&&!disabled?
    btn(state.schedule.pins[t.key]?'Pinned':'Pin','pin',t.key,'small'):''}</div>`;
}
function roadmap(){
  const g=goal();
  if(!g) return `<div class="stack"><div class="hero"><div class="copy"><div class="kicker">Local workspace</div><h1>What do you want to test?</h1><p>Start with a decision and the evidence you'd need to make it. Work backwards to a plan for this week.</p>
  <div class="bar space">${btn('Create a goal','brief','','main')}${btn('Load sample project','sample')}</div></div>${art}</div>
  <div class="three">${[['01','Capture evidence','Keep the exact passage, source and potential bias.'],['02','Review the impact','Check which goals would change before accepting a revision.'],['03','Make time','Fit the next steps into your actual week.']].map(([n,t,d])=>`<div class="panel stack"><span class="kicker">${n}</span><h2>${t}</h2><p class="note">${d}</p></div>`).join('')}</div><p class="note">No account required. The example uses three fictional records and can be explored in a separate workspace with the demo launcher.</p></div>`;
  const a=g.claim,c=g.config, color=g.decision.stage==='ready'?'':'warn';
  const work=state.tasks.filter(t=>t.key.startsWith(scope+':')),done=work.filter(t=>t.done).length;
  return `<div class="stack">
  ${state.reviews_due?`<div class="spread callout"><strong>${state.reviews_due} ${state.reviews_due===1?'goal needs':'goals need'} review</strong>${btn('Review strategy','studio-tab','review','link')}</div>`:''}
  ${title('Roadmap',`<select aria-label="Current goal" class="selectgoal" id="chooseGoal">${names()}</select>`+btn(icon('plus')+'New goal','brief','','main'))}
  <section class="hero">${art}<div class="copy"><div class="bar"><span class="kicker">Research question</span>${state.demo&&scope==='reliability'?tag('Example','gray'):''}</div>
  <h2>${h(c.question)}</h2><div class="bar">${tag(g.decision.message,color)}<strong>${a.support} / ${c.threshold} independent sources</strong></div></div></section>
  <div class="spread"><div class="toolbar">${btn(icon('plus')+'Evidence','evidence','','main')}${btn('Edit goal','brief',scope)}${btn('Draft with AI','ai')}</div>
  <div class="toolbar">${btn(icon('update')+'Rebuild goal','rebuild')}${btn('Rebuild all','all')}</div></div>
  <div class="split">
  <div class="stack">
    <section class="panel stack"><div class="spread"><h2>Planning horizons</h2>${btn('Why this plan?','trace','backlog/'+scope,'link')}</div>
    <div>${[['short','Short term · 2027–28'],['medium','Medium term · 2029–31'],['long','Long term · 2032–36']].map(([k,t])=>`<div class="step"><div class="spread"><small>${t}</small><span class="muted">Revision ${g.versions[k]}</span></div><h3>${h(g[k].title)}</h3></div>`).join('')}</div></section>
    <section class="panel stack"><div class="spread"><h2>Evidence behind the decision</h2>${btn('Inspect sources','filter',scope,'link')}</div>
     <div class="three">${[[a.support,'Supporting origins'],[a.opposition,'Opposing origins'],[a.sources,'Active records']].map(([v,k])=>`<div><div class="measure">${v}</div><small>${k}</small></div>`).join('')}</div>
     <p class="note">Each origin counts once. Opposing records trigger review. Bias ratings are shown separately.${a.high_risk?' Check '+a.high_risk+' supporting origins with high bias risk.':''}</p></section>
  </div>
  <div class="stack"><section class="panel stack"><div class="spread"><span class="kicker">This week</span><small>${done} of ${work.length} done</small></div>
    <h2>${h(g.week.title)}</h2><div class="track"><span style="width:${100*done/Math.max(1,work.length)}%"></span></div>
    <div>${work.map(t=>taskrow(t)).join('')}</div>
    <div class="spread">${btn(icon('plus')+'Task','task','','small')}${btn('Open week →','go','Week','link')}</div></section>
    <section class="panel stack"><div class="spread"><h2>Today</h2>${btn('Edit time','availability','','link')}</div>
     <div>${dayTasks(0)||'<p class="note">No more tasks fit today. Review your time windows or the backlog.</p>'}</div></section>
  </div></div></div>`;
}
function dayTasks(i){
  return state.schedule.blocks.filter(([start])=>Math.floor(start/1440)===i).map(([start,end,k])=>taskrow(currentTask(k),clock(start)+'–'+clock(end),true)).join('');
}
function week(){
  const s=state.schedule,complete=state.tasks.filter(t=>t.done);
  const total=Math.min(state.strategy.minutes ?? 10080,state.days.reduce((n,d)=>n+d.free,0)), used=s.blocks.reduce((v,[a,b])=>v+b-a,0);
  return `<div class="stack">${title('Next seven days',btn('Add task','task')+btn('Edit availability','availability','','main'))}
  ${Life.weekNote()}
  ${Object.values(s.pins).map(p=>`<div class="callout spread ${s.reasons[p.id]?'warn':''}">
    <div><strong>${h(p.title)}</strong> · ${h(p.day)} ${clock(p.start)}
    ${s.reasons[p.id]?`<br>${h(s.reasons[p.id])}`:''}</div>
    <div class="toolbar">${currentTask(p.id)?btn('Move','pin',p.id,'small'):''}${btn('Release','releasePin',p.id,'link')}</div></div>`).join('')}
  <section class="panel stack"><div class="spread"><h2>${used} of ${total} min scheduled</h2><small>America/Lima · remaining time only</small></div>
  <div class="daygrid">${state.days.map((d,i)=>{
    const amount=s.blocks.reduce((n,[a,b])=>n+(Math.floor(a/1440)===i?b-a:0),0);
    return btn(`<span>${i?dateText(d.date,{weekday:'short'}):'Today'}</span><span class="measure">${d.date.slice(-2)}</span><span class="track"><span style="width:${100*amount/Math.max(d.free,1)}%"></span></span><small>${amount} / ${d.free}m</small>`,'day',i,i===day?'selected':'')
  }).join('')}</div></section>
  <div class="split"><section class="panel stack"><div class="spread"><h2>${dateText(state.days[day].date)}</h2>${btn('Change this day','override',day,'link')}</div>
  <div>${dayTasks(day)||'<p class="empty">No work scheduled here.</p>'}</div></section>
  <section class="panel stack"><h2>Backlog · ${s.backlog.length}</h2><p class="note">Tasks stay here until their prerequisites and time requirements fit.</p>
  <div>${s.backlog.map(k=>taskrow(currentTask(k),'',true)).join('')||'<small>All pending work fits this week.</small>'}</div></section></div>
  <section class="panel stack"><h2>Completed · ${complete.length}</h2><div>${complete.map(t=>taskrow(t,'',true)).join('')||'<small>No completed tasks on the current plan.</small>'}</div></section></div>`;
}
function pinForm(key){
  const p=state.schedule.pins[key], b=state.schedule.blocks.find(x=>x[2]===key);
  const chosen=p?.day||state.days[b?Math.floor(b[0]/1440):day].date;
  const pick=state.days.find(d=>d.date===chosen)||state.days[0];
  modal('Pin work in Lima time',`<p>${h(currentTask(key).title)}</p><input type="hidden" name="key" value="${h(key)}">`+
    select('day','Day',state.days.map(d=>opt(d.date,dateText(d.date),pick.date)).join(''))+
    field('start','Start time',clock(p?.start??b?.[0]??pick.start),'required type="time"')+
    '<small>Pin a task only after its prerequisites are complete. Time changes that affect this commitment will need review.</small>',save('Pin work'),'pin');
}
function capacity(i){
 const one=i!=='',items=one?[state.days[+i]]:state.capacity.weekly;
 const days=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'];
 modal(one?'Change one day':'Weekly availability',`<p class="note">Use Lima time. Set minutes to zero for a day off. A one-day override takes precedence over the repeating week.</p>
 <div class="fieldrow"><small>Day</small><small>Start</small><small>Minutes</small><span></span></div>
 ${items.map((v,n)=>`<div class="fieldrow"><strong>${one?dateText(v.date):days[n]}</strong>
 <input aria-label="Start ${n+1}" type="time" name="start${n}" required value="${clock(v.start)}">
 <input aria-label="Minutes ${n+1}" type="number" min="0" max="1440" name="minutes${n}" required value="${v.minutes}"><span></span></div>`).join('')}
 ${one?field('focus','Longest task on this day in minutes',items[0].focus??1440,'type="number" required min="5" max="1440"'):''}
 <input type="hidden" name="which" value="${i}">${one?'':`<small>${state.days.filter(d=>state.capacity.overrides[d.date]).length} date overrides in the next seven days. Choose a day on the Week page to change an override.</small>`}`,
 (one?btn('Use weekly default','defaultDay',i):btn('Cancel','close'))+'<button class="main" type="submit">Replan time</button>','capacity');
}
function taskForm(){
  if(!goal())return toast('Create a goal first.');
  modal('Add a task',select('branch','Goal',names())+field('title','What needs doing?','','required maxlength="220"')+
  '<div class="two">'+field('minutes','Minutes',30,'type="number" min="5" max="480" required')+field('priority','Priority · 10 is highest',5,'type="number" required min="1" max="10"')+'</div>'+
  select('after','Prerequisite',opt('','None','')+state.tasks.map(t=>opt(t.key,t.title,'')).join(''))+
  '<p class="note">Manual tasks stay on your list across plan revisions. A retired prerequisite can block a task until it is restored.</p>',save('Add task'),'task');
}
function stepFields(step={title:'',minutes:30}){
 return `<div class="row stepEdit"><div class="grow">${field('step','Action',step.title,'required maxlength="220"')}</div><div style="width:82px">${field('duration','Minutes',step.minutes,'required type="number" min="5" max="480"')}</div>${btn('Remove','removeStep','','small')}</div>`;
}
function briefForm(id,values){
 const v=values||(id?goal().config:{});
 const b=id||ids();
 modal(id?'Edit goal':'Create goal',`<input type="hidden" name="branch" value="${b}">
 ${field('title','Goal name',v.title,'required maxlength="220" placeholder="API reliability service"')}
 ${textfield('question','What question must the evidence answer?',v.question,2,'required maxlength="220" placeholder="Will buyers pay for a recurring API report?"')}
 <div class="two">${field('threshold','Minimum supporting origins',v.threshold||2,'type="number" min="1" max="10000" required')}
 ${field('priority','Priority · 10 is highest',v.priority||5,'type="number" min="1" max="10" required')}</div>
 <hr><h3>Plan if the evidence meets your criterion</h3>
 ${field('short','Short term · 2027–28',v.short||'Run a small pilot','required maxlength="220"')}
 ${field('medium','Medium term · 2029–31',v.medium||'Expand the pilot if results hold','required maxlength="220"')}
 ${field('long','Long term · 2032–36',v.long||'Build a sustainable operation','required maxlength="220"')}
 ${field('week','Weekly outcome',v.week||'Complete the first pilot checklist','required maxlength="220"')}
 <p class="note">Until the threshold is met, the planner generates verification tasks. The long-term goal stays in place.</p>
 <div id="steps">${(v.steps||[{title:'Define the pilot scope',minutes:30},{title:'Write the success criteria',minutes:20}]).map(stepFields).join('')}</div>
 <div>${btn('+ Add step','addStep')}</div>`,save(),'brief');
}


async function evidence(){
  let res=await api(`sources?q=${param(search)}&branch=${param(filter)}&archived=${archived}&after=${cursors[cursors.length-1]}`);
  const item=r=>{
    const g=state.goals.find(a=>a.id===r.scope);
    return `<div class="tile stack tight"><div class="spread">
      <div class="grow"><h3>${h(r.title)}</h3><small>${h(r.origin)} · ${h(g?.config.title)} · Revision ${r.run_id}</small></div>
      <div class="bar">${tag(r.stance,r.stance==='challenges'?'warn':r.stance==='context'?'gray':'')}${tag(r.risk==='unknown'?'Bias unknown':r.risk+' bias risk',r.risk==='high'?'warn':'gray')}</div></div>
      <div class="spread"><div class="bar">${r.proposal?tag('New text to review','warn'):''}${r.watch?`<small>Daily · ${h(r.message||'Awaiting first check')}</small>`:''}</div>
      <div class="toolbar">${r.watch&&!archived?btn('Check now','check',r.item,'small'):''}${btn('Review','source',r.item,'small')}${btn(archived?'Restore':'Exclude','toggle',r.item,'small')}</div></div>
      </div>`;
  };
  return `<div class="stack">${title('Evidence',btn(icon('plus')+'Add source','evidence','','main'))}
  <section class="panel stack"><form id="searchForm" class="bar">
    <input name="q" placeholder="Search indexed text" aria-label="Search sources" value="${h(search)}" class="grow" maxlength="200">
    <button type="submit">Search</button>${btn('Clear','clear','','link')}</form>
    <div class="spread"><select id="pickFilter" aria-label="Filter goals" class="selectgoal">${opt('','All goals',filter)+state.goals.map(g=>opt(g.id,g.config.title,filter)).join('')}</select>
    <div class="bar">${btn('Active','archive','no',!archived?'pressed small':'small')}${btn('Excluded','archive','yes',archived?'pressed small':'small')}</div></div>
    ${state.updates?`<div class="callout">${state.updates} monitored source updates await review. Accepted evidence stays in use until you approve a revision.</div>`:''}
    <div>${res.items.map(item).join('')||'<div class="empty">No matching sources. New imports may take a moment to index.</div>'}</div>
    <div class="spread"><small>Page ${cursors.length} · up to 25 sources</small><div class="bar">
    ${cursors.length>1?btn('Previous','prev'):''}${res.next?btn('Next','next',res.next):''}</div></div></section>
    <p class="note">Search uses the local full-text index. Multiple reports based on one dataset should share an origin label.</p></div>`;
}
function grade(k,label,v){
  return select(k,label,[['','Unknown'],[0,'0 · Low'],[1,'1 · Some'],[2,'2 · High']].map(([id,n])=>opt(String(id),n,String(v[k]??''))).join(''));
}
let reviewData;
let newBody='';
async function sourceForm(item='',version=null,initial=null){
  if(!goal())return toast('Create a goal first.');
  let info=item?await api('source?item='+param(item)+(version?'&version='+version:'')):null;
  let v=initial||info?.source||{stance:'context',active:true};
  newBody=info?.proposed||'';
  let b=item?item.split('/')[1]:filter||scope;
  const id=item?item.split('/')[2]:ids();
  modal(item?'Review evidence':'Add a source',`
    ${info?`<div class="bar">${info.history.slice(0,8).map(n=>btn('Revision '+n,'rev',item+'|'+n,'small '+((version||info.history[0])==n?'pressed':''))).join('')}</div>`:''}
    ${version&&+version!==info.history[0]?'<div class="callout warn">Viewing an earlier version. Saving it creates a new revision.</div>':''}
    ${newBody?`<div class="callout warn">A monitored page changed. ${btn('Load new text for review','proposed','','small')}</div>`:''}
    <input type="hidden" name="id" value="${h(id)}">
    ${item?`<input type="hidden" name="branch" value="${b}"><small>${h(state.goals.find(x=>x.id===b)?.config.title)}</small>`:select('branch','Goal',state.goals.map(g=>opt(g.id,g.config.title,b)).join(''))}
    <div class="two">${field('title','Source name',v.title,'required maxlength="220"')}${field('origin','Original publisher or buyer',v.origin,'required maxlength="220"')}</div>
    ${field('locator','URL, page reference or note location',v.locator,'required maxlength="1500" placeholder="Meeting notes · 24 Dec or https://…"')}
    <div class="bar">${btn('Read public URL','read','','small')}${btn('Import text or PDF','file','','small')}<input hidden id="upload" type="file" accept=".txt,.md,.pdf,.html,.csv"></div>
    <label class="check"><input type="checkbox" name="watch" ${v.watch?'checked':''}>Check this public HTTPS page daily while running</label>
    ${textfield('body','Source text · optional for a short note',v.body,5,'maxlength="600000"')}
    <div class="bar">${btn('Use selected text as excerpt','excerpt','','link')}</div>
    <div>${btn('Assess passage with AI','inspect','','small')}</div><div id="reviewBox" class="stack" hidden></div>
    ${textfield('excerpt','Exact passage used as evidence',v.excerpt,3,'required maxlength="2400"')}
    ${select('stance','How does this passage relate to the question?',[['context','Context only'],['supports','Supports'],['challenges','Challenges']].map(([id,n])=>opt(id,n,v.stance)).join(''))}
    <hr><h3>Bias assessment</h3>
    <div class="three">${grade('incentives','Incentives',v)}${grade('selection','Selection',v)}${grade('framing','Framing',v)}</div>
    <small>0–1 low · 2–3 moderate · 4–6 high. Missing factors keep the overall rating unknown.</small>
    ${field('reason','Rating rationale',v.reason||'Unassessed','required maxlength="600"')}
    <label class="check"><input type="checkbox" name="active" ${v.active?'checked':''}>Include in the current assessment</label>`,save(),'source');
}
function describe(v){
  if(!v)return 'New';
  if(v.title||v.message)return v.title||v.message;
  if(v.tasks)return v.tasks.map(t=>t.title+' ('+t.minutes+' min)').join(' · ');
  return `${v.support} supporting, ${v.opposition} opposing, ${v.sources} records, ${v.high_risk} high-risk supporting origins`;
}
async function impact(data){
  const r=await api('preview',data);
  draftRequest=data;
  const details=r.changes.map(c=>{
    let [kind,b]=c.key.split('/');
    let label=state.goals.find(g=>g.id===b)?.config.title||data.brief?.title;
    return `<div class="tile stack tight"><small>${h(label)} · ${h(kind)}</small>
      ${c.before?`<div class="muted"><del>${h(describe(c.before))}</del></div>`:''}
      <div>${h(describe(c.after))}</div></div>`;
  }).join('');
  modal('Review changes',`<div class="bar">${tag(r.visited.length+' evaluated')}${tag(r.changes.length+' derived changes','cool')}</div>
  ${data.source?`<p><strong>${h(data.source.title)}</strong> · ${data.source.active?h(data.source.stance):'Excluded'}</p>`:''}
  <div>${details||'<p class="note">The projected goals and tasks stay the same. Any revised evidence or settings will still be recorded.</p>'}</div>
  ${r.visited.length?`<details><summary>Evaluation order</summary><small>${h(r.visited.join(' → '))}</small></details>`:''}
  <p class="note">Your completion history and manual tasks are kept. Replanning may move unfinished work to a different day.</p>`,
   btn('Back','back')+(r.has_edits?btn('Apply changes','apply','','main'):btn('Close','close')));
}
async function trace(item,live=true){
  const res=await api('trace?item='+param(item)+'&live='+live);
  modal('Why this plan?',`<div class="bar">${btn('Current evidence','trace',item,'small '+(live?'pressed':''))}${btn('At generation','historic',item,'small '+(!live?'pressed':''))}</div>
  <p class="note">Follow the decision back to its inputs. Each revision identifies the record used.</p>
  <div>${res.nodes.map(n=>{
    const v=n.value;
    const text=n.kind==='source'?v.excerpt:n.kind==='config'?v.question+' · Target '+v.threshold:describe(v);
    return `<div class="step"><div class="bar">${tag(n.kind,'gray')}<small>Revision ${n.version}</small></div>
     ${v.origin?`<h3>${h(v.title||v.origin)}</h3>`:''}<p>${h(text)}</p>
     ${v.locator&&!v.brief?`<small>${h(v.origin)} · ${h(v.locator)} · ${h(v.assessment.risk)} bias risk</small>${btn('Open version','rev',n.key+'|'+n.version,'link')}`:''}
     ${n.links.length?`<small>Uses ${n.links.slice(0,6).map(l=>h(l.item.split('/')[0])+' r'+l.version).join(', ')}${n.links.length>6?' …':''}</small>`:''}</div>`
  }).join('')}</div>${res.truncated?'<small>Showing the first 80 records. See Evidence for the complete list.</small>':''}`);
}
function metric(n,t){return `<div class="panel stack tight"><small>${h(t)}</small><div class="measure">${h(n)}</div></div>`}
async function activity(){
  const r=await api('operations'),m=r.metrics;
  return `<div class="stack">${title('Activity',btn(icon('update')+'Refresh','go','Activity'))}
   <div class="four">${metric(m.counts.ready||0,'Waiting jobs')}${metric(m.p95_wait_ms==null?'—':m.p95_wait_ms+' ms','P95 queue wait')}${metric(m.p95_claim_ms==null?'—':m.p95_claim_ms+' ms','P95 claim time')}${metric(m.events_day,'Events · 24h')}</div>
   <div class="split"><section class="panel stack"><h2>Processing</h2><p>${m.counts.running||0} running · ${m.counts.done||0} complete · ${m.counts.dead||0} failed</p>
   <small>P95 values cover ${m.samples} successful jobs from the last 15 minutes, capped at 1,000. Oldest ready job · ${m.oldest_sec} s.</small>
   ${m.failures.map(f=>`<div class="row"><span class="grow">${h(f.action)} #${f.id} · ${h(f.err)}</span>${btn('Retry','retry',f.id,'small')}</div>`).join('')}
   <hr><h3>When to reassess</h3>
   <p class="note">Review RabbitMQ if claim time exceeds 50 ms and queue wait exceeds 5 s with idle workers in three consecutive 15-minute windows, or if multiple machines need work.</p>
   <p class="note">Review Kafka when three independent consumers need replay and the journal cannot meet the 30-minute rebuild target, or sustained ingest outpaces the journal.</p>
   <small>Project targets. Neither broker is required or running.</small></section>
   <section class="panel stack"><h2>Recent revisions</h2><div>${r.history.map(a=>`<div class="row"><span class="grow">${h(a.reason)}<br><small>${h(a.accepted_at)} UTC</small></span>${tag('r'+a.id,'gray')}</div>`).join('')||'<p class="note">No revisions yet.</p>'}</div></section></div>
   <section class="panel stack"><h2>Recent completions</h2>${r.progress.map(t=>`<div class="spread">${h(t.title)}<small>${dateTime(t.completed)}</small></div>`).join('')||'<small>No completions yet.</small>'}</section></div>`;
}
async function models(){
  const p=await api('accounts');
  return `<div class="stack">${title('Models')}
   <section class="hero">${art}<div class="copy"><span class="kicker">Local by default</span><h2>Choose when to use AI.</h2>
   <p>Scheduling, indexing and decision rules run on your computer. AI suggestions only run when you request them.</p></div></section>
   <div class="two"><section class="panel stack"><div class="spread"><h2>ChatGPT plan</h2>${usage}</div>
   <p class="note">Allow eligible requests to use your existing plan or available credits. Review your usage limits first. The planner has no API key fallback.</p>
   ${p.profiles.map(v=>`<div class="tile stack tight"><strong>${h(v.label)}</strong>
     <span>${v.id===p.active?tag('Selected'):''} ${tag(!v.connected?'Signed out':v.enabled?'Plan enabled':'Permission needed','gray')}</span>
     <div class="bar">${v.connected&&v.id!==p.active?btn('Select','selectAccount',v.id,'small'):''}
     ${!v.enabled||!v.connected?btn('Continue with ChatGPT','login',v.id,'siwc'):''}
     ${v.connected?btn('Sign out','logout',v.id,'small'):''}</div></div>`).join('')}
   <div>${btn('Continue with ChatGPT','login','','siwc')}</div>
   <small>Use the button above to add a registration. Chat history is never imported.</small></section>
   <section class="panel stack"><h2>Ollama</h2><p class="note">Use an installed model on this PC. Only the loopback server on port 11434 is queried. Disable cloud features in Ollama for fully offline use.</p>
   <div>${btn('Find local models','ollama')}</div><div id="installed"></div><hr>
   <h3>Manual workflow</h3><p class="note">Open a goal and choose Draft with AI. Copy the prompt, use it in a chat of your choice and paste the result back for review.</p>
   ${goal()?btn('Draft with AI','ai','','main'):''}</section></div></div>`;
}
async function assistant(){
 const [p,q]=await Promise.all([api('accounts'),api('prompt?branch='+scope)]);
 const profile=p.profiles.find(x=>x.id===p.active);
 aiProfile=profile?.id||'';aiPrompt=q.text;
 modal('Draft a roadmap',`<p>Review the exact prompt first. It contains the goal and up to eight passages, with opposing sources first.</p>
 ${textfield('prompt','Prompt',q.text,7,'readonly')}
 <div class="bar">${btn('Copy prompt','copy')}${btn('Use Ollama','chooseModel','ollama')}${profile?.enabled?btn('Use ChatGPT plan','chooseModel','chatgpt'):btn('Connect ChatGPT','go','Models')}</div>
 <div id="modelChooser" class="stack"></div>
 <details><summary>Paste an answer manually</summary>${textfield('pasted','JSON response','',5)}<div class="space">${btn('Review pasted draft','parse')}</div></details>
 <small>Drafts can be edited. Your saved plan changes only after you accept the preview.</small>`);
}
function draftSuggestion(v){
  if(!v||typeof v.short!=='string')throw Error('The provider returned an invalid draft.');
  briefForm(scope,{...goal().config,...v});
  $('#dialog .head h2').textContent='Review proposed plan';
}


let renderVersion=0;
async function render(){
 const active=section;
 const rendering=++renderVersion;
 if(['connected','denied'].includes(location.hash.slice(1)))history.replaceState(null,'',location.pathname);
 $('#section').textContent=section;
 $('#version').textContent='r'+state.base;
 $('#date').textContent=dateText(state.days[0].date)+' · Lima';
 $('#nav').innerHTML=['Roadmap','Evidence','Week','Strategy','Profile','Finance','Activity','Models'].map(n=>`<button data-act="go" data-val="${n}" ${active===n?'aria-current="page"':''}>${icon(n)}${n}${n==='Evidence'&&state.updates||n==='Strategy'&&state.reviews_due?' •':''}</button>`).join('');
 const body=await ({Roadmap:roadmap,Week:week,Strategy:Studio.page,Profile:Life.page,Finance:Finance.page,Models:models,Activity:activity,Evidence:evidence})[active]();
 if(active===section && rendering===renderVersion){
   main.innerHTML=body;
   $$('[data-act="login"]').forEach(b=>b.setAttribute('data-oai-siwc-button',''));
 }
}
async function load(){
 state=await api('home');
 if(!goal())scope=state.goals[0]?.id||'';
 await render();
}
async function go(where){
 dialog.close();section=where;window.scrollTo(0,0);await load();
}
function reselect(body){
 const f=$('#modalForm').elements;
 f.body.value=body;f.excerpt.value='';f.stance.value='context';
 for(const k of ['incentives','selection','framing'])f[k].value='';
 f.reason.value='Unassessed';
 f.body.focus();
}
async function submit(f){
 const data=new FormData(f),v=Object.fromEntries(data);
 if(f.id==='searchForm'){search=v.q;cursors=[0];await render();return}
 const action=f.dataset.form;
 if(action.startsWith('studio-'))return Studio.submit(action,v);
 if(action.startsWith('money-'))return Finance.submit(action,v);
 if(action.startsWith('life-'))return Life.submit(action,v);
 if(action==='brief'){
   const {branch,title,question,short,medium,long,week}=v;
   const steps=data.getAll('step').map((t,i)=>({title:t,minutes:+data.getAll('duration')[i]}));
   if(!steps.length)throw Error('Add at least one step.');
   await impact({base:state.base,operation:'brief',scope:branch,brief:{title,question,short,medium,long,week,steps,priority:+v.priority,threshold:+v.threshold}});
 }else if(action==='source'){
   const {id,branch,...s}=v;
   for(const k of ['incentives','selection','framing'])s[k]=s[k]===''?null:+s[k];
   s.watch=!!s.watch;s.active=!!s.active;
   await impact({base:state.base,operation:'source',scope:branch,source_id:id,source:s});
 }else if(action==='task'){
   await api('tasks',{...v,minutes:+v.minutes,priority:+v.priority,after:v.after||null});
   scope=v.branch;dialog.close();await load();
 }else if(action==='pin'){
   await api('pins',{key:v.key,token:state.schedule.pins[v.key]?.token||null,day:v.day,start:mins(v.start)});
   dialog.close();await load();
 }else if(action==='capacity'){
   const cap=JSON.parse(JSON.stringify(state.capacity));
   if(v.which!=='')cap.overrides[state.days[+v.which].date]={start:mins(v.start0),minutes:+v.minutes0,focus:+v.focus};
   else cap.weekly=cap.weekly.map((_,i)=>({start:mins(v['start'+i]),minutes:+v['minutes'+i]}));
   await api('capacity',cap);dialog.close();await load();
 }
}
async function action(a,v){
 if(a.startsWith("studio-"))return Studio.open(a,v);
 if(a.startsWith('money-'))return Finance.open(a,v);
 if(a.startsWith('life-'))return Life.open(a,v);
 switch(a){
 case 'close':dialog.close();break;
 case 'go':await go(v);break;
 case 'brief':briefForm(v);break;
 case 'sample':await api('sample',{});await load();break;
 case 'addStep':if($$('.stepEdit').length<8)$('#steps').insertAdjacentHTML('beforeend',stepFields());else throw Error('Use up to eight steps.');break;
 case 'task':taskForm();break;
 case 'pin':pinForm(v);break;
 case 'releasePin':await api('pins',{key:v,token:state.schedule.pins[v].token});await load();break;
 case 'day':day=Number(v);await render();break;
 case 'override':capacity(v);break;
 case 'availability':capacity('');break;
 case 'defaultDay':{
   const cap=JSON.parse(JSON.stringify(state.capacity));
   delete cap.overrides[state.days[+v].date];await api('capacity',cap);dialog.close();await load();break;}
 case 'all':case 'rebuild':await impact({operation:a,base:state.base,scope});break;
 case 'back':{
   const d=draftRequest;
   if(d.operation==='brief')briefForm(state.goals.some(g=>g.id===d.scope)?d.scope:'',d.brief);
   else if(d.operation==='source'){
     const k='src/'+d.scope+'/'+d.source_id;
     const exists=await api('source?item='+param(k)).then(()=>true).catch(()=>false);
     await sourceForm(exists?k:'',null,d.source);
     $('#modalForm').elements.branch.value=d.scope;
   }else dialog.close();break;}
 case 'apply':{
   const d=draftRequest;
   const r=await api('apply',d);dialog.close();scope=d.scope;
   if(d.operation==='source'){filter='';search='';cursors=[0];archived=false;}
   await load();toast('Revision '+r.run+' saved.');break;}
 case 'trace':case 'historic':await trace(v,a==='trace');break;
 case 'filter':filter=v;search='';archived=false;cursors=[0];await go('Evidence');break;
 case 'clear':filter='';search='';cursors=[0];await render();break;
 case 'next':cursors.push(+v);await render();break;
 case 'prev':cursors.pop();await render();break;
 case 'archive':archived=v==='yes';cursors=[0];search='';await render();break;
 case 'evidence':if(!goal()){await go('Roadmap');briefForm('');break}await sourceForm();break;
 case 'source':await sourceForm(v);break;
 case 'rev':{const [item,rev]=v.split('|');await sourceForm(item,rev);break;}
 case 'toggle':{
   const {source}=await api('source?item='+param(v));const [,b,id]=v.split('/');
   await impact({base:state.base,scope:b,operation:'source',source_id:id,source:{...source,active:!source.active}});break;}
 case 'read':reselect((await api('read',{url:$('#modalForm').elements.locator.value})).text);break;
 case 'file':$('#upload').click();break;
 case 'excerpt':{
   const f=$('#modalForm').elements,b=f.body,selected=b.value.slice(b.selectionStart,b.selectionEnd);
   if(!selected||selected.length>2400)throw Error('Select up to 2,400 characters in the text box.');
   f.excerpt.value=selected;break;}
 case 'proposed':reselect(newBody);break;
 case 'check':await api('refresh?item='+param(v),{});toast('Check queued. Reopen Evidence shortly for the result.');break;
 case 'retry':await api('retry?job_id='+v,{});await render();break;
 case 'inspect':{
   const f=$('#modalForm').elements;
   const body=f.body.value||f.excerpt.value;
   const text=(f.body.value.slice(f.body.selectionStart,f.body.selectionEnd)||body).trim();
   if(!text||!f.origin.value.trim())throw Error('Provide an origin and text first.');
   if(text.length>8500)throw Error('Highlight up to 8,500 characters in the source text first.');
   reviewData={branch:f.branch.value,origin:f.origin.value,text};
   const [p,q]=await Promise.all([api('accounts'),api('review-prompt',reviewData)]);
   const profile=p.profiles.find(x=>x.id===p.active);
   aiProfile=profile?.id||'';aiPrompt=q.text;
   const pane=$('#reviewBox');pane.hidden=false;
   pane.innerHTML=textfield('reviewPreview','Check the exact prompt before sending',aiPrompt,5,'readonly')+
    '<div class="bar">'+btn('Use Ollama','chooseModel','ollama')+(profile?.enabled?btn('Use ChatGPT plan','chooseModel','chatgpt'):'<small>Connect ChatGPT in Models to use Plus.</small>')+
    '</div><div id="modelChooser" class="stack"></div>';
   break;}
 case 'ai':await assistant();break;
 case 'chooseModel':{
   const models=await api('models?provider='+v+'&ref='+aiProfile);
   if(!models.length)throw Error('No models available. Use a manual draft or another provider.');
   $('#modelChooser').innerHTML=(v==='chatgpt'?`<div class="callout warn">Using ChatGPT plan · ${usage}<br>Sending this prompt uses your allowance and may use credits according to your settings.</div>`:'<div class="callout">Ollama on 127.0.0.1</div>')+
   select('model','Model',models.map(m=>opt(m.id,m.label,'')).join(''))+btn(v==='chatgpt'?'Send to ChatGPT':'Run local model','suggest',v,'main');break;}
 case 'suggest':{
   const model=$('#modalForm').elements.model.value;
   const pane=$('#modelChooser'),f=$('#modalForm').elements;
   const reviewing=!!$('#reviewBox');
   const review=reviewing?reviewData:null;
   const result=await api('draft',{branch:review?.branch||scope,provider:v,model,ref:aiProfile,preview:aiPrompt,review});
   if(!dialog.open||pane!==$('#modelChooser'))break;
   if(reviewing){
     if(f.branch.value!==review.branch||f.origin.value!==review.origin||!(f.body.value||f.excerpt.value).includes(review.text))throw Error('Source changed. Repeat assessment.');
     for(const k of Object.keys(result))f[k].value=result[k]??'';
     $('#reviewBox').innerHTML='<div class="callout">Suggested ratings are in the form below. Check the passage and reasoning before applying.</div>';
     f.excerpt.focus();
   }else draftSuggestion(result);
   break;}
 case 'parse':draftSuggestion(await api('parse',{text:$('#modalForm').elements.pasted.value}));break;
 case 'copy':await navigator.clipboard.writeText(aiPrompt);$('#modalForm').elements.prompt.select();break;
 case 'ollama':{
   const m=await api('models?provider=ollama');
   $('#installed').textContent=m.map(x=>x.label).join(', ')||'No local models found.';break;}
 case 'login':{
   const r=await api('accounts/login',{ref:v,reconsent:!!v});location.assign(r.url);break;}
 case 'selectAccount':await api('accounts/select',{ref:v});await render();break;
 case 'logout':{
   const r=await api('accounts/logout',{ref:v});await render();
   toast(r.confirmed?'Signed out.':'Signed out here. Remote revocation was not confirmed. Check ChatGPT settings.');break;}
 case 'welcome':await api('accounts/welcome',{});dialog.close();break;
 }
}
document.addEventListener('submit',async e=>{
 e.preventDefault();const b=e.submitter;if(b)b.disabled=true;
 try{await submit(e.target)}catch(err){error(err)}finally{if(b)b.disabled=false}
});
document.addEventListener('click',async e=>{
 const b=e.target.closest('button[data-act]');if(!b)return;
 if(b.dataset.act==='removeStep'){b.closest('.stepEdit').remove();return}
 const wait=['suggest','chooseModel','read','login','ollama'].includes(b.dataset.act);
 const old=b.innerHTML;b.disabled=true;if(wait)b.textContent='Working…';
 if(dialog.open)$('#error').textContent='';
 try{await action(b.dataset.act,b.dataset.val||'')}catch(err){error(err)}
 finally{b.disabled=false;if(wait)b.innerHTML=old}
});
document.addEventListener('change',async e=>{
 const t=e.target;
 try{
   if(t.id==='chooseGoal'){scope=t.value;filter='';await render()}
   if(t.id==='pickFilter'){filter=t.value;cursors=[0];await render()}
   if(t.dataset.done){await api('done',{key:t.dataset.done,done:t.checked});await load()}
   if(t.id==='upload'&&t.files[0]){
     const file=t.files[0],typ=/\.pdf$/i.test(file.name)?'pdf':/\.html?$/i.test(file.name)?'html':'txt';
     if(file.size>4e6)throw Error('Use a file smaller than 4 MB.');
     const {text}=await api('import?kind='+typ,file,true);reselect(text);
     const f=$('#modalForm').elements;if(!f.title.value)f.title.value=file.name;
     f.locator.value=file.name;f.watch.checked=false;
   }
 }catch(err){if(t.dataset.done)t.checked=!t.checked;error(err)}
});
async function init(){
 const testGap=document.createElement("div"); testGap.style.cssText="display:flex;flex-direction:column;row-gap:1px;position:absolute;visibility:hidden"; testGap.innerHTML="<div></div><div></div>";document.body.append(testGap);if(!testGap.scrollHeight)document.body.classList.add("no-flex-gap");testGap.remove();
 const cb=location.hash;
 if(['#connected','#denied'].includes(cb))section='Models';
 await load();
 if(cb==='#denied')toast('Sign-in was declined or could not be verified. No new account was connected.');
 if(cb==='#connected'){
   const p=await api('accounts');
   if(!p.welcomed&&p.profiles.some(x=>x.id===p.active&&x.enabled)){
     modal('You’re using your ChatGPT plan',`<p>Eligible AI requests use your ChatGPT plan or available credits. ${usage}</p>`,btn('Got it','welcome','','main'));
   }
 }
}
setInterval(()=>{if(!dialog.open&&!document.hidden&&['Week','Roadmap'].includes(section))load().catch(error)},60000);
init().catch(error);
