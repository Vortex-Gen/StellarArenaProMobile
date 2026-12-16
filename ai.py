import math
import random
from fx import wrapped_delta, wrapped_dist


def update_ai_ship(ai_ship, target_ship, asteroids, powerups, bullets, missiles, arena_mode, difficulty, fx, sfx):
    if ai_ship.health <= 0 or not target_ship or target_ship.health <= 0:
        return

    cfg_map = {
        "EASY": (0.58, 0.25, 0.015, 0.008),
        "NORMAL": (0.78, 0.55, 0.035, 0.018),
        "HARD": (0.94, 0.80, 0.060, 0.030),
        "INSANE": (1.00, 0.98, 0.095, 0.045),
    }
    thr_cap, aim_lead, skill_p, msl_p = cfg_map.get(difficulty, cfg_map["NORMAL"])

    dx, dy = wrapped_delta(ai_ship.x, ai_ship.y, target_ship.x, target_ship.y, arena_mode)
    dist = max(1.0, math.hypot(dx, dy))
    lead_t = (dist / 15.0) * aim_lead
    px = target_ship.x + target_ship.vx * lead_t
    py = target_ship.y + target_ship.vy * lead_t
    ldx, ldy = wrapped_delta(ai_ship.x, ai_ship.y, px, py, arena_mode)
    desired_ang = math.degrees(math.atan2(-ldy, ldx)) % 360

    avoid_x, avoid_y = 0.0, 0.0
    for ast in asteroids:
        adx, ady = wrapped_delta(ast.x, ast.y, ai_ship.x, ai_ship.y, arena_mode)
        ad = math.hypot(adx, ady)
        safe_r = ast.radius + 78
        if 0 < ad < safe_r:
            w = (safe_r - ad) / safe_r
            avoid_x += (adx / ad) * w * 1.8
            avoid_y += (ady / ad) * w * 1.8

    if arena_mode == "walls":
        if ai_ship.x < 120:
            avoid_x += 1.4
        elif ai_ship.x > 1320:
            avoid_x -= 1.4
        if ai_ship.y < 120:
            avoid_y += 1.4
        elif ai_ship.y > 740:
            avoid_y -= 1.4

    if powerups and ai_ship.health < ai_ship.max_hp * 0.65:
        near_pu = min(powerups, key=lambda p: wrapped_dist(ai_ship.x, ai_ship.y, p.x, p.y, arena_mode))
        if wrapped_dist(ai_ship.x, ai_ship.y, near_pu.x, near_pu.y, arena_mode) < 340:
            pdx, pdy = wrapped_delta(ai_ship.x, ai_ship.y, near_pu.x, near_pu.y, arena_mode)
            desired_ang = math.degrees(math.atan2(-pdy, pdx)) % 360

    if abs(avoid_x) > 0.1 or abs(avoid_y) > 0.1:
        desired_ang = math.degrees(math.atan2(-avoid_y, avoid_x)) % 360

    thrust = thr_cap if dist > 230 else (thr_cap * 0.45)
    brake = dist < 155
    ai_ship.steer_toward(desired_ang, thrust, brake, arena_mode, fx)

    ang_err = abs((desired_ang - ai_ship.angle + 180) % 360 - 180)
    if ang_err < 18 and dist < 760:
        ai_ship.shoot(bullets, fx, sfx)
    if ai_ship.missiles > 0 and dist < 640 and random.random() < msl_p:
        ai_ship.shoot_missile(missiles, [target_ship], fx, sfx, arena_mode)
    if ai_ship.ability_cd <= 0 and (dist < 240 or ai_ship.shield < 20) and random.random() < skill_p:
        ai_ship.activate_ability(bullets, [target_ship], fx, sfx, arena_mode)
