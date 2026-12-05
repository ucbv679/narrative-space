'use strict';
// Offline 3D projection of the same scoped observations used by the line field.
const storySculpture={canvas:null,ctx:null,data:null,model:null,yaw:-.65,pitch:.64,zoom:1,playing:false,raf:0,previous:0,observer:null};
const storyLayout={lodge:[0,3.8,10.5,9],coach:[5.2,-4.3,4,2.8],stable:[-5.2,-4.3,3.3,2.8]};
// A high central gable and lower side roofs, traced from the user's film reference.
function storyCabinWire(layout){
  const [x,y,w,d]=layout,front=y-d/2-.15,back=y+d/2+.15;
  const profile=[[-.56*w,8.9],[-.26*w,11.3],[-.03*w,13.8],[.26*w,11.3],[.56*w,8.7]];
  const segments=[],point=(dx,py,z)=>({x:x+dx,y:py,z});
  for(const py of [front,back]){
    const outline=[point(profile[0][0],py,0),...profile.map(([dx,z])=>point(dx,py,z)),point(profile.at(-1)[0],py,0)];
    for(let i=0;i<outline.length;i++)segments.push([outline[i],outline[(i+1)%outline.length]]);
  }
  for(const [dx,z] of profile)segments.push([point(dx,front,z),point(dx,back,z)]);
  for(const dx of [profile[0][0],profile.at(-1)[0]])segments.push([point(dx,front,0),point(dx,back,0)]);
  // One doorway and one small gable window; no boards, opaque walls or roof faces.
  const rectangle=(left,right,bottom,top)=>{const ps=[[left,bottom],[right,bottom],[right,top],[left,top]].map(([dx,z])=>point(dx,front-.015,z));for(let i=0;i<4;i++)segments.push([ps[i],ps[(i+1)%4]]);};
  rectangle(-.08*w,.08*w,.03,3.1);rectangle(-.065*w,.055*w,9.2,10.3);
  return segments;
}
const storyIndoorScale={lodge:1,stable:1,coach:1};
const storyBoxHeight={stable:8,coach:5.5};
function storyLocalHeight(place,z){return .19+(z-.19)*(storyIndoorScale[place]??1);}
function storyStableWire(layout){
  const [x,y,w,d]=layout,h=storyBoxHeight.stable,eave=h-1.3,front=y-d/2,back=y+d/2;
  const profile=[[-w/2,0],[-w/2,eave],[0,h],[w/2,eave],[w/2,0]],edges=[];
  const at=(p,py)=>({x:x+p[0],y:py,z:p[1]});
  for(const py of [front,back])for(let i=0;i<profile.length;i++)edges.push([at(profile[i],py),at(profile[(i+1)%profile.length],py)]);
  for(const p of profile)edges.push([at(p,front),at(p,back)]);
  return edges;
}
function storyCoachWire(layout){
  const [x,y,w,d]=layout,edges=[],at=(dx,py,z)=>({x:x+dx,y:py,z});
  const path=(points,closed=false)=>{for(let i=0;i<points.length-1;i++)edges.push([points[i],points[i+1]]);if(closed)edges.push([points.at(-1),points[0]]);};
  const profile=[[-.38*w,1.5],[-.53*w,2.45],[-.42*w,4.75],[.40*w,4.7],[.53*w,2.4],[.34*w,1.5]];
  for(const py of [y-d/2,y+d/2]){
    path(profile.map(([dx,z])=>at(dx,py,z)),true);
    path([at(-.47*w,py,4.98),at(0,py,5.16),at(.45*w,py,4.96)]);
    for(const [left,right] of [[-.28*w,-.04*w],[.05*w,.29*w]])path([at(left,py,3.05),at(right,py,3.05),at(right,py,4.25),at(left,py,4.25)],true);
    // Forward-facing driver's bench and lower step.
    path([at(-.77*w,py,3.85),at(-.46*w,py,3.85),at(-.46*w,py,4.45)]);
    path([at(-.77*w,py,3.85),at(-.67*w,py,2.8),at(-.48*w,py,2.8)]);
    path([at(-.21*w,py,5.16),at(-.21*w,py,5.5),at(-.03*w,py,5.5),at(-.03*w,py,5.16)]);
  }
  for(const [dx,z] of profile)edges.push([at(dx,y-d/2,z),at(dx,y+d/2,z)]);
  for(const [dx,z] of [[-.47*w,4.98],[0,5.16],[.45*w,4.96],[-.77*w,3.85]])edges.push([at(dx,y-d/2,z),at(dx,y+d/2,z)]);
  for(const [dx,r] of [[-.38*w,.82],[.35*w,1.02]]){
    const cz=r+.03;
    for(const py of [y-d/2-.16,y+d/2+.16]){
      const circle=Array.from({length:24},(_,i)=>{const a=i*Math.PI/12;return at(dx+r*Math.cos(a),py,cz+r*Math.sin(a));});path(circle,true);
      for(let i=0;i<8;i++){const a=i*Math.PI/4;edges.push([at(dx,py,cz),at(dx+r*Math.cos(a),py,cz+r*Math.sin(a))]);}
    }
    edges.push([at(dx,y-d/2-.16,cz),at(dx,y+d/2+.16,cz)]);
  }
  return edges;
}
function buildStorySculpture(data){
  const start=data.timeline_start_seconds??data.start_seconds??0,end=data.timeline_end_seconds??data.end_seconds??start;
  const z=t=>.3+10.8*(t-start)/Math.max(1,end-start);
  const boxes=(data.locations||[]).filter(p=>storyLayout[p.location]&&p.count>0).map(p=>({...p,layout:storyLayout[p.location]}));
  const firstFilm=role=>role.first_appearance_seconds??Math.min(...(data.location_timelines?.[role.id]||[]).map(e=>e.start_seconds));
  const originRoles=data.roles.filter(r=>r.id!=='U'&&Number.isFinite(firstFilm(r))).sort((a,b)=>firstFilm(a)-firstFilm(b)||a.id.localeCompare(b.id));
  const firstPlace=r=>Object.hasOwn(r,'first_appearance_location')?r.first_appearance_location:[...(data.location_timelines?.[r.id]||[])].sort((a,b)=>a.start_seconds-b.start_seconds)[0]?.location;
  const snowRoles=originRoles.filter(r=>firstPlace(r)==='snow');
  const origins=originRoles.map((r,index)=>{
    const place=firstPlace(r);if(place!=='snow'&&!boxes.some(b=>b.location===place))return null;
    let x,y,height;
    if(place==='snow'){x=-7.8+Math.min(1.6,15.6/Math.max(1,snowRoles.length-1))*snowRoles.findIndex(o=>o.id===r.id);y=-8.15;height=.19;}
    else{const [bx,by,bw,bh]=storyLayout[place],peers=originRoles.filter(o=>firstPlace(o)===place),slot=(peers.findIndex(o=>o.id===r.id)+1)/(peers.length+1);x=bx-bw*.34+slot*bw*.68;y=by-bh*.3;const e=data.location_timelines?.[r.id]?.[0];height=z(e?.timeline_start_seconds??e?.start_seconds??start);height=storyLocalHeight(place,height);}
    return {...r,x,y,z:height,place,filmTime:firstFilm(r),rank:index+1};
  }).filter(Boolean);
  const roles=data.roles.filter(r=>r.count>0&&r.id!=='U'),lines=[];
  roles.forEach((role,index)=>{
    const points=[],episodes=data.location_timelines?.[role.id]||[],slot=(index+1)/(roles.length+1),origin=origins.find(o=>o.id===role.id);
    episodes.forEach((e,ei)=>{
      const snow=e.location==='snow';
      if(!snow&&!boxes.some(b=>b.location===e.location))return;
      const [x,y,w,h]=snow?[-7.8+15.6*slot,-7.15,.9,.7]:storyLayout[e.location],a=e.timeline_start_seconds??e.start_seconds,b=e.timeline_end_seconds??e.end_seconds;
      const lx=x-w*.32+slot*w*.64,ly=y-h*.29+slot*h*.58;
      const visit=[[lx-w*.11,ly-h*.1,a],[lx+w*.17,ly+h*.12,(a+b)/2],[lx-w*.06,ly+h*.2,b]];
      visit.forEach(([px,py,t],j)=>points.push({x:px,y:py,z:snow?.19:storyLocalHeight(e.location,z(t)),t,source:e.start_seconds+(t-a),place:e.location,gap:j===0&&points.length>0,unknown:j===0&&ei>0&&episodes[ei-1].location==='unknown'}));
    });
    // A display origin in the first film location is a layout anchor, not an inferred extra appearance.
    if(points.length&&origin)points.unshift({x:origin.x,y:origin.y,z:origin.z,t:points[0].t,source:origin.filmTime,place:origin.place,anchor:true,gap:true});
    const smooth=[];
    for(let i=0;i<points.length-1;i++){
      const p0=points[Math.max(0,i-1)],p1=points[i],p2=points[i+1],p3=points[Math.min(points.length-1,i+2)];
      for(let j=0;j<5;j++){
        const u=j/5,cat=k=>.5*(2*p1[k]+(-p0[k]+p2[k])*u+(2*p0[k]-5*p1[k]+4*p2[k]-p3[k])*u*u+(-p0[k]+3*p1[k]-3*p2[k]+p3[k])*u*u*u);
        smooth.push({x:cat('x'),y:cat('y'),z:p1.z+(p2.z-p1.z)*u,t:p1.t+(p2.t-p1.t)*u,source:p1.source+(p2.source-p1.source)*u,place:p1.place===p2.place?p1.place:null,anchor:p1.anchor&&j===0,gap:p2.gap,unknown:p2.unknown});
      }
    }
    if(points.length)smooth.push(points.at(-1));
    if(smooth.length)lines.push({...role,points:smooth});
  });
  return {boxes,lines,origins:origins.filter(o=>lines.some(r=>r.id===o.id)),start,end};
}
function stopStoryPlayback(){storySculpture.playing=false;cancelAnimationFrame(storySculpture.raf);const b=document.querySelector('#line-play');if(b){b.textContent='Play';b.setAttribute('aria-pressed','false');}}
function toggleStoryPlayback(){
  if(storySculpture.playing){stopStoryPlayback();return;}
  const slider=document.querySelector('#line-time');if(Number(slider.value)>=Number(slider.max))slider.value=slider.min;
  storySculpture.playing=true;storySculpture.previous=0;let progress=Number(slider.value);document.querySelector('#line-play').textContent='Pause';document.querySelector('#line-play').setAttribute('aria-pressed','true');
  function step(now){
    if(!storySculpture.playing)return;
    if(storySculpture.previous){progress=Math.min(Number(slider.max),progress+(now-storySculpture.previous)/50000*(Number(slider.max)-Number(slider.min)));slider.value=progress;renderLineField();}
    storySculpture.previous=now;
    if(Number(slider.value)>=Number(slider.max)){stopStoryPlayback();return;}
    storySculpture.raf=requestAnimationFrame(step);
  }
  storySculpture.raf=requestAnimationFrame(step);
}
function resetStoryView(){Object.assign(storySculpture,{yaw:-.65,pitch:.64,zoom:1});drawStorySculpture();}
function renderStorySculpture(data){
  const state=storySculpture,host=document.querySelector('#line-preview');
  if(!host.querySelector('canvas')){
    state.observer?.disconnect();host.innerHTML='<canvas id="story-sculpture-canvas" tabindex="0" role="img" aria-label="Interactive 3D character trajectories. Drag or use arrow keys to rotate. Use plus and minus to zoom."></canvas>';
    state.canvas=host.querySelector('canvas');state.ctx=state.canvas.getContext('2d');const canvas=state.canvas;
    let drag=null;
    canvas.onpointerdown=e=>{frameThumbs.wasDragged=false;frameThumbs.pointerOrigin=[e.clientX,e.clientY];drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);canvas.classList.add('dragging');};
    canvas.onpointermove=e=>{if(!drag){hoverFrameThumbnail(e);return;}if(Math.hypot(e.clientX-frameThumbs.pointerOrigin[0],e.clientY-frameThumbs.pointerOrigin[1])>4)frameThumbs.wasDragged=true;state.yaw+=(e.clientX-drag[0])*.007;state.pitch=Math.max(.12,Math.min(1.45,state.pitch+(e.clientY-drag[1])*.005));drag=[e.clientX,e.clientY];drawStorySculpture();};
    canvas.onclick=clickFrameThumbnail;canvas.onpointerleave=()=>{document.querySelector('#line-frame-tooltip').hidden=true;};
    canvas.onpointerup=canvas.onpointercancel=()=>{drag=null;canvas.classList.remove('dragging');};
    canvas.onwheel=e=>{e.preventDefault();state.zoom=Math.max(.55,Math.min(2.5,state.zoom*Math.exp(-e.deltaY*.001)));drawStorySculpture();};
    canvas.onkeydown=e=>{const actions={ArrowLeft:()=>state.yaw-=.1,ArrowRight:()=>state.yaw+=.1,ArrowUp:()=>state.pitch=Math.min(1.45,state.pitch+.08),ArrowDown:()=>state.pitch=Math.max(.12,state.pitch-.08),'+':()=>state.zoom=Math.min(2.5,state.zoom*1.1),'=':()=>state.zoom=Math.min(2.5,state.zoom*1.1),'-':()=>state.zoom=Math.max(.55,state.zoom/1.1),'0':resetStoryView};if(actions[e.key]){e.preventDefault();actions[e.key]();drawStorySculpture();}};
    state.observer=new ResizeObserver(drawStorySculpture);state.observer.observe(canvas);
  }
  if(state.data!==data){stopStoryPlayback();state.data=data;state.model=buildStorySculpture(data);}
  syncFrameThumbnails(data,state.model);
  drawStorySculpture();
}
function drawStorySculpture(){
  const s=storySculpture,c=s.canvas;if(!c||!c.isConnected||!s.model)return;
  const w=Math.max(320,c.clientWidth),h=Math.max(380,c.clientHeight),ratio=Math.min(2,window.devicePixelRatio||1);
  if(c.width!==Math.round(w*ratio)||c.height!==Math.round(h*ratio)){c.width=Math.round(w*ratio);c.height=Math.round(h*ratio);}
  const ctx=s.ctx;ctx.setTransform(ratio,0,0,ratio,0,0);ctx.clearRect(0,0,w,h);
  const bg=ctx.createLinearGradient(0,0,w,h);bg.addColorStop(0,'#222222');bg.addColorStop(1,'#131313');ctx.fillStyle=bg;ctx.fillRect(0,0,w,h);
  const backgroundMargin=document.querySelector('#line-backgrounds')?.checked ? .82 : 1;
  const scale=Math.min(w/32,h/28)*s.zoom*backgroundMargin,cy=Math.cos(s.yaw),sy=Math.sin(s.yaw),cp=Math.cos(s.pitch),sp=Math.sin(s.pitch);
  const project=p=>{const x=p.x*cy-p.y*sy,y=p.x*sy+p.y*cy,z=p.z-4.8;return {x:w*.53+x*scale,y:h*.52+(-y*sp-z*cp)*scale,depth:-y*cp+z*sp};};
  drawFrameThumbnails(ctx,project,w,h,Number(document.querySelector('#line-time').value),'background');
  const items=[],line=(a,b,color,width=1,alpha=1,dash=false)=>{const p=project(a),q=project(b);items.push({depth:(p.depth+q.depth)/2,draw:()=>{ctx.globalAlpha=alpha;ctx.strokeStyle=color;ctx.lineWidth=width;ctx.lineCap='round';ctx.setLineDash(dash?[4,5]:[]);ctx.beginPath();ctx.moveTo(p.x,p.y);ctx.lineTo(q.x,q.y);ctx.stroke();ctx.setLineDash([]);}});};
  const polygon=(points,color,alpha=1)=>{const ps=points.map(project);items.push({depth:ps.reduce((n,p)=>n+p.depth,0)/ps.length,draw:()=>{ctx.globalAlpha=alpha;ctx.fillStyle=color;ctx.beginPath();ps.forEach((p,i)=>i?ctx.lineTo(p.x,p.y):ctx.moveTo(p.x,p.y));ctx.closePath();ctx.fill();}});};
  polygon([{x:-10.5,y:-9,z:-.3},{x:10.5,y:-9,z:-.3},{x:10.5,y:9,z:-.3},{x:-10.5,y:9,z:-.3}],'#d6d6d6');items.at(-1).depth=-1e9;
  for(const b of s.model.boxes){
    const [x,y,bw,bh]=b.layout,corners=[[x-bw/2,y-bh/2],[x+bw/2,y-bh/2],[x+bw/2,y+bh/2],[x-bw/2,y+bh/2]];
    polygon(corners.map(([x,y])=>({x,y,z:.02})),b.color,.4);items.at(-1).depth=-1e8;
    if(b.location==='lodge'){for(const [a,c] of storyCabinWire(b.layout))line(a,c,b.color,1.15,.85);continue;}
    if(b.location==='stable'){for(const [a,c] of storyStableWire(b.layout))line(a,c,b.color,1.1,.85);continue;}
    if(b.location==='coach'){for(const [a,c] of storyCoachWire(b.layout))line(a,c,b.color,.95,.85);continue;}
    for(let i=0;i<4;i++){
      const [x,y]=corners[i],[nx,ny]=corners[(i+1)%4],height=storyBoxHeight[b.location]??3.3;line({x,y,z:0},{x,y,z:height},b.color,1,.5);
      for(const z of [0,height])line({x,y,z},{x:nx,y:ny,z},b.color,1,.8);
    }
  }
  const cutoff=Number(document.querySelector('#line-time').value),coloured=document.querySelector('#line-colour').checked;
  for(const role of s.model.lines){
    const points=role.points;let tip=null;
    for(let i=0;i<points.length-1;i++){
      const a=points[i];if(a.t>cutoff)break;let b=points[i+1];
      if(b.t>cutoff){const u=(cutoff-a.t)/Math.max(.00001,b.t-a.t);b={x:a.x+(b.x-a.x)*u,y:a.y+(b.y-a.y)*u,z:a.z+(b.z-a.z)*u};}
      line(a,b,coloured?role.color:'#e5e5e5',Math.max(1.2,2.2*s.zoom),points[i+1].gap?.43:.98,points[i+1].unknown);tip=b;
    }
    if(tip&&!document.querySelector('#line-frames').checked){const p=project(tip);items.push({depth:p.depth+.01,draw:()=>{ctx.globalAlpha=1;ctx.fillStyle=coloured?role.color:'#fff';ctx.shadowBlur=10;ctx.shadowColor=ctx.fillStyle;ctx.beginPath();ctx.arc(p.x,p.y,3.5,0,Math.PI*2);ctx.fill();ctx.shadowBlur=0;}});}
  }
  items.sort((a,b)=>a.depth-b.depth);for(const item of items)item.draw();ctx.globalAlpha=1;ctx.setLineDash([]);
  drawFrameThumbnails(ctx,project,w,h,cutoff);
  // Labels are drawn after geometry so the place names stay readable from every angle.
  const stamp=t=>Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0');
  for(const origin of s.model.origins){
    const p=project(origin);ctx.fillStyle=coloured?origin.color:'#434343';ctx.beginPath();ctx.arc(p.x,p.y,3,0,Math.PI*2);ctx.fill();
    ctx.save();ctx.translate(p.x+3,p.y+10);ctx.rotate(-.55);ctx.font='9px Arial';ctx.fillStyle=origin.place==='snow'?'#313131':'#f4f4f4';ctx.textAlign='right';ctx.font='10px Arial';if(origin.place!=='snow'){ctx.strokeStyle='#212121';ctx.lineWidth=2.5;ctx.strokeText(origin.rank+' '+origin.id,0,0);}ctx.fillText(origin.rank+' '+origin.id,0,0);ctx.font='8px Arial';if(origin.place!=='snow')ctx.strokeText(stamp(origin.filmTime),0,10);ctx.fillText(stamp(origin.filmTime),0,10);ctx.restore();
  }
  for(const b of s.model.boxes){const [x,y,bw,bh]=b.layout,p=project({x,y:y-bh/2,z:-.5});ctx.font='11px Arial';ctx.textAlign='center';const tw=ctx.measureText(b.name).width;ctx.fillStyle='#101a23e8';ctx.fillRect(p.x-tw/2-7,p.y-12,tw+14,19);ctx.fillStyle='#e8e8e8';ctx.fillText(b.name,p.x,p.y+1);}
  ctx.textAlign='left';ctx.fillStyle='#e9e9e9';ctx.font='600 17px Arial';ctx.fillText('THE HATEFUL EIGHT',22,30);ctx.fillStyle='#aaaaaa';ctx.font='10px Arial';ctx.fillText(s.data.timeline_order==='story'?'STORY CHRONOLOGY / FLASHBACK FIRST':'FILM PLAYBACK ORDER',22,49);
  ctx.fillStyle='#b6b6b6';ctx.fillText('Snow = ground · Indoor height = selected timeline',22,h-19);
  ctx.fillStyle='#8d8d8d';ctx.textAlign='right';ctx.fillText('Origins = first indexed film appearance',w-22,h-19);ctx.textAlign='left';
  c.title=s.model.origins.map(o=>o.rank+'. '+o.name+' · '+o.place+' · '+stamp(o.filmTime)).join('\n');c.dataset.originLocations=JSON.stringify(s.model.origins.map(o=>({role:o.id,place:o.place})));c.dataset.coachShape='stagecoach-with-spoked-wheels';c.dataset.cabinShape='central-gable-side-roofs';c.dataset.locations=s.model.boxes.map(b=>b.location).join(',');c.dataset.origins=s.model.origins.map(o=>o.id).join(',');c.dataset.characters=String(s.model.lines.length);c.dataset.order=s.data.timeline_order;c.dataset.rotation=s.yaw.toFixed(3);c.dataset.cutoff=String(cutoff);
}
