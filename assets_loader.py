from collections import deque
import pygame
from PIL import Image, ImageSequence
from paths import resolve_asset
from config import WIDTH, HEIGHT, DARK_BLUE, CYAN, SHIP_CONFIG

RESAMPLE_LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)


def load_fonts():
    return {
        "title": pygame.font.SysFont("Impact", 54),
        "h1": pygame.font.SysFont("Impact", 38),
        "h2": pygame.font.SysFont("Impact", 26),
        "ui_bold": pygame.font.SysFont("Courier New", 17, bold=True),
        "hud": pygame.font.SysFont("Courier New", 15, bold=True),
        "small": pygame.font.SysFont("Courier New", 13, bold=True),
        "tiny": pygame.font.SysFont("Courier New", 11, bold=True),
        "dmg": pygame.font.SysFont("Impact", 18),
    }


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
    """Creates a crisp pure-white silhouette preserving exact alpha for hit-flashes."""
    white = Image.new("RGBA", pil_rgba.size, (255, 255, 255, 255))
    alpha = pil_rgba.getchannel("A")
    white.putalpha(alpha)
    return white


def _pil_to_pg(pil_img):
    return pygame.image.fromstring(pil_img.tobytes(), pil_img.size, "RGBA").convert_alpha()


def _load_ship_pack(filename):
    path = resolve_asset("ships", filename)
    if not path:
        return None
    try:
        raw = Image.open(path)
        clean = _clean_pil_background(raw, bg_mode="white")
        hi_pil = clean.resize((136, 136), RESAMPLE_LANCZOS)
        flash_pil = _make_white_silhouette(hi_pil)
        prev_pil = clean.resize((112, 112), RESAMPLE_LANCZOS)
        hud_pil = clean.resize((38, 38), RESAMPLE_LANCZOS)
        return _pil_to_pg(hi_pil), _pil_to_pg(flash_pil), _pil_to_pg(prev_pil), _pil_to_pg(hud_pil)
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
        ships["default.png"] = (
            fb_hi,
            fb_fl,
            pygame.transform.smoothscale(fb_hi, (112, 112)),
            pygame.transform.smoothscale(fb_hi, (38, 38)),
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
