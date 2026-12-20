import ast
import math
import os
import shutil
import struct
import zlib

try:
    from PIL import Image, ImageDraw
    HAS_PIL = True
    LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)
except Exception:
    Image = ImageDraw = None
    HAS_PIL = False
    LANCZOS = None


def _exists(path):
    return os.path.isfile(path) and os.path.getsize(path) > 0


def _write_png(path, w, h, buf):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = bytearray()
    for y in range(h):
        raw.append(0); raw.extend(buf[y * w * 4:(y + 1) * w * 4])
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


def _is_placeholder(path):
    if not _exists(path): return True
    if not HAS_PIL: return os.path.getsize(path) < 700
    try:
        with Image.open(path) as im:
            sm = im.convert("RGBA").resize((24, 24))
            cols = {(r // 16, g // 16, b // 16) for r, g, b, a in sm.getdata() if a > 25}
            return len(cols) <= 4
    except Exception:
        return True


def _shrink_png_if_huge(path, max_w, max_h, mode="RGBA"):
    if not HAS_PIL or not _exists(path): return
    try:
        with Image.open(path) as im:
            if im.width <= max_w and im.height <= max_h and os.path.getsize(path) <= 450_000: return
            out = im.convert(mode); out.thumbnail((max_w, max_h), LANCZOS); out.save(path, format="PNG", optimize=True)
    except Exception: pass


def _sym_poly(d, pts, fill, outline=None, w=2, cx=128):
    d.polygon(pts, fill=fill, outline=outline)
    mir = [(2 * cx - x, y) for x, y in pts]
    d.polygon(mir, fill=fill, outline=outline)


def _draw_aaa_ship(path, fn):
    if not HAS_PIL: _write_png(path, 64, 64, bytes([0, 220, 255, 255]) * (64 * 64)); return
    im = Image.new("RGBA", (256, 256), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    styles = {
        "ship_ronin.png":    ((34, 40, 58),  (255, 65, 105), (0, 245, 255), "katana"),
        "ship_hive.png":     ((24, 52, 42),  (40, 235, 130), (180, 255, 90), "hive"),
        "ship_tesla.png":    ((24, 42, 72),  (45, 185, 255), (255, 240, 90), "tesla"),
        "ship_prism.png":    ((54, 46, 26),  (255, 205, 55), (0, 245, 255), "prism"),
        "ship_chrono.png":   ((42, 24, 68),  (210, 95, 255), (0, 245, 255), "chrono"),
        "ship_vortex.png":   ((22, 26, 62),  (0, 235, 255),  (255, 55, 185), "vortex"),
        "ship_overlord.png": ((56, 18, 28),  (255, 50, 75),  (255, 195, 45), "boss"),
    }
    base, acc, glow, kind = styles.get(fn, ((32, 44, 68), (0, 225, 255), (255, 200, 60), "vortex"))
    dk = (max(8, base[0] - 16), max(8, base[1] - 16), max(12, base[2] - 18), 255)
    bd, ac, gl = (*base, 255), (*acc, 255), (*glow, 255)
    if kind == "chrono":
        d.ellipse([36, 48, 220, 232], outline=ac, width=10); d.ellipse([48, 60, 208, 220], outline=gl, width=3)
    if kind == "boss":
        _sym_poly(d, [(128, 18), (62, 74), (24, 152), (48, 212), (96, 192), (128, 216)], dk, ac)
        _sym_poly(d, [(128, 34), (82, 86), (54, 156), (92, 180), (128, 196)], bd, ac)
        for px in (54, 202):
            d.ellipse([px - 18, 118, px + 18, 154], fill=ac, outline=gl, width=3)
    elif kind == "tesla":
        _sym_poly(d, [(96, 18), (82, 92), (34, 162), (56, 208), (108, 184), (128, 202)], dk, ac)
        _sym_poly(d, [(100, 32), (92, 114), (66, 174), (112, 176), (128, 188)], bd, gl)
        d.line([(96, 36), (128, 62), (160, 36)], fill=gl, width=4)
    elif kind == "prism":
        d.polygon([(128, 14), (222, 128), (174, 218), (128, 196), (82, 218), (34, 128)], fill=dk, outline=ac)
        d.polygon([(128, 34), (192, 128), (156, 194), (128, 180), (100, 194), (64, 128)], fill=bd, outline=gl)
    elif kind == "hive":
        _sym_poly(d, [(128, 24), (86, 66), (30, 120), (38, 196), (84, 214), (128, 196)], dk, ac)
        _sym_poly(d, [(128, 42), (96, 80), (54, 134), (78, 188), (128, 182)], bd, gl)
    else:
        _sym_poly(d, [(128, 16), (98, 78), (28, 142), (34, 204), (86, 176), (110, 214), (128, 200)], dk, ac)
        _sym_poly(d, [(128, 32), (104, 88), (56, 146), (86, 172), (128, 188)], bd, ac)
        _sym_poly(d, [(72, 118), (44, 92), (48, 152)], ac, gl)
    d.polygon([(128, 52), (144, 98), (128, 136), (112, 98)], fill=gl, outline=(255, 255, 255, 230))
    d.ellipse([114, 142, 142, 170], fill=ac, outline=(255, 255, 255, 220), width=3)
    for tx in (104, 152):
        d.rectangle([tx - 8, 196, tx + 8, 222], fill=(22, 26, 38, 255), outline=ac, width=2)
        d.polygon([(tx - 6, 222), (tx + 6, 222), (tx, 244)], fill=gl)
    im.save(path, format="PNG", optimize=True)


def _draw_aaa_drone(path, fn):
    if not HAS_PIL: _write_png(path, 64, 64, bytes([80, 255, 190, 255]) * (64 * 64)); return
    im = Image.new("RGBA", (192, 192), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    cols = {"drone_wingman.png": ((26, 48, 76), (0, 235, 255), (255, 255, 255)),
            "drone_medic.png":   ((22, 58, 46), (0, 255, 145), (230, 255, 240)),
            "drone_striker.png": ((58, 34, 22), (255, 200, 45), (255, 65, 85))}
    base, acc, hi = cols.get(fn, ((26, 48, 76), (0, 235, 255), (255, 255, 255)))
    bd, ac, hc = (*base, 255), (*acc, 255), (*hi, 255)
    d.ellipse([24, 24, 168, 168], outline=(*acc, 110), width=4)
    _sym_poly(d, [(96, 24), (58, 60), (26, 108), (52, 146), (96, 134)], (16, 24, 42, 255), ac, cx=96)
    d.polygon([(96, 36), (138, 92), (122, 142), (70, 142), (54, 92)], fill=bd, outline=ac)
    for bx in (50, 142):
        d.rectangle([bx - 6, 44, bx + 6, 98], fill=ac, outline=hc, width=2)
    d.ellipse([72, 68, 120, 116], fill=(12, 18, 32, 255), outline=ac, width=3)
    if "medic" in fn:
        d.rectangle([90, 78, 102, 106], fill=ac); d.rectangle([82, 86, 110, 98], fill=ac)
    else:
        d.ellipse([82, 78, 110, 106], fill=ac); d.ellipse([90, 86, 102, 98], fill=hc)
    d.polygon([(86, 142), (106, 142), (96, 174)], fill=hc)
    im.save(path, format="PNG", optimize=True)


def _draw_aaa_pilot(path, fn):
    if not HAS_PIL: _write_png(path, 64, 64, bytes([120, 160, 255, 255]) * (64 * 64)); return
    im = Image.new("RGBA", (256, 256), (12, 18, 36, 255)); d = ImageDraw.Draw(im)
    styles = {"pilot_nova.png":  ((26, 48, 86), (0, 240, 255), (255, 210, 70)),
              "pilot_viper.png": ((52, 20, 34), (255, 55, 90), (255, 190, 60)),
              "pilot_titan.png": ((46, 44, 38), (255, 200, 50), (0, 235, 255)),
              "pilot_kael.png":  ((40, 22, 66), (195, 90, 255), (0, 245, 255))}
    bg, pri, sec = styles.get(fn, ((26, 48, 86), (0, 240, 255), (255, 210, 70)))
    for i in range(6):
        r = 124 - i * 16; d.ellipse([128 - r, 128 - r, 128 + r, 128 + r], fill=(bg[0] + i * 4, bg[1] + i * 4, bg[2] + i * 5, 255))
    d.polygon([(24, 256), (52, 182), (98, 166), (158, 166), (204, 182), (232, 256)], fill=(22, 28, 46, 255), outline=(*pri, 255))
    d.polygon([(78, 174), (178, 174), (160, 230), (96, 230)], fill=(14, 20, 34, 255), outline=(*sec, 255))
    d.ellipse([66, 42, 190, 176], fill=(30, 38, 60, 255), outline=(*pri, 255), width=4)
    d.polygon([(118, 36), (138, 36), (134, 86), (122, 86)], fill=(*sec, 255))
    if "kael" in fn:
        d.polygon([(80, 94), (118, 108), (86, 118)], fill=(*sec, 255))
        d.polygon([(176, 94), (138, 108), (170, 118)], fill=(*sec, 255))
    elif "viper" in fn:
        d.polygon([(76, 88), (128, 116), (180, 88), (168, 124), (128, 138), (88, 124)], fill=(*pri, 255), outline=(255, 255, 255, 230))
    else:
        d.polygon([(76, 86), (180, 86), (172, 128), (128, 138), (84, 128)], fill=(*pri, 255), outline=(255, 255, 255, 230))
        d.line([(90, 96), (156, 96)], fill=(255, 255, 255, 210), width=4)
    d.polygon([(104, 146), (152, 146), (144, 172), (112, 172)], fill=(18, 22, 34, 255), outline=(*pri, 255))
    d.line([(56, 86), (56, 136)], fill=(*sec, 255), width=6); d.line([(200, 86), (200, 136)], fill=(*sec, 255), width=6)
    im.save(path, format="PNG", optimize=True)


def _extract_dict_keys(cfg_path, dict_name):
    keys = []
    try:
        tree = ast.parse(open(cfg_path, "r", encoding="utf-8").read())
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == dict_name for t in node.targets) and isinstance(node.value, ast.Dict):
                for k in node.value.keys:
                    if isinstance(k, ast.Constant) and isinstance(k.value, str): keys.append(k.value)
    except Exception: pass
    return keys


def main():
    for d in ("assets/ships", "assets/pets", "assets/pilots", "assets/fonts", "assets/backgrounds", "assets/gifs"):
        os.makedirs(d, exist_ok=True)
    ships = list(dict.fromkeys((_extract_dict_keys("config.py", "SHIP_CONFIG") or ["ship_first.png"]) + ["ship_overlord.png", "ship_vortex.png"]))
    for fn in ships:
        p = os.path.join("assets/ships", fn)
        if _is_placeholder(p): _draw_aaa_ship(p, fn); print(f"[UPGRADED SHIP] {p}")
        else: _shrink_png_if_huge(p, 256, 256, "RGBA")
    for fn in ("drone_wingman.png", "drone_medic.png", "drone_striker.png"):
        p = os.path.join("assets/pets", fn)
        if _is_placeholder(p): _draw_aaa_drone(p, fn); print(f"[UPGRADED DRONE] {p}")
        else: _shrink_png_if_huge(p, 192, 192, "RGBA")
    for fn in ("pilot_nova.png", "pilot_viper.png", "pilot_titan.png", "pilot_kael.png"):
        p = os.path.join("assets/pilots", fn)
        if _is_placeholder(p): _draw_aaa_pilot(p, fn); print(f"[UPGRADED PILOT] {p}")
        else: _shrink_png_if_huge(p, 256, 256, "RGBA")
    for i in range(1, 8):
        bp = f"assets/backgrounds/bg{i}.png"
        if not _exists(bp) and i <= 5: _write_png(bp, 64, 64, bytes([8, 12, 28, 255]) * (64 * 64))
        elif _exists(bp): _shrink_png_if_huge(bp, 1440, 860, "RGB")
    if not _exists("assets/icon.png"): _write_png("assets/icon.png", 128, 128, bytes([0, 180, 255, 255]) * (128 * 128))
    else: _shrink_png_if_huge("assets/icon.png", 512, 512, "RGBA")
    if not _exists("assets/splash.png"): _write_png("assets/splash.png", 128, 72, bytes([6, 10, 24, 255]) * (128 * 72))
    else: _shrink_png_if_huge("assets/splash.png", 1280, 720, "RGB")
    if not _exists("assets/gifs/astroid.gif"): _write_png("assets/gifs/astroid.gif", 64, 64, bytes([110, 105, 100, 255]) * (64 * 64))
    jb_font, orb_font = "assets/fonts/JetBrainsMono-Bold.ttf", "assets/fonts/Orbitron-Bold.ttf"
    if not _exists(jb_font):
        for sf in ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf", "/system/fonts/Roboto-Bold.ttf", orb_font):
            if _exists(sf): shutil.copyfile(sf, jb_font); break
    print("[ASSETS] All assets verified & upgraded!")


if __name__ == "__main__":
    main()
