import pygame

WIDTH, HEIGHT = 1280, 720
ARENA_W, ARENA_H = 1440, 860
SAFE_MARGIN_X = 44
SAFE_MARGIN_Y = 12
FPS = 60
APP_TITLE = "Stellar Arena: Neo-Overdrive Mobile"

BLACK = (4, 6, 14)
DARK_BLUE = (8, 12, 26)
PANEL_BG = (12, 18, 34)
WHITE = (242, 246, 255)
CYAN = (0, 245, 255)
MAGENTA = (255, 45, 165)
GREEN = (0, 255, 140)
YELLOW = (255, 215, 0)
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
    },
}

ACHIEVEMENTS = {
    "first_blood": {
        "title": "FIRST BLOOD",
        "desc": "Win your first Versus match.",
        "color": CYAN,
    },
    "untouchable": {
        "title": "UNTOUCHABLE",
        "desc": "Win a round with 100% Hull HP intact.",
        "color": GREEN,
    },
    "reflect_master": {
        "title": "NO U!",
        "desc": "Reflect an enemy projectile using Aegis Overcharge.",
        "color": GREEN,
    },
    "missile_ace": {
        "title": "LOCK & LOAD",
        "desc": "Score a direct hit with a Homing Missile.",
        "color": ORANGE,
    },
    "streak_3": {
        "title": "ACE PILOT",
        "desc": "Reach a 3-win streak.",
        "color": YELLOW,
    },
    "asteroid_miner": {
        "title": "ASTEROID BREAKER",
        "desc": "Destroy 10 asteroids across all matches.",
        "color": GRAY,
    },
    "wave_5": {
        "title": "BOSS SLAYER",
        "desc": "Defeat the Mothership Boss in Wave Survival.",
        "color": MAGENTA,
    },
}

MANUAL_SECTIONS = [
    ("MOBILE CONTROLS", CYAN, [
        "1. LEFT THUMB (Joystick): Drag anywhere on left side to steer & thrust.",
        "2. RIGHT THUMB: Hold FIRE (or enable AUTO-FIRE in HUD/Settings).",
        "3. ABILITY (4s CD) & MISSILE: Tap top-right arc buttons when charged.",
        "4. BRAKE/DRIFT: Tap brake button to tighten U-turns & dodge missiles.",
    ]),
    ("WEAPONS & UPGRADES", YELLOW, [
        "TWIN / RAPID / SPREAD / HEAVY: Unique per warplane + Star Shard upgrades!",
        "HOMING MISSILE: Locks onto nearest target & curves around asteroids.",
        "STAR SHARDS: Earn shards from matches, waves & daily missions.",
        "HANGAR UPGRADES: Boost Hull, Shield, Thrusters & Cooldown up to Lv.5!",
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
        "2P MODES: Tabletop Split-Screen (1 Phone) or Local Wi-Fi/Hotspot!",
    ]),
]
