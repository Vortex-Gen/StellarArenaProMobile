#!/usr/bin/env bash
set -euo pipefail

if [[ ! -f "main.py" || ! -f "config.py" ]]; then
  echo "[ERROR] Run from repository root."
  exit 1
fi

if compgen -G ".backups/deep_upgrade_p3a_*" >/dev/null 2>&1; then
  echo "[WARN] Prior P3A backup found in .backups/. Preserving earlier snapshot."
fi

TS="$(date +%Y%m%d_%H%M%S)"
BKP_DIR=".backups/deep_upgrade_p3a_${TS}"
mkdir -p "$BKP_DIR"

TARGETS=(
  "config.py"
  "assets_loader.py"
  "fx.py"
  "entities.py"
  "entities_world.py"
  "match_combat.py"
)

for f in "${TARGETS[@]}"; do
  cp -p "$f" "${BKP_DIR}/$(basename "$f")"
done

rollback() {
  for f in "${TARGETS[@]}"; do
    [[ -f "${BKP_DIR}/$(basename "$f")" ]] && cp -p "${BKP_DIR}/$(basename "$f")" "$f"
  done
  echo "[ROLLBACK] Restored from ${BKP_DIR} (or run: git checkout -- .)"
}
trap 'rollback' ERR

python3 - << 'PYEOF'
from pathlib import Path

def replace_exact(path_str, old, new, marker):
    p = Path(path_str)
    src = p.read_text(encoding="utf-8")
    if marker in src:
        print(f"[SKIP] {path_str}: {marker[:36]}")
        return
    cnt = src.count(old)
    assert cnt == 1, f"{path_str}: expected 1 anchor for {marker[:36]}, got {cnt}"
    p.write_text(src.replace(old, new, 1), encoding="utf-8")
    print(f"[PATCH] {path_str}: {marker[:36]}")

replace_exact(
    "config.py",
    r'''import pygame

WIDTH, HEIGHT = 1280, 720
ARENA_W, ARENA_H = 1280, 720
SAFE_MARGIN_X, SAFE_MARGIN_Y = 44, 24
FPS, ROT_STEP = 60, 4''',
    r'''import os
import pygame

WIDTH, HEIGHT = 1280, 720
ARENA_W, ARENA_H = 1280, 720
SAFE_MARGIN_X, SAFE_MARGIN_Y = 44, 24
FPS = 60
ROT_STEP = 6 if ("ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ) else 4''',
    'FPS = 60\nROT_STEP = 6 if',
)

OLD_AL_HDR = r'''from collections import deque
import os, pygame
try:
    from PIL import Image, ImageSequence
    HAS_PIL = True
    LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)
except Exception:
    Image = ImageSequence = None
    HAS_PIL, LANCZOS = False, None
from paths import resolve_asset, list_asset_files
from config import WIDTH, HEIGHT, ARENA_W, ARENA_H, CYAN, ORANGE, SHIP_CONFIG, SKINS_CONFIG, PILOTS_CONFIG, PETS_CONFIG, BOSS_KEYS, ROT_STEP, BG_LABELS

_SKIN_PACK_CACHE, _SCREEN_BG_CACHE, _UI_ICON_CACHE, _HERO_ROT_CACHE = {}, {}, {}, {}

def _load_font(font_file, size, fallback_file="Orbitron-Bold.ttf", allow_sys=False):
    p = resolve_asset("fonts", font_file) if font_file else None
    if p:
        try:
            fb_p = resolve_asset("fonts", fallback_file)
            if not allow_sys or not (fb_p and font_file != fallback_file and os.path.getsize(p) == os.path.getsize(fb_p)):
                return pygame.font.Font(p, size)
        except Exception: pass
    if allow_sys:
        for sys_name in ("jetbrainsmono", "dejavusansmono", "liberationmono", "roboto", "arial"):
            sp = pygame.font.match_font(sys_name, bold=True)
            if sp:
                try: return pygame.font.Font(sp, size)
                except Exception: pass
    fb = resolve_asset("fonts", fallback_file) if fallback_file else None
    if fb:
        try: return pygame.font.Font(fb, size)
        except Exception: pass
    return pygame.font.Font(None, int(size * 1.25))'''

NEW_AL_HDR = r'''from collections import OrderedDict, deque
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
    return fnt'''

replace_exact("assets_loader.py", OLD_AL_HDR, NEW_AL_HDR, "class LRUDict(OrderedDict):")

OLD_AL_MID = r'''def get_ui_icon(assets, key, size):
    ui_icons = (assets.get("ui_icons") or {}) if isinstance(assets, dict) else {}
    raw = ui_icons.get(key)
    if raw is None: return None
    sz = (size, size) if isinstance(size, int) else tuple(size)
    if raw.get_size() == sz: return raw
    ck = (key, sz)
    hit = _UI_ICON_CACHE.get(ck)
    if hit is None:
        if len(_UI_ICON_CACHE) > 140: _UI_ICON_CACHE.clear()
        hit = pygame.transform.smoothscale(raw, sz)
        _UI_ICON_CACHE[ck] = hit
    return hit

_HERO_BASE_CACHE = {}
def get_hero_rot(hi_img, angle_deg, scale=1.0):
    aq = int(round(float(angle_deg) / 4.0) * 4) % 360
    sq = round(float(scale), 2)
    bk = (id(hi_img), sq)
    base = _HERO_BASE_CACHE.get(bk)
    if base is None:
        if len(_HERO_BASE_CACHE) > 48: _HERO_BASE_CACHE.clear()
        w, h = hi_img.get_size()
        base = hi_img if sq == 1.0 else pygame.transform.smoothscale(hi_img, (max(8, int(w * sq)), max(8, int(h * sq))))
        _HERO_BASE_CACHE[bk] = base
    ck = (id(hi_img), aq, sq)
    hit = _HERO_ROT_CACHE.get(ck)
    if hit is None:
        if len(_HERO_ROT_CACHE) > 180:
            for dk in list(_HERO_ROT_CACHE.keys())[:36]: _HERO_ROT_CACHE.pop(dk, None)
        hit = pygame.transform.rotate(base, aq)
        _HERO_ROT_CACHE[ck] = hit
    return hit

def draw_screen_bg(canvas, assets, bg_idx=0, dim_alpha=95, use_lobby=False):
    bgs, cw, ch = (assets.get("bgs") or []), *canvas.get_size()
    bg_surf = assets.get("lobby_bg") if (use_lobby and int(bg_idx) == 0 and assets.get("lobby_bg") is not None) else None
    if bg_surf is None:
        if not bgs: canvas.fill((6, 10, 22)); return
        _, bg_surf = bgs[int(bg_idx) % len(bgs)]
    da = max(0, min(255, int(dim_alpha)))
    ck = (id(bg_surf), cw, ch, da)
    cached = _SCREEN_BG_CACHE.get(ck)
    if cached is None:
        if len(_SCREEN_BG_CACHE) > 10: _SCREEN_BG_CACHE.clear()
        baked = _cover_crop_pg(bg_surf, cw, ch).convert()
        if da > 0:
            dim = pygame.Surface((cw, ch), pygame.SRCALPHA); dim.fill((4, 8, 20, da))
            for rx, rw, al in ((140, 190, 13), (470, 240, 16), (890, 210, 12)):
                pygame.draw.polygon(dim, (95, 205, 255, al), [(rx, 0), (rx + rw, 0), (rx + rw + 260, ch), (rx + 100, ch)])
            baked.blit(dim, (0, 0))
        cached = baked.convert(); _SCREEN_BG_CACHE[ck] = cached
    canvas.blit(cached, (0, 0))

class _LazyRotDict(dict):
    def __init__(self, src_surf, scale=0.34):
        super().__init__()
        w, h = src_surf.get_size()
        self._base = src_surf if abs(scale - 1.0) < 0.02 else pygame.transform.smoothscale(src_surf, (max(8, int(w * scale)), max(8, int(h * scale))))
    def __missing__(self, d):
        if len(self) > 200: self.clear()
        v = pygame.transform.rotate(self._base, d - 90); self[d] = v; return v

def ensure_ship_rot_cache(pack):
    hi_pg, fl_pg, p112, p40, rot_hi, rot_fl = pack
    if not isinstance(rot_hi, _LazyRotDict):
        return (hi_pg, fl_pg, p112, p40, _LazyRotDict(hi_pg, 0.34), _LazyRotDict(fl_pg, 0.34))
    return pack

def prewarm_ship_rot(pack):
    pack = ensure_ship_rot_cache(pack)
    rhi = pack[4]
    for d in range(0, 360, ROT_STEP):
        if d not in rhi: _ = rhi[d]
    return pack

def get_tinted_ship_pack(ship_assets, ship_key, skin_id="default"):
    base = ship_assets[ship_key]
    if not skin_id or skin_id == "default" or skin_id not in SKINS_CONFIG: return base
    tint = SKINS_CONFIG[skin_id].get("tint")
    if not tint: return base
    ck = (ship_key, skin_id)
    if ck in _SKIN_PACK_CACHE: return _SKIN_PACK_CACHE[ck]
    if len(_SKIN_PACK_CACHE) > 12: _SKIN_PACK_CACHE.clear()
    hi_pg, fl_pg = base[0], base[1]; tinted = hi_pg.copy(); tr, tg, tb = tint
    tinted.fill((min(255, int(tr * 0.65 + 90)), min(255, int(tg * 0.65 + 90)), min(255, int(tb * 0.65 + 90)), 255), special_flags=pygame.BLEND_RGBA_MULT)
    pack = (tinted, fl_pg, pygame.transform.smoothscale(tinted, (112, 112)), pygame.transform.smoothscale(tinted, (40, 40)), {}, {})
    _SKIN_PACK_CACHE[ck] = pack; return pack'''

