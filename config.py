import pygame

WIDTH, HEIGHT = 1200, 800
FPS = 60
APP_TITLE = "Stellar Arena: Neo-Overdrive Pro"

# Color Palette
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
    "fullscreen": False,
    "sfx_volume": 0.75,
    "muted": False,
    "show_fps": False,
    "arena_events": True,
    "particles": "HIGH",  # "HIGH" or "LOW"
    "controls": {
        "p1": dict(DEFAULT_CONTROLS["p1"]),
        "p2": dict(DEFAULT_CONTROLS["p2"]),
    },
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
        "desc": "Reach a 3-match win streak.",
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
    ("COMBAT BASICS", CYAN, [
        "1. Destroy the enemy ship's Shield (Blue/Pink) then Hull HP (Green).",
        "2. Use Air-Brake to tighten turns and dodge incoming missile salvos.",
        "3. Ramming into enemies deals velocity-based impact damage.",
        "4. Large asteroids split into 2 fast mini-asteroids & drop Power-Ups!",
    ]),
    ("WEAPONS & MISSILES", YELLOW, [
        "TWIN: Dual parallel plasma bolts. Balanced accuracy & DPS.",
        "RAPID: High-cadence micro-bolts. Best for aggressive dogfighting.",
        "SPREAD: 3-way fan shot. Shreds close-range targets & asteroids.",
        "HEAVY: High-impact plasma orb. Massive burst per shot.",
        "HOMING MISSILE: Locks onto target & curves around obstacles!",
    ]),
    ("SPECIAL ABILITIES (4s CD)", GREEN, [
        "PHASE DASH: High-speed invulnerable blink leaving ghost clones.",
        "EMP PULSE: Clears enemy bullets, knocks back & jams enemy thrust.",
        "AEGIS OVERCHARGE: Restores Shield+HP & reflects bullets for 2s!",
        "SOLAR NOVA: Fires a 12-way radial blaze of solar plasma.",
    ]),
    ("POWER-UPS & ARENA HAZARDS", MAGENTA, [
        "[S] SHIELD (+35)  |  [+] REPAIR (+28 HP)  |  [OD] OVERDRIVE (Speed+DMG)",
        "[M] +2 MISSILES   |  [D] DEFENSE DRONE (Orbits & auto-fires 12s)",
        "BLACK HOLE: Pulls ships & curves bullets near arena center.",
        "WORMHOLES: Linked portals that teleport ships & projectiles!",
        "ION NEBULA: Glowing zone that rapidly recharges shields.",
    ]),
]
