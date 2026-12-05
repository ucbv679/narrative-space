'use strict';

const byId = id => document.getElementById(id);
const image = byId('axon-image');
const live = byId('live-stage');
const canvas = byId('scene');
const info = byId('view-status');
const markers = byId('markers');
const list = byId('event-list');
const turnButtons = new Map();
const frameCallouts = new Map();
const baseView = {yaw:-.95, pitch:.58, zoom:1, center:[0,0,.8], halfWidth:23, halfHeight:14};
const defaultView = {...baseView};
const state = {...defaultView, selected:null, pending:false};
let study, renderer, meshRequest;
let pathRoles = [];
let requestedView = 0;
let requestedStudy = 0;

function announce(message) {
  info.hidden = !message;
  info.textContent = message;
}

async function asset(file) {
  const response = await fetch((canvas.dataset.assets || '/narrative-space/') + file);
  if (!response.ok) throw new Error('Missing study asset');
  return response;
}

const filmTime = seconds => [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
  .map(value => String(value).padStart(2,'0')).join(':');

function mountEventMedia() {
  const evidence = byId('event-evidence');
  const existingAudio = byId('sound-audio');
  const audio = existingAudio || document.createElement('audio');
  let player;
  if (!existingAudio) {
    player = document.createElement('section');
    player.className = 'project-soundtrack';
    player.hidden = true;
    const title = document.createElement('h2');
    title.textContent = 'Original soundtrack';
    audio.controls = true;
    audio.preload = 'none';
    audio.setAttribute('aria-label', 'Original soundtrack');
    player.append(title, audio);
    evidence.closest('section').after(player);
  }

  const actions = document.createElement('div');
  actions.className = 'event-media-actions';
  const play = document.createElement('button');
  play.type = 'button';
  play.textContent = 'Play from event';
  const playbackStatus = document.createElement('span');
  playbackStatus.className = 'event-media-status';
  playbackStatus.setAttribute('role', 'status');
  actions.append(play, playbackStatus);

  const script = document.createElement('details');
  script.className = 'event-script';
  const summary = document.createElement('summary');
  summary.textContent = 'Read screenplay';
  const content = document.createElement('div');
  content.className = 'event-script-content';
  script.append(summary, content);
  evidence.append(actions, script);

  let film, event, pendingScript, lastRequested;
  const screenplayCache = new Map();
  function renderPassages(data) {
    content.replaceChildren();
    if (data.note || !data.passages.length) {
      const note = document.createElement('p');
      note.textContent = data.note || 'No screenplay passage has been matched to this event.';
      content.append(note);
    }
    const source = document.createElement('a');
    source.target = '_blank';
    source.rel = 'noopener';
    source.textContent = 'Open source screenplay ↗';
    if (data.passages.length) {
      const control = document.createElement('label');
      control.textContent = 'Passage ';
      const selector = document.createElement('select');
      data.passages.forEach((passage, i) => selector.add(new Option(passage.label, i)));
      control.append(selector);
      if (data.passages.length > 1) content.append(control);
      const heading = document.createElement('h4');
      const text = document.createElement('pre');
      text.tabIndex = 0;
      const update = () => {
        const passage = data.passages[Number(selector.value)];
        heading.textContent = passage.label;
        text.textContent = passage.text;
        text.scrollTop = 0;
        source.href = data.source + (passage.page ? '#page=' + passage.page : '');
      };
      selector.addEventListener('change', update);
      update();
      content.append(heading, text);
    } else {
      source.href = data.source;
    }
    content.append(source);
  }

  async function readSelected() {
    if (!script.open || !event || !film) return;
    const key = film + '/' + event.id;
    if (key === lastRequested) return;
    lastRequested = key;
    pendingScript?.abort();
    const cached = screenplayCache.get(key);
    if (cached) return renderPassages(cached);
    const request = new AbortController();
    pendingScript = request;
    content.textContent = 'Loading screenplay…';
    try {
      const result = await fetch('/narrative-space/event-script/' + key, {signal:request.signal});
      if (!result.ok) throw new Error('Screenplay link unavailable');
      const data = await result.json();
      if (request.signal.aborted) return;
      screenplayCache.set(key, data);
      renderPassages(data);
    } catch (error) {
      if (request.signal.aborted) return;
      lastRequested = null;
      const retry = document.createElement('button');
      retry.type = 'button';
      retry.textContent = 'Retry screenplay';
      retry.onclick = readSelected;
      content.replaceChildren('Unable to load the screenplay. ', retry);
    }
  }

  script.addEventListener('toggle', readSelected);
  audio.addEventListener('error', () => {
    if (audio.hasAttribute('src')) playbackStatus.textContent = 'Soundtrack unavailable.';
  });
  play.onclick = async () => {
    if (!event) return;
    playbackStatus.textContent = '';
    const sourceAtClick = audio.getAttribute('src');
    try {
      audio.currentTime = event.time;
      await audio.play();
    } catch (error) {
      if (audio.getAttribute('src') === sourceAtClick && error.name !== 'AbortError') {
        playbackStatus.textContent = 'Unable to start playback.';
      }
    }
  };

  return {
    setFilm(slug) {
      if (film === slug) return;
      audio.pause();
      if (player) {
        if (slug) {
          audio.src = slug === 'hateful-eight' ? '/narrative-space/film-audio.wav' :
            '/film-project/' + slug + '/original-audio.wav';
        } else {
          audio.removeAttribute('src');
          audio.load();
        }
        player.hidden = !slug;
      }
      film = slug;
      script.open = false;
      this.select(null);
    },
    select(node) {
      if (event?.id === node?.id && node) return;
      pendingScript?.abort();
      lastRequested = null;
      content.replaceChildren();
      event = node;
      actions.hidden = script.hidden = !node;
      playbackStatus.textContent = '';
      readSelected();
    },
  };
}

const eventMedia = mountEventMedia();

function selectEvent(node) {
  state.selected = node;
  eventMedia.select(node);
  const timeRange = node.end == null ? filmTime(node.time) : filmTime(node.time) + '–' + filmTime(node.end);
  byId('event-meta').textContent = [node.id, timeRange, node.lane || node.kind, node.early ? 'Flashback' : ''].filter(Boolean).join(' / ');
  byId('event-name').textContent = node.title;
  if (byId('event-reason')) byId('event-reason').textContent = node.reason;
  const still = byId('event-frame');
  const source = byId('frame-source');
  const frames = node.frames || (node.frame ? [{id:node.frame,time:node.time}] : []);
  if (byId('node-frames')) {
    byId('node-frames').replaceChildren(...frames.map(frame => {
      const link = document.createElement('a');
      const image = document.createElement('img');
      const time = document.createElement('time');
      const stamp = filmTime(frame.time);
      link.href = '/media/' + frame.id + '/source';
      link.target = '_blank';
      link.rel = 'noopener';
      image.alt = 'Open film frame at ' + stamp;
      image.onerror = () => { image.hidden = true; };
      image.src = '/media/' + frame.id + '/thumb';
      time.textContent = stamp;
      link.append(image,time);
      return link;
    }));
  } else if (still && source) {
    still.alt = 'Film frame at ' + filmTime(node.time);
    still.src = '/media/' + node.frame + '/thumb';
    source.href = '/media/' + node.frame + '/source';
    still.hidden = source.hidden = false;
  }
  for (const button of list.children) button.setAttribute('aria-pressed', String(button.dataset.id === node.id));
  for (const [id, button] of turnButtons) button.setAttribute('aria-pressed', String(id === node.id));
  for (const [id, item] of frameCallouts) item.link.classList.toggle('selected', id === node.id);
  schedule();
}

function renderList() {
  if (!study) return;
  const nodes = study.nodes.slice();
  if (byId('order')?.value === 'story') {
    nodes.sort((a,b) => {
      if (Number.isFinite(a.storyOrder) && Number.isFinite(b.storyOrder)) {
        return a.storyOrder - b.storyOrder || a.time - b.time;
      }
      if (study.deferUnplacedStory) {
        return Number(Number.isFinite(b.storyOrder)) - Number(Number.isFinite(a.storyOrder)) || a.time - b.time;
      }
      return Number(Boolean(b.early)) - Number(Boolean(a.early)) || a.time - b.time;
    });
  }
  list.replaceChildren(...nodes.map(node => {
    const button = document.createElement('button');
    button.className = 'event-link';
    button.dataset.id = node.id;
    button.setAttribute('aria-pressed', String(state.selected?.id === node.id));
    const number = document.createElement('span');
    const time = document.createElement('time');
    const title = document.createElement('span');
    number.textContent = node.id;
    time.textContent = filmTime(node.time);
    title.textContent = node.title;
    button.append(number,time,title);
    button.onclick = () => selectEvent(node);
    return button;
  }));
}

const vertex = `
attribute vec3 position;
attribute vec3 normal;
attribute float tone;
uniform vec3 right, up, center;
uniform mediump vec3 eye;
uniform vec2 span;
uniform float depthRange;
varying vec3 worldNormal;
varying mediump vec3 worldPoint;
varying float shade;
void main(){
  vec3 point = position - center;
  gl_Position = vec4(dot(point,right)/span.x,dot(point,up)/span.y,-dot(point,eye)/depthRange,1.0);
  worldNormal = normal;
  worldPoint = position;
  shade = tone;
}`;

const fragment = `
precision mediump float;
uniform float graphite;
uniform vec4 pathColor;
uniform mediump vec3 eye;
uniform float concrete;
uniform float glass;
varying vec3 worldNormal;
varying mediump vec3 worldPoint;
varying float shade;
float hash3(vec3 p){
  p = fract(p*.3183099 + vec3(.12,.42,.65));
  p += dot(p,p.yzx+19.19);
  return fract(p.x*p.y*p.z);
}
float grain(vec3 p){
  vec3 i = floor(p);
  vec3 f = fract(p);
  f = f*f*(3.-2.*f);
  return mix(mix(mix(hash3(i),hash3(i+vec3(1,0,0)),f.x),
                 mix(hash3(i+vec3(0,1,0)),hash3(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(hash3(i+vec3(0,0,1)),hash3(i+vec3(1,0,1)),f.x),
                 mix(hash3(i+vec3(0,1,1)),hash3(i+vec3(1,1,1)),f.x),f.y),f.z);
}
void main(){
  vec3 n = normalize(worldNormal);
  float key = max(dot(n,normalize(vec3(-.55,-.45,.72))),0.);
  float fill = .25 + .75 * key;
  float light = pow(clamp(shade * fill,0.,1.),.62);
  light = mix(light,pow(light,1.6)*.81,graphite);
  vec3 painted = pathColor.rgb * (.74 + .26 * key);
  if (concrete > .5) {
    float fleck = .7*grain(worldPoint*2.4)+.3*grain(worldPoint*15.);
    float diffuse = abs(dot(n,normalize(vec3(-.55,-.45,.72))));
    float opacity = mix(.48,.25,abs(dot(n,eye)));
    gl_FragColor = vec4(vec3(.49+.18*shade+.17*diffuse + .19*(fleck-.5)),opacity);
  } else {
    gl_FragColor = vec4(mix(vec3(light),painted,pathColor.a),glass > .5 ? .22 : 1.);
  }
}`;

function makeRenderer(buffer) {
  const gl = canvas.getContext('webgl', {antialias:true,alpha:true});
  if (!gl) throw new Error('WebGL is unavailable');
  const program = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader,source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader,gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
    gl.attachShader(program,shader);
    gl.deleteShader(shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  const mesh = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER,mesh);
  gl.bufferData(gl.ARRAY_BUFFER,buffer,gl.STATIC_DRAW);
  for (const [name,size,offset] of [['position',3,0],['normal',3,12],['tone',1,24]]) {
    const location = gl.getAttribLocation(program,name);
    gl.enableVertexAttribArray(location);
    gl.vertexAttribPointer(location,size,gl.FLOAT,false,28,offset);
  }
  gl.enable(gl.DEPTH_TEST);
  const uniforms = Object.fromEntries(['right','up','eye','center','span','depthRange','graphite','pathColor','concrete','glass']
    .map(name => [name,gl.getUniformLocation(program,name)]));
  return {gl, uniforms, program, mesh};
}

function schedule() {
  if (state.pending || live.hidden || !renderer) return;
  state.pending = true;
  requestAnimationFrame(draw);
}

const dot = (a,b) => a.reduce((sum,value,i) => sum + value*b[i],0);
function draw() {
  state.pending = false;
  if (live.hidden || !renderer) return;
  const {gl, uniforms} = renderer;
  const ratio = Math.min(window.devicePixelRatio || 1,2);
  const w = Math.max(1,Math.round(canvas.clientWidth*ratio));
  const h = Math.max(1,Math.round(canvas.clientHeight*ratio));
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }
  gl.viewport(0,0,w,h);
  gl.clearColor(0,0,0,0);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  const c = Math.cos(state.yaw), s = Math.sin(state.yaw);
  const p = Math.sin(state.pitch), q = Math.cos(state.pitch);
  const right = [-s,c,0], up = [-c*p,-s*p,q], eye = [c*q,s*q,p];
  const {center} = state;
  const halfWidth = Math.max(state.halfWidth,state.halfHeight*w/h)/state.zoom;
  const halfHeight = halfWidth*h/w;
  for (const [name,value] of Object.entries({right,up,eye,center})) gl.uniform3fv(uniforms[name],value);
  gl.uniform2f(uniforms.span,halfWidth,halfHeight);
  gl.uniform1f(uniforms.depthRange, state.depthRange ?? 40);
  gl.uniform1f(uniforms.graphite,Number(byId('finish')?.value === 'graphite'));
  const {main, details=0, paths=0, glass=0} = study.counts;
  gl.uniform4f(uniforms.pathColor,0,0,0,0);
  gl.uniform1f(uniforms.concrete,0);
  gl.uniform1f(uniforms.glass,0);
  gl.drawArrays(gl.TRIANGLES,0,main);
  if (byId('details')?.checked || canvas.dataset.showDetails==='true') gl.drawArrays(gl.TRIANGLES,main,details);
  if (byId('paths')?.checked) {
    const offset = main + details;
    if (byId('path-colors').checked && pathRoles.length) {
      for (const { rgb, ranges } of pathRoles) {
        gl.uniform4f(uniforms.pathColor,...rgb,1);
        for (const [start,count] of ranges) gl.drawArrays(gl.TRIANGLES,offset+start,count);
      }
    } else {
      gl.drawArrays(gl.TRIANGLES,offset,paths);
    }
  }
  if (glass) {
    gl.uniform1f(uniforms.glass,1);
    gl.enable(gl.BLEND);
    gl.blendFuncSeparate(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA,gl.ONE,gl.ONE_MINUS_SRC_ALPHA);
    gl.depthMask(false);
    gl.drawArrays(gl.TRIANGLES,main+details+paths,glass);
    gl.depthMask(true);
    gl.disable(gl.BLEND);
    gl.uniform1f(uniforms.glass,0);
  }
  if (byId('sound-facade')?.checked && study.counts.sound_wire) {
    const {sound_wire:wire,sound_concrete:surface} = study.counts;
    const first = main + details + paths;
    gl.uniform4f(uniforms.pathColor,0,0,0,0);
    if (byId('shell-finish').value === 'concrete') {
      gl.uniform1f(uniforms.concrete,1);
      gl.enable(gl.BLEND);
      gl.blendFuncSeparate(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA,gl.ONE,gl.ONE_MINUS_SRC_ALPHA);
      gl.depthMask(false);
      gl.drawArrays(gl.TRIANGLES,first+wire,surface);
      gl.depthMask(true);
      gl.disable(gl.BLEND);
    } else {
      gl.uniform1f(uniforms.graphite,0);
      gl.drawArrays(gl.LINES,first,wire);
    }
  }
  const projected = [];
  for (const node of study.nodes) {
    const marker = turnButtons.get(node.id);
    if (!marker) continue;
    const offset = node.markerOffset || [0,0,2.75];
    const point = node.xyz.map((value,i) => value-center[i]+offset[i]);
    const stackedOffset = state.pitch > 1.5 && node.id === '07' ? 4 : 0;
    const x = 50 + 50 * dot(point,right)/halfWidth + stackedOffset;
    const y = 50 - 50 * dot(point,up)/halfHeight;
    marker.hidden = x<2 || x>98 || y<4 || y>96;
    marker.style.left = x + '%';
    marker.style.top = y + '%';
    if (!marker.hidden) projected.push({id:node.id,x:x*canvas.clientWidth/100,y:y*canvas.clientHeight/100});
  }
  positionCallouts(projected,canvas.clientWidth,canvas.clientHeight);
}

