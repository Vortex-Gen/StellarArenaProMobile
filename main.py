import sys
import math
import random
import pygame

from config import (
    WIDTH, HEIGHT, ARENA_W, ARENA_H, FPS, APP_TITLE, SHARD_REWARDS,
    WHITE, CYAN, MAGENTA, GREEN, YELLOW, GRAY, ORANGE, RED,
)
from paths import is_android
from platform_android import init_android, vibrate
from storage import load_db, save_db, load_settings, save_settings, unlock_achievement
from progression import (
    get_ship_upgrades, ensure_daily_missions, advance_daily_mission,
)
from audio import SoundBank
from assets_loader import load_all_assets
from fx import ParallaxStarfield, FXManager, wrapped_delta
from camera import Camera2D
from touch_controls import TouchController
from entities import (
    PowerUp, AnimatedAsteroid, resolve_asteroid_collisions,
    ArenaHazards, Spaceship, BossShip,
)
from ai import AIController
import net_lan
from ui import (
    draw_bullet, draw_hud, iter_ui_taps, main_menu, hangar_select,
    manual_and_controls_screen, stats_and_achievements_screen,
    settings_and_hud_screen, daily_missions_screen, campaign_screen,
    lan_lobby_screen, pause_overlay, round_or_match_overlay,
)

pygame.mixer.pre_init(44100, -16, 1, 1024)
pygame.init()


class ViewportScaler:
    """Har mobile screen ratio par crisp scale + exact touch mapping."""
    def __init__(self, screen_w, screen_h):
        self.sw, self.sh = max(1, screen_w), max(1, screen_h)
        scale = min(self.sw / WIDTH, self.sh / HEIGHT)
        self.dw = int(WIDTH * scale)
        self.dh = int(HEIGHT * scale)
        self.ox = (self.sw - self.dw) // 2
        self.oy = (self.sh - self.dh) // 2
        self.scale = scale

    def screen_to_logical(self, sx, sy):
        lx = (sx - self.ox) / max(0.001, self.scale)
        ly = (sy - self.oy) / max(0.001, self.scale)
        return max(0.0, min(float(WIDTH), lx)), max(0.0, min(float(HEIGHT), ly))

    def norm_to_logical(self, nx, ny):
        return self.screen_to_logical(nx * self.sw, ny * self.sh)

    def present(self, physical_screen, logical_canvas):
        physical_screen.fill((4, 6, 14))
        if (self.dw, self.dh) == (WIDTH, HEIGHT):
            physical_screen.blit(logical_canvas, (self.ox, self.oy))
        else:
            scaled = pygame.transform.smoothscale(logical_canvas, (self.dw, self.dh))
            physical_screen.blit(scaled, (self.ox, self.oy))
        pygame.display.flip()


def apply_display(fullscreen):
    if is_android():
        info = pygame.display.Info()
        scr = pygame.display.set_mode((info.current_w or WIDTH, info.current_h or HEIGHT), pygame.FULLSCREEN)
    else:
        flags = pygame.FULLSCREEN if fullscreen else 0
        scr = pygame.display.set_mode((WIDTH, HEIGHT), flags)
    sw, sh = scr.get_size()
    return scr, ViewportScaler(sw, sh)


def handle_ship_pair_collision(a, b, arena_mode, fx, sfx, settings):
    dx, dy = wrapped_delta(a.x, a.y, b.x, b.y, arena_mode)
    dist = math.hypot(dx, dy)
    min_d = a.radius + b.radius
    if 0 < dist < min_d:
        nx, ny = dx / dist, dy / dist
        ov = (min_d - dist) * 0.52
        a.x -= nx * ov
        a.y -= ny * ov
        b.x += nx * ov
        b.y += ny * ov
        rel_spd = math.hypot(b.vx - a.vx, b.vy - a.vy)
        imp = max(4.5, rel_spd * 0.75)
        a.vx -= nx * imp
        a.vy -= ny * imp
        b.vx += nx * imp
        b.vy += ny * imp
        ram = min(14.0, max(4.0, rel_spd * 0.9))
        a.take_damage(ram, fx, sfx, source_ship=b)
        b.take_damage(ram, fx, sfx, source_ship=a)
        fx.add_particles((a.x + b.x) / 2, (a.y + b.y) / 2, YELLOW, 14, (2, 6))
        fx.trigger_shake(5, 2)
        sfx.play("hit")
        vibrate(25, settings["haptics"])


def apply_powerup(pu, ship, enemies, bullets, fx, sfx, settings):
    if pu.kind == "shield":
        ship.shield = min(ship.max_shield, ship.shield + 35)
        fx.add_text(ship.x, ship.y - 22, "+SHIELD", CYAN)
    elif pu.kind == "repair":
        ship.health = min(ship.max_hp, ship.health + 28)
        fx.add_text(ship.x, ship.y - 22, "+REPAIR", GREEN)
    elif pu.kind == "overdrive":
        ship.overdrive_timer = 320
        fx.add_text(ship.x, ship.y - 22, "OVERDRIVE!", YELLOW)
    elif pu.kind == "missile":
        ship.missiles = min(ship.max_missiles, ship.missiles + 2)
        fx.add_text(ship.x, ship.y - 22, "+2 MISSILES", ORANGE)
    elif pu.kind == "drone":
        ship.grant_drone()
        fx.add_text(ship.x, ship.y - 22, "DRONE ONLINE!", YELLOW)
    elif pu.kind == "chrono":
        for e in enemies:
            e.chrono_timer = 300
        fx.add_text(ship.x, ship.y - 22, "CHRONO SLOW!", CYAN)
    elif pu.kind == "magnet":
        ship.magnet_timer = 420
        fx.add_text(ship.x, ship.y - 22, "MAGNET ON!", MAGENTA)
    elif pu.kind == "nuke":
        for b in bullets[:]:
            if b["side"] != ship.side:
                bullets.remove(b)
        for e in enemies:
            if e.health > 0:
                e.take_damage(28, fx, sfx, source_ship=ship, grant_invuln=False)
        fx.add_shockwave(ship.x, ship.y, RED, 280)
        fx.trigger_shake(12, 4)
        sfx.play("nuke")
        vibrate(75, settings["haptics"])
        return
    fx.add_particles(pu.x, pu.y, pu.color, 14, (1.5, 4.5))
    sfx.play("powerup")
    vibrate(15, settings["haptics"])


