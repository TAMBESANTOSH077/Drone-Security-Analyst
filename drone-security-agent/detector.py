"""Turns a text frame into structured objects. No API needed.

Every object looks like:
  {"kind": "vehicle", "type": "truck", "label": "blue Ford F150",
   "action": "entering", "count": 1}
A real video goes through vlm.py instead, which returns the same shape.
"""
import re

COLOURS = "black|white|blue|red|green|grey|gray|silver|yellow|orange|brown"
MODELS = {"ford f150": "truck", "ford f-150": "truck", "toyota hilux": "truck",
          "mahindra thar": "suv", "tata ace": "truck", "honda city": "sedan"}
PRETTY = {"ford f150": "Ford F150", "ford f-150": "Ford F150", "toyota hilux": "Toyota Hilux",
          "mahindra thar": "Mahindra Thar", "tata ace": "Tata Ace", "honda city": "Honda City"}
TYPES = "pickup truck|truck|delivery van|van|sedan|suv|car|motorcycle|bike|bus"
VEHICLE = re.compile(rf"\b(?:({COLOURS})\s+)?({'|'.join(MODELS)}|{TYPES})\b", re.I)
PERSON = re.compile(
    r"\b(?:(two|three|four|five|\d+)\s+)?"
    r"(security guard|guard|person|people|persons|man|men|woman|women|worker|workers|intruder|someone)\b"
    rf"(?:\s+(?:in|wearing)\s+(?:an?\s+)?((?:(?:{COLOURS})\s+)?(?:hoodie|jacket|vest|uniform|shirt|coat|mask)))?", re.I)
HAZARDS = {"smoke": "smoke", "fire": "fire", "flames": "fire",
           "lying on the ground": "person down", "collapsed": "person down"}
ACTIONS = [  # first match wins, so the serious ones come first
    ("climbing", r"climb|jumping over|scal(?:e|ing)"), ("breaking in", r"break|forc|cutting|smash|pry"),
    ("photographing", r"photo|filming"), ("looking in", r"looking over|peering|looking into"),
    ("hiding", r"hiding|crouch"), ("entering", r"enter|arriv"), ("leaving", r"leav|exit|driving away"),
    ("working", r"unload|loading boxes|repair|opening|closing"), ("parked", r"park|stopped"),
    ("loitering", r"loiter"), ("standing", r"stand|waiting"), ("walking", r"walk|running")]
NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5}


def action_of(clause):
    return next((name for name, rx in ACTIONS if re.search(rx, clause, re.I)), "present")


def detect(description):
    objects = []
    for clause in re.split(r"[,.;]|\band\b", description):
        # "no people" and "without a car" must not count as a detection
        clause = re.sub(r"\b(?:no|not|without)\b.*", "", clause, flags=re.I)
        if not clause.strip():
            continue
        action = action_of(clause)
        for m in VEHICLE.finditer(clause):
            colour, name = (m[1] or "").lower().replace("gray", "grey"), m[2].lower()
            vtype = MODELS.get(name) or name.replace("delivery ", "").replace("pickup ", "")
            objects.append({"kind": "vehicle", "type": vtype, "count": 1, "action": action,
                            "label": f"{colour} {PRETTY.get(name, name)}".strip()})
        for m in PERSON.finditer(clause):
            n = (m[1] or "1").lower()
            count = NUMBERS.get(n) or int(n)
            noun = m[2].lower()
            role = "security guard" if "guard" in noun else "worker" if "worker" in noun else "person"
            if noun in ("people", "persons", "men", "women", "workers") and count == 1:
                count = 2
            label = f"{role} in {m[3].lower()}" if m[3] else role
            objects.append({"kind": "person", "type": role, "count": count, "action": action, "label": label})
        for word, name in HAZARDS.items():
            if re.search(rf"\b{word}\b", clause, re.I) and not any(o["label"] == name for o in objects):
                objects.append({"kind": "hazard", "type": name, "count": 1, "action": "present", "label": name})
        if re.search(r"\b(dog|cat|cow|animal)\b", clause, re.I):
            objects.append({"kind": "animal", "type": "animal", "count": 1, "action": action, "label": "animal"})
    return objects
