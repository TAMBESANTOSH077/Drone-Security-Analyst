# Drone Security Analyst Agent

## Run it
```
python -m venv .venv
.venv\Scripts\activate          (Windows)
source .venv/bin/activate       (Mac or Linux)
pip install -r requirements.txt
streamlit run app.py
```
Tests: `python -m pytest`

## Turn on real video analysis
1. Create a key at https://aistudio.google.com/apikey
2. Create `.streamlit/secrets.toml` containing: `GEMINI_API_KEY = "your-key"`
3. Never upload that file to GitHub. `.gitignore` already excludes it.

After analysing a video, click **Download this analysis** and save the file as
`data/video_demo.json`. The app then opens with that result, with no API call.

## Files, in reading order
| File | Job |
|---|---|
| `sim_data.py` | Text frames and telemetry for one simulated day |
| `detector.py` | Text frame to objects (vehicle, person, hazard) |
| `agent.py` | Memory, threat score, alerts and next steps |
| `store.py` | SQLite index of frames, objects and alerts |
| `qa.py` | Answers questions and writes the summary |
| `vlm.py` | Real video: frame sampling and the Gemini vision model |
| `app.py` | Dashboard |
| `tests/` | Test cases |
