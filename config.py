import pygame

WIDTH, HEIGHT = 1280, 720
ARENA_W, ARENA_H = 1440, 860
SAFE_MARGIN_X = 48
SAFE_MARGIN_Y = 26
FPS = 60
ROT_STEP = 6
APP_TITLE = "Stellar Arena: Overdrive"

BG_LABELS = {
    "bg1.png": "DEEP NEBULA",
    "bg2.png": "CRIMSON RIFT",
    "bg3.png": "CYBER HORIZON",
    "bg4.png": "SOLAR CORONA",
    "bg5.png": "QUANTUM VOID",
}

BLACK = (4, 6, 14)
DARK_BLUE = (8, 12, 26)
PANEL_BG = (12, 18, 34)
WHITE = (242, 246, 255)
CYAN = (0, 245, 255)
MAGENTA = (255, 45, 165)
GREEN = (0, 255, 140)
YELLOW = (255, 215, 0)
GOLD = (255, 200, 50)
GRAY = (110, 122, 150)
DARK_GRAY = (40, 48, 72)
ORANGE = (255, 115, 20)
RED = (255, 60, 85)
PURPLE = (180, 95, 255)

DEFAULT_CONTROLS = {
    "p1": {
        "thrust": pygame.K_w, "brake": pygame.K_s, "left": pygame.K_a, "right": pygame.K_d,
        "fire": pygame.K_SPACE, "ability": pygame.K_e, "missile": pygame.K_q,
    },
    "p2": {
        "thrust": pygame.K_UP, "brake": pygame.K_DOWN, "left": pygame.K_LEFT, "right": pygame.K_RIGHT,
        "fire": pygame.K_RETURN, "ability": pygame.K_SLASH, "missile": pygame.K_PERIOD,
    },
}

ACTION_LABELS = [
    ("thrust", "THRUST (FORWARD)"),
    ("brake", "AIR-BRAKE / REVERSE"),
    ("left", "TURN LEFT"),
    ("right", "TURN RIGHT"),
    ("fire", "PRIMARY WEAPON"),
    ("ability", "SPECIAL ABILITY"),
    ("missile", "HOMING MISSILE"),
]

DEFAULT_SETTINGS = {
    "fullscreen": True,
    "sfx_volume": 0.75,
    "bgm_volume": 0.45,
    "muted": False,
    "show_fps": False,
    "arena_events": True,
    "particles": "HIGH",
    "gfx_quality": "HIGH",
    "control_mode": "JOYSTICK",
    "joystick_type": "FLOATING",
    "dynamic_joy": True,
    "auto_fire": True,
    "aim_assist": True,
    "camera_mode": "FOLLOW",
    "haptics": True,
    "hud_scale": 1.0,
    "hud_opacity": 0.78,
    "hud_layout": {},
    "custom_hud": {},
    "bg_idx": 0,
    "privacy_accepted": False,
    "ad_consent": "personalized",
    "tutorial_done": False,
    "controls": {
        "p1": dict(DEFAULT_CONTROLS["p1"]),
        "p2": dict(DEFAULT_CONTROLS["p2"]),
    },
}

UPGRADE_CONFIG = {
    "max_level": 5,
    "base_cost": 100,
    "cost_step": 120,
    "bonuses": {"hp": 14, "shield": 10, "speed": 0.035, "cd": 18},
}

SHARD_REWARDS = {
    "match_win": 120,
    "match_loss": 40,
    "wave_clear": 35,
    "boss_kill": 250,
    "asteroid": 8,
    "boss_gems": 5,
}

