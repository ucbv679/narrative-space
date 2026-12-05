import {buildAssembly} from './layout.js';

export function mountAssembly(root,{initialUrl=location.href, sharePath, onGenerated, fitViewport=false}={}) {
  const element = id => root.querySelector('#'+id);
  const canvas = element('assembly-canvas');
  const countInput = element('module-count');
  const lock = element('lock-core');
  const coreSelect = element('core');
  const inspect = element('inspect-node');
  const status = element('assembly-status');
  const seedInput = element('seed');
  const generate = element('generate');
  const loadSeed = element('load-seed');
  const copyLink = element('copy-link');
  const markerLayer = element('assembly-markers');
  const leader = element('assembly-marker-leader');
  const markerButtons = new Map();
  const startingView = {yaw:-1, pitch:.63, zoom:1};
  const view = {...startingView};
  const quarterTurns = [[1,0],[0,1],[-1,0],[0,-1]];
  let library, renderer, arrangement=[], center=[0,0,0], span=1, lastRun, selected, pending=false, generation=0;

  const vertex = `
  attribute vec3 position,normal;
  attribute float tone;
  uniform vec3 offset, center, right, up, eye;
  uniform vec2 turn, span;
  uniform float depth;
  varying float shading;
  void main(){
    vec3 point = vec3(position.x*turn.x-position.y*turn.y,position.x*turn.y+position.y*turn.x,position.z)
      +offset-center;
    vec3 n = normalize(vec3(normal.x*turn.x-normal.y*turn.y,normal.x*turn.y+normal.y*turn.x,normal.z));
    gl_Position=vec4(dot(point,right)/span.x,dot(point,up)/span.y,-dot(point,eye)/depth,1.0);
    float key=max(dot(n,normalize(vec3(-.51,-.42,.75))),0.0);
    shading=pow(clamp(tone*(.32+.68*key),0.0,1.0),.63);
  }`;
  const fragment = `
  precision mediump float;
  uniform float emphasis;
  varying float shading;
  void main(){
    gl_FragColor=vec4(vec3(clamp(shading+emphasis*(1.0-shading),0.0,1.0)),1.0);
  }`;

  function createRenderer(mesh) {
    const gl = canvas.getContext('webgl',{antialias:true,alpha:true});
    if (!gl) throw Error('This browser could not open the interactive 3D view.');
    const program = gl.createProgram();
    for (const [type,source] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader,source);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
      gl.attachShader(program,shader);
      gl.deleteShader(shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
    gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER,mesh,gl.STATIC_DRAW);
    for (const [name,size,offset] of [['position',3,0],['normal',3,12],['tone',1,24]]) {
      const location=gl.getAttribLocation(program,name);
      gl.enableVertexAttribArray(location);
      gl.vertexAttribPointer(location,size,gl.FLOAT,false,28,offset);
    }
    gl.enable(gl.DEPTH_TEST);
    gl.clearColor(0,0,0,0);
    const uniforms = Object.fromEntries(['offset','center','right','up','eye','turn','span','depth','emphasis']
      .map(name=>[name,gl.getUniformLocation(program,name)]));
    return {gl,uniforms};
  }

  function schedule() {
    if (pending || !renderer) return;
    pending=true;
    requestAnimationFrame(draw);
  }

  function draw() {
    pending=false;
    const {gl,uniforms:u}=renderer;
    const ratio=Math.min(devicePixelRatio || 1,2);
    const width=Math.max(1,Math.round(canvas.clientWidth*ratio));
    const height=Math.max(1,Math.round(canvas.clientHeight*ratio));
    if (canvas.width!==width || canvas.height!==height) {
      canvas.width=width;
      canvas.height=height;
    }
    gl.viewport(0,0,width,height);
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    const c=Math.cos(view.yaw), s=Math.sin(view.yaw), p=Math.sin(view.pitch), q=Math.cos(view.pitch);
    const aspect=width/height;
    const extent=span/view.zoom;
    const right=[-s,c,0], up=[-c*p,-s*p,q];
    const halfWidth=extent*Math.max(aspect,1), halfHeight=extent*Math.max(1/aspect,1);
    gl.uniform3fv(u.center,center);
    gl.uniform3fv(u.right,right);
    gl.uniform3fv(u.up,up);
    gl.uniform3f(u.eye,c*q,s*q,p);
    gl.uniform2f(u.span,halfWidth,halfHeight);
    gl.uniform1f(u.depth,span*2);
    for (const slot of arrangement) {
      gl.uniform3f(u.offset,slot.x,slot.y,slot.z);
      gl.uniform2fv(u.turn,quarterTurns[slot.turn]);
      gl.uniform1f(u.emphasis,slot.module.id===selected ? .26 : slot.contact ? 0 : .10);
      gl.drawArrays(gl.TRIANGLES,slot.module.start,slot.module.count);
    }
    if (!markerLayer.hidden) projectMarkers(right,up,halfWidth,halfHeight);
  }

  function rebuildMarkers() {
    markerButtons.clear();
    markerLayer.dataset.dense=String(arrangement.length>72);
    const buttons=arrangement.map(slot=>{
      const button=document.createElement('button');
      button.type='button';
      button.textContent=slot.module.id;
      button.dataset.module=slot.module.id;
      button.dataset.core=String(!slot.contact);
      button.title=slot.module.film+' · '+slot.module.title;
      button.setAttribute('aria-label',slot.module.id+' '+button.title);
      button.onclick=()=>showEvidence(slot.module.id);
      markerButtons.set(slot.module.id,button);
      return button;
    });
    markerLayer.replaceChildren(leader,...buttons);
  }

  const dot = (a,b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
  const clamp = (value,min,max) => Math.max(min,Math.min(max,value));

  function projectMarkers(right,up,halfWidth,halfHeight) {
    const width=markerLayer.clientWidth, height=markerLayer.clientHeight;
    const first=markerButtons.values().next().value;
    if (!first || !width || !height) return;
    const stepX=parseFloat(getComputedStyle(first).width)+4;
    const stepY=parseFloat(getComputedStyle(first).height)+3;
    const projected=arrangement.map(slot=>{
      const point=[slot.x+slot.apex[0]-center[0],slot.y+slot.apex[1]-center[1],slot.z+slot.apex[2]-center[2]];
      return {id:slot.module.id,x:width*(.5+dot(point,right)/(2*halfWidth)),
        y:height*(.5-dot(point,up)/(2*halfHeight))};
    });
    const chosen=projected.find(point=>point.id===selected);
    const used=[];
    leader.hidden=true;
    // Put the active marker first and fan neighboring labels out as the view turns.
    const points=chosen ? [chosen,...projected.filter(p=>p!==chosen)] : projected;
    for (const {id,x,y} of points) {
      const button=markerButtons.get(id);
      button.hidden=x<0 || x>width || y<0 || y>height;
      if (button.hidden) continue;
      let position;
      for (let ring=0; ring<9 && !position; ring++) {
        for (let dy=-ring; dy<=ring && !position; dy++) {
          for (let dx=-ring; dx<=ring; dx++) {
            if (Math.max(Math.abs(dx),Math.abs(dy))!==ring) continue;
            const px=clamp(x+dx*stepX,stepX/2,width-stepX/2);
            const py=clamp(y-13+dy*stepY,stepY/2,height-stepY/2);
            if (!used.some(([a,b])=>Math.abs(a-px)<stepX-.5 && Math.abs(b-py)<stepY-.5)) {
              position=[px,py];
              break;
            }
          }
        }
      }
      const [px,py]=position || [x,y];
      used.push([px,py]);
      button.style.left=px+'px';
      button.style.top=py+'px';
      if (id===selected) {
        const dx=px-x,dy=py-y;
        leader.hidden=false;
        leader.style.left=x+'px';
        leader.style.top=y+'px';
        leader.style.width=Math.hypot(dx,dy)+'px';
        leader.style.transform='rotate('+Math.atan2(dy,dx)+'rad)';
      }
    }

  }

  function fit() {
    const limits=[Infinity,-Infinity,Infinity,-Infinity,Infinity,-Infinity];
    for (const {bounds} of arrangement) {
      for (let axis=0; axis<6; axis++) {
        limits[axis]=axis%2 ? Math.max(limits[axis],bounds[axis]) : Math.min(limits[axis],bounds[axis]);
      }
    }
    const half=Array.from({length:3},(_,a)=>(limits[a*2+1]-limits[a*2])/2);
    center=half.map((value,a)=>limits[a*2]+value);
    span=Math.max(2,Math.hypot(...half)*1.04);
  }

  function resetView(orientation=startingView) {
    Object.assign(view,startingView,orientation);
    if (fitViewport && arrangement.length && canvas.clientWidth && canvas.clientHeight) {
      const c=Math.cos(view.yaw), s=Math.sin(view.yaw), p=Math.sin(view.pitch), q=Math.cos(view.pitch);
      const aspect=canvas.clientWidth/canvas.clientHeight;
      const right=[-s,c,0], up=[-c*p,-s*p,q];
      let xExtent=0, yExtent=0;
      for (const {bounds} of arrangement) {
        for (const x of bounds.slice(0,2)) {
          for (const y of bounds.slice(2,4)) {
            for (const z of bounds.slice(4,6)) {
              const point=[x-center[0],y-center[1],z-center[2]];
              xExtent=Math.max(xExtent,Math.abs(dot(point,right)));
              yExtent=Math.max(yExtent,Math.abs(dot(point,up)));
            }
          }
        }
      }
      view.zoom=Math.min(1.9,.85*span*Math.min(
        Math.max(aspect,1)/Math.max(1,xExtent),
        Math.max(1/aspect,1)/Math.max(1,yExtent)
      ));
    }
    schedule();
  }

  function showEvidence(id) {
    const module=arrangement.find(slot=>slot.module.id===id)?.module;
    if (!module) return;
    selected=module.id;
    inspect.value=selected;
    for (const [key,button] of markerButtons) button.setAttribute('aria-pressed',String(key===selected));
    const link=element('source-link');
    const image=element('source-frame');
    const stamp=[Math.floor(module.time/3600),Math.floor(module.time/60)%60,module.time%60]
      .map(value=>String(value).padStart(2,'0')).join(':');
    element('event-title').textContent=module.title+' · '+stamp;
    link.hidden=!module.frame;
    if (module.frame) {
      link.href='/media/'+module.frame+'/source';
      image.src='/media/'+module.frame+'/thumb';
      image.alt=module.film+' at '+stamp;
    }
    schedule();
  }

  function putShareParameters(url,options) {
    url.searchParams.set('seed',options.seed);
    url.searchParams.set('count',options.count);
    if (options.coreId) url.searchParams.set('core',options.coreId);
    else url.searchParams.delete('core');
  }

  function shareUrl(options) {
    const url=new URL(sharePath || location.href,location.origin);
    putShareParameters(url,options);
    return url;
  }

  function describe() {
    const core=arrangement[0].module;
    const films=new Set(arrangement.map(item=>item.module.film)).size;
    status.textContent=`${arrangement.length} nodes · ${films} ${films===1?'film':'films'} · Core ${core.id} · ${core.film}`;
  }

  async function run(seed) {
    const revision=++generation;
    const count=Number(countInput.value);
    const coreId=lock.checked ? coreSelect.value : '';
    const options={seed,count,coreId};
    generate.disabled=loadSeed.disabled=copyLink.disabled=countInput.disabled=lock.disabled=coreSelect.disabled=true;
    status.textContent='Assembling nodes…';
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    if (revision!==generation) return;
    try {
      arrangement=buildAssembly(library,options);
      lastRun=options;
      rebuildMarkers();
      seedInput.value=seed;
      coreSelect.value=arrangement[0].module.id;
      inspect.replaceChildren(...arrangement.map(({module},i)=>new Option(
        (i===0 ? 'Core · ' : '')+module.id+' · '+module.film, module.id)));
      inspect.disabled=false;
      fit();
      resetView();
      showEvidence(arrangement[0].module.id);
      describe();
      const url=shareUrl(options);
      if (onGenerated) onGenerated(url);
      else history.replaceState(null,'',url);
    } catch (error) {
      status.textContent=error.message;
    } finally {
      generate.disabled=loadSeed.disabled=countInput.disabled=lock.disabled=false;
      copyLink.disabled=!lastRun;
      coreSelect.disabled=!lock.checked;
    }
  }

  element('assembly-form').addEventListener('submit',event=>{
    event.preventDefault();
    run(crypto.getRandomValues(new Uint32Array(1))[0]);
  });
  loadSeed.onclick=()=>{ if(seedInput.reportValidity()) run(seedInput.valueAsNumber); };
  seedInput.onkeydown=event=>{
    if(event.key==='Enter') { event.preventDefault(); loadSeed.click(); }
  };
  countInput.oninput=()=>{ element('count-value').value=countInput.value; };
  lock.onchange=()=>{ coreSelect.disabled=!lock.checked; };
  inspect.onchange=()=>showEvidence(inspect.value);
  copyLink.onclick=async()=>{
    const url=shareUrl(lastRun);
    try {
      await navigator.clipboard.writeText(url.href);
      status.textContent='Link copied. The seed, node count and core reproduce this assembly.';
    } catch {
      status.textContent='Copy the address from your browser to save this assembly.';
    }
  };

  let pointer;
  canvas.onpointerdown=event=>{
    canvas.setPointerCapture(event.pointerId);
    pointer=[event.clientX,event.clientY];
  };
  canvas.onpointermove=event=>{
    if (!pointer) return;
    view.yaw-=(event.clientX-pointer[0])*.008;
    view.pitch=Math.max(.12,Math.min(1.56,view.pitch+(event.clientY-pointer[1])*.008));
    pointer=[event.clientX,event.clientY];
    schedule();
  };
  canvas.onlostpointercapture=()=>{pointer=undefined;};
  function zoom(factor) { view.zoom=Math.max(.5,Math.min(6,view.zoom*factor)); schedule(); }
  canvas.addEventListener('wheel',event=>{event.preventDefault();zoom(Math.exp(-event.deltaY*.0014));},{passive:false});
  canvas.onkeydown=event=>{
    const steps={ArrowLeft:[.12,0],ArrowRight:[-.12,0],ArrowUp:[0,.12],ArrowDown:[0,-.12]};
    if(steps[event.key]) {
      event.preventDefault();
      const [yaw,pitch]=steps[event.key];
      view.yaw+=yaw;
      view.pitch=Math.max(.12,Math.min(1.56,view.pitch+pitch));
      schedule();
    } else if(['+','=','-'].includes(event.key)) {
      event.preventDefault();
      zoom(event.key==='-' ? 1/1.15 : 1.15);
    }
  };
  function displayNodes(show) {
    markerLayer.hidden=!show;
    element('node-view').setAttribute('aria-pressed',String(show));
    element('model-view').setAttribute('aria-pressed',String(!show));
    schedule();
  }
  element('node-view').onclick=()=>displayNodes(true);
  element('model-view').onclick=()=>displayNodes(false);
  root.querySelector('[data-reset-view]').onclick=()=>resetView();
  element('plan').onclick=()=>resetView({yaw:-Math.PI/2,pitch:Math.PI/2});
  new ResizeObserver(schedule).observe(canvas);

  async function asset(file) {
    const response=await fetch(new URL(file,import.meta.url));
    if (!response.ok) throw Error('The module library could not load.');
    return response;
  }

  async function init() {
    const [metadata,mesh]=await Promise.all([
      asset('modules.json').then(r=>r.json()),asset('modules.bin').then(r=>r.arrayBuffer())
    ]);
    library=metadata;
    if (!library.length || library.some(m=>(m.start+m.count)*28>mesh.byteLength)) throw Error('The module library is incomplete.');
    renderer=createRenderer(mesh);
    for (const film of new Set(library.map(m=>m.film))) {
      const group=document.createElement('optgroup');
      group.label=film;
      group.append(...library.filter(m=>m.film===film).sort((a,b)=>a.id.localeCompare(b.id))
        .map(m=>new Option(m.id+' · '+m.title,m.id)));
      coreSelect.append(group);
    }
    countInput.max=library.length;
    seedInput.disabled=false;
    await restorePreset(initialUrl);
  }

  function restorePreset(value) {
    const params=new URL(value,location.origin).searchParams;
    const count=Number(params.get('count'));
    countInput.value=Number.isInteger(count) && count>=1 && count<=library.length ? count : 24;
    countInput.oninput();
    const requestedCore=params.get('core');
    lock.checked=library.some(m=>m.id===requestedCore);
    if (lock.checked) coreSelect.value=requestedCore;
    const inputSeed=params.get('seed');
    const number=Number(inputSeed);
    const seed=inputSeed!==null && /^\d+$/.test(inputSeed) && number<=4294967295 ? number : 71;
    if (lastRun?.seed===seed && lastRun.count===Number(countInput.value)
        && lastRun.coreId===(lock.checked ? coreSelect.value : '')) {
      coreSelect.disabled=!lock.checked;
      seedInput.value=seed;
      return;
    }
    return run(seed);
  }

  const ready=init().catch(error=>{ status.textContent=error.message; });
  return {restore: value=>ready.then(()=>renderer && restorePreset(value))};
}

const standalone=document.querySelector('[data-standalone-assembly] .assembly-board');
if (standalone) mountAssembly(standalone);
