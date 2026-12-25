'use strict';
(() => {
  let models=[];
  function page(){
    if(!goal())return Studio.empty();
    return `<section class="panel stack"><div class="spread"><h2>Find evidence</h2>${btn('Find local models','studio-find-models')}</div>
      <p class="note">Search indexed text offline. Choose an installed Ollama embedding model to also rank similar passages. Each search embeds up to 16 uncached titles and excerpts, plus your query, on this device.</p>
      <form class="stack" data-form="studio-find-search">${Studio.goals()}
      ${field('text','Question or keywords','','required maxlength="250"')}
      <div id="model-list">${options()}</div><button class="main" type="submit">Search evidence</button></form></section>
      <div id="hits" class="stack" aria-live="polite"></div>`;
  }
  function options(){
    return select('model','Search method',opt('','Full text only','')+models.map(m=>opt(m.id,'Hybrid · '+m.id)).join(''));
  }
  async function open(){
    models=await api('models?provider=ollama');
    $('#model-list').innerHTML=options();
    if(!models.length)toast('No local models found.');
  }
  async function submit(verb,v){
    const box=$('#hits');
    box.innerHTML='<p>Searching…</p>';
    try{
      const r=await api('retrieve',v);
      box.innerHTML=(r.pending?`<div class="callout">${r.pending} more passages await embedding. Repeat the search to process the next batch.</div>`:'')+
      (r.items.map(s=>`<article class="panel stack"><div class="spread"><h3>${h(s.title)}</h3>
      ${tag(s.lexical&&s.semantic?'Text + meaning':s.semantic?'Meaning':'Text','cool')}</div>
      <p>${h(s.excerpt)}</p><small>${h(s.origin)} · ${h(s.locator)}</small>
      <div class="toolbar">${tag(s.stance)}${tag(s.risk+' bias risk','gray')}${btn('Open revision '+s.revision,'rev',s.id+'|'+s.revision,'link')}</div></article>`).join('')||
      '<p class="empty">No results. Recently accepted sources may still be indexing.</p>');
    }catch(e){box.innerHTML='';throw e}
  }
  Studio.add('find','Search',page,open,submit);
})();
