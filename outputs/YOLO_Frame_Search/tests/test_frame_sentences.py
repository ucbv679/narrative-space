import sys
import unittest
import tempfile
import sqlite3
import json
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import frame_sentences as fs
import audio_alignment


class FrameSentenceTests(unittest.TestCase):
    def test_abbreviations_keep_original_sentences(self):
        text='Maj.Warren sits down. O.B. opens a door. John asks a question?'
        sentences=fs.split_sentences(text)
        self.assertEqual([s[0] for s in sentences],['Maj.Warren sits down.','O.B. opens a door.','John asks a question?'])
        for value,a,b in sentences:self.assertEqual(text[a:b].strip(),value)

    def test_dialogue_requires_current_time_not_whole_scene(self):
        m={'sentence_id':'one','start':100,'end':104,'score':.95}
        self.assertIsNone(fs.select_dialogue(99.999,[m]))
        self.assertEqual(fs.select_dialogue(100,[m]),m)
        self.assertIsNone(fs.select_dialogue(104,[m]))
        other={**m,'sentence_id':'two','score':.94}
        self.assertIsNone(fs.select_dialogue(102,[m,other]))

    def test_visual_trial_excludes_unobservable_events_and_hypotheticals(self):
        def eligible(text,kind='action'):return bool(fs.visual_eligible({'text':text,'kind':kind,'complete':True}))
        self.assertFalse(eligible('John could walk across the room if he wanted.'))
        self.assertFalse(eligible('John SMASHES the shotgun stock against the stones.'))
        self.assertFalse(eligible('He sits in the chair by the fire.'))
        self.assertFalse(eligible('Minnie stands inside the room beside the table.'))
        self.assertTrue(eligible("The Cowboy Fella sits at his table, writing in a little book."))
        self.assertTrue(eligible('A snow covered mountain range fills the landscape.','environment'))

    def test_names_gate_visual_evidence_without_guessing_supporting_identity(self):
        self.assertEqual(fs.required_roles('John Ruth stands beside Daisy.'),{'B','C'})
        self.assertEqual(fs.required_roles('Jody Domergue sits on the floor.'),{'K'})
        self.assertIsNone(fs.required_roles('Judy stands by the carriage.'))

    def test_whole_sentence_match_does_not_emit_sliding_fragments(self):
        text='Like I said friend you got me at a bit of a disadvantage.'
        words=[{'token':t,'start':10+i*.2,'end':10+i*.2+.15,'probability':.99} for i,t in enumerate(audio_alignment.tokens(text))]
        matches,_=audio_alignment.find_matches([{'id':1,'scene_id':9,'page':28,'text':text}],words,whole_sentences=True)
        self.assertEqual(len(matches),1)
        self.assertEqual(matches[0]['script_text'],' '.join(audio_alignment.tokens(text)))

    def test_trial_snapshot_invalidates_when_source_or_ranges_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            index=Path(tmp)/'sentences.sqlite3';store=SimpleNamespace(path=Path(tmp)/'frames.sqlite3')
            scene={'id':1,'heading':'INT - CABIN - DAY','page_start':1,'page_end':1,'description':'A room.'}
            meta={'workspace':fs.scene_alignment.workspace(store),
                  'scene_fingerprints':{'1':fs.scene_alignment.fingerprint(scene)},
                  'summary':{'matched_frames':1},'link_signature':'original'}
            with sqlite3.connect(index) as c:
                c.execute('CREATE TABLE metadata(key TEXT,value TEXT)')
                c.executemany('INSERT INTO metadata VALUES(?,?)',[(k,json.dumps(v)) for k,v in meta.items()])
            with patch.object(fs,'INDEX',index),patch.object(fs.scene_alignment,'scene_rows',return_value=[scene]),patch.object(fs,'link_signature',return_value='original'):
                self.assertTrue(fs.summary(store)['ready'])
                with patch.object(fs,'link_signature',return_value='changed'):self.assertFalse(fs.summary(store)['ready'])
                with patch.object(fs.scene_alignment,'scene_rows',return_value=[{**scene,'description':'A changed script.'}]):self.assertFalse(fs.summary(store)['ready'])


if __name__=='__main__':unittest.main()
