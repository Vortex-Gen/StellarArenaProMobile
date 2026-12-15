import json
import os
from copy import deepcopy
from paths import get_user_data_dir
from config import DEFAULT_SETTINGS, DEFAULT_CONTROLS

DB_PATH = os.path.join(get_user_data_dir(), "stellar_database.json")
SETTINGS_PATH = os.path.join(get_user_data_dir(), "stellar_settings.json")


def load_db():
    default_data = {
        "matches": 0,
        "p1_wins": 0,
        "p2_wins": 0,
        "ai_wins": 0,
        "p1_streak": 0,
        "best_streak": 0,
        "best_wave": 0,
        "asteroids_destroyed": 0,
        "total_damage": 0,
        "ship_wins": {},
        "achievements": [],
    }
    if not os.path.exists(DB_PATH):
        save_db(default_data)
        return default_data
    try:
        with open(DB_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        for k, v in default_data.items():
            if k not in data:
                data[k] = deepcopy(v)
        return data
    except Exception:
        return default_data


def save_db(data):
    try:
        with open(DB_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
    except Exception:
        pass


def load_settings():
    data = deepcopy(DEFAULT_SETTINGS)
    if not os.path.exists(SETTINGS_PATH):
        save_settings(data)
        return data
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        for k, v in loaded.items():
            if k == "controls" and isinstance(v, dict):
                for p in ("p1", "p2"):
                    if p in v and isinstance(v[p], dict):
                        for act, def_key in DEFAULT_CONTROLS[p].items():
                            val = v[p].get(act, def_key)
                            data["controls"][p][act] = int(val) if isinstance(val, int) else def_key
            elif k in data:
                data[k] = v
        return data
    except Exception:
        return data


def save_settings(settings):
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=4)
    except Exception:
        pass


def unlock_achievement(db, ach_id, on_unlock=None):
    unlocked = db.setdefault("achievements", [])
    if ach_id not in unlocked:
        unlocked.append(ach_id)
        save_db(db)
        if on_unlock:
            on_unlock(ach_id)
        return True
    return False 
