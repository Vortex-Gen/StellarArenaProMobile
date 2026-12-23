import math
import pygame
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GOLD, GREEN, WHITE, GRAY, DARK_GRAY
from lifecycle import handle_common_event, is_back_event

_FIT_CACHE, _GLASS_CACHE, _SHEEN_CACHE = {}, {}, {}


def fit_surf(text, font, color, max_w, alt_font=None):
    key = (id(font), str(text), tuple(color[:3]), int(max_w), id(alt_font) if alt_font else 0)
    hit = _FIT_CACHE.get(key)
    if hit is not None: return hit
    if len(_FIT_CACHE) > 260: _FIT_CACHE.clear()
    surf = font.render(str(text), True, color)
    if max_w > 0 and surf.get_width() > max_w:
        if alt_font is not None: surf = alt_font.render(str(text), True, color)
        if surf.get_width() > max_w:
            sc = max_w / float(surf.get_width())
            surf = pygame.transform.smoothscale(surf, (max(1, int(max_w)), max(12, int(round(surf.get_height() * sc)))))
    _FIT_CACHE[key] = surf
    return surf


def wrap_text(text, font, max_w, max_lines=3):
    words, lines, cur = str(text).split(), [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if cur and font.size(cand)[0] > max_w:
            lines.append(cur); cur = w
            if len(lines) >= max_lines - 1: break
        else: cur = cand
    if cur: lines.append(cur)
    return lines


def _chamfer_pts(r, cut=10):
    c = min(cut, r.width // 4, r.height // 3)
    return [(r.x + c, r.y), (r.right - c, r.y), (r.right, r.y + c), (r.right, r.bottom - c),
            (r.right - c, r.bottom), (r.x + c, r.bottom), (r.x, r.bottom - c), (r.x, r.y + c)]


def draw_glass_panel(surf, rect, border_col=CYAN, alpha=138, cut=12):
    key = (rect.width, rect.height, tuple(border_col[:3]), int(alpha), int(cut))
    panel = _GLASS_CACHE.get(key)
    if panel is None:
        if len(_GLASS_CACHE) > 48: _GLASS_CACHE.clear()
        panel = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        lr = pygame.Rect(0, 0, rect.width, rect.height)
        pts = _chamfer_pts(lr, cut)
        pygame.draw.polygon(panel, (8, 13, 26, alpha), pts)
        pygame.draw.polygon(panel, (*border_col[:3], 125), pts, 1)
        c = min(cut, rect.width // 4, rect.height // 3)
        for p1, p2 in (((c, 1), (c + 26, 1)), ((rect.width - c - 26, rect.height - 2), (rect.width - c, rect.height - 2))):
            pygame.draw.line(panel, (*border_col[:3], 220), p1, p2, 2)
        _GLASS_CACHE[key] = panel
    surf.blit(panel, rect.topleft)


def _get_sheen(w, h, col):
    k = (w, h, tuple(col[:3]))
    s = _SHEEN_CACHE.get(k)
    if s is None:
        if len(_SHEEN_CACHE) > 24: _SHEEN_CACHE.clear()
        s = pygame.Surface((56, h), pygame.SRCALPHA)
        for x in range(56):
            a = int(38 * (math.sin((x / 55.0) * math.pi) ** 1.8))
            pygame.draw.line(s, (min(255, col[0] + 90), min(255, col[1] + 90), min(255, col[2] + 90), a), (x + 12, 0), (x - 12, h), 1)
        _SHEEN_CACHE[k] = s
    return s


def _draw_btn_icon(surf, icon, cx, cy, col):
    if icon == "play": pygame.draw.polygon(surf, col, [(cx - 6, cy - 8), (cx + 9, cy), (cx - 6, cy + 8)])
    elif icon == "store":
        pygame.draw.rect(surf, col, (cx - 8, cy - 5, 16, 12), width=2, border_radius=2)
        pygame.draw.arc(surf, col, (cx - 5, cy - 11, 10, 10), 0, math.pi, 2)
    elif icon == "chip":
        pygame.draw.rect(surf, col, (cx - 7, cy - 7, 14, 14), width=2, border_radius=2)
        pygame.draw.rect(surf, col, (cx - 3, cy - 3, 6, 6))
    elif icon == "wifi":
        for rad in (4, 8, 12): pygame.draw.arc(surf, col, (cx - rad, cy - rad + 4, rad * 2, rad * 2), 0.7, 2.45, 2)
    elif icon == "crown":
        pygame.draw.polygon(surf, col, [(cx - 9, cy + 6), (cx - 9, cy - 4), (cx - 3, cy + 1), (cx, cy - 7), (cx + 3, cy + 1), (cx + 9, cy - 4), (cx + 9, cy + 6)])
    elif icon == "lock":
        pygame.draw.rect(surf, col, (cx - 6, cy - 2, 12, 9), border_radius=2)
        pygame.draw.arc(surf, col, (cx - 4, cy - 8, 8, 9), 0, math.pi, 2)
    elif icon == "gear": pygame.draw.circle(surf, col, (cx, cy), 7, 2); pygame.draw.circle(surf, col, (cx, cy), 3)
    elif icon == "trophy":
        pygame.draw.polygon(surf, col, [(cx - 7, cy - 7), (cx + 7, cy - 7), (cx + 4, cy + 2), (cx - 4, cy + 2)])
        pygame.draw.line(surf, col, (cx, cy + 2), (cx, cy + 7), 2); pygame.draw.line(surf, col, (cx - 5, cy + 7), (cx + 5, cy + 7), 2)


def draw_aaa_btn(surf, rect, text, font, border_col, bg_col=(16, 25, 48), text_col=WHITE, pressed=False, accent_bar=False, icon=None, shimmer_t=0.0, bg_alpha=255):
    r = rect.move(0, 2) if pressed else rect
    base = (min(255, bg_col[0] + 24), min(255, bg_col[1] + 28), min(255, bg_col[2] + 38)) if pressed else bg_col
    pts = _chamfer_pts(r, 10)
    if bg_alpha < 255:
        gk = ("btn", r.width, r.height, tuple(base[:3]), tuple(border_col[:3]), int(bg_alpha), bool(pressed), bool(accent_bar))
        gp = _GLASS_CACHE.get(gk)
        if gp is None:
            if len(_GLASS_CACHE) > 96: _GLASS_CACHE.clear()
            gp = pygame.Surface((r.width, r.height + 4), pygame.SRCALPHA)
            lr = pygame.Rect(0, 0, r.width, r.height)
            lp = _chamfer_pts(lr, 10)
            if not pressed: pygame.draw.polygon(gp, (3, 6, 14, min(140, bg_alpha)), _chamfer_pts(lr.move(0, 3), 10))
            pygame.draw.polygon(gp, (*base[:3], int(bg_alpha)), lp)
            tp = [(10, 2), (r.width - 10, 2), (r.width - 3, 9), (r.width - 3, r.height // 2), (3, r.height // 2), (3, 9)]
            pygame.draw.polygon(gp, (min(255, base[0] + 18), min(255, base[1] + 22), min(255, base[2] + 32), min(230, int(bg_alpha) + 22)), tp)
            pygame.draw.polygon(gp, (255, 255, 255, 235) if pressed else (*border_col[:3], 225), lp, 3 if pressed else 2)
            if accent_bar: pygame.draw.rect(gp, (*border_col[:3], 240), (6, 10, 4, max(8, r.height - 20)), border_radius=2)
            _GLASS_CACHE[gk] = gp
        surf.blit(gp, r.topleft)
    else:
        if not pressed: pygame.draw.polygon(surf, (3, 6, 14), _chamfer_pts(r.move(0, 4), 10))
        pygame.draw.polygon(surf, base, pts)
        top_pts = [(r.x + 10, r.y + 2), (r.right - 10, r.y + 2), (r.right - 3, r.y + 9), (r.right - 3, r.centery), (r.x + 3, r.centery), (r.x + 3, r.y + 9)]
        pygame.draw.polygon(surf, (min(255, base[0] + 14), min(255, base[1] + 18), min(255, base[2] + 26)), top_pts)
    if shimmer_t > 0.0:
        prog = (shimmer_t * 0.55) % 2.4
        if prog < 1.0:
            sheen = _get_sheen(r.width, max(12, r.height - 6), border_col)
            sx = int(r.x + 6 + prog * max(1, r.width - 68))
            old_clip = surf.get_clip()
            surf.set_clip(r.inflate(-10, -6))
            surf.blit(sheen, (sx, r.y + 3))
            surf.set_clip(old_clip)
        b_pulse = 0.5 + 0.5 * math.sin(shimmer_t * 2.5)
        rim_g = tuple(min(255, int(c * (0.75 + 0.35 * b_pulse))) for c in border_col[:3])
        pygame.draw.polygon(surf, rim_g, pts, 3)
    else:
        pygame.draw.polygon(surf, WHITE if pressed else border_col, pts, 3 if pressed else 2)
    if accent_bar: pygame.draw.rect(surf, border_col, (r.x + 6, r.y + 10, 4, max(8, r.height - 20)), border_radius=2)
    c = min(10, r.width // 4, r.height // 3)
    pygame.draw.line(surf, WHITE, (r.x + c + 2, r.y + 2), (r.x + c + 20, r.y + 2), 2)
    if text:
        pad_l = 28 if icon else 0
        ts = fit_surf(text, font, WHITE if pressed else text_col, r.width - 20 - pad_l)
        if icon:
            ix = r.centerx - (24 + ts.get_width()) // 2 + 10
            _draw_btn_icon(surf, icon, ix, r.centery, border_col)
            surf.blit(ts, (ix + 16, r.centery - ts.get_height() // 2))
        else: surf.blit(ts, (r.centerx - ts.get_width() // 2, r.centery - ts.get_height() // 2))


def draw_rank_badge(surf, cx, cy, tier_name, col, size=22, ui_icons=None):
    ic = ui_icons.get(f"rank_{tier_name.lower()}") if ui_icons else None
    if ic:
        sz = max(24, int(size * 2.2))
        img = pygame.transform.smoothscale(ic, (sz, sz)) if ic.get_width() != sz else ic
        surf.blit(img, img.get_rect(center=(cx, cy)).topleft); return
    s = size
    pts = [(cx, cy - s), (cx + s, cy - s // 3), (cx + int(s * 0.7), cy + int(s * 0.75)), (cx, cy + s), (cx - int(s * 0.7), cy + int(s * 0.75)), (cx - s, cy - s // 3)]
    pygame.draw.polygon(surf, (14, 20, 38), pts); pygame.draw.polygon(surf, col, pts, 2)
    pygame.draw.polygon(surf, col, [(cx, cy - s // 2), (cx + s // 2, cy), (cx, cy + s // 2), (cx - s // 2, cy)])


def draw_stat_bar(surf, x, y, w, h, ratio, col, label, val_txt, font):
    r = max(0.0, min(1.0, float(ratio)))
    t1, t2 = fit_surf(label, font, GRAY, w // 2), fit_surf(val_txt, font, WHITE, w // 2)
    surf.blit(t1, (x, y)); surf.blit(t2, (x + w - t2.get_width(), y))
    by = y + t1.get_height() + 4
    pygame.draw.rect(surf, (18, 26, 46), (x, by, w, h), border_radius=5)
    if r > 0: pygame.draw.rect(surf, col, (x, by, max(8, int(w * r)), h), border_radius=5)
    pygame.draw.rect(surf, DARK_GRAY, (x, by, w, h), width=1, border_radius=5)


def draw_safe_header(canvas, fonts, title, back_txt="< BACK", right_txt=None, right_col=GOLD, pressed_pos=None):
    pygame.draw.rect(canvas, (8, 14, 28), (0, 0, WIDTH, 88)); pygame.draw.line(canvas, CYAN, (0, 88), (WIDTH, 88), 2)
    back_r = pygame.Rect(44, 20, 174, 54)
    draw_aaa_btn(canvas, back_r, back_txt, fonts["ui_bold"], GRAY, (20, 30, 52), WHITE, pressed=bool(pressed_pos and back_r.inflate(14, 14).collidepoint(*pressed_pos)))
    rx_limit = WIDTH - 44
    if right_txt:
        rs = fit_surf(right_txt, fonts["hud"], right_col, 380)
        pill = pygame.Rect(WIDTH - 44 - rs.get_width() - 28, 22, rs.get_width() + 28, 48)
        pygame.draw.polygon(canvas, PANEL_BG, _chamfer_pts(pill, 8)); pygame.draw.polygon(canvas, right_col, _chamfer_pts(pill, 8), 2)
        canvas.blit(rs, (pill.centerx - rs.get_width() // 2, pill.centery - rs.get_height() // 2)); rx_limit = pill.x - 16
    if title:
        ts = fit_surf(title, fonts["h1"], GOLD, max(180, rx_limit - (back_r.right + 16)), fonts["h2"])
        canvas.blit(ts, (max(back_r.right + 16, min(rx_limit - ts.get_width(), WIDTH // 2 - ts.get_width() // 2)), 46 - ts.get_height() // 2))
    return back_r


class ScrollView:
    def __init__(self, rect):
        self.rect, self.scroll_y, self.max_scroll, self.vel_y, self.dragging = pygame.Rect(rect), 0.0, 0.0, 0.0, False
    def set_content_height(self, total_h):
        self.max_scroll = max(0.0, float(total_h) - float(self.rect.height))
        self.scroll_y = max(0.0, min(self.max_scroll, self.scroll_y))
    def step_inertia(self):
        if not self.dragging and abs(self.vel_y) > 0.3:
            self.scroll_y = max(0.0, min(self.max_scroll, self.scroll_y + self.vel_y)); self.vel_y *= 0.86
            if self.scroll_y <= 0.0 or self.scroll_y >= self.max_scroll: self.vel_y = 0.0
    def draw_scrollbar(self, canvas, col=CYAN):
        if self.max_scroll <= 2.0: return
        tr = pygame.Rect(self.rect.right - 8, self.rect.y + 6, 5, self.rect.height - 12)
        pygame.draw.rect(canvas, (24, 34, 58), tr, border_radius=3)
        th = max(28, int(tr.height * (self.rect.height / float(self.rect.height + self.max_scroll))))
        pygame.draw.rect(canvas, col, (tr.x, tr.y + int((tr.height - th) * (self.scroll_y / max(1.0, self.max_scroll))), tr.width, th), border_radius=3)


class UITapTracker:
    def __init__(self):
        self.active_fid = self.down_pos = self.cur_pos = None
        self.last_y = self.last_x = self.drag_dist = self.swipe_dx = 0.0
        self.scrolling = False
    def pressed_pos(self): return None if (self.scrolling or self.cur_pos is None) else self.cur_pos
    def _ev_pos(self, ev, vp):
        if ev.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
            return ("f", getattr(ev, "touch_id", 0), ev.finger_id), vp.norm_to_logical(ev.x, ev.y)
        if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
            if getattr(ev, "touch", False) or (ev.type != pygame.MOUSEMOTION and getattr(ev, "button", 1) != 1) or (ev.type == pygame.MOUSEMOTION and not getattr(ev, "buttons", (0,))[0]):
                return None, None
            return "mouse", vp.screen_to_logical(*ev.pos)
        return None, None
    def process(self, viewport, sfx=None, scroll_views=None):
        sv_list, quit_req, back_req, tap_pair, self.swipe_dx = scroll_views or [], False, False, None, 0.0
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport): quit_req = True; continue
            if is_back_event(ev): back_req = True; continue
            if ev.type == pygame.MOUSEWHEEL:
                mp = viewport.screen_to_logical(*pygame.mouse.get_pos())
                for sv in sv_list:
                    if sv.rect.collidepoint(*mp): sv.scroll_y = max(0.0, min(sv.max_scroll, sv.scroll_y - ev.y * 48))
                continue
            fid, pos = self._ev_pos(ev, viewport)
            if fid is None or pos is None: continue
            lx, ly = pos
            if ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN) and self.active_fid is None:
                self.active_fid, self.down_pos, self.cur_pos, self.last_x, self.last_y, self.drag_dist, self.scrolling = fid, (lx, ly), (lx, ly), float(lx), float(ly), 0.0, False
                for sv in sv_list:
                    sv.dragging = False
                    if sv.rect.collidepoint(lx, ly): sv.vel_y = 0.0
            elif ev.type in (pygame.FINGERMOTION, pygame.MOUSEMOTION) and fid == self.active_fid and self.down_pos:
                self.cur_pos = (lx, ly); self.drag_dist = max(self.drag_dist, math.hypot(lx - self.down_pos[0], ly - self.down_pos[1]))
                dx, dy = float(lx) - self.last_x, float(ly) - self.last_y; self.last_x, self.last_y = float(lx), float(ly); self.swipe_dx += dx
                if self.drag_dist > 20.0:
                    for sv in sv_list:
                        if sv.max_scroll > 0 and sv.rect.collidepoint(*self.down_pos):
                            self.scrolling = sv.dragging = True; sv.scroll_y = max(0.0, min(sv.max_scroll, sv.scroll_y - dy)); sv.vel_y = -dy * 0.75
            elif ev.type in (pygame.FINGERUP, pygame.MOUSEBUTTONUP) and fid == self.active_fid:
                if not self.scrolling and self.drag_dist <= 36.0 and self.down_pos is not None: tap_pair = (self.down_pos, (lx, ly))
                self.active_fid = self.down_pos = self.cur_pos = None; self.scrolling = False
                for sv in sv_list: sv.dragging = False
        for sv in sv_list: sv.step_inertia()
        return quit_req, back_req, tap_pair


def hit_tap(rect, tap_pair, slop=16, clip_rect=None):
    if not tap_pair: return False
    (dx, dy), (ux, uy) = tap_pair
    if clip_rect is not None and not (clip_rect.collidepoint(dx, dy) or clip_rect.collidepoint(ux, uy)): return False
    r = rect.inflate(slop * 2, slop * 2)
    return r.collidepoint(dx, dy) or r.collidepoint(ux, uy)
