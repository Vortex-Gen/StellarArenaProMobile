import glob, os, shutil
from PIL import Image
LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)

def bkp(p):
    dst = os.path.join("assets", "_backup_raw", os.path.relpath(p, "assets"))
    if not os.path.exists(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(p, dst)

for p in sorted(glob.glob("assets/ships/*.png")):
    if os.path.getsize(p) > 250_000:
        bkp(p)
        with Image.open(p) as im:
            im = im.convert("RGBA")
            im.thumbnail((256, 256), LANCZOS)
            im.save(p, format="PNG", optimize=True)
            print(f"[SHIP] {p} -> {os.path.getsize(p)//1024}KB")

for p in sorted(glob.glob("assets/pilots/*.png")):
    if os.path.getsize(p) > 200_000:
        bkp(p)
        with Image.open(p) as im:
            im = im.convert("RGB").resize((192, 192), LANCZOS)
            im.save(p, format="PNG", optimize=True)
            print(f"[PILOT] {p} -> {os.path.getsize(p)//1024}KB")

for p in sorted(glob.glob("assets/pets/*.png")):
    if os.path.getsize(p) > 200_000:
        bkp(p)
        with Image.open(p) as im:
            im = im.convert("RGBA")
            im.thumbnail((128, 128), LANCZOS)
            im.save(p, format="PNG", optimize=True)
            print(f"[PET] {p} -> {os.path.getsize(p)//1024}KB")

if os.path.isfile("assets/splash.png") and os.path.getsize("assets/splash.png") > 400_000:
    bkp("assets/splash.png")
    with Image.open("assets/splash.png") as im:
        im.convert("RGB").resize((1280, 720), LANCZOS).save("assets/splash.png", format="PNG", optimize=True)
        print(f"[SPLASH] -> {os.path.getsize('assets/splash.png')//1024}KB")
