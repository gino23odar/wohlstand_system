'use strict';
const Choices = (() => {
  let data;
  const ratings = {quality:'Quality of life',reversible:'Reversibility',compounding:'Future benefits',strategic:'Strategic fit'};
  function card(r) {
    return `<article class="panel stack"><div class="spread"><h3>${h(r.title)}</h3>
      ${tag(r.flags.length ? 'Review first' : r.id===data.leader?'Highest eligible estimate':'Alternative',r.flags.length?'warn':'')}</div>
      <div class="three"><div><small>Expected net · PEN</small><div class="measure">${r.net}</div></div>
      <div><small>Range · PEN</small><div>${r.worst} to ${r.best}</div></div>
      <div><small>Life fit · −8 to 8</small><div>${r.fit} · ${h(r.area||'Area unlinked')}</div></div></div>
      ${r.flags.length?`<p class="callout warn">${h(r.flags.join(' · '))}</p>`:''}
      <div><strong>${h(r.alternative)}</strong> would be the next alternative. Choosing this option gives up S/ ${r.forgone} in estimated value. Difference of S/ ${r.advantage}.</div>
      <p class="note">${r.chance}% success assumed · ${r.hours} h valued at S/ ${r.time_cost} · upfront S/ ${r.cost}</p>
      <div class="callout"><strong>What could be wrong?</strong> Check the assumption “${h(r.assumption)}”. Reconsider when ${h(r.reconsider)}.</div>
      <div class="toolbar">${btn('Edit','studio-compare-edit',r.id)}${btn('Review evidence','filter',r.branch)}
        ${btn('Remove','studio-compare-remove',r.id,'link')}</div></article>`;
  }
  async function page() {
    if(!goal())return Studio.empty();
    data=await api('choices');
    return `<div class="spread"><h2>Compare opportunities</h2>${btn('Add option','studio-compare-new','','main')}</div>
      <p class="note">Compare mutually exclusive uses of the next seven days. Your total time budget is ${data.available} minutes, including work already planned.</p>
      ${data.items.map(card).join('')}
      <section class="hero"><div class="kicker">Baseline · S/ 0</div><h2>Wait, rest or stay the course</h2>
      <p>Preserve your time and cash. ${data.leader?'The highest eligible alternative has estimated net value of S/ '+data.baseline_cost+'.':'No eligible option currently has a positive expected net value.'} Rest may have benefits outside this calculation.</p></section>
      <details class="panel"><summary>How to read these estimates</summary>
      The net estimate weights the gain and loss by your probability, then subtracts upfront costs and the value of your time. The four personal ratings break ties. Estimates rely on your assumptions. Review resources, evidence and the downside even for the top option.</details>`;
  }
  function form(r={}) {
    const n=Studio.number;
    const money=(k,l)=>n(k,l,r[k]);
    modal(r.id?'Edit opportunity':'Add opportunity',`<input type="hidden" name="id" value="${h(r.id)}">`+
      Studio.goals(r.branch)+field('title','Opportunity',r.title,'required maxlength="220"')+
      '<small>Use incremental PEN for a single attempt. Enter the gain and loss before upfront cost and time. Use positive amounts.</small>'+
      '<div class="two">'+money('gain','Gain on success')+money('downside','Loss on failure')+money('cost','Upfront cost')+
      n('chance','Your success estimate (%)',r.chance,'min="0" max="100"')+money('hours','Hours this week')+money('hourly','Value per hour')+'</div>'+
      '<small>Rate each from −2 (very unfavorable) to +2 (very favorable).</small><div class="two">'+
      Object.entries(ratings).map(([k,l])=>n(k,l,r[k]??0,'min="-2" max="2"')).join('')+'</div>'+
      field('assumption','Which assumption matters most?',r.assumption,'required maxlength="220"')+
      field('reconsider','What would change your mind?',r.reconsider,'required maxlength="220"'),save('Save option'),'studio-compare-save');
  }
  function open(verb,id) {
    if(verb==='remove')return modal('Remove opportunity?',`<input type="hidden" name="id" value="${h(id)}">This removes the comparison and leaves your roadmap intact.`,save('Remove'),'studio-compare-delete');
    form(data.items.find(r=>r.id===id));
  }
  async function submit(verb,v) {
    const revision={id:v.id||null,version:data?.items.find(r=>r.id===v.id)?.version||0};
    if(verb==='delete')await api('choices/remove',revision);
    else {
      for(const k of ['chance',...Object.keys(ratings)])v[k]=+v[k];
      await api('choices',{...v,...revision});
    }
    await Studio.saved('Comparison updated.');
  }
  Studio.add('compare','Decisions',page,open,submit);
  return {form};
})();
