'use strict';
const Studio = (() => {
  const pages = new Map();
  let selected = 'compare';
  const add = (id, label, page, open, submit) => pages.set(id,{label,page,open,submit});
  async function page() {
    const id = selected;
    const content = await pages.get(id).page();
    return `<div class="stack">${title('Strategy')}
      <div class="toolbar studio-tabs">${[...pages].map(([k,p])=>
        btn(h(p.label),'studio-tab',k,k===id?'pressed':'')).join('')}</div>${content}</div>`;
  }
  async function open(action, value) {
    if (action === 'studio-tab') {
      selected = value;
      return go('Strategy');
    }
    const [,id,verb] = action.split('-');
    return pages.get(id).open(verb,value);
  }
  function submit(action, values) {
    const [,id,verb] = action.split('-');
    return pages.get(id).submit(verb,values);
  }
  async function saved(message) {
    dialog.close(); await load(); toast(message);
  }
  function goals(current=scope) {
    return select('branch','Roadmap goal',state.goals.map(g=>opt(g.id,g.config.title,current)).join(''));
  }
  function number(name,label,value,range='min="0" step="0.01"') {
    return field(name,label,value,'type="number" required '+range);
  }
  const empty = () => `<div class="panel stack"><h2>Create a roadmap goal first</h2>
    ${btn('Open roadmap','go','Roadmap')}</div>`;
  return {add,page,open,submit,saved,goals,number,empty};
})();
