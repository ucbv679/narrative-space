'use strict';
const lineField = {data:null,controller:null,key:null,seed:22,svg:''};

async function updateLineField(parameters) {
  const query=new URLSearchParams(parameters);
  for(const key of ['sort','page','limit'])query.delete(key);
  query.set('include_proposals',document.querySelector('#line-proposals').checked?'1':'0');
  query.set('timeline_order',$('#line-order').value);
  query.set('frame_nodes',($('#line-frames').checked||$('#line-backgrounds').checked)?'1':'0');
  const key=query.toString();
  if(key===lineField.key)return;
  if(typeof stopStoryPlayback==='function')stopStoryPlayback();
  lineField.key=key;lineField.data=null;lineField.svg='';
  lineField.controller?.abort();
  const controller=new AbortController();lineField.controller=controller;
  $('#line-preview').setAttribute('aria-busy','true');
  $('#line-scope').textContent='Updating line field…';
  $('#line-svg').disabled=$('#line-png').disabled=true;
  try {
    const data=await api('/api/line-data?'+key,{signal:controller.signal});
    if(controller!==lineField.controller)return;
    lineField.data=data;const time=$('#line-time');time.min=data.timeline_start_seconds??data.start_seconds??0;time.max=data.timeline_end_seconds??data.end_seconds??0;time.value=time.max;time.disabled=data.start_seconds===null;renderLineField();
  } catch(error) {
    if(error.name==='AbortError')return;
    lineField.key=null;lineField.data=null;lineField.svg='';
    $('#line-preview').innerHTML=`<p class="line-empty">${escapeHTML(error.message)}</p>`;
    $('#line-scope').textContent='Line data unavailable';$('#line-legend').innerHTML='';
  } finally {if(controller===lineField.controller)$('#line-preview').removeAttribute('aria-busy');}
}

// Character counts are deduplicated sampled-frame intersections, not global role totals.
function locationBoxModel(data) {
  return (data.locations||[]).filter(place=>place.location!=='unknown'&&place.id!=='place_unknown'&&place.count>0).map(place=>({
    ...place,
    characters:data.roles.map(role=>({...role,count:(data.location_links||[]).find(link=>link.a===role.id&&link.b===place.id)?.count||0})).filter(role=>role.count>0)
  }));
}

function scatteredLocationBoxes(data,seed) {
  // Fixed identities keep the same place recognisable when character filters change.
  const slots={coach:[700,135,250,210],snow:[765,810,235,210],lodge:[105,385,350,355],
    stable:[925,460,205,200],cellar:[190,850,245,170],titles:[125,125,230,150],unknown:[505,625,205,170]};
  return locationBoxModel(data).map((place,i)=>{
    const [x,y,w,h]=slots[place.location]||[100+i*260,400,220,180];
    const jitter=seed===22?0:12;
    return {...place,x:x+Math.sin(seed+i*2)*jitter,y:y+Math.cos(seed*.7+i)*jitter,w,h};
  });
}

