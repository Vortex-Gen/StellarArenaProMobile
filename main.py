import math
import random
import pygame
from config import (
    WIDTH, HEIGHT, ARENA_W, ARENA_H, FPS, APP_TITLE,
    CYAN, MAGENTA, GREEN, YELLOW, GOLD, ORANGE, RED, PURPLE, WHITE, GRAY,
    SHARD_REWARDS,
)
from storage import load_db, save_db, load_settings, save_settings, unlock_achievement
from progression import get_ship_upgrades, advance_daily_mission, add_pilot_xp
from assets_loader import load_all_assets, load_splash_surface
from audio import SoundBank
from fx import ParallaxStarfield, FXManager, wrapped_delta, wrapped_dist, get_wrapped_positions
from entities import Spaceship, BossShip, AnimatedAsteroid, PowerUp, resolve_asteroid_collisions, ArenaHazards, DefenseDrone
from touch_controls import TouchControls
from perks import perk_draft_overlay
from monetization import get_ad_manager
from platform_android import init_android_platform, apply_immersive_mode, trigger_haptic
from ai import update_ai_ship
from camera import Camera2D, draw_radar_arrows
from lifecycle import handle_common_event, first_run_consent_modal, is_back_event, QUIT_TOKEN
from ui import (
    main_menu, hangar_select, settings_and_hud_screen,
    missions_modal, records_and_manual_screen, campaign_select_screen,
    pause_modal, CAMPAIGN_SECTORS,
)
from ui_overlays import lan_lobby_screen, lan_rematch_wait, second_wind_revive_modal, round_or_match_overlay
from viewport import Viewport

_ARENA_BG_CACHE = {}


