import math
import random
import pygame
from config import ARENA_W, ARENA_H, WIDTH, BOSS_KEYS, CYAN, GOLD, GREEN, MAGENTA, ORANGE, RED, WHITE
from entities import Spaceship
from entities_world import PowerUp, HomingMissile


def spawn_test_targets(ships_assets, count=3):
    pool = [k for k in ships_assets if k not in BOSS_KEYS] or list(ships_assets.keys())
    res = []
    for i in range(count):
        e = Spaceship(ships_assets, ARENA_W - 220 - (i % 2) * 90, 170 + i * 175, pool[i % len(pool)], "right")
        e.max_hp = 160.0; e.health = 160.0; e.shield = 60.0; e.max_shield = 60.0
        e.name = f"TARGET DRONE {i + 1}"
        e.personality = "BALANCED"
        res.append(e)
    return res


def maybe_spawn_wave_event(wave_num, ships_assets, enemies, powerups, fonts, ui_icons, fx, sfx):
    if wave_num < 2:
        return None
    roll = random.random()
    if wave_num % 3 == 0 or roll < 0.35:
        pool = [k for k in ships_assets if k not in BOSS_KEYS] or list(ships_assets.keys())
        b = Spaceship(ships_assets, ARENA_W - 140, random.randint(150, ARENA_H - 130), random.choice(pool), "right")
        b.name = "BOUNTY ACE"; b.max_hp *= 1.15; b.health = b.max_hp; b.speed *= 1.18
        b.elite_tag = "BOUNTY"; b.bounty_timer = 900
        b.personality = "RUSHER"
        enemies.append(b)
        fx.add_shockwave(b.x, b.y, GOLD, 130)
        fx.add_text(b.x, b.y - 34, "BOUNTY ACE! (15s)", GOLD)
        sfx.play("boss")
        return ("BOUNTY ACE INBOUND! KILL IN 15s -> +3 CORES!", GOLD)
    if roll < 0.65:
        for _ in range(2):
            powerups.append(PowerUp(fonts, x=random.randint(360, ARENA_W - 360), y=random.randint(180, ARENA_H - 140), ui_icons=ui_icons))
        fx.add_text(ARENA_W // 2, 140, "SUPPLY CONVOY DROPPED!", CYAN)
        return ("SUPPLY CONVOY: BONUS POWERUPS!", CYAN)
    fx.spawn_orbs(ARENA_W // 2, ARENA_H // 2, 8, 2)
    fx.add_text(ARENA_W // 2, 140, "SHARD METEOR CACHE!", MAGENTA)
    return ("METEOR CACHE: BONUS SHARD ORBS!", MAGENTA)


def step_deep_combat(me_ship, enemies, missiles, fx, sfx, db, allow_meta, arena_mode):
    if "hellfire" in getattr(me_ship, "synergies", ()):
        acd = getattr(me_ship, "ability_cd", 0)
        if acd >= max(1, me_ship.ability_max_cd - 4) and not getattr(me_ship, "_hf_fired", False):
            me_ship._hf_fired = True; valid = [e for e in enemies if e.health > 0]
            tgt = min(valid, key=lambda e: math.hypot(e.x - me_ship.x, e.y - me_ship.y)) if valid else None
            for off in (-18, 18): missiles.append(HomingMissile(me_ship.x, me_ship.y, (me_ship.angle + off) % 360, me_ship.side, tgt, ORANGE, me_ship, 16.0, True, getattr(me_ship, "proj_assets", None)))
        elif acd < max(1, me_ship.ability_max_cd - 6): me_ship._hf_fired = False
    for en in enemies[:]:
        bt = getattr(en, "bounty_timer", 0)
        if bt > 0 and en.health > 0:
            en.bounty_timer = bt - 1
            if en.bounty_timer <= 0:
                fx.add_shockwave(en.x, en.y, CYAN, 100)
                fx.add_text(en.x, en.y - 26, "BOUNTY WARPED!", RED)
                enemies.remove(en)
        elif en.health <= 0 and getattr(en, "elite_tag", None) == "BOUNTY" and not getattr(en, "_bounty_paid", False):
            en._bounty_paid = True
            if allow_meta:
                db["shards"] = db.get("shards", 0) + 150
                db["gems"] = db.get("gems", 0) + 3
                fx.add_text(en.x, en.y - 46, "+150 SH & +3 CORES!", GOLD)


def draw_deep_hud(canvas, fonts, me_ship, enemies, mode):
    bounty = next((e for e in enemies if e.health > 0 and getattr(e, "bounty_timer", 0) > 0), None)
    if bounty:
        sec = int(math.ceil(bounty.bounty_timer / 60.0))
        ts = fonts["small"].render(f"BOUNTY WARP: {sec}S (+3 CORES)", True, GOLD if sec > 5 else RED)
        canvas.blit(ts, (WIDTH // 2 - ts.get_width() // 2, 76))
    if mode == "TEST_FLIGHT":
        info = fonts["small"].render(f"TEST FLIGHT SANDBOX  |  TOTAL DMG: {me_ship.damage_dealt}  |  PAUSE TO EXIT", True, GREEN)
        canvas.blit(info, (WIDTH // 2 - info.get_width() // 2, 76))