NEW_AL_MID = r'''def get_ui_icon(assets, key, size):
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
    _SKIN_PACK_CACHE[ck] = pack; return pack'''

replace_exact("assets_loader.py", OLD_AL_MID, NEW_AL_MID, "def register_hero_surface" + " in get_hero" if False else "tag = str(key) if key is not None")

OLD_AST_LOAD = r'''def _load_asteroid_frames():
    path = resolve_asset("gifs", "astroid.gif"); lg, sm = [], []
    if not path or not HAS_PIL: return lg, sm
    try:
        with Image.open(path) as gif:
            base = Image.new("RGBA", gif.size, (0, 0, 0, 0))
            for fr in ImageSequence.Iterator(gif):
                if len(lg) >= 12: break
                cur = base.copy(); cur.alpha_composite(fr.convert("RGBA")); cr = cur.resize((78, 78), LANCZOS); px = cr.load()
                if px[0, 0][3] > 200 and max(px[0, 0][:3]) < 34:
                    q, vis = deque([(0, 0), (77, 0), (0, 77), (77, 77)]), set()
                    while q:
                        ax, ay = q.popleft()
                        if (ax, ay) in vis: continue
                        vis.add((ax, ay)); r, g, b, a = px[ax, ay]
                        if a > 20 and max(r, g, b) < 34:
                            px[ax, ay] = (r, g, b, 0)
                            for nx, ny in ((ax+1, ay), (ax-1, ay), (ax, ay+1), (ax-1 if False else ax, ay-1)):
                                if 0 <= nx < 78 and 0 <= ny < 78 and (nx, ny) not in vis: q.append((nx, ny))
                lg.append(pygame.image.fromstring(cr.tobytes(), cr.size, "RGBA").convert_alpha())
                sm_i = cr.resize((42, 42), LANCZOS); sm.append(pygame.image.fromstring(sm_i.tobytes(), sm_i.size, "RGBA").convert_alpha()); base = cur
    except Exception: pass
    return lg, sm'''

OLD_AST_REAL = r'''def _load_asteroid_frames():
    path = resolve_asset("gifs", "astroid.gif"); lg, sm = [], []
    if not path or not HAS_PIL: return lg, sm
    try:
        with Image.open(path) as gif:
            base = Image.new("RGBA", gif.size, (0, 0, 0, 0))
            for fr in ImageSequence.Iterator(gif):
                if len(lg) >= 12: break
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
                lg.append(pygame.image.fromstring(cr.tobytes(), cr.size, "RGBA").convert_alpha())
                sm_i = cr.resize((42, 42), LANCZOS); sm.append(pygame.image.fromstring(sm_i.tobytes(), sm_i.size, "RGBA").convert_alpha()); base = cur
    except Exception: pass
    return lg, sm'''

NEW_AST_REAL = r'''def _load_asteroid_frames():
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
    return lg, sm'''

replace_exact("assets_loader.py", OLD_AST_REAL, NEW_AST_REAL, "ast_v1.tag")

replace_exact(
    "assets_loader.py",
    r'''_SKIN_PACK_CACHE.clear(); _SCREEN_BG_CACHE.clear(); _UI_ICON_CACHE.clear(); _HERO_ROT_CACHE.clear()''',
    r'''_SKIN_PACK_CACHE.clear(); _SCREEN_BG_CACHE.clear(); _UI_ICON_CACHE.clear(); _HERO_ROT_CACHE.clear(); _HERO_BASE_CACHE.clear()''',
    "_HERO_BASE_CACHE.clear()",
)

replace_exact(
    "assets_loader.py",
    r'''        if pack: _auto_register_ship(sf, pack); ships[sf] = pack''',
    r'''        if pack: _auto_register_ship(sf, pack); register_hero_surface(pack[0], f"ship:{sf}"); ships[sf] = pack''',
    'register_hero_surface(pack[0], f"ship:{sf}")',
)

replace_exact(
    "assets_loader.py",
    r'''                hi = pygame.transform.smoothscale(pk[0], (56, 56)); prev = pk[2].copy(); pygame.draw.circle(prev, (*pcfg["color"][:3], 170), (56, 56), 52, 2)''',
    r'''                hi = pygame.transform.smoothscale(pk[0], (56, 56)); prev = pk[2].copy()''',
    "prev = pk[2].copy()\n",
)

OLD_FX = r'''from paths import is_android

_TXT_CACHE, _GLOW_CACHE = {}, {}
_ADD_FLAG = 0 if is_android() else pygame.BLEND_RGB_ADD'''

NEW_FX = r'''from assets_loader import LRUDict
from paths import is_android

_TXT_CACHE, _GLOW_CACHE = LRUDict(160), LRUDict(96)
_ADD_FLAG = 0 if is_android() else pygame.BLEND_RGB_ADD


def _compact(lst, keep):
    w = 0
    for item in lst:
        if keep(item):
            lst[w] = item
            w += 1
    if w < len(lst):
        del lst[w:]'''

replace_exact("fx.py", OLD_FX, NEW_FX, "def _compact(lst, keep):")

OLD_GLOW_STAR = r'''def _get_glow(color, rad):
    rq = max(4, int(round(rad / 2.0) * 2)); key = (tuple(color[:3]), rq); s = _GLOW_CACHE.get(key)
    if s is None:
        if len(_GLOW_CACHE) > 96:
            for _k in list(_GLOW_CACHE.keys())[:24]: _GLOW_CACHE.pop(_k, None)
        sz = rq * 2 + 2; s = pygame.Surface((sz, sz), pygame.SRCALPHA); c = (sz // 2, sz // 2)
        pygame.draw.circle(s, (*color[:3], 48), c, rq); pygame.draw.circle(s, (*color[:3], 110), c, max(2, int(rq * 0.6)))
        pygame.draw.circle(s, (min(255, color[0] + 95), min(255, color[1] + 95), min(255, color[2] + 95), 220), c, max(1, int(rq * 0.28)))
        _GLOW_CACHE[key] = s
    return s

class ParallaxStarfield:
    def __init__(self, w=WIDTH, h=HEIGHT):
        self.w, self.h = float(w), float(h)
        self.dot_sm = pygame.Surface((2, 2)); self.dot_sm.fill((175, 195, 235))
        self.dot_md = pygame.Surface((4, 4), pygame.SRCALPHA)
        pygame.draw.circle(self.dot_md, (215, 235, 255, 220), (2, 2), 2)
        pygame.draw.circle(self.dot_md, (255, 255, 255, 255), (2, 2), 1)
        self.mist = _get_glow((45, 145, 255), 34)
        self.layers = [
            (0.08, self.mist, [[random.uniform(0, w), random.uniform(0, h)] for _ in range(5)]),
            (0.14, self.dot_sm, [[random.uniform(0, w), random.uniform(0, h)] for _ in range(30)]),
            (0.32, self.dot_md, [[random.uniform(0, w), random.uniform(0, h)] for _ in range(16)]),
        ]

    def update_and_draw(self, surface, vx_ref, vy_ref):
        w, h = self.w, self.h
        spd_ref = math.hypot(vx_ref, vy_ref)
        for idx, (spd, spr, stars) in enumerate(self.layers):
            dx, dy = -vx_ref * spd - spd * 0.55, -vy_ref * spd
            for s in stars:
                s[0] = (s[0] + dx) % w; s[1] = (s[1] + dy) % h
                if idx == 0 and _ADD_FLAG == 0: continue
                if idx == 2 and spd_ref > 0.72:
                    pygame.draw.line(surface, (165, 230, 255), (int(s[0]), int(s[1])), (int(s[0] - dx * 2.4), int(s[1] - dy * 2.4)), 1)
                else:
                    surface.blit(spr, (int(s[0]), int(s[1])), special_flags=_ADD_FLAG if idx == 0 else 0)'''

