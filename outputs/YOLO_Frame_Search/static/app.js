'use strict';
const $ = selector => document.querySelector(selector);
const icon = name => `<svg aria-hidden="true"><use href="#i-${name}"/></svg>`;
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const formatCount = n => Number(n || 0).toLocaleString('en-GB');
const state = {token:'', stats:null, model:null, roles:new Set(), page:1, result:null, detail:null, selectedBox:null, showBoxes:true, view:'grid', queryController:null, loading:false, jobSource:null, runningJob:false, editingBox:false, lastDeletedBox:null};
let searchTimer, toastTimer, jobsTimer;

async function api(path, options={}) {
  const headers = {...options.headers};
  if (options.body) { headers['Content-Type']='application/json'; headers['X-App-Token']=state.token; }
  const response = await fetch(path, {...options, headers});
  let data;
  try { data = await response.json(); } catch { throw new Error('The local app returned an unreadable response.'); }
  if (!response.ok) throw new Error(data.error || 'The request failed.');
  return data;
}
function notify(message, error=false) {
  const t=$('#toast');t.textContent=message;t.classList.toggle('error',error);t.hidden=false;
  clearTimeout(toastTimer);toastTimer=setTimeout(()=>t.hidden=true, error?6500:4200);
}
function setError(id, message='') { const el=$(id);el.hidden=!message;el.textContent=message; }
function openDialog(id) {const dialog=$(id);if(!dialog.open)dialog.showModal();}
function closeDialog(id) {$(id).close();}
function debounceSearch() {clearTimeout(searchTimer);searchTimer=setTimeout(()=>{state.page=1;searchFrames();},280);}
function params(includePage=true) {
  const p=new URLSearchParams();
  for(const id of ['dataset','category','location','status','start','end','sort'])if($('#'+id).value)p.set(id,$('#'+id).value);
  if($('#search').value.trim())p.set('q',$('#search').value.trim());
  if(state.roles.size)p.set('roles',[...state.roles].join(','));
  if(Number($('#confidence').value))p.set('confidence',$('#confidence').value);
  if(Number($('#shot_scale').value))p.set('shot_scale',$('#shot_scale').value);
  if(includePage){p.set('page',state.page);p.set('limit',24);}
  return p;
}
function projectKey(datasetId) {
  const dataset = state.stats?.datasets.find(item => String(item.id) === String(datasetId));
  return dataset?.import_key?.match(/^film:([a-z0-9-]+)$/)?.[1] || '';
}
function roleEntries(datasetId) {
  const entries = Object.entries(state.stats.roles);
  if (!datasetId) return entries;
  const project = projectKey(datasetId);
  return entries.filter(([id,role]) => id === 'U' || (role.project || '') === project);
}
function drawRoles() {
  const dataset = $('#dataset').value;
  const entries = roleEntries(dataset);
  const scoped = entries.some(([,role]) => role.project === projectKey(dataset));
  $('#role-filters').innerHTML=entries.filter(([id]) => id !== 'U' || !scoped).map(([id,r])=>`<button class="role-filter ${state.roles.has(id)?'active':''}" data-role="${id}" aria-pressed="${state.roles.has(id)}" style="--role-color:${r.color}"><i class="role-dot"></i>${r.project?'':`<b>${id==='U'?'?':id}</b>`}${escapeHTML(r.name)}</button>`).join('');
}
function drawLocations(place = $('#location').value) {
  const dataset = Number($('#dataset').value);
  const locations = state.stats.location_categories;
  const options = Object.entries(locations).filter(([key, entry]) =>
    key === 'unknown' || (dataset ? entry.datasets.includes(dataset) : entry.datasets.length));
  options.sort(([, a], [, b]) => a.name.localeCompare(b.name));
  const select = $('#location');
  select.replaceChildren(new Option('All locations', ''), ...options.map(([key, entry]) => new Option(entry.name, key)));
  if (options.some(([key]) => key === place)) {
    select.value = place;
  } else {
    const legacy = state.stats.location_aliases?.[place] || place;
    const entry = state.stats.locations[legacy];
    if (entry?.dataset_id && (!dataset || entry.dataset_id === dataset)) {
      select.add(new Option(entry.name + ' (original label)', place, false, true));
    }
  }
}
function locationLabels(places) {
  return [...new Set(places.map(place =>
    state.stats.location_categories['place-' + place?.category]?.name ||
    state.stats.locations[place?.location]?.name || 'Unclassified'))].join(' + ');
}
function applyStats(stats) {
  state.stats=stats;
  for (const [id,key] of [['stat-frames','frames'],['stat-boxes','boxes'],['stat-pending','pending'],['stat-reviewed','reviewed'],['nav-total','frames'],['nav-pending-count','pending'],['nav-reviewed-count','reviewed']])$('#'+id).textContent=formatCount(stats[key]);
  const dataset=$('#dataset').value, category=$('#category').value;
  $('#dataset').innerHTML='<option value="">All collections</option>'+stats.datasets.map(d=>`<option value="${d.id}">${escapeHTML(d.title)}</option>`).join('');
  $('#dataset').value=dataset;
  $('#category').innerHTML='<option value="">All objects</option>'+stats.categories.map(c=>`<option value="${escapeHTML(c)}">${escapeHTML(c[0].toUpperCase()+c.slice(1))}</option>`).join('');
  $('#category').value=category;
  drawLocations();
  drawRoles();
}
async function refreshStats() { applyStats(await api('/api/stats')); }
function setReviewFiltersOpen(open) {
  $('#nav-review-filters').hidden = !open;
  $('#nav-status-toggle').setAttribute('aria-expanded', String(open));
}
function updateNav() {
  const status = $('#status').value;
  for (const [id, active] of [['nav-all', !status], ['nav-pending', status === 'pending'], ['nav-reviewed', status === 'reviewed']]) {
    const button = $('#' + id);
    button.classList.toggle('active', active);
    if (active) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
  }
  const toggle = $('#nav-status-toggle');
  if (status && toggle.dataset.status !== status) setReviewFiltersOpen(true);
  toggle.dataset.status = status;
  $('#clear-filters').hidden=!([...params(false)].some(([k,v])=>k!=='sort'&&v));
  const dataset=state.stats?.datasets.find(d=>String(d.id)===$('#dataset').value);
  $('#collection-note').textContent=dataset?dataset.description:'Time-coded research, ready to explore.';
  const project = projectKey($('#dataset').value);
  $('#nav-fight-review').hidden = project !== 'fight-club';
  const link = $('#film-project-link');
  link.hidden = !project;
  if (project) link.href = '/film-project/' + project;
  for (const id of ['line-field','script-scenes','review-tools']) $('#'+id).hidden = Boolean(project);
  $('#nav-script').href = project ? '/film-project/'+project+'#anchor-title' : '#script-scenes';
  $('#nav-narrative').href = ['blade-runner-2049','fight-club','pulp-fiction','chungking-express','birdman','lock-stock','grand-budapest-hotel','memento'].includes(project) ? '/narrative-space/'+project : '/narrative-space';
  if (state.stats) drawRoles();

}
function boxSVG(frame, boxes, detailed=false) {
  const width=frame.width,height=frame.active_bottom-frame.active_top;
  // Larger regions first, so overlapping small boxes remain reachable.
  const visible=boxes.filter(b=>!b.rejected);
  if(detailed)visible.sort((a,b)=>(b.x2-b.x1)*(b.y2-b.y1)-(a.x2-a.x1)*(a.y2-a.y1));
  const nodes=visible.map(b=>{
    const role=state.stats.roles[b.role]||state.stats.roles.U;
    const dashed=(b.role==='U'||!['manual_reviewed','user_reviewed'].includes(b.status));
    const cls=state.selectedBox===b.id?'selected-box':'';
    const name=detailed?`#${b.id} · ${b.role==='U'?b.class_name:role.name}`:(b.role==='U'?b.class_name:b.role+(b.status==='automatic_role_match'?'?':''));
    const interaction=detailed?`data-image-box="${b.id}" role="button" tabindex="0" aria-label="Edit box ${b.id}: ${escapeHTML(b.role==='U'?b.class_name:role.name)}" aria-pressed="${state.selectedBox===b.id}"`:'';
    return `<g ${interaction} style="--role-color:${role.color}"><rect class="${cls}" x="${b.x1}" y="${b.y1}" width="${Math.max(0,b.x2-b.x1)}" height="${Math.max(0,b.y2-b.y1)}" stroke="${role.color}" ${dashed?'stroke-dasharray="7 5"':''}/><text x="${b.x1+6}" y="${Math.max(frame.active_top+40,b.y1+35)}">${escapeHTML(name)}</text></g>`;
  }).join('');
  return `<svg class="box-layer ${detailed?'interactive-box-layer':''}" viewBox="0 ${frame.active_top} ${width} ${height}" preserveAspectRatio="xMidYMid meet" ${detailed?'role="group" aria-label="Clickable detection boxes"':'aria-hidden="true"'}>${nodes}</svg>`;
}

