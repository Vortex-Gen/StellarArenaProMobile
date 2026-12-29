import math
import random
import time
import pygame
from assets_loader import ensure_ship_rot_cache, LRUDict
from config import ARENA_W, ARENA_H, ROT_STEP, CYAN, GOLD, GRAY, GREEN, ORANGE, RED, SHARD_REWARDS
from entities_world import AnimatedAsteroid
from fx import wrapped_dist, _get_glow
from match_helpers import emit_lan_fx
from platform_android import trigger_haptic
from progression import advance_daily_mission
from storage import unlock_achievement

_LAN_BOSS_ROT = LRUDict(120)


def _burst_flak(b, bullets):
    for a in range(0, 360, 60):
        rad = math.radians(a)
        bullets.append({"x": b["x"], "y": b["y"], "vx": math.cos(rad) * 10.5, "vy": -math.sin(rad) * 10.5,
                        "angle": a, "life": 20, "damage": 6.5, "radius": 3.4, "side": b["side"], "owner": b.get("owner"),
                        "color": ORANGE, "shape": "tri", "crit": False, "bounce": 0})


def _destroy_asteroid(ast, asteroids, assets, fx, sfx, db, allow_meta, is_lan_host, lan_sess, on_shard_cb, p1_ref):
    if ast not in asteroids:
        return
    asteroids.remove(ast)
    fx.add_explosion_sprite(ast.x, ast.y, 115 if ast.size_tier == "large" else 76)
    fx.add_particles(ast.x, ast.y, GRAY, 12, (1.5, 5))
    sfx.play("explosion")
    fx.spawn_orbs(ast.x, ast.y, 1, 0)
    if is_lan_host:
        emit_lan_fx(lan_sess, {"t": "exp", "x": round(ast.x, 1), "y": round(ast.y, 1), "c": list(GRAY), "r": 50, "sh": 4})
    hitter = getattr(ast, "_last_hitter", None)
    credit_ok = hitter is None or hitter is p1_ref or (p1_ref and getattr(hitter, "side", None) == p1_ref.side)
    if allow_meta and credit_ok:
        db["asteroids_destroyed"] = db.get("asteroids_destroyed", 0) + 1
        advance_daily_mission(db, "asteroids", 1)
        on_shard_cb(SHARD_REWARDS["asteroid"])
        if db["asteroids_destroyed"] >= 10:
            unlock_achievement(db, "asteroid_miner", fx.add_achievement_toast)
    if ast.size_tier == "large":
        for _ in range(2):
            asteroids.append(AnimatedAsteroid(assets["ast_large"], assets["ast_small"], ast.x, ast.y, "small"))


