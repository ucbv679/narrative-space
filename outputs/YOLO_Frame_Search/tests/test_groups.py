import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from database import Store, now
import groups


class IdentityGroupTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.tmp.name)/'test.db')
        self.store.initialise();groups.initialise(self.store)
        with self.store.connect() as c:
            c.execute("INSERT INTO datasets(id,import_key,title,created_at) VALUES (1,'test','Film',?)",(now(),))
            for i in [1,2]:
                c.execute('''INSERT INTO frames(id,dataset_id,filename,title,time_seconds,image_path,width,height,active_bottom,active_run_id,created_at)
                    VALUES (?,1,?,'Frame',?,'test.jpg',1920,1080,889,?,?)''',(i,str(i),i*2,i,now()))
                c.execute("INSERT INTO detection_runs(id,frame_id,model,kind,reviewed,created_at) VALUES (?,?,'test','test',0,?)",(i,i,now()))
                c.execute("INSERT INTO detections(id,run_id,class_name,role,confidence,x1,y1,x2,y2,status) VALUES (?,?,'person','U',.9,10,10,100,200,'automatic_unreviewed')",(i,i))
                self.store.rebuild_search(c,i)
            rows=[groups.current(c,i) for i in [1,2]]
            c.execute('INSERT INTO identity_groups(id,members,similarity) VALUES (1,?,.95)',(json.dumps(rows),))

    def tearDown(self):self.tmp.cleanup()

    def assign(self,ids=[1,2],role='A'):
        return groups.assign(self.store,{'group_id':1,'role':role,'detection_ids':ids})

    def test_confirm_and_undo_restore_boxes_roles_and_review(self):
        self.assertEqual(groups.listing(self.store)['remaining_boxes'],2)
        with self.store.connect() as c:before=[groups.current(c,i) for i in [1,2]]
        result=self.assign()
        self.assertEqual(result['count'],2)
        self.assertEqual(self.store.search({'roles':'A'})['total'],2)
        self.assertEqual(groups.listing(self.store)['total'],0)
        self.assertEqual(self.store.stats()['reviewed'],0)
        groups.undo(self.store,result['batch_id'])
        with self.store.connect() as c:self.assertEqual([groups.current(c,i) for i in [1,2]],before)
        self.assertEqual(self.store.search({'roles':'A'})['total'],0)
        self.assertEqual(self.store.stats()['reviewed'],0)
        self.assertEqual(groups.listing(self.store)['remaining_boxes'],2)
        with self.assertRaises(ValueError):groups.undo(self.store,result['batch_id'])

    def test_select_subset_only(self):
        self.assign([1])
        self.assertEqual(self.store.detail(1)['boxes'][0]['role'],'A')
        self.assertEqual(self.store.detail(2)['boxes'][0]['role'],'U')

    def test_stale_box_rejects_entire_batch(self):
        self.store.patch_detection(2,{'role':'B'})
        with self.assertRaises(ValueError):self.assign()
        self.assertEqual(self.store.detail(1)['boxes'][0]['role'],'U')

    def test_version_change_rejects_batch(self):
        with self.store.connect() as c:c.execute('UPDATE frames SET active_run_id=NULL WHERE id=2')
        with self.assertRaises(ValueError):self.assign()
        self.assertEqual(self.store.detail(1)['boxes'][0]['role'],'U')

    def test_reviewed_versions_are_protected(self):
        with self.store.connect() as c:c.execute('UPDATE detection_runs SET reviewed=1 WHERE id=2')
        with self.assertRaises(ValueError):self.assign()
        self.assertEqual(groups.listing(self.store)['total'],0)

    def test_undo_does_not_overwrite_later_edits(self):
        result=self.assign()
        self.store.patch_frame(2,{'note':'Later research note'})
        with self.assertRaises(ValueError):groups.undo(self.store,result['batch_id'])
        self.assertEqual(self.store.detail(1)['boxes'][0]['role'],'A')
        self.assertEqual(self.store.detail(2)['note'],'Later research note')

    def test_invalid_or_foreign_members(self):
        for ids,role in [([1,999],'A'),([1,1],'A'),([],'A'),([1],'U'),(['1'],'A')]:
            with self.assertRaises(ValueError):self.assign(ids,role)

    def test_duplicate_character_blocked_supporting_cast_allowed(self):
        with self.store.connect() as c:
            c.execute("INSERT INTO detections(run_id,class_name,role,x1,y1,x2,y2,status) VALUES (1,'person','A',100,10,200,200,'user_reviewed')")
        with self.assertRaises(ValueError):self.assign()
        self.assign(role='I')
        self.assertEqual(self.store.search({'roles':'I'})['total'],2)


if __name__=='__main__':unittest.main()
