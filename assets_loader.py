from collections import deque
import random
import pygame
from config import ARENA_W, ARENA_H
try:
    from PIL import Image, ImageSequence
    HAS_PIL = True
except Exception:
    Image = None
    ImageSequence = None
    HAS_PIL = False
from paths import resolve_asset
from config import WIDTH, HEIGHT, DARK_BLUE, CYAN, MAGENTA, ORANGE, YELLOW, PURPLE, SHIP_CONFIG, SKINS_CONFIG

RESAMPLE_LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)
_SKIN_PACK_CACHE = {}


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
        "ui_bold": _load_font("Orbitron-Bold.ttf", 17),
        "hud": _load_font("Orbitron-Bold.ttf", 15),
        "small": _load_font("Orbitron-Bold.ttf", 13),
        "tiny": _load_font("Orbitron-Bold.ttf", 11),
        "dmg": _load_font("Orbitron-Bold.ttf", 17),
    }


def _build_rot_cache(hi_surf, flash_surf, step=4):
    rot_hi, rot_fl = {}, {}
    for deg in range(0, 360, step):
        rot_hi[deg] = pygame.transform.rotozoom(hi_surf, deg - 90, 0.5)
        rot_fl[deg] = pygame.transform.rotozoom(flash_surf, deg - 90, 0.5)
    return rot_hi, rot_fl


def get_tinted_ship_pack(ship_assets, ship_key, skin_id="default"):
    base = ship_assets[ship_key]
    if not skin_id or skin_id == "default" or skin_id not in SKINS_CONFIG:
        return base
    tint = SKINS_CONFIG[skin_id].get("tint")
    if not tint:
        return base
    ck = (ship_key, skin_id)
    if ck in _SKIN_PACK_CACHE:
        return _SKIN_PACK_CACHE[ck]
    hi_pg, fl_pg, _, _, _, rot_fl = base
    tinted = hi_pg.copy()
    tr, tg, tb = tint
    mult_col = (min(255, int(tr * 0.65 + 90)), min(255, int(tg * 0.65 + 90)), min(255, int(tb * 0.65 + 90)), 255)
    tinted.fill(mult_col, special_flags=pygame.BLEND_RGBA_MULT)
    pr_pg = pygame.transform.smoothscale(tinted, (104, 104))
    hd_pg = pygame.transform.smoothscale(tinted, (36, 36))
    rot_hi, _ = _build_rot_cache(tinted, fl_pg)
    pack = (tinted, fl_pg, pr_pg, hd_pg, rot_hi, rot_fl)
    _SKIN_PACK_CACHE[ck] = pack
    return pack


