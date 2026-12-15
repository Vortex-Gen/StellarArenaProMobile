import sys
import math
import random
import pygame

from config import WIDTH, HEIGHT, FPS, APP_TITLE, WHITE, CYAN, MAGENTA, GREEN, YELLOW, GRAY, ORANGE, RED
from storage import load_db, save_db, load_settings, save_settings, unlock_achievement
from audio import SoundBank
from assets_loader import load_all_assets
from fx import ParallaxStarfield, FXManager, wrapped_delta, wrapped_dist
from entities import (
    PowerUp, AnimatedAsteroid, resolve_asteroid_collisions,
    ArenaHazards, Spaceship, BossShip,
)
from ai import AIController
from ui import (
    draw_bullet, draw_hud, main_menu, hangar_select,
    manual_and_controls_screen, stats_and_achievements_screen,
    settings_screen, pause_overlay, match_summary_screen,
)

pygame.mixer.pre_init(22050, -16, 1, 512)
pygame.init()


def apply_display(fullscreen):
    flags = pygame.FULLSCREEN | pygame.SCALED if fullscreen else 0
    return pygame.display.set_mode((WIDTH, HEIGHT), flags)


def handle_ship_pair_collision(a, b, arena_mode, fx, sfx):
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
        fx.add_particles((a.x + b.x) / 2, (a.y + b.y) / 2, YELLOW, 16, (2, 6))
        fx.trigger_shake(5, 2)
        sfx.play("hit")


def apply_powerup(pu, ship, fx, sfx):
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
    fx.add_particles(pu.x, pu.y, pu.color, 16, (1.5, 4.5))
    sfx.play("powerup")


