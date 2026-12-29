import math
import random
from config import ARENA_W, ARENA_H
from fx import wrapped_delta, wrapped_dist

DIFF_PARAMS = {
    "EASY":   {"lead": 0.14, "turn_gain": 12.0, "turn_sc": 0.56, "spd_sc": 0.62, "fire_ang": 22.0, "fire_p": 0.28, "dodge_r": 55.0,  "ab_p": 0.003, "msl_p": 0.001},
    "NORMAL": {"lead": 0.36, "turn_gain": 16.0, "turn_sc": 0.74, "spd_sc": 0.76, "fire_ang": 20.0, "fire_p": 0.46, "dodge_r": 85.0,  "ab_p": 0.007, "msl_p": 0.003},
    "HARD":   {"lead": 0.70, "turn_gain": 24.0, "turn_sc": 0.90, "spd_sc": 0.90, "fire_ang": 18.0, "fire_p": 0.72, "dodge_r": 128.0, "ab_p": 0.016, "msl_p": 0.008},
    "INSANE": {"lead": 0.95, "turn_gain": 30.0, "turn_sc": 1.00, "spd_sc": 1.00, "fire_ang": 15.0, "fire_p": 0.90, "dodge_r": 168.0, "ab_p": 0.028, "msl_p": 0.015},
}

PERSONALITY_PROFILES = {
    "RUSHER":   {"pref_dist": 165.0, "min_dist": 85.0,  "thrust": 0.92, "strafe": 0.32, "dodge_w": 0.55, "ab_mult": 1.3, "msl_mult": 1.0, "fire_bonus": 4.0},
    "SNIPER":   {"pref_dist": 410.0, "min_dist": 270.0, "thrust": 0.68, "strafe": 0.75, "dodge_w": 1.15, "ab_mult": 0.8, "msl_mult": 1.2, "fire_bonus": -4.0},
    "TANK":     {"pref_dist": 250.0, "min_dist": 155.0, "thrust": 0.64, "strafe": 0.25, "dodge_w": 0.30, "ab_mult": 1.2, "msl_mult": 1.4, "fire_bonus": 2.0},
    "BALANCED": {"pref_dist": 280.0, "min_dist": 170.0, "thrust": 0.80, "strafe": 0.50, "dodge_w": 0.90, "ab_mult": 1.0, "msl_mult": 1.0, "fire_bonus": 0.0},
}


WEAPON_PROJ_SPEED = {
    "twin": 15.3, "spread": 14.4, "rapid": 17.7, "single_heavy": 16.8,
    "katana": 18.3, "flak": 13.2, "swarm": 15.5, "chain": 42.0, "beam": 42.0,
}


