from collections import deque
import os
import pygame
try:
    from PIL import Image, ImageDraw, ImageSequence
    HAS_PIL = True
    LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)
except Exception:
    Image = ImageDraw = ImageSequence = None
    HAS_PIL = False
    LANCZOS = None
from paths import resolve_asset, list_asset_files
from config import (
    WIDTH, HEIGHT, ARENA_W, ARENA_H, CYAN, GOLD, GREEN, MAGENTA, ORANGE,
    SHIP_CONFIG, SKINS_CONFIG, PILOTS_CONFIG, PETS_CONFIG, BOSS_ASSET_KEY, ROT_STEP, BG_LABELS,
)

_SKIN_PACK_CACHE, _SCREEN_BG_CACHE = {}, {}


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
        for fp in ("/system/fonts/Roboto-Bold.ttf", "/system/fonts/DroidSans-Bold.ttf", "/system/fonts/NotoSans-Bold.ttf", "/system/fonts/DroidSansMono.ttf", "/system/fonts/Roboto-Regular.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
            if os.path.isfile(fp):
                try: return pygame.font.Font(fp, size)
                except Exception: pass
        for sys_name in ("roboto", "jetbrainsmono", "dejavusansmono", "liberationmono", "arial"):
            sp = pygame.font.match_font(sys_name, bold=True)
            if sp:
                try: return pygame.font.Font(sp, size)
                except Exception: pass
    fb = resolve_asset("fonts", fallback_file) if fallback_file else None
    if fb:
        try: return pygame.font.Font(fb, size)
        except Exception: pass
    return pygame.font.Font(None, int(size * 1.25))


def load_fonts():
    return {
        "title": _load_font("Orbitron-Bold.ttf", 44), "h1": _load_font("Orbitron-Bold.ttf", 34),
        "h2": _load_font("Orbitron-Bold.ttf", 24), "ui_bold": _load_font("JetBrainsMono-Bold.ttf", 20, allow_sys=True),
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
    ox, oy = max(0, (nw - tw) // 2), max(0, (nh - th) // 2)
    return resized.crop((ox, oy, ox + tw, oy + th))


def _cover_crop_pg(surf, tw, th):
    w, h = surf.get_size()
    if (w, h) == (tw, th): return surf
    sc = max(tw / float(max(1, w)), th / float(max(1, h)))
    nw, nh = max(tw, int(round(w * sc))), max(th, int(round(h * sc)))
    scaled = pygame.transform.smoothscale(surf, (nw, nh))
    return scaled.subsurface(pygame.Rect(max(0, (nw - tw) // 2), max(0, (nh - th) // 2), tw, th)).copy()


def load_splash_surface(tw=WIDTH, th=HEIGHT):
    path = resolve_asset("splash.png")
    if not path: return None
    try: return _cover_crop_pg(pygame.image.load(path), tw, th).convert()
    except Exception: pass
    if HAS_PIL:
        try:
            with Image.open(path) as im:
                pil = _cover_crop_pil(im.convert("RGB"), tw, th)
                return pygame.image.fromstring(pil.tobytes(), pil.size, "RGB").convert()
        except Exception: pass
    return None


def draw_screen_bg(canvas, assets, bg_idx=0, dim_alpha=95):
    bgs = assets.get("bgs") or []
    cw, ch = canvas.get_size()
    if not bgs:
        canvas.fill((6, 10, 22)); return
    _, bg_surf = bgs[int(bg_idx) % len(bgs)]
    da = max(0, min(255, int(dim_alpha)))
    ck = (id(bg_surf), cw, ch, da)
    cached = _SCREEN_BG_CACHE.get(ck)
    if cached is None:
        if len(_SCREEN_BG_CACHE) > 4: _SCREEN_BG_CACHE.clear()
        baked = _cover_crop_pg(bg_surf, cw, ch).convert()
        if da > 0:
            dim = pygame.Surface((cw, ch), pygame.SRCALPHA)
            dim.fill((4, 8, 20, da)); baked.blit(dim, (0, 0))
        cached = baked.convert(); _SCREEN_BG_CACHE[ck] = cached
    canvas.blit(cached, (0, 0))


def _build_rot_cache(hi_surf, flash_surf, step=ROT_STEP, scale=0.5):
    return ({d: pygame.transform.rotozoom(hi_surf, d - 90, scale) for d in range(0, 360, step)},
            {d: pygame.transform.rotozoom(flash_surf, d - 90, scale) for d in range(0, 360, step)})


def ensure_ship_rot_cache(pack):
    hi_pg, fl_pg, _, _, rot_hi, rot_fl = pack
    if not rot_hi or not rot_fl:
        r_hi, r_fl = _build_rot_cache(hi_pg, fl_pg, ROT_STEP, 0.5)
        rot_hi.update(r_hi); rot_fl.update(r_fl)
    return pack


def get_tinted_ship_pack(ship_assets, ship_key, skin_id="default"):
    base = ship_assets.get(ship_key)
    if base is None:
        if not ship_assets: return None
        ship_key, base = next(iter(ship_assets.items()))
    if not skin_id or skin_id == "default" or skin_id not in SKINS_CONFIG: return base
    tint = SKINS_CONFIG[skin_id].get("tint")
    if not tint: return base
    ck = (ship_key, skin_id)
    if ck in _SKIN_PACK_CACHE: return _SKIN_PACK_CACHE[ck]
    if len(_SKIN_PACK_CACHE) > 8: _SKIN_PACK_CACHE.clear()
    hi_pg, fl_pg, _, _, _, _ = base
    tinted = hi_pg.copy(); tr, tg, tb = tint
    tinted.fill((min(255, int(tr * 0.65 + 90)), min(255, int(tg * 0.65 + 90)), min(255, int(tb * 0.65 + 90)), 255), special_flags=pygame.BLEND_RGBA_MULT)
    pack = (tinted, fl_pg, pygame.transform.smoothscale(tinted, (112, 112)), pygame.transform.smoothscale(tinted, (40, 40)), {}, {})
    _SKIN_PACK_CACHE[ck] = pack; return pack


def _clean_pil_bg(pil_img, bg_mode="auto"):
    img = pil_img.convert("RGBA")
    if max(img.size) > 256: img.thumbnail((256, 256), LANCZOS)
    w, h = img.size; px = img.load()
    corners = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
    if not any(px[cx, cy][3] < 40 for cx, cy in corners):
        white_bg = all(px[cx, cy][0] > 205 and px[cx, cy][1] > 205 and px[cx, cy][2] > 205 for cx, cy in corners)
        black_bg = all(px[cx, cy][0] < 34 and px[cx, cy][1] < 34 and px[cx, cy][2] < 34 for cx, cy in corners)
        use_w = (bg_mode == "white" and not black_bg) or (bg_mode == "auto" and white_bg)
        use_b = (bg_mode == "black") or (bg_mode == "auto" and black_bg)
        def is_bg(r, g, b, a):
            return a >= 120 and ((r > 205 and g > 205 and b > 205) if use_w else (r < 34 and g < 34 and b < 34 if use_b else False))
        if use_w or use_b:
            vis, q = bytearray(w * h), deque()
            for cx, cy in corners:
                if is_bg(*px[cx, cy]): vis[cy * w + cx] = 1; q.append((cx, cy))
            while q:
                x, y = q.popleft(); r, g, b, a = px[x, y]
                if is_bg(r, g, b, a):
                    px[x, y] = (r, g, b, 0)
                    for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                        if 0 <= nx < w and 0 <= ny < h and not vis[ny * w + nx]:
                            vis[ny * w + nx] = 1; q.append((nx, ny))
    bbox = img.getbbox()
    if bbox: img = img.crop(bbox)
    cw, ch = img.size; side = max(cw, ch) + 8
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(img, ((side - cw) // 2, (side - ch) // 2)); return sq


def _pil_to_pg(im):
    return pygame.image.fromstring(im.tobytes(), im.size, "RGBA").convert_alpha()


def _load_sprite_pack(folder, filename, direct_path=None):
    path = direct_path or resolve_asset(folder, filename)
    if not path: return None
    if HAS_PIL:
        try:
            with Image.open(path) as raw: clean = _clean_pil_bg(raw, "auto")
            hi_pil = clean.resize((140, 140), LANCZOS)
            fl_pil = Image.new("RGBA", hi_pil.size, (255, 255, 255, 255)); fl_pil.putalpha(hi_pil.getchannel("A"))
            return _pil_to_pg(hi_pil), _pil_to_pg(fl_pil), _pil_to_pg(clean.resize((112, 112), LANCZOS)), _pil_to_pg(clean.resize((40, 40), LANCZOS)), {}, {}
        except Exception: pass
    try:
        raw = pygame.image.load(path).convert_alpha(); rw, rh = raw.get_size()
        sc = 132.0 / float(max(1, rw, rh))
        scaled = pygame.transform.smoothscale(raw, (max(1, int(round(rw * sc))), max(1, int(round(rh * sc)))))
        hi_pg = pygame.Surface((140, 140), pygame.SRCALPHA)
        hi_pg.blit(scaled, ((140 - scaled.get_width()) // 2, (140 - scaled.get_height()) // 2))
        fl_pg = pygame.mask.from_surface(hi_pg).to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0)).convert_alpha()
        return hi_pg, fl_pg, pygame.transform.smoothscale(hi_pg, (112, 112)), pygame.transform.smoothscale(hi_pg, (40, 40)), {}, {}
    except Exception: return None


def _auto_register_ship(fn, pack):
    if fn in SHIP_CONFIG or fn == BOSS_ASSET_KEY: return
    col = pygame.transform.average_color(pack[0])[:3]
    bright = (max(80, min(255, col[0] + 60)), max(80, min(255, col[1] + 60)), max(80, min(255, col[2] + 60)))
    nm = os.path.splitext(fn)[0].replace("-removebg-preview", "").replace("ship_", "").replace("_", " ").strip().title() or "Vanguard X"
    SHIP_CONFIG[fn] = {
        "name": nm, "max_hp": 124, "max_shield": 78, "speed": 0.75, "radius": 26,
        "weapon": "twin", "ability": "Phase Dash", "ult": "meteor_rain",
        "desc": f"Custom prototype {nm} interceptor with dual plasma cannons.", "color": bright, "bullet_color": bright,
        "tier": "ELITE", "unlock_cost": 0, "unlock_currency": "free",
        "muzzles": [(28, -10, 0.95), (28, 10, 0.95)], "thrusters": [(-25, -8, 5, bright), (-25, 8, 5, ORANGE)],
    }


def _load_pilot_pack(filename, color):
    path = resolve_asset("pilots", filename) if filename else None
    surf = None
    if path and HAS_PIL:
        try:
            with Image.open(path) as im: surf = _pil_to_pg(_cover_crop_pil(im.convert("RGBA"), 144, 144))
        except Exception: surf = None
    if surf is None and path:
        try: surf = _cover_crop_pg(pygame.image.load(path).convert_alpha(), 144, 144)
        except Exception: surf = None
    if surf is None:
        surf = pygame.Surface((144, 144), pygame.SRCALPHA)
        pygame.draw.circle(surf, (18, 28, 54), (72, 72), 68)
    pygame.draw.rect(surf, (*color[:3], 180), (2, 2, 140, 140), 3, border_radius=14)
    for cx, cy, dx, dy in ((4, 4, 18, 18), (139, 4, -18, 18), (4, 139, 18, -18), (139, 139, -18, -18)):
        pygame.draw.line(surf, (255, 255, 255), (cx, cy), (cx + dx, cy), 3)
        pygame.draw.line(surf, (255, 255, 255), (cx, cy), (cx, cy + dy), 3)
    return {"lg": surf, "md": pygame.transform.smoothscale(surf, (88, 88)), "sm": pygame.transform.smoothscale(surf, (52, 52))}


def _load_bg(path, bw, bh):
    surf = None
    if HAS_PIL:
        try:
            with Image.open(path) as raw:
                pil = _cover_crop_pil(raw.convert("RGB"), bw, bh)
                surf = pygame.image.fromstring(pil.tobytes(), pil.size, "RGB").convert()
        except Exception: surf = None
    if surf is None:
        try: surf = _cover_crop_pg(pygame.image.load(path), bw, bh).convert()
        except Exception: return None
    shade = pygame.Surface((bw, bh), pygame.SRCALPHA); shade.fill((4, 8, 20, 38)); surf.blit(shade, (0, 0))
    return surf


def _load_asteroid_frames():
    path = resolve_asset("gifs", "astroid.gif"); lg, sm = [], []
    if not path or not HAS_PIL: return lg, sm
    try:
        with Image.open(path) as gif:
            base = Image.new("RGBA", gif.size, (0, 0, 0, 0))
            for fr in ImageSequence.Iterator(gif):
                if len(lg) >= 24: break
                disp = getattr(fr, "disposal_method", fr.info.get("disposal", 0))
                cur = base.copy(); cur.alpha_composite(fr.convert("RGBA")); cl = _clean_pil_bg(cur, "black")
                lg.append(_pil_to_pg(cl.resize((82, 82), LANCZOS))); sm.append(_pil_to_pg(cl.resize((44, 44), LANCZOS)))
                base = Image.new("RGBA", gif.size, (0, 0, 0, 0)) if disp == 2 else (base if disp == 3 else cur)
    except Exception: pass
    return lg, sm


def clear_runtime_caches():
    _SKIN_PACK_CACHE.clear(); _SCREEN_BG_CACHE.clear()


def load_all_assets(progress_cb=None):
    _SKIN_PACK_CACHE.clear(); _SCREEN_BG_CACHE.clear()
    cb = progress_cb if callable(progress_cb) else (lambda *_: None)
    cb(0.05, "LOADING FONTS..."); fonts = load_fonts()
    bgs, bg_files = [], list_asset_files("backgrounds", (".png", ".jpg", ".jpeg", ".webp"))
    for i, (fn, fp) in enumerate(bg_files):
        cb(0.08 + 0.24 * (i / float(max(1, len(bg_files)))), f"SECTOR {fn.upper()}...")
        s = _load_bg(fp, ARENA_W, ARENA_H)
        if s: bgs.append((BG_LABELS.get(fn.lower(), os.path.splitext(fn)[0].upper()), s))
    if not bgs:
        surf = pygame.Surface((ARENA_W, ARENA_H)); surf.fill((6, 10, 24)); bgs = [("DEEP NEBULA", surf)]

    ships, disk_ships = {}, dict(list_asset_files("ships", (".png", ".jpg", ".jpeg", ".webp")))
    all_keys = list(dict.fromkeys(list(SHIP_CONFIG.keys()) + [BOSS_ASSET_KEY] + list(disk_ships.keys())))
    for i, sf in enumerate(all_keys):
        nm = SHIP_CONFIG[sf]["name"] if sf in SHIP_CONFIG else sf
        cb(0.34 + 0.38 * (i / float(max(1, len(all_keys)))), f"CALIBRATING {nm.upper()}...")
        pack = _load_sprite_pack("ships", sf, disk_ships.get(sf))
        if pack:
            _auto_register_ship(sf, pack); ships[sf] = pack
        elif sf in SHIP_CONFIG or sf == BOSS_ASSET_KEY:
            col = SHIP_CONFIG.get(sf, {}).get("color", CYAN)
            fb = pygame.Surface((140, 140), pygame.SRCALPHA); pygame.draw.polygon(fb, col, [(70, 8), (16, 126), (70, 100), (124, 126)])
            fl = pygame.Surface((140, 140), pygame.SRCALPHA); pygame.draw.polygon(fl, (255, 255, 255), [(70, 8), (16, 126), (70, 100), (124, 126)])
            ships[sf] = (fb, fl, pygame.transform.smoothscale(fb, (112, 112)), pygame.transform.smoothscale(fb, (40, 40)), {}, {})

    cb(0.76, "LOADING COMPANION DRONES..."); pets = {}
    for pid, pcfg in PETS_CONFIG.items():
        if pcfg.get("file"):
            pk = _load_sprite_pack("pets", pcfg["file"])
            if pk:
                hi = pygame.transform.smoothscale(pk[0], (56, 56))
                prev = pk[2].copy(); pygame.draw.circle(prev, (*pcfg["color"][:3], 170), (56, 56), 52, 2)
                pets[pid] = {"hi": hi, "prev": prev, "hud": pk[3], "rots": {d: pygame.transform.rotozoom(hi, d - 90, 1.0) for d in range(0, 360, ROT_STEP)}}

    cb(0.84, "RECRUITING PILOTS...")
    pilots = {pid: _load_pilot_pack(pcfg.get("file"), pcfg["color"]) for pid, pcfg in PILOTS_CONFIG.items()}
    cb(0.92, "LOADING ASTEROIDS & ICON..."); ast_lg, ast_sm = _load_asteroid_frames()
    ic_p = resolve_asset("icon.png") or resolve_asset("ships", "ship_first.png")
    icon = None
    if ic_p:
        try: icon = pygame.transform.smoothscale(pygame.image.load(ic_p).convert_alpha(), (64, 64))
        except Exception: icon = None
    cb(1.0, "READY")
    return {"fonts": fonts, "bgs": bgs, "ships": ships, "pets": pets, "pilots": pilots, "ast_large": ast_lg, "ast_small": ast_sm, "icon": icon}
