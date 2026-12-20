import time
import pygame
from paths import is_android


class Viewport:
    def __init__(self, logical_w=1280, logical_h=720, sdl_scaled=False):
        self.logical_w = int(logical_w)
        self.logical_h = int(logical_h)
        self.sdl_scaled = bool(sdl_scaled)
        self.win_w = int(logical_w)
        self.win_h = int(logical_h)
        self.scale = 1.0
        self.offset_x = 0
        self.offset_y = 0
        self.dst_rect = pygame.Rect(0, 0, self.logical_w, self.logical_h)
        self._scaled_cache = None
        self._cached_size = (0, 0)
        self._last_sync_ts = 0.0
        self._android_fast_scale = is_android()

    def handle_resize(self, win_w, win_h):
        if win_w <= 0 or win_h <= 0: return
        self.win_w = int(win_w); self.win_h = int(win_h)
        sx = self.win_w / float(self.logical_w); sy = self.win_h / float(self.logical_h)
        self.scale = min(sx, sy)
        dw = max(1, int(round(self.logical_w * self.scale)))
        dh = max(1, int(round(self.logical_h * self.scale)))
        self.offset_x = (self.win_w - dw) // 2
        self.offset_y = (self.win_h - dh) // 2
        self.dst_rect = pygame.Rect(self.offset_x, self.offset_y, dw, dh)

    def _query_android_view_size(self):
        if not is_android(): return 0, 0
        try:
            from jnius import autoclass
            SDLActivity = autoclass("org.libsdl.app.SDLActivity")
            surf = getattr(SDLActivity, "mSurface", None)
            if surf is not None:
                w, h = int(surf.getWidth()), int(surf.getHeight())
                if w > 0 and h > 0: return w, h
        except Exception: pass
        try:
            from jnius import autoclass
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            if act is not None:
                decor = act.getWindow().getDecorView()
                if decor is not None:
                    w, h = int(decor.getWidth()), int(decor.getHeight())
                    if w > 0 and h > 0: return w, h
        except Exception: pass
        return 0, 0

    def _sync_sdl_window(self, force=False):
        now = time.monotonic()
        if not force and (now - self._last_sync_ts) < 0.8 and self.win_w != self.logical_w: return
        self._last_sync_ts = now
        pw, ph = self._query_android_view_size()
        if pw <= 0 or ph <= 0:
            try:
                ds = pygame.display.get_desktop_sizes()
                if ds and ds[0][0] > 0 and ds[0][1] > 0: pw, ph = int(ds[0][0]), int(ds[0][1])
            except Exception: pass
        if pw <= 0 or ph <= 0:
            try:
                ws = pygame.display.get_window_size()
                if ws and ws[0] > 0 and ws[1] > 0: pw, ph = int(ws[0]), int(ws[1])
            except Exception: pass
        if pw > 0 and ph > 0:
            if self.logical_w > self.logical_h and pw < ph: pw, ph = ph, pw
            if (pw, ph) != (self.win_w, self.win_h): self.handle_resize(pw, ph)

    def screen_to_logical(self, sx, sy):
        if self.sdl_scaled:
            return max(0, min(self.logical_w - 1, int(round(sx)))), max(0, min(self.logical_h - 1, int(round(sy))))
        if self.scale <= 0: return 0, 0
        lx = int((sx - self.offset_x) / self.scale); ly = int((sy - self.offset_y) / self.scale)
        return max(0, min(self.logical_w - 1, lx)), max(0, min(self.logical_h - 1, ly))

    def norm_to_logical(self, nx, ny):
        if self.sdl_scaled:
            self._sync_sdl_window()
            if self.scale > 0:
                lx = int((float(nx) * self.win_w - self.offset_x) / self.scale)
                ly = int((float(ny) * self.win_h - self.offset_y) / self.scale)
                return max(0, min(self.logical_w - 1, lx)), max(0, min(self.logical_h - 1, ly))
        return self.screen_to_logical(float(nx) * self.win_w, float(ny) * self.win_h)

    def present(self, screen, canvas):
        if self.sdl_scaled:
            self._sync_sdl_window(); screen.blit(canvas, (0, 0)); pygame.display.flip(); return
        sw, sh = screen.get_size()
        if (sw, sh) != (self.win_w, self.win_h): self.handle_resize(sw, sh)
        if self.dst_rect.size == (self.logical_w, self.logical_h): screen.blit(canvas, (0, 0))
        else:
            screen.fill((0, 0, 0))
            if self._cached_size != self.dst_rect.size or self._scaled_cache is None:
                self._scaled_cache = pygame.Surface(self.dst_rect.size).convert(); self._cached_size = self.dst_rect.size
            if self._android_fast_scale: pygame.transform.scale(canvas, self.dst_rect.size, self._scaled_cache)
            else: pygame.transform.smoothscale(canvas, self.dst_rect.size, self._scaled_cache)
            screen.blit(self._scaled_cache, self.dst_rect.topleft)
        pygame.display.flip()
