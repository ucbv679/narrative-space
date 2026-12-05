"""Separate the two threshold clips with the official multilingual BandIt v2 checkpoint."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch
import wave

import imageio_ffmpeg
import numpy as np

APP = Path(__file__).resolve().parents[1]
AUDIO = APP/'data'/'screenplay'/'audio'
OUT = AUDIO/'bandit_v2_trial'
CHECKPOINT = AUDIO/'models'/'bandit-v2'/'checkpoint-multi.ckpt'
DIGEST = 'abcfccf65446752a057f4a302c941479a54b7560ebf8d7bca039d2ea98e64cfc'
RATE = 48000
CLIPS = [('first_arrival',2240,2264),('flashback_return',8376,8400)]

def extract(movie, start, duration):
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    data = subprocess.check_output([
        ffmpeg, '-v','error','-ss',str(start),'-i',str(movie),'-t',str(duration),
        '-map','0:a:0','-vn','-ac','2','-ar',str(RATE),'-f','f32le','-c:a','pcm_f32le','pipe:1',
    ])
    return np.frombuffer(data,dtype='<f4').reshape(-1,2).T.copy()

def wav(path, samples):
    raw = np.rint(np.clip(samples.T,-1,32767/32768)*32768).astype('<i2')
    temp = path.with_suffix('.wav.partial')
    with wave.open(str(temp),'wb') as target:
        target.setparams((2,2,RATE,0,'NONE','not compressed'))
        target.writeframes(raw.tobytes())
    temp.replace(path)

def rms(values):
    energy = float(np.mean(np.square(values,dtype=np.float64)))
    return round(10*np.log10(max(energy,1e-12)),2)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('movie',type=Path)
    parser.add_argument('--runtime',type=Path,required=True,help='Checkout of openmirlab/bandit-infer.')
    parser.add_argument('--hop',type=float,choices=(1.0,4.0),default=1.0)
    parser.add_argument('--threads',type=int,default=min(6,os.cpu_count() or 1))
    parser.add_argument('--output',type=Path,default=OUT)
    args = parser.parse_args()
    sys.path.insert(0,str(args.runtime/'src'))
    import torch
    from bandit_infer import BanditSession

    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(2)
    args.output.mkdir(parents=True,exist_ok=True)
    revision = subprocess.check_output(['git','-C',str(args.runtime),'rev-parse','HEAD'],text=True).strip()
    report = dict(model='BandIt v2 multilingual', official_checkpoint_sha256=DIGEST,
                  runtime_revision=revision,sample_rate=RATE,hop_seconds=args.hop,clips=[])
    session = BanditSession('v2-multi',device='cpu',checkpoint_path=CHECKPOINT,
                            checkpoint_sha256=DIGEST)
    if torch.__version__.startswith('2.2.') and sys.version_info >= (3,12):
        # This runtime requests disable=True, but Torch 2.2 still checks Python
        # compatibility before returning the uncompiled module.
        def eager(module, *, disable=False):
            if not disable:
                raise RuntimeError('Unexpected compilation request')
            return module
        with patch.object(torch,'compile',eager):
            session.load()
    with session:
        if args.hop != 1.0:
            from bandit_infer._v2.inference import StandardTensorChunkedInferenceHandler
            session._runtime.handler = StandardTensorChunkedInferenceHandler(
                chunk_size_seconds=8.0,hop_size_seconds=args.hop,
                inference_batch_size=1,fs=RATE,
            ).eval()
        for name,start,end in CLIPS:
            t0=time.monotonic()
            folder=args.output/name
            folder.mkdir(exist_ok=True)
            mixed=extract(args.movie,start,end-start)
            assert mixed.shape == (2,(end-start)*RATE)
            wav(folder/'original.wav',mixed)
            print(f'{name}: starting separation of {end-start}s stereo',flush=True)
            stems=session.infer(mixed,sample_rate=RATE)
            assert set(stems)=={'speech','music','effects'}
            assert all(values.shape==mixed.shape and np.isfinite(values).all() for values in stems.values())
            combined=stems['music']+stems['effects']
            peak=max(float(np.max(np.abs(values))) for values in [*stems.values(),combined])
            gain=min(1,.999/max(peak,1e-6))
            for stem,values in stems.items():
                wav(folder/f'{stem}.wav',values*gain)
            wav(folder/'music_and_effects.wav',combined*gain)
            runtime=round(time.monotonic()-t0,1)
            reconstruction=sum(stems.values())
            metrics = {
                'original':rms(mixed),
                **{stem:rms(values) for stem,values in stems.items()},
                'music_and_effects':rms(combined),
                'reconstruction_residual':rms(mixed-reconstruction),
            }
            report['clips'].append(dict(name=name,start=start,end=end,
                 processing_seconds=runtime,export_stem_gain=gain,rms_dbfs=metrics))
            (args.output/'separation_report.json').write_text(json.dumps(report,indent=2)+'\n')
            print(f'{name}: all five WAV files saved in {runtime:.1f}s; RMS {metrics}',flush=True)

if __name__=='__main__':
    main()