const calloutDirections = [[1,-1],[-1,-1],[1,1],[-1,1],[0,-1],[0,1],[1,0],[-1,0]];

function positionCallouts(points, width, height) {
  const shown = new Set();
  if (byId('show-node-frames')?.checked) {
    const cardWidth = Math.max(54,Math.min(112,Math.round(width*.135)));
    const cardHeight = Math.round(cardWidth*.48);
    const padding = 6;
    const clamp = (value,min,max) => Math.max(min,Math.min(max,value));
    const occupied = points.map(({x,y}) => ({left:x-19,top:y-14,width:38,height:28}));
    const overlaps = (a,b) => a.left < b.left+b.width+padding && a.left+a.width+padding > b.left
      && a.top < b.top+b.height+padding && a.top+a.height+padding > b.top;
    const selected = state.selected?.id;
    const ordered = [...points].sort((a,b) => Number(b.id === selected)-Number(a.id === selected) || a.y-b.y);
    for (const {id,x,y} of ordered) {
      const entry = frameCallouts.get(id);
      if (!entry?.expanded || entry.failed) continue;
      let placement;
      search: for (const gap of [13,22,34,48,64,84]) {
        for (const [dx,dy] of calloutDirections) {
          const left = clamp(x+dx*(cardWidth/2+gap+12)-cardWidth/2,padding,width-cardWidth-padding);
          const top = clamp(y+dy*(cardHeight/2+gap+8)-cardHeight/2,padding,height-cardHeight-padding);
          const rect = {left,top,width:cardWidth,height:cardHeight};
          if (!occupied.some(other => overlaps(rect,other))) {
            placement = rect;
            break search;
          }
        }
      }
      if (!placement) continue;
      occupied.push(placement);
      const {left,top} = placement;
      const dx = clamp(x,left,left+cardWidth)-x;
      const dy = clamp(y,top,top+cardHeight)-y;
      Object.assign(entry.link.style,{left:left+'px',top:top+'px',width:cardWidth+'px',height:cardHeight+'px'});
      Object.assign(entry.leader.style,{left:x+'px',top:y+'px',width:Math.hypot(dx,dy)+'px',
        transform:'rotate('+Math.atan2(dy,dx)+'rad)'});
      if (!entry.image.getAttribute('src')) entry.image.src = entry.thumbnail;
      shown.add(id);
    }
  }
  for (const [id,{link,leader}] of frameCallouts) {
    const visible = shown.has(id);
    link.hidden = leader.hidden = !visible;
    turnButtons.get(id).setAttribute('aria-expanded',String(visible));
  }
}

