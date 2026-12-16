import pygame

WIDTH, HEIGHT = 1280, 720
ARENA_W, ARENA_H = 1440, 860
SAFE_MARGIN_X = 44
SAFE_MARGIN_Y = 12
FPS = 60
APP_TITLE = "Stellar Arena: Overdrive"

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
        "thrust": pygame.K_w,
        "brake": pygame.K_s,
        "left": pygame.K_a,
        "right": pygame.K_d,
        "fire": pygame.K_SPACE,
        "ability": pygame.K_e,
        "missile": pygame.K_q,
    },
    "p2": {
        "thrust": pygame.K_UP,
        "brake": pygame.K_DOWN,
        "left": pygame.K_LEFT,
        "right": pygame.K_RIGHT,
        "fire": pygame.K_RETURN,
        "ability": pygame.K_SLASH,
        "missile": pygame.K_PERIOD,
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
    "auto_fire": True,
    "aim_assist": True,
    "camera_mode": "FOLLOW",
    "haptics": True,
    "hud_scale": 1.0,
    "hud_opacity": 0.78,
    "custom_hud": {},
    "controls": {
        "p1": dict(DEFAULT_CONTROLS["p1"]),
        "p2": dict(DEFAULT_CONTROLS["p2"]),
    },
}

UPGRADE_CONFIG = {
    "max_level": 5,
    "base_cost": 100,
    "cost_step": 120,
    "bonuses": {
        "hp": 14,
        "shield": 10,
        "speed": 0.035,
        "cd": 18,
    },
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
        "name": "Valkyrie Prime",
        "max_hp": 115,
        "max_shield": 65,
        "speed": 0.68,
        "weapon": "twin",
        "ability": "EMP Pulse",
        "desc": "Balanced interceptor. Fires twin plasma bolts & EMP shockwave.",
        "color": CYAN,
        "tier": "STARTER",
        "unlock_cost": 0,
        "unlock_currency": "free",
    },
    "ship_blue.png": {
        "name": "Apex Orion",
        "max_hp": 125,
        "max_shield": 75,
        "speed": 0.62,
        "weapon": "single_heavy",
        "ability": "Aegis Overcharge",
        "desc": "Heavy railgun cruiser with bullet-reflecting Aegis shield.",
        "color": (80, 175, 255),
        "tier": "STARTER",
        "unlock_cost": 0,
        "unlock_currency": "free",
    },
    "ship_cyan.png": {
        "name": "Neon Striker",
        "max_hp": 95,
        "max_shield": 55,
        "speed": 0.84,
        "weapon": "rapid",
        "ability": "Phase Dash",
        "desc": "Ultra-fast dogfighter with rapid-fire cannon & phase blink.",
        "color": CYAN,
        "tier": "PRO",
        "unlock_cost": 350,
        "unlock_currency": "shards",
    },
    "ship_golg.png": {
        "name": "Solar Phantom",
        "max_hp": 110,
        "max_shield": 60,
        "speed": 0.72,
        "weapon": "spread",
        "ability": "Solar Nova",
        "desc": "Tri-spread laser bomber with 360-degree solar flare burst.",
        "color": YELLOW,
        "tier": "PRO",
        "unlock_cost": 500,
        "unlock_currency": "shards",
    },
    "ship_magenta.png": {
        "name": "Cyber Phantom",
        "max_hp": 100,
        "max_shield": 55,
        "speed": 0.79,
        "weapon": "twin",
        "ability": "Phase Dash",
        "desc": "Agile stealth wing with twin pulse guns & ghost phase dash.",
        "color": MAGENTA,
        "tier": "ELITE",
        "unlock_cost": 700,
        "unlock_currency": "shards",
    },
    "ship_orange.png": {
        "name": "Inferno Hawk",
        "max_hp": 115,
        "max_shield": 55,
        "speed": 0.74,
        "weapon": "spread",
        "ability": "Solar Nova",
        "desc": "Aggressive assault craft built for close-range solar bursts.",
        "color": ORANGE,
        "tier": "ELITE",
        "unlock_cost": 900,
        "unlock_currency": "shards",
    },
    "ship_sky.png": {
        "name": "Hyperion Star",
        "max_hp": 105,
        "max_shield": 70,
        "speed": 0.75,
        "weapon": "rapid",
        "ability": "EMP Pulse",
        "desc": "High-cadence strafing fighter that jams enemy systems.",
        "color": (135, 225, 255),
        "tier": "ELITE",
        "unlock_cost": 1200,
        "unlock_currency": "shards",
    },
    "ship_water.png": {
        "name": "Aegis Leviathan",
        "max_hp": 145,
        "max_shield": 90,
        "speed": 0.56,
        "weapon": "single_heavy",
        "ability": "Aegis Overcharge",
        "desc": "Armored dreadnought with massive hull & reflect shield.",
        "color": GREEN,
        "tier": "MYTHIC",
        "unlock_cost": 30,
        "unlock_currency": "gems",
    },
    "suyg-removebg-preview.png": {
        "name": "Quantum Dreadnought",
        "max_hp": 135,
        "max_shield": 85,
        "speed": 0.60,
        "weapon": "spread",
        "ability": "EMP Pulse",
        "desc": "Heavy tri-beam gunship with wide anti-missile EMP wave.",
        "color": PURPLE,
        "tier": "MYTHIC",
        "unlock_cost": 50,
        "unlock_currency": "gems",
    },
    "tehrt-removebg-preview.png": {
        "name": "Shadow Reaper",
        "max_hp": 110,
        "max_shield": 65,
        "speed": 0.78,
        "weapon": "rapid",
        "ability": "Phase Dash",
        "desc": "Deadly rapid-fire hunter with high-speed tactical blink.",
        "color": RED,
        "tier": "MYTHIC",
        "unlock_cost": 75,
        "unlock_currency": "gems",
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
        "TWIN / RAPID / SPREAD / HEAVY: Unique per warplane + Star Shard upgrades!",
        "HYPER-OVERDRIVE: Deal damage to charge 100% Golden Overdrive aura!",
        "ROGUELIKE PERKS: Pick 1 of 3 tactical cards after every Wave!",
        "UNLOCKS & SKINS: Earn Shards & Nova Cores to unlock 10 ships & skins.",
    ]),
    ("SPECIAL ABILITIES", GREEN, [
        "PHASE DASH: High-speed invulnerable blink leaving ghost clones.",
        "EMP PULSE: Clears enemy bullets, knocks back & jams enemy thrust.",
        "AEGIS OVERCHARGE: Restores Shield+HP & reflects bullets for 2s!",
        "SOLAR NOVA: Fires a 12-way radial blaze of solar plasma.",
    ]),
    ("POWER-UPS & HAZARDS", MAGENTA, [
        "[S] Shield  [+] Repair  [OD] Overdrive  [M] +2 Missiles  [D] Drone",
        "[T] CHRONO SLOW (Slows enemies) | [G] MAGNET | [N] NOVA NUKE",
        "HAZARDS: Black Hole, Wormholes, Ion Nebula, Solar Flare & Mines!",
        "2P LAN AUTO-SCAN: Create Room on Wi-Fi/Hotspot & tap to join!",
    ]),
]
