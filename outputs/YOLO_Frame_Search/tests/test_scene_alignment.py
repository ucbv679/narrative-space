import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from database import Store
import screenplay
import scene_alignment as alignment


class AlignmentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();root=Path(self.tmp.name)
        self.store=Store(root/'frames.sqlite3');self.store.initialise()
        with self.store.connect() as c:
            c.execute("INSERT INTO datasets(id,title,import_key,description,created_at) VALUES(1,'Test','test','','now')")
            for i,t in enumerate((60,62,64,7200,7202),1):
                c.execute('''INSERT INTO frames(id,dataset_id,filename,title,time_seconds,image_path,width,height,active_bottom,created_at)
                    VALUES(?,1,?,'Frame',?,'/tmp/test.jpg',100,100,100,'now')''',(i,str(i)+'.jpg',t))
        ocr=root/'ocr';ocr.mkdir()
        (ocr/'page_001.json').write_text(json.dumps({'page':1,'lines':[
            {'text':'INT - CABIN - DAY','x':.13,'y':.8,'confidence':1},
            {'text':'A wooden room.','x':.13,'y':.7,'confidence':1}]}))
        index=root/'script.sqlite3';screenplay.build(ocr,root/'source.pdf',destination=index,expected_pages=1)
        self.patches=[patch.object(screenplay,'INDEX',index),patch.object(alignment,'ALIGNMENT_DB',root/'links.sqlite3')]
        for p in self.patches:p.start()
        self.baseline=self.store.path.read_bytes()

    def tearDown(self):
        for p in reversed(self.patches):p.stop()
        self.tmp.cleanup()

    def test_candidate_confirm_reject_restore_and_no_frame_writes(self):
        self.assertEqual(alignment.seed(self.store,[{'scene_id':1,'start':'01:00','end':'01:04','anchors':['01:02'],'evidence':'Context'}]),1)
        detail=alignment.attach(self.store,screenplay.detail(1));link=detail['film_links'][0]
        self.assertEqual(link['frames'][0]['id'],2);self.assertEqual(link['status'],'proposed')
        self.assertEqual(alignment.for_frame(self.store,2)['items'][0]['scene_id'],1)
        self.assertEqual(alignment.for_frame(self.store,4)['items'],[])
        for action,status in [('confirm','confirmed'),('reject','rejected'),('restore','proposed')]:
            detail=alignment.edit(self.store,1,{'action':action,'link_id':link['id'],'version':link['version']})
            link=detail['film_links'][0];self.assertEqual(link['status'],status)
            self.assertEqual(bool(alignment.for_frame(self.store,2)['items']),status!='rejected')
        self.assertEqual(self.store.path.read_bytes(),self.baseline)
        # Rebuilding proposals must preserve rejected/manual decisions as well.
        self.assertEqual(alignment.seed(self.store,[{'scene_id':1,'start':'01:00','end':'01:04','anchors':['01:00'],'evidence':'New'}]),0)

    def test_stale_edit_and_invalid_range_rollback(self):
        link=alignment.edit(self.store,1,{'action':'add','start':'01:00','end':'01:04'})['film_links'][0]
        with self.assertRaises(ValueError):alignment.edit(self.store,1,{'action':'confirm','link_id':link['id'],'version':0})
        for a,b in [('01:04','01:00'),('nan','01:00'),('00:00','00:10'),('02:00:00','03:00:00')]:
            with self.assertRaises(ValueError):alignment.edit(self.store,1,{'action':'add','start':a,'end':b})
        self.assertEqual(len(alignment.attach(self.store,screenplay.detail(1))['film_links']),1)

    def test_flashback_uses_film_time_and_multiple_ranges(self):
        alignment.edit(self.store,1,{'action':'add','start':'01:00','end':'01:04'})
        d=alignment.edit(self.store,1,{'action':'add','start':'02:00:00','end':'02:00:02'})
        self.assertEqual(len(d['film_links']),2)
        self.assertEqual(d['film_links'][1]['start_seconds'],7200)
        self.assertEqual(d['film_links'][1]['frames'][0]['time_seconds'],7200)

    def test_workspace_and_script_fingerprint_isolation(self):
        alignment.edit(self.store,1,{'action':'add','start':'01:00','end':'01:04'})
        other=Store(Path(self.tmp.name)/'other.sqlite3')
        self.assertEqual(alignment.attach(other,screenplay.detail(1))['film_links'],[])
        with sqlite3.connect(screenplay.INDEX) as c:c.execute("UPDATE scenes SET description='Different version'")
        self.assertEqual(alignment.attach(self.store,screenplay.detail(1))['film_links'],[])


if __name__=='__main__':unittest.main()
