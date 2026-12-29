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
    ("skin", "emerald", "EMERALD SKIN"), ("gems", 20, "+20 CORES"), ("shards", 400, "+400 SHARDS"), ("gems", 45, "+45 CORES"),
]
REDEEM_CODES = {
    "VORTEX17": (250, 15, "VORTEX LAUNCH GIFT"),
    "STELLAR100": (350, 0, "STELLAR STARTER PACK"),
    "OVERDRIVE": (0, 20, "NOVA CORE SURGE"),
    "PILOTVIP": (400, 10, "ACE PILOT SUPPLY"),
    "ACE2026": (500, 0, "2026 GALACTIC BONUS"),
}


def xp_for_next_level(level): return 250 + max(1, int(level)) * 75


def add_pilot_xp(db, xp_gain):
    gained = int(xp_gain * (2 if db.get("vip_pass", False) else 1))
    db["xp"] = db.get("xp", 0) + gained; db["pilot_pass_xp"] = db.get("pilot_pass_xp", 0) + gained; ups = []
    while db["xp"] >= xp_for_next_level(db.get("level", 1)):
        db["xp"] -= xp_for_next_level(db.get("level", 1)); db["level"] = db.get("level", 1) + 1
        bs, bg = 100 + db["level"] * 20, 5 if db["level"] % 2 == 0 else 2
        db["shards"] = db.get("shards", 0) + bs; db["gems"] = db.get("gems", 0) + bg; ups.append((db["level"], bs, bg))
    save_db(db); return ups


def get_rank_info(rp):
    rp, idx = max(0, int(rp)), 0
    for i, (_, req, _) in enumerate(RANK_TIERS):
        if rp >= req: idx = i
    name, floor_rp, col = RANK_TIERS[idx]
    nxt_rp = RANK_TIERS[idx + 1][1] if idx + 1 < len(RANK_TIERS) else floor_rp
    pct = (rp - floor_rp) / float(max(1, nxt_rp - floor_rp)) if idx + 1 < len(RANK_TIERS) else 1.0
    return name, col, nxt_rp, max(0.0, min(1.0, pct))


def apply_ranked_result(db, won):
    old_rp = int(db.get("rank_rp", 0)); old_tier = get_rank_info(old_rp)[0]
    if won: delta = 30 + min(15, int(db.get("p1_streak", 0)) * 3); db["ranked_wins"] = db.get("ranked_wins", 0) + 1
    else: delta = 0 if old_rp < 300 else -14
    new_rp = max(0, old_rp + delta); db["rank_rp"] = new_rp; db["peak_rp"] = max(int(db.get("peak_rp", 0)), new_rp)
    new_tier = get_rank_info(new_rp)[0]
    promo = new_tier if (new_tier != old_tier and won) else None
    promo_g = 0
    if promo:
        cl = db.setdefault("rank_claimed", [])
        if promo not in cl:
            cl.append(promo)
            promo_g = {"SILVER": 10, "GOLD": 15, "PLATINUM": 20, "DIAMOND": 30, "ACE": 40, "CONQUEROR": 60}.get(promo, 10)
            db["gems"] = db.get("gems", 0) + promo_g
    save_db(db)
    return delta, new_rp, (f"{promo} +{promo_g} CORES" if promo and promo_g else promo)


def get_ship_evo_level(db, ship_key):
    wins = int(db.get("ship_wins", {}).get(ship_key, 0))
    return (3, wins, 15) if wins >= 15 else ((2, wins, 15) if wins >= 8 else ((1, wins, 8) if wins >= 3 else (0, wins, 3)))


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
    if chip_id in eq: eq.remove(chip_id); save_db(db); return True, f"REMOVED {info['name']}"
    if len(eq) >= 4: return False, "MAX 4 CHIPS EQUIPPED!"
    eq.append(chip_id); save_db(db); return True, f"EQUIPPED {info['name']}"


def get_ship_upgrades(db, ship_key): return db.setdefault("ship_upgrades", {}).setdefault(ship_key, {"hp": 0, "shield": 0, "speed": 0, "cd": 0})
def get_upgrade_cost(level): return UPGRADE_CONFIG["base_cost"] + int(level) * UPGRADE_CONFIG["cost_step"]


