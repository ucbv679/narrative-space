"""Apply the user-requested shared supporting-cast category; preserve a backup."""
import json
import sqlite3
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
from database import Store, DEFAULT_DB, now


def main():
    naming = json.loads((APP / 'data/character_naming.json').read_text())
    if naming.get('I', {}).get('is_group'):
        print('Supporting cast is already merged; no changes made.')
        return
    backup = APP / 'data/before_supporting_cast_merge.sqlite3'
    if not backup.exists():
        with sqlite3.connect(DEFAULT_DB) as source, sqlite3.connect(backup) as target:
            source.backup(target)
    store = Store()
    legacy = ('I','J','L','M','N')
    placeholders = ','.join('?' for _ in legacy)
    with store.connect() as c:
        affected = c.execute(f'''SELECT d.id,d.role,r.frame_id FROM detections d
            JOIN detection_runs r ON r.id=d.run_id WHERE d.role IN ({placeholders})''', legacy).fetchall()
        observations = c.execute(f'SELECT * FROM frame_roles WHERE role IN ({placeholders})', legacy).fetchall()
        c.execute(f"UPDATE detections SET role='I' WHERE role IN ({placeholders})", legacy)
        c.execute("DELETE FROM frame_roles WHERE role IN ('J','L','M','N')")
        for row in observations:
            c.execute("INSERT OR IGNORE INTO frame_roles VALUES (?,'I',?)", (row['frame_id'],row['source']))
        c.execute("DELETE FROM character_names WHERE role IN ('J','L','M','N')")
        c.execute('''INSERT INTO character_names VALUES ('I','Supporting cast',?)
            ON CONFLICT(role) DO UPDATE SET name=excluded.name,updated_at=excluded.updated_at''', (now(),))
        for row in affected:
            if row['role'] != 'I':
                c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',
                          (row['frame_id'],'merge_supporting_cast',json.dumps({'detection_id':row['id'],
                           'previous_role':row['role'],'role':'I','requested_by':'user'}),now()))
        for fid in {row['frame_id'] for row in affected} | {row['frame_id'] for row in observations}:
            store.rebuild_search(c,fid)
    # The last user-confirmed supporting character was pending registration.
    store.patch_detection(7406, {'role':'I'})
    path = APP / 'data/character_naming.json'
    record = json.loads(path.read_text())
    history = APP / 'data/character_naming_before_supporting_merge.json'
    if not history.exists():
        history.write_text(json.dumps(record,ensure_ascii=False,indent=2))
    members = [record[k] for k in legacy if k in record]
    members.append({'user_label':'\u914d\u89d2E','reference_seconds':7472,'frame_id':3737,'detection_id':7406,
                    'confirmed_by':'user'})
    for role in legacy:
        record.pop(role,None)
    record.pop('_pending',None)
    record['I'] = {'name':'Supporting cast','user_label':'\u914d\u89d2','is_group':True,
                   'members':members,'confirmed_by':'user'}
    path.write_text(json.dumps(record,ensure_ascii=False,indent=2))
    assert store.search({'q':'\u914d\u89d2'})['total'] >= 5
    with store.connect() as c:
        assert c.execute("SELECT COUNT(*) FROM detections WHERE role IN ('J','L','M','N')").fetchone()[0] == 0
        assert c.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert not c.execute('PRAGMA foreign_key_check').fetchall()
    print(json.dumps({'group':'Supporting cast','frames':store.search({'roles':'I'})['total'],
                      'roles':{k:v['name'] for k,v in store.stats()['roles'].items()}},ensure_ascii=False))


if __name__ == '__main__':
    main()