NEW_GLOW_STAR = r'''def _get_glow(color, rad, max_alpha=210):
    rq = max(4, int(round(rad / 2.0) * 2))
    ma = max(16, min(255, int(round(max_alpha / 16.0) * 16)))
    key = (tuple(color[:3]), rq, ma)
    s = _GLOW_CACHE.get_hit(key)
    if s is None:
        sz = rq * 2 + 4
        s = pygame.Surface((sz, sz), pygame.SRCALPHA)
        c = (sz // 2, sz // 2)
        steps = 10
        r0, g0, b0 = color[0], color[1], color[2]
        for i in range(steps, 0, -1):
            t = i / float(steps)
            fall = (1.0 - (t * 0.92)) ** 2.1
            a = max(4, min(255, int(ma * fall)))
            core = max(0.0, 1.0 - t * 2.4)
            col = (min(255, int(r0 + (255 - r0) * core)), min(255, int(g0 + (255 - g0) * core)), min(255, int(b0 + (255 - b0) * core)), a)
            pygame.draw.circle(s, col, c, max(1, int(round(rq * t))))
        _GLOW_CACHE[key] = s
    return s

class ParallaxStarfield:
    def __init__(self, w=WIDTH, h=HEIGHT):
        self.w, self.h = float(w), float(h)
        self.dot_sm = pygame.Surface((2, 2)); self.dot_sm.fill((175, 195, 235))
        self.dot_md = pygame.Surface((4, 4), pygame.SRCALPHA)
        pygame.draw.circle(self.dot_md, (215, 235, 255, 220), (2, 2), 2)
        pygame.draw.circle(self.dot_md, (255, 255, 255, 255), (2, 2), 1)
        self.mist = _get_glow((45, 145, 255), 36, max_alpha=64)
        self.layers = [
            (0.08, self.mist, [[random.uniform(0, w), random.uniform(0, h)] for _ in range(5)]),
            (0.14, self.dot_sm, [[random.uniform(0, w), random.uniform(0, h)] for _ in range(30)]),
            (0.32, self.dot_md, [[random.uniform(0, w), random.uniform(0, h)] for _ in range(16)]),
        ]

    def update_and_draw(self, surface, vx_ref, vy_ref):
        w, h = self.w, self.h
        spd_ref = math.hypot(vx_ref, vy_ref)
        for idx, (spd, spr, stars) in enumerate(self.layers):
            dx, dy = -vx_ref * spd - spd * 0.55, -vy_ref * spd
            for s in stars:
                s[0] = (s[0] + dx) % w; s[1] = (s[1] + dy) % h
                if idx == 2 and spd_ref > 0.72:
                    pygame.draw.line(surface, (165, 230, 255), (int(s[0]), int(s[1])), (int(s[0] - dx * 2.4), int(s[1] - dy * 2.4)), 1)
                else:
                    surface.blit(spr, (int(s[0]), int(s[1])), special_flags=_ADD_FLAG if idx == 0 else 0)'''

replace_exact("fx.py", OLD_GLOW_STAR, NEW_GLOW_STAR, "def _get_glow(color, rad, max_alpha=210):")

OLD_FXM_INIT = r'''    def __init__(self, fonts, vfx_assets=None, ui_icons=None):
        self.fonts, self.vfx, self.ui_icons = fonts, vfx_assets or {}, ui_icons or {}
        self._vfx_cache, self.sprite_fx = {}, []'''

NEW_FXM_INIT = r'''    def __init__(self, fonts, vfx_assets=None, ui_icons=None):
        self.fonts, self.vfx, self.ui_icons = fonts, vfx_assets or {}, ui_icons or {}
        self._vfx_cache, self._orb_cache, self.sprite_fx = LRUDict(96), {}, []'''

replace_exact("fx.py", OLD_FXM_INIT, NEW_FXM_INIT, "self._orb_cache")

replace_exact(
    "fx.py",
    r'''    def _get_txt_surf(self, text, color):
        k = (str(text), tuple(color[:3])); s = _TXT_CACHE.get(k)
        if s is None:
            if len(_TXT_CACHE) > 160:
                for _k in list(_TXT_CACHE.keys())[:40]: _TXT_CACHE.pop(_k, None)
            s = self.fonts["dmg"].render(str(text), True, color); _TXT_CACHE[k] = s
        return s''',
    r'''    def _get_txt_surf(self, text, color):
        k = (str(text), tuple(color[:3])); s = _TXT_CACHE.get_hit(k)
        if s is None:
            s = self.fonts["dmg"].render(str(text), True, color); _TXT_CACHE[k] = s
        return s''',
    "_TXT_CACHE.get_hit(k)",
)

OLD_FX_UPD_ORBS = r'''    def update_orbs(self, ships, arena_mode, sfx, allow_meta=True):
        collected, alive = [], []
        for o in self.orbs:
            o[0] = (o[0] + o[2]) % ARENA_W if arena_mode == "warp" else max(18.0, min(ARENA_W - 18.0, o[0] + o[2]))
            o[1] = (o[1] + o[3]) % ARENA_H if arena_mode == "warp" else max(80.0, min(ARENA_H - 18.0, o[1] + o[3]))
            o[2] *= 0.94; o[3] *= 0.94; o[5] -= 1
            if o[5] <= 0: continue
            picked = False
            for shp in ships:
                if shp.health <= 0: continue
                mag_r = 240.0 if ("magnet_pro" in getattr(shp, "chips", ()) or getattr(shp, "magnet_timer", 0) > 0) else 115.0
                dx, dy = wrapped_delta(o[0], o[1], shp.x, shp.y, arena_mode); d = math.hypot(dx, dy)
                if d < 28.0: collected.append((shp, o[4])); sfx.play("coin", min_gap=0.05); picked = True; break
                elif 0.1 < d < mag_r: pull = 6.2 * (1.0 - d / mag_r) + 2.2; o[2] += (dx / d) * pull * 0.45; o[3] += (dy / d) * pull * 0.45
            if not picked: alive.append(o)
        self.orbs = alive; return collected'''

NEW_FX_UPD_ORBS = r'''    def update_orbs(self, ships, arena_mode, sfx, allow_meta=True):
        collected, w = [], 0
        for o in self.orbs:
            o[0] = (o[0] + o[2]) % ARENA_W if arena_mode == "warp" else max(18.0, min(ARENA_W - 18.0, o[0] + o[2]))
            o[1] = (o[1] + o[3]) % ARENA_H if arena_mode == "warp" else max(80.0, min(ARENA_H - 18.0, o[1] + o[3]))
            o[2] *= 0.94; o[3] *= 0.94; o[5] -= 1
            if o[5] <= 0: continue
            picked = False
            for shp in ships:
                if shp.health <= 0: continue
                mag_r = 240.0 if ("magnet_pro" in getattr(shp, "chips", ()) or getattr(shp, "magnet_timer", 0) > 0) else 115.0
                dx, dy = wrapped_delta(o[0], o[1], shp.x, shp.y, arena_mode); d = math.hypot(dx, dy)
                if d < 28.0: collected.append((shp, o[4])); sfx.play("coin", min_gap=0.05); picked = True; break
                elif 0.1 < d < mag_r: pull = 6.2 * (1.0 - d / mag_r) + 2.2; o[2] += (dx / d) * pull * 0.45; o[3] += (dy / d) * pull * 0.45
            if not picked:
                self.orbs[w] = o
                w += 1
        if w < len(self.orbs):
            del self.orbs[w:]
        return collected'''

replace_exact("fx.py", OLD_FX_UPD_ORBS, NEW_FX_UPD_ORBS, "del self.orbs[w:]")

OLD_FX_UPD = r'''    def update(self):
        self._pulse_t += 0.14
        if self.shake > 0: self.shake = max(0.0, self.shake - 0.85)
        if self.slowmo_timer > 0: self.slowmo_timer -= 1
        if self.edge_t > 0: self.edge_t -= 1
        for attr in ("muzzle_flashes", "afterimages", "lightnings", "beams", "hitmarkers"):
            setattr(self, attr, [it for it in getattr(self, attr) if (it.__setitem__(-1, it[-1] - 1) is None and it[-1] > 0)])
        self.shockwaves = [sw for sw in self.shockwaves if (sw.__setitem__(2, sw[2] + 7.5) is None and sw[2] < sw[3])]
        for s in self.sprite_fx: s[4] -= 1; s[7] = (s[7] + s[6]) % 360.0
        self.sprite_fx = [s for s in self.sprite_fx if s[4] > 0]
        for p in self.particles: p[0] += p[2]; p[1] += p[3]; p[2] *= 0.94; p[3] *= 0.94; p[4] -= 1
        self.particles = [p for p in self.particles if p[4] > 0]
        for t in self.texts: t[1] += t[2]; t[4] -= 1
        self.texts = [t for t in self.texts if t[4] > 0]
        if self.toasts:
            self.toasts[0]["life"] -= 1
            if self.toasts[0]["life"] <= 0: self.toasts.pop(0)
    def _get_sfx_surf(self, kind, sz, ang_q):
        base = self.vfx.get(kind)
        if base is None: return None
        sq, aq = max(24, int(round(sz / 16.0) * 16)), int(round(ang_q / 15.0) * 15) % 360
        k = (kind, sq, aq); s = self._vfx_cache.get(k)
        if s is None:
            if len(self._vfx_cache) > 96: self._vfx_cache.clear()
            s = (pygame.transform.scale if is_android() else pygame.transform.smoothscale)(base, (sq, sq))
            if aq != 0: s = pygame.transform.rotate(s, aq)
            self._vfx_cache[k] = s
        return s
    def draw(self, surface, cam_x=0, cam_y=0):
        sh_im, co_im = self._vfx_cache.get("_orb_sh"), self._vfx_cache.get("_orb_co")
        if sh_im is None and self.ui_icons.get("icon_shard"): sh_im = self._vfx_cache["_orb_sh"] = pygame.transform.smoothscale(self.ui_icons["icon_shard"], (22, 22))
        if co_im is None and self.ui_icons.get("icon_core"): co_im = self._vfx_cache["_orb_co"] = pygame.transform.smoothscale(self.ui_icons["icon_core"], (22, 22))'''

