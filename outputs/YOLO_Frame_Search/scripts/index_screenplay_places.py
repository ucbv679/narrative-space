"""Index screenplay locations at dialogue anchors, within the visible film frames."""
import argparse
from bisect import bisect_left
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
from database import Store, now
from place_categories import category_for_name, category_from_heading

SOURCE = 'screenplay'
METHOD = 'matched_dialogue_anchor'
SETTING = re.compile(r'^(INT\./EXT\.|EXT\./INT\.|INT\.|EXT\.)\s*', re.I)
QUALIFIER = re.compile(
    r'(?:\s+-+\s+|\.\s+|,\s+|\s+\()'
    r'(?:DAY|NIGHT|MORNING|EVENING|AFTERNOON|SUNSET|SUNRISE|DUSK|DAWN|SAME|'
    r'CONTINUOUS|RESUMING|RESUME SCENE|(?:MOMENTS? )?LATER|ANOTHER NIGHT|'
    r'LATE NIGHT|LATE AFTERNOON|THAT MOMENT|FLASHBACK(?: CONTINUOUS)?)\)?$', re.I)

# Use the enclosing place when the script identifies it. Film-specific
# synonyms also cover places that are revisited under a different heading.
PROJECT_PLACES = {
    'memento': (
        (r'^(?:CONTINUOUS - )?(?:DERELICT (?:HOUSE|BUILDING)|BASEMENT OF DERELICT BUILDING)$',
         'Derelict Building'),
        (r'^DISCOUNT INN (?:CAR PARK|PARKING LOT)$', 'Discount Inn Parking Area'),
        (r'^DISCOUNT INN OFF(?:ICE|LCE)$', 'Discount Inn Motel Office'),
        (r'^DISCOUNT INN(?:,? )?ROOM (21|304)$|^MOTEL ROOM (21|304)$', 'Discount Inn Motel Room'),
        (r'^DISCOUNT INN$', 'Discount Inn Motel'),
        (r'^(?:THE )?CITY GRILL(?: ON MAIN ST(?:\. |\.|REET)?)?$', 'City Grill Restaurant'),
        (r"^NATALIE'S (?:HOUSE|LIVING ROOM|BEDROOM|FRONT DOOR)\b|HOUSE - NATALIE'S$",
         "Natalie's House"),
        (r"^LEONARD'S APARTMENT\b|^(?:BEDROOM|BATHROOM), LEONARD'S APARTMENT$",
         "Leonard's Apartment"),
        (r"^FERDY'S BAR(?: PARKING LOT)?$", "Ferdy's Bar"),
        (r'^(?:GREY SEDAN|JAGUAR)(?:\b.*)?$', 'Car (interior)'),
        (r'^(?:CURTAINED CUBICLE - )?TATTOO PARLO[U]?R$', 'Tattoo Parlour'),
    ),
    'grand-budapest-hotel': (
        (r'^HOTEL CAR$', 'Car (interior)'),
    ),
    'lock-stock': (
        (r"^SAMOAN JO'S(?: PUB)?$", "Samoan Jo's Bar"),
        (r"^JD'\s*S BAR$", "JD's Bar"),
        (r"^STREET\s*\(FLASHBACK[\])]", 'Street (exterior)'),
        (r"^BOXING GYM(?: - MGHT)?$", 'Boxing Gym (interior)'),
    ),
    'birdman': (
        (r'^RUM HOUSE$', 'The Rum House Bar (interior)'),
    ),
    'blade-runner-2049': (
        (r'\bJOSHI.S OFFICE\b', 'Police Station (interior)'),
        (r'^FARMHOUSE$', 'Farmhouse'),
        (r'\bRECORDS LIBRARY\b', 'Records Library (interior)'),
        (r'\bHOME FOR THE ELDERLY\b', 'Home for the Elderly (interior)'),
        (r'\bWALLACE TOWER\b', 'Wallace Tower (interior)'),
        (r'^THE SORTING ROOM$', 'Sorting Room (interior)'),
    ),
    'fight-club': (
        (r'^(?:AIRPLANE|PLANE) CABIN\b', 'Airplane Cabin (interior)'),
        (r'^(?:AIRPORT\b|BAGGAGE CLAIM AREA$)', 'Airport (interior)'),
        (r"\bLOU.S TAVERN\b|^(?:TAVERN BASEMENT|PARKING LOT OF TAVERN)$",
         "Lou's Tavern"),
        (r"^MARLA.S (?:BUILDING|HOTEL|ROOM)\b", "Marla's Hotel"),
        (r"^PAPER (?:ST\.|STREET) HOUSE\b|^TYLER.S HOUSE\b", 'Paper Street House'),
        (r"\bJACK.S CONDO\b|^LIVING ROOM/DINING AREA/KITCHEN$", "Jack's Condo (interior)"),
        (r'\bFIRST METHODIST CHURCH\b', 'First Methodist Church'),
        (r'\bELECTRONICS WAREHOUSE\b', 'Electronics Warehouse'),
        (r'^(?:LARGE )?SOCIAL ROOM - TOP FLOOR\b', 'High-Rise (interior)'),
        (r'^(?:COPY|PHOTOCOPY) ROOM$', 'Copy Room (interior)'),
        (r'^(?:CITY )?BUS$', 'City Bus (interior)'),
        (r'^DINER$', 'Diner'),
        (r'^SCULPTURE PARK$|^PARK - AERIAL VIEW$', 'Sculpture Park (exterior)'),
        (r'^STOLEN CAR\b|^OVERTURNED CAR$', 'Car'),
    ),
    'pulp-fiction': (
        (r'^COFFEE SHOP\b', 'Coffee Shop (interior)'),
        (r"^JACK\s*RABBIT SLIM'S\b", "Jack Rabbit Slim's"),
        (r"\bMAR[SC]ELLUS\b", "Marsellus Wallace's House"),
        (r"^LANCE'S (?:HOUSE|BEDROOM)\b", "Lance's House"),
        (r"^JIMMIE'S (?:HOUSE|BATHROOM|KITCHEN|BEDROOM|GARAGE|BACKYARD)\b", "Jimmie's House"),
        (r'^(?:MASON-DIXIE )?PAWNSHOP\b', 'Mason-Dixie Pawnshop'),
        (r"^(?:STREET - )?BUTCH'S APARTMENT\b", "Butch's Apartment"),
        (r"^(?:RECEPTION AREA \(APARTMENT BUILDING\)|APARTMENT BUILDING (?:COURTYARD|HALLWAY)|APARTMENT \(ROOM 49\)|HOLLYWOOD APARTMENT BUILDING)$",
         'Hollywood Apartment Building'),
        (r"^(?:'74 CHEVY|CHEVY(?: NOVA)?|NOVA)\b", 'Chevy Nova'),
        (r'^(?:CAB|TAXI)\b', 'Taxi (interior)'),
        (r'^(?:BOXING AUDITORIUM|WILLIS LOCKER ROOM)\b', 'Boxing Auditorium'),
        (r"^(?:MOTEL\b|BUTCH AND FABIENNE'S HOTEL ROOM$)", 'Butch and Fabienne’s Motel'),
        (r"^SALLY LEROY'S$", "Sally Leroy's"),
    ),
}