function outsideLocationRoute(start,end,boxes,clearance=18) {
  const obstacles=boxes.map(b=>({x:b.x-clearance,y:b.y-clearance,w:b.w+clearance*2,h:b.h+clearance*2}));
  const inside=(p,b)=>p[0]>b.x+.001&&p[0]<b.x+b.w-.001&&p[1]>b.y+.001&&p[1]<b.y+b.h-.001;
  const blocked=(a,b,r)=>{
    // Open rectangle intersection: tangency along an expanded boundary is allowed.
    let low=0,high=1;
    for(let axis=0;axis<2;axis++){
      const origin=axis?r.y:r.x,extent=axis?r.h:r.w,delta=b[axis]-a[axis];
      if(Math.abs(delta)<1e-9){if(a[axis]<=origin+.001||a[axis]>=origin+extent-.001)return false;}
      else{let u=(origin+.001-a[axis])/delta,v=(origin+extent-.001-a[axis])/delta;if(u>v)[u,v]=[v,u];low=Math.max(low,u);high=Math.min(high,v);if(low>=high)return false;}
    }
    return high>0&&low<1&&low<high;
  };
  const nodes=[start,end,...obstacles.flatMap(b=>[[b.x,b.y],[b.x+b.w,b.y],[b.x+b.w,b.y+b.h],[b.x,b.y+b.h]])]
    .filter((p,i)=>i<2||!obstacles.some(b=>inside(p,b)));
  const distance=nodes.map(()=>Infinity),previous=nodes.map(()=>-1),used=new Set();distance[0]=0;
  for(let step=0;step<nodes.length;step++){
    let current=-1;
    for(let i=0;i<nodes.length;i++)if(!used.has(i)&&(current<0||distance[i]<distance[current]))current=i;
    if(current<0||!Number.isFinite(distance[current]))break;
    if(current===1)break;used.add(current);
    for(let i=0;i<nodes.length;i++)if(i!==current&&!used.has(i)&&!obstacles.some(b=>blocked(nodes[current],nodes[i],b))){
      const d=distance[current]+Math.hypot(nodes[i][0]-nodes[current][0],nodes[i][1]-nodes[current][1]);
      if(d<distance[i]){distance[i]=d;previous[i]=current;}
    }
  }
  if(!Number.isFinite(distance[1]))throw new Error('Could not route the character around location boxes. Try New layout.');
  const route=[];for(let at=1;at!==-1;at=previous[at])route.unshift(nodes[at]);return route;
}

function roundedLocationRoute(points,boxes=[]) {
  const f=p=>p.map(n=>Number(n).toFixed(2)).join(' ');let d='',cursor=points[0];
  const curveTo=end=>{
    const start=cursor,dx=end[0]-start[0],dy=end[1]-start[1],length=Math.hypot(dx,dy)||1;
    let bend=Math.min(75,length*.22),c1,c2;
    for(let attempt=0;attempt<9;attempt++){
      c1=[start[0]+dx/3-dy/length*bend,start[1]+dy/3+dx/length*bend];
      c2=[start[0]+dx*2/3-dy/length*bend,start[1]+dy*2/3+dx/length*bend];
      let blocked=false;
      for(let j=0;j<=64&&!blocked;j++){
        const t=j/64,u=1-t,p=[u*u*u*start[0]+3*u*u*t*c1[0]+3*u*t*t*c2[0]+t*t*t*end[0],u*u*u*start[1]+3*u*u*t*c1[1]+3*u*t*t*c2[1]+t*t*t*end[1]];
        blocked=boxes.some(b=>p[0]>b.x-4&&p[0]<b.x+b.w+4&&p[1]>b.y-4&&p[1]<b.y+b.h+4);
      }
      if(!blocked)break;bend=attempt<7?bend*.45:0;
    }
    d+=` C${f(c1)} ${f(c2)} ${f(end)}`;cursor=end;
  };
  for(let i=1;i<points.length-1;i++){
    const a=points[i-1],b=points[i],c=points[i+1],ab=Math.hypot(b[0]-a[0],b[1]-a[1]),bc=Math.hypot(c[0]-b[0],c[1]-b[1]);
    const radius=Math.min(22,ab*.3,bc*.3);
    const p=[b[0]+(a[0]-b[0])*radius/ab,b[1]+(a[1]-b[1])*radius/ab],q=[b[0]+(c[0]-b[0])*radius/bc,b[1]+(c[1]-b[1])*radius/bc];
    curveTo(p);d+=` Q${f(b)} ${f(q)}`;cursor=q;
  }
  if(points.length>1)curveTo(points.at(-1));return d;
}

