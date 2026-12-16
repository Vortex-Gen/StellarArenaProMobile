import math
import random
import pygame
from config import (
    WIDTH, HEIGHT, ARENA_W, ARENA_H, FPS, APP_TITLE,
    CYAN, MAGENTA, GREEN, YELLOW, GOLD, ORANGE, RED, PURPLE, WHITE, GRAY,
    SHARD_REWARDS,
)
from storage import load_db, save_db, load_settings, unlock_achievement
from progression import get_ship_upgrades, advance_daily_mission, add_pilot_xp
from assets_loader import load_all_assets
from audio import SoundBank
from fx import ParallaxStarfield, FXManager, wrapped_delta, wrapped_dist
from entities import Spaceship, BossShip, AnimatedAsteroid, PowerUp, resolve_asteroid_collisions, ArenaHazards
from touch_controls import TouchControls
from perks import perk_draft_overlay
from monetization import get_ad_manager
from platform_android import init_android_platform, trigger_haptic
from ai import update_ai_ship
from ui import (
    main_menu, hangar_select, settings_and_hud_screen,
    missions_modal, records_and_manual_screen, campaign_select_screen,
    pause_modal, CAMPAIGN_SECTORS,
)
from ui_overlays import lan_lobby_screen, second_wind_revive_modal, round_or_match_overlay
from viewport import Viewport


def handle_ship_pair_collision(s1, s2, fx, sfx):
    if not s1 or not s2 or s1.health <= 0 or s2.health <= 0:
        return
    dx, dy = s2.x - s1.x, s2.y - s1.y
    dist = math.hypot(dx, dy)
    min_d = s1.radius + s2.radius
    if 0 < dist < min_d:
        nx, ny = dx / dist, dy / dist
        ov = (min_d - dist) * 0.5
        s1.x -= nx * ov
        s1.y -= ny * ov
        s2.x += nx * ov
        s2.y += ny * ov
        rvx, rvy = s2.vx - s1.vx, s2.vy - s1.vy
        vel_along = rvx * nx + rvy * ny
        if vel_along < 0:
            imp = -vel_along * 0.85
            s1.vx -= imp * nx
            s1.vy -= imp * ny
            s2.vx += imp * nx
            s2.vy += imp * ny
            fx.add_particles((s1.x + s2.x) * 0.5, (s1.y + s2.y) * 0.5, CYAN, 8, (1, 4), 12)
            sfx.play("hit", min_gap=0.12)


def draw_match_hud(canvas, fonts, me_ship, opp_ship, mode, wave_num, score, combo, sector_title, bg_name):
    pygame.draw.rect(canvas, (8, 12, 24), (0, 0, WIDTH, 66))
    pygame.draw.line(canvas, CYAN, (0, 66), (WIDTH, 66), 2)

    p1_hp_r = max(0.0, me_ship.health / max(1.0, me_ship.max_hp))
    p1_sh_r = max(0.0, me_ship.shield / max(1.0, me_ship.max_shield))
    p1_od_r = 1.0 if me_ship.overdrive_timer > 0 else (me_ship.overdrive_charge / 100.0)
    canvas.blit(fonts["small"].render(f"YOU: {me_ship.name.upper()}", True, CYAN), (18, 6))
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


def apply_powerup_pickup(ship, pu, enemies, asteroids, bullets, arena_mode, fx, sfx, db, on_kill_cb):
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
            if en.health > 0:
                en.take_damage(75.0, fx, sfx, source_ship=ship, grant_invuln=False)
                if en.health <= 0 and not getattr(en, "_kill_counted", False):
                    en._kill_counted = True
                    on_kill_cb(en)
        for ast in asteroids[:]:
            asteroids.remove(ast)
            db["asteroids_destroyed"] = db.get("asteroids_destroyed", 0) + 1
            advance_daily_mission(db, "asteroids", 1)
    sfx.play("powerup")


