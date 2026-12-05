"""Build the local architecture event readers from the existing script indexes and source files."""
import argparse
from pathlib import Path
import json
import sqlite3

from index_film_screenplay import APP, page_lines
from index_web_screenplay import index_script
from database import Store
import scene_alignment
import screenplay

WEB_FILES = {
    'fight-club': 'frame-index-fight-club-source.html',
    'pulp-fiction': 'frame-index-pulp-script.html',
    'lock-stock': 'frame-index-lock-stock-screenplay.html',
    'memento': 'frame-index-memento-screenplay.html',
}
# Events with sparse dialogue anchors were checked against the screenplay scene list.
REFERENCES = {
    'fight-club': {'E02': [4, 5], 'E03': [11], 'E04': [48], 'E07': [84],
                   'E08': [152, 153, 154], 'E09': [206, 207, 208, 212], 'E10': [239]},
    'pulp-fiction': {'E11': [56, 57, 58, 59], 'E12': [60, 61, 62]},
    'lock-stock': {'E22': [133, 134]},
    'memento': {'C09': [1], 'B01': [2], 'B02': [16, 22], 'C04': [79, 80],
                'B03': [109, 113], 'S02': [109, 113], 'J01': [163, 164]},
    'grand-budapest-hotel': {'E01': [1], 'E24': [75, 76]},
}
EXTRA_PAGES = {('blade-runner-2049', 'E06'): [86]}
EDITION_NOTES = {
    ('lock-stock', 'E22'): 'This screenplay edition ends at JD’s Bar. The bridge call in the film has no matching passage in this edition.',
    ('memento', 'S02'): 'These phone-call scenes provide related screenplay context. The exact shot sequence has no dialogue anchor.',
    ('grand-budapest-hotel', 'E24'): 'These are the closing pages of this screenplay edition. The released film includes an additional return to the reader.',
}


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def ordered_unique(values):
    return list(dict.fromkeys(values))


def web_passages(path, scenes):
    raw = path.read_bytes()
    try:
        document = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        document = raw.decode('cp1252', errors='replace')
    parsed, _ = index_script(document, include_passages=True)
    if [(s['id'], s['heading']) for s in parsed] != [(s['id'], s['heading']) for s in scenes]:
        raise ValueError(f'{path.name} does not match the existing screenplay index')
    return {s['id']: s['text'] for s in parsed}


def make_project(slug, nodes, data_dir, source_dir):
    folder = data_dir / 'film_projects' / slug
    index = read_json(folder / 'screenplay-index.json')
    source = index.get('source') or f'/film-project/{slug}/screenplay.pdf'
    scenes = {scene['id']: scene for scene in index['scenes']}
    web = slug in WEB_FILES
    if web:
        texts = web_passages(source_dir / WEB_FILES[slug], index['scenes'])
    elif slug == 'chungking-express':
        raw = (source_dir / 'chungking-pdf-text.txt').read_text(encoding='utf-8')
        texts = {i: page.strip() for i, page in enumerate(raw.split('\f'), 1) if page.strip()}
    else:
        texts = {page['page']: '\n'.join(row['text'] for row in page_lines(page))
                 for page in read_json(folder / 'screenplay-lines.json')}
    draft_path = folder / 'architecture-events-draft.json'
    drafts = {item['id']: item for item in read_json(draft_path)['events']} if draft_path.is_file() else {}
    anchors = index['anchors']
    items, passages = {}, {}
    for node in nodes:
        key = node['id']
        draft = drafts.get(key, {})
        hits = [anchor for anchor in anchors if node['time'] <= anchor['time'] <= (node.get('end') or node['time'])]
        refs = REFERENCES.get(slug, {}).get(key, [])
        scene_ids = draft.get('screenplay_scenes') or refs or ordered_unique(a['scene'] for a in hits)
        note = EDITION_NOTES.get((slug, key))
        if not note and refs:
            note = 'Related screenplay passage selected by scene content.'
        if web:
            ids = [f'scene-{i}' for i in scene_ids if texts.get(i)]
            for i, pid in zip((i for i in scene_ids if texts.get(i)), ids):
                passage = scenes[i]
                number = passage.get('screenplay_number', i)
                passages[pid] = {'label': f"Scene {number} · {passage['heading']}", 'text': texts[i]}
        else:
            pages = draft.get('screenplay_pages') or ordered_unique(
                [scenes[i].get('page') for i in scene_ids if i in scenes] + [a.get('page') for a in hits])
            pages = ordered_unique(pages + EXTRA_PAGES.get((slug, key), []))
            ids = [f'page-{i}' for i in pages if texts.get(i)]
            for i in (i for i in pages if texts.get(i)):
                passages[f'page-{i}'] = {'label': f'PDF page {i}', 'text': texts[i], 'page': i}
            if not note and ids:
                note = 'These screenplay pages contain the passage and its surrounding context.'
        items[key] = {'passages': ids, 'note': note}
    return {'source': source, 'events': items, 'passages': passages}


