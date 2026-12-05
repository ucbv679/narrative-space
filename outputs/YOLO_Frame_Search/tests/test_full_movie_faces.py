import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import full_movie_faces as faces
import json
import test_groups as fixture
from propagate_reviewed import read_rows


class FullMovieFaceAssociationTests(unittest.TestCase):
    def test_background_face_at_edge_is_not_assigned_to_foreground(self):
        body=[895,191,1909,889]
        self.assertFalse(faces.valid_association(body,[945,425,1005,495]))
        self.assertIsNone(faces.choose_face(body,[{'bbox':[945,425,1005,495]}]))

    def test_face_must_be_in_head_region(self):
        self.assertTrue(faces.valid_association([0,0,200,400],[70,20,130,100]))
        self.assertFalse(faces.valid_association([0,0,200,400],[70,310,130,390]))

    def test_multiple_similar_sized_faces_abstain(self):
        detections=[{'bbox':[40,20,90,80]},{'bbox':[110,20,165,80]}]
        self.assertIsNone(faces.choose_face([0,0,200,400],detections))

    def test_larger_face_can_be_chosen_with_background_face(self):
        detections=[{'bbox':[40,20,90,80]},{'bbox':[80,30,170,150]}]
        self.assertEqual(faces.choose_face([0,0,220,400],detections),1)

    def test_overlap_supports_duplicate_face_detection(self):
        self.assertAlmostEqual(faces.iou([0,0,100,100],[0,0,100,100]),1)
        self.assertEqual(faces.iou([0,0,100,100],[200,200,300,300]),0)
        self.assertGreater(faces.iou([0,0,100,100],[10,10,110,110]),.4)


class FullMovieReconciliationTests(unittest.TestCase):
    def setUp(self):
        fixture.IdentityGroupTests.setUp(self)
        self.store.patch_detection(1,{'role':'A'})
        with self.store.connect() as c:c.execute("UPDATE detections SET role='F',status='automatic_role_match' WHERE id=2")
        self.output=Path(self.tmp.name)/'full_scan';self.output.mkdir()
        rows=read_rows(self.store)
        (self.output/'snapshot.json').write_text(json.dumps({'rows':rows}))
        (self.output/'quality_review.json').write_text(json.dumps({'approved_conflict_ids':[2]}))
        self.proposal={'id':2,'frame_id':2,'reference_id':1,'existing_role':'F','predicted_role':'A','face_similarity':.8,'face_margin':.3}
        (self.output/'existing_identity_conflicts.json').write_text(json.dumps([self.proposal]))
        self.actual_store=faces.Store;faces.Store=lambda:self.store

    def tearDown(self):
        faces.Store=self.actual_store;fixture.IdentityGroupTests.tearDown(self)

    def test_old_automatic_identity_can_be_reconciled_but_is_not_reviewed(self):
        faces.reconcile_automatic(self.output)
        box=self.store.detail(2)['boxes'][0]
        self.assertEqual((box['role'],box['status']),('A','automatic_role_match'))
        self.assertIn('previous automatic role F',box['note'])
        with self.assertRaises(ValueError):faces.reconcile_automatic(self.output)

    def test_later_human_edit_is_preserved(self):
        self.store.patch_detection(2,{'role':'C'})
        faces.reconcile_automatic(self.output)
        self.assertEqual(self.store.detail(2)['boxes'][0]['role'],'C')

    def test_user_reviewed_version_is_preserved(self):
        self.store.patch_frame(2,{'reviewed':True})
        faces.reconcile_automatic(self.output)
        self.assertEqual(self.store.detail(2)['boxes'][0]['role'],'F')

    def test_changed_reference_is_preserved(self):
        self.store.patch_detection(1,{'role':'B'})
        faces.reconcile_automatic(self.output)
        self.assertEqual(self.store.detail(2)['boxes'][0]['role'],'F')
