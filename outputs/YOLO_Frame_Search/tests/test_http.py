import base64
import csv
import http.client
import io
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import create_server


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.server=create_server(0,Path(cls.tmp.name)/'test.sqlite3')
        cls.port=cls.server.server_address[1]
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=3);cls.tmp.cleanup()

    def request(self,path,method='GET',body=None,headers=None):
        conn=http.client.HTTPConnection('127.0.0.1',self.port,timeout=20)
        head=headers or {}
        if body is not None:
            body=json.dumps(body);head={'Content-Type':'application/json',**head}
        conn.request(method,path,body,head)
        response=conn.getresponse();data=response.read();result=(response.status,dict(response.getheaders()),data);conn.close();return result

    def test_bootstrap_and_filters(self):
        status,_,data=self.request('/api/bootstrap');self.assertEqual(status,200)
        body=json.loads(data);self.assertEqual(body['stats']['frames'],525);self.assertTrue(body['model']['model_file_available'])
        status,_,data=self.request('/api/frames?roles=A,B');self.assertEqual(status,200);self.assertEqual(json.loads(data)['total'],132)
        status,_,_=self.request('/api/frames?start=08:00&end=07:00');self.assertEqual(status,400)

    def test_small_film_tiles_for_dense_thumbnail_mode(self):
        from PIL import Image
        status,headers,data=self.request('/media/92/tile')
        self.assertEqual(status,200);self.assertEqual(headers['Content-Type'],'image/jpeg')
        with Image.open(io.BytesIO(data)) as image:self.assertLessEqual(image.width,96)
        self.assertEqual(self.request('/media/999999/tile')[0],404)

    def test_script_scene_routes(self):
        from unittest.mock import patch
        import screenplay
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);ocr=root/'ocr';ocr.mkdir()
            (ocr/'page_001.json').write_text(json.dumps({'page':1,'lines':[
                {'text':'INT - STABLE - DAY','x':.13,'y':.8,'confidence':.9},
                {'text':'A wooden door opens.','x':.13,'y':.7,'confidence':.9}]}))
            pdf=root/'script.pdf';pdf.write_bytes(b'%PDF-test')
            index=root/'scenes.sqlite3'
            screenplay.build(ocr,pdf,destination=index,expected_pages=1)
            import scene_alignment
            with patch.object(screenplay,'INDEX',index),patch.object(scene_alignment,'ALIGNMENT_DB',root/'links.sqlite3'):
                status,_,data=self.request('/api/script-scenes?q=wooden&location=stable')
                self.assertEqual(status,200);self.assertEqual(json.loads(data)['total'],1)
                self.assertEqual(self.request('/api/script-scenes/1')[0],200)
                self.assertEqual(self.request('/api/script-scenes/999999')[0],404)
                self.assertEqual(self.request('/api/script-scenes?location=invalid')[0],400)
                status,headers,data=self.request('/screenplay/source.pdf')
                self.assertEqual(status,200);self.assertEqual(data,b'%PDF-test')
                self.assertEqual(headers['Content-Type'],'application/pdf')
                payload={'action':'add','start':'07:20','end':'07:24'}
                self.assertEqual(self.request('/api/script-scenes/1/links','POST',payload)[0],403)
                token=json.loads(self.request('/api/bootstrap')[2])['token'];head={'X-App-Token':token}
                status,_,data=self.request('/api/script-scenes/1/links','POST',payload,head)
                self.assertEqual(status,200);link=json.loads(data)['film_links'][0]
                self.assertEqual(link['status'],'proposed')
                payload={'action':'confirm','link_id':link['id'],'version':link['version']}
                status,_,data=self.request('/api/script-scenes/1/links','POST',payload,head)
                self.assertEqual(status,200);self.assertEqual(json.loads(data)['film_links'][0]['status'],'confirmed')
                status,_,data=self.request('/api/frames/86/script-scenes')
                self.assertEqual(status,200)
                self.assertEqual(self.request('/api/frames/999999/script-scenes')[0],404)
        self.assertEqual(self.request('/script-scenes.js')[0],200)
        self.assertEqual(self.request('/scene-correspondence.js')[0],200)
        self.assertEqual(self.request('/screenplay/page/999999.jpg')[0],404)

    def test_local_audio_transcript_and_clip_routes(self):
        from unittest.mock import patch
        import wave
        import audio_alignment
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/'transcription_v1';out.mkdir()
            (out/'progress.json').write_text(json.dumps({'status':'complete','through_seconds':2}))
            (out/'transcript.json').write_text('{}')
            (out/'film_transcript.srt').write_text('1\n00:00:00,000 --> 00:00:01,000\nExample.\n')
            with wave.open(str(root/'film_16khz_mono.wav'),'wb') as audio:
                audio.setparams((1,2,16000,0,'NONE','not compressed'));audio.writeframes(b'\0\0'*32000)
            with patch.object(audio_alignment,'ROOT',root),patch.object(audio_alignment,'TRANSCRIPT',out/'transcript.json'),patch.object(audio_alignment,'EVIDENCE',root/'missing.json'):
                status,_,data=self.request('/api/transcription-status');self.assertEqual(status,200)
                self.assertTrue(json.loads(data)['transcript_ready'])
                status,headers,data=self.request('/screenplay/audio-clip.wav?start=0&end=1')
                self.assertEqual(status,200);self.assertEqual(headers['Content-Type'],'audio/wav');self.assertEqual(data[:4],b'RIFF')
                self.assertEqual(self.request('/screenplay/audio-clip.wav?start=0&end=31')[0],400)
                self.assertEqual(self.request('/screenplay/audio-clip.wav')[0],400)
                status,headers,data=self.request('/screenplay/transcript.srt')
                self.assertEqual(status,200);self.assertIn('attachment',headers['Content-Disposition']);self.assertIn(b'Example.',data)
        self.assertEqual(self.request('/audio-evidence.js')[0],200)

    def test_frame_sentence_routes_are_workspace_scoped(self):
        status,_,data=self.request('/api/frame-sentences/summary')
        self.assertEqual(status,200);self.assertFalse(json.loads(data)['ready'])
        status,_,data=self.request('/api/frame-sentences')
        self.assertEqual(status,200);self.assertEqual(json.loads(data)['items'],[])
        status,_,data=self.request('/api/frames/92/script-sentences')
        self.assertEqual(status,200);self.assertEqual(json.loads(data)['matches'],[])
        self.assertEqual(self.request('/api/frames/999999/script-sentences')[0],404)
        self.assertEqual(self.request('/frame-sentences.js')[0],200)

    def test_line_field_endpoint_and_script(self):
        status,_,data=self.request('/api/line-data?roles=A,B&include_proposals=0')
        self.assertEqual(status,200)
        result=json.loads(data)
        self.assertEqual(result['scope_frames'],525)
        self.assertEqual(result['links'],[{'a':'A','b':'B','count':132}])
        status,_,_=self.request('/api/line-data?roles=Z');self.assertEqual(status,400)
        status,_,data=self.request('/line-field.js');self.assertEqual(status,200)
        self.assertIn(b'function updateLineField',data)

    def test_location_edit_and_filter(self):
        self.assertEqual(self.request('/api/locations/92','POST',{'location':'coach'})[0],403)
        token=json.loads(self.request('/api/bootstrap')[2])['token']
        head={'X-App-Token':token}
        self.assertEqual(self.request('/api/locations/92','POST',{'location':'coach'},head)[0],200)
        result=json.loads(self.request('/api/frames?location=coach')[2])
        self.assertEqual(result['total'],1)
        self.assertEqual(result['items'][0]['location']['source'],'manual')
        self.assertEqual(self.request('/api/locations/92','POST',{'location':'invalid'},head)[0],400)
        self.assertEqual(self.request('/api/locations/999999','POST',{'location':'coach'},head)[0],404)

    def test_multi_location_api_and_atomic_invalid_character_placement(self):
        token=json.loads(self.request('/api/bootstrap')[2])['token'];head={'X-App-Token':token}
        body={'locations':['snow','coach']}
        self.assertEqual(self.request('/api/locations/93','POST',body,head)[0],200)
        detail=json.loads(self.request('/api/frames/93')[2])
        self.assertEqual({p['location'] for p in detail['locations']},{'snow','coach'})
        invalid={'locations':['lodge'],'character_locations':{'invalid_role':'lodge'}}
        self.assertEqual(self.request('/api/locations/93','POST',invalid,head)[0],400)
        detail=json.loads(self.request('/api/frames/93')[2])
        self.assertEqual({p['location'] for p in detail['locations']},{'snow','coach'})

    def test_shot_review_script_range_and_authorization(self):
        status,_,data=self.request('/shot-review.js');self.assertEqual(status,200)
        self.assertIn(b'function bindShotReview',data)
        self.assertEqual(self.request('/api/shot-review/assign','POST',{'id':1,'role':'A'})[0],403)
        status,headers,data=self.request('/shot-media/preview.mp4',headers={'Range':'bytes=0-31'})
        self.assertEqual(status,206);self.assertEqual(len(data),32)
        self.assertEqual(headers['Accept-Ranges'],'bytes');self.assertTrue(headers['Content-Range'].startswith('bytes 0-31/'))
        self.assertEqual(self.request('/shot-media/preview.mp4',headers={'Range':'bytes=999999999999-'})[0],416)
        self.assertEqual(self.request('/shot-media/preview.mp4',headers={'Range':'bytes=0-1,5-6'})[0],416)
        self.assertEqual(self.request('/shot-media/crops/../../frame_index.sqlite3')[0],404)

    def test_segment_media_and_progress_endpoint(self):
        from unittest.mock import patch
        import shot_review
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);segment=root/'segments/000000_000480';(segment/'crops').mkdir(parents=True)
            (segment/'preview.mp4').write_bytes(b'0123456789')
            (segment/'crops/s1_t1_0.jpg').write_bytes(b'crop')
            (root/'manifest.json').write_text(json.dumps({'status':'running','active_segment':'000000_000480'}))
            (segment/'progress.json').write_text(json.dumps({'status':'tracking','processed_samples':10}))
            with patch.object(shot_review,'FULL_ROOT',root):
                status,headers,data=self.request('/shot-media/segments/000000_000480/preview.mp4',headers={'Range':'bytes=2-5'})
                self.assertEqual((status,data),(206,b'2345'))
                self.assertEqual(headers['Content-Range'],'bytes 2-5/10')
                self.assertEqual(self.request('/shot-media/segments/000000_000480/crops/s1_t1_0.jpg')[2],b'crop')
                progress=json.loads(self.request('/api/shot-review-progress')[2]);self.assertEqual(progress['segment_progress']['processed_samples'],10)
                self.assertEqual(self.request('/shot-media/segments/../../frame_index.sqlite3')[0],404)

    def test_track_groups_endpoints_and_auth(self):
        status,_,data=self.request('/api/track-groups');self.assertEqual(status,200);self.assertIn('totals',json.loads(data))
        self.assertEqual(self.request('/api/track-groups?tier=invalid')[0],400)
        for action in ('confirm','undo','rebuild'):
            self.assertEqual(self.request('/api/track-groups/'+action,'POST',{})[0],403)
        self.assertEqual(self.request('/api/track-groups/state')[0],200)
        self.assertEqual(self.request('/track-groups.js')[0],200)
        self.assertEqual(self.request('/track-match-media/../../frame_index.sqlite3')[0],404)
        for action in ('run','pause','undo'):
            self.assertEqual(self.request('/api/track-groups/auto/'+action,'POST',{})[0],403)

    def test_identity_group_confirm_undo_and_auth(self):
        import groups
        store=self.server.store
        with store.connect() as c:
            ids=[r[0] for r in c.execute("SELECT MIN(d.id) FROM detections d JOIN frames f ON f.active_run_id=d.run_id WHERE d.role='U' AND d.rejected=0 AND d.status IN ('automatic_unreviewed','uncertain_detection_or_identity') GROUP BY f.id LIMIT 2")]
            rows=[groups.current(c,i) for i in ids]
            gid=c.execute('INSERT INTO identity_groups(members,similarity) VALUES (?,.95)',(json.dumps(rows),)).lastrowid
        body={'group_id':gid,'role':'I','detection_ids':ids}
        self.assertEqual(self.request('/api/identity-groups/assign','POST',body)[0],403)
        status,_,data=self.request('/api/identity-groups')
        self.assertEqual(status,200);self.assertEqual(json.loads(data)['group']['id'],gid)
        token=json.loads(self.request('/api/bootstrap')[2])['token'];headers={'X-App-Token':token}
        status,_,data=self.request('/api/identity-groups/assign','POST',body,headers)
        self.assertEqual(status,200);batch=json.loads(data)['batch_id']
        status,_,_=self.request('/api/identity-groups/undo','POST',{'batch_id':batch},headers)
        self.assertEqual(status,200)
        status,_,data=self.request('/identity-groups.js');self.assertEqual(status,200)
        self.assertIn(b'function bindIdentityGroups',data)

    def test_mutations_require_the_same_origin_token(self):
        status,_,_=self.request('/api/frames/92','POST',{'note':'This must not be saved.'})
        self.assertEqual(status,403)
        status,_,data=self.request('/api/frames/92');self.assertEqual(json.loads(data)['note'],'')

    def test_group_not_people_endpoint_and_undo(self):
        import groups
        store=self.server.store
        with store.connect() as c:
            ids=[r[0] for r in c.execute("SELECT MIN(d.id) FROM detections d JOIN frames f ON f.active_run_id=d.run_id JOIN detection_runs r ON r.id=d.run_id WHERE r.reviewed=0 AND d.role='U' AND d.rejected=0 AND d.status IN ('automatic_unreviewed','uncertain_detection_or_identity') GROUP BY f.id LIMIT 2")]
            rows=[groups.current(c,i) for i in ids]
            gid=c.execute('INSERT INTO identity_groups(members,similarity) VALUES (?,.95)',(json.dumps(rows),)).lastrowid
        body={'group_id':gid,'detection_ids':ids}
        self.assertEqual(self.request('/api/identity-groups/reject','POST',body)[0],403)
        token=json.loads(self.request('/api/bootstrap')[2])['token'];headers={'X-App-Token':token}
        status,_,data=self.request('/api/identity-groups/reject','POST',body,headers)
        self.assertEqual(status,200);batch=json.loads(data)['batch_id']
        with store.connect() as c:self.assertTrue(all(groups.current(c,i)['rejected']==1 for i in ids))
        self.assertEqual(self.request('/api/identity-groups/undo','POST',{'batch_id':batch},headers)[0],200)
        with store.connect() as c:self.assertTrue(all(groups.current(c,i)['rejected']==0 for i in ids))
        with store.connect() as c:c.execute('DELETE FROM identity_groups WHERE id=?',(gid,))

    def test_save_note_and_export_search_results(self):
        token=json.loads(self.request('/api/bootstrap')[2])['token']
        status,_,_=self.request('/api/frames/92','POST',{'note':'HTTPExactTestNote43'},{'X-App-Token':token});self.assertEqual(status,200)
        status,headers,data=self.request('/api/export.csv?q=HTTPExactTestNote43');self.assertEqual(status,200)
        self.assertIn('attachment',headers['Content-Disposition'])
        rows=list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))));self.assertEqual(len(rows),1);self.assertEqual(rows[0]['id'],'92')
        self.request('/api/frames/92','POST',{'note':''},{'X-App-Token':token})

    def test_upload_decodes_image_and_creates_searchable_record(self):
        import cv2
        import numpy as np
        image=np.full((80,120,3),160,np.uint8);ok,encoded=cv2.imencode('.jpg',image);self.assertTrue(ok)
        token=json.loads(self.request('/api/bootstrap')[2])['token']
        status,_,data=self.request('/api/uploads','POST',{'filename':'UniqueUploadedStill.jpg','image':base64.b64encode(encoded).decode(),'run_yolo':False},{'X-App-Token':token})
        self.assertEqual(status,201);fid=json.loads(data)['frame_id']
        status,_,data=self.request('/api/frames/'+str(fid));self.assertEqual(status,200)
        frame=json.loads(data);self.assertEqual((frame['width'],frame['height']),(120,80));self.assertEqual(frame['runs'],[])
        status,_,data=self.request('/api/frames?q=UniqueUploadedStill');self.assertEqual(json.loads(data)['total'],1)
        status,headers,data=self.request('/media/'+str(fid)+'/thumb');self.assertEqual(status,200);self.assertEqual(headers['Content-Type'],'image/jpeg');self.assertTrue(data.startswith(b'\xff\xd8'))

    def test_no_arbitrary_file_serving_and_bad_host_rejected(self):
        status,_,_=self.request('/static/../../database.py');self.assertEqual(status,404)
        status,_,_=self.request('/data/frame_index.sqlite3');self.assertEqual(status,404)
        status,_,_=self.request('/api/stats',headers={'Host':'untrusted.example'});self.assertEqual(status,403)

    def test_z_shutdown_is_explicit_and_token_protected(self):
        status,_,_=self.request('/api/shutdown','POST',{});self.assertEqual(status,403)
        token=json.loads(self.request('/api/bootstrap')[2])['token']
        status,_,data=self.request('/api/shutdown','POST',{}, {'X-App-Token':token})
        self.assertEqual(status,200);self.assertTrue(json.loads(data)['ok'])
        self.thread.join(timeout=3);self.assertFalse(self.thread.is_alive())


if __name__=='__main__':unittest.main()
