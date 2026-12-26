"""Dashboard. Run with: streamlit run app.py"""
import base64
import json
import os
import tempfile
import time
from datetime import datetime
from datetime import time as clock
from pathlib import Path

import pandas as pd
import streamlit as st

import qa
import vlm
from agent import Agent, Rules
from sim_data import DAY, ZONES, load_day, make_frame

st.set_page_config(page_title="Drone Security Analyst", page_icon=":material/security:", layout="wide")
DEMO = Path(__file__).parent / "data" / "video_demo.json"
COLOUR = {"critical": "red", "high": "orange", "medium": "blue", "info": "gray"}
HEX = {"critical": "#FF5C5C", "high": "#F5A524", "medium": "#5AA9FF", "info": "#8FA0AA"}
state = st.session_state
state.setdefault("extra", [])
state.setdefault("chat", [])
if "video" not in state:
    state.video = json.loads(DEMO.read_text()) if DEMO.exists() else None


def load_video_frames(video):
    return [{**f, "ts": datetime.fromisoformat(f["ts"])} for f in video["frames"]]


def site_map(frame, live):
    """Property map: zones, active alerts and the drone."""
    shapes = ""
    for name, (x, y) in ZONES.items():
        hot = live.get(name)
        c = HEX[hot] if hot else "#3B4C57"
        shapes += (f'<circle cx="{x * 4}" cy="{y * 2.6 + 8}" r="{13 if hot else 9}" fill="{c}" fill-opacity=".3" stroke="{c}" stroke-width="2"/>'
                   f'<text x="{x * 4}" y="{y * 2.6 + 36}" fill="#C6D1D7" font-size="12" text-anchor="middle" font-family="sans-serif">{name}</text>')
    t = frame["telemetry"]
    dx, dy = t["x"] * 4 + 20, t["y"] * 2.6 - 6
    drone = (f'<g stroke="#4FB3A5" stroke-width="2.5" fill="none"><path d="M{dx - 8} {dy - 6}L{dx + 8} {dy + 6}M{dx + 8} {dy - 6}L{dx - 8} {dy + 6}"/>'
             + "".join(f'<circle cx="{dx + a}" cy="{dy + b}" r="4"/>' for a in (-9, 9) for b in (-7, 7)) + "</g>")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 270" width="840" height="540"><rect width="420" height="270" rx="8" fill="#18222A"/>'
            f'<rect x="16" y="14" width="388" height="242" rx="4" fill="none" stroke="#3B4C57" stroke-dasharray="5 5"/>{shapes}{drone}</svg>')


# ---------- Sidebar: source and rules ----------
with st.sidebar:
    st.title("Drone Security Analyst")
    source = st.radio("Source", ["Simulated day", "Real video"])
    st.subheader("Alert rules")
    night = st.slider("Night starts at", 18, 23, 22, format="%d:00")
    morning = st.slider("Night ends at", 3, 8, 5, format="%d:00")
    ln = st.number_input("Loitering at night (minutes)", 0.0, 30.0, 1.0, 0.5)
    ld = st.number_input("Loitering by day (minutes)", 0.0, 60.0, 5.0, 0.5)
    restricted = st.multiselect("Restricted zones", list(ZONES), ["warehouse", "perimeter fence"])
    st.caption("Change a rule and the whole day is analysed again.")
rules = Rules(night_start=night, night_end=morning, loiter_night_min=ln, loiter_day_min=ld, restricted=set(restricted))
key = vlm.api_key()

# ---------- Real video: upload and analyse ----------
if source == "Real video":
    with st.expander("Analyse a video", expanded=state.video is None):
        if not key:
            st.info("Live video analysis needs a Gemini API key in the app secrets. See README.md.")
        up = st.file_uploader("Video, up to 50 MB", type=["mp4", "mov", "avi", "webm"])
        c1, c2 = st.columns(2)
        vzone = c1.selectbox("Camera location", list(ZONES))
        vtime = c2.time_input("Recording start time", clock(23, 30))
        if st.button("Analyse video", type="primary", disabled=not (up and key)):
            with tempfile.NamedTemporaryFile(suffix=Path(up.name).suffix, delete=False) as tmp:
                tmp.write(up.getbuffer())
            try:
                with st.spinner("Reading frames and describing them"):
                    state.video = vlm.analyse_video(tmp.name, datetime.fromisoformat(f"{DAY}T{vtime:%H:%M}"), vzone, key)
                state.chat = []
                st.rerun()
            except Exception as e:
                st.error(f"The video could not be analysed. {e}")
            finally:
                os.unlink(tmp.name)
        if state.video:
            st.download_button("Download this analysis (video_demo.json)", json.dumps(state.video), "video_demo.json")
    if not state.video:
        st.info("No video analysed yet. Upload one above, or choose Simulated day in the sidebar.")
        st.stop()
    frames = load_video_frames(state.video)
    if not frames:
        st.warning("The model returned no frames for this video. Try another one.")
        st.stop()
