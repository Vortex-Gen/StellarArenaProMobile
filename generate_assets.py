import ast
import math
import os
import random
import shutil
import struct
import zlib

DEFAULT_SHIPS = {
    "ship_first.png": (0, 230, 255),
    "ship_blue.png": (70, 150, 255),
    "ship_cyan.png": (0, 255, 200),
    "ship_golg.png": (255, 215, 0),
    "ship_magenta.png": (255, 60, 210),
    "ship_orange.png": (255, 145, 40),
    "ship_sky.png": (110, 210, 255),
    "ship_water.png": (40, 190, 175),
    "suyg-removebg-preview.png": (190, 80, 255),
    "ship_crimson.png": (255, 65, 85),
}


def get_ship_map():
    ships = dict(DEFAULT_SHIPS)
    try:
        with open("config.py", "r", encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name) and tgt.id == "SHIP_CONFIG" and isinstance(node.value, ast.Dict):
                        for idx, k in enumerate(node.value.keys):
                            if isinstance(k, ast.Constant) and isinstance(k.value, str) and k.value not in ships:
                                ships[k.value] = ((80 + idx * 53) % 255, (140 + idx * 97) % 255, 245)
    except Exception:
        pass
    return ships


def write_rgba_png(path, w, h, buf):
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


def write_simple_gif(path, w, h, idx_buf, palette):
    out = bytearray(b"GIF89a")
    out += struct.pack("<HHBBB", w, h, 0xF2, 0, 0)
    for i in range(8):
        c = palette[i] if i < len(palette) else (0, 0, 0)
        out += bytes((c[0], c[1], c[2]))
    out += b"\x2c" + struct.pack("<HHHHB", 0, 0, w, h, 0)
    out.append(3)
    sub = bytearray()
    chunk_bytes = bytearray()
    for px in idx_buf:
        chunk_bytes.append(px & 7)
        if len(chunk_bytes) == 6:
            sub.append(7)
            sub.append(8)
            sub.extend(chunk_bytes)
            chunk_bytes.clear()
    if chunk_bytes:
        sub.append(len(chunk_bytes) + 1)
        sub.append(8)
        sub.extend(chunk_bytes)
    sub.append(2)
    sub.extend((8, 9))
    sub.append(0)
    out.extend(sub)
    out.append(0x3B)
    with open(path, "wb") as f:
        f.write(out)


