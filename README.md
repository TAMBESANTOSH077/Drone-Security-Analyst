# Drone Security Analyst Agent

An AI agent that watches a property through a docked drone. It reads each frame with the drone's telemetry, remembers what it has seen, and raises alerts that explain why they fired and what the drone should do next.

**Live app:** ADD-YOUR-STREAMLIT-LINK-HERE

## What it does

- **Detects** vehicles, people, animals and hazards such as smoke and fire
- **Remembers** sightings, so it knows who stayed, who came back and from where
- **Scores** evidence about the same object from 0 to 100, instead of sending one alert per frame
- **Alerts** with a severity, a reason and a recommended next step
- **Indexes** every frame in SQLite, searchable by time, object or zone
- **Answers** questions such as "How many times did the blue Ford F150 enter?"

## How it works

```mermaid
flowchart LR
    A[Text frames] --> C[Detector]
    B[Real video] --> D[Gemini vision model]
    T[Telemetry] --> E
    C --> E[Agent: memory and threat score]
    D --> E
    E --> F[Alerts]
    E --> G[(SQLite index)]
    F --> H[Streamlit dashboard]
    G --> H
```

| Score | Severity |
|---|---|
| 80 to 100 | Critical |
| 55 to 79 | High |
| 25 to 54 | Medium |
| Below 25 | Info |

Night hours, loitering time and restricted zones can be changed in the sidebar.

## Example output

```
Log:    Blue Ford F150 spotted at garage, 12:00.
Alert:  Person in black hoodie loitering at main gate, 00:01.
Why:    Present at night (00:01); In the same zone for 1 min.
Next:   Descend for a closer look and play a voice warning.
```

On the simulated day with default rules, the agent opens 13 separate incidents with memory off and 9 with memory on.

## Run it

Python 3.12 is recommended.

```
git clone https://github.com/TAMBESANTOSH077/Drone-Security-Analyst.git
cd Drone-Security-Analyst
pip install -r requirements.txt
python -m streamlit run app.py
```

The simulated day works without an API key.

### Real video (optional)

1. Create a key in [Google AI Studio](https://aistudio.google.com/apikey).
2. Create `.streamlit/secrets.toml` containing `GEMINI_API_KEY = "your-key"`.
3. Never commit that file. `.gitignore` already excludes it.

To show a result without calling the API, click **Download this analysis** in the app and save the file as `data/video_demo.json`.

## Tests

```
python -m pytest
```

The 15 tests cover logging, alerts, memory, search, questions and the video pipeline. The video test uses a fake model reply, so it does not measure the accuracy of the vision model.

## Files

| File | Job |
|---|---|
| `app.py` | Dashboard |
| `agent.py` | Memory, threat score, alerts and next steps |
| `detector.py` | Turns a text frame into objects |
| `vlm.py` | Samples video frames and calls the vision model |
| `store.py` | SQLite index |
| `qa.py` | Questions and summary |
| `sim_data.py` | Simulated frames and telemetry |
| `tests/` | Test cases |

## Limitations

- People are matched by clothing description, so two people dressed alike can be confused.
- Score values were set by hand and are not tuned on real incidents.
- Telemetry is simulated, and the index lasts only for the current session.

## Built with

Python, Streamlit, SQLite, OpenCV and Gemini. Claude was used to write the first version of the code and tests.
