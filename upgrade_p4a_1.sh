#!/usr/bin/env bash
set -euo pipefail

if [[ ! -f "main.py" || ! -f "config.py" ]]; then
  echo "[ERROR] Run this script from the repository root (main.py and config.py missing)."
  exit 1
fi

if compgen -G ".backups/deep_upgrade_p4a_1_*" >/dev/null 2>&1; then
  echo "[WARN] Prior P4A-1 backup found in .backups/. Preserving earlier snapshot."
fi

TS="$(date +%Y%m%d_%H%M%S)"
BKP_DIR=".backups/deep_upgrade_p4a_1_${TS}"
mkdir -p "$BKP_DIR"

TARGETS=("ui_kit.py" "perks.py" "generate_assets.py")
for f in "${TARGETS[@]}"; do
  [[ -f "$f" ]] || { echo "[ERROR] Missing target: $f"; exit 1; }
  cp -p "$f" "${BKP_DIR}/$(basename "$f")"
done
echo "[BACKUP] Saved ${#TARGETS[@]} files to ${BKP_DIR}"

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
        print(f"[SKIP] {path_str}: {marker[:38]}")
        return
    cnt = src.count(old)
    assert cnt == 1, f"{path_str}: expected 1 anchor for {marker[:38]}, got {cnt}"
    p.write_text(src.replace(old, new, 1), encoding="utf-8")
    print(f"[PATCH] {path_str}: {marker[:38]}")

OLD_KIT_HDR = r'''from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GOLD, GREEN, WHITE, GRAY, DARK_GRAY, RED, ORANGE
from lifecycle import handle_common_event, is_back_event, QUIT_TOKEN
from storage import save_db

_FIT_CACHE, _GLASS_CACHE, _SHEEN_CACHE, _BTN_CACHE = {}, {}, {}, {}'''

NEW_KIT_HDR = r'''from assets_loader import LRUDict
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GOLD, GREEN, WHITE, GRAY, DARK_GRAY, RED, ORANGE
from lifecycle import handle_common_event, is_back_event, QUIT_TOKEN
from storage import save_db

_FIT_CACHE, _GLASS_CACHE, _SHEEN_CACHE, _BTN_CACHE = LRUDict(280), LRUDict(220), LRUDict(32), LRUDict(400)'''

replace_exact("ui_kit.py", OLD_KIT_HDR, NEW_KIT_HDR, "LRUDict(280), LRUDict(220)")

OLD_KIT_GLASS = r'''def draw_glass_panel(surf, rect, border_col=CYAN, alpha=145, cut=12):
    key = ("gp8", rect.width, rect.height, tuple(border_col[:3]), int(alpha), int(cut))
    panel = _GLASS_CACHE.get(key)
    if panel is None:
        if len(_GLASS_CACHE) > 220:
            for dk in list(_GLASS_CACHE.keys())[:32]: _GLASS_CACHE.pop(dk, None)
        rw, rh = max(14, rect.width), max(14, rect.height)
        lr = pygame.Rect(4, 2, rw, rh); pts = _chamfer_pts(lr, cut)
        if _HAS_PIL:
            im = Image.new("RGBA", (rw + 8, rh + 10), (0, 0, 0, 0))
            sh = Image.new("RGBA", (rw + 8, rh + 10), (0, 0, 0, 0))
            ImageDraw.Draw(sh).polygon(_chamfer_pts(lr.move(0, 4), cut), fill=(2, 4, 12, min(200, alpha)))
            im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(3)))
            ov = Image.new("RGBA", (rw + 8, rh + 10), (0, 0, 0, 0))
            od = ImageDraw.Draw(ov)
            od.polygon(pts, fill=(8, 14, 30, int(alpha)))
            od.polygon([(4 + cut, 3), (rw + 4 - cut, 3), (rw, min(28, rh // 3)), (8, min(28, rh // 3))], fill=(90, 160, 240, 20))
            for sy in range(6, rh - 4, 5): od.line([(8, sy), (rw, sy)], fill=(255, 255, 255, 6), width=1)
            od.polygon(pts, outline=(*border_col[:3], 185), width=1)
            c = max(4, min(cut, rw // 4, rh // 3)); bl = min(24, rw // 5)
            od.line([(4 + c, 2), (4 + c + bl, 2)], fill=(*border_col[:3], 255), width=2)
            od.line([(rw + 4 - c - bl, rh + 1), (rw + 4 - c, rh + 1)], fill=(*border_col[:3], 255), width=2)
            im = Image.alpha_composite(im, ov)
            panel = pygame.image.fromstring(im.tobytes(), im.size, "RGBA").convert_alpha()
        else:
            panel = pygame.Surface((rw + 8, rh + 10), pygame.SRCALPHA)
            pygame.draw.polygon(panel, (8, 14, 30, alpha), pts)
            pygame.draw.polygon(panel, (*border_col[:3], 210), pts, 2)
        _GLASS_CACHE[key] = panel
    surf.blit(panel, (rect.x - 4, rect.y - 2))

def draw_aaa_card(surf, rect, accent_col=CYAN, active=False, cut=14, alpha=210):
    draw_glass_panel(surf, rect, accent_col, alpha, cut)
    if active:
        pygame.draw.polygon(surf, accent_col, _chamfer_pts(rect, cut), 2)
        pygame.draw.circle(surf, accent_col, (rect.right - 14, rect.y + 12), 3)'''

