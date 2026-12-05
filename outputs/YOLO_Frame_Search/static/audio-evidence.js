'use strict';
function audioClock(value){const s=Math.max(0,Math.floor(value));return [Math.floor(s/3600),Math.floor(s/60)%60,s%60].map(n=>String(n).padStart(2,'0')).join(':');}
function scriptAudioEvidence(scene,compact=false){
  if(!scene.audio_match_count)return '';
  if(compact)return `<p class="audio-support-badge">${scene.audio_match_count} audio phrase ${scene.audio_match_count===1?'match':'matches'} · automatic evidence</p>`;
  return `<details class="audio-evidence"><summary>Audio ↔ script evidence · ${scene.audio_match_count} phrase matches</summary><p>English speech recognized locally, without script prompts. Phrase timing supports the correspondence; it does not confirm whole-scene boundaries.</p>${(scene.audio_matches||[]).slice(0,6).map(m=>{
    const a=Math.max(0,m.start-1),b=Math.min(m.end+1,a+30);
    return `<article><div class="audio-evidence-heading"><strong>${audioClock(m.start)}–${audioClock(m.end)}</strong><span>Script PDF p. ${m.page} · automatic phrase match</span></div><label>Script OCR · normalized</label><blockquote>${escapeHTML(m.script_text)}</blockquote><label>Audio transcription · normalized</label><blockquote>${escapeHTML(m.audio_text)}</blockquote><audio controls preload="none" src="/screenplay/audio-clip.wav?start=${a.toFixed(3)}&amp;end=${b.toFixed(3)}" aria-label="Play film dialogue at ${audioClock(m.start)}"></audio></article>`;
  }).join('')}</details>`;
}
async function refreshAudioStatus(){
  const box=$('#script-audio-status');if(!box)return;
  try{
    const data=await api('/api/transcription-status');
    if(data.status==='complete')box.innerHTML=`<strong>Local audio transcription complete</strong><span>${data.supported_scenes?`${data.supported_scenes} scenes with audio evidence · ${data.phrase_matches} phrase matches`:'Script phrase alignment is being prepared.'}</span><a href="/screenplay/transcript.srt">Download English SRT</a><a href="/screenplay/transcript.txt">Read transcript</a>`;
    else if(data.status==='running')box.textContent=`Local audio transcription · ${audioClock(data.through_seconds||0)} processed · part ${data.chunk||0} / ${data.total_chunks||17}`;
    else box.textContent='Local audio transcription is not available yet.';
  }catch(error){box.textContent='Audio transcription status is unavailable.';}
}