function freeLocationTail(port,normal,boxes,index) {
  for(const distance of [50+index*9,90,130])for(const direction of [normal,[0,-1],[0,1],[-normal[0],-normal[1]]]){
    const p=[Math.max(30,Math.min(1140,port[0]+direction[0]*distance)),Math.max(95,Math.min(1060,port[1]+direction[1]*distance))];
    if(!boxes.some(b=>p[0]>b.x-18&&p[0]<b.x+b.w+18&&p[1]>b.y-18&&p[1]<b.y+b.h+18))return p;
  }
  return port;
}
function locationTime(seconds){if(seconds===null||seconds===undefined)return '';const s=Math.floor(seconds);return Math.floor(s/60)+':'+String(s%60).padStart(2,'0');}
// One SVG path per character; a dash pattern marks only the connectors across hidden episodes.
function hiddenLocationGapPattern(parts){
  if(!parts.some(p=>p.dashed))return '';
  let point=[0,0];const sections=[];
  for(const part of parts){
    const tokens=part.d.match(/[MLCQ]|-?\d+(?:\.\d+)?(?:e[-+]?\d+)?/ig)||[];let at=0,length=0;
    while(at<tokens.length){
      const command=tokens[at++],count={M:2,L:2,C:6,Q:4}[command];
      const values=tokens.slice(at,at+count).map(Number);at+=count;
      const end=values.slice(-2),start=point;
      if(command==='L')length+=Math.hypot(end[0]-start[0],end[1]-start[1]);
      else if(command==='C'||command==='Q'){
        let previous=start;
        for(let step=1;step<=48;step++){
          const t=step/48,u=1-t;
          const next=command==='C'?[u*u*u*start[0]+3*u*u*t*values[0]+3*u*t*t*values[2]+t*t*t*end[0],u*u*u*start[1]+3*u*u*t*values[1]+3*u*t*t*values[3]+t*t*t*end[1]]:[u*u*start[0]+2*u*t*values[0]+t*t*end[0],u*u*start[1]+2*u*t*values[1]+t*t*end[1]];
          length+=Math.hypot(next[0]-previous[0],next[1]-previous[1]);previous=next;
        }
      }
      point=end;
    }
    if(length)sections.push({length,dashed:part.dashed});
  }
  const pattern=[];
  const add=(length,draw)=>{
    if(!length)return;
    if(!pattern.length&&!draw)pattern.push(0);
    if(pattern.length&&((pattern.length-1)%2===0)===draw)pattern[pattern.length-1]+=length;
    else pattern.push(length);
  };
  for(const section of sections){
    if(!section.dashed){add(section.length,true);continue;}
    let remaining=section.length,draw=true;
    while(remaining>.001){const n=Math.min(remaining,draw?7:5);add(n,draw);remaining-=n;draw=!draw;}
  }
  // The final tail is known; allow a few pixels of numerical integration tolerance.
  if(pattern.length%2){pattern[pattern.length-1]+=8;pattern.push(1000000);}
  return pattern.map(n=>n.toFixed(2)).join(' ');
}

function episodeSourceEnd(episode,cutoff) {
  const start=episode.timeline_start_seconds??episode.start_seconds;
  return Math.min(episode.end_seconds,episode.start_seconds+Math.max(0,cutoff-start));
}

