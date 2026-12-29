from collections import OrderedDict, deque
import itertools, os, pygame
try:
    from PIL import Image, ImageSequence
    HAS_PIL = True
    LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)
except Exception:
    Image = ImageSequence = None
    HAS_PIL, LANCZOS = False, None
from paths import resolve_asset, list_asset_files, get_user_data_dir
from config import WIDTH, HEIGHT, ARENA_W, ARENA_H, CYAN, ORANGE, SHIP_CONFIG, SKINS_CONFIG, PILOTS_CONFIG, PETS_CONFIG, BOSS_KEYS, ROT_STEP, BG_LABELS


class LRUDict(OrderedDict):
    def __init__(self, maxsize=64, *args, **kwargs):
        self.maxsize = max(1, int(maxsize))
        super().__init__(*args, **kwargs)
    def __setitem__(self, key, value):
        if key in self:
            self.move_to_end(key)
        super().__setitem__(key, value)
        while len(self) > self.maxsize:
            self.popitem(last=False)
    def get_hit(self, key):
        val = super().get(key)
        if val is not None:
            self.move_to_end(key)
        return val


_SKIN_PACK_CACHE = LRUDict(16)
_SCREEN_BG_CACHE = LRUDict(8)
_UI_ICON_CACHE = LRUDict(128)
_HERO_ROT_CACHE = LRUDict(160)
_HERO_BASE_CACHE = LRUDict(48)
_HERO_SURF_TAGS = LRUDict(96)
_FONT_CACHE = LRUDict(48)
_SYS_FONT_PATHS = {}
_UID_SEQ = itertools.count(1)


def register_hero_surface(surf, label=None):
    if surf is None:
        return "none"
    k = id(surf)
    rec = _HERO_SURF_TAGS.get_hit(k)
    if rec is not None and rec[0] is surf:
        return rec[1]
    tag = str(label) if label else f"hero_{next(_UID_SEQ)}"
    _HERO_SURF_TAGS[k] = (surf, tag)
    return tag


def _load_font(font_file, size, fallback_file="Orbitron-Bold.ttf", allow_sys=False):
    ck = (font_file, int(size), fallback_file, bool(allow_sys))
    hit = _FONT_CACHE.get_hit(ck)
    if hit is not None:
        return hit
    fnt = None
    p = resolve_asset("fonts", font_file) if font_file else None
    if p:
        try:
            fb_p = resolve_asset("fonts", fallback_file)
            if not allow_sys or not (fb_p and font_file != fallback_file and os.path.getsize(p) == os.path.getsize(fb_p)):
                fnt = pygame.font.Font(p, size)
        except Exception:
            fnt = None
    if fnt is None and allow_sys:
        for sys_name in ("jetbrainsmono", "dejavusansmono", "liberationmono", "roboto", "arial"):
            if sys_name not in _SYS_FONT_PATHS:
                try:
                    _SYS_FONT_PATHS[sys_name] = pygame.font.match_font(sys_name, bold=True)
                except Exception:
                    _SYS_FONT_PATHS[sys_name] = None
            sp = _SYS_FONT_PATHS[sys_name]
            if sp:
                try:
                    fnt = pygame.font.Font(sp, size)
                    break
                except Exception:
                    fnt = None
    if fnt is None:
        fb = resolve_asset("fonts", fallback_file) if fallback_file else None
        if fb:
            try:
                fnt = pygame.font.Font(fb, size)
            except Exception:
                fnt = None
    if fnt is None:
        fnt = pygame.font.Font(None, int(size * 1.25))
    _FONT_CACHE[ck] = fnt
    return fnt

def load_fonts():
    return {
        "title": _load_font("Orbitron-Bold.ttf", 44),
        "h1": _load_font("Orbitron-Bold.ttf", 33),
        "h2": _load_font("Exo2-ExtraBold.ttf", 24, "Orbitron-Bold.ttf"),
        "ui_bold": _load_font("Exo2-ExtraBold.ttf", 20, "Orbitron-Bold.ttf"),
        "btn": _load_font("Exo2-ExtraBold.ttf", 21, "Orbitron-Bold.ttf"),
        "hud": _load_font("JetBrainsMono-Bold.ttf", 19, "Orbitron-Bold.ttf", allow_sys=True),
        "small": _load_font("Rajdhani-Bold.ttf", 20, "JetBrainsMono-Bold.ttf", allow_sys=True),
        "tiny": _load_font("Rajdhani-Bold.ttf", 16, "JetBrainsMono-Bold.ttf", allow_sys=True),
        "dmg": _load_font("JetBrainsMono-Bold.ttf", 21, "Orbitron-Bold.ttf", allow_sys=True),
        "mono": _load_font("JetBrainsMono-Bold.ttf", 17, "Orbitron-Bold.ttf", allow_sys=True),
    }