NEW_KIT_GLASS = r'''def _fin_alpha(surf):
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
    draw_glass_card(surf, rect, accent_col, active, cut, alpha)'''

replace_exact("ui_kit.py", OLD_KIT_GLASS, NEW_KIT_GLASS, "def draw_glass_card(")

OLD_KIT_FIT = r'''def fit_surf(text, font, color, max_w, alt_font=None):
    key = (id(font), str(text), tuple(color[:3]), int(max_w), id(alt_font) if alt_font else 0)
    hit = _FIT_CACHE.get(key)
    if hit is not None: return hit
    if len(_FIT_CACHE) > 280: _FIT_CACHE.clear()'''

NEW_KIT_FIT = r'''def fit_surf(text, font, color, max_w, alt_font=None):
    key = (id(font), str(text), tuple(color[:3]), int(max_w), id(alt_font) if alt_font else 0)
    hit = _FIT_CACHE.get_hit(key)
    if hit is not None: return hit'''

replace_exact("ui_kit.py", OLD_KIT_FIT, NEW_KIT_FIT, "_FIT_CACHE.get_hit(key)")

OLD_KIT_BTN = r'''    bk = (rw, rh, tuple(base[:3]), tuple(border_col[:3]), int(bg_alpha), bool(pressed), bool(accent_bar))
    gp = _BTN_CACHE.get(bk)
    if gp is None:
        if len(_BTN_CACHE) > 420:
            for dk in list(_BTN_CACHE.keys())[:60]: _BTN_CACHE.pop(dk, None)
        gp = _BTN_CACHE[bk] = _bake_btn_surf(rw, rh, base, border_col, int(bg_alpha), pressed, accent_bar)'''

NEW_KIT_BTN = r'''    bk = (rw, rh, tuple(base[:3]), tuple(border_col[:3]), int(bg_alpha), bool(pressed), bool(accent_bar))
    gp = _BTN_CACHE.get_hit(bk)
    if gp is None:
        gp = _BTN_CACHE[bk] = _bake_btn_surf(rw, rh, base, border_col, int(bg_alpha), pressed, accent_bar)'''

replace_exact("ui_kit.py", OLD_KIT_BTN, NEW_KIT_BTN, "_BTN_CACHE.get_hit(bk)")

OLD_PERKS_HDR = r'''import math, random, pygame
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, YELLOW, GREEN, ORANGE, RED, WHITE, GRAY, GOLD
from lifecycle import QUIT_TOKEN
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, draw_aaa_card, draw_ribbon_banner, UITapTracker, hit_tap'''

