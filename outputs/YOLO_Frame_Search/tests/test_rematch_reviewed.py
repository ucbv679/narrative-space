import json
import sys
import unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import rematch_reviewed_faces as rematch
import test_groups as fixture
from propagate_reviewed import read_rows


class ReuseReviewedFacesTests(unittest.TestCase):
    def setUp(self):
        fixture.IdentityGroupTests.setUp(self)
        self.source=Path(self.tmp.name)/'source';self.source.mkdir()
        (self.source/'frames').mkdir();(self.source/'faces').mkdir()
        self.out=Path(self.tmp.name)/'new_round'
        self.original_snapshot=rematch.snapshot
        def current_snapshot(out):
            with self.store.connect() as c:frames=[dict(r) for r in c.execute('SELECT * FROM frames ORDER BY id')]
            data={'created_at':'test','frames':frames,'rows':read_rows(self.store),'model_sha256':{'test':'unchanged'}}
            (out/'snapshot.json').write_text(json.dumps(data));return data
        rematch.snapshot=current_snapshot
        current_snapshot(self.source)
        for i in [1,2]:
            record={'frame_id':i,'time_seconds':i*2,'faces':[{'bbox':[40,20,90,80],'detection_score':.9}],
                    'associations':{str(i):0},'body_states':{str(i):'full_frame_face'}}
            (self.source/'frames'/f'{i}.json').write_text(json.dumps(record))
            vector=np.ones((1,512),dtype='float32');vector/=np.linalg.norm(vector)
            np.savez_compressed(self.source/'frames'/f'{i}.npz',vectors=vector)

    def tearDown(self):
        rematch.snapshot=self.original_snapshot;fixture.IdentityGroupTests.tearDown(self)

    def test_reuse_uses_new_human_labels_and_preserves_rejections(self):
        self.store.patch_detection(1,{'rejected':True})
        self.store.patch_detection(2,{'role':'B'})
        rematch.prepare(self.source,self.out)
        one=json.loads((self.out/'frames/1.json').read_text());two=json.loads((self.out/'frames/2.json').read_text())
        self.assertEqual(one['associations'],{})
        self.assertEqual(two['associations'],{'2':0})
        reuse=json.loads((self.out/'reuse.json').read_text())
        self.assertEqual(reuse['new_or_relabelled_reviewed_reference_ids'],[2])
        self.assertEqual(reuse['face_embeddings_recomputed'],0)
        self.assertEqual((self.out/'frames/2.npz').stat().st_ino,(self.source/'frames/2.npz').stat().st_ino)

    def test_changed_image_geometry_refuses_unsafe_reuse(self):
        with self.store.connect() as c:c.execute('UPDATE frames SET width=1800 WHERE id=1')
        with self.assertRaisesRegex(ValueError,'Frame 1 changed'):rematch.prepare(self.source,self.out)