PROJECT_SCENES = {
    'blade-runner-2049': {
        (26, 'KITCHEN'): "K's Apartment (interior)",
        (16, 'INTERVIEW ROOM'): 'Police Station (interior)',
        (100, 'INTERVIEW ROOM'): 'Police Station (interior)',
        (102, 'INTERVIEW ROOM'): 'Police Station (interior)',
    },
    'fight-club': {
        (32, 'CHURCH'): 'Small Protestant Church',
        (225, 'INTERROGATION ROOM'): 'Police Station (interior)',
    },
    'pulp-fiction': {
        (6, 'ELEVATOR'): 'Hollywood Apartment Building',
        (38, 'SPARE ROOM'): "Lance's House",
        (84, 'KITCHEN'): "Jimmie's House",
        (86, 'GARAGE'): "Jimmie's House",
        (67, "RUSSELL'S OLD ROOM"): 'Mason-Dixie Pawnshop',
    },
}


def location_name(heading, project=None, scene=None):
    match = SETTING.match(heading)
    if not match:
        return None
    text = heading[match.end():].strip().rstrip('.')
    while (trimmed := QUALIFIER.sub('', text).strip().rstrip('.')) != text:
        text = trimmed
    if not text:
        return None
    setting = {'INT.': 'interior', 'EXT.': 'exterior'}.get(match[1].upper(), 'interior/exterior')
    if project:
        text = re.sub(r'\s+MOMESTS LATER$', ' MOMENTS LATER', text, flags=re.I)
        cleaner = text.rstrip(' -')
        while (trimmed := QUALIFIER.sub('', cleaner).rstrip(' .-')) != cleaner:
            cleaner = trimmed
        text = cleaner
        override = PROJECT_SCENES.get(project, {}).get((scene, text.upper()))
        if override:
            return override
        if re.search(r'\bPOLICE STATION\b', text, re.I):
            return 'Police Station (interior)' if setting == 'interior' else f'Police Station ({setting})'
        for pattern, name in PROJECT_PLACES.get(project, ()):
            if re.search(pattern, text, re.I):
                return name
        if project == 'fight-club' and text.upper() == 'SMALL PROTESTANT CHURCH':
            return 'Small Protestant Church'
    label = ' '.join(text.split()).title().replace("'S", "'s")
    return f'{label} ({setting})'


def place_key(dataset_id, name):
    return f'script-{dataset_id}-{sha256(name.encode()).hexdigest()[:20]}'


