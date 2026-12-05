'use strict';
const scriptSceneState = {page:1, result:null, controller:null, detailController:null, timer:null};
const scriptPlaceNames = {snow:'Snow (outdoors)',lodge:'Wooden cabin (indoors)',stable:'Stable',coach:'Stagecoach interior',other:'Other / unspecified'};
const scriptSettingNames = {interior:'Interior',exterior:'Exterior',both:'Interior / exterior',unspecified:'No location heading'};
function scriptHighlight(value,terms=[]) {
  const text=String(value),lower=text.toLowerCase(),hits=[];
  for(const term of terms){let pos=0;while(term&&(pos=lower.indexOf(term.toLowerCase(),pos))>=0){hits.push([pos,pos+term.length]);pos+=term.length;}}
  hits.sort((a,b)=>a[0]-b[0]);let cursor=0,html='';
  for(const [start,end] of hits){if(start<cursor)continue;html+=escapeHTML(text.slice(cursor,start))+'<mark>'+escapeHTML(text.slice(start,end))+'</mark>';cursor=end;}
  return html+escapeHTML(text.slice(cursor));
}
function scriptPages(scene) {
  return scene.page_start===scene.page_end ? `PDF p. ${scene.page_start}` : `PDF pp. ${scene.page_start}–${scene.page_end}`;
}
async function searchScriptScenes() {
  const controller=new AbortController();scriptSceneState.controller?.abort();scriptSceneState.controller=controller;
  const p=new URLSearchParams({q:$('#script-query').value,location:$('#script-location').value,setting:$('#script-setting').value,page:scriptSceneState.page});
  if($('#dataset').value)p.set('dataset',$('#dataset').value);
  $('#script-results').setAttribute('aria-busy','true');$('#script-prev').disabled=$('#script-next').disabled=true;
  $('#script-status').textContent='Searching script scenes…';
  try {
    const data=await api('/api/script-scenes?'+p,{signal:controller.signal});
    scriptSceneState.result=data;scriptSceneState.page=data.page;setError('#script-error');
    $('#script-status').textContent=data.ready ? `${data.total} matching scenes · ${data.total_scenes} indexed scenes · ${data.source_pages} PDF pages · ${data.title}` : 'Script OCR is not imported yet.';
    if(data.alignment_summary){const a=data.alignment_summary;$('#script-status').textContent+=` · Across script: ${a.proposed_scenes} candidates / ${a.confirmed_scenes} confirmed / ${a.unlinked_scenes} unlinked`;}
    $('#script-results').innerHTML=data.items.length?data.items.map(s=>`<article class="script-card"><div class="script-card-meta"><span>SCENE ${s.ordinal}</span><span>${scriptPages(s)}</span></div><h3>${scriptHighlight(s.heading,data.search_terms)}</h3><div class="script-tags"><span>${escapeHTML(scriptPlaceNames[s.location])}</span><span>${escapeHTML(scriptSettingNames[s.setting])}</span></div><p>${scriptHighlight(s.excerpt||'No action description extracted. Open the source scan to inspect this scene.',data.search_terms)}</p>${scriptMovieLinks(s,true)}<button class="button secondary small" data-script-scene="${s.id}">Read scene, frames &amp; source</button></article>`).join(''):`<div class="empty-state"><strong>${data.ready?'No script scenes match.':'Scene index is being prepared.'}</strong><p>${data.ready?'Try fewer words, another location, or clear the scene filters.':'Check back after the local OCR import finishes.'}</p></div>`;
    $('#script-pagination').hidden=data.pages<2;$('#script-page').textContent=`Page ${data.page} / ${data.pages||1}`;
    $('#script-prev').disabled=data.page<=1;$('#script-next').disabled=data.page>=data.pages;
  } catch(error) {if(error.name!=='AbortError'){setError('#script-error',error.message);$('#script-status').textContent='Script search could not be completed.';}}
  finally {if(scriptSceneState.controller===controller)$('#script-results').removeAttribute('aria-busy');}
}
async function openScriptScene(id) {
  scriptSceneState.activeScene=id;
  const controller=new AbortController();scriptSceneState.detailController?.abort();scriptSceneState.detailController=controller;
  $('#script-detail-title').textContent='Loading scene…';$('#script-detail-body').textContent='';openDialog('#script-dialog');
  try {
    const s=await api('/api/script-scenes/'+id,{signal:controller.signal});
    $('#script-detail-title').textContent=`Scene ${s.ordinal} · ${s.heading}`;
    $('#script-detail-body').innerHTML=`<div class="script-detail-meta"><span>${scriptPages(s)} · ${escapeHTML(scriptPlaceNames[s.location])} · ${escapeHTML(scriptSettingNames[s.setting])}</span><a class="button secondary small" href="/screenplay/source.pdf#page=${s.page_start}" target="_blank" rel="noopener">Open source PDF</a></div><p class="script-ocr-note">OCR action description. Check the scanned page for wording and layout. Candidate film ranges are approximate until confirmed.</p>${scriptMovieLinks(s,false)}<h3>Script action description</h3><div class="script-description">${escapeHTML(s.description||'No action description extracted.')}</div><details class="script-scan"><summary>Compare with scanned page</summary><label class="field"><span>PDF page</span><select id="script-source-page">${Array.from({length:s.page_end-s.page_start+1},(_,i)=>`<option value="${s.page_start+i}">${s.page_start+i}</option>`).join('')}</select></label><img id="script-source-image" loading="lazy" src="/screenplay/page/${s.page_start}.jpg" alt="Original screenplay scan, PDF page ${s.page_start}"></details>`;
    $('#script-source-page').onchange=()=>{const page=$('#script-source-page').value;$('#script-source-image').src=`/screenplay/page/${page}.jpg`;$('#script-source-image').alt=`Original screenplay scan, PDF page ${page}`;};
  } catch(error) {if(error.name!=='AbortError')$('#script-detail-body').textContent=error.message;}
}
function bindScriptScenes() {
  bindSceneCorrespondences();
  bindFrameSentences();
  $('#script-open').onclick=()=>{
    const open=$('#script-body').hidden;$('#script-body').hidden=!open;$('#script-open').setAttribute('aria-expanded',String(open));
    $('#script-open').textContent=open?'Hide script scenes':'Search script scenes';
    if(open){refreshAudioStatus();searchScriptScenes();$('#script-query').focus({preventScroll:true});}
  };
  $('#nav-script').onclick=()=>{if($('#script-body').hidden)$('#script-open').click();};
  $('#script-form').onsubmit=event=>{event.preventDefault();clearTimeout(scriptSceneState.timer);scriptSceneState.page=1;searchScriptScenes();};
  $('#script-query').oninput=()=>{clearTimeout(scriptSceneState.timer);scriptSceneState.timer=setTimeout(()=>{scriptSceneState.page=1;searchScriptScenes();},300);};
  for(const id of ['script-location','script-setting','dataset'])$('#'+id).addEventListener('change',()=>{if(!$('#script-body').hidden){scriptSceneState.page=1;searchScriptScenes();}});
  $('#script-clear').onclick=()=>{for(const id of ['script-query','script-location','script-setting'])$('#'+id).value='';scriptSceneState.page=1;searchScriptScenes();};
  $('#script-prev').onclick=()=>{scriptSceneState.page--;searchScriptScenes();};
  $('#script-next').onclick=()=>{scriptSceneState.page++;searchScriptScenes();};
  $('#script-results').onclick=event=>{const frame=event.target.closest('[data-script-frame]');if(frame){openFrame(Number(frame.dataset.scriptFrame));return;}const button=event.target.closest('[data-script-scene]');if(button)openScriptScene(Number(button.dataset.scriptScene));};
  $('#script-dialog').addEventListener('close',()=>scriptSceneState.detailController?.abort());
}
