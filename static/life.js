'use strict';
const Life = (() => {
  let view;
  const modes = {baseline:'Wealth-focused baseline', protective:'Protect personal limits', intensive:'Intensive period'};
  const labels = {protect:'Outside limit', check:'Reading needed', working:'In progress', unknown:'No reading', met:'Target met'};
  const signed = n => (n > 0 ? '+' : '') + n;
  const duration = n => n == null ? 'All available time' : n + ' min maximum';
  const reading = v => v == null ? '—' : h(v);
  const warning = v => v === 'protect' || v === 'check';

  function weekNote() {
    const s = state.strategy;
    return `<div class="spread callout ${s.limits ? 'warn' : ''}"><span>${modes[s.mode]} · ${duration(s.minutes)}
      ${s.limits ? ' · ' + s.limits + (s.limits === 1 ? ' limit to review' : ' limits to review') : ''}</span>${btn('Review priorities','go','Profile','link')}</div>`;
  }

  function areaRow([key, name]) {
    const {profile:p, status, values, bonuses} = view;
    const o = p.objectives[key], progress = status[key];
    const text = o ? `<strong>${h(o.label)}</strong><br><small>${h(o.unit)} · ${reading(values[key])} · target
      ${o.direction === 'at_least' ? '≥' : '≤'} ${h(o.target)}${o.limit == null ? '' : ' · limit ' + h(o.limit)}</small>` : '';
    return `<div class="tile area-item">
      <div class="spread"><h3>${h(name)}</h3>${btn('Edit','life-area',key,'link')}</div>
      <div class="weight-line"><div class="track grow"><span style="width:${p.weights[key]*10}%"></span></div>
      <small>${p.weights[key]} / 10</small>${tag(signed(bonuses[key])+' pts','gray')}</div>
      ${o ? `<div>${text}</div>${tag(labels[progress],warning(progress)?'warn':'')}` : ''}
    </div>`;
  }

  async function page() {
    view = await api('profile');
    const {profile:p, areas, summary:s, today, bonuses} = view;
    const period = p.intensive;
    const pending = period && period.end >= today;
    const limits = Object.keys(view.status).filter(k=>warning(view.status[k])).map(k=>areas[k]);
    const explanation = limits.length ? 'Review ' + limits.join(', ') + '. Linked work gets priority. Intensive bonuses are paused.'
      : s.mode === 'intensive' ? 'Wealth, career and independence get extra priority through ' + period.end + '.'
      : 'Choose how much each area matters. Link a goal below to use its weight when planning the week.';
    const links = state.goals.map(g=>{
      const key = p.links[g.id];
      const base = g.config.priority * 10, change = bonuses[key] || 0;
      return `<div class="row"><div class="grow"><strong>${h(g.config.title)}</strong><br>
        <small>${h(areas[key] || 'No area linked')} · ${base} base ${signed(change)} = ${base+change} pts</small></div>
        ${btn(key ? 'Change' : 'Link','life-link',g.id,'small')}</div>`;
    }).join('');
    return `<div class="stack">${title('Life profile',btn('Edit profile','life-settings','','main'))}
      <section class="hero"><div class="kicker">${h(p.name || 'Adaptive strategy')} · ${duration(p.minutes)}</div>
        <h2>${modes[s.mode]}</h2><p>${h(explanation)}</p>
        ${p.purpose ? `<p class="space"><strong>${h(p.purpose)}</strong></p>` : ''}
        <div class="bar space">${pending ? tag(period.start+' → '+period.end,'cool')+btn('End intensive period','life-stop')
          : btn('Plan intensive period','life-boost')}${btn('View week','go','Week','link')}</div>
      </section>
      <div class="split"><section class="panel stack"><div class="spread"><h2>Life areas</h2>${tag(Object.keys(p.objectives).length+(Object.keys(p.objectives).length === 1 ? ' objective' : ' objectives'),'gray')}</div>
        <p class="note">Edit an area to set its weight, target and optional protective limit.</p>
        <div class="area-grid">${Object.entries(areas).map(areaRow).join('')}</div></section>
      <div class="stack"><section class="panel stack"><h2>Goal priorities today</h2>
        <div>${links || '<p class="note">Create a roadmap goal, then link it to a life area here.</p>'}</div>
        ${btn('Open roadmap','go','Roadmap')}</section>
        <section class="panel stack"><h2>How tasks are ordered</h2>
          <p class="note">Each task starts with 10 points per priority level. Each weight point above or below 5 adds or subtracts 5. A measured, unmet target adds 10.</p>
          <p class="note">A missed or unmeasured limit adds 160 instead of the target bonus and pauses intensive mode. Intensive days add 30 for wealth, career and independence.</p>
          <small>Only tasks that fit your available time and have their prerequisites met can be placed. The score can change by day.</small>
        </section><small>Profile data stays on this device and is excluded from AI prompts.</small></div></div></div>`;
  }

  function open(action, key, linkWealth=false) {
    const {profile:p, areas, today} = view;
    const hidden = `<input type="hidden" name="key" value="${h(key)}">`;
    if (action === 'life-settings') {
      modal('Edit profile', field('name','Display name',p.name,'maxlength="60"')+
        textfield('purpose','What are you working toward?',p.purpose,3,'maxlength="300"')+
        field('minutes','Maximum minutes to plan across the next seven days',p.minutes,'type="number" min="0" max="10080"')+
        '<small>Leave blank to use all availability. Zero pauses scheduling. This limits upcoming work only.</small>',save('Save profile'),action);
    } else if (action === 'life-area') {
      const o = p.objectives[key] || {};
      const measure = 'type="number" step="0.0001"';
      modal(areas[key], hidden + field('weight','Weight · 1 to 10',p.weights[key],'required type="number" min="1" max="10"')+
        '<hr><h3>Measurable objective</h3>'+
        (key === 'wealth' ? `<label class="check"><input name="linked" type="checkbox" ${linkWealth || p.wealth_source === 'net_worth' ? 'checked':''}>Use latest net worth from Finance</label>
          <p class="callout" id="link-note">Set a minimum target in PEN. Saving replaces the manual wealth measure with net worth. If no balance exists, the reading stays blank.</p>` : '')+
        '<div class="stack" id="manual-measure">'+
        field('label','What do you want to measure?',o.label,'maxlength="100" placeholder="Optional"')+
        '<div class="two">'+field('unit','Unit',o.unit,'maxlength="24" placeholder="Hours per week"')+
        select('direction','Aim for',opt('at_least','At least',o.direction)+opt('at_most','At most',o.direction))+'</div>'+
        field('current','Current reading',o.current,measure)+'</div>'+
        field('target',key==='wealth'?'Target · PEN if linked':'Target',o.target,measure)+
        field('limit','Protective limit · optional',o.limit,measure)+
        '<small>Use a minimum for “at least” and a maximum for “at most”. A missing reading with a limit triggers protection. Clear the measurement to use weight alone.</small>'+
        (p.objectives[key] ? btn('Clear measurement fields','life-clear') : ''),save('Save area'),action);
      if (key === 'wealth') {
        const f = $('#modalForm').elements;
        const toggle = () => {
          $('#manual-measure').hidden = f.linked.checked;
          $('#link-note').hidden = !f.linked.checked;
          if (f.linked.checked && o.unit && (o.unit !== 'PEN' || o.direction !== 'at_least')) {
            f.target.value = ''; f.limit.value = '';
          }
        };
        f.linked.addEventListener('change',toggle);
        toggle();
      }
    } else if (action === 'life-clear') {
      const fields = $('#modalForm').elements;
      if (fields.linked && fields.linked.checked) fields.linked.click();
      for (const k of ['label','unit','current','target','limit']) fields[k].value = '';
    } else if (action === 'life-link') {
      const selected = p.links[key];
      modal('Link a life area',hidden+select('area',state.goals.find(g=>g.id===key).config.title,
        opt('','Use original priority',selected)+Object.entries(areas).map(([k,n])=>opt(k,n,selected)).join(''))+
        '<p class="note">This affects the order of generated and manual tasks for this goal.</p>',save('Save link'),action);
    } else if (action === 'life-boost') {
      const attrs = 'type="date" required min="'+today+'"';
      modal('Plan an intensive period','<p>Give wealth, career and independence extra priority for 1 to 28 days in Lima time. Availability and personal limits still apply.</p>'+
        '<div class="two">'+field('start','First day',today,attrs)+field('end','Last day',today,attrs)+'</div>'+
        '<label class="check"><input type="checkbox" name="confirmed" required>I authorize this temporary change for the selected dates.</label>',save('Confirm dates'),action);
    } else if (action === 'life-stop') {
      modal('End intensive period','<p>Remove the scheduled dates and return to normal priorities now?</p>',save('End period'),action);
    }
  }

  async function submit(action, v) {
    const profile = JSON.parse(JSON.stringify(view.profile));
    if (action === 'life-settings') {
      Object.assign(profile,{name:v.name,purpose:v.purpose,minutes:v.minutes === '' ? null : +v.minutes});
    } else if (action === 'life-area') {
      profile.weights[v.key] = +v.weight;
      if (v.key === 'wealth') profile.wealth_source = v.linked ? 'net_worth' : 'manual';
      if (v.linked) {
        if (!v.target) throw Error('Set a net worth target in PEN.');
        profile.objectives.wealth = {label:'Net worth',unit:'PEN',current:null,target:v.target,
          limit:v.limit || null,direction:'at_least'};
      } else if ([v.label,v.unit,v.current,v.target,v.limit].some(Boolean)) {
        if (!v.label.trim() || !v.unit.trim() || !v.target) throw Error('Add a measure, unit and target.');
        profile.objectives[v.key] = {label:v.label,unit:v.unit,current:v.current || null,target:v.target,
          limit:v.limit || null,direction:v.direction};
      } else delete profile.objectives[v.key];
    } else if (action === 'life-link') {
      if (v.area) profile.links[v.key] = v.area;
      else delete profile.links[v.key];
    } else if (action === 'life-boost') profile.intensive = {start:v.start,end:v.end};
    else if (action === 'life-stop') profile.intensive = null;
    await api('profile',{profile,authorize_intensive:!!v.confirmed});
    dialog.close();
    await load();
    toast('Profile saved. Weekly priorities updated.');
  }
  return {page,open,submit,weekNote};
})();
