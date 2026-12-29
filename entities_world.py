import math
import random
import pygame
from config import ARENA_W, ARENA_H, ROT_STEP, WHITE, CYAN, MAGENTA, GREEN, YELLOW, GOLD, GRAY, DARK_GRAY, ORANGE, RED, PURPLE
from fx import wrapped_delta, wrapped_dist, get_wrapped_positions, _get_glow


class PowerUp:
    TYPES = ["shield", "repair", "overdrive", "missile", "drone", "chrono", "magnet", "nuke"]

    def __init__(self, fonts, x=None, y=None, kind=None, ui_icons=None):
        self.x = float(random.randint(110, ARENA_W - 110) if x is None else x)
        self.y = float(random.randint(120, ARENA_H - 90) if y is None else y)
        self.kind = kind if kind else random.choice(self.TYPES)
        self.radius, self.life, self.pulse = 19, 640, random.uniform(0, math.pi * 2)
        style = {"shield": (CYAN, "S"), "repair": (GREEN, "+"), "overdrive": (YELLOW, "OD"), "missile": (ORANGE, "M"),
                 "drone": (PURPLE, "D"), "chrono": (CYAN, "T"), "magnet": (MAGENTA, "G"), "nuke": (RED, "N")}
        self.color, label = style[self.kind]
        self.label_surf = fonts["small"].render(label, True, self.color)
        raw_ic = ui_icons.get(f"pu_{self.kind}") if ui_icons else None
        self.icon_surf = pygame.transform.smoothscale(raw_ic, (30, 30)) if raw_ic else None

    def update(self):
        self.life -= 1
        self.pulse += 0.1
        return self.life > 0

    def draw(self, surface, cam_x=0, cam_y=0):
        if self.life < 120 and (self.life // 6) % 2 == 0:
            return
        sx, sy = int(self.x - cam_x), int(self.y - cam_y)
        r = self.radius + int(math.sin(self.pulse) * 3)
        pts = [(int(sx + math.cos(self.pulse * 0.3 + i * 0.785) * r), int(sy + math.sin(self.pulse * 0.3 + i * 0.785) * r)) for i in range(8)]
        pygame.draw.polygon(surface, (14, 20, 38), pts); pygame.draw.polygon(surface, self.color, pts, 2)
        if self.icon_surf:
            surface.blit(self.icon_surf, self.icon_surf.get_rect(center=(sx, sy)).topleft)
        else:
            surface.blit(self.label_surf, (sx - self.label_surf.get_width() // 2, sy - self.label_surf.get_height() // 2))


class AnimatedAsteroid:
    def __init__(self, ast_large, ast_small, x=None, y=None, size_tier="large", vx=None, vy=None):
        self.frames, self.size_tier = (ast_large if size_tier == "large" else ast_small), size_tier
        self.x = float(random.choice([random.randint(60, 260), random.randint(ARENA_W - 260, ARENA_W - 60)]) if x is None else x)
        self.y = float(random.randint(120, ARENA_H - 80) if y is None else y)
        ang = random.uniform(0, math.pi * 2)
        spd = random.uniform(0.9, 1.8) if size_tier == "large" else random.uniform(1.7, 2.8)
        self.vx = vx if vx is not None else math.cos(ang) * spd
        self.vy = vy if vy is not None else math.sin(ang) * spd
        self.radius = 35 if size_tier == "large" else 20
        self.hp = 34.0 if size_tier == "large" else 15.0
        self.frame_idx, self.hit_flash = random.uniform(0, 10), 0

    def hits_point(self, px, py, pr, arena_mode):
        return wrapped_dist(self.x, self.y, px, py, arena_mode) < (self.radius + pr)

    def update(self, arena_mode):
        self.x += self.vx
        self.y += self.vy
        if arena_mode == "warp":
            self.x %= ARENA_W
            self.y %= ARENA_H
        else:
            if self.x < self.radius: self.x, self.vx = self.radius, abs(self.vx)
            elif self.x > ARENA_W - self.radius: self.x, self.vx = ARENA_W - self.radius, -abs(self.vx)
            if self.y < self.radius + 72: self.y, self.vy = self.radius + 72, abs(self.vy)
            elif self.y > ARENA_H - self.radius: self.y, self.vy = ARENA_H - self.radius, -abs(self.vy)
        self.frame_idx += 0.35
        if self.hit_flash > 0:
            self.hit_flash -= 1

    def draw(self, surface, arena_mode, cam_x=0, cam_y=0):
        for px, py in get_wrapped_positions(self.x, self.y, self.radius + 6, arena_mode):
            sx, sy = int(px - cam_x), int(py - cam_y)
            if self.frames:
                fr = self.frames[int(self.frame_idx) % len(self.frames)]
                surface.blit(fr, fr.get_rect(center=(sx, sy)).topleft)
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
            dist, min_d = math.hypot(dx, dy), a.radius + b.radius
            if 0 < dist < min_d:
                nx, ny = dx / dist, dy / dist
                ov = (min_d - dist) * 0.5
                a.x -= nx * ov; a.y -= ny * ov; b.x += nx * ov; b.y += ny * ov
                dot = (a.vx - b.vx) * nx + (a.vy - b.vy) * ny
                if dot > 0:
                    a.vx -= dot * nx; a.vy -= dot * ny; b.vx += dot * nx; b.vy += dot * ny


class HomingMissile:
    def __init__(self, x, y, angle_deg, side, target_ship, color, owner_ship=None, damage=25.0, is_drone=False, proj_assets=None):
        self.x, self.y, self.angle = float(x), float(y), angle_deg
        self.speed = 8.4 if is_drone else 9.8
        self.side, self.target, self.owner, self.color = side, target_ship, owner_ship, color
        self.radius = 6 if is_drone else 7
        self.damage, self.life, self.turn_speed, self.is_drone = float(damage), 145 if is_drone else 175, 6.2 if is_drone else 5.0, is_drone
        self.proj_assets = proj_assets

    def update(self, arena_mode, fx):
        self.life -= 1
        if self.target and self.target.health > 0 and getattr(self.target, "downed_timer", 0) == 0:
            dx, dy = wrapped_delta(self.x, self.y, self.target.x, self.target.y, arena_mode)
            diff = (math.degrees(math.atan2(-dy, dx)) % 360 - self.angle + 180) % 360 - 180
            self.angle = (self.angle + max(-self.turn_speed, min(self.turn_speed, diff))) % 360
        rad = math.radians(self.angle)
        self.x += math.cos(rad) * self.speed
        self.y -= math.sin(rad) * self.speed
        if arena_mode == "warp":
            self.x %= ARENA_W
            self.y %= ARENA_H
        elif self.x < 0 or self.x > ARENA_W or self.y < 72 or self.y > ARENA_H:
            return False
        if self.life % 3 == 0:
            fx.add_particles(self.x - math.cos(rad) * 7, self.y + math.sin(rad) * 7,
                             self.color if self.is_drone else ORANGE, 1, (0.4, 1.4), 9, 2.0)
        return self.life > 0

    def draw(self, surface, cam_x=0, cam_y=0):
        sx, sy = int(self.x - cam_x), int(self.y - cam_y)
        rots = self.proj_assets.get("missile_rots") if self.proj_assets else None
        if rots and not self.is_drone:
            img = rots[int(round(self.angle / float(ROT_STEP)) * ROT_STEP) % 360]
            surface.blit(img, img.get_rect(center=(sx, sy)).topleft)
            return
        rad = math.radians(self.angle)
        tip = (int(sx + math.cos(rad) * 11), int(sy - math.sin(rad) * 11))
        tl = (int(sx + math.cos(rad + 2.4) * 7), int(sy - math.sin(rad + 2.4) * 7))
        tr = (int(sx + math.cos(rad - 2.4) * 7), int(sy - math.sin(rad - 2.4) * 7))
        pygame.draw.polygon(surface, self.color, [tip, tl, tr])
        pygame.draw.circle(surface, WHITE, tip, 2)


class DefenseDrone:
    def __init__(self, owner, pet_id="wingman", pet_pack=None, permanent=False):
        self.owner, self.pet_id, self.pet_pack, self.permanent = owner, pet_id, pet_pack, permanent
        self.orbit_ang, self.aim_ang = 0.0, owner.angle
        self.x, self.y = owner.x + 52, owner.y
        self.cooldown, self.heal_timer, self.shot_cnt = 0, 240, 0

    def update(self, enemies, bullets, arena_mode, sfx, fx=None, missiles=None):
        self.orbit_ang = (self.orbit_ang + 0.075) % (math.pi * 2)
        self.x = self.owner.x + math.cos(self.orbit_ang) * 52
        self.y = self.owner.y + math.sin(self.orbit_ang) * 52
        if self.pet_id == "medic":
            self.heal_timer -= 1
            if self.heal_timer <= 0:
                self.heal_timer = 300
                if self.owner.health > 0:
                    self.owner.health = min(self.owner.max_hp, self.owner.health + 4.0)
                    self.owner.shield = min(self.owner.max_shield, self.owner.shield + 6.0)
                    if fx:
                        fx.add_text(self.owner.x, self.owner.y - 24, "+MEDIC", GREEN)
            return
        if self.cooldown > 0:
            self.cooldown -= 1
            return
        valid = [e for e in enemies if e.health > 0 and getattr(e, "downed_timer", 0) == 0]
        if not valid: return
        nearest = min(valid, key=lambda e: wrapped_dist(self.x, self.y, e.x, e.y, arena_mode))
        if wrapped_dist(self.x, self.y, nearest.x, nearest.y, arena_mode) < 460:
            dx, dy = wrapped_delta(self.x, self.y, nearest.x, nearest.y, arena_mode)
            self.aim_ang = math.degrees(math.atan2(-dy, dx)) % 360; self.shot_cnt += 1
            if self.pet_id == "striker":
                for off in (-4.5, 4.5):
                    rad = math.radians(self.aim_ang + off)
                    bullets.append({"x": self.x, "y": self.y, "vx": math.cos(rad) * 14.5, "vy": -math.sin(rad) * 14.5, "angle": self.aim_ang + off,
                                    "life": 42, "damage": 5.5, "radius": 3.2, "side": self.owner.side, "color": GOLD, "shape": "bolt", "crit": False, "bounce": 0, "owner": self.owner})
                if missiles is not None and self.shot_cnt % 4 == 0:
                    missiles.append(HomingMissile(self.x, self.y, self.aim_ang, self.owner.side, nearest, GOLD, self.owner, 11.0, True, getattr(self.owner, "proj_assets", None)))
                self.cooldown = 18
            else:
                rad = math.radians(self.aim_ang); col = CYAN if self.pet_id == "wingman" else PURPLE
                bullets.append({"x": self.x, "y": self.y, "vx": math.cos(rad) * 14.0, "vy": -math.sin(rad) * 14.0, "angle": self.aim_ang,
                                "life": 42, "damage": 6.0, "radius": 3.2, "side": self.owner.side, "color": col, "shape": "bolt", "crit": False, "bounce": 0, "owner": self.owner})
                self.cooldown = 25
            sfx.play("rapid", min_gap=0.07)

    def draw(self, surface, cam_x=0, cam_y=0):
        sx, sy = int(self.x - cam_x), int(self.y - cam_y)
        if self.pet_pack and self.pet_pack.get("rots"):
            ang = int(round(self.aim_ang / float(ROT_STEP)) * ROT_STEP) % 360
            img = self.pet_pack["rots"][ang]
            surface.blit(img, img.get_rect(center=(sx, sy)).topleft)
        else:
            col = GREEN if self.pet_id == "medic" else (GOLD if self.pet_id == "striker" else PURPLE)
            dg = _get_glow(col, 14, max_alpha=144)
            surface.blit(dg, (sx - dg.get_width() // 2, sy - dg.get_height() // 2))
            pygame.draw.polygon(surface, col, [(sx + 9, sy), (sx - 5, sy - 6), (sx - 2, sy), (sx - 5, sy + 6)])
            pygame.draw.circle(surface, WHITE, (sx, sy), 2)


class ArenaHazards:
    def __init__(self, vfx_assets=None, ui_icons=None):
        self.active_kind, self.timer, self.cooldown = None, 0, 360
        self.pos1, self.pos2 = (ARENA_W // 2, ARENA_H // 2), (ARENA_W // 2, ARENA_H // 2)
        self.flare_y, self.mines, self.pulse, self.warp_lock = ARENA_H // 2, [], 0.0, {}
        self.vfx, self.ui_icons, self._rot_cache = {}, {}, {}
        self.set_assets(vfx_assets, ui_icons)

    def set_assets(self, vfx_assets=None, ui_icons=None):
        self.vfx = vfx_assets or {}
        self.ui_icons = ui_icons or {}
        self._rot_cache.clear()
        for k, sz in (("vortex", 96), ("wormhole", 76)):
            im = self.vfx.get(k)
            if im:
                base = pygame.transform.smoothscale(im, (sz, sz))
                self._rot_cache[k] = [pygame.transform.rotate(base, a) for a in range(0, 360, 30)]
        mn = self.ui_icons.get("hazard_mine")
        if mn:
            self._rot_cache["mine"] = pygame.transform.smoothscale(mn, (34, 34))

    def reset(self):
        self.active_kind, self.timer, self.cooldown = None, 0, 360
        self.mines.clear()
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
                self.active_kind = random.choice(["black_hole", "wormholes", "ion_nebula", "solar_flare", "mines"])
                self.timer = 460
                if self.active_kind == "black_hole":
                    self.pos1 = (ARENA_W // 2 + random.randint(-120, 120), ARENA_H // 2 + random.randint(-70, 70))
                    fx.add_text(self.pos1[0], self.pos1[1] - 30, "GRAVITY SINGULARITY!", PURPLE)
                elif self.active_kind == "wormholes":
                    self.pos1 = (random.randint(170, 400), random.randint(140, ARENA_H - 120))
                    self.pos2 = (random.randint(ARENA_W - 400, ARENA_W - 170), random.randint(140, ARENA_H - 120))
                    fx.add_text(ARENA_W // 2, 125, "WORMHOLES OPENED!", CYAN)
                elif self.active_kind == "ion_nebula":
                    self.pos1 = (ARENA_W // 2 + random.randint(-130, 130), ARENA_H // 2 + random.randint(-70, 70))
                    fx.add_text(self.pos1[0], self.pos1[1] - 30, "ION NEBULA!", GREEN)
                elif self.active_kind == "solar_flare":
                    self.timer, self.flare_y = 155, random.randint(150, ARENA_H - 130)
                    fx.add_text(ARENA_W // 2, self.flare_y - 26, "SOLAR FLARE INCOMING!", ORANGE)
                elif self.active_kind == "mines":
                    self.timer = 520
                    self.mines = []
                    for _ in range(3):
                        for _try in range(12):
                            mx, my = random.randint(180, ARENA_W - 180), random.randint(140, ARENA_H - 110)
                            if all(math.hypot(mx - s.x, my - s.y) > 140 for s in ships if s.health > 0):
                                self.mines.append([mx, my, 45])
                                break
                    fx.add_text(ARENA_W // 2, 125, "PROXIMITY MINES!", RED)
            return
        self.timer -= 1
        if self.timer <= 0:
            self.active_kind = None
            self.mines.clear()
            self.cooldown = random.randint(420, 620)
            return
        if self.active_kind == "black_hole":
            bx, by = self.pos1
            for obj in list(ships) + list(bullets) + list(missiles):
                ox, oy = (obj["x"], obj["y"]) if isinstance(obj, dict) else (obj.x, obj.y)
                dx, dy = wrapped_delta(ox, oy, bx, by, arena_mode)
                d = math.hypot(dx, dy)
                if 20 < d < 240:
                    pull = (240 - d) / 240.0 * 0.30
                    if isinstance(obj, dict):
                        obj["vx"] += (dx / d) * pull * 0.8; obj["vy"] += (dy / d) * pull * 0.8
                    elif hasattr(obj, "vx"):
                        obj.vx += (dx / d) * pull; obj.vy += (dy / d) * pull
                    else:
                        obj.x += (dx / d) * pull * 4.0; obj.y += (dy / d) * pull * 4.0
        elif self.active_kind == "wormholes":
            for s in ships:
                if id(s) in self.warp_lock:
                    continue
                for src, dst, col in ((self.pos1, self.pos2, ORANGE), (self.pos2, self.pos1, CYAN)):
                    if math.hypot(*wrapped_delta(src[0], src[1], s.x, s.y, arena_mode)) < 32:
                        s.x, s.y = float(dst[0]), float(dst[1])
                        self.warp_lock[id(s)] = 45
                        s.trail.clear()
                        fx.add_shockwave(s.x, s.y, col, 75)
                        sfx.play("warp")
                        break
        elif self.active_kind == "ion_nebula":
            nx, ny = self.pos1
            for s in ships:
                if math.hypot(*wrapped_delta(nx, ny, s.x, s.y, arena_mode)) < 110:
                    s.shield = min(s.max_shield, s.shield + 0.35)
                    if s.ability_cd > 0:
                        s.ability_cd = max(0, s.ability_cd - 1)
        elif self.active_kind == "solar_flare" and self.timer <= 65:
            if self.timer == 65:
                sfx.play("heavy")
                fx.trigger_shake(6)
            for s in ships:
                if s.health > 0 and abs(s.y - self.flare_y) < 40:
                    if self.timer % 20 == 0: s.take_damage(9.0, fx, sfx, grant_invuln=False)
                    if abs(s.vy) < 7.0:
                        s.vy += (1.0 if s.y >= self.flare_y else -1.0)
        elif self.active_kind == "mines":
            for m in self.mines[:]:
                if m[2] > 0:
                    m[2] -= 1
                    continue
                for s in ships:
                    mdx, mdy = wrapped_delta(m[0], m[1], s.x, s.y, arena_mode)
                    md = math.hypot(mdx, mdy)
                    if s.health > 0 and getattr(s, "downed_timer", 0) == 0 and md < 60:
                        s.take_damage(18.0, fx, sfx)
                        d = md or 1.0
                        s.vx += (mdx / d) * 8.0; s.vy += (mdy / d) * 8.0
                        fx.add_explosion_sprite(m[0], m[1], 125)
                        fx.add_shockwave(m[0], m[1], RED, 90)
                        fx.trigger_shake(7, 2)
                        sfx.play("explosion")
                        self.mines.remove(m)
                        break

    def draw(self, surface, cam_x=0, cam_y=0):
        if not self.active_kind:
            return
        idx = int(self.pulse * 3) % 12
        if self.active_kind == "black_hole":
            bx, by = int(self.pos1[0] - cam_x), int(self.pos1[1] - cam_y)
            bg = _get_glow(PURPLE, 54, max_alpha=112)
            surface.blit(bg, (bx - bg.get_width() // 2, by - bg.get_height() // 2))
            if "vortex" in self._rot_cache:
                im = self._rot_cache["vortex"][idx]
                surface.blit(im, im.get_rect(center=(bx, by)).topleft)
            else:
                r = 22 + int(math.sin(self.pulse * 1.4) * 3)
                pygame.draw.circle(surface, (6, 4, 14), (bx, by), r)
                for k in range(3):
                    a0 = self.pulse + k * 2.09
                    pygame.draw.arc(surface, PURPLE, (bx - r - 10, by - r - 10, (r + 10) * 2, (r + 10) * 2), a0, a0 + 1.1, 2)
        elif self.active_kind == "wormholes":
            for pos, col in ((self.pos1, CYAN), (self.pos2, ORANGE)):
                wx, wy = int(pos[0] - cam_x), int(pos[1] - cam_y)
                wg = _get_glow(col, 38, max_alpha=96)
                surface.blit(wg, (wx - wg.get_width() // 2, wy - wg.get_height() // 2))
                if "wormhole" in self._rot_cache:
                    im = self._rot_cache["wormhole"][idx]
                    surface.blit(im, im.get_rect(center=(wx, wy)).topleft)
                r = 26 + int(math.sin(self.pulse * 1.5) * 3)
                for k in range(3):
                    pygame.draw.arc(surface, col, (wx - r, wy - r, r * 2, r * 2), self.pulse + k * 2.09, self.pulse + k * 2.09 + 0.9, 2)
        elif self.active_kind == "ion_nebula":
            nx, ny = int(self.pos1[0] - cam_x), int(self.pos1[1] - cam_y)
            ng = _get_glow((0, 230, 150), 108, max_alpha=64)
            surface.blit(ng, (nx - ng.get_width() // 2, ny - ng.get_height() // 2))
            for k in range(4):
                pygame.draw.arc(surface, (0, 255, 160), (nx - 108, ny - 108, 216, 216), self.pulse + k * 1.57, self.pulse + k * 1.57 + 0.55, 2)
        elif self.active_kind == "solar_flare":
            fy = int(self.flare_y - cam_y)
            if self.timer > 65 and (self.timer // 5) % 2 == 0:
                pygame.draw.line(surface, RED, (0, fy - 34), (ARENA_W, fy - 34), 2)
                pygame.draw.line(surface, RED, (0, fy + 34), (ARENA_W, fy + 34), 2)
            elif self.timer <= 65:
                pygame.draw.rect(surface, ORANGE, (0, fy - 34, ARENA_W, 68))
                pygame.draw.rect(surface, YELLOW, (0, fy - 12, ARENA_W, 24))
        elif self.active_kind == "mines":
            mn_im = self._rot_cache.get("mine")
            for mx, my, arm in self.mines:
                sx, sy = int(mx - cam_x), int(my - cam_y)
                col = GRAY if arm > 0 else (RED if int(self.pulse * 4) % 2 == 0 else ORANGE)
                mg = _get_glow(col, 24, max_alpha=48 if arm > 0 else 96)
                surface.blit(mg, (sx - mg.get_width() // 2, sy - mg.get_height() // 2))
                if mn_im and arm <= 0:
                    surface.blit(mn_im, mn_im.get_rect(center=(sx, sy)).topleft)
                else:
                    pygame.draw.polygon(surface, col, [(sx, sy - 11), (sx + 11, sy), (sx, sy + 11), (sx - 11, sy)], 2)


class CaptureBeacon:
    def __init__(self, x=None, y=None):
        self.x = float(random.randint(360, ARENA_W - 360) if x is None else x)
        self.y = float(random.randint(180, ARENA_H - 150) if y is None else y)
        self.radius, self.prog, self.owner_side, self.life, self.fire_t = 54, 0.0, None, 900, 0

    def update(self, allies, enemies, bullets, fx, sfx, arena_mode):
        self.life -= 1
        if self.life <= 0: return False
        if self.owner_side is None:
            capturer = next((a for a in allies if a and a.health > 0 and getattr(a, "downed_timer", 0) == 0 and wrapped_dist(self.x, self.y, a.x, a.y, arena_mode) < self.radius), None)
            if capturer is not None:
                self.prog += 1.5
                if self.prog >= 100.0:
                    self.owner_side, self.life = capturer.side, 480
                    for a in allies:
                        if a and a.side == capturer.side and a.health > 0 and getattr(a, "downed_timer", 0) == 0:
                            a.health = min(a.max_hp, a.health + 18)
                            a.shield = min(a.max_shield, a.shield + 28)
                    fx.add_shockwave(self.x, self.y, GREEN, 130); fx.add_text(self.x, self.y - 36, "BEACON CAPTURED! +TURRET", GREEN); sfx.play("upgrade")
            else:
                self.prog = max(0.0, self.prog - 0.5)
        else:
            self.fire_t += 1
            if self.fire_t % 22 == 0 and enemies:
                tgt = min((e for e in enemies if e.health > 0 and getattr(e, "downed_timer", 0) == 0 and e.side != self.owner_side and wrapped_dist(self.x, self.y, e.x, e.y, arena_mode) < 580), key=lambda e: wrapped_dist(self.x, self.y, e.x, e.y, arena_mode), default=None)
                if tgt:
                    dx, dy = wrapped_delta(self.x, self.y, tgt.x, tgt.y, arena_mode); ang = math.degrees(math.atan2(-dy, dx)) % 360; rad = math.radians(ang)
                    bullets.append({"x": self.x, "y": self.y, "vx": math.cos(rad) * 14.0, "vy": -math.sin(rad) * 14.0, "angle": ang, "life": 45, "damage": 11.0, "radius": 4.0, "side": self.owner_side, "color": GREEN, "shape": "bolt", "crit": False, "bounce": 0, "owner": None})
                    sfx.play("rapid", min_gap=0.06)
        return True

    def draw(self, surface, cam_x=0, cam_y=0):
        sx, sy = int(self.x - cam_x), int(self.y - cam_y)
        col = GREEN if self.owner_side else CYAN
        bg = _get_glow(col, self.radius, max_alpha=48)
        surface.blit(bg, (sx - bg.get_width() // 2, sy - bg.get_height() // 2))
        pts = [(int(sx + math.cos(i * math.pi / 4) * self.radius), int(sy + math.sin(i * math.pi / 4) * self.radius)) for i in range(8)]
        pygame.draw.polygon(surface, col, pts, 1)
        pygame.draw.polygon(surface, col, [(sx, sy - 12), (sx + 12, sy), (sx, sy + 12), (sx - 12, sy)])
        pygame.draw.circle(surface, WHITE, (sx, sy), 4)
        if not self.owner_side and self.prog > 0:
            pygame.draw.arc(surface, GOLD, (sx - self.radius, sy - self.radius, self.radius * 2, self.radius * 2), math.pi / 2, math.pi / 2 + (self.prog / 100.0) * math.pi * 2, 3)
