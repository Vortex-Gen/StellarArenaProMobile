import ast
import math
import os
import random
import shutil
import struct
import zlib

FALLBACK_SHIPS = {
    "ship_first.png": (0, 230, 255),
    "ship_blue.png": (70, 150, 255),
    "ship_cyan.png": (0, 255, 200),
    "ship_golg.png": (255, 215, 0),
    "ship_magenta.png": (255, 60, 210),
    "ship_orange.png": (255, 145, 40),
    "ship_sky.png": (110, 210, 255),
    "ship_water.png": (40, 190, 175),
    "suyg-removebg-preview.png": (190, 80, 255),
    "tehrt-removebg-preview.png": (255, 65, 85),
}

BG_SPECS = [
    ("bg1.png", 101, (18, 95, 180), (95, 35, 165)),
    ("bg2.png", 202, (165, 40, 85), (85, 25, 130)),
    ("bg3.png", 303, (0, 145, 165), (20, 65, 145)),
    ("bg4.png", 404, (195, 110, 25), (125, 45, 15)),
    ("bg5.png", 505, (95, 45, 185), (20, 120, 135)),
]


def _exists(path):
    return os.path.isfile(path) and os.path.getsize(path) > 0


def get_ship_map():
    ships = {}
    try:
        with open("config.py", "r", encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name) and tgt.id == "SHIP_CONFIG" and isinstance(node.value, ast.Dict):
                        for idx, k in enumerate(node.value.keys):
                            if isinstance(k, ast.Constant) and isinstance(k.value, str):
                                ships[k.value] = FALLBACK_SHIPS.get(k.value, ((80 + idx * 53) % 255, (140 + idx * 97) % 255, 245))
    except Exception:
        pass
    return ships or dict(FALLBACK_SHIPS)


