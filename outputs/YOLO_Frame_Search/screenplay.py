"""Read-only screenplay scene search, separate from verified film annotations."""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent / 'data' / 'screenplay'
INDEX = ROOT / 'scenes.sqlite3'
LOCATIONS = {'snow': 'Snow (outdoors)', 'lodge': 'Wooden cabin (indoors)',
             'stable': 'Stable', 'coach': 'Stagecoach interior', 'other': 'Other / unspecified'}
ALIASES = {'\u96ea\u5730': 'snow', '\u5ba4\u5916': 'EXT', '\u6728\u5c4b': "Minnie's", '\u5ba4\u5185': 'INT',
           '\u9a6c\u53a9': 'stable', '\u9a6c\u8f66': 'stagecoach', '\u7c73\u59ae': 'Minnie', '\u66b4\u98ce\u96ea': 'blizzard',
           '\u58c1\u7089': 'fireplace', '\u95e8': 'door', '\u7a97': 'window'}
HEADING = re.compile(r'^\s*(?:\d+[A-Z]?\s+)?((?:INT\.?\s*[/&-]\s*EXT\.?|EXT\.?\s*[/&-]\s*INT\.?|INT\.?|EXT\.?)\s*[-.:]?\s+.+)', re.I)


def clean_line(text):
    return re.sub(r'\s+', ' ', text).strip().replace('’', "'").replace('‘', "'")


def heading(text):
    match = HEADING.match(clean_line(text))
    if not match:
        return None
    value = match[1].strip()
    # Dialogue containing “int...” is not a slugline.
    return value if value.upper() == value and len(value) >= 8 else None


def classify(title):
    upper = title.upper()
    prefix = re.match(r'^(?:INT|EXT)\.?(?:\s*[/&]\s*(?:INT|EXT)\.?)?', upper)
    start = prefix[0] if prefix else ''
    has_int, has_ext = 'INT' in start, 'EXT' in start
    setting = 'both' if has_int and has_ext else 'interior' if has_int else 'exterior'
    if 'STABLE' in upper:
        place = 'stable'
    elif has_int and any(w in upper for w in ('STAGECOAC', 'STAGE COACH', 'COACH')):
        place = 'coach'
    elif has_int and any(w in upper for w in ('HABERDASHERY', 'CABIN', 'MINNIE', 'LODGE', 'BASEMENT', 'CELLAR')):
        place = 'lodge'
    elif has_ext and any(w in upper for w in ('SNOW', 'ROAD', 'MOUNTAIN', 'WOODS', 'FOREST', 'HABERDASHERY', 'STAGECOACH', 'MINNIE')):
        place = 'snow'
    else:
        place = 'other'
    return place, setting


def page_lines(page):
    result = []
    for row in page['lines']:
        if row.get('confidence', 0) < .4 and any(
            other.get('confidence', 0) >= .5 and abs(other.get('x', 1)-row.get('x', 0)) < .08 and
            row.get('y', 0) <= other.get('y', 0)+other.get('height', 0)/2 <= row.get('y', 0)+row.get('height', 0)
            for other in page['lines'] if other is not row):
            # A recovered crop reading supersedes an unreliable merged text box.
            continue
        text = clean_line(row['text'])
        if (not text or 'sellingyourscreenplay' in text.lower() or
                'script provided for educational' in text.lower() or
                re.fullmatch(r'[\d.()\s]+', text) or row.get('y', .5) < .035):
            continue
        result.append({**row, 'text': text})
    # Group fragments by their physical baseline, then read left to right.
    groups = []
    for row in sorted(result, key=lambda r: -(r.get('y', 0)+r.get('height', 0)/2)):
        centre = row.get('y', 0)+row.get('height', 0)/2
        group = next((g for g in groups[-2:] if abs(g[0]-centre) < .004), None)
        if group is None:
            groups.append([centre, [row]])
        else:
            group[1].append(row)
    merged = []
    for _, rows in groups:
        physical = []
        for row in sorted(rows, key=lambda r: r.get('x', 0)):
            previous = physical[-1] if physical else None
            if (previous and previous.get('x', 1) < .27 and row.get('x', 1) < .87 and
                    row.get('x', 0) >= previous.get('x', 0)+previous.get('width', 1)-.005):
                previous['text'] += ' ' + row['text']
                previous['width'] = row.get('x', 0)+row.get('width', 0)-previous.get('x', 0)
            else:
                physical.append(row)
        merged.extend(physical)
    return merged



