# Narrative Space

Source code for the Frame Index research interface and the Narrative Space presentation interface.

- `outputs/YOLO_Frame_Search` contains the shared Python server, browser interfaces, film-processing tools, Blender scripts and tests.
- `outputs` also contains the exported frame-extraction and person-detection scripts.
- `notebooks` contains English workshop notebooks.
- `work` contains the earlier analysis and export scripts.

The original application uses Python 3.12, OpenCV and Ultralytics. Some research and modelling scripts also require CLIP, InsightFace or Blender. Local file and model paths reflect the original production setup. Point those settings to your own inputs before running a script. Film frames, audio, scripts used as film source material, databases, generated model assets and model weights are external inputs or outputs. The code can be read independently and the existing film gallery needs the original data.

Historical Chinese search aliases and references to existing local filenames are kept as Unicode escapes where the program needs their exact values.