function scatteredCharacterRoute(role,index,roles,boxes,seed,timeline=null,cutoff=Infinity,cache=new Map()) {
  const sequence=timeline===null?boxes.filter(b=>b.characters.some(r=>r.id===role.id)).map(b=>({location:b.location,start_seconds:null,end_seconds:null})):timeline.filter(e=>(e.timeline_start_seconds??e.start_seconds)<=cutoff);
  const visited=sequence.map((e,sequenceIndex)=>{const box=boxes.find(b=>b.location===e.location);return box?{...box,episode:e,sequenceIndex}:null;}).filter(Boolean);
  if(!visited.length)return null;
  const f=p=>p.map(n=>Number(n).toFixed(2)).join(' '),clearance=18;
  let path='',last=null,label=null,lastNormal=null;const counts=[],parts=[];
  const append=(d,dashed=false)=>{path+=d;parts.push({d,dashed});};
  const connect=(a,b)=>{const key=JSON.stringify([a,b]);if(!cache.has(key))cache.set(key,outsideLocationRoute(a,b,boxes));return roundedLocationRoute(cache.get(key),boxes);};
  visited.forEach((box,step)=>{
    const slot=(box.characters.findIndex(r=>r.id===role.id)+1)/(box.characters.length+1);
    const bodyTop=box.y+76,bodyHeight=box.h-100,lane=bodyTop+bodyHeight*slot;
    let enter,exit,enterNormal,exitNormal,c1,c2;
    if(box.location==='lodge'){
      const band=Math.min(30,bodyHeight/(box.characters.length+1)*.7);
      enter=[box.x+box.w,lane-band/2];exit=[box.x+box.w,lane+band/2];enterNormal=exitNormal=[1,0];
      const bend=box.x+30+slot*35;c1=[bend,lane-band*1.1];c2=[bend,lane+band*1.1];
    }else if(box.location==='snow'||box.location==='unknown'||box.location==='cellar'){
      enter=[box.x,lane];exit=[box.x+box.w*(.25+.5*slot),box.y+box.h];enterNormal=[-1,0];exitNormal=[0,1];
      c1=[box.x+box.w*.75,lane];c2=[exit[0],box.y+box.h-30];
    }else{
      enter=[box.x+box.w,lane];exit=[box.x,lane+Math.sin(seed+index)*12];enterNormal=[1,0];exitNormal=[-1,0];
      c1=[box.x+box.w*.72,lane-24];c2=[box.x+box.w*.28,lane+24];
    }
    const before=enter.map((v,i)=>v+enterNormal[i]*clearance),after=exit.map((v,i)=>v+exitNormal[i]*clearance);
    if(!last){
      const tail=freeLocationTail(before,enterNormal,boxes,index);
      label={point:[tail[0]+8,tail[1]-8],anchor:'start'};append(`M${f(tail)}`);
      append(connect(tail,before));
    }else{
      const previous=visited[step-1];
      const gap=sequence.slice(previous.sequenceIndex+1,box.sequenceIndex).some(e=>!boxes.some(b=>b.location===e.location));
      append(connect(last,before),gap);
    }
    append(` L${f(enter)} C${f(c1)} ${f(c2)} ${f(exit)} L${f(after)}`);last=after;lastNormal=exitNormal;
    counts.push((box.episode.start_seconds===null?'':locationTime(box.episode.start_seconds)+'–'+locationTime(episodeSourceEnd(box.episode,cutoff))+' ')+(box.episode.timeline_label?box.episode.timeline_label+' · ':'')+box.name);
  });
  const tail=freeLocationTail(last,lastNormal,boxes,index);
  append(connect(last,tail));
  return {path,dashPattern:hiddenLocationGapPattern(parts),label,end:tail,firstTime:visited[0].episode.start_seconds,lastTime:episodeSourceEnd(visited.at(-1).episode,cutoff),visited:visited.map(b=>b.location),counts};
}