else:
    frames = load_day() + state.extra
frames.sort(key=lambda f: f["ts"])

# ---------- Replay position ----------
if state.get("source") != source or state.get("total") != len(frames):
    state.update(source=source, total=len(frames), pos=len(frames), playing=False)
if state.playing and state.pos < len(frames):
    state.pos += 1
else:
    state.playing = False
agent = Agent(rules).run(frames[:state.pos])
alerts, now = agent.store.alerts(), frames[state.pos - 1]
latest = {}
for a in alerts:
    latest[a["incident"]] = a
threats = [a for a in latest.values() if a["severity"] != "info"]
stamp = "%H:%M:%S" if source == "Real video" else "%H:%M"

st.markdown(f"#### {qa.summary(agent)}")
if source == "Real video":
    st.write(state.video["summary"])
m = st.columns(4)
m[0].metric("Frames indexed", state.pos)
m[1].metric("Objects logged", len(agent.logs()))
m[2].metric("Open incidents", len(threats))
m[3].metric("Critical", sum(a["severity"] == "critical" for a in threats))


def alert_card(a):
    with st.container(border=True):
        st.markdown(f":{COLOUR[a['severity']]}-badge[{a['severity'].upper()} {a['score']}] **{a['message']}**")
        st.markdown("Why: " + "; ".join(a["reasons"]) + ".")
        st.markdown(f"Next step: {a['action']}")
        steps = [x for x in alerts if x["incident"] == a["incident"]]
        if steps:
            st.caption(("Escalated: " if len(steps) > 1 else "Raised: ") + " → ".join(f"{x['ts'][11:16]} {x['severity']} ({x['score']})" for x in steps))


live, alert_tab, index, ask, how = st.tabs(["Live view", "Alerts", "Logs and index", "Ask the agent", "How it works"])

with live:
    b1, b2 = st.columns([1, 5], vertical_alignment="bottom")
    if b1.button("Pause" if state.playing else "Play", type="primary", width="stretch"):
        state.playing = not state.playing
        if state.playing and state.pos >= len(frames):
            state.pos = 1
        st.rerun()
    if len(frames) > 1:
        b2.slider("Frame", 1, len(frames), key="pos")
    left, right = st.columns([3, 2])
    with left:
        if now.get("image"):
            st.image(base64.b64decode(now["image"]), width="stretch")
        elif now["telemetry"]["x"] is not None:
            hot = {a["zone"]: a["severity"] for a in threats
                   if (now["ts"] - datetime.fromisoformat(a["ts"])).total_seconds() <= 900}
            st.image(site_map(now, hot), width="stretch")
        t = now["telemetry"]
        st.markdown(f"**{now['ts'].strftime(stamp)}, {t['zone']}**: {now['description']}")
        st.caption(f"Telemetry (simulated): altitude {t['altitude_m']} m, battery {t['battery_pct']}%")
    with right:
        st.markdown("**Latest alerts**")
        for a in sorted(latest.values(), key=lambda a: a["ts"], reverse=True)[:3]:
            alert_card(a)
        if not latest:
            st.write("No alerts so far.")
    if source == "Simulated day":
        with st.form("inject", border=True):
            st.markdown("**Test the agent with your own frame**")
            f1, f2, f3 = st.columns([1, 1, 3])
            ftime = f1.time_input("Time", clock(1, 30))
            fzone = f2.selectbox("Zone", list(ZONES))
            ftext = f3.text_input("What the camera sees", "Person in black hoodie hiding near the wall")
            if st.form_submit_button("Send frame") and ftext.strip():
                state.extra.append(make_frame(f"{ftime:%H:%M}", fzone, ftext.strip()))
                st.rerun()
        if state.extra:
            for x in state.extra:
                got = [a for a in alerts if a["frame_id"] == frames.index(x) + 1]
                st.write(f"{x['ts']:%H:%M}, {x['telemetry']['zone']}: {x['description']}. "
                         + (f"**{got[-1]['severity'].upper()}: {got[-1]['message']}**" if got else "No new alert."))
            if st.button("Remove my frames"):
                state.extra = []
                st.rerun()