NEW_FX_UPD = r'''    def update(self):
        self._pulse_t += 0.14
        if self.shake > 0: self.shake = max(0.0, self.shake - 0.85)
        if self.slowmo_timer > 0: self.slowmo_timer -= 1
        if self.edge_t > 0: self.edge_t -= 1
        for attr in ("muzzle_flashes", "afterimages", "lightnings", "beams", "hitmarkers"):
            _compact(getattr(self, attr), lambda it: (it.__setitem__(-1, it[-1] - 1) is None and it[-1] > 0))
        _compact(self.shockwaves, lambda sw: (sw.__setitem__(2, sw[2] + 7.5) is None and sw[2] < sw[3]))
        for s in self.sprite_fx: s[4] -= 1; s[7] = (s[7] + s[6]) % 360.0
        _compact(self.sprite_fx, lambda s: s[4] > 0)
        for p in self.particles: p[0] += p[2]; p[1] += p[3]; p[2] *= 0.94; p[3] *= 0.94; p[4] -= 1
        _compact(self.particles, lambda p: p[4] > 0)
        for t in self.texts: t[1] += t[2]; t[4] -= 1
        _compact(self.texts, lambda t: t[4] > 0)
        if self.toasts:
            self.toasts[0]["life"] -= 1
            if self.toasts[0]["life"] <= 0: self.toasts.pop(0)
    def _get_sfx_surf(self, kind, sz, ang_q):
        base = self.vfx.get(kind)
        if base is None: return None
        sq, aq = max(24, int(round(sz / 16.0) * 16)), int(round(ang_q / 15.0) * 15) % 360
        k = (kind, sq, aq); s = self._vfx_cache.get_hit(k)
        if s is None:
            s = (pygame.transform.scale if is_android() else pygame.transform.smoothscale)(base, (sq, sq))
            if aq != 0: s = pygame.transform.rotate(s, aq)
            self._vfx_cache[k] = s
        return s
    def draw(self, surface, cam_x=0, cam_y=0):
        sh_im, co_im = self._orb_cache.get("sh"), self._orb_cache.get("co")
        if sh_im is None and self.ui_icons.get("icon_shard"): sh_im = self._orb_cache["sh"] = pygame.transform.smoothscale(self.ui_icons["icon_shard"], (22, 22))
        if co_im is None and self.ui_icons.get("icon_core"): co_im = self._orb_cache["co"] = pygame.transform.smoothscale(self.ui_icons["icon_core"], (22, 22))'''

replace_exact("fx.py", OLD_FX_UPD, NEW_FX_UPD, "_compact(self.particles")

replace_exact(
    "fx.py",
    r'''                bk = ("bm", lq, bw, aq); bs = self._vfx_cache.get(bk)
                if bs is None:
                    if len(self._vfx_cache) > 96: self._vfx_cache.clear()
                    bs = self._vfx_cache[bk] = pygame.transform.rotate((pygame.transform.scale if is_android() else pygame.transform.smoothscale)(beam_im, (lq, bw)), aq)''',
    r'''                bk = ("bm", lq, bw, aq); bs = self._vfx_cache.get_hit(bk)
                if bs is None:
                    bs = self._vfx_cache[bk] = pygame.transform.rotate((pygame.transform.scale if is_android() else pygame.transform.smoothscale)(beam_im, (lq, bw)), aq)''',
    'self._vfx_cache.get_hit(bk)',
)

replace_exact(
    "entities.py",
    r'''from assets_loader import get_tinted_ship_pack, ensure_ship_rot_cache
from fx import wrapped_delta, wrapped_dist, get_wrapped_positions''',
    r'''from assets_loader import get_tinted_ship_pack, ensure_ship_rot_cache, LRUDict, _LazyRotDict
from fx import wrapped_delta, wrapped_dist, get_wrapped_positions, _get_glow''',
    "LRUDict, _LazyRotDict",
)

replace_exact(
    "entities.py",
    r'''_BOSS_ROT_CACHE = {}''',
    r'''_BOSS_ROT_CACHE = LRUDict(8)''',
    "_BOSS_ROT_CACHE = LRUDict(8)",
)

replace_exact(
    "entities.py",
    r'''    from assets_loader import _LazyRotDict
    r_hi, r_fl = _LazyRotDict(hi_img, 0.66), _LazyRotDict(fl_img, 0.66)''',
    r'''    r_hi, r_fl = _LazyRotDict(hi_img, 0.66), _LazyRotDict(fl_img, 0.66)
    for d in range(0, 360, ROT_STEP):
        if d not in r_hi: _ = r_hi[d]
        if d not in r_fl: _ = r_fl[d]''',
    "if d not in r_fl:",
)

replace_exact(
    "entities.py",
    r'''        sh_im = self.vfx_assets.get("shield")
        self._sh_surf = pygame.transform.smoothscale(sh_im, (self.radius * 2 + 20, self.radius * 2 + 20)) if sh_im else None''',
    r'''        self._sh_flare = None
        self.shield_flash = 0''',
    "self._sh_flare = None",
)

replace_exact(
    "entities.py",
    r'''        had_sh = self.shield > 0
        if self.shield > 0:''',
    r'''        had_sh = self.shield > 0
        if had_sh:
            self.shield_flash = 20
        if self.shield > 0:''',
    "self.shield_flash = 20",
)

replace_exact(
    "entities.py",
    r'''        for attr in ("cooldown", "ability_cd", "missile_cd", "overdrive_timer", "invuln_timer",
                     "hit_flash", "jam_timer", "reflect_timer", "chrono_timer", "magnet_timer", "dash_cd", "fever_timer"):''',
    r'''        for attr in ("cooldown", "ability_cd", "missile_cd", "overdrive_timer", "invuln_timer",
                     "hit_flash", "shield_flash", "jam_timer", "reflect_timer", "chrono_timer", "magnet_timer", "dash_cd", "fever_timer"):''',
    '"hit_flash", "shield_flash"',
)

OLD_SHIP_DRAW = r'''    def draw(self, surface, arena_mode, cam_x=0, cam_y=0):
        if self.downed_timer > 0:
            sx, sy = int(self.x - cam_x), int(self.y - cam_y)
            pygame.draw.circle(surface, (25, 18, 36), (sx, sy), 24)
            pygame.draw.circle(surface, RED if (self.downed_timer // 8) % 2 == 0 else GOLD, (sx, sy), 24, 3)
            if self.revive_prog > 0:
                pygame.draw.arc(surface, GREEN, (sx - 30, sy - 30, 60, 60), math.pi / 2, math.pi / 2 + (self.revive_prog / 150.0) * math.pi * 2, 4)
            return
        if len(self.trail) >= 2:
            pts = [(int(tx - cam_x), int(ty - cam_y)) for tx, ty in self.trail]
            c_cfg = TRAILS_CONFIG.get(self.trail_id, {}).get("color")
            for i in range(1, len(pts)):
                tc = GOLD if (self.overdrive_timer > 0 or self.evo_lv >= 3) else ((CYAN, GREEN, YELLOW, ORANGE, MAGENTA, PURPLE)[i % 6] if c_cfg == "rainbow" else (c_cfg or self.team_color))
                pygame.draw.line(surface, tc, pts[i - 1], pts[i], max(1, int(4 * (i / len(pts)))))
        cache = self.rot_fl if self.hit_flash > 0 else self.rot_hi
        rot = cache[int(round(self.angle / float(ROT_STEP)) * ROT_STEP) % 360]
        rad, rad_p = math.radians(self.angle), math.radians(self.angle + 90)
        for px, py in get_wrapped_positions(self.x, self.y, 46, arena_mode):
            sx, sy = px - cam_x, py - cam_y
            if getattr(self, "elite_tag", None): pygame.draw.circle(surface, GOLD, (int(sx), int(sy)), self.radius + 10, 2)
            if self.overdrive_timer > 0 or self.evo_lv >= 3:
                rr = self.radius + 12; rbox = (int(sx - rr), int(sy - rr), rr * 2, rr * 2); base_a = (pygame.time.get_ticks() * 0.004)
                for k in range(3): pygame.draw.arc(surface, GOLD, rbox, base_a + k * 2.09, base_a + k * 2.09 + 1.15, 2)
            if self.thrusting:
                for bo, so, sz, tcol in self.thrusters:
                    nx, ny = sx + math.cos(rad) * bo + math.cos(rad_p) * so, sy - math.sin(rad) * bo - math.sin(rad_p) * so
                    fl = random.randint(11, 19) + sz + (5 if self.overdrive_timer > 0 else 0)
                    pygame.draw.polygon(surface, GOLD if self.overdrive_timer > 0 else tcol,
                                        [(int(nx - math.cos(rad) * fl), int(ny + math.sin(rad) * fl)),
                                         (int(nx + math.cos(rad_p) * sz), int(ny - math.sin(rad_p) * sz)),
                                         (int(nx - math.cos(rad_p) * sz), int(ny + math.sin(rad_p) * sz))])
            if self.invuln_timer == 0 or self.hit_flash > 0 or (self.invuln_timer // 2) % 2 == 1:
                surface.blit(rot, rot.get_rect(center=(int(sx), int(sy))).topleft)
            if self.shield > 0 or self.reflect_timer > 0:
                if self._sh_surf:
                    surface.blit(self._sh_surf, self._sh_surf.get_rect(center=(int(sx), int(sy))).topleft)
                if self.reflect_timer > 0 or not self._sh_surf:
                    sr = self.radius + 8; sc_c = GREEN if self.reflect_timer > 0 else (GOLD if self.overdrive_timer > 0 else self.team_color); ba = pygame.time.get_ticks() * 0.005
                    for k in range(4): pygame.draw.arc(surface, sc_c, (int(sx - sr), int(sy - sr), sr * 2, sr * 2), ba + k * 1.57, ba + k * 1.57 + 0.95, 3 if self.reflect_timer > 0 else 2)
        if self.drone:
            self.drone.draw(surface, cam_x, cam_y)'''