function continuousLocationSVG(data,coloured,seed,locationsOnly=false) {
  const boxes=scatteredLocationBoxes(data,seed),roles=locationsOnly?[]:data.roles.filter(role=>boxes.some(b=>b.characters.some(r=>r.id===role.id)));
  const routeCache=new Map();
  const width=1200,height=1160,maxCount=Math.max(1,...roles.map(r=>r.count));
  const rectangles=boxes.map(box=>`<g data-location="${escapeHTML(box.location)}"><rect x="${box.x.toFixed(2)}" y="${box.y.toFixed(2)}" width="${box.w}" height="${box.h}" rx="3" fill="#fcfcfc" stroke="${coloured?box.color:'#aaaaaa'}" stroke-width="1.5"/><text x="${box.x+15}" y="${box.y+27}" font-size="16" font-weight="600" fill="#424242">${escapeHTML(box.name)}</text><text x="${box.x+15}" y="${box.y+48}" font-size="11" fill="#7e7e7e">${box.count} sampled frames</text></g>`).join('');
  const paths=roles.map((role,index)=>{
    const route=scatteredCharacterRoute(role,index,roles,boxes,seed,data.location_timelines?.[role.id]??null,data.timeline_cutoff??Infinity,routeCache);if(!route)return '';
    return `<g data-character="${escapeHTML(role.id)}" data-locations="${escapeHTML(route.visited.join(' '))}"><title>${escapeHTML(role.name+' — '+route.counts.join('; '))}</title><path d="${route.path}" fill="none" stroke="${coloured?role.color:'#262626'}" stroke-width="${(1.3+3.7*role.count/maxCount).toFixed(2)}" stroke-linecap="round" stroke-linejoin="round" ${route.dashPattern?`stroke-dasharray="${route.dashPattern}"`:""} marker-end="url(#location-arrow-${role.id})"/><circle cx="${route.path.split(' ')[0].slice(1)}" cy="${route.path.split(' ')[1]}" r="3" fill="${coloured?role.color:'#262626'}"/><text x="${route.end[0]+7}" y="${route.end[1]+15}" font-size="10" fill="#7e7e7e">${Number.isFinite(route.lastTime)?locationTime(route.lastTime):''}</text><text x="${route.label.point[0].toFixed(2)}" y="${route.label.point[1].toFixed(2)}" fill="#424242" font-size="14" text-anchor="${route.label.anchor}">${escapeHTML(role.name)}${route.firstTime===null?'':' · '+locationTime(route.firstTime)}</text></g>`;
  }).join('');
  return `<svg class="location-box-svg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" role="img" aria-label="Continuous character curves through scattered location boxes" font-family="Arial, sans-serif"><title>Characters through scattered locations</title><desc>Location boxes are scattered across the canvas. Each character has one continuous curve through matching boxes; connecting curves avoid other boxes. Curve traversal follows the selected chronology, including returns. Time labels retain original film timestamps. Unclassified boxes are hidden and dashed connectors bridge unknown time intervals. Box positions and sizes are artistic, not geography.</desc><rect width="${width}" height="${height}" fill="white"/><text x="30" y="32" fill="#2f2f2f" font-size="22">${locationsOnly?'Locations':'Characters through locations'}</text><text x="30" y="56" fill="#7e7e7e" font-size="12">${data.location_scope_frames??data.scope_frames} location frames · ${locationsOnly?'scattered location boxes':'one continuous line per character'} · ${data.include_proposals?'identity proposals included':'observed presence only'}</text>${rectangles}<defs>${roles.map(r=>`<marker id="location-arrow-${r.id}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 Z" fill="${coloured?r.color:'#262626'}"/></marker>`).join('')}</defs>${paths}${!boxes.length?'<text x="30" y="120" fill="#7e7e7e">No location frames in this scope.</text>':''}<text x="30" y="1110" fill="#7e7e7e" font-size="11">${data.timeline_order==='story'&&data.narrative_flashbacks?.length?'Story order: flashback first. Labels show film time.':'Film playback order. Labels show film time.'} Unclassified locations are hidden; unknown gaps are dashed.</text><text x="30" y="1134" fill="#8e8e8e" font-size="11">Boxes are artistically placed; they are not a geographic map. Hover a line for timed visits. Automatic locations can be uncertain.</text></svg>`;
}

function boxedLocationSVG(data,mode,coloured,seed) {
  return continuousLocationSVG(data,coloured,seed,mode==='locations');
}

