import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import screenplay


def line(text, x=.13, y=.8):
    return {'text': text, 'x': x, 'y': y, 'height': .012, 'width': .7, 'confidence': .9}


class ScreenplayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.ocr = self.root / 'ocr'; self.ocr.mkdir()
        self.db = self.root / 'scenes.sqlite3'
        pages = [
            {'page': 1, 'lines': [line('EXT - SNOWY ROAD - DAY'), line('The blizzard covers the road.', y=.7)]},
            {'page': 2, 'lines': [line("INT - MINNIE'S STABLE - DAY"), line('A wooden door opens.', y=.7),
                                  line('MARQUIS', x=.45, y=.6), line('Dialogue must not enter scene descriptions.', x=.33, y=.5)]},
            {'page': 3, 'lines': [line("INT - MINNIE'S HABERDASHERY - NIGHT"), line('The fireplace burns.', y=.7)]}]
        for p in pages:
            (self.ocr / f"page_{p['page']:03}.json").write_text(json.dumps(p))
        screenplay.build(self.ocr, self.root/'source.pdf', destination=self.db, expected_pages=3)

    def tearDown(self):
        self.tmp.cleanup()

    def test_scene_geometry_and_dialogue_exclusion(self):
        s = screenplay.detail(2, self.db)
        self.assertEqual(s['location'], 'stable')
        self.assertIn('wooden door', s['description'])
        self.assertNotIn('Dialogue', s['description'])
        self.assertNotIn('MARQUIS', s['description'])

    def test_search_and_filters(self):
        self.assertEqual(screenplay.listing({'q':'wooden door', 'setting':'interior'}, self.db)['total'], 1)
        self.assertEqual(screenplay.listing({'q':'\u9a6c\u53a9'}, self.db)['items'][0]['id'], 2)
        self.assertEqual(screenplay.listing({'location':'lodge'}, self.db)['items'][0]['id'], 3)
        self.assertEqual(screenplay.listing({'dataset':'2'}, self.db)['total'], 0)
        self.assertEqual(screenplay.listing({'q':"' OR 1=1 --"}, self.db)['total'], 0)
        self.assertEqual(screenplay.listing({'q':'%'}, self.db)['total'], 0)
        self.assertEqual(screenplay.listing({'q':'Dialogue'}, self.db)['total'], 0)

    def test_keyword_excerpt_reaches_late_match(self):
        import sqlite3
        with sqlite3.connect(self.db) as c:
            c.execute('UPDATE scenes SET description=? WHERE id=1',('a long sentence. '*100+'fireplace burns',))
        result=screenplay.listing({'q':'fireplace'},self.db)
        self.assertIn('fireplace',result['items'][0]['excerpt'])
        self.assertTrue(result['items'][0]['excerpt'].startswith('…'))

    def test_missing_index_and_invalid_filter(self):
        self.assertFalse(screenplay.listing({}, self.root/'missing.sqlite3')['ready'])
        with self.assertRaises(ValueError): screenplay.listing({'location':'invalid'}, self.db)
        with self.assertRaises(KeyError): screenplay.detail(99, self.db)

    def test_incomplete_ocr_preserves_existing_index(self):
        before = self.db.read_bytes()
        with self.assertRaises(ValueError):
            screenplay.build(self.ocr, self.root/'source.pdf', destination=self.db, expected_pages=4)
        self.assertEqual(before, self.db.read_bytes())

    def test_chapter_and_cover_do_not_extend_scene(self):
        pages = [{'page':1,'lines':[line('INT - CABIN - DAY'),line('A door.',y=.7)]},
                 {'page':2,'lines':[line('Chapter Four')]},
                 {'page':3,'lines':[line('FOR YOUR CONSIDERATION')]}]
        s=screenplay.extract_scenes(pages)
        self.assertEqual(len(s),1)
        self.assertEqual(s[0]['page_end'],1)

    def test_combined_slugline_and_false_positive(self):
        self.assertEqual(screenplay.classify('INT / EXT - STAGECOACH - DAY'), ('coach','both'))
        self.assertEqual(screenplay.classify('EXT - STAGECOACH - DAY'), ('snow','exterior'))
        self.assertIsNone(screenplay.heading('Interesting things happen here.'))

    def test_unheaded_chapter_opening_and_unclear_text(self):
        bad=line('unreliable scanner text', y=.5);bad['confidence']=.3
        scenes=screenplay.extract_scenes([
            {'page':1,'lines':[line('Chapter Four')]},
            {'page':2,'lines':[line('CUT FROM BLACK:'),line('MEDIUM SHOT JESUS STATUE',y=.7),bad]},
            {'page':3,'lines':[line('INT - CABIN - DAY')]}])
        self.assertEqual(len(scenes),2)
        self.assertEqual(scenes[0]['setting'],'unspecified')
        self.assertNotIn('unreliable scanner text',scenes[0]['description'])
        self.assertIn('Unclear text',scenes[0]['description'])


if __name__ == '__main__': unittest.main()
