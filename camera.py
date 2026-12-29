import math
import random
import pygame
from config import ARENA_W, ARENA_H, CYAN, GREEN, GOLD, RED, PURPLE, YELLOW, WHITE
from fx import wrapped_delta
from platform_android import get_display_cutout_insets

_RADAR_BASE = None


class Camera2D:
    def __init__(self, view_w, view_h, arena_w, arena_h):
        self.view_w, self.view_h = float(view_w), float(view_h)
        self.arena_w, self.arena_h = float(arena_w), float(arena_h)
        self.x = self.y = 0.0
        self._cam_x = self._cam_y = 0.0
        self._last_cx = self._last_cy = None
        self.zoom = self.min_zoom = min(self.view_w / self.arena_w, self.view_h / self.arena_h)

    def reset(self):
        self.x = self.y = 0.0
        self._cam_x = self._cam_y = 0.0
        self._last_cx = self._last_cy = None
        self.zoom = self.min_zoom

    def update(self, ships, mode="FOLLOW", shake=0.0):
        alive = [s for s in (ships or ()) if s and getattr(s, "health", 0) > 0]
        if mode == "FOLLOW" and alive:
            cx = sum(s.x for s in alive) / len(alive)
            cy = sum(s.y for s in alive) / len(alive)
            vx = sum(getattr(s, "vx", 0.0) for s in alive) / len(alive)
            vy = sum(getattr(s, "vy", 0.0) for s in alive) / len(alive)
            spd = math.hypot(vx, vy)
            if self._last_cx is not None and (abs(cx - self._last_cx) > self.arena_w * 0.4 or abs(cy - self._last_cy) > self.arena_h * 0.4):
                self._cam_x = self._cam_y = 0.0
            self._last_cx, self._last_cy = cx, cy
            tgt_zoom = min(self.min_zoom * 1.12, max(self.min_zoom, self.min_zoom * (1.08 - min(0.08, spd * 0.006))))
            self.zoom += (tgt_zoom - self.zoom) * 0.08
            if self.arena_w > self.view_w:
                tx = max(0.0, min(self.arena_w - self.view_w, cx + vx * 8.0 - self.view_w * 0.5))
            else:
                tx = max(-18.0, min(18.0, (cx - self.arena_w * 0.5) * 0.03 + vx * 1.4))
            if self.arena_h > self.view_h:
                ty = max(0.0, min(self.arena_h - self.view_h, cy + vy * 8.0 - self.view_h * 0.5))
            else:
                ty = max(-12.0, min(12.0, (cy - self.arena_h * 0.5) * 0.03 + vy * 1.2))
            self._cam_x += (tx - self._cam_x) * 0.12
            self._cam_y += (ty - self._cam_y) * 0.12
        else:
            self.zoom += (self.min_zoom - self.zoom) * 0.1
            self._cam_x *= 0.85
            self._cam_y *= 0.85
        sx = random.uniform(-shake, shake) if shake > 0.5 else 0.0
        sy = random.uniform(-shake, shake) if shake > 0.5 else 0.0
        self.x, self.y = self._cam_x + sx, self._cam_y + sy
        return self.x, self.y, self.zoom

    def visible_rect(self):
        return int(self.x), int(self.y), int(self.view_w), int(self.view_h)


