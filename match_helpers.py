import math
import random
import pygame
from config import (
    WIDTH, ARENA_W, ARENA_H, CYAN, MAGENTA, GREEN, YELLOW, GOLD, ORANGE, RED, PURPLE, WHITE, GRAY,
)
from storage import unlock_achievement
from progression import advance_daily_mission
from fx import wrapped_delta, wrapped_dist, get_wrapped_positions
from entities import Spaceship, BossShip, PowerUp, DefenseDrone
from campaign import CAMPAIGN_SECTORS

_ARENA_BG_CACHE = {}


def get_arena_bg(bg_surf, target_size):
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
    dx, dy = wrapped_delta(s1.x, s1.y, s2.x, s2.y, arena_mode)
    dist = math.hypot(dx, dy)
    min_d = s1.radius + s2.radius
    if 0 < dist < min_d:
        nx, ny = dx / dist, dy / dist
        ov = (min_d - dist) * 0.5
        s1.x -= nx * ov; s1.y -= ny * ov
        s2.x += nx * ov; s2.y += ny * ov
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


def draw_bullet_fx(surface, b):
    bx, by = int(b["x"]), int(b["y"])
    col = tuple(b.get("color", CYAN))
    shape = b.get("shape", "bolt")
    r = max(2, int(b.get("radius", 4)))
    if shape in ("bolt", "rail") and ("vx" in b or "angle" in b):
        vx, vy = b.get("vx", 0.0), b.get("vy", 0.0)
        spd = max(1.0, math.hypot(vx, vy))
        ln = 18 if shape == "rail" else 11
        nx, ny = vx / spd, vy / spd
        pygame.draw.line(surface, col, (int(bx - nx * ln), int(by - ny * ln)), (int(bx + nx * 4), int(by + ny * 4)), 4 if shape == "rail" else 3)
        pygame.draw.circle(surface, WHITE, (bx, by), max(1, r - 1))
    else:
        pygame.draw.circle(surface, col, (bx, by), r + 1)
        pygame.draw.circle(surface, WHITE, (bx, by), max(1, r // 2))


def draw_match_hud(canvas, fonts, me_ship, opp_ship, mode, wave_num, score, combo, sector_title, bg_name):
    pygame.draw.rect(canvas, (8, 12, 24), (0, 0, WIDTH, 72))
    pygame.draw.line(canvas, CYAN, (0, 72), (WIDTH, 72), 2)
    hp_r = max(0.0, me_ship.health / max(1.0, me_ship.max_hp))
    sh_r = max(0.0, me_ship.shield / max(1.0, me_ship.max_shield))
    od_r = 1.0 if me_ship.overdrive_timer > 0 else (me_ship.overdrive_charge / 100.0)
    lbl_l = "P1" if mode == "LOCAL2P" else "YOU"
    canvas.blit(fonts["small"].render(f"{lbl_l}: {me_ship.name.upper()}", True, CYAN), (22, 6))
    pygame.draw.rect(canvas, (30, 16, 24), (22, 28, 270, 13), border_radius=4)
    pygame.draw.rect(canvas, GREEN if hp_r > 0.3 else RED, (22, 28, int(270 * hp_r), 13), border_radius=4)
    pygame.draw.rect(canvas, (14, 26, 44), (22, 44, 270, 9), border_radius=3)
    pygame.draw.rect(canvas, CYAN, (22, 44, int(270 * sh_r), 9), border_radius=3)
    pygame.draw.rect(canvas, (32, 26, 12), (22, 56, 270, 7), border_radius=3)
    pygame.draw.rect(canvas, GOLD, (22, 56, int(270 * od_r), 7), border_radius=3)

    if mode in ("WAVE", "CAMPAIGN"):
        top_lbl = sector_title if mode == "CAMPAIGN" else f"WAVE {wave_num}   |   SCORE {score}"
        t_c = fonts["ui_bold"].render(top_lbl, True, GOLD)
        canvas.blit(t_c, (WIDTH // 2 - t_c.get_width() // 2, 10))
        sub_lbl = f"COMBO {combo}x   |   {bg_name}" if combo > 1 else f"SECTOR: {bg_name}"
        t_s = fonts["tiny"].render(sub_lbl, True, YELLOW if combo > 1 else GRAY)
        canvas.blit(t_s, (WIDTH // 2 - t_s.get_width() // 2, 42))
    else:
        t_c = fonts["ui_bold"].render(f"{mode} DUEL   |   {bg_name}", True, GOLD)
        canvas.blit(t_c, (WIDTH // 2 - t_c.get_width() // 2, 22))

    if opp_ship and opp_ship.health > 0:
        rx = WIDTH - 292
        hp2_r = max(0.0, opp_ship.health / max(1.0, opp_ship.max_hp))
        sh2_r = max(0.0, opp_ship.shield / max(1.0, opp_ship.max_shield))
        nm2 = fonts["small"].render(opp_ship.name.upper(), True, RED if isinstance(opp_ship, BossShip) else MAGENTA)
        canvas.blit(nm2, (WIDTH - 22 - nm2.get_width(), 6))
        pygame.draw.rect(canvas, (30, 16, 24), (rx, 28, 270, 13), border_radius=4)
        pygame.draw.rect(canvas, RED if isinstance(opp_ship, BossShip) else MAGENTA, (rx, 28, int(270 * hp2_r), 13), border_radius=4)
        pygame.draw.rect(canvas, (14, 26, 44), (rx, 44, 270, 9), border_radius=3)
        pygame.draw.rect(canvas, ORANGE, (rx, 44, int(270 * sh2_r), 9), border_radius=3)


def draw_announcer_banner(canvas, fonts, txt, col, timer):
    if timer <= 0 or not txt:
        return
    alpha = min(230, timer * 8)
    surf = pygame.Surface((520, 56), pygame.SRCALPHA)
    pygame.draw.rect(surf, (10, 16, 34, alpha), (0, 0, 520, 56), border_radius=14)
    pygame.draw.rect(surf, (*col[:3], alpha), (0, 0, 520, 56), width=2, border_radius=14)
    ts = fonts["h2"].render(txt, True, col)
    surf.blit(ts, (260 - ts.get_width() // 2, 28 - ts.get_height() // 2))
    canvas.blit(surf, (WIDTH // 2 - 260, 84))


def draw_tutorial_banner(canvas, fonts, timer_frames):
    if timer_frames <= 0:
        return
    alpha = min(225, timer_frames * 4)
    surf = pygame.Surface((740, 80), pygame.SRCALPHA)
    pygame.draw.rect(surf, (10, 18, 34, alpha), (0, 0, 740, 80), border_radius=12)
    pygame.draw.rect(surf, (0, 240, 255, alpha), (0, 0, 740, 80), width=2, border_radius=12)
    t1 = fonts["small"].render("LEFT STICK: STEER & THRUST   |   RIGHT: AUTO-FIRE, SKILL & MISSILE", True, GOLD)
    t2 = fonts["tiny"].render("GRAB POWER-UPS & FOLLOW OFF-SCREEN RADAR ARROWS!", True, WHITE)
    surf.blit(t1, (370 - t1.get_width() // 2, 14))
    surf.blit(t2, (370 - t2.get_width() // 2, 46))
    canvas.blit(surf, (WIDTH // 2 - 370, 84))


def apply_powerup_pickup(ship, pu, enemies, asteroids, bullets, fx, sfx, db, on_kill_cb, allow_meta=True):
    k = pu.kind
    if k == "shield": ship.shield = min(ship.max_shield, ship.shield + 45); fx.add_text(ship.x, ship.y - 24, "+SHIELD", CYAN)
    elif k == "repair": ship.health = min(ship.max_hp, ship.health + 35); fx.add_text(ship.x, ship.y - 24, "+REPAIR", GREEN)
    elif k == "overdrive": ship.overdrive_timer = 360; fx.add_text(ship.x, ship.y - 24, "OVERDRIVE!", GOLD)
    elif k == "missile": ship.missiles = min(ship.max_missiles, ship.missiles + 2); fx.add_text(ship.x, ship.y - 24, "+2 MISSILES", ORANGE)
    elif k == "drone": ship.grant_drone(); fx.add_text(ship.x, ship.y - 24, "DRONE ACTIVE", PURPLE)
    elif k == "chrono":
        for en in enemies:
            if en is not ship and getattr(en, "side", None) != getattr(ship, "side", object()):
                en.chrono_timer = 300
        fx.add_text(ship.x, ship.y - 24, "CHRONO SLOW!", CYAN)
    elif k == "magnet": ship.magnet_timer = 420; fx.add_text(ship.x, ship.y - 24, "SHARD MAGNET!", MAGENTA)
    elif k == "nuke":
        fx.add_shockwave(ship.x, ship.y, RED, 360); fx.add_particles(ship.x, ship.y, ORANGE, 45, (3, 9))
        fx.trigger_shake(14, 4); sfx.play("nuke")
        for b in bullets[:]:
            if b["side"] != ship.side: bullets.remove(b)
        for en in enemies[:]:
            if en is not ship and getattr(en, "side", None) != getattr(ship, "side", object()) and en.health > 0:
                en.take_damage(75.0, fx, sfx, source_ship=ship, grant_invuln=False)
                if en.health <= 0 and not getattr(en, "_kill_counted", False):
                    en._kill_counted = True; on_kill_cb(en)
        for ast in asteroids[:]:
            asteroids.remove(ast)
            if allow_meta:
                db["asteroids_destroyed"] = db.get("asteroids_destroyed", 0) + 1
                if db["asteroids_destroyed"] >= 10: unlock_achievement(db, "asteroid_miner", fx.add_achievement_toast)
                advance_daily_mission(db, "asteroids", 1)
    sfx.play("powerup")


def spawn_wave_enemies(ships_assets, wave_num, campaign_sector=None):
    pool = list(ships_assets.keys())
    if campaign_sector is not None:
        sec = CAMPAIGN_SECTORS[campaign_sector % len(CAMPAIGN_SECTORS)]
        pers = sec.get("personality", "BALANCED")
        if sec.get("boss", sec.get("is_boss", False)):
            b = BossShip(ships_assets, max(5, (campaign_sector + 1) * 2)); b.personality = pers
            res = [b]
            for i in range(max(0, int(sec.get("enemies", 1)) - 1)):
                e = Spaceship(ships_assets, ARENA_W - 260, 180 + i * 240, pool[(campaign_sector + i) % len(pool)], "right")
                e.max_hp *= (1.0 + campaign_sector * 0.05); e.health = e.max_hp; e.personality = pers; res.append(e)
            return res
        count = max(1, int(sec.get("enemies", 1)))
        pref, res = sec.get("enemy_ship"), []
        for i in range(count):
            sk = pref if (i == 0 and pref in ships_assets) else pool[(campaign_sector + i) % len(pool)]
            ey = ARENA_H // 2 if count == 1 else (180 + i * ((ARENA_H - 360) // max(1, count - 1)))
            e = Spaceship(ships_assets, ARENA_W - 220 - (i % 2) * 70, ey, sk, "right")
            e.max_hp *= (1.0 + campaign_sector * 0.08); e.health = e.max_hp; e.personality = pers; res.append(e)
        return res
    if wave_num % 5 == 0:
        b = BossShip(ships_assets, wave_num); b.personality = "TANK"; return [b]
    pers_pool = ("BALANCED", "RUSHER", "SNIPER", "TANK")
    res = []
    for i in range(min(4, 1 + wave_num // 2)):
        e = Spaceship(ships_assets, ARENA_W - 180 - (i % 2) * 90, 160 + i * 165, random.choice(pool), "right")
        e.max_hp *= (1.0 + (wave_num - 1) * 0.10); e.health = e.max_hp; e.personality = pers_pool[(wave_num + i) % 4]; res.append(e)
    return res


def emit_lan_fx(sess, payload):
    if sess and sess.connected:
        sess.send_event(payload)


def apply_lan_fx(ev, fx, sfx):
    t = ev.get("t")
    if t == "exp":
        fx.add_shockwave(ev["x"], ev["y"], tuple(ev["c"]), ev.get("r", 95))
        fx.add_particles(ev["x"], ev["y"], tuple(ev["c"]), 22, (2, 6)); fx.trigger_shake(ev.get("sh", 7), 3)
    elif t == "hit": fx.add_particles(ev["x"], ev["y"], tuple(ev["c"]), 6, (1, 4), 12)
    elif t == "txt": fx.add_text(ev["x"], ev["y"], ev["s"], tuple(ev["c"]))
    elif t == "sfx": sfx.play(ev["k"], min_gap=0.05)


def sync_lan_ship_visuals(shp, sd, fx):
    ox, oy, nx, ny = shp.x, shp.y, float(sd["x"]), float(sd["y"])
    if abs(nx - ox) > ARENA_W * 0.4 or abs(ny - oy) > ARENA_H * 0.4:
        shp.trail.clear()
    shp.x, shp.y, shp.angle = nx, ny, float(sd["a"])
    shp.vx, shp.vy = float(sd.get("vx", 0.0)), float(sd.get("vy", 0.0))
    shp.health, shp.shield = float(sd["hp"]), float(sd["sh"])
    shp.overdrive_timer, shp.overdrive_charge = int(sd.get("od", 0)), float(sd.get("odc", shp.overdrive_charge))
    shp.reflect_timer, shp.missiles, shp.ability_cd = int(sd.get("rf", 0)), int(sd.get("msl", shp.missiles)), int(sd.get("acd", 0))
    shp.thrusting, shp.invuln_timer, shp.hit_flash = bool(sd.get("thr", False)), int(sd.get("inv", 0)), int(sd.get("hf", 0))
    shp.damage_dealt = int(sd.get("dmg", shp.damage_dealt))
    shp.trail.append(shp._hardpoint_pos(shp.thrusters[0][0] + 4, 0))
    if shp.thrusting:
        tx, ty = shp._hardpoint_pos(shp.thrusters[0][0], 0)
        fx.add_particles(tx, ty, GOLD if shp.overdrive_timer > 0 else ORANGE, 1, (1.0, 2.8), 12, 2.2)
    if sd.get("dr"):
        if shp.drone is None: shp.drone = DefenseDrone(shp)
        ang = float(sd.get("da", 0.0))
        shp.drone.orbit_ang, shp.drone.x, shp.drone.y = ang, shp.x + math.cos(ang) * 54, shp.y + math.sin(ang) * 54
    else:
        shp.drone = None


def draw_lan_asteroids(arena_surf, assets, lan_ast_snap, arena_mode):
    for a in lan_ast_snap:
        ax, ay, rad = float(a["x"]), float(a["y"]), int(a.get("r", 35))
        frames = assets["ast_large"] if a.get("t", 1) else assets["ast_small"]
        fidx, hf = int(a.get("f", 0)), int(a.get("hf", 0))
        for px, py in get_wrapped_positions(ax, ay, rad + 6, arena_mode):
            sx, sy = int(px), int(py)
            if frames:
                fr = frames[fidx % len(frames)]
                arena_surf.blit(fr, fr.get_rect(center=(sx, sy)).topleft)
                if hf > 0: pygame.draw.circle(arena_surf, WHITE, (sx, sy), rad, 2)
            else:
                pygame.draw.circle(arena_surf, WHITE if hf > 0 else GRAY, (sx, sy), rad)


def draw_lan_powerups(arena_surf, fonts, lan_pu_snap, pu_cache):
    for p in lan_pu_snap:
        kind = p.get("k", "shield")
        pu = pu_cache.setdefault(kind, PowerUp(fonts, kind=kind))
        pu.x, pu.y, pu.life = float(p["x"]), float(p["y"]), int(p.get("l", 300))
        pu.pulse += 0.1; pu.draw(arena_surf, 0.0, 0.0)


def draw_lan_missiles(arena_surf, lan_msl_snap, fx):
    for m in lan_msl_snap:
        sx, sy, ang, col = float(m["x"]), float(m["y"]), float(m.get("a", 0.0)), tuple(m.get("c", list(ORANGE)))
        rad = math.radians(ang)
        pts = [(int(sx + math.cos(rad) * 12), int(sy - math.sin(rad) * 12)), (int(sx + math.cos(rad + 2.4) * 8), int(sy - math.sin(rad + 2.4) * 8)), (int(sx + math.cos(rad - 2.4) * 8), int(sy - math.sin(rad - 2.4) * 8))]
        pygame.draw.polygon(arena_surf, col, pts); pygame.draw.circle(arena_surf, WHITE, pts[0], 3)
        fx.add_particles(sx - math.cos(rad) * 8, sy + math.sin(rad) * 8, ORANGE, 1, (0.4, 1.2), 8, 2.0)
