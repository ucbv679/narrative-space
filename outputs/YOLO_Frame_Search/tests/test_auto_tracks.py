import json,unittest,sys
from pathlib import Path
from unittest.mock import patch
import test_track_groups as fixture
import auto_tracks as auto
import track_groups as tg
import shot_review as shots
from groups import current


class AutoTrackTests(unittest.TestCase):
    def setUp(self):
        fixture.TrackGroupTests.setUp(self);auto.initialise(self.store);auto.set_enabled(self.store,True)
        with self.store.connect() as c:
            for i in (1,2):
                d=json.loads(c.execute('SELECT detail FROM track_matches WHERE track_id=?',(i,)).fetchone()[0])
                ids=[1,2] if i==1 else [3]
                d.update(score=.85,margin=.4,votes=[{'role':'A','score':.85,'margin':.4,'frame_id':j,'detection_id':j,'reference_id':4,'time':5700+j*2} for j in ids],queries=[current(c,j) for j in ids])
                c.execute('UPDATE track_matches SET detail=? WHERE track_id=?',(json.dumps(d),i))
    def tearDown(self):fixture.TrackGroupTests.tearDown(self)
    def boxes(self):
        with self.store.connect() as c:return [current(c,i) for i in (1,2,3,4)]

    def test_auto_labels_are_not_human_references_and_undo_is_exact(self):
        before=self.boxes();r=auto.apply(self.store);self.assertEqual((r['tracks'],r['boxes']),(1,2))
        after=self.boxes();self.assertEqual(after[0]['status'],'automatic_role_match');self.assertEqual(after[0]['method'],'reviewed_face_track_auto_v1')
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
        from propagate_reviewed import is_reference
        self.assertFalse(tg.reference(after[0]));self.assertFalse(is_reference(after[0]));self.assertFalse(shots.human(after[0]))
        self.assertEqual(before[2:],after[2:]);self.assertEqual(shots.detail(self.store,1)['status'],'auto_labeled')
        auto.undo(self.store,r['run_id']);self.assertEqual(before,self.boxes());self.assertFalse(auto.enabled(self.store))
        self.assertEqual(shots.detail(self.store,1)['status'],'pending')

    def test_strict_policy_rejects_single_view_mixed_votes_and_low_scores(self):
        with self.store.connect() as c:d=json.loads(c.execute('SELECT detail FROM track_matches WHERE track_id=1').fetchone()[0])
        self.assertTrue(auto.strict_match(d))
        self.assertFalse(auto.strict_match({**d,'votes':d['votes'][:1]}))
        bad=[dict(v) for v in d['votes']];bad[1]['role']='B';self.assertFalse(auto.strict_match({**d,'votes':bad}))
        self.assertFalse(auto.strict_match({**d,'votes':[{**v,'score':.68} for v in d['votes']]}))

    def test_manual_labels_and_exclusions_are_preserved(self):
        self.store.patch_detection(1,{'role':'A'});self.store.patch_detection(3,{'rejected':True})
        with self.store.connect() as c:
            text=json.dumps(self.meta);c.execute('UPDATE shot_tracks SET metadata=? WHERE id=1',(text,))
            c.execute('UPDATE track_matches SET metadata_hash=? WHERE track_id=1',(tg.metadata_hash(text),))
        before=self.boxes();r=auto.apply(self.store)
        self.assertEqual(r['boxes'],1);self.assertEqual(before[0],self.boxes()[0]);self.assertEqual(before[2],self.boxes()[2])

    def test_reviewed_conflicts_and_duplicate_boxes_are_skipped(self):
        self.store.patch_detection(1,{'role':'B'});before=self.boxes()
        self.assertEqual(auto.apply(self.store)['tracks'],0);self.assertEqual(before,self.boxes())
        self.store.patch_detection(1,{'role':'A'})
        with self.store.connect() as c:c.execute("INSERT INTO detections(run_id,class_name,role,x1,y1,x2,y2,status) VALUES (2,'person','A',200,200,400,500,'automatic_role_match')")
        self.assertEqual(auto.apply(self.store)['tracks'],0)

    def test_idempotent_and_separate_automatic_queue(self):
        auto.apply(self.store);self.assertEqual(auto.apply(self.store)['tracks'],0)
        with patch.object(shots,'initialise'):
            self.assertEqual(shots.listing(self.store,{'status':'automatic','short':'1'})['total'],1)
            self.assertTrue(all(r['id']!=1 for r in shots.listing(self.store,{'short':'1'})['items']))

    def test_undo_does_not_overwrite_later_human_changes(self):
        r=auto.apply(self.store);self.store.patch_detection(1,{'role':'B'})
        with self.assertRaises(ValueError):auto.undo(self.store,r['run_id'])
        self.assertEqual(self.boxes()[0]['role'],'B')

    def test_auto_keeps_independent_human_frame_presence(self):
        with self.store.connect() as c:c.execute("INSERT INTO frame_roles VALUES (1,'B','user_box_assignment')")
        r=auto.apply(self.store)
        with self.store.connect() as c:self.assertEqual(c.execute("SELECT source FROM frame_roles WHERE frame_id=1 AND role='B'").fetchone()[0],'user_box_assignment')
        auto.undo(self.store,r['run_id'])
        with self.store.connect() as c:self.assertEqual([tuple(r) for r in c.execute('SELECT role,source FROM frame_roles WHERE frame_id=1')],[('B','user_box_assignment')])

    def test_both_queues_accepts_single_view_review_suggestion(self):
        with self.store.connect() as c:
            d=json.loads(c.execute('SELECT detail FROM track_matches WHERE track_id=2').fetchone()[0])
            d['tier']='review';d['votes'][0].update(score=.49,margin=.05)
            c.execute("UPDATE track_matches SET tier='review',detail=? WHERE track_id=2",(json.dumps(d),))
        before=self.boxes();auto.set_policy(self.store,'both_queues');r=auto.apply(self.store)
        self.assertEqual((r['tracks'],r['boxes']),(2,3));self.assertEqual(r['policy_mode'],'both_queues')
        self.assertEqual(self.boxes()[2]['role'],'A');self.assertFalse(tg.reference(self.boxes()[2]))
        auto.undo(self.store,r['run_id']);self.assertEqual(before,self.boxes())

    def test_both_queues_allow_duplicate_boxes_without_changing_other_box(self):
        with self.store.connect() as c:
            c.execute("INSERT INTO detections(id,run_id,class_name,role,x1,y1,x2,y2,status) VALUES (5,1,'person','A',200,200,400,500,'automatic_role_proposal')")
            other=current(c,5)
        auto.set_policy(self.store,'both_queues');r=auto.apply(self.store)
        self.assertEqual(r['tracks'],2)
        with self.store.connect() as c:self.assertEqual(other,current(c,5))

    def test_both_queues_still_protects_reviewed_identity_conflicts(self):
        auto.set_policy(self.store,'both_queues');self.store.patch_detection(1,{'role':'B'})
        before=self.boxes();auto.apply(self.store)
        self.assertEqual(before[0],self.boxes()[0]);self.assertEqual(before[1],self.boxes()[1]);self.assertEqual(shots.detail(self.store,1)['status'],'pending')


if __name__=='__main__':unittest.main()
