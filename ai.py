import math
import random
from config import ARENA_W, ARENA_H
from fx import wrapped_delta, wrapped_dist

DIFF_PARAMS = {
    "EASY": {"lead": 0.25, "turn_gain": 16.0, "fire_ang": 26.0, "fire_p": 0.42, "dodge_r": 95.0, "ab_p": 0.008, "msl_p": 0.003},
    "NORMAL": {"lead": 0.55, "turn_gain": 20.0, "fire_ang": 22.0, "fire_p": 0.65, "dodge_r": 125.0, "ab_p": 0.015, "msl_p": 0.007},
    "HARD": {"lead": 0.80, "turn_gain": 26.0, "fire_ang": 18.0, "fire_p": 0.82, "dodge_r": 155.0, "ab_p": 0.024, "msl_p": 0.012},
    "INSANE": {"lead": 1.00, "turn_gain": 32.0, "fire_ang": 15.0, "fire_p": 0.94, "dodge_r": 185.0, "ab_p": 0.036, "msl_p": 0.020},
}

PERSONALITY_PROFILES = {
    "RUSHER": {"pref_dist": 145.0, "min_dist": 70.0, "thrust": 1.0, "strafe": 0.35, "dodge_w": 0.65, "ab_mult": 1.5, "msl_mult": 1.1, "fire_bonus": 6.0},
    "SNIPER": {"pref_dist": 430.0, "min_dist": 290.0, "thrust": 0.72, "strafe": 0.80, "dodge_w": 1.25, "ab_mult": 0.8, "msl_mult": 1.35, "fire_bonus": -4.0},
    "TANK": {"pref_dist": 250.0, "min_dist": 150.0, "thrust": 0.68, "strafe": 0.25, "dodge_w": 0.35, "ab_mult": 1.35, "msl_mult": 1.6, "fire_bonus": 2.0},
    "BALANCED": {"pref_dist": 285.0, "min_dist": 175.0, "thrust": 0.86, "strafe": 0.55, "dodge_w": 1.0, "ab_mult": 1.0, "msl_mult": 1.0, "fire_bonus": 0.0},
}


def update_ai_ship(ship, target, asteroids, powerups, bullets, missiles, arena_mode, diff, fx, sfx, personality=None):
    if not ship or not target or ship.health <= 0 or target.health <= 0:
        return
    cfg = DIFF_PARAMS.get(str(diff).upper(), DIFF_PARAMS["NORMAL"])
    pers_key = str(personality or getattr(ship, "personality", "BALANCED")).upper()
    prof = PERSONALITY_PROFILES.get(pers_key, PERSONALITY_PROFILES["BALANCED"])

    hp_ratio = ship.health / max(1.0, ship.max_hp)
    dx, dy = wrapped_delta(ship.x, ship.y, target.x, target.y, arena_mode)
    dist = max(1.0, math.hypot(dx, dy))

    lead_t = min(0.75, dist / 14.0) * cfg["lead"] * 0.6
    pred_x = target.x + target.vx * lead_t
    pred_y = target.y + target.vy * lead_t
    pdx, pdy = wrapped_delta(ship.x, ship.y, pred_x, pred_y, arena_mode)
    aim_ang = math.degrees(math.atan2(-pdy, pdx)) % 360

    move_vec_x, move_vec_y = 0.0, 0.0
    pref_d = prof["pref_dist"] * (1.25 if (pers_key == "BALANCED" and hp_ratio < 0.35) else 1.0)
    if dist > pref_d + 45:
        move_vec_x += dx / dist
        move_vec_y += dy / dist
    elif dist < prof["min_dist"]:
        move_vec_x -= (dx / dist) * 1.15
        move_vec_y -= (dy / dist) * 1.15
    else:
        strafe_dir = 1.0 if ((ship.x + ship.y) % 200 < 100) else -1.0
        move_vec_x += (-dy / dist) * prof["strafe"] * strafe_dir
        move_vec_y += (dx / dist) * prof["strafe"] * strafe_dir

    if powerups and hp_ratio < 0.85:
        nearest_pu = min(powerups, key=lambda p: wrapped_dist(ship.x, ship.y, p.x, p.y, arena_mode))
        pu_d = wrapped_dist(ship.x, ship.y, nearest_pu.x, nearest_pu.y, arena_mode)
        if pu_d < 290.0:
            ux, uy = wrapped_delta(ship.x, ship.y, nearest_pu.x, nearest_pu.y, arena_mode)
            move_vec_x += (ux / max(1.0, pu_d)) * 1.1
            move_vec_y += (uy / max(1.0, pu_d)) * 1.1

    for ast in asteroids:
        ad = wrapped_dist(ship.x, ship.y, ast.x, ast.y, arena_mode)
        if ad < ast.radius + 95.0:
            ax, ay = wrapped_delta(ast.x, ast.y, ship.x, ship.y, arena_mode)
            move_vec_x += (ax / max(1.0, ad)) * 1.8
            move_vec_y += (ay / max(1.0, ad)) * 1.8

    for b in bullets[:20]:
        if b.get("side") == ship.side:
            continue
        bd = wrapped_dist(ship.x, ship.y, b["x"], b["y"], arena_mode)
        if bd < cfg["dodge_r"]:
            move_vec_x += (-b["vy"] / max(1.0, math.hypot(b["vx"], b["vy"]))) * 1.6 * prof["dodge_w"]
            move_vec_y += (b["vx"] / max(1.0, math.hypot(b["vx"], b["vy"]))) * 1.6 * prof["dodge_w"]

    if arena_mode == "walls":
        if ship.x < 120:
            move_vec_x += 1.6
        elif ship.x > ARENA_W - 120:
            move_vec_x -= 1.6
        if ship.y < 120:
            move_vec_y += 1.6
        elif ship.y > ARENA_H - 120:
            move_vec_y -= 1.6

    aim_diff = (aim_ang - ship.angle + 180) % 360 - 180
    desired_ang = aim_ang
    if abs(aim_diff) > 38.0 and (move_vec_x != 0 or move_vec_y != 0):
        desired_ang = math.degrees(math.atan2(-move_vec_y, move_vec_x)) % 360
    ang_diff = (desired_ang - ship.angle + 180) % 360 - 180
    turn = max(-1.0, min(1.0, ang_diff / max(8.0, 42.0 - cfg["turn_gain"])))
    thrust = prof["thrust"] if (dist > prof["min_dist"] or abs(move_vec_x) + abs(move_vec_y) > 0.6) else 0.18
    brake = (dist < prof["min_dist"] * 0.75 and abs(aim_diff) < 25.0)
    ship.move(thrust, brake, turn, arena_mode, fx)

    fire_cone = max(10.0, cfg["fire_ang"] + prof["fire_bonus"])
    if abs(aim_diff) <= fire_cone and random.random() < cfg["fire_p"]:
        ship.shoot(bullets, fx, sfx)
    if dist < 340.0 and random.random() < cfg["ab_p"] * prof["ab_mult"]:
        ship.activate_ability(bullets, [target], fx, sfx, arena_mode)
    if dist < 640.0 and getattr(ship, "missiles", 0) > 0 and random.random() < cfg["msl_p"] * prof["msl_mult"]:
        ship.shoot_missile(missiles, [target], fx, sfx, arena_mode)