NEW_SHIP_DRAW = r'''    def draw(self, surface, arena_mode, cam_x=0, cam_y=0):
        if self.downed_timer > 0:
            sx, sy = int(self.x - cam_x), int(self.y - cam_y)
            bcol = RED if (self.downed_timer // 8) % 2 == 0 else GOLD
            dg = _get_glow(bcol, 24, max_alpha=128)
            surface.blit(dg, (sx - dg.get_width() // 2, sy - dg.get_height() // 2))
            if self.revive_prog > 0:
                pygame.draw.arc(surface, GREEN, (sx - 28, sy - 28, 56, 56), math.pi / 2, math.pi / 2 + (self.revive_prog / 150.0) * math.pi * 2, 3)
            return
        if len(self.trail) >= 2:
            pts = [(int(tx - cam_x), int(ty - cam_y)) for tx, ty in self.trail]
            c_cfg = TRAILS_CONFIG.get(self.trail_id, {}).get("color")
            for i in range(1, len(pts)):
                tc = GOLD if (self.overdrive_timer > 0 or self.evo_lv >= 3) else ((CYAN, GREEN, YELLOW, ORANGE, MAGENTA, PURPLE)[i % 6] if c_cfg == "rainbow" else (c_cfg or self.team_color))
                pygame.draw.line(surface, tc, pts[i - 1], pts[i], max(1, int(4 * (i / len(pts)))))
        cache = self.rot_fl if self.hit_flash > 0 else self.rot_hi
        rot = cache[int(round(self.angle / float(ROT_STEP)) * ROT_STEP) % 360]
        rad, rad_p = math.radians(self.angle), math.radians(self.angle + 90)
        for px, py in get_wrapped_positions(self.x, self.y, 46, arena_mode):
            sx, sy = px - cam_x, py - cam_y
            ix, iy = int(sx), int(sy)
            if self.overdrive_timer > 0 or self.evo_lv >= 3:
                ug = _get_glow(GOLD, self.radius + 14, max_alpha=96 if self.overdrive_timer > 0 else 64)
                surface.blit(ug, (ix - ug.get_width() // 2, iy - ug.get_height() // 2))
            if getattr(self, "elite_tag", None):
                eg = _get_glow(GOLD, self.radius + 10, max_alpha=64)
                surface.blit(eg, (ix - eg.get_width() // 2, iy - eg.get_height() // 2))
                br = self.radius + 10
                for sx_b, sy_b in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                    cx_b, cy_b = ix + sx_b * br, iy + sy_b * br
                    pygame.draw.line(surface, GOLD, (cx_b, cy_b), (cx_b - sx_b * 8, cy_b), 2)
                    pygame.draw.line(surface, GOLD, (cx_b, cy_b), (cx_b, cy_b - sy_b * 8), 2)
            if self.thrusting:
                for bo, so, sz, tcol in self.thrusters:
                    nx, ny = sx + math.cos(rad) * bo + math.cos(rad_p) * so, sy - math.sin(rad) * bo - math.sin(rad_p) * so
                    fl = random.randint(11, 19) + sz + (5 if self.overdrive_timer > 0 else 0)
                    pygame.draw.polygon(surface, GOLD if self.overdrive_timer > 0 else tcol,
                                        [(int(nx - math.cos(rad) * fl), int(ny + math.sin(rad) * fl)),
                                         (int(nx + math.cos(rad_p) * sz), int(ny - math.sin(rad_p) * sz)),
                                         (int(nx - math.cos(rad_p) * sz), int(ny + math.sin(rad_p) * sz))])
            if self.invuln_timer == 0 or self.hit_flash > 0 or (self.invuln_timer // 2) % 2 == 1:
                surface.blit(rot, rot.get_rect(center=(ix, iy)).topleft)
            if self.reflect_timer > 0:
                rg = _get_glow(GREEN, self.radius + 14, max_alpha=96)
                surface.blit(rg, (ix - rg.get_width() // 2, iy - rg.get_height() // 2))
                sr = self.radius + 8
                ba = pygame.time.get_ticks() * 0.006
                for k in range(4):
                    pygame.draw.arc(surface, GREEN, (ix - sr, iy - sr, sr * 2, sr * 2), ba + k * 1.57, ba + k * 1.57 + 0.72, 2)
            elif self.shield_flash > 0 and self.shield > 0:
                flare = self._sh_flare
                if flare is None:
                    flare = self._sh_flare = _get_glow(getattr(self, "team_color", CYAN if is_blue_side(self.side) else ORANGE), self.radius + 14, max_alpha=96)
                surface.blit(flare, (ix - flare.get_width() // 2, iy - flare.get_height() // 2))
        if self.drone:
            self.drone.draw(surface, cam_x, cam_y)'''

replace_exact("entities.py", OLD_SHIP_DRAW, NEW_SHIP_DRAW, "flare = self._sh_flare")

OLD_BOSS_INIT_DRAW = r'''        self.boss_rot_hi, self.boss_rot_fl = _boss_rots(self.high_img, self.flash_img)
        self._boss_sh = pygame.transform.smoothscale(self.vfx_assets["shield"], (132, 132)) if self.vfx_assets.get("shield") else None

    def take_damage(self, amount, fx, sfx, source_ship=None, grant_invuln=True, is_crit=False, show_text=True):
        if self.turret_l_hp > 0 and random.random() < 0.35:
            self.turret_l_hp = max(0.0, self.turret_l_hp - amount)
            if self.turret_l_hp == 0:
                fx.add_explosion_sprite(self.x - 42, self.y, 120)
                fx.add_text(self.x - 42, self.y - 25, "LEFT TURRET BROKEN!", GOLD)
                sfx.play("explosion")
        elif self.turret_r_hp > 0 and random.random() < 0.35:
            self.turret_r_hp = max(0.0, self.turret_r_hp - amount)
            if self.turret_r_hp == 0:
                fx.add_explosion_sprite(self.x + 42, self.y, 120)
                fx.add_text(self.x + 42, self.y - 25, "RIGHT TURRET BROKEN!", GOLD)
                sfx.play("explosion")'''

NEW_BOSS_INIT_DRAW = r'''        self.boss_rot_hi, self.boss_rot_fl = _boss_rots(self.high_img, self.flash_img)
        self._boss_flare = _get_glow(RED, 74, max_alpha=96)

    def turret_world_pos(self, which):
        rad = math.radians(self.angle)
        rad_p = math.radians(self.angle + 90)
        so = -42.0 if which == "l" else 42.0
        return (self.x + math.cos(rad) * 6.0 + math.cos(rad_p) * so,
                self.y - math.sin(rad) * 6.0 - math.sin(rad_p) * so)

    def take_damage(self, amount, fx, sfx, source_ship=None, grant_invuln=True, is_crit=False, show_text=True):
        if self.turret_l_hp > 0 and random.random() < 0.35:
            self.turret_l_hp = max(0.0, self.turret_l_hp - amount)
            if self.turret_l_hp == 0:
                tx, ty = self.turret_world_pos("l")
                fx.add_explosion_sprite(tx, ty, 120)
                fx.add_text(tx, ty - 25, "LEFT TURRET BROKEN!", GOLD)
                sfx.play("explosion")
        elif self.turret_r_hp > 0 and random.random() < 0.35:
            self.turret_r_hp = max(0.0, self.turret_r_hp - amount)
            if self.turret_r_hp == 0:
                tx, ty = self.turret_world_pos("r")
                fx.add_explosion_sprite(tx, ty, 120)
                fx.add_text(tx, ty - 25, "RIGHT TURRET BROKEN!", GOLD)
                sfx.play("explosion")'''

replace_exact("entities.py", OLD_BOSS_INIT_DRAW, NEW_BOSS_INIT_DRAW, "def turret_world_pos(self, which):")

OLD_BOSS_DRAW = r'''    def draw(self, surface, arena_mode, cam_x=0, cam_y=0):
        ang = int(round(self.angle / float(ROT_STEP)) * ROT_STEP) % 360
        if self.hit_flash > 0:
            rot = self.boss_rot_fl.get(ang)
            if rot is None: rot = self.boss_rot_fl[ang] = pygame.transform.rotozoom(self.flash_img, ang - 90, 0.66)
        else: rot = self.boss_rot_hi[ang]
        for px, py in get_wrapped_positions(self.x, self.y, 64, arena_mode):
            sx, sy = int(px - cam_x), int(py - cam_y)
            surface.blit(rot, rot.get_rect(center=(sx, sy)).topleft)
            if self.shield > 0 and self._boss_sh:
                surface.blit(self._boss_sh, self._boss_sh.get_rect(center=(sx, sy)).topleft)
            if self.stagger_timer > 0: pygame.draw.circle(surface, GOLD, (sx, sy), 66, 4)
            if self.boss_phase >= 2 or (self.shield > 0 and not self._boss_sh):
                bc = GOLD if self.boss_phase == 3 else (ORANGE if self.boss_phase == 2 else RED); ba = pygame.time.get_ticks() * 0.003
                for k in range(4): pygame.draw.arc(surface, bc, (sx - 60, sy - 60, 120, 120), ba + k * 1.57, ba + k * 1.57 + 1.05, 3 if self.boss_phase >= 2 else 2)
            for off_x, thp in ((-42, self.turret_l_hp), (42, self.turret_r_hp)):
                if thp > 0:
                    pygame.draw.circle(surface, ORANGE, (sx + off_x, sy), 7, 2)'''

