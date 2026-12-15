import os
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
        if os.path.exists(path):
            return path
    return None
