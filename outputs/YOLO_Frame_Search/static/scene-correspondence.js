'use strict';
function scriptMovieLinks(scene,compact=false) {
  const links=(scene.film_links||[]).filter(l=>!compact||l.status!=='rejected');
  const heading=compact?'Film correspondence':'Corresponding film ranges';
  return `${scriptAudioEvidence(scene,compact)}<section class="script-film-links ${compact?'compact':''}"><h4>${heading}</h4>${links.length?links.map(link=>{
    const status={proposed:'Candidate · approximate',confirmed:'Confirmed correspondence',rejected:'Excluded candidate'}[link.status];
    const preview=(link.frames||[]).slice(0,compact?3:4).map(f=>`<figure><button type="button" data-script-frame="${f.id}" aria-label="Inspect film frame at ${f.time_label}"><img src="/media/${f.id}/thumb" loading="lazy" alt="Film frame at ${f.time_label}"></button><figcaption>${f.time_label}</figcaption></figure>`).join('');
    const range=new URLSearchParams({dataset:link.dataset_id,start:link.start_seconds,end:link.end_seconds,sort:'time_asc'});
    return `<article class="script-film-link ${link.status}"><div class="script-film-range"><span class="script-link-badge ${link.status}">${status}</span><strong>${link.start_label}–${link.end_label}</strong></div><div class="script-film-previews">${preview}</div>${compact?'':`<p class="script-link-evidence">${escapeHTML(link.evidence)}</p><div class="script-link-actions">${link.status==='rejected'?`<button class="button secondary small" data-script-link-action="restore" data-link-id="${link.id}" data-version="${link.version}">Restore candidate</button>`:`<a class="button secondary small" href="/?${range}#results" target="_blank" rel="noopener">Browse range frames</a>${link.status==='confirmed'?`<button class="button secondary small" data-script-link-action="restore" data-link-id="${link.id}" data-version="${link.version}">Reopen correspondence</button>`:`<button class="button primary small" data-script-link-action="confirm" data-link-id="${link.id}" data-version="${link.version}">Confirm correspondence</button>`}<button class="text-button" data-script-link-action="reject" data-link-id="${link.id}" data-version="${link.version}">Exclude candidate</button>`}</div>${link.status==='rejected'?'':`<details class="script-range-editor"><summary>Adjust film range</summary><form data-script-range-form data-link-id="${link.id}" data-version="${link.version}"><label class="field"><span>Film start</span><input name="start" value="${link.start_label}" aria-label="Film range start" required></label><label class="field"><span>Film end</span><input name="end" value="${link.end_label}" aria-label="Film range end" required></label><button class="button secondary small" type="submit">Save candidate range</button></form></details>`}`}</article>`;
  }).join(''):'<p class="script-unlinked">No correspondence established yet. Script and film versions may differ.</p>'}${compact?'':`<details class="script-range-editor"><summary>Add another film range</summary><form data-script-range-form><label class="field"><span>Film start</span><input name="start" placeholder="00:44:34" aria-label="New film range start" required></label><label class="field"><span>Film end</span><input name="end" placeholder="00:45:18" aria-label="New film range end" required></label><button class="button secondary small" type="submit">Add candidate range</button></form></details><div class="inline-error" id="script-link-error" role="alert" hidden></div><p class="script-ocr-note">Film playback time, including flashbacks in their screening order. Preview frames show the candidate context; they do not verify every frame or exact cut boundary.</p>`}</section>`;
}

async function editScriptCorrespondence(data) {
  const sceneId=scriptSceneState.activeScene;if(!sceneId||scriptSceneState.savingLink)return;
  scriptSceneState.savingLink=true;setError('#script-link-error');
  const buttons=[...document.querySelectorAll('#script-detail-body button,#script-detail-body input')];buttons.forEach(b=>b.disabled=true);
  try {
    await api(`/api/script-scenes/${sceneId}/links`,{method:'POST',body:JSON.stringify(data)});
    await openScriptScene(sceneId);await searchScriptScenes();
    notify(data.action==='confirm'?'Film correspondence confirmed.':data.action==='reject'?'Candidate excluded. Restore is available.':'Film correspondence saved.');
  } catch(error){setError('#script-link-error',error.message);}
  finally {scriptSceneState.savingLink=false;buttons.forEach(b=>b.disabled=false);}
}

function bindSceneCorrespondences() {
  $('#detail-content').addEventListener('click',event=>{
    const button=event.target.closest('[data-frame-script]');
    if(button){closeDialog('#detail-dialog');openScriptScene(Number(button.dataset.frameScript));}
  });
  $('#script-detail-body').addEventListener('click',event=>{
    const frame=event.target.closest('[data-script-frame]');if(frame){openFrame(Number(frame.dataset.scriptFrame));return;}
    const b=event.target.closest('[data-script-link-action]');
    if(b)editScriptCorrespondence({action:b.dataset.scriptLinkAction,link_id:Number(b.dataset.linkId),version:Number(b.dataset.version)});
  });
  $('#script-detail-body').addEventListener('submit',event=>{
    const form=event.target.closest('[data-script-range-form]');if(!form)return;event.preventDefault();
    const fields=new FormData(form);editScriptCorrespondence({action:form.dataset.linkId?'save':'add',
      link_id:Number(form.dataset.linkId||0),version:Number(form.dataset.version||0),start:fields.get('start'),end:fields.get('end')});
  });
}

async function loadFrameScriptLinks(frameId) {
  const box=$('#frame-script-links');if(!box)return;box.dataset.frameId=String(frameId);
  try {
    const data=await api(`/api/frames/${frameId}/script-scenes`);
    if(state.detail?.id!==frameId||$('#frame-script-links')!==box)return;
    box.querySelector('div').innerHTML=data.items.length?data.items.map(s=>`<button class="button secondary small" data-frame-script="${s.scene_id}">Scene ${s.scene_id} · PDF p. ${s.page_start} · ${s.status==='confirmed'?'Confirmed':'Candidate'}<br>${escapeHTML(s.heading)}</button>`).join(''):'No script correspondence established for this frame yet.';
  } catch(error){if($('#frame-script-links')===box)box.querySelector('div').textContent=error.message;}
}