def upgrade_ship_stat(db, ship_key, stat):
    upgs = get_ship_upgrades(db, ship_key); lvl = upgs.get(stat, 0)
    if lvl >= UPGRADE_CONFIG["max_level"] or db.get("shards", 0) < get_upgrade_cost(lvl): return False
    db["shards"] -= get_upgrade_cost(lvl); upgs[stat] = lvl + 1; save_db(db); return True


def ensure_daily_missions(db):
    today = datetime.date.today().isoformat()
    dm = db.setdefault("daily_missions", {"date": "", "tasks": []})
    if dm.get("date") != today or not dm.get("tasks"):
        dm["date"] = today
        dm["tasks"] = [{"kind": k, "title": t, "target": tg, "progress": 0, "reward": rw, "claimed": False}
                       for k, t, tg, rw in random.Random(today).sample(MISSION_POOL, 4)]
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
    t["claimed"] = True; db["shards"] = db.get("shards", 0) + int(t["reward"]) * (2 if db.get("vip_pass") else 1)
    save_db(db); return True


def get_daily_login_status(db):
    today = datetime.date.today().isoformat(); streak = int(db.get("login_streak", 0))
    can_claim = (db.get("last_login_date", "") != today)
    return can_claim, ((streak % 7) + 1 if can_claim else max(1, ((streak - 1) % 7) + 1)), DAILY_LOGIN_REWARDS


def claim_daily_login(db):
    can_claim, day_num, rewards = get_daily_login_status(db)
    if not can_claim: return False, "ALREADY CLAIMED TODAY"
    db["last_login_date"] = datetime.date.today().isoformat(); db["login_streak"] = int(db.get("login_streak", 0)) + 1
    kind, val, label = rewards[day_num - 1]
    if kind == "shards": db["shards"] = db.get("shards", 0) + int(val)
    elif kind == "gems": db["gems"] = db.get("gems", 0) + int(val)
    elif kind == "skin":
        skins = db.setdefault("unlocked_skins", ["default"])
        if val not in skins: skins.append(val)
        else: db["shards"] = db.get("shards", 0) + 300; label = "+300 SHARDS"
    save_db(db); return True, f"DAY {day_num}: {label}!"


def redeem_gift_code(db, code_str):
    code = str(code_str or "").strip().upper()
    if code not in REDEEM_CODES: return False, "INVALID GIFT CODE"
    used = db.setdefault("redeemed_codes", [])
    if code in used: return False, "CODE ALREADY REDEEMED"
    sh, gm, title = REDEEM_CODES[code]; used.append(code)
    db["shards"] = db.get("shards", 0) + sh; db["gems"] = db.get("gems", 0) + gm; save_db(db)
    rew = " & ".join(([f"+{sh} SHARDS"] if sh else []) + ([f"+{gm} CORES"] if gm else []))
    return True, f"{title}: {rew}!"


def get_flash_deal(db):
    today = datetime.date.today().isoformat()
    pool = [("cores_pack", "FLASH CORE BUNDLE", "+18 NOVA CORES (50% OFF)", 220, "shards", 0, 18),
            ("shard_pack", "FLASH SHARD DROP", "+600 SHARDS (50% OFF)", 8, "gems", 600, 0)]
    deal = random.Random("FD_" + today).choice(pool)
    bought = (db.get("flash_deal_day", "") == today)
    return {"id": deal[0], "title": deal[1], "desc": deal[2], "cost": deal[3], "curr": deal[4], "sh": deal[5], "gm": deal[6], "bought": bought, "day": today}


def buy_flash_deal(db):
    d = get_flash_deal(db)
    if d["bought"]: return False, "ALREADY CLAIMED TODAY"
    ok, err = _spend(db, d["cost"], d["curr"])
    if not ok: return False, err
    db["shards"] = db.get("shards", 0) + d["sh"]; db["gems"] = db.get("gems", 0) + d["gm"]
    db["flash_deal_day"] = d["day"]; save_db(db); return True, f"CLAIMED: {d['title']}!"