def run_versus_match(screen, clock, assets, stars, fx, sfx, db, settings, cfg):
    fonts = assets["fonts"]
    _, bg_surf = assets["bgs"][cfg["bg_idx"]]
    is_ai = cfg["mode"].startswith("1P")
    ai_bot = AIController("PRO" if cfg["mode"] == "1P_PRO" else "NORMAL") if is_ai else None
    rounds_to_win = cfg["rounds_to_win"]
    arena_mode = cfg["arena_mode"]
    c1 = settings["controls"]["p1"]
    c2 = settings["controls"]["p2"]

    p1_rounds, p2_rounds, round_num = 0, 0, 1
    total_p1_dmg, total_p2_dmg = 0, 0
    hazards = ArenaHazards()

    while p1_rounds < rounds_to_win and p2_rounds < rounds_to_win:
        fx.clear()
        hazards.reset()
        p1 = Spaceship(assets["ships"], 220, HEIGHT // 2, cfg["p1"], "left")
        p2 = Spaceship(assets["ships"], WIDTH - 220, HEIGHT // 2, cfg["p2"], "right")
        asteroids = [AnimatedAsteroid(assets["ast_large"], assets["ast_small"], size_tier="large") for _ in range(4)]
        powerups, bullets, missiles = [], [], []
        pu_timer = 340
        countdown = 105
        round_active = True
        end_delay = 0
        round_winner = None

        while True:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return "quit"
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_m:
                        settings["muted"] = not settings["muted"]
                        sfx.muted = settings["muted"]
                        save_settings(settings)
                    elif event.key == pygame.K_F11:
                        settings["fullscreen"] = not settings["fullscreen"]
                        screen = apply_display(settings["fullscreen"])
                        save_settings(settings)
                    elif event.key == pygame.K_ESCAPE and countdown <= 0:
                        action = pause_overlay(screen, clock, fonts, screen.copy(), sfx, settings)
                        if action in ("restart", "hangar", "menu", "quit"):
                            return action
                    elif countdown <= 0 and round_active:
                        if event.key == c1["ability"]:
                            p1.activate_ability(bullets, [p2], fx, sfx, arena_mode)
                        elif event.key == c1["missile"]:
                            p1.shoot_missile(missiles, [p2], fx, sfx, arena_mode)
                        if not is_ai:
                            if event.key == c2["ability"]:
                                p2.activate_ability(bullets, [p1], fx, sfx, arena_mode)
                            elif event.key == c2["missile"]:
                                p2.shoot_missile(missiles, [p1], fx, sfx, arena_mode)

            if countdown > 0:
                countdown -= 1
            elif fx.hitstop > 0:
                fx.hitstop -= 1
                fx.update()
            else:
                if round_active:
                    keys = pygame.key.get_pressed()
                    p1.move(keys[c1["thrust"]], keys[c1["brake"]], keys[c1["left"]] - keys[c1["right"]], arena_mode, fx)
                    if keys[c1["fire"]]:
                        p1.shoot(bullets, fx, sfx)

                    if is_ai:
                        t, brk, trn, sht, abl, msl = ai_bot.decide(p2, [p1], asteroids, powerups, bullets, arena_mode)
                        p2.move(t, brk, trn, arena_mode, fx)
                        if sht:
                            p2.shoot(bullets, fx, sfx)
                        if abl:
                            p2.activate_ability(bullets, [p1], fx, sfx, arena_mode)
                        if msl:
                            p2.shoot_missile(missiles, [p1], fx, sfx, arena_mode)
                    else:
                        p2.move(keys[c2["thrust"]], keys[c2["brake"]], keys[c2["left"]] - keys[c2["right"]], arena_mode, fx)
                        if keys[c2["fire"]]:
                            p2.shoot(bullets, fx, sfx)

                    if p1.drone:
                        p1.drone.update([p2], bullets, arena_mode, sfx)
                    if p2.drone:
                        p2.drone.update([p1], bullets, arena_mode, sfx)

                    handle_ship_pair_collision(p1, p2, arena_mode, fx, sfx)
                    if settings["arena_events"]:
                        hazards.update([p1, p2], bullets, missiles, arena_mode, fx, sfx)

                    pu_timer -= 1
                    if pu_timer <= 0 and len(powerups) < 3:
                        powerups.append(PowerUp(fonts))
                        pu_timer = random.randint(340, 520)

                    for pu in powerups[:]:
                        if not pu.update():
                            powerups.remove(pu)
                            continue
                        for ship in (p1, p2):
                            if ship.hits_point(pu.x, pu.y, pu.radius, arena_mode):
                                apply_powerup(pu, ship, fx, sfx)
                                powerups.remove(pu)
                                break

                    for ast in asteroids:
                        ast.update(arena_mode)
                        for ship in (p1, p2):
                            if ast.hits_point(ship.x, ship.y, ship.radius - 4, arena_mode):
                                ship.take_damage(11 if ast.size_tier == "large" else 6, fx, sfx)
                                dx, dy = wrapped_delta(ast.x, ast.y, ship.x, ship.y, arena_mode)
                                d = math.hypot(dx, dy) or 1.0
                                ship.vx += (dx / d) * 6.5
                                ship.vy += (dy / d) * 6.5
                                ast.vx -= (dx / d) * 1.4
                                ast.vy -= (dy / d) * 1.4
                                fx.add_particles(ship.x, ship.y, ORANGE, 12, (2, 5))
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
                            fx.add_particles(m.x, m.y, ORANGE, 22, (2, 6))
                            fx.trigger_shake(7, 2)
                            sfx.play("explosion")
                            if shooter is p1:
                                unlock_achievement(db, "missile_ace", lambda a: (fx.add_achievement_toast(a), sfx.play("achievement")))
                            missiles.remove(m)
                            continue
                        for ast in asteroids[:]:
                            if ast.hits_point(m.x, m.y, m.radius, arena_mode):
                                ast.hp -= m.damage
                                fx.add_shockwave(m.x, m.y, ORANGE, 60)
                                sfx.play("explosion")
                                missiles.remove(m)
                                break

                    for b in bullets[:]:
                        b["x"] += b["vx"]
                        b["y"] += b["vy"]
                        b["life"] -= 1
                        if b["x"] < -24 or b["x"] > WIDTH + 24 or b["y"] < -24 or b["y"] > HEIGHT + 24:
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
                                fx.add_particles(b["x"], b["y"], GREEN, 8, (1.5, 4.0))
                                sfx.play("shield")
                                if target is p1:
                                    unlock_achievement(db, "reflect_master", lambda a: (fx.add_achievement_toast(a), sfx.play("achievement")))
                                continue
                            target.take_damage(b["damage"], fx, sfx, source_ship=shooter)
                            fx.add_particles(b["x"], b["y"], b["color"], 9, (1.5, 4.5))
                            fx.trigger_shake(2.5)
                            sfx.play("hit")
                            hit = True

                        if not hit:
                            for ast in asteroids[:]:
                                if ast.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                                    ast.hp -= b["damage"]
                                    ast.hit_flash = 4
                                    fx.add_particles(b["x"], b["y"], GRAY, 6, (1, 3.2))
                                    hit = True
                                    if ast.hp <= 0:
                                        db["asteroids_destroyed"] += 1
                                        if db["asteroids_destroyed"] >= 10:
                                            unlock_achievement(db, "asteroid_miner", lambda a: (fx.add_achievement_toast(a), sfx.play("achievement")))
                                        fx.add_particles(ast.x, ast.y, ORANGE, 22, (2.0, 6.2), life=28)
                                        fx.add_shockwave(ast.x, ast.y, ORANGE, 75 if ast.size_tier == "large" else 42)
                                        fx.trigger_shake(5 if ast.size_tier == "large" else 2.5)
                                        sfx.play("explosion")
                                        if random.random() < (0.55 if ast.size_tier == "large" else 0.25):
                                            powerups.append(PowerUp(fonts, ast.x, ast.y))
                                        asteroids.remove(ast)
                                        if ast.size_tier == "large":
                                            for sgn in (-1, 1):
                                                asteroids.append(
                                                    AnimatedAsteroid(
                                                        assets["ast_large"], assets["ast_small"],
                                                        ast.x + sgn * 14, ast.y - sgn * 10, "small",
                                                        ast.vx + sgn * random.uniform(1.0, 2.0),
                                                        ast.vy - sgn * random.uniform(1.0, 2.0),
                                                    )
                                                )
                                        elif len([a for a in asteroids if a.size_tier == "large"]) < 3:
                                            asteroids.append(AnimatedAsteroid(assets["ast_large"], assets["ast_small"], size_tier="large"))
                                    break

                        if hit or b["life"] <= 0:
                            bullets.remove(b)

                    if p1.health <= 0 or p2.health <= 0:
                        round_active = False
                        end_delay = 100
                        total_p1_dmg += p1.damage_dealt
                        total_p2_dmg += p2.damage_dealt
                        sfx.play("explosion")
                        fx.trigger_shake(14, 5)
                        if p1.health <= 0 and p2.health <= 0:
                            round_winner = "draw"
                        elif p2.health <= 0:
                            round_winner = "p1"
                            p1_rounds += 1
                            if p1.health >= p1.max_hp:
                                unlock_achievement(db, "untouchable", lambda a: (fx.add_achievement_toast(a), sfx.play("achievement")))
                            fx.add_shockwave(p2.x, p2.y, CYAN, 200)
                            fx.add_particles(p2.x, p2.y, MAGENTA, 45, (2.0, 8.5), life=40)
                        else:
                            round_winner = "p2"
                            p2_rounds += 1
                            fx.add_shockwave(p1.x, p1.y, MAGENTA, 200)
                            fx.add_particles(p1.x, p1.y, CYAN, 45, (2.0, 8.5), life=40)
                else:
                    end_delay -= 1
                    if end_delay <= 0:
                        round_num += 1
                        break
                fx.update()

            ox = int(random.uniform(-fx.shake, fx.shake)) if fx.shake > 0 else 0
            oy = int(random.uniform(-fx.shake, fx.shake)) if fx.shake > 0 else 0
            screen.blit(bg_surf, (-int(WIDTH * 0.025) + ox, -int(HEIGHT * 0.025) + oy))
            stars.update_and_draw(screen, (p1.vx + p2.vx) * 0.3, (p1.vy + p2.vy) * 0.3)

            if arena_mode == "cage":
                pygame.draw.rect(screen, (0, 175, 230), (3, 3, WIDTH - 6, HEIGHT - 6), width=3)

            hazards.draw(screen)
            for pu in powerups:
                pu.draw(screen)
            for ast in asteroids:
                ast.draw(screen, arena_mode)
            for b in bullets:
                draw_bullet(screen, b)
            for m in missiles:
                m.draw(screen)
            if p1.health > 0:
                p1.draw(screen, arena_mode)
            if p2.health > 0:
                p2.draw(screen, arena_mode)

            fx.draw(screen)
            draw_hud(screen, fonts, p1, p2, p1_rounds, p2_rounds, rounds_to_win, "AI" if is_ai else "P2", arena_mode, sfx.muted)
            fx.draw_toast(screen)

            if settings["show_fps"]:
                fps_t = fonts["tiny"].render(f"FPS: {int(clock.get_fps())}", True, GREEN)
                screen.blit(fps_t, (18, HEIGHT - 24))

            if countdown > 0:
                sec = countdown // 35 + 1
                txt = f"ROUND {round_num} // {sec}" if countdown > 18 else "ENGAGE!"
                cs = fonts["title"].render(txt, True, YELLOW if countdown > 18 else GREEN)
                screen.blit(cs, (WIDTH // 2 - cs.get_width() // 2, HEIGHT // 2 - 40))

            if not round_active:
                if round_winner == "draw":
                    rs, rc = "ROUND DRAW!", YELLOW
                elif round_winner == "p1":
                    rs, rc = f"ROUND {round_num}: PLAYER 1 WINS!", CYAN
                else:
                    rs, rc = f"ROUND {round_num}: {'AI' if is_ai else 'PLAYER 2'} WINS!", MAGENTA
                r_surf = fonts["h1"].render(rs, True, rc)
                screen.blit(r_surf, (WIDTH // 2 - r_surf.get_width() // 2, HEIGHT // 2 - 30))

            pygame.display.flip()
            clock.tick(FPS)

    db["matches"] += 1
    db["total_damage"] += total_p1_dmg + total_p2_dmg
    if p1_rounds > p2_rounds:
        db["p1_wins"] += 1
        db["p1_streak"] += 1
        db["best_streak"] = max(db["best_streak"], db["p1_streak"])
        sw = db.setdefault("ship_wins", {})
        sw[p1.name] = sw.get(p1.name, 0) + 1
        unlock_achievement(db, "first_blood")
        if db["p1_streak"] >= 3:
            unlock_achievement(db, "streak_3")
        w_lbl, w_col = f"VICTORY: PLAYER 1 ({p1.name.upper()})", CYAN
    else:
        db["p1_streak"] = 0
        if is_ai:
            db["ai_wins"] += 1
            w_lbl = f"DEFEAT: AI ({p2.name.upper()}) WINS"
        else:
            db["p2_wins"] += 1
            w_lbl = f"VICTORY: PLAYER 2 ({p2.name.upper()}) WINS"
        w_col = MAGENTA

    save_db(db)
    sfx.play("win")
    lines = [
        (f"P1 ({p1.name}) DAMAGE DEALT: {total_p1_dmg}", CYAN),
        (f"{'AI' if is_ai else 'P2'} ({p2.name}) DAMAGE DEALT: {total_p2_dmg}", MAGENTA),
        (f"CAREER MATCHES: {db['matches']}  |  P1 WINS: {db['p1_wins']}  |  STREAK: {db['p1_streak']} (BEST {db['best_streak']})", WHITE),
        (f"ACHIEVEMENTS UNLOCKED: {len(db['achievements'])}", YELLOW),
    ]
    return match_summary_screen(screen, clock, fonts, w_lbl, w_col, lines, bg_surf, db, sfx)

def run_wave_survival(screen, clock, assets, stars, fx, sfx, db, settings, cfg):
    """Endless Wave Survival (1P Solo or 2P Co-op) with Mothership Boss every 5 waves!"""
    fonts = assets["fonts"]
    _, bg_surf = assets["bgs"][cfg["bg_idx"]]
    coop = cfg["mode"] == "WAVE_2P"
    arena_mode = cfg["arena_mode"]
    c1, c2 = settings["controls"]["p1"], settings["controls"]["p2"]

    fx.clear()
    p1 = Spaceship(assets["ships"], 320 if coop else WIDTH // 2, HEIGHT - 150, cfg["p1"], "left")
    p2 = Spaceship(assets["ships"], WIDTH - 320, HEIGHT - 150, cfg["p2"], "left") if coop else None
    if p2:
        p2.team_color = GREEN

    players = [p1, p2] if p2 else [p1]
    asteroids = [AnimatedAsteroid(assets["ast_large"], assets["ast_small"], size_tier="large") for _ in range(3)]
    powerups, bullets, missiles, enemies = [], [], [], []
    ship_keys = list(assets["ships"].keys())

    wave = 1
    wave_banner = 110
    boss = None
    score = 0
    pu_timer = 320

    def spawn_wave(w_num):
        nonlocal boss
        enemies.clear()
        boss = None
        if w_num % 5 == 0:
            boss = BossShip(assets["ships"], w_num)
            enemies.append(boss)
            sfx.play("boss")
            fx.add_text(WIDTH // 2, 160, f"WARNING: {boss.name}!", RED)
        count = min(5, 1 + w_num // 2) if boss is None else 1
        for i in range(count):
            ek = random.choice(ship_keys)
            ex = random.randint(140, WIDTH - 140)
            ey = random.randint(130, 260)
            e = Spaceship(assets["ships"], ex, ey, ek, "right")
            e.max_hp *= 0.65 + w_num * 0.06
            e.health = e.max_hp
            e.max_shield *= 0.6 + w_num * 0.05
            e.shield = e.max_shield
            enemies.append(e)

    spawn_wave(wave)
    ai_bot = AIController("NORMAL")

    while any(p.health > 0 for p in players):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return "quit"
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_m:
                    settings["muted"] = not settings["muted"]
                    sfx.muted = settings["muted"]
                    save_settings(settings)
                elif event.key == pygame.K_ESCAPE:
                    act = pause_overlay(screen, clock, fonts, screen.copy(), sfx, settings)
                    if act in ("restart", "hangar", "menu", "quit"):
                        return act
                if p1.health > 0:
                    if event.key == c1["ability"]:
                        p1.activate_ability(bullets, enemies, fx, sfx, arena_mode)
                    elif event.key == c1["missile"]:
                        p1.shoot_missile(missiles, enemies, fx, sfx, arena_mode)
                if p2 and p2.health > 0:
                    if event.key == c2["ability"]:
                        p2.activate_ability(bullets, enemies, fx, sfx, arena_mode)
                    elif event.key == c2["missile"]:
                        p2.shoot_missile(missiles, enemies, fx, sfx, arena_mode)

        if fx.hitstop > 0:
            fx.hitstop -= 1
            fx.update()
        else:
            keys = pygame.key.get_pressed()
            if p1.health > 0:
                p1.move(keys[c1["thrust"]], keys[c1["brake"]], keys[c1["left"]] - keys[c1["right"]], arena_mode, fx)
                if keys[c1["fire"]]:
                    p1.shoot(bullets, fx, sfx)
                if p1.drone:
                    p1.drone.update(enemies, bullets, arena_mode, sfx)

            if p2 and p2.health > 0:
                p2.move(keys[c2["thrust"]], keys[c2["brake"]], keys[c2["left"]] - keys[c2["right"]], arena_mode, fx)
                if keys[c2["fire"]]:
                    p2.shoot(bullets, fx, sfx)
                if p2.drone:
                    p2.drone.update(enemies, bullets, arena_mode, sfx)

            for e in enemies[:]:
                if e.health <= 0:
                    enemies.remove(e)
                    continue
                if isinstance(e, BossShip):
                    e.update_boss(players, bullets, fx, sfx)
                else:
                    t, brk, trn, sht, abl, _ = ai_bot.decide(e, players, asteroids, powerups, bullets, arena_mode)
                    e.move(t, brk, trn, arena_mode, fx)
                    if sht:
                        e.shoot(bullets, fx, sfx)
                    if abl:
                        e.activate_ability(bullets, players, fx, sfx, arena_mode)

            pu_timer -= 1
            if pu_timer <= 0 and len(powerups) < 4:
                powerups.append(PowerUp(fonts))
                pu_timer = random.randint(280, 440)

            for pu in powerups[:]:
                if not pu.update():
                    powerups.remove(pu)
                    continue
                for p in players:
                    if p.health > 0 and p.hits_point(pu.x, pu.y, pu.radius, arena_mode):
                        apply_powerup(pu, p, fx, sfx)
                        powerups.remove(pu)
                        break

            for ast in asteroids:
                ast.update(arena_mode)
                for p in players:
                    if p.health > 0 and ast.hits_point(p.x, p.y, p.radius - 4, arena_mode):
                        p.take_damage(8, fx, sfx)
                        sfx.play("hit")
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
                            score += 500 if isinstance(e, BossShip) else 100
                            fx.add_shockwave(e.x, e.y, CYAN, 160 if isinstance(e, BossShip) else 95)
                            fx.add_particles(e.x, e.y, ORANGE, 34, (2, 8))
                            powerups.append(PowerUp(fonts, e.x, e.y))
                            if isinstance(e, BossShip):
                                unlock_achievement(db, "wave_5", lambda a: (fx.add_achievement_toast(a), sfx.play("achievement")))
                                boss = None
                            enemies.remove(e)
                        missiles.remove(m)
                        break

            for b in bullets[:]:
                b["x"] += b["vx"]
                b["y"] += b["vy"]
                b["life"] -= 1
                if b["x"] < -24 or b["x"] > WIDTH + 24 or b["y"] < -24 or b["y"] > HEIGHT + 24:
                    bullets.remove(b)
                    continue

                hit = False
                if b["side"] == "left":
                    for e in enemies[:]:
                        if e.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                            e.take_damage(b["damage"], fx, sfx, source_ship=p1)
                            fx.add_particles(b["x"], b["y"], b["color"], 8, (1.5, 4.5))
                            sfx.play("hit")
                            hit = True
                            if e.health <= 0:
                                score += 500 if isinstance(e, BossShip) else 100
                                fx.add_shockwave(e.x, e.y, CYAN, 160 if isinstance(e, BossShip) else 95)
                                fx.add_particles(e.x, e.y, ORANGE, 34, (2, 8))
                                sfx.play("explosion")
                                powerups.append(PowerUp(fonts, e.x, e.y))
                                if isinstance(e, BossShip):
                                    unlock_achievement(db, "wave_5", lambda a: (fx.add_achievement_toast(a), sfx.play("achievement")))
                                    boss = None
                                enemies.remove(e)
                            break
                else:
                    for p in players:
                        if p.health > 0 and p.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                            p.take_damage(b["damage"], fx, sfx)
                            fx.add_particles(b["x"], b["y"], b["color"], 8, (1.5, 4.5))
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
                                fx.add_particles(ast.x, ast.y, ORANGE, 18, (2, 5.5))
                                sfx.play("explosion")
                                if random.random() < 0.5:
                                    powerups.append(PowerUp(fonts, ast.x, ast.y))
                                asteroids.remove(ast)
                                asteroids.append(AnimatedAsteroid(assets["ast_large"], assets["ast_small"], size_tier="large"))
                            break
                if hit or b["life"] <= 0:
                    bullets.remove(b)

            if not enemies:
                wave += 1
                wave_banner = 110
                for p in players:
                    if p.health > 0:
                        p.health = min(p.max_hp, p.health + 22)
                        p.shield = p.max_shield
                spawn_wave(wave)

            if wave_banner > 0:
                wave_banner -= 1
            fx.update()

        ox = int(random.uniform(-fx.shake, fx.shake)) if fx.shake > 0 else 0
        oy = int(random.uniform(-fx.shake, fx.shake)) if fx.shake > 0 else 0
        screen.blit(bg_surf, (-int(WIDTH * 0.025) + ox, -int(HEIGHT * 0.025) + oy))
        stars.update_and_draw(screen, p1.vx * 0.3, p1.vy * 0.3)

        for pu in powerups:
            pu.draw(screen)
        for ast in asteroids:
            ast.draw(screen, arena_mode)
        for b in bullets:
            draw_bullet(screen, b)
        for m in missiles:
            m.draw(screen)
        for e in enemies:
            e.draw(screen, arena_mode)
        for p in players:
            if p.health > 0:
                p.draw(screen, arena_mode)

        fx.draw(screen)
        draw_hud(screen, fonts, p1, p2, 0, 0, 1, "CO-OP", arena_mode, sfx.muted, wave_info=f"WAVE {wave} | PTS:{score}", boss=boss)
        fx.draw_toast(screen)

        if wave_banner > 0:
            ws = fonts["title"].render(f"WAVE {wave}" + (" // BOSS!" if boss else ""), True, RED if boss else YELLOW)
            screen.blit(ws, (WIDTH // 2 - ws.get_width() // 2, HEIGHT // 2 - 40))

        pygame.display.flip()
        clock.tick(FPS)

    db["matches"] += 1
    db["best_wave"] = max(db["best_wave"], wave)
    db["total_damage"] += p1.damage_dealt + (p2.damage_dealt if p2 else 0)
    save_db(db)
    sfx.play("explosion")

    lines = [
        (f"WAVE REACHED: WAVE {wave}   |   FINAL SCORE: {score}", YELLOW),
        (f"ALL-TIME BEST WAVE: WAVE {db['best_wave']}", CYAN),
        (f"TOTAL DAMAGE DEALT: {p1.damage_dealt + (p2.damage_dealt if p2 else 0)}", GREEN),
        (f"ACHIEVEMENTS UNLOCKED: {len(db['achievements'])}", WHITE),
    ]
    return match_summary_screen(screen, clock, fonts, "FLEET DESTROYED // GAME OVER", RED, lines, bg_surf, db, sfx)


def main():
    settings = load_settings()
    db = load_db()
    screen = apply_display(settings["fullscreen"])
    pygame.display.set_caption(APP_TITLE)
    clock = pygame.time.Clock()

    assets = load_all_assets()
    if assets["icon"]:
        pygame.display.set_icon(assets["icon"])

    sfx = SoundBank(volume=settings["sfx_volume"], muted=settings["muted"])
    fx = FXManager(assets["fonts"])
    fx.quality = settings["particles"]
    stars = ParallaxStarfield()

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
        choice = main_menu(screen, clock, assets, stars, db, sfx)
        if choice == "quit":
            break
        elif choice == "manual":
            manual_and_controls_screen(screen, clock, assets, stars, sfx, settings)
        elif choice == "stats":
            stats_and_achievements_screen(screen, clock, assets, stars, db, sfx)
        elif choice == "settings":
            screen = settings_screen(screen, clock, assets, stars, settings, sfx, fx, apply_display)
        elif choice == "quick":
            cfg = dict(last_cfg)
            cfg["mode"] = "1P_PRO"
            while True:
                res = run_versus_match(screen, clock, assets, stars, fx, sfx, db, settings, cfg)
                if res == "rematch":
                    continue
                if res == "hangar":
                    choice = "ai"
                    break
                if res == "quit":
                    pygame.quit()
                    sys.exit()
                break
        if choice in ("ai", "2p", "wave"):
            mode_map = {"ai": "1P_PRO", "2p": "2P", "wave": "WAVE_1P"}
            while True:
                cfg = hangar_select(screen, clock, assets, stars, sfx, settings, initial_mode=mode_map[choice], bg_idx=last_cfg["bg_idx"])
                if cfg is None:
                    break
                last_cfg = dict(cfg)
                while True:
                    if cfg["mode"].startswith("WAVE"):
                        res = run_wave_survival(screen, clock, assets, stars, fx, sfx, db, settings, cfg)
                    else:
                        res = run_versus_match(screen, clock, assets, stars, fx, sfx, db, settings, cfg)
                    if res == "rematch":
                        continue
                    elif res == "hangar":
                        break
                    elif res == "quit":
                        pygame.quit()
                        sys.exit()
                    else:
                        cfg = None
                        break
                if cfg is None:
                    break

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
