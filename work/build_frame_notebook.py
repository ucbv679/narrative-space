import json
from pathlib import Path
root=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill/outputs')
code1='''# Reuse the existing YOLO workshop environment; no model download is needed.
import cv2
from pathlib import Path
import csv
import math
from datetime import datetime

print("OpenCV version:", cv2.__version__)
'''
code2='''# Change these settings for another video or interval. The end time is exclusive.
VIDEO_PATH = Path("/Users/luoyongsheng/Downloads/\u516b\u6076\u4eba.mp4")
OUTPUT_ROOT = Path("/Users/luoyongsheng/Documents/ChatGPT/coding skill/outputs")
START_SECONDS = 0
END_SECONDS = 180
INTERVAL_SECONDS = 2

if not VIDEO_PATH.is_file():
    raise FileNotFoundError(VIDEO_PATH)
if not (0 <= START_SECONDS < END_SECONDS and INTERVAL_SECONDS > 0):
    raise ValueError("Check the start time, end time and sampling interval.")

cap = cv2.VideoCapture(str(VIDEO_PATH))
if not cap.isOpened():
    raise RuntimeError("Could not open the video.")

try:
    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    if not math.isfinite(fps) or fps <= 0:
        raise RuntimeError("Could not read the video frame rate.")
    duration = total_frames / fps
    stop = min(END_SECONDS, duration)
    if START_SECONDS >= stop:
        raise ValueError("The selected interval is outside the video duration.")

    # Create a new directory for each run, preserving previous results.
    run_name = VIDEO_PATH.stem + "_frames_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    RUN_DIR = OUTPUT_ROOT / run_name
    FRAMES_DIR = RUN_DIR / "frames"
    FRAMES_DIR.mkdir(parents=True, exist_ok=False)
    rows = []
    sample_index = 0
    while START_SECONDS + sample_index * INTERVAL_SECONDS < stop:
        requested = START_SECONDS + sample_index * INTERVAL_SECONDS
        if not cap.set(cv2.CAP_PROP_POS_MSEC, requested * 1000):
            raise RuntimeError(f"Could not seek to {requested} seconds.")
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError(f"Could not read the frame at {requested} seconds.")

        actual_ms = cap.get(cv2.CAP_PROP_POS_MSEC)
        # Record the decoder timestamp; estimate from frame position if unavailable.
        if math.isfinite(actual_ms) and (actual_ms > 0 or requested == 0):
            actual_seconds = actual_ms / 1000
            time_source = "decoder_timestamp"
        else:
            actual_seconds = max(0, cap.get(cv2.CAP_PROP_POS_FRAMES) - 1) / fps
            time_source = "frame_index_estimate"

        filename = f"frame_{sample_index:05d}_{requested:09.2f}s.jpg"
        image_path = FRAMES_DIR / filename
        if not cv2.imwrite(str(image_path), frame, [cv2.IMWRITE_JPEG_QUALITY, 95]):
            raise RuntimeError(f"Failed to save: {image_path}")
        rows.append({
            "filename": filename,
            "requested_seconds": requested,
            "actual_seconds": round(actual_seconds, 6),
            "timestamp_source": time_source,
            "width": frame.shape[1], "height": frame.shape[0],
            "image_path": str(image_path),
        })
        sample_index += 1
        if sample_index % 15 == 0:
            print(f"Saved {sample_index} frames", flush=True)

    CSV_PATH = RUN_DIR / "frames_index.csv"
    with CSV_PATH.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    # Build a contact sheet. Only thumbnails are resized; individual frames keep the video resolution.
    import numpy as np
    thumb_width, thumb_height = 240, 155
    columns = 6
    sheet = np.full((math.ceil(len(rows) / columns) * thumb_height,
                     columns * thumb_width, 3), 245, dtype=np.uint8)
    for index, row in enumerate(rows):
        image = cv2.imread(row["image_path"])
        if image is None:
            raise RuntimeError("Could not read back the saved image: " + row["image_path"])
        scale = min(thumb_width / image.shape[1], (thumb_height - 24) / image.shape[0])
        thumb = cv2.resize(image, (round(image.shape[1] * scale), round(image.shape[0] * scale)))
        y = (index // columns) * thumb_height
        x = (index % columns) * thumb_width
        sheet[y:y+thumb.shape[0], x:x+thumb.shape[1]] = thumb
        cv2.putText(sheet, f"{row['requested_seconds']:06.1f}s", (x+5, y+thumb_height-7),
                    cv2.FONT_HERSHEY_SIMPLEX, .45, (20,20,20), 1, cv2.LINE_AA)
    CONTACT_SHEET = RUN_DIR / "contact_sheet.jpg"
    if not cv2.imwrite(str(CONTACT_SHEET), sheet):
        raise RuntimeError("Could not save the contact sheet.")
    print(f"Finished: {len(rows)} frames at the original resolution of {rows[0]['width']} × {rows[0]['height']}")
    print("Frame directory:", FRAMES_DIR)
    print("Time index:", CSV_PATH)
    print("Contact sheet:", CONTACT_SHEET)
finally:
    cap.release()
'''
def md(s): return {'cell_type':'markdown','metadata':{},'source':s.splitlines(True)}
def code(s): return {'cell_type':'code','metadata':{},'source':s.splitlines(True),'execution_count':None,'outputs':[]}
n={'nbformat':4,'nbformat_minor':5,'metadata':{'kernelspec':{'display_name':'Python 3.12 (Workshop 2)','language':'python','name':'workshop2-py312'},'language_info':{'name':'python','version':'3.12.10'}},'cells':[
 md('# The Hateful Eight: frame extraction\n\nSave one frame every two seconds from the first three minutes. The output includes full-size JPEGs, a CSV time index and a contact sheet.\n'),code(code1),code(code2),md('## View the contact sheet\n\nThe results folder contains the contact sheet and extracted frames.\n'),code('from IPython.display import display, Image\ndisplay(Image(filename=str(CONTACT_SHEET)))\n') ]}
for i,c in enumerate(n['cells']): c['id']=f'film-frames-{i}'
p=root/'\u7535\u5f71\u62bd\u5e27_\u516b\u6076\u4eba.ipynb'
p.write_text(json.dumps(n,ensure_ascii=False,indent=1))
print(p)
