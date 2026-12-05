'use strict';

const el = id => document.getElementById(id);
const filmNames = [
  ['hateful-eight','The Hateful Eight'], ['blade-runner-2049','Blade Runner 2049'],
  ['fight-club','Fight Club'], ['pulp-fiction','Pulp Fiction'],
  ['chungking-express','Chungking Express'], ['birdman','Birdman'],
  ['lock-stock','Lock, Stock and Two Smoking Barrels'],
  ['grand-budapest-hotel','The Grand Budapest Hotel'], ['memento','Memento'],
];
const models = filmNames.map(([id,title]) => ({
  id,title, assets:id==='hateful-eight' ? '/narrative-space/' : '/narrative-space/'+id+'/',
  interactive:true,
})).concat({id:'nine-film-assembly',title:'Nine-Film Assembly',assets:'/simple/assembly-',interactive:false});
const fields = {dataset:el('dataset'), location:el('location-filter')};
const characterFilter=el('character-filter');
const characterOptions=el('character-options');
const clearCharacters=el('clear-characters');
const video=el('landing-video');
const playback=el('background-playback');
const reducedMotion=matchMedia('(prefers-reduced-motion: reduce)');
const dialog = el('frame-viewer');
const limit = 24;
const gallery=el('search-results');
const feedEnd=el('frame-feed-end');
const feedStatus=el('feed-status');
const retryFrames=el('retry-frames');
let feed, stats, frames=[], frameIndex=-1;
const feedObserver=new IntersectionObserver(entries=>{
  if (entries.some(entry=>entry.isIntersecting)) loadMore();
},{rootMargin:'550px 0px'});

async function readJson(path, options) {
  const response=await fetch(path,options);
  if (!response.ok) {
    const error=await response.json().catch(()=>({}));
    throw new Error(error.error || 'Unable to load this page.');
  }
  return response.json();
}

function showPanel(id) {
  for (const panel of ['search-panel','architecture-panel','model-panel']) el(panel).hidden=panel!==id;
  const search=id==='search-panel';
  el('nav-search').toggleAttribute('aria-current',search);
  el('nav-architecture').toggleAttribute('aria-current',!search);
  (search ? el('nav-search') : el('nav-architecture')).setAttribute('aria-current','page');
}

function pageFromUrl() {
  const params=new URLSearchParams(location.search);
  return {
    dataset:/^[0-9]+$/.test(params.get('dataset') || '') ? params.get('dataset') : '',
    location:params.get('location') || '',
    role:params.get('roles') || '',
    browse:['dataset','location','roles','page'].some(key=>params.has(key)) || params.get('browse')==='all',
  };
}

function writeSearchUrl(state, method) {
  const params=new URLSearchParams();
  if (state.dataset) params.set('dataset',state.dataset);
  if (state.location) params.set('location',state.location);
  if (state.role) params.set('roles',state.role);
  if (state.browse && !params.size) params.set('browse','all');
  const path='/simple'+(params.size ? '?'+params : '');
  if (path!==location.pathname+location.search) history[method](null,'',path);
}

function placeName(frame) {
  return [...new Set((frame.locations || []).map(place=>
    place.source_name ||
    stats?.locations?.[place.location]?.name ||
    stats?.location_categories?.['place-'+place.category]?.name).filter(name=>name && !/^unclassified$/i.test(name)))].join(' · ');
}

function tile(frame,index) {
  const button=document.createElement('button');
  button.type='button';
  button.className='frame-tile';
  button.addEventListener('click',()=>openFrame(index));
  const image=document.createElement('img');
  image.alt='';
  image.loading=index<4 ? 'eager' : 'lazy';
  image.decoding='async';
  image.src='/media/'+frame.id+'/thumb';
  const media=document.createElement('span');
  media.className='frame-image';
  const stamp=document.createElement('span');
  stamp.className='frame-time';
  stamp.textContent=frame.time_label;
  media.append(image,stamp);
  const title=document.createElement('span');
  title.className='frame-name';
  title.textContent=stats?.datasets.find(dataset=>dataset.id===frame.dataset_id)?.title || frame.title;
  button.append(media,title);
  const location=placeName(frame);
  if (location) {
    const place=document.createElement('span');
    place.className='frame-place';
    place.textContent=location;
    button.append(place);
  }
  return button;
}