def run_versus_match(screen, canvas, viewport, clock, assets, stars, fx, sfx, db, settings, touch_ui, cfg):
    fonts = assets["fonts"]
    _, bg_surf = assets["bgs"][cfg["bg_idx"]]
    is_ai = cfg["mode"].startswith("1P")
    is_tabletop = cfg["mode"] == "2P_TABLETOP"
    ai_bot = AIController("PRO" if cfg["mode"] == "1P_PRO" else "NORMAL") if is_ai else None
    rounds_to_win = cfg["rounds_to_win"]
    arena_mode = cfg["arena_mode"]

    p1_rounds, p2_rounds, round_num = 0, 0, 1
    total_p1_dmg, total_p2_dmg = 0, 0
    hazards = ArenaHazards()
    cam = Camera2D(ARENA_W, ARENA_H, WIDTH, HEIGHT)
    pause_rect = pygame.Rect(0, 0, 1, 1)
    auto_rect = pygame.Rect(0, 0, 1, 1)
    bg_ox, bg_oy = -int(WIDTH * 0.025), -int(HEIGHT * 0.025)
    frame_idx = 0

    while p1_rounds < rounds_to_win and p2_rounds < rounds_to_win:
        fx.clear()
        hazards.reset()
        touch_ui.reset_active()
        p1_upg = get_ship_upgrades(db, cfg["p1"])
        p1 = Spaceship(assets["ships"], 220, ARENA_H // 2, cfg["p1"], "left", upgrades=p1_upg)
        p2 = Spaceship(assets["ships"], ARENA_W - 220, ARENA_H // 2, cfg["p2"], "right")
        asteroids = [AnimatedAsteroid(assets["ast_large"], assets["ast_small"], size_tier="large") for _ in range(4)]
        powerups, bullets, missiles = [], [], []
        pu_timer = 320
        countdown = 95
        round_active = True
        end_delay = 0
        round_winner = None

        while True:
            frame_idx += 1
            events = pygame.event.get()
            for event in events:
                if event.type == pygame.QUIT:
                    return "quit"
                if event.type in (pygame.APP_WILLENTERBACKGROUND, pygame.APP_DIDENTERBACKGROUND):
                    sfx.pause_all()
                    save_db(db)
                    act = pause_overlay(screen, canvas, viewport, clock, fonts, sfx, settings)
                    touch_ui.reset_active()
                    sfx.resume_all()
                    if act in ("restart", "menu", "quit"):
                        return act
                if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_AC_BACK) and countdown <= 0:
                    act = pause_overlay(screen, canvas, viewport, clock, fonts, sfx, settings)
                    touch_ui.reset_active()
                    if act in ("restart", "menu", "quit"):
                        return act
                touch_ui.handle_event(event, viewport, countdown <= 0 and round_active, tabletop=is_tabletop)

            for kind, tx, ty in iter_ui_taps(events, viewport):
                if kind == "up":
                    if pause_rect.collidepoint(tx, ty) and countdown <= 0:
                        act = pause_overlay(screen, canvas, viewport, clock, fonts, sfx, settings)
                        touch_ui.reset_active()
                        if act in ("restart", "menu", "quit"):
                            return act
                    elif auto_rect.collidepoint(tx, ty):
                        settings["auto_fire"] = not settings["auto_fire"]
                        save_settings(settings)
                        sfx.play("click")

            if countdown > 0:
                countdown -= 1
            elif fx.hitstop > 0:
                fx.hitstop -= 1
                fx.update()
            else:
                if round_active:
                    c1 = touch_ui.sample_controls(p1, [p2], asteroids, arena_mode, settings)
                    if c1["target_angle"] is not None:
                        p1.steer_toward(c1["target_angle"], c1["thrust"], c1["brake"], arena_mode, fx)
                    else:
                        p1.move(c1["thrust"], c1["brake"], c1["turn"], arena_mode, fx)
                    if c1["fire"]:
                        p1.shoot(bullets, fx, sfx)
                    if c1["ability"]:
                        p1.activate_ability(bullets, [p2], fx, sfx, arena_mode)
                        vibrate(25, settings["haptics"])
                    if c1["missile"]:
                        p1.shoot_missile(missiles, [p2], fx, sfx, arena_mode)

                    if is_ai:
                        t, brk, trn, sht, abl, msl = ai_bot.decide(p2, [p1], asteroids, powerups, bullets, arena_mode, hazards)
                        slow = 0.5 if p2.chrono_timer > 0 else 1.0
                        p2.move(t * slow, brk, trn * slow, arena_mode, fx)
                        if sht:
                            p2.shoot(bullets, fx, sfx)
                        if abl:
                            p2.activate_ability(bullets, [p1], fx, sfx, arena_mode)
                        if msl:
                            p2.shoot_missile(missiles, [p1], fx, sfx, arena_mode)
                    else:
                        c2 = touch_ui.sample_p2_tabletop(p2, arena_mode)
                        if c2["target_angle"] is not None:
                            p2.steer_toward(c2["target_angle"], c2["thrust"], c2["brake"], arena_mode, fx)
                        else:
                            p2.move(c2["thrust"], c2["brake"], c2["turn"], arena_mode, fx)
                        if c2["fire"]:
                            p2.shoot(bullets, fx, sfx)
                        if c2["ability"]:
                            p2.activate_ability(bullets, [p1], fx, sfx, arena_mode)
                        if c2["missile"]:
                            p2.shoot_missile(missiles, [p1], fx, sfx, arena_mode)

                    if p1.drone:
                        p1.drone.update([p2], bullets, arena_mode, sfx)
                    if p2.drone:
                        p2.drone.update([p1], bullets, arena_mode, sfx)

                    handle_ship_pair_collision(p1, p2, arena_mode, fx, sfx, settings)
                    if settings["arena_events"]:
                        hazards.update([p1, p2], bullets, missiles, arena_mode, fx, sfx)

                    pu_timer -= 1
                    if pu_timer <= 0 and len(powerups) < 3:
                        powerups.append(PowerUp(fonts))
                        pu_timer = random.randint(320, 480)

                    for pu in powerups[:]:
                        if not pu.update():
                            powerups.remove(pu)
                            continue
                        for ship in (p1, p2):
                            if ship.magnet_timer > 0:
                                dx, dy = wrapped_delta(pu.x, pu.y, ship.x, ship.y, arena_mode)
                                d = math.hypot(dx, dy)
                                if 10 < d < 320:
                                    pu.x += (dx / d) * 4.5
                                    pu.y += (dy / d) * 4.5
                            if ship.hits_point(pu.x, pu.y, pu.radius, arena_mode):
                                enemies_for_s = [p2] if ship is p1 else [p1]
                                apply_powerup(pu, ship, enemies_for_s, bullets, fx, sfx, settings)
                                powerups.remove(pu)
                                break

                    for ast in asteroids:
                        ast.update(arena_mode)
                        for ship in (p1, p2):
                            if ast.hits_point(ship.x, ship.y, ship.radius - 4, arena_mode):
                                ship.take_damage(11 if ast.size_tier == "large" else 6, fx, sfx)
                                if ship is p1:
                                    vibrate(25, settings["haptics"])
                                dx, dy = wrapped_delta(ast.x, ast.y, ship.x, ship.y, arena_mode)
                                d = math.hypot(dx, dy) or 1.0
                                ship.vx += (dx / d) * 6.5
                                ship.vy += (dy / d) * 6.5
                                fx.add_particles(ship.x, ship.y, ORANGE, 10, (2, 5))
                                fx.trigger_shake(4)
                                sfx.play("hit")
                    resolve_asteroid_collisions(asteroids, arena_mode)

                    for m in missiles[:]:
                        if not m.update(arena_mode, fx):
                            missiles.remove(m)
                            continue
                        target = p2 if m.side == "left" else p1
                        shooter = p1 if m.side == "left" else p2
                        if target.hits_point(m.x, m.y, m.radius, arena_mode):
                            target.take_damage(m.damage, fx, sfx, source_ship=shooter)
                            fx.add_shockwave(m.x, m.y, ORANGE, 80)
                            fx.add_particles(m.x, m.y, ORANGE, 20, (2, 6))
                            fx.trigger_shake(7, 2)
                            sfx.play("explosion")
                            vibrate(45, settings["haptics"])
                            if shooter is p1:
                                unlock_achievement(db, "missile_ace", lambda a: (fx.add_achievement_toast(a), sfx.play("achievement")))
                            missiles.remove(m)
                            continue
                        for ast in asteroids[:]:
                            if ast.hits_point(m.x, m.y, m.radius, arena_mode):
                                ast.hp -= m.damage
                                ast.hit_flash = 4
                                fx.add_shockwave(m.x, m.y, ORANGE, 60)
                                sfx.play("explosion")
                                missiles.remove(m)
                                break

                    for b in bullets[:]:
                        b["x"] += b["vx"]
                        b["y"] += b["vy"]
                        b["life"] -= 1
                        if arena_mode == "warp":
                            b["x"] %= ARENA_W
                            b["y"] %= ARENA_H
                        elif b["x"] < -24 or b["x"] > ARENA_W + 24 or b["y"] < -24 or b["y"] > ARENA_H + 24:
                            bullets.remove(b)
                            continue
                        hit = False
                        target = p2 if b["side"] == "left" else p1
                        shooter = p1 if b["side"] == "left" else p2

                        if target.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                            if target.reflect_timer > 0:
                                b["side"] = target.side
                                b["vx"], b["vy"] = -b["vx"], -b["vy"]
                                b["color"] = GREEN
                                b["life"] = 45
                                sfx.play("shield")
                                if target is p1:
                                    unlock_achievement(db, "reflect_master", lambda a: (fx.add_achievement_toast(a), sfx.play("achievement")))
                                continue
                            target.take_damage(b["damage"], fx, sfx, source_ship=shooter, grant_invuln=False)
                            if target is p1:
                                vibrate(15, settings["haptics"])
                            fx.add_particles(b["x"], b["y"], b["color"], 8, (1.5, 4.5))
                            sfx.play("hit")
                            hit = True

                        if not hit:
                            for ast in asteroids[:]:
                                if ast.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                                    ast.hp -= b["damage"]
                                    ast.hit_flash = 4
                                    hit = True
                                    if ast.hp <= 0:
                                        db["asteroids_destroyed"] += 1
                                        db["shards"] = db.get("shards", 0) + SHARD_REWARDS["asteroid"]
                                        advance_daily_mission(db, "asteroids", 1)
                                        if db["asteroids_destroyed"] >= 10:
                                            unlock_achievement(db, "asteroid_miner", lambda a: (fx.add_achievement_toast(a), sfx.play("achievement")))
                                        fx.add_particles(ast.x, ast.y, ORANGE, 18, (2.0, 6.2), life=26)
                                        fx.add_shockwave(ast.x, ast.y, ORANGE, 70 if ast.size_tier == "large" else 40)
                                        sfx.play("explosion")
                                        if random.random() < (0.55 if ast.size_tier == "large" else 0.25):
                                            powerups.append(PowerUp(fonts, ast.x, ast.y))
                                        asteroids.remove(ast)
                                        if ast.size_tier == "large":
                                            for sgn in (-1, 1):
                                                asteroids.append(AnimatedAsteroid(assets["ast_large"], assets["ast_small"], ast.x + sgn * 14, ast.y - sgn * 10, "small", ast.vx + sgn * 1.5, ast.vy - sgn * 1.5))
                                        elif len([a for a in asteroids if a.size_tier == "large"]) < 3:
                                            asteroids.append(AnimatedAsteroid(assets["ast_large"], assets["ast_small"], size_tier="large"))
                                    break
                        if hit or b["life"] <= 0:
                            bullets.remove(b)

                    if p1.health <= 0 or p2.health <= 0:
                        round_active = False
                        end_delay = 95
                        total_p1_dmg += p1.damage_dealt
                        total_p2_dmg += p2.damage_dealt
                        sfx.play("explosion")
                        fx.trigger_shake(14, 5)
                        vibrate(80, settings["haptics"])
                        if p1.health <= 0 and p2.health <= 0:
                            round_winner = "draw"
                        elif p2.health <= 0:
                            round_winner = "p1"
                            p1_rounds += 1
                            if p1.health >= p1.max_hp:
                                unlock_achievement(db, "untouchable", lambda a: (fx.add_achievement_toast(a), sfx.play("achievement")))
                            fx.add_shockwave(p2.x, p2.y, CYAN, 190)
                        else:
                            round_winner = "p2"
                            p2_rounds += 1
                            fx.add_shockwave(p1.x, p1.y, MAGENTA, 190)
                else:
                    end_delay -= 1
                    if end_delay <= 0:
                        round_num += 1
                        break
                fx.update()

            skip_render = (settings["gfx_quality"] == "BATTERY" and countdown <= 0 and round_active and (frame_idx % 2 == 1))
            if not skip_render:
                cam_mode = "FIT" if is_tabletop else settings["camera_mode"]
                ox = int(random.uniform(-fx.shake, fx.shake)) if fx.shake > 0 else 0
                oy = int(random.uniform(-fx.shake, fx.shake)) if fx.shake > 0 else 0
                cam.update(p1.x, p1.y, cam_mode, ox, oy)

                canvas.blit(bg_surf, (bg_ox + ox, bg_oy + oy))
                stars.update_and_draw(canvas, (p1.vx + p2.vx) * 0.25, (p1.vy + p2.vy) * 0.25)

                if arena_mode == "cage":
                    pygame.draw.rect(canvas, (0, 175, 230), (-cam.x, -cam.y, ARENA_W, ARENA_H), width=3)

                hazards.draw(canvas, cam.x, cam.y)
                for pu in powerups:
                    pu.draw(canvas, cam.x, cam.y)
                for ast in asteroids:
                    ast.draw(canvas, arena_mode, cam.x, cam.y)
                for b in bullets:
                    draw_bullet(canvas, b, cam.x, cam.y)
                for m in missiles:
                    m.draw(canvas, cam.x, cam.y)
                if p1.health > 0:
                    p1.draw(canvas, arena_mode, cam.x, cam.y)
                if p2.health > 0:
                    p2.draw(canvas, arena_mode, cam.x, cam.y)

                fx.draw(canvas, cam.x, cam.y)
                if cam_mode == "FOLLOW":
                    cam.draw_radar_arrows(canvas, fonts, [p2], MAGENTA)
                    cam.draw_radar_arrows(canvas, fonts, powerups, YELLOW)

                if p1.health > 0 and p1.health / p1.max_hp < 0.25:
                    fx.draw_low_hp_edge(canvas, p1.health / p1.max_hp)

                pause_rect, auto_rect = draw_hud(
                    canvas, fonts, p1, p2, p1_rounds, p2_rounds, rounds_to_win,
                    "AI" if is_ai else "P2", arena_mode, sfx.muted,
                    shards=db.get("shards", 0), auto_fire=settings["auto_fire"],
                )
                touch_ui.draw(canvas, p1, settings, p2_ship=(p2 if is_tabletop else None))
                fx.draw_toast(canvas)

                if settings["show_fps"]:
                    canvas.blit(fonts["tiny"].render(f"FPS: {int(clock.get_fps())}", True, GREEN), (48, HEIGHT - 24))

                if countdown > 0:
                    sec = countdown // 32 + 1
                    txt = f"ROUND {round_num} // {sec}" if countdown > 16 else "ENGAGE!"
                    cs = fonts["title"].render(txt, True, YELLOW if countdown > 16 else GREEN)
                    canvas.blit(cs, (WIDTH // 2 - cs.get_width() // 2, HEIGHT // 2 - 40))

                if not round_active:
                    rs = "ROUND DRAW!" if round_winner == "draw" else (f"ROUND {round_num}: P1 WINS!" if round_winner == "p1" else f"ROUND {round_num}: {'AI' if is_ai else 'P2'} WINS!")
                    rc = YELLOW if round_winner == "draw" else (CYAN if round_winner == "p1" else MAGENTA)
                    r_surf = fonts["h1"].render(rs, True, rc)
                    canvas.blit(r_surf, (WIDTH // 2 - r_surf.get_width() // 2, HEIGHT // 2 - 30))

                viewport.present(screen, canvas)
            clock.tick(FPS)

    db["matches"] += 1
    db["total_damage"] += total_p1_dmg + total_p2_dmg
    earned = SHARD_REWARDS["match_win"] if p1_rounds > p2_rounds else SHARD_REWARDS["match_loss"]
    db["shards"] = db.get("shards", 0) + earned

    if p1_rounds > p2_rounds:
        db["p1_wins"] += 1
        db["p1_streak"] += 1
        db["best_streak"] = max(db["best_streak"], db["p1_streak"])
        sw = db.setdefault("ship_wins", {})
        sw[p1.name] = sw.get(p1.name, 0) + 1
        advance_daily_mission(db, "wins", 1)
        unlock_achievement(db, "first_blood")
        if db["p1_streak"] >= 3:
            unlock_achievement(db, "streak_3")
        w_lbl = f"VICTORY: P1 ({p1.name.upper()})"
    else:
        db["p1_streak"] = 0
        if is_ai:
            db["ai_wins"] += 1
            w_lbl = f"DEFEAT: AI ({p2.name.upper()}) WINS"
        else:
            db["p2_wins"] += 1
            w_lbl = f"VICTORY: P2 ({p2.name.upper()}) WINS"

    save_db(db)
    sfx.play("win")
    lines = [
        f"SHARDS EARNED: +{earned}  (TOTAL: {db['shards']})",
        f"P1 DAMAGE DEALT: {total_p1_dmg}   |   {'AI' if is_ai else 'P2'} DAMAGE: {total_p2_dmg}",
        f"STREAK: {db['p1_streak']} (BEST {db['best_streak']})  |  ACHIEVEMENTS: {len(db['achievements'])}",
    ]
    return round_or_match_overlay(
        screen, canvas, viewport, clock, fonts,
        w_lbl, f"FINAL SCORE  {p1_rounds} - {p2_rounds}", lines, is_match_end=True,
    )


def run_wave_survival(screen, canvas, viewport, clock, assets, stars, fx, sfx, db, settings, touch_ui, cfg, campaign_sector=None):
    fonts = assets["fonts"]
    _, bg_surf = assets["bgs"][cfg["bg_idx"]]
    coop = (cfg["mode"] == "WAVE_2P") and (campaign_sector is None)
    arena_mode = campaign_sector.get("arena_mode", cfg["arena_mode"]) if campaign_sector else cfg["arena_mode"]

    fx.clear()
    touch_ui.reset_active()
    p1 = Spaceship(assets["ships"], ARENA_W // 2, ARENA_H - 150, cfg["p1"], "left", upgrades=get_ship_upgrades(db, cfg["p1"]))
    p2 = Spaceship(assets["ships"], ARENA_W // 2 + 120, ARENA_H - 150, cfg["p2"], "left") if coop else None
    if p2:
        p2.team_color = GREEN

    players = [p1, p2] if p2 else [p1]
    asteroids = [AnimatedAsteroid(assets["ast_large"], assets["ast_small"], size_tier="large") for _ in range(3)]
    powerups, bullets, missiles, enemies = [], [], [], []
    ship_keys = list(assets["ships"].keys())

    wave = 1
    wave_banner = 95
    boss = None
    score = 0
    combo = 1
    combo_timer = 0
    earned_shards = 0
    pu_timer = 300
    frame_idx = 0
    cam = Camera2D(ARENA_W, ARENA_H, WIDTH, HEIGHT)
    pause_rect = pygame.Rect(0, 0, 1, 1)
    auto_rect = pygame.Rect(0, 0, 1, 1)
    bg_ox, bg_oy = -int(WIDTH * 0.025), -int(HEIGHT * 0.025)

    def on_enemy_killed(e_obj):
        nonlocal score, combo, combo_timer, boss, earned_shards
        combo = min(5, combo + 1)
        combo_timer = 240
        db["best_combo"] = max(db.get("best_combo", 1), combo)
        is_b = isinstance(e_obj, BossShip)
        score += (500 if is_b else 100) * combo
        earned_shards += SHARD_REWARDS["boss_kill"] if is_b else 15
        advance_daily_mission(db, "kills", 1)
        fx.add_shockwave(e_obj.x, e_obj.y, CYAN, 150 if is_b else 90)
        fx.add_particles(e_obj.x, e_obj.y, ORANGE, 28, (2, 7.5))
        sfx.play("explosion")
        vibrate(60 if is_b else 25, settings["haptics"])
        powerups.append(PowerUp(fonts, e_obj.x, e_obj.y))
        if is_b:
            advance_daily_mission(db, "boss", 1)
            unlock_achievement(db, "wave_5", lambda a: (fx.add_achievement_toast(a), sfx.play("achievement")))
            boss = None

    def flush_dead_enemies():
        for dead in [e for e in enemies if e.health <= 0]:
            on_enemy_killed(dead)
            enemies.remove(dead)

    def spawn_wave(w_num):
        nonlocal boss
        enemies.clear()
        boss = None
        is_boss_wave = (campaign_sector and campaign_sector.get("boss", False)) or (not campaign_sector and w_num % 5 == 0)
        if is_boss_wave:
            boss = BossShip(assets["ships"], w_num if not campaign_sector else 5)
            enemies.append(boss)
            sfx.play("boss")
            fx.add_text(ARENA_W // 2, 160, f"WARNING: {boss.name}!", RED)
        cnt = campaign_sector.get("enemies", 3) if campaign_sector else (min(5, 1 + w_num // 2) if boss is None else 1)
        for _ in range(cnt):
            ek = random.choice(ship_keys)
            e = Spaceship(assets["ships"], random.randint(140, ARENA_W - 140), random.randint(130, 260), ek, "right")
            e.max_hp *= 0.65 + w_num * 0.06
            e.health = e.max_hp
            e.max_shield *= 0.6 + w_num * 0.05
            e.shield = e.max_shield
            enemies.append(e)

    spawn_wave(wave)
    ai_bot = AIController("NORMAL", personality=(campaign_sector.get("personality", "BALANCED") if campaign_sector else "BALANCED"))

    while any(p.health > 0 for p in players):
        frame_idx += 1
        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                return "quit"
            if event.type in (pygame.APP_WILLENTERBACKGROUND, pygame.APP_DIDENTERBACKGROUND):
                sfx.pause_all()
                save_db(db)
                act = pause_overlay(screen, canvas, viewport, clock, fonts, sfx, settings)
                touch_ui.reset_active()
                sfx.resume_all()
                if act in ("restart", "menu", "quit"):
                    return act
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_AC_BACK):
                act = pause_overlay(screen, canvas, viewport, clock, fonts, sfx, settings)
                touch_ui.reset_active()
                if act in ("restart", "menu", "quit"):
                    return act
            touch_ui.handle_event(event, viewport, True, tabletop=coop)

        for kind, tx, ty in iter_ui_taps(events, viewport):
            if kind == "up":
                if pause_rect.collidepoint(tx, ty):
                    act = pause_overlay(screen, canvas, viewport, clock, fonts, sfx, settings)
                    touch_ui.reset_active()
                    if act in ("restart", "menu", "quit"):
                        return act
                elif auto_rect.collidepoint(tx, ty):
                    settings["auto_fire"] = not settings["auto_fire"]
                    save_settings(settings)
                    sfx.play("click")

        if fx.hitstop > 0:
            fx.hitstop -= 1
            fx.update()
        else:
            if combo_timer > 0:
                combo_timer -= 1
            else:
                combo = 1

            if p1.health > 0:
                c1 = touch_ui.sample_controls(p1, enemies, asteroids, arena_mode, settings)
                if c1["target_angle"] is not None:
                    p1.steer_toward(c1["target_angle"], c1["thrust"], c1["brake"], arena_mode, fx)
                else:
                    p1.move(c1["thrust"], c1["brake"], c1["turn"], arena_mode, fx)
                if c1["fire"]:
                    p1.shoot(bullets, fx, sfx)
                if c1["ability"]:
                    p1.activate_ability(bullets, enemies, fx, sfx, arena_mode)
                    flush_dead_enemies()
                if c1["missile"]:
                    p1.shoot_missile(missiles, enemies, fx, sfx, arena_mode)
                if p1.drone:
                    p1.drone.update(enemies, bullets, arena_mode, sfx)

            if p2 and p2.health > 0:
                c2 = touch_ui.sample_p2_tabletop(p2, arena_mode)
                if c2["target_angle"] is not None:
                    p2.steer_toward(c2["target_angle"], c2["thrust"], c2["brake"], arena_mode, fx)
                else:
                    p2.move(c2["thrust"], c2["brake"], c2["turn"], arena_mode, fx)
                if c2["fire"]:
                    p2.shoot(bullets, fx, sfx)
                if c2["ability"]:
                    p2.activate_ability(bullets, enemies, fx, sfx, arena_mode)
                    flush_dead_enemies()
                if c2["missile"]:
                    p2.shoot_missile(missiles, enemies, fx, sfx, arena_mode)
                if p2.drone:
                    p2.drone.update(enemies, bullets, arena_mode, sfx)

            flush_dead_enemies()
            for e in enemies[:]:
                if isinstance(e, BossShip):
                    e.update_boss(players, bullets, fx, sfx)
                else:
                    t, brk, trn, sht, abl, _ = ai_bot.decide(e, players, asteroids, powerups, bullets, arena_mode)
                    slow = 0.5 if e.chrono_timer > 0 else 1.0
                    e.move(t * slow, brk, trn * slow, arena_mode, fx)
                    if sht and (e.chrono_timer == 0 or random.random() < 0.5):
                        e.shoot(bullets, fx, sfx)
                    if abl:
                        e.activate_ability(bullets, players, fx, sfx, arena_mode)

            pu_timer -= 1
            if pu_timer <= 0 and len(powerups) < 4:
                powerups.append(PowerUp(fonts))
                pu_timer = random.randint(260, 420)

            for pu in powerups[:]:
                if not pu.update():
                    powerups.remove(pu)
                    continue
                for p in players:
                    if p.health > 0 and p.magnet_timer > 0:
                        dx, dy = wrapped_delta(pu.x, pu.y, p.x, p.y, arena_mode)
                        d = math.hypot(dx, dy)
                        if 10 < d < 360:
                            pu.x += (dx / d) * 4.8
                            pu.y += (dy / d) * 4.8
                    if p.health > 0 and p.hits_point(pu.x, pu.y, pu.radius, arena_mode):
                        apply_powerup(pu, p, enemies, bullets, fx, sfx, settings)
                        flush_dead_enemies()
                        powerups.remove(pu)
                        break

            for ast in asteroids:
                ast.update(arena_mode)
                for p in players:
                    if p.health > 0 and ast.hits_point(p.x, p.y, p.radius - 4, arena_mode):
                        p.take_damage(8, fx, sfx)
                        dx, dy = wrapped_delta(ast.x, ast.y, p.x, p.y, arena_mode)
                        d = math.hypot(dx, dy) or 1.0
                        p.vx += (dx / d) * 6.0
                        p.vy += (dy / d) * 6.0
                        sfx.play("hit")
                        vibrate(20, settings["haptics"])
            resolve_asteroid_collisions(asteroids, arena_mode)

            for m in missiles[:]:
                if not m.update(arena_mode, fx):
                    missiles.remove(m)
                    continue
                for e in enemies[:]:
                    if e.hits_point(m.x, m.y, m.radius, arena_mode):
                        e.take_damage(m.damage, fx, sfx, source_ship=p1)
                        fx.add_shockwave(m.x, m.y, ORANGE, 75)
                        sfx.play("explosion")
                        if e.health <= 0:
                            on_enemy_killed(e)
                            enemies.remove(e)
                        missiles.remove(m)
                        break

            for b in bullets[:]:
                b["x"] += b["vx"]
                b["y"] += b["vy"]
                b["life"] -= 1
                if arena_mode == "warp":
                    b["x"] %= ARENA_W
                    b["y"] %= ARENA_H
                elif b["x"] < -24 or b["x"] > ARENA_W + 24 or b["y"] < -24 or b["y"] > ARENA_H + 24:
                    bullets.remove(b)
                    continue
                hit = False
                if b["side"] == "left":
                    for e in enemies[:]:
                        if e.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                            e.take_damage(b["damage"], fx, sfx, source_ship=p1, grant_invuln=False)
                            fx.add_particles(b["x"], b["y"], b["color"], 7, (1.5, 4.5))
                            sfx.play("hit")
                            hit = True
                            if e.health <= 0:
                                on_enemy_killed(e)
                                enemies.remove(e)
                            break
                else:
                    for p in players:
                        if p.health > 0 and p.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                            p.take_damage(b["damage"], fx, sfx, grant_invuln=False)
                            if p is p1:
                                vibrate(15, settings["haptics"])
                            fx.add_particles(b["x"], b["y"], b["color"], 7, (1.5, 4.5))
                            sfx.play("hit")
                            hit = True
                            break
                if not hit:
                    for ast in asteroids[:]:
                        if ast.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                            ast.hp -= b["damage"]
                            ast.hit_flash = 4
                            hit = True
                            if ast.hp <= 0:
                                db["asteroids_destroyed"] += 1
                                earned_shards += SHARD_REWARDS["asteroid"]
                                advance_daily_mission(db, "asteroids", 1)
                                fx.add_particles(ast.x, ast.y, ORANGE, 16, (2, 5.5))
                                sfx.play("explosion")
                                if random.random() < (0.55 if ast.size_tier == "large" else 0.25):
                                    powerups.append(PowerUp(fonts, ast.x, ast.y))
                                asteroids.remove(ast)
                                if ast.size_tier == "large":
                                    for sgn in (-1, 1):
                                        asteroids.append(AnimatedAsteroid(assets["ast_large"], assets["ast_small"], ast.x + sgn * 14, ast.y - sgn * 10, "small", ast.vx + sgn * 1.5, ast.vy - sgn * 1.5))
                                elif len([a for a in asteroids if a.size_tier == "large"]) < 3:
                                    asteroids.append(AnimatedAsteroid(assets["ast_large"], assets["ast_small"], size_tier="large"))
                            break
                if hit or b["life"] <= 0:
                    bullets.remove(b)

            if not enemies:
                if campaign_sector:
                    hp_ratio = p1.health / p1.max_hp
                    stars_earned = 3 if hp_ratio >= 0.75 else (2 if hp_ratio >= 0.40 else 1)
                    cs = db.setdefault("campaign_stars", {})
                    sid = str(campaign_sector["id"])
                    cs[sid] = max(int(cs.get(sid, 0)), stars_earned)
                    total_rew = campaign_sector.get("reward_shards", campaign_sector.get("reward", 120)) + earned_shards
                    db["shards"] = db.get("shards", 0) + total_rew
                    save_db(db)
                    sfx.play("win")
                    lines = [
                        f"{campaign_sector.get('name', 'SECTOR').upper()} CLEARED!  [{'*' * stars_earned}]",
                        f"SHARDS EARNED: +{total_rew}  (TOTAL: {db['shards']})",
                        f"SCORE: {score}  |  DAMAGE DEALT: {p1.damage_dealt}",
                    ]
                    return round_or_match_overlay(
                        screen, canvas, viewport, clock, fonts,
                        "SECTOR COMPLETE!", f"{campaign_sector.get('name', 'SECTOR').upper()}", lines, is_match_end=True,
                    )

                wave += 1
                earned_shards += SHARD_REWARDS["wave_clear"]
                wave_banner = 95
                for p in players:
                    if p.health > 0:
                        p.health = min(p.max_hp, p.health + 22)
                        p.shield = p.max_shield
                spawn_wave(wave)

            if wave_banner > 0:
                wave_banner -= 1
            fx.update()

        skip_render = (settings["gfx_quality"] == "BATTERY" and wave_banner <= 0 and (frame_idx % 2 == 1))
        if not skip_render:
            cam_mode = "FIT" if coop else settings["camera_mode"]
            ox = int(random.uniform(-fx.shake, fx.shake)) if fx.shake > 0 else 0
            oy = int(random.uniform(-fx.shake, fx.shake)) if fx.shake > 0 else 0
            cam.update(p1.x, p1.y, cam_mode, ox, oy)

            canvas.blit(bg_surf, (bg_ox + ox, bg_oy + oy))
            stars.update_and_draw(canvas, p1.vx * 0.25, p1.vy * 0.25)

            for pu in powerups:
                pu.draw(canvas, cam.x, cam.y)
            for ast in asteroids:
                ast.draw(canvas, arena_mode, cam.x, cam.y)
            for b in bullets:
                draw_bullet(canvas, b, cam.x, cam.y)
            for m in missiles:
                m.draw(canvas, cam.x, cam.y)
            for e in enemies:
                e.draw(canvas, arena_mode, cam.x, cam.y)
            for p in players:
                if p.health > 0:
                    p.draw(canvas, arena_mode, cam.x, cam.y)

            fx.draw(canvas, cam.x, cam.y)
            if cam_mode == "FOLLOW":
                cam.draw_radar_arrows(canvas, fonts, enemies, RED)
                cam.draw_radar_arrows(canvas, fonts, powerups, YELLOW)

            if p1.health > 0 and p1.health / p1.max_hp < 0.25:
                fx.draw_low_hp_edge(canvas, p1.health / p1.max_hp)

            w_lbl = f"{campaign_sector.get('name', 'SECTOR')[:12]} | PTS:{score}" if campaign_sector else f"WAVE {wave} | PTS:{score}"
            pause_rect, auto_rect = draw_hud(
                canvas, fonts, p1, p2, 0, 0, 1, "CO-OP", arena_mode, sfx.muted,
                wave_info=w_lbl, boss=boss, shards=db.get("shards", 0) + earned_shards,
                combo=combo, auto_fire=settings["auto_fire"],
            )
            touch_ui.draw(canvas, p1, settings, p2_ship=(p2 if coop else None))
            fx.draw_toast(canvas)

            if wave_banner > 0:
                ws = fonts["title"].render(f"WAVE {wave}" + (" // BOSS!" if boss else ""), True, RED if boss else YELLOW)
                canvas.blit(ws, (WIDTH // 2 - ws.get_width() // 2, HEIGHT // 2 - 40))

            viewport.present(screen, canvas)
        clock.tick(FPS)

    db["matches"] += 1
    db["best_wave"] = max(db["best_wave"], wave)
    db["total_damage"] += p1.damage_dealt + (p2.damage_dealt if p2 else 0)
    db["shards"] = db.get("shards", 0) + earned_shards
    save_db(db)
    sfx.play("explosion")

    lines = [
        f"WAVE REACHED: WAVE {wave}   |   SCORE: {score}",
        f"SHARDS EARNED: +{earned_shards}  (TOTAL: {db['shards']})",
        f"BEST WAVE: WAVE {db['best_wave']}   |   BEST COMBO: x{db.get('best_combo', 1)}",
    ]
    return round_or_match_overlay(
        screen, canvas, viewport, clock, fonts,
        "FLEET DESTROYED", f"GAME OVER ON WAVE {wave}", lines, is_match_end=True,
    )


def main():
    init_android()
    settings = load_settings()
    db = load_db()
    ensure_daily_missions(db)

    screen, viewport = apply_display(settings["fullscreen"])
    canvas = pygame.Surface((WIDTH, HEIGHT))
    pygame.display.set_caption(APP_TITLE)
    clock = pygame.time.Clock()

    assets = load_all_assets()
    if assets["icon"]:
        pygame.display.set_icon(assets["icon"])

    sfx = SoundBank(volume=settings["sfx_volume"], muted=settings["muted"])
    fx = FXManager(assets["fonts"])
    fx.quality = settings.get("gfx_quality", "HIGH")
    stars = ParallaxStarfield()
    touch_ui = TouchController(settings)

    ship_keys = list(assets["ships"].keys())
    last_cfg = {
        "p1": ship_keys[0],
        "p2": ship_keys[1] if len(ship_keys) > 1 else ship_keys[0],
        "bg_idx": 0,
        "mode": "1P_PRO",
        "rounds_to_win": 2,
        "arena_mode": "warp",
    }

    while True:
        choice = main_menu(screen, canvas, viewport, clock, assets, stars, db, sfx, settings)
        if choice == "quit":
            break
        elif choice == "manual":
            manual_and_controls_screen(screen, canvas, viewport, clock, assets, stars, sfx, settings)
            touch_ui.apply_settings(settings)
        elif choice == "stats":
            stats_and_achievements_screen(screen, canvas, viewport, clock, assets, stars, db, sfx)
        elif choice == "daily":
            daily_missions_screen(screen, canvas, viewport, clock, assets, stars, db, sfx)
        elif choice == "settings":
            settings_and_hud_screen(screen, canvas, viewport, clock, assets, stars, sfx, settings, touch_hud=touch_ui)
            fx.quality = settings.get("gfx_quality", "HIGH")
            touch_ui.apply_settings(settings)
        elif choice == "campaign":
            sector = campaign_screen(screen, canvas, viewport, clock, assets, stars, db, sfx, settings)
            if sector:
                sel = hangar_select(
                    screen, canvas, viewport, clock, assets, stars, db, sfx, settings,
                    initial_mode="CAMPAIGN", bg_idx=last_cfg["bg_idx"],
                )
                if sel is not None:
                    p1_k, _, _, _, _, b_idx = sel
                    last_cfg["p1"] = p1_k
                    last_cfg["bg_idx"] = b_idx
                    camp_cfg = dict(last_cfg)
                    camp_cfg["mode"] = "WAVE_1P"
                    while True:
                        res = run_wave_survival(screen, canvas, viewport, clock, assets, stars, fx, sfx, db, settings, touch_ui, camp_cfg, campaign_sector=sector)
                        if res in ("rematch", "restart"):
                            continue
                        if res == "quit":
                            pygame.quit()
                            sys.exit()
                        break
        elif choice == "lan":
            room = lan_lobby_screen(screen, canvas, viewport, clock, assets, stars, db, sfx, settings)
            if room is not None:
                role = "host" if getattr(room, "is_host", True) else "client"
                net_lan.run_lan_match(screen, canvas, viewport, clock, assets, stars, fx, sfx, db, settings, touch_ui, last_cfg, role, room)
        elif choice == "quick":
            cfg = dict(last_cfg)
            cfg["mode"] = "1P_PRO"
            while True:
                res = run_versus_match(screen, canvas, viewport, clock, assets, stars, fx, sfx, db, settings, touch_ui, cfg)
                if res in ("rematch", "restart"):
                    continue
                if res == "quit":
                    pygame.quit()
                    sys.exit()
                break

        if choice in ("ai", "wave"):
            mode_map = {"ai": "1P_PRO", "wave": "WAVE_1P"}
            while True:
                sel = hangar_select(
                    screen, canvas, viewport, clock, assets, stars, db, sfx, settings,
                    initial_mode=mode_map[choice], bg_idx=last_cfg["bg_idx"],
                )
                if sel is None:
                    break
                p1_k, p2_k, sel_mode, r_win, a_mode, b_idx = sel
                cfg = {
                    "p1": p1_k,
                    "p2": p2_k,
                    "mode": sel_mode,
                    "rounds_to_win": r_win,
                    "arena_mode": a_mode,
                    "bg_idx": b_idx,
                }
                last_cfg = dict(cfg)
                if cfg["mode"] == "2P_LAN":
                    room = lan_lobby_screen(screen, canvas, viewport, clock, assets, stars, db, sfx, settings)
                    if room is not None:
                        role = "host" if getattr(room, "is_host", True) else "client"
                        net_lan.run_lan_match(screen, canvas, viewport, clock, assets, stars, fx, sfx, db, settings, touch_ui, cfg, role, room)
                    break
                while True:
                    if cfg["mode"].startswith("WAVE"):
                        res = run_wave_survival(screen, canvas, viewport, clock, assets, stars, fx, sfx, db, settings, touch_ui, cfg)
                    else:
                        res = run_versus_match(screen, canvas, viewport, clock, assets, stars, fx, sfx, db, settings, touch_ui, cfg)
                    if res in ("rematch", "restart"):
                        continue
                    elif res == "quit":
                        pygame.quit()
                        sys.exit()
                    else:
                        break
                break

    save_db(db)
    save_settings(settings)
    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
