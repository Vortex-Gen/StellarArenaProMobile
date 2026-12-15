import math
import random
import pygame
from config import ARENA_W, ARENA_H, WIDTH, HEIGHT, WHITE, YELLOW, CYAN, RED, PANEL_BG, ACHIEVEMENTS


def wrapped_delta(x1, y1, x2, y2, arena_mode, w=ARENA_W, h=ARENA_H):
    dx = x2 - x1
    dy = y2 - y1
    if arena_mode == "warp":
        if abs(dx) > w * 0.5:
            dx -= math.copysign(w, dx)
        if abs(dy) > h * 0.5:
            dy -= math.copysign(h, dy)
    return dx, dy


def wrapped_dist(x1, y1, x2, y2, arena_mode, w=ARENA_W, h=ARENA_H):
    dx, dy = wrapped_delta(x1, y1, x2, y2, arena_mode, w, h)
    return math.hypot(dx, dy)


def get_wrapped_positions(x, y, margin, arena_mode, w=ARENA_W, h=ARENA_H):
    if arena_mode != "warp":
        return [(x, y)]
    xs = [x]
    ys = [y]
    if x < margin:
        xs.append(x + w)
    elif x > w - margin:
        xs.append(x - w)
    if y < margin:
        ys.append(y + h)
    elif y > h - margin:
        ys.append(y - h)
    return [(px, py) for px in xs for py in ys]


