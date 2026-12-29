import os
import pygame

WIDTH, HEIGHT = 1280, 720
ARENA_W, ARENA_H = 1280, 720
SAFE_MARGIN_X, SAFE_MARGIN_Y = 44, 24
FPS = 60
ROT_STEP = 6 if ("ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ) else 4
APP_VERSION, VERSION_CODE = "1.0.0", 1
APP_TITLE = "Stellar Arena: Overdrive"

BG_LABELS = {
    "bg1.png": "DEEP NEBULA", "bg2.png": "CRIMSON RIFT", "bg3.png": "CYBER HORIZON",
    "bg4.png": "SOLAR CORONA", "bg5.png": "QUANTUM VOID", "bg6.png": "EVENT HORIZON", "bg7.png": "CRYO GRAVEYARD",
}

BLACK, DARK_BLUE, PANEL_BG = (4, 6, 14), (8, 12, 26), (12, 18, 34)
WHITE, CYAN, MAGENTA, GREEN, YELLOW, GOLD = (242, 246, 255), (0, 245, 255), (255, 45, 165), (0, 255, 140), (255, 215, 0), (255, 200, 50)
GRAY, DARK_GRAY, ORANGE, RED, PURPLE = (116, 128, 158), (40, 48, 72), (255, 115, 20), (255, 60, 85), (180, 95, 255)

DEFAULT_CONTROLS = {
    "p1": {"thrust": pygame.K_w, "brake": pygame.K_s, "left": pygame.K_a, "right": pygame.K_d, "fire": pygame.K_SPACE, "ability": pygame.K_e, "missile": pygame.K_q},
    "p2": {"thrust": pygame.K_UP, "brake": pygame.K_DOWN, "left": pygame.K_LEFT, "right": pygame.K_RIGHT, "fire": pygame.K_RETURN, "ability": pygame.K_SLASH, "missile": pygame.K_PERIOD},
}
ACTION_LABELS = [("thrust", "THRUST"), ("brake", "AIR-BRAKE"), ("left", "TURN LEFT"), ("right", "TURN RIGHT"), ("fire", "PRIMARY FIRE"), ("ability", "SKILL"), ("missile", "MISSILE")]
DEFAULT_SETTINGS = {
    "fullscreen": True, "screen_fit": "FULLSCREEN", "sfx_volume": 0.75, "bgm_volume": 0.45, "muted": False,
    "show_fps": False, "arena_events": True, "particles": "HIGH", "gfx_quality": "HIGH",
    "control_mode": "JOYSTICK", "joystick_type": "FLOATING", "dynamic_joy": True,
    "auto_fire": True, "aim_assist": True, "camera_mode": "FOLLOW", "haptics": True,
    "hud_scale": 1.0, "hud_opacity": 0.80, "hud_layout": {}, "custom_hud": {},
    "bg_idx": 0, "privacy_accepted": False, "ad_consent": "personalized", "admob_test_ids": "", "tutorial_done": False,
    "controls": {"p1": dict(DEFAULT_CONTROLS["p1"]), "p2": dict(DEFAULT_CONTROLS["p2"])},
}
UPGRADE_CONFIG = {"max_level": 5, "base_cost": 100, "cost_step": 120, "bonuses": {"hp": 14, "shield": 10, "speed": 0.035, "cd": 18}}
SHARD_REWARDS = {"match_win": 120, "match_loss": 40, "wave_clear": 45, "boss_kill": 280, "asteroid": 8, "boss_gems": 6}

SHIP_CONFIG = {
    "ship_first.png": {"name": "Valkyrie Prime", "max_hp": 115, "max_shield": 65, "speed": 0.70, "radius": 25, "weapon": "twin", "ability": "Afterburner Blitz", "ult": "meteor_rain",
                       "desc": "Quad-thruster strike jet with balanced twin plasma.", "color": CYAN, "bullet_color": CYAN, "tier": "STARTER", "unlock_cost": 0, "unlock_currency": "free",
                       "muzzles": [(30, 0, 0.75), (12, -15, 0.65), (12, 15, 0.65)], "thrusters": [(-26, -5, 4, CYAN), (-26, 5, 4, CYAN), (-22, -14, 5, ORANGE), (-22, 14, 5, ORANGE)]},
    "ship_cyan.png": {"name": "Cyber Striker", "max_hp": 108, "max_shield": 68, "speed": 0.76, "radius": 24, "weapon": "twin", "ability": "EMP Pulse", "ult": "emp_storm",
                      "desc": "Twin-fang cyber interceptor with EMP jammer.", "color": (0, 230, 255), "bullet_color": (80, 245, 255), "tier": "STARTER", "unlock_cost": 0, "unlock_currency": "free",
                      "muzzles": [(28, -10, 1.0), (28, 10, 1.0)], "thrusters": [(-24, -11, 5, CYAN), (-24, 11, 5, CYAN)]},
    "ship_vortex.png": {"name": "Vortex Prime", "max_hp": 124, "max_shield": 78, "speed": 0.78, "radius": 26, "weapon": "katana", "ability": "Void Singularity", "ult": "void_nova",
                        "desc": "Signature Vortex-Gen stealth razor firing plasma blades.", "color": CYAN, "bullet_color": MAGENTA, "tier": "SPECIAL", "unlock_cost": 0, "unlock_currency": "free",
                        "muzzles": [(30, -10, 1.0), (30, 10, 1.0)], "thrusters": [(-25, -8, 5, CYAN), (-25, 8, 5, MAGENTA)]},
    "ship_sky.png": {"name": "Apex Orion", "max_hp": 105, "max_shield": 70, "speed": 0.75, "radius": 24, "weapon": "single_heavy", "ability": "Hyper Rail", "ult": "orbital_beam",
                     "desc": "Railgun cruiser firing high-impact hyper bolts.", "color": (120, 210, 255), "bullet_color": (110, 225, 255), "tier": "PRO", "unlock_cost": 350, "unlock_currency": "shards",
                     "muzzles": [(34, 0, 1.0)], "thrusters": [(-28, 0, 6, (90, 195, 255)), (-22, -11, 4, CYAN), (-22, 11, 4, CYAN)]},
    "ship_water.png": {"name": "Stealth Raptor", "max_hp": 112, "max_shield": 66, "speed": 0.79, "radius": 24, "weapon": "rapid", "ability": "Aegis Overcharge", "ult": "time_freeze",
                       "desc": "Vectored-nozzle stealth fighter with rapid rotary guns.", "color": GREEN, "bullet_color": (110, 255, 185), "tier": "PRO", "unlock_cost": 500, "unlock_currency": "shards",
                       "muzzles": [(26, -6, 0.95), (26, 6, 0.95)], "thrusters": [(-26, -7, 5, GREEN), (-26, 7, 5, GREEN)]},
    "ship_golg.png": {"name": "Solar Striker", "max_hp": 100, "max_shield": 60, "speed": 0.85, "radius": 23, "weapon": "rapid", "ability": "Phase Dash", "ult": "meteor_rain",
                      "desc": "Ultra-fast gold delta stealth jet with blink dash.", "color": YELLOW, "bullet_color": GOLD, "tier": "ELITE", "unlock_cost": 700, "unlock_currency": "shards",
                      "muzzles": [(32, 0, 0.9), (16, -10, 0.55), (16, 10, 0.55)], "thrusters": [(-24, -10, 6, GOLD), (-24, 10, 6, GOLD)]},
    "ship_orange.png": {"name": "Solar Phoenix", "max_hp": 124, "max_shield": 66, "speed": 0.70, "radius": 28, "weapon": "spread", "ability": "Solar Nova", "ult": "void_nova",
                        "desc": "Molten hammerhead cruiser firing 3-way plasma spread.", "color": ORANGE, "bullet_color": ORANGE, "tier": "ELITE", "unlock_cost": 900, "unlock_currency": "shards",
                        "muzzles": [(26, -13, 0.9), (30, 0, 1.0), (26, 13, 0.9)], "thrusters": [(-25, 0, 6, GOLD), (-22, -13, 5, ORANGE), (-22, 13, 5, ORANGE)]},
    "tehrt-removebg-preview.png": {"name": "Crimson Reaper", "max_hp": 114, "max_shield": 64, "speed": 0.78, "radius": 26, "weapon": "twin", "ability": "Phase Dash", "ult": "emp_storm",
                                   "desc": "Twin-claw crimson assassin with shadow blink.", "color": RED, "bullet_color": RED, "tier": "ELITE", "unlock_cost": 1150, "unlock_currency": "shards",
                                   "muzzles": [(22, -19, 1.05), (22, 19, 1.05)], "thrusters": [(-24, 0, 5, RED), (-26, -19, 5, ORANGE), (-26, 19, 5, ORANGE)]},
    "ship_ronin.png": {"name": "Cyber Ronin", "max_hp": 118, "max_shield": 72, "speed": 0.84, "radius": 25, "weapon": "katana", "ability": "Phase Dash", "ult": "orbital_beam",
                       "desc": "Cyber-samurai delta jet firing piercing plasma blades.", "color": (255, 75, 115), "bullet_color": (255, 95, 135), "tier": "ELITE", "unlock_cost": 1400, "unlock_currency": "shards",
                       "muzzles": [(28, -12, 1.0), (28, 12, 1.0)], "thrusters": [(-26, -8, 5, RED), (-26, 8, 5, CYAN)]},
    "suyg-removebg-preview.png": {"name": "Hyperion Gunship", "max_hp": 134, "max_shield": 82, "speed": 0.64, "radius": 29, "weapon": "spread", "ability": "Missile Salvo", "ult": "meteor_rain",
                                  "desc": "Broad-wing gunship with 4 cannons & missile salvo.", "color": (50, 225, 215), "bullet_color": (60, 245, 220), "tier": "MYTHIC", "unlock_cost": 30, "unlock_currency": "gems",
                                  "muzzles": [(26, -8, 0.75), (26, 8, 0.75), (12, -22, 0.65), (12, 22, 0.65)], "thrusters": [(-27, 0, 6, CYAN), (-22, -13, 5, ORANGE), (-22, 13, 5, ORANGE)]},
    "ship_blue.png": {"name": "Aegis Leviathan", "max_hp": 152, "max_shield": 96, "speed": 0.57, "radius": 32, "weapon": "single_heavy", "ability": "Aegis Overcharge", "ult": "time_freeze",
                      "desc": "4-engine crescent dreadnought with reflect armor.", "color": (80, 175, 255), "bullet_color": (95, 195, 255), "tier": "MYTHIC", "unlock_cost": 45, "unlock_currency": "gems",
                      "muzzles": [(32, 0, 1.05), (16, -24, 0.55), (16, 24, 0.55)], "thrusters": [(-28, -12, 5, (80, 175, 255)), (-28, -4, 6, CYAN), (-28, 4, 6, CYAN), (-28, 12, 5, (80, 175, 255))]},
    "ship_magenta.png": {"name": "Void Arachnid", "max_hp": 126, "max_shield": 85, "speed": 0.69, "radius": 29, "weapon": "spread", "ability": "Void Singularity", "ult": "void_nova",
                         "desc": "Alien scythe warship firing void orbs & pull vortex.", "color": PURPLE, "bullet_color": MAGENTA, "tier": "MYTHIC", "unlock_cost": 60, "unlock_currency": "gems",
                         "muzzles": [(24, -20, 1.0), (24, 20, 1.0)], "thrusters": [(-20, -10, 5, PURPLE), (-20, 10, 5, PURPLE), (-30, 0, 5, MAGENTA)]},
    "ship_hive.png": {"name": "Hivemind Carrier", "max_hp": 140, "max_shield": 88, "speed": 0.62, "radius": 30, "weapon": "swarm", "ability": "Missile Salvo", "ult": "drone_swarm",
                      "desc": "Bio-mech carrier launching autonomous seeker micro-drones.", "color": GREEN, "bullet_color": GREEN, "tier": "MYTHIC", "unlock_cost": 75, "unlock_currency": "gems",
                      "muzzles": [(22, -16, 0.9), (22, 16, 0.9)], "thrusters": [(-28, -12, 5, GREEN), (-28, 12, 5, GREEN)]},
    "ship_tesla.png": {"name": "Tesla Phantom", "max_hp": 122, "max_shield": 90, "speed": 0.77, "radius": 27, "weapon": "chain", "ability": "EMP Pulse", "ult": "emp_storm",
                       "desc": "Twin-prong arc fighter firing chain lightning across targets.", "color": (75, 220, 255), "bullet_color": CYAN, "tier": "CELESTIAL", "unlock_cost": 95, "unlock_currency": "gems",
                       "muzzles": [(32, 0, 1.0)], "thrusters": [(-26, -9, 5, CYAN), (-26, 9, 5, (90, 160, 255))]},
    "ship_prism.png": {"name": "Solaris Prism", "max_hp": 135, "max_shield": 95, "speed": 0.68, "radius": 29, "weapon": "beam", "ability": "Solar Nova", "ult": "orbital_beam",
                       "desc": "Crystalline dreadnought projecting a continuous piercing laser.", "color": GOLD, "bullet_color": YELLOW, "tier": "CELESTIAL", "unlock_cost": 115, "unlock_currency": "gems",
                       "muzzles": [(34, 0, 1.0)], "thrusters": [(-28, 0, 6, GOLD), (-22, -14, 4, CYAN), (-22, 14, 4, CYAN)]},
    "ship_chrono.png": {"name": "Chrono Singularity", "max_hp": 130, "max_shield": 92, "speed": 0.73, "radius": 28, "weapon": "flak", "ability": "Void Singularity", "ult": "time_freeze",
                        "desc": "Temporal halo warship launching exploding cluster flak orbs.", "color": (210, 110, 255), "bullet_color": MAGENTA, "tier": "CELESTIAL", "unlock_cost": 135, "unlock_currency": "gems",
                        "muzzles": [(30, 0, 1.0)], "thrusters": [(-26, -10, 5, PURPLE), (-26, 10, 5, MAGENTA)]},
}
BOSS_ASSET_KEY = "ship_overlord.png"
BOSS_KEYS = ("ship_overlord.png", "boss_leviathan.png", "boss_void_emperor.png")

PILOTS_CONFIG = {
    "pilot_nova": {"name": "CMDR. NOVA", "file": "pilot_nova.png", "color": CYAN, "cost": 0, "currency": "free", "perk": "+35% Shield Regen & Faster Overdrive", "bonus": {"shield_regen": 1.35, "od_mult": 1.2}},
    "pilot_viper": {"name": "ACE VIPER", "file": "pilot_viper.png", "color": RED, "cost": 450, "currency": "shards", "perk": "+15% Crit Chance & +8% Thrust Speed", "bonus": {"crit": 0.15, "speed": 1.08}},
    "pilot_titan": {"name": "TITAN JAX", "file": "pilot_titan.png", "color": GOLD, "cost": 650, "currency": "shards", "perk": "+25% Hull HP & +25% Boss Damage", "bonus": {"hp": 1.25, "boss_dmg": 1.25}},
    "pilot_kael": {"name": "GHOST KAEL", "file": "pilot_kael.png", "color": PURPLE, "cost": 35, "currency": "gems", "perk": "-20% Skill Cooldown & Low-HP Phase Cloak", "bonus": {"cd": 0.80, "cloak": True}},
}
PETS_CONFIG = {
    "none": {"name": "NO COMPANION", "file": None, "color": GRAY, "cost": 0, "currency": "free", "desc": "Fly solo without a wingman."},
    "wingman": {"name": "WINGMAN MK-1", "file": "drone_wingman.png", "color": CYAN, "cost": 0, "currency": "free", "desc": "Auto-fires plasma bolts & widens shard magnet."},
    "medic": {"name": "AEGIS MEDIC", "file": "drone_medic.png", "color": GREEN, "cost": 500, "currency": "shards", "desc": "Repairs +4 HP & +6 Shield every 5s in combat."},
    "striker": {"name": "APEX STRIKER", "file": "drone_striker.png", "color": GOLD, "cost": 30, "currency": "gems", "desc": "Fires twin laser bursts & mini-rockets at enemies."},
}
CHIPS_CONFIG = {
    "ricochet": {"name": "RICOCHET CORE", "slot": "WEAPON", "col": CYAN, "cost": 350, "desc": "Shots bounce once off arena walls."},
    "lightning": {"name": "ARC INDUCTOR", "slot": "WEAPON", "col": YELLOW, "cost": 500, "desc": "25% chance hits chain shock nearby foes."},
    "vampire": {"name": "VAMPIRIC LEECH", "slot": "DEFENSE", "col": GREEN, "cost": 450, "desc": "Restore +8 HP & +5 Shield on kill."},
    "thorns": {"name": "THORN BARRIER", "slot": "DEFENSE", "col": ORANGE, "cost": 400, "desc": "Reflects 35% collision damage to attackers."},
    "double_msl": {"name": "SALVO RACK", "slot": "UTILITY", "col": RED, "cost": 550, "desc": "+2 Max Missiles & auto-refill 1 every 18s."},
    "magnet_pro": {"name": "GRAV MAGNET", "slot": "UTILITY", "col": MAGENTA, "cost": 300, "desc": "2.4x Drop Magnet range + +20% Shards."},
    "overclock": {"name": "OVERCLOCK CHIP", "slot": "CORE", "col": GOLD, "cost": 650, "desc": "+16% Fire Rate & +25% Overdrive charge."},
    "phoenix": {"name": "EMERGENCY SHIELD", "slot": "CORE", "col": PURPLE, "cost": 700, "desc": "Auto-invuln +30 Shield once below 25% HP."},
}
RANK_TIERS = [
    ("BRONZE", 0, (195, 130, 80)), ("SILVER", 300, (190, 205, 225)), ("GOLD", 700, GOLD),
    ("PLATINUM", 1200, CYAN), ("DIAMOND", 1800, (110, 175, 255)), ("ACE", 2500, MAGENTA), ("CONQUEROR", 3400, RED),
]
KILL_FX_CONFIG = {
    "default": {"name": "PLASMA BURST", "color": ORANGE, "cost": 0, "currency": "free"},
    "lightning": {"name": "TESLA SHATTER", "color": CYAN, "cost": 350, "currency": "shards"},
    "void": {"name": "VOID IMPLOSION", "color": PURPLE, "cost": 500, "currency": "shards"},
    "gold": {"name": "ROYAL FIREWORK", "color": GOLD, "cost": 25, "currency": "gems"},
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
    "first_blood": {"title": "FIRST BLOOD", "desc": "Win your first Duel.", "color": CYAN},
    "untouchable": {"title": "UNTOUCHABLE", "desc": "Win with 100% Hull intact.", "color": GREEN},
    "reflect_master": {"title": "NO U!", "desc": "Reflect a shot via Aegis Overcharge.", "color": GREEN},
    "missile_ace": {"title": "LOCK & LOAD", "desc": "Hit with a Homing Missile.", "color": ORANGE},
    "streak_3": {"title": "ACE PILOT", "desc": "Reach a 3-win streak.", "color": YELLOW},
    "asteroid_miner": {"title": "MINER", "desc": "Destroy 10 asteroids.", "color": GRAY},
    "wave_5": {"title": "BOSS SLAYER", "desc": "Defeat a Mothership Boss.", "color": MAGENTA},
    "collector": {"title": "FLEET ADMIRAL", "desc": "Unlock 5+ starfighters.", "color": GOLD},
}
MANUAL_SECTIONS = [
    ("CODM & TOUCH CONTROLS", CYAN, [
        "LEFT STICK: Steer & push outer rim (>84%) for Afterburner Sprint.",
        "FIRE STICK: Hold for Auto-Aim OR drag 360 deg for manual aim!",
        "SKILL, MSL & ULT: Simultaneous multi-touch buttons + HUD Editor.",
        "GRAZE DODGE: Dodge near enemy shots for +ULT, +Shield & +Shards!",
    ]),
    ("KILLSTREAKS & BOSS RUSH", YELLOW, [
        "3 KILLS: Overclock | 5 KILLS: Aegis Refill | 7 KILLS: Gold Salvo.",
        "10+ KILLS: Hypernova Blast + 10s 2X Shards Fever!",
        "BOSS RUSH: Battle Overlord, Leviathan & Void Emperor (+4 Cores).",
        "ELITE ACES: Golden aura enemies in waves drop +2 Nova Cores.",
    ]),
    ("PILOTS, PETS & CHIPS", GREEN, [
        "PILOTS: Nova, Viper, Titan & Kael grant unique passive perks.",
        "PETS: Wingman, Medic or Striker bots fly alongside you.",
        "TECH CHIPS: Mix up to 4 mods (Ricochet, Arc, Vampire, Salvo).",
        "EVO MASTERY: Win 3/8/15 matches with a ship for Golden Evo Lv.3!",
    ]),
    ("4P LAN SQUAD, CODES & RANKED", MAGENTA, [
        "4P WI-FI LAN: Same lobby & match for up to 4 Phones (Co-op / 2v2 / FFA)!",
        "GIFT CODES: Enter VORTEX17, STELLAR100, OVERDRIVE in Store!",
        "LUCK ROYALE: Daily Free Spin + 10-Spin Guaranteed Mythic Pity.",
        "RANKED: Climb Bronze -> Conqueror across 10 Campaign Sectors.",
    ]),
]

SQUAD_BONDS = {
    ("pilot_nova", "wingman"): {"name": "SOLAR SYNC", "desc": "+15% Shield & +15% Ult Charge", "sh": 1.15, "od": 1.15},
    ("pilot_titan", "medic"): {"name": "IRON AEGIS", "desc": "+20% Max HP & +25% Shield Regen", "hp": 1.20, "regen": 1.25},
    ("pilot_viper", "striker"): {"name": "APEX PREDATOR", "desc": "+12% Crit & +10% Speed", "crit": 0.12, "speed": 1.10},
    ("pilot_kael", "striker"): {"name": "PHANTOM STRIKE", "desc": "-15% Skill CD & +10% Crit", "cd": 0.85, "crit": 0.10},
}
DAILY_MODIFIERS = [
    {"id": "glass", "name": "GLASS CANNON", "desc": "2.5X DMG | 55% HP | 2X SHARDS", "dmg": 2.5, "hp": 0.55, "sh_mult": 2},
    {"id": "hyper", "name": "HYPER OVERDRIVE", "desc": "2X ULT CHARGE | -40% SKILL CD", "od": 2.0, "cd": 0.60, "sh_mult": 2},
    {"id": "salvo", "name": "MISSILE MAYHEM", "desc": "+4 MAX MISSILES | FAST REFILL", "msl": 4, "sh_mult": 2},
    {"id": "gauntlet", "name": "OVERLORD GAUNTLET", "desc": "BOSS + ESCORTS | +5 CORES WIN", "boss": True, "sh_mult": 2},
]
