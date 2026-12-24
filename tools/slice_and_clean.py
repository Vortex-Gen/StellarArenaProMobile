import os, shutil
from collections import deque
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)

def _backup_once(path):
    if not os.path.isfile(path): return
    bkp = os.path.join("assets", "_backup_raw", os.path.relpath(path, "assets"))
    if not os.path.exists(bkp):
        os.makedirs(os.path.dirname(bkp), exist_ok=True); shutil.copy2(path, bkp)

def _clean_holes(im, thresh=13, min_frac=0.007):
    w, h = im.size; px = im.load(); vis = bytearray(w * h); min_c = max(24, int(w * h * min_frac))
    for y in range(h):
        for x in range(w):
            idx = y * w + x
            if vis[idx] or px[x, y][3] <= 20 or max(px[x, y][:3]) > thresh: continue
            q, comp, edge = deque([(x, y)]), [], False; vis[idx] = 1
            while q:
                cx, cy = q.popleft(); comp.append((cx, cy))
                if cx in (0, w - 1) or cy in (0, h - 1): edge = True
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        ni = ny * w + nx
                        if not vis[ni] and px[nx, ny][3] > 20 and max(px[nx, ny][:3]) <= thresh:
                            vis[ni] = 1; q.append((nx, ny))
            if not edge and len(comp) >= min_c:
                for cx, cy in comp: px[cx, cy] = (*px[cx, cy][:3], 0)

def _remove_bg_flood(im, bg_thresh=22, feather=26):
    im = im.convert("RGBA"); w, h = im.size; px = im.load()
    white = all(min(px[cx, cy][:3]) > 215 for cx, cy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)))
    is_bg = lambda r, g, b, a: a < 20 or ((min(r, g, b) > 212) if white else (max(r, g, b) <= bg_thresh))
    vis, q = bytearray(w * h), deque()
    for x in range(w):
        for y in (0, h - 1):
            if is_bg(*px[x, y]): vis[y * w + x] = 1; q.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            if not vis[y * w + x] and is_bg(*px[x, y]): vis[y * w + x] = 1; q.append((x, y))
    while q:
        x, y = q.popleft(); px[x, y] = (*px[x, y][:3], 0)
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h and not vis[ny * w + nx] and is_bg(*px[nx, ny]):
                vis[ny * w + nx] = 1; q.append((nx, ny))
    if not white:
        _clean_holes(im, thresh=max(10, bg_thresh // 2))
        hi = bg_thresh + feather
        for y in range(1, h - 1):
            for x in range(1, w - 1):
                r, g, b, a = px[x, y]; v = max(r, g, b)
                if a > 0 and v < hi and any(px[nx, ny][3] == 0 for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))):
                    px[x, y] = (r, g, b, max(0, min(255, int(a * max(0.0, (v - bg_thresh * 0.45) / float(hi))))))
    return im

def _remove_bg_glow(im, floor=12, gamma=0.80):
    im = im.convert("RGBA"); w, h = im.size; px = im.load()
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]; v = max(r, g, b)
            if a < 10 or v <= floor: px[x, y] = (0, 0, 0, 0)
            else:
                na = int(min(255, (((v - floor) / float(255 - floor)) ** gamma) * 255.0) * (a / 255.0))
                bs = min(2.2, 255.0 / max(1, v))
                px[x, y] = (min(255, int(r * bs)), min(255, int(g * bs)), min(255, int(b * bs)), na)
    return im