function renderBoxEditor() {
  const editor=$('#box-quick-editor');if(!editor||!state.detail)return;
  const b=state.detail.boxes.find(b=>b.id===state.selectedBox);
  editor.hidden=!b;
  if(b){
    const role=state.stats.roles[b.role]||state.stats.roles.U;
    editor.innerHTML=`<div class="quick-box-heading"><strong><i class="role-dot" style="--role-color:${role.color}"></i>Box #${b.id} · ${escapeHTML(b.class_name)}</strong><span>${b.rejected?'Deleted · can be restored':'Changes save automatically'}</span></div><div class="quick-box-actions"><label for="quick-box-role">Character</label><select id="quick-box-role" data-box-role="${b.id}" aria-label="Character for selected box ${b.id}" ${b.class_name!=='person'||b.rejected||state.editingBox?'disabled':''}>${roleEntries(state.detail.dataset_id).map(([id,r])=>`<option value="${id}" ${id===b.role?'selected':''}>${id==='U'?'Unassigned':escapeHTML(r.name)}</option>`).join('')}</select><button class="button ${b.rejected?'secondary':'delete-box-button'} small" data-reject-box="${b.id}" data-rejected="${b.rejected?'0':'1'}" ${state.editingBox?'disabled':''}>${b.rejected?'Restore box':'Delete box'}</button></div>`;
  }
  const undo=$('#undo-box-delete');
  if(undo){undo.hidden=!(state.lastDeletedBox?.frame_id===state.detail.id&&state.lastDeletedBox?.run_id===state.detail.selected_run_id);undo.disabled=state.editingBox;}
}

