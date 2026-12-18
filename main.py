import math
import random
import pygame
from config import (
    WIDTH, HEIGHT, ARENA_W, ARENA_H, FPS, APP_TITLE,
    CYAN, MAGENTA, GREEN, GOLD, ORANGE, RED, WHITE, GRAY, SHARD_REWARDS,
)
from storage import load_db, save_db, load_settings, save_settings, unlock_achievement
from progression import get_ship_upgrades, advance_daily_mission, add_pilot_xp
from assets_loader import load_all_assets, load_splash_surface
from audio import SoundBank
from fx import ParallaxStarfield, FXManager, wrapped_delta, wrapped_dist
from entities import Spaceship, BossShip, AnimatedAsteroid, PowerUp, resolve_asteroid_collisions, ArenaHazards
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
from match_helpers import (
    get_arena_bg, handle_ship_pair_collision, draw_match_hud, draw_bullet_fx,
    draw_announcer_banner, draw_tutorial_banner, apply_powerup_pickup,
    spawn_wave_enemies, emit_lan_fx, apply_lan_fx, sync_lan_ship_visuals,
    draw_lan_asteroids, draw_lan_powerups, draw_lan_missiles,
)


def run_match(screen, canvas, viewport, clock, assets, db, sfx, settings, touch_ctrl, mode, p1_ship, p2_ship, ai_diff, arena_mode, bg_idx, lan_info=None, sector_idx=0):
    fonts, ships_assets, bgs = assets["fonts"], assets["ships"], assets["bgs"]
    fx, stars, hazards = FXManager(fonts), ParallaxStarfield(ARENA_W, ARENA_H), ArenaHazards()
    fx.quality = settings.get("gfx_quality", "HIGH")
    cam, haptics_on = Camera2D(WIDTH, HEIGHT, ARENA_W, ARENA_H), bool(settings.get("haptics", True))
    is_lan_client = bool(mode == "LAN" and lan_info and lan_info[1] == "client")
    is_lan_host = bool(mode == "LAN" and lan_info and lan_info[1] == "host")
    lan_sess, allow_meta = (lan_info[0] if lan_info else None), (mode != "LOCAL2P")

    eq_skin, eq_trail = db.get("equipped_skin", "default"), db.get("equipped_trail", "default")
    if is_lan_client:
        p1 = Spaceship(ships_assets, 230, ARENA_H // 2, p2_ship, "left", lan_info[4].get("upgrades", {}), lan_info[4].get("skin", "default"), lan_info[4].get("trail", "default"))
        p2 = Spaceship(ships_assets, ARENA_W - 230, ARENA_H // 2, p1_ship, "right", get_ship_upgrades(db, p1_ship), eq_skin, eq_trail)
        me_ship, opp_ship = p2, p1
    else:
        p1 = Spaceship(ships_assets, 230, ARENA_H // 2, p1_ship, "left", get_ship_upgrades(db, p1_ship), eq_skin, eq_trail)
        p2, me_ship, opp_ship = None, p1, None

    wave_num, score, combo, combo_timer, shards_run, revive_used = 1, 0, 0, 0, 0, False
    kill_streak, ann_txt, ann_col, ann_timer = 0, "", GOLD, 0
    sec_cfg = CAMPAIGN_SECTORS[sector_idx % len(CAMPAIGN_SECTORS)]
    sec_title = f"S{sector_idx + 1}: {sec_cfg.get('name', sec_cfg.get('title', 'SECTOR'))}"
    eff_ai_diff = sec_cfg.get("ai_diff", ai_diff) if mode == "CAMPAIGN" else ai_diff
    if mode == "CAMPAIGN":
        raw_ar = sec_cfg.get("arena_mode", sec_cfg.get("arena", arena_mode))
        arena_mode = "walls" if raw_ar == "cage" else raw_ar

    if mode in ("ARCADE", "LOCAL2P", "LAN"):
        if not is_lan_client:
            p2_upgs = get_ship_upgrades(db, p2_ship) if mode == "LOCAL2P" else (lan_info[4].get("upgrades", {}) if lan_info else {})
            p2 = Spaceship(ships_assets, ARENA_W - 230, ARENA_H // 2, p2_ship, "right", p2_upgs, lan_info[4].get("skin", "default") if lan_info else "default", lan_info[4].get("trail", "default") if lan_info else "default")
            opp_ship = p2
        enemies = [opp_ship]
    else:
        enemies = spawn_wave_enemies(ships_assets, 1, sector_idx if mode == "CAMPAIGN" else None)
        opp_ship = enemies[0]

    has_boss = any(isinstance(e, BossShip) for e in enemies)
    sfx.play_bgm("boss" if has_boss else "battle")
    if has_boss:
        ann_txt, ann_col, ann_timer = "WARNING: MOTHERSHIP INBOUND!", RED, 150
    bullets, missiles, powerups, lan_ast_snap, lan_msl_snap, lan_pu_snap, lan_pu_cache = [], [], [], [], [], [], {}
    asteroids = [AnimatedAsteroid(assets["ast_large"], assets["ast_small"]) for _ in range(4)]
    arena_surf = pygame.Surface((ARENA_W, ARENA_H)).convert()
    pu_timer, accum, step_dt = 300, 0.0, 1.0 / 60.0
    tut_timer = 360 if not settings.get("tutorial_done", False) else 0
    if tut_timer > 0:
        settings["tutorial_done"] = True; save_settings(settings)
    touch_ctrl.reset()

    def _on_enemy_kill(en):
        nonlocal score, combo, combo_timer, shards_run, kill_streak, ann_txt, ann_col, ann_timer
        me_ship.on_enemy_destroyed(fx)
        combo += 1; combo_timer = 210; kill_streak += 1
        is_b = isinstance(en, BossShip)
        fx.add_shockwave(en.x, en.y, GOLD if is_b else ORANGE, 180 if is_b else 100)
        fx.add_particles(en.x, en.y, ORANGE, 38 if is_b else 22, (2, 7.5))
        fx.trigger_shake(15 if is_b else 8, 9 if is_b else 3)
        sfx.play("explosion")
        if not is_lan_client and not is_lan_host:
            ann_map = {1: ("FIRST BLOOD!", CYAN), 2: ("DOUBLE KILL!", GREEN), 3: ("TRIPLE KILL!", GOLD), 4: ("MEGA RAMPAGE!", ORANGE)}
            ann_txt, ann_col = ("BOSS OBLITERATED!", GOLD) if is_b else ann_map.get(kill_streak, ("GODLIKE OVERDRIVE!", MAGENTA))
            ann_timer = 110
        if is_lan_host:
            emit_lan_fx(lan_sess, {"t": "exp", "x": round(en.x, 1), "y": round(en.y, 1), "c": list(ORANGE), "r": 120, "sh": 10})
            emit_lan_fx(lan_sess, {"t": "sfx", "k": "explosion"})
        trigger_haptic(haptics_on, 45 if is_b else 25)
        if allow_meta:
            db["best_combo"] = max(db.get("best_combo", 0), combo)
            shards_run += SHARD_REWARDS["boss_kill"] if is_b else (22 + combo * 3)
            score += (1000 if is_b else 150) * max(1, combo)
            advance_daily_mission(db, "kills", 1)
            if is_b:
                db["gems"] = db.get("gems", 0) + SHARD_REWARDS["boss_gems"]
                advance_daily_mission(db, "boss", 1); unlock_achievement(db, "wave_5", fx.add_achievement_toast)

    def _lan_result_screen(won, p1_dmg):
        earned = (SHARD_REWARDS["match_win"] if won else SHARD_REWARDS["match_loss"]) * (2 if db.get("vip_pass", False) else 1)
        db["matches"] = db.get("matches", 0) + 1; db["total_damage"] = db.get("total_damage", 0) + int(p1_dmg)
        if won: db["p1_wins"] = db.get("p1_wins", 0) + 1
        db["shards"] = db.get("shards", 0) + earned; save_db(db)
        return round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, "VICTORY!" if won else "DEFEAT", "LAN DUEL COMPLETE", GREEN if won else RED, [f"REWARD: +{earned} STAR SHARDS", f"DAMAGE: {int(p1_dmg)}"], allow_ad_double=True, shards_earned=earned)

    while True:
        accum += min(0.05, clock.tick(FPS) / 1000.0)
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport):
                return QUIT_TOKEN, sector_idx
            if is_back_event(ev) or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_p):
                touch_ctrl.reset()
                act = pause_modal(screen, canvas, viewport, clock, fonts, sfx, settings, touch_ctrl, assets=assets, hide_restart=(mode == "LAN"))
                bg_idx = int(settings.get("bg_idx", bg_idx)); touch_ctrl.reset()
                if act != "RESUME": return act, sector_idx
            touch_ctrl.handle_event(ev)

        if touch_ctrl.consume_pause():
            touch_ctrl.reset()
            act = pause_modal(screen, canvas, viewport, clock, fonts, sfx, settings, touch_ctrl, assets=assets, hide_restart=(mode == "LAN"))
            bg_idx = int(settings.get("bg_idx", bg_idx)); touch_ctrl.reset()
            if act != "RESUME": return act, sector_idx
        if touch_ctrl.consume_autofire():
            sfx.play("click")

        while accum >= step_dt:
            accum -= step_dt
            if tut_timer > 0: tut_timer -= 1
            if ann_timer > 0: ann_timer -= 1
            if fx.hitstop > 0:
                fx.hitstop -= 1; continue
            if combo_timer > 0:
                combo_timer -= 1
                if combo_timer == 0: combo = 0
            keys, c1 = pygame.key.get_pressed(), settings["controls"]["p1"]
            t_act = touch_ctrl.get_p1_actions(me_ship)

            if is_lan_client:
                lan_sess.poll()
                for ev_fx in lan_sess.pop_events(): apply_lan_fx(ev_fx, fx, sfx)
                if lan_sess.latest_match_over:
                    ov = lan_sess.latest_match_over
                    return _lan_result_screen(ov.get("winner") == "p2", ov.get("p2_dmg", 0)), sector_idx
                if not lan_sess.connected: return "MENU", sector_idx
                t_act["thrust"] = max(1.0 if keys[c1["thrust"]] else 0.0, t_act["thrust"])
                kb_trn = (1.0 if keys[c1["left"]] else 0.0) - (1.0 if keys[c1["right"]] else 0.0)
                t_act["turn"] = kb_trn if abs(kb_trn) > 0.01 else t_act["turn"]
                for k_act in ("brake", "fire", "ability", "missile"): t_act[k_act] = bool(keys[c1[k_act]]) or t_act[k_act]
                lan_sess.send_input(t_act)
                st = lan_sess.latest_state
                if st:
                    for shp, ks in ((p1, "p1"), (p2, "p2")):
                        if shp and st.get(ks): sync_lan_ship_visuals(shp, st[ks], fx)
                    bullets, lan_ast_snap, lan_msl_snap, lan_pu_snap = st.get("b", []), st.get("ast", []), st.get("msl", []), st.get("pu", [])
                    hz = st.get("hz"); hazards.pulse += 0.08
                    if hz:
                        hazards.active_kind, hazards.timer, hazards.pos1, hazards.pos2, hazards.flare_y, hazards.mines = hz.get("k"), hz.get("t", 0), tuple(hz.get("p1", (ARENA_W // 2, ARENA_H // 2))), tuple(hz.get("p2", (ARENA_W // 2, ARENA_H // 2))), hz.get("fy", ARENA_H // 2), hz.get("m", [])
                    else: hazards.active_kind = None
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
                                if abs(diff) < 14: p1.angle = (p1.angle + diff * 0.28) % 360
                        p1.shoot(bullets, fx, sfx)
                    if bool(keys[c1["ability"]]) or t_act["ability"]: p1.activate_ability(bullets, enemies, fx, sfx, arena_mode, missiles=missiles)
                    if bool(keys[c1["missile"]]) or t_act["missile"]: p1.shoot_missile(missiles, enemies, fx, sfx, arena_mode)
                    if p1.drone: p1.drone.update(enemies, bullets, arena_mode, sfx)
                if p2 is not None and p2.health > 0 and getattr(p2, "drone", None) is not None:
                    p2.drone.update([p1], bullets, arena_mode, sfx)
                if mode == "LOCAL2P" and p2 and p2.health > 0:
                    c2 = settings["controls"]["p2"]
                    p2.move(1.0 if keys[c2["thrust"]] else 0.0, bool(keys[c2["brake"]]), (1.0 if keys[c2["left"]] else 0.0) - (1.0 if keys[c2["right"]] else 0.0), arena_mode, fx)
                    if keys[c2["fire"]]: p2.shoot(bullets, fx, sfx)
                    if keys[c2["ability"]]: p2.activate_ability(bullets, [p1], fx, sfx, arena_mode, missiles=missiles)
                    if keys[c2["missile"]]: p2.shoot_missile(missiles, [p1], fx, sfx, arena_mode)
                elif is_lan_host:
                    lan_sess.poll()
                    if not lan_sess.connected: return "MENU", sector_idx
                    rin = lan_sess.latest_input
                    if p2 and p2.health > 0 and rin:
                        p2.move(rin.get("thrust", 0.0), rin.get("brake", False), rin.get("turn", 0.0), arena_mode, fx)
                        if rin.get("fire"): p2.shoot(bullets, fx, sfx)
                        if rin.get("ability"): p2.activate_ability(bullets, [p1], fx, sfx, arena_mode, missiles=missiles)
                        if rin.get("missile"): p2.shoot_missile(missiles, [p1], fx, sfx, arena_mode)
                else:
                    for en in enemies:
                        if en.health > 0:
                            if isinstance(en, BossShip): en.update_boss([p1], bullets, fx, sfx)
                            else: update_ai_ship(en, p1, asteroids, powerups, bullets, missiles, arena_mode, eff_ai_diff, fx, sfx, getattr(en, "personality", "BALANCED"))

                all_ships = [p1] + [e for e in enemies if e and e.health > 0]
                for i in range(len(all_ships)):
                    for j in range(i + 1, len(all_ships)): handle_ship_pair_collision(all_ships[i], all_ships[j], fx, sfx, arena_mode)
                if settings.get("arena_events", True): hazards.update(all_ships, bullets, missiles, arena_mode, fx, sfx)

                for b in bullets[:]:
                    b["x"] += b["vx"]; b["y"] += b["vy"]; b["life"] -= 1
                    if arena_mode == "warp": b["x"] %= ARENA_W; b["y"] %= ARENA_H
                    elif b["x"] < 0 or b["x"] > ARENA_W or b["y"] < 0 or b["y"] > ARENA_H:
                        bullets.remove(b); continue
                    if b["life"] <= 0: bullets.remove(b); continue
                    hit_done = False
                    for shp in all_ships:
                        if shp.side != b["side"] and shp.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                            if shp.reflect_timer > 0:
                                b["side"], b["vx"], b["vy"], b["color"] = shp.side, -b["vx"], -b["vy"], GREEN; sfx.play("shield")
                                if shp is p1 and allow_meta: unlock_achievement(db, "reflect_master", fx.add_achievement_toast)
                                break
                            shp.take_damage(b["damage"], fx, sfx, source_ship=(p1 if b["side"] == "left" else p2), grant_invuln=False, is_crit=b.get("crit", False))
                            fx.add_particles(b["x"], b["y"], b["color"], 6, (1, 4), 12); sfx.play("hit", min_gap=0.05)
                            if is_lan_host:
                                emit_lan_fx(lan_sess, {"t": "hit", "x": round(b["x"], 1), "y": round(b["y"], 1), "c": list(b["color"])})
                                emit_lan_fx(lan_sess, {"t": "sfx", "k": "hit"})
                            if shp is p1: trigger_haptic(haptics_on, 16)
                            hit_done = True; break
                    if hit_done and b in bullets: bullets.remove(b); continue
                    for ast in asteroids[:]:
                        if ast.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                            ast.hp -= b["damage"]; ast.hit_flash = 3
                            if b in bullets: bullets.remove(b)
                            if ast.hp <= 0:
                                asteroids.remove(ast); fx.add_particles(ast.x, ast.y, GRAY, 14, (1.5, 5)); sfx.play("explosion")
                                if is_lan_host: emit_lan_fx(lan_sess, {"t": "exp", "x": round(ast.x, 1), "y": round(ast.y, 1), "c": list(GRAY), "r": 50, "sh": 4})
                                if allow_meta:
                                    db["asteroids_destroyed"] = db.get("asteroids_destroyed", 0) + 1; advance_daily_mission(db, "asteroids", 1)
                                    shards_run += SHARD_REWARDS["asteroid"]
                                    if db["asteroids_destroyed"] >= 10: unlock_achievement(db, "asteroid_miner", fx.add_achievement_toast)
                                if ast.size_tier == "large":
                                    for _ in range(2): asteroids.append(AnimatedAsteroid(assets["ast_large"], assets["ast_small"], ast.x, ast.y, "small"))
                            break

                for m in missiles[:]:
                    if not m.update(arena_mode, fx): missiles.remove(m); continue
                    for shp in all_ships:
                        if shp.side != m.side and shp.hits_point(m.x, m.y, m.radius, arena_mode):
                            shp.take_damage(m.damage, fx, sfx, source_ship=m.owner, grant_invuln=False)
                            fx.add_shockwave(m.x, m.y, ORANGE, 85); sfx.play("explosion")
                            if is_lan_host:
                                emit_lan_fx(lan_sess, {"t": "exp", "x": round(m.x, 1), "y": round(m.y, 1), "c": list(ORANGE), "r": 85, "sh": 8})
                                emit_lan_fx(lan_sess, {"t": "sfx", "k": "explosion"})
                            if m.side == "left" and allow_meta: unlock_achievement(db, "missile_ace", fx.add_achievement_toast)
                            missiles.remove(m); break

                for en in enemies:
                    if en.health <= 0 and not getattr(en, "_kill_counted", False): en._kill_counted = True; _on_enemy_kill(en)
                for ast in asteroids: ast.update(arena_mode)
                resolve_asteroid_collisions(asteroids, arena_mode)
                if len(asteroids) < 3 and random.random() < 0.01: asteroids.append(AnimatedAsteroid(assets["ast_large"], assets["ast_small"]))

                pu_timer -= 1
                if pu_timer <= 0 and len(powerups) < 3: powerups.append(PowerUp(fonts)); pu_timer = 420
                for pu in powerups[:]:
                    if not pu.update(): powerups.remove(pu); continue
                    for shp in all_ships:
                        if shp.magnet_timer > 0 and wrapped_dist(shp.x, shp.y, pu.x, pu.y, arena_mode) < 280:
                            mdx, mdy = wrapped_delta(pu.x, pu.y, shp.x, shp.y, arena_mode); md = max(1.0, math.hypot(mdx, mdy))
                            pu.x += (mdx / md) * 4.5; pu.y += (mdy / md) * 4.5
                        if shp.hits_point(pu.x, pu.y, pu.radius, arena_mode):
                            apply_powerup_pickup(shp, pu, enemies, asteroids, bullets, fx, sfx, db, _on_enemy_kill, allow_meta); powerups.remove(pu); break

                if is_lan_host:
                    def _pack_shp(s):
                        return {"x": round(s.x, 1), "y": round(s.y, 1), "a": round(s.angle, 1), "vx": round(s.vx, 2), "vy": round(s.vy, 2), "hp": round(s.health, 1), "sh": round(s.shield, 1), "od": s.overdrive_timer, "odc": round(s.overdrive_charge, 1), "rf": s.reflect_timer, "msl": s.missiles, "acd": s.ability_cd, "thr": s.thrusting, "inv": s.invuln_timer, "hf": getattr(s, "hit_flash", 0), "dmg": int(s.damage_dealt), "dr": 1 if s.drone else 0, "da": round(s.drone.orbit_ang, 2) if s.drone else 0}
                    hz_pkt = {"k": hazards.active_kind, "t": hazards.timer, "p1": list(hazards.pos1), "p2": list(hazards.pos2), "fy": hazards.flare_y, "m": hazards.mines} if hazards.active_kind else None
                    lan_sess.send_state({"p1": _pack_shp(p1), "p2": _pack_shp(p2) if p2 else None, "b": [{"x": round(b["x"], 1), "y": round(b["y"], 1), "vx": round(b["vx"], 1), "vy": round(b["vy"], 1), "shape": b.get("shape", "bolt"), "radius": b["radius"], "color": list(b["color"])} for b in bullets[:40]], "ast": [{"x": round(a.x, 1), "y": round(a.y, 1), "r": int(a.radius), "t": 1 if a.size_tier == "large" else 0, "f": int(a.frame_idx), "hf": int(a.hit_flash)} for a in asteroids[:8]], "msl": [{"x": round(m.x, 1), "y": round(m.y, 1), "a": round(m.angle, 1), "c": list(m.color)} for m in missiles[:10]], "pu": [{"x": round(p.x, 1), "y": round(p.y, 1), "k": p.kind, "l": int(p.life)} for p in powerups[:5]], "hz": hz_pkt})
                fx.update()

            if is_lan_host and (p1.health <= 0 or (p2 and p2.health <= 0)):
                winner = "p2" if p1.health <= 0 else "p1"
                lan_sess.send_match_over({"winner": winner, "p1_dmg": int(p1.damage_dealt), "p2_dmg": int(p2.damage_dealt if p2 else 0)})
                lan_sess.flush_tx_wait(0.45); return _lan_result_screen(winner == "p1", p1.damage_dealt), sector_idx

            if me_ship.health <= 0 and not is_lan_client:
                if mode == "LOCAL2P":
                    sfx.play("win"); return round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, "PLAYER 2 WINS!", "LOCAL DUEL COMPLETE", MAGENTA, [f"P1 DMG: {p1.damage_dealt}   |   P2 DMG: {p2.damage_dealt if p2 else 0}"]), sector_idx
                if mode in ("WAVE", "CAMPAIGN") and not revive_used:
                    revive_used = True; touch_ctrl.reset()
                    rev_res = second_wind_revive_modal(screen, canvas, viewport, clock, assets, sfx, db)
                    if rev_res == QUIT_TOKEN: return QUIT_TOKEN, sector_idx
                    if rev_res:
                        me_ship.health, me_ship.shield, me_ship.invuln_timer = me_ship.max_hp * 0.75, me_ship.max_shield, 150
                        fx.add_shockwave(me_ship.x, me_ship.y, GOLD, 220); touch_ctrl.reset(); continue
                db["matches"] = db.get("matches", 0) + 1; db["p1_streak"] = 0; db["ai_wins"] = db.get("ai_wins", 0) + 1; db["total_damage"] = db.get("total_damage", 0) + me_ship.damage_dealt
                earned = (SHARD_REWARDS["match_loss"] + shards_run) * (2 if db.get("vip_pass", False) else 1)
                db["shards"] = db.get("shards", 0) + earned; lvl_ups = add_pilot_xp(db, 90 + wave_num * 25); save_db(db)
                rew_lines = [f"STAR SHARDS EARNED: +{earned}", f"DAMAGE DEALT: {me_ship.damage_dealt}"] + [f"LEVEL UP -> LV.{lv}! (+{bs} SH, +{bg} CORES)" for lv, bs, bg in lvl_ups]
                sfx.play("explosion"); return round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, "DEFEAT", "SQUADRON HULL BREACHED", RED, rew_lines, is_campaign=(mode == "CAMPAIGN"), campaign_won=False, allow_ad_double=True, shards_earned=earned), sector_idx

            if not is_lan_client and all(e.health <= 0 for e in enemies):
                if mode == "LOCAL2P":
                    sfx.play("win"); return round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, "PLAYER 1 WINS!", "LOCAL DUEL COMPLETE", GREEN, [f"P1 DMG: {p1.damage_dealt}   |   P2 DMG: {p2.damage_dealt if p2 else 0}"]), sector_idx
                if mode == "WAVE":
                    shards_run += SHARD_REWARDS["wave_clear"]; db["best_wave"] = max(db.get("best_wave", 0), wave_num); save_db(db); wave_num += 1; touch_ctrl.reset()
                    if perk_draft_overlay(screen, canvas, viewport, clock, fonts, sfx, [me_ship]) == QUIT_TOKEN: return QUIT_TOKEN, sector_idx
                    touch_ctrl.reset(); bullets.clear(); missiles.clear(); powerups.clear(); hazards = ArenaHazards()
                    enemies = spawn_wave_enemies(ships_assets, wave_num); opp_ship = enemies[0]
                    has_b = any(isinstance(e, BossShip) for e in enemies)
                    sfx.play_bgm("boss" if has_b else "battle")
                    if has_b: ann_txt, ann_col, ann_timer = f"WARNING: WAVE {wave_num} MOTHERSHIP!", RED, 150
                    continue
                is_final = (mode == "CAMPAIGN" and sector_idx == len(CAMPAIGN_SECTORS) - 1)
                db["matches"] = db.get("matches", 0) + 1; db["p1_wins"] = db.get("p1_wins", 0) + 1; db["p1_streak"] = db.get("p1_streak", 0) + 1
                db["best_streak"] = max(db.get("best_streak", 0), db["p1_streak"]); db["total_damage"] = db.get("total_damage", 0) + me_ship.damage_dealt
                sw = db.setdefault("ship_wins", {}); sw[p1_ship] = sw.get(p1_ship, 0) + 1; advance_daily_mission(db, "wins", 1)
                toast_str = None
                if unlock_achievement(db, "first_blood", fx.add_achievement_toast): toast_str = "ACHIEVEMENT UNLOCKED: FIRST BLOOD!"
                if me_ship.health >= me_ship.max_hp * 0.99 and unlock_achievement(db, "untouchable", fx.add_achievement_toast): toast_str = "ACHIEVEMENT UNLOCKED: UNTOUCHABLE!"
                if db["p1_streak"] >= 3 and unlock_achievement(db, "streak_3", fx.add_achievement_toast): toast_str = "ACHIEVEMENT UNLOCKED: UNSTOPPABLE (3X STREAK)!"
                stars_earned = 3 if me_ship.health > me_ship.max_hp * 0.7 else (2 if me_ship.health > me_ship.max_hp * 0.35 else 1)
                sec_bonus = int(sec_cfg.get("reward", 150)) if mode == "CAMPAIGN" else 0
                if mode == "CAMPAIGN": db.setdefault("campaign_stars", {})[str(sector_idx)] = max(int(db.get("campaign_stars", {}).get(str(sector_idx), 0)), stars_earned)
                if is_final: sec_bonus += 500; toast_str = "ALL 10 SECTORS CONQUERED! +500 BONUS SHARDS"
                earned = (SHARD_REWARDS["match_win"] + shards_run + sec_bonus) * (2 if db.get("vip_pass", False) else 1)
                db["shards"] = db.get("shards", 0) + earned; lvl_ups = add_pilot_xp(db, 180 + stars_earned * 40); save_db(db)
                rew_lines = [f"VICTORY REWARD: +{earned} STAR SHARDS", f"PILOT RATING: {'*' * stars_earned}   |   DMG: {me_ship.damage_dealt}"] + [f"LEVEL UP -> LV.{lv}! (+{bs} SH, +{bg} CORES)" for lv, bs, bg in lvl_ups]
                sfx.play("win"); hdr_t = "CAMPAIGN COMPLETED!" if is_final else ("SECTOR CLEARED!" if mode == "CAMPAIGN" else "VICTORY!")
                return round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, hdr_t, sec_title if mode == "CAMPAIGN" else "ENEMY SQUADRON ELIMINATED", GOLD if is_final else GREEN, rew_lines, is_campaign=(mode == "CAMPAIGN"), campaign_won=True, is_final_sector=is_final, allow_ad_double=True, shards_earned=earned, toast_msg=toast_str), (sector_idx if is_final else (sector_idx + 1) % len(CAMPAIGN_SECTORS))

        cam_mode = "ARENA" if settings.get("camera_mode", "FOLLOW") == "ARENA" else "FOLLOW"
        cam_x, cam_y, zoom = cam.update([p1, p2] if (mode == "LOCAL2P" and p2) else [me_ship], cam_mode, fx.shake)
        vx, vy, vw, vh = cam.visible_rect()
        arena_surf.fill((6, 10, 22))
        bg_name = bgs[bg_idx % len(bgs)][0] if bgs else "DEEP SPACE"
        if bgs: arena_surf.blit(get_arena_bg(bgs[bg_idx % len(bgs)][1], arena_surf.get_size()), (0, 0))
        stars.update_and_draw(arena_surf, me_ship.vx * 0.12, me_ship.vy * 0.12)
        hazards.draw(arena_surf, 0.0, 0.0)
        if is_lan_client:
            draw_lan_asteroids(arena_surf, assets, lan_ast_snap, arena_mode); draw_lan_powerups(arena_surf, fonts, lan_pu_snap, lan_pu_cache)
        else:
            for ast in asteroids: ast.draw(arena_surf, arena_mode, 0.0, 0.0)
            for pu in powerups: pu.draw(arena_surf, 0.0, 0.0)
        for b in bullets: draw_bullet_fx(arena_surf, b)
        if is_lan_client: draw_lan_missiles(arena_surf, lan_msl_snap, fx)
        else:
            for m in missiles: m.draw(arena_surf, 0.0, 0.0)
        for en in enemies:
            if en and en.health > 0: en.draw(arena_surf, arena_mode, 0.0, 0.0)
        if me_ship.health > 0: me_ship.draw(arena_surf, arena_mode, 0.0, 0.0)
        fx.draw(arena_surf, 0.0, 0.0)
        crop = arena_surf.subsurface(pygame.Rect(vx, vy, max(1, vw), max(1, vh)))
        if vw == WIDTH and vh == HEIGHT: canvas.blit(crop, (0, 0))
        else: pygame.transform.smoothscale(crop, (WIDTH, HEIGHT), canvas)
        draw_radar_arrows(canvas, fonts, me_ship, enemies, cam_x, cam_y, WIDTH, HEIGHT, zoom)
        fx.draw_low_hp_edge(canvas, me_ship.health / max(1.0, me_ship.max_hp))
        if opp_ship is not None and opp_ship.health <= 0 and enemies:
            alive_opp = [en for en in enemies if en.health > 0]
            if alive_opp: opp_ship = alive_opp[0]
        draw_match_hud(canvas, fonts, me_ship, opp_ship, mode, wave_num, score, combo, sec_title, bg_name)
        draw_announcer_banner(canvas, fonts, ann_txt, ann_col, ann_timer)
        draw_tutorial_banner(canvas, fonts, tut_timer)
        if mode != "LOCAL2P": touch_ctrl.draw(canvas, fonts, me_ship, edit_mode=False)
        fx.draw_toast(canvas); viewport.present(screen, canvas)


