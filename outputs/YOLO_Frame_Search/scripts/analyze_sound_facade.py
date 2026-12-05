"""Map the whole film mix to an architectural envelope in story order."""
import json
from pathlib import Path
import wave

import numpy as np
from scipy import ndimage, signal

APP = Path(__file__).resolve().parents[1]
AUDIO = APP/'data'/'screenplay'/'audio'
STEP = 4
FLASHBACK_START = 7200
FLASHBACK_END = 8400
CLIPS = [
    dict(node='03',title='First arrival',start=2240,end=2264),
    dict(node='07',title='Flashback return',start=8376,end=8400),
]

def read_profile():
    loudness, change, peak = [], [], []
    with wave.open(str(AUDIO/'film_16khz_mono.wav'),'rb') as wav:
        rate = wav.getframerate()
        assert wav.getnchannels()==1 and wav.getsampwidth()==2
        duration=wav.getnframes()/rate
        window=1024
        for start in range(0,int(duration),STEP):
            raw=np.frombuffer(wav.readframes(rate*STEP),dtype='<i2').astype(np.float32)/32768
            if not raw.size:
                break
            loudness.append(float(np.sqrt(np.mean(raw**2))))
            frames=np.lib.stride_tricks.sliding_window_view(raw,window)[::window//2]
            spectrum=np.log1p(np.abs(np.fft.rfft(frames*np.hanning(window)))*4)
            flux=np.maximum(np.diff(spectrum,axis=0),0).mean(axis=1)
            change.append(float(np.mean(flux)))
            index=int(np.argmax(flux))
            peak.append((start+(index+1)*(window//2)/rate,float(flux[index])))
    order=np.r_[np.arange(FLASHBACK_START//STEP,FLASHBACK_END//STEP),
                np.arange(FLASHBACK_START//STEP),np.arange(FLASHBACK_END//STEP,len(loudness))]
    def compress(values,sigma):
        curve=ndimage.gaussian_filter1d(np.log1p(np.asarray(values)[order]*90),sigma)
        low,high=np.quantile(curve,[.12,.95])
        return np.clip((curve-low)/max(high-low,1e-9),0,1)
    heights=compress(loudness,5)
    rhythm=compress(change,3)
    strongest=np.asarray([peak[i][1] for i in order])
    smoothed=ndimage.gaussian_filter1d(strongest,1.6)
    candidates,_=signal.find_peaks(smoothed,distance=85)
    upper=np.quantile(smoothed[candidates],.93)
    hits=[dict(fraction=round((int(i)+.5)/len(order),6),time=round(peak[order[i]][0],2),
               strength=round(float(min(1,smoothed[i]/upper)),3)) for i in candidates]
    return dict(duration=duration,source='original_mix',order='story',bin_seconds=STEP,clips=CLIPS,
        bands=np.round(np.column_stack((heights,rhythm)),4).tolist(), hits=hits)

profile=read_profile()
(AUDIO/'sound_facade_trial.json').write_text(json.dumps(profile,separators=(',',':')))
print(f"{len(profile['bands'])} bins across {profile['duration']:.2f}s; {len(profile['hits'])} candidate wall openings.")