NEW_BOSS_DRAW = r'''    def draw(self, surface, arena_mode, cam_x=0, cam_y=0):
        ang = int(round(self.angle / float(ROT_STEP)) * ROT_STEP) % 360
        rot = self.boss_rot_fl[ang] if self.hit_flash > 0 else self.boss_rot_hi[ang]
        tlx, tly = self.turret_world_pos("l")
        trx, try_ = self.turret_world_pos("r")
        dx_l, dy_l = tlx - self.x, tly - self.y
        dx_r, dy_r = trx - self.x, try_ - self.y
        pcol = GOLD if self.boss_phase == 3 else (ORANGE if self.boss_phase == 2 else RED)
        pglow = _get_glow(pcol, 68, max_alpha=64 if self.boss_phase == 1 else 96)
        for px, py in get_wrapped_positions(self.x, self.y, 64, arena_mode):
            sx, sy = int(px - cam_x), int(py - cam_y)
            surface.blit(pglow, (sx - pglow.get_width() // 2, sy - pglow.get_height() // 2))
            surface.blit(rot, rot.get_rect(center=(sx, sy)).topleft)
            if self.shield_flash > 0 and self.shield > 0:
                surface.blit(self._boss_flare, (sx - self._boss_flare.get_width() // 2, sy - self._boss_flare.get_height() // 2))
            if self.stagger_timer > 0:
                for sx_b, sy_b in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                    cx_b, cy_b = sx + sx_b * 60, sy + sy_b * 60
                    pygame.draw.line(surface, GOLD, (cx_b, cy_b), (cx_b - sx_b * 16, cy_b), 3)
                    pygame.draw.line(surface, GOLD, (cx_b, cy_b), (cx_b, cy_b - sy_b * 16), 3)
            for ox, oy, thp in ((dx_l, dy_l, self.turret_l_hp), (dx_r, dy_r, self.turret_r_hp)):
                if thp > 0:
                    tx, ty = int(sx + ox), int(sy + oy)
                    tg = _get_glow(ORANGE, 10, max_alpha=128)
                    surface.blit(tg, (tx - tg.get_width() // 2, ty - tg.get_height() // 2))
                    pygame.draw.polygon(surface, ORANGE, [(tx, ty - 6), (tx + 6, ty), (tx, ty + 6), (tx - 6, ty)], 2)'''

replace_exact("entities.py", OLD_BOSS_DRAW, NEW_BOSS_DRAW, "self._boss_flare.get_width()")

replace_exact(
    "entities_world.py",
    r'''from fx import wrapped_delta, wrapped_dist, get_wrapped_positions''',
    r'''from fx import wrapped_delta, wrapped_dist, get_wrapped_positions, _get_glow''',
    "_get_glow",
)

replace_exact(
    "entities_world.py",
    r'''            col = GREEN if self.pet_id == "medic" else (GOLD if self.pet_id == "striker" else PURPLE)
            pygame.draw.circle(surface, col, (sx, sy), 8)
            pygame.draw.circle(surface, WHITE, (sx, sy), 4)''',
    r'''            col = GREEN if self.pet_id == "medic" else (GOLD if self.pet_id == "striker" else PURPLE)
            dg = _get_glow(col, 14, max_alpha=144)
            surface.blit(dg, (sx - dg.get_width() // 2, sy - dg.get_height() // 2))
            pygame.draw.polygon(surface, col, [(sx + 9, sy), (sx - 5, sy - 6), (sx - 2, sy), (sx - 5, sy + 6)])
            pygame.draw.circle(surface, WHITE, (sx, sy), 2)''',
    "dg = _get_glow(col, 14",
)

OLD_HAZ_DRAW = r'''        if self.active_kind == "black_hole":
            bx, by = int(self.pos1[0] - cam_x), int(self.pos1[1] - cam_y)
            if "vortex" in self._rot_cache:
                im = self._rot_cache["vortex"][idx]
                surface.blit(im, im.get_rect(center=(bx, by)).topleft)
            else:
                r = 24 + int(math.sin(self.pulse * 1.4) * 3)
                pygame.draw.circle(surface, PURPLE, (bx, by), r + 14, 2)
                pygame.draw.circle(surface, (0, 0, 0), (bx, by), r)
        elif self.active_kind == "wormholes":
            for pos, col in ((self.pos1, CYAN), (self.pos2, ORANGE)):
                wx, wy = int(pos[0] - cam_x), int(pos[1] - cam_y)
                if "wormhole" in self._rot_cache:
                    im = self._rot_cache["wormhole"][idx]
                    surface.blit(im, im.get_rect(center=(wx, wy)).topleft)
                pygame.draw.circle(surface, col, (wx, wy), 28 + int(math.sin(self.pulse * 1.5) * 3), 2)
        elif self.active_kind == "ion_nebula":
            nx, ny = int(self.pos1[0] - cam_x), int(self.pos1[1] - cam_y)
            for k in range(4): pygame.draw.arc(surface, (0, 255, 160), (nx - 110, ny - 110, 220, 220), self.pulse + k * 1.57, self.pulse + k * 1.57 + 1.0, 2)
            for k in range(3): pygame.draw.arc(surface, (0, 150, 100), (nx - 78, ny - 78, 156, 156), -self.pulse + k * 2.09, -self.pulse + k * 2.09 + 1.2, 2)
        elif self.active_kind == "solar_flare":
            fy = int(self.flare_y - cam_y)
            if self.timer > 65 and (self.timer // 5) % 2 == 0:
                pygame.draw.line(surface, RED, (0, fy - 34), (ARENA_W, fy - 34), 2)
                pygame.draw.line(surface, RED, (0, fy + 34), (ARENA_W, fy + 34), 2)
            elif self.timer <= 65:
                pygame.draw.rect(surface, ORANGE, (0, fy - 34, ARENA_W, 68))
                pygame.draw.rect(surface, YELLOW, (0, fy - 12, ARENA_W, 24))
        elif self.active_kind == "mines":
            mn_im = self._rot_cache.get("mine")
            for mx, my, arm in self.mines:
                sx, sy = int(mx - cam_x), int(my - cam_y)
                if mn_im and arm <= 0:
                    surface.blit(mn_im, mn_im.get_rect(center=(sx, sy)).topleft)
                col = GRAY if arm > 0 else (RED if int(self.pulse * 4) % 2 == 0 else ORANGE)
                pygame.draw.circle(surface, col, (sx, sy), 15, 2)'''

NEW_HAZ_DRAW = r'''        if self.active_kind == "black_hole":
            bx, by = int(self.pos1[0] - cam_x), int(self.pos1[1] - cam_y)
            bg = _get_glow(PURPLE, 54, max_alpha=112)
            surface.blit(bg, (bx - bg.get_width() // 2, by - bg.get_height() // 2))
            if "vortex" in self._rot_cache:
                im = self._rot_cache["vortex"][idx]
                surface.blit(im, im.get_rect(center=(bx, by)).topleft)
            else:
                r = 22 + int(math.sin(self.pulse * 1.4) * 3)
                pygame.draw.circle(surface, (6, 4, 14), (bx, by), r)
                for k in range(3):
                    a0 = self.pulse + k * 2.09
                    pygame.draw.arc(surface, PURPLE, (bx - r - 10, by - r - 10, (r + 10) * 2, (r + 10) * 2), a0, a0 + 1.1, 2)
        elif self.active_kind == "wormholes":
            for pos, col in ((self.pos1, CYAN), (self.pos2, ORANGE)):
                wx, wy = int(pos[0] - cam_x), int(pos[1] - cam_y)
                wg = _get_glow(col, 38, max_alpha=96)
                surface.blit(wg, (wx - wg.get_width() // 2, wy - wg.get_height() // 2))
                if "wormhole" in self._rot_cache:
                    im = self._rot_cache["wormhole"][idx]
                    surface.blit(im, im.get_rect(center=(wx, wy)).topleft)
                r = 26 + int(math.sin(self.pulse * 1.5) * 3)
                for k in range(3):
                    pygame.draw.arc(surface, col, (wx - r, wy - r, r * 2, r * 2), self.pulse + k * 2.09, self.pulse + k * 2.09 + 0.9, 2)
        elif self.active_kind == "ion_nebula":
            nx, ny = int(self.pos1[0] - cam_x), int(self.pos1[1] - cam_y)
            ng = _get_glow((0, 230, 150), 108, max_alpha=64)
            surface.blit(ng, (nx - ng.get_width() // 2, ny - ng.get_height() // 2))
            for k in range(4):
                pygame.draw.arc(surface, (0, 255, 160), (nx - 108, ny - 108, 216, 216), self.pulse + k * 1.57, self.pulse + k * 1.57 + 0.55, 2)
        elif self.active_kind == "solar_flare":
            fy = int(self.flare_y - cam_y)
            if self.timer > 65 and (self.timer // 5) % 2 == 0:
                pygame.draw.line(surface, RED, (0, fy - 34), (ARENA_W, fy - 34), 2)
                pygame.draw.line(surface, RED, (0, fy + 34), (ARENA_W, fy + 34), 2)
            elif self.timer <= 65:
                pygame.draw.rect(surface, ORANGE, (0, fy - 34, ARENA_W, 68))
                pygame.draw.rect(surface, YELLOW, (0, fy - 12, ARENA_W, 24))
        elif self.active_kind == "mines":
            mn_im = self._rot_cache.get("mine")
            for mx, my, arm in self.mines:
                sx, sy = int(mx - cam_x), int(my - cam_y)
                col = GRAY if arm > 0 else (RED if int(self.pulse * 4) % 2 == 0 else ORANGE)
                mg = _get_glow(col, 24, max_alpha=48 if arm > 0 else 96)
                surface.blit(mg, (sx - mg.get_width() // 2, sy - mg.get_height() // 2))
                if mn_im and arm <= 0:
                    surface.blit(mn_im, mn_im.get_rect(center=(sx, sy)).topleft)
                else:
                    pygame.draw.polygon(surface, col, [(sx, sy - 11), (sx + 11, sy), (sx, sy + 11), (sx - 11, sy)], 2)'''