def draw_radar_arrows(canvas, fonts, me_ship, targets, cam_x, cam_y, view_w, view_h, zoom=1.0, arena_mode="walls"):
    if not me_ship or getattr(me_ship, "health", 0) <= 0 or not targets:
        return
    l_in, t_in, r_in, b_in = get_display_cutout_insets()
    min_x = max(26.0, l_in * 0.5 + 22.0)
    max_x = float(view_w) - max(26.0, r_in * 0.5 + 22.0)
    min_y = max(88.0, t_in * 0.5 + 84.0)
    max_y = float(view_h) - max(26.0, b_in * 0.5 + 22.0)
    cx_v, cy_v = (min_x + max_x) * 0.5, (min_y + max_y) * 0.5
    half_w, half_h = max(40.0, (max_x - min_x) * 0.5), max(40.0, (max_y - min_y) * 0.5)
    for tgt in targets:
        if isinstance(tgt, dict):
            hp = float(tgt.get("hp", 0))
            tx_w, ty_w = float(tgt.get("x", 0.0)), float(tgt.get("y", 0.0))
            is_b = bool(tgt.get("b"))
            t_side = tgt.get("sd", "right")
        else:
            hp = float(getattr(tgt, "health", 0))
            tx_w, ty_w = float(tgt.x), float(tgt.y)
            is_b = tgt.__class__.__name__ == "BossShip"
            t_side = getattr(tgt, "side", "right")
        if hp <= 0 or tgt is me_ship:
            continue
        sx, sy = tx_w - cam_x, ty_w - cam_y
        if min_x <= sx <= max_x and min_y <= sy <= max_y:
            continue
        if arena_mode == "warp":
            dx, dy = wrapped_delta(me_ship.x, me_ship.y, tx_w, ty_w, arena_mode)
        else:
            dx, dy = sx - cx_v, sy - cy_v
        dist = math.hypot(dx, dy)
        if dist < 1.0:
            continue
        ux, uy = dx / dist, dy / dist
        scale = min(half_w / max(1e-4, abs(ux)), half_h / max(1e-4, abs(uy)))
        ax = max(min_x, min(max_x, cx_v + ux * scale))
        ay = max(min_y, min(max_y, cy_v + uy * scale))
        col = GREEN if t_side == getattr(me_ship, "side", None) else (GOLD if is_b else RED)
        px, py = -uy, ux
        pts = [(int(ax + ux * 10), int(ay + uy * 10)), (int(ax - ux * 6 + px * 6), int(ay - uy * 6 + py * 6)), (int(ax - ux * 6 - px * 6), int(ay - uy * 6 - py * 6))]
        pygame.draw.polygon(canvas, col, pts)
        pygame.draw.polygon(canvas, WHITE, pts, 1)


def draw_tactical_minimap(canvas, me_ship, allies, enemies, powerups, hazards):
    global _RADAR_BASE
    l_in, t_in, _, _ = get_display_cutout_insets()
    rx, ry, rad = max(64, int(l_in * 0.5) + 52), max(122, int(t_in * 0.5) + 114), 38
    if _RADAR_BASE is None:
        s = pygame.Surface((rad * 2 + 6, rad * 2 + 6), pygame.SRCALPHA)
        c = rad + 3
        pygame.draw.circle(s, (10, 16, 30, 160), (c, c), rad)
        pygame.draw.circle(s, (*CYAN[:3], 200), (c, c), rad, 2)
        pygame.draw.circle(s, (30, 52, 86, 150), (c, c), rad // 2, 1)
        _RADAR_BASE = s
    canvas.blit(_RADAR_BASE, (rx - rad - 3, ry - rad - 3))

    def _pt(x, y):
        nx = max(-0.90, min(0.90, ((x / float(ARENA_W)) - 0.5) * 2.0))
        ny = max(-0.90, min(0.90, ((y / float(ARENA_H)) - 0.5) * 2.0))
        return int(rx + nx * rad), int(ry + ny * rad)

    if hazards and getattr(hazards, "active_kind", None) in ("black_hole", "ion_nebula", "wormholes"):
        pygame.draw.circle(canvas, PURPLE, _pt(*hazards.pos1), 3)
    for pu in powerups:
        px, py = (pu["x"], pu["y"]) if isinstance(pu, dict) else (pu.x, pu.y)
        pygame.draw.circle(canvas, YELLOW, _pt(px, py), 2)
    for en in enemies:
        if isinstance(en, dict):
            if en.get("hp", 0) > 0: pygame.draw.circle(canvas, GOLD if en.get("b") else RED, _pt(en["x"], en["y"]), 4 if en.get("b") else 3)
        elif en and en.health > 0:
            is_b = en.__class__.__name__ == "BossShip"
            pygame.draw.circle(canvas, GOLD if is_b else RED, _pt(en.x, en.y), 4 if is_b else 3)
    for al in allies:
        if al and al is not me_ship and al.health > 0:
            pygame.draw.circle(canvas, GREEN, _pt(al.x, al.y), 3)
    if me_ship and me_ship.health > 0:
        pygame.draw.circle(canvas, WHITE, _pt(me_ship.x, me_ship.y), 3)