def spawn_wave_enemies(ships_assets, wave_num, campaign_sector=None):
    if campaign_sector is not None:
        sec = CAMPAIGN_SECTORS[campaign_sector % len(CAMPAIGN_SECTORS)]
        if sec.get("boss", sec.get("is_boss", False)):
            return [BossShip(ships_assets, max(5, (campaign_sector + 1) * 2))]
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
            res.append(e)
        return res

    if wave_num % 5 == 0:
        return [BossShip(ships_assets, wave_num)]
    pool = list(ships_assets.keys())
    count = min(4, 1 + wave_num // 2)
    res = []
    for i in range(count):
        sk = random.choice(pool)
        e = Spaceship(ships_assets, ARENA_W - 180 - (i % 2) * 90, 160 + i * 165, sk, "right")
        e.max_hp *= (1.0 + (wave_num - 1) * 0.10)
        e.health = e.max_hp
        res.append(e)
    return res
def run_match(screen, canvas, viewport, clock, assets, db, sfx, settings, touch_ctrl, mode, p1_ship, p2_ship, ai_diff, arena_mode, bg_idx, lan_info=None, sector_idx=0):
    fonts = assets["fonts"]
    ships_assets = assets["ships"]
    bgs = assets["bgs"]
    fx = FXManager(fonts)
    fx.quality = settings.get("gfx_quality", "HIGH")
    stars = ParallaxStarfield(WIDTH, HEIGHT)
    hazards = ArenaHazards()
    haptics_on = bool(settings.get("haptics", True))
    is_lan_client = bool(mode == "LAN" and lan_info and lan_info[1] == "client")

    eq_skin = db.get("equipped_skin", "default")
    eq_trail = db.get("equipped_trail", "default")
    if is_lan_client:
        p1 = Spaceship(ships_assets, 230, ARENA_H // 2, p2_ship, "left", {}, lan_info[4].get("skin", "default"), lan_info[4].get("trail", "default"))
        p2 = Spaceship(ships_assets, ARENA_W - 230, ARENA_H // 2, p1_ship, "right", get_ship_upgrades(db, p1_ship), eq_skin, eq_trail)
        me_ship, opp_ship = p2, p1
    else:
        p1 = Spaceship(ships_assets, 230, ARENA_H // 2, p1_ship, "left", get_ship_upgrades(db, p1_ship), eq_skin, eq_trail)
        p2 = None
        me_ship, opp_ship = p1, None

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
            p2_upgs = get_ship_upgrades(db, p2_ship) if mode == "LOCAL2P" else {}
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
    asteroids = [AnimatedAsteroid(assets["ast_large"], assets["ast_small"]) for _ in range(4)]
    arena_surf = pygame.Surface((ARENA_W, ARENA_H)).convert()
    pu_timer, accum, step_dt = 300, 0.0, 1.0 / 60.0
    touch_ctrl.reset()

    def _on_enemy_kill(en):
        nonlocal score, combo, combo_timer, shards_run
        me_ship.on_enemy_destroyed(fx)
        combo += 1
        combo_timer = 210
        db["best_combo"] = max(db.get("best_combo", 0), combo)
        is_b = isinstance(en, BossShip)
        shards_run += SHARD_REWARDS["boss_kill"] if is_b else (22 + combo * 3)
        score += (1000 if is_b else 150) * max(1, combo)
        fx.add_shockwave(en.x, en.y, GOLD if is_b else ORANGE, 160 if is_b else 95)
        fx.add_particles(en.x, en.y, ORANGE, 32 if is_b else 20, (2, 7))
        fx.trigger_shake(12 if is_b else 7, 3)
        sfx.play("explosion")
        trigger_haptic(haptics_on, 45 if is_b else 25)
        advance_daily_mission(db, "kills", 1)
        if is_b:
            db["gems"] = db.get("gems", 0) + SHARD_REWARDS["boss_gems"]
            advance_daily_mission(db, "boss", 1)
            unlock_achievement(db, "wave_5", fx.add_achievement_toast)

    while True:
        accum += min(0.05, clock.tick(FPS) / 1000.0)
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return "MENU", sector_idx
            if ev.type == pygame.APP_WILLENTERBACKGROUND:
                if hasattr(sfx, "pause_all"):
                    sfx.pause_all()
                elif pygame.mixer.get_init():
                    pygame.mixer.pause()
            elif ev.type == pygame.APP_DIDENTERFOREGROUND:
                if hasattr(sfx, "resume_all"):
                    sfx.resume_all()
                elif pygame.mixer.get_init():
                    pygame.mixer.unpause()
            if ev.type == pygame.VIDEORESIZE and hasattr(viewport, "handle_resize"):
                viewport.handle_resize(ev.w, ev.h)
            if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_ESCAPE, pygame.K_p):
                touch_ctrl.reset()
                act = pause_modal(screen, canvas, viewport, clock, fonts, sfx, settings, touch_ctrl)
                touch_ctrl.reset()
                if act != "RESUME":
                    return act, sector_idx
            touch_ctrl.handle_event(ev)

        if touch_ctrl.consume_pause():
            touch_ctrl.reset()
            act = pause_modal(screen, canvas, viewport, clock, fonts, sfx, settings, touch_ctrl)
            touch_ctrl.reset()
            if act != "RESUME":
                return act, sector_idx
        if touch_ctrl.consume_autofire():
            sfx.play("click")

        while accum >= step_dt:
            accum -= step_dt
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
                sess = lan_info[0]
                sess.poll()
                if not sess.connected:
                    return "MENU", sector_idx
                t_act["thrust"] = max(1.0 if keys[c1["thrust"]] else 0.0, t_act["thrust"])
                kb_trn = (1.0 if keys[c1["left"]] else 0.0) - (1.0 if keys[c1["right"]] else 0.0)
                t_act["turn"] = kb_trn if abs(kb_trn) > 0.01 else t_act["turn"]
                for k_act in ("brake", "fire", "ability", "missile"):
                    t_act[k_act] = bool(keys[c1[k_act]]) or t_act[k_act]
                sess.send_input(t_act)
                st = sess.latest_state
                if st:
                    for shp, key_s in ((p1, "p1"), (p2, "p2")):
                        sd = st.get(key_s)
                        if shp and sd:
                            shp.x, shp.y, shp.angle = sd["x"], sd["y"], sd["a"]
                            shp.health, shp.shield = sd["hp"], sd["sh"]
                            shp.overdrive_timer = sd.get("od", 0)
                            shp.reflect_timer = sd.get("rf", 0)
                    bullets = st.get("b", [])
                    lan_ast_snap = st.get("ast", [])
                    lan_msl_snap = st.get("msl", [])
                    lan_pu_snap = st.get("pu", [])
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
                                tang = math.degrees(math.atan2(-ady, adx)) % 360
                                diff = (tang - p1.angle + 180) % 360 - 180
                                if abs(diff) < 14:
                                    p1.angle = (p1.angle + diff * 0.28) % 360
                        p1.shoot(bullets, fx, sfx)
                    if bool(keys[c1["ability"]]) or t_act["ability"]:
                        p1.activate_ability(bullets, enemies, fx, sfx, arena_mode)
                    if bool(keys[c1["missile"]]) or t_act["missile"]:
                        p1.shoot_missile(missiles, enemies, fx, sfx, arena_mode)
                    if p1.drone:
                        p1.drone.update(enemies, bullets, arena_mode, sfx)

                if mode == "LOCAL2P" and p2 and p2.health > 0:
                    c2 = settings["controls"]["p2"]
                    p2.move(1.0 if keys[c2["thrust"]] else 0.0, bool(keys[c2["brake"]]), (1.0 if keys[c2["left"]] else 0.0) - (1.0 if keys[c2["right"]] else 0.0), arena_mode, fx)
                    if keys[c2["fire"]]:
                        p2.shoot(bullets, fx, sfx)
                    if keys[c2["ability"]]:
                        p2.activate_ability(bullets, [p1], fx, sfx, arena_mode)
                    if keys[c2["missile"]]:
                        p2.shoot_missile(missiles, [p1], fx, sfx, arena_mode)
                elif mode == "LAN" and lan_info:
                    sess = lan_info[0]
                    sess.poll()
                    if not sess.connected:
                        return "MENU", sector_idx
                    rin = sess.latest_input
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
                                update_ai_ship(en, p1, asteroids, powerups, bullets, missiles, arena_mode, eff_ai_diff, fx, sfx)

                all_ships = [p1] + [e for e in enemies if e and e.health > 0]
                for i in range(len(all_ships)):
                    for j in range(i + 1, len(all_ships)):
                        handle_ship_pair_collision(all_ships[i], all_ships[j], fx, sfx)

                if settings.get("arena_events", True) and mode != "LAN":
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
                                if shp is p1:
                                    unlock_achievement(db, "reflect_master", fx.add_achievement_toast)
                            else:
                                src = p1 if b["side"] == "left" else p2
                                shp.take_damage(b["damage"], fx, sfx, source_ship=src, grant_invuln=False, is_crit=b.get("crit", False))
                                fx.add_particles(b["x"], b["y"], b["color"], 6, (1, 4), 12)
                                sfx.play("hit", min_gap=0.05)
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
                                db["asteroids_destroyed"] = db.get("asteroids_destroyed", 0) + 1
                                advance_daily_mission(db, "asteroids", 1)
                                shards_run += SHARD_REWARDS["asteroid"]
                                fx.add_particles(ast.x, ast.y, GRAY, 14, (1.5, 5))
                                sfx.play("explosion")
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
                            if m.side == "left":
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
                            apply_powerup_pickup(shp, pu, enemies, asteroids, bullets, arena_mode, fx, sfx, db, _on_enemy_kill)
                            powerups.remove(pu)
                            break

                if mode == "LAN" and lan_info and lan_info[1] == "host":
                    lan_info[0].send_state({
                        "p1": {"x": p1.x, "y": p1.y, "a": p1.angle, "hp": p1.health, "sh": p1.shield, "od": p1.overdrive_timer, "rf": p1.reflect_timer},
                        "p2": {"x": p2.x, "y": p2.y, "a": p2.angle, "hp": p2.health, "sh": p2.shield, "od": p2.overdrive_timer, "rf": p2.reflect_timer} if p2 else None,
                        "b": bullets[:40],
                        "ast": [{"x": round(a.x, 1), "y": round(a.y, 1), "r": int(a.radius)} for a in asteroids[:8]],
                        "msl": [{"x": round(m.x, 1), "y": round(m.y, 1)} for m in missiles[:10]],
                        "pu": [{"x": round(p.x, 1), "y": round(p.y, 1)} for p in powerups[:5]],
                    })
                fx.update()

            if me_ship.health <= 0:
                if mode in ("WAVE", "CAMPAIGN") and not revive_used:
                    revive_used = True
                    touch_ctrl.reset()
                    if second_wind_revive_modal(screen, canvas, viewport, clock, assets, sfx, db):
                        me_ship.health, me_ship.shield, me_ship.invuln_timer = me_ship.max_hp * 0.75, me_ship.max_shield, 150
                        fx.add_shockwave(me_ship.x, me_ship.y, GOLD, 220)
                        touch_ctrl.reset()
                        continue

                db["matches"] = db.get("matches", 0) + 1
                db["p1_streak"] = 0
                if mode == "ARCADE":
                    db["ai_wins"] = db.get("ai_wins", 0) + 1
                elif mode in ("LOCAL2P", "LAN"):
                    db["p2_wins"] = db.get("p2_wins", 0) + 1
                db["total_damage"] = db.get("total_damage", 0) + me_ship.damage_dealt
                earned = (SHARD_REWARDS["match_loss"] + shards_run) * (2 if db.get("vip_pass", False) else 1)
                db["shards"] = db.get("shards", 0) + earned
                lvl_ups = add_pilot_xp(db, 90 + wave_num * 25)
                save_db(db)
                rew_lines = [f"STAR SHARDS EARNED: +{earned}", f"DAMAGE DEALT: {me_ship.damage_dealt}"] + [f"LEVEL UP -> LV.{lv}! (+{bs} SH, +{bg} CORES)" for lv, bs, bg in lvl_ups]
                sfx.play("explosion")
                return round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, "DEFEAT", "SQUADRON HULL BREACHED", RED, rew_lines, is_campaign=(mode == "CAMPAIGN"), campaign_won=False, allow_ad_double=True, shards_earned=earned), sector_idx

            if all(e.health <= 0 for e in enemies):
                if mode == "WAVE":
                    shards_run += SHARD_REWARDS["wave_clear"]
                    db["best_wave"] = max(db.get("best_wave", 0), wave_num)
                    wave_num += 1
                    touch_ctrl.reset()
                    perk_draft_overlay(screen, canvas, viewport, clock, fonts, sfx, [me_ship])
                    touch_ctrl.reset()
                    enemies = spawn_wave_enemies(ships_assets, wave_num)
                    opp_ship = enemies[0]
                    sfx.play_bgm("boss" if any(isinstance(e, BossShip) for e in enemies) else "battle")
                    continue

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

                earned = (SHARD_REWARDS["match_win"] + shards_run + sec_bonus_sh) * (2 if db.get("vip_pass", False) else 1)
                db["shards"] = db.get("shards", 0) + earned
                lvl_ups = add_pilot_xp(db, 180 + stars_earned * 40)
                save_db(db)
                rew_lines = [f"VICTORY REWARD: +{earned} STAR SHARDS", f"PILOT RATING: {'*' * stars_earned}   |   DMG: {me_ship.damage_dealt}"] + [f"LEVEL UP -> LV.{lv}! (+{bs} SH, +{bg} CORES)" for lv, bs, bg in lvl_ups]
                sfx.play("win")
                return round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, "SECTOR CLEARED!" if mode == "CAMPAIGN" else "VICTORY!", sec_title if mode == "CAMPAIGN" else "ENEMY SQUADRON ELIMINATED", GREEN, rew_lines, is_campaign=(mode == "CAMPAIGN"), campaign_won=True, allow_ad_double=True, shards_earned=earned, toast_msg=toast_str), (sector_idx + 1) % len(CAMPAIGN_SECTORS)

        full_arena_cam = (settings.get("camera_mode", "FOLLOW") == "ARENA")
        world_target = arena_surf if full_arena_cam else canvas
        cam_x, cam_y = 0.0, 0.0
        if not full_arena_cam:
            cam_x = max(0.0, min(float(ARENA_W - WIDTH), me_ship.x - WIDTH * 0.5))
            cam_y = max(0.0, min(float(ARENA_H - HEIGHT), me_ship.y - HEIGHT * 0.5))
        if fx.shake > 0:
            cam_x = max(0.0, min(float(ARENA_W - WIDTH), cam_x + random.uniform(-fx.shake, fx.shake)))
            cam_y = max(0.0, min(float(ARENA_H - HEIGHT), cam_y + random.uniform(-fx.shake, fx.shake)))

        bg_name, bg_surf = bgs[bg_idx % len(bgs)]
        if full_arena_cam:
            world_target.fill((6, 10, 22))
        world_target.blit(bg_surf, (-int(cam_x * 0.25), -int(cam_y * 0.25)))
        stars.update_and_draw(world_target, me_ship.vx * 0.15, me_ship.vy * 0.15)
        hazards.draw(world_target, cam_x, cam_y)

        if is_lan_client and lan_ast_snap:
            for a in lan_ast_snap:
                pygame.draw.circle(world_target, (110, 102, 96), (int(a["x"] - cam_x), int(a["y"] - cam_y)), int(a["r"]))
        else:
            for ast in asteroids:
                ast.draw(world_target, arena_mode, cam_x, cam_y)
        if is_lan_client:
            for p in lan_pu_snap:
                pygame.draw.circle(world_target, GOLD, (int(p["x"] - cam_x), int(p["y"] - cam_y)), 14, 2)
        else:
            for pu in powerups:
                pu.draw(world_target, cam_x, cam_y)
        for b in bullets:
            pygame.draw.circle(world_target, b["color"], (int(b["x"] - cam_x), int(b["y"] - cam_y)), int(b["radius"]))
        if is_lan_client:
            for m in lan_msl_snap:
                pygame.draw.circle(world_target, ORANGE, (int(m["x"] - cam_x), int(m["y"] - cam_y)), 6)
        else:
            for m in missiles:
                m.draw(world_target, cam_x, cam_y)
        for en in enemies:
            if en.health > 0:
                en.draw(world_target, arena_mode, cam_x, cam_y)
        if me_ship.health > 0:
            me_ship.draw(world_target, arena_mode, cam_x, cam_y)
        fx.draw(world_target, cam_x, cam_y)

        if full_arena_cam:
            pygame.transform.smoothscale(arena_surf, (WIDTH, HEIGHT), canvas)
        fx.draw_low_hp_edge(canvas, me_ship.health / max(1.0, me_ship.max_hp))
        draw_match_hud(canvas, fonts, me_ship, opp_ship, mode, wave_num, score, combo, sec_title, bg_name)
        touch_ctrl.draw(canvas, fonts, me_ship, edit_mode=False)
        fx.draw_toast(canvas)
        viewport.present(screen, canvas)


def main():
    pygame.init()
    init_android_platform()
    settings = load_settings()
    db = load_db()

    info = pygame.display.Info()
    screen = pygame.display.set_mode((info.current_w or WIDTH, info.current_h or HEIGHT), pygame.RESIZABLE)
    pygame.display.set_caption(APP_TITLE)
    canvas = pygame.Surface((WIDTH, HEIGHT)).convert()
    viewport = Viewport(WIDTH, HEIGHT)
    clock = pygame.time.Clock()

    assets = load_all_assets()
    if assets.get("icon"):
        pygame.display.set_icon(assets["icon"])
    sfx = SoundBank(settings.get("sfx_volume", 0.75), settings.get("bgm_volume", 0.45), settings.get("muted", False))
    touch_ctrl = TouchControls(viewport, settings)
    ad_mgr = get_ad_manager()
    ad_mgr.init(settings)

    ai_diffs = ["EASY", "NORMAL", "HARD", "INSANE"]
    arenas = ["walls", "warp"]
    menu_diff, menu_arena, bg_idx = 1, 0, 0

    while True:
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

        if mode == "QUIT":
            break
        elif mode == "SETTINGS":
            settings_and_hud_screen(screen, canvas, viewport, clock, assets, settings, sfx, touch_ctrl)
        elif mode == "MISSIONS":
            missions_modal(screen, canvas, viewport, clock, assets, db, sfx)
        elif mode == "RECORDS":
            records_and_manual_screen(screen, canvas, viewport, clock, assets, db, sfx)
        elif mode == "CAMPAIGN":
            sec = campaign_select_screen(screen, canvas, viewport, clock, assets, db, sfx)
            if sec is None:
                continue
            sel = hangar_select(screen, canvas, viewport, clock, assets, db, sfx, False, "CAMPAIGN", arena_mode, bg_idx)
            if not sel:
                continue
            p1_s, p2_s, ar, bg_idx = sel
            while True:
                act, sec = run_match(screen, canvas, viewport, clock, assets, db, sfx, settings, touch_ctrl, "CAMPAIGN", p1_s, p2_s, "HARD", ar, bg_idx, sector_idx=sec)
                if act in ("AGAIN", "RESTART", "NEXT_SECTOR"):
                    continue
                ad_mgr.maybe_show_interstitial(screen, canvas, viewport, clock, assets["fonts"], sfx, db)
                sfx.play_bgm("menu")
                break
        elif mode == "LAN":
            sel = hangar_select(screen, canvas, viewport, clock, assets, db, sfx, False, "2P LAN", arena_mode, bg_idx)
            if not sel:
                continue
            p1_s, _, ar, bg_idx = sel
            lan_res = lan_lobby_screen(screen, canvas, viewport, clock, assets, db, sfx, p1_s, ar)
            if not lan_res:
                continue
            sess, role, peer_s, eff_ar, pmeta = lan_res
            run_match(screen, canvas, viewport, clock, assets, db, sfx, settings, touch_ctrl, "LAN", p1_s, peer_s, "NORMAL", eff_ar, bg_idx, lan_info=(sess, role, peer_s, eff_ar, pmeta))
            sess.close()
            sfx.play_bgm("menu")
        else:
            sel = hangar_select(screen, canvas, viewport, clock, assets, db, sfx, (mode == "LOCAL2P"), mode, arena_mode, bg_idx)
            if not sel:
                continue
            p1_s, p2_s, ar, bg_idx = sel
            while True:
                act, _ = run_match(screen, canvas, viewport, clock, assets, db, sfx, settings, touch_ctrl, mode, p1_s, p2_s, ai_diff or "NORMAL", ar, bg_idx)
                if act in ("AGAIN", "RESTART"):
                    continue
                ad_mgr.maybe_show_interstitial(screen, canvas, viewport, clock, assets["fonts"], sfx, db)
                sfx.play_bgm("menu")
                break

    pygame.quit()


if __name__ == "__main__":
    main()
