"""SQLite storage, project import and parameterised frame searches."""
from __future__ import annotations

import csv
import json
import math
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
PROJECT_DIR = APP_DIR.parent / '\u516b\u6076\u4eba_525\u5e27\u89d2\u8272\u5019\u9009_20261102_201937'
FRAME_DIR = APP_DIR.parent / '\u516b\u6076\u4eba_frames_20261102_195242_995943' / 'frames'
DEFAULT_DB = APP_DIR / 'data' / 'frame_index.sqlite3'
ROLES = {
    'A': {'name': 'Military coat', 'description': 'Dark brimmed hat and military coat or cape', 'color': '#14aef5'},
    'B': {'name': 'Grey fur hat', 'description': 'Grey fur hat, beard and heavy fur coat', 'color': '#f1a13e'},
    'C': {'name': 'Dark fur hat', 'description': 'Dark-fur-hat character in a dark coat', 'color': '#c77bea'},
    'D': {'name': 'Driver', 'description': 'Driver with a brimmed hat, scarf and green coat', 'color': '#69bc96'},
    'E': {'name': 'Chris', 'description': 'User-named character; reference at 24:00, dark brimmed hat and snow-covered coat', 'color': '#d4ae3b'},
    'F': {'name': 'Oswaldo', 'description': 'User-named character; reference at 40:00, black tall hat and light long coat', 'color': '#f07887'},
    'G': {'name': 'Bob', 'description': 'User-named character; reference at 45:00, wide-brimmed hat, beard and thick fur coat', 'color': '#68c2c7'},
    'H': {'name': 'Old man', 'description': 'Provisional label: Old man; white-haired man with a white beard seated by the fireplace at 61:00', 'color': '#9b96e6'},
    'I': {'name': 'Supporting cast', 'description': 'User-grouped supporting characters; shared category, not a single person identity', 'color': '#e78eb5'},
    'K': {'name': 'Jody', 'description': 'User-named character; short dark-haired man in a black coat, left side of reference at 126:00', 'color': '#69a4e8'},
    'O': {'name': 'Joe', 'description': 'User-named character; black brimmed hat and patterned coat in the close-up at 49:44', 'color': '#db6262'},
    'FCJ': {'name': 'Jack', 'description': 'The Narrator', 'color': '#36bde2', 'project': 'fight-club'},
    'FCT': {'name': 'Tyler', 'description': 'Tyler Durden', 'color': '#ef8c63', 'project': 'fight-club'},
    'CE223': {'name': 'Cop 223', 'description': 'He Qiwu, police officer 223', 'color': '#36bde2', 'project': 'chungking-express'},
    'CE663': {'name': 'Cop 663', 'description': 'Police officer 663', 'color': '#ef9b59', 'project': 'chungking-express'},
    'CEW': {'name': 'Woman in the Blonde Wig', 'description': 'Woman in the blonde wig', 'color': '#c77bea', 'project': 'chungking-express'},
    'CEF': {'name': 'Faye', 'description': 'Faye, snack bar worker', 'color': '#62c99d', 'project': 'chungking-express'},
    'U': {'name': 'Unassigned', 'description': 'Uncertain identity or possible false detection', 'color': '#a6adb7'},
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def number(value):
    if value in ('', None):
        return None
    result = float(value)
    if not math.isfinite(result):
        raise ValueError('A numeric value must be finite.')
    return result


def timestamp(value):
    if value in ('', None):
        return None
    value = str(value).strip()
    try:
        if ':' in value:
            parts = value.split(':')
            if len(parts) != 2 or not parts[0].isdigit():
                raise ValueError()
            seconds = float(parts[1])
            if not 0 <= seconds < 60:
                raise ValueError()
            result = int(parts[0]) * 60 + seconds
        else:
            result = float(value)
        if not math.isfinite(result) or result < 0:
            raise ValueError()
        return result
    except (ValueError, OverflowError):
        raise ValueError('Enter a valid time such as 07:30, or a number of seconds.') from None


def time_label(seconds):
    if seconds is None:
        return 'Still image'
    seconds = int(seconds)
    return f'{seconds // 60:02d}:{seconds % 60:02d}'


def read_csv(path):
    with Path(path).open(encoding='utf-8-sig') as handle:
        return list(csv.DictReader(handle))


class Store:
    def __init__(self, path=DEFAULT_DB):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=20)
        from place_categories import category_for_name
        conn.create_function('place_category', 1, category_for_name, deterministic=True)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys=ON')
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialise(self):
        with self.connect() as c:
            c.execute('PRAGMA journal_mode=WAL')
            c.executescript('''
            CREATE TABLE IF NOT EXISTS datasets (
                id INTEGER PRIMARY KEY, import_key TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS frames (
                id INTEGER PRIMARY KEY, dataset_id INTEGER NOT NULL REFERENCES datasets(id),
                filename TEXT NOT NULL, title TEXT NOT NULL, time_seconds REAL,
                image_path TEXT NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL,
                active_top INTEGER NOT NULL DEFAULT 0, active_bottom INTEGER NOT NULL,
                active_run_id INTEGER, observed_uncertain INTEGER NOT NULL DEFAULT 0,
                note TEXT NOT NULL DEFAULT '', search_text TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL, UNIQUE(dataset_id, filename)
            );
            CREATE TABLE IF NOT EXISTS film_frame_scope (
                dataset_id INTEGER PRIMARY KEY REFERENCES datasets(id),
                start_at REAL NOT NULL DEFAULT 0,
                stop_before REAL,
                CHECK(start_at >= 0 AND (stop_before IS NULL OR stop_before > start_at))
            );
            CREATE VIEW IF NOT EXISTS visible_frames AS
                SELECT f.* FROM frames f LEFT JOIN film_frame_scope cut ON f.dataset_id=cut.dataset_id
                WHERE cut.dataset_id IS NULL OR
                    (f.time_seconds >= cut.start_at AND (cut.stop_before IS NULL OR f.time_seconds < cut.stop_before));
            CREATE TABLE IF NOT EXISTS frame_roles (
                frame_id INTEGER NOT NULL REFERENCES frames(id), role TEXT NOT NULL,
                source TEXT NOT NULL, PRIMARY KEY(frame_id, role)
            );
            CREATE TABLE IF NOT EXISTS detection_runs (
                id INTEGER PRIMARY KEY, frame_id INTEGER NOT NULL REFERENCES frames(id),
                model TEXT NOT NULL, kind TEXT NOT NULL, reviewed INTEGER NOT NULL DEFAULT 0,
                settings TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS detections (
                id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES detection_runs(id),
                class_name TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'U', confidence REAL,
                x1 REAL NOT NULL, y1 REAL NOT NULL, x2 REAL NOT NULL, y2 REAL NOT NULL,
                status TEXT NOT NULL, method TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
                rejected INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY, frame_id INTEGER REFERENCES frames(id), status TEXT NOT NULL,
                model TEXT NOT NULL, settings TEXT NOT NULL, result_run_id INTEGER,
                error TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT
            );
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY, frame_id INTEGER NOT NULL, action TEXT NOT NULL,
                payload TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS frames_dataset_time ON frames(dataset_id, time_seconds);
            CREATE INDEX IF NOT EXISTS detections_run_class ON detections(run_id, class_name, confidence);
            CREATE INDEX IF NOT EXISTS frame_roles_role ON frame_roles(role, frame_id);
            CREATE INDEX IF NOT EXISTS runs_frame ON detection_runs(frame_id);
            CREATE VIRTUAL TABLE IF NOT EXISTS frame_search USING fts5(text, tokenize='unicode61');
            CREATE TABLE IF NOT EXISTS character_names (
                role TEXT PRIMARY KEY, name TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            ''')

        from locations import initialise
        initialise(self)
        from narrative import initialise as initialise_narrative
        initialise_narrative(self)
        from frame_nodes import initialise as initialise_frame_nodes
        initialise_frame_nodes(self)

    def role_definitions(self, c):
        names = dict(c.execute('SELECT role,name FROM character_names'))
        return {role: {**definition, 'name': names.get(role, definition['name'])}
                for role, definition in ROLES.items()}

    def rename_role(self, role, name):
        if role not in ROLES or role == 'U':
            raise ValueError('Choose a named character role.')
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise ValueError('A character name must contain 1 to 80 characters.')
        with self.connect() as c:
            c.execute('INSERT INTO character_names(role,name,updated_at) VALUES (?,?,?) '
                      'ON CONFLICT(role) DO UPDATE SET name=excluded.name,updated_at=excluded.updated_at',
                      (role,name.strip(),now()))
            frames = c.execute('''SELECT f.id FROM frames f WHERE
                EXISTS(SELECT 1 FROM frame_roles fr WHERE fr.frame_id=f.id AND fr.role=?) OR
                EXISTS(SELECT 1 FROM detections d WHERE d.run_id=f.active_run_id AND d.role=? AND d.rejected=0)''',
                (role,role)).fetchall()
            for frame in frames:
                self.rebuild_search(c, frame['id'])

    def rebuild_search(self, c, frame_id):
        # Proposed identities remain distinct from visual observations and human edits.
        # Rebuild them from the active boxes so exclusions and version switches cannot leave stale roles.
        c.execute("DELETE FROM frame_roles WHERE frame_id=? AND source='automatic_box_proposal'", (frame_id,))
        c.execute('''INSERT OR IGNORE INTO frame_roles(frame_id,role,source)
            SELECT f.id,d.role,'automatic_box_proposal' FROM frames f
            JOIN detections d ON d.run_id=f.active_run_id WHERE f.id=?
            AND d.role!='U' AND d.rejected=0 AND d.status='automatic_role_match' ''', (frame_id,))
        f = c.execute('SELECT f.*, d.title dataset_title FROM frames f JOIN datasets d ON d.id=f.dataset_id WHERE f.id=?', (frame_id,)).fetchone()
        roles = [r[0] for r in c.execute('SELECT role FROM frame_roles WHERE frame_id=?', (frame_id,))]
        objects = c.execute('SELECT class_name, role, note FROM detections WHERE run_id=? AND rejected=0', (f['active_run_id'],)).fetchall()
        definitions = self.role_definitions(c)
        roles = set(roles) | {o['role'] for o in objects if o['role'] != 'U'}
        role_words = ' '.join(f'{r} {definitions[r]["name"]} {definitions[r]["description"]}' for r in roles if r in definitions)
        object_words = ' '.join(f'{o["class_name"]} {o["role"]} {o["note"]}' for o in objects)
        content = ' '.join([f['filename'], f['title'], f['dataset_title'], time_label(f['time_seconds']), f['note'], role_words, object_words])
        c.execute('UPDATE frames SET search_text=? WHERE id=?', (content, frame_id))
        c.execute('DELETE FROM frame_search WHERE rowid=?', (frame_id,))
        c.execute('INSERT INTO frame_search(rowid,text) VALUES (?,?)', (frame_id, content))

    def import_project(self, source=PROJECT_DIR, frame_dir=FRAME_DIR):
        source, frame_dir = Path(source), Path(frame_dir)
        key = 'hateful-eight-study-0430-2200-v1'
        with self.connect() as c:
            if c.execute('SELECT id FROM datasets WHERE import_key=?', (key,)).fetchone():
                return False
            if not (source / 'boxes.csv').exists():
                return False
            frames = read_csv(source / 'frame_role_matrix.csv')
            presence = {r['filename']: r for r in read_csv(source / 'frame_presence_visual_review.csv')}
            boxes = {}
            for row in read_csv(source / 'boxes.csv'):
                boxes.setdefault(row['filename'], []).append(row)
            dataset_id = c.execute('INSERT INTO datasets(import_key,title,description,created_at) VALUES (?,?,?,?)',
                                   (key, 'The Hateful Eight', '04:30–22:00 · sampled every 2 seconds · visual research', now())).lastrowid
            for row in frames:
                path = frame_dir / row['filename']
                if not path.is_file():
                    raise FileNotFoundError(f'Source frame is missing: {path.name}')
                observed = presence[row['filename']]
                fid = c.execute('''INSERT INTO frames(dataset_id,filename,title,time_seconds,image_path,width,height,
                                  active_top,active_bottom,observed_uncertain,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)''',
                                (dataset_id, row['filename'], 'The Hateful Eight', float(row['time_seconds']), str(path),
                                 1920, 1080, 190, 889, int(observed['additional_identity_uncertain']), now())).lastrowid
                for role in observed['observed_roles_lower_bound'].split(';'):
                    if role in ROLES and role != 'U':
                        c.execute('INSERT INTO frame_roles VALUES (?,?,?)', (fid, role, 'visual_frame_reading'))
                reviewed = int(observed['box_roles_fully_reviewed'])
                run = c.execute('INSERT INTO detection_runs(frame_id,model,kind,reviewed,settings,created_at) VALUES (?,?,?,?,?,?)',
                                (fid, 'YOLO26n + reviewed study annotations', 'study_import', reviewed,
                                 json.dumps({'source': str(source), 'includes_manual_boxes': True}), now())).lastrowid
                for b in boxes.get(row['filename'], []):
                    c.execute('''INSERT INTO detections(run_id,class_name,role,confidence,x1,y1,x2,y2,status,method,note)
                                 VALUES (?,?,?,?,?,?,?,?,?,?,?)''',
                              (run, 'person', b['role_id'], number(b['yolo_confidence']), *[float(b[k]) for k in ['x1','y1','x2','y2']],
                               b['status'], b['role_assignment_method'], b['note']))
                c.execute('UPDATE frames SET active_run_id=? WHERE id=?', (run, fid))
                self.rebuild_search(c, fid)
        return True

    def _where(self, filters):
        clauses, args = ['f.id IN (SELECT id FROM visible_frames)'], []
        from place_categories import CHINESE, NAMES
        location = filters.get('location', '')
        if location:
            from locations import PLACES
            if location in PLACES:
                clauses.append("(EXISTS(SELECT 1 FROM frame_location_tags ft WHERE ft.frame_id=f.id AND ft.location=?) OR (NOT EXISTS(SELECT 1 FROM frame_location_tags ft WHERE ft.frame_id=f.id) AND COALESCE((SELECT location FROM frame_locations fl WHERE fl.frame_id=f.id),'unknown')=?))")
                args.extend([location,location])
            elif location.startswith('place-') and location[6:] in NAMES:
                clauses.append('f.id IN (SELECT frame_id FROM categorized_screenplay_places WHERE category=?)')
                args.append(location[6:])
            else:
                with self.connect() as c:
                    place=c.execute('''SELECT p.name FROM screenplay_places p WHERE p.location=
                        COALESCE((SELECT location FROM screenplay_place_aliases WHERE alias=?),?)''',
                        (location,location)).fetchone()
                    if not place:
                        raise ValueError('Unknown location filter.')
                clauses.append('''f.id IN (SELECT t.frame_id FROM frame_location_tags t
                    JOIN screenplay_places p ON p.location=t.location WHERE p.name=?)''')
                args.append(place['name'])
        dataset = filters.get('dataset', '')
        if dataset:
            clauses.append('f.dataset_id=?'); args.append(int(dataset))
        role_list = [x for x in filters.get('roles', '').split(',') if x]
        query = filters.get('q', '').strip()
        if len(query) > 160:
            raise ValueError('Search text must be 160 characters or fewer.')
        if query.upper() in ROLES and query.upper() != 'U':
            role_list.append(query.upper()); query = ''
        role_clauses = []
        for role in dict.fromkeys(role_list):
            if role not in ROLES:
                raise ValueError('Unknown character filter.')
            if role == 'U':
                role_clauses.append("EXISTS(SELECT 1 FROM detections du WHERE du.run_id=f.active_run_id AND du.role='U' AND du.rejected=0)")
            else:
                role_clauses.append('EXISTS(SELECT 1 FROM frame_roles fr WHERE fr.frame_id=f.id AND fr.role=?)')
                args.append(role)
        if filters.get('match_roles') == 'any' and role_clauses:
            clauses.append('(' + ' OR '.join(role_clauses) + ')')
        else:
            clauses.extend(role_clauses)
        # FTS handles indexed token search; LIKE also supports substrings in filenames and notes.
        batch_query=bool(re.fullmatch(r'Reviewed round [0-9]+',query,re.IGNORECASE))
        category = CHINESE.get(query) or next(
            (key for key, name in NAMES.items() if name.casefold() == query.casefold()), None)
        for term in ([query] if batch_query or category else query.split()):
            term = {'\u4eba\u7269': 'person', '\u4eba': 'person', '\u9a6c': 'horse'}.get(term, term)
            literal = '%' + term.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
            fts = '"' + term.replace('"', '""') + '"' + ('' if batch_query else '*')
            if batch_query:
                clauses.append('f.id IN (SELECT rowid FROM frame_search WHERE frame_search MATCH ?)');args.append(fts)
            else:
                match = """f.id IN (SELECT rowid FROM frame_search WHERE frame_search MATCH ?)
                    OR f.search_text LIKE ? ESCAPE '\\'
                    OR f.id IN (SELECT t.frame_id FROM frame_location_tags t
                    JOIN screenplay_places p ON p.location=t.location WHERE p.name LIKE ? ESCAPE '\\')"""
                args.extend([fts, literal, literal])
                if category:
                    match += " OR f.id IN (SELECT frame_id FROM categorized_screenplay_places WHERE category=?)"
                    args.append(category)
                clauses.append('(' + match + ')')
        status = filters.get('status', '')
        if status not in ['', 'reviewed', 'pending']:
            raise ValueError('Unknown review status.')
        if status:
            clauses.append('COALESCE(r.reviewed,0)=?'); args.append(int(status == 'reviewed'))
        for key, op in [('start', '>='), ('end', '<=')]:
            value = timestamp(filters.get(key))
            if value is not None:
                clauses.append('f.time_seconds ' + op + ' ?'); args.append(value)
        start, end = timestamp(filters.get('start')), timestamp(filters.get('end'))
        if start is not None and end is not None and start > end:
            raise ValueError('The start time must not be later than the end time.')
        confidence = number(filters.get('confidence', 0)) or 0
        if not 0 <= confidence <= 1:
            raise ValueError('Confidence must be between 0 and 1.')
        category = filters.get('category', '')
        if category or confidence:
            cond = ['dc.run_id=f.active_run_id', 'dc.rejected=0']
            if category:
                cond.append('dc.class_name=?'); args.append(category)
            if confidence:
                cond.append('dc.confidence>=?'); args.append(confidence)
            clauses.append('EXISTS(SELECT 1 FROM detections dc WHERE ' + ' AND '.join(cond) + ')')
        shot_scale = number(filters.get('shot_scale', 0)) or 0
        if not 0 <= shot_scale <= 100:
            raise ValueError('Shot scale must be between 0 and 100.')
        if shot_scale:
            # Clip to the active picture so letterboxing and out-of-frame boxes do not inflate size.
            clauses.append('''EXISTS(SELECT 1 FROM detections ds
                WHERE ds.run_id=f.active_run_id AND ds.rejected=0 AND ds.class_name='person'
                AND MAX(0,MIN(ds.x2,f.width)-MAX(ds.x1,0))
                    * MAX(0,MIN(ds.y2,f.active_bottom)-MAX(ds.y1,f.active_top))
                    / NULLIF(1.0*f.width*(f.active_bottom-f.active_top),0) >= ?)''')
            args.append(shot_scale / 200)
        return ' AND '.join(clauses), args

    def search(self, filters, all_rows=False):
        where, args = self._where(filters)
        ordering = {
            'time_asc': 'f.time_seconds IS NULL, f.time_seconds ASC, f.id ASC',
            'time_desc': 'f.time_seconds IS NULL, f.time_seconds DESC, f.id DESC',
            'confidence': 'max_confidence DESC, f.id ASC',
            'newest': 'f.id DESC',
        }.get(filters.get('sort', 'time_asc'))
        if ordering is None:
            raise ValueError('Unknown sort order.')
        page = max(1, int(filters.get('page', 1)))
        limit = min(60, max(1, int(filters.get('limit', 24))))
        with self.connect() as c:
            total = c.execute('SELECT COUNT(*) FROM frames f LEFT JOIN detection_runs r ON r.id=f.active_run_id WHERE ' + where, args).fetchone()[0]
            sql = '''SELECT f.id,f.dataset_id,f.filename,f.title,f.time_seconds,f.width,f.height,f.active_top,f.active_bottom,
                     f.active_run_id,f.note,f.observed_uncertain,COALESCE(r.reviewed,0) reviewed,r.model,
                     (SELECT COUNT(*) FROM detections dd WHERE dd.run_id=f.active_run_id AND dd.rejected=0) box_count,
                     (SELECT MAX(dd.confidence) FROM detections dd WHERE dd.run_id=f.active_run_id AND dd.rejected=0) max_confidence,
                     (SELECT group_concat(role,',') FROM frame_roles fr WHERE fr.frame_id=f.id AND fr.source!='automatic_box_proposal') observed_roles
                     FROM frames f LEFT JOIN detection_runs r ON r.id=f.active_run_id WHERE ''' + where + ' ORDER BY ' + ordering
            if not all_rows:
                sql += ' LIMIT ? OFFSET ?'; args = args + [limit, (page-1)*limit]
            results = [dict(r) for r in c.execute(sql, args)]
            for f in results:
                place=c.execute('SELECT * FROM frame_locations WHERE frame_id=?',(f['id'],)).fetchone()
                f['location']=dict(place) if place else {'location':'unknown','source':'unclassified'}
                from locations import frame_places
                f['locations']=frame_places(c,f['id'])
                f['time_label'] = time_label(f['time_seconds'])
                f['observed_roles'] = sorted((f['observed_roles'] or '').split(',')) if f['observed_roles'] else []
                f['boxes'] = [dict(b) for b in c.execute('SELECT id,class_name,role,confidence,x1,y1,x2,y2,status FROM detections WHERE run_id=? AND rejected=0 ORDER BY id', (f['active_run_id'],))]
                f['proposed_roles'] = sorted({b['role'] for b in f['boxes'] if b['status']=='automatic_role_match'} - set(f['observed_roles']))
            return {'items': results, 'total': total, 'page': page, 'limit': limit, 'pages': math.ceil(total/limit)}

    def line_data(self, filters):
        """Compare selected roles across the non-character filter scope, without pagination."""
        selected = list(dict.fromkeys(x for x in filters.get('roles','').split(',') if x))
        if any(role not in ROLES for role in selected):
            raise ValueError('Unknown character filter.')
        include = str(filters.get('include_proposals','1'))
        if include not in ('0','1'):
            raise ValueError('Choose whether to include identity proposals.')
        scope = {k:v for k,v in filters.items() if k not in ('roles','page','limit','sort')}
        where,args = self._where(scope)
        with self.connect() as c:
            definitions = self.role_definitions(c)
            if not selected:
                project = None
                if scope.get('dataset'):
                    row = c.execute('SELECT import_key FROM datasets WHERE id=?', (scope['dataset'],)).fetchone()
                    if row and row[0].startswith('film:'):
                        project = row[0].split(':',1)[1]
                selected = [role for role, definition in definitions.items() if role!='U' and definition.get('project')==project]
            frames = c.execute('SELECT f.id,f.dataset_id,f.time_seconds,f.image_path,f.active_top,f.active_bottom FROM frames f LEFT JOIN detection_runs r ON r.id=f.active_run_id WHERE '+where,args).fetchall()
            observed={f['id']:set() for f in frames}
            present={f['id']:set() for f in frames}
            for row in c.execute('''SELECT f.id,fr.role,fr.source FROM frames f
                LEFT JOIN detection_runs r ON r.id=f.active_run_id JOIN frame_roles fr ON fr.frame_id=f.id WHERE '''+where,args):
                if row['source']!='automatic_box_proposal':
                    observed[row['id']].add(row['role'])
            for fid,roles in observed.items():present[fid].update(roles)
            for row in c.execute('''SELECT f.id,d.role,d.status FROM frames f
                LEFT JOIN detection_runs r ON r.id=f.active_run_id JOIN detections d ON d.run_id=f.active_run_id
                WHERE d.rejected=0 AND '''+where,args):
                if row['role']=='U':
                    if include=='1':present[row['id']].add('U')
                elif row['status'] in ('manual_reviewed','user_reviewed'):
                    observed[row['id']].add(row['role']);present[row['id']].add(row['role'])
                elif include=='1':
                    present[row['id']].add(row['role'])
            counts={role:sum(role in roles for roles in present.values()) for role in definitions}
            confirmed={role:sum(role in roles for roles in observed.values()) for role in selected}
            times=[f['time_seconds'] for f in frames if f['time_seconds'] is not None]
            data = {'scope_frames':len(frames),'include_proposals':include=='1',
                    'start_seconds':min(times) if times else None,'end_seconds':max(times) if times else None,
                    'normalisation_max':max([counts[k] for k in definitions if k!='U']+[1]),
                    'roles':[{'id':k,**definitions[k],'count':counts[k],
                              'observed':confirmed[k],'proposed_only':counts[k]-confirmed[k]} for k in selected],
                    'links':[{'a':a,'b':b,'count':sum(a in p and b in p for p in present.values())}
                             for i,a in enumerate(selected) for b in selected[i+1:]
                             if any(a in p and b in p for p in present.values())]}

            # Film-order origins stay stable when the chart is cropped or filtered.
            dataset_ids=sorted({f['dataset_id'] for f in frames})
            first={}
            if dataset_ids:
                marks=','.join('?' for _ in dataset_ids)
                first=dict(c.execute(f"""SELECT role,MIN(time_seconds) FROM (
                    SELECT fr.role,f.time_seconds FROM frames f JOIN frame_roles fr ON fr.frame_id=f.id
                    WHERE f.dataset_id IN ({marks}) AND fr.source!='automatic_box_proposal'
                    UNION ALL
                    SELECT d.role,f.time_seconds FROM frames f JOIN detections d ON d.run_id=f.active_run_id
                    WHERE f.dataset_id IN ({marks}) AND d.rejected=0
                    AND (?='1' OR d.status IN ('manual_reviewed','user_reviewed'))
                ) WHERE time_seconds IS NOT NULL GROUP BY role""",[*dataset_ids,*dataset_ids,include]))
            from locations import frame_places
            for role in data['roles']:
                role['first_appearance_seconds']=first.get(role['id'])
                role['first_appearance_location']=None
                if not dataset_ids or role['first_appearance_seconds'] is None:continue
                first_frames=c.execute(f"""SELECT f.id FROM frames f
                    WHERE f.dataset_id IN ({marks}) AND f.time_seconds=? AND (
                    EXISTS(SELECT 1 FROM frame_roles fr WHERE fr.frame_id=f.id AND fr.role=? AND fr.source!='automatic_box_proposal') OR
                    EXISTS(SELECT 1 FROM detections d WHERE d.run_id=f.active_run_id AND d.role=? AND d.rejected=0
                    AND (?='1' OR d.status IN ('manual_reviewed','user_reviewed'))))""",
                    [*dataset_ids,role['first_appearance_seconds'],role['id'],role['id'],include]).fetchall()
                places=set()
                for frame in first_frames:
                    override=c.execute('SELECT location FROM frame_character_locations WHERE frame_id=? AND role=?',(frame['id'],role['id'])).fetchone()
                    tags={p['location'] for p in frame_places(c,frame['id'])}
                    places.add(override['location'] if override else next(iter(tags)) if len(tags)==1 else 'unknown')
                if len(places)==1 and 'unknown' not in places:role['first_appearance_location']=next(iter(places))


            from narrative import order_frames
            frames=order_frames(c,data,frames,filters.get('timeline_order','story'))
            from locations import attach_line_data
            attach_line_data(c,data,[f for f in frames if any(role in present[f['id']] for role in selected)] if filters.get('roles') else frames,present,selected)
            if filters.get('frame_nodes')=='1':
                from frame_nodes import attach
                attach(c,data,frames,present,selected,role_filter_active=bool(filters.get('roles')))
            return data

    def stats(self):
        with self.connect() as c:
            stats = dict(c.execute('''SELECT COUNT(*) frames,
                SUM(CASE WHEN COALESCE(r.reviewed,0)=1 THEN 1 ELSE 0 END) reviewed,
                SUM(CASE WHEN COALESCE(r.reviewed,0)=0 THEN 1 ELSE 0 END) pending
                FROM visible_frames f LEFT JOIN detection_runs r ON r.id=f.active_run_id''').fetchone())
            stats['boxes'] = c.execute('SELECT COUNT(*) FROM detections d JOIN visible_frames f ON f.active_run_id=d.run_id WHERE d.rejected=0').fetchone()[0]
            stats['datasets'] = [dict(r) for r in c.execute('SELECT d.*,COUNT(f.id) frame_count FROM datasets d LEFT JOIN visible_frames f ON f.dataset_id=d.id GROUP BY d.id ORDER BY d.id')]
            stats['categories'] = [r[0] for r in c.execute('SELECT DISTINCT d.class_name FROM detections d JOIN visible_frames f ON f.active_run_id=d.run_id WHERE d.rejected=0 ORDER BY d.class_name')]
            counts = dict(c.execute('''SELECT role,COUNT(DISTINCT frame_id) FROM (
                SELECT fr.frame_id,fr.role FROM frame_roles fr JOIN visible_frames vf ON vf.id=fr.frame_id UNION ALL
                SELECT f.id,d.role FROM visible_frames f JOIN detections d ON d.run_id=f.active_run_id
                WHERE d.role='U' AND d.rejected=0) GROUP BY role'''))
            stats['roles'] = {k: {**v, 'frame_count': counts.get(k,0)} for k,v in self.role_definitions(c).items()}
            from locations import category_options, place_options
            stats['locations']=place_options(c)
            stats['location_categories']=category_options(c)
            stats['location_aliases']=dict(c.execute('SELECT alias,location FROM screenplay_place_aliases'))
            return stats

    def detail(self, frame_id, run_id=None):
        with self.connect() as c:
            f = c.execute('SELECT f.*,ds.title dataset_title FROM frames f JOIN datasets ds ON ds.id=f.dataset_id WHERE f.id=?', (frame_id,)).fetchone()
            if not f:
                raise KeyError('Frame not found.')
            result = dict(f)
            place=c.execute('SELECT * FROM frame_locations WHERE frame_id=?',(frame_id,)).fetchone()
            result['location']=dict(place) if place else {'location':'unknown','source':'unclassified'}
            from locations import frame_places
            result['locations']=frame_places(c,frame_id)
            result['character_locations']={r['role']:r['location'] for r in c.execute('SELECT * FROM frame_character_locations WHERE frame_id=?',(frame_id,))}
            result['time_label'] = time_label(f['time_seconds'])
            result['observed_roles'] = [r[0] for r in c.execute("SELECT role FROM frame_roles WHERE frame_id=? AND source!='automatic_box_proposal' ORDER BY role", (frame_id,))]
            result['runs'] = [dict(r) for r in c.execute('SELECT * FROM detection_runs WHERE frame_id=? ORDER BY id DESC', (frame_id,))]
            selected = int(run_id) if run_id else f['active_run_id']
            if selected and not any(r['id'] == selected for r in result['runs']):
                raise ValueError('That detection version does not belong to this frame.')
            result['selected_run_id'] = selected
            result['boxes'] = [dict(r) for r in c.execute('SELECT * FROM detections WHERE run_id=? ORDER BY rejected,id', (selected,))]
            result['audit'] = [dict(r) for r in c.execute('SELECT action,payload,created_at FROM audit_log WHERE frame_id=? ORDER BY id DESC LIMIT 10', (frame_id,))]
            return result

    def patch_detection(self, detection_id, data):
        with self.connect() as c:
            d = c.execute('SELECT d.*,r.frame_id FROM detections d JOIN detection_runs r ON r.id=d.run_id WHERE d.id=?', (detection_id,)).fetchone()
            if not d:
                raise KeyError('Detection not found.')
            role = data.get('role', d['role'])
            if role not in ROLES or (role != 'U' and d['class_name'] != 'person'):
                raise ValueError('Only person detections can be assigned a character.')
            rejected = int(bool(data.get('rejected', d['rejected'])))
            c.execute('UPDATE detections SET role=?,rejected=?,status=? WHERE id=?', (role, rejected, 'user_reviewed' if not rejected else 'user_rejected', detection_id))
            # Editing one box does not certify the entire detection version.
            c.execute('UPDATE detection_runs SET reviewed=0 WHERE id=?', (d['run_id'],))
            # Keep imported visual observations independent, but do not leave stale
            # user-derived identities after a box is reassigned or excluded.
            c.execute("DELETE FROM frame_roles WHERE frame_id=? AND source='user_box_assignment'", (d['frame_id'],))
            c.execute('''INSERT INTO frame_roles(frame_id,role,source)
                         SELECT DISTINCT r.frame_id,d.role,'user_box_assignment' FROM detections d
                         JOIN detection_runs r ON r.id=d.run_id WHERE r.frame_id=? AND d.role!='U'
                         AND d.rejected=0 AND d.status='user_reviewed'
                         ON CONFLICT(frame_id,role) DO UPDATE SET source=excluded.source
                         WHERE frame_roles.source='automatic_box_proposal' ''', (d['frame_id'],))
            c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)', (d['frame_id'], 'edit_detection', json.dumps({'detection_id': detection_id, 'role': role, 'rejected': rejected}), now()))
            self.rebuild_search(c, d['frame_id'])
            return d['frame_id']

    def patch_frame(self, frame_id, data):
        with self.connect() as c:
            f = c.execute('SELECT * FROM frames WHERE id=?', (frame_id,)).fetchone()
            if not f:
                raise KeyError('Frame not found.')
            if 'note' in data:
                note = str(data['note']).strip()
                if len(note) > 4000:
                    raise ValueError('A note must be 4,000 characters or fewer.')
                c.execute('UPDATE frames SET note=? WHERE id=?', (note, frame_id))
            run = int(data.get('run_id') or f['active_run_id'] or 0)
            if run and not c.execute('SELECT id FROM detection_runs WHERE id=? AND frame_id=?', (run, frame_id)).fetchone():
                raise ValueError('Unknown detection version for this frame.')
            if ('reviewed' in data or data.get('make_active')) and not run:
                raise ValueError('There is no detection version to review or activate.')
            if 'reviewed' in data:
                c.execute('UPDATE detection_runs SET reviewed=? WHERE id=?', (int(bool(data['reviewed'])), run))
            if data.get('make_active'):
                c.execute('UPDATE frames SET active_run_id=? WHERE id=?', (run, frame_id))
            c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)', (frame_id, 'edit_frame', json.dumps(data, ensure_ascii=False), now()))
            self.rebuild_search(c, frame_id)

    def add_upload(self, filename, path, width, height):
        with self.connect() as c:
            c.execute('INSERT OR IGNORE INTO datasets(import_key,title,description,created_at) VALUES (?,?,?,?)', ('uploads', 'Local uploads', 'Images added through the YOLO interface', now()))
            ds = c.execute("SELECT id FROM datasets WHERE import_key='uploads'").fetchone()[0]
            fid = c.execute('''INSERT INTO frames(dataset_id,filename,title,image_path,width,height,active_bottom,created_at)
                               VALUES (?,?,?,?,?,?,?,?)''', (ds, Path(path).name, filename, str(path), width, height, height, now())).lastrowid
            self.rebuild_search(c, fid)
            return fid