function selectedRoles() {
  return Array.from(characterOptions.querySelectorAll('input:checked'),input=>input.value);
}

function syncFilters(locationValue='',roleValue='') {
  const dataset=stats.datasets.find(item=>String(item.id)===fields.dataset.value);
  const locationOptions=Object.entries(stats.location_categories || {}).filter(([key,item])=>
    key!=='unknown' && (dataset ? item.datasets.includes(dataset.id) : item.datasets.length));
  locationOptions.sort((a,b)=>a[1].name.localeCompare(b[1].name));
  fields.location.replaceChildren(new Option('All locations',''),
    ...locationOptions.map(([id,item])=>new Option(item.name,id)));
  if (locationOptions.some(([id])=>id===locationValue)) fields.location.value=locationValue;

  if (characterOptions.dataset.film!==fields.dataset.value) {
    characterOptions.dataset.film=fields.dataset.value;
    characterOptions.replaceChildren();
    const projectOf=item=>item.import_key.startsWith('film:') ? item.import_key.slice(5) : '';
    const roles=Object.entries(stats.roles || {}).filter(([id,role])=>id!=='U' && role.frame_count>0);
    const films=dataset ? [dataset] : stats.datasets.filter(film=>film.import_key!=='uploads');
    for (const film of films) {
      const choices=roles.filter(([,role])=>(role.project || '')===projectOf(film));
      if (!choices.length) continue;
      const group=document.createElement('fieldset');
      const legend=document.createElement('legend');
      legend.textContent=film.title;
      group.append(legend);
      choices.sort((a,b)=>a[1].name.localeCompare(b[1].name));
      for (const [id,role] of choices) {
        const label=document.createElement('label');
        const input=document.createElement('input');
        input.type='checkbox';
        input.value=id;
        input.dataset.name=role.name;
        label.append(input,document.createTextNode(role.name));
        group.append(label);
      }
      characterOptions.append(group);
    }
    if (!characterOptions.childElementCount) {
      characterOptions.textContent='No labeled characters for this film.';
    }
  }
  const requested=new Set(roleValue.split(','));
  const names=[];
  for (const input of characterOptions.querySelectorAll('input')) {
    input.checked=requested.has(input.value);
    if (input.checked) names.push(input.dataset.name);
  }
  el('character-selection').textContent=names.length>1 ? names.length+' characters together' : names[0] || 'All characters';
  clearCharacters.disabled=!names.length;
}

function syncPlayback() {
  const action=video.paused ? 'Play' : 'Pause';
  playback.title=action+' background video';
  playback.setAttribute('aria-label',playback.title);
  playback.firstElementChild.textContent=video.paused ? '▶' : 'Ⅱ';
}

function setLanding(show) {
  document.body.classList.toggle('video-landing',show);
  el('landing-media').hidden=!show;
  el('results-bar').hidden=el('search-results').hidden=show;
  playback.hidden=!show;
  if (show && !reducedMotion.matches) {
    if (!video.getAttribute('src')) video.src=video.dataset.source;
    video.play().catch(syncPlayback);
  } else {
    video.pause();
  }
  syncPlayback();
}

function loadMore() {
  const source=feed;
  if (!source?.hasMore || source.pending) return;
  feedObserver.unobserve(feedEnd);
  retryFrames.hidden=true;
  gallery.setAttribute('aria-busy','true');
  feedStatus.hidden=!frames.length;
  feedStatus.textContent='Loading more frames…';
  const params=new URLSearchParams(source.params);
  params.set('page',source.nextPage);
  source.pending=(async()=>{
    let failed=false;
    try {
      const result=await readJson('/api/frames?'+params,{signal:source.controller.signal});
      if (feed!==source) return;
      const first=frames.length;
      const items=result.items.map(({id,title,dataset_id,time_label,locations})=>({
        id,title,dataset_id,time_label,locations
      }));
      frames.push(...items);
      gallery.append(...items.map((frame,i)=>tile(frame,first+i)));
      el('results-status').textContent=result.total
        ? result.total.toLocaleString()+(result.total===1?' frame':' frames')
        : 'No matching frames. Try a different search or film.';
      source.nextPage=result.page+1;
      source.hasMore=items.length>0 && result.page<result.pages;
      if (dialog.open) el('next-frame').disabled=frameIndex===frames.length-1;
    } catch(error) {
      if (feed!==source) return;
      failed=true;
      if (frames.length) {
        feedStatus.textContent='Unable to load more frames.';
        feedStatus.hidden=false;
      } else {
        el('results-status').textContent=error.message;
      }
      retryFrames.hidden=false;
    } finally {
      if (feed===source) {
        source.pending=null;
        gallery.setAttribute('aria-busy','false');
        if (!failed) {
          feedStatus.hidden=true;
          if (source.hasMore) feedObserver.observe(feedEnd);
        }
      }
    }
  })();
  return source.pending;
}