function addFrameCallout(node) {
  const frame = node.frames?.[0] || {id:node.frame,time:node.time};
  if (!frame.id) return;
  const leader = document.createElement('span');
  const link = document.createElement('a');
  const image = document.createElement('img');
  leader.className = 'frame-leader';
  leader.hidden = link.hidden = true;
  leader.setAttribute('aria-hidden','true');
  link.className = 'floating-frame';
  link.id = 'film-frame-' + node.id;
  link.href = '/media/' + frame.id + '/source';
  link.target = '_blank';
  link.rel = 'noopener';
  link.title = node.id + ' · ' + filmTime(frame.time);
  image.alt = node.id + ' · Open film frame at ' + filmTime(frame.time);
  link.append(image);
  link.addEventListener('click',() => selectEvent(node));
  const entry = {link,leader,image,thumbnail:'/media/' + frame.id + '/thumb',failed:false,expanded:false};
  image.addEventListener('error',() => {
    entry.failed = true;
    schedule();
  });
  frameCallouts.set(node.id,entry);
  markers.append(leader,link);
  return entry;
}

function syncPathControls() {
  const colors = byId('path-colors');
  if (!colors) return;
  colors.disabled = !byId('paths').checked || !pathRoles.length;
  byId('path-legend').hidden = live.hidden || colors.disabled || !colors.checked;
}