replace_exact("entities_world.py", OLD_HAZ_DRAW, NEW_HAZ_DRAW, "ng = _get_glow((0, 230, 150)")

OLD_BEACON_DRAW = r'''    def draw(self, surface, cam_x=0, cam_y=0):
        sx, sy = int(self.x - cam_x), int(self.y - cam_y)
        col = GREEN if self.owner_side else CYAN
        pygame.draw.circle(surface, col, (sx, sy), self.radius, 2)
        pygame.draw.circle(surface, col, (sx, sy), 12)
        if not self.owner_side and self.prog > 0:
            pygame.draw.arc(surface, GOLD, (sx - self.radius, sy - self.radius, self.radius * 2, self.radius * 2), math.pi / 2, math.pi / 2 + (self.prog / 100.0) * math.pi * 2, 4)'''

NEW_BEACON_DRAW = r'''    def draw(self, surface, cam_x=0, cam_y=0):
        sx, sy = int(self.x - cam_x), int(self.y - cam_y)
        col = GREEN if self.owner_side else CYAN
        bg = _get_glow(col, self.radius, max_alpha=48)
        surface.blit(bg, (sx - bg.get_width() // 2, sy - bg.get_height() // 2))
        pts = [(int(sx + math.cos(i * math.pi / 4) * self.radius), int(sy + math.sin(i * math.pi / 4) * self.radius)) for i in range(8)]
        pygame.draw.polygon(surface, col, pts, 1)
        pygame.draw.polygon(surface, col, [(sx, sy - 12), (sx + 12, sy), (sx, sy + 12), (sx - 12, sy)])
        pygame.draw.circle(surface, WHITE, (sx, sy), 4)
        if not self.owner_side and self.prog > 0:
            pygame.draw.arc(surface, GOLD, (sx - self.radius, sy - self.radius, self.radius * 2, self.radius * 2), math.pi / 2, math.pi / 2 + (self.prog / 100.0) * math.pi * 2, 3)'''

replace_exact("entities_world.py", OLD_BEACON_DRAW, NEW_BEACON_DRAW, "bg = _get_glow(col, self.radius")

replace_exact(
    "match_combat.py",
    r'''from assets_loader import ensure_ship_rot_cache''',
    r'''from assets_loader import ensure_ship_rot_cache, LRUDict''',
    "ensure_ship_rot_cache, LRUDict",
)

replace_exact(
    "match_combat.py",
    r'''from fx import wrapped_dist''',
    r'''from fx import wrapped_dist, _get_glow''',
    "from fx import wrapped_dist, _get_glow",
)

replace_exact(
    "match_combat.py",
    r'''_LAN_BOSS_ROT = {}''',
    r'''_LAN_BOSS_ROT = LRUDict(120)''',
    "_LAN_BOSS_ROT = LRUDict(120)",
)

OLD_LAN_DRAW_EN = r'''def draw_lan_enemies(surface, ships_assets, en_snap, arena_mode):
    for e in en_snap:
        key = e.get("key") or "ship_first.png"
        if key not in ships_assets:
            key = next(iter(ships_assets))
        pack = ensure_ship_rot_cache(ships_assets[key])
        ang = int(round(float(e["a"]) / float(ROT_STEP)) * ROT_STEP) % 360
        is_b = bool(e.get("b"))
        if is_b:
            ck = (key, ang, 1 if e.get("hf", 0) > 0 else 0)
            rot = _LAN_BOSS_ROT.get(ck)
            if rot is None:
                if len(_LAN_BOSS_ROT) > 120:
                    _LAN_BOSS_ROT.clear()
                rot = pygame.transform.rotozoom(pack[1] if e.get("hf", 0) > 0 else pack[0], ang - 90, 0.66)
                _LAN_BOSS_ROT[ck] = rot
        else:
            rot = (pack[5] if e.get("hf", 0) > 0 else pack[4])[ang]
        sx, sy = int(e["x"]), int(e["y"])
        surface.blit(rot, rot.get_rect(center=(sx, sy)).topleft)
        if e.get("el") or e.get("et"):
            pygame.draw.circle(surface, GOLD, (sx, sy), 38, 2)
        if is_b:
            bp = int(e.get("bp", 1))
            sg = int(e.get("sg", 0))
            bc = GOLD if sg > 0 else (ORANGE if bp == 2 else RED)
            pygame.draw.circle(surface, bc, (sx, sy), 64 if sg > 0 else 60, 3 if sg > 0 else 2)
            if e.get("tl", 0) > 0:
                pygame.draw.circle(surface, ORANGE, (sx - 42, sy), 7, 2)
            if e.get("tr", 0) > 0:
                pygame.draw.circle(surface, ORANGE, (sx + 42, sy), 7, 2)
        else:'''

NEW_LAN_DRAW_EN = r'''def draw_lan_enemies(surface, ships_assets, en_snap, arena_mode):
    for e in en_snap:
        key = e.get("key") or "ship_first.png"
        if key not in ships_assets:
            key = next(iter(ships_assets))
        pack = ensure_ship_rot_cache(ships_assets[key])
        ang_f = float(e["a"])
        ang = int(round(ang_f / float(ROT_STEP)) * ROT_STEP) % 360
        is_b = bool(e.get("b"))
        if is_b:
            ck = (key, ang, 1 if e.get("hf", 0) > 0 else 0)
            rot = _LAN_BOSS_ROT.get_hit(ck)
            if rot is None:
                rot = pygame.transform.rotozoom(pack[1] if e.get("hf", 0) > 0 else pack[0], ang - 90, 0.66)
                _LAN_BOSS_ROT[ck] = rot
        else:
            rot = (pack[5] if e.get("hf", 0) > 0 else pack[4])[ang]
        sx, sy = int(e["x"]), int(e["y"])
        if e.get("el") or e.get("et"):
            eg = _get_glow(GOLD, 36, max_alpha=64)
            surface.blit(eg, (sx - eg.get_width() // 2, sy - eg.get_height() // 2))
            for sxb, syb in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                cxb, cyb = sx + sxb * 34, sy + syb * 34
                pygame.draw.line(surface, GOLD, (cxb, cyb), (cxb - sxb * 8, cyb), 2)
                pygame.draw.line(surface, GOLD, (cxb, cyb), (cxb, cyb - syb * 8), 2)
        if is_b:
            bp = int(e.get("bp", 1))
            sg = int(e.get("sg", 0))
            bc = GOLD if bp == 3 else (ORANGE if bp == 2 else RED)
            bg_b = _get_glow(bc, 68, max_alpha=64 if bp == 1 else 96)
            surface.blit(bg_b, (sx - bg_b.get_width() // 2, sy - bg_b.get_height() // 2))
            surface.blit(rot, rot.get_rect(center=(sx, sy)).topleft)
            if sg > 0:
                for sxb, syb in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                    cxb, cyb = sx + sxb * 60, sy + syb * 60
                    pygame.draw.line(surface, GOLD, (cxb, cyb), (cxb - sxb * 16, cyb), 3)
                    pygame.draw.line(surface, GOLD, (cxb, cyb), (cxb, cyb - syb * 16), 3)
            rad, rad_p = math.radians(ang_f), math.radians(ang_f + 90.0)
            for so, thp in ((-42.0, e.get("tl", 0)), (42.0, e.get("tr", 0))):
                if thp > 0:
                    tx = int(sx + math.cos(rad) * 6.0 + math.cos(rad_p) * so)
                    ty = int(sy - math.sin(rad) * 6.0 - math.sin(rad_p) * so)
                    tg = _get_glow(ORANGE, 10, max_alpha=128)
                    surface.blit(tg, (tx - tg.get_width() // 2, ty - tg.get_height() // 2))
                    pygame.draw.polygon(surface, ORANGE, [(tx, ty - 6), (tx + 6, ty), (tx, ty + 6), (tx - 6, ty)], 2)
        else:
            surface.blit(rot, rot.get_rect(center=(sx, sy)).topleft)'''

replace_exact("match_combat.py", OLD_LAN_DRAW_EN, NEW_LAN_DRAW_EN, "bg_b = _get_glow(bc, 68")
PYEOF

python3 -m py_compile *.py
if command -v node >/dev/null 2>&1; then
  node --check cloudflare_online/worker.js
  node --check cloudflare_worker/worker.js
fi

