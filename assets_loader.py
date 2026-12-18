from collections import deque
import os
import random
import pygame
try:
    from PIL import Image, ImageSequence
    HAS_PIL = True
    RESAMPLE_LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)
except Exception:
    Image = None
    ImageSequence = None
    HAS_PIL = False
    RESAMPLE_LANCZOS = None
from paths import resolve_asset, list_asset_files
from config import (
    WIDTH, HEIGHT, ARENA_W, ARENA_H, CYAN,
    SHIP_CONFIG, SKINS_CONFIG, ROT_STEP, BG_LABELS,
)

_SKIN_PACK_CACHE = {}
_SCREEN_BG_CACHE = {}
_DIM_CACHE = {}


def _load_font(font_file, size, fallback_file="Orbitron-Bold.ttf", allow_sys=False):
    p = resolve_asset("fonts", font_file) if font_file else None
    if p:
        if allow_sys:
            fb_p = resolve_asset("fonts", fallback_file)
            same = False
            try:
                same = fb_p and os.path.getsize(p) == os.path.getsize(fb_p)
            except OSError:
                same = False
            if not same:
                try:
                    return pygame.font.Font(p, size)
                except Exception:
                    pass
        else:
            try:
                return pygame.font.Font(p, size)
            except Exception:
                pass
    if allow_sys:
        for sys_name in ("jetbrainsmono", "dejavusansmono", "liberationmono", "roboto", "dejavusans", "arial"):
            sp = pygame.font.match_font(sys_name, bold=True)
            if sp:
                try:
                    return pygame.font.Font(sp, size)
                except Exception:
                    pass
    if fallback_file:
        fb = resolve_asset("fonts", fallback_file)
        if fb:
            try:
                return pygame.font.Font(fb, size)
            except Exception:
                pass
    return pygame.font.Font(None, int(size * 1.25))


def load_fonts():
    return {
        "title": _load_font("Orbitron-Bold.ttf", 44),
        "h1": _load_font("Orbitron-Bold.ttf", 34),
        "h2": _load_font("Orbitron-Bold.ttf", 24),
        "ui_bold": _load_font("Orbitron-Bold.ttf", 20),
        "hud": _load_font("JetBrainsMono-Bold.ttf", 19, allow_sys=True),
        "small": _load_font("JetBrainsMono-Bold.ttf", 17, allow_sys=True),
        "tiny": _load_font("JetBrainsMono-Bold.ttf", 15, allow_sys=True),
        "dmg": _load_font("JetBrainsMono-Bold.ttf", 21, allow_sys=True),
        "mono": _load_font("JetBrainsMono-Bold.ttf", 17, allow_sys=True),
    }


