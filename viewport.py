import pygame
from lifecycle import is_backgrounded
from paths import is_android
from platform_android import get_display_cutout_insets

class Viewport:
    def __init__(self, logical_w=1280, logical_h=720, sdl_scaled=False, fill_screen=True):
        self.logical_w, self.logical_h = int(logical_w), int(logical_h)
        self.sdl_scaled, self.fill_screen = bool(sdl_scaled), bool(fill_screen)
        self.win_w, self.win_h = int(logical_w), int(logical_h)
        self.scale = self.scale_x = self.scale_y = 1.0
        self.offset_x = self.offset_y = 0
        self.dst_rect = pygame.Rect(0, 0, self.logical_w, self.logical_h)
        self._scaled_cache, self._cached_size, self._fast_scale, self._bars_dirty = None, (0, 0), is_android(), 4

    def set_fill(self, enabled):
        self.fill_screen = bool(enabled)
        self.handle_resize(self.win_w, self.win_h)

    def handle_resize(self, win_w, win_h):
        if win_w <= 0 or win_h <= 0: return
        self.win_w, self.win_h = int(win_w), int(win_h)
        if self.fill_screen:
            self.offset_x = self.offset_y = 0
            self.scale_x, self.scale_y = self.win_w / float(self.logical_w), self.win_h / float(self.logical_h)
            self.scale = min(self.scale_x, self.scale_y)
            self.dst_rect = pygame.Rect(0, 0, self.win_w, self.win_h)
        else:
            l_in, t_in, r_in, b_in = get_display_cutout_insets()
            if is_android() and self.win_w > self.win_h * 1.85:
                pad = max(16, int(self.win_w * 0.015)); l_in, r_in = max(l_in, pad), max(r_in, pad)
            sw, sh = max(320, self.win_w - l_in - r_in), max(240, self.win_h - t_in - b_in)
            self.scale = self.scale_x = self.scale_y = min(sw / float(self.logical_w), sh / float(self.logical_h))
            dw, dh = max(1, int(round(self.logical_w * self.scale))), max(1, int(round(self.logical_h * self.scale)))
            self.offset_x, self.offset_y = l_in + (sw - dw) // 2, t_in + (sh - dh) // 2
            self.dst_rect = pygame.Rect(self.offset_x, self.offset_y, dw, dh)
        self._bars_dirty = 4

    def screen_to_logical(self, sx, sy):
        if self.sdl_scaled: return max(0, min(self.logical_w - 1, int(round(sx)))), max(0, min(self.logical_h - 1, int(round(sy))))
        if self.scale_x <= 0 or self.scale_y <= 0: return 0, 0
        return (max(0, min(self.logical_w - 1, int((sx - self.offset_x) / self.scale_x))), max(0, min(self.logical_h - 1, int((sy - self.offset_y) / self.scale_y))))

    def norm_to_logical(self, nx, ny):
        if self.sdl_scaled: return (max(0, min(self.logical_w - 1, int(round(float(nx) * self.logical_w)))), max(0, min(self.logical_h - 1, int(round(float(ny) * self.logical_h)))))
        return self.screen_to_logical(float(nx) * self.win_w, float(ny) * self.win_h)

    def present(self, screen, canvas):
        if is_backgrounded(): return
        cur = pygame.display.get_surface()
        if cur is not None: screen = cur
        if screen is None: return
        try:
            if self.sdl_scaled: screen.blit(canvas, (0, 0)); pygame.display.flip(); return
            sw, sh = screen.get_size()
            if sw <= 0 or sh <= 0: return
            if (sw, sh) != (self.win_w, self.win_h): self.handle_resize(sw, sh)
            if self.dst_rect.size == (self.logical_w, self.logical_h) and self.offset_x == 0 and self.offset_y == 0:
                screen.blit(canvas, (0, 0))
            else:
                if not self.fill_screen and self._bars_dirty > 0:
                    screen.fill((4, 7, 16)); pygame.draw.rect(screen, (0, 120, 175), self.dst_rect.inflate(2, 2), 1); self._bars_dirty -= 1
                if self._fast_scale and self.offset_x == 0 and self.offset_y == 0 and self.dst_rect.size == (sw, sh):
                    try:
                        pygame.transform.scale(canvas, (sw, sh), screen)
                        pygame.display.flip(); return
                    except Exception: pass
                if self._cached_size != self.dst_rect.size or self._scaled_cache is None:
                    try: self._scaled_cache = pygame.Surface(self.dst_rect.size).convert(screen)
                    except Exception: self._scaled_cache = pygame.Surface(self.dst_rect.size).convert()
                    self._cached_size = self.dst_rect.size
                if self._fast_scale: pygame.transform.scale(canvas, self.dst_rect.size, self._scaled_cache)
                else: pygame.transform.smoothscale(canvas, self.dst_rect.size, self._scaled_cache)
                screen.blit(self._scaled_cache, self.dst_rect.topleft)
            pygame.display.flip()
        except pygame.error: pass
