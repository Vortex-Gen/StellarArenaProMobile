import datetime
import random
from config import (
    UPGRADE_CONFIG, SHIP_CONFIG, SKINS_CONFIG, TRAILS_CONFIG,
    CRATES_CONFIG, CYAN, YELLOW, MAGENTA, GREEN, GOLD,
)
from storage import save_db, unlock_achievement

MISSION_POOL = [
    ("wins", "WIN 2 VERSUS MATCHES", 2, 160),
    ("kills", "DESTROY 8 ENEMY SHIPS", 8, 180),
    ("asteroids", "SHATTER 12 ASTEROIDS", 12, 140),
    ("boss", "DEFEAT A MOTHERSHIP BOSS", 1, 300),
    ("kills", "DESTROY 15 ENEMY DRONES", 15, 240),
    ("wins", "WIN 3 VERSUS MATCHES", 3, 250),
]

DAILY_LOGIN_REWARDS = [
    ("shards", 120, "+120 SHARDS"),
    ("gems", 10, "+10 NOVA CORES"),
    ("shards", 220, "+220 SHARDS"),
    ("skin", "emerald", "EMERALD SKIN"),
    ("gems", 20, "+20 NOVA CORES"),
    ("shards", 400, "+400 SHARDS"),
    ("gems", 45, "+45 NOVA CORES"),
]


def xp_for_next_level(level):
    return 250 + max(1, int(level)) * 75


def add_pilot_xp(db, xp_gain):
    mult = 2 if db.get("vip_pass", False) else 1
    gained = int(xp_gain * mult)
    db["xp"] = db.get("xp", 0) + gained
    db["pilot_pass_xp"] = db.get("pilot_pass_xp", 0) + gained
    level_ups = []
    while db["xp"] >= xp_for_next_level(db.get("level", 1)):
        db["xp"] -= xp_for_next_level(db.get("level", 1))
        db["level"] = db.get("level", 1) + 1
        b_shards = 100 + db["level"] * 20
        b_gems = 5 if db["level"] % 2 == 0 else 2
        db["shards"] = db.get("shards", 0) + b_shards
        db["gems"] = db.get("gems", 0) + b_gems
        level_ups.append((db["level"], b_shards, b_gems))
    save_db(db)
    return level_ups


def is_ship_unlocked(db, ship_key):
    cfg = SHIP_CONFIG.get(ship_key, {})
    if cfg.get("unlock_cost", 0) <= 0:
        return True
    return ship_key in db.get("unlocked_ships", [])


def unlock_ship(db, ship_key):
    if is_ship_unlocked(db, ship_key):
        return True, "ALREADY UNLOCKED"
    cfg = SHIP_CONFIG.get(ship_key)
    if not cfg:
        return False, "INVALID SHIP"
    cost = int(cfg.get("unlock_cost", 0))
    curr = cfg.get("unlock_currency", "shards")
    if curr == "gems":
        if db.get("gems", 0) < cost:
            return False, f"NEED {cost} NOVA CORES"
        db["gems"] -= cost
    else:
        if db.get("shards", 0) < cost:
            return False, f"NEED {cost} SHARDS"
        db["shards"] -= cost
    unlocked = db.setdefault("unlocked_ships", [])
    if ship_key not in unlocked:
        unlocked.append(ship_key)
    if len(unlocked) >= 5:
        unlock_achievement(db, "collector")
    save_db(db)
    return True, f"UNLOCKED {cfg['name'].upper()}!"


def unlock_or_equip_skin(db, skin_id):
    info = SKINS_CONFIG.get(skin_id)
    if not info:
        return False, "INVALID SKIN"
    unlocked = db.setdefault("unlocked_skins", ["default"])
    if skin_id in unlocked:
        db["equipped_skin"] = skin_id
        save_db(db)
        return True, f"EQUIPPED {info['name']}"
    cost = int(info.get("cost", 0))
    curr = info.get("currency", "shards")
    if curr == "gems":
        if db.get("gems", 0) < cost:
            return False, f"NEED {cost} NOVA CORES"
        db["gems"] -= cost
    else:
        if db.get("shards", 0) < cost:
            return False, f"NEED {cost} SHARDS"
        db["shards"] -= cost
    unlocked.append(skin_id)
    db["equipped_skin"] = skin_id
    save_db(db)
    return True, f"UNLOCKED {info['name']}!"


def unlock_or_equip_trail(db, trail_id):
    info = TRAILS_CONFIG.get(trail_id)
    if not info:
        return False, "INVALID TRAIL"
    unlocked = db.setdefault("unlocked_trails", ["default"])
    if trail_id in unlocked:
        db["equipped_trail"] = trail_id
        save_db(db)
        return True, f"EQUIPPED {info['name']}"
    cost = int(info.get("cost", 0))
    curr = info.get("currency", "shards")
    if curr == "gems":
        if db.get("gems", 0) < cost:
            return False, f"NEED {cost} NOVA CORES"
        db["gems"] -= cost
    else:
        if db.get("shards", 0) < cost:
            return False, f"NEED {cost} SHARDS"
        db["shards"] -= cost
    unlocked.append(trail_id)
    db["equipped_trail"] = trail_id
    save_db(db)
    return True, f"UNLOCKED {info['name']}!"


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
            {"kind": k, "title": title, "target": tgt, "progress": 0, "reward": rew, "claimed": False}
            for k, title, tgt, rew in chosen
        ]
        save_db(db)
    return dm["tasks"]


