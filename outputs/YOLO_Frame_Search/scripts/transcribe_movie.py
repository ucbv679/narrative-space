"""Local, resumable film transcription. No script prompts are fed to the recognizer."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time
import wave

APP=Path(__file__).resolve().parents[1]
ROOT=APP/'data/screenplay/audio'


def atomic_json(path,data):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(data,ensure_ascii=False,indent=2));temp.replace(path)


def srt_time(seconds):
    ms=max(0,round(seconds*1000));h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);s,ms=divmod(ms,1000)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'


def export(out,manifest):
    chunks=[]
    for file in sorted((out/'chunks').glob('*.json')):
        chunk=json.loads(file.read_text())
        if chunk.get('signature')==manifest['signature']:chunks.append(chunk)
    segments=sorted([s for c in chunks for s in c['segments']],key=lambda s:(s['start'],s['end']))
    clean=[]
    for segment in segments:
        # Only drop duplicate decoder output overlapping in time, never repeated later dialogue.
        if clean and segment['start']<clean[-1]['end'] and segment['text'].strip().lower()==clean[-1]['text'].strip().lower():continue
        segment['id']=len(clean)+1;clean.append(segment)
    cues=[]
    for segment in clean:
        group=[]
        for word in segment.get('words',[]):
            if group and word['start']-group[-1]['end']>1.2:
                cues.append({'start':group[0]['start'],'end':group[-1]['end'],'text':''.join(w['word'] for w in group).strip()});group=[]
            group.append(word)
            text=''.join(w['word'] for w in group).strip()
            if word['end']-group[0]['start']>=5 or len(text)>=80 or (len(group)>=3 and text.endswith(('.','?','!'))):
                cues.append({'start':group[0]['start'],'end':group[-1]['end'],'text':text});group=[]
        if group:cues.append({'start':group[0]['start'],'end':group[-1]['end'],'text':''.join(w['word'] for w in group).strip()})
    cues=[c for c in cues if c['text'] and c['end']>c['start']]
    for i,cue in enumerate(cues,1):cue['id']=i
    result={**manifest,'completed_chunks':len(chunks),'segments':clean,'subtitle_cues':len(cues)}
    atomic_json(out/'transcript.json',result)
    (out/'film_transcript.srt').write_text('\n\n'.join(f"{s['id']}\n{srt_time(s['start'])} --> {srt_time(s['end'])}\n{s['text'].strip()}" for s in cues)+'\n',encoding='utf-8')
    (out/'film_transcript.txt').write_text('\n'.join(f"[{srt_time(s['start']).replace(',', '.')} – {srt_time(s['end']).replace(',', '.')}] {s['text'].strip()}" for s in cues)+'\n',encoding='utf-8')
    return len(clean)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--audio',type=Path,default=ROOT/'film_16khz_mono.wav')
    parser.add_argument('--start',type=float,default=0)
    parser.add_argument('--end',type=float)
    parser.add_argument('--chunk',type=int,default=600)
    parser.add_argument('--output',type=Path,default=ROOT/'transcription_v1')
    parser.add_argument('--threads',type=int,default=6)
    args=parser.parse_args()
    import numpy as np
    from faster_whisper import WhisperModel,BatchedInferencePipeline
    audio=args.audio
    with wave.open(str(audio),'rb') as wav:
        rate=wav.getframerate();duration=wav.getnframes()/rate
        assert rate==16000 and wav.getnchannels()==1 and wav.getsampwidth()==2
    stop=min(args.end if args.end is not None else duration,duration)
    if not 0<=args.start<stop:raise ValueError('Invalid transcription range.')
    out=args.output;out.mkdir(parents=True,exist_ok=True);(out/'chunks').mkdir(exist_ok=True)
    config={'audio_size':audio.stat().st_size,'audio_mtime_ns':audio.stat().st_mtime_ns,
            'start':args.start,'end':stop,'chunk':args.chunk,'model':'base.en','compute':'int8',
            'language':'en','beam_size':3,'batch_size':8,'word_timestamps':True,
            'engine':'faster-whisper','script_prompt':False}
    signature=hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()
    count=int(np.ceil((stop-args.start)/args.chunk))
    manifest={**config,'signature':signature,'duration':duration,'expected_chunks':count,
              'status':'running','note':'Automatic audio transcription; wording and timestamps may contain errors.'}
    atomic_json(out/'manifest.json',manifest)
    model=WhisperModel(str(ROOT/'models/base.en'),device='cpu',compute_type='int8',cpu_threads=args.threads,num_workers=1,local_files_only=True)
    pipeline=BatchedInferencePipeline(model=model)
    begin=time.monotonic()
    for index in range(count):
        a=args.start+index*args.chunk;b=min(a+args.chunk,stop)
        file=out/'chunks'/f'{index:03}.json'
        if file.is_file() and json.loads(file.read_text()).get('signature')==signature:
            print(f'Resumed {index+1}/{count}',flush=True);continue
        offset=max(args.start,a-3);finish=min(stop,b+3)
        with wave.open(str(audio),'rb') as wav:
            wav.setpos(round(offset*rate));raw=wav.readframes(round((finish-offset)*rate))
        samples=np.frombuffer(raw,dtype=np.int16).astype(np.float32)/32768
        print(f'Transcribing chunk {index+1}/{count}: {srt_time(a)}–{srt_time(b)}',flush=True)
        atomic_json(out/'progress.json',{'status':'running','chunk':index+1,'total_chunks':count,
                    'through_seconds':a,'elapsed_seconds':round(time.monotonic()-begin)})
        segments,info=pipeline.transcribe(samples,language='en',task='transcribe',batch_size=8,
            beam_size=3,temperature=0,word_timestamps=True,condition_on_previous_text=False,
            vad_filter=True,vad_parameters={'min_silence_duration_ms':500,'speech_pad_ms':250},
            hallucination_silence_threshold=2)
        result=[]
        for s in segments:
            start,end=s.start+offset,s.end+offset
            if not a<=(start+end)/2<b:continue
            words=[{'start':round(w.start+offset,3),'end':round(w.end+offset,3),
                    'word':w.word,'probability':round(w.probability,4)} for w in s.words or []]
            result.append({'start':round(start,3),'end':round(end,3),'text':s.text.strip(),
                'avg_logprob':round(s.avg_logprob,4),'no_speech_prob':round(s.no_speech_prob,4),
                'words':words,'chunk':index})
        atomic_json(file,{'signature':signature,'start':a,'end':b,'segments':result})
        n=export(out,manifest)
        print(f'Completed chunk {index+1}/{count}: {len(result)} segments; {n} total; elapsed {time.monotonic()-begin:.1f}s',flush=True)
    manifest['status']='complete';atomic_json(out/'manifest.json',manifest)
    n=export(out,manifest)
    atomic_json(out/'progress.json',{'status':'complete','through_seconds':stop,'total_chunks':count,'segments':n,'elapsed_seconds':round(time.monotonic()-begin)})
    print(f'COMPLETE: {n} segments in {time.monotonic()-begin:.1f}s',flush=True)


if __name__=='__main__':main()
