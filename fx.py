import math
import random
import pygame
from config import ARENA_W, ARENA_H, WIDTH, HEIGHT, WHITE, YELLOW, GOLD, CYAN, RED, GREEN, PURPLE, ORANGE, PANEL_BG, ACHIEVEMENTS

_TXT_CACHE = {}


def wrapped_delta(x1, y1, x2, y2, arena_mode, w=ARENA_W, h=ARENA_H):
    dx, dy = x2 - x1, y2 - y1
    if arena_mode == "warp":
        if abs(dx) > w * 0.5: dx -= math.copysign(w, dx)
        if abs(dy) > h * 0.5: dy -= math.copysign(h, dy)
    return dx, dy


def wrapped_dist(x1, y1, x2, y2, arena_mode, w=ARENA_W, h=ARENA_H):
    dx, dy = wrapped_delta(x1, y1, x2, y2, arena_mode, w, h)
    return math.hypot(dx, dy)


def get_wrapped_positions(x, y, margin, arena_mode, w=ARENA_W, h=ARENA_H):
    if arena_mode != "warp": return [(x, y)]
    xs = [x] + ([x + w] if x < margin else ([x - w] if x > w - margin else []))
    ys = [y] + ([y + h] if y < margin else ([y - h] if y > h - margin else []))
    return [(px, py) for px in xs for py in ys]


class ParallaxStarfield:
    def __init__(self, w=WIDTH, h=HEIGHT):
        self.w, self.h = w, h
        self.layers = [(spd, sz, [[random.uniform(0, w), random.uniform(0, h), random.randint(br - 40, 255)] for _ in range(cnt)])
                       for spd, cnt, sz, br in ((0.12, 42, 1, 130), (0.28, 22, 2, 210))]

    def update_and_draw(self, surface, vx_ref, vy_ref):
        for speed, size, stars in self.layers:
            for s in stars:
                s[0] = (s[0] - vx_ref * speed - speed * 0.55) % self.w
                s[1] = (s[1] - vy_ref * speed) % self.h
                c = s[2]
                pygame.draw.circle(surface, (c, c, min(255, c + 16)), (int(s[0]), int(s[1])), size)


