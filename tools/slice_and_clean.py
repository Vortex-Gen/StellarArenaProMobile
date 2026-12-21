import os
import shutil
from collections import deque
from PIL import Image, ImageEnhance

LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)


def _backup_once(path):
    if not os.path.isfile(path):
        return
    rel = os.path.relpath(path, "assets")
    bkp = os.path.join("assets", "_backup_raw", rel)
    if not os.path.exists(bkp):
        os.makedirs(os.path.dirname(bkp), exist_ok=True)
        shutil.copy2(path, bkp)


def _remove_bg_flood(im, bg_thresh=30, feather=18):
    im = im.convert("RGBA")
    w, h = im.size
    px = im.load()
    corners = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
    white_bg = all(min(px[cx, cy][:3]) > 215 for cx, cy in corners)
    def is_bg(r, g, b, a):
        if a < 20:
            return True
        return (min(r, g, b) > 212) if white_bg else (max(r, g, b) <= bg_thresh)

    vis = bytearray(w * h)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            if is_bg(*px[x, y]):
                vis[y * w + x] = 1
                q.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            if not vis[y * w + x] and is_bg(*px[x, y]):
                vis[y * w + x] = 1
                q.append((x, y))
    while q:
        x, y = q.popleft()
        r, g, b, _ = px[x, y]
        px[x, y] = (r, g, b, 0)
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h and not vis[ny * w + nx]:
                if is_bg(*px[nx, ny]):
                    vis[ny * w + nx] = 1
                    q.append((nx, ny))
    if not white_bg and feather > 0:
        hi = bg_thresh + feather
        for y in range(1, h - 1):
            for x in range(1, w - 1):
                r, g, b, a = px[x, y]
                if a > 0 and max(r, g, b) < hi:
                    if any(px[nx, ny][3] == 0 for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))):
                        na = int(a * max(0.0, (max(r, g, b) - bg_thresh * 0.5) / float(hi)))
                        px[x, y] = (r, g, b, max(0, min(255, na)))
    return im


def _remove_bg_glow(im, floor=12, gamma=0.80):
    im = im.convert("RGBA")
    w, h = im.size
    px = im.load()
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            v = max(r, g, b)
            if a < 10 or v <= floor:
                px[x, y] = (0, 0, 0, 0)
            else:
                t = (v - floor) / float(255 - floor)
                na = int(min(255, (t ** gamma) * 255.0) * (a / 255.0))
                boost = min(2.2, 255.0 / max(1, v))
                px[x, y] = (min(255, int(r * boost)), min(255, int(g * boost)), min(255, int(b * boost)), na)
    return im


