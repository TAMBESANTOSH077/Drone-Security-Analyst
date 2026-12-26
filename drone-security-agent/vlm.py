"""Real video: OpenCV samples frames, a Gemini vision model describes them.

All sampled frames go in ONE request, so the model can see that the person in
frame 2 is the same person as in frame 7 and give both the same label.
"""
import base64
import json
import os
from datetime import timedelta

import cv2

MODELS = ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-flash-latest"]  # tried in this order
KINDS = ["vehicle", "person", "animal", "hazard"]
ACTIONS = ["entering", "leaving", "parked", "driving", "standing", "walking", "loitering", "working",
           "climbing", "breaking in", "photographing", "looking in", "hiding", "present"]
SCHEMA = {
    "type": "object", "required": ["summary", "frames"],
    "properties": {
        "summary": {"type": "string"},
        "frames": {"type": "array", "items": {
            "type": "object", "required": ["frame", "description", "objects"],
            "properties": {
                "frame": {"type": "integer"}, "description": {"type": "string"},
                "objects": {"type": "array", "items": {
                    "type": "object", "required": ["kind", "type", "label", "action", "count"],
                    "properties": {
                        "kind": {"type": "string", "enum": KINDS}, "type": {"type": "string"},
                        "label": {"type": "string"}, "action": {"type": "string", "enum": ACTIONS},
                        "count": {"type": "integer"}}}}}}}}}
PROMPT = """You are the vision system of a security drone. The numbered images are frames
from one video, in time order. For every frame, write one short factual description and list
the vehicles, people, animals and hazards (smoke, fire, person down).
Rules:
- Use the SAME label for the same object in every frame, for example "blue pickup truck" or
  "person in red jacket". Describe people only by clothing and what they carry.
- Report only what is visible. If a frame is empty, return an empty objects list.
- "type" is one lowercase word, such as truck, car, van, person, smoke.
- "summary" is one sentence about the whole video."""


def api_key():
    try:
        import streamlit as st
        if "GEMINI_API_KEY" in st.secrets:
            return st.secrets["GEMINI_API_KEY"]
    except Exception:
        pass
    return os.environ.get("GEMINI_API_KEY")


def sample_frames(path, max_frames=12):
    """Evenly spaced frames as [(second, jpeg bytes)]."""
    cap = cv2.VideoCapture(path)
    fps, total = cap.get(cv2.CAP_PROP_FPS) or 25, int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total < 1:
        raise ValueError("This video could not be read. Try an MP4 file.")
    n, out = min(max_frames, total), []
    for i in range(n):
        index = int(i * total / n)
        cap.set(cv2.CAP_PROP_POS_FRAMES, index)
        ok, img = cap.read()
        if not ok:
            continue
        h, w = img.shape[:2]
        scale = min(1, 640 / max(h, w))
        img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        out.append((index / fps, cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()))
    cap.release()
    if not out:
        raise ValueError("No frames could be read from this video.")
    return out


def generate(contents, key, config=None):
    from google import genai
    client, error = genai.Client(api_key=key), None
    for model in [os.environ.get("GEMINI_MODEL"), *MODELS]:
        if model:
            try:
                return client.models.generate_content(model=model, contents=contents, config=config).text
            except Exception as e:
                error = e
    raise RuntimeError(f"Gemini request failed: {error}")


def analyse_video(path, start, zone, key, max_frames=12):
    from google.genai import types
    samples = sample_frames(path, max_frames)
    parts = [PROMPT]
    for i, (_, jpg) in enumerate(samples):
        parts += [f"Frame {i}", types.Part.from_bytes(data=jpg, mime_type="image/jpeg")]
    text = generate(parts, key, {"response_mime_type": "application/json",
                                 "response_json_schema": SCHEMA, "temperature": 0.1})
    return build_result(json.loads(text), samples, start, zone)


def build_result(data, samples, start, zone):
    """Join the model's answer with simulated telemetry. Saved as JSON and reloaded for the demo."""
    frames = []
    for f in data["frames"]:
        if 0 <= f["frame"] < len(samples):
            sec, jpg = samples[f["frame"]]
            frames.append({"ts": (start + timedelta(seconds=sec)).isoformat(), "second": round(sec, 1),
                           "description": f["description"], "objects": f["objects"],
                           "telemetry": {"zone": zone, "x": None, "y": None, "altitude_m": 25, "battery_pct": 80},
                           "image": base64.b64encode(jpg).decode()})
    return {"summary": data["summary"], "frames": frames}


def ask(question, agent, key):
    """Free-form answer, using only what the agent has indexed."""
    log = "\n".join(f"{f['ts'][11:19]} | {f['zone']} | {f['description']}" for f in
                    agent.store.rows("SELECT * FROM frames ORDER BY ts"))
    alerts = "\n".join(f"{a['ts'][11:19]} | {a['severity']} | {a['message']} | {'; '.join(a['reasons'])}"
                       for a in agent.store.alerts())
    return generate("Answer the question using only this drone log. Give times. If the log does not say, "
                    f"say so. Keep it under 80 words.\n\nFRAMES\n{log}\n\nALERTS\n{alerts}\n\nQUESTION: {question}", key)