class ParallaxStarfield:
    def __init__(self, w=WIDTH, h=HEIGHT):
        self.w = w
        self.h = h
        self.layers = []
        for speed, count, size, bright in [(0.12, 55, 1, 130), (0.28, 30, 2, 210)]:
            stars = [
                [random.uniform(0, w), random.uniform(0, h), random.randint(bright - 40, 255)]
                for _ in range(count)
            ]
            self.layers.append((speed, size, stars))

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
        self.particles = []
        self.shockwaves = []
        self.texts = []
        self.afterimages = []
        self.muzzle_flashes = []
        self.toasts = []
        self.shake = 0.0
        self.hitstop = 0
        self.quality = "HIGH"
        self._pulse_t = 0.0

    def clear(self):
        self.particles.clear()
        self.shockwaves.clear()
        self.texts.clear()
        self.afterimages.clear()
        self.muzzle_flashes.clear()
        self.shake = 0.0
        self.hitstop = 0

    def trigger_shake(self, amount, hitstop_frames=0):
        self.shake = min(20.0, max(self.shake, amount))
        if hitstop_frames > self.hitstop:
            self.hitstop = hitstop_frames

    def add_particles(self, x, y, color, count=12, speed_range=(1.5, 5.5), life=24, radius=2.6):
        max_cap = 35 if self.quality == "BATTERY" else (95 if self.quality == "HIGH" else 160)
        if len(self.particles) >= max_cap:
            return
        n = (
            max(1, count // 3)
            if self.quality == "BATTERY"
            else (count if self.quality == "ULTRA" else max(2, int(count * 0.75)))
        )
        for _ in range(n):
            ang = random.uniform(0, math.pi * 2)
            spd = random.uniform(*speed_range)
            self.particles.append({
                "x": x,
                "y": y,
                "vx": math.cos(ang) * spd,
                "vy": math.sin(ang) * spd,
                "life": life + random.randint(-4, 4),
                "max_life": life,
                "color": color,
                "radius": radius,
            })

    def add_shockwave(self, x, y, color, max_radius=130):
        self.shockwaves.append({
            "x": x,
            "y": y,
            "radius": 10.0,
            "max_radius": float(max_radius),
            "color": color,
        })

    def add_text(self, x, y, text, color=WHITE):
        self.texts.append({
            "x": x + random.uniform(-10, 10),
            "y": y - 14,
            "vy": -1.25,
            "text": text,
            "color": color,
            "life": 36,
        })

    def add_muzzle(self, x, y, color, radius=10):
        self.muzzle_flashes.append({"x": x, "y": y, "color": color, "radius": radius, "life": 4})

    def add_afterimage(self, surf, x, y, color):
        if self.quality == "BATTERY":
            return
        tinted = surf.copy()
        tinted.fill((*color, 130), special_flags=pygame.BLEND_RGBA_MULT)
        self.afterimages.append({"surf": tinted, "x": x, "y": y, "life": 12, "max": 12})

    def add_achievement_toast(self, ach_id):
        info = ACHIEVEMENTS.get(ach_id)
        if info:
            self.toasts.append({"title": info["title"], "desc": info["desc"], "color": info["color"], "life": 210})

    def update(self):
        self._pulse_t += 0.14
        if self.shake > 0:
            self.shake = max(0.0, self.shake - 0.85)

        for mf in self.muzzle_flashes[:]:
            mf["life"] -= 1
            if mf["life"] <= 0:
                self.muzzle_flashes.remove(mf)

        for ai in self.afterimages[:]:
            ai["life"] -= 1
            if ai["life"] <= 0:
                self.afterimages.remove(ai)

        for sw in self.shockwaves[:]:
            sw["radius"] += 7.5
            if sw["radius"] >= sw["max_radius"]:
                self.shockwaves.remove(sw)

        for p in self.particles[:]:
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            p["vx"] *= 0.95
            p["vy"] *= 0.95
            p["life"] -= 1
            if p["life"] <= 0:
                self.particles.remove(p)

        for t in self.texts[:]:
            t["y"] += t["vy"]
            t["life"] -= 1
            if t["life"] <= 0:
                self.texts.remove(t)

        if self.toasts:
            self.toasts[0]["life"] -= 1
            if self.toasts[0]["life"] <= 0:
                self.toasts.pop(0)

    def draw(self, surface, cam_x=0, cam_y=0):
        if self.quality != "BATTERY":
            for ai in self.afterimages:
                s = ai["surf"]
                s.set_alpha(int(140 * (ai["life"] / ai["max"])))
                r = s.get_rect(center=(int(ai["x"] - cam_x), int(ai["y"] - cam_y)))
                surface.blit(s, r.topleft)

        for sw in self.shockwaves:
            sx, sy = int(sw["x"] - cam_x), int(sw["y"] - cam_y)
            r = int(sw["radius"])
            if self.quality == "BATTERY":
                pygame.draw.circle(surface, sw["color"], (sx, sy), r, 2)
            else:
                alpha = max(0, int(220 * (1.0 - sw["radius"] / sw["max_radius"])))
                col = (
                    int(sw["color"][0] * alpha / 255),
                    int(sw["color"][1] * alpha / 255),
                    int(sw["color"][2] * alpha / 255),
                )
                pygame.draw.circle(surface, col, (sx, sy), r, 3)

        for mf in self.muzzle_flashes:
            r = max(2, int(mf["radius"] * (mf["life"] / 4.0)))
            mx, my = int(mf["x"] - cam_x), int(mf["y"] - cam_y)
            pygame.draw.circle(surface, mf["color"], (mx, my), r)
            pygame.draw.circle(surface, WHITE, (mx, my), max(1, r // 2))

        for p in self.particles:
            r = max(1, int(p["radius"] * (p["life"] / max(1, p["max_life"]))))
            pygame.draw.circle(surface, p["color"], (int(p["x"] - cam_x), int(p["y"] - cam_y)), r)

        for t in self.texts:
            surf = self.fonts["dmg"].render(t["text"], True, t["color"])
            surf.set_alpha(min(255, int(255 * (t["life"] / 18.0))))
            surface.blit(surf, (int(t["x"] - cam_x - surf.get_width() // 2), int(t["y"] - cam_y)))

    def draw_low_hp_edge(self, surface, hp_ratio):
        if hp_ratio <= 0 or hp_ratio >= 0.25:
            return
        pulse = 0.5 + 0.5 * math.sin(self._pulse_t * 1.6)
        thickness = int(4 + pulse * 5)
        col = (int(180 + 75 * pulse), 25, 55)
        pygame.draw.rect(surface, col, (0, 0, WIDTH, HEIGHT), width=thickness)

    def draw_toast(self, surface):
        if not self.toasts:
            return
        toast = self.toasts[0]
        box = pygame.Rect(WIDTH // 2 - 190, HEIGHT - 84, 380, 60)
        pygame.draw.rect(surface, PANEL_BG, box, border_radius=10)
        pygame.draw.rect(surface, toast["color"], box, width=2, border_radius=10)
        t1 = self.fonts["small"].render(f"ACHIEVEMENT UNLOCKED: {toast['title']}", True, YELLOW)
        t2 = self.fonts["tiny"].render(toast["desc"], True, WHITE)
        surface.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 10))
        surface.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 32))