def extract_scenes(pages):
    """Use sluglines and page geometry; exclude indented dialogue from descriptions."""
    scenes, current = [], None
    for page in pages:
        rows = page_lines(page)
        if any('FOR YOUR CONSIDERATION' in r['text'] for r in rows):
            current = None
            continue
        if len(rows) <= 14 and any(re.search(r'cha.{0,3}ter', r['text'], re.I) for r in rows):
            current = None
            continue
        # Some chapter openings use a shot description instead of an INT/EXT slugline.
        if current is None and not any(heading(r['text']) for r in rows):
            opening = next((r for r in rows if r.get('x', 1) < .27 and
                           not re.match(r'^(?:CUT|FADE|DISSOLVE|FROM BLACK|TO BLACK)', r['text'], re.I)), None)
            if opening:
                current = {'ordinal': len(scenes)+1, 'heading': 'CHAPTER OPENING — '+opening['text'],
                           'location':'other', 'setting':'unspecified', 'page_start':page['page'],
                           'page_end':page['page'], 'description_lines':[], 'confidence_values':[]}
                scenes.append(current)
        for row in rows:
            text = row['text']
            title = heading(text)
            if title:
                # Continued headings belong to the same scene.
                if current and re.sub(r'\s*\(?CONT(?:INUED)?[.\s)]*$', '', title) == current['heading']:
                    continue
                place, setting = classify(title)
                current = {'ordinal': len(scenes) + 1, 'heading': title, 'location': place,
                           'setting': setting, 'page_start': page['page'], 'page_end': page['page'],
                           'description_lines': [], 'confidence_values': [row.get('confidence', 0)]}
                scenes.append(current)
            elif current:
                current['page_end'] = page['page']
                # Action is left-aligned; speaker names, dialogue and parentheticals are indented.
                if row.get('x', 1) < .27 and not re.fullmatch(r'(?:CUT TO|FADE OUT|FADE IN|DISSOLVE TO|CONTINUED|MORE)[\s:().]*', text, re.I):
                    if row.get('confidence', 0) >= .4:
                        current['description_lines'].append(text)
                    elif not current['description_lines'] or current['description_lines'][-1] != '[Unclear text — see source scan.]':
                        current['description_lines'].append('[Unclear text — see source scan.]')
                    current['confidence_values'].append(row.get('confidence', 0))
    for scene in scenes:
        scene['description'] = '\n'.join(scene.pop('description_lines'))
        values = scene.pop('confidence_values')
        scene['ocr_confidence'] = round(sum(values) / len(values), 3) if values else 0
    return scenes


def build(ocr_dir, source, dataset_id=1, destination=INDEX, expected_pages=171):
    pages = [json.loads(p.read_text()) for p in sorted(Path(ocr_dir).glob('page_*.json'))]
    if [p['page'] for p in pages] != list(range(1, expected_pages + 1)):
        raise ValueError('OCR is incomplete; the existing scene index was kept.')
    scenes = extract_scenes(pages)
    if not scenes:
        raise ValueError('No scene headings found; the existing scene index was kept.')
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_suffix('.building.sqlite3')
    if temp.exists():
        temp.unlink()
    with sqlite3.connect(temp) as c:
        c.executescript('''CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
          CREATE TABLE scenes(id INTEGER PRIMARY KEY,ordinal INTEGER,heading TEXT,location TEXT,setting TEXT,
            page_start INTEGER,page_end INTEGER,description TEXT,ocr_confidence REAL);
          CREATE INDEX scenes_location ON scenes(location,setting);''')
        meta = {'source': str(Path(source).resolve()), 'title': 'The Hateful Eight', 'pages': len(pages),
                'dataset_id': dataset_id, 'engine': 'Apple Vision · local OCR', 'alignment': 'not_time_aligned'}
        c.executemany('INSERT INTO metadata VALUES (?,?)', [(k, json.dumps(v)) for k, v in meta.items()])
        c.executemany('INSERT INTO scenes VALUES (?,?,?,?,?,?,?,?,?)',
                      [(s['ordinal'], s['ordinal'], s['heading'], s['location'], s['setting'],
                        s['page_start'], s['page_end'], s['description'], s['ocr_confidence']) for s in scenes])
    temp.replace(destination)
    # Full page text is a separate local OCR artifact, not dialogue analysis.
    (destination.parent / 'The_Hateful_Eight_OCR.txt').write_text('\n\n'.join(
        f"=== PDF PAGE {p['page']} ===\n" + '\n'.join(r['text'] for r in page_lines(p)) for p in pages), encoding='utf-8')
    return {'pages': len(pages), 'scenes': len(scenes)}


