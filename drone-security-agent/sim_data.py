"""Simulated day: text frames plus drone telemetry, joined by timestamp."""
from datetime import datetime

DAY = "2026-12-24"

# Map position of each zone, in metres from the dock.
ZONES = {
    "main gate": (50, 10), "garage": (20, 35), "parking lot": (75, 35),
    "warehouse": (28, 70), "perimeter fence": (85, 82), "office": (52, 52),
}

# time, zone, what the camera sees
SCRIPT = [
    ("00:00", "main gate", "Person in black hoodie standing at the gate"),
    ("00:01", "main gate", "Person in black hoodie still standing at the gate"),
    ("00:03", "main gate", "Person in black hoodie looking over the gate"),
    ("00:06", "main gate", "Gate closed, no people, no vehicles"),
    ("02:30", "perimeter fence", "Dog walking along the fence, no people"),
    ("03:10", "warehouse", "Person in black hoodie standing near the warehouse door"),
    ("03:14", "warehouse", "Warehouse door closed, no movement"),
    ("06:30", "main gate", "Security guard in uniform opening the gate"),
    ("08:15", "main gate", "Blue Ford F150 entering through the gate"),
    ("08:17", "garage", "Blue Ford F150 parked at the garage"),
    ("09:05", "main gate", "White delivery van entering through the gate"),
    ("09:12", "warehouse", "White delivery van parked at the loading bay, worker in orange vest unloading boxes"),
    ("09:40", "main gate", "White delivery van leaving through the gate"),
    ("12:00", "garage", "Blue Ford F150 parked at the garage"),
    ("12:45", "main gate", "Blue Ford F150 leaving through the gate"),
    ("14:20", "parking lot", "Red sedan parked, two people walking towards the office"),
    ("15:05", "perimeter fence", "Grey sedan parked outside the fence, person in green jacket taking photos of the fence"),
    ("15:11", "perimeter fence", "Grey sedan parked outside the fence, person in green jacket taking photos of the fence"),
    ("15:16", "perimeter fence", "Fence line clear, no vehicles"),
    ("16:30", "warehouse", "Smoke rising from the warehouse roof"),
    ("16:32", "warehouse", "Smoke rising from the warehouse roof, worker in orange vest walking with an extinguisher"),
    ("16:50", "warehouse", "Warehouse roof clear, no smoke"),
    ("18:10", "main gate", "Blue Ford F150 entering through the gate"),
    ("18:12", "garage", "Blue Ford F150 parked at the garage"),
    ("19:30", "main gate", "Red sedan leaving through the gate"),
    ("21:45", "main gate", "Security guard in uniform closing the gate"),
    ("23:10", "perimeter fence", "Grey sedan parked outside the fence with headlights off"),
    ("23:15", "perimeter fence", "Person in green jacket climbing the fence"),
    ("23:18", "perimeter fence", "Fence line clear, no people"),
]
BATTERY = {"16:50": 17}  # a long hover over the smoke drains the battery


def make_frame(time, zone, text, battery=None):
    """Join one text frame with the telemetry for the same moment."""
    ts = datetime.fromisoformat(f"{DAY}T{time}")
    x, y = ZONES.get(zone, (50, 50))
    if battery is None:
        battery = 96 - (ts.minute * 7) % 40
    telemetry = {"zone": zone, "x": x, "y": y,
                 "altitude_m": 18 if ts.hour >= 22 or ts.hour < 5 else 30,
                 "battery_pct": battery}
    return {"ts": ts, "description": text, "telemetry": telemetry}


def load_day():
    return [make_frame(t, z, d, BATTERY.get(t)) for t, z, d in SCRIPT]