function renderLineField() {
  const data=lineField.data;if(!data)return;
  const mode=$('#line-view').value;
  $('#line-frame-browser').hidden=mode!=='sculpture'||(!$('#line-frames').checked&&!$('#line-backgrounds').checked);
  $('#line-background-count-label').hidden=mode!=='sculpture'||!$('#line-backgrounds').checked;
  $('#line-frame-density-label').hidden=mode!=='sculpture'||!$('#line-frames').checked;
  $('#line-frame-tooltip').hidden=true;
  $('#line-3d-controls').hidden=mode!=='sculpture';
  $('#line-shuffle').disabled=mode==='sculpture';
  if(mode!=='sculpture')stopStoryPlayback();
  data.timeline_cutoff=Number($('#line-time').value);
  const segment=(data.timeline_segments||[]).find(s=>s.timeline_start<=data.timeline_cutoff&&data.timeline_cutoff<s.timeline_end);
  const filmTime=segment?data.timeline_cutoff-segment.timeline_start+segment.source_start:data.timeline_cutoff;
  $('#line-time-label').textContent=(data.timeline_order==='story'&&data.narrative_flashbacks?.length?'Story '+locationTime(data.timeline_cutoff)+' · film ':'')+locationTime(filmTime);
  $('#line-narrative').textContent=data.narrative_flashbacks?.length?(data.timeline_order==='story'?'Flashback first: ':'Flashback at film time: ')+data.narrative_flashbacks.map(r=>locationTime(r.start_seconds)+'–'+locationTime(r.end_seconds)).join(', ')+' · all frame timestamps remain film time.':'';
  $('#line-time').disabled=mode==='characters'||data.start_seconds===null;
  const chartPlaces=(data.locations||[]).filter(p=>p.location!=='unknown'&&p.id!=='place_unknown');
  const entries=mode==='locations'?chartPlaces:mode==='characters'?data.roles:[...data.roles,...chartPlaces];
  const visible=entries.filter(r=>r.count>0),coloured=$('#line-colour').checked;
  const graphLinks=mode==='both'?(data.location_links||[]):mode==='characters'?data.links:[];
  $('#line-scope').textContent=`${formatCount(data.scope_frames)} scoped frames · ${formatCount(data.location_scope_frames??data.scope_frames)} location frames · ${data.include_proposals?'proposals included':'observed presence only'}`;
  $('#line-legend').innerHTML=entries.map(r=>`<div class="line-legend-item"><i class="role-dot" style="--role-color:${r.color}"></i><div><strong>${escapeHTML(r.name)}</strong><small>${formatCount(r.observed)} ${r.kind==='location'?'manual':'observed'} · ${formatCount(r.proposed_only)} ${r.kind==='location'?'automatic':'proposed-only'}</small></div><span>${formatCount(r.count)} frames</span></div>`).join('');
  if(!visible.length||(mode!=='characters'&&!locationBoxModel(data).length)){
    $('#line-frame-browser').hidden=true;lineField.svg='';$('#line-preview').innerHTML='<p class="line-empty">No classified appearances in this scope.<br>Try a wider time range or different filters.</p>';
    $('#line-svg').disabled=$('#line-png').disabled=true;return;
  }
  if(mode==='sculpture'){
    lineField.svg='';$('#line-svg').disabled=true;$('#line-png').disabled=false;
    renderStorySculpture(data);return;
  }
  if(mode!=='characters'){
    lineField.svg=boxedLocationSVG(data,mode,coloured,lineField.seed);
    $('#line-preview').innerHTML=lineField.svg;
    $('#line-svg').disabled=$('#line-png').disabled=false;return;
  }
  const normaliser=Math.max(data.normalisation_max,...visible.map(r=>r.count),1);
  const layouts={A:[-3.9,-4.1,60],B:[-5.3,0,-3],C:[-4.8,3.7,-48],D:[2.6,-3,28],E:[-6.8,-1.7,20],F:[1.6,5.6,-98],G:[5.9,3.4,-145],H:[6.5,-3.3,155],I:[-1.7,-5.9,90],K:[-6.2,5.1,-28],O:[3.4,-5.5,92],U:[6,-.5,175]};
  const curves=new Map();
  const number=x=>Number(x).toFixed(2);
  for(const role of visible){
    const n=role.count/Math.max(role.kind==='location'?data.location_normalisation_max:normaliser,1),length=3.2+8*n,wobble=.08+.9*n;
    const h=role.id.charCodeAt(0)*13+lineField.seed*17;
    const phase=Math.sin(h*1.38)*.8;
    const placeLayouts={place_stable:[-6,-1,20],place_coach:[-6,-4,45],place_snow:[1,-4,35],place_lodge:[-6,1,-15],place_cellar:[1,1,20],place_titles:[-6,5,-15],place_unknown:[1,5,-10]};
    let [tx,ty,degrees]=(role.kind==='location'?placeLayouts:layouts)[role.id]||[0,0,0];
    if(lineField.seed!==22){tx+=Math.sin(h)*.65;ty+=Math.cos(h)*.65;degrees+=Math.sin(h*.8)*12;}
    if(visible.length===1){tx=-length/2;ty=0;degrees=-5;}
    const base=[];
    for(let i=0;i<=200;i++){
      const t=i/200;
      const y=(.09+.10*n)*Math.sin(t*Math.PI*2+phase)*Math.sin(Math.PI*t)+wobble*.035*Math.sin(t*Math.PI*5.2+phase)*Math.sin(Math.PI*t)**2;
      base.push([t,y]);
    }
    let arc=0;for(let i=1;i<base.length;i++)arc+=Math.hypot(base[i][0]-base[i-1][0],base[i][1]-base[i-1][1]);
    const a=degrees*Math.PI/180;
    const points=base.map(([x,y])=>{x*=length/arc;y*=length/arc;return [500+(visible.length===1?60:34)*(tx+x*Math.cos(a)-y*Math.sin(a)),310-(visible.length===1?60:34)*(ty+x*Math.sin(a)+y*Math.cos(a))];});
    if(role.kind==='location'){
      const places=visible.filter(r=>r.kind==='location'),index=places.findIndex(r=>r.id===role.id);
      for(let i=0;i<points.length;i++){
        const [t,y]=base[i];
        points[i]=mode==='both'?[555+t*(70+100*n),100+index*65+y*110]:[65+(index%2)*460+t*(90+180*n),160+Math.floor(index/2)*135+y*160];
      }
    }else if(mode==='both')for(const p of points)p[0]=25+(p[0]-150)*.50;
    curves.set(role.id,{role,points,width:.85+4.65*n,path:points.map((p,i)=>(i?'L':'M')+p.map(number).join(' ')).join(' ')});
  }
  const maxLink=Math.max(...graphLinks.map(l=>l.count),1);
  const links=graphLinks.filter(l=>curves.has(l.a)&&curves.has(l.b)).map(link=>{
    const p=curves.get(link.a).points[105],q=curves.get(link.b).points[90];
    const dx=q[0]-p[0],dy=q[1]-p[1],distance=Math.hypot(dx,dy)||1;
    const bx=-dy/distance*28,by=dx/distance*28;
    return `<path d="M${p.map(number).join(' ')} C${number(p[0]+dx*.25+bx)} ${number(p[1]+dy*.25+by)} ${number(p[0]+dx*.75+bx)} ${number(p[1]+dy*.75+by)} ${q.map(number).join(' ')}" stroke="#a6a6a6" stroke-width="${number(.35+1.1*link.count/maxLink)}" fill="none"><title>${escapeHTML(link.a+' + '+link.b)}: ${link.count} shared sampled frames</title></path>`;
  }).join('');
  const paths=[...curves.values()].map(c=>{
    const p=c.points.at(-1),q=c.points.at(-4),dx=p[0]-q[0],dy=p[1]-q[1],length=Math.hypot(dx,dy)||1;
    const x=p[0]+dx/length*14,y=p[1]+dy/length*14;
    const name=c.role.kind==='location'?c.role.name:visible.length<=4?c.role.id+' · '+c.role.name:c.role.id;
    return `<g><title>${escapeHTML(c.role.name)}: ${c.role.count} frames, ${c.role.observed} ${c.role.kind==='location'?'manual':'observed'}, ${c.role.proposed_only} ${c.role.kind==='location'?'automatic':'proposed-only'}</title><path d="${c.path}" fill="none" stroke="${coloured?c.role.color:'#262626'}" stroke-width="${number(c.width)}" stroke-linecap="round" stroke-linejoin="round"/><text x="${number(x)}" y="${number(y)}" text-anchor="${dx<0?'end':'start'}" fill="#424242" font-size="15">${escapeHTML(name)}</text><text x="${number(x)}" y="${number(y+16)}" text-anchor="${dx<0?'end':'start'}" fill="#7e7e7e" font-size="11">${c.role.count} frames</text></g>`;
  }).join('');
  const legend=entries.map((r,i)=>`<text x="${40+(i%3)*320}" y="${555+Math.floor(i/3)*23}" fill="#535353" font-size="11">${escapeHTML((r.kind==='location'?'':r.id+' · ')+r.name)} — ${r.count} frames</text>`).join('');
  const heading=mode==='locations'?'Locations · line field':mode==='characters'?'Characters · line field':'Characters &amp; locations · line field';
  const subtitle=`${data.scope_frames} scoped frames · ${data.location_scope_frames??data.scope_frames} location frames · ${data.include_proposals?'includes identity proposals':'observed presence only'} · layout seed ${lineField.seed}`;
  lineField.svg=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 760" width="1000" height="760" role="img" aria-label="Film location and character line field" font-family="Arial, sans-serif"><title>Film location and character line field</title><desc>Line length, width and curl show relative sampled appearances. Thin links show shared frames. Positions are artistic, not a timeline.</desc><rect width="1000" height="760" fill="white"/><text x="40" y="30" font-size="21" fill="#2f2f2f">${heading}</text><text x="40" y="53" font-size="11" fill="#838383">${escapeHTML(subtitle)}</text>${links}${paths}${legend}<text x="40" y="722" font-size="11" fill="#838383">Length, width and curl: sampled appearances. Thin links: shared sampled frames. Counts are not scene durations.</text><text x="40" y="743" font-size="10" fill="#929292">Artistic layout; not chronology, emotion or physical distance. Locations are automatic predictions; unknown includes unclassified frames.</text></svg>`;
  $('#line-preview').innerHTML=lineField.svg;
  $('#line-svg').disabled=$('#line-png').disabled=false;
}

