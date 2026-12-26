"""Video pipeline test. The Gemini reply is faked, everything else is real."""
import json
import sys
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1]))
import vlm
from agent import Agent


def test_video_pipeline(tmp_path, monkeypatch):
    path = str(tmp_path / "clip.mp4")
    out = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 10, (320, 240))
    for i in range(100):
        out.write(np.full((240, 320, 3), i, np.uint8))
    out.release()

    def fake(contents, key, config=None):
        from google.genai import types
        types.GenerateContentConfig(**config)  # the real config must be valid
        assert sum(isinstance(c, types.Part) for c in contents) == 5
        man = {"kind": "person", "type": "person", "label": "person in red jacket", "action": "climbing", "count": 1}
        return json.dumps({"summary": "A person climbs a gate.", "frames": [
            {"frame": i, "description": "Person in red jacket climbing", "objects": [man]} for i in range(5)]})

    monkeypatch.setattr(vlm, "generate", fake)
    result = vlm.analyse_video(path, datetime(2026, 12, 24, 23, 30), "main gate", "key", max_frames=5)
    assert [f["second"] for f in result["frames"]] == [0, 2, 4, 6, 8]
    frames = [{**f, "ts": datetime.fromisoformat(f["ts"])} for f in json.loads(json.dumps(result))["frames"]]
    alerts = Agent().run(frames).store.alerts()
    assert len(alerts) == 1 and alerts[0]["severity"] == "critical"
