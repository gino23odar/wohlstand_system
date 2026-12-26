'use strict';
(() => {
  let stateOfSignals;
  function card(s){
    const current=s.history[0], check=stateOfSignals.checks[s.id];
    const goalName=state.goals.find(g=>g.id===s.branch)?.config.title;
    return `<article class="panel stack"><div class="spread"><span class="kicker">${h(s.category)} · ${h(goalName)}</span>
      ${current?tag(current.active?'Threshold reached':'Within range',current.active?'warn':''):tag('No data','gray')}</div>
      <h3>${h(s.title)}</h3><div class="measure">${h(current?.value??'—')} ${h(s.unit)}</div>
      <small>Watch for ${s.direction==='above'?'≥':'≤'} ${h(s.threshold)} ${h(s.unit)}
      ${current?' · last change '+dateTime(current.at):''}</small>
      <small>${check?h(s.url)+' · '+h(s.path||'root')+' · '+h(check.message||'Queued')+(check.checked?' · checked '+dateTime(check.checked):''):'Manual series'}</small>
      <div class="toolbar">${s.url?btn('Check now','studio-signals-check',s.id):btn('Add reading','studio-signals-value',s.id)}
      ${btn('Remove','studio-signals-remove',s.id,'link')}</div>
      <details><summary>Recent changes</summary>${s.history.map(r=>`<div class="tile"><strong>${h(r.value)}</strong>
        ${r.crossed?tag(r.active?'Triggered':'Cleared',r.active?'warn':''):''}
        <br><small>${dateTime(r.at)} · ${h(r.origin)}</small></div>`).join('')||'No observations yet.'}</details></article>`;
  }
  async function page(){
    if(!goal())return Studio.empty();
    stateOfSignals=await api('signals');
    return `<div class="spread"><h2>Signals to watch</h2><div class="toolbar">${btn('Refresh','studio-signals-refresh')}${btn('New signal','studio-signals-new','','main')}</div></div>
      <p class="note">Monitor economic or technology indicators that could affect your goals. Use a manual series or a public JSON value checked daily while the app runs.</p>
      <div class="two">${stateOfSignals.items.map(card).join('')||'<div class="panel">Try tracking a quoted service price or job openings for a skill you are considering.</div>'}</div>`;
  }
  async function open(verb,id){
    const hidden=`<input type="hidden" name="item" value="${h(id)}">`;
    if(verb==='new')return modal('New signal',Studio.goals()+
      field('title','Indicator','','required maxlength="220"')+
      '<div class="two">'+select('category','Category',opt('economy','Economy')+opt('technology','Technology'))+
      field('unit','Unit','','required maxlength="32"')+'</div><div class="two">'+
      select('direction','Trigger when',opt('above','At or above')+opt('below','At or below'))+
      Studio.number('threshold','Threshold','','step="0.0001"')+'</div>'+
      field('url','Public HTTPS JSON address · optional','','type="url" maxlength="1500"')+
      field('path','JSON pointer','','placeholder="/series/0/value" maxlength="300"')+
      '<small>Leave both blank for manual readings. Use a direct public endpoint without credentials. Choose a separate signal for each unit and threshold.</small>',save('Create signal'),'studio-signals-create');
    if(verb==='value')return modal('Add reading',hidden+Studio.number('value','Current value','','step="0.0001"')+
      field('origin','Source or reference','','required maxlength="220"'),save('Record reading'),'studio-signals-record');
    if(verb==='remove')return modal('Remove signal?',hidden+'The signal and its recorded history will be removed.',save('Remove'),'studio-signals-delete');
    if(verb==='check'){await api('signals/check?item='+param(id),{});toast('Check queued. Refresh for results.')}
    await render();
  }
  async function submit(verb,v){
    let msg='Signals updated.';
    if(verb==='create')await api('signals',v);
    if(verb==='record'&&!(await api('signals/record',v)).changed)msg='Same reading. No change recorded.';
    if(verb==='delete')await api('signals/remove',{id:v.item,version:stateOfSignals.items.find(s=>s.id===v.item).version});
    await Studio.saved(msg);
  }
  Studio.add('signals','Signals',page,open,submit);
})();
