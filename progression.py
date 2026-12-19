import datetime
import random
import time
from config import (
    UPGRADE_CONFIG, SHIP_CONFIG, SKINS_CONFIG, TRAILS_CONFIG, CRATES_CONFIG,
    PILOTS_CONFIG, PETS_CONFIG, CHIPS_CONFIG, KILL_FX_CONFIG, RANK_TIERS,
    CYAN, YELLOW, MAGENTA, GREEN, GOLD,
)
from storage import save_db, unlock_achievement

MISSION_POOL = [
    ("wins", "WIN 2 VERSUS MATCHES", 2, 160), ("kills", "DESTROY 8 ENEMY SHIPS", 8, 180),
    ("asteroids", "SHATTER 12 ASTEROIDS", 12, 140), ("boss", "DEFEAT A MOTHERSHIP BOSS", 1, 300),
    ("kills", "DESTROY 15 ENEMY DRONES", 15, 240), ("wins", "WIN 3 VERSUS MATCHES", 3, 250),
]

DAILY_LOGIN_REWARDS = [
    ("shards", 120, "+120 SHARDS"), ("gems", 10, "+10 CORES"), ("shards", 220, "+220 SHARDS"),
    ("skin", "emerald", "EMERALD SKIN"), ("gems", 20, "+20 CORES"), ("shards", 400, "+400 SHARDS"),
    ("gems", 45, "+45 CORES"),
]


def xp_for_next_level(level):
    return 250 + max(1, int(level)) * 75


def add_pilot_xp(db, xp_gain):
    gained = int(xp_gain * (2 if db.get("vip_pass", False) else 1))
    db["xp"] = db.get("xp", 0) + gained
    db["pilot_pass_xp"] = db.get("pilot_pass_xp", 0) + gained
    ups = []
    while db["xp"] >= xp_for_next_level(db.get("level", 1)):
        db["xp"] -= xp_for_next_level(db.get("level", 1))
        db["level"] = db.get("level", 1) + 1
        bs, bg = 100 + db["level"] * 20, 5 if db["level"] % 2 == 0 else 2
        db["shards"] = db.get("shards", 0) + bs; db["gems"] = db.get("gems", 0) + bg
        ups.append((db["level"], bs, bg))
    save_db(db); return ups


def get_rank_info(rp):
    rp = max(0, int(rp))
    idx = 0
    for i, (_, req, _) in enumerate(RANK_TIERS):
        if rp >= req: idx = i
    name, floor_rp, col = RANK_TIERS[idx]
    if idx + 1 < len(RANK_TIERS):
        nxt_rp = RANK_TIERS[idx + 1][1]
        pct = (rp - floor_rp) / float(max(1, nxt_rp - floor_rp))
    else:
        nxt_rp, pct = floor_rp, 1.0
    return name, col, nxt_rp, max(0.0, min(1.0, pct))


def apply_ranked_result(db, won):
    old_rp = int(db.get("rank_rp", 0))
    old_tier = get_rank_info(old_rp)[0]
    if won:
        delta = 30 + min(15, int(db.get("p1_streak", 0)) * 3)
        db["ranked_wins"] = db.get("ranked_wins", 0) + 1
    else:
        delta = 0 if old_rp < 300 else -14
    new_rp = max(0, old_rp + delta)
    db["rank_rp"] = new_rp
    db["peak_rp"] = max(int(db.get("peak_rp", 0)), new_rp)
    new_tier = get_rank_info(new_rp)[0]
    save_db(db)
    return delta, new_rp, (new_tier if new_tier != old_tier and won else None)


def get_ship_evo_level(db, ship_key):
    wins = int(db.get("ship_wins", {}).get(ship_key, 0))
    if wins >= 15: return 3, wins, 15
    if wins >= 8: return 2, wins, 15
    if wins >= 3: return 1, wins, 8
    return 0, wins, 3


def is_ship_unlocked(db, ship_key):
    cfg = SHIP_CONFIG.get(ship_key, {})
    return cfg.get("unlock_cost", 0) <= 0 or ship_key in db.get("unlocked_ships", [])


def _spend(db, cost, curr):
    if cost <= 0: return True, ""
    if curr == "gems":
        if db.get("gems", 0) < cost: return False, f"NEED {cost} NOVA CORES"
        db["gems"] -= cost
    else:
        if db.get("shards", 0) < cost: return False, f"NEED {cost} SHARDS"
        db["shards"] -= cost
    return True, ""