SHIP_CONFIG = {
    "ship_first.png": {
        "name": "Valkyrie Prime", "max_hp": 115, "max_shield": 65, "speed": 0.70, "radius": 26,
        "weapon": "twin", "ability": "Afterburner Blitz",
        "desc": "Quad-thruster strike jet. Nose + twin pod guns & flare overdrive.",
        "color": CYAN, "bullet_color": CYAN, "tier": "STARTER", "unlock_cost": 0, "unlock_currency": "free",
        "muzzles": [(32, 0, 0.75), (12, -16, 0.65), (12, 16, 0.65)],
        "thrusters": [(-28, -5, 4, CYAN), (-28, 5, 4, CYAN), (-23, -15, 6, ORANGE), (-23, 15, 6, ORANGE)],
    },
    "ship_cyan.png": {
        "name": "Cyber Striker", "max_hp": 105, "max_shield": 65, "speed": 0.76, "radius": 25,
        "weapon": "twin", "ability": "EMP Pulse",
        "desc": "Twin-fang cyber interceptor. Parallel plasma bolts & EMP jammer.",
        "color": (0, 230, 255), "bullet_color": (80, 245, 255), "tier": "STARTER", "unlock_cost": 0, "unlock_currency": "free",
        "muzzles": [(30, -11, 1.0), (30, 11, 1.0)],
        "thrusters": [(-25, -12, 6, CYAN), (-25, 12, 6, CYAN)],
    },
    "ship_sky.png": {
        "name": "Apex Orion", "max_hp": 105, "max_shield": 70, "speed": 0.75, "radius": 24,
        "weapon": "single_heavy", "ability": "Hyper Rail",
        "desc": "Sleek needle railgun cruiser. Fires piercing hyper-rail beams.",
        "color": (120, 210, 255), "bullet_color": (110, 225, 255), "tier": "PRO", "unlock_cost": 350, "unlock_currency": "shards",
        "muzzles": [(36, 0, 1.0)],
        "thrusters": [(-29, 0, 7, (90, 195, 255)), (-23, -12, 4, CYAN), (-23, 12, 4, CYAN)],
    },
    "ship_water.png": {
        "name": "Stealth Raptor", "max_hp": 110, "max_shield": 65, "speed": 0.79, "radius": 24,
        "weapon": "rapid", "ability": "Aegis Overcharge",
        "desc": "Vectored-nozzle stealth fighter with rapid nose rotary cannons.",
        "color": GREEN, "bullet_color": (110, 255, 185), "tier": "PRO", "unlock_cost": 500, "unlock_currency": "shards",
        "muzzles": [(28, -6, 0.95), (28, 6, 0.95)],
        "thrusters": [(-28, -7, 5, (100, 255, 190)), (-28, 7, 5, (100, 255, 190))],
    },
    "ship_golg.png": {
        "name": "Solar Striker", "max_hp": 98, "max_shield": 58, "speed": 0.85, "radius": 23,
        "weapon": "rapid", "ability": "Phase Dash",
        "desc": "Ultra-fast gold delta stealth wedge with rapid pulse & blink dash.",
        "color": YELLOW, "bullet_color": GOLD, "tier": "ELITE", "unlock_cost": 700, "unlock_currency": "shards",
        "muzzles": [(34, 0, 0.9), (18, -10, 0.55), (18, 10, 0.55)],
        "thrusters": [(-26, -10, 6, GOLD), (-26, 10, 6, GOLD)],
    },
    "ship_orange.png": {
        "name": "Solar Phoenix", "max_hp": 122, "max_shield": 65, "speed": 0.69, "radius": 29,
        "weapon": "spread", "ability": "Solar Nova",
        "desc": "Molten hammerhead cruiser firing 3-way spread & 360-degree Solar Nova.",
        "color": ORANGE, "bullet_color": ORANGE, "tier": "ELITE", "unlock_cost": 900, "unlock_currency": "shards",
        "muzzles": [(28, -14, 0.9), (32, 0, 1.0), (28, 14, 0.9)],
        "thrusters": [(-27, 0, 7, GOLD), (-24, -14, 5, ORANGE), (-24, 14, 5, ORANGE)],
    },
    "tehrt-removebg-preview.png": {
        "name": "Crimson Reaper", "max_hp": 112, "max_shield": 62, "speed": 0.78, "radius": 27,
        "weapon": "twin", "ability": "Phase Dash",
        "desc": "Twin-claw crimson assassin with wide arm cannons & shadow blink.",
        "color": RED, "bullet_color": RED, "tier": "ELITE", "unlock_cost": 1200, "unlock_currency": "shards",
        "muzzles": [(22, -21, 1.05), (22, 21, 1.05)],
        "thrusters": [(-26, 0, 5, RED), (-28, -21, 6, ORANGE), (-28, 21, 6, ORANGE)],
    },
    "suyg-removebg-preview.png": {
        "name": "Hyperion Gunship", "max_hp": 132, "max_shield": 80, "speed": 0.63, "radius": 30,
        "weapon": "spread", "ability": "Missile Salvo",
        "desc": "Broad-wing gunship with 4 cannons & 3x homing micro-missile salvo.",
        "color": (50, 225, 215), "bullet_color": (60, 245, 220), "tier": "MYTHIC", "unlock_cost": 30, "unlock_currency": "gems",
        "muzzles": [(28, -8, 0.75), (28, 8, 0.75), (12, -26, 0.65), (12, 26, 0.65)],
        "thrusters": [(-29, 0, 6, CYAN), (-24, -14, 5, ORANGE), (-24, 14, 5, ORANGE)],
    },
    "ship_blue.png": {
        "name": "Aegis Leviathan", "max_hp": 150, "max_shield": 95, "speed": 0.56, "radius": 34,
        "weapon": "single_heavy", "ability": "Aegis Overcharge",
        "desc": "4-engine crescent dreadnought with massive armor & reflect shield.",
        "color": (80, 175, 255), "bullet_color": (95, 195, 255), "tier": "MYTHIC", "unlock_cost": 50, "unlock_currency": "gems",
        "muzzles": [(34, 0, 1.05), (16, -26, 0.55), (16, 26, 0.55)],
        "thrusters": [(-30, -13, 5, (80, 175, 255)), (-30, -5, 6, CYAN), (-30, 5, 6, CYAN), (-30, 13, 5, (80, 175, 255))],
    },
    "ship_magenta.png": {
        "name": "Void Arachnid", "max_hp": 125, "max_shield": 85, "speed": 0.68, "radius": 31,
        "weapon": "spread", "ability": "Void Singularity",
        "desc": "Alien scythe warship firing void orbs & gravity-pull EMP vortex.",
        "color": PURPLE, "bullet_color": MAGENTA, "tier": "MYTHIC", "unlock_cost": 75, "unlock_currency": "gems",
        "muzzles": [(24, -22, 1.0), (24, 22, 1.0)],
        "thrusters": [(-20, -10, 5, PURPLE), (-20, 10, 5, PURPLE), (-32, 0, 5, MAGENTA)],
    },
}

