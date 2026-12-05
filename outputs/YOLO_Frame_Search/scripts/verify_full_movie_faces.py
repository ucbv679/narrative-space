"""Verify complete scan coverage, embeddings, review provenance and applied changes."""
import argparse,json,sqlite3,sys
from pathlib import Path
APP=Path(__file__).resolve().parents[1];sys.path.insert(0,str(APP));sys.path.insert(0,str(APP/'scripts'))
from database import Store
from propagate_reviewed import is_reference,is_target


def verify(out):
    import numpy as np
    snapshot=json.loads((out/'snapshot.json').read_text());summary=json.loads((out/'summary.json').read_text())
    rows={r['id']:r for r in snapshot['rows']};seen=set();face_count=0;associations=0;max_norm_error=0
    for frame in snapshot['frames']:
        fid=frame['id'];record=json.loads((out/'frames'/f'{fid}.json').read_text())
        assert record['frame_id']==fid
        with np.load(out/'frames'/f'{fid}.npz') as cache:
            v=cache['vectors'];assert v.shape==(len(record['faces']),512) and np.isfinite(v).all()
            if len(v):max_norm_error=max(max_norm_error,float(np.abs(np.linalg.norm(v,axis=1)-1).max()))
        assert len(set(record['associations'].values()))==len(record['associations'])
        for i,n in record['associations'].items():
            assert rows[int(i)]['frame_id']==fid and 0<=n<len(record['faces'])
        for i in record['body_states']:
            assert int(i) not in seen and rows[int(i)]['frame_id']==fid
            seen.add(int(i))
        for n in range(len(record['faces'])):assert (out/'faces'/f'{fid}_{n}.jpg').is_file()
        face_count+=len(record['faces']);associations+=len(record['associations'])
    assert seen==set(rows) and max_norm_error<1e-4
    assert face_count==summary['detected_faces'] and associations==summary['associated_person_boxes']
    proposals=json.loads((out/'proposals.json').read_text());keys=set()
    excluded=set(summary.get('excluded_low_quality_reference_ids',[]))
    for p in proposals:
        assert is_target(p['before']) and is_reference(p['reference'])
        assert p['reference']['role']==p['role'] and p['reference_id']!=p['id']
        assert p['reference_id'] not in excluded
        if p['method']=='reviewed_near_identical_v2':
            assert p['clip_similarity']>=.98 and p['clip_margin']>=.06 and p['time_gap']<=8 and p['iou']>=.65 and p['pixel_error']<=.045
        else:assert p['face_similarity']>=.60 and p['face_margin']>=.15
        key=(p['before']['frame_id'],p['role'],p['id'] if p['role']=='I' else None)
        assert key not in keys;keys.add(key)
    report={'complete_frame_coverage':len(snapshot['frames']),'all_active_person_boxes_accounted_for':len(seen),'detected_faces':face_count,
            'associated_person_boxes':associations,'maximum_embedding_norm_error':max_norm_error,'valid_proposals':len(proposals),
            'unique_face_per_body_associations':True,'only_reviewed_references':True}
    if (out/'applied.json').exists():
        applied=json.loads((out/'applied.json').read_text())['applied_ids']
        reconciled=json.loads((out/'reconciled.json').read_text())['applied_ids'] if (out/'reconciled.json').exists() else []
        before=sqlite3.connect(out/'before_apply.sqlite3');before.row_factory=sqlite3.Row
        old={r['id']:dict(r) for r in before.execute('SELECT * FROM detections')}
        with Store().connect() as c:
            current={r['id']:dict(r) for r in c.execute('SELECT * FROM detections')}
            changed={i for i in old if old[i]!=current[i]}
            assert changed==set(applied)|set(reconciled)
            methods={p['id']:p['method'] for p in proposals}
            for i in applied:assert old[i]['role']=='U' and current[i]['status']=='automatic_role_match' and current[i]['method']==methods[i]
            for i in reconciled:assert old[i]['status'] in ('automatic_role_match','automatic_role_proposal') and current[i]['status']=='automatic_role_match'
            reviewed_runs={r[0] for r in before.execute('SELECT id FROM detection_runs WHERE reviewed=1')}
            protected=[i for i,r in old.items() if r['rejected'] or r['run_id'] in reviewed_runs or r['status'] in ('manual_reviewed','user_reviewed','manual_uncertain')]
            assert all(old[i]==current[i] for i in protected)
            assert [tuple(r) for r in before.execute('SELECT * FROM detection_runs ORDER BY id')]==[tuple(r) for r in c.execute('SELECT * FROM detection_runs ORDER BY id')]
            query="SELECT * FROM frame_roles WHERE source!='automatic_box_proposal' ORDER BY frame_id,role"
            assert [tuple(r) for r in before.execute(query)]==[tuple(r) for r in c.execute(query)]
            report.update(applied_suggestions=len(applied),reconciled_old_automatic_identities=len(reconciled),protected_detections_unchanged=len(protected),only_expected_detections_changed=True,review_flags_and_human_presence_preserved=True,database_integrity=c.execute('PRAGMA integrity_check').fetchone()[0])
    (out/'verification.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',required=True,type=Path);verify(p.parse_args().out)