function setMode(isLive) {
  live.hidden = !isLive;
  image.hidden = isLive;
  byId('live-controls').hidden = !isLive;
  syncPathControls();
  byId('live-mode').setAttribute('aria-pressed',String(isLive));
  byId('plate-mode').setAttribute('aria-pressed',String(!isLive));
  byId('axon-caption').textContent = isLive ? 'Drag to orbit · Scroll to zoom' : 'Whole-film model';
}

async function startLive(view, node) {
  const request = ++requestedView;
  try {
    if (!study) {
      announce('The event index is still loading. Try again in a moment.');
      return;
    }
    if (!renderer) {
      announce('Loading the 3D model…');
      meshRequest ??= asset('mesh.bin').then(response => response.arrayBuffer());
      const data = await meshRequest;
      if (request !== requestedView) return;
      renderer ??= makeRenderer(data);
    }
    if (request !== requestedView) return;
    if (view === 'plan') Object.assign(state,defaultView,{yaw:-Math.PI/2,pitch:Math.PI/2-.001});
    if (view === 'node' && node?.eye) {
      const [x,y,z] = node.eye;
      Object.assign(state,defaultView,{yaw:Math.atan2(y,x),pitch:Math.atan2(z,Math.hypot(x,y)),
        zoom:3.3,center:[node.xyz[0],node.xyz[1],node.xyz[2]+.7]});
    }
    if (view === 'sound') {
      byId('sound-facade').checked = true;
      syncSoundControls();
      Object.assign(state,defaultView,{pitch:.68,zoom:.98,center:[0,0,2.6]});
    }
    setMode(true);
    announce('');
    schedule();
  } catch (error) {
    if (request !== requestedView) return;
    meshRequest = null;
    setMode(false);
    announce('The interactive model could not load. The architectural renders are available.');
  }
}