def _trim_pad(im, target_size, keep_aspect=False):
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    tw, th = target_size if isinstance(target_size, tuple) else (target_size, target_size)
    pad = 6
    im.thumbnail((max(8, tw - pad * 2), max(8, th - pad * 2)), LANCZOS)
    if keep_aspect:
        return im
    out = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    out.paste(im, ((tw - im.width) // 2, (th - im.height) // 2))
    return out


def _find_islands(im, bg_thresh=26, min_ratio=0.0025):
    w, h = im.size
    sc = min(1.0, 360.0 / float(max(w, h)))
    pw, ph = max(32, int(w * sc)), max(32, int(h * sc))
    sm = im.convert("RGBA").resize((pw, ph), LANCZOS)
    px = sm.load()
    mask = [[1 if (px[x, y][3] > 20 and max(px[x, y][:3]) > bg_thresh) else 0 for x in range(pw)] for y in range(ph)]
    dil = [[0] * pw for _ in range(ph)]
    for y in range(ph):
        for x in range(pw):
            if mask[y][x]:
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        nx, ny = x + dx, y + dy
                        if 0 <= nx < pw and 0 <= ny < ph:
                            dil[ny][nx] = 1
    vis = [[0] * pw for _ in range(ph)]
    boxes = []
    min_cnt = max(12, int(pw * ph * min_ratio))
    for y in range(ph):
        for x in range(pw):
            if dil[y][x] and not vis[y][x]:
                q = deque([(x, y)])
                vis[y][x] = 1
                x0 = x1 = x
                y0 = y1 = y
                cnt = 0
                while q:
                    cx, cy = q.popleft()
                    cnt += 1
                    x0, x1 = min(x0, cx), max(x1, cx)
                    y0, y1 = min(y0, cy), max(y1, cy)
                    for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                        if 0 <= nx < pw and 0 <= ny < ph and dil[ny][nx] and not vis[ny][nx]:
                            vis[ny][nx] = 1
                            q.append((nx, ny))
                if cnt >= min_cnt:
                    sx, sy = w / float(pw), h / float(ph)
                    boxes.append((max(0, int((x0 - 2) * sx)), max(0, int((y0 - 2) * sy)),
                                  min(w, int((x1 + 3) * sx)), min(h, int((y1 + 3) * sy))))
    boxes.sort(key=lambda b: (b[1] + b[3]) * 0.5)
    rows, tol = [], h * 0.13
    for b in boxes:
        cy = (b[1] + b[3]) * 0.5
        if not rows or abs(cy - rows[-1][0]) > tol:
            rows.append([cy, [b]])
        else:
            rows[-1][1].append(b)
    ordered = []
    for _, rb in rows:
        rb.sort(key=lambda b: b[0])
        ordered.extend(rb)
    return ordered


def _grid_boxes(im, count):
    w, h = im.size
    if count == 4:
        cols, rows = 2, 2
    elif count == 8:
        cols, rows = (4, 2) if w > h * 1.15 else (2, 4)
    else:
        cols, rows = 4, 2
    cw, ch = w / float(cols), h / float(rows)
    out = []
    for r in range(rows):
        for c in range(cols):
            if len(out) < count:
                out.append((int(c * cw), int(r * ch), int((c + 1) * cw), int((r + 1) * ch)))
    return out


def _save_png(im, out_path):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    im.save(out_path, format="PNG", optimize=True)


def process_sheet(sheet_name, targets):
    src = os.path.join("assets", "raw_sheets", sheet_name)
    if not os.path.isfile(src):
        print(f"[SKIP] Missing raw sheet: {src}")
        return
    with Image.open(src) as raw:
        im = raw.convert("RGBA")
    boxes = _find_islands(im)
    print(f"[SHEET] {sheet_name}: detected {len(boxes)} islands (expected {len(targets)})")
    if len(boxes) != len(targets) and len(targets) in (4, 8):
        print(f"  -> Using clean {len(targets)}-cell grid fallback for {sheet_name}")
        boxes = _grid_boxes(im, len(targets))
    for i, (out_rel, mode, size) in enumerate(targets):
        if i >= len(boxes):
            break
        crop = im.crop(boxes[i])
        cleaned = _remove_bg_glow(crop) if mode == "glow" else _remove_bg_flood(crop)
        final = _trim_pad(cleaned, size)
        _save_png(final, os.path.join("assets", out_rel))
        print(f"  [OK] -> assets/{out_rel} ({final.size[0]}x{final.size[1]})")


def process_single(rel_path, mode, size, backup=True):
    path = os.path.join("assets", rel_path)
    if not os.path.isfile(path):
        print(f"[SKIP] Missing: {path}")
        return
    if backup:
        _backup_once(path)
    with Image.open(path) as raw:
        if mode == "bg":
            w, h = raw.size
            tw, th = size
            sc = max(tw / float(w), th / float(h))
            rs = raw.convert("RGB").resize((max(tw, int(w * sc)), max(th, int(h * sc))), LANCZOS)
            ox, oy = (rs.width - tw) // 2, (rs.height - th) // 2
            final = rs.crop((ox, oy, ox + tw, oy + th))
            final.save(path, format="PNG", optimize=True)
            print(f"[OK BG] {rel_path} ({final.size[0]}x{final.size[1]})")
            return
        cleaned = _remove_bg_glow(raw) if mode == "glow" else _remove_bg_flood(raw)
        final = _trim_pad(cleaned, size)
        _save_png(final, path)
        print(f"[OK] {rel_path} ({final.size[0]}x{final.size[1]})")


def ensure_cyber_crate():
    rec = os.path.join("assets", "ui", "crate_recon.png")
    cyb = os.path.join("assets", "ui", "crate_cyber.png")
    if os.path.isfile(rec) and not os.path.isfile(cyb):
        with Image.open(rec) as im:
            im = im.convert("RGBA")
            r, g, b, a = im.split()
            r = ImageEnhance.Brightness(r).enhance(1.35)
            g = ImageEnhance.Brightness(g).enhance(0.55)
            b = ImageEnhance.Brightness(b).enhance(1.45)
            out = Image.merge("RGBA", (r, g, b, a))
            _save_png(out, cyb)
            print("[OK] Auto-generated assets/ui/crate_cyber.png from crate_recon.png")


def main():
    process_sheet("proj_pack.png", [
        ("projectiles/proj_plasma.png", "glow", 96),
        ("projectiles/proj_missile.png", "glow", 96),
        ("projectiles/proj_katana.png", "glow", 96),
        ("projectiles/proj_flak.png", "glow", 96),
    ])
    process_sheet("extra_pack.png", [
        ("ui/icon_shard.png", "flood", 96),
        ("ui/icon_core.png", "flood", 96),
        ("ui/hazard_mine.png", "flood", 96),
        ("vfx/vfx_wormhole.png", "glow", 192),
    ])
    process_sheet("killstreak_pack.png", [
        ("ui/ks_double.png", "flood", 128),
        ("ui/ks_triple.png", "flood", 128),
        ("ui/ks_godlike.png", "flood", 128),
        ("ui/ks_hypernova.png", "flood", 128),
    ])
    process_sheet("pu_pack.png", [
        ("ui/pu_shield.png", "flood", 96), ("ui/pu_repair.png", "flood", 96),
        ("ui/pu_overdrive.png", "flood", 96), ("ui/pu_missile.png", "flood", 96),
        ("ui/pu_drone.png", "flood", 96), ("ui/pu_chrono.png", "flood", 96),
        ("ui/pu_magnet.png", "flood", 96), ("ui/pu_nuke.png", "flood", 96),
    ])
    process_sheet("chips_pack.png", [
        ("ui/chip_ricochet.png", "flood", 112), ("ui/chip_lightning.png", "flood", 112),
        ("ui/chip_vampire.png", "flood", 112), ("ui/chip_thorns.png", "flood", 112),
        ("ui/chip_double_msl.png", "flood", 112), ("ui/chip_magnet_pro.png", "flood", 112),
        ("ui/chip_overclock.png", "flood", 112), ("ui/chip_phoenix.png", "flood", 112),
    ])
    process_sheet("ranks_pack.png", [
        ("ui/rank_1_bronze.png", "flood", 128), ("ui/rank_2_silver.png", "flood", 128),
        ("ui/rank_3_gold.png", "flood", 128), ("ui/rank_4_platinum.png", "flood", 128),
        ("ui/rank_5_diamond.png", "flood", 128), ("ui/rank_6_ace.png", "flood", 128),
        ("ui/rank_7_conqueror.png", "flood", 128),
    ])
    for rel, mode, sz in [
        ("ships/boss_leviathan.png", "flood", 256), ("ships/boss_void_emperor.png", "flood", 256),
        ("ui/pedestal_holo.png", "glow", (320, 220)), ("ui/boss_skull.png", "flood", 160),
        ("ui/crate_recon.png", "flood", 192), ("vfx/vfx_vortex.png", "glow", 256),
        ("vfx/vfx_explosion.png", "glow", 256), ("vfx/vfx_shield.png", "glow", 256),
        ("vfx/vfx_emp.png", "glow", 256), ("vfx/vfx_beam.png", "glow", (512, 128)),
        ("backgrounds/lobby_bridge.png", "bg", (1280, 720)),
    ]:
        process_single(rel, mode, sz)
    ensure_cyber_crate()
    print("[DONE] All sprites sliced, cleaned & optimized!")


if __name__ == "__main__":
    main()
