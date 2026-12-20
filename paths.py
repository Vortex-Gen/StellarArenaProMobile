import os
import re
import sys


def is_android():
    return "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ


def get_base_dir():
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def get_app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def get_user_data_dir():
    base = None
    if is_android():
        try:
            from android.storage import app_storage_path
            base = app_storage_path()
        except Exception:
            base = os.environ.get("ANDROID_PRIVATE")
    if not base:
        base = get_app_dir()
    data_dir = os.path.join(base, "data")
    os.makedirs(data_dir, exist_ok=True)
    return data_dir


def resource_path(*parts):
    return os.path.join(get_base_dir(), *parts)


def resolve_asset(*parts):
    candidates = [
        resource_path("assets", "baked", *parts),
        resource_path("assets", *parts),
        resource_path(*parts),
        resource_path(parts[-1]),
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def _natural_key(name):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", name)]


def list_asset_files(subfolder, exts=(".png", ".jpg", ".jpeg", ".webp")):
    exts_low = tuple(e.lower() for e in exts)
    roots = [
        resource_path("assets", "baked", subfolder),
        resource_path("assets", subfolder),
        resource_path(subfolder),
    ]
    seen = {}
    for folder in roots:
        if not os.path.isdir(folder):
            continue
        try:
            entries = os.listdir(folder)
        except OSError:
            continue
        for fname in entries:
            if fname.startswith("."):
                continue
            low = fname.lower()
            if low in seen or not low.endswith(exts_low):
                continue
            fp = os.path.join(folder, fname)
            if os.path.isfile(fp):
                seen[low] = (fname, fp)
    return sorted(seen.values(), key=lambda item: _natural_key(item[0]))
