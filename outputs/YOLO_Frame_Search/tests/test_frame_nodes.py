import unittest
from frame_nodes import similar,group_frames,make_signature,fingerprint

class VisualGroupingTests(unittest.TestCase):
    def row(self,i,time,pixel=100,semantic=('A','snow'),segment='main',dataset=1):
        return {'id':i,'time_seconds':time,'dataset_id':dataset,'semantic':semantic,'timeline_segment':segment,'signature':('0'*64,bytes([pixel])*432)}
    def test_consecutive_near_duplicates_merge_without_drift(self):
        rows=[self.row(1,0,100),self.row(2,2,105),self.row(3,4,110)]
        self.assertEqual([[r['id'] for r in g] for g in group_frames(rows)],[[1,2],[3]])
    def test_returning_shot_semantic_changes_and_chronology_boundaries_stay_separate(self):
        for changed in [self.row(2,10),self.row(2,2,semantic=('B','snow')),self.row(2,2,segment='flashback'),self.row(2,2,dataset=2)]:
            self.assertEqual(len(group_frames([self.row(1,0),changed])),2)
    def test_missing_or_different_signatures_do_not_merge(self):
        row=self.row(2,2);row['signature']=None
        self.assertEqual(len(group_frames([self.row(1,0),row])),2)
        self.assertFalse(similar(('0'*64,bytes([0])*432),('f'*64,bytes([0])*432)))
        self.assertFalse(similar(('0'*64,bytes([0])*432),('0'*64,bytes([100])*432)))

import test_database as fixtures
class FrameNodeIntegrationTests(unittest.TestCase):
    setUp=fixtures.DatabaseTests.setUp
    tearDown=fixtures.DatabaseTests.tearDown
    def test_groups_keep_originals_and_scoped_member_ids(self):
        from pathlib import Path
        from PIL import Image
        from locations import assign_manual
        path=Path(self.tmp.name)/'duplicate.png';Image.new('RGB',(64,36),(80,120,150)).save(path)
        with self.store.connect() as c:
            before=c.execute('SELECT COUNT(*) FROM frames').fetchone()[0]
            for fid,t in [(92,10),(93,12)]:
                c.execute('UPDATE frames SET image_path=?,time_seconds=?,active_top=0,active_bottom=35 WHERE id=?',(str(path),t,fid))
                c.execute('DELETE FROM frame_roles WHERE frame_id=?',(fid,))
                c.execute('UPDATE detections SET rejected=1 WHERE run_id=(SELECT active_run_id FROM frames WHERE id=?)',(fid,))
                c.execute('INSERT OR IGNORE INTO frame_roles VALUES (?,?,?)',(fid,'A','test_presence'))
                assign_manual(c,fid,'snow')
                f=dict(c.execute('SELECT * FROM frames WHERE id=?',(fid,)).fetchone());sig=make_signature(f)
                c.execute('INSERT INTO frame_visual_signatures VALUES (?,?,?,?)',(fid,fingerprint(f),*sig))
        data=self.store.line_data({'frame_nodes':'1','roles':'A','location':'snow'})
        self.assertEqual(data['frame_nodes_summary']['representatives'],1)
        node=data['frame_nodes'][0]
        self.assertEqual(node['count'],2);self.assertEqual(node['frame_ids'],[92,93]);self.assertEqual(node['frame_times'],[10,12]);self.assertEqual(node['id'],93)
        with self.store.connect() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM frames').fetchone()[0],before)
        scoped=self.store.line_data({'frame_nodes':'1','roles':'A','location':'snow','start':'00:12','end':'00:12'})
        self.assertEqual(scoped['frame_nodes'][0]['frame_ids'],[93])
        self.assertNotIn('frame_nodes',self.store.line_data({'roles':'A','location':'snow'}))
        Image.new('RGB',(64,36),(160,20,10)).save(path)
        stale=self.store.line_data({'frame_nodes':'1','roles':'A','location':'snow'})
        self.assertEqual(stale['frame_nodes_summary']['cached_frames'],0)
        self.assertEqual(stale['frame_nodes_summary']['representatives'],2)


    def test_scene_background_requires_visual_evidence_and_excludes_unassigned_people(self):
        from locations import assign_manual
        with self.store.connect() as c:
            for fid in [92,93,94]:
                c.execute('DELETE FROM frame_roles WHERE frame_id=?',(fid,))
                c.execute('UPDATE detections SET rejected=1 WHERE run_id=(SELECT active_run_id FROM frames WHERE id=?)',(fid,))
                assign_manual(c,fid,'snow')
                f=dict(c.execute('SELECT * FROM frames WHERE id=?',(fid,)).fetchone())
                c.execute('INSERT INTO frame_scene_evidence VALUES (?,?,?,?,?)',(fid,fingerprint(f),0,1,'test_scene_audit'))
            c.execute('INSERT INTO frame_roles VALUES (?,?,?)',(94,'A','test_presence'))
            box=c.execute('SELECT id FROM detections WHERE run_id=(SELECT active_run_id FROM frames WHERE id=92) LIMIT 1').fetchone()[0]
            c.execute("UPDATE detections SET rejected=0,role='U',status='automatic_role_match' WHERE id=?",(box,))
        data=self.store.line_data({'frame_nodes':'1','location':'snow','include_proposals':'0'})
        nodes={n['id']:n for n in data['frame_nodes']}
        self.assertFalse(nodes[92]['scene_background']);self.assertTrue(nodes[92]['has_person'])
        self.assertTrue(nodes[93]['scene_background']);self.assertFalse(nodes[94]['scene_background'])
        scoped=self.store.line_data({'frame_nodes':'1','location':'snow','roles':'A','include_proposals':'0'})
        self.assertEqual({n['id'] for n in scoped['frame_nodes']},{93,94})
        with self.store.connect() as c:c.execute('UPDATE frame_scene_evidence SET face_count=1 WHERE frame_id=93')
        guarded=self.store.line_data({'frame_nodes':'1','location':'snow','include_proposals':'0'})
        self.assertFalse(next(n for n in guarded['frame_nodes'] if n['id']==93)['scene_background'])