def open_supply_crate(db, crate_id, free_ad=False):
    cfg = CRATES_CONFIG.get(crate_id)
    if not cfg: return False, "ERROR", "INVALID CRATE", CYAN
    if not free_ad:
        ok, err = _spend(db, int(cfg["cost"]), cfg["currency"])
        if not ok: return False, "LOCKED", err, MAGENTA
    pity = int(db.get("spin_pity", 0)) + 1; locked_ships = [k for k in SHIP_CONFIG if not is_ship_unlocked(db, k)]
    if (pity >= 10 or (crate_id == "cyber" and random.random() < 0.24)) and locked_ships:
        sk = random.choice(locked_ships); db.setdefault("unlocked_ships", []).append(sk)
        if len(db["unlocked_ships"]) >= 5: unlock_achievement(db, "collector")
        db["spin_pity"] = 0; save_db(db); return True, "MYTHIC DROP!", SHIP_CONFIG[sk]["name"].upper(), GOLD
    db["spin_pity"] = 0 if pity >= 10 else pity; r = random.random()
    if r < 0.25:
        skins = [k for k in SKINS_CONFIG if k not in db.get("unlocked_skins", [])]
        if skins: s = random.choice(skins); db.setdefault("unlocked_skins", []).append(s); save_db(db); return True, "CHROMA SKIN!", SKINS_CONFIG[s]["name"], MAGENTA
    if r < 0.45:
        kfx = [k for k in KILL_FX_CONFIG if k not in db.get("unlocked_kill_fx", [])]
        if kfx: kf = random.choice(kfx); db.setdefault("unlocked_kill_fx", []).append(kf); save_db(db); return True, "KILL EFFECT!", KILL_FX_CONFIG[kf]["name"], CYAN
    if r < 0.68:
        g = random.randint(10, 22) if crate_id == "cyber" else random.randint(6, 12)
        db["gems"] = db.get("gems", 0) + g; save_db(db); return True, "NOVA CORES!", f"+{g} CORES", CYAN
    sh = random.randint(450, 850) if crate_id == "cyber" else random.randint(220, 420)
    db["shards"] = db.get("shards", 0) + sh; save_db(db); return True, "SHARD JACKPOT!", f"+{sh} SHARDS", YELLOW


def luck_royale_spin(db, free_ad=False):
    if not free_ad:
        ok, err = _spend(db, 15, "gems")
        if not ok: return False, "LOCKED", err, MAGENTA
    else: db["last_free_spin_ts"] = time.time()
    return open_supply_crate(db, "cyber", free_ad=True)


PILOT_PASS_MAX_TIER = 20


def pass_tier_reward(tier, mult=1):
    t = max(1, int(tier))
    if t % 5 == 0:
        g = (15 if t == 5 else (20 if t == 10 else (25 if t == 15 else 40))) * int(mult)
        return "gems", g, f"+{g} CORES"
    s = (120 + t * 20) * int(mult)
    return "shards", s, f"+{s} SHARDS"


def get_pilot_pass_tiers(db):
    pxp = int(db.get("pilot_pass_xp", 0))
    cl = set(db.get("claimed_pass_tiers", []))
    mult = 2 if db.get("vip_pass") else 1
    tiers = []
    for t in range(1, PILOT_PASS_MAX_TIER + 1):
        req = t * 300
        kind, amt, rtxt = pass_tier_reward(t, mult)
        tiers.append({"tier": t, "req_xp": req, "kind": kind, "amount": amt, "reward_txt": rtxt, "unlocked": pxp >= req, "claimed": t in cl, "milestone": (t % 5 == 0)})
    return tiers


def claim_pass_tier(db, tier):
    t = int(tier)
    if t < 1 or t > PILOT_PASS_MAX_TIER: return False, "INVALID TIER"
    req = t * 300
    if db.get("pilot_pass_xp", 0) < req: return False, f"NEED {req} PASS XP"
    cl = db.setdefault("claimed_pass_tiers", [])
    if t in cl: return False, "ALREADY CLAIMED"
    cl.append(t)
    kind, amt, rtxt = pass_tier_reward(t, 2 if db.get("vip_pass") else 1)
    db[kind] = db.get(kind, 0) + amt
    save_db(db); return True, f"TIER {t}: {rtxt}!"