def _write_png(path, w, h, buf):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = bytearray()
    stride = w * 4
    for y in range(h):
        raw.append(0)
        raw.extend(buf[y * stride:(y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


def _generate_with_pil(miss_icon, miss_splash, miss_bgs, miss_ast, miss_ships):
    from PIL import Image, ImageDraw

    def draw_ship(size, col, v_idx):
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        cx, cy = size // 2, size // 2
        r, g, b = col[:3]
        dark = (max(15, r // 3), max(15, g // 3), max(25, b // 3), 255)
        mid = (max(40, int(r * 0.72)), max(40, int(g * 0.72)), max(55, int(b * 0.72)), 255)
        bright = (min(255, r + 50), min(255, g + 50), min(255, b + 50), 255)
        ws, sw = 36 + (v_idx % 4) * 5, -14 + (v_idx % 3) * 8
        d.polygon([(cx + 12, cy), (cx - 16 + sw, cy - ws), (cx - 38, cy - ws + 10), (cx - 26, cy), (cx - 38, cy + ws - 10), (cx - 16 + sw, cy + ws)], fill=dark, outline=bright)
        d.polygon([(cx + 26, cy), (cx - 8, cy - (ws - 13)), (cx - 30, cy - 10), (cx - 30, cy + 10), (cx - 8, cy + (ws - 13))], fill=mid, outline=bright)
        d.polygon([(cx + 50, cy), (cx + 18, cy - 13), (cx - 34, cy - 11), (cx - 34, cy + 11), (cx + 18, cy + 13)], fill=(42, 52, 74, 255), outline=bright)
        d.ellipse([cx - 4, cy - 7, cx + 26, cy + 7], fill=(15, 25, 45, 255), outline=(140, 245, 255, 255))
        return img

    def draw_nebula(w, h, seed, c1, c2):
        rng = random.Random(seed)
        bg = Image.new("RGBA", (w, h), (4, 7, 18, 255))
        bd = ImageDraw.Draw(bg, "RGBA")
        for _ in range(18):
            cx, cy, rad = rng.randint(80, w - 80), rng.randint(80, h - 80), rng.randint(120, 300)
            base = c1 if rng.random() < 0.5 else c2
            for s in range(7, 0, -1):
                rr = int(rad * (s / 7.0))
                bd.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(base[0], base[1], base[2], int(16 * (1.0 - s / 8.0))))
        for _ in range(360):
            sx, sy, br = rng.randint(0, w - 1), rng.randint(0, h - 1), rng.randint(110, 255)
            bd.ellipse([sx, sy, sx + 2, sy + 2], fill=(br, br, min(255, br + 20), 255))
        return bg

    if miss_icon:
        icon = Image.new("RGBA", (512, 512), (6, 10, 24, 255))
        idraw = ImageDraw.Draw(icon)
        pts = [(256 + math.cos(math.radians(i * 60 - 30)) * 215, 256 + math.sin(math.radians(i * 60 - 30)) * 215) for i in range(6)]
        idraw.polygon(pts, outline=(0, 230, 255, 255), width=8)
        hero = draw_ship(220, (0, 235, 255), 1).rotate(35, resample=Image.Resampling.BICUBIC, expand=True)
        icon.alpha_composite(hero, (256 - hero.width // 2, 256 - hero.height // 2))
        icon.save("assets/icon.png", "PNG")
    if miss_splash:
        sp = draw_nebula(1280, 720, 777, (0, 120, 210), (145, 35, 195))
        hero = draw_ship(260, (0, 235, 255), 0)
        sp.alpha_composite(hero, (640 - hero.width // 2, 340 - hero.height // 2))
        sp.convert("RGB").save("assets/splash.png", "PNG")
    for fname, seed, c1, c2 in miss_bgs:
        draw_nebula(1440, 860, seed, c1, c2).convert("RGB").save(os.path.join("assets/backgrounds", fname), "PNG")
    if miss_ast:
        rng, frames = random.Random(42), []
        radii = [rng.uniform(32, 42) for _ in range(14)]
        for f in range(8):
            im = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
            rot = (f / 8.0) * math.tau
            pts = [(48 + math.cos(rot + (i / 14.0) * math.tau) * r, 48 + math.sin(rot + (i / 14.0) * math.tau) * r) for i, r in enumerate(radii)]
            ImageDraw.Draw(im).polygon(pts, fill=(92, 86, 82, 255), outline=(155, 145, 138, 255))
            frames.append(im)
        frames[0].save("assets/gifs/astroid.gif", save_all=True, append_images=frames[1:], duration=90, loop=0, disposal=2)
    for idx, (fname, col) in enumerate(miss_ships):
        draw_ship(128, col, idx).save(os.path.join("assets/ships", fname), "PNG")


def _generate_pure_fallback(miss_icon, miss_splash, miss_bgs, miss_ast, miss_ships):
    def grad_png(path, w, h, c1):
        buf = bytearray(w * h * 4)
        for y in range(h):
            yf = y / float(max(1, h))
            row = bytes((int(5 + c1[0] * 0.16 * yf), int(8 + c1[1] * 0.16 * yf), int(20 + c1[2] * 0.2 * yf), 255))
            for x in range(w):
                i = (y * w + x) * 4
                buf[i:i + 4] = row
        _write_png(path, w, h, buf)

    if miss_icon:
        grad_png("assets/icon.png", 512, 512, (0, 180, 255))
    if miss_splash:
        grad_png("assets/splash.png", 1280, 720, (0, 160, 240))
    for fname, _, c1, _ in miss_bgs:
        grad_png(os.path.join("assets/backgrounds", fname), 1440, 860, c1)
    for fname, col in miss_ships:
        grad_png(os.path.join("assets/ships", fname), 128, 128, col)
    if miss_ast:
        grad_png("assets/gifs/astroid.gif", 64, 64, (140, 130, 120))


def main():
    for d in ("assets/ships", "assets/fonts", "assets/backgrounds", "assets/gifs"):
        os.makedirs(d, exist_ok=True)
    ships = get_ship_map()
    miss_icon = not _exists("assets/icon.png")
    miss_splash = not _exists("assets/splash.png")
    miss_bgs = [spec for spec in BG_SPECS if not _exists(os.path.join("assets/backgrounds", spec[0]))]
    miss_ast = not _exists("assets/gifs/astroid.gif")
    miss_ships = [(fn, col) for fn, col in ships.items() if not _exists(os.path.join("assets/ships", fn))]
    generated = int(miss_icon) + int(miss_splash) + len(miss_bgs) + int(miss_ast) + len(miss_ships)
    if generated > 0:
        try:
            _generate_with_pil(miss_icon, miss_splash, miss_bgs, miss_ast, miss_ships)
        except Exception:
            _generate_pure_fallback(miss_icon, miss_splash, miss_bgs, miss_ast, miss_ships)
    jb_font, orb_font = "assets/fonts/JetBrainsMono-Bold.ttf", "assets/fonts/Orbitron-Bold.ttf"
    if not _exists(jb_font):
        if _exists(orb_font):
            shutil.copyfile(orb_font, jb_font)
        elif _exists("/system/fonts/Roboto-Bold.ttf"):
            shutil.copyfile("/system/fonts/Roboto-Bold.ttf", jb_font)
    print(f"[ASSETS] Done (generated {generated} missing, existing custom files preserved).")


if __name__ == "__main__":
    main()
