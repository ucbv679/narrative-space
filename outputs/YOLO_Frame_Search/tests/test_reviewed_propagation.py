import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import propagate_reviewed as propagation
import test_groups as fixture


class ReviewedPropagationTests(unittest.TestCase):
    # Reuse the two-frame isolated database fixture, not the live film database.
    def setUp(self):
        fixture.IdentityGroupTests.setUp(self)
        self.store.patch_detection(1,{'role':'A'})
        self.output=Path(self.tmp.name)/'propagation';self.output.mkdir()
        byid={r['id']:r for r in propagation.read_rows(self.store)}
        self.proposal={'id':2,'role':'A','reference_id':1,'clip_similarity':.96,'clip_margin':.1,'face_similarity':.8,'face_margin':.3,'method':'reviewed_reference_face_v1','before':byid[2],'reference':byid[1]}
        (self.output/'proposals.json').write_text(json.dumps([self.proposal]))
        (self.output/'quality_review.json').write_text(json.dumps({'approved_ids':[2]}))
        self.real_store=propagation.Store;propagation.Store=lambda:self.store

    def tearDown(self):
        propagation.Store=self.real_store;fixture.IdentityGroupTests.tearDown(self)

    def test_source_rules(self):
        row=self.proposal['reference']
        self.assertTrue(propagation.is_reference(row))
        self.assertFalse(propagation.is_reference({**row,'status':'automatic_role_match','reviewed':0}))
        self.assertTrue(propagation.is_reference({**row,'status':'automatic_role_match','reviewed':1}))
        self.assertFalse(propagation.is_reference({**row,'rejected':1}))
        self.assertFalse(propagation.is_reference({**row,'role':'U','reviewed':1}))

    def test_applied_box_is_proposal_not_reference(self):
        propagation.apply(self.output)
        row={r['id']:r for r in propagation.read_rows(self.store)}[2]
        self.assertEqual((row['role'],row['status']),('A','automatic_role_match'))
        self.assertFalse(propagation.is_reference(row))
        self.assertIn('box 1',row['note'])
        self.assertEqual(self.store.search({'roles':'A'})['total'],2)
        with self.assertRaises(ValueError):propagation.apply(self.output)

    def test_changed_reference_is_skipped(self):
        self.store.patch_detection(1,{'role':'B'})
        propagation.apply(self.output)
        self.assertEqual(self.store.detail(2)['boxes'][0]['role'],'U')

    def test_changed_target_is_skipped(self):
        self.store.patch_detection(2,{'role':'C'})
        propagation.apply(self.output)
        self.assertEqual(self.store.detail(2)['boxes'][0]['role'],'C')

    def test_reviewed_target_is_protected(self):
        self.store.patch_frame(2,{'reviewed':True})
        propagation.apply(self.output)
        self.assertEqual(self.store.detail(2)['boxes'][0]['role'],'U')

    def test_duplicate_role_is_skipped(self):
        with self.store.connect() as c:c.execute("INSERT INTO detections(run_id,class_name,role,x1,y1,x2,y2,status) VALUES (2,'person','A',100,10,200,200,'user_reviewed')")
        propagation.apply(self.output)
        self.assertEqual(self.store.detail(2)['boxes'][0]['role'],'U')

    def test_face_only_full_scan_does_not_claim_clip_evidence(self):
        del self.proposal['clip_similarity']
        self.proposal['method']='full_movie_insightface_v1'
        (self.output/'proposals.json').write_text(json.dumps([self.proposal]))
        propagation.apply(self.output)
        box=self.store.detail(2)['boxes'][0]
        self.assertEqual(box['method'],'full_movie_insightface_v1')
        self.assertIn('InsightFace=',box['note'])
        self.assertNotIn('CLIP=',box['note'])

    def test_round_label_is_saved_and_searchable(self):
        self.proposal['batch_label']='Reviewed round 2'
        (self.output/'proposals.json').write_text(json.dumps([self.proposal]))
        propagation.apply(self.output)
        self.assertEqual(self.store.search({'q':'Reviewed round 2'})['total'],1)