def _cover_crop_pg(surf, tw, th):
    w, h = surf.get_size()
    if (w, h) == (tw, th): return surf
    sc = max(tw / float(max(1, w)), th / float(max(1, h)))
    scaled = pygame.transform.smoothscale(surf, (max(tw, int(round(w * sc))), max(th, int(round(h * sc)))))
    return scaled.subsurface(pygame.Rect(max(0, (scaled.get_width() - tw) // 2), max(0, (scaled.get_height() - th) // 2), tw, th)).copy()

def load_splash_surface(tw=WIDTH, th=HEIGHT):
    p = resolve_asset("splash.png")
    try: return _cover_crop_pg(pygame.image.load(p), tw, th).convert() if p else None
    except Exception: return None

def get_ui_icon(assets, key, size):
    ui_icons = (assets.get("ui_icons") or {}) if isinstance(assets, dict) else {}
    raw = ui_icons.get(key)
    if raw is None: return None
    sz = (size, size) if isinstance(size, int) else tuple(size)
    if raw.get_size() == sz: return raw
    ck = (key, sz)
    hit = _UI_ICON_CACHE.get_hit(ck)
    if hit is None:
        hit = pygame.transform.smoothscale(raw, sz)
        _UI_ICON_CACHE[ck] = hit
    return hit


def get_hero_rot(hi_img, angle_deg, scale=1.0, key=None):
    aq = int(round(float(angle_deg) / float(ROT_STEP)) * ROT_STEP) % 360
    sq = round(float(scale), 2)
    tag = str(key) if key is not None else register_hero_surface(hi_img)
    bk = (tag, sq)
    base = _HERO_BASE_CACHE.get_hit(bk)
    if base is None:
        w, h = hi_img.get_size()
        base = hi_img if sq == 1.0 else pygame.transform.smoothscale(hi_img, (max(8, int(w * sq)), max(8, int(h * sq))))
        _HERO_BASE_CACHE[bk] = base
    ck = (tag, aq, sq)
    hit = _HERO_ROT_CACHE.get_hit(ck)
    if hit is None:
        hit = pygame.transform.rotate(base, aq)
        _HERO_ROT_CACHE[ck] = hit
    return hit


def draw_screen_bg(canvas, assets, bg_idx=0, dim_alpha=95, use_lobby=False):
    bgs, cw, ch = (assets.get("bgs") or []), *canvas.get_size()
    bg_surf = assets.get("lobby_bg") if (use_lobby and int(bg_idx) == 0 and assets.get("lobby_bg") is not None) else None
    bg_key = "lobby" if bg_surf is not None else f"bg_{int(bg_idx) % max(1, len(bgs))}"
    if bg_surf is None:
        if not bgs: canvas.fill((6, 10, 22)); return
        _, bg_surf = bgs[int(bg_idx) % len(bgs)]
    da = max(0, min(255, int(dim_alpha)))
    ck = (bg_key, cw, ch, da)
    cached = _SCREEN_BG_CACHE.get_hit(ck)
    if cached is None:
        baked = _cover_crop_pg(bg_surf, cw, ch).convert()
        if da > 0:
            dim = pygame.Surface((cw, ch), pygame.SRCALPHA); dim.fill((4, 8, 20, da))
            for rx, rw, al in ((140, 190, 13), (470, 240, 16), (890, 210, 12)):
                pygame.draw.polygon(dim, (95, 205, 255, al), [(rx, 0), (rx + rw, 0), (rx + rw + 260, ch), (rx + 100, ch)])
            baked.blit(dim, (0, 0))
        cached = baked.convert(); _SCREEN_BG_CACHE[ck] = cached
    canvas.blit(cached, (0, 0))


class _LazyRotDict(LRUDict):
    def __init__(self, src_surf, scale=0.34):
        super().__init__(128)
        w, h = src_surf.get_size()
        self._base = src_surf if abs(scale - 1.0) < 0.02 else pygame.transform.smoothscale(src_surf, (max(8, int(w * scale)), max(8, int(h * scale))))
    def __getitem__(self, d):
        val = self.get_hit(d)
        if val is not None:
            return val
        v = pygame.transform.rotate(self._base, d - 90)
        self[d] = v
        return v


def ensure_ship_rot_cache(pack):
    hi_pg, fl_pg, p112, p40, rot_hi, rot_fl = pack
    if not isinstance(rot_hi, _LazyRotDict):
        return (hi_pg, fl_pg, p112, p40, _LazyRotDict(hi_pg, 0.34), _LazyRotDict(fl_pg, 0.34))
    return pack


def prewarm_ship_rot(pack):
    pack = ensure_ship_rot_cache(pack)
    rhi, rfl = pack[4], pack[5]
    for d in range(0, 360, ROT_STEP):
        if d not in rhi: _ = rhi[d]
        if d not in rfl: _ = rfl[d]
    return pack


def get_tinted_ship_pack(ship_assets, ship_key, skin_id="default"):
    base = ship_assets[ship_key]
    if not skin_id or skin_id == "default" or skin_id not in SKINS_CONFIG: return base
    tint = SKINS_CONFIG[skin_id].get("tint")
    if not tint: return base
    ck = (ship_key, skin_id)
    hit = _SKIN_PACK_CACHE.get_hit(ck)
    if hit is not None: return hit
    hi_pg, fl_pg = base[0], base[1]; tinted = hi_pg.copy(); tr, tg, tb = tint
    tinted.fill((min(255, int(tr * 0.65 + 90)), min(255, int(tg * 0.65 + 90)), min(255, int(tb * 0.65 + 90)), 255), special_flags=pygame.BLEND_RGBA_MULT)
    register_hero_surface(tinted, f"skin:{ship_key}:{skin_id}")
    pack = (tinted, fl_pg, pygame.transform.smoothscale(tinted, (112, 112)), pygame.transform.smoothscale(tinted, (40, 40)), _LazyRotDict(tinted, 0.34), _LazyRotDict(fl_pg, 0.34))
    _SKIN_PACK_CACHE[ck] = pack; return pack

def _load_rgba_scaled(folder, filename, size):
    p = resolve_asset(folder, filename)
    if not p: return None
    try:
        img = pygame.image.load(p).convert_alpha()
        if size is not None:
            tw, th = size if isinstance(size, tuple) else (size, size)
            if img.get_size() != (tw, th): img = pygame.transform.smoothscale(img, (tw, th))
        return img
    except Exception: return None

def _load_sprite_pack(folder, filename, direct_path=None):
    path = direct_path or resolve_asset(folder, filename)
    if not path: return None
    try:
        raw = pygame.image.load(path).convert_alpha(); bb = raw.get_bounding_rect(min_alpha=12)
        if bb.width > 4 and bb.height > 4: raw = raw.subsurface(bb).copy()
        rw, rh = raw.get_size(); sc = 196.0 / float(max(1, rw, rh))
        scaled = pygame.transform.smoothscale(raw, (max(1, int(round(rw * sc))), max(1, int(round(rh * sc)))))
        hi_pg = pygame.Surface((210, 210), pygame.SRCALPHA); hi_pg.blit(scaled, ((210 - scaled.get_width()) // 2, (210 - scaled.get_height()) // 2))
        fl_pg = pygame.mask.from_surface(hi_pg).to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0)).convert_alpha()
        return hi_pg, fl_pg, pygame.transform.smoothscale(hi_pg, (112, 112)), pygame.transform.smoothscale(hi_pg, (40, 40)), {}, {}
    except Exception: return None

def _auto_register_ship(fn, pack):
    if fn in SHIP_CONFIG or fn in BOSS_KEYS: return
    col = pygame.transform.average_color(pack[0])[:3]; bright = tuple(max(80, min(255, c + 60)) for c in col)
    nm = os.path.splitext(fn)[0].replace("-removebg-preview", "").replace("ship_", "").replace("_", " ").strip().title() or "Vanguard X"
    SHIP_CONFIG[fn] = {"name": nm, "max_hp": 124, "max_shield": 78, "speed": 0.75, "radius": 26, "weapon": "twin", "ability": "Phase Dash", "ult": "meteor_rain", "desc": f"Custom prototype {nm} interceptor.", "color": bright, "bullet_color": bright, "tier": "ELITE", "unlock_cost": 0, "unlock_currency": "free", "muzzles": [(28, -10, 0.95), (28, 10, 0.95)], "thrusters": [(-25, -8, 5, bright), (-25, 8, 5, ORANGE)]}

def _load_pilot_pack(filename, color):
    path = resolve_asset("pilots", filename) if filename else None; surf = None
    if path:
        try: surf = _cover_crop_pg(pygame.image.load(path).convert_alpha(), 144, 144)
        except Exception: surf = None
    if surf is None: surf = pygame.Surface((144, 144), pygame.SRCALPHA); pygame.draw.circle(surf, (18, 28, 54), (72, 72), 68)
    pygame.draw.rect(surf, (*color[:3], 180), (2, 2, 140, 140), 3, border_radius=14)
    return {"lg": surf, "md": pygame.transform.smoothscale(surf, (88, 88)), "sm": pygame.transform.smoothscale(surf, (52, 52))}

def _load_asteroid_frames():
    path = resolve_asset("gifs", "astroid.gif"); lg, sm = [], []
    if not path: return lg, sm
    try:
        cdir = os.path.join(get_user_data_dir(), "cache")
        os.makedirs(cdir, exist_ok=True)
        stamp = f"{os.path.getsize(path)}_{int(os.path.getmtime(path))}"
        meta_p = os.path.join(cdir, "ast_v1.tag")
        if os.path.isfile(meta_p) and open(meta_p, "r", encoding="utf-8").read().strip() == stamp:
            for i in range(12):
                fp = os.path.join(cdir, f"ast_lg_{i}.png")
                if not os.path.isfile(fp): break
                s_lg = pygame.image.load(fp).convert_alpha()
                lg.append(s_lg)
                sm.append(pygame.transform.smoothscale(s_lg, (42, 42)))
            if lg: return lg, sm
            lg.clear(); sm.clear()
    except Exception:
        pass
    if not HAS_PIL: return lg, sm
    try:
        cdir = os.path.join(get_user_data_dir(), "cache")
        os.makedirs(cdir, exist_ok=True)
        with Image.open(path) as gif:
            base = Image.new("RGBA", gif.size, (0, 0, 0, 0))
            for fr in ImageSequence.Iterator(gif):
                if len(lg) >= 12: break
                idx_f = len(lg)
                cur = base.copy(); cur.alpha_composite(fr.convert("RGBA")); cr = cur.resize((78, 78), LANCZOS); px = cr.load()
                if px[0, 0][3] > 200 and max(px[0, 0][:3]) < 34:
                    q, vis = deque([(0, 0), (77, 0), (0, 77), (77, 77)]), set()
                    while q:
                        ax, ay = q.popleft()
                        if (ax, ay) in vis: continue
                        vis.add((ax, ay)); r, g, b, a = px[ax, ay]
                        if a > 20 and max(r, g, b) < 34:
                            px[ax, ay] = (r, g, b, 0)
                            for nx, ny in ((ax+1, ay), (ax-1, ay), (ax, ay+1), (ax, ay-1)):
                                if 0 <= nx < 78 and 0 <= ny < 78 and (nx, ny) not in vis: q.append((nx, ny))
                try: cr.save(os.path.join(cdir, f"ast_lg_{idx_f}.png"), format="PNG", optimize=True)
                except Exception: pass
                lg.append(pygame.image.fromstring(cr.tobytes(), cr.size, "RGBA").convert_alpha())
                sm_i = cr.resize((42, 42), LANCZOS); sm.append(pygame.image.fromstring(sm_i.tobytes(), sm_i.size, "RGBA").convert_alpha()); base = cur
        if lg:
            try: open(os.path.join(cdir, "ast_v1.tag"), "w", encoding="utf-8").write(f"{os.path.getsize(path)}_{int(os.path.getmtime(path))}")
            except Exception: pass
    except Exception: pass
    return lg, sm

def load_all_assets(progress_cb=None):
    _SKIN_PACK_CACHE.clear(); _SCREEN_BG_CACHE.clear(); _UI_ICON_CACHE.clear(); _HERO_ROT_CACHE.clear(); _HERO_BASE_CACHE.clear()
    cb = progress_cb if callable(progress_cb) else (lambda *_: None); cb(0.05, "LOADING FONTS..."); fonts = load_fonts()
    bgs, lobby_bg = [], None; bg_files = list_asset_files("backgrounds", (".png", ".jpg", ".jpeg", ".webp"))
    for bi, (fn, fp) in enumerate(bg_files):
        cb(0.07 + 0.12 * (bi / float(max(1, len(bg_files)))), f"LOADING ARENA {bi + 1}/{len(bg_files)}...")
        try:
            s = _cover_crop_pg(pygame.image.load(fp), ARENA_W, ARENA_H).convert()
            shade = pygame.Surface((ARENA_W, ARENA_H), pygame.SRCALPHA); shade.fill((4, 8, 20, 34)); s.blit(shade, (0, 0))
            if fn.lower() == "lobby_bridge.png": lobby_bg = s
            else: bgs.append((BG_LABELS.get(fn.lower(), os.path.splitext(fn)[0].upper()), s))
        except Exception: pass
    if not bgs: surf = pygame.Surface((ARENA_W, ARENA_H)); surf.fill((6, 10, 24)); bgs = [("DEEP NEBULA", surf)]
    ships, disk_ships = {}, dict(list_asset_files("ships", (".png", ".jpg", ".jpeg", ".webp")))
    all_keys = list(dict.fromkeys(list(SHIP_CONFIG.keys()) + list(BOSS_KEYS) + list(disk_ships.keys())))
    for i, sf in enumerate(all_keys):
        cb(0.20 + 0.45 * (i / float(max(1, len(all_keys)))), f"CALIBRATING FLEET {i + 1}/{len(all_keys)}...")
        pack = _load_sprite_pack("ships", sf, disk_ships.get(sf))
        if pack: _auto_register_ship(sf, pack); register_hero_surface(pack[0], f"ship:{sf}"); ships[sf] = pack
        elif sf in SHIP_CONFIG or sf in BOSS_KEYS:
            col = SHIP_CONFIG.get(sf, {}).get("color", CYAN); fb = pygame.Surface((210, 210), pygame.SRCALPHA)
            pygame.draw.polygon(fb, col, [(105, 12), (24, 188), (105, 150), (186, 188)])
            fl = pygame.Surface((210, 210), pygame.SRCALPHA); pygame.draw.polygon(fl, (255, 255, 255), [(105, 12), (24, 188), (105, 150), (186, 188)])
            ships[sf] = (fb, fl, pygame.transform.smoothscale(fb, (112, 112)), pygame.transform.smoothscale(fb, (40, 40)), {}, {})
    cb(0.72, "LOADING VFX & PROJECTILES...")
    vfx = {k: _load_rgba_scaled("vfx", f"vfx_{k}.png", sz) for k, sz in (("vortex", 160), ("explosion", 140), ("shield", 86), ("emp", 180), ("beam", (256, 48)), ("wormhole", 96))}
    projectiles = {k: _load_rgba_scaled("projectiles", f"proj_{k}.png", sz) for k, sz in (("plasma", 26), ("missile", 28), ("katana", 28), ("flak", 26))}
    for pk in ("missile", "katana"):
        if projectiles.get(pk): projectiles[pk + "_rots"] = {d: pygame.transform.rotozoom(projectiles[pk], d - 90, 1.0) for d in range(0, 360, ROT_STEP)}
    cb(0.84, "LOADING UI & COMPANIONS...")
    ui_icons = {os.path.splitext(fn)[0].lower(): _load_rgba_scaled("ui", fn, (320, 220) if ("pedestal" in fn.lower() or "pad_squad" in fn.lower()) else None)
                for fn, _ in list_asset_files("ui", (".png",))}
    for rk_i, rk_nm in enumerate(("bronze", "silver", "gold", "platinum", "diamond", "ace", "conqueror"), 1):
        img = _load_rgba_scaled("ui", f"rank_{rk_i}_{rk_nm}.png", 64)
        if img: ui_icons[f"rank_{rk_nm}"] = img
    pets = {}
    for pid, pcfg in PETS_CONFIG.items():
        if pcfg.get("file"):
            pk = _load_sprite_pack("pets", pcfg["file"])
            if pk:
                hi = pygame.transform.smoothscale(pk[0], (56, 56)); prev = pk[2].copy()
                pets[pid] = {"hi": hi, "prev": prev, "hud": pk[3], "rots": {d: pygame.transform.rotozoom(hi, d - 90, 1.0) for d in range(0, 360, ROT_STEP)}}
    pilots = {pid: _load_pilot_pack(pcfg.get("file"), pcfg["color"]) for pid, pcfg in PILOTS_CONFIG.items()}
    ast_lg, ast_sm = _load_asteroid_frames()
    ic_p = resolve_asset("icon.png") or resolve_asset("ships", "ship_first.png")
    try: icon = pygame.transform.smoothscale(pygame.image.load(ic_p).convert_alpha(), (64, 64)) if ic_p else None
    except Exception: icon = None
    cb(1.0, "READY")
    return {"fonts": fonts, "bgs": bgs, "lobby_bg": lobby_bg, "ships": ships, "pets": pets, "pilots": pilots, "ast_large": ast_lg, "ast_small": ast_sm, "icon": icon, "vfx": vfx, "projectiles": projectiles, "ui_icons": ui_icons}
