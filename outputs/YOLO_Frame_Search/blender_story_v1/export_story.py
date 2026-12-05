"""Refresh the local Blender data snapshot from the current film database."""
import json
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from database import Store

def main():
    store=Store(ROOT.parent/'data/frame_index.sqlite3')
    data=store.line_data({'dataset':'1','timeline_order':'story','include_proposals':'1'})
    target=ROOT/'story_data.json'
    target.write_text(json.dumps(data,ensure_ascii=False,indent=2))
    print(f'Exported {len(data["roles"])} character groups to {target}')

if __name__=='__main__':main()
