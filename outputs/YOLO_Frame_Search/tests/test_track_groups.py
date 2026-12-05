import json
import unittest
import test_shot_review as shot_fixture
from database import now
from groups import current
import shot_review as shots
import track_groups as tg


class TrackGroupTests(unittest.TestCase):
    def setUp(self):
        shot_fixture.ShotReviewTests.setUp(self);tg.initialise(self.store)
        with self.store.connect() as c:
            c.execute("INSERT INTO frames(id,dataset_id,filename,title,time_seconds,image_path,width,height,active_bottom,active_run_id,created_at) VALUES (4,1,'4','Reference',5800,'/tmp/ref.jpg',1920,1080,890,4,?)",(now(),))
            c.execute("INSERT INTO detection_runs(id,frame_id,model,kind,created_at) VALUES (4,4,'Test','test',?)",(now(),))
            c.execute("INSERT INTO detections(id,run_id,class_name,role,x1,y1,x2,y2,status) VALUES (4,4,'person','A',10,200,100,500,'user_reviewed')")
            a={**self.meta,'samples':self.meta['samples'][:2],'end':5704.25,'duration':2.25}
            b={**self.meta,'key':'s2_t1','shot_id':2,'samples':self.meta['samples'][2:],'start':5706,'duration':.25}
            c.execute('UPDATE shot_tracks SET metadata=? WHERE id=1',(json.dumps(a),))
            c.execute("INSERT INTO shot_tracks(id,track_key,metadata) VALUES (2,'s2_t1',?)",(json.dumps(b),))
            ref=current(c,4)
            for t in c.execute('SELECT * FROM shot_tracks').fetchall():
                detail={'role':'A','tier':'high','references':[ref],'queries':[],'votes':[],'reason':'Synthetic independent reference'}
                c.execute('INSERT INTO track_matches VALUES (?,?,?,?,?,?)',(t['id'],'test','A','high',tg.metadata_hash(t['metadata']),json.dumps(detail)))

    def tearDown(self):shot_fixture.ShotReviewTests.tearDown(self)
    def body(self,ids=(1,2)):
        return {'role':'A','tracks':[{'id':i,'evidence':shots.detail(self.store,i)['evidence'],'generation':'test'} for i in ids]}
    def boxes(self):
        with self.store.connect() as c:return [current(c,i) for i in range(1,5)]

    def test_confirm_multiple_tracks_and_undo_exact_source_rows(self):
        before=self.boxes();result=tg.confirm(self.store,self.body())
        self.assertEqual((result['tracks'],result['boxes']),(2,3))
        self.assertTrue(all(r['role']=='A' and r['status']=='user_reviewed' for r in self.boxes()[:3]))
        self.assertEqual(before[-1],self.boxes()[-1]);tg.undo(self.store,{'batch_id':result['batch_id']})
        self.assertEqual(before,self.boxes());self.assertTrue(all(shots.detail(self.store,i)['status']=='pending' for i in (1,2)))

    def test_deselected_track_is_untouched(self):
        before=self.boxes();r=tg.confirm(self.store,self.body((1,)))
        self.assertEqual(r['boxes'],2);self.assertEqual(before[2],self.boxes()[2]);self.assertEqual(shots.detail(self.store,2)['status'],'pending')

    def test_one_stale_member_rolls_back_entire_batch(self):
        body=self.body();self.store.patch_detection(3,{'role':'B'})
        with self.assertRaises(ValueError):tg.confirm(self.store,body)
        self.assertEqual([r['role'] for r in self.boxes()[:2]],['U','U'])
        self.assertEqual(shots.detail(self.store,1)['status'],'pending')

    def test_relabelled_or_automatic_reference_cannot_support_confirmation(self):
        with self.store.connect() as c:c.execute("UPDATE detections SET status='automatic_role_match' WHERE id=4")
        with self.assertRaises(ValueError):tg.confirm(self.store,self.body())
        self.store.patch_detection(4,{'role':'B'})
        with self.assertRaises(ValueError):tg.confirm(self.store,self.body())
        self.assertEqual([r['role'] for r in self.boxes()[:3]],['U']*3)

    def test_reviewed_identity_conflict_is_protected(self):
        self.store.patch_detection(1,{'role':'B'});before=self.boxes()
        with self.assertRaises(ValueError):tg.confirm(self.store,self.body())
        self.assertEqual(before,self.boxes())

    def test_preserves_reviewed_and_rejected_boxes_in_confirmed_track(self):
        self.store.patch_detection(1,{'role':'A'});self.store.patch_detection(3,{'rejected':True})
        with self.store.connect() as c:
            c.execute('UPDATE shot_tracks SET metadata=? WHERE id=1',(json.dumps(self.meta),))
            c.execute('UPDATE track_matches SET metadata_hash=? WHERE track_id=1',(tg.metadata_hash(json.dumps(self.meta)),))
        before=self.boxes();r=tg.confirm(self.store,self.body((1,)))
        self.assertEqual(r['boxes'],1);after=self.boxes();self.assertEqual(before[0],after[0]);self.assertEqual(before[2],after[2])
        tg.undo(self.store,{'batch_id':r['batch_id']});self.assertEqual(before,self.boxes())

    def test_undo_preserves_later_manual_edits(self):
        r=tg.confirm(self.store,self.body());self.store.patch_frame(2,{'note':'New observation'})
        with self.assertRaises(ValueError):tg.undo(self.store,{'batch_id':r['batch_id']})
        self.assertEqual(self.boxes()[0]['role'],'A')

    def test_new_generation_requires_refresh(self):
        body=self.body()
        with self.store.connect() as c:c.execute("UPDATE track_matches SET generation='new' WHERE track_id=2")
        with self.assertRaises(ValueError):tg.confirm(self.store,body)
        self.assertEqual(self.boxes()[0]['role'],'U')

    def test_excluded_query_face_invalidates_cached_match(self):
        with self.store.connect() as c:
            d=json.loads(c.execute('SELECT detail FROM track_matches WHERE track_id=1').fetchone()[0]);d['queries']=[current(c,1)]
            c.execute('UPDATE track_matches SET detail=? WHERE track_id=1',(json.dumps(d),))
        self.store.patch_detection(1,{'rejected':True})
        with self.assertRaises(ValueError):tg.confirm(self.store,self.body((1,)))

    def test_multiview_matching_excludes_self_and_flags_disagreement(self):
        refs=[{'id':4,'role':'A'},{'id':5,'role':'B'}];samples=self.meta['samples'][:2]
        strong=tg.rank_track(samples,{}, {1:[.8,.1],2:[.75,.2]},refs)
        self.assertEqual((strong['tier'],strong['role']),('high','A'))
        conflict=tg.rank_track(samples,{}, {1:[.8,.1],2:[.1,.8]},refs)
        self.assertEqual(conflict['tier'],'conflict')
        single=tg.rank_track(samples[:1],{}, {1:[.8,.1]},refs)
        self.assertEqual(single['tier'],'review')
        self_match=tg.rank_track(samples,{}, {1:[1.,.1],2:[1.,.1]},[{'id':1,'role':'A'},{'id':5,'role':'B'}])
        self.assertEqual(self_match['tier'],'unmatched')

    def test_duplicate_override_preserves_other_box_and_is_reversible(self):
        with self.store.connect() as c:
            c.execute("INSERT INTO detections(id,run_id,class_name,role,x1,y1,x2,y2,status) VALUES (5,1,'person','A',200,200,400,500,'automatic_role_proposal')")
            other=current(c,5)
        before=self.boxes()
        with self.assertRaisesRegex(ValueError,'Allow duplicate'):tg.confirm(self.store,self.body())
        self.assertEqual(before,self.boxes())
        result=tg.confirm(self.store,{**self.body(),'allow_duplicates':True})
        self.assertEqual(result['duplicate_frames_allowed'],1)
        with self.store.connect() as c:self.assertEqual(other,current(c,5))
        tg.undo(self.store,{'batch_id':result['batch_id']});self.assertEqual(before,self.boxes())

    def test_duplicate_override_cannot_override_reviewed_identity_conflict(self):
        self.store.patch_detection(1,{'role':'B'});before=self.boxes()
        with self.assertRaises(ValueError):tg.confirm(self.store,{**self.body(),'allow_duplicates':True})
        self.assertEqual(before,self.boxes())

    def test_duplicate_override_allows_selected_tracks_in_same_frame(self):
        with self.store.connect() as c:
            c.execute("INSERT INTO detections(id,run_id,class_name,x1,y1,x2,y2,status) VALUES (5,1,'person',200,200,400,500,'automatic_unreviewed')")
            node={**self.meta['samples'][0],'mapping':{'detection_id':5,'frame_id':1,'run_id':1,'box':[200,200,400,500]}}
            meta={**self.meta,'key':'s1_t2','samples':[node]};text=json.dumps(meta)
            c.execute("INSERT INTO shot_tracks(id,track_key,metadata) VALUES (3,'s1_t2',?)",(text,))
            detail=json.loads(c.execute('SELECT detail FROM track_matches WHERE track_id=1').fetchone()[0])
            c.execute('INSERT INTO track_matches VALUES (3,?,?,?,?,?)',('test','A','high',tg.metadata_hash(text),json.dumps(detail)))
        with self.assertRaisesRegex(ValueError,'multiple boxes'):tg.confirm(self.store,self.body((1,3)))
        result=tg.confirm(self.store,{**self.body((1,3)),'allow_duplicates':True})
        self.assertEqual(result['duplicate_frames_allowed'],1)
        tg.undo(self.store,{'batch_id':result['batch_id']})
        with self.store.connect() as c:self.assertEqual(current(c,5)['role'],'U')


if __name__=='__main__':unittest.main()
