import unittest
import test_database as fixtures
from locations import assign_manual

class LocationTests(unittest.TestCase):
    setUp=fixtures.DatabaseTests.setUp
    tearDown=fixtures.DatabaseTests.tearDown

    def test_location_filter_and_manual_edit_preserve_identity(self):
        before=self.store.detail(92)
        with self.store.connect() as c:assign_manual(c,92,'coach')
        after=self.store.detail(92)
        self.assertEqual(before['boxes'],after['boxes'])
        self.assertEqual(before['runs'],after['runs'])
        self.assertEqual(before['audit'],after['audit'])
        self.assertEqual(before['observed_roles'],after['observed_roles'])
        self.assertEqual(after['location']['source'],'manual')
        self.assertEqual([f['id'] for f in self.store.search({'location':'coach'})['items']],[92])
        self.assertEqual(self.store.search({'location':'unknown'})['total'],524)
        with self.assertRaises(ValueError):self.store.search({'location':'bad'})

    def test_line_counts_unknown_and_person_place_links(self):
        with self.store.connect() as c:
            assign_manual(c,92,'snow')
            roles=[r[0] for r in c.execute('SELECT role FROM frame_roles WHERE frame_id=92')]
        data=self.store.line_data({})
        self.assertEqual(sum(p['count'] for p in data['locations']),525)
        snow=next(p for p in data['locations'] if p['location']=='snow')
        self.assertEqual((snow['count'],snow['observed']),(1,1))
        links={(p['a'],p['b']):p['count'] for p in data['location_links']}
        for role in roles:self.assertEqual(links[(role,'place_snow')],1)
        scoped=self.store.line_data({'location':'snow'})
        self.assertEqual(scoped['scope_frames'],1)
        self.assertEqual(sum(p['count'] for p in scoped['locations']),1)

    def test_automatic_refresh_preserves_manual_locations(self):
        from locations import save_predictions
        with self.store.connect() as c:assign_manual(c,92,'coach')
        save_predictions(self.store,[{'frame_id':92,'location':'snow'},{'frame_id':93,'location':'lodge'}],'test_model')
        self.assertEqual(self.store.detail(92)['location']['location'],'coach')
        self.assertEqual(self.store.detail(93)['location']['location'],'lodge')
        save_predictions(self.store,[{'frame_id':93,'location':'snow'}],'test_model_2')
        self.assertEqual(self.store.detail(93)['location']['location'],'snow')

    def test_timeline_sorts_frames_and_preserves_location_returns(self):
        from locations import attach_line_data
        with self.store.connect() as c:
            for fid,place in [(92,'coach'),(93,'snow'),(94,'coach')]:assign_manual(c,fid,place)
            data={}
            attach_line_data(c,data,[{'id':94,'time_seconds':300},{'id':92,'time_seconds':100},{'id':93,'time_seconds':200}],{92:{'A'},93:{'A'},94:{'A'}},['A','B'])
        seq=data['location_timelines']['A']
        self.assertEqual([e['location'] for e in seq],['coach','snow','coach'])
        self.assertEqual([e['start_seconds'] for e in seq],[100,200,300])
        self.assertEqual(data['location_timelines']['B'],[])

    def test_four_named_places_and_unclassified(self):
        from locations import PLACES
        self.assertEqual(set(PLACES),{'snow','lodge','stable','coach','unknown'})
        self.assertEqual(PLACES['lodge']['name'],'Wooden cabin (indoors)')
        self.assertEqual(PLACES['stable']['name'],'Stable')

    def test_multi_location_frame_filters_and_individual_character_paths(self):
        from locations import assign_character_places
        before=self.store.detail(92)
        with self.store.connect() as c:
            for role in ['A','B']:c.execute('INSERT OR IGNORE INTO frame_roles VALUES (?,?,?)',(92,role,'test_presence'))
            assign_manual(c,92,['snow','coach'])
            assign_character_places(c,92,{'A':'snow','B':'coach'})
        after=self.store.detail(92)
        self.assertEqual(before['boxes'],after['boxes'])
        self.assertEqual(before['runs'],after['runs'])
        self.assertEqual({p['location'] for p in after['locations']},{'snow','coach'})
        for place in ['snow','coach']:self.assertIn(92,[f['id'] for f in self.store.search({'location':place},all_rows=True)['items']])
        t=after['time_seconds'];data=self.store.line_data({'roles':'A,B','start':t,'end':t})
        self.assertEqual(data['multi_location_frames'],1)
        links={(l['a'],l['b']):l['count'] for l in data['location_links']}
        self.assertEqual(links[('A','place_snow')],1)
        self.assertEqual(links[('B','place_coach')],1)
        self.assertNotIn(('A','place_coach'),links)
        self.assertEqual(data['location_timelines']['A'][0]['location'],'snow')
        self.assertEqual(data['location_timelines']['B'][0]['location'],'coach')

    def test_multi_location_unplaced_characters_stay_unknown_and_manual_tags_survive_refresh(self):
        from locations import save_predictions,assign_character_places
        with self.store.connect() as c:
            c.execute('INSERT OR IGNORE INTO frame_roles VALUES (?,?,?)',(92,'A','test_presence'))
            assign_manual(c,92,['snow','coach'])
        t=self.store.detail(92)['time_seconds']
        data=self.store.line_data({'roles':'A','start':t,'end':t})
        self.assertEqual(data['location_timelines']['A'][0]['location'],'unknown')
        save_predictions(self.store,[{'frame_id':92,'location':'lodge'}],'new_auto_model')
        self.assertEqual({p['location'] for p in self.store.detail(92)['locations']},{'snow','coach'})
        with self.store.connect() as c:
            with self.assertRaises(ValueError):assign_character_places(c,92,{'A':'lodge'})
            with self.assertRaises(ValueError):assign_manual(c,92,['unknown','coach'])
            assign_character_places(c,92,{'A':'snow'})
            assign_manual(c,92,'coach')
        self.assertEqual(self.store.detail(92)['character_locations'],{})

    def test_prediction_refresh_clears_stale_auto_tags_but_protects_manual_tags(self):
        from locations import save_predictions
        with self.store.connect() as c:
            c.execute('INSERT INTO frame_locations VALUES (?,?,?,?,?,?,?)',(92,'snow','automatic',.9,.1,'old_model','old'))
            c.execute('INSERT INTO frame_location_tags VALUES (?,?,?,?,?)',(92,'snow','automatic','old_model','old'))
            c.execute('INSERT INTO frame_location_tags VALUES (?,?,?,?,?)',(92,'coach','automatic','old_model','old'))
        save_predictions(self.store,[{'frame_id':92,'location':'lodge'}],'new_model')
        self.assertEqual([p['location'] for p in self.store.detail(92)['locations']],['lodge'])
        with self.store.connect() as c:
            assign_manual(c,93,['snow','coach'])
            c.execute("UPDATE frame_locations SET source='automatic' WHERE frame_id=93")
        save_predictions(self.store,[{'frame_id':93,'location':'lodge'}],'new_model')
        self.assertEqual({p['location'] for p in self.store.detail(93)['locations']},{'snow','coach'})

    def test_flashback_precedes_main_story_without_changing_film_times(self):
        with self.store.connect() as c:
            dataset=c.execute('SELECT dataset_id FROM frames WHERE id=92').fetchone()[0]
            c.execute('INSERT INTO narrative_flashbacks VALUES (?,?,?,?)',(dataset,7200,8400,'User-confirmed earlier events'))
            for fid,time in [(92,100),(93,7300),(94,8500)]:
                c.execute('UPDATE frames SET time_seconds=? WHERE id=?',(time,fid))
                c.execute('INSERT OR IGNORE INTO frame_roles VALUES (?,?,?)',(fid,'A','test_presence'))
                assign_manual(c,fid,'lodge')
        data=self.store.line_data({'roles':'A','location':'lodge'})
        episodes=data['location_timelines']['A']
        self.assertEqual([e['start_seconds'] for e in episodes],[7300,100,8500])
        self.assertEqual([e['timeline_start_seconds'] for e in episodes],[100,1300,8500])
        self.assertEqual([e['location'] for e in episodes],['lodge']*3)
        self.assertEqual(data['start_seconds'],100)
        self.assertEqual(data['timeline_start_seconds'],100)
        film=self.store.line_data({'roles':'A','location':'lodge','timeline_order':'film'})
        self.assertEqual(film['location_timelines']['A'][0]['start_seconds'],100)
        self.assertEqual(film['location_timelines']['A'][0]['end_seconds'],8500)
        scoped=self.store.line_data({'roles':'A','location':'lodge','start':'120:00','end':'140:00'})
        self.assertEqual(scoped['scope_frames'],1)
        self.assertEqual(scoped['location_timelines']['A'][0]['start_seconds'],7300)
        with self.assertRaises(ValueError):self.store.line_data({'timeline_order':'invalid'})


    def test_film_first_appearance_stays_stable_when_scope_is_cropped(self):
        with self.store.connect() as c:
            for fid,time in [(92,100),(93,7300)]:
                c.execute('UPDATE frames SET time_seconds=? WHERE id=?',(time,fid))
                c.execute('INSERT OR IGNORE INTO frame_roles VALUES (?,?,?)',(fid,'A','test_presence'))
                assign_manual(c,fid,'lodge')
        data=self.store.line_data({'roles':'A','location':'lodge','start':'120:00','end':'140:00'})
        self.assertEqual(data['scope_frames'],1)
        self.assertEqual(data['roles'][0]['first_appearance_seconds'],100)
        self.assertEqual(data['roles'][0]['first_appearance_location'],'lodge')
        self.assertEqual(data['location_timelines']['A'][0]['start_seconds'],7300)
