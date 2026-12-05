"""Audit full-film timeline, crops, imports and preservation of the original pilot."""
import sys,json,math,time,hashlib
from pathlib import Path
APP=Path(__file__).resolve().parents[1];sys.path.insert(0,str(APP));sys.path.insert(0,str(APP/'scripts'))
from database import Store,now
from full_movie_faces import save
import shot_review


def verify():
    start=time.monotonic();root=shot_review.FULL_ROOT
    manifest=json.loads((root/'manifest.json').read_text())
    if manifest['status']!='complete':raise ValueError('Whole-film generation has not completed yet.')
    segments=sorted(manifest['segments'],key=lambda s:s['start'])
    assert len(segments)==manifest['total_segments']
    assert segments[0]['start']==0 and segments[-1]['end']==manifest['end']
    assert all(a['end']==b['start'] for a,b in zip(segments,segments[1:]))
    seen_mappings=set();raw_tracks=0;samples=0;crop_count=0;mapping_count=0;max_gap=0;stale_mappings=0
    store=Store()
    with store.connect() as c:
        c.execute('BEGIN')
        db={r['track_key']:dict(r) for r in c.execute('SELECT * FROM shot_tracks')}
        active={r['id']:r['active_run_id'] for r in c.execute('SELECT id,active_run_id FROM frames WHERE dataset_id=1')}
        for segment in segments:
            path=shot_review.ROOT if segment['pilot'] else root/'segments'/segment['id']
            shots={r['id']:r for r in json.loads((path/'shots.json').read_text())}
            tracks=json.loads((path/'tracks.json').read_text());assert len(tracks)==segment['summary']['tracks']
            assert (path/'preview.mp4').stat().st_size>0
            for track in tracks:
                raw_tracks+=1;key=track['key'] if segment['pilot'] else segment['id']+'_'+track['key']
                assert key in db,f'Track not imported: {key}'
                meta=json.loads(db[key]['metadata']);source_samples=track['samples'];assert source_samples
                assert len(meta['samples'])==len(source_samples)
                cut=shots[track['shot_id']];previous=None
                for s,imported in zip(source_samples,meta['samples']):
                    samples+=1;t=s['time'];assert segment['start']<=t<segment['end']
                    assert cut['start']-.001<=t<cut['end']+.001
                    if previous is not None:
                        assert t>previous;max_gap=max(max_gap,t-previous)
                    previous=t
                    assert all(math.isfinite(v) for v in s['box']+s['video_box'])
                    x,y,x2,y2=s['video_box'];assert 0<=x<x2<=960 and 0<=y<y2<=350
                    crop=path/s['crop'];assert crop.is_file() and crop.stat().st_size>0,f'Missing crop: {crop}'
                    crop_count+=1
                    prefix='' if segment['pilot'] else 'segments/'+segment['id']+'/'
                    assert imported=={**s,'crop':prefix+s['crop']},f'Imported sample differs: {key}'
                    mapping=s.get('mapping')
                    if mapping:
                        detection=mapping['detection_id'];assert detection not in seen_mappings,f'Duplicate source box: {detection}'
                        seen_mappings.add(detection);mapping_count+=1
                        assert .45<=mapping['iou']<=1.000001
                        if active.get(mapping['frame_id'])!=mapping['run_id']:stale_mappings+=1
        before=json.loads((root/'before_review_state.json').read_text())
        assert all(r['track_key'] in db and db[r['track_key']]['id']==r['id'] and db[r['track_key']]['metadata']==r['metadata'] for r in before['tracks'])
        digest=hashlib.sha256(json.dumps([list(r) for r in c.execute('SELECT * FROM detections ORDER BY id')]).encode()).hexdigest()
        expected=c.execute('SELECT COUNT(*) FROM frames WHERE dataset_id=1 AND time_seconds>=0 AND time_seconds<?',(manifest['end'],)).fetchone()[0]
        assert sum(r['summary']['existing_library_frames'] for r in segments)==expected
    assert mapping_count==manifest['summary']['mapped_library_boxes']
    result={'verified_at':now(),'timeline_contiguous':True,'start':0,'end':manifest['end'],'segments':len(segments),
        'shots':manifest['summary']['shots'],'raw_tracks':raw_tracks,'tracked_person_samples':samples,'crop_files_verified':crop_count,
        'dense_movie_samples':manifest['summary']['dense_samples'],'library_frames_covered':expected,'unique_mapped_library_boxes':mapping_count,
        'stale_source_versions':stale_mappings,'original_pilot_track_ids_and_metadata_preserved':True,
        'detection_data_unchanged_since_start':digest==before['detections_sha256'],'largest_track_gap_seconds':round(max_gap,3),
        'elapsed_seconds':round(time.monotonic()-start,2),'note':'Tracks can contain gaps or identity switches; counts measure coverage, not recognition accuracy.'}
    save(root,'verification_full.json',result);print(json.dumps(result,indent=2))
    return result


if __name__=='__main__':verify()
