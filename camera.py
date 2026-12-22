import random
import pygame
from config import ARENA_W, ARENA_H, CYAN, GREEN, GOLD, RED, PURPLE, YELLOW, WHITE

_RADAR_BASE = None


class Camera2D:
    def __init__(self, view_w, view_h, arena_w, arena_h):
        self.view_w, self.view_h = float(view_w), float(view_h)
        self.arena_w, self.arena_h = float(arena_w), float(arena_h)
        self.x = self.y = 0.0
        self.zoom = self.min_zoom = min(self.view_w / self.arena_w, self.view_h / self.arena_h)

    def reset(self):
        self.x = self.y = 0.0
        self.zoom = 1.0

    def update(self, ships, mode="FOLLOW", shake=0.0):
        self.zoom = self.min_zoom
        sx = random.uniform(-shake, shake) if shake > 0.5 else 0.0
        sy = random.uniform(-shake, shake) if shake > 0.5 else 0.0
        self.x, self.y = sx, sy
        return sx, sy, self.zoom

    def visible_rect(self):
        return 0, 0, int(self.arena_w), int(self.arena_h)


def draw_radar_arrows(canvas, fonts, me_ship, targets, cam_x, cam_y, view_w, view_h, zoom):
    return


def draw_tactical_minimap(canvas, me_ship, allies, enemies, powerups, hazards):
    global _RADAR_BASE
    rx, ry, rad = 64, 122, 38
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