def step_bullets_and_missiles(bullets, missiles, all_ships, asteroids, assets, fx, sfx, db, allow_meta,
                              is_lan_host, lan_sess, haptics_on, p1_ref, p2_ref, arena_mode, on_shard_cb):
    for ast in asteroids[:]:
        if ast.hp <= 0:
            _destroy_asteroid(ast, asteroids, assets, fx, sfx, db, allow_meta, is_lan_host, lan_sess, on_shard_cb, p1_ref)
    keep_b, flak_b = [], []
    for b in bullets:
        b["x"] += b["vx"]
        b["y"] += b["vy"]
        b["life"] -= 1
        if arena_mode == "warp":
            b["x"] %= ARENA_W
            b["y"] %= ARENA_H
        elif b.get("bounce", 0) > 0:
            bounced = False
            if b["x"] < 8 or b["x"] > ARENA_W - 8:
                b["vx"] = -b["vx"]
                b["x"] = max(8, min(ARENA_W - 8, b["x"]))
                bounced = True
            if b["y"] < 76 or b["y"] > ARENA_H - 8:
                b["vy"] = -b["vy"]
                b["y"] = max(76, min(ARENA_H - 8, b["y"]))
                bounced = True
            if bounced:
                b["bounce"] -= 1
                b["angle"] = math.degrees(math.atan2(-b["vy"], b["vx"])) % 360
        elif b["x"] < 0 or b["x"] > ARENA_W or b["y"] < 72 or b["y"] > ARENA_H:
            if b.get("shape") == "flak":
                _burst_flak(b, flak_b)
            continue
        if b["life"] <= 0:
            if b.get("shape") == "flak":
                _burst_flak(b, flak_b)
            continue

        hit_done = False
        for shp in all_ships:
            if shp.side == b["side"] or getattr(shp, "downed_timer", 0) > 0:
                continue
            dist_s = wrapped_dist(shp.x, shp.y, b["x"], b["y"], arena_mode)
            if dist_s < (shp.radius + b["radius"]):
                if shp.reflect_timer > 0:
                    b["side"], b["vx"], b["vy"], b["color"] = shp.side, -b["vx"], -b["vy"], GREEN
                    b["owner"] = shp
                    b["angle"] = (b.get("angle", 0.0) + 180.0) % 360.0
                    b["life"] = max(int(b.get("life", 20)), 36)
                    sfx.play("shield")
                    if shp is p1_ref and allow_meta:
                        unlock_achievement(db, "reflect_master", fx.add_achievement_toast)
                    break
                atk = b.get("owner") or (p1_ref if (p1_ref and b["side"] == p1_ref.side) else (p2_ref if (p2_ref and b["side"] == p2_ref.side) else None))
                shp.take_damage(b["damage"], fx, sfx, source_ship=atk, grant_invuln=False, is_crit=b.get("crit", False))
                is_c = b.get("crit", False)
                fx.add_particles(b["x"], b["y"], GOLD if is_c else b["color"], 8 if is_c else 5, (1, 5 if is_c else 4), 12 if is_c else 10)
                if is_c: fx.trigger_shake(4, 1)
                fx.add_hitmarker(b["x"], b["y"], is_c)
                sfx.play("hitmarker", min_gap=0.045)
                if atk and "lightning" in getattr(atk, "chips", ()) and random.random() < 0.25:
                    other = next((o for o in all_ships if o is not shp and o.side != atk.side and o.health > 0 and getattr(o, "downed_timer", 0) == 0
                                  and wrapped_dist(shp.x, shp.y, o.x, o.y, arena_mode) < 200), None)
                    if other:
                        fx.add_lightning(shp.x, shp.y, other.x, other.y, CYAN, 8)
                        other.take_damage(7.5, fx, sfx, source_ship=atk, grant_invuln=False)
                if b.get("shape") == "flak":
                    _burst_flak(b, flak_b)
                if is_lan_host:
                    emit_lan_fx(lan_sess, {"t": "hit", "x": round(b["x"], 1), "y": round(b["y"], 1), "c": list(b["color"])})
                    emit_lan_fx(lan_sess, {"t": "sfx", "k": "hitmarker"})
                if shp is p1_ref:
                    fx.trigger_edge_flash(CYAN if shp.shield > 0 else RED, 7)
                    trigger_haptic(haptics_on, 14)
                hit_done = True
                break
            elif (shp in (p1_ref, p2_ref) or (p1_ref and shp.side == p1_ref.side)) and not b.get("grazed") and dist_s < (shp.radius + b["radius"] + 26.0):
                b["grazed"] = True
                shp.graze_count = getattr(shp, "graze_count", 0) + 1; shp.charge_overdrive(6.5, fx, sfx)
                shp.shield = min(shp.max_shield, shp.shield + 1.5)
                fx.add_particles(b["x"], b["y"], CYAN, 3, (1, 3), 8)
                fx.add_text(shp.x, shp.y - 34, "GRAZE +ULT", CYAN)
                if shp is p1_ref: fx.trigger_edge_flash(CYAN, 4); trigger_haptic(haptics_on, 8)
                sfx.play("click", min_gap=0.14)
                gs = getattr(shp, "_graze_shards", 0)
                if (shp is p1_ref or (p1_ref and shp.side == p1_ref.side)) and allow_meta and gs < 120:
                    shp._graze_shards = gs + 2
                    on_shard_cb(2)
        if hit_done:
            continue

        ast_hit = False
        for ast in asteroids[:]:
            if ast.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                ast.hp -= b["damage"]
                ast.hit_flash = 3
                ast._last_hitter = b.get("owner")
                ast_hit = True
                if ast.hp <= 0:
                    _destroy_asteroid(ast, asteroids, assets, fx, sfx, db, allow_meta, is_lan_host, lan_sess, on_shard_cb, p1_ref)
                break
        if not ast_hit:
            keep_b.append(b)
    if flak_b:
        keep_b.extend(flak_b)
    bullets[:] = keep_b

    keep_m = []
    for m in missiles:
        if not m.update(arena_mode, fx):
            continue
        m_hit = False
        for shp in all_ships:
            if shp.side != m.side and getattr(shp, "downed_timer", 0) == 0 and shp.hits_point(m.x, m.y, m.radius, arena_mode):
                shp.take_damage(m.damage, fx, sfx, source_ship=m.owner, grant_invuln=False)
                fx.add_explosion_sprite(m.x, m.y, 108)
                fx.add_shockwave(m.x, m.y, ORANGE, 85)
                fx.trigger_shake(7, 2)
                if shp is p1_ref: fx.trigger_edge_flash(RED, 8); trigger_haptic(haptics_on, 24)
                sfx.play("explosion")
                if is_lan_host:
                    emit_lan_fx(lan_sess, {"t": "exp", "x": round(m.x, 1), "y": round(m.y, 1), "c": list(ORANGE), "r": 80, "sh": 7})
                    emit_lan_fx(lan_sess, {"t": "sfx", "k": "explosion"})
                if (m.owner is p1_ref or (p1_ref and m.side == p1_ref.side)) and allow_meta and not m.is_drone:
                    unlock_achievement(db, "missile_ace", fx.add_achievement_toast)
                m_hit = True
                break
        if not m_hit:
            keep_m.append(m)
    missiles[:] = keep_m


