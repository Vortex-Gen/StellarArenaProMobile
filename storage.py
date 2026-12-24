import json, os
from copy import deepcopy
from paths import get_user_data_dir
from config import DEFAULT_SETTINGS, DEFAULT_CONTROLS

DB_PATH = os.path.join(get_user_data_dir(), "stellar_database.json")
SETTINGS_PATH = os.path.join(get_user_data_dir(), "stellar_settings.json")

def _atomic_write(path, data):
    tmp = path + ".tmp"
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path); return True
    except Exception:
        try:
            if os.path.exists(tmp): os.remove(tmp)
        except OSError: pass
        return False

def _backup_corrupt(path):
    try:
        if os.path.exists(path): os.replace(path, path + ".corrupt")
    except OSError: pass

def load_db():
    default_data = {
        "callsign": "", "callsign_set": False,
        "matches": 0, "p1_wins": 0, "p2_wins": 0, "ai_wins": 0, "p1_streak": 0,
        "best_streak": 0, "best_wave": 0, "best_combo": 0, "asteroids_destroyed": 0,
        "total_damage": 0, "shards": 300, "gems": 30, "xp": 0, "level": 1,
        "rank_rp": 0, "peak_rp": 0, "ranked_wins": 0,
        "pilot_pass_xp": 0, "claimed_pass_tiers": [], "vip_pass": False, "ads_watched": 0,
        "login_streak": 0, "last_login_date": "", "spin_pity": 0, "last_free_spin_ts": 0.0,
        "unlocked_ships": ["ship_first.png", "ship_cyan.png"], "last_ship": "ship_first.png",
        "ship_wins": {}, "ship_upgrades": {},
        "unlocked_skins": ["default"], "equipped_skin": "default",
        "unlocked_trails": ["default"], "equipped_trail": "default",
        "unlocked_pilots": ["pilot_nova"], "equipped_pilot": "pilot_nova",
        "unlocked_pets": ["none", "wingman"], "equipped_pet": "wingman",
        "unlocked_chips": [], "equipped_chips": [], "presets": [{}, {}, {}],
        "unlocked_kill_fx": ["default"], "equipped_kill_fx": "default",
        "campaign_stars": {}, "campaign_unlocked": 0,
        "daily_missions": {"date": "", "tasks": []}, "achievements": [],
    }
    if not os.path.exists(DB_PATH):
        save_db(default_data); return default_data
    try:
        with open(DB_PATH, "r", encoding="utf-8") as f: data = json.load(f)
        had_cs_flag = "callsign_set" in data
        for k, v in default_data.items():
            if k not in data: data[k] = deepcopy(v)
        if not had_cs_flag and str(data.get("callsign", "")).strip():
            data["callsign_set"] = True
        for lst, req in (("unlocked_skins", "default"), ("unlocked_trails", "default"),
                         ("unlocked_pilots", "pilot_nova"), ("unlocked_pets", "wingman"),
                         ("unlocked_kill_fx", "default")):
            if req not in data[lst]: data[lst].append(req)
        stars = data.get("campaign_stars", {})
        if stars:
            hi = max((int(k) for k in stars.keys() if str(k).isdigit()), default=0)
            data["campaign_unlocked"] = max(int(data.get("campaign_unlocked", 0)), min(9, hi + 1))
        return data
    except Exception:
        _backup_corrupt(DB_PATH); return default_data

def save_db(data):
    _atomic_write(DB_PATH, data)

def load_settings():
    data = deepcopy(DEFAULT_SETTINGS)
    data["menu_tut_done"] = False
    if not os.path.exists(SETTINGS_PATH):
        save_settings(data); return data
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f: loaded = json.load(f)
        for k, v in loaded.items():
            if k == "controls" and isinstance(v, dict):
                for p in ("p1", "p2"):
                    if p in v and isinstance(v[p], dict):
                        for act, dk in DEFAULT_CONTROLS[p].items():
                            val = v[p].get(act, dk)
                            data["controls"][p][act] = int(val) if isinstance(val, int) else dk
            elif k == "hud_layout" and isinstance(v, dict):
                data["hud_layout"] = {str(zk): list(zv) for zk, zv in v.items() if isinstance(zv, (list, tuple))}
            elif k in data:
                data[k] = v
        return data
    except Exception:
        _backup_corrupt(SETTINGS_PATH); return data

def save_settings(settings):
    _atomic_write(SETTINGS_PATH, settings)

def unlock_achievement(db, ach_id, on_unlock=None):
    unlocked = db.setdefault("achievements", [])
    if ach_id not in unlocked:
        unlocked.append(ach_id); save_db(db)
        if on_unlock: on_unlock(ach_id)
        return True
    return False
