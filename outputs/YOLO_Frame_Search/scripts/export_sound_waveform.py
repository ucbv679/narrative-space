"""Summarize the exact audio served by the full-film player into display peaks."""
import json
from pathlib import Path
import wave

import numpy as np

APP = Path(__file__).resolve().parents[1]
META = APP/'static'/'narrative-space'/'study.json'
AUDIO = APP/'data'/'screenplay'/'audio'/'film_16khz_mono.wav'
BINS = 1536

def display_peaks():
    with wave.open(str(AUDIO),'rb') as source:
        assert source.getsampwidth()==2 and source.getnchannels()==1
        total=source.getnframes()
        ends=[i*total//BINS for i in range(BINS+1)]
        peaks=[]
        for a,b in zip(ends,ends[1:]):
            samples=np.frombuffer(source.readframes(b-a),dtype='<i2')
            # Compress the scale for visual legibility without modifying playback.
            high=max(0,int(samples.max()))/32768
            low=max(0,-int(samples.min()))/32768
            peaks.append([round(255*high**.58),round(255*low**.58)])
        assert source.tell()==total
        return dict(duration=total/source.getframerate(),peaks=peaks,
                    flashback=[7200,8400])

study=json.loads(META.read_text())
study['sound_waveform']=display_peaks()
assert study['sound_waveform']['duration']==study['sound_info']['duration']
pending=META.with_suffix('.new')
pending.write_text(json.dumps(study,separators=(',',':'))+'\n')
pending.replace(META)
