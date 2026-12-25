'use strict';
const Finance = (() => {
  let view, kind = 'balance', historyPage, cursors = [];
  const names = {liquid:'Liquid funds', investments:'Investments', other:'Other assets', debt:'Debts',
                 income:'Income', expenses:'Expenses'};
  const keys = {balance:['liquid','investments','other','debt'],flow:['income','expenses']};
  const label = {balance:'Balance sheet', flow:'Monthly cash flow'};
  const decimal = value => {
    if (value == null) return '—';
    const [whole, fraction] = String(value).split('.');
    return whole.replace(/\B(?=(\d{3})+(?!\d))/g,',') + (fraction ? '.' + fraction : '');
  };
  const money = value => value == null ? '—' : 'S/ ' + decimal(value);
  const signed = v => (v && !v.startsWith('-') && v !== '0.00' ? '+' : '') + decimal(v);
  const metric = (name,value,note) => `<div class="panel stack tight"><small>${h(name)}</small>
    <div class="measure">${h(value)}</div><small>${h(note)}</small></div>`;

  function chart(items) {
    const series = items.slice().reverse().map(i=>({
      period:i.record.period, amount:i.totals[kind==='balance'?'net':'cashflow']
    }));
    if (!series.length) return '';
    // Decimal strings remain untouched in the labels. Only bar lengths use Number.
    const top = Math.max(0,...series.map(i=>Number(i.amount)));
    const bottom = Math.min(0,...series.map(i=>Number(i.amount)));
    const scale = 100 / (top-bottom || 1), zero = -bottom*scale;
    return `<div class="money-chart" role="img" aria-label="${h(series.map(i=>i.period+' '+money(i.amount)).join(', '))}">
      <span class="zero" style="bottom:${zero}%"></span>
      ${series.map(i=>{
        const n = Number(i.amount);
        return `<div class="money-slot" title="${h(i.period+' · '+money(i.amount))}">
          <span class="money-bar ${n<0?'loss':''}" style="bottom:${zero+Math.min(0,n)*scale}%;height:${Math.abs(n)*scale}%"></span></div>`;
      }).join('')}</div>
      <div class="spread"><small>${h(series[0].period)}</small><small>${series.length>1?h(series[series.length-1].period):'One entry'}</small></div>`;
  }

  function history() {
    const {items,before} = historyPage;
    const balance = kind === 'balance';
    const list = items.map(({record:r,totals:t,change})=>{
      const detail = keys[kind].map(k=>names[k]+' '+money(t[k])).join(' · ');
      const note = balance ? (change == null ? 'First entry' : 'Change '+signed(change)+' PEN')
        : (t.savings == null ? 'No savings rate' : decimal(t.savings)+'% saved');
      return `<div class="tile stack tight"><div class="spread"><div>
        <strong>${h(r.period)}</strong> <small>${h(note)}</small></div>
        <div class="bar"><strong>${money(balance?t.net:t.cashflow)}</strong>
        ${btn('Edit','money-edit',r.period,'small')}${btn('Remove','money-remove',r.period,'small danger')}</div></div>
        <small>${h(detail)}${r.rate?' · 1 USD = '+h(r.rate)+' PEN':''}</small></div>`;
    }).join('');
    return `<div class="spread"><h2>${balance?'Net worth history':'Cash flow history'}</h2>
      <div class="toolbar">${['balance','flow'].map(k=>btn(label[k],'money-tab',k,k===kind?'pressed small':'small')).join('')}</div></div>
      ${chart(items)}
      ${items.length ? '<div>'+list+'</div>' : `<div class="empty"><p>${balance?'Add your assets and debts for one day.':'Enter income and expenses for one month.'}</p>
        ${btn(balance?'Add balance':'Add cash flow','money-add',kind)}</div>`}
      ${before || cursors.length ? `<div class="toolbar">${cursors.length?btn('Newer','money-newer'):''}${before?btn('Older','money-older'):''}</div>` : ''}`;
  }

  async function page() {
    view = await api('finance');
    cursors = [];
    const latest = view.balance.items[0], flow = view.flow.items[0];
    const net = latest?.totals, monthly = flow?.totals, runway = view.runway;
    if (!view[kind].items.length && (latest || flow)) kind = latest ? 'balance' : 'flow';
    historyPage = view[kind];
    const month = flow?.record.period;
    const change = latest?.change == null ? '' : signed(latest.change)+' PEN since '+latest.since;
    const runwayNote = !runway ? 'Add a balance first' : runway.reason === 'missing' ? 'Add expenses for '+runway.month
      : runway.reason === 'zero' ? 'Zero expenses in '+runway.month : 'Using '+runway.month+' expenses';
    const savings = monthly?.savings;
    const progress = view.gap == null ? 'Add a balance to measure progress.'
      : view.gap === '0.00' ? 'Target met.' : money(view.gap)+' remaining.';
    return `<div class="stack">
      ${title('Finances',btn('Add cash flow','money-add','flow')+btn('Add balance','money-add','balance','main'))}
      <section class="hero"><div class="kicker">Net worth · ${latest?h(latest.record.period):'PEN'}</div>
        <div class="spread"><h2 class="money-head">${net?money(net.net):'Start with a balance sheet'}</h2>
          ${change?tag(change,change[0]==='-'?'warn':''):''}</div>
        <p>${net?money(net.assets)+' in assets less '+money(net.debt)+' in debts.':'Enter cash, investments, other assets and debts in PEN or USD. Add monthly totals to track how much you keep.'}</p>
        <div class="bar space">${btn(view.linked?'Edit linked wealth target':'Use net worth in Profile','money-link')}
        <small>${view.linked?h('Target '+money(view.target)+' · '+progress):'Linking to your priorities is optional.'}</small></div>
      </section>
      <div class="four money-metrics">
        ${metric('Liquid funds',money(net?.liquid),latest?.record.period || 'No balance recorded')}
        ${metric('Monthly cash flow',money(monthly?.cashflow),month ? month+(month===view.today.slice(0,7)?' · month to date':'') : 'Income less expenses')}
        ${metric('Savings rate',savings==null?'—':decimal(savings)+'%',monthly?(savings==null?'No income in '+month:month):'Share of income kept')}
        ${metric('Cash runway',runway?.months==null?'—':decimal(runway.months)+' mo',runwayNote)}
      </div>
      <section id="money-history" class="panel stack">${history()}</section>
      <small>Manual totals in Peruvian soles. Each entry keeps its own exchange rate. Net worth changes include currency movements. Cash runway divides liquid funds by the last complete month’s expenses as of the balance date.</small>
    </div>`;
  }

  function edit(k, record) {
    const balance = k === 'balance';
    const last = balance ? view.today : view.today.slice(0,7);
    const original = record?.period || '';
    modal((record?'Edit ':'Add ')+label[k].toLowerCase(),
      `<input type="hidden" name="kind" value="${k}"><input type="hidden" name="original" value="${original}">`+
      field('period',balance?'As of date':'Month',original || last,'type="'+(balance?'date':'month')+'" required placeholder="'+(balance?'YYYY-MM-DD':'YYYY-MM')+'" max="'+last+'"')+
      `<p class="note">${balance?'Count each asset once. Enter outstanding debts as positive amounts.':'Use totals for the selected month. Exclude transfers between your own accounts.'} Fill at least one currency in each row. Enter 0 for none.</p>
        <div class="money-fields"><span></span><small>PEN</small><small>USD</small>
          ${keys[k].map(key=>`<strong>${names[key]}</strong>${['pen','usd'].map(c=>
            `<input type="number" inputmode="decimal" step="0.01" min="0" max="999999999999.99"
              name="${key}_${c}" aria-label="${names[key]} in ${c.toUpperCase()}" value="${h(record?.amounts[key][c])}">`).join('')}`).join('')}
        </div>`+
      field('rate','PEN per USD · required with dollar amounts',record?.rate,'type="number" min="0.000001" step="0.000001" max="9999.999999" inputmode="decimal"')+
      '<small>Use a rate for this period. No rate is fetched automatically.</small>',
      save(record?'Save changes':'Save entry'),'money-save');
  }

  async function open(action, value) {
    if (action === 'money-add') return edit(value);
    if (action === 'money-edit') return edit(kind, historyPage.items.find(i=>i.record.period===value).record);
    if (action === 'money-remove') {
      return modal('Remove this entry?',`<p>Remove the ${label[kind].toLowerCase()} for ${h(value)}? This recalculates history and any linked objective. This action cannot be undone.</p>
        <input type="hidden" name="period" value="${h(value)}">`,save('Remove entry'),'money-delete');
    }
    if (action === 'money-link') {
      await go('Profile');
      if (section === 'Profile') Life.open('life-area','wealth',true);
      return;
    }
    if (action === 'money-tab') {
      kind = value; cursors = []; historyPage = view[kind];
    } else {
      const next = action === 'money-older' ? [...cursors,historyPage.before] : cursors.slice(0,-1);
      const data = next.length ? await api('finance/history?kind='+kind+'&before='+param(next[next.length-1])) : view[kind];
      if (data.version != null && data.version !== view.version) {
        await load(); return toast('Records changed. Showing the latest entries.');
      }
      cursors = next; historyPage = data;
    }
    $('#money-history').innerHTML = history();
  }

  async function submit(action, v) {
    if (action === 'money-delete') {
      await api('finance/remove',{version:view.version,kind,period:v.period});
    } else {
      const amounts = {};
      for (const key of keys[v.kind]) {
        const pen = v[key+'_pen'] || null, usd = v[key+'_usd'] || null;
        if (!pen && !usd) throw Error('Enter '+names[key].toLowerCase()+' or 0 for none.');
        amounts[key] = {pen,usd};
      }
      await api('finance',{version:view.version,original:v.original || null,
        record:{kind:v.kind,period:v.period,rate:v.rate || null,amounts}});
      kind = v.kind;
    }
    dialog.close();
    await load();
    toast(action === 'money-delete' ? 'Entry removed.' : 'Financial record saved.');
  }
  return {page,open,submit};
})();
