import math
import random
from collections import deque
import pygame
from config import (
    ARENA_W, ARENA_H, ROT_STEP, SHIP_CONFIG, UPGRADE_CONFIG, TRAILS_CONFIG,
    WHITE, CYAN, MAGENTA, GREEN, YELLOW, GOLD, GRAY, DARK_GRAY, ORANGE, RED, PURPLE,
)
from assets_loader import get_tinted_ship_pack, ensure_ship_rot_cache
from fx import wrapped_delta, wrapped_dist, get_wrapped_positions

_BOSS_ROT_CACHE = {}


def _boss_rots(hi_img, fl_img):
    key = (id(hi_img), id(fl_img), ROT_STEP)
    hit = _BOSS_ROT_CACHE.get(key)
    if hit and hit[0] is hi_img and hit[1] is fl_img:
        return hit[2], hit[3]
    if len(_BOSS_ROT_CACHE) > 8:
        _BOSS_ROT_CACHE.clear()
    r_hi = {d: pygame.transform.rotozoom(hi_img, d - 90, 0.92) for d in range(0, 360, ROT_STEP)}
    r_fl = {d: pygame.transform.rotozoom(fl_img, d - 90, 0.92) for d in range(0, 360, ROT_STEP)}
    _BOSS_ROT_CACHE[key] = (hi_img, fl_img, r_hi, r_fl)
    return r_hi, r_fl


