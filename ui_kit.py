import math, pygame
try:
    from PIL import Image, ImageDraw, ImageFilter
    _HAS_PIL = True
except Exception:
    _HAS_PIL = False
from assets_loader import LRUDict
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GOLD, GREEN, WHITE, GRAY, DARK_GRAY, RED, ORANGE
from lifecycle import handle_common_event, is_back_event, QUIT_TOKEN
from storage import save_db

_FIT_CACHE, _GLASS_CACHE, _SHEEN_CACHE, _BTN_CACHE, _ICON_SC_CACHE = LRUDict(280), LRUDict(220), LRUDict(32), LRUDict(400), LRUDict(64)

def fit_surf(text, font, color, max_w, alt_font=None):
    key = (id(font), str(text), tuple(color[:3]), int(max_w), id(alt_font) if alt_font else 0)
    hit = _FIT_CACHE.get_hit(key)
    if hit is not None: return hit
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
    c = max(2, min(cut, r.width // 4, r.height // 3))
    return [(r.x + c, r.y), (r.right - c, r.y), (r.right, r.y + c), (r.right, r.bottom - c),
            (r.right - c, r.bottom), (r.x + c, r.bottom), (r.x, r.bottom - c), (r.x, r.y + c)]

def draw_volumetric_rays(surf, pulse=0.0):
    return

def _fin_alpha(surf):
    return surf.convert_alpha() if pygame.display.get_surface() is not None else surf


def draw_glass_panel(surf, rect, border_col=CYAN, alpha=145, cut=12, radius=None, accent=None, border_alpha=185):
    col = accent if accent is not None else border_col
    rad = max(0, int(cut if radius is None else radius))
    al = max(24, min(255, int(alpha)))
    ba = max(30, min(255, int(border_alpha)))
    rw, rh = max(14, int(rect.width)), max(14, int(rect.height))
    key = ("gp9", rw, rh, rad, tuple(col[:3]), al, ba)
    panel = _GLASS_CACHE.get_hit(key)
    if panel is None:
        lr = pygame.Rect(4, 2, rw, rh)
        pts = _chamfer_pts(lr, rad)
        if _HAS_PIL:
            im = Image.new("RGBA", (rw + 8, rh + 10), (0, 0, 0, 0))
            sh = Image.new("RGBA", (rw + 8, rh + 10), (0, 0, 0, 0))
            ImageDraw.Draw(sh).polygon(_chamfer_pts(lr.move(0, 4), rad), fill=(2, 4, 12, min(200, al)))
            im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(3)))
            ov = Image.new("RGBA", (rw + 8, rh + 10), (0, 0, 0, 0))
            od = ImageDraw.Draw(ov)
            od.polygon(pts, fill=(8, 14, 30, al))
            c = max(2, min(rad, rw // 4, rh // 3))
            sheen_h = max(8, min(28, rh // 3))
            od.polygon([(4 + c, 3), (rw + 4 - c, 3), (rw, sheen_h), (8, sheen_h)], fill=(120, 195, 255, 22))
            for sy in range(8, rh - 4, 6):
                od.line([(8, sy), (rw, sy)], fill=(255, 255, 255, 5), width=1)
            od.polygon(pts, outline=(*col[:3], ba), width=1)
            bl = min(22, rw // 5)
            od.line([(4 + c, 2), (4 + c + bl, 2)], fill=(255, 255, 255, min(255, ba + 45)), width=1)
            od.line([(rw + 4 - c - bl, rh + 1), (rw + 4 - c, rh + 1)], fill=(*col[:3], min(255, ba + 50)), width=2)
            im = Image.alpha_composite(im, ov)
            panel = _fin_alpha(pygame.image.fromstring(im.tobytes(), im.size, "RGBA"))
        else:
            panel = _fin_alpha(pygame.Surface((rw + 8, rh + 10), pygame.SRCALPHA))
            pygame.draw.polygon(panel, (8, 14, 30, al), pts)
            pygame.draw.polygon(panel, (*col[:3], ba), pts, 1)
            c = max(2, min(rad, rw // 4, rh // 3))
            pygame.draw.line(panel, (220, 240, 255, min(255, ba)), (4 + c, 2), (4 + c + min(20, rw // 5), 2), 1)
        _GLASS_CACHE[key] = panel
    surf.blit(panel, (rect.x - 4, rect.y - 2))


def draw_glass_card(surf, rect, accent_col=CYAN, active=False, cut=14, alpha=210, border_alpha=205):
    draw_glass_panel(surf, rect, accent_col, alpha, cut, border_alpha=240 if active else border_alpha)
    if active:
        c = max(4, min(int(cut), rect.width // 4, rect.height // 3))
        pygame.draw.line(surf, accent_col, (rect.x + c, rect.y), (rect.x + c + min(26, rect.width // 4), rect.y), 2)
        pygame.draw.line(surf, accent_col, (rect.right - c - min(26, rect.width // 4), rect.bottom), (rect.right - c, rect.bottom), 2)
        pygame.draw.polygon(surf, accent_col, [(rect.right - 14, rect.y + 8), (rect.right - 10, rect.y + 12), (rect.right - 14, rect.y + 16), (rect.right - 18, rect.y + 12)])


def draw_glass_pill(surf, rect, accent_col=CYAN, alpha=215, border_alpha=200):
    draw_glass_panel(surf, rect, accent_col, alpha, max(6, rect.height // 3), border_alpha=border_alpha)


def draw_aaa_card(surf, rect, accent_col=CYAN, active=False, cut=14, alpha=210):
    draw_glass_card(surf, rect, accent_col, active, cut, alpha)

def _get_sheen(w, h, col):
    k = (w, h, tuple(col[:3])); s = _SHEEN_CACHE.get(k)
    if s is None:
        if len(_SHEEN_CACHE) > 32: _SHEEN_CACHE.clear()
        s = pygame.Surface((56, h), pygame.SRCALPHA)
        for x in range(56):
            a = int(46 * (math.sin((x / 55.0) * math.pi) ** 1.8))
            pygame.draw.line(s, (min(255, col[0] + 100), min(255, col[1] + 100), min(255, col[2] + 100), a), (x + 12, 0), (x - 12, h), 1)
        _SHEEN_CACHE[k] = s
    return s

def _draw_btn_icon(surf, icon, cx, cy, col):
    if icon == "play": pygame.draw.polygon(surf, col, [(cx - 6, cy - 8), (cx + 9, cy), (cx - 6, cy + 8)])
    elif icon == "store": pygame.draw.rect(surf, col, (cx - 8, cy - 5, 16, 12), 2, border_radius=2); pygame.draw.arc(surf, col, (cx - 5, cy - 11, 10, 10), 0, math.pi, 2)
    elif icon == "chip": pygame.draw.rect(surf, col, (cx - 7, cy - 7, 14, 14), 2, border_radius=2); pygame.draw.rect(surf, col, (cx - 3, cy - 3, 6, 6))
    elif icon == "wifi":
        for rad in (4, 8, 12): pygame.draw.arc(surf, col, (cx - rad, cy - rad + 4, rad * 2, rad * 2), 0.7, 2.45, 2)
    elif icon == "crown": pygame.draw.polygon(surf, col, [(cx - 9, cy + 6), (cx - 9, cy - 4), (cx - 3, cy + 1), (cx, cy - 7), (cx + 3, cy + 1), (cx + 9, cy - 4), (cx + 9, cy + 6)])
    elif icon == "lock": pygame.draw.rect(surf, col, (cx - 6, cy - 2, 12, 9), border_radius=2); pygame.draw.arc(surf, col, (cx - 4, cy - 8, 8, 9), 0, math.pi, 2)
    elif icon == "gear": pygame.draw.circle(surf, col, (cx, cy), 7, 2); pygame.draw.circle(surf, col, (cx, cy), 3)
    elif icon == "trophy": pygame.draw.polygon(surf, col, [(cx - 7, cy - 7), (cx + 7, cy - 7), (cx + 4, cy + 2), (cx - 4, cy + 2)]); pygame.draw.line(surf, col, (cx, cy + 2), (cx, cy + 7), 2)

def _bake_btn_surf(rw, rh, base, bcol, alpha, pressed, accent_bar):
    if _HAS_PIL and rw >= 20 and rh >= 20:
        w, h = rw + 10, rh + 12; r = pygame.Rect(5, 3, rw, rh); c = max(4, min(11, rw // 4, rh // 3))
        pts = _chamfer_pts(r, c); im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        if not pressed:
            glow = Image.new("RGBA", (w, h), (0, 0, 0, 0)); gd = ImageDraw.Draw(glow)
            gd.polygon(_chamfer_pts(r.move(0, 4), c), fill=(2, 4, 12, min(215, alpha)))
            gd.polygon(pts, outline=(*bcol[:3], min(190, alpha)), width=3)
            im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(3)))
            lip_c = (max(0, base[0] // 2), max(0, base[1] // 2), max(0, base[2] // 2), min(255, alpha))
            ImageDraw.Draw(im).polygon(_chamfer_pts(r.move(0, 3), c), fill=lip_c)
        top_c = (min(255, base[0] + 42 + bcol[0] // 8), min(255, base[1] + 48 + bcol[1] // 8), min(255, base[2] + 62 + bcol[2] // 8), alpha)
        mid_c = (min(255, base[0] + 10), min(255, base[1] + 12), min(255, base[2] + 18), alpha)
        bot_c = (max(4, base[0] - 12), max(6, base[1] - 12), max(12, base[2] - 10), alpha)
        strip = Image.new("RGBA", (1, rh)); cols = []
        for y in range(rh):
            t = y / float(max(1, rh - 1))
            src, dst, u = (top_c, mid_c, t * 2.0) if t < 0.5 else (mid_c, bot_c, (t - 0.5) * 2.0)
            cols.append((int(src[0] + (dst[0] - src[0]) * u), int(src[1] + (dst[1] - src[1]) * u), int(src[2] + (dst[2] - src[2]) * u), alpha))
        strip.putdata(cols); grad = strip.resize((rw, rh), Image.BILINEAR)
        mask = Image.new("L", (rw, rh), 0); lpts = _chamfer_pts(pygame.Rect(0, 0, rw, rh), c)
        ImageDraw.Draw(mask).polygon(lpts, fill=255)
        body = Image.new("RGBA", (rw, rh), (0, 0, 0, 0)); body.paste(grad, (0, 0), mask)
        im.alpha_composite(body, (5, 3))
        d = ImageDraw.Draw(im)
        gloss = [(r.x + c, r.y + 2), (r.right - c, r.y + 2), (r.right - 2, r.y + c), (r.right - 2, r.y + rh // 2), (r.x + 2, r.y + rh // 2), (r.x + 2, r.y + c)]
        d.polygon(gloss, fill=(255, 255, 255, 26))
        d.polygon(pts, outline=(255, 255, 255, 245) if pressed else (*bcol[:3], 240), width=2)
        d.line([(r.x + c + 4, r.y + 2), (r.right - c - 4, r.y + 2)], fill=(255, 255, 255, 190), width=2)
        d.line([(r.x + c + 6, r.bottom - 2), (r.right - c - 6, r.bottom - 2)], fill=(*bcol[:3], 255), width=2)
        if accent_bar: d.rounded_rectangle((r.x + 7, r.y + 9, r.x + 12, r.bottom - 9), radius=2, fill=(*bcol[:3], 255))
        return _fin_alpha(pygame.image.fromstring(im.tobytes(), im.size, "RGBA"))
    gp = pygame.Surface((rw + 10, rh + 12), pygame.SRCALPHA)
    lr = pygame.Rect(5, 3, rw, rh); lp = _chamfer_pts(lr, 10)
    if not pressed: pygame.draw.polygon(gp, (2, 4, 12, min(200, alpha)), _chamfer_pts(lr.move(0, 4), 10))
    pygame.draw.polygon(gp, (*base[:3], alpha), lp); pygame.draw.polygon(gp, (*bcol[:3], 235), lp, 2)
    return gp

def draw_aaa_btn(surf, rect, text, font, border_col, bg_col=(16, 26, 50), text_col=WHITE, pressed=False, accent_bar=False, icon=None, shimmer_t=0.0, bg_alpha=240, icon_surf=None, badge=False):
    r = rect.move(0, 2) if pressed else rect
    base = (min(255, bg_col[0] + 24), min(255, bg_col[1] + 28), min(255, bg_col[2] + 40)) if pressed else bg_col
    rw, rh = max(12, r.width), max(12, r.height)
    bk = (rw, rh, tuple(base[:3]), tuple(border_col[:3]), int(bg_alpha), bool(pressed), bool(accent_bar))
    gp = _BTN_CACHE.get_hit(bk)
    if gp is None:
        gp = _BTN_CACHE[bk] = _bake_btn_surf(rw, rh, base, border_col, int(bg_alpha), pressed, accent_bar)
    surf.blit(gp, (r.x - 5, r.y - 3))
    if shimmer_t > 0.0:
        prog = (shimmer_t * 0.55) % 2.4
        if prog < 1.0:
            sheen = _get_sheen(rw, max(12, rh - 6), border_col)
            oc = surf.get_clip(); surf.set_clip(r.inflate(-10, -6))
            surf.blit(sheen, (int(r.x + 6 + prog * max(1, rw - 68)), r.y + 3)); surf.set_clip(oc)
    if text:
        has_ic = (icon_surf is not None) or (icon is not None)
        ic_w = (icon_surf.get_width() + 10) if icon_surf else (24 if icon else 0)
        ts = fit_surf(text, font, WHITE if pressed else text_col, max(20, rw - 22 - ic_w))
        sh = fit_surf(text, font, (6, 10, 20), max(20, rw - 22 - ic_w))
        if has_ic:
            tot = ic_w + ts.get_width(); sx = r.centerx - tot // 2
            if icon_surf: surf.blit(icon_surf, (sx, r.centery - icon_surf.get_height() // 2))
            else: _draw_btn_icon(surf, icon, sx + 10, r.centery, border_col)
            tx, ty = sx + ic_w, r.centery - ts.get_height() // 2
        else: tx, ty = r.centerx - ts.get_width() // 2, r.centery - ts.get_height() // 2
        surf.blit(sh, (tx + 1, ty + 2)); surf.blit(ts, (tx, ty))
    elif icon_surf: surf.blit(icon_surf, icon_surf.get_rect(center=r.center).topleft)
    if badge:
        pygame.draw.circle(surf, RED, (r.right - 10, r.y + 10), 7); pygame.draw.circle(surf, WHITE, (r.right - 10, r.y + 10), 7, 1)

def _cached_ui_icon(ui_icons, key, size):
    raw = ui_icons.get(key) if ui_icons else None
    if raw is None: return None
    if raw.get_size() == (size, size): return raw
    ck = (key, size)
    hit = _ICON_SC_CACHE.get_hit(ck)
    if hit is not None and hit[0] is raw:
        return hit[1]
    img = pygame.transform.smoothscale(raw, (size, size))
    _ICON_SC_CACHE[ck] = (raw, img)
    return img

def draw_rank_badge(surf, cx, cy, tier_name, col, size=22, ui_icons=None):
    img = _cached_ui_icon(ui_icons, f"rank_{tier_name.lower()}", max(24, int(size * 2.2)))
    if img:
        surf.blit(img, img.get_rect(center=(cx, cy)).topleft); return
    s = size
    pts = [(cx, cy - s), (cx + s, cy - s // 3), (cx + int(s * 0.7), cy + int(s * 0.75)), (cx, cy + s), (cx - int(s * 0.7), cy + int(s * 0.75)), (cx - s, cy - s // 3)]
    pygame.draw.polygon(surf, (14, 20, 38), pts); pygame.draw.polygon(surf, col, pts, 2)

def draw_star_row(surf, cx, cy, stars, max_stars=3, size=48, ui_icons=None):
    gap = size + 16; x0 = cx - ((max_stars - 1) * gap) // 2
    on_ic = _cached_ui_icon(ui_icons, "ui_star_on", size)
    off_ic = _cached_ui_icon(ui_icons, "ui_star_off", size)
    for i in range(max_stars):
        sc = x0 + i * gap; sy = cy - (6 if (max_stars == 3 and i == 1) else 0); ic = on_ic if i < stars else off_ic
        if ic: surf.blit(ic, ic.get_rect(center=(sc, sy)).topleft)
        else:
            r = size // 2 - 2
            pts = [(int(sc + math.cos(a * math.pi / 5 - math.pi / 2) * (r if a % 2 == 0 else r * 0.45)), int(sy + math.sin(a * math.pi / 5 - math.pi / 2) * (r if a % 2 == 0 else r * 0.45))) for a in range(10)]
            pygame.draw.polygon(surf, GOLD if i < stars else (38, 48, 72), pts); pygame.draw.polygon(surf, WHITE if i < stars else GRAY, pts, 2)

def draw_ribbon_banner(surf, cx, cy, w, h, text, font, col, crown_surf=None):
    if crown_surf: surf.blit(crown_surf, crown_surf.get_rect(center=(cx, cy - h // 2 - 18)).topleft)
    r = pygame.Rect(cx - w // 2, cy - h // 2, w, h)
    pygame.draw.polygon(surf, (10, 16, 34), [(r.x - 18, r.y + 8), (r.x + 14, r.y + 8), (r.x + 14, r.bottom + 4), (r.x - 18, r.bottom + 4), (r.x - 6, r.centery + 4)])
    pygame.draw.polygon(surf, (10, 16, 34), [(r.right + 18, r.y + 8), (r.right - 14, r.y + 8), (r.right - 14, r.bottom + 4), (r.right + 18, r.bottom + 4), (r.right + 6, r.centery + 4)])
    draw_aaa_btn(surf, r, text, font, col, (20, 34, 66), GOLD if col == GOLD else WHITE, bg_alpha=248)

def draw_tactile_slider(surf, x, y, w, ratio, col):
    r = max(0.0, min(1.0, float(ratio)))
    pygame.draw.rect(surf, (10, 16, 32), (x, y, w, 16), border_radius=8); pygame.draw.rect(surf, (38, 56, 92), (x, y, w, 16), 1, border_radius=8)
    if r > 0.02: pygame.draw.rect(surf, col, (x + 2, y + 2, max(10, int((w - 4) * r)), 12), border_radius=6)
    kx, ky = int(x + 8 + r * max(1, w - 16)), y + 8
    pygame.draw.circle(surf, (8, 12, 24), (kx, ky + 2), 13); pygame.draw.circle(surf, col, (kx, ky), 13); pygame.draw.circle(surf, WHITE, (kx, ky), 13, 2)
    pygame.draw.line(surf, (12, 20, 40), (kx - 3, ky - 5), (kx - 3, ky + 5), 2); pygame.draw.line(surf, (12, 20, 40), (kx + 3, ky - 5), (kx + 3, ky + 5), 2)

def draw_stat_bar(surf, x, y, w, h, ratio, col, label, val_txt, font):
    r = max(0.0, min(1.0, float(ratio)))
    t1, t2 = fit_surf(label, font, GRAY, w // 2), fit_surf(val_txt, font, WHITE, w // 2)
    surf.blit(t1, (x, y)); surf.blit(t2, (x + w - t2.get_width(), y)); by = y + t1.get_height() + 4
    pygame.draw.rect(surf, (12, 18, 36), (x, by, w, h), border_radius=5)
    if r > 0: pygame.draw.rect(surf, col, (x, by, max(8, int(w * r)), h), border_radius=5)
    pygame.draw.rect(surf, DARK_GRAY, (x, by, w, h), 1, border_radius=5)

def draw_safe_header(canvas, fonts, title, back_txt="< BACK", right_txt=None, right_col=GOLD, pressed_pos=None):
    draw_glass_panel(canvas, pygame.Rect(0, 0, WIDTH, 88), CYAN, 195, cut=0); pygame.draw.line(canvas, CYAN, (0, 88), (WIDTH, 88), 2)
    back_r = pygame.Rect(44, 18, 178, 52)
    draw_aaa_btn(canvas, back_r, back_txt, fonts["ui_bold"], GRAY, (22, 34, 60), WHITE, pressed=bool(pressed_pos and back_r.inflate(14, 14).collidepoint(*pressed_pos)))
    rx_limit = WIDTH - 44
    if right_txt:
        rs = fit_surf(right_txt, fonts["hud"], right_col, 380); pill = pygame.Rect(WIDTH - 44 - rs.get_width() - 28, 20, rs.get_width() + 28, 48)
        draw_glass_panel(canvas, pill, right_col, 210, cut=8); canvas.blit(rs, (pill.centerx - rs.get_width() // 2, pill.centery - rs.get_height() // 2)); rx_limit = pill.x - 16
    if title:
        ts = fit_surf(title, fonts["h1"], GOLD, max(180, rx_limit - (back_r.right + 16)), fonts["h2"])
        canvas.blit(ts, (max(back_r.right + 16, min(rx_limit - ts.get_width(), WIDTH // 2 - ts.get_width() // 2)), 44 - ts.get_height() // 2))
    return back_r

class ScrollView:
    def __init__(self, rect, horiz=False):
        self.rect, self.horiz = pygame.Rect(rect), bool(horiz)
        self.scroll_y, self.max_scroll, self.vel_y, self.dragging = 0.0, 0.0, 0.0, False
    def set_content_size(self, total_sz):
        span = float(self.rect.width if self.horiz else self.rect.height)
        self.max_scroll = max(0.0, float(total_sz) - span)
        self.scroll_y = max(0.0, min(self.max_scroll, self.scroll_y))
    def set_content_height(self, total_h):
        self.set_content_size(total_h)
    def step_inertia(self):
        if not self.dragging and abs(self.vel_y) > 0.3:
            self.scroll_y = max(0.0, min(self.max_scroll, self.scroll_y + self.vel_y)); self.vel_y *= 0.86
            if self.scroll_y <= 0.0 or self.scroll_y >= self.max_scroll: self.vel_y = 0.0
    def draw_scrollbar(self, canvas, col=CYAN):
        if self.max_scroll <= 2.0: return
        if self.horiz:
            tr = pygame.Rect(self.rect.x + 8, self.rect.bottom - 6, max(12, self.rect.width - 16), 5)
            pygame.draw.rect(canvas, (24, 34, 58), tr, border_radius=3)
            tw = max(36, int(tr.width * (self.rect.width / float(self.rect.width + self.max_scroll))))
            tx = tr.x + int((tr.width - tw) * (self.scroll_y / max(1.0, self.max_scroll)))
            pygame.draw.rect(canvas, col, (tx, tr.y, tw, tr.height), border_radius=3)
            return
        tr = pygame.Rect(self.rect.right - 8, self.rect.y + 6, 5, self.rect.height - 12); pygame.draw.rect(canvas, (24, 34, 58), tr, border_radius=3)
        th = max(28, int(tr.height * (self.rect.height / float(self.rect.height + self.max_scroll))))
        pygame.draw.rect(canvas, col, (tr.x, tr.y + int((tr.height - th) * (self.scroll_y / max(1.0, self.max_scroll))), tr.width, th), border_radius=3)

class UITapTracker:
    def __init__(self): self.active_fid = self.down_pos = self.cur_pos = None; self.last_y = self.last_x = self.drag_dist = self.swipe_dx = 0.0; self.scrolling = False
    def pressed_pos(self): return None if (self.scrolling or self.cur_pos is None) else self.cur_pos
    def _ev_pos(self, ev, vp):
        if ev.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
            if getattr(vp, "sdl_scaled", False): return None, None
            return ("f", getattr(ev, "touch_id", 0), ev.finger_id), vp.norm_to_logical(ev.x, ev.y)
        if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
            if (not getattr(vp, "sdl_scaled", False) and getattr(ev, "touch", False)) or (ev.type != pygame.MOUSEMOTION and getattr(ev, "button", 1) != 1) or (ev.type == pygame.MOUSEMOTION and not getattr(ev, "buttons", (0,))[0]): return None, None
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
                    if sv.rect.collidepoint(*mp):
                        step = (-getattr(ev, "x", 0) * 64) if (sv.horiz and getattr(ev, "x", 0)) else (ev.y * (64 if sv.horiz else 48))
                        sv.scroll_y = max(0.0, min(sv.max_scroll, sv.scroll_y - step))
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
                            step_d = dx if sv.horiz else dy
                            self.scrolling = sv.dragging = True; sv.scroll_y = max(0.0, min(sv.max_scroll, sv.scroll_y - step_d)); sv.vel_y = -step_d * 0.75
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

def edit_callsign_modal(screen, canvas, viewport, clock, fonts, sfx, db, first_run=False, bg_draw_fn=None):
    nm, tracker = str(db.get("callsign") or "")[:10], UITapTracker()
    snap = canvas.copy(); dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA); dim.fill((4, 6, 14, 212)); snap.blit(dim, (0, 0))
    box = pygame.Rect(WIDTH // 2 - 430, HEIGHT // 2 - 255, 860, 510)
    kbtns = [(pygame.Rect(box.centerx - (len(r) * 74) // 2 + ci * 74, box.y + 162 + ri * 60, 66, 50), ch) for ri, r in enumerate(("1234567890", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM")) for ci, ch in enumerate(r)]
    del_r, ok_r, cls_r = pygame.Rect(box.x + 56, box.bottom - 74, 160, 52), pygame.Rect(box.x + 300, box.bottom - 74, 250, 52), pygame.Rect(box.right - 216, box.bottom - 74, 160, 52)
    while True:
        if bg_draw_fn: bg_draw_fn(); canvas.blit(dim, (0, 0))
        else: canvas.blit(snap, (0, 0))
        ppos = tracker.pressed_pos(); draw_aaa_card(canvas, box, GOLD if first_run else CYAN, True, 16, 240)
        hdr = "WELCOME COMMANDER! ENTER YOUR CALLSIGN" if first_run else "CHANGE PILOT CALLSIGN"
        t1 = fit_surf(hdr, fonts["h2"], GOLD, box.width - 40); canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 18))
        ib = pygame.Rect(box.x + 140, box.y + 68, box.width - 280, 56); draw_glass_panel(canvas, ib, CYAN, 225, 10)
        cs = fit_surf(nm or "TAP LETTERS BELOW...", fonts["h2"], WHITE if nm else GRAY, ib.width - 24); canvas.blit(cs, (ib.centerx - cs.get_width() // 2, ib.centery - cs.get_height() // 2))
        canvas.blit(fit_surf("Shown in Lobby, Rank Card & 4P Squad Room (Changeable in Settings)", fonts["tiny"], CYAN, box.width - 80), (box.x + 150, box.y + 132))
        for kr, ch in kbtns: draw_aaa_btn(canvas, kr, ch, fonts["ui_bold"], CYAN, pressed=bool(ppos and kr.collidepoint(*ppos)))
        draw_aaa_btn(canvas, del_r, "DEL", fonts["small"], ORANGE)
        draw_aaa_btn(canvas, ok_r, "CONFIRM NAME >" if first_run else "SAVE NAME", fonts["ui_bold"], GREEN, (16, 56, 42))
        draw_aaa_btn(canvas, cls_r, "AUTO NAME" if first_run else "CANCEL", fonts["small"], GRAY if first_run else RED)
        viewport.present(screen, canvas)
        q, b, tap = tracker.process(viewport, sfx)
        if q: return QUIT_TOKEN
        if b:
            if first_run: db["callsign_set"] = True; save_db(db); return db.get("callsign") or "ACE PILOT"
            return None
        if tap:
            if hit_tap(cls_r, tap):
                sfx.play("click")
                if first_run: db["callsign_set"] = True; save_db(db); return db.get("callsign") or "ACE PILOT"
                return None
            if hit_tap(del_r, tap): nm = nm[:-1]; sfx.play("click")
            elif hit_tap(ok_r, tap) and nm.strip():
                db["callsign"] = nm.strip()[:10]; db["callsign_set"] = True; save_db(db); sfx.play("win"); return db["callsign"]
            else:
                for kr, ch in kbtns:
                    if hit_tap(kr, tap, slop=4) and len(nm) < 10: nm += ch; sfx.play("click"); break
        clock.tick(60)


def chat_keyboard_modal(screen, canvas, viewport, clock, fonts, sfx, title="SQUAD CHAT"):
    msg, tracker = "", UITapTracker()
    snap = canvas.copy(); dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA); dim.fill((4, 6, 14, 212)); snap.blit(dim, (0, 0))
    box = pygame.Rect(WIDTH // 2 - 440, HEIGHT // 2 - 275, 880, 550)
    quick = ["READY!", "START!", "CHANGE SHIP", "NICE!"]
    qbtns = [(pygame.Rect(box.x + 56 + i * 195, box.y + 132, 182, 40), qt) for i, qt in enumerate(quick)]
    kbtns = [(pygame.Rect(box.centerx - (len(r) * 74) // 2 + ci * 74, box.y + 186 + ri * 58, 66, 48), ch)
             for ri, r in enumerate(("1234567890", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM")) for ci, ch in enumerate(r)]
    spc_r, del_r = pygame.Rect(box.x + 56, box.bottom - 74, 180, 50), pygame.Rect(box.x + 250, box.bottom - 74, 130, 50)
    snd_r, cls_r = pygame.Rect(box.x + 410, box.bottom - 74, 240, 50), pygame.Rect(box.right - 200, box.bottom - 74, 144, 50)
    while True:
        canvas.blit(snap, (0, 0)); ppos = tracker.pressed_pos(); draw_aaa_card(canvas, box, CYAN, True, 16, 242)
        t1 = fit_surf(title, fonts["h2"], GOLD, box.width - 40); canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 16))
        ib = pygame.Rect(box.x + 56, box.y + 62, box.width - 112, 54); draw_glass_panel(canvas, ib, CYAN, 225, 10)
        cs = fit_surf(msg or "TAP KEYS OR QUICK CHAT...", fonts["h2"], WHITE if msg else GRAY, ib.width - 24)
        canvas.blit(cs, (ib.x + 16, ib.centery - cs.get_height() // 2))
        for qr, qt in qbtns: draw_aaa_btn(canvas, qr, qt, fonts["tiny"], GOLD, (28, 38, 66))
        for kr, ch in kbtns: draw_aaa_btn(canvas, kr, ch, fonts["ui_bold"], CYAN, pressed=bool(ppos and kr.collidepoint(*ppos)))
        draw_aaa_btn(canvas, spc_r, "SPACE", fonts["small"], GRAY); draw_aaa_btn(canvas, del_r, "DEL", fonts["small"], ORANGE)
        draw_aaa_btn(canvas, snd_r, "SEND >", fonts["ui_bold"], GREEN, (16, 56, 42)); draw_aaa_btn(canvas, cls_r, "CLOSE", fonts["small"], RED)
        viewport.present(screen, canvas)
        q, b, tap = tracker.process(viewport, sfx)
        if q: return QUIT_TOKEN
        if b: return None
        if tap:
            if hit_tap(cls_r, tap): sfx.play("click"); return None
            if hit_tap(del_r, tap): msg = msg[:-1]; sfx.play("click")
            elif hit_tap(spc_r, tap) and len(msg) < 36: msg += " "; sfx.play("click")
            elif hit_tap(snd_r, tap) and msg.strip(): sfx.play("win"); return msg.strip()[:36]
            else:
                for qr, qt in qbtns:
                    if hit_tap(qr, tap): sfx.play("win"); return qt
                for kr, ch in kbtns:
                    if hit_tap(kr, tap, slop=4) and len(msg) < 36: msg += ch; sfx.play("click"); break
        clock.tick(60)