NEW_PERKS_HDR = r'''import math, random, pygame
from assets_loader import LRUDict
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, YELLOW, GREEN, ORANGE, RED, WHITE, GRAY, GOLD
from lifecycle import QUIT_TOKEN
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, draw_glass_card, draw_ribbon_banner, UITapTracker, hit_tap

_VEC_ICON_CACHE = LRUDict(128)


def get_vector_icon(icon_id, size=56, accent=CYAN):
    sz = max(16, int(size))
    col = tuple(accent[:3])
    ck = (str(icon_id), sz, col)
    hit = _VEC_ICON_CACHE.get_hit(ck)
    if hit is not None:
        return hit
    s = pygame.Surface((sz, sz), pygame.SRCALPHA)
    cx, cy = sz // 2, sz // 2
    r = max(6, int(sz * 0.42))
    hex_pts = [(int(cx + math.cos(i * math.pi / 3.0) * r), int(cy + math.sin(i * math.pi / 3.0) * r)) for i in range(6)]
    pygame.draw.polygon(s, (12, 20, 38, 225), hex_pts)
    pygame.draw.polygon(s, (*col, 210), hex_pts, 1)
    k = str(icon_id).lower()
    u = max(4, int(sz * 0.25))
    if k in ("split_shot", "rapid", "twin"):
        pygame.draw.polygon(s, col, [(cx - u, cy + u), (cx - u // 3, cy - u), (cx, cy - u // 3)])
        pygame.draw.polygon(s, col, [(cx + u, cy + u), (cx + u // 3, cy - u), (cx, cy - u // 3)])
        pygame.draw.line(s, WHITE, (cx, cy + u), (cx, cy - u - 2), 2)
    elif k in ("vampiric", "vampire"):
        pygame.draw.polygon(s, col, [(cx, cy - u - 1), (cx + u, cy - 2), (cx, cy + u + 2), (cx - u, cy - 2)])
        pygame.draw.line(s, WHITE, (cx - u // 2, cy - 2), (cx + u // 2, cy - 2), 2)
        pygame.draw.line(s, WHITE, (cx, cy - u // 2), (cx, cy + u // 2), 2)
    elif k in ("crit_core", "ricochet", "crit"):
        pygame.draw.polygon(s, col, [(cx, cy - u), (cx + u, cy), (cx, cy + u), (cx - u, cy)], 2)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            pygame.draw.line(s, WHITE, (cx + dx * (u // 2), cy + dy * (u // 2)), (cx + dx * (u + 3), cy + dy * (u + 3)), 2)
    elif k in ("rapid_core", "overclock", "cd", "speed"):
        for off in (-u // 2, 1, u // 2 + 2):
            pygame.draw.lines(s, WHITE if off == 1 else col, False, [(cx - u + 2, cy + off + 3), (cx, cy + off - 4), (cx + u - 2, cy + off + 3)], 2)
    elif k in ("shield_siphon", "shield", "phoenix"):
        sh_pts = [(cx, cy - u - 2), (cx + u, cy - u // 2), (cx + u - 2, cy + u // 2), (cx, cy + u + 2), (cx - u + 2, cy + u // 2), (cx - u, cy - u // 2)]
        pygame.draw.polygon(s, (*col, 85), sh_pts)
        pygame.draw.polygon(s, WHITE, sh_pts, 2)
        pygame.draw.polygon(s, col, [(cx, cy - u // 2), (cx + u // 2, cy), (cx, cy + u // 2), (cx - u // 2, cy)])
    elif k in ("missile_rack", "double_msl", "missile"):
        for sx in (-u // 2, u // 2):
            pygame.draw.polygon(s, WHITE, [(cx + sx, cy - u - 1), (cx + sx + 4, cy + 2), (cx + sx - 4, cy + 2)])
            pygame.draw.polygon(s, col, [(cx + sx - 5, cy + u), (cx + sx + 5, cy + u), (cx + sx, cy + 1)])
    elif k in ("hull_plating", "hp", "thorns"):
        ap = [(cx - u, cy - u // 2), (cx, cy - u - 1), (cx + u, cy - u // 2), (cx + u, cy + u // 2), (cx, cy + u + 1), (cx - u, cy + u // 2)]
        pygame.draw.polygon(s, col, ap, 2)
        pygame.draw.line(s, WHITE, (cx - u + 3, cy), (cx + u - 3, cy), 2)
        pygame.draw.line(s, WHITE, (cx, cy - u + 3), (cx, cy + u - 3), 2)
    elif k in ("overdrive_boost", "lightning", "sfx_volume", "bgm_volume"):
        pts = [(cx + 2, cy - u - 2), (cx - u // 2 - 2, cy + 1), (cx + 1, cy + 1), (cx - 2, cy + u + 2), (cx + u // 2 + 2, cy - 1), (cx - 1, cy - 1)]
        pygame.draw.polygon(s, WHITE, pts)
        pygame.draw.polygon(s, col, pts, 1)
    elif k in ("magnet_pro", "hud_scale", "hud_opacity"):
        pygame.draw.lines(s, col, False, [(cx - u + 2, cy - u // 2), (cx - u + 2, cy + u // 2), (cx + u - 2, cy + u // 2), (cx + u - 2, cy - u // 2)], 3)
        pygame.draw.line(s, WHITE, (cx - u + 2, cy - u + 2), (cx - u + 2, cy - u // 2), 2)
        pygame.draw.line(s, WHITE, (cx + u - 2, cy - u + 2), (cx + u - 2, cy - u // 2), 2)
    else:
        pygame.draw.polygon(s, WHITE, [(cx, cy - u), (cx + u // 2, cy - u // 2), (cx + u, cy), (cx + u // 2, cy + u // 2), (cx, cy + u), (cx - u // 2, cy + u // 2), (cx - u, cy), (cx - u // 2, cy - u // 2)], 2)
        pygame.draw.polygon(s, col, [(cx, cy - u // 2), (cx + u // 2, cy), (cx, cy + u // 2), (cx - u // 2, cy)])
    if pygame.display.get_surface() is not None:
        s = s.convert_alpha()
    _VEC_ICON_CACHE[ck] = s
    return s'''

