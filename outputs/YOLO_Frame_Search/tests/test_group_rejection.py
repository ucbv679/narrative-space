import json
import unittest
import test_groups as fixture
import groups


class GroupRejectionTests(unittest.TestCase):
    def setUp(self):fixture.IdentityGroupTests.setUp(self)
    def tearDown(self):fixture.IdentityGroupTests.tearDown(self)
    def reject(self,ids=None):return groups.reject(self.store,{'group_id':1,'detection_ids':[1,2] if ids is None else ids})

    def test_not_people_excludes_entire_group_and_undo_restores_exact_state(self):
        with self.store.connect() as c:before=[groups.current(c,i) for i in [1,2]]
        result=self.reject()
        self.assertEqual((result['count'],result['action']),(2,'rejected_not_person'))
        self.assertEqual(self.store.stats()['boxes'],0)
        self.assertEqual(self.store.search({'roles':'U'})['total'],0)
        self.assertEqual(groups.listing(self.store)['total'],0)
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM audit_log WHERE action='reject_identity_group'").fetchone()[0],2)
            self.assertTrue(all(groups.current(c,i)['status']=='user_rejected' for i in [1,2]))
        groups.undo(self.store,result['batch_id'])
        with self.store.connect() as c:self.assertEqual([groups.current(c,i) for i in [1,2]],before)
        self.assertEqual(groups.listing(self.store)['remaining_boxes'],2)

    def test_stale_or_named_member_rejects_entire_request(self):
        self.store.patch_detection(2,{'role':'B'})
        with self.assertRaises(ValueError):self.reject()
        self.assertEqual(self.store.detail(1)['boxes'][0]['rejected'],0)
        self.assertEqual(self.store.detail(2)['boxes'][0]['role'],'B')

    def test_reviewed_member_is_protected(self):
        self.store.patch_frame(2,{'reviewed':True})
        with self.assertRaises(ValueError):self.reject()
        self.assertEqual(self.store.detail(1)['boxes'][0]['rejected'],0)

    def test_later_edit_blocks_undo(self):
        result=self.reject();self.store.patch_frame(1,{'note':'A later user note'})
        with self.assertRaises(ValueError):groups.undo(self.store,result['batch_id'])
        self.assertEqual(self.store.detail(2)['boxes'][0]['rejected'],1)

    def test_invalid_selection_does_not_change_data(self):
        for ids in [[],[1,1],[1,999],['1']]:
            with self.assertRaises(ValueError):self.reject(ids)
        self.assertEqual(self.store.stats()['boxes'],2)

    def test_legacy_identity_batch_can_still_be_undone(self):
        result=groups.assign(self.store,{'group_id':1,'role':'A','detection_ids':[1,2]})
        with self.store.connect() as c:
            payload=json.loads(c.execute('SELECT payload FROM identity_batches WHERE id=?',(result['batch_id'],)).fetchone()[0]);payload.pop('kind',None)
            c.execute('UPDATE identity_batches SET payload=? WHERE id=?',(json.dumps(payload),result['batch_id']))
        groups.undo(self.store,result['batch_id'])
        self.assertEqual(self.store.detail(1)['boxes'][0]['role'],'U')
