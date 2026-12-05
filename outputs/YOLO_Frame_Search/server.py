#!/usr/bin/env python3
"""Loopback-only frame library with a SQLite database and real local YOLO jobs."""
from __future__ import annotations

import argparse
import base64
import csv
import importlib.util
import hashlib
import io
import json
import mimetypes
import os
import queue
import re
import secrets
import threading
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from database import APP_DIR, DEFAULT_DB, ROLES, Store, now
import groups
import fight_review
import shot_review
import track_groups
import auto_tracks
import screenplay
import scene_alignment
import audio_alignment
import frame_sentences

MODEL_PATH = Path('/Users/luoyongsheng/Documents/AI\u89c6\u89c9\u6a21\u578b\u5de5\u4f5c\u574a/yolo26n.pt')
STATIC_DIR = APP_DIR / 'static'
MAX_BODY = 30 * 1024 * 1024
WORKSPACE_ID = hashlib.sha256(str(APP_DIR).encode()).hexdigest()[:16]


class YoloWorker:
    def __init__(self, store):
        self.store = store
        self.queue = queue.Queue()
        self.model = None
        with store.connect() as c:
            c.execute("UPDATE jobs SET status='failed',error=?,finished_at=? WHERE status IN ('queued','running')",
                      ('The app restarted before this job finished. Please run it again.', now()))
        threading.Thread(target=self.loop, daemon=True, name='local-yolo').start()

    @staticmethod
    def availability():
        return {'id': 'yolo26n', 'name': 'YOLO26n', 'model_file_available': MODEL_PATH.is_file(),
                'runtime_available': importlib.util.find_spec('ultralytics') is not None,
                'device': 'CPU', 'local_only': True}

    def submit(self, frame_id, settings):
        if not isinstance(settings, dict):
            raise ValueError('Detection settings must be an object.')
        if not MODEL_PATH.is_file():
            raise ValueError('The local YOLO26n model file is missing. See the README for its configured location.')
        if importlib.util.find_spec('ultralytics') is None:
            raise ValueError('Ultralytics is not available in this Python environment. Use Launch Frame Index.command.')
        confidence = float(settings.get('confidence', .25))
        size = int(settings.get('image_size', 1280))
        if not .05 <= confidence <= .95:
            raise ValueError('YOLO confidence must be between 0.05 and 0.95.')
        if size not in [640, 960, 1280]:
            raise ValueError('Choose an inference size of 640, 960 or 1280.')
        clean = {'confidence': confidence, 'image_size': size,
                 'only_person': bool(settings.get('only_person', True)),
                 'crop_active': bool(settings.get('crop_active', True)),
                 'activate': bool(settings.get('activate', False))}
        with self.store.connect() as c:
            if not c.execute('SELECT id FROM frames WHERE id=?', (frame_id,)).fetchone():
                raise KeyError('Frame not found.')
            if c.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0] >= 5:
                raise ValueError('Five jobs are already queued. Wait for one to finish before adding another.')
            job = c.execute('INSERT INTO jobs(frame_id,status,model,settings,created_at) VALUES (?,?,?,?,?)',
                            (frame_id, 'queued', 'YOLO26n', json.dumps(clean), now())).lastrowid
        self.queue.put(job)
        return job

    def loop(self):
        while True:
            job = self.queue.get()
            try:
                self.run(job)
            except Exception as e:
                traceback.print_exc()
                with self.store.connect() as c:
                    c.execute("UPDATE jobs SET status='failed',error=?,finished_at=? WHERE id=?", (str(e)[:500], now(), job))
            finally:
                self.queue.task_done()

    def run(self, job):
        with self.store.connect() as c:
            record = c.execute('SELECT * FROM jobs WHERE id=?', (job,)).fetchone()
            frame = c.execute('SELECT * FROM frames WHERE id=?', (record['frame_id'],)).fetchone()
            settings = json.loads(record['settings'])
            c.execute("UPDATE jobs SET status='running',started_at=? WHERE id=?", (now(), job))
        os.environ.setdefault('YOLO_CONFIG_DIR', str(APP_DIR / 'data' / 'yolo_config'))
        os.environ.setdefault('MPLCONFIGDIR', str(APP_DIR / 'data' / 'matplotlib'))
        import cv2
        image = cv2.imread(frame['image_path'])
        if image is None:
            raise ValueError('The source image could not be read.')
        if self.model is None:
            from ultralytics import YOLO
            self.model = YOLO(str(MODEL_PATH))
        top = frame['active_top'] if settings['crop_active'] else 0
        bottom = frame['active_bottom'] if settings['crop_active'] else frame['height']
        result = self.model.predict(image[top:bottom], conf=settings['confidence'], imgsz=settings['image_size'],
                                    classes=[0] if settings['only_person'] else None, device='cpu', verbose=False)[0]
        with self.store.connect() as c:
            run = c.execute('INSERT INTO detection_runs(frame_id,model,kind,settings,created_at) VALUES (?,?,?,?,?)',
                            (frame['id'], 'YOLO26n', 'local_yolo', json.dumps(settings), now())).lastrowid
            for box, score, category in zip(result.boxes.xyxy.cpu().tolist(), result.boxes.conf.cpu().tolist(), result.boxes.cls.cpu().tolist()):
                x1, y1, x2, y2 = box
                c.execute('''INSERT INTO detections(run_id,class_name,role,confidence,x1,y1,x2,y2,status,method)
                             VALUES (?,?,?,?,?,?,?,?,?,?)''',
                          (run, result.names[int(category)], 'U', score, max(0,x1), max(0,y1+top),
                           min(frame['width'],x2), min(frame['height'],y2+top), 'automatic_unreviewed', 'local_yolo'))
            # Detection versions are append-only. No imported boxes or role observations are deleted.
            if settings['activate'] or frame['active_run_id'] is None:
                c.execute('UPDATE frames SET active_run_id=? WHERE id=?', (run, frame['id']))
                self.store.rebuild_search(c, frame['id'])
            c.execute("UPDATE jobs SET status='succeeded',result_run_id=?,finished_at=? WHERE id=?", (run, now(), job))
            c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',
                      (frame['id'], 'local_yolo_run', json.dumps({'run_id': run, 'job_id': job, 'settings': settings}), now()))


class AppServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, store):
        super().__init__(address, Handler)
        self.store = store
        self.token = secrets.token_urlsafe(32)
        self.worker = YoloWorker(store)
        self.data_dir = store.path.parent
        (self.data_dir / 'uploads').mkdir(exist_ok=True)
        (self.data_dir / 'thumbnails').mkdir(exist_ok=True)


class Handler(BaseHTTPRequestHandler):
    server_version = 'FrameIndex/1.0'

    def log_message(self, fmt, *args):
        if args and '/media/' in str(args[0]):
            return
        super().log_message(fmt, *args)

    def guard(self, mutate=False):
        host = self.headers.get('Host', '').split(':')[0].lower()
        if host not in ['127.0.0.1', 'localhost', '[::1]']:
            raise PermissionError('This app is available only through localhost.')
        if mutate and not secrets.compare_digest(self.headers.get('X-App-Token', ''), self.server.token):
            raise PermissionError('Reload the app before making changes.')

    def send(self, body, status=200, content_type='application/json; charset=utf-8', headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'private, max-age=120' if content_type.startswith('image/') else 'no-store')
        if content_type.startswith('text/html'):
            self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' data: blob:; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'")
        for k,v in (headers or {}).items():
            self.send_header(k,v)
        self.end_headers()
        self.wfile.write(body)

    def json_body(self):
        length = int(self.headers.get('Content-Length', 0))
        if length <= 0 or length > MAX_BODY:
            raise ValueError('The request is empty or exceeds the 30 MB limit.')
        if self.headers.get_content_type() != 'application/json':
            raise ValueError('Expected a JSON request.')
        try:
            value = json.loads(self.rfile.read(length))
        except (ValueError, UnicodeError):
            raise ValueError('Invalid JSON request.') from None
        if not isinstance(value, dict):
            raise ValueError('Expected an object in the request body.')
        return value

    def failure(self, error):
        if isinstance(error, KeyError):
            return self.send({'error': str(error).strip("'")}, 404)
        if isinstance(error, PermissionError):
            return self.send({'error': str(error)}, 403)
        if isinstance(error, (ValueError, OverflowError)):
            return self.send({'error': str(error)}, 400)
        traceback.print_exc()
        return self.send({'error': 'The request could not be completed. Check the app terminal for details.'}, 500)

    def do_GET(self):
        try:
            self.guard()
            parsed = urlsplit(self.path)
            path = parsed.path
            filters = {k:v[-1] for k,v in parse_qs(parsed.query, keep_blank_values=True).items()}
            store = self.server.store
            if path == '/simple/assembly-background.mp4':
                video = (APP_DIR / 'blender_nine_film_assembly_no_paths' / 'media' /
                         'Random_Assembly_One_Per_Second_30s.mp4')
                return self.stream_media(video, 'video/mp4')
            simple = re.fullmatch(r'/simple(?:/(index\.html|style\.css|explore\.js|landing-poster\.webp|assembly-(?:axon|plan)\.webp|posters/[a-z0-9-]+\.webp)?)?', path)
            if simple:
                name = simple[1] or 'index.html'
                asset = STATIC_DIR / 'simple' / name
                if not asset.is_file():
                    raise KeyError('Narrative Space asset not found.')
                return self.send(asset.read_bytes(), content_type=mimetypes.guess_type(name)[0] or 'application/octet-stream')
            if path == '/api/fight-review':
                return self.send(fight_review.listing(store, self.server.data_dir, filters))
            if path == '/film-project/fight-club/character-review':
                return self.send((STATIC_DIR/'fight-review.html').read_bytes(), content_type='text/html; charset=utf-8')
            if path == '/fight-review.js':
                return self.send((STATIC_DIR/'fight-review.js').read_bytes(), content_type='text/javascript; charset=utf-8')
            film = re.fullmatch(r'/film-project/([a-z0-9-]+)(?:/(data|screenplay\.pdf|original-audio\.wav))?', path)
            if film:
                folder = self.server.data_dir / 'film_projects' / film[1]
                info_path = folder / 'project.json'
                if not info_path.is_file():
                    raise KeyError('Film project not found.')
                if film[2] is None:
                    return self.send((STATIC_DIR/'film-project.html').read_bytes(), content_type='text/html; charset=utf-8')
                if film[2] == 'original-audio.wav':
                    return self.stream_media(folder/film[2], 'audio/wav')
                if film[2] == 'screenplay.pdf':
                    return self.send((folder/film[2]).read_bytes(), content_type='application/pdf')
                info = json.loads(info_path.read_text())
                study_path = STATIC_DIR/'narrative-space'/film[1]/'study.json'
                info['narrative_space'] = '/narrative-space/'+film[1] if study_path.is_file() else None
                index = folder/'screenplay-index.json'
                info['screenplay'] = json.loads(index.read_text()) if index.is_file() else None
                with store.connect() as c:
                    dataset=info['dataset_id']
                    info['detections_ready']=c.execute('SELECT COUNT(*) FROM visible_frames WHERE dataset_id=? AND active_run_id IS NOT NULL',(dataset,)).fetchone()[0]
                    for anchor in (info['screenplay'] or {}).get('anchors',[]):
                        frame=c.execute('SELECT id FROM visible_frames WHERE dataset_id=? AND time_seconds BETWEEN ? AND ? ORDER BY ABS(time_seconds-?) LIMIT 1',
                                        (dataset,anchor['time']-1.1,anchor['time']+1.1,anchor['time'])).fetchone()
                        anchor['frame_id']=frame[0] if frame else None
                return self.send(info)
            if path == '/film-project.js':
                return self.send((STATIC_DIR/'film-project.js').read_bytes(), content_type='text/javascript; charset=utf-8')
            event_script = re.fullmatch(r'/narrative-space/event-script/([a-z0-9-]+)/([A-Z]*[0-9]+)', path)
            if event_script:
                script_index = self.server.data_dir / 'event_screenplays' / (event_script[1] + '.json')
                if not script_index.is_file():
                    raise KeyError('This film has no screenplay index.')
                evidence = json.loads(script_index.read_text(encoding='utf-8'))
                event = evidence['events'].get(event_script[2])
                if event is None:
                    raise KeyError('This event has no screenplay entry.')
                return self.send({'source': evidence['source'], 'note': event['note'],
                                  'passages': [evidence['passages'][key] for key in event['passages']]})
            if path == '/narrative-space' or path == '/narrative-space/':
                return self.send((STATIC_DIR / 'narrative-space' / 'index.html').read_bytes(), content_type='text/html; charset=utf-8')
            film_study = re.fullmatch(r'/narrative-space/(blade-runner-2049|fight-club|pulp-fiction|chungking-express|birdman|lock-stock|grand-budapest-hotel|memento)(?:/((?:axon|plan|descent|window|coffee-shop|apartment|midnight-express|two-californias|street-return|party-wall|bridge|narrative-axis|levels|development|timelines)\.webp|study\.json|mesh\.bin)?)?', path)
            if film_study:
                asset = film_study[2] or 'index.html'
                file = STATIC_DIR / 'narrative-space' / film_study[1] / asset
                if not file.is_file():
                    raise KeyError('The film study asset is not ready.')
                content_type = mimetypes.guess_type(asset)[0] or 'application/octet-stream'
                return self.send(file.read_bytes(), content_type=content_type)
            assembly = re.fullmatch(
                r'/narrative-space/random-assembly(?:/(index\.html|app\.js|layout\.js|assembly\.css|modules\.json|modules\.bin)?)?',
                path)
            if assembly:
                name = assembly[1] or 'index.html'
                file = STATIC_DIR / 'narrative-space' / 'random-assembly' / name
                if not file.is_file():
                    raise KeyError('The random assembly asset is not ready.')
                return self.send(file.read_bytes(), content_type=mimetypes.guess_type(name)[0] or 'application/octet-stream')
            montage_asset = re.fullmatch(r'/narrative-space/(style\.css|viewer\.js|study\.json|mesh\.bin|(?:axon|plan|threshold|sound-facade|sound-concrete)\.webp)', path)
            if montage_asset:
                asset = montage_asset[1]
                file = STATIC_DIR / 'narrative-space' / asset
                if not file.is_file():
                    raise KeyError('The narrative space asset is not ready.')
                return self.send(file.read_bytes(), content_type=mimetypes.guess_type(asset)[0] or 'application/octet-stream')
            if path in ('/spatial-study', '/spatial-study.js', '/spatial-study.ply'):
                report = APP_DIR / 'data' / 'spatial_layout_trial' / 'mast3r_results' / {'/spatial-study':'web_report.html','/spatial-study.js':'spatial-study.js','/spatial-study.ply':'continuous_merged.ply'}[path]
                if not report.is_file():
                    raise KeyError('The spatial study report is not ready yet.')
                if path == '/spatial-study.ply':
                    return self.send(report.read_bytes(), content_type='application/octet-stream', headers={'Content-Disposition':'attachment; filename="Cabin_Continuous_MASt3R.ply"'})
                return self.send(report.read_bytes(), content_type='text/html; charset=utf-8' if path == '/spatial-study' else 'text/javascript; charset=utf-8')
            if path == '/api/bootstrap':
                return self.send({'token': self.server.token, 'stats': store.stats(), 'model': self.server.worker.availability(), 'name': 'Frame Index', 'workspace_id': WORKSPACE_ID})
            if path == '/api/stats':
                return self.send(store.stats())
            if path == '/api/frames':
                return self.send(store.search(filters))
            if path == '/api/transcription-status':
                return self.send(audio_alignment.status())
            if path == '/api/frame-sentences':
                return self.send(frame_sentences.listing(store,filters))
            if path == '/api/frame-sentences/summary':
                return self.send(frame_sentences.summary(store))
            frame_sentence=re.fullmatch(r'/api/frames/(\d+)/script-sentences',path)
            if frame_sentence:
                return self.send(frame_sentences.detail(store,int(frame_sentence[1])))
            if path == '/frame-sentences.js':
                return self.send((STATIC_DIR/'frame-sentences.js').read_bytes(),content_type='text/javascript; charset=utf-8')
            if path == '/narrative-space/film-audio.wav':
                file = audio_alignment.ROOT / 'film_16khz_mono.wav'
                return self.stream_media(file, 'audio/wav')
            if path == '/screenplay/audio-clip.wav':
                return self.send(audio_alignment.clip(filters.get('start'),filters.get('end')),content_type='audio/wav')
            if path in ('/screenplay/transcript.srt','/screenplay/transcript.txt'):
                suffix=path.rsplit('.',1)[1]
                file=audio_alignment.ROOT/'transcription_v1'/('film_transcript.'+suffix)
                if not file.is_file():raise KeyError('Audio transcript is not ready.')
                return self.send(file.read_bytes(),content_type='text/plain; charset=utf-8',
                    headers={'Content-Disposition':f'attachment; filename="The_Hateful_Eight_Audio.{suffix}"'})
            if path == '/audio-evidence.js':
                return self.send((STATIC_DIR/'audio-evidence.js').read_bytes(),content_type='text/javascript; charset=utf-8')
            frame_script=re.fullmatch(r'/api/frames/(\d+)/script-scenes',path)
            if frame_script:
                return self.send(scene_alignment.for_frame(store,int(frame_script[1])))
            if path == '/api/script-scenes':
                return self.send(scene_alignment.attach(store,screenplay.listing(filters)))
            if re.fullmatch(r'/api/script-scenes/\d+', path):
                return self.send(scene_alignment.attach(store,screenplay.detail(int(path.rsplit('/',1)[1]))))
            script_page = re.fullmatch(r'/screenplay/page/(\d+)\.jpg', path)
            if script_page:
                page = int(script_page[1])
                file = screenplay.ROOT / 'ocr' / f'page_{page:03d}.jpg'
                if not file.is_file():
                    raise KeyError('Script page not found.')
                return self.send(file.read_bytes(), content_type='image/jpeg')
            if path == '/screenplay/source.pdf':
                return self.send(screenplay.source_file().read_bytes(), content_type='application/pdf')
            if path == '/scene-correspondence.js':
                return self.send((STATIC_DIR / 'scene-correspondence.js').read_bytes(), content_type='text/javascript; charset=utf-8')
            if path == '/script-scenes.js':
                return self.send((STATIC_DIR / 'script-scenes.js').read_bytes(), content_type='text/javascript; charset=utf-8')
            if path == '/api/line-data':
                return self.send(store.line_data(filters))
            if path == '/api/identity-groups':
                return self.send(groups.listing(store, filters.get('page',1)))
            if path == '/api/shot-review':
                return self.send(shot_review.listing(store,filters))
            if path == '/api/track-groups':
                result=track_groups.listing(store,filters);result['automatic']=auto_tracks.status(store)
                if track_groups.running(store):result['build']={**(result.get('build') or {}),'status':'building'}
                return self.send(result)
            if path == '/api/track-groups/state':
                with store.connect() as c:
                    build=track_groups.state(c,'build')
                    if track_groups.running(store):build={**(build or {}),'status':'building'}
                    return self.send({'build':build})
            match_media=re.fullmatch(r'/track-match-media/([0-9a-f]{32})/(refs|faces)/(\d+)\.jpg',path)
            if match_media:
                file=track_groups.RUNS/match_media[1]/match_media[2]/(match_media[3]+'.jpg')
                if not file.is_file():raise KeyError('Match face preview not found.')
                return self.send(file.read_bytes(),content_type='image/jpeg')
            if path == '/api/shot-review-progress':
                return self.send(shot_review.progress())
            if re.fullmatch(r'/api/shot-review/\d+',path):
                return self.send(shot_review.detail(store,int(path.rsplit('/',1)[1])))
            if path == '/shot-media/preview.mp4':
                return self.shot_video()
            segment_media=re.fullmatch(r'/shot-media/segments/(\d{6}_\d{6})/(preview\.mp4|crops/s\d+_t\d+_\d+\.jpg)',path)
            if segment_media:
                file=shot_review.FULL_ROOT/'segments'/segment_media[1]/segment_media[2]
                if not file.is_file():raise KeyError('Segment preview not found.')
                if segment_media[2]=='preview.mp4':return self.shot_video(file)
                return self.send(file.read_bytes(),content_type='image/jpeg')
            crop = re.fullmatch(r'/shot-media/crops/(s\d+_t\d+_\d+\.jpg)',path)
            if crop:
                file=shot_review.ROOT/'crops'/crop[1]
                if not file.is_file():raise KeyError('Track preview not found.')
                return self.send(file.read_bytes(),content_type='image/jpeg')
            crop = re.fullmatch(r'/group-crops/(\d+)\.jpg',path)
            if crop:
                file = APP_DIR / 'data' / 'group_crops' / (crop[1]+'.jpg')
                if not file.is_file():
                    raise KeyError('Crop not found.')
                return self.send(file.read_bytes(),content_type='image/jpeg')
            if re.fullmatch(r'/api/frames/\d+', path):
                return self.send(store.detail(int(path.rsplit('/',1)[1]), filters.get('run')))
            if path == '/api/jobs':
                with store.connect() as c:
                    rows = [dict(r) for r in c.execute('''SELECT j.*,f.title,f.filename,
                       (SELECT COUNT(*) FROM detections d WHERE d.run_id=j.result_run_id) detection_count
                       FROM jobs j LEFT JOIN frames f ON f.id=j.frame_id ORDER BY j.id DESC LIMIT 30''')]
                return self.send({'items': rows})
            if re.fullmatch(r'/api/jobs/\d+', path):
                with store.connect() as c:
                    r = c.execute('''SELECT j.*,(SELECT COUNT(*) FROM detections d WHERE d.run_id=j.result_run_id) detection_count
                                     FROM jobs j WHERE j.id=?''', (int(path.rsplit('/',1)[1]),)).fetchone()
                    if not r:
                        raise KeyError('Job not found.')
                    return self.send(dict(r))
            if path == '/api/export.csv':
                results = store.search(filters, all_rows=True)['items']
                output = io.StringIO(newline='')
                fields = ['id','title','filename','time_label','time_seconds','observed_roles','proposed_roles','box_count','reviewed','max_confidence','model','note']
                writer = csv.DictWriter(output, fieldnames=fields, extrasaction='ignore'); writer.writeheader()
                for r in results:
                    r['observed_roles'] = ';'.join(r['observed_roles'])
                    r['proposed_roles'] = ';'.join(r['proposed_roles'])
                    # Do not allow editable text to become a spreadsheet formula on export.
                    for key in ['title','filename','note']:
                        if str(r.get(key, '')).startswith(('=', '+', '-', '@')):
                            r[key] = "'" + r[key]
                    writer.writerow(r)
                return self.send(('\ufeff'+output.getvalue()).encode('utf-8'), content_type='text/csv; charset=utf-8', headers={'Content-Disposition': 'attachment; filename="frame-index-results.csv"'})
            media = re.fullmatch(r'/media/(\d+)/(thumb|tile|picture|source)', path)
            if media:
                return self.media(int(media[1]), media[2])
            filename = {'/cabin-anchors':'cabin-anchors.html', '/cabin-anchors.js':'cabin-anchors.js', '/':'index.html', '/app.js':'app.js', '/track-groups.js':'track-groups.js', '/shot-review.js':'shot-review.js', '/identity-groups.js':'identity-groups.js', '/line-field.js':'line-field.js', '/frame-thumbnails.js':'frame-thumbnails.js', '/story-sculpture.js':'story-sculpture.js', '/style.css':'style.css', '/favicon.svg':'favicon.svg'}.get(path)
            if filename:
                file = STATIC_DIR / filename
                if not file.exists():
                    raise KeyError('Asset not found.')
                return self.send(file.read_bytes(), content_type=mimetypes.guess_type(filename)[0] or 'application/octet-stream')
            raise KeyError('Page not found.')
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as error:
            self.failure(error)

    def shot_video(self,file=None):
        return self.stream_media(file or shot_review.ROOT/'preview.mp4','video/mp4')

    def stream_media(self,file,content_type):
        if not file.is_file():raise KeyError('The media file is not ready.')
        size=file.stat().st_size;start=0;end=size-1;status=200
        requested=self.headers.get('Range')
        if requested:
            m=re.fullmatch(r'bytes=(\d*)-(\d*)',requested)
            if not m or not any(m.groups()):
                return self.send(b'',416,content_type,{'Content-Range':f'bytes */{size}'})
            if m[1]:start=int(m[1]);end=min(int(m[2]),size-1) if m[2] else size-1
            else:start=max(0,size-int(m[2]))
            if start>end or start>=size:
                return self.send(b'',416,content_type,{'Content-Range':f'bytes */{size}'})
            status=206
        self.send_response(status)
        for key,value in {'Content-Type':content_type,'Content-Length':str(end-start+1),'Accept-Ranges':'bytes','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}.items():self.send_header(key,value)
        if status==206:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
        self.end_headers()
        with file.open('rb') as f:
            f.seek(start);remaining=end-start+1
            while remaining:
                chunk=f.read(min(262144,remaining))
                if not chunk:break
                self.wfile.write(chunk);remaining-=len(chunk)

    def media(self, frame_id, variant):
        with self.server.store.connect() as c:
            f = c.execute('SELECT * FROM frames WHERE id=?', (frame_id,)).fetchone()
        if not f:
            raise KeyError('Frame not found.')
        path = Path(f['image_path'])
        if not path.is_file():
            raise KeyError('The source image is no longer at its recorded location.')
        if variant == 'source':
            return self.send(path.read_bytes(), content_type=mimetypes.guess_type(path.name)[0] or 'image/jpeg')
        cache = self.server.data_dir / 'thumbnails' / f'{frame_id}_{variant}.jpg'
        if not cache.exists():
            import cv2
            tile_source=self.server.data_dir / 'thumbnails' / f'{frame_id}_thumb.jpg'
            from_thumb=variant=='tile' and tile_source.exists()
            image = cv2.imread(str(tile_source if from_thumb else path))
            if image is None:
                raise ValueError('This image could not be decoded.')
            if not from_thumb:image = image[f['active_top']:f['active_bottom']]
            width = 96 if variant=='tile' else 640 if variant == 'thumb' else 1600
            if image.shape[1] > width:
                image = cv2.resize(image, (width, round(image.shape[0]*width/image.shape[1])), interpolation=cv2.INTER_AREA)
            ok, data = cv2.imencode('.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, 88 if variant == 'thumb' else 94])
            if not ok:
                raise ValueError('Could not generate the image preview.')
            temp = cache.with_name(cache.name + '.' + uuid.uuid4().hex)
            temp.write_bytes(data.tobytes()); temp.replace(cache)
        return self.send(cache.read_bytes(), content_type='image/jpeg')

    def do_POST(self):
        try:
            self.guard(mutate=True)
            path = urlsplit(self.path).path
            data = self.json_body()
            store = self.server.store
            if path == '/api/fight-review/update':
                return self.send(fight_review.update(store,data))
            if path == '/api/fight-review/undo':
                return self.send(fight_review.undo(store,data))
            script_link=re.fullmatch(r'/api/script-scenes/(\d+)/links',path)
            if script_link:
                return self.send(scene_alignment.edit(store,int(script_link[1]),data))
            if path == '/api/track-groups/auto/run':
                auto_tracks.set_enabled(store,True)
                return self.send(track_groups.start(store),202)
            if path == '/api/track-groups/auto/pause':
                auto_tracks.set_enabled(store,False)
                return self.send({'ok':True})
            if path == '/api/track-groups/auto/undo':
                return self.send(auto_tracks.undo(store,data.get('run_id',0)))
            if path == '/api/track-groups/rebuild':
                return self.send(track_groups.start(store),202)
            if path == '/api/track-groups/confirm':
                return self.send(track_groups.confirm(store,data))
            if path == '/api/track-groups/undo':
                return self.send(track_groups.undo(store,data))
            if path in ('/api/shot-review/assign','/api/shot-review/reject'):
                return self.send(shot_review.review(store,data,reject=path.endswith('/reject')))
            if path == '/api/shot-review/split':
                return self.send(shot_review.split(store,data))
            if path == '/api/shot-review/undo':
                return self.send(shot_review.undo(store,data))
            if path == '/api/identity-groups/assign':
                return self.send(groups.assign(store,data))
            if path == '/api/identity-groups/reject':
                return self.send(groups.reject(store,data))
            if path == '/api/identity-groups/undo':
                return self.send(groups.undo(store,data.get('batch_id',0)))
            if re.fullmatch(r'/api/detections/\d+', path):
                frame = store.patch_detection(int(path.rsplit('/',1)[1]), data)
                return self.send({'ok': True, 'frame_id': frame})
            if re.fullmatch(r'/api/locations/\d+', path):
                from locations import assign_manual,assign_character_places
                frame_id=int(path.rsplit('/',1)[1])
                with store.connect() as c:
                    if not c.execute('SELECT id FROM frames WHERE id=?',(frame_id,)).fetchone():
                        raise KeyError('Frame not found.')
                    assign_manual(c,frame_id,data.get('locations',data.get('location')))
                    if 'character_locations' in data:assign_character_places(c,frame_id,data['character_locations'])
                return self.send({'ok':True})
            if re.fullmatch(r'/api/frames/\d+', path):
                frame_id = int(path.rsplit('/',1)[1]); store.patch_frame(frame_id, data)
                return self.send({'ok': True})
            if path == '/api/jobs':
                frame_id = int(data.get('frame_id', 0))
                job = self.server.worker.submit(frame_id, data.get('settings', {}))
                return self.send({'job_id': job, 'frame_id': frame_id}, 202)
            if path == '/api/shutdown':
                with store.connect() as c:
                    running = c.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0]
                if running:
                    raise ValueError('Wait for queued detection jobs to finish before stopping the server.')
                self.send({'ok': True, 'message': 'The local server is stopping. Your database is saved.'})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            if path == '/api/uploads':
                filename = Path(str(data.get('filename', 'image.jpg'))).name
                ext = Path(filename).suffix.lower()
                if ext not in ['.jpg','.jpeg','.png','.webp','.bmp']:
                    raise ValueError('Choose a JPEG, PNG, WebP or BMP image.')
                try:
                    binary = base64.b64decode(data.get('image', ''), validate=True)
                except Exception:
                    raise ValueError('The image upload is not valid base64.') from None
                if not binary or len(binary) > 20*1024*1024:
                    raise ValueError('Choose an image smaller than 20 MB.')
                import cv2
                import numpy as np
                image = cv2.imdecode(np.frombuffer(binary, np.uint8), cv2.IMREAD_COLOR)
                if image is None or image.shape[0]*image.shape[1] > 50_000_000:
                    raise ValueError('The image could not be decoded or exceeds 50 megapixels.')
                file = self.server.data_dir / 'uploads' / (uuid.uuid4().hex+'.jpg')
                if not cv2.imwrite(str(file), image):
                    raise ValueError('Could not save the uploaded image.')
                frame_id = store.add_upload(filename, file, image.shape[1], image.shape[0])
                if data.get('run_yolo', True):
                    job = self.server.worker.submit(frame_id, data.get('settings', {}))
                    return self.send({'frame_id': frame_id, 'job_id': job}, 202)
                return self.send({'frame_id': frame_id}, 201)
            raise KeyError('Action not found.')
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as error:
            self.failure(error)


def create_server(port=8765, db_path=DEFAULT_DB, seed=True):
    store = Store(db_path); store.initialise()
    groups.initialise(store)
    fight_review.initialise(store)
    shot_review.initialise(store)
    track_groups.initialise(store,recover=True)
    auto_tracks.initialise(store)
    if seed:
        store.import_project()
    return AppServer(('127.0.0.1', port), store)


def main():
    parser = argparse.ArgumentParser(description='Local YOLO Frame Index')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--db', type=Path, default=DEFAULT_DB)
    parser.add_argument('--no-seed', action='store_true')
    args = parser.parse_args()
    server = create_server(args.port, args.db, not args.no_seed)
    print(f'Frame Index is ready: http://127.0.0.1:{server.server_address[1]}', flush=True)
    print(f'Database: {args.db}', flush=True)
    print('Keep this terminal open. Press Control+C to stop.', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