def _get_arena_bg(bg_surf, target_size):
    sw, sh = bg_surf.get_size()
    tw, th = target_size
    if sw <= 0 or sh <= 0 or (sw, sh) == (tw, th):
        return bg_surf
    key = (id(bg_surf), tw, th)
    hit = _ARENA_BG_CACHE.get(key)
    if hit and hit[0] is bg_surf:
        return hit[1]
    if len(_ARENA_BG_CACHE) > 8:
        _ARENA_BG_CACHE.clear()
    sc = max(tw / float(sw), th / float(sh))
    nw, nh = max(tw, int(round(sw * sc))), max(th, int(round(sh * sc)))
    scaled = pygame.transform.smoothscale(bg_surf, (nw, nh))
    cropped = scaled.subsurface(((nw - tw) // 2, (nh - th) // 2, tw, th)).copy()
    if pygame.display.get_surface() is not None:
        cropped = cropped.convert()
    _ARENA_BG_CACHE[key] = (bg_surf, cropped)
    return cropped


def handle_ship_pair_collision(s1, s2, fx, sfx, arena_mode="box"):
    if not s1 or not s2 or s1.health <= 0 or s2.health <= 0:
        return
    dx, dy = s2.x - s1.x, s2.y - s1.y
    if arena_mode == "warp":
        if dx > ARENA_W * 0.5:
            dx -= ARENA_W
        elif dx < -ARENA_W * 0.5:
            dx += ARENA_W
        if dy > ARENA_H * 0.5:
            dy -= ARENA_H
        elif dy < -ARENA_H * 0.5:
            dy += ARENA_H
    dist = math.hypot(dx, dy)
    min_d = s1.radius + s2.radius
    if 0 < dist < min_d:
        nx, ny = dx / dist, dy / dist
        ov = (min_d - dist) * 0.5
        s1.x -= nx * ov
        s1.y -= ny * ov
        s2.x += nx * ov
        s2.y += ny * ov
        if arena_mode == "warp":
            s1.x %= ARENA_W; s1.y %= ARENA_H
            s2.x %= ARENA_W; s2.y %= ARENA_H
        vel_along = (s2.vx - s1.vx) * nx + (s2.vy - s1.vy) * ny
        if vel_along < 0:
            imp = -vel_along * 0.85
            s1.vx -= imp * nx; s1.vy -= imp * ny
            s2.vx += imp * nx; s2.vy += imp * ny
            fx.add_particles((s1.x + s2.x) * 0.5, (s1.y + s2.y) * 0.5, CYAN, 8, (1, 4), 12)
            sfx.play("hit", min_gap=0.12)


def draw_match_hud(canvas, fonts, me_ship, opp_ship, mode, wave_num, score, combo, sector_title, bg_name):
    pygame.draw.rect(canvas, (8, 12, 24), (0, 0, WIDTH, 66))
    pygame.draw.line(canvas, CYAN, (0, 66), (WIDTH, 66), 2)
    p1_hp_r = max(0.0, me_ship.health / max(1.0, me_ship.max_hp))
    p1_sh_r = max(0.0, me_ship.shield / max(1.0, me_ship.max_shield))
    p1_od_r = 1.0 if me_ship.overdrive_timer > 0 else (me_ship.overdrive_charge / 100.0)
    lbl_l = "P1" if mode == "LOCAL2P" else "YOU"
    canvas.blit(fonts["small"].render(f"{lbl_l}: {me_ship.name.upper()}", True, CYAN), (18, 6))
    pygame.draw.rect(canvas, (30, 16, 24), (18, 26, 260, 12), border_radius=4)
    pygame.draw.rect(canvas, GREEN if p1_hp_r > 0.3 else RED, (18, 26, int(260 * p1_hp_r), 12), border_radius=4)
    pygame.draw.rect(canvas, (14, 26, 44), (18, 41, 260, 8), border_radius=3)
    pygame.draw.rect(canvas, CYAN, (18, 41, int(260 * p1_sh_r), 8), border_radius=3)
    pygame.draw.rect(canvas, (32, 26, 12), (18, 52, 260, 6), border_radius=3)
    pygame.draw.rect(canvas, GOLD, (18, 52, int(260 * p1_od_r), 6), border_radius=3)

    if mode in ("WAVE", "CAMPAIGN"):
        top_lbl = sector_title if mode == "CAMPAIGN" else f"WAVE {wave_num}   |   SCORE {score}"
        t_c = fonts["ui_bold"].render(top_lbl, True, GOLD)
        canvas.blit(t_c, (WIDTH // 2 - t_c.get_width() // 2, 10))
        sub_lbl = f"COMBO {combo}x   |   SECTOR: {bg_name}" if combo > 1 else f"SECTOR: {bg_name}"
        t_s = fonts["tiny"].render(sub_lbl, True, YELLOW if combo > 1 else GRAY)
        canvas.blit(t_s, (WIDTH // 2 - t_s.get_width() // 2, 38))
    else:
        t_c = fonts["ui_bold"].render(f"{mode} DUEL   |   {bg_name}", True, GOLD)
        canvas.blit(t_c, (WIDTH // 2 - t_c.get_width() // 2, 20))

    if opp_ship and opp_ship.health > 0:
        rx = WIDTH - 278
        p2_hp_r = max(0.0, opp_ship.health / max(1.0, opp_ship.max_hp))
        p2_sh_r = max(0.0, opp_ship.shield / max(1.0, opp_ship.max_shield))
        nm2 = fonts["small"].render(opp_ship.name.upper(), True, MAGENTA)
        canvas.blit(nm2, (WIDTH - 18 - nm2.get_width(), 6))
        pygame.draw.rect(canvas, (30, 16, 24), (rx, 26, 260, 12), border_radius=4)
        pygame.draw.rect(canvas, MAGENTA, (rx, 26, int(260 * p2_hp_r), 12), border_radius=4)
        pygame.draw.rect(canvas, (14, 26, 44), (rx, 41, 260, 8), border_radius=3)
        pygame.draw.rect(canvas, ORANGE, (rx, 41, int(260 * p2_sh_r), 8), border_radius=3)


def apply_powerup_pickup(ship, pu, enemies, asteroids, bullets, fx, sfx, db, on_kill_cb, allow_meta=True):
    k = pu.kind
    if k == "shield":
        ship.shield = min(ship.max_shield, ship.shield + 45)
        fx.add_text(ship.x, ship.y - 24, "+SHIELD", CYAN)
    elif k == "repair":
        ship.health = min(ship.max_hp, ship.health + 35)
        fx.add_text(ship.x, ship.y - 24, "+REPAIR", GREEN)
    elif k == "overdrive":
        ship.overdrive_timer = 360
        fx.add_text(ship.x, ship.y - 24, "OVERDRIVE!", GOLD)
    elif k == "missile":
        ship.missiles = min(ship.max_missiles, ship.missiles + 2)
        fx.add_text(ship.x, ship.y - 24, "+2 MISSILES", ORANGE)
    elif k == "drone":
        ship.grant_drone()
        fx.add_text(ship.x, ship.y - 24, "DRONE ACTIVE", PURPLE)
    elif k == "chrono":
        for en in enemies:
            if en is not ship and getattr(en, "side", None) != getattr(ship, "side", object()):
                en.chrono_timer = 300
        fx.add_text(ship.x, ship.y - 24, "CHRONO SLOW!", CYAN)
    elif k == "magnet":
        ship.magnet_timer = 420
        fx.add_text(ship.x, ship.y - 24, "SHARD MAGNET!", MAGENTA)
    elif k == "nuke":
        fx.add_shockwave(ship.x, ship.y, RED, 360)
        fx.add_particles(ship.x, ship.y, ORANGE, 45, (3, 9))
        fx.trigger_shake(14, 4)
        sfx.play("nuke")
        for b in bullets[:]:
            if b["side"] != ship.side:
                bullets.remove(b)
        for en in enemies[:]:
            if en is not ship and getattr(en, "side", None) != getattr(ship, "side", object()) and en.health > 0:
                en.take_damage(75.0, fx, sfx, source_ship=ship, grant_invuln=False)
                if en.health <= 0 and not getattr(en, "_kill_counted", False):
                    en._kill_counted = True
                    on_kill_cb(en)
        for ast in asteroids[:]:
            asteroids.remove(ast)
            if allow_meta:
                db["asteroids_destroyed"] = db.get("asteroids_destroyed", 0) + 1
                if db["asteroids_destroyed"] >= 10:
                    unlock_achievement(db, "asteroid_miner", fx.add_achievement_toast)
                advance_daily_mission(db, "asteroids", 1)
    sfx.play("powerup")


def spawn_wave_enemies(ships_assets, wave_num, campaign_sector=None):
    if campaign_sector is not None:
        sec = CAMPAIGN_SECTORS[campaign_sector % len(CAMPAIGN_SECTORS)]
        pers = sec.get("personality", "BALANCED")
        if sec.get("boss", sec.get("is_boss", False)):
            b = BossShip(ships_assets, max(5, (campaign_sector + 1) * 2))
            b.personality = pers
            res = [b]
            extra = max(0, int(sec.get("enemies", 1)) - 1)
            if extra > 0:
                pool = list(ships_assets.keys())
                for i in range(extra):
                    sk = pool[(campaign_sector + i) % len(pool)]
                    e = Spaceship(ships_assets, ARENA_W - 260, 180 + i * 240, sk, "right")
                    e.max_hp *= (1.0 + campaign_sector * 0.05)
                    e.health = e.max_hp
                    e.personality = pers
                    res.append(e)
            return res
        count = max(1, int(sec.get("enemies", 1)))
        pool = list(ships_assets.keys())
        pref = sec.get("enemy_ship")
        res = []
        for i in range(count):
            sk = pref if (i == 0 and pref in ships_assets) else pool[(campaign_sector + i) % len(pool)]
            ey = ARENA_H // 2 if count == 1 else (180 + i * ((ARENA_H - 360) // max(1, count - 1)))
            e = Spaceship(ships_assets, ARENA_W - 220 - (i % 2) * 70, ey, sk, "right")
            e.max_hp *= (1.0 + campaign_sector * 0.08)
            e.health = e.max_hp
            e.personality = pers
            res.append(e)
        return res
    if wave_num % 5 == 0:
        b = BossShip(ships_assets, wave_num)
        b.personality = "TANK"
        return [b]
    pool = list(ships_assets.keys())
    pers_pool = ("BALANCED", "RUSHER", "SNIPER", "TANK")
    count = min(4, 1 + wave_num // 2)
    res = []
    for i in range(count):
        e = Spaceship(ships_assets, ARENA_W - 180 - (i % 2) * 90, 160 + i * 165, random.choice(pool), "right")
        e.max_hp *= (1.0 + (wave_num - 1) * 0.10)
        e.health = e.max_hp
        e.personality = pers_pool[(wave_num + i) % len(pers_pool)]
        res.append(e)
    return res


def draw_tutorial_banner(canvas, fonts, timer_frames):
    if timer_frames <= 0:
        return
    alpha = min(220, timer_frames * 4)
    surf = pygame.Surface((680, 74), pygame.SRCALPHA)
    pygame.draw.rect(surf, (10, 18, 34, alpha), (0, 0, 680, 74), border_radius=12)
    pygame.draw.rect(surf, (0, 240, 255, alpha), (0, 0, 680, 74), width=2, border_radius=12)
    t1 = fonts["small"].render("LEFT STICK: MOVE & AIM   |   RIGHT: AUTO-FIRE, SKILL & MISSILE", True, GOLD)
    t2 = fonts["tiny"].render("DESTROY ENEMIES, GRAB POWER-UPS, AND WATCH OFF-SCREEN RADAR ARROWS!", True, WHITE)
    surf.blit(t1, (340 - t1.get_width() // 2, 14))
    surf.blit(t2, (340 - t2.get_width() // 2, 42))
    canvas.blit(surf, (WIDTH // 2 - 340, 78))


def _emit_lan_fx(sess, payload):
    if sess and sess.connected:
        sess.send_event(payload)


def _apply_lan_fx(ev, fx, sfx):
    t = ev.get("t")
    if t == "exp":
        fx.add_shockwave(ev["x"], ev["y"], tuple(ev["c"]), ev.get("r", 95))
        fx.add_particles(ev["x"], ev["y"], tuple(ev["c"]), 22, (2, 6))
        fx.trigger_shake(ev.get("sh", 7), 3)
    elif t == "hit":
        fx.add_particles(ev["x"], ev["y"], tuple(ev["c"]), 6, (1, 4), 12)
    elif t == "txt":
        fx.add_text(ev["x"], ev["y"], ev["s"], tuple(ev["c"]))
    elif t == "sfx":
        sfx.play(ev["k"], min_gap=0.05)


def _sync_lan_ship_visuals(shp, sd, fx):
    ox, oy = shp.x, shp.y
    nx, ny = float(sd["x"]), float(sd["y"])
    if abs(nx - ox) > ARENA_W * 0.4 or abs(ny - oy) > ARENA_H * 0.4:
        shp.trail.clear()
    shp.x, shp.y, shp.angle = nx, ny, float(sd["a"])
    shp.vx, shp.vy = float(sd.get("vx", 0.0)), float(sd.get("vy", 0.0))
    shp.health, shp.shield = float(sd["hp"]), float(sd["sh"])
    shp.overdrive_timer = int(sd.get("od", 0))
    shp.overdrive_charge = float(sd.get("odc", shp.overdrive_charge))
    shp.reflect_timer = int(sd.get("rf", 0))
    shp.missiles = int(sd.get("msl", shp.missiles))
    shp.ability_cd = int(sd.get("acd", 0))
    shp.thrusting = bool(sd.get("thr", False))
    shp.invuln_timer = int(sd.get("inv", 0))
    shp.hit_flash = int(sd.get("hf", 0))
    shp.damage_dealt = int(sd.get("dmg", shp.damage_dealt))
    rad = math.radians(shp.angle)
    shp.trail.append((shp.x - math.cos(rad) * 22, shp.y + math.sin(rad) * 22))
    if shp.thrusting:
        fx.add_particles(shp.x - math.cos(rad) * 26, shp.y + math.sin(rad) * 26, GOLD if shp.overdrive_timer > 0 else ORANGE, 2, (1.2, 3.2), 14, 2.2)
    if sd.get("dr"):
        if shp.drone is None:
            shp.drone = DefenseDrone(shp)
        ang = float(sd.get("da", 0.0))
        shp.drone.orbit_ang = ang
        shp.drone.x = shp.x + math.cos(ang) * 54
        shp.drone.y = shp.y + math.sin(ang) * 54
    else:
        shp.drone = None


def _draw_lan_asteroids(arena_surf, assets, lan_ast_snap, arena_mode):
    for a in lan_ast_snap:
        ax, ay, rad = float(a["x"]), float(a["y"]), int(a.get("r", 35))
        frames = assets["ast_large"] if a.get("t", 1) else assets["ast_small"]
        fidx, hf = int(a.get("f", 0)), int(a.get("hf", 0))
        for px, py in get_wrapped_positions(ax, ay, rad + 6, arena_mode):
            sx, sy = int(px), int(py)
            if frames:
                fr = frames[fidx % len(frames)]
                arena_surf.blit(fr, fr.get_rect(center=(sx, sy)).topleft)
                if hf > 0:
                    pygame.draw.circle(arena_surf, WHITE, (sx, sy), rad, 2)
            else:
                pygame.draw.circle(arena_surf, WHITE if hf > 0 else GRAY, (sx, sy), rad)


def _draw_lan_powerups(arena_surf, fonts, lan_pu_snap, pu_cache):
    for p in lan_pu_snap:
        kind = p.get("k", "shield")
        pu = pu_cache.get(kind)
        if pu is None:
            pu = PowerUp(fonts, kind=kind)
            pu_cache[kind] = pu
        pu.x, pu.y = float(p["x"]), float(p["y"])
        pu.life = int(p.get("l", 300))
        pu.pulse += 0.1
        pu.draw(arena_surf, 0.0, 0.0)


def _draw_lan_missiles(arena_surf, lan_msl_snap, fx):
    for m in lan_msl_snap:
        sx, sy, ang = float(m["x"]), float(m["y"]), float(m.get("a", 0.0))
        col = tuple(m.get("c", list(ORANGE)))
        rad = math.radians(ang)
        tip = (int(sx + math.cos(rad) * 11), int(sy - math.sin(rad) * 11))
        tl = (int(sx + math.cos(rad + 2.4) * 8), int(sy - math.sin(rad + 2.4) * 8))
        tr = (int(sx + math.cos(rad - 2.4) * 8), int(sy - math.sin(rad - 2.4) * 8))
        pygame.draw.polygon(arena_surf, col, [tip, tl, tr])
        pygame.draw.circle(arena_surf, WHITE, tip, 3)
        fx.add_particles(sx - math.cos(rad) * 8, sy + math.sin(rad) * 8, ORANGE, 1, (0.4, 1.2), 8, 2.0)


def run_match(screen, canvas, viewport, clock, assets, db, sfx, settings, touch_ctrl, mode, p1_ship, p2_ship, ai_diff, arena_mode, bg_idx, lan_info=None, sector_idx=0):
    fonts, ships_assets, bgs = assets["fonts"], assets["ships"], assets["bgs"]
    fx = FXManager(fonts)
    fx.quality = settings.get("gfx_quality", "HIGH")
    stars = ParallaxStarfield(ARENA_W, ARENA_H)
    hazards = ArenaHazards()
    cam = Camera2D(WIDTH, HEIGHT, ARENA_W, ARENA_H)
    haptics_on = bool(settings.get("haptics", True))
    is_lan_client = bool(mode == "LAN" and lan_info and lan_info[1] == "client")
    is_lan_host = bool(mode == "LAN" and lan_info and lan_info[1] == "host")
    lan_sess = lan_info[0] if lan_info else None
    allow_meta = (mode != "LOCAL2P")

    eq_skin, eq_trail = db.get("equipped_skin", "default"), db.get("equipped_trail", "default")
    if is_lan_client:
        p1 = Spaceship(ships_assets, 230, ARENA_H // 2, p2_ship, "left", lan_info[4].get("upgrades", {}), lan_info[4].get("skin", "default"), lan_info[4].get("trail", "default"))
        p2 = Spaceship(ships_assets, ARENA_W - 230, ARENA_H // 2, p1_ship, "right", get_ship_upgrades(db, p1_ship), eq_skin, eq_trail)
        me_ship, opp_ship = p2, p1
    else:
        p1 = Spaceship(ships_assets, 230, ARENA_H // 2, p1_ship, "left", get_ship_upgrades(db, p1_ship), eq_skin, eq_trail)
        p2, me_ship, opp_ship = None, p1, None

    wave_num, score, combo, combo_timer, shards_run = 1, 0, 0, 0, 0
    revive_used = False
    sec_cfg = CAMPAIGN_SECTORS[sector_idx % len(CAMPAIGN_SECTORS)]
    sec_title = f"S{sector_idx + 1}: {sec_cfg.get('name', sec_cfg.get('title', 'SECTOR'))}"
    eff_ai_diff = sec_cfg.get("ai_diff", ai_diff) if mode == "CAMPAIGN" else ai_diff
    if mode == "CAMPAIGN":
        raw_ar = sec_cfg.get("arena_mode", sec_cfg.get("arena", arena_mode))
        arena_mode = "walls" if raw_ar == "cage" else raw_ar

    if mode in ("ARCADE", "LOCAL2P", "LAN"):
        if not is_lan_client:
            p2_upgs = get_ship_upgrades(db, p2_ship) if mode == "LOCAL2P" else (lan_info[4].get("upgrades", {}) if lan_info else {})
            p2_skin = lan_info[4].get("skin", "default") if lan_info else "default"
            p2_trail = lan_info[4].get("trail", "default") if lan_info else "default"
            p2 = Spaceship(ships_assets, ARENA_W - 230, ARENA_H // 2, p2_ship, "right", p2_upgs, p2_skin, p2_trail)
            opp_ship = p2
        enemies = [opp_ship]
    elif mode == "CAMPAIGN":
        enemies = spawn_wave_enemies(ships_assets, 1, campaign_sector=sector_idx)
        opp_ship = enemies[0]
    else:
        enemies = spawn_wave_enemies(ships_assets, wave_num)
        opp_ship = enemies[0]

    sfx.play_bgm("boss" if any(isinstance(e, BossShip) for e in enemies) else "battle")
    bullets, missiles, powerups, lan_ast_snap, lan_msl_snap, lan_pu_snap = [], [], [], [], [], []
    lan_pu_cache = {}
    asteroids = [AnimatedAsteroid(assets["ast_large"], assets["ast_small"]) for _ in range(4)]
    arena_surf = pygame.Surface((ARENA_W, ARENA_H)).convert()
    pu_timer, accum, step_dt = 300, 0.0, 1.0 / 60.0
    tut_timer = 360 if not settings.get("tutorial_done", False) else 0
    if tut_timer > 0:
        settings["tutorial_done"] = True
        save_settings(settings)
    touch_ctrl.reset()

    def _on_enemy_kill(en):
        nonlocal score, combo, combo_timer, shards_run
        me_ship.on_enemy_destroyed(fx)
        combo += 1
        combo_timer = 210
        is_b = isinstance(en, BossShip)
        fx.add_shockwave(en.x, en.y, GOLD if is_b else ORANGE, 160 if is_b else 95)
        fx.add_particles(en.x, en.y, ORANGE, 32 if is_b else 20, (2, 7))
        fx.trigger_shake(12 if is_b else 7, 3)
        sfx.play("explosion")
        if is_lan_host:
            _emit_lan_fx(lan_sess, {"t": "exp", "x": round(en.x, 1), "y": round(en.y, 1), "c": list(ORANGE), "r": 120, "sh": 10})
            _emit_lan_fx(lan_sess, {"t": "sfx", "k": "explosion"})
        trigger_haptic(haptics_on, 45 if is_b else 25)
        if allow_meta:
            db["best_combo"] = max(db.get("best_combo", 0), combo)
            shards_run += SHARD_REWARDS["boss_kill"] if is_b else (22 + combo * 3)
            score += (1000 if is_b else 150) * max(1, combo)
            advance_daily_mission(db, "kills", 1)
            if is_b:
                db["gems"] = db.get("gems", 0) + SHARD_REWARDS["boss_gems"]
                advance_daily_mission(db, "boss", 1)
                unlock_achievement(db, "wave_5", fx.add_achievement_toast)

    def _lan_result_screen(won, p1_dmg):
        earned = (SHARD_REWARDS["match_win"] if won else SHARD_REWARDS["match_loss"]) * (2 if db.get("vip_pass", False) else 1)
        db["matches"] = db.get("matches", 0) + 1
        db["total_damage"] = db.get("total_damage", 0) + int(p1_dmg)
        if won:
            db["p1_wins"] = db.get("p1_wins", 0) + 1
        db["shards"] = db.get("shards", 0) + earned
        save_db(db)
        return round_or_match_overlay(
            screen, canvas, viewport, clock, assets, sfx, db,
            "VICTORY!" if won else "DEFEAT",
            "LAN DUEL COMPLETE", GREEN if won else RED,
            [f"REWARD: +{earned} STAR SHARDS", f"DAMAGE: {int(p1_dmg)}"],
            allow_ad_double=True, shards_earned=earned,
        )

    while True:
        accum += min(0.05, clock.tick(FPS) / 1000.0)
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport):
                return QUIT_TOKEN, sector_idx
            if is_back_event(ev) or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_p):
                touch_ctrl.reset()
                act = pause_modal(screen, canvas, viewport, clock, fonts, sfx, settings, touch_ctrl, assets=assets, hide_restart=(mode == "LAN"))
                bg_idx = int(settings.get("bg_idx", bg_idx))
                touch_ctrl.reset()
                if act != "RESUME":
                    return act, sector_idx
            touch_ctrl.handle_event(ev)

        if touch_ctrl.consume_pause():
            touch_ctrl.reset()
            act = pause_modal(screen, canvas, viewport, clock, fonts, sfx, settings, touch_ctrl, assets=assets, hide_restart=(mode == "LAN"))
            bg_idx = int(settings.get("bg_idx", bg_idx))
            touch_ctrl.reset()
            if act != "RESUME":
                return act, sector_idx
        if touch_ctrl.consume_autofire():
            sfx.play("click")

        while accum >= step_dt:
            accum -= step_dt
            if tut_timer > 0:
                tut_timer -= 1
            if fx.hitstop > 0:
                fx.hitstop -= 1
                continue
            if combo_timer > 0:
                combo_timer -= 1
                if combo_timer == 0:
                    combo = 0

            keys = pygame.key.get_pressed()
            c1 = settings["controls"]["p1"]
            t_act = touch_ctrl.get_p1_actions(me_ship)

            if is_lan_client:
                lan_sess.poll()
                for ev_fx in lan_sess.pop_events():
                    _apply_lan_fx(ev_fx, fx, sfx)
                if lan_sess.latest_match_over:
                    ov = lan_sess.latest_match_over
                    return _lan_result_screen(ov.get("winner") == "p2", ov.get("p2_dmg", 0)), sector_idx
                if not lan_sess.connected:
                    return "MENU", sector_idx
                t_act["thrust"] = max(1.0 if keys[c1["thrust"]] else 0.0, t_act["thrust"])
                kb_trn = (1.0 if keys[c1["left"]] else 0.0) - (1.0 if keys[c1["right"]] else 0.0)
                t_act["turn"] = kb_trn if abs(kb_trn) > 0.01 else t_act["turn"]
                for k_act in ("brake", "fire", "ability", "missile"):
                    t_act[k_act] = bool(keys[c1[k_act]]) or t_act[k_act]
                lan_sess.send_input(t_act)
                st = lan_sess.latest_state
                if st:
                    for shp, key_s in ((p1, "p1"), (p2, "p2")):
                        sd = st.get(key_s)
                        if shp and sd:
                            _sync_lan_ship_visuals(shp, sd, fx)
                    bullets = st.get("b", [])
                    lan_ast_snap = st.get("ast", [])
                    lan_msl_snap = st.get("msl", [])
                    lan_pu_snap = st.get("pu", [])
                    hz = st.get("hz")
                    hazards.pulse += 0.08
                    if hz:
                        hazards.active_kind = hz.get("k")
                        hazards.timer = hz.get("t", 0)
                        hazards.pos1 = tuple(hz.get("p1", (ARENA_W // 2, ARENA_H // 2)))
                        hazards.pos2 = tuple(hz.get("p2", (ARENA_W // 2, ARENA_H // 2)))
                        hazards.flare_y = hz.get("fy", ARENA_H // 2)
                        hazards.mines = hz.get("m", [])
                    else:
                        hazards.active_kind = None
                fx.update()
            else:
                if p1.health > 0:
                    kb_trn = (1.0 if keys[c1["left"]] else 0.0) - (1.0 if keys[c1["right"]] else 0.0)
                    p1.move(max(1.0 if keys[c1["thrust"]] else 0.0, t_act["thrust"]), bool(keys[c1["brake"]]) or t_act["brake"], kb_trn if abs(kb_trn) > 0.01 else t_act["turn"], arena_mode, fx)
                    if bool(keys[c1["fire"]]) or t_act["fire"]:
                        if settings.get("aim_assist", True):
                            alive_e = [e for e in enemies if e.health > 0]
                            if alive_e:
                                tgt = min(alive_e, key=lambda e: wrapped_dist(p1.x, p1.y, e.x, e.y, arena_mode))
                                adx, ady = wrapped_delta(p1.x, p1.y, tgt.x, tgt.y, arena_mode)
                                diff = (math.degrees(math.atan2(-ady, adx)) % 360 - p1.angle + 180) % 360 - 180
                                if abs(diff) < 14:
                                    p1.angle = (p1.angle + diff * 0.28) % 360
                        p1.shoot(bullets, fx, sfx)
                    if bool(keys[c1["ability"]]) or t_act["ability"]:
                        p1.activate_ability(bullets, enemies, fx, sfx, arena_mode)
                    if bool(keys[c1["missile"]]) or t_act["missile"]:
                        p1.shoot_missile(missiles, enemies, fx, sfx, arena_mode)
                    if p1.drone:
                        p1.drone.update(enemies, bullets, arena_mode, sfx)
                if p2 is not None and p2.health > 0 and getattr(p2, "drone", None) is not None:
                    p2.drone.update([p1], bullets, arena_mode, sfx)

                if mode == "LOCAL2P" and p2 and p2.health > 0:
                    c2 = settings["controls"]["p2"]
                    p2.move(1.0 if keys[c2["thrust"]] else 0.0, bool(keys[c2["brake"]]), (1.0 if keys[c2["left"]] else 0.0) - (1.0 if keys[c2["right"]] else 0.0), arena_mode, fx)
                    if keys[c2["fire"]]:
                        p2.shoot(bullets, fx, sfx)
                    if keys[c2["ability"]]:
                        p2.activate_ability(bullets, [p1], fx, sfx, arena_mode)
                    if keys[c2["missile"]]:
                        p2.shoot_missile(missiles, [p1], fx, sfx, arena_mode)
                elif is_lan_host:
                    lan_sess.poll()
                    if not lan_sess.connected:
                        return "MENU", sector_idx
                    rin = lan_sess.latest_input
                    if p2 and p2.health > 0 and rin:
                        p2.move(rin.get("thrust", 0.0), rin.get("brake", False), rin.get("turn", 0.0), arena_mode, fx)
                        if rin.get("fire"):
                            p2.shoot(bullets, fx, sfx)
                        if rin.get("ability"):
                            p2.activate_ability(bullets, [p1], fx, sfx, arena_mode)
                        if rin.get("missile"):
                            p2.shoot_missile(missiles, [p1], fx, sfx, arena_mode)
                else:
                    for en in enemies:
                        if en.health > 0:
                            if isinstance(en, BossShip):
                                en.update_boss([p1], bullets, fx, sfx)
                            else:
                                update_ai_ship(en, p1, asteroids, powerups, bullets, missiles, arena_mode, eff_ai_diff, fx, sfx, getattr(en, "personality", "BALANCED"))

                all_ships = [p1] + [e for e in enemies if e and e.health > 0]
                for i in range(len(all_ships)):
                    for j in range(i + 1, len(all_ships)):
                        handle_ship_pair_collision(all_ships[i], all_ships[j], fx, sfx, arena_mode)

                if settings.get("arena_events", True):
                    hazards.update(all_ships, bullets, missiles, arena_mode, fx, sfx)

                for b in bullets[:]:
                    b["x"] += b["vx"]
                    b["y"] += b["vy"]
                    b["life"] -= 1
                    if arena_mode == "warp":
                        b["x"] %= ARENA_W
                        b["y"] %= ARENA_H
                    elif b["x"] < 0 or b["x"] > ARENA_W or b["y"] < 0 or b["y"] > ARENA_H:
                        bullets.remove(b)
                        continue
                    if b["life"] <= 0:
                        bullets.remove(b)
                        continue
                    hit_done = False
                    for shp in all_ships:
                        if shp.side != b["side"] and shp.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                            if shp.reflect_timer > 0:
                                b["side"], b["vx"], b["vy"], b["color"] = shp.side, -b["vx"], -b["vy"], GREEN
                                sfx.play("shield")
                                if shp is p1 and allow_meta:
                                    unlock_achievement(db, "reflect_master", fx.add_achievement_toast)
                                break
                            else:
                                src = p1 if b["side"] == "left" else p2
                                shp.take_damage(b["damage"], fx, sfx, source_ship=src, grant_invuln=False, is_crit=b.get("crit", False))
                                fx.add_particles(b["x"], b["y"], b["color"], 6, (1, 4), 12)
                                sfx.play("hit", min_gap=0.05)
                                if is_lan_host:
                                    _emit_lan_fx(lan_sess, {"t": "hit", "x": round(b["x"], 1), "y": round(b["y"], 1), "c": list(b["color"])})
                                    _emit_lan_fx(lan_sess, {"t": "sfx", "k": "hit"})
                                if shp is p1:
                                    trigger_haptic(haptics_on, 16)
                            hit_done = True
                            break
                    if hit_done and b in bullets:
                        bullets.remove(b)
                        continue
                    for ast in asteroids[:]:
                        if ast.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                            ast.hp -= b["damage"]
                            ast.hit_flash = 3
                            if b in bullets:
                                bullets.remove(b)
                            if ast.hp <= 0:
                                asteroids.remove(ast)
                                fx.add_particles(ast.x, ast.y, GRAY, 14, (1.5, 5))
                                sfx.play("explosion")
                                if is_lan_host:
                                    _emit_lan_fx(lan_sess, {"t": "exp", "x": round(ast.x, 1), "y": round(ast.y, 1), "c": list(GRAY), "r": 50, "sh": 4})
                                if allow_meta:
                                    db["asteroids_destroyed"] = db.get("asteroids_destroyed", 0) + 1
                                    advance_daily_mission(db, "asteroids", 1)
                                    shards_run += SHARD_REWARDS["asteroid"]
                                    if db["asteroids_destroyed"] >= 10:
                                        unlock_achievement(db, "asteroid_miner", fx.add_achievement_toast)
                                if ast.size_tier == "large":
                                    for _ in range(2):
                                        asteroids.append(AnimatedAsteroid(assets["ast_large"], assets["ast_small"], ast.x, ast.y, "small"))
                            break

                for m in missiles[:]:
                    if not m.update(arena_mode, fx):
                        missiles.remove(m)
                        continue
                    for shp in all_ships:
                        if shp.side != m.side and shp.hits_point(m.x, m.y, m.radius, arena_mode):
                            shp.take_damage(m.damage, fx, sfx, source_ship=m.owner, grant_invuln=False)
                            fx.add_shockwave(m.x, m.y, ORANGE, 85)
                            sfx.play("explosion")
                            if is_lan_host:
                                _emit_lan_fx(lan_sess, {"t": "exp", "x": round(m.x, 1), "y": round(m.y, 1), "c": list(ORANGE), "r": 85, "sh": 8})
                                _emit_lan_fx(lan_sess, {"t": "sfx", "k": "explosion"})
                            if m.side == "left" and allow_meta:
                                unlock_achievement(db, "missile_ace", fx.add_achievement_toast)
                            missiles.remove(m)
                            break

                for en in enemies:
                    if en.health <= 0 and not getattr(en, "_kill_counted", False):
                        en._kill_counted = True
                        _on_enemy_kill(en)

                for ast in asteroids:
                    ast.update(arena_mode)
                resolve_asteroid_collisions(asteroids, arena_mode)
                if len(asteroids) < 3 and random.random() < 0.01:
                    asteroids.append(AnimatedAsteroid(assets["ast_large"], assets["ast_small"]))

                pu_timer -= 1
                if pu_timer <= 0 and len(powerups) < 3:
                    powerups.append(PowerUp(fonts))
                    pu_timer = 420
                for pu in powerups[:]:
                    if not pu.update():
                        powerups.remove(pu)
                        continue
                    for shp in all_ships:
                        if shp.magnet_timer > 0 and wrapped_dist(shp.x, shp.y, pu.x, pu.y, arena_mode) < 280:
                            mdx, mdy = wrapped_delta(pu.x, pu.y, shp.x, shp.y, arena_mode)
                            md = max(1.0, math.hypot(mdx, mdy))
                            pu.x += (mdx / md) * 4.5
                            pu.y += (mdy / md) * 4.5
                        if shp.hits_point(pu.x, pu.y, pu.radius, arena_mode):
                            apply_powerup_pickup(shp, pu, enemies, asteroids, bullets, fx, sfx, db, _on_enemy_kill, allow_meta)
                            powerups.remove(pu)
                            break

                if is_lan_host:
                    def _pack_shp(s):
                        return {
                            "x": round(s.x, 1), "y": round(s.y, 1), "a": round(s.angle, 1),
                            "vx": round(s.vx, 2), "vy": round(s.vy, 2),
                            "hp": round(s.health, 1), "sh": round(s.shield, 1),
                            "od": s.overdrive_timer, "odc": round(s.overdrive_charge, 1), "rf": s.reflect_timer,
                            "msl": s.missiles, "acd": s.ability_cd,
                            "thr": s.thrusting, "inv": s.invuln_timer,
                            "hf": getattr(s, "hit_flash", 0), "dmg": int(s.damage_dealt),
                            "dr": 1 if s.drone else 0,
                            "da": round(s.drone.orbit_ang, 2) if s.drone else 0,
                        }
                    hz_pkt = None
                    if hazards.active_kind:
                        hz_pkt = {"k": hazards.active_kind, "t": hazards.timer, "p1": list(hazards.pos1), "p2": list(hazards.pos2), "fy": hazards.flare_y, "m": hazards.mines}
                    lan_sess.send_state({
                        "p1": _pack_shp(p1),
                        "p2": _pack_shp(p2) if p2 else None,
                        "b": [{"x": round(b["x"], 1), "y": round(b["y"], 1), "radius": b["radius"], "color": list(b["color"])} for b in bullets[:40]],
                        "ast": [{"x": round(a.x, 1), "y": round(a.y, 1), "r": int(a.radius), "t": 1 if a.size_tier == "large" else 0, "f": int(a.frame_idx), "hf": int(a.hit_flash)} for a in asteroids[:8]],
                        "msl": [{"x": round(m.x, 1), "y": round(m.y, 1), "a": round(m.angle, 1), "c": list(m.color)} for m in missiles[:10]],
                        "pu": [{"x": round(p.x, 1), "y": round(p.y, 1), "k": p.kind, "l": int(p.life)} for p in powerups[:5]],
                        "hz": hz_pkt,
                    })
                fx.update()

            if is_lan_host and (p1.health <= 0 or (p2 and p2.health <= 0)):
                winner = "p2" if p1.health <= 0 else "p1"
                lan_sess.send_match_over({"winner": winner, "p1_dmg": int(p1.damage_dealt), "p2_dmg": int(p2.damage_dealt if p2 else 0)})
                lan_sess.flush_tx_wait(0.45)
                return _lan_result_screen(winner == "p1", p1.damage_dealt), sector_idx

            if me_ship.health <= 0 and not is_lan_client:
                if mode == "LOCAL2P":
                    sfx.play("win")
                    return round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, "PLAYER 2 WINS!", "LOCAL DUEL COMPLETE", MAGENTA, [f"P1 DMG: {p1.damage_dealt}   |   P2 DMG: {p2.damage_dealt if p2 else 0}"]), sector_idx
                if mode in ("WAVE", "CAMPAIGN") and not revive_used:
                    revive_used = True
                    touch_ctrl.reset()
                    rev_res = second_wind_revive_modal(screen, canvas, viewport, clock, assets, sfx, db)
                    if rev_res == QUIT_TOKEN:
                        return QUIT_TOKEN, sector_idx
                    if rev_res:
                        me_ship.health, me_ship.shield, me_ship.invuln_timer = me_ship.max_hp * 0.75, me_ship.max_shield, 150
                        fx.add_shockwave(me_ship.x, me_ship.y, GOLD, 220)
                        touch_ctrl.reset()
                        continue
                db["matches"] = db.get("matches", 0) + 1
                db["p1_streak"] = 0
                db["ai_wins"] = db.get("ai_wins", 0) + 1
                db["total_damage"] = db.get("total_damage", 0) + me_ship.damage_dealt
                earned = (SHARD_REWARDS["match_loss"] + shards_run) * (2 if db.get("vip_pass", False) else 1)
                db["shards"] = db.get("shards", 0) + earned
                lvl_ups = add_pilot_xp(db, 90 + wave_num * 25)
                save_db(db)
                rew_lines = [f"STAR SHARDS EARNED: +{earned}", f"DAMAGE DEALT: {me_ship.damage_dealt}"] + [f"LEVEL UP -> LV.{lv}! (+{bs} SH, +{bg} CORES)" for lv, bs, bg in lvl_ups]
                sfx.play("explosion")
                return round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, "DEFEAT", "SQUADRON HULL BREACHED", RED, rew_lines, is_campaign=(mode == "CAMPAIGN"), campaign_won=False, allow_ad_double=True, shards_earned=earned), sector_idx

            if not is_lan_client and all(e.health <= 0 for e in enemies):
                if mode == "LOCAL2P":
                    sfx.play("win")
                    return round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, "PLAYER 1 WINS!", "LOCAL DUEL COMPLETE", GREEN, [f"P1 DMG: {p1.damage_dealt}   |   P2 DMG: {p2.damage_dealt if p2 else 0}"]), sector_idx
                if mode == "WAVE":
                    shards_run += SHARD_REWARDS["wave_clear"]
                    db["best_wave"] = max(db.get("best_wave", 0), wave_num)
                    save_db(db)
                    wave_num += 1
                    touch_ctrl.reset()
                    if perk_draft_overlay(screen, canvas, viewport, clock, fonts, sfx, [me_ship]) == QUIT_TOKEN:
                        return QUIT_TOKEN, sector_idx
                    touch_ctrl.reset()
                    bullets.clear()
                    missiles.clear()
                    powerups.clear()
                    hazards = ArenaHazards()
                    enemies = spawn_wave_enemies(ships_assets, wave_num)
                    opp_ship = enemies[0]
                    sfx.play_bgm("boss" if any(isinstance(e, BossShip) for e in enemies) else "battle")
                    continue

                is_final = (mode == "CAMPAIGN" and sector_idx == len(CAMPAIGN_SECTORS) - 1)
                db["matches"] = db.get("matches", 0) + 1
                db["p1_wins"] = db.get("p1_wins", 0) + 1
                db["p1_streak"] = db.get("p1_streak", 0) + 1
                db["best_streak"] = max(db.get("best_streak", 0), db["p1_streak"])
                db["total_damage"] = db.get("total_damage", 0) + me_ship.damage_dealt
                sw = db.setdefault("ship_wins", {})
                sw[p1_ship] = sw.get(p1_ship, 0) + 1
                advance_daily_mission(db, "wins", 1)
                toast_str = None
                if unlock_achievement(db, "first_blood", fx.add_achievement_toast):
                    toast_str = "ACHIEVEMENT UNLOCKED: FIRST BLOOD!"
                if me_ship.health >= me_ship.max_hp * 0.99 and unlock_achievement(db, "untouchable", fx.add_achievement_toast):
                    toast_str = "ACHIEVEMENT UNLOCKED: UNTOUCHABLE!"
                if db["p1_streak"] >= 3 and unlock_achievement(db, "streak_3", fx.add_achievement_toast):
                    toast_str = "ACHIEVEMENT UNLOCKED: UNSTOPPABLE (3X STREAK)!"
                stars_earned = 3 if me_ship.health > me_ship.max_hp * 0.7 else (2 if me_ship.health > me_ship.max_hp * 0.35 else 1)
                sec_bonus_sh = int(sec_cfg.get("reward", sec_cfg.get("shard_reward", 150))) if mode == "CAMPAIGN" else 0
                if mode == "CAMPAIGN":
                    cmap = db.setdefault("campaign_stars", {})
                    cmap[str(sector_idx)] = max(int(cmap.get(str(sector_idx), 0)), stars_earned)
                if is_final:
                    sec_bonus_sh += 500
                    toast_str = "ALL 10 SECTORS CONQUERED! +500 BONUS SHARDS"
                earned = (SHARD_REWARDS["match_win"] + shards_run + sec_bonus_sh) * (2 if db.get("vip_pass", False) else 1)
                db["shards"] = db.get("shards", 0) + earned
                lvl_ups = add_pilot_xp(db, 180 + stars_earned * 40)
                save_db(db)
                rew_lines = [f"VICTORY REWARD: +{earned} STAR SHARDS", f"PILOT RATING: {'*' * stars_earned}   |   DMG: {me_ship.damage_dealt}"] + [f"LEVEL UP -> LV.{lv}! (+{bs} SH, +{bg} CORES)" for lv, bs, bg in lvl_ups]
                sfx.play("win")
                hdr_t = "CAMPAIGN COMPLETED!" if is_final else ("SECTOR CLEARED!" if mode == "CAMPAIGN" else "VICTORY!")
                next_sec = sector_idx if is_final else (sector_idx + 1) % len(CAMPAIGN_SECTORS)
                return round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, hdr_t, sec_title if mode == "CAMPAIGN" else "ENEMY SQUADRON ELIMINATED", GOLD if is_final else GREEN, rew_lines, is_campaign=(mode == "CAMPAIGN"), campaign_won=True, is_final_sector=is_final, allow_ad_double=True, shards_earned=earned, toast_msg=toast_str), next_sec

        cam_mode = "ARENA" if settings.get("camera_mode", "FOLLOW") == "ARENA" else "FOLLOW"
        focus_ships = [p1, p2] if (mode == "LOCAL2P" and p2) else [me_ship]
        cam_x, cam_y, zoom = cam.update(focus_ships, cam_mode, fx.shake)
        vx, vy, vw, vh = cam.visible_rect()

        arena_surf.fill((6, 10, 22))
        if bgs:
            bg_name, bg_surf = bgs[bg_idx % len(bgs)]
            arena_surf.blit(_get_arena_bg(bg_surf, arena_surf.get_size()), (0, 0))
        else:
            bg_name = "DEEP SPACE"
        stars.update_and_draw(arena_surf, me_ship.vx * 0.12, me_ship.vy * 0.12)
        hazards.draw(arena_surf, 0.0, 0.0)
        if is_lan_client:
            _draw_lan_asteroids(arena_surf, assets, lan_ast_snap, arena_mode)
            _draw_lan_powerups(arena_surf, fonts, lan_pu_snap, lan_pu_cache)
        else:
            for ast in asteroids:
                ast.draw(arena_surf, arena_mode, 0.0, 0.0)
            for pu in powerups:
                pu.draw(arena_surf, 0.0, 0.0)
        for b in bullets:
            pygame.draw.circle(arena_surf, tuple(b["color"]), (int(b["x"]), int(b["y"])), int(b["radius"]))
        if is_lan_client:
            _draw_lan_missiles(arena_surf, lan_msl_snap, fx)
        else:
            for m in missiles:
                m.draw(arena_surf, 0.0, 0.0)
        for en in enemies:
            if en and en.health > 0:
                en.draw(arena_surf, arena_mode, 0.0, 0.0)
        if me_ship.health > 0:
            me_ship.draw(arena_surf, arena_mode, 0.0, 0.0)
        fx.draw(arena_surf, 0.0, 0.0)

        crop = arena_surf.subsurface(pygame.Rect(vx, vy, max(1, vw), max(1, vh)))
        if vw == WIDTH and vh == HEIGHT:
            canvas.blit(crop, (0, 0))
        else:
            pygame.transform.smoothscale(crop, (WIDTH, HEIGHT), canvas)
        draw_radar_arrows(canvas, fonts, me_ship, enemies, cam_x, cam_y, WIDTH, HEIGHT, zoom)
        fx.draw_low_hp_edge(canvas, me_ship.health / max(1.0, me_ship.max_hp))
        if opp_ship is not None and opp_ship.health <= 0 and enemies:
            alive_opp = [en for en in enemies if en.health > 0]
            if alive_opp:
                opp_ship = alive_opp[0]
        draw_match_hud(canvas, fonts, me_ship, opp_ship, mode, wave_num, score, combo, sec_title, bg_name)
        draw_tutorial_banner(canvas, fonts, tut_timer)
        if mode != "LOCAL2P":
            touch_ctrl.draw(canvas, fonts, me_ship, edit_mode=False)
        fx.draw_toast(canvas)
        viewport.present(screen, canvas)


def main():
    import os
    from paths import is_android
    if is_android():
        os.environ.setdefault("SDL_HINT_RENDER_DRIVER", "opengles2")
        os.environ.setdefault("SDL_HINT_RENDER_SCALE_QUALITY", "1")
    pygame.init()
    init_android_platform()
    settings = load_settings()
    db = load_db()
    sdl_scaled = False
    if is_android():
        try:
            screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.SCALED | pygame.FULLSCREEN)
            sdl_scaled = True
        except Exception:
            screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    else:
        info = pygame.display.Info()
        screen = pygame.display.set_mode((info.current_w or WIDTH, info.current_h or HEIGHT), pygame.RESIZABLE)
    pygame.display.set_caption(APP_TITLE)
    apply_immersive_mode()
    canvas = pygame.Surface((WIDTH, HEIGHT)).convert()
    viewport = Viewport(WIDTH, HEIGHT, sdl_scaled=sdl_scaled)
    canvas.fill((6, 10, 22))
    viewport.present(screen, canvas)
    clock = pygame.time.Clock()
    splash_surf = load_splash_surface(WIDTH, HEIGHT)
    load_font = pygame.font.Font(None, 26)
    def _on_load_progress(pct, msg):
        if splash_surf is not None:
            canvas.blit(splash_surf, (0, 0))
        else:
            canvas.fill((6, 10, 22))
        bw, bh = 520, 18
        bx, by = (WIDTH - bw) // 2, HEIGHT - 84
        pygame.draw.rect(canvas, (16, 24, 44), (bx, by, bw, bh), border_radius=9)
        pygame.draw.rect(canvas, CYAN, (bx, by, max(12, int(bw * max(0.0, min(1.0, pct)))), bh), border_radius=9)
        pygame.draw.rect(canvas, WHITE, (bx, by, bw, bh), width=1, border_radius=9)
        ts = load_font.render(str(msg), True, WHITE)
        canvas.blit(ts, (WIDTH // 2 - ts.get_width() // 2, by - 30))
        pygame.event.pump()
        viewport.present(screen, canvas)
    assets = load_all_assets(progress_cb=_on_load_progress)
    if assets.get("icon"):
        pygame.display.set_icon(assets["icon"])
    sfx = SoundBank(settings.get("sfx_volume", 0.75), settings.get("bgm_volume", 0.45), settings.get("muted", False))
    if not first_run_consent_modal(screen, canvas, viewport, clock, assets["fonts"], sfx, settings, assets=assets, bg_idx=settings.get("bg_idx", 0)):
        pygame.quit()
        return
    touch_ctrl = TouchControls(viewport, settings)
    ad_mgr = get_ad_manager()
    ad_mgr.init(settings)
    ai_diffs, arenas = ["EASY", "NORMAL", "HARD", "INSANE"], ["walls", "warp"]
    menu_diff, menu_arena = 1, 0
    bg_idx = int(settings.get("bg_idx", 0))
    if assets.get("bgs"):
        bg_idx %= len(assets["bgs"])
    running = True

    while running:
        mode, ai_diff, arena_mode, ret_bg = main_menu(screen, canvas, viewport, clock, assets, db, sfx, settings, menu_diff, menu_arena, bg_idx)
        bg_idx = ret_bg
        if isinstance(ai_diff, int):
            menu_diff = ai_diff
        elif ai_diff in ai_diffs:
            menu_diff = ai_diffs.index(ai_diff)
        if isinstance(arena_mode, int):
            menu_arena = arena_mode
        elif arena_mode in arenas:
            menu_arena = arenas.index(arena_mode)
        if mode in ("QUIT", QUIT_TOKEN):
            break
        elif mode == "SETTINGS":
            if settings_and_hud_screen(screen, canvas, viewport, clock, assets, settings, sfx, touch_ctrl) == QUIT_TOKEN:
                break
            bg_idx = int(settings.get("bg_idx", bg_idx))
        elif mode == "MISSIONS":
            if missions_modal(screen, canvas, viewport, clock, assets, db, sfx, settings=settings, bg_idx=bg_idx) == QUIT_TOKEN:
                break
        elif mode == "RECORDS":
            if records_and_manual_screen(screen, canvas, viewport, clock, assets, db, sfx, settings=settings, bg_idx=bg_idx) == QUIT_TOKEN:
                break
        elif mode == "CAMPAIGN":
            sec = campaign_select_screen(screen, canvas, viewport, clock, assets, db, sfx, settings=settings, bg_idx=bg_idx)
            if sec == QUIT_TOKEN:
                break
            if sec is None:
                continue
            sec_cfg = CAMPAIGN_SECTORS[sec % len(CAMPAIGN_SECTORS)]
            raw_ar = sec_cfg.get("arena_mode", sec_cfg.get("arena", arena_mode))
            sec_ar = "walls" if raw_ar == "cage" else raw_ar
            sel = hangar_select(screen, canvas, viewport, clock, assets, db, sfx, False, "CAMPAIGN", sec_ar, bg_idx, settings=settings, lock_arena=True)
            if sel == QUIT_TOKEN:
                break
            bg_idx = int(settings.get("bg_idx", bg_idx))
            if not sel:
                continue
            p1_s, p2_s, ar, bg_idx = sel
            while True:
                act, sec = run_match(screen, canvas, viewport, clock, assets, db, sfx, settings, touch_ctrl, "CAMPAIGN", p1_s, p2_s, "NORMAL", ar, bg_idx, sector_idx=sec)
                bg_idx = int(settings.get("bg_idx", bg_idx))
                if act == QUIT_TOKEN:
                    running = False
                    break
                if act in ("AGAIN", "RESTART", "NEXT_SECTOR"):
                    continue
                if ad_mgr.maybe_show_interstitial(screen, canvas, viewport, clock, assets["fonts"], sfx, db) == "QUIT":
                    running = False
                sfx.play_bgm("menu")
                break
        elif mode == "LAN":
            sel = hangar_select(screen, canvas, viewport, clock, assets, db, sfx, False, "2P LAN", arena_mode, bg_idx, settings=settings)
            if sel == QUIT_TOKEN:
                break
            bg_idx = int(settings.get("bg_idx", bg_idx))
            if not sel:
                continue
            p1_s, _, ar, bg_idx = sel
            lan_res = lan_lobby_screen(screen, canvas, viewport, clock, assets, db, sfx, p1_s, ar, settings=settings, bg_idx=bg_idx)
            if lan_res == QUIT_TOKEN:
                break
            if not lan_res:
                continue
            sess, role, peer_s, eff_ar, pmeta = lan_res
            while True:
                sess.reset_match_flags()
                act, _ = run_match(screen, canvas, viewport, clock, assets, db, sfx, settings, touch_ctrl, "LAN", p1_s, peer_s, "NORMAL", eff_ar, bg_idx, lan_info=(sess, role, peer_s, eff_ar, pmeta))
                bg_idx = int(settings.get("bg_idx", bg_idx))
                if act == QUIT_TOKEN:
                    running = False
                    break
                if act in ("AGAIN", "RESTART"):
                    rm = lan_rematch_wait(screen, canvas, viewport, clock, assets["fonts"], sfx, sess, assets=assets, settings=settings, bg_idx=bg_idx)
                    if rm == QUIT_TOKEN:
                        running = False
                        break
                    if rm:
                        continue
                break
            sess.close()
            sfx.play_bgm("menu")
        else:
            sel = hangar_select(screen, canvas, viewport, clock, assets, db, sfx, (mode == "LOCAL2P"), mode, arena_mode, bg_idx, settings=settings)
            if sel == QUIT_TOKEN:
                break
            bg_idx = int(settings.get("bg_idx", bg_idx))
            if not sel:
                continue
            p1_s, p2_s, ar, bg_idx = sel
            while True:
                act, _ = run_match(screen, canvas, viewport, clock, assets, db, sfx, settings, touch_ctrl, mode, p1_s, p2_s, ai_diff or "NORMAL", ar, bg_idx)
                bg_idx = int(settings.get("bg_idx", bg_idx))
                if act == QUIT_TOKEN:
                    running = False
                    break
                if act in ("AGAIN", "RESTART"):
                    continue
                if mode != "LOCAL2P":
                    if ad_mgr.maybe_show_interstitial(screen, canvas, viewport, clock, assets["fonts"], sfx, db) == "QUIT":
                        running = False
                sfx.play_bgm("menu")
                break
    pygame.quit()


if __name__ == "__main__":
    main()
