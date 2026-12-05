'use strict';
const shotReview={page:1,data:null,busy:false,track:null};
const shotControls=['shots-status','shots-short','shots-refresh','shots-prev','shots-next','shots-start','shots-end','shots-range-go','shots-page-input','shots-page-go'];
function shotTime(t){const ticks=Math.round(t*100),m=Math.floor(ticks/6000),s=((ticks%6000)/100).toFixed(2);return `${String(m).padStart(2,'0')}:${s.padStart(5,'0')}`;}
function shotName(role){return state.stats.roles[role]?.name||role;}
function shotRoles(selected){return '<option value="">Choose a character…</option>'+Object.entries(state.stats.roles).filter(([id])=>id!=='U').map(([id,r])=>`<option value="${id}" ${id===selected?'selected':''}>${escapeHTML(r.name)}</option>`).join('');}
function shotCard(t){
  const pending=t.status==='pending',disabled=!pending||t.conflict||t.stale;
  const anchors=Object.entries(t.anchors).map(([r,n])=>`${shotName(r)} (${n})`).join(', ');
  return `<article class="shot-card" data-shot-card="${t.id}"><div class="shot-card-heading"><div><h3>Shot ${t.shot} · Track ${escapeHTML(t.key)}</h3><p>${shotTime(t.start)}–${shotTime(t.end)} · ${t.duration.toFixed(1)} seconds</p></div><span class="shot-badge ${t.conflict?'conflict':''}">${t.conflict?'Identity conflict':t.covered&&pending?'Already covered':escapeHTML(t.status.replace('_',' '))}</span></div>
  <div class="shot-reps">${t.representatives.map(r=>`<figure><img src="/shot-media/${escapeHTML(r.crop)}" alt="${r.label} at ${shotTime(r.time)}" loading="lazy"><figcaption>${r.label}<span>${shotTime(r.time)}</span></figcaption></figure>`).join('')}</div>
  <p class="shot-counts">${t.samples_count} tracked samples · ${t.mapped} linked library boxes · <strong>${t.editable} editable</strong></p>
  <p class="shot-evidence">${anchors?'Reviewed references: '+escapeHTML(anchors)+'. ':''}${t.protected} protected · ${t.excluded} excluded${t.stale?' · '+t.stale+' changed sources':''}. ${!t.mapped?'Track label only; no library boxes linked.':t.conflict?'Inspect and split before confirming.':'Existing human decisions are kept.'}</p>
  <div class="shot-card-actions"><button class="button secondary small" data-shot-action="preview">Preview / split</button>${t.frame_id?'<button class="text-button" data-shot-action="source">Inspect source ↗</button>':''}</div>
  ${pending?`<label class="field"><span>${t.suggested_role?'Suggested character · verify in clip':'Character'}</span><select aria-label="Track ${escapeHTML(t.key)} character" data-shot-role ${disabled?'disabled':''}>${shotRoles(t.suggested_role)}</select></label><div class="shot-card-actions"><button class="button primary small" data-shot-action="assign" ${disabled?'disabled':''}>Confirm track · ${t.editable} boxes</button><button class="button secondary small" data-shot-action="reject" ${disabled||Object.keys(t.anchors).length?'disabled':''}>Not a person</button></div>`:`<p class="shot-confirmed">${t.role?(t.status==='auto_labeled'?'Automatically labeled as ':'Confirmed as ')+escapeHTML(shotName(t.role)):'Excluded as a false detection'}</p>${t.batch_id?'<button class="button secondary small" data-shot-action="undo">Undo this review</button>':''}`}</article>`;
}
async function loadShotReview(page=shotReview.page){
  shotReview.busy=true;$('#shots-cards').setAttribute('aria-busy','true');setError('#shots-error','');
  for(const id of shotControls)$('#'+id).disabled=true;
  try{
    const query=new URLSearchParams({page,status:$('#shots-status').value,short:$('#shots-short').checked?'1':'0',start:$('#shots-start').value,end:$('#shots-end').value});
    const d=await api('/api/shot-review?'+query);
    shotReview.data=d;shotReview.page=d.page;drawShotProgress(d.build);
    $('#shots-summary').textContent=`${d.summary.shots||0} detected shots · ${d.total_tracks} tracks · ${d.summary.mapped_library_boxes||0} linked boxes. ${d.total} tracks in this queue; ${d.covered} already covered by human review.`;
    $('#shots-cards').innerHTML=d.items.length?d.items.map(shotCard).join(''):'<p class="empty-state">No tracks in this queue. Change the queue or include very short tracks.</p>';
    $('#shots-page').textContent=`/ ${d.pages}`;$('#shots-page-input').value=d.page;$('#shots-prev').disabled=d.page<=1;$('#shots-next').disabled=d.page>=d.pages;
  }catch(e){setError('#shots-error',e.message);}
  finally{shotReview.busy=false;$('#shots-cards').removeAttribute('aria-busy');for(const id of shotControls.filter(id=>!['shots-prev','shots-next'].includes(id)))$('#'+id).disabled=false;}
}
async function shotMutation(action,body){
  if(shotReview.busy)return false;shotReview.busy=true;
  for(const id of shotControls)$('#'+id).disabled=true;
  $('#shots-cards').querySelectorAll('button,select').forEach(e=>e.disabled=true);
  try{
    const r=await api('/api/shot-review/'+action,{method:'POST',body:JSON.stringify(body)});
    await refreshStats();lineField.key=null;await searchFrames();await loadShotReview();
    notify(action==='split'?'Track split into two review cards.':action==='undo'?`Review undone · ${r.count} boxes restored.`:`Track reviewed · ${r.count} library boxes updated.`);return true;
  }catch(e){await loadShotReview();setError('#shots-error',e.message);setError('#shot-dialog-error',e.message);return false;}
  finally{shotReview.busy=false;}
}
async function previewShot(id){
  try{
    const t=await api('/api/shot-review/'+id);shotReview.track=t;
    $('#shot-dialog-title').textContent=`Shot ${t.shot} · ${t.key} · ${shotTime(t.start)}–${shotTime(t.end)}`;
    $('#shot-split-time').value=shotTime((t.start+t.end)/2);$('#shot-split').disabled=t.status!=='pending';
    $('#shot-split-help').textContent=t.status==='pending'?'Split creates two review cards and leaves existing annotations unchanged.':'Undo this review before splitting the track.';
    setError('#shot-dialog-error','');const v=$('#shot-video');
    const seek=()=>{v.currentTime=t.start-t.media_start;updateShotOverlay();};
    if(v.getAttribute('src')!==t.media_url){v.onloadedmetadata=seek;v.src=t.media_url;}else seek();
    $('#shot-dialog').showModal();
  }catch(e){setError('#shots-error',e.message);}
}
function updateShotOverlay(){
  const v=$('#shot-video'),t=shotReview.track;if(!t)return;const time=t.media_start+v.currentTime;
  const sample=t.samples.reduce((a,b)=>Math.abs(b.time-time)<Math.abs(a.time-time)?b:a,t.samples[0]);
  const box=$('#shot-video-box');box.style.display=Math.abs(sample.time-time)<=.3&&time>=t.start&&time<t.end?'':'none';
  const [x,y,x2,y2]=sample.video_box;for(const [k,val] of Object.entries({x,y,width:x2-x,height:y2-y}))box.setAttribute(k,val);
  $('#shot-video-time').textContent=`Movie time ${shotTime(time)} · selected track ${shotTime(t.start)}–${shotTime(t.end)}`;
  if(time>=t.end&&!v.paused)v.pause();
}
function drawShotProgress(b){
  if(!b)return;
  $('#shots-scope').textContent=b.status==='pilot'?'Pilot · 95:00–103:00':`Whole film · 00:00–${shotTime(b.end)}`;
  if(b.status==='pilot'){$('#shots-progress').textContent='';return;}
  const part=b.segment_progress,stage=part?.status?.replaceAll('_',' ')||'preparing segment';
  const local=part?.status==='tracking'?` · ${part.processed_samples} / ${part.total_samples} samples`:'';
  $('#shots-progress').textContent=b.status==='complete'?`Full film ready · ${b.total_segments} segments processed. The original pilot reviews are preserved.`:b.status==='failed'?`Processing paused after an error: ${b.error}. Completed segments remain available.`:`Processing full film · ${b.completed_segments} / ${b.total_segments} segments ready · ${Math.floor(b.completed_seconds/b.end*100)}% of movie duration complete · ${stage}${local}. Refresh to load newly completed tracks.`;
}
function bindShotReview(){
  $('#shots-open').onclick=()=>{const open=$('#shots-body').hidden;$('#shots-body').hidden=!open;$('#shots-open').textContent=open?'Hide shots':'Review shots';$('#shots-open').setAttribute('aria-expanded',String(open));if(open)loadShotReview();};
  $('#shots-range').onsubmit=e=>{e.preventDefault();if(!shotReview.busy)loadShotReview(1);};
  $('#shots-jump').onsubmit=e=>{e.preventDefault();if(!shotReview.busy)loadShotReview(Number($('#shots-page-input').value));};
  setInterval(()=>{if(!document.hidden&&!$('#shots-body').hidden)api('/api/shot-review-progress').then(drawShotProgress).catch(()=>{});},15000);
  $('#shots-status').onchange=$('#shots-short').onchange=()=>loadShotReview(1);
  $('#shots-refresh').onclick=()=>loadShotReview();$('#shots-prev').onclick=()=>loadShotReview(shotReview.page-1);$('#shots-next').onclick=()=>loadShotReview(shotReview.page+1);
  $('#shots-cards').onclick=e=>{const b=e.target.closest('[data-shot-action]'),card=e.target.closest('[data-shot-card]');if(!b||!card||shotReview.busy)return;
    const t=shotReview.data.items.find(t=>t.id===Number(card.dataset.shotCard)),action=b.dataset.shotAction;
    if(action==='preview')return previewShot(t.id);if(action==='source')return openFrame(t.frame_id);
    const role=card.querySelector('[data-shot-role]')?.value;
    if(action==='assign'&&!role){setError('#shots-error','Choose a character first.');return;}
    shotMutation(action,{id:t.id,evidence:t.evidence,role,batch_id:t.batch_id});
  };
  $('#shot-video').ontimeupdate=updateShotOverlay;$('#shot-video').onseeked=updateShotOverlay;
  $('#shot-dialog').addEventListener('close',()=>$('#shot-video').pause());
  $('#shot-use-time').onclick=()=>$('#shot-split-time').value=shotTime(shotReview.track.media_start+$('#shot-video').currentTime);
  $('#shot-replay').onclick=()=>{const v=$('#shot-video');v.currentTime=shotReview.track.start-shotReview.track.media_start;v.play().catch(()=>{});};
  $('#shot-split').onclick=async()=>{const t=shotReview.track;if(!t||shotReview.busy)return;$('#shot-video').pause();$('#shot-split').disabled=true;if(await shotMutation('split',{id:t.id,evidence:t.evidence,at:$('#shot-split-time').value}))$('#shot-dialog').close();else $('#shot-split').disabled=false;};
}
