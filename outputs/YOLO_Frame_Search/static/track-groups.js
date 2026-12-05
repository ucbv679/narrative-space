'use strict';
const trackGroups={page:1,data:null,busy:false,timer:null};
const tgControls=['tg-tier','tg-role','tg-refresh','tg-rebuild','tg-all','tg-confirm','tg-undo','tg-prev','tg-next','tg-page','tg-go','tg-allow-duplicates','tg-auto-run','tg-auto-pause','tg-auto-view','tg-auto-undo'];
function tgSelected(){return [...document.querySelectorAll('[data-tg-track]:checked')].map(e=>Number(e.dataset.tgTrack));}
function tgSelection(){const selected=tgSelected(),eligible=document.querySelectorAll('[data-tg-track]:not(:disabled)').length;
  $('#tg-selected').textContent=`${selected.length} of ${eligible} tracks selected`;
  $('#tg-all').checked=!!eligible&&selected.length===eligible;$('#tg-all').indeterminate=selected.length>0&&selected.length<eligible;
  $('#tg-all').disabled=trackGroups.busy||!eligible;$('#tg-confirm').disabled=trackGroups.busy||!selected.length;
  $('#tg-confirm').textContent=trackGroups.data?.role?`Confirm selected as ${shotName(trackGroups.data.role)}`:'Confirm selected';
}
function tgCard(t){const m=t.match,can=['high','review'].includes(m.tier)&&m.role&&!t.stale&&!t.conflict;
  const faces=(m.face_views||[]).map(v=>`<figure><img src="${escapeHTML(v.url)}" alt="Face at ${shotTime(v.time)}" loading="lazy"><figcaption>${shotTime(v.time)}</figcaption></figure>`).join('');
  const body=t.representatives[0];
  return `<article class="tg-card"><label class="tg-check"><input type="checkbox" data-tg-track="${t.id}" ${can?'':'disabled'}><span>${shotTime(t.start)}–${shotTime(t.end)}</span></label><div class="tg-views">${faces}<figure><img src="/shot-media/${escapeHTML(body.crop)}" alt="Track context at ${shotTime(body.time)}" loading="lazy"><figcaption>Track context</figcaption></figure></div>
  <p>${m.score!=null?`Similarity ${m.score.toFixed(2)} · gap ${m.margin.toFixed(2)}<br>`:''}${m.strong_views??m.votes.filter(v=>v.score>=.60&&v.margin>=.15).length} strong / ${m.usable_views??m.votes.length} usable views · ${t.editable} editable boxes</p><p class="tg-reason">${escapeHTML(m.reason)}${t.protected?' '+t.protected+' protected boxes.':''}</p><div class="tg-card-actions"><button class="button secondary small" data-tg-preview="${t.id}">Preview / split</button>${t.frame_id?`<button class="text-button" data-tg-source="${t.frame_id}">Source frame ↗</button>`:''}</div></article>`;
}
function tgBusy(value){trackGroups.busy=value;for(const id of tgControls)$('#'+id).disabled=value;$('#tg-cards').setAttribute('aria-busy',String(value));document.querySelectorAll('[data-tg-track]').forEach(e=>e.disabled=value||!['high','review'].includes($('#tg-tier').value));}
async function loadTrackGroups(page=trackGroups.page,preserveSelected=[]){
  tgBusy(true);setError('#tg-error','');
  try{
    const query=new URLSearchParams({page,tier:$('#tg-tier').value,role:$('#tg-role').value||''});const d=await api('/api/track-groups?'+query);
    trackGroups.data=d;trackGroups.page=d.page;const totals=d.totals;
    const a=d.automatic;$('#tg-auto-status').textContent=a?`${a.enabled?'Enabled: matches will be applied after matching with latest reviews.':'Paused.'} ${a.tracks} tracks carry automatic labels.${a.last_run?' Last run: '+a.last_run.tracks+' tracks / '+a.last_run.boxes+' boxes.':''}`:'';
    const both=a?.policy==='both_queues';$('#tg-auto-scope').textContent=both?'Strong face matches and Needs inspection suggestions are both labeled automatically. Automatic labels remain separate from human-reviewed examples.':'Clear, consistent face matches are labeled automatically. Automatic labels remain separate from human-reviewed examples.';
    $('#tg-auto-policy').textContent=(both?'Both suggestion queues are accepted directly, including duplicate character boxes. Reviewed identities, exclusions, conflicts and changed sources stay protected.':'Uses at least two agreeing faces, 80% agreement, median similarity ≥ 0.70 and a clear gap to other characters. Duplicate boxes and identity conflicts stay for inspection.')+' Undo is available until source frames are edited and pauses automatic labeling.';
    $('#tg-status').textContent=d.build?.status==='building'?'Matching against the latest reviewed references… You can keep reviewing existing candidates.':d.build?.status==='failed'?'Matching could not finish: '+d.build.error:d.current?`${d.current.reviewed_face_references} reviewed face references · updated ${new Date(d.current.created_at).toLocaleString('en-GB')}. Click Match using latest reviews after adding more examples.`:'No matching run yet. Click Match using latest reviews to start.';
    $('#tg-summary').textContent=`${totals.high||0} strong matches · ${totals.review||0} to inspect · ${totals.conflict||0} conflicts · ${totals.unmatched||0} without a reliable match. ${d.total} tracks in this character queue.`;
    $('#tg-role').innerHTML=Object.entries(d.role_counts).sort((a,b)=>b[1]-a[1]).map(([r,n])=>`<option value="${r}" ${r===d.role?'selected':''}>${escapeHTML(shotName(r))} · ${n}</option>`).join('')||'<option value="">No character suggestion</option>';
    $('#tg-cards').innerHTML=d.items.length?d.items.map(tgCard).join(''):'<p class="empty-state">No tracks in this queue. Choose another character or queue, or match using the latest reviews.</p>';
    for(const e of document.querySelectorAll('[data-tg-track]'))if(preserveSelected.includes(Number(e.dataset.tgTrack))&&!e.disabled)e.checked=true;
    const refs=new Map();for(const t of d.items)for(const r of t.match.references)if(r.role===d.role&&!refs.has(r.id))refs.set(r.id,r);
    $('#tg-references').innerHTML=refs.size?`<div><strong>Your reviewed references</strong><p>Faces used in these candidate comparisons.</p></div>`+[...refs.values()].slice(0,4).map(r=>`<button class="tg-reference" data-tg-source="${r.frame_id}"><img src="${escapeHTML(r.url)}" alt="Reviewed ${escapeHTML(shotName(r.role))} at ${shotTime(r.time_seconds)}"><span>${shotTime(r.time_seconds)}</span></button>`).join(''):'';
    $('#tg-page').value=d.page;$('#tg-pages').textContent='/ '+d.pages;
    clearTimeout(trackGroups.timer);if(d.build?.status==='building')trackGroups.timer=setTimeout(pollTrackMatchBuild,2500);
  }catch(e){setError('#tg-error',e.message);}
  finally{tgBusy(false);const d=trackGroups.data;$('#tg-prev').disabled=!d||d.page<=1;$('#tg-next').disabled=!d||d.page>=d.pages;$('#tg-undo').disabled=!d?.last_batch;$('#tg-rebuild').disabled=d?.build?.status==='building';$('#tg-role').disabled=['conflict','unmatched'].includes($('#tg-tier').value);$('#tg-auto-run').disabled=d?.build?.status==='building';$('#tg-auto-pause').disabled=!d?.automatic?.enabled;$('#tg-auto-undo').disabled=!d?.automatic?.last_run;tgSelection();}
}
async function pollTrackMatchBuild(){
  try{const d=await api('/api/track-groups/state');if(d.build?.status==='building'){trackGroups.timer=setTimeout(pollTrackMatchBuild,2500);return;}
    if(!trackGroups.busy&&!tgSelected().length)await loadTrackGroups();else $('#tg-status').textContent='New matching results are ready. Refresh groups to load them.';
  }catch(e){setError('#tg-error',e.message);}
}
async function tgMutation(action,body){
  if(trackGroups.busy)return;tgBusy(true);setError('#tg-error','');
  try{const r=await api('/api/track-groups/'+action,{method:'POST',body:JSON.stringify(body)});
    await refreshStats();lineField.key=null;await searchFrames();await loadTrackGroups();
    if(!$('#shots-body').hidden)await loadShotReview();
    notify(`${r.tracks} tracks ${action==='undo'?'restored':'confirmed'} · ${r.boxes} library boxes ${action==='undo'?'restored':'updated'}.${r.duplicate_frames_allowed?' Duplicate character boxes allowed in '+r.duplicate_frames_allowed+' frames.':''}`);
  }catch(e){await loadTrackGroups(trackGroups.page,body.tracks?.map(t=>t.id)||[]);setError('#tg-error',e.message);}finally{trackGroups.busy=false;}
}
function bindTrackGroups(){
  async function automatic(action){if(trackGroups.busy)return;tgBusy(true);setError('#tg-error','');try{await api('/api/track-groups/auto/'+action,{method:'POST',body:JSON.stringify({run_id:trackGroups.data?.automatic?.last_run?.id})});await refreshStats();lineField.key=null;await searchFrames();await loadTrackGroups();if(!$('#shots-body').hidden)await loadShotReview();notify(action==='run'?'Matching started; clear tracks will be labeled automatically.':action==='undo'?'Automatic run undone. Automatic labeling is paused.':'Future automatic labeling paused.');}catch(e){await loadTrackGroups();setError('#tg-error',e.message);}finally{trackGroups.busy=false;}}
  $('#tg-auto-run').onclick=()=>automatic('run');$('#tg-auto-pause').onclick=()=>automatic('pause');$('#tg-auto-undo').onclick=()=>automatic('undo');
  $('#tg-auto-view').onclick=async()=>{$('#shots-status').value='automatic';if($('#shots-body').hidden)$('#shots-open').click();else await loadShotReview(1);$('#shot-review').scrollIntoView({block:'start'});};
  $('#track-groups-open').onclick=()=>{const open=$('#track-groups-body').hidden;$('#track-groups-body').hidden=!open;$('#track-groups-open').textContent=open?'Hide character groups':'Review character groups';$('#track-groups-open').setAttribute('aria-expanded',String(open));if(open)loadTrackGroups();};
  $('#tg-tier').onchange=()=>{$('#tg-role').innerHTML='';loadTrackGroups(1);};$('#tg-role').onchange=()=>loadTrackGroups(1);$('#tg-refresh').onclick=()=>loadTrackGroups();
  $('#tg-prev').onclick=()=>loadTrackGroups(trackGroups.page-1);$('#tg-next').onclick=()=>loadTrackGroups(trackGroups.page+1);$('#tg-jump').onsubmit=e=>{e.preventDefault();loadTrackGroups(Number($('#tg-page').value));};
  $('#tg-all').onchange=()=>{document.querySelectorAll('[data-tg-track]:not(:disabled)').forEach(e=>e.checked=$('#tg-all').checked);tgSelection();};$('#tg-cards').onchange=tgSelection;
  for(const id of ['tg-cards','tg-references'])$('#'+id).onclick=e=>{const preview=e.target.closest('[data-tg-preview]'),source=e.target.closest('[data-tg-source]');if(preview)previewShot(Number(preview.dataset.tgPreview));if(source)openFrame(Number(source.dataset.tgSource));};
  $('#tg-confirm').onclick=()=>{const ids=new Set(tgSelected());if(!ids.size)return;tgMutation('confirm',{role:trackGroups.data.role,allow_duplicates:$('#tg-allow-duplicates').checked,tracks:trackGroups.data.items.filter(t=>ids.has(t.id)).map(t=>({id:t.id,evidence:t.evidence,generation:t.generation}))});};
  $('#tg-undo').onclick=()=>{const id=trackGroups.data?.last_batch?.id;if(id)tgMutation('undo',{batch_id:id});};
  $('#tg-rebuild').onclick=async()=>{if(trackGroups.busy)return;tgBusy(true);try{await api('/api/track-groups/rebuild',{method:'POST',body:'{}'});await loadTrackGroups();}catch(e){setError('#tg-error',e.message);tgBusy(false);}};
}
