import math
import pygame
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GOLD, GREEN, WHITE, GRAY, DARK_GRAY
from lifecycle import handle_common_event, is_back_event


def fit_surf(text, font, color, max_w, alt_font=None):
    surf = font.render(str(text), True, color)
    if max_w > 0 and surf.get_width() > max_w:
        if alt_font is not None:
            surf = alt_font.render(str(text), True, color)
        if surf.get_width() > max_w:
            sc = max_w / float(surf.get_width())
            nh = max(12, int(round(surf.get_height() * sc)))
            surf = pygame.transform.smoothscale(surf, (max(1, int(max_w)), nh))
    return surf


def wrap_text(text, font, max_w, max_lines=3):
    words = str(text).split()
    lines, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if cur and font.size(cand)[0] > max_w:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def draw_aaa_btn(surf, rect, text, font, border_col, bg_col=(18, 28, 54), text_col=WHITE, pressed=False, accent_bar=False):
    r = rect.move(0, 2) if pressed else rect
    fill = (min(255, bg_col[0] + 18), min(255, bg_col[1] + 22), min(255, bg_col[2] + 30)) if pressed else bg_col
    pygame.draw.rect(surf, fill, r, border_radius=12)
    top_hi = pygame.Rect(r.x + 6, r.y + 3, max(8, r.width - 12), 4)
    pygame.draw.rect(surf, (*border_col[:3],), top_hi, border_radius=2) if False else pygame.draw.line(surf, border_col, (r.x + 12, r.y + 3), (r.right - 12, r.y + 3), 2)
    if accent_bar:
        pygame.draw.rect(surf, border_col, (r.x + 4, r.y + 8, 5, max(8, r.height - 16)), border_radius=3)
    pygame.draw.rect(surf, WHITE if pressed else border_col, r, width=3 if pressed else 2, border_radius=12)
    ts = fit_surf(text, font, text_col, r.width - 20)
    surf.blit(ts, (r.centerx - ts.get_width() // 2, r.centery - ts.get_height() // 2))


def draw_stat_bar(surf, x, y, w, h, ratio, col, label, val_txt, font):
    r = max(0.0, min(1.0, float(ratio)))
    t1 = font.render(label, True, GRAY)
    t2 = font.render(val_txt, True, WHITE)
    surf.blit(t1, (x, y))
    surf.blit(t2, (x + w - t2.get_width(), y))
    by = y + t1.get_height() + 4
    pygame.draw.rect(surf, (18, 26, 46), (x, by, w, h), border_radius=5)
    if r > 0:
        pygame.draw.rect(surf, col, (x, by, max(8, int(w * r)), h), border_radius=5)
    pygame.draw.rect(surf, DARK_GRAY, (x, by, w, h), width=1, border_radius=5)


def draw_safe_header(canvas, fonts, title, back_txt="< BACK", right_txt=None, right_col=GOLD, pressed_pos=None):
    pygame.draw.rect(canvas, (8, 14, 28), (0, 0, WIDTH, 86))
    pygame.draw.line(canvas, CYAN, (0, 86), (WIDTH, 86), 2)
    back_r = pygame.Rect(44, 20, 166, 52)
    is_p = bool(pressed_pos and back_r.inflate(10, 10).collidepoint(*pressed_pos))
    draw_aaa_btn(canvas, back_r, back_txt, fonts["ui_bold"], GRAY, (20, 30, 52), WHITE, pressed=is_p)
    rx_limit = WIDTH - 44
    if right_txt:
        rs = fit_surf(right_txt, fonts["hud"], right_col, 380)
        pill = pygame.Rect(WIDTH - 44 - rs.get_width() - 28, 22, rs.get_width() + 28, 48)
        pygame.draw.rect(canvas, PANEL_BG, pill, border_radius=10)
        pygame.draw.rect(canvas, right_col, pill, width=2, border_radius=10)
        canvas.blit(rs, (pill.centerx - rs.get_width() // 2, pill.centery - rs.get_height() // 2))
        rx_limit = pill.x - 16
    free_l = back_r.right + 16
    ts = fit_surf(title, fonts["h1"], GOLD, max(200, rx_limit - free_l), fonts["h2"])
    tx = max(free_l, min(rx_limit - ts.get_width(), WIDTH // 2 - ts.get_width() // 2))
    canvas.blit(ts, (tx, 46 - ts.get_height() // 2))
    return back_r


class ScrollView:
    def __init__(self, rect):
        self.rect = pygame.Rect(rect)
        self.scroll_y = 0.0
        self.max_scroll = 0.0
        self.vel_y = 0.0
        self.dragging = False

    def set_content_height(self, total_h):
        self.max_scroll = max(0.0, float(total_h) - float(self.rect.height))
        self.scroll_y = max(0.0, min(self.max_scroll, self.scroll_y))

    def step_inertia(self):
        if not self.dragging and abs(self.vel_y) > 0.3:
            self.scroll_y = max(0.0, min(self.max_scroll, self.scroll_y + self.vel_y))
            self.vel_y *= 0.86
            if self.scroll_y <= 0.0 or self.scroll_y >= self.max_scroll:
                self.vel_y = 0.0

    def draw_scrollbar(self, canvas, col=CYAN):
        if self.max_scroll <= 2.0:
            return
        track = pygame.Rect(self.rect.right - 8, self.rect.y + 6, 5, self.rect.height - 12)
        pygame.draw.rect(canvas, (24, 34, 58), track, border_radius=3)
        ratio = self.rect.height / float(self.rect.height + self.max_scroll)
        th = max(28, int(track.height * ratio))
        ty = track.y + int((track.height - th) * (self.scroll_y / max(1.0, self.max_scroll)))
        pygame.draw.rect(canvas, col, (track.x, ty, track.width, th), border_radius=3)


class UITapTracker:
    def __init__(self):
        self.active_fid = None
        self.down_pos = None
        self.cur_pos = None
        self.last_y = 0.0
        self.drag_dist = 0.0
        self.scrolling = False

    def pressed_pos(self):
        return None if (self.scrolling or self.cur_pos is None) else self.cur_pos

    def _ev_pos(self, ev, viewport):
        if ev.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
            return ("f", getattr(ev, "touch_id", 0), ev.finger_id), viewport.norm_to_logical(ev.x, ev.y)
        if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
            if getattr(ev, "touch", False):
                return None, None
            if ev.type != pygame.MOUSEMOTION and getattr(ev, "button", 1) != 1:
                return None, None
            return "mouse", viewport.screen_to_logical(*ev.pos)
        return None, None

    def process(self, viewport, sfx=None, scroll_views=None):
        sv_list = scroll_views or []
        quit_req = False
        back_req = False
        tap_pair = None

        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport):
                quit_req = True
                continue
            if is_back_event(ev):
                back_req = True
                continue
            if ev.type == pygame.MOUSEWHEEL:
                mp = viewport.screen_to_logical(*pygame.mouse.get_pos())
                for sv in sv_list:
                    if sv.rect.collidepoint(*mp):
                        sv.scroll_y = max(0.0, min(sv.max_scroll, sv.scroll_y - ev.y * 48))
                continue

            fid, pos = self._ev_pos(ev, viewport)
            if fid is None or pos is None:
                continue
            lx, ly = pos

            if ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN):
                self.active_fid = fid
                self.down_pos = (lx, ly)
                self.cur_pos = (lx, ly)
                self.last_y = float(ly)
                self.drag_dist = 0.0
                self.scrolling = False
                for sv in sv_list:
                    sv.dragging = False
                    if sv.rect.collidepoint(lx, ly):
                        sv.vel_y = 0.0
            elif ev.type in (pygame.FINGERMOTION, pygame.MOUSEMOTION) and fid == self.active_fid and self.down_pos:
                self.cur_pos = (lx, ly)
                self.drag_dist = max(self.drag_dist, math.hypot(lx - self.down_pos[0], ly - self.down_pos[1]))
                dy = float(ly) - self.last_y
                self.last_y = float(ly)
                if self.drag_dist > 14.0:
                    for sv in sv_list:
                        if sv.max_scroll > 0 and sv.rect.collidepoint(*self.down_pos):
                            self.scrolling = True
                            sv.dragging = True
                            sv.scroll_y = max(0.0, min(sv.max_scroll, sv.scroll_y - dy))
                            sv.vel_y = -dy * 0.75
            elif ev.type in (pygame.FINGERUP, pygame.MOUSEBUTTONUP) and fid == self.active_fid:
                if not self.scrolling and self.drag_dist <= 20.0 and self.down_pos is not None:
                    tap_pair = (self.down_pos, (lx, ly))
                self.active_fid = None
                self.down_pos = None
                self.cur_pos = None
                self.scrolling = False
                for sv in sv_list:
                    sv.dragging = False

        for sv in sv_list:
            sv.step_inertia()
        return quit_req, back_req, tap_pair


def hit_tap(rect, tap_pair, slop=10, clip_rect=None):
    if not tap_pair:
        return False
    (dx, dy), (ux, uy) = tap_pair
    if clip_rect is not None and not (clip_rect.collidepoint(dx, dy) or clip_rect.collidepoint(ux, uy)):
        return False
    r = rect.inflate(slop * 2, slop * 2)
    return r.collidepoint(dx, dy) or r.collidepoint(ux, uy)
