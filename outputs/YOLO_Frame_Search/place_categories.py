"""Shared search categories for film-specific place labels and screenplay headings."""
import re

# Each category has one public key across every film.
NAMES = {
    'restaurant': 'Restaurant', 'bar': 'Bar', 'living-room': 'Living Room',
    'bedroom': 'Bedroom', 'kitchen': 'Kitchen', 'dining-room': 'Dining Room',
    'bathroom': 'Bathroom', 'residence': 'Residence', 'yard': 'Yard / Courtyard',
    'garage': 'Garage', 'hotel': 'Hotel / Motel', 'hotel-room': 'Hotel Room',
    'police-station': 'Police Station', 'office': 'Office', 'meeting-room': 'Meeting Room',
    'street': 'Street / Sidewalk', 'alley': 'Alley / Pedestrian Passage',
    'parking': 'Parking Area', 'phone-booth': 'Phone Booth', 'park': 'Park',
    'corridor': 'Corridor / Landing', 'lobby': 'Lobby', 'elevator': 'Elevator',
    'basement': 'Basement', 'church': 'Church', 'warehouse': 'Warehouse',
    'shop': 'Retail Store', 'convenience-store': 'Convenience Store', 'pawnshop': 'Pawnshop',
    'laundry': 'Laundry / Dry Cleaner', 'library': 'Library / Archives',
    'medical': 'Clinic / Hospital', 'laboratory': 'Laboratory', 'morgue': 'Morgue',
    'care': 'Care Facility', 'venue': 'Event Venue', 'cinema': 'Cinema', 'gym': 'Gym',
    'airport': 'Airport', 'airplane': 'Airplane Interior', 'car': 'Car Interior',
    'train': 'Train Interior', 'train-station': 'Train Station', 'entrance': 'Entrance',
    'mountain': 'Mountain', 'square': 'Town Square', 'spa': 'Spa / Baths',
    'courtroom': 'Courtroom', 'cemetery': 'Cemetery',
    'bus': 'Bus Interior', 'flying-car': 'Flying Vehicle Interior', 'towing': 'Vehicle Service',
    'tower': 'High-Rise', 'cave': 'Cave', 'unspecified-room': 'Room (unspecified)',
    'theater': 'Theater', 'stage': 'Stage', 'backstage': 'Backstage',
    'dressing-room': 'Dressing Room', 'rooftop': 'Rooftop', 'stairs': 'Stairs',
}
CHINESE = {
    '\u9910\u9986': 'restaurant', '\u9910\u5385': 'restaurant', '\u9152\u5427': 'bar', '\u5ba2\u5385': 'living-room',
    '\u5367\u5ba4': 'bedroom', '\u53a8\u623f': 'kitchen', '\u9910\u5ba4': 'dining-room', '\u6d74\u5ba4': 'bathroom',
    '\u821e\u53f0': 'stage', '\u540e\u53f0': 'backstage', '\u5316\u5986\u95f4': 'dressing-room', '\u5267\u9662': 'theater',
    '\u706b\u8f66': 'train', '\u706b\u8f66\u7ad9': 'train-station', '\u5e7f\u573a': 'square',
    '\u4f4f\u5b85': 'residence', '\u65c5\u9986': 'hotel', '\u9152\u5e97\u623f\u95f4': 'hotel-room', '\u8b66\u5bdf\u5c40': 'police-station',
}
GROUPS = {
    'restaurant': r'restaurant|diner|coffee shop|snack bar|jack\s*rabbit slim',
    'bar': r'bar|tavern|sally leroy',
    'police-station': r'police station',
    'hotel-room': r'hotel (?:room|suite)|motel room',
    'hotel': r'hotel|motel',
    'yard': r'back\s*yard|courtyard',
    'residence': r'apartment|condo|house|farmhouse|home',
    'laundry': r'dry cleaners?|laundromat',
    'medical': r'doctor|hospital',
    'care': r'creche|home for the elderly',
    'cinema': r'projectionist|cinema',
    'dressing-room': r'dressing room',
    'backstage': r'backstage|green room|costume department|above stage',
    'stage': r'stage',
    'rooftop': r'rooftop|roof',
    'stairs': r'stairs|staircase',
    'venue': r'banquet hall|auditorium|reliquary hall',
    'parking': r'parking',
    'airplane': r'airplane cabin',
    'airport': r'airport',
    'train-station': r'(?:train|railway) station',
    'train': r'train (?:car|compartment|carriage)',
    'entrance': r'front entrance|main entrance',
    'mountain': r'mountain range',
    'square': r'town square',
    'spa': r'spa',
    'courtroom': r'court\s*room',
    'cemetery': r'cemetery|graveyard',
    'car': r'chevy nova|honda|car|taxi|van',
    'bus': r'bus',
    'flying-car': r'spinner',
    'towing': r'truck and tow',
    'church': r'church|cathedral|chapel|confessional',
    'basement': r'basement|cellar',
    'corridor': r'landing|hallways?|corridor',
    'elevator': r'elevator',
    'lobby': r'lobby|reception|foyer',
    'office': r'office|copy room|study',
    'meeting-room': r'conference room|meeting room',
    'phone-booth': r'(?:tele)?phone booth|phone box|payphone',
    'alley': r'alley|pedestrian passage',
    'street': r'street|sidewalk|curbside',
    'park': r'park',
    'warehouse': r'warehouse|sorting room',
    'convenience-store': r'convenience store',
    'pawnshop': r'pawnshop',
    'shop': r"thrift store|barney|record store|grocer's shop|patisserie",
    'library': r'library|reading room|memory vault',
    'laboratory': r'memory lab|laboratory',
    'morgue': r'morgue',
    'tower': r'high-rise|wallace tower',
    'cave': r'cave',
    'gym': r'gym|boxing club',
    'theater': r'theat(?:er|re)',
    'residence': r'apartment|condo|house|farmhouse|home',
    'unspecified-room': r'room',
}
ROOMS = {
    'living-room': r'living room|sitting room',
    'bedroom': r'bedroom|tyler.s room',
    'dining-room': r'dining room|dining area|mess hall',
    'kitchen': r'kitchen',
    'bathroom': r'bathroom|shower',
    'garage': r'garage',
}
ROOM_PATTERNS = {key: re.compile(r'\b(?:' + value + r')\b', re.I) for key, value in ROOMS.items()}
GROUP_PATTERNS = {key: re.compile(r'\b(?:' + value + r')\b', re.I) for key, value in GROUPS.items()}


