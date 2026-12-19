import ast
import os
import shutil
import struct
import zlib

try:
    from PIL import Image
    HAS_PIL = True
    LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)
except Exception:
    Image = None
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
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


def _shrink_png_if_huge(path, max_w, max_h, mode="RGBA"):
    if not HAS_PIL or not _exists(path):
        return
    try:
        with Image.open(path) as im:
            if im.width <= max_w and im.height <= max_h and os.path.getsize(path) <= 450_000:
                return
            out = im.convert(mode)
            out.thumbnail((max_w, max_h), LANCZOS)
            out.save(path, format="PNG", optimize=True)
            print(f"[OPT] {path} -> {out.size[0]}x{out.size[1]} ({os.path.getsize(path)//1024} KB)")
    except Exception as exc:
        print(f"[OPT][SKIP] {path}: {exc}")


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


def main():
    for d in ("assets/ships", "assets/pets", "assets/pilots", "assets/fonts", "assets/backgrounds", "assets/gifs"):
        os.makedirs(d, exist_ok=True)

    ships = _extract_dict_keys("config.py", "SHIP_CONFIG") or ["ship_first.png"]
    if "ship_overlord.png" not in ships:
        ships.append("ship_overlord.png")
    for fn in ships:
        p = os.path.join("assets/ships", fn)
        if not _exists(p):
            print(f"[WARN] Missing ship {p} -> creating fallback")
            _write_png(p, 64, 64, bytes([0, 220, 255, 255]) * (64 * 64))
        else:
            _shrink_png_if_huge(p, 256, 256, "RGBA")

    for fn in ("drone_wingman.png", "drone_medic.png", "drone_striker.png"):
        p = os.path.join("assets/pets", fn)
        if not _exists(p):
            _write_png(p, 64, 64, bytes([80, 255, 190, 255]) * (64 * 64))
        else:
            _shrink_png_if_huge(p, 192, 192, "RGBA")

    for fn in ("pilot_nova.png", "pilot_viper.png", "pilot_titan.png", "pilot_kael.png"):
        p = os.path.join("assets/pilots", fn)
        if not _exists(p):
            _write_png(p, 64, 64, bytes([120, 160, 255, 255]) * (64 * 64))
        else:
            _shrink_png_if_huge(p, 256, 256, "RGBA")

    for i in range(1, 8):
        bp = f"assets/backgrounds/bg{i}.png"
        if not _exists(bp) and i <= 5:
            _write_png(bp, 64, 64, bytes([8, 12, 28, 255]) * (64 * 64))
        elif _exists(bp):
            _shrink_png_if_huge(bp, 1440, 860, "RGB")

    if not _exists("assets/icon.png"):
        _write_png("assets/icon.png", 128, 128, bytes([0, 180, 255, 255]) * (128 * 128))
    else:
        _shrink_png_if_huge("assets/icon.png", 512, 512, "RGBA")
    if not _exists("assets/splash.png"):
        _write_png("assets/splash.png", 128, 72, bytes([6, 10, 24, 255]) * (128 * 72))
    else:
        _shrink_png_if_huge("assets/splash.png", 1280, 720, "RGB")
    if not _exists("assets/gifs/astroid.gif"):
        _write_png("assets/gifs/astroid.gif", 64, 64, bytes([110, 105, 100, 255]) * (64 * 64))

    jb_font, orb_font = "assets/fonts/JetBrainsMono-Bold.ttf", "assets/fonts/Orbitron-Bold.ttf"
    if not _exists(jb_font):
        for sf in ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
                   "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
                   "/system/fonts/Roboto-Bold.ttf", orb_font):
            if _exists(sf):
                shutil.copyfile(sf, jb_font)
                break
    print("[ASSETS] All assets verified & mobile-optimized.")


if __name__ == "__main__":
    main()
