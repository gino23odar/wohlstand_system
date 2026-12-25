'use strict';
(() => {
  let report, cursors=[0];
  async function page(){
    report=await api('feedback?before='+cursors[cursors.length-1]);
    const r=report;
    return `<div class="two">${r.periods.map((p,i)=>`<div class="panel stack tight"><span class="kicker">${i?'Previous seven days':'Last seven days'}</span>
      <div class="measure">${p.completed} completed</div><p>${p.measured? p.met+' of '+p.measured+' measured outcomes met':'No outcomes recorded'}</p>
      <small>Measured tasks · ${p.actual} actual / ${p.planned} planned min</small></div>`).join('')}</div>
      <section class="panel stack"><h2>Future estimates · ${r.percent}% of original</h2>
      <p class="note">${r.suggested?'The median of your latest '+r.samples+' measured tasks suggests '+r.suggested+'%.':'Record at least three durations to get an adjustment based on actual effort.'} Changes apply to unfinished tasks and may affect pins.</p>
      <div class="toolbar">${r.suggested&&r.suggested!==r.percent?btn('Review '+r.suggested+'%','studio-results-adjust',r.suggested,'main'):''}
      ${r.percent!==100?btn('Reset estimates','studio-results-adjust',100):''}${btn('Open week','go','Week')}</div></section>
      <section class="panel stack"><h2>Completion log</h2>${r.records.map(t=>`<div class="tile stack tight"><div class="spread"><h3>${h(t.title)}</h3>
        ${t.reopened?tag('Reopened','gray'):btn(t.actual?'Edit result':'Record result','studio-results-log',t.id)}</div>
        <small>${dateTime(t.completed)} · ${t.planned} planned min ${t.actual?' · '+t.actual+' actual · '+t.outcome:''}</small>
        ${t.notes?`<p>${h(t.notes)}</p>`:''}</div>`).join('')||'<p>Complete a task in Week to start measuring results.</p>'}
        <div class="toolbar">${cursors.length>1?btn('Newer','studio-results-newer'):''}${r.more?btn('Older','studio-results-older'):''}</div></section>`;
  }
  async function open(verb,id){
    if(verb==='adjust')return modal('Update unfinished tasks',`<input type="hidden" name="percent" value="${id}">
      Apply ${id}% of each original estimate, rounded up to a minute? Existing work logs stay unchanged.`,save('Apply to schedule'),'studio-results-apply');
    if(verb==='log'){
      const r=report.records.find(t=>t.id===+id);
      return modal('Record result',`<input type="hidden" name="id" value="${r.id}"><h3>${h(r.title)}</h3>`+
        Studio.number('actual','Actual minutes',r.actual,'min="1" max="10080"')+
        select('outcome','Outcome',[['met','Met'],['partial','Partly met'],['missed','Missed']].map(([k,t])=>opt(k,t,r.outcome)).join(''))+
        textfield('notes','What helped or got in the way?',r.notes,3,'maxlength="500"'),save('Save result'),'studio-results-save');
    }
    if(verb==='older')cursors.push(report.records[report.records.length-1].id);else cursors.pop();
    await render();
  }
  async function submit(verb,v){
    if(verb==='apply')await api('feedback/calibrate',{percent:+v.percent,confirm:true});
    else await api('feedback',{...v,id:+v.id,actual:+v.actual,version:report.records.find(t=>t.id===+v.id).version});
    await Studio.saved('Results updated.');
  }
  Studio.add('results','Results',page,open,submit);
})();