def step_coop_revive_and_orbs(allies, fx, sfx, arena_mode, on_shard_cb, shard_sides=None):
    for ally in allies:
        if ally and ally.downed_timer > 0:
            helper = next((o for o in allies if o and o is not ally and o.side == ally.side and o.health > 0 and o.downed_timer == 0
                           and wrapped_dist(o.x, o.y, ally.x, ally.y, arena_mode) < 76), None)
            if helper:
                ally.revive_prog += 2
                if ally.revive_prog >= 150:
                    ally.downed_timer = ally.revive_prog = 0
                    ally.health, ally.shield, ally.invuln_timer = ally.max_hp * 0.55, ally.max_shield, 120
                    fx.add_shockwave(ally.x, ally.y, GREEN, 110)
                    fx.add_text(ally.x, ally.y - 28, "REVIVED!", GREEN)
                    sfx.play("revive")
            else:
                ally.revive_prog = max(0, ally.revive_prog - 1)
            if ally.downed_timer == 1:
                ally.health = 0.0; ally.downed_timer = 0
                ally._bled_out = True
    for shp, kind in fx.update_orbs([a for a in allies if a and a.downed_timer == 0], arena_mode, sfx):
        if kind == "shard":
            if shard_sides is not None and shp.side not in shard_sides: continue
            amt = (12 if "magnet_pro" in getattr(shp, "chips", ()) else 10) * (2 if getattr(shp, "fever_timer", 0) > 0 else 1)
            on_shard_cb(amt)
            fx.add_text(shp.x, shp.y - 22, f"+{amt} SH", GOLD)
        else:
            shp.shield = min(shp.max_shield, shp.shield + 10.0)
            shp.charge_overdrive(14.0, fx, sfx)


