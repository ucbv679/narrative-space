'use strict';
const frameSentenceState={page:1,controller:null};
function sentenceKind(match){return {dialogue:'Spoken dialogue · automatic timing',action:'Action · visual candidate',environment:'Environment · visual candidate'}[match.kind]||'Sentence candidate';}
function specificSentenceHTML(match,compact=false){
  if(!match)return '<p class="sentence-empty">No reliable sentence match for this frame yet.</p>';
  const page=match.page_start===match.page_end?`PDF p. ${match.page_start}`:`PDF pp. ${match.page_start}–${match.page_end}`;
  let audio='';
  if(match.method==='audio_sentence'&&!compact){const a=Math.max(0,match.start-1),b=Math.min(a+30,match.end+1);audio=`<p class="sentence-timing">Matched speech: ${audioClock(match.start)}–${audioClock(match.end)}</p><audio controls preload="none" src="/screenplay/audio-clip.wav?start=${a.toFixed(3)}&amp;end=${b.toFixed(3)}" aria-label="Play sentence audio"></audio>`;}
  return `<div class="sentence-kind ${match.kind}">${sentenceKind(match)}</div><blockquote>${escapeHTML(match.text)}</blockquote><div class="sentence-source">Scene ${match.scene_id} · ${page}</div>${compact?'':`<p class="sentence-evidence">${escapeHTML(match.evidence)}</p>${audio}<div class="sentence-links"><button class="button secondary small" data-specific-script="${match.scene_id}">Open script scene</button><a class="button secondary small" href="/screenplay/source.pdf#page=${match.page_start}" target="_blank" rel="noopener">Check original page</a></div>`}`;
}
async function loadFrameSentence(frameId){
  const box=$('#frame-specific-sentence');if(!box)return;
  try{
    const data=await api(`/api/frames/${frameId}/script-sentences`);
    if(state.detail?.id!==frameId||$('#frame-specific-sentence')!==box)return;
    box.querySelector('div').innerHTML=data.ready?(data.matches.length?data.matches.slice(0,2).map(m=>`<article>${specificSentenceHTML(m)}</article>`).join(''):specificSentenceHTML(null)):'<p class="sentence-empty">Sentence trial is not available for this frame or needs rebuilding.</p>';
  }catch(error){if($('#frame-specific-sentence')===box)box.querySelector('div').textContent=error.message;}
}
async function searchFrameSentences(){
  const controller=new AbortController();frameSentenceState.controller?.abort();frameSentenceState.controller=controller;
  const target=$('#frame-sentence-results');target.setAttribute('aria-busy','true');
  try{
    const p=new URLSearchParams({kind:$('#frame-sentence-kind').value,page:frameSentenceState.page});
    const data=await api('/api/frame-sentences?'+p,{signal:controller.signal});
    setError('#frame-sentence-error');frameSentenceState.page=data.page;
    if(!data.ready){$('#frame-sentence-stats').textContent='Sentence trial is not built yet, or its source data has changed.';target.innerHTML='';$('#frame-sentence-prev').disabled=$('#frame-sentence-next').disabled=true;$('#frame-sentence-page').textContent='';return;}
    const s=data.summary;
    $('#frame-sentence-stats').textContent=`${s.matched_frames} / ${s.total_frames} frames have a specific sentence candidate · ${s.dialogue_frames} dialogue · ${s.action_candidate_frames} action · ${s.environment_candidate_frames} environment · ${s.unmatched_frames} unmatched. Types may overlap.`;
    target.innerHTML=data.items.map(f=>`<article class="frame-sentence-card"><button class="sentence-frame-image" data-sentence-frame="${f.id}" aria-label="Inspect sentence-linked frame at ${f.time_label}"><img src="/media/${f.id}/thumb" loading="lazy" alt="Film frame at ${f.time_label}"><span>${f.time_label}</span></button>${specificSentenceHTML(f.matches[0],true)}<button class="button secondary small" data-sentence-frame="${f.id}">Inspect frame &amp; sentence</button></article>`).join('')||'<p class="sentence-empty">No frames in this match type.</p>';
    $('#frame-sentence-page').textContent=`Page ${data.page} / ${data.pages||1} · ${data.total} frames`;
    $('#frame-sentence-prev').disabled=data.page<=1;$('#frame-sentence-next').disabled=data.page>=data.pages;
  }catch(error){if(error.name!=='AbortError')setError('#frame-sentence-error',error.message);}
  finally{if(frameSentenceState.controller===controller)target.removeAttribute('aria-busy');}
}
function bindFrameSentences(){
  $('#frame-sentence-browser').addEventListener('toggle',()=>{if($('#frame-sentence-browser').open)searchFrameSentences();});
  $('#frame-sentence-kind').onchange=()=>{frameSentenceState.page=1;searchFrameSentences();};
  $('#frame-sentence-prev').onclick=()=>{frameSentenceState.page--;searchFrameSentences();};
  $('#frame-sentence-next').onclick=()=>{frameSentenceState.page++;searchFrameSentences();};
  $('#frame-sentence-results').onclick=event=>{const b=event.target.closest('[data-sentence-frame]');if(b)openFrame(Number(b.dataset.sentenceFrame));};
  $('#detail-content').addEventListener('click',event=>{const b=event.target.closest('[data-specific-script]');if(b){closeDialog('#detail-dialog');openScriptScene(Number(b.dataset.specificScript));}});
}