SKINS_CONFIG = {
    "default": {"name": "STANDARD ISSUE", "tint": None, "cost": 0, "currency": "free"},
    "crimson": {"name": "CRIMSON VOID", "tint": (255, 85, 110), "cost": 250, "currency": "shards"},
    "emerald": {"name": "EMERALD GLITCH", "tint": (70, 255, 155), "cost": 350, "currency": "shards"},
    "gold_holo": {"name": "SOLAR GOLD", "tint": (255, 220, 75), "cost": 20, "currency": "gems"},
    "phantom": {"name": "ULTRA VIOLET", "tint": (200, 110, 255), "cost": 35, "currency": "gems"},
}

TRAILS_CONFIG = {
    "default": {"name": "TEAM PLASMA", "color": None, "cost": 0, "currency": "free"},
    "rainbow": {"name": "PRISM HYPER", "color": "rainbow", "cost": 300, "currency": "shards"},
    "ice": {"name": "CRYO FROST", "color": (130, 240, 255), "cost": 220, "currency": "shards"},
    "gold": {"name": "ROYAL GOLD", "color": (255, 215, 0), "cost": 18, "currency": "gems"},
}

CRATES_CONFIG = {
    "standard": {"name": "RECON CRATE", "cost": 200, "currency": "shards", "color": CYAN, "desc": "Shards, Nova Cores or Skin"},
    "cyber": {"name": "CYBER VAULT", "cost": 25, "currency": "gems", "color": MAGENTA, "desc": "Rare Skin, Trail or Elite Ship!"},
}

ACHIEVEMENTS = {
    "first_blood": {"title": "FIRST BLOOD", "desc": "Win your first Versus match.", "color": CYAN},
    "untouchable": {"title": "UNTOUCHABLE", "desc": "Win a round with 100% Hull HP intact.", "color": GREEN},
    "reflect_master": {"title": "NO U!", "desc": "Reflect an enemy projectile using Aegis Overcharge.", "color": GREEN},
    "missile_ace": {"title": "LOCK & LOAD", "desc": "Score a direct hit with a Homing Missile.", "color": ORANGE},
    "streak_3": {"title": "ACE PILOT", "desc": "Reach a 3-win streak.", "color": YELLOW},
    "asteroid_miner": {"title": "ASTEROID BREAKER", "desc": "Destroy 10 asteroids across all matches.", "color": GRAY},
    "wave_5": {"title": "BOSS SLAYER", "desc": "Defeat the Mothership Boss in Wave Survival.", "color": MAGENTA},
    "collector": {"title": "FLEET ADMIRAL", "desc": "Unlock 5 or more starfighters.", "color": GOLD},
}

MANUAL_SECTIONS = [
    ("MOBILE CONTROLS", CYAN, [
        "1. LEFT THUMB (Joystick): Drag anywhere on left side to steer & thrust.",
        "2. RIGHT THUMB: Hold FIRE (or enable AUTO-FIRE in HUD/Settings).",
        "3. ABILITY (4s CD) & MISSILE: Tap top-right arc buttons when charged.",
        "4. BRAKE/DRIFT: Tap brake button to tighten U-turns & dodge missiles.",
    ]),
    ("WEAPONS & OVERDRIVE", YELLOW, [
        "UNIQUE HARDPOINTS: Every ship fires from its real wing/nose turrets!",
        "HYPER-OVERDRIVE: Deal damage to charge 100% Golden Overdrive aura!",
        "ROGUELIKE PERKS: Pick 1 of 3 tactical cards after every Wave!",
        "UNLOCKS & SKINS: Earn Shards & Nova Cores to unlock 10 ships & skins.",
    ]),
    ("SPECIAL ABILITIES", GREEN, [
        "HYPER RAIL / VOID SINGULARITY: Piercing laser & gravity pull vortex.",
        "MISSILE SALVO / AFTERBURNER: Multi-rocket barrage & rapid flare blitz.",
        "EMP PULSE / PHASE DASH: Jam enemies or blink with ghost clones.",
        "AEGIS OVERCHARGE / SOLAR NOVA: Reflect bullets or 12-way plasma burst.",
    ]),
    ("POWER-UPS & HAZARDS", MAGENTA, [
        "[S] Shield  [+] Repair  [OD] Overdrive  [M] +2 Missiles  [D] Drone",
        "[T] CHRONO SLOW (Slows enemies) | [G] MAGNET | [N] NOVA NUKE",
        "HAZARDS: Black Hole, Wormholes, Ion Nebula, Solar Flare & Mines!",
        "2P LAN AUTO-SCAN: Create Room on Wi-Fi/Hotspot & tap to join!",
    ]),
]