function search(state,method='pushState') {
  feed?.controller.abort();
  feed=null;
  feedObserver.unobserve(feedEnd);
  frames=[];
  gallery.replaceChildren();
  gallery.setAttribute('aria-busy','false');
  feedStatus.hidden=retryFrames.hidden=true;
  fields.dataset.value=state.dataset;
  if (fields.dataset.selectedIndex<0) fields.dataset.value='';
  syncFilters(state.location,state.role);
  state={...state,dataset:fields.dataset.value,location:fields.location.value,role:selectedRoles().join(',')};
  const landing=!state.browse && !state.dataset && !state.location && !state.role;
  setLanding(landing);
  writeSearchUrl(state,method);
  if (landing) return;
  el('results-status').textContent='Loading film frames…';
  el('clear-search').hidden=false;
  const params=new URLSearchParams({limit,sort:'time_asc'});
  if (state.dataset) params.set('dataset',state.dataset);
  if (state.location) params.set('location',state.location);
  if (state.role) params.set('roles',state.role);
  feed={controller:new AbortController(),params,nextPage:1,hasMore:true,pending:null};
  return loadMore();
}

function openFrame(index) {
  const frame=frames[index];
  if (!frame) return;
  frameIndex=index;
  const preview=el('frame-preview');
  const error=el('frame-error');
  const title=stats?.datasets.find(dataset=>dataset.id===frame.dataset_id)?.title || frame.title;
  el('frame-title').textContent=title;
  el('frame-context').textContent=[frame.time_label,placeName(frame)].filter(Boolean).join(' · ');
  preview.hidden=false;
  error.hidden=true;
  preview.alt=title+' at '+frame.time_label;
  preview.src='/media/'+frame.id+'/source';
  el('open-original').href=preview.src;
  el('previous-frame').disabled=index===0;
  el('next-frame').disabled=index===frames.length-1;
  if (!dialog.open) dialog.showModal();
}

async function initSearch() {
  stats=await readJson('/api/stats');
  for (const film of stats.datasets.filter(dataset=>dataset.frame_count && dataset.import_key!=='uploads')) {
    fields.dataset.add(new Option(film.title,film.id));
  }
  const applyFilters=()=>search({dataset:fields.dataset.value,
    location:fields.location.value,role:selectedRoles().join(','),browse:true});
  for (const field of [fields.dataset,fields.location,characterOptions]) field.addEventListener('change',applyFilters);
  clearCharacters.onclick=()=>{
    characterFilter.querySelector('summary').focus();
    search({dataset:fields.dataset.value,location:fields.location.value,role:'',browse:true});
  };
  document.addEventListener('click',event=>{
    if (!characterFilter.contains(event.target)) characterFilter.open=false;
  });
  characterFilter.addEventListener('keydown',event=>{
    if (event.key==='Escape' && characterFilter.open) {
      characterFilter.open=false;
      characterFilter.querySelector('summary').focus();
    }
  });
  el('clear-search').onclick=()=>search({dataset:'',location:'',role:''});
  video.addEventListener('play',syncPlayback);
  video.addEventListener('pause',syncPlayback);
  playback.onclick=()=>{
    if (!video.getAttribute('src')) video.src=video.dataset.source;
    if (video.paused) video.play().catch(syncPlayback);
    else video.pause();
  };
  reducedMotion.addEventListener('change',event=>{
    if (event.matches) video.pause();
  });
  retryFrames.onclick=()=>loadMore();
  el('previous-frame').onclick=()=>openFrame(frameIndex-1);
  el('next-frame').onclick=()=>openFrame(frameIndex+1);
  el('frame-preview').onerror=()=>{
    el('frame-preview').hidden=true;
    el('frame-error').hidden=false;
  };
  dialog.addEventListener('keydown',event=>{
    if (event.key==='ArrowLeft' || event.key==='ArrowRight') {
      event.preventDefault();
      openFrame(frameIndex+(event.key==='ArrowLeft'?-1:1));
    }
  });
  dialog.addEventListener('click',event=>{
    if (event.target!==dialog) return;
    const bounds=dialog.getBoundingClientRect();
    if (event.clientX<bounds.left || event.clientX>bounds.right ||
        event.clientY<bounds.top || event.clientY>bounds.bottom) dialog.close();
  });
  addEventListener('popstate',()=>search(pageFromUrl(),'replaceState'));
  await search(pageFromUrl(),'replaceState');
}

