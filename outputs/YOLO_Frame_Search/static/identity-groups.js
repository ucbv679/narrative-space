'use strict';
const identityReview={page:1,data:null,busy:false};

function selectedGroupBoxes(){return [...document.querySelectorAll('[data-group-box]:checked')].map(el=>Number(el.dataset.groupBox));}
function updateGroupSelection(){
  const n=selectedGroupBoxes().length;
  const total=document.querySelectorAll('[data-group-box]').length;
  $('#groups-selected').textContent=`${n} of ${total} selected`;
  $('#groups-all').checked=!!total&&n===total;
  $('#groups-all').indeterminate=n>0&&n<total;
  $('#groups-assign').disabled=identityReview.busy||!n||!$('#groups-role').value;
  $('#groups-not-person').disabled=identityReview.busy||!identityReview.data?.group?.members.length;
  $('#groups-reject-help').textContent=total?`Exclude all ${total} crops in this group as false detections. Undo is available.`:'No group to exclude.';
}
function groupBusy(busy){
  identityReview.busy=busy;
  for(const id of ['groups-prev','groups-next','groups-undo','groups-role','groups-all'])$('#'+id).disabled=busy;
  document.querySelectorAll('[data-group-box]').forEach(el=>el.disabled=busy);
  updateGroupSelection();
}
async function loadIdentityGroups(page=identityReview.page){
  groupBusy(true);setError('#groups-error','');
  try{
    const data=await api('/api/identity-groups?page='+page);
    identityReview.data=data;identityReview.page=data.page;
    $('#groups-summary').textContent=data.total?`Group ${data.page} of ${formatCount(data.total)} · ${formatCount(data.remaining_boxes)} crops in review groups`:'No multi-frame groups remain to review.';
    $('#groups-crops').innerHTML=data.group?data.group.members.map(r=>`<article class="group-crop"><label><input type="checkbox" data-group-box="${r.id}"><img src="/group-crops/${r.id}.jpg" alt="Unassigned person at ${escapeHTML(r.time_label)}" loading="lazy"><span>${escapeHTML(r.time_label)}</span></label><button type="button" class="text-button" data-group-frame="${r.frame_id}">Inspect frame ↗</button></article>`).join(''):'<p>Unclear, tiny or dissimilar boxes remain available in the frame library under Unassigned.</p>';
    $('#groups-role').innerHTML='<option value="">Choose a character…</option>'+Object.entries(state.stats.roles).filter(([id])=>id!=='U').map(([id,r])=>`<option value="${id}">${id} · ${escapeHTML(r.name)}</option>`).join('');
    $('#groups-all').checked=false;
  }catch(error){identityReview.data=null;$('#groups-crops').innerHTML='';setError('#groups-error',error.message);}
  finally{
    groupBusy(false);
    const d=identityReview.data;
    $('#groups-prev').disabled=!d||d.page<=1;
    $('#groups-next').disabled=!d||d.page>=d.pages;
    $('#groups-undo').disabled=!d?.last_batch;
  }
}
function bindIdentityGroups(){
  $('#groups-open').onclick=async()=>{
    const open=$('#groups-body').hidden;
    $('#groups-body').hidden=!open;$('#groups-open').setAttribute('aria-expanded',String(open));
    $('#groups-open').textContent=open?'Hide groups':'Review groups';
    if(open)await loadIdentityGroups();
  };
  $('#groups-prev').onclick=()=>loadIdentityGroups(identityReview.page-1);
  $('#groups-next').onclick=()=>loadIdentityGroups(identityReview.page+1);
  $('#groups-all').onchange=()=>{document.querySelectorAll('[data-group-box]').forEach(el=>el.checked=$('#groups-all').checked);updateGroupSelection();};
  $('#groups-crops').onchange=updateGroupSelection;
  $('#groups-role').onchange=updateGroupSelection;
  $('#groups-crops').onclick=event=>{const b=event.target.closest('[data-group-frame]');if(b)openFrame(Number(b.dataset.groupFrame));};
  async function mutate(path,body){
    if(identityReview.busy)return;
    groupBusy(true);setError('#groups-error','');
    try{
      const result=await api(path,{method:'POST',body:JSON.stringify(body)});
      await refreshStats();
      lineField.key=null;
      await searchFrames();
      await loadIdentityGroups();
      notify(path.endsWith('reject')?`${result.count} false detections excluded. Use Undo last batch to restore them.`:path.endsWith('undo')?`Last batch undone (${result.count} crops).`:`${result.count} character assignments confirmed.`);
    }catch(error){await loadIdentityGroups();setError('#groups-error',error.message);}
  }
  $('#groups-form').onsubmit=event=>{
    event.preventDefault();
    if(!identityReview.data?.group)return;
    mutate('/api/identity-groups/assign',{group_id:identityReview.data.group.id,role:$('#groups-role').value,detection_ids:selectedGroupBoxes()});
  };
  $('#groups-undo').onclick=()=>{const id=identityReview.data?.last_batch?.id;if(id)mutate('/api/identity-groups/undo',{batch_id:id});};
  $('#groups-not-person').onclick=()=>{
    const group=identityReview.data?.group;
    if(group?.members.length)mutate('/api/identity-groups/reject',{group_id:group.id,detection_ids:group.members.map(r=>r.id)});
  };
}