def unlock_ship(db, ship_key):
    if is_ship_unlocked(db, ship_key): return True, "ALREADY UNLOCKED"
    cfg = SHIP_CONFIG.get(ship_key)
    if not cfg: return False, "INVALID SHIP"
    ok, err = _spend(db, int(cfg.get("unlock_cost", 0)), cfg.get("unlock_currency", "shards"))
    if not ok: return False, err
    ul = db.setdefault("unlocked_ships", [])
    if ship_key not in ul: ul.append(ship_key)
    if len(ul) >= 5: unlock_achievement(db, "collector")
    save_db(db); return True, f"UNLOCKED {cfg['name'].upper()}!"


def _unlock_equip(db, item_id, cfg_map, ul_key, eq_key):
    info = cfg_map.get(item_id)
    if not info: return False, "INVALID ITEM"
    ul = db.setdefault(ul_key, [])
    if item_id in ul or info.get("cost", 0) <= 0:
        if item_id not in ul: ul.append(item_id)
        db[eq_key] = item_id; save_db(db); return True, f"EQUIPPED {info['name']}"
    ok, err = _spend(db, int(info.get("cost", 0)), info.get("currency", "shards"))
    if not ok: return False, err
    ul.append(item_id); db[eq_key] = item_id; save_db(db); return True, f"UNLOCKED {info['name']}!"


def unlock_or_equip_skin(db, sid): return _unlock_equip(db, sid, SKINS_CONFIG, "unlocked_skins", "equipped_skin")
def unlock_or_equip_trail(db, tid): return _unlock_equip(db, tid, TRAILS_CONFIG, "unlocked_trails", "equipped_trail")
def unlock_or_equip_pilot(db, pid): return _unlock_equip(db, pid, PILOTS_CONFIG, "unlocked_pilots", "equipped_pilot")
def unlock_or_equip_pet(db, pid): return _unlock_equip(db, pid, PETS_CONFIG, "unlocked_pets", "equipped_pet")
def unlock_or_equip_kill_fx(db, kid): return _unlock_equip(db, kid, KILL_FX_CONFIG, "unlocked_kill_fx", "equipped_kill_fx")


def unlock_or_toggle_chip(db, chip_id):
    info = CHIPS_CONFIG.get(chip_id)
    if not info: return False, "INVALID CHIP"
    ul, eq = db.setdefault("unlocked_chips", []), db.setdefault("equipped_chips", [])
    if chip_id not in ul:
        ok, err = _spend(db, int(info["cost"]), "shards")
        if not ok: return False, err
        ul.append(chip_id)
        if len(eq) < 4: eq.append(chip_id)
        save_db(db); return True, f"INSTALLED {info['name']}!"
    if chip_id in eq:
        eq.remove(chip_id); save_db(db); return True, f"REMOVED {info['name']}"
    if len(eq) >= 4: return False, "MAX 4 CHIPS EQUIPPED!"
    eq.append(chip_id); save_db(db); return True, f"EQUIPPED {info['name']}"


def get_ship_upgrades(db, ship_key):
    return db.setdefault("ship_upgrades", {}).setdefault(ship_key, {"hp": 0, "shield": 0, "speed": 0, "cd": 0})


def get_upgrade_cost(level):
    return UPGRADE_CONFIG["base_cost"] + int(level) * UPGRADE_CONFIG["cost_step"]


def upgrade_ship_stat(db, ship_key, stat):
    upgs = get_ship_upgrades(db, ship_key)
    lvl = upgs.get(stat, 0)
    if lvl >= UPGRADE_CONFIG["max_level"] or db.get("shards", 0) < get_upgrade_cost(lvl): return False
    db["shards"] -= get_upgrade_cost(lvl); upgs[stat] = lvl + 1; save_db(db); return True


def ensure_daily_missions(db):
    today = datetime.date.today().isoformat()
    dm = db.setdefault("daily_missions", {"date": "", "tasks": []})
    if dm.get("date") != today or not dm.get("tasks"):
        chosen = random.Random(today).sample(MISSION_POOL, 4)
        dm["date"] = today
        dm["tasks"] = [{"kind": k, "title": t, "target": tg, "progress": 0, "reward": rw, "claimed": False} for k, t, tg, rw in chosen]
        save_db(db)
    return dm["tasks"]


def advance_daily_mission(db, kind, amount=1):
    tasks = ensure_daily_missions(db)
    if any(t.get("kind") == kind and not t.get("claimed") and t["progress"] < t["target"] for t in tasks):
        for t in tasks:
            if t.get("kind") == kind and not t.get("claimed"): t["progress"] = min(t["target"], t["progress"] + amount)
        save_db(db)


def claim_daily_mission(db, idx):
    tasks = ensure_daily_missions(db)
    if not (0 <= idx < len(tasks)): return False
    t = tasks[idx]
    if t.get("claimed") or t["progress"] < t["target"]: return False
    t["claimed"] = True
    db["shards"] = db.get("shards", 0) + int(t["reward"]) * (2 if db.get("vip_pass") else 1)
    save_db(db); return True


