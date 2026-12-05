"""Index a web screenplay's scene headings and align them to filmed dialogue."""
import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import re

from index_film_screenplay import SPEAKER, align, heading, read_subtitles, tokens

TRANSITION = re.compile(r'^(?:CUT TO|DISSOLVE TO|FADE(?: IN| OUT| TO \w+)|THE END)\s*:?$')
SHOOTING_NUMBER = re.compile(r'^(\d+[A-Z]?)\s+(?:INT\.|EXT\.)', re.I)
SEQUENCE_MARK = re.compile(r'\s+(#+BLACK\b[^<>]*|<>|<SEQUENCE>>|<)(?:\s*[\dA-Z]+)?\s*\**$', re.I)


def web_scene(number, raw, slugline):
    scene = {'id': number, 'heading': slugline, 'speakers': []}
    ordinal = SHOOTING_NUMBER.match(raw)
    if not ordinal:
        return scene
    scene['screenplay_number'] = ordinal[1]
    slugline = re.sub(r'\s*\**$', '', slugline)
    slugline = re.sub(r'(?:\s+|(?<=[<>#]))' + re.escape(ordinal[1]) + r'\s*$', '', slugline)
    if marker := SEQUENCE_MARK.search(slugline):
        scene['sequence'] = 'black_and_white' if marker[1].startswith('#') else 'color'
        slugline = slugline[:marker.start()].rstrip(' -')
    scene['heading'] = slugline
    return scene


class ScreenplayText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth = 0
        self.parts = []
        self.nested_parts = []
        self.bold_depth = 0
        self.bold_mask = []

    def handle_starttag(self, tag, attrs):
        if tag == 'pre':
            self.depth += 1
        elif self.depth and tag in ('b', 'strong'):
            self.bold_depth += 1

    def handle_endtag(self, tag):
        if tag == 'pre' and self.depth:
            self.depth -= 1
            if not self.depth:
                self.bold_depth = 0
        elif self.depth and self.bold_depth and tag in ('b', 'strong'):
            self.bold_depth -= 1

    def handle_data(self, text):
        if self.depth:
            self.parts.append(text)
            self.bold_mask.append(text if self.bold_depth else re.sub(r'[^\r\n]', ' ', text))
        if self.depth >= 2:
            self.nested_parts.append(text)


BOLD_DIRECTION = re.compile(r'^(?:CUT|DISSOLVE|FADE|FREEZE|RELEASE|SLOW MOTION|MONTAGE|'
                            r'CLOSE UP|WE (?:SEE|CUT)|THE END|CONTINUED|SHOT OF)\b')


def index_bold_script(lines, marked, *, include_passages=False):
    """Use bolded labels for editions that removed indentation."""
    scenes, turns = [], []
    active = None
    passages = []
    for raw, bold in zip(lines, marked, strict=True):
        text = raw.strip().replace('–', '-').replace('—', '-')
        slug = heading(text) if text else None
        if include_passages:
            if slug:
                passages.append([])
            elif passages:
                passages[-1].append(raw.strip())
        if not text:
            if active and active['words']:
                active = None
            continue
        if slug:
            scenes.append(web_scene(len(scenes) + 1, text, slug))
            active = None
        elif bold.strip():
            active = None
            if not scenes or BOLD_DIRECTION.match(text) or not SPEAKER.fullmatch(text):
                continue
            name = re.sub(r'\s*\(.*\)$', '', text).strip()
            if name not in scenes[-1]['speakers']:
                scenes[-1]['speakers'].append(name)
            active = {'name': name, 'scene': scenes[-1]['id'], 'words': []}
            turns.append(active)
        elif active and not text.startswith(('(', '*')):
            active['words'].extend(tokens(text))
    if include_passages:
        attach_passages(scenes, passages)
    return scenes, turns


def attach_passages(scenes, passages):
    for scene, lines in zip(scenes, passages, strict=True):
        scene['text'] = re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip()


