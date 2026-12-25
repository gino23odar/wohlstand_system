'use strict';
(() => {
  const query=`query Trace($branch:ID!, $root:String, $live:Boolean, $version:Int){
    graph(branch:$branch,root:$root,live:$live,version:$version){
      versions truncated nodes{id key title kind version origin detail stance risk locator inputs{id fields}}
    }}`;
  let graph, focus, root='backlog', version=null, live=true, branch;
  function inspector() {
    const n=graph.nodes[focus];
    const refs=graph.nodes.map((r,i)=>{
      const inbound=n.inputs.find(e=>e.id===r.id), outbound=r.inputs.find(e=>e.id===n.id);
      if(!inbound&&!outbound)return '';
      return btn((inbound?'From ':'To ')+h(r.title)+' · '+h((inbound||outbound).fields.join(', ')),'studio-map-node',i,'small');
    }).join('');
    return `<div class="bar">${tag(n.kind+' · r'+n.version)}${n.stance?tag(n.stance,'cool')+tag(n.risk+' bias risk','gray'):''}</div>
      <h3>${h(n.title)}</h3>${n.detail?`<p>${h(n.detail)}</p>`:''}
      ${n.kind==='source'?`<small>${h(n.origin)} · ${h(n.locator)}</small><div>${btn('Open source revision','rev',n.key+'|'+n.version,'link')}</div>`:''}
      <div class="toolbar">${refs}</div>`;
  }
  function draw() {
    const box=$('#graph-grid');
    if(!box)return;
    const buttons=[];box.querySelectorAll('button').forEach(b=>buttons[+b.dataset.val]=b);
    const rect=box.getBoundingClientRect();
    const ids=new Map(graph.nodes.map((n,i)=>[n.id,i]));
    let paths='';
    graph.nodes.forEach((n,i)=>n.inputs.forEach(e=>{
      const j=ids.get(e.id);
      if(!buttons[j]||!buttons[i])return;
      const a=buttons[j].getBoundingClientRect(),b=buttons[i].getBoundingClientRect();
      const x=a.left+a.width/2-rect.left,y=a.bottom-rect.top,u=b.left+b.width/2-rect.left,v=b.top-rect.top;
      const active=i===focus||j===focus;
      const side=graph.nodes[j].kind==='config'?10:rect.width-12;
      const d=v-y>70 ? `M${x} ${y} v8 Q${x} ${y+15} ${side} ${y+15} V${v-15} Q${u} ${v-15} ${u} ${v}`
        : `M${x} ${y} C${x} ${(y+v)/2} ${u} ${(y+v)/2} ${u} ${v}`;
      paths+=`<path d="${d}" stroke="${active?'#197660':'#bad2c9'}" stroke-width="${active?2.5:1.4}"/>`;
    }));
    box.querySelector('svg').innerHTML=paths;
  }
  window.addEventListener('resize',draw);
  async function page() {
    if(!goal())return Studio.empty();
    if(branch!==scope){branch=scope;version=null}
    const result=await api('graphql',{query,variables:{branch,root,live,version}});
    graph=result.data.graph;
    focus=graph.nodes.findIndex(n=>n.kind===root);
    const rows=[['source','brief'],['config','claim'],['decision'],['short','medium','long'],['week'],['backlog'],['task']];
    const layout=rows.map(kinds=>graph.nodes.map((n,i)=>kinds.includes(n.kind)?
      btn(`<small>${h(n.kind)} · r${n.version}</small><strong>${h(n.title)}</strong>`,'studio-map-node',i,focus===i?'selected':''):'').join(''))
      .filter(Boolean).map(row=>' <div class="map-row">'+row+'</div>').join('');
    requestAnimationFrame(draw);
    return `<div class="spread"><h2>Evidence map</h2><select class="selectgoal" aria-label="Goal" id="chooseGoal">${names()}</select></div>
      <div class="toolbar">${['backlog','week','short','medium','long','decision','claim'].map(k=>btn(k==='backlog'?'Tasks':k[0].toUpperCase()+k.slice(1),'studio-map-root',k,'small '+(root===k?'pressed':''))).join('')}</div>
      <div class="bar">${btn('Current evidence','studio-map-live','','small '+(live?'pressed':''))}
      ${btn('At generation','studio-map-old','','small '+(!live?'pressed':''))}
      ${live?'':`<select class="selectgoal" id="map-rev" aria-label="Revision">${graph.versions.map(v=>opt(v,'Revision '+v,version)).join('')}</select>`}</div>
      ${graph.truncated?'<p class="callout warn">Partial graph. Open Evidence to browse all sources.</p>':''}
      <div class="map-layout"><div class="panel" id="graph-grid"><svg aria-hidden="true" fill="none"></svg>${layout}</div>
      <section class="panel stack" id="map-info">${inspector()}</section></div>`;
  }
  async function open(verb,id) {
    if(verb==='node'){
      focus=+id;
      $$('#graph-grid button').forEach((b,i)=>b.classList.toggle('selected',+b.dataset.val===focus));
      $('#map-info').innerHTML=inspector();draw();
      if(innerWidth<1000)$('#map-info').scrollIntoView({block:'nearest'});
      return;
    }
    if(verb==='root')root=id;
    else live=verb==='live';
    version=null; await render();
  }
  document.addEventListener('change',e=>{
    if(e.target.id==='map-rev'){version=+e.target.value;render().catch(error)}
  });
  Studio.add('map','Map',page,open);
})();
