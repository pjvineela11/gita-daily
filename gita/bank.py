"""Databank loading and the 'what do we post today' decision."""
import csv
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "data" / "state.json"


def config():
    return json.loads((ROOT / "config.json").read_text("utf-8"))


def verses():
    with open(ROOT / "data" / "verses.csv", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def assets(kind):
    return json.loads((ROOT / "assets" / f"{kind}.json").read_text("utf-8"))


def load_state():
    return json.loads(STATE.read_text("utf-8")) if STATE.exists() else {"days": {}}


def save_state(state):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1, ensure_ascii=False) + "\n", "utf-8")
    tmp.replace(STATE)


def _fresh(options, history, rng):
    """Pick at random from the options used least recently (never used comes first)."""
    last = {name: i for i, name in enumerate(history)}
    ranked = sorted(options, key=lambda o: last.get(o, -1))
    unused = [o for o in ranked if o not in last]
    return rng.choice(unused or ranked[: max(1, len(ranked) // 2)])


def plan(state, day, pages):
    """Return today's plan, creating it once. A re-run on the same day gets the same plan."""
    if day not in state["days"]:
        past = [state["days"][d] for d in sorted(state["days"])]
        order = [v["ref"] for v in verses()]
        used = [p["verse"] for p in past]
        last = {ref: i for i, ref in enumerate(used)}
        # Databank order first, then start again with the one shown longest ago.
        verse = min(order, key=lambda r: (last.get(r, -1), order.index(r)))
        rng = random.Random(day)
        entry = {"verse": verse, "pages": {}}
        for page in pages:
            old = [p["pages"][page] for p in past if page in p["pages"]]
            entry["pages"][page] = {
                "image": _fresh([a["file"] for a in assets("backgrounds")], [o["image"] for o in old], rng),
                "music": _fresh([a["file"] for a in assets("music")], [o["music"] for o in old], rng),
                "posted": {},
            }
        state["days"][day] = entry
    return state["days"][day]