function orbit(dx,dy) {
  state.yaw += dx;
  state.pitch = Math.max(.12,Math.min(Math.PI/2-.001,state.pitch+dy));
  schedule();
}
function zoom(factor) {
  state.zoom = Math.max(.7,Math.min(3.3,state.zoom*factor));
  schedule();
}

let pointer;
canvas.addEventListener('pointerdown',event => {
  pointer = event.pointerId;
  canvas.setPointerCapture(pointer);
});
canvas.addEventListener('pointermove',event => {
  if (pointer === event.pointerId) orbit(-event.movementX*.008,event.movementY*.008);
});
canvas.addEventListener('lostpointercapture',() => { pointer = undefined; });
canvas.addEventListener('wheel',event => {
  event.preventDefault();
  zoom(Math.exp(-event.deltaY*.0014));
},{passive:false});
canvas.addEventListener('keydown',event => {
  const actions = {
    ArrowLeft:() => orbit(.12,0), ArrowRight:() => orbit(-.12,0),
    ArrowUp:() => orbit(0,.12), ArrowDown:() => orbit(0,-.12),
    '+':() => zoom(1.15), '=':() => zoom(1.15), '-':() => zoom(1/1.15)
  };
  if (actions[event.key]) {
    event.preventDefault();
    actions[event.key]();
  }
});
new ResizeObserver(schedule).observe(live);
byId('live-mode').onclick = () => startLive();
byId('plan-mode')?.addEventListener('click', async () => {
  await startLive('plan');
  document.querySelector('.axon').scrollIntoView({block:'start'});
});
byId('sound-explore')?.addEventListener('click', async () => {
  await startLive('sound');
  document.querySelector('.axon').scrollIntoView({block:'start'});
});
byId('node-focus')?.addEventListener('click', async () => {
  await startLive('node',state.selected);
  document.querySelector('.axon').scrollIntoView({block:'start'});
});
byId('plate-mode').onclick = () => { requestedView++; setMode(false); announce(''); };
byId('zoom-in')?.addEventListener('click',() => zoom(1.2));
byId('zoom-out')?.addEventListener('click',() => zoom(1/1.2));
byId('reset').onclick = () => {
  Object.assign(state,defaultView);
  schedule();
};
byId('order')?.addEventListener('change',renderList);
for (const id of ['finish','details']) byId(id)?.addEventListener('change',schedule);
byId('show-node-frames')?.addEventListener('change',event => {
  if (!event.currentTarget.checked) {
    for (const entry of frameCallouts.values()) entry.expanded = false;
  }
  schedule();
});
byId('sound-facade')?.addEventListener('change', () => {
  syncSoundControls();
  schedule();
});
for (const id of ['paths','path-colors']) byId(id)?.addEventListener('change', () => {
  syncPathControls();
  schedule();
});
byId('event-frame')?.addEventListener('error', event => { event.currentTarget.hidden = true; });