def _trim_pad(im, target_size):
    bbox = im.getbbox()
    if bbox: im = im.crop(bbox)
    tw, th = target_size if isinstance(target_size, tuple) else (target_size, target_size)
    pad = 4 if max(tw, th) <= 128 else 6
    im.thumbnail((max(8, tw - pad * 2), max(8, th - pad * 2)), LANCZOS)
    out = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    out.paste(im, ((tw - im.width) // 2, (th - im.height) // 2)); return out

def _grid_boxes(im, count):
    w, h = im.size; cols, rows = (2, 2) if count == 4 else ((4, 2) if w > h * 1.15 else (2, 4))
    cw, ch = w / float(cols), h / float(rows)
    return [(int(c * cw), int(r * ch), int((c + 1) * cw), int((r + 1) * ch)) for r in range(rows) for c in range(cols)][:count]

def _find_islands(im, bg_thresh=26):
    w, h = im.size; sc = min(1.0, 360.0 / float(max(w, h))); pw, ph = max(32, int(w * sc)), max(32, int(h * sc))
    px = im.convert("RGBA").resize((pw, ph), LANCZOS).load()
    dil = [[0] * pw for _ in range(ph)]
    for y in range(ph):
        for x in range(pw):
            if px[x, y][3] > 20 and max(px[x, y][:3]) > bg_thresh:
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        if 0 <= x + dx < pw and 0 <= y + dy < ph: dil[y + dy][x + dx] = 1
    vis, boxes, min_c = [[0] * pw for _ in range(ph)], [], max(12, int(pw * ph * 0.0025))
    for y in range(ph):
        for x in range(pw):
            if dil[y][x] and not vis[y][x]:
                q, x0, x1, y0, y1, cnt = deque([(x, y)]), x, x, y, y, 0; vis[y][x] = 1
                while q:
                    cx, cy = q.popleft(); cnt += 1; x0, x1, y0, y1 = min(x0, cx), max(x1, cx), min(y0, cy), max(y1, cy)
                    for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                        if 0 <= nx < pw and 0 <= ny < ph and dil[ny][nx] and not vis[ny][nx]: vis[ny][nx] = 1; q.append((nx, ny))
                if cnt >= min_c:
                    sx, sy = w / float(pw), h / float(ph)
                    boxes.append((max(0, int((x0 - 2) * sx)), max(0, int((y0 - 2) * sy)), min(w, int((x1 + 3) * sx)), min(h, int((y1 + 3) * sy))))
    boxes.sort(key=lambda b: (b[1] + b[3]) * 0.5); rows = []
    for b in boxes:
        cy = (b[1] + b[3]) * 0.5
        if not rows or abs(cy - rows[-1][0]) > h * 0.13: rows.append([cy, [b]])
        else: rows[-1][1].append(b)
    return [b for _, rb in rows for b in sorted(rb, key=lambda x: x[0])]

def _save_png(im, out_path):
    os.makedirs(os.path.dirname(out_path), exist_ok=True); im.save(out_path, format="PNG", optimize=True)

def process_sheet(sheet_name, targets, force_grid=False, bg_thresh=22, feather=26):
    src = os.path.join("assets", "raw_sheets", sheet_name)
    if not os.path.isfile(src): print(f"[SKIP] Missing: {src}"); return
    with Image.open(src) as raw: im = raw.convert("RGBA")
    boxes = _grid_boxes(im, len(targets)) if force_grid else _find_islands(im)
    if not force_grid and len(boxes) != len(targets) and len(targets) in (4, 8): boxes = _grid_boxes(im, len(targets))
    for (out_rel, mode, size), box in zip(targets, boxes):
        crop = im.crop(box)
        cleaned = _remove_bg_glow(crop) if mode == "glow" else _remove_bg_flood(crop, bg_thresh, feather)
        final = ImageEnhance.Sharpness(_trim_pad(cleaned, size)).enhance(1.12)
        _save_png(final, os.path.join("assets", out_rel)); print(f"[OK] assets/{out_rel}")

def process_single(rel_path, mode, size):
    path = os.path.join("assets", rel_path)
    if not os.path.isfile(path): return
    _backup_once(path)
    with Image.open(path) as raw:
        if mode == "bg":
            w, h = raw.size; tw, th = size; sc = max(tw / float(w), th / float(h))
            rs = raw.convert("RGB").resize((max(tw, int(w * sc)), max(th, int(h * sc))), LANCZOS)
            ox, oy = (rs.width - tw) // 2, (rs.height - th) // 2
            rs.crop((ox, oy, ox + tw, oy + th)).save(path, format="PNG", optimize=True); return
        _save_png(_trim_pad(_remove_bg_glow(raw) if mode == "glow" else _remove_bg_flood(raw), size), path)

def ensure_extras():
    rec, cyb = os.path.join("assets", "ui", "crate_recon.png"), os.path.join("assets", "ui", "crate_cyber.png")
    if os.path.isfile(rec) and not os.path.isfile(cyb):
        with Image.open(rec) as im:
            r, g, b, a = im.convert("RGBA").split()
            _save_png(Image.merge("RGBA", (ImageEnhance.Brightness(r).enhance(1.35), ImageEnhance.Brightness(g).enhance(0.55), ImageEnhance.Brightness(b).enhance(1.45), a)), cyb)
    for fn, kind, col in (("ui_sfx_icon.png", "sfx", (0, 245, 255, 255)), ("ui_bgm_icon.png", "bgm", (255, 208, 60, 255))):
        p = os.path.join("assets", "ui", fn)
        if os.path.isfile(p): continue
        im = Image.new("RGBA", (256, 256), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        if kind == "sfx":
            d.polygon([(46, 98), (94, 98), (144, 52), (144, 204), (94, 158), (46, 158)], fill=col)
            d.arc((126, 82, 186, 174), -52, 52, fill=col, width=14); d.arc((148, 54, 222, 202), -52, 52, fill=(242, 246, 255, 230), width=14)
        else:
            d.ellipse((46, 148, 102, 198), fill=col); d.ellipse((146, 132, 202, 182), fill=col)
            d.rectangle((90, 62, 104, 172), fill=col); d.rectangle((190, 46, 204, 156), fill=col); d.polygon([(90, 62), (204, 46), (204, 72), (90, 88)], fill=(255, 245, 180, 255))
        _save_png(Image.alpha_composite(im.filter(ImageFilter.GaussianBlur(6)), im).resize((96, 96), LANCZOS), p)

def main():
    process_sheet("chips_pack_v2.png", [(f"ui/chip_{k}.png", "flood", 128) for k in ("ricochet", "lightning", "vampire", "thorns", "double_msl", "magnet_pro", "overclock", "phoenix")], True, 16, 28)
    process_sheet("aaa_ui_pack.png", [(f"ui/{k}.png", "flood", 128) for k in ("nav_armory", "nav_store", "nav_missions", "nav_records", "nav_settings", "nav_lan", "ui_tap_hand", "ui_crown_victory")], True, 16, 28)
    process_sheet("aaa_stage_pack.png", [("ui/pad_squad.png", "flood", (320, 220)), ("ui/ui_star_on.png", "flood", 128), ("ui/ui_star_off.png", "flood", 128), ("ui/ui_daily_megapack.png", "flood", 192)], True, 14, 30)
    process_sheet("proj_pack.png", [(f"projectiles/proj_{k}.png", "glow", 96) for k in ("plasma", "missile", "katana", "flak")])
    process_sheet("extra_pack.png", [("ui/icon_shard.png", "flood", 96), ("ui/icon_core.png", "flood", 96), ("ui/hazard_mine.png", "flood", 96), ("vfx/vfx_wormhole.png", "glow", 192)])
    process_sheet("killstreak_pack.png", [(f"ui/ks_{k}.png", "flood", 128) for k in ("double", "triple", "godlike", "hypernova")])
    process_sheet("pu_pack.png", [(f"ui/pu_{k}.png", "flood", 96) for k in ("shield", "repair", "overdrive", "missile", "drone", "chrono", "magnet", "nuke")])
    process_sheet("ranks_pack.png", [(f"ui/rank_{i}_{k}.png", "flood", 128) for i, k in enumerate(("bronze", "silver", "gold", "platinum", "diamond", "ace", "conqueror"), 1)])
    for rel, mode, sz in [("ships/boss_leviathan.png", "flood", 256), ("ships/boss_void_emperor.png", "flood", 256), ("ui/pedestal_holo.png", "glow", (320, 220)), ("ui/boss_skull.png", "flood", 160), ("ui/crate_recon.png", "flood", 192), ("vfx/vfx_vortex.png", "glow", 256), ("vfx/vfx_explosion.png", "glow", 256), ("vfx/vfx_shield.png", "glow", 256), ("vfx/vfx_emp.png", "glow", 256), ("vfx/vfx_beam.png", "glow", (512, 128)), ("backgrounds/lobby_bridge.png", "bg", (1280, 720))]:
        process_single(rel, mode, sz)
    ensure_extras(); print("[DONE] All sprites sliced, cleaned & optimized!")

if __name__ == "__main__": main()
