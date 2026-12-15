import os
import sys


def get_base_dir():
    """Returns bundle root when running as .exe, or project folder when running source."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def get_app_dir():
    """Returns writable folder next to .exe or main.py for persistent saves."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def get_user_data_dir():
    data_dir = os.path.join(get_app_dir(), "data")
    os.makedirs(data_dir, exist_ok=True)
    return data_dir


def resource_path(*parts):
    return os.path.join(get_base_dir(), *parts)


def resolve_asset(*parts):
    """
    Looks inside assets/<subpath>, then <subpath>, then root/<filename>.
    Allows seamless testing whether assets are organized or in root.
    """
    candidates = [
        resource_path("assets", *parts),
        resource_path(*parts),
        resource_path(parts[-1]),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None
