'use strict';
const $ = selector => document.querySelector(selector);
const cast = {'FCJ':'Jack', 'FCT':'Tyler'};
const selected = new Set();
let data, token;
let busy = false;

async function api(path, body) {
  const options = body ? {method:'POST',headers:{'Content-Type':'application/json','X-App-Token':token},body:JSON.stringify(body)} : {};
  const response = await fetch(path,options);
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || 'The request failed.');
  return payload;
}

function message(selector, text) {
  const field = $(selector);
  field.textContent = text;
  field.hidden = !text;
}

function preview(member, color) {
  const [x,y,width,height] = member.box;
  const position = [x/member.width,y/member.height,width/member.width,height/member.height].map(n=>100*n+'%');
  return `<a class="review-frame" href="/media/${member.frame_id}/source" target="_blank" rel="noopener"
    aria-label="Open full frame at ${member.time}"><span><img src="/media/${member.frame_id}/thumb" alt="" loading="lazy">
    <i style="left:${position[0]};top:${position[1]};width:${position[2]};height:${position[3]};--role-color:${color}"></i>
    </span><small>${member.time}</small></a>`;
}

function renderCards() {
  const role = $('#review-role').value;
  const color = data.roles[role].color;
  $('#review-cards').innerHTML = data.items.map((group,index) => {
    const {members} = group;
    const first = members[0].time;
    const last = members.at(-1).time;
    const range = first===last ? first : first+'–'+last;
    const lowest = members.reduce((weakest,item)=>item.score<weakest.score?item:weakest);
    const middle = lowest===members[0] || lowest===members.at(-1) ? members[Math.floor(members.length/2)] : lowest;
    const samples = members.length<=3 ? members : [members[0],middle,members.at(-1)];
    return `<article class="tg-card">
      <label class="tg-check"><input type="checkbox" data-group="${index}"> ${range} <span>· ${members.length} ${members.length===1?'box':'boxes'}</span></label>
      <div class="review-previews">${samples.map(member=>preview(member,color)).join('')}</div>
      <p>Lowest face similarity ${group.score.toFixed(2)}</p>
      <details class="review-members"><summary>Choose individual frames</summary><div>${members.map(member=>
        `<div><label><input type="checkbox" data-box="${member.id}"> ${member.time}</label>${preview(member,color)}</div>`).join('')}</div></details>
    </article>`;
  }).join('') || '<p>No matches left in this review queue.</p>';
  $('#review-summary').textContent = `${cast[role]} · ${data.total.toLocaleString()} groups · ${data.boxes.toLocaleString()} boxes waiting for review`;
  $('#review-page').value = data.page;
  $('#review-pages').textContent = '/ '+data.pages;
  $('#review-prev').disabled = data.page<=1;
  $('#review-next').disabled = data.page>=data.pages;
  $('#review-undo').disabled = !data.last_batch;
  syncSelection();
}

function checkState(input, count, total) {
  input.checked = total>0 && count===total;
  input.indeterminate = count>0 && count<total;
}

function syncSelection() {
  const members = data?.items.flatMap(group=>group.members) || [];
  $('#review-cards').querySelectorAll('[data-group]').forEach(input=>{
    const group = data.items[Number(input.dataset.group)].members;
    checkState(input,group.filter(item=>selected.has(item.id)).length,group.length);
  });
  $('#review-cards').querySelectorAll('[data-box]').forEach(input=>{input.checked=selected.has(Number(input.dataset.box));});
  checkState($('#review-all'),selected.size,members.length);
  $('#review-all').disabled = !members.length;
  $('#review-selected').textContent = selected.size+` of ${members.length} boxes selected`;
  $('#review-confirm').disabled = $('#review-exclude').disabled = !selected.size;
  $('#review-confirm').textContent = 'Confirm as '+cast[$('#review-target').value];
}

function setBusy(value) {
  busy=value;
  $('#review-workspace').disabled=value;
  $('#review-cards').setAttribute('aria-busy',String(value));
}

async function load(page=1) {
  const query = new URLSearchParams({page,role:$('#review-role').value,order:$('#review-order').value});
  data = await api('/api/fight-review?'+query);
  selected.clear();
  renderCards();
}

async function refresh(page=1) {
  if (busy) return;
  setBusy(true);
  message('#review-error','');
  message('#review-status','');
  try {
    await load(page);
  } catch (error) {
    data=undefined;
    selected.clear();
    $('#review-cards').replaceChildren();
    $('#review-summary').textContent='';
    for (const id of ['review-prev','review-next','review-undo']) $('#'+id).disabled=true;
    syncSelection();
    message('#review-error',error.message);
  } finally {
    setBusy(false);
  }
}

async function mutate(action) {
  if (busy) return;
  setBusy(true);
  message('#review-error','');
  message('#review-status','');
  const undo = action==='undo';
  const body = undo ? {batch_id:data.last_batch} : {
    action, boxes:[...selected], suggested:$('#review-role').value, role:$('#review-target').value
  };
  try {
    const result = await api('/api/fight-review/'+(undo ? 'undo' : 'update'),body);
    await load(data.page);
    message('#review-status',`${result.count} ${result.count===1?'box':'boxes'} ${undo?'restored':action==='exclude'?'excluded':'confirmed'}.`);
  } catch (error) {
    message('#review-error',error.message);
  } finally {
    setBusy(false);
  }
}

$('#review-cards').addEventListener('change',event=>{
  const input=event.target;
  const update=id=>input.checked?selected.add(id):selected.delete(id);
  if (input.dataset.group!==undefined) data.items[Number(input.dataset.group)].members.forEach(item=>update(item.id));
  if (input.dataset.box!==undefined) update(Number(input.dataset.box));
  syncSelection();
});
$('#review-all').addEventListener('change',event=>{
  selected.clear();
  if (event.target.checked) data.items.forEach(group=>group.members.forEach(item=>selected.add(item.id)));
  syncSelection();
});
$('#review-role').addEventListener('change',event=>{$('#review-target').value=event.target.value;refresh();});
$('#review-order').addEventListener('change',()=>refresh());
$('#review-target').addEventListener('change',syncSelection);
$('#review-refresh').addEventListener('click',()=>refresh(data?.page));
$('#review-prev').addEventListener('click',()=>refresh(data.page-1));
$('#review-next').addEventListener('click',()=>refresh(data.page+1));
$('#review-jump').addEventListener('submit',event=>{event.preventDefault();refresh(Number($('#review-page').value));});
$('#review-confirm').addEventListener('click',()=>mutate('assign'));
$('#review-exclude').addEventListener('click',()=>mutate('exclude'));
$('#review-undo').addEventListener('click',()=>mutate('undo'));
api('/api/bootstrap').then(result=>{token=result.token;return refresh();}).catch(error=>message('#review-error',error.message));
