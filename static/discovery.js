'use strict';
(() => {
  let data, dismissed=false, cursors=[0];
  async function page(){
    if(!goal())return Studio.empty();
    data=await api('discovery?dismissed='+dismissed+'&before='+cursors[cursors.length-1]);
    return `<section class="panel stack"><div class="spread"><h2>Research watches</h2>
      ${btn('Add watch','studio-news-new','','main')}</div>
      <p class="note">Match keywords in RSS or Atom feeds, or look for evidence from other goals. Automatic checks run daily while open.</p>
      ${data.watches.map(w=>`<div class="spread tile"><div><strong>${h(w.title)}</strong> · ${h(w.keywords)}
        <br><small>${h(w.url||'Local evidence')} · ${h(data.checks[w.id]?.message||'Queued')}</small></div>
        <div class="toolbar">${btn('Check','studio-news-check',w.id)}${btn('Remove','studio-news-remove',w.id,'link')}</div></div>`).join('')}
      </section><div class="spread"><h2>${dismissed?'Dismissed':'Review inbox'}</h2><div class="toolbar">
      ${btn(dismissed?'Back to inbox':'Dismissed','studio-news-toggle')}${btn('Refresh','studio-news-refresh')}</div></div>
      ${data.leads.map(l=>`<article class="panel stack"><small>${h(l.origin)} · ${h(l.locator)}</small><h3>${h(l.title)}</h3>
        <p>${h(l.excerpt.slice(0,400))}</p><div class="toolbar">
        ${dismissed?'':btn('Review as source','studio-news-source',l.id)+btn('Explore option','studio-news-choice',l.id)}
        ${btn(dismissed?'Restore':'Dismiss','studio-news-dismiss',l.id,'link')}</div></article>`).join('')||'<div class="panel empty">No matches here. Only reviewed sources influence the plan.</div>'}
      <div class="bar">${cursors.length>1?btn('Newer','studio-news-back'):''}${data.more?btn('Older','studio-news-next'):''}</div>`;
  }
  async function open(verb,id){
    if(verb==='new')return modal('New research watch',Studio.goals()+field('title','Name','','required maxlength="220"')+
      field('keywords','Match any of these phrases, separated by commas','','required maxlength="220"')+
      field('url','Public HTTPS feed · optional','','type="url" maxlength="1500"')+
      '<small>Leave the feed blank to search other goals. A feed is fetched directly without sending your keywords.</small>',save('Add watch'),'studio-news-save');
    if(verb==='remove')return modal('Remove watch?',`<input type="hidden" name="id" value="${h(id)}">Remove the watch and its matches? Accepted evidence stays in your plan.`,save('Remove'),'studio-news-delete');
    if(verb==='check'){await api('discovery/check?item='+param(id),{});toast('Check queued. Refresh to see results.')}
    if(verb==='toggle'){dismissed=!dismissed;cursors=[0]}
    if(verb==='next')cursors.push(data.leads[data.leads.length-1].id);
    if(verb==='back')cursors.pop();
    if(verb==='dismiss')await api('discovery/dismiss?item='+id+'&dismissed='+!dismissed,{});
    if(verb==='source'||verb==='choice'){
      const l=data.leads.find(x=>x.id===+id);
      const branch=data.watches.find(w=>w.id===l.watch).branch;
      if(verb==='choice')return Choices.form({title:l.title,branch});
      scope=branch;filter=branch;
      return sourceForm('',null,{title:l.title,origin:l.origin,locator:l.locator,body:l.excerpt,excerpt:l.excerpt,stance:'context',active:true});
    }
    await render();
  }
  async function submit(verb,v){
    if(verb==='delete')await api('discovery/remove',{id:v.id,version:data.watches.find(w=>w.id===v.id).version});
    else await api('discovery',v);
    cursors=[0];await Studio.saved('Research watches updated.');
  }
  Studio.add('news','Discover',page,open,submit);
})();
