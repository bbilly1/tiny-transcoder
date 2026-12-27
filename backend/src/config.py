import json
import os
from pathlib import Path

DATA = Path(os.getenv("TT_APP", "/data")).resolve()
CACHE = Path(os.getenv("TT_CACHE", "/cache")).resolve()
MEDIA = Path(os.getenv("TT_MEDIA", "/media")).resolve()
HWACCEL = os.getenv("TT_HWACCEL")
OPTIONS = json.loads(os.getenv("TT_FFMPEG", "{}"))
if not isinstance(OPTIONS, dict):
    raise ValueError("TT_FFMPEG must be a JSON object")