function downloadLineBlob(blob,extension){
  const url=URL.createObjectURL(blob),a=document.createElement('a');
  a.href=url;a.download='character-line-field.'+extension;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function bindLineField(getParameters){
  bindFrameThumbnails(getParameters);
  $('#line-proposals').onchange=()=>updateLineField(getParameters());
  $('#line-colour').onchange=renderLineField;
  $('#line-view').onchange=renderLineField;
  $('#line-order').onchange=()=>updateLineField(getParameters());
  $('#line-time').oninput=()=>{stopStoryPlayback();requestAnimationFrame(renderLineField);};
  $('#line-play').onclick=toggleStoryPlayback;
  $('#line-reset-3d').onclick=resetStoryView;
  $('#line-shuffle').onclick=()=>{lineField.seed++;renderLineField();};
  $('#line-svg').onclick=()=>{if(lineField.svg)downloadLineBlob(new Blob([lineField.svg],{type:'image/svg+xml;charset=utf-8'}),'svg');};
  $('#line-png').onclick=()=>{
    if($('#line-view').value==='sculpture'){document.querySelector('#story-sculpture-canvas')?.toBlob(blob=>{if(blob)downloadLineBlob(blob,'png');},'image/png');return;}
    if(!lineField.svg)return;
    const url=URL.createObjectURL(new Blob([lineField.svg],{type:'image/svg+xml;charset=utf-8'})),img=new Image();
    img.onload=()=>{try{const canvas=document.createElement('canvas');canvas.width=2000;canvas.height=Math.round(2000*img.naturalHeight/img.naturalWidth);canvas.getContext('2d').drawImage(img,0,0,canvas.width,canvas.height);canvas.toBlob(blob=>{if(blob)downloadLineBlob(blob,'png');else notify('PNG export failed.',true);},'image/png');}catch(error){notify(error.message,true);}finally{URL.revokeObjectURL(url);}};
    img.onerror=()=>{URL.revokeObjectURL(url);notify('Could not render the PNG export.',true);};img.src=url;
  };
}
