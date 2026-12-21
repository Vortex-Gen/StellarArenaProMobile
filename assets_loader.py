from collections import deque
import os
import pygame
try:
    from PIL import Image, ImageSequence
    HAS_PIL = True
    LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)
except Exception:
    Image = ImageSequence = None
    HAS_PIL = False
    LANCZOS = None
from paths import resolve_asset, list_asset_files
from config import (
    WIDTH, HEIGHT, ARENA_W, ARENA_H, CYAN, GOLD, GREEN, MAGENTA, ORANGE,
    SHIP_CONFIG, SKINS_CONFIG, PILOTS_CONFIG, PETS_CONFIG, BOSS_KEYS, ROT_STEP, BG_LABELS,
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
        for sys_name in ("jetbrainsmono", "dejavusansmono", "liberationmono", "roboto", "arial"):
            sp = pygame.font.match_font(sys_name, bold=True)
            if sp:
                try:
                    return pygame.font.Font(sp, size)
                except Exception:
                    pass
    fb = resolve_asset("fonts", fallback_file) if fallback_file else None
    if fb:
        try:
            return pygame.font.Font(fb, size)
        except Exception:
            pass
    return pygame.font.Font(None, int(size * 1.25))


def load_fonts():
    return {
        "title": _load_font("Orbitron-Bold.ttf", 44), "h1": _load_font("Orbitron-Bold.ttf", 34),
        "h2": _load_font("Orbitron-Bold.ttf", 24), "ui_bold": _load_font("Orbitron-Bold.ttf", 20),
        "hud": _load_font("JetBrainsMono-Bold.ttf", 19, allow_sys=True),
        "small": _load_font("JetBrainsMono-Bold.ttf", 17, allow_sys=True),
        "tiny": _load_font("JetBrainsMono-Bold.ttf", 15, allow_sys=True),
        "dmg": _load_font("JetBrainsMono-Bold.ttf", 21, allow_sys=True),
        "mono": _load_font("JetBrainsMono-Bold.ttf", 17, allow_sys=True),
    }


def _cover_crop_pg(surf, tw, th):
    w, h = surf.get_size()
    if (w, h) == (tw, th):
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
        return None


def draw_screen_bg(canvas, assets, bg_idx=0, dim_alpha=95, use_lobby=False):
    bgs = assets.get("bgs") or []
    cw, ch = canvas.get_size()
    bg_surf = assets.get("lobby_bg") if (use_lobby and assets.get("lobby_bg") is not None) else None
    if bg_surf is None:
        if not bgs:
            canvas.fill((6, 10, 22))
            return
        _, bg_surf = bgs[int(bg_idx) % len(bgs)]
    da = max(0, min(255, int(dim_alpha)))
    ck = (id(bg_surf), cw, ch, da)
    cached = _SCREEN_BG_CACHE.get(ck)
    if cached is None:
        if len(_SCREEN_BG_CACHE) > 10:
            _SCREEN_BG_CACHE.clear()
        baked = _cover_crop_pg(bg_surf, cw, ch).convert()
        if da > 0:
            dim = pygame.Surface((cw, ch), pygame.SRCALPHA)
            dim.fill((4, 8, 20, da))
            baked.blit(dim, (0, 0))
        cached = baked.convert()
        _SCREEN_BG_CACHE[ck] = cached
    canvas.blit(cached, (0, 0))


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
    if len(_SKIN_PACK_CACHE) > 16:
        _SKIN_PACK_CACHE.clear()
    hi_pg, fl_pg, _, _, _, _ = base
    tinted = hi_pg.copy()
    tr, tg, tb = tint
    tinted.fill((min(255, int(tr * 0.65 + 90)), min(255, int(tg * 0.65 + 90)), min(255, int(tb * 0.65 + 90)), 255),
                special_flags=pygame.BLEND_RGBA_MULT)
    pack = (tinted, fl_pg, pygame.transform.smoothscale(tinted, (112, 112)), pygame.transform.smoothscale(tinted, (40, 40)), {}, {})
    _SKIN_PACK_CACHE[ck] = pack
    return pack


def _load_rgba_scaled(folder, filename, size):
    p = resolve_asset(folder, filename)
    if not p:
        return None
    try:
        img = pygame.image.load(p).convert_alpha()
        if size is not None:
            tw, th = size if isinstance(size, tuple) else (size, size)
            if img.get_size() != (tw, th):
                img = pygame.transform.smoothscale(img, (tw, th))
        return img
    except Exception:
        return None


def _load_sprite_pack(folder, filename, direct_path=None):
    path = direct_path or resolve_asset(folder, filename)
    if not path:
        return None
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


def _auto_register_ship(fn, pack):
    if fn in SHIP_CONFIG or fn in BOSS_KEYS:
        return
    col = pygame.transform.average_color(pack[0])[:3]
    bright = (max(80, min(255, col[0] + 60)), max(80, min(255, col[1] + 60)), max(80, min(255, col[2] + 60)))
    nm = os.path.splitext(fn)[0].replace("-removebg-preview", "").replace("ship_", "").replace("_", " ").strip().title() or "Vanguard X"
    SHIP_CONFIG[fn] = {
        "name": nm, "max_hp": 124, "max_shield": 78, "speed": 0.75, "radius": 26,
        "weapon": "twin", "ability": "Phase Dash", "ult": "meteor_rain",
        "desc": f"Custom prototype {nm} interceptor.", "color": bright, "bullet_color": bright,
        "tier": "ELITE", "unlock_cost": 0, "unlock_currency": "free",
        "muzzles": [(28, -10, 0.95), (28, 10, 0.95)], "thrusters": [(-25, -8, 5, bright), (-25, 8, 5, ORANGE)],
    }


def _load_pilot_pack(filename, color):
    path = resolve_asset("pilots", filename) if filename else None
    surf = None
    if path:
        try:
            surf = _cover_crop_pg(pygame.image.load(path).convert_alpha(), 144, 144)
        except Exception:
            surf = None
    if surf is None:
        surf = pygame.Surface((144, 144), pygame.SRCALPHA)
        pygame.draw.circle(surf, (18, 28, 54), (72, 72), 68)
    pygame.draw.rect(surf, (*color[:3], 180), (2, 2, 140, 140), 3, border_radius=14)
    return {"lg": surf, "md": pygame.transform.smoothscale(surf, (88, 88)), "sm": pygame.transform.smoothscale(surf, (52, 52))}


def _load_bg(path, bw, bh):
    try:
        surf = _cover_crop_pg(pygame.image.load(path), bw, bh).convert()
        shade = pygame.Surface((bw, bh), pygame.SRCALPHA)
        shade.fill((4, 8, 20, 34))
        surf.blit(shade, (0, 0))
        return surf
    except Exception:
        return None


def _load_asteroid_frames():
    path = resolve_asset("gifs", "astroid.gif")
    lg, sm = [], []
    if not path or not HAS_PIL:
        return lg, sm
    try:
        with Image.open(path) as gif:
            base = Image.new("RGBA", gif.size, (0, 0, 0, 0))
            for fr in ImageSequence.Iterator(gif):
                if len(lg) >= 20:
                    break
                cur = base.copy()
                cur.alpha_composite(fr.convert("RGBA"))
                cr = cur.resize((82, 82), LANCZOS)
                px = cr.load()
                if px[0, 0][3] > 200 and max(px[0, 0][:3]) < 34:
                    q, vis = deque([(0, 0), (81, 0), (0, 81), (81, 81)]), set()
                    while q:
                        ax, ay = q.popleft()
                        if (ax, ay) in vis: continue
                        vis.add((ax, ay))
                        r, g, b, a = px[ax, ay]
                        if a > 20 and max(r, g, b) < 34:
                            px[ax, ay] = (r, g, b, 0)
                            for nx, ny in ((ax+1, ay), (ax-1, ay), (ax, ay+1), (ax, ay-1)):
                                if 0 <= nx < 82 and 0 <= ny < 82 and (nx, ny) not in vis: q.append((nx, ny))
                lg.append(pygame.image.fromstring(cr.tobytes(), cr.size, "RGBA").convert_alpha())
                sm_i = cr.resize((44, 44), LANCZOS)
                sm.append(pygame.image.fromstring(sm_i.tobytes(), sm_i.size, "RGBA").convert_alpha())
                base = cur
    except Exception:
        pass
    return lg, sm


def load_all_assets(progress_cb=None):
    _SKIN_PACK_CACHE.clear()
    _SCREEN_BG_CACHE.clear()
    cb = progress_cb if callable(progress_cb) else (lambda *_: None)
    cb(0.05, "LOADING FONTS...")
    fonts = load_fonts()

    bgs, lobby_bg = [], None
    for fn, fp in list_asset_files("backgrounds", (".png", ".jpg", ".jpeg", ".webp")):
        s = _load_bg(fp, ARENA_W, ARENA_H)
        if not s:
            continue
        if fn.lower() == "lobby_bridge.png":
            lobby_bg = s
        else:
            bgs.append((BG_LABELS.get(fn.lower(), os.path.splitext(fn)[0].upper()), s))
    if not bgs:
        surf = pygame.Surface((ARENA_W, ARENA_H))
        surf.fill((6, 10, 24))
        bgs = [("DEEP NEBULA", surf)]

    ships, disk_ships = {}, dict(list_asset_files("ships", (".png", ".jpg", ".jpeg", ".webp")))
    all_keys = list(dict.fromkeys(list(SHIP_CONFIG.keys()) + list(BOSS_KEYS) + list(disk_ships.keys())))
    for i, sf in enumerate(all_keys):
        cb(0.20 + 0.45 * (i / float(max(1, len(all_keys)))), f"CALIBRATING FLEET {i + 1}/{len(all_keys)}...")
        pack = _load_sprite_pack("ships", sf, disk_ships.get(sf))
        if pack:
            _auto_register_ship(sf, pack)
            ensure_ship_rot_cache(pack)
            ships[sf] = pack
        elif sf in SHIP_CONFIG or sf in BOSS_KEYS:
            col = SHIP_CONFIG.get(sf, {}).get("color", CYAN)
            fb = pygame.Surface((140, 140), pygame.SRCALPHA)
            pygame.draw.polygon(fb, col, [(70, 8), (16, 126), (70, 100), (124, 126)])
            fl = pygame.Surface((140, 140), pygame.SRCALPHA)
            pygame.draw.polygon(fl, (255, 255, 255), [(70, 8), (16, 126), (70, 100), (124, 126)])
            pk = (fb, fl, pygame.transform.smoothscale(fb, (112, 112)), pygame.transform.smoothscale(fb, (40, 40)), {}, {})
            ensure_ship_rot_cache(pk)
            ships[sf] = pk

    cb(0.72, "LOADING VFX & PROJECTILES...")
    vfx = {
        "vortex": _load_rgba_scaled("vfx", "vfx_vortex.png", 160),
        "explosion": _load_rgba_scaled("vfx", "vfx_explosion.png", 140),
        "shield": _load_rgba_scaled("vfx", "vfx_shield.png", 86),
        "emp": _load_rgba_scaled("vfx", "vfx_emp.png", 180),
        "beam": _load_rgba_scaled("vfx", "vfx_beam.png", (256, 48)),
        "wormhole": _load_rgba_scaled("vfx", "vfx_wormhole.png", 96),
    }
    projectiles = {
        "plasma": _load_rgba_scaled("projectiles", "proj_plasma.png", 26),
        "missile": _load_rgba_scaled("projectiles", "proj_missile.png", 28),
        "katana": _load_rgba_scaled("projectiles", "proj_katana.png", 28),
        "flak": _load_rgba_scaled("projectiles", "proj_flak.png", 26),
    }
    for pk in ("missile", "katana"):
        if projectiles.get(pk):
            projectiles[pk + "_rots"] = {d: pygame.transform.rotozoom(projectiles[pk], d - 90, 1.0) for d in range(0, 360, ROT_STEP)}

    cb(0.82, "LOADING UI & COMPANIONS...")
    ui_icons = {}
    for fn, _ in list_asset_files("ui", (".png",)):
        nm = os.path.splitext(fn)[0].lower()
        sz = (320, 220) if "pedestal" in nm else (160 if "crate" in nm or "boss" in nm else 56)
        ui_icons[nm] = _load_rgba_scaled("ui", fn, sz)
    for rk_i, rk_nm in enumerate(("bronze", "silver", "gold", "platinum", "diamond", "ace", "conqueror"), 1):
        img = _load_rgba_scaled("ui", f"rank_{rk_i}_{rk_nm}.png", 64)
        if img:
            ui_icons[f"rank_{rk_nm}"] = img

    pets = {}
    for pid, pcfg in PETS_CONFIG.items():
        if pcfg.get("file"):
            pk = _load_sprite_pack("pets", pcfg["file"])
            if pk:
                hi = pygame.transform.smoothscale(pk[0], (56, 56))
                prev = pk[2].copy()
                pygame.draw.circle(prev, (*pcfg["color"][:3], 170), (56, 56), 52, 2)
                pets[pid] = {"hi": hi, "prev": prev, "hud": pk[3],
                             "rots": {d: pygame.transform.rotozoom(hi, d - 90, 1.0) for d in range(0, 360, ROT_STEP)}}

    pilots = {pid: _load_pilot_pack(pcfg.get("file"), pcfg["color"]) for pid, pcfg in PILOTS_CONFIG.items()}
    ast_lg, ast_sm = _load_asteroid_frames()
    ic_p = resolve_asset("icon.png") or resolve_asset("ships", "ship_first.png")
    icon = None
    if ic_p:
        try:
            icon = pygame.transform.smoothscale(pygame.image.load(ic_p).convert_alpha(), (64, 64))
        except Exception:
            icon = None
    cb(1.0, "READY")
    return {"fonts": fonts, "bgs": bgs, "lobby_bg": lobby_bg, "ships": ships, "pets": pets, "pilots": pilots,
            "ast_large": ast_lg, "ast_small": ast_sm, "icon": icon, "vfx": vfx, "projectiles": projectiles, "ui_icons": ui_icons}
