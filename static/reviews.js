'use strict';
(() => {
  let report;
  const destinations={news:'Discover',compare:'Decisions',signals:'Signals',results:'Results'};
  function card(row){
    return `<section class="panel stack"><div class="spread"><h2>${h(row.title)}</h2>
      ${row.due?tag('Review due','warn'):tag('Next · '+row.next,'gray')}</div>
      ${row.due?`<div class="toolbar">${row.reasons.map(x=>tag(x,'cool')).join('')}</div>`:''}
      <div><strong>${h(row.decision)}</strong><br><small>${row.support} supporting · ${row.opposed} opposing origins</small></div>
      <p>${h(row.outcome)}</p>
      <div>${row.actions.map(a=>`<div class="tile spread"><p class="note">${h(a.message)}</p>
        ${btn(destinations[a.destination]||a.destination,'studio-review-open',row.branch+'|'+a.destination,'link')}</div>`).join('')}</div>
      <div class="toolbar">${btn('Preview this goal','studio-review-preview',row.branch)}
      ${row.due?btn('Tomorrow','studio-review-defer',row.branch)+btn('Mark reviewed','studio-review-reviewed',row.branch,'main'):''}</div></section>`;
  }
  async function page(){
    report=await api('reviews');
    if(!report.items.length)return Studio.empty();
    return `<section class="hero"><div class="kicker">Weekly review</div>
      <h2>${report.due?report.due+(report.due===1?' goal needs attention':' goals need attention'):'All reviews up to date'}</h2>
      <p>A review covers the next seven days. A change to the underlying inputs brings it back earlier. Marking a review never accepts evidence or changes a goal.</p>
      <div class="space">${btn('Refresh','studio-review-refresh')}</div></section>${report.items.map(card).join('')}`;
  }
  async function open(verb,id){
    if(verb==='refresh')return load();
    const [branch,target]=id.split('|');
    scope=branch;
    if(verb==='open'){
      if(target==='Evidence')return action('filter',branch);
      if(destinations[target])return Studio.open('studio-tab',target);
      return go(target);
    }
    if(verb==='preview')return impact({operation:'rebuild',scope:branch,base:report.base});
    const row=report.items.find(r=>r.branch===branch);
    await api('reviews',{branch,token:row.token,action:verb});
    await Studio.saved(verb==='defer'?'Deferred until tomorrow unless inputs change.':'Review recorded.');
  }
  Studio.add('review','Review',page,open);
})();
