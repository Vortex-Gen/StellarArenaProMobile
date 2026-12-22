import pygame
from lifecycle import is_backgrounded
from paths import is_android


class Viewport:
    def __init__(self, logical_w=1280, logical_h=720, sdl_scaled=False, fill_screen=True):
        self.logical_w, self.logical_h = int(logical_w), int(logical_h)
        self.sdl_scaled, self.fill_screen = bool(sdl_scaled), bool(fill_screen)
        self.win_w, self.win_h = int(logical_w), int(logical_h)
        self.scale = self.scale_x = self.scale_y = 1.0
        self.offset_x = self.offset_y = 0
        self.dst_rect = pygame.Rect(0, 0, self.logical_w, self.logical_h)
        self._scaled_cache, self._cached_size, self._fast_scale, self._bars_dirty = None, (0, 0), is_android(), 3

    def set_fill(self, enabled):
        self.fill_screen = bool(enabled)
        self.handle_resize(self.win_w, self.win_h)

    def handle_resize(self, win_w, win_h):
        if win_w <= 0 or win_h <= 0: return
        self.win_w, self.win_h = int(win_w), int(win_h)
        sx, sy = self.win_w / float(self.logical_w), self.win_h / float(self.logical_h)
        if self.fill_screen:
            self.scale_x, self.scale_y, self.scale = sx, sy, min(sx, sy)
            self.offset_x = self.offset_y = 0
            self.dst_rect = pygame.Rect(0, 0, self.win_w, self.win_h)
        else:
            self.scale = self.scale_x = self.scale_y = min(sx, sy)
            dw, dh = max(1, int(round(self.logical_w * self.scale))), max(1, int(round(self.logical_h * self.scale)))
            self.offset_x, self.offset_y = (self.win_w - dw) // 2, (self.win_h - dh) // 2
            self.dst_rect = pygame.Rect(self.offset_x, self.offset_y, dw, dh)
        self._bars_dirty = 3

    def screen_to_logical(self, sx, sy):
        if self.sdl_scaled:
            return max(0, min(self.logical_w - 1, int(round(sx)))), max(0, min(self.logical_h - 1, int(round(sy))))
        if self.scale_x <= 0 or self.scale_y <= 0: return 0, 0
        return (max(0, min(self.logical_w - 1, int((sx - self.offset_x) / self.scale_x))),
                max(0, min(self.logical_h - 1, int((sy - self.offset_y) / self.scale_y))))

    def norm_to_logical(self, nx, ny):
        if self.sdl_scaled:
            return (max(0, min(self.logical_w - 1, int(round(float(nx) * self.logical_w)))),
                    max(0, min(self.logical_h - 1, int(round(float(ny) * self.logical_h)))))
        return self.screen_to_logical(float(nx) * self.win_w, float(ny) * self.win_h)

    def present(self, screen, canvas):
        if is_backgrounded() or screen is None: return
        try:
            if self.sdl_scaled:
                screen.blit(canvas, (0, 0)); pygame.display.flip(); return
            sw, sh = screen.get_size()
            if sw <= 0 or sh <= 0: return
            if (sw, sh) != (self.win_w, self.win_h): self.handle_resize(sw, sh)
            if self.dst_rect.size == (self.logical_w, self.logical_h) and self.offset_x == 0 and self.offset_y == 0:
                screen.blit(canvas, (0, 0))
            else:
                if self._bars_dirty > 0:
                    if self.offset_x > 0:
                        screen.fill((0, 0, 0), (0, 0, self.offset_x, sh)); screen.fill((0, 0, 0), (self.dst_rect.right, 0, sw - self.dst_rect.right, sh))
                    if self.offset_y > 0:
                        screen.fill((0, 0, 0), (0, 0, sw, self.offset_y)); screen.fill((0, 0, 0), (0, self.dst_rect.bottom, sw, sh - self.dst_rect.bottom))
                    self._bars_dirty -= 1
                if self._cached_size != self.dst_rect.size or self._scaled_cache is None:
                    self._scaled_cache = pygame.Surface(self.dst_rect.size).convert(); self._cached_size = self.dst_rect.size
                if self._fast_scale: pygame.transform.scale(canvas, self.dst_rect.size, self._scaled_cache)
                else: pygame.transform.smoothscale(canvas, self.dst_rect.size, self._scaled_cache)
                screen.blit(self._scaled_cache, self.dst_rect.topleft)
            pygame.display.flip()
        except pygame.error: pass