def category_for_name(name):
    if not name:
        return None
    # A venue name takes priority over incidental words, e.g. “Snack Bar”.
    for key in ('restaurant', 'police-station', 'care', 'hotel-room', 'hotel', 'bar'):
        if GROUP_PATTERNS[key].search(name):
            return key
    rooms = [key for key, pattern in ROOM_PATTERNS.items() if pattern.search(name)]
    if len(rooms) == 1:
        return rooms[0]
    if re.search(r'\bpaper street house\b', name, re.I):
        return 'residence'
    return next((key for key, pattern in GROUP_PATTERNS.items() if pattern.search(name)),
                'unspecified-room')


def category_from_heading(heading, label):
    """Recover room information removed when a building's script labels were merged."""
    category = category_for_name(label)
    if category == 'residence':
        rules = {
            **ROOM_PATTERNS, 'yard': GROUP_PATTERNS['yard'],
            'corridor': GROUP_PATTERNS['corridor'], 'lobby': GROUP_PATTERNS['lobby'],
            'elevator': GROUP_PATTERNS['elevator'],
        }
        matches = [key for key, pattern in rules.items() if pattern.search(heading)]
        if len(matches) == 1:
            return matches[0]
    if category == 'hotel':
        if heading.upper().startswith('INT.') and re.search(r'\b(?:room|suite)\b', heading, re.I):
            return 'hotel-room'
        if GROUP_PATTERNS['corridor'].search(heading):
            return 'corridor'
    return category
