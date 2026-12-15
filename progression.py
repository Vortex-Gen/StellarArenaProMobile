import datetime
import random
from config import UPGRADE_CONFIG
from storage import save_db

MISSION_POOL = [
    ("wins", "WIN 2 VERSUS MATCHES", 2, 160),
    ("kills", "DESTROY 8 ENEMY SHIPS", 8, 180),
    ("asteroids", "SHATTER 12 ASTEROIDS", 12, 140),
    ("boss", "DEFEAT A MOTHERSHIP BOSS", 1, 300),
    ("kills", "DESTROY 15 ENEMY DRONES", 15, 240),
    ("wins", "WIN 3 VERSUS MATCHES", 3, 250),
]


def get_ship_upgrades(db, ship_key):
    all_u = db.setdefault("ship_upgrades", {})
    return all_u.setdefault(ship_key, {"hp": 0, "shield": 0, "speed": 0, "cd": 0})


def get_upgrade_cost(level):
    return UPGRADE_CONFIG["base_cost"] + int(level) * UPGRADE_CONFIG["cost_step"]


def upgrade_ship_stat(db, ship_key, stat):
    upgs = get_ship_upgrades(db, ship_key)
    lvl = upgs.get(stat, 0)
    if lvl >= UPGRADE_CONFIG["max_level"]:
        return False
    cost = get_upgrade_cost(lvl)
    if db.get("shards", 0) < cost:
        return False
    db["shards"] -= cost
    upgs[stat] = lvl + 1
    save_db(db)
    return True


def ensure_daily_missions(db):
    today = datetime.date.today().isoformat()
    dm = db.setdefault("daily_missions", {"date": "", "tasks": []})
    if dm.get("date") != today or not dm.get("tasks"):
        rng = random.Random(today)
        chosen = rng.sample(MISSION_POOL, 4)
        dm["date"] = today
        dm["tasks"] = [
            {
                "kind": k,
                "title": title,
                "target": tgt,
                "progress": 0,
                "reward": rew,
                "claimed": False,
            }
            for k, title, tgt, rew in chosen
        ]
        save_db(db)
    return dm["tasks"]


def advance_daily_mission(db, kind, amount=1):
    tasks = ensure_daily_missions(db)
    changed = False
    for t in tasks:
        if t.get("kind") == kind and not t.get("claimed", False):
            if t["progress"] < t["target"]:
                t["progress"] = min(t["target"], t["progress"] + amount)
                changed = True
    if changed:
        save_db(db)


def claim_daily_mission(db, idx):
    tasks = ensure_daily_missions(db)
    if not (0 <= idx < len(tasks)):
        return False
    t = tasks[idx]
    if t.get("claimed", False) or t["progress"] < t["target"]:
        return False
    t["claimed"] = True
    db["shards"] = db.get("shards", 0) + int(t["reward"])
    save_db(db)
    return True