class PowerUp:
    TYPES = ["shield", "repair", "overdrive", "missile", "drone", "chrono", "magnet", "nuke"]

    def __init__(self, fonts, x=None, y=None, kind=None):
        self.x = float(random.randint(130, ARENA_W - 130) if x is None else x)
        self.y = float(random.randint(155, ARENA_H - 110) if y is None else y)
        self.kind = kind if kind else random.choice(self.TYPES)
        self.radius = 18
        self.life = 660
        self.pulse = random.uniform(0, math.pi * 2)
        style = {
            "shield": (CYAN, "S"), "repair": (GREEN, "+"), "overdrive": (YELLOW, "OD"),
            "missile": (ORANGE, "M"), "drone": (PURPLE, "D"), "chrono": (CYAN, "T"),
            "magnet": (MAGENTA, "G"), "nuke": (RED, "N"),
        }
        self.color, label = style[self.kind]
        self.label_surf = fonts["small"].render(label, True, self.color)

    def update(self):
        self.life -= 1
        self.pulse += 0.1
        return self.life > 0

    def draw(self, surface, cam_x=0, cam_y=0):
        if self.life < 120 and (self.life // 6) % 2 == 0:
            return
        sx, sy = int(self.x - cam_x), int(self.y - cam_y)
        glow_r = self.radius + int(math.sin(self.pulse) * 3)
        pygame.draw.circle(surface, (14, 20, 38), (sx, sy), glow_r)
        pygame.draw.circle(surface, self.color, (sx, sy), glow_r, 2)
        surface.blit(self.label_surf, (sx - self.label_surf.get_width() // 2, sy - self.label_surf.get_height() // 2))


class AnimatedAsteroid:
    def __init__(self, ast_large, ast_small, x=None, y=None, size_tier="large", vx=None, vy=None):
        self.frames = ast_large if size_tier == "large" else ast_small
        self.size_tier = size_tier
        self.x = float(random.choice([random.randint(70, 310), random.randint(ARENA_W - 310, ARENA_W - 70)]) if x is None else x)
        self.y = float(random.randint(145, ARENA_H - 100) if y is None else y)
        ang = random.uniform(0, math.pi * 2)
        spd = random.uniform(0.9, 1.9) if size_tier == "large" else random.uniform(1.8, 3.0)
        self.vx = vx if vx is not None else math.cos(ang) * spd
        self.vy = vy if vy is not None else math.sin(ang) * spd
        self.radius = 38 if size_tier == "large" else 21
        self.hp = 36.0 if size_tier == "large" else 16.0
        self.frame_idx = random.uniform(0, 10)
        self.hit_flash = 0

    def hits_point(self, px, py, pr, arena_mode):
        return wrapped_dist(self.x, self.y, px, py, arena_mode) < (self.radius + pr)

    def update(self, arena_mode):
        self.x += self.vx
        self.y += self.vy
        if arena_mode == "warp":
            self.x %= ARENA_W
            self.y %= ARENA_H
        else:
            if self.x < self.radius:
                self.x, self.vx = self.radius, abs(self.vx)
            elif self.x > ARENA_W - self.radius:
                self.x, self.vx = ARENA_W - self.radius, -abs(self.vx)
            if self.y < self.radius:
                self.y, self.vy = self.radius, abs(self.vy)
            elif self.y > ARENA_H - self.radius:
                self.y, self.vy = ARENA_H - self.radius, -abs(self.vy)
        self.frame_idx += 0.35
        if self.hit_flash > 0:
            self.hit_flash -= 1

    def draw(self, surface, arena_mode, cam_x=0, cam_y=0):
        for px, py in get_wrapped_positions(self.x, self.y, self.radius + 6, arena_mode):
            sx, sy = int(px - cam_x), int(py - cam_y)
            if self.frames:
                frame = self.frames[int(self.frame_idx) % len(self.frames)]
                surface.blit(frame, frame.get_rect(center=(sx, sy)).topleft)
                if self.hit_flash > 0:
                    pygame.draw.circle(surface, WHITE, (sx, sy), self.radius, 2)
            else:
                pygame.draw.circle(surface, WHITE if self.hit_flash > 0 else GRAY, (sx, sy), self.radius)
                pygame.draw.circle(surface, DARK_GRAY, (sx, sy), self.radius, 2)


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
                a.x -= nx * ov; a.y -= ny * ov
                b.x += nx * ov; b.y += ny * ov
                dot = (a.vx - b.vx) * nx + (a.vy - b.vy) * ny
                if dot > 0:
                    a.vx -= dot * nx; a.vy -= dot * ny
                    b.vx += dot * nx; b.vy += dot * ny


class HomingMissile:
    def __init__(self, x, y, angle_deg, side, target_ship, color, owner_ship=None, damage=25.0):
        self.x, self.y = float(x), float(y)
        self.angle = angle_deg
        self.speed = 9.6
        self.side = side
        self.target = target_ship
        self.owner = owner_ship
        self.color = color
        self.radius = 7
        self.damage = float(damage)
        self.life = 175
        self.turn_speed = 5.0

    def update(self, arena_mode, fx):
        self.life -= 1
        if self.target and self.target.health > 0:
            dx, dy = wrapped_delta(self.x, self.y, self.target.x, self.target.y, arena_mode)
            desired = math.degrees(math.atan2(-dy, dx)) % 360
            diff = (desired - self.angle + 180) % 360 - 180
            self.angle = (self.angle + max(-self.turn_speed, min(self.turn_speed, diff))) % 360
        rad = math.radians(self.angle)
        self.x += math.cos(rad) * self.speed
        self.y -= math.sin(rad) * self.speed
        if arena_mode == "warp":
            self.x %= ARENA_W; self.y %= ARENA_H
        elif self.x < 0 or self.x > ARENA_W or self.y < 0 or self.y > ARENA_H:
            return False
        if self.life % 2 == 0:
            fx.add_particles(self.x - math.cos(rad) * 8, self.y + math.sin(rad) * 8, ORANGE, 1, (0.5, 1.5), 10, 2.2)
        return self.life > 0

    def draw(self, surface, cam_x=0, cam_y=0):
        sx, sy = self.x - cam_x, self.y - cam_y
        rad = math.radians(self.angle)
        tip = (int(sx + math.cos(rad) * 12), int(sy - math.sin(rad) * 12))
        tl = (int(sx + math.cos(rad + 2.4) * 8), int(sy - math.sin(rad + 2.4) * 8))
        tr = (int(sx + math.cos(rad - 2.4) * 8), int(sy - math.sin(rad - 2.4) * 8))
        pygame.draw.polygon(surface, self.color, [tip, tl, tr])
        pygame.draw.circle(surface, WHITE, tip, 3)


class DefenseDrone:
    def __init__(self, owner):
        self.owner = owner
        self.orbit_ang = 0.0
        self.x, self.y = owner.x + 52, owner.y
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
        if wrapped_dist(self.x, self.y, nearest.x, nearest.y, arena_mode) < 460:
            dx, dy = wrapped_delta(self.x, self.y, nearest.x, nearest.y, arena_mode)
            ang = math.degrees(math.atan2(-dy, dx)) % 360
            rad = math.radians(ang)
            bullets.append({"x": self.x, "y": self.y, "vx": math.cos(rad) * 13.5, "vy": -math.sin(rad) * 13.5, "angle": ang, "life": 42, "damage": 6.5, "radius": 3.2, "side": self.owner.side, "color": PURPLE, "shape": "bolt", "crit": False})
            self.cooldown = 24
            sfx.play("rapid")

    def draw(self, surface, cam_x=0, cam_y=0):
        sx, sy = int(self.x - cam_x), int(self.y - cam_y)
        pygame.draw.circle(surface, PURPLE, (sx, sy), 8)
        pygame.draw.circle(surface, WHITE, (sx, sy), 4)


class ArenaHazards:
    def __init__(self):
        self.active_kind = None
        self.timer, self.cooldown = 0, 360
        self.pos1 = (ARENA_W // 2, ARENA_H // 2)
        self.pos2 = (ARENA_W // 2, ARENA_H // 2)
        self.flare_y = ARENA_H // 2
        self.mines, self.pulse, self.warp_lock = [], 0.0, {}

    def reset(self):
        self.active_kind, self.timer, self.cooldown = None, 0, 360
        self.mines.clear(); self.warp_lock.clear()

    def update(self, ships, bullets, missiles, arena_mode, fx, sfx):
        self.pulse += 0.08
        for k in list(self.warp_lock.keys()):
            self.warp_lock[k] -= 1
            if self.warp_lock[k] <= 0:
                del self.warp_lock[k]
        if not self.active_kind:
            self.cooldown -= 1
            if self.cooldown <= 0:
                self.active_kind = random.choice(["black_hole", "wormholes", "ion_nebula", "solar_flare", "mines"])
                self.timer = 480
                if self.active_kind == "black_hole":
                    self.pos1 = (ARENA_W // 2 + random.randint(-120, 120), ARENA_H // 2 + random.randint(-80, 80))
                    fx.add_text(self.pos1[0], self.pos1[1] - 30, "GRAVITY SINGULARITY!", PURPLE)
                elif self.active_kind == "wormholes":
                    self.pos1 = (random.randint(200, 440), random.randint(180, ARENA_H - 150))
                    self.pos2 = (random.randint(ARENA_W - 440, ARENA_W - 200), random.randint(180, ARENA_H - 150))
                    fx.add_text(ARENA_W // 2, 140, "WORMHOLES OPENED!", CYAN)
                elif self.active_kind == "ion_nebula":
                    self.pos1 = (ARENA_W // 2 + random.randint(-140, 140), ARENA_H // 2 + random.randint(-80, 80))
                    fx.add_text(self.pos1[0], self.pos1[1] - 30, "ION NEBULA!", GREEN)
                elif self.active_kind == "solar_flare":
                    self.timer, self.flare_y = 155, random.randint(170, ARENA_H - 150)
                    fx.add_text(ARENA_W // 2, self.flare_y - 26, "SOLAR FLARE INCOMING!", ORANGE)
                elif self.active_kind == "mines":
                    self.timer = 540
                    self.mines = [[random.randint(240, ARENA_W - 240), random.randint(170, ARENA_H - 140), 45] for _ in range(3)]
                    fx.add_text(ARENA_W // 2, 145, "PROXIMITY MINES DEPLOYED!", RED)
            return
        self.timer -= 1
        if self.timer <= 0:
            self.active_kind = None; self.mines.clear(); self.cooldown = random.randint(420, 620)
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
                        obj["vx"] += (dx / d) * pull * 0.8; obj["vy"] += (dy / d) * pull * 0.8
                    else:
                        obj.vx += (dx / d) * pull; obj.vy += (dy / d) * pull
        elif self.active_kind == "wormholes":
            for s in ships:
                if id(s) in self.warp_lock:
                    continue
                for src, dst, col in ((self.pos1, self.pos2, ORANGE), (self.pos2, self.pos1, CYAN)):
                    if math.hypot(*wrapped_delta(src[0], src[1], s.x, s.y, arena_mode)) < 32:
                        s.x, s.y = float(dst[0]), float(dst[1])
                        self.warp_lock[id(s)] = 45; s.trail.clear()
                        fx.add_shockwave(s.x, s.y, col, 75); sfx.play("warp")
                        break
        elif self.active_kind == "ion_nebula":
            nx, ny = self.pos1
            for s in ships:
                if math.hypot(*wrapped_delta(nx, ny, s.x, s.y, arena_mode)) < 115:
                    s.shield = min(s.max_shield, s.shield + 0.35)
                    if s.ability_cd > 0:
                        s.ability_cd = max(0, s.ability_cd - 1)
        elif self.active_kind == "solar_flare" and self.timer <= 65:
            if self.timer == 65:
                sfx.play("heavy"); fx.trigger_shake(6)
            for s in ships:
                if s.health > 0 and abs(s.y - self.flare_y) < 42:
                    s.take_damage(0.65, fx, sfx, grant_invuln=False, show_text=(self.timer % 15 == 0))
                    s.vy += (1.2 if s.y >= self.flare_y else -1.2)
                    fx.add_particles(s.x, s.y, ORANGE, 2, (1, 3), life=10)
        elif self.active_kind == "mines":
            for m in self.mines[:]:
                if m[2] > 0:
                    m[2] -= 1; continue
                for s in ships:
                    mdx, mdy = wrapped_delta(m[0], m[1], s.x, s.y, arena_mode)
                    md = math.hypot(mdx, mdy)
                    if s.health > 0 and md < 62:
                        s.take_damage(20.0, fx, sfx)
                        d = md or 1.0
                        s.vx += (mdx / d) * 8.5; s.vy += (mdy / d) * 8.5
                        fx.add_shockwave(m[0], m[1], RED, 95); fx.add_particles(m[0], m[1], ORANGE, 22, (2, 6))
                        fx.trigger_shake(7, 2); sfx.play("explosion"); self.mines.remove(m)
                        break

    def draw(self, surface, cam_x=0, cam_y=0):
        if not self.active_kind:
            return
        if self.active_kind == "black_hole":
            bx, by = int(self.pos1[0] - cam_x), int(self.pos1[1] - cam_y)
            r = 26 + int(math.sin(self.pulse * 1.4) * 3)
            pygame.draw.circle(surface, (10, 4, 22), (bx, by), r + 14)
            pygame.draw.circle(surface, PURPLE, (bx, by), r + 14, 2)
            pygame.draw.circle(surface, (0, 0, 0), (bx, by), r)
            pygame.draw.circle(surface, MAGENTA, (bx, by), r, 2)
        elif self.active_kind == "wormholes":
            for pos, col in ((self.pos1, CYAN), (self.pos2, ORANGE)):
                sx, sy = int(pos[0] - cam_x), int(pos[1] - cam_y)
                r = 26 + int(math.sin(self.pulse * 1.5) * 4)
                pygame.draw.circle(surface, (10, 16, 30), (sx, sy), r)
                pygame.draw.circle(surface, col, (sx, sy), r, 3)
        elif self.active_kind == "ion_nebula":
            nx, ny = int(self.pos1[0] - cam_x), int(self.pos1[1] - cam_y)
            pygame.draw.circle(surface, (0, 120, 80), (nx, ny), 115, 2)
            pygame.draw.circle(surface, (0, 255, 160), (nx, ny), 96 + int(math.sin(self.pulse) * 6), 1)
        elif self.active_kind == "solar_flare":
            fy = int(self.flare_y - cam_y)
            if self.timer > 65 and (self.timer // 5) % 2 == 0:
                pygame.draw.line(surface, RED, (0, fy - 36), (ARENA_W, fy - 36), 2)
                pygame.draw.line(surface, RED, (0, fy + 36), (ARENA_W, fy + 36), 2)
            elif self.timer <= 65:
                pygame.draw.rect(surface, ORANGE, (0, fy - 36, ARENA_W, 72))
                pygame.draw.rect(surface, YELLOW, (0, fy - 14, ARENA_W, 28))
        elif self.active_kind == "mines":
            for mx, my, arm in self.mines:
                sx, sy = int(mx - cam_x), int(my - cam_y)
                col = GRAY if arm > 0 else (RED if int(self.pulse * 4) % 2 == 0 else ORANGE)
                pygame.draw.circle(surface, col, (sx, sy), 14, 2)
                pygame.draw.circle(surface, col, (sx, sy), 5)


class Spaceship:
    def __init__(self, ship_assets, x, y, image_key, side, upgrades=None, skin_id="default", trail_id="default"):
        cfg = SHIP_CONFIG.get(image_key, next(iter(SHIP_CONFIG.values())))
        upg, bon = upgrades or {}, UPGRADE_CONFIG["bonuses"]
        self.x, self.y, self.vx, self.vy = float(x), float(y), 0.0, 0.0
        self.angle = 0.0 if side == "left" else 180.0
        self.image_key, self.name = image_key, cfg["name"]
        pack = ensure_ship_rot_cache(get_tinted_ship_pack(ship_assets, image_key, skin_id))
        self.high_img, self.flash_img, self.prev_img, self.hud_img, self.rot_hi, self.rot_fl = pack
        self.trail_id = trail_id
        self.max_hp = float(cfg["max_hp"] + upg.get("hp", 0) * bon["hp"])
        self.max_shield = float(cfg["max_shield"] + upg.get("shield", 0) * bon["shield"])
        self.health, self.shield = self.max_hp, self.max_shield
        self.speed = cfg["speed"] + upg.get("speed", 0) * bon["speed"]
        self.weapon_mode, self.ability_name, self.accent_color = cfg["weapon"], cfg["ability"], cfg["color"]
        self.bullet_color = cfg.get("bullet_color", cfg["color"])
        self.muzzles = cfg.get("muzzles", [(30, -6, 1.0), (30, 6, 1.0)])
        self.thrusters = cfg.get("thrusters", [(-26, 0, 6, ORANGE)])
        self.radius = int(cfg.get("radius", 28))
        self.side, self.team_color = side, (CYAN if side == "left" else MAGENTA)
        self.cooldown, self.ability_cd, self.ability_max_cd = 0, 0, max(120, 240 - upg.get("cd", 0) * bon["cd"])
        self.missiles, self.max_missiles, self.missile_cd = 2, 4, 0
        self.overdrive_timer, self.overdrive_charge = 0, 0.0
        self.perks, self.drone_timer, self.drone = {}, 0, None
        self.invuln_timer = self.hit_flash = self.jam_timer = self.reflect_timer = self.chrono_timer = self.magnet_timer = 0
        self.thrusting, self.damage_dealt = False, 0
        self.trail = deque(maxlen=14)
        self._shield_surf = pygame.Surface((96, 96), pygame.SRCALPHA)

    def _hardpoint_pos(self, fwd, side_off):
        rad, rad_p = math.radians(self.angle), math.radians(self.angle + 90)
        return (self.x + math.cos(rad) * fwd + math.cos(rad_p) * side_off,
                self.y - math.sin(rad) * fwd - math.sin(rad_p) * side_off)

    def hits_point(self, px, py, pr, arena_mode):
        return wrapped_dist(self.x, self.y, px, py, arena_mode) < (self.radius + pr)

    def charge_overdrive(self, dmg, fx, sfx):
        if self.overdrive_timer > 0:
            return
        mult = 1.45 if self.perks.get("overdrive_boost") else 1.0
        self.overdrive_charge = min(100.0, self.overdrive_charge + dmg * 0.85 * mult)
        if self.overdrive_charge >= 100.0:
            self.overdrive_charge, self.overdrive_timer = 0.0, 360
            fx.add_shockwave(self.x, self.y, GOLD, 150)
            fx.add_particles(self.x, self.y, GOLD, 26, (2, 7))
            fx.add_text(self.x, self.y - 34, "HYPER OVERDRIVE!", GOLD)
            sfx.play("ability")

    def on_enemy_destroyed(self, fx):
        vamp = self.perks.get("vampiric", 0)
        if vamp > 0 and self.health > 0:
            heal = 14.0 * vamp
            self.health = min(self.max_hp, self.health + heal)
            fx.add_text(self.x, self.y - 26, f"+{int(heal)} VAMP", GREEN)

    def take_damage(self, amount, fx, sfx, source_ship=None, grant_invuln=True, is_crit=False, show_text=True):
        if self.invuln_timer > 0 or self.health <= 0:
            return 0
        had_shield = self.shield > 0
        dmg = round(amount, 1)
        if self.shield > 0:
            absorbed = min(self.shield, amount)
            self.shield -= absorbed
            if amount - absorbed > 0:
                self.health -= (amount - absorbed)
            if had_shield and self.shield <= 0:
                fx.add_text(self.x, self.y - 24, "SHIELD DOWN!", ORANGE)
                fx.add_shockwave(self.x, self.y, self.team_color, 72)
                sfx.play("shield")
        else:
            self.health -= amount
        self.health, self.hit_flash = max(0.0, self.health), 4
        if grant_invuln:
            self.invuln_timer = 4
        if source_ship is not None:
            source_ship.damage_dealt += int(round(dmg))
            source_ship.charge_overdrive(dmg, fx, sfx)
            siphon = source_ship.perks.get("shield_siphon", 0)
            if siphon > 0:
                source_ship.shield = min(source_ship.max_shield, source_ship.shield + 3.0 * siphon)
        if is_crit:
            fx.add_crit_text(self.x, self.y, dmg)
        elif show_text:
            fx.add_text(self.x, self.y - 16, f"-{int(round(dmg))}", RED if not had_shield else CYAN)
        return dmg

    def activate_ability(self, bullets, enemies, fx, sfx, arena_mode, missiles=None):
        if self.ability_cd > 0:
            return
        self.ability_cd = self.ability_max_cd
        rad = math.radians(self.angle)
        sfx.play("ability")
        ab = self.ability_name
        if ab == "Phase Dash":
            self.vx += math.cos(rad) * 16.0; self.vy -= math.sin(rad) * 16.0; self.invuln_timer = 26
            rot = self.rot_hi[int(round(self.angle / float(ROT_STEP)) * ROT_STEP) % 360]
            for st in range(3):
                fx.add_afterimage(rot, self.x - math.cos(rad) * st * 18, self.y + math.sin(rad) * st * 18, self.accent_color)
            fx.add_particles(self.x, self.y, self.accent_color, 24, (2, 7.5))
            fx.add_shockwave(self.x, self.y, self.accent_color, 95); fx.trigger_shake(5)
        elif ab == "EMP Pulse":
            fx.add_shockwave(self.x, self.y, CYAN, 200); fx.add_particles(self.x, self.y, CYAN, 28, (2, 6.5)); fx.trigger_shake(7, 2)
            for b in bullets[:]:
                if b["side"] != self.side and wrapped_dist(b["x"], b["y"], self.x, self.y, arena_mode) < 200:
                    bullets.remove(b)
            for en in enemies:
                if en.health <= 0:
                    continue
                dx, dy = wrapped_delta(self.x, self.y, en.x, en.y, arena_mode)
                d = math.hypot(dx, dy)
                if 0 < d < 200:
                    en.vx += (dx / d) * 9.0; en.vy += (dy / d) * 9.0; en.jam_timer = 105
                    en.take_damage(14, fx, sfx, source_ship=self, grant_invuln=False)
                    fx.add_text(en.x, en.y - 30, "EMP JAMMED!", CYAN)
        elif ab == "Aegis Overcharge":
            self.shield = min(self.max_shield, self.shield + 45); self.health = min(self.max_hp, self.health + 16)
            self.reflect_timer = 130
            fx.add_shockwave(self.x, self.y, GREEN, 120); fx.add_particles(self.x, self.y, GREEN, 22, (1.5, 5.0))
            fx.add_text(self.x, self.y - 26, "REFLECT SHIELD!", GREEN)
        elif ab == "Solar Nova":
            fx.add_shockwave(self.x, self.y, ORANGE, 150); fx.add_particles(self.x, self.y, ORANGE, 30, (2.5, 7.5)); fx.trigger_shake(6, 2)
            for off in range(0, 360, 30):
                self._spawn_bullet(bullets, self.angle + off, 0.9, 11.0, 5.0, 28, 0, "orb", ORANGE)
        elif ab == "Hyper Rail":
            fx.add_shockwave(self.x, self.y, CYAN, 110); fx.trigger_shake(6, 2)
            self.vx += math.cos(rad) * 5.0; self.vy -= math.sin(rad) * 5.0
            for sp in (-4, 0, 4):
                self._spawn_bullet(bullets, self.angle + sp, 1.85, 13.5, 5.2, 36, 0, "rail", (150, 245, 255))
            fx.add_text(self.x, self.y - 26, "HYPER RAIL!", CYAN)
        elif ab == "Missile Salvo":
            fx.add_shockwave(self.x, self.y, self.accent_color, 115); fx.trigger_shake(5, 2)
            valid = [e for e in enemies if e.health > 0]
            if missiles is not None and valid:
                for off in (-22, 0, 22):
                    tgt = min(valid, key=lambda e: wrapped_dist(self.x, self.y, e.x, e.y, arena_mode))
                    missiles.append(HomingMissile(self.x, self.y, (self.angle + off) % 360, self.side, tgt, self.accent_color, self, damage=16.0))
            else:
                for off in (-18, -6, 6, 18):
                    self._spawn_bullet(bullets, self.angle + off, 1.15, 11.0, 4.8, 28, 0, "orb", self.accent_color)
            fx.add_text(self.x, self.y - 26, "MICRO SALVO!", self.accent_color)
        elif ab == "Void Singularity":
            fx.add_shockwave(self.x, self.y, PURPLE, 215); fx.add_particles(self.x, self.y, MAGENTA, 28, (2, 6)); fx.trigger_shake(7, 2)
            for b in bullets[:]:
                if b["side"] != self.side and wrapped_dist(b["x"], b["y"], self.x, self.y, arena_mode) < 215:
                    bullets.remove(b)
            for en in enemies:
                if en.health <= 0:
                    continue
                dx, dy = wrapped_delta(en.x, en.y, self.x, self.y, arena_mode)
                d = math.hypot(dx, dy)
                if 20 < d < 240:
                    en.vx += (dx / d) * 8.5; en.vy += (dy / d) * 8.5; en.jam_timer = 85
                    en.take_damage(16, fx, sfx, source_ship=self, grant_invuln=False)
                    fx.add_text(en.x, en.y - 28, "VOID PULL!", PURPLE)
        else:
            self.overdrive_timer = max(self.overdrive_timer, 150)
            self.vx += math.cos(rad) * 10.5; self.vy -= math.sin(rad) * 10.5
            for off in (-145, -165, 165, 145):
                self._spawn_bullet(bullets, self.angle + off, 0.85, 9.0, 4.5, 10, 0, "orb", ORANGE)
            fx.add_shockwave(self.x, self.y, GOLD, 110); fx.add_text(self.x, self.y - 26, "AFTERBURNER BLITZ!", GOLD)

    def shoot_missile(self, missiles, enemies, fx, sfx, arena_mode):
        if self.missiles <= 0 or self.missile_cd > 0:
            return
        valid = [e for e in enemies if e.health > 0]
        target = min(valid, key=lambda e: wrapped_dist(self.x, self.y, e.x, e.y, arena_mode)) if valid else None
        mx, my = self._hardpoint_pos(32, 0)
        missiles.append(HomingMissile(mx, my, self.angle, self.side, target, YELLOW if self.side == "left" else ORANGE, owner_ship=self))
        self.missiles -= 1; self.missile_cd = 45
        fx.add_muzzle(mx, my, ORANGE, 11); sfx.play("missile")

    def grant_drone(self):
        self.drone_timer = 720
        if self.drone is None:
            self.drone = DefenseDrone(self)

    def move(self, thrust, brake, turn, arena_mode, fx):
        slow = 0.5 if self.chrono_timer > 0 else 1.0
        thrust_amt = float(thrust) if isinstance(thrust, (int, float)) else (1.0 if thrust else 0.0)
        self.thrusting = thrust_amt > 0.15
        self.angle = (self.angle + turn * (4.5 if self.jam_timer > 0 else 6.2) * slow) % 360
        rad = math.radians(self.angle)
        if self.thrusting:
            accel = self.speed * thrust_amt * (1.28 if self.overdrive_timer > 0 else 1.0) * (0.65 if self.jam_timer > 0 else 1.0)
            self.vx += math.cos(rad) * accel; self.vy -= math.sin(rad) * accel
            for back_o, side_o, _, tcol in self.thrusters[:2]:
                tx, ty = self._hardpoint_pos(back_o, side_o)
                fx.add_particles(tx, ty, GOLD if self.overdrive_timer > 0 else tcol, 1, (1.0, 2.8), 12, 2.2)
        elif brake:
            self.vx = self.vx * 0.86 - math.cos(rad) * (self.speed * 0.28)
            self.vy = self.vy * 0.86 + math.sin(rad) * (self.speed * 0.28)
        self.vx *= 0.945; self.vy *= 0.945
        spd = math.hypot(self.vx, self.vy)
        max_spd = 13.5 if self.overdrive_timer > 0 else 11.0
        if spd > max_spd and self.invuln_timer < 15:
            self.vx *= max_spd / spd; self.vy *= max_spd / spd
        self.x += self.vx * slow; self.y += self.vy * slow
        if arena_mode == "warp":
            wrapped = False
            if self.x < 0: self.x += ARENA_W; wrapped = True
            elif self.x >= ARENA_W: self.x -= ARENA_W; wrapped = True
            if self.y < 0: self.y += ARENA_H; wrapped = True
            elif self.y >= ARENA_H: self.y -= ARENA_H; wrapped = True
            if wrapped: self.trail.clear()
        else:
            if self.x < self.radius: self.x, self.vx = self.radius, abs(self.vx) * 0.75
            elif self.x > ARENA_W - self.radius: self.x, self.vx = ARENA_W - self.radius, -abs(self.vx) * 0.75
            if self.y < self.radius: self.y, self.vy = self.radius, abs(self.vy) * 0.75
            elif self.y > ARENA_H - self.radius: self.y, self.vy = ARENA_H - self.radius, -abs(self.vy) * 0.75
        self.trail.append(self._hardpoint_pos(self.thrusters[0][0] + 4, 0))
        for attr in ("cooldown", "ability_cd", "missile_cd", "overdrive_timer", "invuln_timer", "hit_flash", "jam_timer", "reflect_timer", "chrono_timer", "magnet_timer"):
            v = getattr(self, attr)
            if v > 0: setattr(self, attr, v - 1)
        if self.drone_timer > 0:
            self.drone_timer -= 1
            if self.drone_timer == 0: self.drone = None
        if self.shield < self.max_shield and self.jam_timer <= 0:
            self.shield = min(self.max_shield, self.shield + 0.05)

    def _spawn_bullet(self, bullets, angle_deg, speed_mult=1.0, dmg=13.0, b_radius=4.0, fwd_off=30.0, side_off=0.0, shape="bolt", custom_col=None):
        bx, by = self._hardpoint_pos(fwd_off, side_off)
        rad = math.radians(angle_deg)
        crit_lv = self.perks.get("crit_core", 0)
        is_crit = (crit_lv > 0) and (random.random() < min(0.65, 0.22 * crit_lv))
        final_dmg = dmg * (1.25 if self.overdrive_timer > 0 else 1.0) * (2.0 if is_crit else 1.0)
        base_col = custom_col or (self.bullet_color if self.side == "left" else self.team_color)
        b_col = GOLD if (is_crit or self.overdrive_timer > 0) else base_col
        bullets.append({"x": bx, "y": by, "vx": self.vx * 0.30 + math.cos(rad) * 15.0 * speed_mult, "vy": self.vy * 0.30 - math.sin(rad) * 15.0 * speed_mult, "angle": angle_deg, "life": 56, "damage": final_dmg, "radius": b_radius + (1.2 if is_crit else 0.0), "side": self.side, "color": b_col, "shape": shape, "crit": is_crit})
        return bx, by, b_col

    def shoot(self, bullets, fx, sfx):
        if self.cooldown > 0:
            return
        mz = self.muzzles or [(30, 0, 1.0)]
        if self.weapon_mode == "twin":
            base_d = 18.5 / max(1, len(mz))
            for fwd, side_o, sc in mz:
                bx, by, c = self._spawn_bullet(bullets, self.angle, 1.02, base_d * sc, 3.8, fwd, side_o, "bolt")
            fx.add_muzzle(bx, by, c, 8); cd = 11; sfx.play("laser")
        elif self.weapon_mode == "spread":
            angs = (-11, 0, 11) if len(mz) < 3 else (0,)
            for i, (fwd, side_o, sc) in enumerate(mz):
                for a_off in angs:
                    sp_off = a_off if len(angs) > 1 else ((-9 if side_o < -5 else (9 if side_o > 5 else 0)))
                    bx, by, c = self._spawn_bullet(bullets, self.angle + sp_off, 0.96, 8.2 * sc, 3.9, fwd, side_o, "tri")
            fx.add_muzzle(bx, by, c, 9); cd = 14; sfx.play("laser")
        elif self.weapon_mode == "rapid":
            base_d = 9.0 / max(1, len(mz) * 0.6)
            for fwd, side_o, sc in mz:
                bx, by, c = self._spawn_bullet(bullets, self.angle + random.uniform(-1.5, 1.5), 1.18, base_d * sc, 3.3, fwd, side_o, "bolt")
            fx.add_muzzle(bx, by, c, 6); cd = 7; sfx.play("rapid", min_gap=0.045)
        else:
            for i, (fwd, side_o, sc) in enumerate(mz):
                bx, by, c = self._spawn_bullet(bullets, self.angle, 1.10 if i == 0 else 1.0, (17.5 if i == 0 else 6.5) * sc, 5.8 if i == 0 else 3.4, fwd, side_o, "orb" if i == 0 else "bolt")
            fx.add_muzzle(bx, by, c, 12); cd = 16; sfx.play("heavy")

        splits = self.perks.get("split_shot", 0)
        for sp in range(1, min(3, splits) + 1):
            sgn = 1 if sp % 2 == 1 else -1
            self._spawn_bullet(bullets, self.angle + sgn * (6.5 * ((sp + 1) // 2)), 1.0, 7.5, 3.4, 28, 0, "bolt")
        rapid_lv = self.perks.get("rapid_core", 0)
        if rapid_lv > 0: cd = max(4, int(cd * (0.82 ** rapid_lv)))
        if self.overdrive_timer > 0: cd = max(4, int(cd * 0.68))
        elif self.jam_timer > 0: cd = int(cd * 1.4)
        self.cooldown = cd

    def _get_trail_color(self, idx):
        if self.overdrive_timer > 0: return GOLD
        c = TRAILS_CONFIG.get(self.trail_id, {}).get("color")
        if c == "rainbow": return (CYAN, GREEN, YELLOW, ORANGE, MAGENTA, PURPLE)[idx % 6]
        return c if c else self.team_color

    def draw(self, surface, arena_mode, cam_x=0, cam_y=0):
        if len(self.trail) >= 2:
            pts = [(int(tx - cam_x), int(ty - cam_y)) for tx, ty in self.trail]
            for i in range(1, len(pts)):
                pygame.draw.line(surface, self._get_trail_color(i), pts[i - 1], pts[i], max(1, int(4 * (i / len(pts)))))
        cache = self.rot_fl if self.hit_flash > 0 else self.rot_hi
        rotated_img = cache[int(round(self.angle / float(ROT_STEP)) * ROT_STEP) % 360]
        rad, rad_p = math.radians(self.angle), math.radians(self.angle + 90)
        for px, py in get_wrapped_positions(self.x, self.y, 48, arena_mode):
            sx, sy = px - cam_x, py - cam_y
            if self.overdrive_timer > 0:
                pygame.draw.circle(surface, GOLD, (int(sx), int(sy)), self.radius + 14, 2)
            if self.thrusting:
                for back_o, side_o, sz, tcol in self.thrusters:
                    nx = sx + math.cos(rad) * back_o + math.cos(rad_p) * side_o
                    ny = sy - math.sin(rad) * back_o - math.sin(rad_p) * side_o
                    fl = random.randint(10, 18) + sz
                    tip = (int(nx - math.cos(rad) * fl), int(ny + math.sin(rad) * fl))
                    bl = (int(nx + math.cos(rad_p) * sz), int(ny - math.sin(rad_p) * sz))
                    br = (int(nx - math.cos(rad_p) * sz), int(ny + math.sin(rad_p) * sz))
                    pygame.draw.polygon(surface, GOLD if self.overdrive_timer > 0 else tcol, [tip, bl, br])
            if self.invuln_timer > 0 and self.hit_flash == 0 and (self.invuln_timer // 2) % 2 == 0:
                temp = rotated_img.copy(); temp.set_alpha(155)
                surface.blit(temp, temp.get_rect(center=(int(sx), int(sy))).topleft)
            else:
                surface.blit(rotated_img, rotated_img.get_rect(center=(int(sx), int(sy))).topleft)
            if self.shield > 0 or self.reflect_timer > 0:
                self._shield_surf.fill((0, 0, 0, 0))
                ring_col = GREEN if self.reflect_timer > 0 else (GOLD if self.overdrive_timer > 0 else self.team_color)
                s_alpha = 225 if self.reflect_timer > 0 else min(220, max(40, int(155 * (self.shield / max(1.0, self.max_shield)))))
                pygame.draw.circle(self._shield_surf, (*ring_col, s_alpha), (48, 48), self.radius + 9, 3 if self.reflect_timer > 0 else 2)
                surface.blit(self._shield_surf, (int(sx - 48), int(sy - 48)))
        if self.drone:
            self.drone.draw(surface, cam_x, cam_y)


class BossShip(Spaceship):
    def __init__(self, ship_assets, wave_num):
        key = "suyg-removebg-preview.png" if "suyg-removebg-preview.png" in ship_assets else next(iter(ship_assets))
        super().__init__(ship_assets, ARENA_W // 2, 170, key, "right")
        self.name = f"MOTHERSHIP MK-{max(1, wave_num // 5)}"
        self.max_hp = float(300 + wave_num * 50)
        self.max_shield = float(130 + wave_num * 22)
        self.health, self.shield = self.max_hp, self.max_shield
        self.radius, self.team_color = 52, RED
        self.phase_timer, self.spiral_ang, self.boss_phase = 0, 0.0, 1
        self.boss_rot_hi, self.boss_rot_fl = _boss_rots(self.high_img, self.flash_img)

    def update_boss(self, players, bullets, fx, sfx):
        hp_pct = self.health / max(1.0, self.max_hp)
        if hp_pct <= 0.30 and self.boss_phase < 3:
            self.boss_phase = 3; self.shield = min(self.max_shield, self.shield + 65)
            fx.add_shockwave(self.x, self.y, RED, 200); fx.add_text(self.x, self.y - 46, "PHASE 3: CRITICAL FURY!", RED); sfx.play("boss")
        elif hp_pct <= 0.65 and self.boss_phase < 2:
            self.boss_phase = 2; fx.add_shockwave(self.x, self.y, ORANGE, 160); fx.add_text(self.x, self.y - 46, "PHASE 2: OVERCLOCK!", ORANGE); sfx.play("boss")
        slow = 0.5 if self.chrono_timer > 0 else 1.0
        spd_mult = 1.0 + (self.boss_phase - 1) * 0.28
        self.phase_timer += 1; self.spiral_ang = (self.spiral_ang + (14 + self.boss_phase * 4) * slow) % 360
        alive = [p for p in players if p.health > 0]
        if not alive: return
        target = min(alive, key=lambda p: math.hypot(p.x - self.x, p.y - self.y))
        desired = math.degrees(math.atan2(-(target.y - self.y), target.x - self.x)) % 360
        diff = (desired - self.angle + 180) % 360 - 180
        self.angle = (self.angle + max(-2.8 * slow, min(2.8 * slow, diff))) % 360
        self.x = max(110, min(ARENA_W - 110, self.x + math.sin(self.phase_timer * 0.025 * spd_mult) * 2.9 * slow))
        self.y = max(145, min(260, self.y + math.cos(self.phase_timer * 0.03 * spd_mult) * 1.5 * slow))
        for attr in ("cooldown", "hit_flash", "invuln_timer", "jam_timer", "chrono_timer"):
            v = getattr(self, attr)
            if v > 0: setattr(self, attr, v - 1)
        if self.shield < self.max_shield:
            self.shield = min(self.max_shield, self.shield + 0.09)
        if self.phase_timer % max(10, int((20 - self.boss_phase * 3) / slow)) == 0:
            spread = (-24, -12, 0, 12, 24) if self.boss_phase >= 2 else (-16, 0, 16)
            for off in spread:
                rad = math.radians(self.angle + off)
                bullets.append({"x": self.x + math.cos(rad) * 48, "y": self.y - math.sin(rad) * 48, "vx": math.cos(rad) * 10.5 * slow, "vy": -math.sin(rad) * 10.5 * slow, "angle": self.angle + off, "life": 80, "damage": 12.0, "radius": 5.2, "side": "right", "color": RED, "shape": "orb", "crit": False})
            sfx.play("laser")
        if self.phase_timer % (65 if self.boss_phase == 3 else 95) == 0:
            fx.add_shockwave(self.x, self.y, MAGENTA, 130)
            for a in range(0, 360, 24 if self.boss_phase == 3 else 30):
                rad = math.radians(a + self.spiral_ang)
                bullets.append({"x": self.x + math.cos(rad) * 44, "y": self.y - math.sin(rad) * 44, "vx": math.cos(rad) * 8.0 * slow, "vy": -math.sin(rad) * 8.0 * slow, "angle": a + self.spiral_ang, "life": 95, "damage": 10.0, "radius": 4.5, "side": "right", "color": MAGENTA, "shape": "tri", "crit": False})
            sfx.play("heavy")

    def draw(self, surface, arena_mode, cam_x=0, cam_y=0):
        sx, sy = int(self.x - cam_x), int(self.y - cam_y)
        cache = self.boss_rot_fl if self.hit_flash > 0 else self.boss_rot_hi
        rot = cache[int(round(self.angle / float(ROT_STEP)) * ROT_STEP) % 360]
        surface.blit(rot, rot.get_rect(center=(sx, sy)).topleft)
        if self.shield > 0 or self.boss_phase >= 2:
            ring_col = GOLD if self.boss_phase == 3 else (ORANGE if self.boss_phase == 2 else RED)
            pygame.draw.circle(surface, ring_col, (sx, sy), 60, 3 if self.boss_phase >= 2 else 2)
