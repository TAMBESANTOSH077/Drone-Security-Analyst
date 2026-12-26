"""Answers questions from the index. Works with no API key; vlm.py adds free-form answers."""
import re

from sim_data import ZONES

WORDS = ["truck", "van", "sedan", "suv", "vehicle", "guard", "worker", "person", "smoke", "fire", "animal"]
ALIASES = {"people": "person", "anyone": "person", "someone": "person", "dog": "animal", "vehicles": "vehicle", "car": "vehicle", "cars": "vehicle"}


def label_text(label, count=1):
    return label if count == 1 else f"{count} people"


def answer(question, agent):
    q, store = question.lower(), agent.store
    zone = next((z for z in ZONES if z in q or (z == "main gate" and "gate" in q)
                 or (z == "perimeter fence" and "fence" in q)), None)
    times = [f"{int(h):02d}:{m}" for h, m in re.findall(r"\b(\d{1,2}):(\d{2})\b", q)]
    start, end = "00:00", "23:59"
    if len(times) >= 2:
        start, end = times[0], times[1]
    elif times and "after" in q:
        start = times[0]
    elif times and "before" in q:
        end = times[0]
    elif times:
        start = end = times[0]

    alerts = [a for a in store.alerts() if start <= a["ts"][11:16] <= end and (not zone or a["zone"] == zone)]
    labels = [r["label"] for r in store.rows("SELECT DISTINCT label FROM objects")]
    target = next((l for l in sorted(labels, key=len, reverse=True) if " " in l and l.lower() in q), None)
    if not target:
        target = next((w for w in WORDS if re.search(rf"\b{w}s?\b", q)), None) or \
                 next((v for k, v in ALIASES.items() if re.search(rf"\b{k}\b", q)), None)

    if re.search(r"alert|threat|danger|incident|wrong|suspicious|attention", q):
        if target:
            alerts = [a for a in alerts if target.lower() in a["label"].lower()]
        latest = {a["incident"]: a for a in alerts}
        if not latest:
            return "No alerts match that."
        ranked = sorted(latest.values(), key=lambda a: -a["score"])
        return f"{len(ranked)} incidents, most serious first:\n" + "\n".join(
            f"- **{a['severity'].upper()}**: {a['message']} {'; '.join(a['reasons'])}." for a in ranked)

    if not target and re.search(r"what objects|which objects|objects|what did you see|what was", q):
        found = {}
        for r in store.rows("SELECT * FROM objects ORDER BY ts"):
            if start <= r["ts"][11:16] <= end and (not zone or r["zone"] == zone):
                found.setdefault(label_text(r["label"], r["count"]), []).append(r["ts"][11:16])
        return "Objects seen:\n" + "\n".join(f"- {k} ({', '.join(v)})" for k, v in found.items()) if found \
            else "Nothing was seen there in that period."

    if target:
        if re.search(r"how many times|how often|enter", q):
            like = f"%{target.lower()}%"
            rows = store.rows("SELECT ts,label FROM objects WHERE action='entering' AND "
                              "(lower(label) LIKE ? OR type LIKE ? OR kind LIKE ?) ORDER BY ts", (like,) * 3)
            rows = [r for r in rows if start <= r["ts"][11:16] <= end]
            return f"{len(rows)} entries by {target}: " + ", ".join(
                f"{r['label']} at {r['ts'][11:16]}" for r in rows) + "." if rows else f"No {target} entered."
        rows = store.search(target, start, end, zone)
        if not rows:
            return f"No {target} seen there in that period."
        return f"{target.capitalize()} seen in {len(rows)} frame{'s' * (len(rows) != 1)}:\n" + "\n".join(
            f"- {r['ts'][11:16]}, {r['zone']}: {r['description']}" for r in rows)

    if zone or times:
        rows = store.search("", start, end, zone)
        return "\n".join(f"- {r['ts'][11:16]}, {r['zone']}: {r['description']}" for r in rows) or "No frames match."
    return ("I can answer about objects, places, times and alerts. "
            "Try: *What objects were seen?* or *Who was at the main gate after 22:00?*")


def summary(agent):
    """One sentence, built from the index."""
    s = agent.store
    vehicles = s.rows("SELECT COUNT(DISTINCT label) n FROM objects WHERE kind='vehicle'")[0]["n"]
    incidents = {a["incident"]: a for a in s.alerts() if a["severity"] != "info"}
    text = f"The agent saw {vehicles} different vehicle{'s' * (vehicles != 1)} and opened {len(incidents)} incident{'s' * (len(incidents) != 1)}"
    if incidents:
        top = max(incidents.values(), key=lambda a: a["score"])
        text += f", the most serious being: {top['message'][0].lower()}{top['message'][1:]}"
        return text
    return text + "."