def sync_project_locations(store, project, *, categories_only=False):
    """Publish only frames near matched lines and preserve other label sources."""
    index = project / 'screenplay-index.json'
    if not index.is_file():
        return None
    screenplay = json.loads(index.read_text(encoding='utf-8'))
    anchors = screenplay.get('anchors', [])
    method = 'matched_scene_evidence' if screenplay.get('alignment_kind') == 'frame_evidence' else METHOD
    if not anchors or not store.path.is_file():
        return None

    with store.connect() as c:
        if not c.execute("SELECT 1 FROM sqlite_master WHERE name='datasets'").fetchone():
            return None
        dataset = c.execute('SELECT id FROM datasets WHERE import_key=?',
                            ('film:' + project.name,)).fetchone()
    if not dataset:
        return None
    dataset_id = dataset['id']

    from locations import initialise
    initialise(store)
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        frames = c.execute('''SELECT id,time_seconds FROM visible_frames
                              WHERE dataset_id=? AND time_seconds IS NOT NULL
                              ORDER BY time_seconds,id''', (dataset_id,)).fetchall()
        if not frames:
            return None
        times = [frame['time_seconds'] for frame in frames]
        candidates = defaultdict(dict)
        alias_targets = defaultdict(set)
        categories = defaultdict(set)
        for anchor in anchors:
            name = location_name(anchor['heading'], project.name, anchor['scene'])
            if not name:
                continue
            time = anchor['time']
            position = bisect_left(times, time)
            closest = min(range(max(0, position - 1), min(len(frames), position + 1)),
                          key=lambda i: abs(times[i] - time))
            if abs(times[closest] - time) <= 1:
                frame_id = frames[closest]['id']
                candidates[frame_id].setdefault(name, set()).add(anchor['scene'])
                categories[frame_id, name].add(category_from_heading(anchor['heading'], name))
                alias_targets[location_name(anchor['heading'])].add(name)

        # One frame with conflicting dialogue cues remains unresolved.
        selected = {frame_id: next(iter(names.items())) for frame_id, names in candidates.items()
                    if len(names) == 1}
        c.execute('DELETE FROM screenplay_place_categories WHERE frame_id IN (SELECT id FROM frames WHERE dataset_id=?)',
                  (dataset_id,))
        if categories_only:
            existing = c.execute("""SELECT t.frame_id,t.location,p.name FROM frame_location_tags t
                JOIN screenplay_places p ON p.location=t.location WHERE p.dataset_id=? AND t.source=?""",
                (dataset_id, SOURCE))
            return save_room_categories(c, existing, categories)

        occupied = {row[0] for row in c.execute('''SELECT t.frame_id FROM frame_location_tags t
                         JOIN frames f ON f.id=t.frame_id WHERE f.dataset_id=? AND t.source!=?
                         UNION SELECT l.frame_id FROM frame_locations l JOIN frames f ON f.id=l.frame_id
                         WHERE f.dataset_id=? AND l.source!=?''', (dataset_id, SOURCE, dataset_id, SOURCE))}
        selected = {frame_id: info for frame_id, info in selected.items() if frame_id not in occupied}
        names = {name for name, _ in selected.values()}
        keys = {name: place_key(dataset_id, name) for name in names}
        c.execute('DELETE FROM frame_location_tags WHERE source=? AND frame_id IN (SELECT id FROM frames WHERE dataset_id=?)',
                  (SOURCE, dataset_id))
        c.execute('DELETE FROM frame_locations WHERE source=? AND frame_id IN (SELECT id FROM frames WHERE dataset_id=?)',
                  (SOURCE, dataset_id))
        # Keep published place keys stable so existing search links remain valid.
        c.executemany('INSERT OR IGNORE INTO screenplay_places VALUES (?,?,?)',
                      ((key, dataset_id, name) for name, key in keys.items()))
        for alias, targets in alias_targets.items():
            if len(targets) != 1:
                continue
            target, = targets
            if alias != target and target in keys:
                c.execute('INSERT OR REPLACE INTO screenplay_place_aliases VALUES (?,?)',
                          (place_key(dataset_id, alias), keys[target]))
        updated = now()
        rows = [(frame_id, keys[name], SOURCE, method + ':' + ','.join(map(str, sorted(scenes))), updated)
                for frame_id, (name, scenes) in selected.items()]
        c.executemany('INSERT INTO frame_location_tags VALUES (?,?,?,?,?)', rows)
        c.executemany('''INSERT INTO frame_locations(frame_id,location,source,method,updated_at)
                         VALUES (?,?,?,?,?)''', rows)
        save_room_categories(c, ((frame_id, keys[name], name) for frame_id, (name, _) in selected.items()),
                             categories)
        return {'frames': len(rows), 'places': len(names),
                'scenes': len(set().union(*(scenes for _, scenes in selected.values()))),
                'conflicts': sum(len(names) > 1 for names in candidates.values())}


def save_room_categories(c, tagged_frames, categories):
    rows = []
    for frame_id, location, name in tagged_frames:
        matched = categories.get((frame_id, name), set())
        if len(matched) == 1:
            category, = matched
            if category != category_for_name(name):
                rows.append((frame_id, location, category))
    c.executemany('INSERT INTO screenplay_place_categories VALUES (?,?,?)', rows)
    return {'room_details': len(rows)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('projects', nargs='+', type=Path)
    parser.add_argument('--categories-only', action='store_true',
                        help='Recover room details for existing labels without replacing frame tags.')
    args = parser.parse_args()
    store = Store()
    for project in args.projects:
        print(project.name, sync_project_locations(store, project, categories_only=args.categories_only))