python3 - << 'PYEOF'
import math
import sys
import types

has_real_pygame = True
try:
    import pygame
except ImportError:
    has_real_pygame = False
    pg = types.ModuleType("pygame")
    pg.K_w, pg.K_s, pg.K_a, pg.K_d = 119, 115, 97, 100
    pg.K_SPACE, pg.K_e, pg.K_q = 32, 101, 113
    pg.K_UP, pg.K_DOWN, pg.K_LEFT, pg.K_RIGHT = 273, 274, 276, 275
    pg.K_RETURN, pg.K_SLASH, pg.K_PERIOD = 13, 47, 46
    pg.K_ESCAPE, pg.K_LSHIFT, pg.K_r, pg.K_p = 27, 304, 114, 112
    pg.QUIT, pg.KEYDOWN, pg.KEYUP = 256, 768, 769
    pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP, pg.MOUSEMOTION, pg.MOUSEWHEEL = 1025, 1026, 1024, 1027
    pg.FINGERDOWN, pg.FINGERUP, pg.FINGERMOTION = 1792, 1793, 1794
    pg.VIDEORESIZE = 32770
    pg.APP_WILLENTERBACKGROUND, pg.APP_DIDENTERBACKGROUND = 260, 261
    pg.APP_WILLENTERFOREGROUND, pg.APP_DIDENTERFOREGROUND = 262, 263
    pg.SRCALPHA, pg.BLEND_RGB_ADD = 65536, 1
    class _Rect:
        def __init__(self, x, y=0, w=0, h=0):
            if isinstance(x, _Rect): self.x, self.y, self.width, self.height = x.x, x.y, x.width, x.height
            elif isinstance(x, (tuple, list)): self.x, self.y, self.width, self.height = int(x[0]), int(x[1]), int(x[2]), int(x[3])
            else: self.x, self.y, self.width, self.height = int(x), int(y), int(w), int(h)
        w = property(lambda s: s.width)
        h = property(lambda s: s.height)
        right = property(lambda s: s.x + s.width)
        bottom = property(lambda s: s.y + s.height)
        centerx = property(lambda s: s.x + s.width // 2)
        centery = property(lambda s: s.y + s.height // 2)
        center = property(lambda s: (s.centerx, s.centery))
        topleft = property(lambda s: (s.x, s.y))
        size = property(lambda s: (s.width, s.height))
        def move(self, dx, dy): return _Rect(self.x + dx, self.y + dy, self.width, self.height)
        def inflate(self, dx, dy): return _Rect(self.x - dx // 2, self.y - dy // 2, self.width + dx, self.height + dy)
        def clip(self, o):
            x0, y0 = max(self.x, o.x), max(self.y, o.y)
            x1, y1 = min(self.right, o.right), min(self.bottom, o.bottom)
            return _Rect(x0, y0, max(0, x1 - x0), max(0, y1 - y0))
        def collidepoint(self, px, py): return self.x <= px < self.x + self.width and self.y <= py < self.y + self.height
    class _Surf:
        def __init__(self, sz=(64, 64), flags=0):
            self._sz = tuple(sz)
            self._draw_cnt = 0
        def get_size(self): return self._sz
        def get_width(self): return self._sz[0]
        def get_height(self): return self._sz[1]
        def get_rect(self, **kw):
            r = _Rect(0, 0, *self._sz)
            if "center" in kw: r.x, r.y = kw["center"][0] - r.width // 2, kw["center"][1] - r.height // 2
            return r
        def fill(self, *a, **kw): pass
        def blit(self, *a, **kw): pass
        def copy(self): return _Surf(self._sz)
        def convert(self): return self
        def convert_alpha(self): return self
        def set_alpha(self, *a): pass
        def set_clip(self, *a): pass
        def get_clip(self): return None
        def subsurface(self, r): return _Surf((r[2], r[3]))
    pg.Rect, pg.Surface = _Rect, _Surf
    pg.draw = types.SimpleNamespace(
        circle=lambda s, *a, **kw: setattr(s, "_draw_cnt", getattr(s, "_draw_cnt", 0) + 1) if isinstance(s, _Surf) else None,
        **{fn: (lambda *a, **kw: None) for fn in ("rect", "line", "lines", "polygon", "arc", "ellipse")},
    )
    pg.transform = types.SimpleNamespace(smoothscale=lambda s, sz: _Surf(sz), scale=lambda s, sz, d=None: _Surf(sz), rotate=lambda s, a: _Surf(s.get_size()), rotozoom=lambda s, a, sc: _Surf(s.get_size()))
    pg.font = types.SimpleNamespace(Font=lambda *a: types.SimpleNamespace(render=lambda *x: _Surf((40, 20)), size=lambda t: (len(t) * 10, 20)), match_font=lambda *a, **kw: None)
    pg.time = types.SimpleNamespace(get_ticks=lambda: 1000, wait=lambda ms: None, Clock=lambda: None)
    pg.display = types.SimpleNamespace(get_surface=lambda: None)
    pg.event = types.SimpleNamespace(get=lambda: [], clear=lambda: None)
    pg.mixer = types.SimpleNamespace(get_init=lambda: None, music=types.SimpleNamespace(**{k: (lambda *a: None) for k in ("load", "play", "stop", "set_volume", "get_busy", "pause", "unpause", "fadeout")}), Sound=lambda *a: types.SimpleNamespace(play=lambda *x: None, set_volume=lambda *x: None))
    pg.image = types.SimpleNamespace(fromstring=lambda *a: _Surf((64, 64)), load=lambda *a: _Surf((64, 64)))
    pg.mask = types.SimpleNamespace(from_surface=lambda s: types.SimpleNamespace(to_surface=lambda **kw: _Surf(s.get_size())))
    pg.error = RuntimeError
    sys.modules["pygame"] = pg
    pygame = pg

import assets_loader
import fx
from entities import BossShip, Spaceship
from match_combat import draw_lan_enemies

lru = assets_loader.LRUDict(3)
for i in range(5):
    lru[f"k{i}"] = i
assert list(lru.keys()) == ["k2", "k3", "k4"], f"LRU eviction mismatch: {list(lru.keys())}"
_ = lru.get_hit("k2")
lru["k5"] = 5
assert list(lru.keys()) == ["k4", "k2", "k5"]

s1 = pygame.Surface((210, 210))
s2 = pygame.Surface((210, 210))
r1 = assets_loader.get_hero_rot(s1, 24.0, 1.0)
r2 = assets_loader.get_hero_rot(s1, 24.0, 1.0)
r3 = assets_loader.get_hero_rot(s2, 24.0, 1.0)
assert r1 is r2 and r1 is not r3
print("[PASS] assets_loader LRUDict + stable hero rotation keys")

fx_prev_flag = fx._ADD_FLAG
fx._ADD_FLAG = 0
gl1 = fx._get_glow((0, 245, 255), 24, max_alpha=128)
gl2 = fx._get_glow((0, 245, 255), 24, max_alpha=128)
assert gl1 is gl2
if not has_real_pygame:
    assert getattr(gl1, "_draw_cnt", 0) >= 8
fx._ADD_FLAG = fx_prev_flag

fm = fx.FXManager({"dmg": pygame.font.Font(None, 20)}, {}, {"icon_shard": pygame.Surface((32, 32))})
fm._orb_cache["sh"] = pygame.Surface((22, 22))
fm.add_particles(100, 100, (255, 255, 255), count=4, life=1)
orig_list = fm.particles
total_p = len(fm.particles)
assert total_p >= 2, f"Expected >=2 particles, got {total_p}"
half = total_p // 2
for i, pt in enumerate(fm.particles):
    pt[4] = 1 if i < half else 5
fm.update()
assert fm.particles is orig_list, "fm.particles was replaced instead of compacted in-place"
assert len(fm.particles) == total_p - half, f"Compaction count mismatch: got {len(fm.particles)}, expected {total_p - half}"
fm.clear()
assert "sh" in fm._orb_cache
print("[PASS] fx radial glow cache + in-place compaction + persistent orb cache")

fa = {"ship_overlord.png": (s1, s1, s1, s1, {}, {})}
b = BossShip(fa, 5, "ship_overlord.png")
b.angle = 0.0
l0, r0 = b.turret_world_pos("l"), b.turret_world_pos("r")
b.angle = 90.0
l90, r90 = b.turret_world_pos("l"), b.turret_world_pos("r")
assert abs(l0[0] - l90[0]) > 20.0 and abs(l0[1] - l90[1]) > 20.0
assert abs(r0[0] - r90[0]) > 20.0 and abs(r0[1] - r90[1]) > 20.0
b.hit_flash = 0
b.shield_flash = 10
canv = pygame.Surface((1280, 720))
b.draw(canv, "walls", 0, 0)
draw_lan_enemies(canv, fa, [{"x": 500, "y": 200, "a": 45, "hp": 100, "mhp": 100, "sh": 40, "msh": 50, "key": "ship_overlord.png", "b": 1, "bp": 2, "sg": 10, "tl": 50, "tr": 50, "hf": 0, "et": "JUGGERNAUT"}], "walls")
print("[PASS] BossShip turret rotation + hit-only shield flare + draw_lan_enemies")

if not has_real_pygame:
    print("[SKIP] needs pygame for full pixel alpha blend verification")
PYEOF

trap - ERR
echo "[DONE] upgrade_p3a_visuals_fx.sh completed."