def get_daily_login_status(db):
    today = datetime.date.today().isoformat()
    streak = int(db.get("login_streak", 0))
    can_claim = (db.get("last_login_date", "") != today)
    return can_claim, ((streak % 7) + 1 if can_claim else max(1, ((streak - 1) % 7) + 1)), DAILY_LOGIN_REWARDS


def claim_daily_login(db):
    can_claim, day_num, rewards = get_daily_login_status(db)
    if not can_claim: return False, "ALREADY CLAIMED TODAY"
    db["last_login_date"] = datetime.date.today().isoformat()
    db["login_streak"] = int(db.get("login_streak", 0)) + 1
    kind, val, label = rewards[day_num - 1]
    if kind == "shards": db["shards"] = db.get("shards", 0) + int(val)
    elif kind == "gems": db["gems"] = db.get("gems", 0) + int(val)
    elif kind == "skin":
        skins = db.setdefault("unlocked_skins", ["default"])
        if val not in skins: skins.append(val)
        else: db["shards"] = db.get("shards", 0) + 300; label = "+300 SHARDS"
    save_db(db); return True, f"DAY {day_num}: {label}!"


def open_supply_crate(db, crate_id, free_ad=False):
    cfg = CRATES_CONFIG.get(crate_id)
    if not cfg: return False, "ERROR", "INVALID CRATE", CYAN
    if not free_ad:
        ok, err = _spend(db, int(cfg["cost"]), cfg["currency"])
        if not ok: return False, "LOCKED", err, MAGENTA
    pity = int(db.get("spin_pity", 0)) + 1
    locked_ships = [k for k in SHIP_CONFIG if not is_ship_unlocked(db, k)]
    is_jackpot = (pity >= 10) or (crate_id == "cyber" and random.random() < 0.24)
    if is_jackpot and locked_ships:
        sk = random.choice(locked_ships); db.setdefault("unlocked_ships", []).append(sk)
        if len(db["unlocked_ships"]) >= 5: unlock_achievement(db, "collector")
        db["spin_pity"] = 0; save_db(db); return True, "MYTHIC DROP!", SHIP_CONFIG[sk]["name"].upper(), GOLD
    db["spin_pity"] = 0 if pity >= 10 else pity
    r = random.random()
    if r < 0.25:
        skins = [k for k in SKINS_CONFIG if k not in db.get("unlocked_skins", [])]
        if skins:
            s = random.choice(skins); db.setdefault("unlocked_skins", []).append(s); save_db(db)
            return True, "CHROMA SKIN!", SKINS_CONFIG[s]["name"], MAGENTA
    if r < 0.45:
        kfx = [k for k in KILL_FX_CONFIG if k not in db.get("unlocked_kill_fx", [])]
        if kfx:
            kf = random.choice(kfx); db.setdefault("unlocked_kill_fx", []).append(kf); save_db(db)
            return True, "KILL EFFECT!", KILL_FX_CONFIG[kf]["name"], CYAN
    if r < 0.68:
        g = random.randint(10, 22) if crate_id == "cyber" else random.randint(6, 12)
        db["gems"] = db.get("gems", 0) + g; save_db(db); return True, "NOVA CORES!", f"+{g} CORES", CYAN
    sh = random.randint(450, 850) if crate_id == "cyber" else random.randint(220, 420)
    db["shards"] = db.get("shards", 0) + sh; save_db(db); return True, "SHARD JACKPOT!", f"+{sh} SHARDS", YELLOW


def luck_royale_spin(db, free_ad=False):
    if not free_ad:
        ok, err = _spend(db, 15, "gems")
        if not ok: return False, "LOCKED", err, MAGENTA
    else:
        db["last_free_spin_ts"] = time.time()
    return open_supply_crate(db, "cyber", free_ad=True)


def claim_pass_tier(db, tier):
    req = tier * 300
    if db.get("pilot_pass_xp", 0) < req: return False, f"NEED {req} PASS XP"
    cl = db.setdefault("claimed_pass_tiers", [])
    if tier in cl: return False, "ALREADY CLAIMED"
    cl.append(tier)
    mult = 2 if db.get("vip_pass") else 1
    if tier % 5 == 0:
        g = 15 * mult; db["gems"] = db.get("gems", 0) + g; msg = f"TIER {tier}: +{g} CORES!"
    else:
        s = (120 + tier * 20) * mult; db["shards"] = db.get("shards", 0) + s; msg = f"TIER {tier}: +{s} SHARDS!"
    save_db(db); return True, msg