def generate_with_pil(ships):
    from PIL import Image, ImageDraw

    def draw_ship(size, col, v_idx):
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        cx, cy = size // 2, size // 2
        r, g, b = col[:3]
        dark = (max(15, r // 3), max(15, g // 3), max(25, b // 3), 255)
        mid = (max(40, int(r * 0.72)), max(40, int(g * 0.72)), max(55, int(b * 0.72)), 255)
        bright = (min(255, r + 50), min(255, g + 50), min(255, b + 50), 255)
        ws = 36 + (v_idx % 4) * 5
        sw = -14 + (v_idx % 3) * 8
        d.rectangle([cx - 44, cy - 16, cx - 22, cy - 7], fill=(255, 140, 40, 230))
        d.rectangle([cx - 44, cy + 7, cx - 22, cy + 16], fill=(255, 140, 40, 230))
        d.polygon([(cx + 12, cy), (cx - 16 + sw, cy - ws), (cx - 38, cy - ws + 10), (cx - 26, cy), (cx - 38, cy + ws - 10), (cx - 16 + sw, cy + ws)], fill=dark, outline=bright)
        d.polygon([(cx + 26, cy), (cx - 8, cy - (ws - 13)), (cx - 30, cy - 10), (cx - 30, cy + 10), (cx - 8, cy + (ws - 13))], fill=mid, outline=bright)
        d.polygon([(cx + 50, cy), (cx + 18, cy - 13), (cx - 34, cy - 11), (cx - 34, cy + 11), (cx + 18, cy + 13)], fill=(42, 52, 74, 255), outline=bright)
        d.ellipse([cx - 4, cy - 7, cx + 26, cy + 7], fill=(15, 25, 45, 255), outline=(140, 245, 255, 255))
        return img

    icon = Image.new("RGBA", (512, 512), (6, 10, 24, 255))
    idraw = ImageDraw.Draw(icon)
    for rad in range(240, 20, -10):
        t = 1.0 - (rad / 240.0)
        idraw.ellipse([256 - rad, 256 - rad, 256 + rad, 256 + rad], fill=(int(8 + 22 * t), int(14 + 45 * t), int(34 + 90 * t), 255))
    pts = [(256 + math.cos(math.radians(i * 60 - 30)) * 215, 256 + math.sin(math.radians(i * 60 - 30)) * 215) for i in range(6)]
    idraw.polygon(pts, outline=(0, 230, 255, 255), width=8)
    hero = draw_ship(220, (0, 235, 255), 1).rotate(35, resample=Image.Resampling.BICUBIC, expand=True)
    icon.alpha_composite(hero, (256 - hero.width // 2, 256 - hero.height // 2))
    icon.save("assets/icon.png", "PNG")

    for bg_name, seed, c1, c2 in [("assets/backgrounds/background.png", 101, (18, 95, 180), (95, 35, 165)), ("assets/backgrounds/background9.png", 202, (165, 45, 95), (25, 130, 160))]:
        rng = random.Random(seed)
        bg = Image.new("RGBA", (1520, 960), (4, 7, 18, 255))
        bd = ImageDraw.Draw(bg, "RGBA")
        for _ in range(18):
            cx, cy, rad = rng.randint(100, 1420), rng.randint(100, 860), rng.randint(140, 320)
            base = c1 if rng.random() < 0.5 else c2
            for s in range(8, 0, -1):
                rr = int(rad * (s / 8.0))
                bd.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(base[0], base[1], base[2], int(16 * (1.0 - s / 9.0))))
        for _ in range(420):
            sx, sy, br = rng.randint(0, 1519), rng.randint(0, 959), rng.randint(110, 255)
            bd.ellipse([sx, sy, sx + 2, sy + 2], fill=(br, br, min(255, br + 20), 255))
        bg.convert("RGB").save(bg_name, "PNG")

    frames = []
    rng = random.Random(42)
    radii = [rng.uniform(32, 42) for _ in range(14)]
    for f in range(8):
        im = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
        ad = ImageDraw.Draw(im)
        rot = (f / 8.0) * math.tau
        pts = [(48 + math.cos(rot + (i / 14.0) * math.tau) * r, 48 + math.sin(rot + (i / 14.0) * math.tau) * r) for i, r in enumerate(radii)]
        ad.polygon(pts, fill=(92, 86, 82, 255), outline=(155, 145, 138, 255))
        frames.append(im)
    frames[0].save("assets/gifs/astroid.gif", save_all=True, append_images=frames[1:], duration=90, loop=0, disposal=2)

    for idx, (fname, col) in enumerate(ships.items()):
        draw_ship(128, col, idx).save(os.path.join("assets/ships", fname), "PNG")
    draw_ship(128, (0, 220, 255), 0).save("assets/ships/default.png", "PNG")


def generate_pure_python(ships):
    def render_ship_buf(size, col, v_idx):
        buf = bytearray(size * size * 4)
        cx, cy = size * 0.5, size * 0.5
        r, g, b = col[:3]
        span = 34 + (v_idx % 4) * 4
        for y in range(size):
            dy = abs(y - cy)
            for x in range(size):
                dx = x - cx
                idx = (y * size + x) * 4
                in_nose = (-32 <= dx <= 48) and (dy <= max(2.0, (48 - dx) * 0.22))
                in_wing = (-36 <= dx <= 12) and (dy <= span - max(0.0, dx) * 0.75)
                if in_nose or in_wing:
                    edge = (dy > span - 4) or (dx > 40)
                    buf[idx] = min(255, r + 55) if edge else (r if in_nose else max(25, r // 2))
                    buf[idx + 1] = min(255, g + 55) if edge else (g if in_nose else max(25, g // 2))
                    buf[idx + 2] = min(255, b + 55) if edge else (b if in_nose else max(35, b // 2))
                    buf[idx + 3] = 255
        return buf

    ibuf = bytearray(512 * 512 * 4)
    ship_patch = render_ship_buf(256, (0, 235, 255), 1)
    for y in range(512):
        for x in range(512):
            d = math.hypot(x - 256, y - 256)
            i = (y * 512 + x) * 4
            if 205 <= d <= 220:
                ibuf[i:i + 4] = bytes((0, 230, 255, 255))
            elif d < 205:
                t = 1.0 - d / 205.0
                ibuf[i:i + 4] = bytes((int(8 + 20 * t), int(14 + 42 * t), int(32 + 88 * t), 255))
            else:
                ibuf[i:i + 4] = bytes((6, 10, 24, 255))
            if 128 <= x < 384 and 128 <= y < 384:
                si = ((y - 128) * 256 + (x - 128)) * 4
                if ship_patch[si + 3] > 0:
                    ibuf[i:i + 4] = ship_patch[si:si + 4]
    write_rgba_png("assets/icon.png", 512, 512, ibuf)

    for bg_name, seed, tint in [("assets/backgrounds/background.png", 101, (25, 95, 185)), ("assets/backgrounds/background9.png", 202, (165, 45, 110))]:
        rng = random.Random(seed)
        w, h = 1280, 720
        bbuf = bytearray(w * h * 4)
        for y in range(h):
            yf = y / float(h)
            row_col = bytes((int(5 + tint[0] * 0.14 * yf), int(8 + tint[1] * 0.14 * yf), int(20 + tint[2] * 0.18 * yf), 255))
            for x in range(w):
                idx = (y * w + x) * 4
                bbuf[idx:idx + 4] = row_col
        for _ in range(320):
            sx, sy, br = rng.randint(0, w - 2), rng.randint(0, h - 2), rng.randint(130, 255)
            idx = (sy * w + sx) * 4
            bbuf[idx:idx + 4] = bytes((br, br, min(255, br + 15), 255))
        write_rgba_png(bg_name, w, h, bbuf)

    gbuf = bytearray(64 * 64)
    for y in range(64):
        for x in range(64):
            d = math.hypot(x - 32, y - 32)
            if d < 24:
                gbuf[y * 64 + x] = 2 if d > 20 else 1
    write_simple_gif("assets/gifs/astroid.gif", 64, 64, gbuf, [(0, 0, 0), (92, 86, 82), (155, 145, 138)])

    for idx, (fname, col) in enumerate(ships.items()):
        write_rgba_png(os.path.join("assets/ships", fname), 128, 128, render_ship_buf(128, col, idx))
    write_rgba_png("assets/ships/default.png", 128, 128, render_ship_buf(128, (0, 220, 255), 0))


def main():
    os.makedirs("assets/ships", exist_ok=True)
    os.makedirs("assets/fonts", exist_ok=True)
    os.makedirs("assets/backgrounds", exist_ok=True)
    os.makedirs("assets/gifs", exist_ok=True)
    ships = get_ship_map()
    try:
        generate_with_pil(ships)
    except Exception:
        generate_pure_python(ships)

    jb_font = "assets/fonts/JetBrainsMono-Bold.ttf"
    orb_font = "assets/fonts/Orbitron-Bold.ttf"
    if not os.path.exists(jb_font):
        if os.path.exists(orb_font):
            shutil.copyfile(orb_font, jb_font)
        elif os.path.exists("/system/fonts/Roboto-Bold.ttf"):
            shutil.copyfile("/system/fonts/Roboto-Bold.ttf", jb_font)
    print("ALL ASSETS GENERATED SUCCESSFULLY!")


if __name__ == "__main__":
    main()
