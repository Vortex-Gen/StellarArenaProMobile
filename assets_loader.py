from collections import deque
import pygame
from PIL import Image, ImageSequence
from paths import resolve_asset
from config import WIDTH, HEIGHT, DARK_BLUE, CYAN, SHIP_CONFIG

RESAMPLE_LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)


def _load_font(font_file, size):
    p = resolve_asset("fonts", font_file)
    if p:
        try:
            return pygame.font.Font(p, size)
        except Exception:
            pass
    return pygame.font.Font(None, int(size * 1.15))


def load_fonts():
    return {
        "title": _load_font("Orbitron-Bold.ttf", 48),
        "h1": _load_font("Orbitron-Bold.ttf", 34),
        "h2": _load_font("Orbitron-Bold.ttf", 23),
        "ui_bold": _load_font("JetBrainsMono-Bold.ttf", 17),
        "hud": _load_font("JetBrainsMono-Bold.ttf", 15),
        "small": _load_font("JetBrainsMono-Bold.ttf", 13),
        "tiny": _load_font("JetBrainsMono-Bold.ttf", 11),
        "dmg": _load_font("Orbitron-Bold.ttf", 17),
    }


def _build_rot_cache(hi_surf, flash_surf, step=4):
    rot_hi, rot_fl = {}, {}
    for deg in range(0, 360, step):
        rot_hi[deg] = pygame.transform.rotozoom(hi_surf, deg - 90, 0.5)
        rot_fl[deg] = pygame.transform.rotozoom(flash_surf, deg - 90, 0.5)
    return rot_hi, rot_fl