function syncSoundControls() {
  const facade = byId('sound-facade');
  if (!facade) return;
  facade.disabled = !study.counts.sound_wire;
  byId('shell-finish').disabled = facade.disabled || !facade.checked;
}

function setShellFinish(mode) {
  byId('shell-finish').value = mode;
  const wire = mode === 'wire';
  byId('sound-wire-render').setAttribute('aria-pressed',String(wire));
  byId('sound-concrete-render').setAttribute('aria-pressed',String(!wire));
  const preview = byId('sound-preview');
  preview.src = '/narrative-space/' + (wire ? 'sound-facade.webp?v=abstract-v1' : 'sound-concrete.webp');
  preview.alt = wire ? 'Three porous wire surfaces enclosing the narrative model.'
      : 'Translucent concrete shell with visible rooms and ramps underneath.';
  schedule();
}
byId('sound-wire-render')?.addEventListener('click',() => setShellFinish('wire'));
byId('sound-concrete-render')?.addEventListener('click',() => setShellFinish('concrete'));
byId('shell-finish')?.addEventListener('change',event => setShellFinish(event.target.value));

function mountSoundWaveform(data) {
  if (!data?.peaks?.length || !byId('sound-waveform')) return;
  const canvas = byId('sound-waveform');
  const audio = byId('sound-audio');
  const seek = byId('sound-seek');
  const context = canvas.getContext('2d');
  if (!context) return;
  const timeText = value => filmTime(Math.floor(value));
  const span = data.duration;
  const [begin,end] = data.flashback.map(value => value/span);
  byId('wave-end').textContent = timeText(span);
  const [,hour,twoHours] = document.querySelectorAll('.wave-time span');
  hour.style.left = (3600/span*100) + '%';
  twoHours.style.left = (7200/span*100) + '%';
  byId('sound-wave-track').hidden = false;
  let previous = -1;
  function drawWave(force = false) {
    const scale = Math.min(devicePixelRatio || 1,2);
    const width = Math.max(1,Math.round(canvas.clientWidth*scale));
    const height = Math.max(1,Math.round(canvas.clientHeight*scale));
    const progress = Math.floor(width * Math.min(audio.currentTime/span,1));
    if (!force && previous === progress && width === canvas.width && height === canvas.height) return;
    previous = progress;
    if (canvas.width !== width) canvas.width = width;
    if (canvas.height !== height) canvas.height = height;
    const middle = height/2;
    const room = middle*.81;
    context.fillStyle = '#161616';
    context.fillRect(0,0,width,height);
    context.fillStyle = '#363330';
    context.fillRect(begin*width,0,(end-begin)*width,height);
    context.fillStyle = '#494948';
    context.fillRect(0,Math.floor(middle),width,scale);
    for (let i = 0; i < width; i++) {
      const first = Math.floor(i/width*data.peaks.length);
      const stop = Math.max(first+1,Math.floor((i+1)/width*data.peaks.length));
      let upper = 0, lower = 0;
      for (let j = first; j < stop; j++) {
        upper = Math.max(upper,data.peaks[j][0]);
        lower = Math.max(lower,data.peaks[j][1]);
      }
      context.fillStyle = i < progress ? '#f0efeb' : '#a3a19d';
      context.fillRect(i,middle-upper*room/255,1,Math.max(1,(upper+lower)*room/255));
    }
    context.fillStyle = '#fff';
    context.fillRect(Math.min(progress,width-1),0,Math.max(1,scale),height);
  }
  function syncWave() {
    seek.value = String(audio.currentTime);
    seek.setAttribute('aria-valuetext',timeText(audio.currentTime));
    drawWave();
  }
  function ready() {
    if (!Number.isFinite(audio.duration) || audio.duration <= 0) return;
    seek.max = String(audio.duration);
    seek.disabled = false;
    syncWave();
  }
  seek.addEventListener('input', () => { audio.currentTime = Number(seek.value); });
  for (const name of ['timeupdate','seeking','seeked']) audio.addEventListener(name,syncWave);
  audio.addEventListener('loadedmetadata',ready);
  new ResizeObserver(() => drawWave(true)).observe(canvas);
  if (audio.readyState >= 1) ready();
}

