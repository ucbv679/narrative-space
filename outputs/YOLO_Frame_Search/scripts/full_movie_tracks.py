"""Resume full-film shot tracking in bounded segments, preserving all annotations."""
import sys,os,json,math,time,subprocess,sqlite3,hashlib
from pathlib import Path
APP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(APP));sys.path.insert(0,str(APP/'scripts'))
from database import Store,now
from full_movie_faces import save
import shot_review

ROOT=shot_review.FULL_ROOT
END=10064.64


def plan():
    ranges=[];start=0
    while start<5700:
        end=min(start+480,5700);ranges.append((start,end));start=end
    ranges.append((5700,6180))
    start=6180
    while start<END:
        end=min(start+480,END);ranges.append((start,end));start=end
    return [{'id':f'{int(a):06d}_{math.ceil(b):06d}','start':a,'end':b,'pilot':a==5700} for a,b in ranges]


def run():
    ROOT.mkdir(parents=True,exist_ok=True);(ROOT/'segments').mkdir(exist_ok=True)
    store=Store();shot_review.initialise(store)
    backup=ROOT/'before_full_tracks.sqlite3'
    if not backup.exists():
        with store.connect() as c:
            with sqlite3.connect(backup) as out:c.backup(out)
            save(ROOT,'before_review_state.json',{'created_at':now(),'tracks':[dict(r) for r in c.execute('SELECT * FROM shot_tracks ORDER BY id')],
                'detections_sha256':hashlib.sha256(json.dumps([list(r) for r in c.execute('SELECT * FROM detections ORDER BY id')]).encode()).hexdigest()})
    pidfile=ROOT/'process.pid';pidfile.write_text(str(os.getpid()))
    segments=plan();started=time.monotonic();finished=[]
    def publish(status,active=None,error=None):
        summaries=[r['summary'] for r in finished]
        summary={key:sum(r.get(key,0) for r in summaries) for key in ['shots','tracks','long_tracks','short_tracks','dense_samples','mapped_library_boxes','library_boxes_in_scope','existing_library_frames']}
        summary.update(start=0,end=END,sample_fps=4,identity_changes=0)
        data={'status':status,'start':0,'end':END,'updated_at':now(),'elapsed_seconds':round(time.monotonic()-started,1),
            'active_segment':active,'completed_segments':len(finished),'total_segments':len(segments),
            'completed_seconds':sum(r['end']-r['start'] for r in finished),'segments':finished,'summary':summary}
        if error:data['error']=str(error)
        save(ROOT,'manifest.json',data);print(json.dumps({k:v for k,v in data.items() if k not in ('segments','summary')}),flush=True)
    # Publish the reused pilot immediately, retaining its existing review and split IDs.
    pilot=next(r for r in segments if r['pilot']);pilot={**pilot,'summary':json.loads((shot_review.ROOT/'summary.json').read_text())}
    finished.append(pilot);publish('running')
    try:
        for segment in segments:
            if segment['pilot']:continue
            out=ROOT/'segments'/segment['id'];out.mkdir(exist_ok=True)
            complete=out/'summary.json'
            if not complete.exists():
                publish('running',segment['id'])
                cmd=[sys.executable,str(APP/'scripts/build_shot_pilot.py'),'--start',str(segment['start']),'--end',str(segment['end']),
                    '--out',str(out),'--model',str(APP/'data/tracking_model/yolo26n_352.onnx')]
                with (out/'process.log').open('a') as log:
                    child=subprocess.Popen(cmd,cwd=APP,stdout=log,stderr=subprocess.STDOUT)
                    code=child.wait()
                if code:raise RuntimeError(f"Segment {segment['id']} failed ({code}); see its process.log. Rerun to resume.")
            shot_review.import_segment(store,out,segment['id'])
            finished.append({**segment,'summary':json.loads(complete.read_text())});publish('running')
        # Confirm the timeline is completely covered, including the original pilot.
        ordered=sorted(finished,key=lambda r:r['start'])
        assert ordered[0]['start']==0 and ordered[-1]['end']==END
        assert all(a['end']==b['start'] for a,b in zip(ordered,ordered[1:]))
        with store.connect() as c:
            expected_frames=c.execute('SELECT COUNT(*) FROM frames WHERE dataset_id=1 AND time_seconds>=0 AND time_seconds<?',(END,)).fetchone()[0]
            assert sum(r['summary']['existing_library_frames'] for r in ordered)==expected_frames
            before=json.loads((ROOT/'before_review_state.json').read_text())
            missing=[r['id'] for r in before['tracks'] if not c.execute('SELECT 1 FROM shot_tracks WHERE id=? AND track_key=?',(r['id'],r['track_key'])).fetchone()]
            assert not missing
            unchanged=before['detections_sha256']==hashlib.sha256(json.dumps([list(r) for r in c.execute('SELECT * FROM detections ORDER BY id')]).encode()).hexdigest()
        save(ROOT,'verification.json',{'verified_at':now(),'timeline_contiguous':True,'start':0,'end':END,'segments':len(ordered),
            'original_track_ids_preserved':True,'detection_data_unchanged_since_start':unchanged,
            'note':'Processing only appends track metadata. User review during generation may change the detection checksum.'})
        publish('complete')
    except BaseException as e:
        publish('failed',segment['id'] if 'segment' in locals() else None,e);raise
    finally:pidfile.unlink(missing_ok=True)


if __name__=='__main__':run()