replace_exact("perks.py", OLD_PERKS_HDR, NEW_PERKS_HDR, "def get_vector_icon(")

OLD_PERK_CIRCLE = r'''            draw_aaa_card(canvas, r, GOLD if new_syns else col, True, 16, 230)
            tt = fit_surf(f"{perk['tag']}  |  LV.{p1_perks.get(perk['id'], 0) + 1}", fonts["tiny"], col, r.width - 28); canvas.blit(tt, (r.centerx - tt.get_width() // 2, r.y + 18))
            rad = 24 + int(math.sin(pulse + idx) * 2)
            pygame.draw.circle(canvas, (18, 28, 50), (r.centerx, r.y + 84), rad + 6); pygame.draw.circle(canvas, GOLD if new_syns else col, (r.centerx, r.y + 84), rad + 6, 2)'''

NEW_PERK_CIRCLE = r'''            draw_glass_card(canvas, r, GOLD if new_syns else col, True, 16, 224)
            tt = fit_surf(f"{perk['tag']}  |  LV.{p1_perks.get(perk['id'], 0) + 1}", fonts["tiny"], col, r.width - 28); canvas.blit(tt, (r.centerx - tt.get_width() // 2, r.y + 18))
            ic_v = get_vector_icon(perk["id"], 64, GOLD if new_syns else col)
            canvas.blit(ic_v, ic_v.get_rect(center=(r.centerx, int(r.y + 84 + math.sin(pulse + idx) * 2))).topleft)'''

replace_exact("perks.py", OLD_PERK_CIRCLE, NEW_PERK_CIRCLE, 'get_vector_icon(perk["id"]')

OLD_GEN_HDR = r'''try:
    from PIL import Image
    HAS_PIL = True
    LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)
except Exception:
    Image = None
    HAS_PIL = False
    LANCZOS = None'''

NEW_GEN_HDR = r'''try:
    from PIL import Image, ImageDraw
    HAS_PIL = True
    LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)
except Exception:
    Image = ImageDraw = None
    HAS_PIL = False
    LANCZOS = None'''

replace_exact("generate_assets.py", OLD_GEN_HDR, NEW_GEN_HDR, "from PIL import Image, ImageDraw")

