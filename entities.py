import math
import random
from collections import deque
import pygame
from config import (
    WIDTH, HEIGHT, SHIP_CONFIG, WHITE, CYAN, MAGENTA, GREEN, YELLOW, GRAY,
    DARK_GRAY, ORANGE, RED, PURPLE,
)
from fx import wrapped_delta, wrapped_dist, get_wrapped_positions


class PowerUp:
    TYPES = ["shield", "repair", "overdrive", "missile", "drone"]

    def __init__(self, fonts, x=None, y=None, kind=None):
        if x is None or y is None:
            self.x = float(random.randint(130, WIDTH - 130))
            self.y = float(random.randint(155, HEIGHT - 110))
        else:
            self.x = float(x)
            self.y = float(y)
        self.kind = kind if kind else random.choice(self.TYPES)
        self.radius = 17
        self.life = 660
        self.pulse = random.uniform(0, math.pi * 2)

        style = {
            "shield": (CYAN, "S"),
            "repair": (GREEN, "+"),
            "overdrive": (YELLOW, "OD"),
            "missile": (ORANGE, "M"),
            "drone": (PURPLE, "D"),
        }
        self.color, label = style[self.kind]
        self.label_surf = fonts["small"].render(label, True, self.color)

    def update(self):
        self.life -= 1
        self.pulse += 0.1
        return self.life > 0

    def draw(self, surface):
        if self.life < 120 and (self.life // 6) % 2 == 0:
            return
        glow_r = self.radius + int(math.sin(self.pulse) * 3)
        pygame.draw.circle(surface, (14, 20, 38), (int(self.x), int(self.y)), glow_r)
        pygame.draw.circle(surface, self.color, (int(self.x), int(self.y)), glow_r, 2)
        surface.blit(
            self.label_surf,
            (int(self.x - self.label_surf.get_width() // 2), int(self.y - self.label_surf.get_height() // 2)),
        )


class AnimatedAsteroid:
    def __init__(self, ast_large, ast_small, x=None, y=None, size_tier="large", vx=None, vy=None):
        self.frames = ast_large if size_tier == "large" else ast_small
        self.size_tier = size_tier
        if x is None or y is None:
            self.x = float(random.choice([random.randint(70, 310), random.randint(WIDTH - 310, WIDTH - 70)]))
            self.y = float(random.randint(145, HEIGHT - 100))
        else:
            self.x = float(x)
            self.y = float(y)

        ang = random.uniform(0, math.pi * 2)
        spd = random.uniform(0.9, 1.9) if size_tier == "large" else random.uniform(1.8, 3.0)
        self.vx = vx if vx is not None else math.cos(ang) * spd
        self.vy = vy if vy is not None else math.sin(ang) * spd
        self.radius = 35 if size_tier == "large" else 19
        self.hp = 36.0 if size_tier == "large" else 16.0
        self.frame_idx = random.uniform(0, 10)
        self.hit_flash = 0

    def hits_point(self, px, py, pr, arena_mode):
        return wrapped_dist(self.x, self.y, px, py, arena_mode) < (self.radius + pr)

    def update(self, arena_mode):
        self.x += self.vx
        self.y += self.vy
        if arena_mode == "warp":
            self.x %= WIDTH
            self.y %= HEIGHT
        else:
            if self.x < self.radius:
                self.x = self.radius
                self.vx = abs(self.vx)
            elif self.x > WIDTH - self.radius:
                self.x = WIDTH - self.radius
                self.vx = -abs(self.vx)
            if self.y < self.radius:
                self.y = self.radius
                self.vy = abs(self.vy)
            elif self.y > HEIGHT - self.radius:
                self.y = HEIGHT - self.radius
                self.vy = -abs(self.vy)

        self.frame_idx += 0.32
        if self.hit_flash > 0:
            self.hit_flash -= 1

    def draw(self, surface, arena_mode):
        for px, py in get_wrapped_positions(self.x, self.y, self.radius + 6, arena_mode):
            if self.frames:
                frame = self.frames[int(self.frame_idx) % len(self.frames)]
                rect = frame.get_rect(center=(int(px), int(py)))
                surface.blit(frame, rect.topleft)
                if self.hit_flash > 0:
                    pygame.draw.circle(surface, WHITE, (int(px), int(py)), self.radius, 2)
            else:
                col = WHITE if self.hit_flash > 0 else GRAY
                pygame.draw.circle(surface, col, (int(px), int(py)), self.radius)
                pygame.draw.circle(surface, DARK_GRAY, (int(px), int(py)), self.radius, 2)


def resolve_asteroid_collisions(asteroids, arena_mode):
    for i in range(len(asteroids)):
        for j in range(i + 1, len(asteroids)):
            a, b = asteroids[i], asteroids[j]
            dx, dy = wrapped_delta(a.x, a.y, b.x, b.y, arena_mode)
            dist = math.hypot(dx, dy)
            min_d = a.radius + b.radius
            if 0 < dist < min_d:
                nx, ny = dx / dist, dy / dist
                ov = (min_d - dist) * 0.5
                a.x -= nx * ov
                a.y -= ny * ov
                b.x += nx * ov
                b.y += ny * ov
                dvx = a.vx - b.vx
                dvy = a.vy - b.vy
                dot = dvx * nx + dvy * ny
                if dot > 0:
                    a.vx -= dot * nx
                    a.vy -= dot * ny
                    b.vx += dot * nx
                    b.vy += dot * ny


class HomingMissile:
    def __init__(self, x, y, angle_deg, side, target_ship, color):
        self.x = float(x)
        self.y = float(y)
        self.angle = angle_deg
        self.speed = 9.2
        self.side = side
        self.target = target_ship
        self.color = color
        self.radius = 7
        self.damage = 24.0
        self.life = 175
        self.turn_speed = 4.6

    def update(self, arena_mode, fx):
        self.life -= 1
        if self.target and self.target.health > 0:
            dx, dy = wrapped_delta(self.x, self.y, self.target.x, self.target.y, arena_mode)
            desired = math.degrees(math.atan2(-dy, dx)) % 360
            diff = (desired - self.angle + 180) % 360 - 180
            step = max(-self.turn_speed, min(self.turn_speed, diff))
            self.angle = (self.angle + step) % 360

        rad = math.radians(self.angle)
        self.x += math.cos(rad) * self.speed
        self.y -= math.sin(rad) * self.speed

        if arena_mode == "warp":
            self.x %= WIDTH
            self.y %= HEIGHT
        elif self.x < 0 or self.x > WIDTH or self.y < 0 or self.y > HEIGHT:
            return False

        if self.life % 2 == 0:
            fx.add_particles(self.x - math.cos(rad) * 8, self.y + math.sin(rad) * 8, ORANGE, 1, (0.5, 1.5), 10, 2.2)
        return self.life > 0

    def draw(self, surface):
        rad = math.radians(self.angle)
        tip = (int(self.x + math.cos(rad) * 11), int(self.y - math.sin(rad) * 11))
        tail_l = (int(self.x + math.cos(rad + 2.4) * 8), int(self.y - math.sin(rad + 2.4) * 8))
        tail_r = (int(self.x + math.cos(rad - 2.4) * 8), int(self.y - math.sin(rad - 2.4) * 8))
        pygame.draw.polygon(surface, self.color, [tip, tail_l, tail_r])
        pygame.draw.circle(surface, WHITE, tip, 3)


class DefenseDrone:
    def __init__(self, owner):
        self.owner = owner
        self.orbit_ang = 0.0
        self.x = owner.x + 52
        self.y = owner.y
        self.cooldown = 0

    def update(self, enemies, bullets, arena_mode, sfx):
        self.orbit_ang = (self.orbit_ang + 0.08) % (math.pi * 2)
        self.x = self.owner.x + math.cos(self.orbit_ang) * 54
        self.y = self.owner.y + math.sin(self.orbit_ang) * 54
        if self.cooldown > 0:
            self.cooldown -= 1
            return

        valid = [e for e in enemies if e.health > 0]
        if not valid:
            return
        nearest = min(valid, key=lambda e: wrapped_dist(self.x, self.y, e.x, e.y, arena_mode))
        dist = wrapped_dist(self.x, self.y, nearest.x, nearest.y, arena_mode)
        if dist < 460:
            dx, dy = wrapped_delta(self.x, self.y, nearest.x, nearest.y, arena_mode)
            ang = math.degrees(math.atan2(-dy, dx)) % 360
            rad = math.radians(ang)
            bullets.append({
                "x": self.x,
                "y": self.y,
                "vx": math.cos(rad) * 13.5,
                "vy": -math.sin(rad) * 13.5,
                "angle": ang,
                "life": 42,
                "damage": 6.5,
                "radius": 3.2,
                "side": self.owner.side,
                "color": PURPLE,
                "shape": "bolt",
            })
            self.cooldown = 24
            sfx.play("rapid")

    def draw(self, surface):
        pygame.draw.circle(surface, PURPLE, (int(self.x), int(self.y)), 8)
        pygame.draw.circle(surface, WHITE, (int(self.x), int(self.y)), 4)


class ArenaHazards:
    """Periodic dynamic map hazards: Black Hole, Linked Wormholes, Ion Nebula."""
    def __init__(self):
        self.active_kind = None
        self.timer = 0
        self.cooldown = 360
        self.pos1 = (WIDTH // 2, HEIGHT // 2)
        self.pos2 = (WIDTH // 2, HEIGHT // 2)
        self.pulse = 0.0
        self.warp_lock = {}

    def reset(self):
        self.active_kind = None
        self.timer = 0
        self.cooldown = 360
        self.warp_lock.clear()

    def update(self, ships, bullets, missiles, arena_mode, fx, sfx):
        self.pulse += 0.08
        for k in list(self.warp_lock.keys()):
            self.warp_lock[k] -= 1
            if self.warp_lock[k] <= 0:
                del self.warp_lock[k]

        if not self.active_kind:
            self.cooldown -= 1
            if self.cooldown <= 0:
                self.active_kind = random.choice(["black_hole", "wormholes", "ion_nebula"])
                self.timer = 480
                if self.active_kind == "black_hole":
                    self.pos1 = (WIDTH // 2 + random.randint(-120, 120), HEIGHT // 2 + random.randint(-80, 80))
                    fx.add_text(self.pos1[0], self.pos1[1] - 30, "GRAVITY SINGULARITY!", PURPLE)
                elif self.active_kind == "wormholes":
                    self.pos1 = (random.randint(200, 440), random.randint(180, HEIGHT - 150))
                    self.pos2 = (random.randint(WIDTH - 440, WIDTH - 200), random.randint(180, HEIGHT - 150))
                    fx.add_text(WIDTH // 2, 140, "WORMHOLES OPENED!", CYAN)
                else:
                    self.pos1 = (WIDTH // 2 + random.randint(-140, 140), HEIGHT // 2 + random.randint(-80, 80))
                    fx.add_text(self.pos1[0], self.pos1[1] - 30, "ION NEBULA!", GREEN)
            return

        self.timer -= 1
        if self.timer <= 0:
            self.active_kind = None
            self.cooldown = random.randint(420, 620)
            return

        if self.active_kind == "black_hole":
            bx, by = self.pos1
            for obj in list(ships) + list(bullets) + list(missiles):
                ox = obj["x"] if isinstance(obj, dict) else obj.x
                oy = obj["y"] if isinstance(obj, dict) else obj.y
                dx, dy = wrapped_delta(ox, oy, bx, by, arena_mode)
                d = math.hypot(dx, dy)
                if 20 < d < 260:
                    pull = (260 - d) / 260.0 * 0.34
                    if isinstance(obj, dict):
                        obj["vx"] += (dx / d) * pull * 0.8
                        obj["vy"] += (dy / d) * pull * 0.8
                    else:
                        obj.vx += (dx / d) * pull
                        obj.vy += (dy / d) * pull

        elif self.active_kind == "wormholes":
            for s in ships:
                sid = id(s)
                if sid in self.warp_lock:
                    continue
                if math.hypot(s.x - self.pos1[0], s.y - self.pos1[1]) < 32:
                    s.x, s.y = float(self.pos2[0]), float(self.pos2[1])
                    self.warp_lock[sid] = 45
                    s.trail.clear()
                    fx.add_shockwave(s.x, s.y, ORANGE, 75)
                    sfx.play("warp")
                elif math.hypot(s.x - self.pos2[0], s.y - self.pos2[1]) < 32:
                    s.x, s.y = float(self.pos1[0]), float(self.pos1[1])
                    self.warp_lock[sid] = 45
                    s.trail.clear()
                    fx.add_shockwave(s.x, s.y, CYAN, 75)
                    sfx.play("warp")

        elif self.active_kind == "ion_nebula":
            nx, ny = self.pos1
            for s in ships:
                if math.hypot(s.x - nx, s.y - ny) < 115:
                    s.shield = min(s.max_shield, s.shield + 0.35)
                    if s.ability_cd > 0:
                        s.ability_cd = max(0, s.ability_cd - 1)

    def draw(self, surface):
        if not self.active_kind:
            return
        if self.active_kind == "black_hole":
            bx, by = int(self.pos1[0]), int(self.pos1[1])
            r = 26 + int(math.sin(self.pulse * 1.4) * 3)
            pygame.draw.circle(surface, (10, 4, 22), (bx, by), r + 14)
            pygame.draw.circle(surface, PURPLE, (bx, by), r + 14, 2)
            pygame.draw.circle(surface, (0, 0, 0), (bx, by), r)
            pygame.draw.circle(surface, MAGENTA, (bx, by), r, 2)
        elif self.active_kind == "wormholes":
            for pos, col in ((self.pos1, CYAN), (self.pos2, ORANGE)):
                r = 26 + int(math.sin(self.pulse * 1.5) * 4)
                pygame.draw.circle(surface, (10, 16, 30), pos, r)
                pygame.draw.circle(surface, col, pos, r, 3)
                pygame.draw.circle(surface, WHITE, pos, max(4, r // 3), 1)
        elif self.active_kind == "ion_nebula":
            nx, ny = int(self.pos1[0]), int(self.pos1[1])
            s = pygame.Surface((240, 240), pygame.SRCALPHA)
            alpha = 48 + int(math.sin(self.pulse) * 14)
            pygame.draw.circle(s, (0, 255, 160, alpha), (120, 120), 115)
            pygame.draw.circle(s, (0, 255, 160, 130), (120, 120), 115, 2)
            surface.blit(s, (nx - 120, ny - 120))
class Spaceship:
    def __init__(self, ship_assets, x, y, image_key, side):
        cfg = SHIP_CONFIG[image_key]
        self.x = float(x)
        self.y = float(y)
        self.vx = 0.0
        self.vy = 0.0
        self.angle = 0.0 if side == "left" else 180.0
        self.image_key = image_key
        self.name = cfg["name"]
        self.high_img, self.flash_img, self.prev_img, self.hud_img = ship_assets[image_key]

        self.max_hp = float(cfg["max_hp"])
        self.max_shield = float(cfg["max_shield"])
        self.health = self.max_hp
        self.shield = self.max_shield
        self.speed = cfg["speed"]
        self.weapon_mode = cfg["weapon"]
        self.ability_name = cfg["ability"]
        self.accent_color = cfg["color"]
        self.side = side
        self.team_color = CYAN if side == "left" else MAGENTA

        self.radius = 28
        self.cooldown = 0
        self.ability_cd = 0
        self.ability_max_cd = 240
        self.missiles = 2
        self.max_missiles = 4
        self.missile_cd = 0
        self.overdrive_timer = 0
        self.drone_timer = 0
        self.drone = None
        self.invuln_timer = 0
        self.hit_flash = 0
        self.jam_timer = 0
        self.reflect_timer = 0
        self.thrusting = False
        self.trail = deque(maxlen=12)
        self.damage_dealt = 0
        self._shield_surf = pygame.Surface((86, 86), pygame.SRCALPHA)

    def hits_point(self, px, py, pr, arena_mode):
        return wrapped_dist(self.x, self.y, px, py, arena_mode) < (self.radius + pr)

    def take_damage(self, amount, fx, sfx, source_ship=None):
        if self.invuln_timer > 0 or self.health <= 0:
            return 0
        had_shield = self.shield > 0
        dmg = round(amount, 1)

        if self.shield > 0:
            absorbed = min(self.shield, amount)
            self.shield -= absorbed
            rem = amount - absorbed
            if rem > 0:
                self.health -= rem
            if had_shield and self.shield <= 0:
                fx.add_text(self.x, self.y - 24, "SHIELD DOWN!", ORANGE)
                fx.add_shockwave(self.x, self.y, self.team_color, 72)
                sfx.play("shield")
        else:
            self.health -= amount

        self.health = max(0.0, self.health)
        self.hit_flash = 4
        self.invuln_timer = 4
        if source_ship is not None:
            source_ship.damage_dealt += int(round(dmg))
        fx.add_text(self.x, self.y - 16, f"-{int(round(dmg))}", RED if not had_shield else CYAN)
        return dmg

    def activate_ability(self, bullets, enemies, fx, sfx, arena_mode):
        if self.ability_cd > 0:
            return
        self.ability_cd = self.ability_max_cd
        rad = math.radians(self.angle)
        sfx.play("ability")

        if self.ability_name == "Phase Dash":
            self.vx += math.cos(rad) * 15.8
            self.vy -= math.sin(rad) * 15.8
            self.invuln_timer = 26
            rot = pygame.transform.rotozoom(self.high_img, self.angle - 90, 0.5)
            for step in range(3):
                fx.add_afterimage(rot, self.x - math.cos(rad) * step * 18, self.y + math.sin(rad) * step * 18, self.accent_color)
            fx.add_particles(self.x, self.y, self.accent_color, 24, (2, 7.5))
            fx.add_shockwave(self.x, self.y, self.accent_color, 90)
            fx.trigger_shake(5)

        elif self.ability_name == "EMP Pulse":
            fx.add_shockwave(self.x, self.y, CYAN, 195)
            fx.add_particles(self.x, self.y, CYAN, 28, (2, 6.5))
            fx.trigger_shake(7, 2)
            for b in bullets[:]:
                if b["side"] != self.side and wrapped_dist(b["x"], b["y"], self.x, self.y, arena_mode) < 195:
                    fx.add_particles(b["x"], b["y"], CYAN, 4, (1, 3), life=12)
                    bullets.remove(b)
            for enemy in enemies:
                if enemy.health <= 0:
                    continue
                dx, dy = wrapped_delta(self.x, self.y, enemy.x, enemy.y, arena_mode)
                dist = math.hypot(dx, dy)
                if 0 < dist < 195:
                    enemy.vx += (dx / dist) * 9.0
                    enemy.vy += (dy / dist) * 9.0
                    enemy.jam_timer = 100
                    enemy.take_damage(14, fx, sfx, source_ship=self)
                    fx.add_text(enemy.x, enemy.y - 30, "EMP JAMMED!", CYAN)

        elif self.ability_name == "Aegis Overcharge":
            self.shield = min(self.max_shield, self.shield + 40)
            self.health = min(self.max_hp, self.health + 14)
            self.reflect_timer = 120
            fx.add_shockwave(self.x, self.y, GREEN, 115)
            fx.add_particles(self.x, self.y, GREEN, 22, (1.5, 5.0))
            fx.add_text(self.x, self.y - 26, "REFLECT SHIELD!", GREEN)

        elif self.ability_name == "Solar Nova":
            fx.add_shockwave(self.x, self.y, ORANGE, 145)
            fx.add_particles(self.x, self.y, ORANGE, 30, (2.5, 7.5))
            fx.trigger_shake(6, 2)
            for offset in range(0, 360, 30):
                b_ang = (self.angle + offset) % 360
                b_rad = math.radians(b_ang)
                bullets.append({
                    "x": self.x + math.cos(b_rad) * 30,
                    "y": self.y - math.sin(b_rad) * 30,
                    "vx": math.cos(b_rad) * 12.5,
                    "vy": -math.sin(b_rad) * 12.5,
                    "angle": b_ang,
                    "life": 44,
                    "damage": 10.5,
                    "radius": 4.8,
                    "side": self.side,
                    "color": ORANGE,
                    "shape": "orb",
                })

    def shoot_missile(self, missiles, enemies, fx, sfx, arena_mode):
        if self.missiles <= 0 or self.missile_cd > 0:
            return
        valid = [e for e in enemies if e.health > 0]
        target = min(valid, key=lambda e: wrapped_dist(self.x, self.y, e.x, e.y, arena_mode)) if valid else None
        rad = math.radians(self.angle)
        mx = self.x + math.cos(rad) * 34
        my = self.y - math.sin(rad) * 34
        missiles.append(HomingMissile(mx, my, self.angle, self.side, target, YELLOW if self.side == "left" else ORANGE))
        self.missiles -= 1
        self.missile_cd = 45
        fx.add_muzzle(mx, my, ORANGE, 11)
        sfx.play("missile")

    def grant_drone(self):
        self.drone_timer = 720
        if self.drone is None:
            self.drone = DefenseDrone(self)

    def move(self, thrust, brake, turn, arena_mode, fx):
        self.thrusting = bool(thrust)
        turn_rate = 4.2 if self.jam_timer > 0 else 5.8
        self.angle = (self.angle + turn * turn_rate) % 360
        rad = math.radians(self.angle)

        if thrust:
            accel = self.speed * (1.28 if self.overdrive_timer > 0 else 1.0) * (0.65 if self.jam_timer > 0 else 1.0)
            self.vx += math.cos(rad) * accel
            self.vy -= math.sin(rad) * accel
            fx.add_particles(
                self.x - math.cos(rad) * 26,
                self.y + math.sin(rad) * 26,
                YELLOW if self.overdrive_timer > 0 else ORANGE,
                2,
                speed_range=(1.2, 3.2),
                life=14,
                radius=2.2,
            )
        elif brake:
            self.vx *= 0.86
            self.vy *= 0.86
            self.vx -= math.cos(rad) * (self.speed * 0.28)
            self.vy += math.sin(rad) * (self.speed * 0.28)

        self.vx *= 0.945
        self.vy *= 0.945

        spd = math.hypot(self.vx, self.vy)
        max_spd = 13.5 if self.overdrive_timer > 0 else 11.0
        if spd > max_spd and self.invuln_timer < 15:
            scale = max_spd / spd
            self.vx *= scale
            self.vy *= scale

        self.x += self.vx
        self.y += self.vy

        if arena_mode == "warp":
            wrapped = False
            if self.x < 0:
                self.x += WIDTH
                wrapped = True
            elif self.x >= WIDTH:
                self.x -= WIDTH
                wrapped = True
            if self.y < 0:
                self.y += HEIGHT
                wrapped = True
            elif self.y >= HEIGHT:
                self.y -= HEIGHT
                wrapped = True
            if wrapped:
                self.trail.clear()
        else:
            if self.x < self.radius:
                self.x = self.radius
                self.vx = abs(self.vx) * 0.75
            elif self.x > WIDTH - self.radius:
                self.x = WIDTH - self.radius
                self.vx = -abs(self.vx) * 0.75
            if self.y < self.radius:
                self.y = self.radius
                self.vy = abs(self.vy) * 0.75
            elif self.y > HEIGHT - self.radius:
                self.y = HEIGHT - self.radius
                self.vy = -abs(self.vy) * 0.75

        self.trail.append((self.x - math.cos(rad) * 22, self.y + math.sin(rad) * 22))

        for attr in ("cooldown", "ability_cd", "missile_cd", "overdrive_timer", "invuln_timer", "hit_flash", "jam_timer", "reflect_timer"):
            val = getattr(self, attr)
            if val > 0:
                setattr(self, attr, val - 1)

        if self.drone_timer > 0:
            self.drone_timer -= 1
            if self.drone_timer == 0:
                self.drone = None

        if self.shield < self.max_shield and self.jam_timer <= 0:
            self.shield = min(self.max_shield, self.shield + 0.05)

    def _spawn_bullet(self, bullets, angle_deg, speed_mult=1.0, dmg=13.0, b_radius=4.0, offset_perp=0.0, shape="bolt"):
        rad = math.radians(angle_deg)
        rad_p = math.radians(angle_deg + 90)
        ox = math.cos(rad_p) * offset_perp
        oy = -math.sin(rad_p) * offset_perp
        bx = self.x + ox + math.cos(rad) * 32
        by = self.y + oy - math.sin(rad) * 32
        b_spd = 15.0 * speed_mult
        bvx = self.vx * 0.30 + math.cos(rad) * b_spd
        bvy = self.vy * 0.30 - math.sin(rad) * b_spd
        b_col = YELLOW if self.overdrive_timer > 0 else self.team_color
        bullets.append({
            "x": bx,
            "y": by,
            "vx": bvx,
            "vy": bvy,
            "angle": angle_deg,
            "life": 56,
            "damage": dmg * (1.25 if self.overdrive_timer > 0 else 1.0),
            "radius": b_radius,
            "side": self.side,
            "color": b_col,
            "shape": shape,
        })
        return bx, by, b_col

    def shoot(self, bullets, fx, sfx):
        if self.cooldown > 0:
            return
        if self.weapon_mode == "twin":
            bx1, by1, c = self._spawn_bullet(bullets, self.angle, dmg=9.5, b_radius=3.8, offset_perp=-6.5)
            bx2, by2, _ = self._spawn_bullet(bullets, self.angle, dmg=9.5, b_radius=3.8, offset_perp=6.5)
            fx.add_muzzle((bx1 + bx2) / 2, (by1 + by2) / 2, c, 8)
            cd = 11
            sfx.play("laser")
        elif self.weapon_mode == "spread":
            for sa in (-10, 0, 10):
                bx, by, c = self._spawn_bullet(bullets, self.angle + sa, speed_mult=0.95, dmg=8.2, b_radius=3.8, shape="tri")
            fx.add_muzzle(bx, by, c, 9)
            cd = 14
            sfx.play("laser")
        elif self.weapon_mode == "rapid":
            jitter = random.uniform(-1.6, 1.6)
            bx, by, c = self._spawn_bullet(bullets, self.angle + jitter, speed_mult=1.18, dmg=8.5, b_radius=3.4)
            fx.add_muzzle(bx, by, c, 6)
            cd = 7
            sfx.play("rapid", min_gap=0.045)
        else:
            bx, by, c = self._spawn_bullet(bullets, self.angle, speed_mult=1.08, dmg=18.5, b_radius=5.8, shape="orb")
            fx.add_muzzle(bx, by, c, 12)
            cd = 16
            sfx.play("heavy")

        if self.overdrive_timer > 0:
            cd = max(4, int(cd * 0.68))
        elif self.jam_timer > 0:
            cd = int(cd * 1.4)
        self.cooldown = cd

    def draw(self, surface, arena_mode):
        if len(self.trail) >= 2:
            pts = list(self.trail)
            for i in range(1, len(pts)):
                w = max(1, int(4 * (i / len(pts))))
                col = YELLOW if self.overdrive_timer > 0 else self.team_color
                pygame.draw.line(surface, col, pts[i - 1], pts[i], w)

        src = self.flash_img if self.hit_flash > 0 else self.high_img
        rotated_img = pygame.transform.rotozoom(src, self.angle - 90, 0.5)
        rad = math.radians(self.angle)

        for px, py in get_wrapped_positions(self.x, self.y, 44, arena_mode):
            if self.thrusting:
                flame_len = random.randint(14, 24)
                tip = (int(px - math.cos(rad) * (26 + flame_len)), int(py + math.sin(rad) * (26 + flame_len)))
                bl = (int(px - math.cos(rad) * 24 + math.sin(rad) * 6), int(py + math.sin(rad) * 24 + math.cos(rad) * 6))
                br = (int(px - math.cos(rad) * 24 - math.sin(rad) * 6), int(py + math.sin(rad) * 24 - math.cos(rad) * 6))
                pygame.draw.polygon(surface, YELLOW if self.overdrive_timer > 0 else ORANGE, [tip, bl, br])

            if self.invuln_timer > 0 and self.hit_flash == 0 and (self.invuln_timer // 2) % 2 == 0:
                temp = rotated_img.copy()
                temp.set_alpha(155)
                rect = temp.get_rect(center=(int(px), int(py)))
                surface.blit(temp, rect.topleft)
            else:
                rect = rotated_img.get_rect(center=(int(px), int(py)))
                surface.blit(rotated_img, rect.topleft)

            if self.shield > 0 or self.reflect_timer > 0:
                self._shield_surf.fill((0, 0, 0, 0))
                if self.reflect_timer > 0:
                    ring_col, s_alpha, thick = GREEN, 225, 3
                else:
                    ring_col = YELLOW if self.overdrive_timer > 0 else self.team_color
                    s_alpha = min(220, max(40, int(155 * (self.shield / max(1.0, self.max_shield)))))
                    thick = 2
                pygame.draw.circle(self._shield_surf, (*ring_col, s_alpha), (43, 43), 37, thick)
                surface.blit(self._shield_surf, (int(px - 43), int(py - 43)))

            if self.jam_timer > 0 and random.random() < 0.45:
                sx = int(px + random.randint(-20, 20))
                sy = int(py + random.randint(-20, 20))
                pygame.draw.line(surface, CYAN, (sx, sy), (sx + random.randint(-12, 12), sy + random.randint(-12, 12)), 2)

        if self.drone:
            self.drone.draw(surface)


class BossShip(Spaceship):
    """Giant Mothership Boss for Wave Survival every 5 waves."""
    def __init__(self, ship_assets, wave_num):
        key = "suyg-removebg-preview.png" if "suyg-removebg-preview.png" in ship_assets else next(iter(ship_assets))
        super().__init__(ship_assets, WIDTH // 2, 170, key, "right")
        self.name = f"MOTHERSHIP MK-{wave_num // 5}"
        self.max_hp = float(280 + wave_num * 45)
        self.max_shield = float(120 + wave_num * 20)
        self.health = self.max_hp
        self.shield = self.max_shield
        self.radius = 50
        self.team_color = RED
        self.phase_timer = 0
        self.spiral_ang = 0.0

    def update_boss(self, players, bullets, fx, sfx):
        self.phase_timer += 1
        self.spiral_ang = (self.spiral_ang + 14) % 360
        alive = [p for p in players if p.health > 0]
        if not alive:
            return
        target = min(alive, key=lambda p: math.hypot(p.x - self.x, p.y - self.y))
        dx = target.x - self.x
        dy = target.y - self.y
        desired = math.degrees(math.atan2(-dy, dx)) % 360
        diff = (desired - self.angle + 180) % 360 - 180
        self.angle = (self.angle + max(-2.6, min(2.6, diff))) % 360

        self.x = max(110, min(WIDTH - 110, self.x + math.sin(self.phase_timer * 0.025) * 2.8))
        self.y = max(145, min(260, self.y + math.cos(self.phase_timer * 0.03) * 1.4))

        for attr in ("cooldown", "hit_flash", "invuln_timer", "jam_timer"):
            v = getattr(self, attr)
            if v > 0:
                setattr(self, attr, v - 1)
        if self.shield < self.max_shield:
            self.shield = min(self.max_shield, self.shield + 0.08)

        if self.phase_timer % 18 == 0:
            for off in (-16, 0, 16):
                rad = math.radians(self.angle + off)
                bullets.append({
                    "x": self.x + math.cos(rad) * 48,
                    "y": self.y - math.sin(rad) * 48,
                    "vx": math.cos(rad) * 10.5,
                    "vy": -math.sin(rad) * 10.5,
                    "angle": self.angle + off,
                    "life": 80,
                    "damage": 12.0,
                    "radius": 5.2,
                    "side": "right",
                    "color": RED,
                    "shape": "orb",
                })
            sfx.play("laser")

        if self.phase_timer % 95 == 0:
            fx.add_shockwave(self.x, self.y, MAGENTA, 130)
            for a in range(0, 360, 30):
                rad = math.radians(a + self.spiral_ang)
                bullets.append({
                    "x": self.x + math.cos(rad) * 44,
                    "y": self.y - math.sin(rad) * 44,
                    "vx": math.cos(rad) * 7.8,
                    "vy": -math.sin(rad) * 7.8,
                    "angle": a + self.spiral_ang,
                    "life": 95,
                    "damage": 10.0,
                    "radius": 4.5,
                    "side": "right",
                    "color": MAGENTA,
                    "shape": "tri",
                })
            sfx.play("heavy")

    def draw(self, surface, arena_mode):
        src = self.flash_img if self.hit_flash > 0 else self.high_img
        rot = pygame.transform.rotozoom(src, self.angle - 90, 0.92)
        rect = rot.get_rect(center=(int(self.x), int(self.y)))
        surface.blit(rot, rect.topleft)
        if self.shield > 0:
            pygame.draw.circle(surface, RED, (int(self.x), int(self.y)), 58, 2)
