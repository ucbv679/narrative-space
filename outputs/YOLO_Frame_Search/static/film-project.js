'use strict';

const element = id => document.getElementById(id);
const base = location.pathname;
const time = seconds => [Math.floor(seconds/3600), Math.floor(seconds/60)%60, Math.floor(seconds)%60]
  .map(n=>String(n).padStart(2,'0')).join(':');

function add(tag,text,parent) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (parent) parent.append(node);
  return node;
}

async function loadProject() {
  const response=await fetch(base+'/data');
  if (!response.ok) throw new Error('Could not load film project.');
  const project=await response.json();
  document.title=project.title+' · Frame Index';
  element('project-title').textContent=project.title;
  element('film-time').textContent=time(project.duration);
  const gallery='/?dataset='+project.dataset_id+'&sort=time_asc';
  element('film-frames').href=gallery;
  element('film-script').href=base+'/screenplay.pdf';
  element('film-narrative').hidden=!project.narrative_space;
  if (project.narrative_space) element('film-narrative').href=project.narrative_space;
  element('film-review').hidden=base !== '/film-project/fight-club';
  element('audio-panel').hidden=project.audio_available === false;
  if (!element('audio-panel').hidden) {
    const language = {en:'English', yue:'Cantonese', cmn:'Mandarin'}[project.audio_language];
    element('audio-language').textContent = language ? language+' · Film time' : 'Film time';
    element('film-audio').src=base+'/original-audio.wav';
  }
  element('project-status').textContent=`${project.frame_count.toLocaleString()} indexed frames · ${project.detections_ready.toLocaleString()} with person detection`+
    (project.complete ? '' : ' · Extracting frames')+
    (project.last_story_sample == null ? '' : ' · Frame range '+time(project.first_story_sample ?? 0)+'–'+time(project.last_story_sample));
  const script=project.screenplay;
  if (!script) return;
  const frameEvidence = script.alignment_kind === 'frame_evidence';
  if (script.source) {
    const host = new URL(script.source).hostname.replace(/^www\./, '');
    const publisher = {'imsdb.com':'IMSDb', 'dailyscript.com':'Daily Script'}[host] || host;
    element('film-script').textContent='Open screenplay on '+publisher+' ↗';
    element('film-script').href=script.source;
    element('film-script').target='_blank';
    element('film-script').rel='noopener';
    element('screenplay-index').open=true;
    element('scene-filter-wrap').hidden=false;
    element('anchor-title').textContent='Screenplay scenes';
    const clueNote=element('script-clue-note');
    clueNote.hidden=true;
    if (script.anchors.length) {
      const clues=element('identity-clues');
      const details=add('details','',element('screenplay-index').parentElement);
      details.className='screenplay-index';
      add('summary','Dialogue matches to the film',details);
      clueNote.hidden=false;
      details.append(clueNote,clues);
    }
  }
  if (frameEvidence) {
    element('anchor-title').textContent = 'Screenplay and film locations';
    element('script-clue-note').textContent = 'Timed caption and frame evidence linked to pages of the dialogue transcript.';
    element('screenplay-index').open = true;
    element('scene-filter-wrap').hidden = false;
  }
  element('script-stats').textContent=`${script.scenes.length} indexed ${frameEvidence?'locations':'scenes'} · ${script.anchors.length} ${frameEvidence?'location references':'dialogue anchors'}`+
    (script.alignment_source ? ' · '+script.alignment_source : '');
  const sceneAnchors = new Map();
  for (const clue of script.anchors) {
    const article=add('article','',element('identity-clues'));
    add('h3',time(clue.time)+' · '+(frameEvidence?clue.heading:clue.speaker),article);
    if (frameEvidence) {
      if (clue.evidence_note) add('p',clue.evidence_note,article);
    } else {
      add('p',clue.heading,article);
      add('p','Scene candidates: '+clue.candidate_roles.join(', '),article);
    }
    const links=add('div','',article);
    if (clue.page) {
      const page=add('a','Script page '+clue.page,links);
      page.href=base+'/screenplay.pdf#page='+clue.page;
    }
    if (clue.frame_id) {
      if (!sceneAnchors.has(clue.scene)) sceneAnchors.set(clue.scene,clue);
      const frames=add('a','Nearby frames',links);
      const first=Math.max(0,Math.floor(clue.time-2));
      const last=Math.ceil(clue.time+3);
      frames.href=gallery+'&start='+encodeURIComponent(first)+'&end='+encodeURIComponent(last);
      const thumb=add('img','',article);
      thumb.alt='Film frame near '+time(clue.time);
      thumb.src='/media/'+clue.frame_id+'/thumb';
      thumb.loading='lazy';
    }
  }
  const sceneRows = script.scenes.map(scene => {
    const row=add('li','',element('film-scenes'));
    if (scene.page) {
      const link=add('a',scene.heading,row);
      link.href=base+'/screenplay.pdf#page='+scene.page;
      add('span',' · p. '+scene.page,row);
    } else {
      row.textContent=scene.heading;
      const anchor=sceneAnchors.get(scene.id);
      if (anchor) {
        add('span',' · ',row);
        const link=add('a',time(anchor.time),row);
        link.href=gallery+'&start='+Math.max(0,Math.floor(anchor.time-2))+'&end='+Math.ceil(anchor.time+3);
        link.setAttribute('aria-label','Browse frames near dialogue match at '+time(anchor.time));
      }
    }
    return {row, text:[scene.heading,...(scene.speakers || [])].join(' ').toLowerCase()};
  });
  element('scene-filter').addEventListener('input', event => {
    const words=event.currentTarget.value.toLowerCase().trim().split(/\s+/);
    for (const {row,text} of sceneRows) row.hidden=!words.every(word=>text.includes(word));
    element('scene-filter-empty').hidden=sceneRows.some(({row})=>!row.hidden);
  });
}
loadProject().catch(error=>{element('project-status').textContent=error.message;});