function initArchitecture() {
  showPanel('architecture-panel');
  const rail=el('film-rail');
  const previous=el('films-previous');
  const next=el('films-next');
  const canvas=el('scene');
  const render=el('plate-mode');
  const plan=el('model-plan');
  const interactive=el('live-mode');
  const live=el('live-stage');
  const axon=el('axon-image');
  const panel=el('model-panel');
  const heading=el('selected-film-title');
  const assemblyMode=el('random-assembly-mode');
  const savedMode=el('saved-assembly-mode');
  const assemblyPanel=el('inline-assembly');
  const savedPanel=el('saved-architecture');
  const assemblyPath='/narrative-space/random-assembly/';
  const assemblySharePath='/simple?view=architecture&model=nine-film-assembly';
  let current, viewerScript, viewerReady=false, assemblyRequest, assemblyUrl;
  const motion=()=>reducedMotion.matches ? 'instant' : 'smooth';
  const covers=new Map();

  function loadAssembly(url) {
    if (!assemblyRequest) {
      const style=document.createElement('link');
      style.id='inline-assembly-style';
      style.rel='stylesheet';
      style.href=assemblyPath+'assembly.css?v=assembly-panel';
      if (!el(style.id)) document.head.append(style);
      assemblyRequest=Promise.all([
        fetch(assemblyPath).then(response=>{
          if (!response.ok) throw new Error('The assembly controls could not load.');
          return response.text();
        }),
        import(assemblyPath+'app.js?v=wide-assembly'),
      ]).then(([markup,{mountAssembly}])=>{
        const documentPart=new DOMParser().parseFromString(markup,'text/html');
        const board=documentPart.querySelector('.assembly-board');
        if (!board) throw new Error('The assembly controls are unavailable.');
        board.querySelector('[data-reset-view]').id='inline-assembly-reset';
        el('inline-assembly-board').replaceChildren(board);
        el('assembly-load-status').hidden=true;
        return mountAssembly(board,{
          initialUrl:url,
          fitViewport:true,
          sharePath:assemblySharePath,
          onGenerated:link=>{
            assemblyUrl=link;
            if (current?.id==='nine-film-assembly') history.replaceState(null,'',link);
          },
        });
      }).catch(error=>{
        assemblyRequest=null;
        el('assembly-load-status').hidden=false;
        el('assembly-load-status').textContent=error.message;
        return null;
      });
    } else {
      assemblyRequest.then(instance=>instance?.restore(url));
    }
  }

  function switchAssemblyMode(showTool) {
    assemblyPanel.hidden=!showTool;
    savedPanel.hidden=showTool;
    assemblyMode.setAttribute('aria-pressed',String(showTool));
    savedMode.setAttribute('aria-pressed',String(!showTool));
    if (showTool) {
      const url=new URL(location.href);
      loadAssembly(url.searchParams.has('seed') ? url : assemblyUrl || url);
    }
  }

  function drawing(isPlan) {
    if (!current) return;
    axon.src=current.assets+(isPlan?'plan.webp':'axon.webp');
    axon.alt=current.title+(isPlan?' architectural plan':' architectural axonometric render');
    el('open-drawing').href=axon.src;
    el('open-drawing').hidden=false;
    el('axon-caption').textContent=isPlan?'Plan':'Axonometric view';
    render.setAttribute('aria-pressed',String(!isPlan));
    plan.setAttribute('aria-pressed',String(isPlan));
  }

  function showModel(id) {
    current=models.find(model=>model.id===id);
    for (const [key,cover] of covers) cover.setAttribute('aria-pressed',String(key===current?.id));
    panel.hidden=!current;
    heading.textContent=current?.title || '';
    canvas.dataset.assets=current?.interactive ? current.assets : '';
    canvas.dataset.showDetails=String(current?.id==='hateful-eight');
    interactive.hidden=!current?.interactive;
    el('model-events').hidden=!current?.interactive;
    if (viewerReady) canvas.dispatchEvent(new Event('narrative-study-change'));
    const combined=current?.id==='nine-film-assembly';
    el('assembly-modes').hidden=!combined;
    if (!current) return;
    drawing(false);
    switchAssemblyMode(combined);
    if (!current.interactive || viewerScript) return;
    viewerScript=document.createElement('script');
    viewerScript.src='/narrative-space/viewer.js?v=inline-architecture';
    viewerScript.onload=()=>{viewerReady=true;};
    viewerScript.onerror=()=>{
      viewerScript.remove();
      viewerScript=null;
      el('view-status').hidden=false;
      el('view-status').textContent='Interactive 3D is unavailable. Render and plan are still available.';
    };
    document.head.append(viewerScript);
  }

  function updateRailControls() {
    previous.disabled=rail.scrollLeft<2;
    next.disabled=rail.scrollLeft+rail.clientWidth>=rail.scrollWidth-2;
  }

  for (const {id,title} of models) {
    const item=document.createElement('li');
    const button=document.createElement('button');
    button.type='button';
    button.className='film-cover';
    button.setAttribute('aria-controls',panel.id);
    const poster=new Image(360,540);
    poster.alt='';
    poster.decoding='async';
    poster.src='/simple/posters/'+id+'.webp';
    const name=document.createElement('span');
    name.textContent=title;
    button.append(poster,name);
    item.append(button);
    rail.append(item);
    covers.set(id,button);
    button.onclick=()=>{
      if (current?.id!==id) {
        const params=new URLSearchParams({view:'architecture',model:id});
        history.pushState(null,'','/simple?'+params);
        showModel(id);
      }
      heading.focus({preventScroll:true});
      panel.scrollIntoView({behavior:motion()});
    };
  }
  previous.onclick=()=>rail.scrollBy({left:-rail.clientWidth*.8,behavior:motion()});
  next.onclick=()=>rail.scrollBy({left:rail.clientWidth*.8,behavior:motion()});
  rail.addEventListener('scroll',updateRailControls,{passive:true});
  new ResizeObserver(updateRailControls).observe(rail);
  el('back-to-posters').onclick=()=>{
    const cover=covers.get(current.id);
    cover.focus({preventScroll:true});
    cover.scrollIntoView({block:'center',inline:'nearest',behavior:motion()});
  };
  assemblyMode.onclick=()=>switchAssemblyMode(true);
  savedMode.onclick=()=>switchAssemblyMode(false);
  render.addEventListener('click',()=>drawing(false));
  plan.onclick=()=>{
    render.click();
    drawing(true);
  };
  interactive.addEventListener('click',()=>{
    if (plan.getAttribute('aria-pressed')==='true') drawing(false);
  });
  new MutationObserver(()=>{
    if (!live.hidden) {
      plan.setAttribute('aria-pressed','false');
      el('open-drawing').hidden=true;
    }
  }).observe(live,{attributes:true,attributeFilter:['hidden']});
  const modelFromUrl=()=>new URLSearchParams(location.search).get('model');
  addEventListener('popstate',()=>showModel(modelFromUrl()));
  showModel(modelFromUrl());
  if (current) {
    const cover=covers.get(current.id);
    rail.scrollLeft=cover.getBoundingClientRect().left-rail.getBoundingClientRect().left;
  }
  updateRailControls();
}

const params=new URLSearchParams(location.search);
if (params.get('view')==='architecture') {
  initArchitecture();
} else {
  showPanel('search-panel');
  setLanding(!pageFromUrl().browse);
  initSearch().catch(error=>{
    el('results-bar').hidden=false;
    el('results-status').textContent=error.message;
    el('search-results').setAttribute('aria-busy','false');
  });
}