def connect(path):
    c = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)
    c.row_factory = sqlite3.Row
    return c


def listing(filters, path=None):
    path = Path(path or INDEX)
    if not path.is_file():
        return {'ready': False, 'items': [], 'total': 0, 'pages': 0, 'page': 1, 'locations': LOCATIONS}
    query = str(filters.get('q', '')).strip()
    if len(query) > 300:
        raise ValueError('Use a search of 300 characters or fewer.')
    page = max(1, int(filters.get('page') or 1))
    place, setting = filters.get('location', ''), filters.get('setting', '')
    if place and place not in LOCATIONS:
        raise ValueError('Choose a valid script location.')
    if setting and setting not in ('interior', 'exterior', 'both', 'unspecified'):
        raise ValueError('Choose interior, exterior or both.')
    with connect(path) as c:
        meta = {r['key']: json.loads(r['value']) for r in c.execute('SELECT * FROM metadata')}
        clauses, args = [], []
        if filters.get('dataset') and str(filters['dataset']) != str(meta['dataset_id']):
            clauses.append('0')
        if place:
            clauses.append('location=?'); args.append(place)
        if setting:
            clauses.append('setting IN (?,?)'); args.extend((setting, 'both'))
        terms = [ALIASES.get(term, term) for term in query.split()]
        for term in terms:
            # Literal substring search, all words required; punctuation is not query syntax.
            term = term.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
            clauses.append("(heading || ' ' || description) LIKE ? ESCAPE '\\'")
            args.append('%' + term + '%')
        where = ' WHERE ' + ' AND '.join(clauses) if clauses else ''
        total = c.execute('SELECT COUNT(*) FROM scenes' + where, args).fetchone()[0]
        count_all = c.execute('SELECT COUNT(*) FROM scenes').fetchone()[0]
        pages = (total + 11) // 12
        page = min(page, max(1, pages))
        rows = [dict(r) for r in c.execute('SELECT * FROM scenes' + where + ' ORDER BY ordinal LIMIT 12 OFFSET ?', args + [(page-1)*12])]
        counts = {r['location']: r['n'] for r in c.execute('SELECT location,COUNT(*) n FROM scenes GROUP BY location')}
    for row in rows:
        description = row.pop('description')
        positions = [description.lower().find(t.lower()) for t in terms]
        positions = [p for p in positions if p >= 0]
        start = max(0, min(positions)-100) if positions else 0
        row['excerpt'] = ('…' if start else '') + description[start:start+650] + ('…' if start+650 < len(description) else '')
    return {'ready': True, 'title': meta['title'], 'source_pages': meta['pages'], 'total_scenes': count_all,
            'items': rows, 'total': total, 'pages': pages, 'page': page, 'locations': LOCATIONS,
            'location_counts': counts, 'alignment': meta['alignment'], 'search_terms': terms}


def detail(scene_id, path=None):
    path = Path(path or INDEX)
    if not path.is_file():
        raise KeyError('Script scene not found.')
    with connect(path) as c:
        row = c.execute('SELECT * FROM scenes WHERE id=?', (scene_id,)).fetchone()
        if not row:
            raise KeyError('Script scene not found.')
        return dict(row)


def source_file(path=None):
    with connect(path or INDEX) as c:
        row = c.execute("SELECT value FROM metadata WHERE key='source'").fetchone()
    file = Path(json.loads(row[0]))
    if not file.is_file():
        raise KeyError('Source PDF is unavailable.')
    return file


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('--ocr', type=Path, default=ROOT/'ocr')
    args = parser.parse_args()
    print(json.dumps(build(args.ocr, args.source)))