def _clean_pil_background(pil_img, bg_mode="white"):
    img = pil_img.convert("RGBA")
    if max(img.size) > 256:
        img.thumbnail((256, 256), RESAMPLE_LANCZOS)
    w, h = img.size
    pixels = img.load()
    corners = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]

    def is_bg(r, g, b, a):
        if a < 120:
            return False
        return (r > 220 and g > 220 and b > 220) if bg_mode == "white" else (r < 28 and g < 28 and b < 28)

    if any(is_bg(*pixels[cx, cy]) for cx, cy in corners):
        visited = bytearray(w * h)
        q = deque()
        for cx, cy in corners:
            if is_bg(*pixels[cx, cy]):
                visited[cy * w + cx] = 1
                q.append((cx, cy))
        while q:
            x, y = q.popleft()
            r, g, b, a = pixels[x, y]
            if is_bg(r, g, b, a):
                pixels[x, y] = (r, g, b, 0)
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < w and 0 <= ny < h and not visited[ny * w + nx]:
                        visited[ny * w + nx] = 1
                        q.append((nx, ny))
    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)
    cw, ch = img.size
    side = max(cw, ch) + 8
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(img, ((side - cw) // 2, (side - ch) // 2))
    return sq


def _pil_to_pg(pil_img):
    return pygame.image.fromstring(pil_img.tobytes(), pil_img.size, "RGBA").convert_alpha()


def _load_ship_pack(filename):
    path = resolve_asset("ships", filename)
    if not path:
        return None
    try:
        clean = _clean_pil_background(Image.open(path), bg_mode="white")
        hi_pil = clean.resize((136, 136), RESAMPLE_LANCZOS)
        fl_pil = Image.new("RGBA", hi_pil.size, (255, 255, 255, 255))
        fl_pil.putalpha(hi_pil.getchannel("A"))
        hi_pg, fl_pg = _pil_to_pg(hi_pil), _pil_to_pg(fl_pil)
        rot_hi, rot_fl = _build_rot_cache(hi_pg, fl_pg)
        return hi_pg, fl_pg, _pil_to_pg(clean.resize((104, 104), RESAMPLE_LANCZOS)), _pil_to_pg(clean.resize((36, 36), RESAMPLE_LANCZOS)), rot_hi, rot_fl
    except Exception:
        return None


def _build_procedural_bgs(bw, bh):
    themes = []
    rng = random.Random(42)
    s_red = pygame.Surface((bw, bh))
    s_red.fill((14, 5, 16))
    for _ in range(18):
        pygame.draw.circle(s_red, (42, 10, 32), (rng.randint(0, bw), rng.randint(0, bh)), rng.randint(80, 210))
    for _ in range(140):
        pygame.draw.circle(s_red, (255, 160, 190), (rng.randint(0, bw), rng.randint(0, bh)), rng.randint(1, 2))
    themes.append(("CRIMSON RIFT", s_red))

    s_grid = pygame.Surface((bw, bh))
    s_grid.fill((5, 14, 22))
    for gx in range(0, bw, 64):
        pygame.draw.line(s_grid, (10, 36, 52), (gx, 0), (gx, bh), 1)
    for gy in range(0, bh, 64):
        pygame.draw.line(s_grid, (10, 36, 52), (0, gy), (bw, gy), 1)
    pygame.draw.circle(s_grid, (12, 48, 68), (bw // 2, bh // 2), 260, 2)
    themes.append(("CYBER MATRIX", s_grid))

    s_gold = pygame.Surface((bw, bh))
    s_gold.fill((16, 11, 6))
    for _ in range(16):
        pygame.draw.circle(s_gold, (45, 28, 10), (rng.randint(0, bw), rng.randint(0, bh)), rng.randint(90, 220))
    for _ in range(140):
        pygame.draw.circle(s_gold, (255, 225, 150), (rng.randint(0, bw), rng.randint(0, bh)), rng.randint(1, 2))
    themes.append(("SOLAR CORONA", s_gold))
    return themes


def _load_background(filename, bw, bh):
    path = resolve_asset("backgrounds", filename)
    if not path:
        return None
    try:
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
        for frame in ImageSequence.Iterator(Image.open(path)):
            clean = _clean_pil_background(frame, bg_mode="black")
            large.append(_pil_to_pg(clean.resize((78, 78), RESAMPLE_LANCZOS)))
            small.append(_pil_to_pg(clean.resize((42, 42), RESAMPLE_LANCZOS)))
    except Exception:
        pass
    return large, small


def load_all_assets():
    bw, bh = ARENA_W, ARENA_H
    bgs = []
    for fname, label in (("background.png", "DEEP NEBULA"), ("background9.png", "COSMIC VOID")):
        surf = _load_background(fname, bw, bh)
        if surf:
            bgs.append((label, surf))
    bgs.extend(_build_procedural_bgs(bw, bh))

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
        ships["default.png"] = (fb_hi, fb_fl, pygame.transform.smoothscale(fb_hi, (104, 104)), pygame.transform.smoothscale(fb_hi, (36, 36)), rot_hi, rot_fl)

    icon = None
    for name in ("icon.png", "icon.ico", "ship_first.png"):
        p = resolve_asset("ships", name) if name == "ship_first.png" else resolve_asset(name)
        if p:
            try:
                icon = _pil_to_pg(Image.open(p).convert("RGBA").resize((64, 64), RESAMPLE_LANCZOS))
                break
            except Exception:
                pass

    ast_lg, ast_sm = _load_asteroid_frames()
    return {"fonts": load_fonts(), "bgs": bgs, "ships": ships, "ast_large": ast_lg, "ast_small": ast_sm, "icon": icon}