def pack_lan_state(p1, p2, enemies, bullets, asteroids, missiles, powerups, fx, hazards, wave_num, score, players_map=None):
    def _ps(s):
        return {
            "x": round(s.x, 1), "y": round(s.y, 1), "a": round(s.angle, 1),
            "vx": round(s.vx, 2), "vy": round(s.vy, 2),
            "hp": round(s.health, 1), "mhp": round(s.max_hp, 1),
            "sh": round(s.shield, 1), "msh": round(s.max_shield, 1),
            "od": s.overdrive_timer, "odc": round(s.overdrive_charge, 1),
            "ur": bool(s.ult_ready), "rf": s.reflect_timer, "msl": s.missiles,
            "acd": s.ability_cd, "amcd": s.ability_max_cd, "dcd": getattr(s, "dash_cd", 0),
            "jm": getattr(s, "jam_timer", 0), "ch": getattr(s, "chrono_timer", 0),
            "fv": getattr(s, "fever_timer", 0), "gz": getattr(s, "graze_count", 0),
            "thr": s.thrusting, "inv": s.invuln_timer, "hf": s.hit_flash,
            "dn": s.downed_timer, "rp": s.revive_prog, "dmg": int(s.damage_dealt),
            "dr": 1 if s.drone else 0, "da": round(s.drone.orbit_ang, 2) if s.drone else 0, "sd": s.side,
        }

    def _pb(b):
        d = {"x": round(b["x"], 1), "y": round(b["y"], 1), "vx": round(b["vx"], 1), "vy": round(b["vy"], 1), "c": list(b["color"])}
        sh = b.get("shape", "bolt")
        if sh != "bolt":
            d["s"] = sh
        if sh in ("rail", "tri", "flak"):
            d["a"] = round(b.get("angle", 0.0), 1)
        r = float(b.get("radius", 4.0))
        if abs(r - 4.0) > 0.2:
            d["r"] = round(r, 1)
        return d

    pmap = players_map or {k: v for k, v in ((1, p1), (2, p2)) if v is not None}
    pl_set = set(pmap.values())
    en_pkt = []
    for e in enemies:
        if e not in pl_set and e.health > 0:
            et = str(getattr(e, "elite_tag", "") or "")
            en_pkt.append({
                "x": round(e.x, 1), "y": round(e.y, 1), "a": round(e.angle, 1),
                "vx": round(e.vx, 2), "vy": round(e.vy, 2),
                "hp": round(e.health, 1), "mhp": round(e.max_hp, 1),
                "sh": round(e.shield, 1), "msh": round(e.max_shield, 1),
                "key": e.image_key, "b": 1 if e.__class__.__name__ == "BossShip" else 0,
                "bp": int(getattr(e, "boss_phase", 1)), "sg": int(getattr(e, "stagger_timer", 0)),
                "tg": int(getattr(e, "telegraph_timer", 0)), "ta": round(float(getattr(e, "telegraph_angle", e.angle)), 1),
                "jm": int(getattr(e, "jam_timer", 0)), "ch": int(getattr(e, "chrono_timer", 0)),
                "tl": int(getattr(e, "turret_l_hp", 0)), "tr": int(getattr(e, "turret_r_hp", 0)),
                "hf": e.hit_flash, "el": 1 if et else 0, "et": et,
            })
    hz_pkt = {"k": hazards.active_kind, "t": hazards.timer, "p1": list(hazards.pos1), "p2": list(hazards.pos2),
              "fy": hazards.flare_y, "m": hazards.mines} if hazards.active_kind else None
    return {
        "v": 2, "ts": int(time.monotonic() * 1000) & 0xFFFFFF,
        "pl": {str(k): _ps(v) for k, v in pmap.items()},
        "en": en_pkt, "w": wave_num, "sc": score,
        "b": [_pb(b) for b in bullets[:88]],
        "ast": [{"x": round(a.x, 1), "y": round(a.y, 1), "r": int(a.radius), "t": 1 if a.size_tier == "large" else 0, "f": int(a.frame_idx)} for a in asteroids[:8]],
        "msl": [{"x": round(m.x, 1), "y": round(m.y, 1), "a": round(m.angle, 1), "c": list(m.color)} for m in missiles[:12]],
        "pu": [{"x": round(p.x, 1), "y": round(p.y, 1), "k": p.kind, "l": int(p.life)} for p in powerups[:5]],
        "orbs": [[round(o[0], 1), round(o[1], 1), "s" if o[4] == "shard" else "e"] for o in fx.orbs[:32]],
        "hz": hz_pkt,
    }