with alert_tab:
    order = st.segmented_control("Sort by", ["Most serious", "Newest"], default="Most serious")
    field = "ts" if order == "Newest" else "score"
    for a in sorted(latest.values(), key=lambda a: a[field], reverse=True):
        alert_card(a)
    if not latest:
        st.write("No alerts.")

with index:
    c = st.columns([2, 1, 1, 1])
    text = c[0].text_input("Object", placeholder="truck, person, blue Ford, smoke")
    zone = c[1].selectbox("Zone", ["All", *ZONES])
    start, end = c[2].time_input("From", clock(0, 0)), c[3].time_input("To", clock(23, 59))
    found = agent.store.search(text.strip(), f"{start:%H:%M}", f"{end:%H:%M}", None if zone == "All" else zone)
    st.markdown(f"**{len(found)} matching frames**")
    if found:
        st.dataframe(pd.DataFrame([{"Frame": r["id"], "Time": r["ts"][11:19], "Zone": r["zone"],
                                    "Description": r["description"]} for r in found]), hide_index=True, width="stretch")
    ids = {r["id"] for r in found}
    logs = [r for r in agent.logs() if r["frame"] in ids]
    st.markdown("**Object log for these frames**")
    if logs:
        st.dataframe(pd.DataFrame([{"Time": r["time"], "Log": r["log"], "Action": r["action"], "Frame": r["frame"]}
                                   for r in logs]), hide_index=True, width="stretch")
    else:
        st.write("No objects in these frames.")

with ask:
    st.caption("Answers come from Gemini, using only the indexed log." if key else "Answers come straight from the index.")
    if state.pos < len(frames):
        st.caption(f"The replay is at {now['ts']:%H:%M}, so later frames are not known yet.")
    picks = st.columns(3)
    question = None
    for col, example in zip(picks, ["What objects were in the video?", "Show all truck events",
                                    "What were the most serious alerts?"]):
        if col.button(example, width="stretch"):
            question = example
    with st.form("ask", clear_on_submit=True, border=False):
        typed = st.text_input("Your question", placeholder="Who was at the main gate after 22:00?")
        if st.form_submit_button("Ask") and typed.strip():
            question = typed.strip()
    if question:
        try:
            reply = vlm.ask(question, agent, key) if key else qa.answer(question, agent)
        except Exception:
            reply = qa.answer(question, agent)  # model unavailable, use the index
        state.chat.insert(0, (question, reply))
    for q, r in state.chat:
        with st.container(border=True):
            st.markdown(f"**{q}**")
            st.markdown(r)

with how:
    base = Agent(rules, use_memory=False).run(frames[:state.pos])
    st.markdown("""
1. **Read**: each frame is joined with the drone's telemetry for the same moment.
2. **Detect**: text frames use a small parser. Real video uses a vision model. Both give the same structured objects.
3. **Remember**: every sighting is kept, so the agent knows who came back, how often and from where.
4. **Score**: evidence about one object adds up to a threat score from 0 to 100.
5. **Alert**: an incident is raised again only when there is new evidence, with a reason and a next step for the drone.
6. **Index**: frames, objects and alerts are stored in SQLite and can be searched by time, object or zone.
""")
    st.markdown("**Does memory help?** The same frames and rules, with memory off and on:")
    c = st.columns(3)
    c[0].metric("Separate incidents, memory off", len({a["incident"] for a in base.store.alerts()}))
    c[1].metric("Separate incidents, memory on", len(latest))
    linked = sum(any("Matches" in r or "same zone" in r for r in a["reasons"]) for a in latest.values())
    c[2].metric("Incidents that needed memory to explain", linked)
    st.caption("People are matched by clothing description only, so two people dressed alike would be linked by mistake.")

if state.playing:
    time.sleep(1.2)
    st.rerun()
