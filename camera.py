import math
import pygame
from config import SAFE_MARGIN_X, SAFE_MARGIN_Y


class Camera2D:
    def __init__(self, world_w, world_h, view_w, view_h):
        self.world_w = world_w
        self.world_h = world_h
        self.view_w = view_w
        self.view_h = view_h
        self.x = max(0.0, (world_w - view_w) * 0.5)
        self.y = max(0.0, (world_h - view_h) * 0.5)

    def update(self, target_x, target_y, mode="FOLLOW", shake_x=0, shake_y=0):
        max_x = max(0.0, float(self.world_w - self.view_w))
        max_y = max(0.0, float(self.world_h - self.view_h))
        if mode == "FIT":
            tx = max(0.0, min(max_x, (target_x - self.view_w * 0.5) * 0.35 + max_x * 0.325))
            ty = max(0.0, min(max_y, (target_y - self.view_h * 0.5) * 0.35 + max_y * 0.325))
            lerp = 0.08
        else:
            tx = max(0.0, min(max_x, target_x - self.view_w * 0.5))
            ty = max(0.0, min(max_y, target_y - self.view_h * 0.5))
            lerp = 0.16

        self.x += (tx - self.x) * lerp
        self.y += (ty - self.y) * lerp
        self.x = max(0.0, min(max_x, self.x)) + shake_x
        self.y = max(0.0, min(max_y, self.y)) + shake_y

    def draw_radar_arrows(self, surface, fonts, targets, color):
        pad_x = SAFE_MARGIN_X + 18
        pad_top = SAFE_MARGIN_Y + 106
        pad_bot = 26
        cx, cy = self.view_w * 0.5, self.view_h * 0.5

        for t in targets:
            if getattr(t, "health", 1) <= 0:
                continue
            sx = t.x - self.x
            sy = t.y - self.y
            if pad_x <= sx <= self.view_w - pad_x and pad_top <= sy <= self.view_h - pad_bot:
                continue

            dx = sx - cx
            dy = sy - cy
            ang = math.atan2(dy, dx)
            ax = max(pad_x, min(self.view_w - pad_x, sx))
            ay = max(pad_top, min(self.view_h - pad_bot, sy))

            tip = (int(ax + math.cos(ang) * 10), int(ay + math.sin(ang) * 10))
            p2 = (int(ax + math.cos(ang + 2.4) * 9), int(ay + math.sin(ang + 2.4) * 9))
            p3 = (int(ax + math.cos(ang - 2.4) * 9), int(ay + math.sin(ang - 2.4) * 9))
            pygame.draw.polygon(surface, color, [tip, p2, p3])
