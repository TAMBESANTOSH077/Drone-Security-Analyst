import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from agent import Agent, Rules
from detector import detect
from qa import answer
from sim_data import load_day, make_frame


def run(*frames, **kw):
    return Agent(**kw).run([make_frame(*f) for f in frames])


def test_truck_logged_correctly():
    a = run(("12:00", "garage", "Blue Ford F150 parked at the garage"))
    assert a.logs()[0]["log"] == "Blue Ford F150 spotted at garage, 12:00."
    assert a.store.rows("SELECT type FROM objects")[0]["type"] == "truck"


def test_loitering_alert_at_midnight():
    a = run(("00:00", "main gate", "Person standing at the gate"), ("00:01", "main gate", "Person standing at the gate"))
    last = a.store.alerts()[-1]
    assert last["message"] == "Person loitering at main gate, 00:01." and last["severity"] == "high"


def test_same_person_at_noon_is_not_an_alert():
    assert run(("12:00", "main gate", "Person walking"), ("12:01", "main gate", "Person walking")).store.alerts() == []


def test_negation_and_animals_are_ignored():
    assert detect("Gate closed, no people, no vehicles") == []
    assert run(("02:30", "perimeter fence", "Dog walking along the fence, no people")).store.alerts() == []


def test_trusted_guard_at_night():
    assert run(("23:00", "main gate", "Security guard in uniform standing at the gate")).store.alerts() == []


def test_vehicle_entered_twice():
    a = run(("08:00", "main gate", "Blue Ford F150 entering"), ("18:00", "main gate", "Blue Ford F150 entering"))
    assert "Entered twice today" in a.store.alerts()[-1]["reasons"]


def test_memory_links_sightings_in_different_zones():
    a = run(("00:00", "main gate", "Person in black hoodie standing"), ("03:10", "warehouse", "Person in black hoodie standing"))
    assert any("main gate, 00:00" in r for r in a.store.alerts()[-1]["reasons"])


def test_vague_person_is_not_matched_across_zones():
    a = run(("00:00", "main gate", "Person standing"), ("03:10", "warehouse", "Person standing"))
    assert not any("Matches" in r for r in a.store.alerts()[-1]["reasons"])


def test_emergencies_are_critical():
    for text in ("Smoke rising from the roof", "Person climbing the fence at night"):
        assert run(("23:30", "perimeter fence", text)).store.alerts()[-1]["severity"] == "critical"


def test_repeated_frames_do_not_spam():
    a = run(*[(f"16:{m}", "warehouse", "Smoke rising from the roof") for m in range(30, 40)])
    assert len(a.store.alerts()) == 1


def test_low_battery():
    a = Agent().run([make_frame("10:00", "office", "Office clear", 12)])
    assert "battery low" in a.store.alerts()[0]["message"]


def test_query_by_object_and_time():
    s = Agent().run(load_day()).store
    assert len(s.search("truck")) == 6
    assert [r["ts"][11:16] for r in s.search("person", "00:00", "00:03")] == ["00:00", "00:01", "00:03"]


def test_rules_can_be_changed():
    f = [("21:00", "main gate", "Person standing")]
    assert run(*f).store.alerts() == []
    assert run(*f, rules=Rules(night_start=20)).store.alerts()


def test_questions():
    a = Agent().run(load_day())
    assert "2 entries" in answer("How many times did the blue Ford F150 enter?", a)
    assert "blue Ford F150" in answer("What objects were in the video?", a)
    assert "CRITICAL" in answer("Any alerts?", a)
    assert "23:15" in answer("Was any person at the fence after 22:00?", a)