class FXManager:
    def __init__(self, fonts):
        self.fonts = fonts
        self.particles, self.shockwaves, self.texts, self.afterimages = [], [], [], []
        self.muzzle_flashes, self.toasts, self.lightnings, self.beams, self.hitmarkers, self.orbs = [], [], [], [], [], []
        self.shake, self.hitstop, self.slowmo_timer = 0.0, 0, 0
        self.quality, self._pulse_t = "HIGH", 0.0

    def clear(self):
        for lst in (self.particles, self.shockwaves, self.texts, self.afterimages, self.muzzle_flashes, self.lightnings, self.beams, self.hitmarkers, self.orbs):
            lst.clear()
        self.shake = 0.0; self.hitstop = self.slowmo_timer = 0

    def trigger_shake(self, amount, hitstop_frames=0):
        self.shake = min(18.0, max(self.shake, amount))
        if hitstop_frames > self.hitstop: self.hitstop = hitstop_frames

    def _get_txt_surf(self, text, color):
        k = (str(text), tuple(color[:3]))
        s = _TXT_CACHE.get(k)
        if s is None:
            if len(_TXT_CACHE) > 180: _TXT_CACHE.clear()
            s = self.fonts["dmg"].render(str(text), True, color)
            _TXT_CACHE[k] = s
        return s

    def add_particles(self, x, y, color, count=10, speed_range=(1.5, 5.5), life=22, radius=2.5):
        cap = 28 if self.quality == "BATTERY" else (75 if self.quality == "HIGH" else 130)
        if len(self.particles) >= cap: return
        n = max(1, count // 3) if self.quality == "BATTERY" else (count if self.quality == "ULTRA" else max(2, int(count * 0.7)))
        for _ in range(n):
            a, sp = random.uniform(0, math.pi * 2), random.uniform(*speed_range)
            self.particles.append([x, y, math.cos(a) * sp, math.sin(a) * sp, life + random.randint(-3, 3), life, color, radius])

    def add_shockwave(self, x, y, color, max_radius=120):
        self.shockwaves.append([x, y, 10.0, float(max_radius), color])

    def add_text(self, x, y, text, color=WHITE):
        if len(self.texts) > 24: self.texts.pop(0)
        self.texts.append([x + random.uniform(-8, 8), y - 14, -1.25, self._get_txt_surf(text, color), 34])

    def add_crit_text(self, x, y, dmg):
        self.add_text(x, y - 8, f"CRIT -{int(round(dmg))}!", GOLD)

    def add_muzzle(self, x, y, color, radius=9):
        self.muzzle_flashes.append([x, y, color, radius, 4])

    def add_hitmarker(self, x, y, crit=False):
        if len(self.hitmarkers) < 16:
            self.hitmarkers.append([x, y, GOLD if crit else WHITE, 8 if crit else 5, 7])

    def add_lightning(self, x1, y1, x2, y2, color=CYAN, life=8):
        pts = [(x1, y1)]
        for i in range(1, 5):
            t = i / 5.0
            pts.append((x1 + (x2 - x1) * t + random.uniform(-14, 14), y1 + (y2 - y1) * t + random.uniform(-14, 14)))
        pts.append((x2, y2))
        self.lightnings.append([pts, color, life])

    def add_beam(self, x1, y1, x2, y2, color=YELLOW, width=8, life=5):
        self.beams.append([x1, y1, x2, y2, color, width, life])

    def add_kill_fx(self, x, y, fx_id="default"):
        if fx_id == "lightning":
            self.add_shockwave(x, y, CYAN, 130)
            for _ in range(5):
                ang = random.uniform(0, math.pi * 2)
                self.add_lightning(x, y, x + math.cos(ang) * 90, y + math.sin(ang) * 90, CYAN, 12)
        elif fx_id == "void":
            self.add_shockwave(x, y, PURPLE, 145); self.add_shockwave(x, y, WHITE, 65)
            self.add_particles(x, y, PURPLE, 24, (1.5, 6.5), 26, 3.0)
        elif fx_id == "gold":
            self.add_shockwave(x, y, GOLD, 150)
            self.add_particles(x, y, GOLD, 28, (2.5, 8.0), 28, 3.2)
        else:
            self.add_shockwave(x, y, ORANGE, 110); self.add_particles(x, y, ORANGE, 20, (2.0, 6.5), 24, 2.8)

    def spawn_orbs(self, x, y, shard_count=3, energy_count=1):
        if len(self.orbs) > 45: return
        for _ in range(shard_count):
            a, sp = random.uniform(0, math.pi * 2), random.uniform(1.8, 4.2)
            self.orbs.append([x, y, math.cos(a) * sp, math.sin(a) * sp, "shard", 420])
        for _ in range(energy_count):
            a, sp = random.uniform(0, math.pi * 2), random.uniform(1.5, 3.5)
            self.orbs.append([x, y, math.cos(a) * sp, math.sin(a) * sp, "energy", 420])

    def update_orbs(self, ships, arena_mode, sfx, allow_meta=True):
        collected = []
        for o in self.orbs[:]:
            o[0] = (o[0] + o[2]) % ARENA_W if arena_mode == "warp" else max(18.0, min(ARENA_W - 18.0, o[0] + o[2]))
            o[1] = (72.0 + ((o[1] - 72.0 + o[3]) % (ARENA_H - 72.0))) if arena_mode == "warp" else max(80.0, min(ARENA_H - 18.0, o[1] + o[3]))
            o[2] *= 0.94; o[3] *= 0.94; o[5] -= 1
            if o[5] <= 0: self.orbs.remove(o); continue
            for shp in ships:
                if shp.health <= 0: continue
                mag_r = 240.0 if ("magnet_pro" in getattr(shp, "chips", ()) or getattr(shp, "magnet_timer", 0) > 0) else 115.0
                dx, dy = wrapped_delta(o[0], o[1], shp.x, shp.y, arena_mode)
                d = math.hypot(dx, dy)
                if d < 28.0:
                    collected.append((shp, o[4]))
                    self.orbs.remove(o); sfx.play("coin", min_gap=0.05); break
                elif d < mag_r and d > 0.1:
                    pull = 6.2 * (1.0 - d / mag_r) + 2.2
                    o[2] += (dx / d) * pull * 0.45; o[3] += (dy / d) * pull * 0.45
        return collected

    def add_afterimage(self, surf, x, y, color):
        if self.quality != "BATTERY" and len(self.afterimages) < 12:
            self.afterimages.append([surf, x, y, 8])

    def add_achievement_toast(self, ach_id):
        info = ACHIEVEMENTS.get(ach_id)
        if info: self.toasts.append({"title": info["title"], "desc": info["desc"], "color": info["color"], "life": 200})

    def update(self):
        self._pulse_t += 0.14
        if self.shake > 0: self.shake = max(0.0, self.shake - 0.85)
        if self.slowmo_timer > 0: self.slowmo_timer -= 1
        for lst in (self.muzzle_flashes, self.afterimages, self.lightnings, self.beams, self.hitmarkers):
            for it in lst[:]:
                it[-1] -= 1
                if it[-1] <= 0: lst.remove(it)
        for sw in self.shockwaves[:]:
            sw[2] += 7.5
            if sw[2] >= sw[3]: self.shockwaves.remove(sw)
        for p in self.particles[:]:
            p[0] += p[2]; p[1] += p[3]; p[2] *= 0.94; p[3] *= 0.94; p[4] -= 1
            if p[4] <= 0: self.particles.remove(p)
        for t in self.texts[:]:
            t[1] += t[2]; t[4] -= 1
            if t[4] <= 0: self.texts.remove(t)
        if self.toasts:
            self.toasts[0]["life"] -= 1
            if self.toasts[0]["life"] <= 0: self.toasts.pop(0)

    def draw(self, surface, cam_x=0, cam_y=0):
        for o in self.orbs:
            ox, oy = int(o[0] - cam_x), int(o[1] - cam_y)
            col = GOLD if o[4] == "shard" else CYAN
            pygame.draw.polygon(surface, col, [(ox, oy - 6), (ox + 5, oy), (ox, oy + 6), (ox - 5, oy)])
            pygame.draw.circle(surface, WHITE, (ox, oy), 2)
        if self.quality != "BATTERY":
            for surf, x, y, _ in self.afterimages:
                surface.blit(surf, surf.get_rect(center=(int(x - cam_x), int(y - cam_y))).topleft)
        for sw in self.shockwaves:
            pygame.draw.circle(surface, sw[4], (int(sw[0] - cam_x), int(sw[1] - cam_y)), int(sw[2]), 2)
        for x1, y1, x2, y2, col, w, _ in self.beams:
            pygame.draw.line(surface, col, (int(x1 - cam_x), int(y1 - cam_y)), (int(x2 - cam_x), int(y2 - cam_y)), w)
            pygame.draw.line(surface, WHITE, (int(x1 - cam_x), int(y1 - cam_y)), (int(x2 - cam_x), int(y2 - cam_y)), max(2, w // 3))
        for pts, col, _ in self.lightnings:
            pygame.draw.lines(surface, col, False, [(int(px - cam_x), int(py - cam_y)) for px, py in pts], 3)
            pygame.draw.lines(surface, WHITE, False, [(int(px - cam_x), int(py - cam_y)) for px, py in pts], 1)
        for x, y, col, rad, life in self.muzzle_flashes:
            r = max(2, int(rad * (life / 4.0)))
            pygame.draw.circle(surface, col, (int(x - cam_x), int(y - cam_y)), r)
            pygame.draw.circle(surface, WHITE, (int(x - cam_x), int(y - cam_y)), max(1, r // 2))
        for p in self.particles:
            pygame.draw.circle(surface, p[6], (int(p[0] - cam_x), int(p[1] - cam_y)), max(1, int(p[7] * (p[4] / max(1, p[5])))))
        for hx, hy, col, sz, _ in self.hitmarkers:
            cx, cy = int(hx - cam_x), int(hy - cam_y)
            pygame.draw.line(surface, col, (cx - sz, cy - sz), (cx + sz, cy + sz), 2)
            pygame.draw.line(surface, col, (cx - sz, cy + sz), (cx + sz, cy - sz), 2)
        for x, y, _, ts, _ in self.texts:
            surface.blit(ts, (int(x - cam_x - ts.get_width() // 2), int(y - cam_y)))

    def draw_low_hp_edge(self, surface, hp_ratio):
        if 0 < hp_ratio < 0.25:
            pulse = 0.5 + 0.5 * math.sin(self._pulse_t * 1.6)
            pygame.draw.rect(surface, (int(180 + 75 * pulse), 25, 55), (0, 0, WIDTH, HEIGHT), width=int(4 + pulse * 5))

    def draw_toast(self, surface):
        if not self.toasts: return
        toast = self.toasts[0]
        box = pygame.Rect(WIDTH // 2 - 190, HEIGHT - 84, 380, 60)
        pygame.draw.rect(surface, PANEL_BG, box, border_radius=10)
        pygame.draw.rect(surface, toast["color"], box, width=2, border_radius=10)
        t1 = self.fonts["small"].render(f"UNLOCKED: {toast['title']}", True, YELLOW)
        t2 = self.fonts["tiny"].render(toast["desc"], True, WHITE)
        surface.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 10))
        surface.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 32))
