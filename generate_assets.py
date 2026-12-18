import ast
import os
import shutil
import struct
import zlib

FALLBACK_SHIPS = {
    "ship_first.png": (0, 230, 255), "ship_blue.png": (70, 150, 255),
    "ship_cyan.png": (0, 255, 200), "ship_golg.png": (255, 215, 0),
    "ship_magenta.png": (255, 60, 210), "ship_orange.png": (255, 145, 40),
    "ship_sky.png": (110, 210, 255), "ship_water.png": (40, 190, 175),
    "suyg-removebg-preview.png": (190, 80, 255), "tehrt-removebg-preview.png": (255, 65, 85),
}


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


def main():
    for d in ("assets/ships", "assets/fonts", "assets/backgrounds", "assets/gifs"):
        os.makedirs(d, exist_ok=True)

    ships = dict(FALLBACK_SHIPS)
    try:
        tree = ast.parse(open("config.py", "r", encoding="utf-8").read())
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "SHIP_CONFIG" for t in node.targets):
                if isinstance(node.value, ast.Dict):
                    for k in node.value.keys:
                        if isinstance(k, ast.Constant) and isinstance(k.value, str) and k.value not in ships:
                            ships[k.value] = (0, 220, 255)
    except Exception:
        pass

    missing_ships = [fn for fn in ships if not _exists(os.path.join("assets/ships", fn))]
    if missing_ships:
        print("[ASSETS][WARN] Missing real ships (using emergency fallback):", missing_ships)
        for fn in missing_ships:
            c = ships[fn]
            _write_png(os.path.join("assets/ships", fn), 64, 64, bytes([c[0], c[1], c[2], 255]) * (64 * 64))

    for i in range(1, 6):
        bp = f"assets/backgrounds/bg{i}.png"
        if not _exists(bp):
            _write_png(bp, 64, 64, bytes([8, 12, 28, 255]) * (64 * 64))

    if not _exists("assets/icon.png"):
        _write_png("assets/icon.png", 128, 128, bytes([0, 180, 255, 255]) * (128 * 128))
    if not _exists("assets/splash.png"):
        _write_png("assets/splash.png", 128, 72, bytes([6, 10, 24, 255]) * (128 * 72))
    if not _exists("assets/gifs/astroid.gif"):
        _write_png("assets/gifs/astroid.gif", 64, 64, bytes([110, 105, 100, 255]) * (64 * 64))

    jb_font, orb_font = "assets/fonts/JetBrainsMono-Bold.ttf", "assets/fonts/Orbitron-Bold.ttf"
    if not _exists(jb_font):
        sys_fonts = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/system/fonts/Roboto-Bold.ttf",
            orb_font,
        ]
        for sf in sys_fonts:
            if _exists(sf):
                shutil.copyfile(sf, jb_font)
                print(f"[ASSETS] Secondary UI font set from: {sf}")
                break
    print("[ASSETS] Verified all assets (real assets untouched).")


if __name__ == "__main__":
    main()