OLD_GEN_MAIN = r'''def main():
    for d in ("assets/ships", "assets/pets", "assets/pilots", "assets/fonts", "assets/backgrounds",
              "assets/gifs", "assets/vfx", "assets/projectiles", "assets/ui", "assets/audio"):
        os.makedirs(d, exist_ok=True)
    ships = list(dict.fromkeys((_extract_dict_keys("config.py", "SHIP_CONFIG") or ["ship_first.png"]) + ["ship_overlord.png"]))
    for fn in ships:
        p = os.path.join("assets/ships", fn)
        if not _exists(p):
            _write_png(p, 64, 64, bytes([0, 220, 255, 255]) * (64 * 64))
        else:
            _shrink_if_huge(p, 256, 256, "RGBA")
    for fn in ("drone_wingman.png", "drone_medic.png", "drone_striker.png"):
        _shrink_if_huge(os.path.join("assets/pets", fn), 192, 192, "RGBA")
    for fn in ("pilot_nova.png", "pilot_viper.png", "pilot_titan.png", "pilot_kael.png"):
        _shrink_if_huge(os.path.join("assets/pilots", fn), 256, 256, "RGB")
    for i in range(1, 8):
        bp = f"assets/backgrounds/bg{i}.png"
        if not _exists(bp) and i <= 5:
            _write_png(bp, 64, 64, bytes([8, 12, 28, 255]) * (64 * 64))
        elif _exists(bp):
            _shrink_if_huge(bp, 1440, 860, "RGB")'''

