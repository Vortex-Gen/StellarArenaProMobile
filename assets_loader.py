from collections import deque
import os
import random
import pygame
try:
    from PIL import Image, ImageSequence
    HAS_PIL = True
    LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)
except Exception:
    Image = None
    ImageSequence = None
    HAS_PIL = False
    LANCZOS = None
from paths import resolve_asset, list_asset_files
from config import (
    WIDTH, HEIGHT, ARENA_W, ARENA_H, CYAN, GOLD,
    SHIP_CONFIG, SKINS_CONFIG, PILOTS_CONFIG, PETS_CONFIG, BOSS_ASSET_KEY, ROT_STEP, BG_LABELS,
)

_SKIN_PACK_CACHE = {}
_SCREEN_BG_CACHE = {}
_DIM_CACHE = {}


def _load_font(font_file, size, fallback_file="Orbitron-Bold.ttf", allow_sys=False):
    p = resolve_asset("fonts", font_file) if font_file else None
    if p:
        try:
            fb_p = resolve_asset("fonts", fallback_file)
            if not allow_sys or not (fb_p and os.path.getsize(p) == os.path.getsize(fb_p)):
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
    nw, nh = max(tw, int(round(w * sc))), max(th, int(round(h * sc)))
    resized = pil_img.resize((nw, nh), LANCZOS)
    return resized.crop((max(0, (nw - tw) // 2), max(0, (nh - th) // 2), max(0, (nw - tw) // 2) + tw, max(0, (nh - th) // 2) + th))


def _cover_crop_pg(surf, tw, th):
    w, h = surf.get_size()
    if w == tw and h == th:
        return surf
    sc = max(tw / float(max(1, w)), th / float(max(1, h)))
    nw, nh = max(tw, int(round(w * sc))), max(th, int(round(h * sc)))
    scaled = pygame.transform.smoothscale(surf, (nw, nh))
    return scaled.subsurface(pygame.Rect(max(0, (nw - tw) // 2), max(0, (nh - th) // 2), tw, th)).copy()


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
        dim = _DIM_CACHE.get((cw, ch, da))
        if dim is None:
            dim = pygame.Surface((cw, ch), pygame.SRCALPHA)
            dim.fill((4, 8, 20, da))
            _DIM_CACHE[(cw, ch, da)] = dim
        canvas.blit(dim, (0, 0))


def _build_rot_cache(hi_surf, flash_surf, step=ROT_STEP, scale=0.5):
    return ({d: pygame.transform.rotozoom(hi_surf, d - 90, scale) for d in range(0, 360, step)},
            {d: pygame.transform.rotozoom(flash_surf, d - 90, scale) for d in range(0, 360, step)})


def ensure_ship_rot_cache(pack):
    hi_pg, fl_pg, _, _, rot_hi, rot_fl = pack
    if not rot_hi or not rot_fl:
        r_hi, r_fl = _build_rot_cache(hi_pg, fl_pg, ROT_STEP, 0.5)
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
    if len(_SKIN_PACK_CACHE) > 20:
        _SKIN_PACK_CACHE.clear()
    hi_pg, fl_pg, _, _, _, _ = base
    tinted = hi_pg.copy()
    tr, tg, tb = tint
    tinted.fill((min(255, int(tr * 0.65 + 90)), min(255, int(tg * 0.65 + 90)), min(255, int(tb * 0.65 + 90)), 255), special_flags=pygame.BLEND_RGBA_MULT)
    pack = (tinted, fl_pg, pygame.transform.smoothscale(tinted, (112, 112)), pygame.transform.smoothscale(tinted, (40, 40)), {}, {})
    _SKIN_PACK_CACHE[ck] = pack
    return pack


def _clean_pil_bg(pil_img, bg_mode="white"):
    img = pil_img.convert("RGBA")
    if max(img.size) > 256:
        img.thumbnail((256, 256), LANCZOS)
    w, h = img.size
    px = img.load()
    corners = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
    if not any(px[cx, cy][3] < 40 for cx, cy in corners):
        def is_bg(r, g, b, a):
            return a >= 120 and ((r > 218 and g > 218 and b > 218) if bg_mode == "white" else (r <= 36 and g <= 36 and b <= 36))
        if any(is_bg(*px[cx, cy]) for cx, cy in corners):
            vis, q = bytearray(w * h), deque()
            for cx, cy in corners:
                if is_bg(*px[cx, cy]):
                    vis[cy * w + cx] = 1; q.append((cx, cy))
            while q:
                x, y = q.popleft()
                r, g, b, a = px[x, y]
                if is_bg(r, g, b, a):
                    px[x, y] = (r, g, b, 0)
                    for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                        if 0 <= nx < w and 0 <= ny < h and not vis[ny * w + nx]:
                            vis[ny * w + nx] = 1; q.append((nx, ny))
    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)
    cw, ch = img.size
    side = max(cw, ch) + 8
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(img, ((side - cw) // 2, (side - ch) // 2))
    return sq


def _pil_to_pg(im):
    return pygame.image.fromstring(im.tobytes(), im.size, "RGBA").convert_alpha()


def _load_sprite_pack(folder, filename):
    path = resolve_asset(folder, filename)
    if not path:
        return None
    if HAS_PIL:
        try:
            with Image.open(path) as raw:
                clean = _clean_pil_bg(raw, "white")
            hi_pil = clean.resize((140, 140), LANCZOS)
            fl_pil = Image.new("RGBA", hi_pil.size, (255, 255, 255, 255))
            fl_pil.putalpha(hi_pil.getchannel("A"))
            return _pil_to_pg(hi_pil), _pil_to_pg(fl_pil), _pil_to_pg(clean.resize((112, 112), LANCZOS)), _pil_to_pg(clean.resize((40, 40), LANCZOS)), {}, {}
        except Exception:
            pass
    try:
        raw = pygame.image.load(path).convert_alpha()
        rw, rh = raw.get_size()
        sc = 132.0 / float(max(1, rw, rh))
        scaled = pygame.transform.smoothscale(raw, (max(1, int(round(rw * sc))), max(1, int(round(rh * sc)))))
        hi_pg = pygame.Surface((140, 140), pygame.SRCALPHA)
        hi_pg.blit(scaled, ((140 - scaled.get_width()) // 2, (140 - scaled.get_height()) // 2))
        fl_pg = pygame.mask.from_surface(hi_pg).to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0)).convert_alpha()
        return hi_pg, fl_pg, pygame.transform.smoothscale(hi_pg, (112, 112)), pygame.transform.smoothscale(hi_pg, (40, 40)), {}, {}
    except Exception:
        return None


def _load_pilot_pack(filename, color):
    path = resolve_asset("pilots", filename) if filename else None
    surf = None
    if path and HAS_PIL:
        try:
            with Image.open(path) as im:
                surf = _pil_to_pg(_cover_crop_pil(im.convert("RGBA"), 144, 144))
        except Exception:
            surf = None
    if surf is None and path:
        try:
            surf = _cover_crop_pg(pygame.image.load(path).convert_alpha(), 144, 144)
        except Exception:
            surf = None
    if surf is None:
        surf = pygame.Surface((144, 144), pygame.SRCALPHA)
        pygame.draw.circle(surf, (20, 30, 56), (72, 72), 68)
        pygame.draw.circle(surf, color, (72, 72), 68, 4)
    return {"lg": surf, "md": pygame.transform.smoothscale(surf, (88, 88)), "sm": pygame.transform.smoothscale(surf, (52, 52))}


def _load_bg(path, bw, bh):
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


def _load_asteroid_frames():
    path = resolve_asset("gifs", "astroid.gif")
    lg, sm = [], []
    if not path or not HAS_PIL:
        return lg, sm
    try:
        with Image.open(path) as gif:
            base = Image.new("RGBA", gif.size, (0, 0, 0, 0))
            for fr in ImageSequence.Iterator(gif):
                if len(lg) >= 24:
                    break
                disp = getattr(fr, "disposal_method", fr.info.get("disposal", 0))
                cur = base.copy(); cur.alpha_composite(fr.convert("RGBA"))
                cl = _clean_pil_bg(cur, "black")
                lg.append(_pil_to_pg(cl.resize((82, 82), LANCZOS)))
                sm.append(_pil_to_pg(cl.resize((44, 44), LANCZOS)))
                base = Image.new("RGBA", gif.size, (0, 0, 0, 0)) if disp == 2 else (base if disp == 3 else cur)
    except Exception:
        pass
    return lg, sm


def load_all_assets(progress_cb=None):
    _SKIN_PACK_CACHE.clear(); _SCREEN_BG_CACHE.clear(); _DIM_CACHE.clear()
    cb = progress_cb if callable(progress_cb) else (lambda *_: None)
    cb(0.05, "LOADING FONTS...")
    fonts = load_fonts()

    bgs, bg_files = [], list_asset_files("backgrounds", (".png", ".jpg", ".jpeg", ".webp"))
    for i, (fn, fp) in enumerate(bg_files):
        cb(0.08 + 0.24 * (i / float(max(1, len(bg_files)))), f"SECTOR {fn.upper()}...")
        s = _load_bg(fp, ARENA_W, ARENA_H)
        if s:
            lbl = BG_LABELS.get(fn.lower(), os.path.splitext(fn)[0].upper())
            bgs.append((lbl, s))
    if not bgs:
        surf = pygame.Surface((ARENA_W, ARENA_H)); surf.fill((6, 10, 24))
        bgs = [("DEEP NEBULA", surf)]

    ships, ship_keys = {}, list(SHIP_CONFIG.keys()) + [BOSS_ASSET_KEY]
    for i, sf in enumerate(ship_keys):
        nm = SHIP_CONFIG[sf]["name"] if sf in SHIP_CONFIG else "OMEGA OVERLORD"
        cb(0.34 + 0.36 * (i / float(max(1, len(ship_keys)))), f"CALIBRATING {nm.upper()}...")
        pack = _load_sprite_pack("ships", sf)
        if pack:
            ships[sf] = pack
    if not ships:
        fb = pygame.Surface((140, 140), pygame.SRCALPHA); pygame.draw.polygon(fb, CYAN, [(70, 8), (16, 126), (70, 100), (124, 126)])
        fl = pygame.Surface((140, 140), pygame.SRCALPHA); pygame.draw.polygon(fl, (255, 255, 255), [(70, 8), (16, 126), (70, 100), (124, 126)])
        ships["ship_first.png"] = (fb, fl, pygame.transform.smoothscale(fb, (112, 112)), pygame.transform.smoothscale(fb, (40, 40)), *_build_rot_cache(fb, fl))

    cb(0.74, "LOADING COMPANION DRONES...")
    pets = {}
    for pid, pcfg in PETS_CONFIG.items():
        if pcfg.get("file"):
            pk = _load_sprite_pack("pets", pcfg["file"])
            if pk:
                hi = pygame.transform.smoothscale(pk[0], (52, 52))
                pets[pid] = {"hi": hi, "prev": pk[2], "hud": pk[3], "rots": {d: pygame.transform.rotozoom(hi, d - 90, 1.0) for d in range(0, 360, ROT_STEP)}}

    cb(0.84, "RECRUITING PILOTS...")
    pilots = {pid: _load_pilot_pack(pcfg.get("file"), pcfg["color"]) for pid, pcfg in PILOTS_CONFIG.items()}

    cb(0.92, "LOADING ASTEROIDS & ICON...")
    ast_lg, ast_sm = _load_asteroid_frames()
    ic_p = resolve_asset("icon.png") or resolve_asset("ships", "ship_first.png")
    icon = None
    if ic_p:
        try:
            icon = pygame.transform.smoothscale(pygame.image.load(ic_p).convert_alpha(), (64, 64))
        except Exception:
            icon = None
    cb(1.0, "READY")
    return {"fonts": fonts, "bgs": bgs, "ships": ships, "pets": pets, "pilots": pilots, "ast_large": ast_lg, "ast_small": ast_sm, "icon": icon}
