import math
import random
import pygame
from config import ARENA_W, ARENA_H, CYAN, GREEN, GOLD, MAGENTA, RED, PURPLE, YELLOW, WHITE


class Camera2D:
    def __init__(self, view_w, view_h, arena_w, arena_h):
        self.view_w, self.view_h = float(view_w), float(view_h)
        self.arena_w, self.arena_h = float(arena_w), float(arena_h)
        self.x = self.y = 0.0
        self.zoom = self.min_zoom = min(self.view_w / self.arena_w, self.view_h / self.arena_h)

    def reset(self): self.x = self.y = 0.0; self.zoom = 1.0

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
    rx, ry, rad = 112, 134, 48
    pygame.draw.circle(canvas, (10, 16, 30), (rx, ry), rad)
    pygame.draw.circle(canvas, CYAN, (rx, ry), rad, 2)
    pygame.draw.circle(canvas, (26, 44, 72), (rx, ry), rad // 2, 1)
    def _pt(x, y):
        nx = max(-0.92, min(0.92, ((x / float(ARENA_W)) - 0.5) * 2.0))
        ny = max(-0.92, min(0.92, ((y / float(ARENA_H)) - 0.5) * 2.0))
        return int(rx + nx * rad), int(ry + ny * rad)
    if hazards and getattr(hazards, "active_kind", None) in ("black_hole", "ion_nebula", "wormholes"):
        pygame.draw.circle(canvas, PURPLE, _pt(*hazards.pos1), 4)
    for pu in powerups:
        pygame.draw.circle(canvas, YELLOW, _pt(pu.x, pu.y), 2)
    for en in enemies:
        if en and en.health > 0:
            is_b = en.__class__.__name__ == "BossShip"
            pygame.draw.circle(canvas, GOLD if is_b else RED, _pt(en.x, en.y), 5 if is_b else 3)
    for al in allies:
        if al and al is not me_ship and al.health > 0:
            pygame.draw.circle(canvas, GREEN, _pt(al.x, al.y), 4)
    if me_ship and me_ship.health > 0:
        pygame.draw.circle(canvas, WHITE, _pt(me_ship.x, me_ship.y), 4)