NEW_GEN_MAIN = r'''def get_ship_silhouette_polys(kind="fighter", size=128, color=(0, 225, 255)):
    s = float(size)
    r, g, b = int(color[0]), int(color[1]), int(color[2])
    dark = (max(12, r // 3), max(16, g // 3), max(28, b // 3), 255)
    mid = (max(24, int(r * 0.65)), max(28, int(g * 0.65)), max(42, int(b * 0.65)), 255)
    bright = (min(255, r + 40), min(255, g + 40), min(255, b + 40), 255)
    core = (225, 248, 255, 255)
    if kind == "boss":
        return [
            ([(0.50*s,0.06*s),(0.66*s,0.28*s),(0.94*s,0.44*s),(0.86*s,0.78*s),(0.62*s,0.74*s),(0.50*s,0.92*s),(0.38*s,0.74*s),(0.14*s,0.78*s),(0.06*s,0.44*s),(0.34*s,0.28*s)], dark),
            ([(0.34*s,0.10*s),(0.42*s,0.34*s),(0.32*s,0.52*s),(0.24*s,0.30*s)], mid),
            ([(0.66*s,0.10*s),(0.76*s,0.30*s),(0.68*s,0.52*s),(0.58*s,0.34*s)], mid),
            ([(0.50*s,0.18*s),(0.62*s,0.48*s),(0.56*s,0.82*s),(0.44*s,0.82*s),(0.38*s,0.48*s)], bright),
            ([(0.50*s,0.34*s),(0.56*s,0.48*s),(0.50*s,0.62*s),(0.44*s,0.48*s)], core),
        ]
    if kind == "drone":
        return [
            ([(0.50*s,0.10*s),(0.86*s,0.56*s),(0.64*s,0.82*s),(0.50*s,0.66*s),(0.36*s,0.82*s),(0.14*s,0.56*s)], dark),
            ([(0.50*s,0.20*s),(0.68*s,0.54*s),(0.50*s,0.72*s),(0.32*s,0.54*s)], bright),
            ([(0.50*s,0.34*s),(0.57*s,0.50*s),(0.50*s,0.60*s),(0.43*s,0.50*s)], core),
        ]
    return [
        ([(0.50*s,0.06*s),(0.64*s,0.38*s),(0.90*s,0.68*s),(0.74*s,0.84*s),(0.58*s,0.72*s),(0.50*s,0.90*s),(0.42*s,0.72*s),(0.26*s,0.84*s),(0.10*s,0.68*s),(0.36*s,0.38*s)], dark),
        ([(0.50*s,0.14*s),(0.60*s,0.46*s),(0.68*s,0.74*s),(0.50*s,0.80*s),(0.32*s,0.74*s),(0.40*s,0.46*s)], mid),
        ([(0.50*s,0.20*s),(0.56*s,0.48*s),(0.50*s,0.72*s),(0.44*s,0.48*s)], bright),
        ([(0.50*s,0.28*s),(0.54*s,0.42*s),(0.50*s,0.54*s),(0.46*s,0.42*s)], core),
    ]


def _rasterize_polys_rgba(w, h, polys):
    buf = bytearray(w * h * 4)
    for pts, col in polys:
        n = len(pts)
        ys = [p[1] for p in pts]
        y0, y1 = max(0, int(min(ys))), min(h - 1, int(max(ys)) + 1)
        for y in range(y0, y1 + 1):
            yf = y + 0.5
            xs = []
            for i in range(n):
                x1, y_a = pts[i]
                x2, y_b = pts[(i + 1) % n]
                if (y_a <= yf < y_b) or (y_b <= yf < y_a):
                    xs.append(x1 + (yf - y_a) * (x2 - x1) / (y_b - y_a))
            xs.sort()
            for j in range(0, len(xs) - 1, 2):
                xa, xb = max(0, int(xs[j])), min(w - 1, int(xs[j + 1]))
                for x in range(xa, xb + 1):
                    idx = (y * w + x) * 4
                    buf[idx], buf[idx + 1], buf[idx + 2], buf[idx + 3] = col
    return bytes(buf)


def build_fallback_rgba(kind="fighter", size=128, color=(0, 225, 255)):
    polys = get_ship_silhouette_polys(kind, size, color)
    if HAS_PIL:
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        for pts, col in polys:
            dr.polygon([(float(x), float(y)) for x, y in pts], fill=col)
        return size, size, im.tobytes()
    return size, size, _rasterize_polys_rgba(size, size, polys)


def main():
    for d in ("assets/ships", "assets/pets", "assets/pilots", "assets/fonts", "assets/backgrounds",
              "assets/gifs", "assets/vfx", "assets/projectiles", "assets/ui", "assets/audio"):
        os.makedirs(d, exist_ok=True)
    ships = list(dict.fromkeys((_extract_dict_keys("config.py", "SHIP_CONFIG") or ["ship_first.png"]) + ["ship_overlord.png"]))
    pal = [(0, 230, 255), (255, 85, 165), (70, 255, 155), (255, 210, 60), (180, 95, 255), (255, 115, 40)]
    for si, fn in enumerate(ships):
        p = os.path.join("assets/ships", fn)
        if not _exists(p):
            kind = "boss" if ("overlord" in fn or "boss" in fn) else "fighter"
            w, h, buf = build_fallback_rgba(kind, 192 if kind == "boss" else 128, pal[si % len(pal)])
            _write_png(p, w, h, buf)
            print(f"[WARN] Missing ship PNG -> generated geometric silhouette fallback: {p}")
        else:
            _shrink_if_huge(p, 256, 256, "RGBA")
    for di, fn in enumerate(("drone_wingman.png", "drone_medic.png", "drone_striker.png")):
        dp = os.path.join("assets/pets", fn)
        if not _exists(dp):
            w, h, buf = build_fallback_rgba("drone", 96, pal[di % len(pal)])
            _write_png(dp, w, h, buf)
            print(f"[WARN] Missing pet PNG -> generated geometric silhouette fallback: {dp}")
        else:
            _shrink_if_huge(dp, 192, 192, "RGBA")
    for fn in ("pilot_nova.png", "pilot_viper.png", "pilot_titan.png", "pilot_kael.png"):
        _shrink_if_huge(os.path.join("assets/pilots", fn), 256, 256, "RGB")
    for i in range(1, 8):
        bp = f"assets/backgrounds/bg{i}.png"
        if not _exists(bp) and i <= 5:
            buf = bytearray(64 * 64 * 4)
            for y in range(64):
                for x in range(64):
                    idx = (y * 64 + x) * 4
                    star = 140 if ((x * 37 + y * 91) % 97 == 0) else 0
                    buf[idx], buf[idx + 1], buf[idx + 2], buf[idx + 3] = min(255, 8 + star), min(255, 12 + y // 3 + star), min(255, 28 + y // 2 + star), 255
            _write_png(bp, 64, 64, bytes(buf))
        elif _exists(bp):
            _shrink_if_huge(bp, 1440, 860, "RGB")'''

replace_exact("generate_assets.py", OLD_GEN_MAIN, NEW_GEN_MAIN, "def get_ship_silhouette_polys(")
PYEOF

python3 -m py_compile *.py
if command -v node >/dev/null 2>&1; then
  node --check cloudflare_online/worker.js
  node --check cloudflare_worker/worker.js
fi

