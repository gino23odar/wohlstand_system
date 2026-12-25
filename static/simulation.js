'use strict';
(() => {
  let options;
  async function page(){
    options=(await api('choices')).items;
    if(!options.length)return `<section class="panel stack"><h2>Compare a project with waiting</h2>
      <p>Add an option first, including your own estimate of its chances.</p>${btn('Open decisions','studio-tab','compare')}</section>`;
    return `<div class="split"><form class="panel stack" data-form="studio-sim-run"><h2>Scenario assumptions</h2>
      ${select('choice','Opportunity',options.map(o=>opt(o.id,o.title,options[0].id)).join(''))}
      <div class="two">${Studio.number('starting','Starting funds · PEN',0)}
      ${Studio.number('contribution','Net monthly inflow',0,'step="0.01"')}
      ${Studio.number('months','Months',12,'min="1" max="120"')}
      ${Studio.number('payout','Outcome in month',1,'min="1" max="120"')}</div>
      <small>Annual growth assumptions (%) · zero means no growth.</small>
      <div class="three">${['low','middle','high'].map((k,i)=>Studio.number(k,['Low','Most likely','High'][i],0,'min="-90" max="100" step=".01"')).join('')}</div>
      ${Studio.number('seed','Repeatable random seed',42,'min="0" max="2147483647"')}
      <button class="main" type="submit">Run 1,000 trials</button></form>
      <section id="simulation" class="panel stack" aria-live="polite"><h2>What changes if you wait?</h2>
        <p>Use the same market conditions for both paths. The option pays its cost now and realizes a gain or loss once.</p>
        <small>These scenarios are conditional on the numbers you supply. No forecasts or account entries are created.</small></section></div>`;
  }
  function range(values) {
    return `<div class="three">${values.map((x,i)=>`<div><small>${['P10','Median','P90'][i]}</small><br><strong>${x.toLocaleString('en-US')}</strong></div>`).join('')}</div>`;
  }
  async function submit(verb,v){
    const option=options.find(o=>o.id===v.choice);
    for(const k of ['months','payout','low','middle','high','seed'])v[k]=+v[k];
    const r=await api('simulate',{...v,version:option.version});
    const box=$('#simulation');
    if(!box)return;
    box.innerHTML=`<div class="kicker">${r.trials} trials · ${r.months} months · PEN</div><h2>${h(option.title)}</h2>
      ${option.flags.length?`<p class="callout warn">${h(option.flags.join(' · '))}</p>`:''}
      <strong>Ending funds with the project</strong>${range(r.selected)}
      <strong>Ending funds if you wait</strong>${range(r.wait)}
      <strong>Paired difference after S/ ${r.time_value} of time</strong>${range(r.scenarios[1].advantage)}
      <div class="callout">Funds went negative in ${r.shortfall}% of project trials.</div>
      <h3>Sensitivity to your probability estimate</h3>
      ${r.scenarios.map(s=>`<div class="spread"><small>${s.chance}% assumed success</small><strong>${s.ahead}% beat waiting</strong></div>`).join('')}
      <small>P10 and P90 bracket the middle 80% of simulated outcomes. Actual results may differ. Seed ${r.seed}.</small>
      <p>Assumption · ${h(r.assumption)}</p><p>Revisit when ${h(r.trigger)}</p>`;
    box.scrollIntoView({block:'nearest'});
    const form=$('[data-form="studio-sim-run"]');
    form.oninput=()=>{box.textContent='Assumptions changed. Run again to update.'};
  }
  Studio.add('sim','Simulate',page,null,submit);
})();