function selectDetailBox(id, scroll=true) {
  if(!state.detail?.boxes.some(b=>b.id===id))return;
  state.selectedBox=id;
  const preview=$('.detail-visual .frame-image');
  if(preview){preview.querySelector('.box-layer')?.remove();preview.insertAdjacentHTML('beforeend',boxSVG(state.detail,state.detail.boxes,true));}
  document.querySelectorAll('.box-row').forEach(row=>row.classList.toggle('selected',Number(row.dataset.box)===id));
  renderBoxEditor();
  if(scroll){
    const row=document.querySelector(`.box-row[data-box="${id}"]`),list=$('.box-list');
    if(row&&list){const r=row.getBoundingClientRect(),l=list.getBoundingClientRect();if(r.top<l.top)list.scrollTop+=r.top-l.top-8;else if(r.bottom>l.bottom)list.scrollTop+=r.bottom-l.bottom+8;}
  }
}
function card(frame) {
  const pill=frame.reviewed?'reviewed':'pending';
  const roles=frame.observed_roles.map(k=>`<span class="tiny-role" style="--role-color:${state.stats.roles[k]?.color||'#aaa'}"><i class="role-dot"></i>${k}</span>`).join('')+(frame.proposed_roles||[]).map(k=>`<span class="tiny-role proposed-role" title="Proposed ${escapeHTML(state.stats.roles[k]?.name)} · needs review" style="--role-color:${state.stats.roles[k]?.color||'#aaa'}"><i class="role-dot"></i>${escapeHTML(state.stats.roles[k]?.project?state.stats.roles[k].name:k)}?</span>`).join('');
  return `<button class="frame-card" data-frame="${frame.id}" aria-label="Open ${escapeHTML(frame.title)} at ${frame.time_label}"><div class="frame-image"><img src="/media/${frame.id}/thumb" loading="lazy" alt="${escapeHTML(frame.title)} — ${frame.time_label}">${boxSVG(frame,frame.boxes)}<span class="frame-time">${frame.time_label}</span><span class="frame-media-tag">${frame.time_seconds===null?'IMAGE':'FILM FRAME'}</span></div><div class="frame-info"><div class="frame-topline"><span class="frame-title">${escapeHTML(frame.title)}</span><span class="review-pill ${pill}"><i class="dot"></i>${frame.reviewed?'Reviewed':'Needs review'}</span></div><div class="frame-meta"><span>${frame.box_count} ${frame.box_count===1?'box':'boxes'}</span><span>${frame.max_confidence===null?'No model score':Math.round(frame.max_confidence*100)+'% max. confidence'}</span><div class="card-role-list">${roles}</div><span title="${frame.location?.source==='screenplay'?'Location matched from screenplay':'Frame location'}">${escapeHTML(locationLabels(frame.locations || [frame.location]))}</span></div></div></button>`;
}
async function searchFrames() {
  const controller=new AbortController();state.queryController?.abort();state.queryController=controller;
  const query=params();updateNav();if (!projectKey($('#dataset').value)) updateLineField(params(false));
  history.replaceState(null,'','/?'+params(false).toString()+location.hash);
  if(!state.result)$('#results').innerHTML=Array.from({length:6},()=>'<div class="skeleton"></div>').join('');
  $('#results').setAttribute('aria-busy','true');
  for(const id of ['prev-page','next-page','page-input','page-jump-button'])$('#'+id).disabled=true;
  try {
    const data=await api('/api/frames?'+query,{signal:controller.signal});
    if(data.total&&data.page>data.pages){state.page=data.pages;return searchFrames();}
    state.result=data;state.page=data.page;setError('#search-error');
    $('#result-count').textContent=formatCount(data.total);
    const selected=state.roles.size?[...state.roles].map(r=>r==='U'?'unassigned regions':state.stats.roles[r].name).join(' + '):'all characters';
    $('#result-description').textContent=`${formatCount(data.total)} matching ${data.total===1?'frame':'frames'} · ${selected}`;
    $('#results').classList.toggle('list-view',state.view==='list');
    $('#results').classList.toggle('no-boxes',!state.showBoxes);
    $('#results').innerHTML=data.items.length?data.items.map(card).join(''):`<div class="empty-state">${icon('search')}<strong>No frames match this search.</strong><p>Try a different character, a wider time range or move Shot scale to the left.</p><button class="button secondary" id="empty-reset">Clear filters</button></div>`;
    $('#pagination').hidden=data.total===0;
    $('#page-info').textContent=`Showing ${data.total?(data.page-1)*data.limit+1:0}–${Math.min(data.page*data.limit,data.total)} of ${formatCount(data.total)} frames`;
    $('#page-input').value=data.page;$('#page-input').setCustomValidity('');
    $('#page-total').textContent=`/ ${data.pages||1}`;
    $('#page-input').disabled=$('#page-jump-button').disabled=data.pages<=1;
    $('#prev-page').disabled=data.page<=1;$('#next-page').disabled=data.page>=data.pages;
  } catch(error) {
    if(error.name==='AbortError')return;
    setError('#search-error',error.message);
    $('#result-description').textContent='Search could not be completed.';
    if(!state.result)$('#results').innerHTML=`<div class="empty-state"><strong>The local library is unavailable.</strong><p>${escapeHTML(error.message)}</p><button class="button secondary" id="retry-load">Try again</button></div>`;
  } finally {if(state.queryController===controller)$('#results').removeAttribute('aria-busy');}
}
function updateShotScale() {
  const value=Number($('#shot_scale').value);
  $('#shot-scale-value').textContent=value ? 'Person area ≥ '+(value/2).toFixed(value%2?1:0)+'%' : 'All shots';
}
function clearFilters() {
  for(const id of ['search','dataset','category','location','status','start','end'])$('#'+id).value='';
  $('#confidence').value=0;$('#confidence-value').textContent='Any';state.roles.clear();state.page=1;
  $('#shot_scale').value=0;updateShotScale();
  drawLocations();drawRoles();searchFrames();
}
function versionText(run) {
  return run.kind==='study_import'?'Imported study · '+(run.reviewed?'review recorded':'proposals'):`${run.model} · ${new Date(run.created_at).toLocaleString('en-GB',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})}`;
}
function detectionStatus(box) {
  if(box.rejected)return 'Excluded from results';
  if(box.status==='manual_reviewed')return 'Reviewed study annotation';
  if(box.status==='user_reviewed')return 'Edited in this workspace';
  if(box.status==='automatic_role_match')return 'Automatic visual match · needs review';
  if(box.role==='U')return 'Identity or detection needs review';
  return 'Proposed character assignment';
}
function boxRow(box) {
  const role=state.stats.roles[box.role]||state.stats.roles.U;
  return `<div class="box-row ${box.rejected?'rejected':''} ${state.selectedBox===box.id?'selected':''}" data-box="${box.id}"><div class="box-row-top"><i class="role-dot" style="--role-color:${role.color}"></i>#${box.id} · ${escapeHTML(box.class_name)}<span class="confidence">${box.confidence===null?(box.method==='fight_club_face_box_v1'?'Face match':'Manual box'):(box.confidence*100).toFixed(1)+'%'}</span></div><div class="box-row-details">${detectionStatus(box)}</div><div class="box-edit"><select data-box-role="${box.id}" aria-label="Character assignment for box ${box.id}" ${box.class_name!=='person'?'disabled':''}>${roleEntries(state.detail.dataset_id).map(([k,r])=>`<option value="${k}" ${k===box.role?'selected':''}>${k==='U'?'Unassigned':escapeHTML(r.project?r.name:k+' · '+r.name)}</option>`).join('')}</select><button class="reject-button" data-reject-box="${box.id}" data-rejected="${box.rejected?'0':'1'}">${box.rejected?'Restore':'Delete'}</button></div>${box.status==='automatic_role_match'&&box.note?`<div class="box-row-details">${escapeHTML(box.note)}</div>`:''}${box.method.includes('manual')?'<div class="box-row-details">Includes a visually placed or reviewed box.</div>':''}</div>`;
}
function renderDetail() {
  const frame=state.detail,run=frame.runs.find(r=>r.id===frame.selected_run_id);
  $('#detail-collection').textContent=frame.dataset_title;
  $('#detail-title').textContent=frame.time_label==='Still image'?frame.title:'Frame at '+frame.time_label;
  const index=state.result?.items.findIndex(r=>r.id===frame.id)??-1;
  $('#detail-prev').disabled=index<=0;$('#detail-next').disabled=index<0||index>=state.result.items.length-1;
  const observed=frame.observed_roles.map(k=>`<span style="--role-color:${state.stats.roles[k]?.color}"><i class="role-dot"></i> ${k} · ${escapeHTML(state.stats.roles[k]?.name)}</span>`).join('');
  $('#detail-content').innerHTML=`<section class="detail-visual"><div class="frame-image">${`<img src="/media/${frame.id}/picture" alt="${escapeHTML(frame.title)} at ${frame.time_label}">`}${boxSVG(frame,frame.boxes,true)}</div><div class="box-interaction-help"><span>Click a box in the image to edit or delete it.</span><button class="text-button" id="undo-box-delete" hidden>Undo last deletion</button></div><div id="box-quick-editor" class="box-quick-editor" aria-live="polite" hidden></div><div class="detail-tools"><span>${frame.width} × ${frame.height} px · original source retained</span><a class="button secondary small" href="/media/${frame.id}/source" target="_blank" rel="noopener">Open original ${icon('arrow')}</a></div><section id="frame-specific-sentence" class="frame-specific-sentence"><h3>Specific script sentence <span>TRIAL</span></h3><div>Loading sentence evidence…</div></section><details id="frame-script-links" class="frame-script-links"><summary>Related script scenes</summary><div>Loading script correspondences…</div></details><div class="evidence-note"><div class="evidence-roles">${observed||'No visually confirmed character presence recorded for this frame.'}</div>Character presence is a separate visual record. It does not certify every box.${frame.observed_uncertain?' Additional identities remain uncertain.':''}</div><fieldset class="frame-location-options"><legend>Locations shown · ${frame.location?.source==='manual'?'manually assigned':'automatic / unclassified'}</legend><div>${Object.entries(state.stats.locations||{}).filter(([key,p])=>key!=='unknown'&&!p.dataset_id).map(([key,p])=>`<label><input type="checkbox" data-frame-place="${key}" ${(frame.locations||[frame.location]).some(p=>p?.location===key)?'checked':''}>${escapeHTML(p.name)}</label>`).join('')}</div><small>Select all places visible in this frame. Leave all unchecked for Unclassified.</small></fieldset><div id="character-location-options" class="character-location-options"></div><div class="note-actions"><button class="button secondary small" id="save-location">Save locations</button></div><label class="field"><span>Searchable frame note</span><textarea id="frame-note" maxlength="4000" placeholder="Add a composition observation, a shot description or a research note…">${escapeHTML(frame.note)}</textarea></label><div class="note-actions"><button class="button secondary small" id="save-note">Save note</button></div><div class="metadata-line">${escapeHTML(frame.filename)}</div></section><aside class="detail-aside"><div class="version-heading"><span>DETECTION VERSION</span><span>${frame.runs.length} saved</span></div><select id="version-select" class="version-select" aria-label="Detection version">${frame.runs.map(r=>`<option value="${r.id}" ${r.id===frame.selected_run_id?'selected':''}>${escapeHTML(versionText(r))}${r.id===frame.active_run_id?' · current':''}</option>`).join('')||'<option>No detection yet</option>'}</select><div class="version-context">${escapeHTML(run?.model||'No saved detection version')}${run?.kind==='study_import'?'<br>Includes imported detections and visual-review corrections.':run?.kind==='fight_club_continuity_v1'?'<br>Identity inferred between two matching frames in the same shot.':run?.kind==='chungking_face_v1'?'<br>Local person boxes and face matches for the four leads.':run?.kind==='fight_club_face_v1'?'<br>Local YOLO boxes and face matches for Jack and Tyler.':'<br>Local YOLO output; character identities start unassigned.'}</div><div class="version-actions">${run?`<button class="button secondary small" id="mark-reviewed">${run.reviewed?'Reopen review':'Mark version reviewed'}</button>`:''}${run&&run.id!==frame.active_run_id?'<button class="button secondary small" id="make-active">Use in search</button>':''}</div><div class="box-list-heading"><span>Detection boxes</span><span>${frame.boxes.filter(b=>!b.rejected).length} active</span></div><div class="box-list">${frame.boxes.length?frame.boxes.map(boxRow).join(''):'<p class="version-context">No boxes in this version. This does not prove that nobody is visible.</p>'}</div><button class="button primary detail-run" id="rerun-frame">${icon('play')}Run YOLO on this frame</button></aside>`;
  renderBoxEditor();
  renderCharacterLocationChoices();
  const project = projectKey(frame.dataset_id);
  if (project) {
    const links = $('#frame-script-links');
    const info = document.createElement('a');
    info.href = '/film-project/'+project+'#anchor-title';
    info.textContent = 'Open screenplay identity clues for this film';
    links.querySelector('div').replaceChildren(info);
    $('#frame-specific-sentence')?.setAttribute('hidden','');
    const locations = $('.frame-location-options');
    const namedPlaces = (frame.locations || []).filter(place => place.location !== 'unknown');
    locations.hidden = !namedPlaces.length;
    if (namedPlaces.length) {
      const heading = document.createElement('legend');
      heading.textContent = namedPlaces.some(place => place.source === 'visual_review')
        ? 'Location · checked against film' : 'Location · matched from screenplay';
      const label = document.createElement('span');
      label.textContent = locationLabels(namedPlaces);
      locations.replaceChildren(heading, label);
      const sources = [...new Set(namedPlaces.map(place => place.source_name).filter(Boolean))];
      if (sources.length) {
        const original = document.createElement('div');
        original.className = 'metadata-line';
        original.textContent = sources.join(' + ');
        locations.append(original);
      }
    }
    $('#save-location').hidden = true;
  } else {
    loadFrameScriptLinks(frame.id);
    loadFrameSentence(frame.id);
  }
}
function renderCharacterLocationChoices(){
  const target=$('#character-location-options'),frame=state.detail;if(!target||!frame)return;
  const places=Array.from(document.querySelectorAll('[data-frame-place]:checked'),el=>el.dataset.framePlace);
  const current=Object.fromEntries(Array.from(target.querySelectorAll('[data-character-place]'),el=>[el.dataset.characterPlace,el.value]));
  const roles=[...new Set([...frame.observed_roles,...(frame.selected_run_id===frame.active_run_id?frame.boxes.filter(b=>!b.rejected).map(b=>b.role):[])])].filter(r=>r!=='U'&&state.stats.roles[r]);
  target.innerHTML=roles.length?`<strong>Character positions in this frame</strong><small>${places.length>1?'Several locations are shown. Place each character individually; unassigned characters stay Unclassified in the line field.':'With one location selected, characters use that location automatically.'} These controls do not change identities.</small><div>${roles.map(role=>{
    let value=Object.hasOwn(current,role)?current[role]:frame.character_locations?.[role]||'';
    if(value!=='unknown'&&!places.includes(value))value='';
    return `<label><span>${escapeHTML(state.stats.roles[role].name)}</span><select data-character-place="${role}" aria-label="Location for ${escapeHTML(state.stats.roles[role].name)}"><option value="">${places.length>1?'Unassigned — confirm a place':'Automatic from frame location'}</option>${[...places,'unknown'].map(key=>`<option value="${key}" ${value===key?'selected':''}>${escapeHTML(state.stats.locations[key]?.name||key)}</option>`).join('')}</select></label>`;
  }).join('')}</div>`:'';
}
async function openFrame(id, run=null) {
  openDialog('#detail-dialog');$('#detail-content').innerHTML='<div class="loading-state">Loading frame and detection history…</div>';
  try {state.detail=await api('/api/frames/'+id+(run?'?run='+run:''));state.selectedBox=null;renderDetail();}
  catch(error){$('#detail-content').innerHTML=`<div class="empty-state"><strong>Could not open this frame.</strong><p>${escapeHTML(error.message)}</p></div>`;}
}
async function reloadDetail(run=state.detail?.selected_run_id) {if(state.detail){const selected=state.selectedBox;await openFrame(state.detail.id,run);if(selected!==null)selectDetailBox(selected,false);}}
async function editBox(id, data) {
  if(state.editingBox)return;
  const frame=state.detail;state.editingBox=true;state.selectedBox=id;renderBoxEditor();
  document.querySelectorAll('.box-edit select,.box-edit button').forEach(el=>el.disabled=true);
  try {
    await api('/api/detections/'+id,{method:'POST',body:JSON.stringify(data)});
    if(data.rejected===true)state.lastDeletedBox={id,frame_id:frame.id,run_id:frame.selected_run_id};
    else if(data.rejected===false&&state.lastDeletedBox?.id===id)state.lastDeletedBox=null;
    if(state.detail?.id===frame.id)await reloadDetail();
    await refreshStats();lineField.key=null;await searchFrames();
    notify(data.rejected===true?'Box deleted. Use Undo last deletion or Restore box to bring it back.':data.rejected===false?'Box restored.':'Character saved. Mark the version reviewed after checking all boxes.');
  }
  catch(error){notify(error.message,true);if(state.detail?.id===frame.id)await reloadDetail();}
  finally {state.editingBox=false;renderBoxEditor();document.querySelectorAll('.box-edit select,.box-edit button').forEach(el=>{if(el.matches('select')){const box=state.detail?.boxes.find(b=>b.id===Number(el.dataset.boxRole));el.disabled=box?.class_name!=='person';}else el.disabled=false;});}
}
async function editFrame(data, message) {
  try {await api('/api/frames/'+state.detail.id,{method:'POST',body:JSON.stringify(data)});await reloadDetail();await refreshStats();await searchFrames();notify(message);}
  catch(error){notify(error.message,true);}
}
function openYolo(frame=null) {
  if(state.runningJob){openDialog('#yolo-dialog');return;}
  state.jobSource=frame;
  $('#yolo-form').reset();$('#job-size').value='1280';$('#job-confidence').value='0.25';
  $('#upload-zone').hidden=Boolean(frame);$('#selected-file').hidden=true;$('#activate-option').hidden=!frame;
  $('#yolo-source').innerHTML=frame?`Create a separate detection version for <strong>${escapeHTML(frame.title)} · ${frame.time_label}</strong>.`:'Add an image to your local library and detect its objects.';
  $('#job-progress').hidden=true;$('#job-progress').classList.remove('running');setError('#job-error');
  $('#job-submit').disabled=!state.model?.model_file_available||!state.model?.runtime_available;
  $('#job-submit').innerHTML=icon('play')+'Run detection';
  if($('#job-submit').disabled)setError('#job-error','The YOLO model or runtime is unavailable. Use the supplied launcher and check the README.');
  openDialog('#yolo-dialog');
}
function readFile(file) {return new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(String(r.result).split(',')[1]);r.onerror=()=>reject(new Error('The selected file could not be read.'));r.readAsDataURL(file);});}
async function runYolo(event) {
  event.preventDefault();setError('#job-error');
  const file=$('#upload-file').files[0];
  if(!state.jobSource&&!file)return setError('#job-error','Choose an image first.');
  if(file&&file.size>20*1024*1024)return setError('#job-error','Choose an image smaller than 20 MB.');
  state.runningJob=true;
  const settings={confidence:Number($('#job-confidence').value),image_size:Number($('#job-size').value),only_person:$('#job-person').checked,crop_active:$('#job-crop').checked,activate:$('#job-activate').checked};
  $('#job-submit').disabled=true;$('#job-submit').innerHTML='Starting…';
  $('#job-progress').hidden=false;$('#job-progress').classList.add('running');$('#job-progress').textContent='Preparing the local job…';
  try {
    const result=state.jobSource?await api('/api/jobs',{method:'POST',body:JSON.stringify({frame_id:state.jobSource.id,settings})}):await api('/api/uploads',{method:'POST',body:JSON.stringify({filename:file.name,image:await readFile(file),settings,run_yolo:true})});
    $('#job-submit').innerHTML='Detection running…';$('#job-dot').hidden=false;
    let job;
    while(true){
      job=await api('/api/jobs/'+result.job_id);
      if(['succeeded','failed'].includes(job.status))break;
      $('#job-progress').textContent=job.status==='queued'?'Queued. Another local job may be running.':'Running YOLO26n on this Mac. The first job also loads the model.';
      await new Promise(r=>setTimeout(r,900));
    }
    $('#job-progress').classList.remove('running');
    if(job.status==='failed')throw new Error(job.error||'The detection job failed.');
    $('#job-progress').innerHTML=`<strong>Detection complete · ${job.detection_count} ${job.detection_count===1?'box':'boxes'}</strong><br>Saved as a new version. Character identities are unassigned.<br><button type="button" class="button secondary small" id="open-job-result">Open result ${icon('arrow')}</button>`;
    $('#open-job-result').onclick=()=>{closeDialog('#yolo-dialog');openFrame(result.frame_id,job.result_run_id);};
    state.runningJob=false;$('#job-submit').innerHTML=icon('refresh')+'Run again';$('#job-submit').disabled=false;
    await refreshStats();await searchFrames();await refreshJobs();notify('YOLO finished. The new detection version is saved.');
  } catch(error){state.runningJob=false;setError('#job-error',error.message);$('#job-progress').classList.remove('running');$('#job-progress').hidden=true;$('#job-submit').disabled=false;$('#job-submit').innerHTML=icon('play')+'Run detection';notify(error.message,true);refreshJobs().catch(()=>{});}
}
async function refreshJobs(show=false) {
  if(show){openDialog('#jobs-dialog');$('#job-list').innerHTML='<div class="loading-state">Loading detection history…</div>';}
  const data=await api('/api/jobs');
  $('#job-dot').hidden=!data.items.some(j=>['queued','running'].includes(j.status));
  if($('#jobs-dialog').open)$('#job-list').innerHTML=data.items.length?data.items.map(j=>`<article class="job-item"><div class="job-item-header"><strong>${escapeHTML(j.title||j.filename)}</strong><span class="job-status ${j.status==='failed'?'failed':''}">${j.status}</span></div><p>${j.model} · ${new Date(j.created_at).toLocaleString('en-GB')}${j.status==='succeeded'?' · '+j.detection_count+' boxes':''}</p>${j.error?'<p>'+escapeHTML(j.error)+'</p>':''}${j.status==='succeeded'?`<button class="button secondary small" data-job-frame="${j.frame_id}" data-job-run="${j.result_run_id}">Open result ${icon('arrow')}</button>`:''}</article>`).join(''):'<div class="empty-state"><strong>No local detection jobs yet.</strong><p>Run YOLO on a frame or add a new image. Imported study annotations are already available in the library.</p><button class="button primary" id="jobs-first-run">Run YOLO</button></div>';
}
function bindEvents() {
  bindScriptScenes();
  bindTrackGroups();
  bindShotReview();
  bindIdentityGroups();
  bindLineField(()=>params(false));
  $('#search').addEventListener('input',debounceSearch);
  $('#dataset').addEventListener('change', () => {state.roles.clear();state.page=1;drawLocations();searchFrames();});
  for(const id of ['category','location','status','sort'])$('#'+id).addEventListener('change',()=>{state.page=1;searchFrames();});
  for(const id of ['start','end'])$('#'+id).addEventListener('input',debounceSearch);
  $('#confidence').addEventListener('input',()=>{$('#confidence-value').textContent=Number($('#confidence').value)?Math.round(Number($('#confidence').value)*100)+'%':'Any';debounceSearch();});
  $('#shot_scale').addEventListener('input',()=>{updateShotScale();debounceSearch();});
  $('#role-filters').onclick=event=>{const button=event.target.closest('[data-role]');if(!button)return;const r=button.dataset.role;state.roles.has(r)?state.roles.delete(r):state.roles.add(r);drawRoles();state.page=1;searchFrames();};
  $('#clear-filters').onclick=clearFilters;
  $('#results').onclick=event=>{const frame=event.target.closest('[data-frame]');if(frame)openFrame(Number(frame.dataset.frame));if(event.target.closest('#empty-reset'))clearFilters();if(event.target.closest('#retry-load'))init();};
  async function goToPage(page) {
    const last=state.result?.pages||1;
    state.page=Math.max(1,Math.min(last,page));
    await searchFrames();
    $('.results-toolbar').scrollIntoView({block:'start',behavior:'smooth'});
  }
  $('#prev-page').onclick=()=>goToPage(state.page-1);
  $('#next-page').onclick=()=>goToPage(state.page+1);
  $('#page-input').oninput=()=>$('#page-input').setCustomValidity('');
  $('#page-jump-form').onsubmit=event=>{
    event.preventDefault();
    const input=$('#page-input'),page=Number(input.value),last=state.result?.pages||1;
    if(!/^[0-9]+$/.test(input.value)||!Number.isSafeInteger(page)||page<1||page>last){
      input.setCustomValidity(`Enter a whole page number from 1 to ${last}.`);input.reportValidity();return;
    }
    input.setCustomValidity('');goToPage(page);
  };
  $('#show-boxes').onchange=()=>{state.showBoxes=$('#show-boxes').checked;$('#results').classList.toggle('no-boxes',!state.showBoxes);};
  for(const view of ['grid','list'])$('#view-'+view).onclick=()=>{state.view=view;$('#results').classList.toggle('list-view',view==='list');for(const v of ['grid','list']){$('#view-'+v).classList.toggle('selected',v===view);$('#view-'+v).setAttribute('aria-pressed',String(v===view));}};
  function statusView(status){$('#status').value=status;state.page=1;searchFrames();}
  $('#nav-all').onclick=()=>{setReviewFiltersOpen(false);statusView('');};$('#nav-pending').onclick=$('#stat-pending-link').onclick=()=>statusView('pending');$('#nav-reviewed').onclick=$('#stat-reviewed-link').onclick=()=>statusView('reviewed');
  $('#nav-status-toggle').onclick=()=>setReviewFiltersOpen($('#nav-review-filters').hidden);
  $('#nav-jobs').onclick=()=>refreshJobs(true).catch(e=>notify(e.message,true));
  $('#run-button').onclick=$('#sidebar-add').onclick=()=>openYolo();
  $('#export-button').onclick=()=>{window.location.assign('/api/export.csv?'+params(false));};
  document.addEventListener('click',event=>{const close=event.target.closest('[data-close]');if(close)closeDialog('#'+close.dataset.close);});
  for(const dialog of document.querySelectorAll('dialog'))dialog.addEventListener('click',event=>{if(event.target===dialog){const r=dialog.getBoundingClientRect();if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)dialog.close();}});
  $('#detail-content').addEventListener('keydown',event=>{const box=event.target.closest('[data-image-box]');if(box&&(event.key==='Enter'||event.key===' ')){event.preventDefault();selectDetailBox(Number(box.dataset.imageBox));}});
  $('#detail-content').addEventListener('change',event=>{
    if(event.target.matches('[data-frame-place]'))renderCharacterLocationChoices();
    if(event.target.id==='version-select')openFrame(state.detail.id,Number(event.target.value));
    if(event.target.matches('[data-box-role]'))editBox(Number(event.target.dataset.boxRole),{role:event.target.value});
  });
  $('#detail-content').addEventListener('click',async event=>{
    const rejected=event.target.closest('[data-reject-box]');if(rejected){editBox(Number(rejected.dataset.rejectBox),{rejected:rejected.dataset.rejected==='1'});return;}
    if(event.target.closest('#save-location')){try{await api('/api/locations/'+state.detail.id,{method:'POST',body:JSON.stringify({locations:Array.from(document.querySelectorAll('[data-frame-place]:checked'),el=>el.dataset.framePlace),character_locations:Object.fromEntries(Array.from(document.querySelectorAll('[data-character-place]'),el=>[el.dataset.characterPlace,el.value]))})});notify('Locations and character positions saved.');await reloadDetail();lineField.key=null;searchFrames();}catch(error){notify(error.message,true);}return;}
    if(event.target.closest('#save-note')){editFrame({note:$('#frame-note').value},'Note saved and added to search.');return;}
    if(event.target.closest('#mark-reviewed')){const run=state.detail.runs.find(r=>r.id===state.detail.selected_run_id);editFrame({run_id:run.id,reviewed:!run.reviewed},run.reviewed?'Version reopened for review.':'Review recorded for this detection version.');return;}
    if(event.target.closest('#make-active')){editFrame({run_id:state.detail.selected_run_id,make_active:true},'This detection version is now used in search results.');return;}
    if(event.target.closest('#rerun-frame')){openYolo(state.detail);return;}
    const imageBox=event.target.closest('[data-image-box]');if(imageBox){selectDetailBox(Number(imageBox.dataset.imageBox));return;}
    if(event.target.closest('#undo-box-delete')){if(state.lastDeletedBox)editBox(state.lastDeletedBox.id,{rejected:false});return;}
    const box=event.target.closest('[data-box]');if(box&&!event.target.closest('select'))selectDetailBox(Number(box.dataset.box),false);
  });
  for(const [id,delta] of [['detail-prev',-1],['detail-next',1]])$('#'+id).onclick=()=>{const index=state.result.items.findIndex(r=>r.id===state.detail.id);const f=state.result.items[index+delta];if(f)openFrame(f.id);};
  $('#yolo-form').onsubmit=runYolo;
  $('#upload-file').onchange=()=>{const f=$('#upload-file').files[0];$('#selected-file').hidden=!f;$('#selected-file').textContent=f?`${f.name} · ${(f.size/1024/1024).toFixed(1)} MB`:'';};
  $('#job-list').onclick=event=>{const b=event.target.closest('[data-job-frame]');if(b){closeDialog('#jobs-dialog');openFrame(Number(b.dataset.jobFrame),Number(b.dataset.jobRun));}if(event.target.closest('#jobs-first-run')){closeDialog('#jobs-dialog');openYolo();}};
  $('#stop-server').onclick=async()=>{
    try {await api('/api/shutdown',{method:'POST',body:'{}'});clearInterval(jobsTimer);notify('Local server stopped. Reopen the launcher to start it again.');document.querySelectorAll('button').forEach(b=>b.disabled=true);}
    catch(error){notify(error.message,true);}
  };
  document.addEventListener('keydown',event=>{if(event.key==='/'&&!['INPUT','TEXTAREA','SELECT'].includes(document.activeElement.tagName)&&!document.querySelector('dialog[open]')){event.preventDefault();$('#search').focus();}});
  clearInterval(jobsTimer);jobsTimer=setInterval(()=>{if(!document.hidden&&(!$('#job-dot').hidden||$('#jobs-dialog').open))refreshJobs().catch(()=>{});},3000);
}
async function init() {
  try {
    const data=await api('/api/bootstrap');state.token=data.token;state.model=data.model;applyStats(data.stats);
    const ready=data.model.model_file_available&&data.model.runtime_available;
    $('#model-name').textContent=data.model.name;
    $('#model-status').innerHTML=`<i class="status-dot" ${ready?'':'data-unavailable'}></i>${ready?'Local model available':'Model setup needed'}`;
    const query=new URLSearchParams(location.search);
    for(const id of ['dataset','category','status','start','end','sort','confidence','shot_scale'])if(query.has(id))$('#'+id).value=query.get(id);
    drawLocations(query.get('location') || '');
    $('#search').value=query.get('q')||'';state.roles=new Set((query.get('roles')||'').split(',').filter(r=>r in state.stats.roles));
    $('#confidence-value').textContent=Number($('#confidence').value)?Math.round(Number($('#confidence').value)*100)+'%':'Any';updateShotScale();drawRoles();await searchFrames();refreshJobs().catch(()=>{});
    if(['#shot-review','#track-groups','#review-tools'].includes(location.hash))$('#review-tools').open=true;
    if(location.hash==='#shot-review'&&$('#shots-body').hidden)$('#shots-open').click();
    if(location.hash==='#track-groups'&&$('#track-groups-body').hidden)$('#track-groups-open').click();
    if(location.hash==='#script-scenes'&&$('#script-body').hidden)$('#script-open').click();
  } catch(error){setError('#search-error',error.message);$('#results').innerHTML=`<div class="empty-state"><strong>Could not connect to the local database.</strong><p>${escapeHTML(error.message)}</p><button class="button secondary" id="retry-load">Try again</button></div>`;}
}
bindEvents();init();
