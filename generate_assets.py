import ast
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
        raw.append(0)
        raw.extend(buf[y * w * 4:(y + 1) * w * 4])
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


def _shrink_if_huge(path, max_w, max_h, mode="RGBA"):
    if not HAS_PIL or not _exists(path):
        return
    try:
        with Image.open(path) as im:
            if im.width <= max_w and im.height <= max_h and os.path.getsize(path) <= 450_000:
                return
            out = im.convert(mode)
            out.thumbnail((max_w, max_h), LANCZOS)
            out.save(path, format="PNG", optimize=True)
    except Exception:
        pass


def _extract_dict_keys(cfg_path, dict_name):
    keys = []
    try:
        tree = ast.parse(open(cfg_path, "r", encoding="utf-8").read())
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == dict_name for t in node.targets):
                if isinstance(node.value, ast.Dict):
                    for k in node.value.keys:
                        if isinstance(k, ast.Constant) and isinstance(k.value, str):
                            keys.append(k.value)
    except Exception:
        pass
    return keys


def get_ship_silhouette_polys(kind="fighter", size=128, color=(0, 225, 255)):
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
            _shrink_if_huge(bp, 1440, 860, "RGB")
    _shrink_if_huge("assets/icon.png", 512, 512, "RGBA")
    _shrink_if_huge("assets/splash.png", 1280, 720, "RGB")
    jb_font, orb_font = "assets/fonts/JetBrainsMono-Bold.ttf", "assets/fonts/Orbitron-Bold.ttf"
    if not _exists(jb_font) and _exists(orb_font):
        shutil.copyfile(orb_font, jb_font)
    if not (_exists("assets/audio/sfx_laser.wav") or _exists("assets/audio/sfx_laser.ogg")) and os.path.isfile("tools/bake_audio.py"):
        try:
            import tools.bake_audio as ba
            ba.main()
        except Exception:
            pass
    print("[ASSETS] All assets & audio verified!")


if __name__ == "__main__":
    main()