python3 - << 'PYEOF'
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
    def _inc_draw(s, *a, **kw):
        if isinstance(s, _Surf): s._draw_cnt += 1
    pg.Rect, pg.Surface = _Rect, _Surf
    pg.draw = types.SimpleNamespace(**{fn: _inc_draw for fn in ("rect", "circle", "line", "lines", "polygon", "arc", "ellipse")})
    pg.transform = types.SimpleNamespace(smoothscale=lambda s, sz: _Surf(sz), scale=lambda s, sz, d=None: _Surf(sz), rotate=lambda s, a: _Surf(s.get_size()), rotozoom=lambda s, a, sc: _Surf(s.get_size()))
    pg.font = types.SimpleNamespace(Font=lambda *a: types.SimpleNamespace(render=lambda *x: _Surf((40, 20)), size=lambda t: (len(t) * 10, 20)), match_font=lambda *a, **kw: None)
    pg.time = types.SimpleNamespace(get_ticks=lambda: 1000, wait=lambda ms: None, Clock=lambda: None)
    pg.display = types.SimpleNamespace(get_surface=lambda: None)
    pg.event = types.SimpleNamespace(get=lambda: [], clear=lambda: None)
    pg.mixer = types.SimpleNamespace(get_init=lambda: None, music=types.SimpleNamespace(**{k: (lambda *a: None) for k in ("load", "play", "stop", "set_volume", "get_busy", "pause", "unpause", "fadeout")}), Sound=lambda *a: types.SimpleNamespace(play=lambda *x: None, set_volume=lambda *x: None))
    pg.image = types.SimpleNamespace(fromstring=lambda *a: _Surf(a[1]), load=lambda *a: _Surf((64, 64)))
    pg.error = RuntimeError
    sys.modules["pygame"] = pg
    pygame = pg

import ui_kit
import perks
import generate_assets

canv = pygame.Surface((1280, 720))
r1 = pygame.Rect(10, 10, 200, 80)
r2 = pygame.Rect(20, 20, 200, 80)
r3 = pygame.Rect(20, 20, 240, 90)
ui_kit._GLASS_CACHE.clear()
ui_kit.draw_glass_panel(canv, r1, accent=(0, 245, 255), radius=12, alpha=160, border_alpha=200)
k1 = next(iter(ui_kit._GLASS_CACHE))
s_before = ui_kit._GLASS_CACHE[k1]
ui_kit.draw_glass_panel(canv, r2, accent=(0, 245, 255), radius=12, alpha=160, border_alpha=200)
assert ui_kit._GLASS_CACHE[k1] is s_before and len(ui_kit._GLASS_CACHE) == 1
ui_kit.draw_glass_panel(canv, r3, accent=(255, 200, 50), radius=14, alpha=180, border_alpha=220)
assert len(ui_kit._GLASS_CACHE) == 2
sv_h = ui_kit.ScrollView(pygame.Rect(0, 0, 400, 100), horiz=True)
sv_h.set_content_size(1200)
assert sv_h.max_scroll == 800.0
print("[PASS] ui_kit.draw_glass_panel caching + P2B ScrollView intact")

perks._VEC_ICON_CACHE.clear()
for p in perks.PERK_POOL:
    ic_a = perks.get_vector_icon(p["id"], 64, p["color"])
    ic_b = perks.get_vector_icon(p["id"], 64, p["color"])
    assert ic_a is ic_b
    if not has_real_pygame:
        assert ic_a._draw_cnt >= 4
print("[PASS] perks.get_vector_icon deterministic & multi-primitive")

fw, fh, fbuf = generate_assets.build_fallback_rgba("fighter", 96, (0, 230, 255))
bw, bh, bbuf = generate_assets.build_fallback_rgba("boss", 128, (255, 60, 85))
assert fw == 96 and fh == 96 and bw == 128 and bh == 128
assert sum(fbuf[3::4]) > 10000 and sum(bbuf[3::4]) > 20000 and fbuf != bbuf
sw_r, sh_r, rbuf = generate_assets.size if hasattr(generate_assets, "size") else 64, 64, generate_assets._rasterize_polys_rgba(64, 64, generate_assets.get_ship_silhouette_polys("fighter", 64))
assert len(rbuf) == 64 * 64 * 4 and sum(rbuf[3::4]) > 4000
print("[PASS] generate_assets layered geometric fighter/boss silhouettes")
if not has_real_pygame:
    print("[SKIP] needs pygame for real SDL2 translucent pixel verification")
PYEOF

trap - ERR
echo "[DONE] upgrade_p4a_1_kit_icons.sh completed."