def main():
    import os
    from paths import is_android
    if is_android():
        os.environ["SDL_ANDROID_TRAP_BACK_BUTTON"] = "1"
        os.environ.setdefault("SDL_HINT_RENDER_DRIVER", "opengles2")
        os.environ.setdefault("SDL_HINT_RENDER_SCALE_QUALITY", "1")
    pygame.init(); init_android_platform()
    settings, db = load_settings(), load_db()
    sdl_scaled = False
    if is_android():
        try: screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.SCALED | pygame.FULLSCREEN); sdl_scaled = True
        except Exception: screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    else:
        info = pygame.display.Info()
        screen = pygame.display.set_mode((info.current_w or WIDTH, info.current_h or HEIGHT), pygame.RESIZABLE)
    pygame.display.set_caption(APP_TITLE); apply_immersive_mode()
    canvas, viewport = pygame.Surface((WIDTH, HEIGHT)).convert(), Viewport(WIDTH, HEIGHT, sdl_scaled=sdl_scaled)
    canvas.fill((6, 10, 22)); viewport.present(screen, canvas); clock = pygame.time.Clock()
    splash_surf, load_font = load_splash_surface(WIDTH, HEIGHT), pygame.font.Font(None, 28)

    def _on_load_progress(pct, msg):
        if splash_surf is not None: canvas.blit(splash_surf, (0, 0))
        else: canvas.fill((6, 10, 22))
        bx, by, bw, bh = (WIDTH - 520) // 2, HEIGHT - 84, 520, 18
        pygame.draw.rect(canvas, (16, 24, 44), (bx, by, bw, bh), border_radius=9)
        pygame.draw.rect(canvas, CYAN, (bx, by, max(12, int(bw * max(0.0, min(1.0, pct)))), bh), border_radius=9)
        pygame.draw.rect(canvas, WHITE, (bx, by, bw, bh), width=1, border_radius=9)
        ts = load_font.render(str(msg), True, WHITE); canvas.blit(ts, (WIDTH // 2 - ts.get_width() // 2, by - 32))
        pygame.event.pump(); viewport.present(screen, canvas)

    assets = load_all_assets(progress_cb=_on_load_progress)
    if assets.get("icon"): pygame.display.set_icon(assets["icon"])
    sfx = SoundBank(settings.get("sfx_volume", 0.75), settings.get("bgm_volume", 0.45), settings.get("muted", False))
    if not first_run_consent_modal(screen, canvas, viewport, clock, assets["fonts"], sfx, settings, assets=assets, bg_idx=settings.get("bg_idx", 0)):
        pygame.quit(); return
    touch_ctrl, ad_mgr = TouchControls(viewport, settings), get_ad_manager(); ad_mgr.init(settings)
    ai_diffs, arenas, menu_diff, menu_arena = ["EASY", "NORMAL", "HARD", "INSANE"], ["walls", "warp"], 1, 0
    bg_idx = int(settings.get("bg_idx", 0)) % len(assets["bgs"]) if assets.get("bgs") else 0
    running = True

    while running:
        mode, ai_diff, arena_mode, ret_bg = main_menu(screen, canvas, viewport, clock, assets, db, sfx, settings, menu_diff, menu_arena, bg_idx)
        bg_idx = ret_bg
        if isinstance(ai_diff, int): menu_diff = ai_diff
        elif ai_diff in ai_diffs: menu_diff = ai_diffs.index(ai_diff)
        if isinstance(arena_mode, int): menu_arena = arena_mode
        elif arena_mode in arenas: menu_arena = arenas.index(arena_mode)
        if mode in ("QUIT", QUIT_TOKEN): break
        elif mode == "SETTINGS":
            if settings_and_hud_screen(screen, canvas, viewport, clock, assets, settings, sfx, touch_ctrl) == QUIT_TOKEN: break
            bg_idx = int(settings.get("bg_idx", bg_idx))
        elif mode == "MISSIONS":
            if missions_modal(screen, canvas, viewport, clock, assets, db, sfx, settings=settings, bg_idx=bg_idx) == QUIT_TOKEN: break
        elif mode == "RECORDS":
            if records_and_manual_screen(screen, canvas, viewport, clock, assets, db, sfx, settings=settings, bg_idx=bg_idx) == QUIT_TOKEN: break
        elif mode == "CAMPAIGN":
            sec = campaign_select_screen(screen, canvas, viewport, clock, assets, db, sfx, settings=settings, bg_idx=bg_idx)
            if sec == QUIT_TOKEN: break
            if sec is None: continue
            raw_ar = CAMPAIGN_SECTORS[sec % len(CAMPAIGN_SECTORS)].get("arena_mode", arena_mode)
            sel = hangar_select(screen, canvas, viewport, clock, assets, db, sfx, False, "CAMPAIGN", "walls" if raw_ar == "cage" else raw_ar, bg_idx, settings=settings, lock_arena=True)
            if sel == QUIT_TOKEN: break
            bg_idx = int(settings.get("bg_idx", bg_idx))
            if not sel: continue
            p1_s, p2_s, ar, bg_idx = sel
            while True:
                act, sec = run_match(screen, canvas, viewport, clock, assets, db, sfx, settings, touch_ctrl, "CAMPAIGN", p1_s, p2_s, "NORMAL", ar, bg_idx, sector_idx=sec)
                bg_idx = int(settings.get("bg_idx", bg_idx))
                if act == QUIT_TOKEN: running = False; break
                if act in ("AGAIN", "RESTART", "NEXT_SECTOR"): continue
                if ad_mgr.maybe_show_interstitial(screen, canvas, viewport, clock, assets["fonts"], sfx, db) == "QUIT": running = False
                sfx.play_bgm("menu"); break
        elif mode == "LAN":
            sel = hangar_select(screen, canvas, viewport, clock, assets, db, sfx, False, "2P LAN", arena_mode, bg_idx, settings=settings)
            if sel == QUIT_TOKEN: break
            bg_idx = int(settings.get("bg_idx", bg_idx))
            if not sel: continue
            p1_s, _, ar, bg_idx = sel
            lan_res = lan_lobby_screen(screen, canvas, viewport, clock, assets, db, sfx, p1_s, ar, settings=settings, bg_idx=bg_idx)
            if lan_res == QUIT_TOKEN: break
            if not lan_res: continue
            sess, role, peer_s, eff_ar, pmeta = lan_res
            while True:
                sess.reset_match_flags()
                act, _ = run_match(screen, canvas, viewport, clock, assets, db, sfx, settings, touch_ctrl, "LAN", p1_s, peer_s, "NORMAL", eff_ar, bg_idx, lan_info=(sess, role, peer_s, eff_ar, pmeta))
                bg_idx = int(settings.get("bg_idx", bg_idx))
                if act == QUIT_TOKEN: running = False; break
                if act in ("AGAIN", "RESTART"):
                    rm = lan_rematch_wait(screen, canvas, viewport, clock, assets["fonts"], sfx, sess, assets=assets, settings=settings, bg_idx=bg_idx)
                    if rm == QUIT_TOKEN: running = False; break
                    if rm: continue
                break
            sess.close(); sfx.play_bgm("menu")
        else:
            sel = hangar_select(screen, canvas, viewport, clock, assets, db, sfx, (mode == "LOCAL2P"), mode, arena_mode, bg_idx, settings=settings)
            if sel == QUIT_TOKEN: break
            bg_idx = int(settings.get("bg_idx", bg_idx))
            if not sel: continue
            p1_s, p2_s, ar, bg_idx = sel
            while True:
                act, _ = run_match(screen, canvas, viewport, clock, assets, db, sfx, settings, touch_ctrl, mode, p1_s, p2_s, ai_diff or "NORMAL", ar, bg_idx)
                bg_idx = int(settings.get("bg_idx", bg_idx))
                if act == QUIT_TOKEN: running = False; break
                if act in ("AGAIN", "RESTART"): continue
                if mode != "LOCAL2P" and ad_mgr.maybe_show_interstitial(screen, canvas, viewport, clock, assets["fonts"], sfx, db) == "QUIT": running = False
                sfx.play_bgm("menu"); break
    pygame.quit()


if __name__ == "__main__":
    main()
