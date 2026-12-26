"""The agent: detect -> remember -> score -> alert.

Main idea: instead of one alert per rule per frame, evidence about the same
object adds up to one threat score. An incident is raised again only when new
evidence appears, and every alert says why it fired and what the drone should do.
"""
from collections import defaultdict
from dataclasses import dataclass, field

from detector import detect
from store import Store


@dataclass
class Rules:
    night_start: int = 22
    night_end: int = 5
    loiter_night_min: float = 1
    loiter_day_min: float = 5
    restricted: set = field(default_factory=lambda: {"warehouse", "perimeter fence"})
    trusted: set = field(default_factory=lambda: {"security guard in uniform", "worker in orange vest",
                                                  "white delivery van"})
    low_battery: int = 20
    alert_score: int = 25

    def is_night(self, ts):
        if self.night_start > self.night_end:
            return ts.hour >= self.night_start or ts.hour < self.night_end
        return self.night_start <= ts.hour < self.night_end


POINTS = {"hazard": 90, "break-in": 70, "night": 30, "loitering": 30, "restricted": 30,
          "suspicious": 25, "returned": 25, "battery": 30, "repeat entry": 10}
RECOMMEND = [  # first matching signal decides the drone's next step
    ("hazard", "Hover at a safe distance, stream live video and call emergency services."),
    ("break-in", "Track the intruder, switch on the spotlight and call on-site security now."),
    ("battery", "Return to dock, recharge, then resume the patrol."),
    ("returned", "Follow and keep in view; share both sightings with security."),
    ("loitering", "Descend for a closer look and play a voice warning."),
    ("suspicious", "Record close-up footage and ask security to check."),
    ("restricted", "Hold position and confirm whether this is authorised."),
    ("night", "Hold position and watch for two more minutes."),
    ("repeat entry", "No action needed. Logged for the daily report."),
]
SCENE_GAP_MIN = 15  # a longer gap means it is a new sighting, not the same one


def severity(score):
    return "critical" if score >= 80 else "high" if score >= 55 else "medium" if score >= 25 else "info"


