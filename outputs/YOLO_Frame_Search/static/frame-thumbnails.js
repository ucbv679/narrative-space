'use strict';
const frameThumbs={data:null,model:null,nodes:[],images:new Map(),hits:[],current:null,hover:null,member:null,lastPanel:'',pointerOrigin:null,wasDragged:false,queue:[],loading:0,redrawTimer:0};
function frameThumbnailPoint(node,model){
  const points=[];
  for(const id of node.roles){
    if(node.placements[id]==='unknown')continue;
    const line=model.lines.find(r=>r.id===id);if(!line)continue;
    const ps=line.points;let lo=0,hi=ps.length;
    while(lo<hi){const mid=(lo+hi)>>1;if(ps[mid].t<=node.timeline_seconds)lo=mid+1;else hi=mid;}
    const a=ps[Math.max(0,lo-1)],b=ps[Math.min(ps.length-1,lo)];
    const u=Math.max(0,Math.min(1,(node.timeline_seconds-a.t)/Math.max(.0001,b.t-a.t)));
    points.push({x:a.x+(b.x-a.x)*u,y:a.y+(b.y-a.y)*u,z:a.z+(b.z-a.z)*u,tangent:{x:b.x-a.x,y:b.y-a.y,z:b.z-a.z}});
  }
  if(points.length)return {x:points.reduce((s,p)=>s+p.x,0)/points.length,y:points.reduce((s,p)=>s+p.y,0)/points.length,z:points.reduce((s,p)=>s+p.z,0)/points.length,tangent:{x:points.reduce((s,p)=>s+p.tangent.x,0),y:points.reduce((s,p)=>s+p.tangent.y,0),z:points.reduce((s,p)=>s+p.tangent.z,0)}};
  const place=node.places[0],layout=storyLayout[place];
  if(place==='snow')return {x:-8+16*(node.timeline_seconds-model.start)/Math.max(1,model.end-model.start),y:-7.2,z:.19,tangent:{x:1,y:0,z:0}};
  if(layout)return {x:layout[0],y:layout[1],z:storyLocalHeight(place,.3+10.8*(node.timeline_seconds-model.start)/Math.max(1,model.end-model.start)),tangent:{x:0,y:0,z:1}};
  return null;
}
function selectSceneBackgrounds(nodes,cutoff,setting,current){
  return selectFrameThumbnailCandidates(nodes.filter(n=>n.scene_background),cutoff,setting,current?.scene_background?current:null)
    .sort((a,b)=>((a.id*2654435761)>>>0)-((b.id*2654435761)>>>0)||a.id-b.id);
}
function backdropPanelsOverlap(a,b,margin=7){
  const axes=r=>[[Math.cos(r.angle),Math.sin(r.angle)],[-Math.sin(r.angle),Math.cos(r.angle)]];
  const projectRadius=(r,u)=>Math.abs(Math.cos(r.angle)*u[0]+Math.sin(r.angle)*u[1])*r.w/2+Math.abs(-Math.sin(r.angle)*u[0]+Math.cos(r.angle)*u[1])*r.h/2;
  for(const u of [...axes(a),...axes(b)])if(Math.abs((a.cx-b.cx)*u[0]+(a.cy-b.cy)*u[1])>=projectRadius(a,u)+projectRadius(b,u)+margin)return false;
  return true;
}
function layoutSceneBackdrops(nodes,project,w,h,zoom=1,currentId=null){
  if(!nodes.length)return [];
  const a=project({x:-10.5,y:-9,z:-.3}),b=project({x:10.5,y:-9,z:-.3}),c=project({x:10.5,y:9,z:-.3}),d=project({x:-10.5,y:9,z:-.3});
  const edges=[[d,c],[a,d],[b,c],[a,b]],center={x:(a.x+b.x+c.x+d.x)/4,y:(a.y+b.y+c.y+d.y)/4};
  const counts=edges.map((_,i)=>nodes.filter((n,j)=>j%4===i).length);
  let width=Math.min(112*Math.max(.65,Math.min(2,zoom)),...edges.map(([p,q],i)=>counts[i]?Math.hypot(q.x-p.x,q.y-p.y)/(counts[i]+1)*.72:Infinity));
  const make=()=>nodes.map((node,index)=>{
    const side=index%4,slot=Math.floor(index/4),[p,q]=edges[side],dx=q.x-p.x,dy=q.y-p.y,length=Math.hypot(dx,dy)||1;
    const mid={x:(p.x+q.x)/2,y:(p.y+q.y)/2};let nx=-dy/length,ny=dx/length;
    if(nx*(mid.x-center.x)+ny*(mid.y-center.y)<0){nx=-nx;ny=-ny;}
    let angle=Math.atan2(dy,dx);while(angle>Math.PI/2)angle-=Math.PI;while(angle< -Math.PI/2)angle+=Math.PI;
    const t=(slot+1)/(counts[side]+1),point={x:p.x+dx*t,y:p.y+dy*t,depth:Math.min(p.depth||0,q.depth||0)-1},height=width*.53,gap=15;
    const cx=point.x+nx*(gap+height/2),cy=point.y+ny*(gap+height/2),bw=Math.abs(Math.cos(angle))*width+Math.abs(Math.sin(angle))*height,bh=Math.abs(Math.sin(angle))*width+Math.abs(Math.cos(angle))*height;
    return {node,cx,cy,x:cx-bw/2,y:cy-bh/2,w:width,h:height,angle,point,edge:[p,q],side,depth:point.depth,active:node.id===currentId,background:true};
  });
  let cards=make();
  for(let pass=0;pass<18;pass++){
    const collision=cards.some((r,i)=>cards.slice(i+1).some(other=>backdropPanelsOverlap(r,other,nodes.length>32?1:nodes.length>16?4:7)));
    if(!collision)break;width*=.88;cards=make();
  }
  return cards;
}
function nearestFrameGroup(nodes,time){
  if(!nodes.length)return null;
  let lo=0,hi=nodes.length;
  while(lo<hi){const mid=(lo+hi)>>1;if(nodes[mid].timeline_seconds<=time)lo=mid+1;else hi=mid;}
  const a=nodes[Math.max(0,lo-1)],b=nodes[Math.min(nodes.length-1,lo)];
  if(a.timeline_start<=time&&time<=a.timeline_end)return a;
  if(b.timeline_start<=time&&time<=b.timeline_end)return b;
  return Math.abs(a.timeline_seconds-time)<=Math.abs(b.timeline_seconds-time)?a:b;
}
function syncFrameThumbnails(data,model){
  const f=frameThumbs;
  if(f.data!==data){f.data=data;f.model=model;f.nodes=(data.frame_nodes||[]).map(n=>({...n,point:n.scene_background?{x:0,y:9,z:0}:frameThumbnailPoint(n,model)})).filter(n=>n.point);f.member=null;f.hover=null;f.lastPanel='';}
  const enabled=document.querySelector('#line-frames').checked||document.querySelector('#line-backgrounds').checked;
  f.navigationNodes=f.nodes.filter(n=>n.scene_background?document.querySelector('#line-backgrounds').checked:document.querySelector('#line-frames').checked);
  document.querySelector('#line-frame-browser').hidden=!enabled||!f.nodes.length;
  f.current=enabled?nearestFrameGroup(f.navigationNodes,Number(document.querySelector('#line-time').value)):null;
  renderFrameThumbnailPanel();
}
function selectFrameThumbnailCandidates(nodes,cutoff,setting,current){
  const eligible=nodes.filter(n=>n.timeline_start<=cutoff),count=setting==='all'?eligible.length:Math.min(Number(setting)||256,eligible.length);
  const chosen=[],ids=new Set();
  const add=n=>{if(n&&!ids.has(n.id)){chosen.push(n);ids.add(n.id);}};
  if(current)add(current);
  for(let i=0;i<count&&chosen.length<Math.max(1,count);i++)add(eligible[Math.round(i*(eligible.length-1)/Math.max(1,count-1))]);
  return chosen;
}
function frameCardLayout(node,project,count,zoom=1,active=false){
  const p=project(node.point),t=node.point.tangent||{x:0,y:0,z:1};
  const length=Math.hypot(t.x,t.y,t.z)||1,q=project({x:node.point.x+t.x/length*.4,y:node.point.y+t.y/length*.4,z:node.point.z+t.z/length*.4});
  let direction=Math.atan2(q.y-p.y,q.x-p.x);
  while(direction>Math.PI/2)direction-=Math.PI;
  while(direction< -Math.PI/2)direction+=Math.PI;
  const variation=((node.id*31%17)-8)/8,angle=Math.max(-.36,Math.min(.36,direction*.25))+variation*.055;
  const base=Math.min(64,Math.max(24,70*Math.pow(64/Math.max(64,count),.20))),w=(active?88:base)*Math.max(.65,Math.min(2,zoom)),h=w*(active?50/88:.58);
  // Small offsets keep the original line passing through the card, as in the hand sketch.
  const side=variation*h*.17,along=Math.sin(node.timeline_seconds*.017)*w*.07;
  const cx=p.x+Math.cos(direction)*along-Math.sin(direction)*side,cy=p.y+Math.sin(direction)*along+Math.cos(direction)*side;
  const boxW=Math.abs(Math.cos(angle))*w+Math.abs(Math.sin(angle))*h,boxH=Math.abs(Math.sin(angle))*w+Math.abs(Math.cos(angle))*h;
  return {cx,cy,x:cx-boxW/2,y:cy-boxH/2,w,h,angle,point:p,depth:p.depth??0,active,node};
}
function scheduleThumbnailRedraw(){
  const f=frameThumbs;if(f.redrawTimer)return;
  f.redrawTimer=setTimeout(()=>{f.redrawTimer=0;if(document.querySelector('#line-frames').checked||document.querySelector('#line-backgrounds').checked)drawStorySculpture();},90);
}
function pumpThumbnailQueue(){
  const f=frameThumbs;
  while(f.loading<6&&f.queue.length){
    const item=f.queue.shift();f.loading++;item.img.queued=false;
    const done=()=>{f.loading--;pumpThumbnailQueue();scheduleThumbnailRedraw();};
    item.img.onload=done;item.img.onerror=()=>{item.img.failed=true;done();};item.img.src='/media/'+item.id+'/tile';
  }
}
function thumbnailImage(id,priority=false){
  const f=frameThumbs;
  if(f.images.has(id)){const img=f.images.get(id);if(!img.src&&!img.queued&&!img.failed){img.queued=true;if(priority)f.queue.unshift({id,img});else f.queue.push({id,img});pumpThumbnailQueue();}return img;}
  const img=new Image();img.decoding='async';img.queued=true;f.images.set(id,img);
  if(priority)f.queue.unshift({id,img});else f.queue.push({id,img});pumpThumbnailQueue();
  // Tiny 96px tiles keep All mode bounded without evicting the visible film on every draw.
  const limit=Math.max(6000,f.nodes.length+100);
  if(f.images.size>limit)f.images.delete(f.images.keys().next().value);
  return img;
}
function drawFrameThumbnails(ctx,project,w,h,cutoff,layer='foreground'){
  const f=frameThumbs;if(layer==='background')f.hits=[];
  if((!document.querySelector('#line-frames').checked&&!document.querySelector('#line-backgrounds').checked)||!f.nodes.length){for(const q of f.queue)q.img.queued=false;f.queue=[];const c=document.querySelector('#story-sculpture-canvas');if(c){c.dataset.frameThumbnails='0';c.dataset.sceneBackgrounds='0';}return;}
  const setting=document.querySelector('#line-frame-density').value;
  if(layer==='background'){
  const foreground=document.querySelector('#line-frames').checked?selectFrameThumbnailCandidates(f.nodes.filter(n=>!n.scene_background),cutoff,setting,f.current&&!f.current.scene_background?f.current:null):[];
  const backgrounds=document.querySelector('#line-backgrounds').checked?selectSceneBackgrounds(f.nodes,cutoff,document.querySelector('#line-background-count').value,f.current):[];
  const chosen=[...foreground,...backgrounds];
  const wanted=new Set(chosen.map(n=>n.id));f.queue=f.queue.filter(q=>{if(wanted.has(q.id))return true;q.img.queued=false;return false;});
  f.drawRecords=[...foreground.map(n=>frameCardLayout(n,project,foreground.length,storySculpture.zoom,f.current?.id===n.id)),...layoutSceneBackdrops(backgrounds,project,w,h,storySculpture.zoom,f.current?.id)];
  f.drawRecords.sort((a,b)=>Number(a.active)-Number(b.active)||a.depth-b.depth||a.node.timeline_seconds-b.node.timeline_seconds);
  }
  const allRecords=f.drawRecords||[],records=allRecords.filter(r=>Boolean(r.background)===(layer==='background'));
  let loaded=0;
  for(const r of records){
    const n=r.node,{w:tw,h:th}=r,img=thumbnailImage(n.id,r.active),x=-tw/2,y=-th/2;
    ctx.save();ctx.translate(r.cx,r.cy);ctx.rotate(r.angle);
    ctx.globalAlpha=r.background?(r.active?1:.8):1;ctx.shadowColor='#0008';ctx.shadowBlur=r.active?7:0;ctx.fillStyle='#e0e4dc';ctx.fillRect(x-1.5,y-1.5,tw+3,th+3);ctx.shadowBlur=0;ctx.fillStyle='#101923';ctx.fillRect(x,y,tw,th);
    if(img.complete&&img.naturalWidth){
      loaded++;const ratio=Math.min(tw/img.naturalWidth,th/img.naturalHeight),iw=img.naturalWidth*ratio,ih=img.naturalHeight*ratio;
      ctx.drawImage(img,x+(tw-iw)/2,y+(th-ih)/2,iw,ih);
    }else{ctx.fillStyle='#31444e';ctx.fillRect(x,y,tw,th);if(tw>=38){ctx.fillStyle='#9cb0ba';ctx.font='8px Arial';ctx.textAlign='center';ctx.fillText(img.failed?'Unavailable':'Loading…',0,0);}}
    ctx.strokeStyle=r.active?'#f0dba4':'#bdc9c8';ctx.lineWidth=r.active?2:.6;ctx.strokeRect(x-1,y-1,tw+2,th+2);
    if(n.count>1&&tw>=38){ctx.fillStyle='#101923e8';ctx.fillRect(x+tw-23,y+th-12,23,12);ctx.fillStyle='#fff';ctx.font='8px Arial';ctx.textAlign='right';ctx.fillText('×'+n.count,x+tw-3,y+th-3);}
    ctx.restore();f.hits.push(r);
  }
  ctx.textAlign='left';ctx.shadowBlur=0;ctx.globalAlpha=1;
  if(layer==='background')return;
  loaded=allRecords.filter(r=>{const image=f.images.get(r.node.id);return image?.complete&&image.naturalWidth;}).length;
  const backgrounds=allRecords.filter(r=>r.background).length;
  const loading=loaded<allRecords.length?' · '+loaded+' images loaded':'';
  document.querySelector('#line-frame-visible').textContent=allRecords.length+' photo cards ('+(allRecords.length-backgrounds)+' along curves, '+backgrounds+' scene backgrounds)'+loading+' · '+f.nodes.length+' representative groups · '+(setting==='all'?'All revealed cards; overlap allowed; hover to enlarge':'Curve cards + independent scene panels · hover to enlarge');
  const c=document.querySelector('#story-sculpture-canvas');c.dataset.frameThumbnails=String(allRecords.length);c.dataset.sceneBackgrounds=String(backgrounds);c.dataset.frameImagesLoaded=String(loaded);c.dataset.frameDensity=setting;c.dataset.frameLayout='curve-cards';
}
function hitFrameThumbnail(event){
  const r=event.currentTarget.getBoundingClientRect(),x=event.clientX-r.left,y=event.clientY-r.top;
  return [...frameThumbs.hits].reverse().find(h=>{const dx=x-h.cx,dy=y-h.cy,lx=dx*Math.cos(h.angle)+dy*Math.sin(h.angle),ly=-dx*Math.sin(h.angle)+dy*Math.cos(h.angle);return Math.abs(lx)<=h.w/2&&Math.abs(ly)<=h.h/2;});
}
function hoverFrameThumbnail(event){
  const hit=hitFrameThumbnail(event),tip=document.querySelector('#line-frame-tooltip');
  if(!hit){tip.hidden=true;return;}
  const n=hit.node,roles=n.roles.map(id=>frameThumbs.data.roles.find(r=>r.id===id)?.name||id).join(', ');
  const canvasRect=event.currentTarget.getBoundingClientRect(),panelRect=document.querySelector('#line-field').getBoundingClientRect();
  tip.hidden=false;tip.style.left=canvasRect.left-panelRect.left+Math.max(5,Math.min(event.clientX-canvasRect.left+12,event.currentTarget.clientWidth-240))+'px';
  tip.style.top=canvasRect.top-panelRect.top+Math.max(4,hit.y-155)+'px';
  if(tip.dataset.frame!==String(n.id)){tip.dataset.frame=n.id;tip.innerHTML=`<img src="/media/${n.id}/thumb" alt="Representative film frame"><strong>${escapeHTML(locationTime(n.film_start)+'–'+locationTime(n.film_end))}</strong><span>${n.count} sampled frame${n.count===1?'':'s'} · ${escapeHTML(n.scene_background?'Scene-only background':roles||(n.has_person?'Person detected · identity unassigned':'Person presence unverified'))}</span>`;}
}
function clickFrameThumbnail(event){
  if(frameThumbs.wasDragged)return;
  const hit=hitFrameThumbnail(event);if(!hit)return;
  jumpFrameGroup(frameThumbs.navigationNodes.findIndex(n=>n.id===hit.node.id));openFrame(hit.node.id);
}
function jumpFrameGroup(index){
  const nodes=frameThumbs.navigationNodes||frameThumbs.nodes,node=nodes[Math.max(0,Math.min(nodes.length-1,index))];if(!node)return;
  stopStoryPlayback();frameThumbs.member=null;document.querySelector('#line-time').value=node.timeline_seconds;renderLineField();
}
function renderFrameThumbnailPanel(){
  const f=frameThumbs,n=f.current;if(!n)return;
  const navigation=f.navigationNodes||f.nodes,index=navigation.findIndex(r=>r.id===n.id),key=n.id+':'+f.data.frame_nodes_summary?.source_frames+':'+navigation.length;
  const summary=f.data.frame_nodes_summary;
  document.querySelector('#line-frame-summary').textContent=summary?summary.source_frames+' sampled frames → '+summary.representatives+' representative images · '+summary.merged_frames+' similar frames combined. Original frames retained.':'';
  if(f.lastPanel===key)return;
  f.lastPanel=key;f.member=n.id;
  const image=document.querySelector('#line-current-frame');image.src='/media/'+n.id+'/thumb';image.alt='Film frame at '+locationTime(n.time_seconds);
  document.querySelector('#line-current-caption').textContent=locationTime(n.film_start)+'–'+locationTime(n.film_end)+' · '+n.count+' sampled frame'+(n.count===1?'':'s');
  document.querySelector('#line-current-context').textContent=n.places.map(key=>f.data.locations.find(p=>p.location===key)?.name||key).join(' + ')+' · '+(n.scene_background?'Scene-only background':n.roles.map(id=>f.data.roles.find(r=>r.id===id)?.name||id).join(', ')||'Unassigned / unverified identity');
  const input=document.querySelector('#line-frame-group');input.value=index+1;input.max=navigation.length;
  document.querySelector('#line-frame-total').textContent='/ '+navigation.length;
  document.querySelector('#line-frame-prev').disabled=index===0;document.querySelector('#line-frame-next').disabled=index===navigation.length-1;
  const member=document.querySelector('#line-frame-member');member.innerHTML=n.frame_ids.map((id,i)=>`<option value="${id}" ${id===n.id?'selected':''}>${escapeHTML(locationTime(n.frame_times?.[i]??n.film_start))} · frame ${id}</option>`).join('');
}
function bindFrameThumbnails(getParameters){
  try{const saved=localStorage.getItem('frame-thumbnails-enabled');if(saved!==null)document.querySelector('#line-frames').checked=saved==='1';}catch{}
  try{const saved=localStorage.getItem('frame-thumbnail-density');if(['64','256','512','all'].includes(saved))document.querySelector('#line-frame-density').value=saved;}catch{}
  document.querySelector('#line-frame-density').onchange=()=>{try{localStorage.setItem('frame-thumbnail-density',document.querySelector('#line-frame-density').value);}catch{}drawStorySculpture();};
  try{const saved=localStorage.getItem('scene-backgrounds-enabled');if(saved!==null)document.querySelector('#line-backgrounds').checked=saved==='1';const number=localStorage.getItem('scene-background-count');if(['4','8','16','32','all'].includes(number))document.querySelector('#line-background-count').value=number;}catch{}
  const refreshLayers=()=>{document.querySelector('#line-frame-tooltip').hidden=true;renderLineField();updateLineField(getParameters());};
  document.querySelector('#line-frames').onchange=()=>{try{localStorage.setItem('frame-thumbnails-enabled',document.querySelector('#line-frames').checked?'1':'0');}catch{}refreshLayers();};
  document.querySelector('#line-backgrounds').onchange=()=>{try{localStorage.setItem('scene-backgrounds-enabled',document.querySelector('#line-backgrounds').checked?'1':'0');}catch{}refreshLayers();};
  document.querySelector('#line-background-count').onchange=()=>{try{localStorage.setItem('scene-background-count',document.querySelector('#line-background-count').value);}catch{}renderLineField();};
  document.querySelector('#line-frame-group').onfocus=stopStoryPlayback;
  document.querySelector('#line-frame-prev').onclick=()=>jumpFrameGroup(frameThumbs.navigationNodes.findIndex(n=>n.id===frameThumbs.current?.id)-1);
  document.querySelector('#line-frame-next').onclick=()=>jumpFrameGroup(frameThumbs.navigationNodes.findIndex(n=>n.id===frameThumbs.current?.id)+1);
  document.querySelector('#line-frame-jump').onsubmit=e=>{e.preventDefault();jumpFrameGroup(Number(document.querySelector('#line-frame-group').value)-1);};
  document.querySelector('#line-frame-open').onclick=()=>{if(frameThumbs.member)openFrame(frameThumbs.member);};
  document.querySelector('#line-frame-member').onchange=e=>{frameThumbs.member=Number(e.target.value);document.querySelector('#line-current-frame').src='/media/'+frameThumbs.member+'/thumb';};
}