function showSoundStudy(info) {
  syncSoundControls();
  if (!info?.duration || !byId('sound-study')) return;
  byId('sound-duration').textContent = filmTime(Math.floor(info.duration));
  byId('sound-study').hidden = false;
}

function clearStudy() {
  requestedView++;
  study = null;
  meshRequest = null;
  if (renderer) {
    renderer.gl.deleteBuffer(renderer.mesh);
    renderer.gl.deleteProgram(renderer.program);
    renderer = null;
  }
  delete defaultView.depthRange;
  Object.assign(defaultView,baseView);
  Object.assign(state,defaultView,{selected:null});
  delete state.depthRange;
  turnButtons.clear();
  frameCallouts.clear();
  markers.replaceChildren();
  list.replaceChildren();
  byId('event-meta').textContent = '';
  byId('event-name').textContent = '';
  byId('node-frames')?.replaceChildren();
  eventMedia.setFilm(null);
  announce('');
  setMode(false);
}

function loadStudy() {
  const request = ++requestedStudy;
  if (canvas.dataset.assets === '') return;
  const slug = (canvas.dataset.assets || '').match(/^\/narrative-space\/([a-z0-9-]+)\/$/)?.[1];
  eventMedia.setFilm(slug || 'hateful-eight');
  asset('study.json').then(response => response.json()).then(data => {
    if (request !== requestedStudy) return;
    study = data;
    Object.assign(defaultView,data.view);
    Object.assign(state,defaultView);
    showSoundStudy(data.sound_info);
    mountSoundWaveform(data.sound_waveform);
    pathRoles = (study.path_roles || []).map(role => ({
      ...role,
      rgb: [1,3,5].map(index => parseInt(role.color.slice(index,index+2),16)/255)
    }));
    byId('path-legend')?.replaceChildren(...pathRoles.map(role => {
      const item = document.createElement('li');
      const swatch = document.createElement('i');
      swatch.style.backgroundColor = role.color;
      item.append(swatch,role.name);
      return item;
    }));
    syncPathControls();
    for (const node of study.nodes.filter(node => node.kind === 'Turning point')) {
      const button = document.createElement('button');
      button.textContent = node.id;
      button.title = node.title;
      button.setAttribute('aria-label', node.id + ' ' + node.title);
      turnButtons.set(node.id,button);
      markers.append(button);
      const callout = addFrameCallout(node);
      if (callout) {
        button.setAttribute('aria-controls',callout.link.id);
        button.setAttribute('aria-expanded','false');
      }
      button.onclick = () => {
        if (callout && byId('show-node-frames')?.checked) callout.expanded = !callout.expanded;
        selectEvent(node);
      };
    }
    renderList();
    selectEvent(study.nodes.find(node => node.id === '01') || study.nodes[0]);
    if (byId('node-focus')) byId('node-focus').disabled = false;
  }).catch(() => {
    if (request === requestedStudy) announce('The event index could not load.');
  });
}

canvas.addEventListener('narrative-study-change',() => {
  clearStudy();
  loadStudy();
});
loadStudy();