def _cover_crop_pil(pil_img, tw, th):
    w, h = pil_img.size
    sc = max(tw / float(max(1, w)), th / float(max(1, h)))
    nw = max(tw, int(round(w * sc)))
    nh = max(th, int(round(h * sc)))
    resized = pil_img.resize((nw, nh), RESAMPLE_LANCZOS)
    left = max(0, (nw - tw) // 2)
    top = max(0, (nh - th) // 2)
    return resized.crop((left, top, left + tw, top + th))


def _cover_crop_pg(surf, tw, th):
    w, h = surf.get_size()
    if w == tw and h == th:
        return surf
    sc = max(tw / float(max(1, w)), th / float(max(1, h)))
    nw = max(tw, int(round(w * sc)))
    nh = max(th, int(round(h * sc)))
    scaled = pygame.transform.smoothscale(surf, (nw, nh))
    left = max(0, (nw - tw) // 2)
    top = max(0, (nh - th) // 2)
    return scaled.subsurface(pygame.Rect(left, top, tw, th)).copy()


def load_splash_surface(tw=WIDTH, th=HEIGHT):
    path = resolve_asset("splash.png")
    if not path:
        return None
    try:
        return _cover_crop_pg(pygame.image.load(path), tw, th).convert()
    except Exception:
        pass
    if HAS_PIL:
        try:
            with Image.open(path) as im:
                pil = _cover_crop_pil(im.convert("RGB"), tw, th)
                return pygame.image.fromstring(pil.tobytes(), pil.size, "RGB").convert()
        except Exception:
            pass
    return None


def draw_screen_bg(canvas, assets, bg_idx=0, dim_alpha=95):
    bgs = assets.get("bgs") or []
    cw, ch = canvas.get_size()
    if not bgs:
        canvas.fill((6, 10, 22))
        return
    _, bg_surf = bgs[int(bg_idx) % len(bgs)]
    ck = (id(bg_surf), cw, ch)
    cached = _SCREEN_BG_CACHE.get(ck)
    if cached is None:
        if len(_SCREEN_BG_CACHE) > 12:
            _SCREEN_BG_CACHE.clear()
        cached = _cover_crop_pg(bg_surf, cw, ch).convert()
        _SCREEN_BG_CACHE[ck] = cached
    canvas.blit(cached, (0, 0))
    da = max(0, min(255, int(dim_alpha)))
    if da > 0:
        dk = (cw, ch, da)
        dim = _DIM_CACHE.get(dk)
        if dim is None:
            dim = pygame.Surface((cw, ch), pygame.SRCALPHA)
            dim.fill((4, 8, 20, da))
            _DIM_CACHE[dk] = dim
        canvas.blit(dim, (0, 0))


def _build_rot_cache(hi_surf, flash_surf, step=ROT_STEP):
    rot_hi, rot_fl = {}, {}
    for deg in range(0, 360, step):
        rot_hi[deg] = pygame.transform.rotozoom(hi_surf, deg - 90, 0.5)
        rot_fl[deg] = pygame.transform.rotozoom(flash_surf, deg - 90, 0.5)
    return rot_hi, rot_fl


def ensure_ship_rot_cache(pack):
    hi_pg, fl_pg, _, _, rot_hi, rot_fl = pack
    if not rot_hi or not rot_fl:
        r_hi, r_fl = _build_rot_cache(hi_pg, fl_pg, ROT_STEP)
        rot_hi.update(r_hi)
        rot_fl.update(r_fl)
    return pack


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
    hi_pg, fl_pg, _, _, _, _ = base
    tinted = hi_pg.copy()
    tr, tg, tb = tint
    mult_col = (min(255, int(tr * 0.65 + 90)), min(255, int(tg * 0.65 + 90)), min(255, int(tb * 0.65 + 90)), 255)
    tinted.fill(mult_col, special_flags=pygame.BLEND_RGBA_MULT)
    pr_pg = pygame.transform.smoothscale(tinted, (112, 112))
    hd_pg = pygame.transform.smoothscale(tinted, (40, 40))
    pack = (tinted, fl_pg, pr_pg, hd_pg, {}, {})
    _SKIN_PACK_CACHE[ck] = pack
    return pack


def _clean_pil_background(pil_img, bg_mode="white"):
    img = pil_img.convert("RGBA")
    if max(img.size) > 256:
        img.thumbnail((256, 256), RESAMPLE_LANCZOS)
    w, h = img.size
    pixels = img.load()
    corners = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
    if not any(pixels[cx, cy][3] < 40 for cx, cy in corners):
        def is_bg(r, g, b, a):
            if a < 120:
                return False
            if bg_mode == "white":
                return r > 218 and g > 218 and b > 218
            return r <= 36 and g <= 36 and b <= 36

        if all(pixels[cx, cy][3] >= 120 for cx, cy in corners) and any(is_bg(*pixels[cx, cy]) for cx, cy in corners):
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
    if HAS_PIL:
        try:
            with Image.open(path) as raw:
                clean = _clean_pil_background(raw, bg_mode="white")
            hi_pil = clean.resize((140, 140), RESAMPLE_LANCZOS)
            fl_pil = Image.new("RGBA", hi_pil.size, (255, 255, 255, 255))
            fl_pil.putalpha(hi_pil.getchannel("A"))
            hi_pg, fl_pg = _pil_to_pg(hi_pil), _pil_to_pg(fl_pil)
            return hi_pg, fl_pg, _pil_to_pg(clean.resize((112, 112), RESAMPLE_LANCZOS)), _pil_to_pg(clean.resize((40, 40), RESAMPLE_LANCZOS)), {}, {}
        except Exception:
            pass
    try:
        raw = pygame.image.load(path).convert_alpha()
        rw, rh = raw.get_size()
        sc = 132.0 / float(max(1, rw, rh))
        nw, nh = max(1, int(round(rw * sc))), max(1, int(round(rh * sc)))
        scaled = pygame.transform.smoothscale(raw, (nw, nh))
        hi_pg = pygame.Surface((140, 140), pygame.SRCALPHA)
        hi_pg.blit(scaled, ((140 - nw) // 2, (140 - nh) // 2))
        fl_pg = pygame.mask.from_surface(hi_pg).to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0)).convert_alpha()
        return hi_pg, fl_pg, pygame.transform.smoothscale(hi_pg, (112, 112)), pygame.transform.smoothscale(hi_pg, (40, 40)), {}, {}
    except Exception:
        return None


def _build_procedural_bgs(bw, bh):
    themes, rng = [], random.Random(42)
    for label, base, c1, star in (
        ("DEEP NEBULA", (6, 10, 24), (22, 48, 92), (180, 220, 255)),
        ("CRIMSON RIFT", (14, 5, 16), (48, 12, 34), (255, 160, 190)),
        ("SOLAR CORONA", (16, 11, 6), (52, 30, 10), (255, 225, 150)),
    ):
        surf = pygame.Surface((bw, bh))
        surf.fill(base)
        for _ in range(16):
            pygame.draw.circle(surf, c1, (rng.randint(0, bw), rng.randint(0, bh)), rng.randint(85, 215))
        for _ in range(150):
            pygame.draw.circle(surf, star, (rng.randint(0, bw), rng.randint(0, bh)), rng.randint(1, 2))
        themes.append((label, surf))
    return themes


def _load_background_path(path, bw, bh):
    surf = None
    if HAS_PIL:
        try:
            with Image.open(path) as raw:
                pil = _cover_crop_pil(raw.convert("RGB"), bw, bh)
                surf = pygame.image.fromstring(pil.tobytes(), pil.size, "RGB").convert()
        except Exception:
            surf = None
    if surf is None:
        try:
            surf = _cover_crop_pg(pygame.image.load(path), bw, bh).convert()
        except Exception:
            return None
    shade = pygame.Surface((bw, bh), pygame.SRCALPHA)
    shade.fill((4, 8, 20, 38))
    surf.blit(shade, (0, 0))
    return surf


def _bg_label_from_name(fname):
    low = fname.lower()
    if low in BG_LABELS:
        return BG_LABELS[low]
    stem = os.path.splitext(fname)[0].replace("_", " ").replace("-", " ").strip().upper()
    return f"SECTOR {stem}" if stem else "DEEP SPACE"


def _load_asteroid_frames():
    path = resolve_asset("gifs", "astroid.gif")
    large, small = [], []
    if not path or not HAS_PIL:
        return large, small
    try:
        with Image.open(path) as gif:
            base = Image.new("RGBA", gif.size, (0, 0, 0, 0))
            for frame in ImageSequence.Iterator(gif):
                if len(large) >= 24:
                    break
                disposal = getattr(frame, "disposal_method", frame.info.get("disposal", 0))
                frame_img = base.copy()
                frame_img.alpha_composite(frame.convert("RGBA"))
                clean = _clean_pil_background(frame_img, bg_mode="black")
                large.append(_pil_to_pg(clean.resize((86, 86), RESAMPLE_LANCZOS)))
                small.append(_pil_to_pg(clean.resize((46, 46), RESAMPLE_LANCZOS)))
                if disposal == 2:
                    base = Image.new("RGBA", gif.size, (0, 0, 0, 0))
                elif disposal != 3:
                    base = frame_img
    except Exception:
        pass
    return large, small


def _load_icon():
    for args in (("icon.png",), ("icon.ico",), ("ships", "ship_first.png")):
        p = resolve_asset(*args)
        if not p:
            continue
        if HAS_PIL:
            try:
                with Image.open(p) as im:
                    return _pil_to_pg(im.convert("RGBA").resize((64, 64), RESAMPLE_LANCZOS))
            except Exception:
                pass
        try:
            return pygame.transform.smoothscale(pygame.image.load(p).convert_alpha(), (64, 64))
        except Exception:
            pass
    return None


def load_all_assets(progress_cb=None):
    _SKIN_PACK_CACHE.clear()
    _SCREEN_BG_CACHE.clear()
    _DIM_CACHE.clear()
    cb = progress_cb if callable(progress_cb) else (lambda *_: None)
    cb(0.06, "LOADING FONTS...")
    fonts = load_fonts()

    bw, bh = ARENA_W, ARENA_H
    bgs = []
    bg_files = list_asset_files("backgrounds", (".png", ".jpg", ".jpeg", ".webp"))
    total_bg = max(1, len(bg_files))
    for i, (fname, fpath) in enumerate(bg_files):
        cb(0.10 + 0.30 * (i / float(total_bg)), f"LOADING {fname.upper()}...")
        surf = _load_background_path(fpath, bw, bh)
        if surf:
            bgs.append((_bg_label_from_name(fname), surf))
    if not bgs:
        bgs = _build_procedural_bgs(bw, bh)

    ships = {}
    ship_keys = list(SHIP_CONFIG.keys())
    total_sh = max(1, len(ship_keys))
    for i, sf in enumerate(ship_keys):
        cb(0.42 + 0.44 * (i / float(total_sh)), f"CALIBRATING {SHIP_CONFIG[sf]['name'].upper()}...")
        pack = _load_ship_pack(sf)
        if pack:
            ships[sf] = pack
    if not ships:
        fb_hi = pygame.Surface((140, 140), pygame.SRCALPHA)
        pygame.draw.polygon(fb_hi, CYAN, [(70, 8), (16, 126), (70, 100), (124, 126)])
        fb_fl = pygame.Surface((140, 140), pygame.SRCALPHA)
        pygame.draw.polygon(fb_fl, (255, 255, 255), [(70, 8), (16, 126), (70, 100), (124, 126)])
        rot_hi, rot_fl = _build_rot_cache(fb_hi, fb_fl, ROT_STEP)
        ships["ship_first.png"] = (fb_hi, fb_fl, pygame.transform.smoothscale(fb_hi, (112, 112)), pygame.transform.smoothscale(fb_hi, (40, 40)), rot_hi, rot_fl)

    cb(0.90, "LOADING ASTEROIDS...")
    ast_lg, ast_sm = _load_asteroid_frames()
    cb(0.96, "LOADING APP ICON...")
    icon = _load_icon()
    cb(1.0, "READY")
    return {"fonts": fonts, "bgs": bgs, "ships": ships, "ast_large": ast_lg, "ast_small": ast_sm, "icon": icon}