def advance_daily_mission(db, kind, amount=1):
    tasks = ensure_daily_missions(db)
    changed = False
    for t in tasks:
        if t.get("kind") == kind and not t.get("claimed", False) and t["progress"] < t["target"]:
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
    mult = 2 if db.get("vip_pass", False) else 1
    db["shards"] = db.get("shards", 0) + int(t["reward"]) * mult
    save_db(db)
    return True


def get_daily_login_status(db):
    today = datetime.date.today().isoformat()
    last = db.get("last_login_date", "")
    streak = int(db.get("login_streak", 0))
    can_claim = (last != today)
    next_day = (streak % 7) + 1 if can_claim else max(1, ((streak - 1) % 7) + 1)
    return can_claim, next_day, DAILY_LOGIN_REWARDS


def claim_daily_login(db):
    can_claim, day_num, rewards = get_daily_login_status(db)
    if not can_claim:
        return False, "ALREADY CLAIMED TODAY"
    today = datetime.date.today().isoformat()
    db["last_login_date"] = today
    db["login_streak"] = int(db.get("login_streak", 0)) + 1
    kind, val, label = rewards[day_num - 1]
    if kind == "shards":
        db["shards"] = db.get("shards", 0) + int(val)
    elif kind == "gems":
        db["gems"] = db.get("gems", 0) + int(val)
    elif kind == "skin":
        skins = db.setdefault("unlocked_skins", ["default"])
        if val not in skins:
            skins.append(val)
        else:
            db["shards"] = db.get("shards", 0) + 300
            label = "+300 DUPLICATE SHARDS"
    save_db(db)
    return True, f"DAY {day_num} REWARD: {label}!"


def open_supply_crate(db, crate_id, free_ad=False):
    cfg = CRATES_CONFIG.get(crate_id)
    if not cfg:
        return False, "ERROR", "INVALID CRATE", CYAN
    if not free_ad:
        cost = int(cfg["cost"])
        if cfg["currency"] == "gems":
            if db.get("gems", 0) < cost:
                return False, "LOCKED", f"NEED {cost} NOVA CORES", MAGENTA
            db["gems"] -= cost
        else:
            if db.get("shards", 0) < cost:
                return False, "LOCKED", f"NEED {cost} SHARDS", CYAN

    roll = random.random()
    if crate_id == "cyber":
        locked_ships = [k for k in SHIP_CONFIG if not is_ship_unlocked(db, k)]
        if roll < 0.22 and locked_ships:
            sk = random.choice(locked_ships)
            unlocked = db.setdefault("unlocked_ships", [])
            if sk not in unlocked:
                unlocked.append(sk)
            if len(unlocked) >= 5:
                unlock_achievement(db, "collector")
            save_db(db)
            return True, "MYTHIC SHIP DROP!", SHIP_CONFIG[sk]["name"].upper(), GOLD
        elif roll < 0.58:
            skins = [k for k in SKINS_CONFIG if k not in db.get("unlocked_skins", [])]
            if skins:
                s = random.choice(skins)
                db.setdefault("unlocked_skins", []).append(s)
                save_db(db)
                return True, "RARE CHROMA SKIN!", SKINS_CONFIG[s]["name"], MAGENTA
        if random.random() < 0.35:
            gems_won = random.randint(8, 18)
            db["gems"] = db.get("gems", 0) + gems_won
            save_db(db)
            return True, "NOVA CORE CACHE!", f"+{gems_won} NOVA CORES", CYAN
        shards_won = random.randint(500, 900)
        db["shards"] = db.get("shards", 0) + shards_won
        save_db(db)
        return True, "SHARD JACKPOT!", f"+{shards_won} STAR SHARDS", GOLD
    else:
        if roll < 0.28:
            trails = [k for k in TRAILS_CONFIG if k not in db.get("unlocked_trails", [])]
            if trails:
                tr = random.choice(trails)
                db.setdefault("unlocked_trails", []).append(tr)
                save_db(db)
                return True, "ENGINE TRAIL DROP!", TRAILS_CONFIG[tr]["name"], GREEN
        elif roll < 0.55:
            g = random.randint(6, 14)
            db["gems"] = db.get("gems", 0) + g
            save_db(db)
            return True, "NOVA CORES FOUND!", f"+{g} NOVA CORES", CYAN
        sh = random.randint(240, 420)
        db["shards"] = db.get("shards", 0) + sh
        save_db(db)
        return True, "STAR SHARDS CACHE!", f"+{sh} SHARDS", YELLOW


def claim_pass_tier(db, tier):
    req_xp = tier * 300
    if db.get("pilot_pass_xp", 0) < req_xp:
        return False, f"NEED {req_xp} PASS XP"
    claimed = db.setdefault("claimed_pass_tiers", [])
    if tier in claimed:
        return False, "TIER ALREADY CLAIMED"
    claimed.append(tier)
    mult = 2 if db.get("vip_pass", False) else 1
    if tier % 5 == 0:
        g = 15 * mult
        db["gems"] = db.get("gems", 0) + g
        msg = f"TIER {tier}: +{g} NOVA CORES!"
    else:
        s = (120 + tier * 20) * mult
        db["shards"] = db.get("shards", 0) + s
        msg = f"TIER {tier}: +{s} SHARDS!"
    save_db(db)
    return True, msg