def _clean_pil_background(pil_img, bg_mode="white"):
    img = pil_img.convert("RGBA")
    if max(img.size) > 256:
        img.thumbnail((256, 256), RESAMPLE_LANCZOS)

    w, h = img.size
    pixels = img.load()
    corners = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]

    def is_corner_bg(r, g, b, a):
        if a < 120:
            return False
        if bg_mode == "white":
            return r > 225 and g > 225 and b > 225
        return r < 26 and g < 26 and b < 26

    def is_target_bg(r, g, b, a):
        if bg_mode == "white":
            return r > 218 and g > 218 and b > 218
        return r < 28 and g < 28 and b < 28

    if any(is_corner_bg(*pixels[cx, cy]) for cx, cy in corners):
        visited = bytearray(w * h)
        q = deque()
        for cx, cy in corners:
            if is_corner_bg(*pixels[cx, cy]):
                idx = cy * w + cx
                if not visited[idx]:
                    visited[idx] = 1
                    q.append((cx, cy))

        while q:
            x, y = q.popleft()
            r, g, b, a = pixels[x, y]
            if is_target_bg(r, g, b, a):
                pixels[x, y] = (r, g, b, 0)
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        nidx = ny * w + nx
                        if not visited[nidx]:
                            visited[nidx] = 1
                            q.append((nx, ny))
            else:
                lum = (r + g + b) / 3.0
                if bg_mode == "white" and lum > 185:
                    new_a = int(a * max(0.0, min(1.0, (235 - lum) / 50.0)))
                    pixels[x, y] = (r, g, b, new_a)
                elif bg_mode == "black" and lum < 55:
                    new_a = int(a * max(0.0, min(1.0, (lum - 15) / 40.0)))
                    pixels[x, y] = (r, g, b, new_a)

    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)

    cw, ch = img.size
    side = max(cw, ch) + 8
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(img, ((side - cw) // 2, (side - ch) // 2))
    return square


def _make_white_silhouette(pil_rgba):
    white = Image.new("RGBA", pil_rgba.size, (255, 255, 255, 255))
    alpha = pil_rgba.getchannel("A")
    white.putalpha(alpha)
    return white


def _pil_to_pg(pil_img):
    return pygame.image.fromstring(pil_img.tobytes(), pil_img.size, "RGBA").convert_alpha()


def _load_ship_pack(filename):
    stem = filename.rsplit(".", 1)[0]
    baked_hi = resolve_asset("ships", f"{stem}_hi.png")
    if baked_hi and "baked" in baked_hi:
        try:
            hi_pg = pygame.image.load(baked_hi).convert_alpha()
            fl_pg = pygame.image.load(resolve_asset("ships", f"{stem}_fl.png")).convert_alpha()
            pr_pg = pygame.transform.smoothscale(hi_pg, (104, 104))
            hd_pg = pygame.transform.smoothscale(hi_pg, (36, 36))
            rot_hi, rot_fl = _build_rot_cache(hi_pg, fl_pg)
            return hi_pg, fl_pg, pr_pg, hd_pg, rot_hi, rot_fl
        except Exception:
            pass

    path = resolve_asset("ships", filename)
    if not path:
        return None
    try:
        raw = Image.open(path)
        clean = _clean_pil_background(raw, bg_mode="white")
        hi_pil = clean.resize((136, 136), RESAMPLE_LANCZOS)
        flash_pil = _make_white_silhouette(hi_pil)
        prev_pil = clean.resize((104, 104), RESAMPLE_LANCZOS)
        hud_pil = clean.resize((36, 36), RESAMPLE_LANCZOS)
        hi_pg, fl_pg = _pil_to_pg(hi_pil), _pil_to_pg(flash_pil)
        rot_hi, rot_fl = _build_rot_cache(hi_pg, fl_pg)
        return hi_pg, fl_pg, _pil_to_pg(prev_pil), _pil_to_pg(hud_pil), rot_hi, rot_fl
    except Exception:
        return None


def _load_background(filename):
    path = resolve_asset("backgrounds", filename)
    if not path:
        return None
    try:
        bw, bh = int(WIDTH * 1.05), int(HEIGHT * 1.05)
        pil = Image.open(path).convert("RGB").resize((bw, bh), RESAMPLE_LANCZOS)
        surf = pygame.image.fromstring(pil.tobytes(), pil.size, "RGB").convert()
        shade = pygame.Surface((bw, bh), pygame.SRCALPHA)
        shade.fill((4, 8, 20, 75))
        surf.blit(shade, (0, 0))
        return surf
    except Exception:
        return None


def _load_asteroid_frames():
    path = resolve_asset("gifs", "astroid.gif")
    large, small = [], []
    if not path:
        return large, small
    try:
        pil_img = Image.open(path)
        for frame in ImageSequence.Iterator(pil_img):
            clean = _clean_pil_background(frame, bg_mode="black")
            lg = clean.resize((78, 78), RESAMPLE_LANCZOS)
            sm = clean.resize((42, 42), RESAMPLE_LANCZOS)
            large.append(_pil_to_pg(lg))
            small.append(_pil_to_pg(sm))
    except Exception:
        pass
    return large, small


def _load_window_icon():
    for name in ("icon.png", "icon.ico", "ship_first.png"):
        sub = "ships" if name == "ship_first.png" else ""
        p = resolve_asset(sub, name) if sub else resolve_asset(name)
        if p:
            try:
                pil = Image.open(p).convert("RGBA").resize((64, 64), RESAMPLE_LANCZOS)
                return _pil_to_pg(pil)
            except Exception:
                pass
    return None


def load_all_assets():
    bgs = []
    for name in ("background.png", "background9.png"):
        surf = _load_background(name)
        if surf:
            bgs.append((name, surf))
    if not bgs:
        fb = pygame.Surface((int(WIDTH * 1.05), int(HEIGHT * 1.05)))
        fb.fill(DARK_BLUE)
        bgs.append(("deep_space", fb))

    ships = {}
    for sf in SHIP_CONFIG:
        pack = _load_ship_pack(sf)
        if pack:
            ships[sf] = pack

    if not ships:
        fb_hi = pygame.Surface((136, 136), pygame.SRCALPHA)
        pygame.draw.polygon(fb_hi, CYAN, [(68, 8), (16, 124), (68, 98), (120, 124)])
        fb_fl = pygame.Surface((136, 136), pygame.SRCALPHA)
        pygame.draw.polygon(fb_fl, (255, 255, 255), [(68, 8), (16, 124), (68, 98), (120, 124)])
        rot_hi, rot_fl = _build_rot_cache(fb_hi, fb_fl)
        ships["default.png"] = (
            fb_hi,
            fb_fl,
            pygame.transform.smoothscale(fb_hi, (104, 104)),
            pygame.transform.smoothscale(fb_hi, (36, 36)),
            rot_hi,
            rot_fl,
        )
        SHIP_CONFIG["default.png"] = {
            "name": "Standard Fighter",
            "max_hp": 110,
            "max_shield": 60,
            "speed": 0.70,
            "weapon": "twin",
            "ability": "EMP Pulse",
            "desc": "Fallback balanced starfighter.",
            "color": CYAN,
        }

    ast_lg, ast_sm = _load_asteroid_frames()
    return {
        "fonts": load_fonts(),
        "bgs": bgs,
        "ships": ships,
        "ast_large": ast_lg,
        "ast_small": ast_sm,
        "icon": _load_window_icon(),
    }