def index_script(document, *, include_passages=False):
    parser = ScreenplayText()
    parser.feed(document)
    raw_lines = ''.join(parser.parts).splitlines()
    marked = ''.join(parser.bold_mask).splitlines()
    if (not parser.nested_parts and any(line.strip() for line in marked)
            and all(len(line.expandtabs()) - len(line.expandtabs().lstrip()) < 14
                    for line in raw_lines if line.strip())):
        scenes, turns = index_bold_script(raw_lines, marked, include_passages=include_passages)
        if scenes and any(turn['words'] for turn in turns):
            return scenes, turns
    scenes, turns = [], []
    active = None
    if parser.nested_parts:
        lines = parser.nested_parts
        heading_indent, speaker_indent, dialogue_indent, action_indent = 10, 27, 14, 23
    else:
        lines = parser.parts
        heading_indent, speaker_indent, dialogue_indent, action_indent = 19, 34, 22, 31
    passages = []
    for line in ''.join(lines).splitlines():
        expanded = line.expandtabs()
        text = expanded.strip().replace('–', '-').replace('—', '-')
        if not text:
            if include_passages and passages:
                passages[-1].append('')
            continue
        indent = len(expanded) - len(expanded.lstrip())
        slugline = heading(text) if indent <= heading_indent else None
        if include_passages:
            if slugline:
                passages.append([])
            elif passages:
                passages[-1].append(expanded.rstrip())
        if slugline:
            scenes.append(web_scene(len(scenes) + 1, text, slugline))
            active = None
        elif TRANSITION.fullmatch(text):
            active = None
        elif scenes and indent >= speaker_indent and SPEAKER.fullmatch(text):
            name = re.sub(r'\s*\(.*\)$', '', text).strip()
            if name not in scenes[-1]['speakers']:
                scenes[-1]['speakers'].append(name)
            active = {'name': name, 'scene': scenes[-1]['id'], 'words': []}
            turns.append(active)
        elif active and dialogue_indent <= indent < action_indent and not text.startswith('('):
            active['words'].extend(tokens(text))
        elif indent < dialogue_indent:
            active = None
    if not scenes:
        raise ValueError('No scene headings found in the screenplay block.')
    if include_passages:
        attach_passages(scenes, passages)
    return scenes, turns


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('document', type=Path)
    parser.add_argument('project', type=Path)
    parser.add_argument('--source', required=True)
    dialogue = parser.add_mutually_exclusive_group()
    dialogue.add_argument('--subtitles', type=Path)
    dialogue.add_argument('--transcript', type=Path, help='Timed word transcription JSON.')
    parser.add_argument('--alignment-source', help='Display label for the timed dialogue source.')
    args = parser.parse_args()
    content = args.document.read_bytes()
    try:
        document = content.decode('utf-8-sig')
    except UnicodeDecodeError:
        document = content.decode('cp1252', errors='replace')
    scenes, turns = index_script(document)
    segments = []
    if args.subtitles:
        # The shared matcher uses the optional PDF page for display. Web scenes
        # keep their sequence numbers and link back to the original web edition.
        segments = read_subtitles(args.subtitles)
    elif args.transcript:
        segments = json.loads(args.transcript.read_text())['segments']
    anchors = align(scenes, turns, segments)
    scope_path = args.project / 'frame-scope.json'
    if scope_path.is_file():
        scope = json.loads(scope_path.read_text())
        start, stop = scope.get('start_at', 0), scope.get('stop_before')
        anchors = [anchor for anchor in anchors
                   if anchor['time'] >= start and (stop is None or anchor['time'] < stop)]
    data = {'source': args.source, 'scenes': scenes, 'anchors': anchors,
            'speakers': sorted({speaker for scene in scenes for speaker in scene['speakers']})}
    if args.subtitles:
        data['alignment_source'] = args.alignment_source or 'English subtitles'
    elif args.transcript:
        data['alignment_source'] = args.alignment_source or 'Local English audio transcription'
    temp = args.project / 'screenplay-index.new'
    temp.write_text(json.dumps(data, ensure_ascii=False) + '\n')
    temp.replace(args.project / 'screenplay-index.json')
    from database import Store
    from index_screenplay_places import sync_project_locations
    if (locations := sync_project_locations(Store(), args.project)) is not None:
        print('Published screenplay locations:', locations)
    print(f"{len(scenes)} scenes, {len(data['speakers'])} speaker labels, {len(anchors)} dialogue anchors.")


if __name__ == '__main__':
    main()
