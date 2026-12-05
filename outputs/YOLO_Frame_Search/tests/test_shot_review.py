import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from database import Store, now
import shot_review as shots
from groups import current


class ShotReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.store=Store(self.root/'test.sqlite3');self.store.initialise();shots.initialise(self.store,self.root)
        samples=[]
        with self.store.connect() as c:
            c.execute("INSERT INTO datasets(id,import_key,title,created_at) VALUES (1,'test','Test',?)",(now(),))
            for i in range(1,4):
                c.execute('''INSERT INTO frames(id,dataset_id,filename,title,time_seconds,image_path,width,height,active_bottom,active_run_id,created_at)
                    VALUES (?,1,?,'Test',?,'/tmp/test.jpg',1920,1080,890,?,?)''',(i,str(i),5700+2*i,i,now()))
                c.execute("INSERT INTO detection_runs(id,frame_id,model,kind,created_at) VALUES (?,?,'Test','test',?)",(i,i,now()))
                c.execute("INSERT INTO detections(id,run_id,class_name,x1,y1,x2,y2,status) VALUES (?,?,'person',10,200,100,500,'automatic_unreviewed')",(i,i))
                samples.append({'time':5700+2*i,'quality':1,'crop':'crops/s1_t1_0.jpg','video_box':[5,5,50,150],
                    'mapping':{'detection_id':i,'frame_id':i,'run_id':i,'box':[10,200,100,500]}})
            self.meta={'key':'s1_t1','shot_id':1,'start':5702,'end':5706.25,'duration':4.25,'samples':samples}
            c.execute('INSERT INTO shot_tracks(id,track_key,metadata) VALUES (1,?,?)',('s1_t1',json.dumps(self.meta)))

    def tearDown(self):self.tmp.cleanup()

    def body(self,**kw):return {'id':1,'role':'A','evidence':shots.detail(self.store,1)['evidence'],**kw}
    def boxes(self):
        with self.store.connect() as c:return [current(c,i) for i in range(1,4)]

    def test_confirm_preserves_human_and_excluded_and_undo_exactly_restores(self):
        self.store.patch_detection(1,{'role':'A'});self.store.patch_detection(3,{'rejected':True})
        before=self.boxes();result=shots.review(self.store,self.body())
        self.assertEqual(result['count'],1);after=self.boxes()
        self.assertEqual(before[0],after[0]);self.assertEqual(before[2],after[2])
        self.assertEqual(after[1]['role'],'A');self.assertEqual(after[1]['status'],'user_reviewed')
        shots.undo(self.store,{'batch_id':result['batch_id']});self.assertEqual(before,self.boxes())
        self.assertEqual(shots.detail(self.store,1)['status'],'pending')

    def test_conflicting_human_anchors_block_both_actions(self):
        self.store.patch_detection(1,{'role':'A'});self.store.patch_detection(3,{'role':'B'})
        before=self.boxes();self.assertTrue(shots.detail(self.store,1)['conflict'])
        for reject in (False,True):
            with self.assertRaisesRegex(ValueError,'contradict'):shots.review(self.store,self.body(),reject=reject)
        self.assertEqual(before,self.boxes())

    def test_stale_evidence_and_source_version_block_changes(self):
        body=self.body();self.store.patch_detection(1,{'role':'B'})
        with self.assertRaisesRegex(ValueError,'changed'):shots.review(self.store,body)
        with self.store.connect() as c:c.execute('UPDATE frames SET active_run_id=NULL WHERE id=2')
        with self.assertRaisesRegex(ValueError,'version changed'):shots.review(self.store,self.body(role='B'))

    def test_reject_and_undo(self):
        before=self.boxes();r=shots.review(self.store,self.body(),reject=True)
        self.assertEqual(r['count'],3);self.assertTrue(all(r['rejected'] for r in self.boxes()))
        shots.undo(self.store,{'batch_id':r['batch_id']});self.assertEqual(before,self.boxes())

    def test_undo_will_not_clobber_later_frame_edits(self):
        r=shots.review(self.store,self.body());self.store.patch_frame(2,{'note':'New observation'})
        with self.assertRaisesRegex(ValueError,'changed'):shots.undo(self.store,{'batch_id':r['batch_id']})
        self.assertEqual(self.boxes()[1]['role'],'A')

    def test_reviewed_unknown_and_exclusions_are_protected(self):
        with self.store.connect() as c:c.execute('UPDATE detection_runs SET reviewed=1 WHERE id=1')
        self.store.patch_detection(3,{'rejected':True});before=self.boxes()
        r=shots.review(self.store,self.body())
        self.assertEqual(r['count'],1);self.assertEqual(before[0],self.boxes()[0]);self.assertEqual(before[2],self.boxes()[2])

    def test_duplicate_character_in_frame_blocks_identity(self):
        with self.store.connect() as c:c.execute("INSERT INTO detections(run_id,class_name,role,x1,y1,x2,y2,status) VALUES (2,'person','A',200,200,300,500,'user_reviewed')")
        with self.assertRaisesRegex(ValueError,'another box'):shots.review(self.store,self.body())
        self.assertEqual([r['role'] for r in self.boxes()],['U']*3)

    def test_split_has_disjoint_members_and_no_annotation_changes(self):
        before=self.boxes();shots.split(self.store,self.body(at='95:04'))
        self.assertEqual(before,self.boxes())
        with self.store.connect() as c:
            children=[json.loads(r[0]) for r in c.execute('SELECT metadata FROM shot_tracks WHERE parent_id=1')]
            self.assertEqual(c.execute('SELECT status FROM shot_tracks WHERE id=1').fetchone()[0],'split')
        self.assertEqual([len(r['samples']) for r in children],[1,2]);self.assertEqual(children[0]['end'],children[1]['start'])
        self.assertTrue(all(r['shot_id']==1 for r in children))

    def test_invalid_split_leaves_track_and_boxes_untouched(self):
        for at in ('NaN','94:00','96:00',''):
            with self.assertRaises(ValueError):shots.split(self.store,self.body(at=at))
        self.assertEqual(shots.detail(self.store,1)['status'],'pending')

    def test_track_only_review_is_explicit_and_reversible(self):
        meta={**self.meta,'samples':[{**s,'mapping':None} for s in self.meta['samples']]}
        with self.store.connect() as c:c.execute('UPDATE shot_tracks SET metadata=? WHERE id=1',(json.dumps(meta),))
        before=self.boxes();r=shots.review(self.store,self.body());self.assertEqual(r['count'],0)
        self.assertEqual(before,self.boxes());shots.undo(self.store,{'batch_id':r['batch_id']})

    def test_import_is_idempotent_and_does_not_overwrite_track_review(self):
        (self.root/'summary.json').write_text('{}');(self.root/'shots.json').write_text(json.dumps([{'id':1,'end':5706.25}]))
        (self.root/'tracks.json').write_text(json.dumps([self.meta]));before=self.boxes()
        shots.review(self.store,self.body());shots.initialise(self.store,self.root);shots.initialise(self.store,self.root)
        self.assertEqual(shots.detail(self.store,1)['status'],'confirmed')
        with self.store.connect() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM shot_tracks').fetchone()[0],1)

    def test_queue_hides_already_reviewed_tracks_and_includes_them_in_all(self):
        for i in range(1,4):self.store.patch_detection(i,{'role':'A'})
        with patch.object(shots,'ROOT',self.root),patch.object(shots,'initialise'):
            self.assertEqual(shots.listing(self.store,{'short':'1'})['total'],0)
            self.assertEqual(shots.listing(self.store,{'status':'all','short':'1'})['total'],1)

    def test_segment_import_keeps_existing_reviews_and_uses_segment_media(self):
        result=shots.review(self.store,self.body())
        (self.root/'summary.json').write_text(json.dumps({'start':5700}))
        (self.root/'shots.json').write_text(json.dumps([{'id':1,'end':5706.25}]))
        (self.root/'tracks.json').write_text(json.dumps([self.meta]))
        shots.import_segment(self.store,self.root,'005700_006180')
        shots.import_segment(self.store,self.root,'005700_006180')
        original=shots.detail(self.store,1);new=shots.detail(self.store,2)
        self.assertEqual(original['batch_id'],result['batch_id']);self.assertEqual(original['status'],'confirmed')
        self.assertEqual(original['media_start'],5700)
        self.assertEqual(new['media_url'],'/shot-media/segments/005700_006180/preview.mp4')
        self.assertTrue(new['representatives'][0]['crop'].startswith('segments/005700_006180/crops/'))
        with self.store.connect() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM shot_tracks').fetchone()[0],2)

    def test_time_filter_and_cached_evidence_match_live_evidence(self):
        with patch.object(shots,'initialise'):
            query={'short':'1','status':'all','start':'95:00','end':'95:05'}
            r=shots.listing(self.store,query);self.assertEqual(r['total'],1)
            self.assertEqual(r['items'][0]['evidence'],shots.detail(self.store,1)['evidence'])
            self.assertEqual(shots.listing(self.store,{**query,'start':'95:07','end':'95:10'})['total'],0)
            with self.assertRaises(ValueError):shots.listing(self.store,{'start':'97:00','end':'95:00'})

    def test_full_film_plan_covers_movie_once_and_reuses_pilot(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
        from full_movie_tracks import plan,END
        p=plan();self.assertEqual(p[0]['start'],0);self.assertEqual(p[-1]['end'],END)
        self.assertTrue(all(a['end']==b['start'] for a,b in zip(p,p[1:])))
        self.assertEqual([(r['start'],r['end']) for r in p if r['pilot']],[(5700,6180)])
        self.assertEqual(len({r['id'] for r in p}),len(p))


if __name__=='__main__':unittest.main()