def draw_lan_enemies(surface, ships_assets, en_snap, arena_mode):
    for e in en_snap:
        key = e.get("key") or "ship_first.png"
        if key not in ships_assets:
            key = next(iter(ships_assets))
        pack = ensure_ship_rot_cache(ships_assets[key])
        ang_f = float(e["a"])
        ang = int(round(ang_f / float(ROT_STEP)) * ROT_STEP) % 360
        is_b = bool(e.get("b"))
        if is_b:
            ck = (key, ang, 1 if e.get("hf", 0) > 0 else 0)
            rot = _LAN_BOSS_ROT.get_hit(ck)
            if rot is None:
                rot = pygame.transform.rotozoom(pack[1] if e.get("hf", 0) > 0 else pack[0], ang - 90, 0.66)
                _LAN_BOSS_ROT[ck] = rot
        else:
            rot = (pack[5] if e.get("hf", 0) > 0 else pack[4])[ang]
        sx, sy = int(e["x"]), int(e["y"])
        if e.get("el") or e.get("et"):
            eg = _get_glow(GOLD, 36, max_alpha=64)
            surface.blit(eg, (sx - eg.get_width() // 2, sy - eg.get_height() // 2))
            for sxb, syb in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                cxb, cyb = sx + sxb * 34, sy + syb * 34
                pygame.draw.line(surface, GOLD, (cxb, cyb), (cxb - sxb * 8, cyb), 2)
                pygame.draw.line(surface, GOLD, (cxb, cyb), (cxb, cyb - syb * 8), 2)
        if is_b:
            bp = int(e.get("bp", 1))
            sg = int(e.get("sg", 0))
            bc = GOLD if bp == 3 else (ORANGE if bp == 2 else RED)
            bg_b = _get_glow(bc, 68, max_alpha=64 if bp == 1 else 96)
            surface.blit(bg_b, (sx - bg_b.get_width() // 2, sy - bg_b.get_height() // 2))
            surface.blit(rot, rot.get_rect(center=(sx, sy)).topleft)
            tg_t = int(e.get("tg", 0))
            if tg_t > 0:
                prog = max(0.0, min(1.0, 1.0 - tg_t / 52.0))
                tcol = (255, 210, 210) if tg_t <= 12 else (RED if tg_t <= 26 else ORANGE)
                rad_t = math.radians(float(e.get("ta", ang_f)))
                ux, uy = math.cos(rad_t), -math.sin(rad_t)
                mx, my = int(sx + ux * 36), int(sy + uy * 36)
                mg = _get_glow(tcol, int(12 + 12 * prog), max_alpha=int(120 + 96 * prog))
                surface.blit(mg, (mx - mg.get_width() // 2, my - mg.get_height() // 2))
                if tg_t > 12 or (tg_t // 2) % 2 == 0:
                    ex_w, ey_w = float(e["x"]) + ux * 1150, float(e["y"]) + uy * 1150
                    lw = 2 if tg_t <= 20 else 1
                    pygame.draw.line(surface, tcol, (mx, my), (int(ex_w), int(ey_w)), lw)
                    if arena_mode == "warp":
                        w_ox = -ARENA_W if ex_w > ARENA_W else (ARENA_W if ex_w < 0 else 0)
                        w_oy = -ARENA_H if ey_w > ARENA_H else (ARENA_H if ey_w < 0 else 0)
                        if w_ox or w_oy:
                            pygame.draw.line(surface, tcol, (mx + w_ox, my + w_oy), (int(ex_w + w_ox), int(ey_w + w_oy)), lw)
                    tx_w, ty_w = float(e["x"]) + ux * 420, float(e["y"]) + uy * 420
                    tx_r = int(tx_w % ARENA_W) if arena_mode == "warp" else int(tx_w)
                    ty_r = int(ty_w % ARENA_H) if arena_mode == "warp" else int(ty_w)
                    pygame.draw.polygon(surface, tcol, [(tx_r, ty_r - 9), (tx_r + 9, ty_r), (tx_r, ty_r + 9), (tx_r - 9, ty_r)], 1)
            if sg > 0:
                for sxb, syb in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                    cxb, cyb = sx + sxb * 60, sy + syb * 60
                    pygame.draw.line(surface, GOLD, (cxb, cyb), (cxb - sxb * 16, cyb), 3)
                    pygame.draw.line(surface, GOLD, (cxb, cyb), (cxb, cyb - syb * 16), 3)
            rad, rad_p = math.radians(ang_f), math.radians(ang_f + 90.0)
            for so, thp in ((-42.0, e.get("tl", 0)), (42.0, e.get("tr", 0))):
                if thp > 0:
                    tx = int(sx + math.cos(rad) * 6.0 + math.cos(rad_p) * so)
                    ty = int(sy - math.sin(rad) * 6.0 - math.sin(rad_p) * so)
                    tg = _get_glow(ORANGE, 10, max_alpha=128)
                    surface.blit(tg, (tx - tg.get_width() // 2, ty - tg.get_height() // 2))
                    pygame.draw.polygon(surface, ORANGE, [(tx, ty - 6), (tx + 6, ty), (tx, ty + 6), (tx - 6, ty)], 2)
        else:
            surface.blit(rot, rot.get_rect(center=(sx, sy)).topleft)
            hp_r = max(0.0, e["hp"] / max(1.0, e["mhp"]))
            pygame.draw.rect(surface, (30, 14, 22), (sx - 22, sy - 34, 44, 5))
            pygame.draw.rect(surface, RED, (sx - 22, sy - 34, int(44 * hp_r), 5))
            sh_v = float(e.get("sh", 0))
            if sh_v > 0:
                msh = max(1.0, float(e.get("msh", e["mhp"] * 0.6)))
                pygame.draw.rect(surface, CYAN, (sx - 22, sy - 28, int(44 * min(1.0, sh_v / msh)), 3))