def hateful_eight(nodes, data_dir):
    source = '/screenplay/source.pdf'
    texts = {s['id']: s for s in scene_alignment.scene_rows()}
    with sqlite3.connect(data_dir / 'screenplay' / 'alignment.sqlite3') as db:
        db.row_factory = sqlite3.Row
        links = [r for r in db.execute('''SELECT * FROM scene_links WHERE workspace=? AND dataset_id=1
                  AND status IN ('confirmed','proposed') ORDER BY start_seconds,id''',
                  (scene_alignment.workspace(Store(data_dir / 'frame_index.sqlite3')),))
                 if r['scene_id'] in texts and scene_alignment.fingerprint(texts[r['scene_id']]) == r['fingerprint']]
    events, passages = {}, {}
    for node in nodes:
        time = node['time']
        hits = [r for r in links if r['start_seconds'] <= time <= r['end_seconds']]
        confirmed = [r for r in hits if r['status'] == 'confirmed']
        ids = []
        for i in ordered_unique(r['scene_id'] for r in confirmed or hits):
            scene = texts[i]
            pid = f'scene-{i}'
            if scene['description'].strip():
                ids.append(pid)
                passages[pid] = {'label': f"Scene {i} · {scene['heading']}", 'page': scene['page_start'],
                                 'text': scene['description']}
            for page in range(scene['page_start'], scene['page_end'] + 1):
                page_id = f'page-{page}'
                if page_id not in passages:
                    rows = page_lines(read_json(data_dir / 'screenplay' / 'ocr' / f'page_{page:03}.json'))
                    text = '\n'.join(row['text'] for row in rows)
                    if text.strip():
                        passages[page_id] = {'label': f'PDF page {page}', 'text': text, 'page': page}
                if page_id in passages:
                    ids.append(page_id)
        ids = ordered_unique(ids)
        note = 'Read the scene action or switch to the original page text for dialogue.'
        if hits and not confirmed:
            note = 'Candidate screenplay scene and related pages.'
        events[node['id']] = {'passages': ids, 'note': note if ids else None}
    return {'source': source, 'events': events, 'passages': passages}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-dir', type=Path, required=True, help='Existing local web-script HTML and Chungking PDF text files')
    args = parser.parse_args()
    data_dir = APP / 'data'
    output = data_dir / 'event_screenplays'
    output.mkdir(exist_ok=True)
    for study in sorted((APP / 'static' / 'narrative-space').rglob('study.json')):
        nodes = read_json(study)['nodes']
        slug = study.parent.name
        if slug == 'narrative-space':
            slug = 'hateful-eight'
            result = hateful_eight(nodes, data_dir)
        else:
            result = make_project(slug, nodes, data_dir, args.source_dir)
        target = output / f'{slug}.json'
        temp = target.with_suffix('.tmp')
        temp.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
        temp.replace(target)
        missing = [key for key, value in result['events'].items() if not value['passages']]
        print(slug, len(nodes) - len(missing), '/', len(nodes), 'missing:', missing)


if __name__ == '__main__':
    main()
