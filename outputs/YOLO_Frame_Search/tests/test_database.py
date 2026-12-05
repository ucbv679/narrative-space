import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from database import Store, now


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / 'test.sqlite3')
        self.store.initialise()
        self.store.import_project()

    def tearDown(self):
        self.tmp.cleanup()

    def test_imported_counts_and_idempotency(self):
        stats = self.store.stats()
        self.assertEqual((stats['frames'],stats['reviewed'],stats['pending'],stats['boxes']), (525,54,471,979))
        self.store.patch_frame(92, {'note':'A persistent research observation'})
        self.assertFalse(self.store.import_project())
        self.assertEqual(self.store.detail(92)['note'], 'A persistent research observation')
        self.assertEqual(self.store.stats()['frames'],525)

    def test_character_filter_is_intersection(self):
        self.assertEqual(self.store.search({'roles':'A,B'})['total'],132)
        self.assertEqual(self.store.search({'roles':'B,C'})['total'],165)
        self.assertEqual(self.store.search({'roles':'B,D'})['total'],0)
        self.assertEqual(self.store.search({'q':'A'})['total'],254)

    def test_time_filters_and_validation(self):
        result = self.store.search({'start':'07:30','end':'08:00'})
        self.assertEqual(result['total'],16)
        self.assertTrue(all(450<=f['time_seconds']<=480 for f in result['items']))
        self.assertEqual(self.store.search({'q':'07:32'})['total'],1)
        for query in [{'start':'07:99'},{'start':'NaN'},{'start':'08:00','end':'07:00'},{'confidence':'NaN'},{'confidence':'2'}]:
            with self.assertRaises(ValueError):self.store.search(query)

    def test_notes_are_searchable_and_sql_is_parameterised(self):
        self.store.patch_frame(92, {'note':'ExactWindowComposition42'})
        self.assertEqual(self.store.search({'q':'ExactWindowComposition42'})['total'],1)
        self.assertEqual(self.store.search({'q':"' OR 1=1 --"})['total'],0)
        self.assertEqual(self.store.search({'q':'doesnotexistxyz'})['total'],0)

    def test_review_round_filter_does_not_mix_other_rounds_or_reference_numbers(self):
        self.store.patch_frame(92,{'note':'Reviewed round 2. Reference box 3999.'})
        self.store.patch_frame(93,{'note':'Reviewed round 3. Reference box 2999.'})
        self.store.patch_frame(94,{'note':'Reviewed round 30.'})
        self.assertEqual([r['id'] for r in self.store.search({'q':'Reviewed round 3'})['items']],[93])
        self.assertEqual([r['id'] for r in self.store.search({'q':'reviewed round 2'})['items']],[92])

    def test_shot_scale_nested_and_validated(self):
        groups=[set(f['id'] for f in self.store.search({'shot_scale':v},all_rows=True)['items']) for v in [0,20,50,80,100]]
        for wide,close in zip(groups,groups[1:]):self.assertTrue(close < wide)
        self.assertGreater(len(groups[-1]),0)
        for value in ['NaN','Infinity',-1,101]:
            with self.assertRaises(ValueError):self.store.search({'shot_scale':value})

    def test_shot_scale_uses_active_picture_and_valid_person_boxes(self):
        run=self.store.detail(92)['active_run_id']
        with self.store.connect() as c:
            c.execute('DELETE FROM detections WHERE run_id=?',(run,))
            c.execute('UPDATE frames SET width=100,height=100,active_top=25,active_bottom=75 WHERE id=92')
            box=c.execute("INSERT INTO detections(run_id,class_name,x1,y1,x2,y2,status,method,note) VALUES (?,'person',-100,-100,50,200,'test','test','')",(run,)).lastrowid
        def matches(value):
            return any(f['id']==92 for f in self.store.search({'shot_scale':value},all_rows=True)['items'])
        self.assertTrue(matches(100))
        with self.store.connect() as c:c.execute('UPDATE detections SET x2=49 WHERE id=?',(box,))
        self.assertFalse(matches(100))
        self.assertTrue(matches(98))
        with self.store.connect() as c:c.execute('UPDATE detections SET rejected=1 WHERE id=?',(box,))
        self.assertFalse(matches(1))
        with self.store.connect() as c:c.execute("UPDATE detections SET rejected=0,class_name='horse' WHERE id=?",(box,))
        self.assertFalse(matches(1))
        with self.store.connect() as c:
            c.execute("UPDATE detections SET class_name='person' WHERE id=?",(box,))
            new=c.execute("INSERT INTO detection_runs(frame_id,model,kind,created_at) VALUES (92,'Test','local_yolo',?)",(now(),)).lastrowid
            c.execute('UPDATE frames SET active_run_id=? WHERE id=92',(new,))
        self.assertFalse(matches(1))

    def add_automatic_identity(self):
        with self.store.connect() as c:
            run=c.execute("INSERT INTO detection_runs(frame_id,model,kind,created_at) VALUES (92,'Test','local_yolo',?)",(now(),)).lastrowid
            box=c.execute("INSERT INTO detections(run_id,class_name,role,confidence,x1,y1,x2,y2,status,method) VALUES (?,'person','E',.8,100,200,500,800,'automatic_role_match','clip_reference_match_v1')",(run,)).lastrowid
        self.store.patch_frame(92,{'run_id':run,'make_active':True})
        return run,box

    def test_automatic_identity_is_searchable_but_not_a_visual_observation(self):
        run,box=self.add_automatic_identity()
        results=self.store.search({'roles':'E'})
        self.assertEqual(results['total'],1)
        self.assertEqual(results['items'][0]['proposed_roles'],['E'])
        self.assertNotIn('E',results['items'][0]['observed_roles'])
        self.assertNotIn('E',self.store.detail(92)['observed_roles'])
        self.assertEqual(self.store.search({'q':'Chris'})['total'],1)
        self.store.patch_detection(box,{'rejected':True})
        self.assertEqual(self.store.search({'roles':'E'})['total'],0)
        self.assertEqual(self.store.search({'q':'Chris'})['total'],0)

    def test_inactive_automatic_identity_does_not_leak_into_search(self):
        original=self.store.detail(92)['active_run_id']
        run,box=self.add_automatic_identity()
        self.store.patch_frame(92,{'run_id':original,'make_active':True})
        self.assertEqual(self.store.search({'roles':'E'})['total'],0)
        self.assertEqual(self.store.detail(92)['observed_roles'],['B','C'])
        self.store.patch_frame(92,{'run_id':run,'make_active':True})
        self.assertEqual(self.store.search({'roles':'E'})['total'],1)

    def test_confirming_the_same_character_remains_searchable(self):
        _, box = self.add_automatic_identity()
        self.store.patch_detection(box, {'role':'E'})
        result = self.store.search({'roles':'E'})
        self.assertEqual(result['total'], 1)
        self.assertIn('E', result['items'][0]['observed_roles'])
        self.assertNotIn('E', result['items'][0]['proposed_roles'])

    def test_confirming_the_same_character_in_a_group_remains_searchable(self):
        import groups

        _, box = self.add_automatic_identity()
        with self.store.connect() as c:
            c.execute("UPDATE detections SET status='user_reviewed' WHERE id=?", (box,))
            groups.sync(self.store,c,92)
        result = self.store.search({'roles':'E'})
        self.assertEqual(result['total'], 1)
        self.assertIn('E', result['items'][0]['observed_roles'])
        self.assertNotIn('E', result['items'][0]['proposed_roles'])

    def test_line_field_compares_roles_across_scope_not_intersection_or_page(self):
        data=self.store.line_data({'roles':'A,B','include_proposals':'0','page':'2','limit':'1'})
        self.assertEqual(data['scope_frames'],525)
        self.assertEqual({r['id']:r['count'] for r in data['roles']},{'A':254,'B':274})
        self.assertEqual(data['links'],[{'a':'A','b':'B','count':132}])
        narrowed=self.store.line_data({'roles':'A,B','start':'07:30','end':'08:00','include_proposals':'0'})
        self.assertEqual(narrowed['scope_frames'],16)
        self.assertTrue(all(r['count']<=16 for r in narrowed['roles']))

    def test_line_field_deduplicates_people_and_separates_proposals(self):
        run,box=self.add_automatic_identity()
        with self.store.connect() as c:
            c.execute("INSERT INTO detections(run_id,class_name,role,confidence,x1,y1,x2,y2,status,method) VALUES (?,'person','E',.8,100,200,500,800,'automatic_role_match','test')",(run,))
            self.store.rebuild_search(c,92)
        data=self.store.line_data({'roles':'E,B','include_proposals':'1'})
        e=next(r for r in data['roles'] if r['id']=='E')
        self.assertEqual((e['count'],e['observed'],e['proposed_only']),(1,0,1))
        self.assertEqual(data['links'],[{'a':'E','b':'B','count':1}])
        without=self.store.line_data({'roles':'E','include_proposals':'0'})
        self.assertEqual(without['roles'][0]['count'],0)
        self.assertEqual(without['scope_frames'],525)
        self.store.patch_detection(box,{'rejected':True})
        self.assertEqual(self.store.line_data({'roles':'E'})['roles'][0]['count'],1)

    def test_line_field_empty_scope_and_validation(self):
        data=self.store.line_data({'roles':'A','start':'00:00','end':'00:01'})
        self.assertEqual((data['scope_frames'],data['roles'][0]['count'],data['links']),(0,0,[]))
        for filters in [{'roles':'Z'},{'include_proposals':'maybe'},{'start':'08:00','end':'07:00'}]:
            with self.assertRaises(ValueError):self.store.line_data(filters)

    def test_manual_box_scores_not_invented(self):
        with self.store.connect() as c:
            self.assertGreater(c.execute('SELECT COUNT(*) FROM detections WHERE confidence IS NULL').fetchone()[0],0)
        for f in self.store.search({'confidence':'.80','limit':'60'})['items']:
            self.assertTrue(any(b['confidence'] is not None and b['confidence']>=.8 for b in f['boxes']))

    def test_detection_versions_do_not_destroy_history(self):
        original = self.store.detail(92)
        with self.store.connect() as c:
            new = c.execute('INSERT INTO detection_runs(frame_id,model,kind,created_at) VALUES (?,?,?,?)',(92,'Test YOLO','local_yolo',now())).lastrowid
        self.store.patch_frame(92, {'run_id':new,'make_active':True})
        current = self.store.detail(92)
        self.assertEqual(current['active_run_id'],new)
        self.assertEqual(len(current['runs']),2)
        self.assertEqual(len(self.store.detail(92, original['active_run_id'])['boxes']),2)
        self.assertEqual(current['observed_roles'],['B','C'])

    def test_exclusion_is_reversible(self):
        d=self.store.detail(92)['boxes'][0]
        before=self.store.stats()['boxes']
        self.store.patch_detection(d['id'],{'rejected':True})
        self.assertEqual(self.store.stats()['boxes'],before-1)
        self.assertEqual(next(b for b in self.store.detail(92)['boxes'] if b['id']==d['id'])['rejected'],1)
        self.store.patch_detection(d['id'],{'rejected':False})
        self.assertEqual(self.store.stats()['boxes'],before)

    def test_reassigning_uploaded_box_removes_old_derived_role(self):
        fid=self.store.add_upload('new.jpg',Path(self.tmp.name)/'new.jpg',100,100)
        with self.store.connect() as c:
            run=c.execute('INSERT INTO detection_runs(frame_id,model,kind,created_at) VALUES (?,?,?,?)',(fid,'Test','local_yolo',now())).lastrowid
            d=c.execute('INSERT INTO detections(run_id,class_name,x1,y1,x2,y2,status) VALUES (?,?,?,?,?,?,?)',(run,'person',1,1,90,90,'automatic_unreviewed')).lastrowid
            c.execute('UPDATE frames SET active_run_id=? WHERE id=?',(run,fid))
        self.store.patch_detection(d,{'role':'A'})
        self.assertEqual(self.store.detail(fid)['observed_roles'],['A'])
        self.store.patch_detection(d,{'role':'B'})
        self.assertEqual(self.store.detail(fid)['observed_roles'],['B'])
        self.store.patch_detection(d,{'rejected':True})
        self.assertEqual(self.store.detail(fid)['observed_roles'],[])

    def test_invalid_roles_versions_and_sort_orders(self):
        with self.assertRaises(ValueError):self.store.search({'sort':'DROP TABLE frames'})
        with self.assertRaises(ValueError):self.store.search({'roles':'Z'})
        with self.assertRaises(ValueError):self.store.detail(92,1)
        d=self.store.detail(92)['boxes'][0]
        with self.assertRaises(ValueError):self.store.patch_detection(d['id'],{'role':'Z'})


if __name__ == '__main__':
    unittest.main()
