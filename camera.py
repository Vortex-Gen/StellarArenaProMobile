import math
import random
import pygame
from config import MAGENTA, GOLD, RED, CYAN


class Camera2D:
    def __init__(self, view_w, view_h, arena_w, arena_h):
        self.view_w = float(view_w)
        self.view_h = float(view_h)
        self.arena_w = float(arena_w)
        self.arena_h = float(arena_h)
        self.x = 0.0
        self.y = 0.0
        self.zoom = 1.0
        self.min_zoom = min(self.view_w / self.arena_w, self.view_h / self.arena_h)

    def reset(self):
        self.x = max(0.0, (self.arena_w - self.view_w) * 0.5)
        self.y = max(0.0, (self.arena_h - self.view_h) * 0.5)
        self.zoom = 1.0

    def update(self, ships, mode="FOLLOW", shake=0.0):
        alive = [s for s in ships if s is not None and s.health > 0]
        if mode == "ARENA" or not alive:
            self.zoom = self.min_zoom
            self.x = 0.0
            self.y = 0.0
            return self.x, self.y, self.zoom

        if len(alive) >= 2:
            xs = [s.x for s in alive]
            ys = [s.y for s in alive]
            span_x = max(xs) - min(xs) + 340.0
            span_y = max(ys) - min(ys) + 260.0
            tgt_z = min(1.0, max(self.min_zoom, min(self.view_w / max(1.0, span_x), self.view_h / max(1.0, span_y))))
            cx = (min(xs) + max(xs)) * 0.5
            cy = (min(ys) + max(ys)) * 0.5
        else:
            tgt_z = 1.0
            cx = alive[0].x
            cy = alive[0].y

        self.zoom = max(self.min_zoom, min(1.0, self.zoom + (tgt_z - self.zoom) * 0.12))
        vis_w = min(self.arena_w, self.view_w / max(self.min_zoom, self.zoom))
        vis_h = min(self.arena_h, self.view_h / max(self.min_zoom, self.zoom))
        tx = max(0.0, min(self.arena_w - vis_w, cx - vis_w * 0.5))
        ty = max(0.0, min(self.arena_h - vis_h, cy - vis_h * 0.5))
        self.x += (tx - self.x) * 0.16
        self.y += (ty - self.y) * 0.16
        if shake > 0.0:
            self.x += random.uniform(-shake, shake)
            self.y += random.uniform(-shake, shake)
        self.x = max(0.0, min(self.arena_w - vis_w, self.x))
        self.y = max(0.0, min(self.arena_h - vis_h, self.y))
        return self.x, self.y, self.zoom

    def visible_rect(self):
        vis_w = min(self.arena_w, self.view_w / max(self.min_zoom, self.zoom))
        vis_h = min(self.arena_h, self.view_h / max(self.min_zoom, self.zoom))
        vw = max(1, min(int(self.arena_w), int(round(vis_w))))
        vh = max(1, min(int(self.arena_h), int(round(vis_h))))
        vx = max(0, min(int(self.arena_w) - vw, int(round(self.x))))
        vy = max(0, min(int(self.arena_h) - vh, int(round(self.y))))
        return vx, vy, vw, vh


def draw_radar_arrows(canvas, fonts, me_ship, targets, cam_x, cam_y, view_w, view_h, zoom):
    if not me_ship or me_ship.health <= 0:
        return
    pad = 42
    top_pad = 84
    vis_w = view_w / max(0.1, zoom)
    vis_h = view_h / max(0.1, zoom)
    for t in targets:
        if t is None or t is me_ship or t.health <= 0:
            continue
        sx = (t.x - cam_x) * zoom
        sy = (t.y - cam_y) * zoom
        if 20 <= sx <= view_w - 20 and top_pad <= sy <= view_h - 20:
            continue
        cx, cy = view_w * 0.5, view_h * 0.5
        ang = math.atan2(sy - cy, sx - cx)
        ax = max(pad, min(view_w - pad, cx + math.cos(ang) * (view_w * 0.45)))
        ay = max(top_pad, min(view_h - pad, cy + math.sin(ang) * (view_h * 0.41)))
        is_boss = t.__class__.__name__ == "BossShip"
        col = RED if is_boss else (GOLD if getattr(t, "side", "") == "left" else MAGENTA)
        p1 = (ax + math.cos(ang) * 14, ay + math.sin(ang) * 14)
        p2 = (ax + math.cos(ang + 2.4) * 11, ay + math.sin(ang + 2.4) * 11)
        p3 = (ax + math.cos(ang - 2.4) * 11, ay + math.sin(ang - 2.4) * 11)
        pygame.draw.polygon(canvas, col, (p1, p2, p3))
        pygame.draw.polygon(canvas, CYAN, (p1, p2, p3), 1)
        dist_m = int(math.hypot(t.x - (cam_x + vis_w * 0.5), t.y - (cam_y + vis_h * 0.5)) / 10.0)
        lbl = fonts["tiny"].render(f"{dist_m}m", True, col)
        canvas.blit(lbl, (int(ax - lbl.get_width() // 2), int(ay + 14)))