class Agent:
    def __init__(self, rules=None, use_memory=True):
        self.rules, self.use_memory = rules or Rules(), use_memory
        self.store = Store()
        self.sightings = defaultdict(list)   # label -> [(ts, zone, action)]
        self.incidents = {}                  # (label, zone) -> open incident
        self.flagged = defaultdict(set)      # label -> zones where it raised an alert
        self.next_incident = 1

    def run(self, frames):
        for f in sorted(frames, key=lambda f: f["ts"]):
            self.process(f)
        return self

    def process(self, frame):
        """Handle one frame as it arrives. Returns the alerts it raised."""
        objects = frame["objects"] if "objects" in frame else detect(frame["description"])
        fid = self.store.add_frame(frame, objects)
        raised = []
        for obj in objects:
            signals = self.signals(obj, frame)
            self.sightings[obj["label"]].append((frame["ts"], frame["telemetry"]["zone"], obj["action"]))
            raised += self.raise_alert(obj["label"], signals, frame, fid)
        battery = frame["telemetry"]["battery_pct"]
        if battery is not None and battery < self.rules.low_battery:
            raised += self.raise_alert("drone", {"battery": f"Battery is at {battery}%"}, frame, fid)
        return raised

    def signals(self, obj, frame):
        """All the evidence about one object: {signal: plain-English reason}."""
        r, ts, zone = self.rules, frame["ts"], frame["telemetry"]["zone"]
        label, action, out = obj["label"], obj["action"], {}
        if obj["kind"] == "hazard":
            return {"hazard": f"{label.capitalize()} detected"}
        if obj["kind"] == "animal":
            return {}
        if action in ("climbing", "breaking in"):
            out["break-in"] = f"Seen {action}"
        if action in ("photographing", "looking in", "hiding"):
            out["suspicious"] = f"Suspicious behaviour: {action}"
        history = self.sightings[label] if self.use_memory else []
        if label not in r.trusted:
            night = r.is_night(ts)
            if night and (obj["kind"] == "person" or zone in r.restricted):
                out["night"] = f"Present at night ({ts:%H:%M})"
            if zone in r.restricted:
                out["restricted"] = f"{zone.capitalize()} is a restricted zone"
            if obj["kind"] == "person":
                since = self.here_since(history, ts, zone)
                limit = r.loiter_night_min if night else r.loiter_day_min
                stayed = (ts - since).total_seconds() / 60
                if action == "loitering" or (since < ts and stayed >= limit):
                    out["loitering"] = f"In the same zone for {stayed:.0f} min" if stayed else "Loitering"
            # Only a specific description can be matched later. Plain "person" could be anyone.
            if self.use_memory and " " in label:
                before = [s for s in history if (ts - s[0]).total_seconds() > SCENE_GAP_MIN * 60]
                if before and self.flagged[label]:
                    t, z, _ = before[-1]
                    out["returned"] = f"Matches the one flagged earlier (last seen {z}, {t:%H:%M})"
        if obj["kind"] == "vehicle" and action == "entering":
            entries = 1 + sum(a == "entering" for _, _, a in history)
            if entries > 1:
                times = {2: "twice", 3: "three times"}.get(entries, f"{entries} times")
                out["repeat entry"] = f"Entered {times} today"
        return out

    @staticmethod
    def here_since(history, ts, zone):
        """Start of the current unbroken stay in this zone."""
        since = ts
        for t, z, _ in reversed(history):
            if z != zone or (since - t).total_seconds() > SCENE_GAP_MIN * 60:
                break
            since = t
        return since

    def raise_alert(self, label, signals, frame, fid):
        ts, zone = frame["ts"], frame["telemetry"]["zone"]
        score = sum(POINTS[s] for s in signals)
        if score < self.rules.alert_score and "repeat entry" not in signals:
            return []
        key, inc = (label, zone), None
        if self.use_memory:
            inc = self.incidents.get(key)
            if inc and (ts - inc["last"]).total_seconds() > SCENE_GAP_MIN * 60:
                inc = None
        if inc:
            inc["last"] = ts
            if set(signals) <= set(inc["signals"]):
                return []  # nothing new, so do not repeat the alert
            inc["signals"].update(signals)
        else:
            inc = {"id": self.next_incident, "signals": dict(signals), "last": ts}
            self.incidents[key] = inc
            self.next_incident += 1
        signals = inc["signals"]
        score = min(100, sum(POINTS[s] for s in signals))
        if severity(score) != "info":
            self.flagged[label].add(zone)
        alert = {"incident": inc["id"], "frame_id": fid, "ts": ts, "zone": zone, "label": label,
                 "score": score, "severity": severity(score), "reasons": list(signals.values()),
                 "message": self.message(label, signals, zone, ts),
                 "action": next(text for s, text in RECOMMEND if s in signals)}
        self.store.add_alert(alert)
        return [alert]

    @staticmethod
    def message(label, signals, zone, ts):
        who = label[0].upper() + label[1:]
        if "battery" in signals:
            return f"Drone battery low near {zone}, {ts:%H:%M}."
        if "repeat entry" in signals and len(signals) == 1:
            return f"{who} {signals['repeat entry'].lower()}, {ts:%H:%M}."
        what = ("detected" if "hazard" in signals else "intruding" if "break-in" in signals
                else "loitering" if "loitering" in signals else "acting suspiciously" if "suspicious" in signals
                else "came back" if "returned" in signals else "present")
        return f"{who} {what} at {zone}, {ts:%H:%M}."

    def logs(self):
        rows = self.store.rows("SELECT * FROM objects ORDER BY ts, rowid")
        out = []
        for r in rows:
            who = f"{r['count']} people" if r["count"] > 1 else r["label"][0].upper() + r["label"][1:]
            out.append({"time": r["ts"][11:16], "frame": r["frame_id"], "zone": r["zone"], "label": r["label"],
                        "action": r["action"], "log": f"{who} spotted at {r['zone']}, {r['ts'][11:16]}."})
        return out