def update_ai_ship(ship, target, asteroids, powerups, bullets, missiles, arena_mode, diff, fx, sfx, personality=None, hazards=None):
    if not ship or ship.health <= 0:
        return
    if not target or target.health <= 0 or getattr(target, "downed_timer", 0) > 0:
        ship.move(0.28, False, 0.25, arena_mode, fx)
        return
    cfg = DIFF_PARAMS.get(str(diff).upper(), DIFF_PARAMS["NORMAL"])
    pers_key = str(personality or getattr(ship, "personality", "BALANCED")).upper()
    prof = dict(PERSONALITY_PROFILES.get(pers_key, PERSONALITY_PROFILES["BALANCED"]))
    w_mode = getattr(ship, "weapon_mode", "twin")
    if w_mode in ("flak", "spread"):
        prof["pref_dist"] *= 0.74
        prof["min_dist"] *= 0.76
    elif w_mode in ("beam", "chain"):
        prof["pref_dist"] *= 0.96
        prof["strafe"] *= 0.65
    elif w_mode == "swarm":
        prof["pref_dist"] = max(prof["pref_dist"], 360.0)
        prof["min_dist"] = max(prof["min_dist"], 230.0)

    hp_ratio = ship.health / max(1.0, ship.max_hp)
    dx, dy = wrapped_delta(ship.x, ship.y, target.x, target.y, arena_mode)
    dist = max(1.0, math.hypot(dx, dy))
    proj_spd = WEAPON_PROJ_SPEED.get(w_mode, 15.0)
    lead_t = min(24.0, dist / proj_spd) * cfg["lead"]
    pdx, pdy = wrapped_delta(ship.x, ship.y, target.x + target.vx * lead_t, target.y + target.vy * lead_t, arena_mode)
    aim_ang = math.degrees(math.atan2(-pdy, pdx)) % 360

    mx, my, threat_w = 0.0, 0.0, 0.0
    pref_d = prof["pref_dist"] * (1.24 if (pers_key == "BALANCED" and hp_ratio < 0.35) else 1.0)
    if dist > pref_d + 45:
        mx += dx / dist
        my += dy / dist
    elif dist < prof["min_dist"]:
        mx -= (dx / dist) * 1.15
        my -= (dy / dist) * 1.15
    else:
        ship._strafe_t = (getattr(ship, "_strafe_t", id(ship) % 180) + 1) % 180
        sd = 1.0 if ship._strafe_t < 90 else -1.0
        mx += (-dy / dist) * prof["strafe"] * sd
        my += (dx / dist) * prof["strafe"] * sd

    if powerups and hp_ratio < 0.85:
        def _pu_xy(p):
            return (float(p["x"]), float(p["y"])) if isinstance(p, dict) else (float(p.x), float(p.y))
        npu = min(powerups, key=lambda p: wrapped_dist(ship.x, ship.y, *_pu_xy(p), arena_mode))
        px_u, py_u = _pu_xy(npu)
        pud = wrapped_dist(ship.x, ship.y, px_u, py_u, arena_mode)
        if pud < 250.0:
            ux, uy = wrapped_delta(ship.x, ship.y, px_u, py_u, arena_mode)
            mx += (ux / max(1.0, pud)) * 1.05
            my += (uy / max(1.0, pud)) * 1.05

    for ast in asteroids:
        ad = wrapped_dist(ship.x, ship.y, ast.x, ast.y, arena_mode)
        if ad < ast.radius + 94.0:
            ax, ay = wrapped_delta(ast.x, ast.y, ship.x, ship.y, arena_mode)
            w_a = (ast.radius + 94.0 - ad) / 45.0
            mx += (ax / max(1.0, ad)) * 1.65 * w_a
            my += (ay / max(1.0, ad)) * 1.65 * w_a
            threat_w += 0.45 * w_a

    enemy_bullets = [b for b in bullets if b.get("side") != ship.side]
    if len(enemy_bullets) > 10:
        enemy_bullets.sort(key=lambda b: wrapped_dist(ship.x, ship.y, b["x"], b["y"], arena_mode))
        enemy_bullets = enemy_bullets[:10]
    urgent_bullet = False
    for b in enemy_bullets:
        bd = wrapped_dist(ship.x, ship.y, b["x"], b["y"], arena_mode)
        if bd < cfg["dodge_r"]:
            sp = max(1.0, math.hypot(b["vx"], b["vy"]))
            bux, buy = b["vx"] / sp, b["vy"] / sp
            rx, ry = wrapped_delta(b["x"], b["y"], ship.x, ship.y, arena_mode)
            cross = bux * ry - buy * rx
            side_sign = 1.0 if cross >= 0.0 else -1.0
            mx += (-buy * side_sign) * 1.55 * prof["dodge_w"]
            my += (bux * side_sign) * 1.55 * prof["dodge_w"]
            threat_w += 0.85 * prof["dodge_w"]
            if bd < 68.0:
                urgent_bullet = True

    if hazards and getattr(hazards, "active_kind", None):
        hk = hazards.active_kind
        if hk == "solar_flare" and abs(ship.y - hazards.flare_y) < 76:
            my += 2.6 if ship.y >= hazards.flare_y else -2.6
            threat_w += 1.4
        elif hk == "black_hole":
            bhx, bhy = hazards.pos1
            bd = wrapped_dist(bhx, bhy, ship.x, ship.y, arena_mode)
            if bd < 150.0:
                hx, hy = wrapped_delta(bhx, bhy, ship.x, ship.y, arena_mode)
                mx += (hx / max(1.0, bd)) * 2.2
                my += (hy / max(1.0, bd)) * 2.2
                threat_w += 1.1
        elif hk == "mines":
            for m in getattr(hazards, "mines", ()):
                md = wrapped_dist(m[0], m[1], ship.x, ship.y, arena_mode)
                if md < 96.0:
                    hx, hy = wrapped_delta(m[0], m[1], ship.x, ship.y, arena_mode)
                    mx += (hx / max(1.0, md)) * 2.4
                    my += (hy / max(1.0, md)) * 2.4
                    threat_w += 1.2

    if arena_mode != "warp":
        if ship.x < 115:
            mx += 1.8
            threat_w += 0.6
        elif ship.x > ARENA_W - 115:
            mx -= 1.8
            threat_w += 0.6
        if ship.y < 165:
            my += 1.8
            threat_w += 0.6
        elif ship.y > ARENA_H - 110:
            my -= 1.8
            threat_w += 0.6

    if getattr(ship, "dash_cd", 0) <= 0 and ((urgent_bullet and hp_ratio < 0.55) or (hp_ratio < 0.28 and dist < 170.0)):
        if random.random() < cfg["ab_p"] * 2.6:
            ev_ang = math.degrees(math.atan2(-my, mx)) % 360 if (mx != 0 or my != 0) else (aim_ang + 90) % 360
            ship.activate_dash(fx, sfx, ev_ang)

    spd_now = math.hypot(ship.vx, ship.vy)
    ship._stuck_t = (getattr(ship, "_stuck_t", 0) + 1) if spd_now < 0.65 else 0
    if ship._stuck_t > 24:
        if getattr(ship, "dash_cd", 0) <= 0:
            ship.activate_dash(fx, sfx)
        turn = 1.0 if (id(ship) % 2 == 0) else -1.0
        thrust = 1.0
        ship.move(thrust, False, turn, arena_mode, fx)
    else:
        aim_rad = math.radians(aim_ang)
        ax_v, ay_v = math.cos(aim_rad), -math.sin(aim_rad)
        m_mag = math.hypot(mx, my)
        if m_mag > 0.01:
            mx_n, my_n = mx / m_mag, my / m_mag
            evade_w = min(0.88, threat_w * 0.42)
            bx = ax_v * (1.0 - evade_w) + mx_n * evade_w
            by = ay_v * (1.0 - evade_w) + my_n * evade_w
            des_ang = math.degrees(math.atan2(-by, bx)) % 360
        else:
            des_ang = aim_ang
        ang_diff = (des_ang - ship.angle + 180) % 360 - 180
        turn = max(-1.0, min(1.0, ang_diff / max(8.0, 40.0 - cfg["turn_gain"]))) * cfg["turn_sc"]
        base_thr = prof["thrust"] if (dist > prof["min_dist"] or threat_w > 0.35) else 0.42
        thrust = max(0.36, base_thr) * cfg["spd_sc"]
        aim_diff = (aim_ang - ship.angle + 180) % 360 - 180
        use_brake = (dist < prof["min_dist"] * 0.55 and abs(aim_diff) < 20.0 and threat_w < 0.25)
        ship.move(thrust, use_brake, turn, arena_mode, fx)

    aim_diff = (aim_ang - ship.angle + 180) % 360 - 180
    if abs(aim_diff) <= max(10.0, cfg["fire_ang"] + prof["fire_bonus"]) and random.random() < cfg["fire_p"]:
        ship.shoot(bullets, fx, sfx, [target], missiles, arena_mode, asteroids=asteroids)
    if getattr(ship, "ult_ready", False) and (dist < 540.0 or hp_ratio < 0.45) and random.random() < max(0.012, cfg["ab_p"] * 1.8):
        ship.activate_ultimate(bullets, missiles, [target], fx, sfx, arena_mode)
    if dist < 330.0 and random.random() < cfg["ab_p"] * prof["ab_mult"]:
        ship.activate_ability(bullets, [target], fx, sfx, arena_mode, missiles=missiles)
    if dist < 580.0 and getattr(ship, "missiles", 0) > 0 and random.random() < cfg["msl_p"] * prof["msl_mult"]:
        ship.shoot_missile(missiles, [target], fx, sfx, arena_mode)
