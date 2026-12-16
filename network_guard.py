import socket
import threading
import time
import urllib.request
from paths import is_android
from storage import save_settings

GUARD_UDP_PORT = 37021


class AdSafetyGuard:
    def __init__(self, settings=None):
        self.settings = settings if isinstance(settings, dict) else {}
        self.public_ip = ""
        self.on_wifi = not is_android()
        self.lan_owner_seen = False
        self.checking = False
        self._last_check_ts = 0.0
        self._server_started = False
        self._ensure_defaults()
        self._start_udp_responder()

    def attach_settings(self, settings):
        if isinstance(settings, dict):
            self.settings = settings
            self._ensure_defaults()
            self._start_udp_responder()

    def _ensure_defaults(self):
        if "owner_mode" not in self.settings:
            self.settings["owner_mode"] = False
        if not isinstance(self.settings.get("safe_wifi_ips"), list):
            self.settings["safe_wifi_ips"] = []

    def is_owner(self):
        return bool(self.settings.get("owner_mode", False))

    def set_owner_mode(self, enabled):
        self.settings["owner_mode"] = bool(enabled)
        save_settings(self.settings)
        if enabled:
            self._start_udp_responder()
            self.register_current_wifi()

    def detect_wifi_transport(self):
        if not is_android():
            return True
        try:
            from jnius import autoclass
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Context = autoclass("android.content.Context")
            cm = PythonActivity.mActivity.getSystemService(Context.CONNECTIVITY_SERVICE)
            if not cm:
                return False
            net = cm.getActiveNetwork()
            if net:
                caps = cm.getNetworkCapabilities(net)
                if caps:
                    return bool(caps.hasTransport(1))
            info = cm.getActiveNetworkInfo()
            if info and info.isConnected():
                return int(info.getType()) == 1
        except Exception:
            pass
        return False

    def _fetch_public_ip(self):
        for url in ("https://api.ipify.org", "https://icanhazip.com"):
            try:
                with urllib.request.urlopen(url, timeout=1.6) as resp:
                    ip = resp.read().decode("utf-8", errors="ignore").strip()
                    if ip and len(ip) <= 45 and ("." in ip or ":" in ip):
                        return ip
            except Exception:
                continue
        return ""

    def _probe_lan_owner(self):
        found_ip = ""
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.settimeout(0.45)
            sock.sendto(b"STELLAR_GUARD_PING", ("255.255.255.255", GUARD_UDP_PORT))
            data, _ = sock.recvfrom(256)
            msg = data.decode("utf-8", errors="ignore").strip()
            if msg.startswith("STELLAR_GUARD_HOME"):
                self.lan_owner_seen = True
                if ":" in msg:
                    found_ip = msg.split(":", 1)[1].strip()
        except Exception:
            pass
        finally:
            if sock:
                try:
                    sock.close()
                except Exception:
                    pass
        return found_ip

    def _start_udp_responder(self):
        if self._server_started:
            return
        self._server_started = True

        def _loop():
            sock = None
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(("0.0.0.0", GUARD_UDP_PORT))
                sock.settimeout(1.0)
            except Exception:
                self._server_started = False
                return
            while True:
                try:
                    data, addr = sock.recvfrom(256)
                    if data.strip() == b"STELLAR_GUARD_PING" and self.is_owner() and self.detect_wifi_transport():
                        reply = f"STELLAR_GUARD_HOME:{self.public_ip}".encode("utf-8")
                        sock.sendto(reply, addr)
                except socket.timeout:
                    continue
                except Exception:
                    time.sleep(0.5)

        t = threading.Thread(target=_loop, daemon=True)
        t.start()

    def refresh_async(self, force=False):
        now = time.time()
        if self.checking:
            return
        if not force and (now - self._last_check_ts) < 12.0:
            return
        self.checking = True
        self._last_check_ts = now

        def _worker():
            try:
                wifi_now = self.detect_wifi_transport()
                self.on_wifi = wifi_now
                if not wifi_now:
                    self.lan_owner_seen = False
                    self.public_ip = ""
                    return
                self.lan_owner_seen = False
                lan_ip = self._probe_lan_owner()
                pip = self._fetch_public_ip() or lan_ip
                if pip:
                    self.public_ip = pip
                if self.lan_owner_seen and pip:
                    ips = self.settings.setdefault("safe_wifi_ips", [])
                    if pip not in ips:
                        ips.append(pip)
                        save_settings(self.settings)
            finally:
                self.checking = False

        threading.Thread(target=_worker, daemon=True).start()

    def register_current_wifi(self):
        self.on_wifi = self.detect_wifi_transport()
        if not self.on_wifi:
            return False, "CONNECT TO WI-FI FIRST"
        pip = self._fetch_public_ip() or self.public_ip
        if not pip:
            self.refresh_async(force=True)
            return False, "DETECTING WI-FI IP... TRY AGAIN IN 2S"
        self.public_ip = pip
        ips = self.settings.setdefault("safe_wifi_ips", [])
        if pip not in ips:
            ips.append(pip)
            save_settings(self.settings)
        return True, f"SAVED HOME WI-FI ({pip})"

    def clear_saved_wifis(self):
        self.settings["safe_wifi_ips"] = []
        self.lan_owner_seen = False
        save_settings(self.settings)

    def should_block_real_ads(self):
        if self.is_owner():
            return True
        wifi_now = self.detect_wifi_transport()
        self.on_wifi = wifi_now
        if not wifi_now:
            return False
        if self.lan_owner_seen:
            return True
        safe_ips = self.settings.get("safe_wifi_ips", [])
        if self.public_ip and self.public_ip in safe_ips:
            return True
        return False

    def get_status_summary(self):
        net_lbl = "WI-FI" if self.detect_wifi_transport() else "MOBILE DATA"
        ip_lbl = self.public_ip if self.public_ip else "SCANNING..."
        blocked = self.should_block_real_ads()
        mode_lbl = "SAFE MODE (NO REAL ADS)" if blocked else "LIVE ADS ACTIVE"
        return net_lbl, ip_lbl, blocked, mode_lbl


_GUARD = AdSafetyGuard()


def get_ad_guard(settings=None):
    if settings is not None:
        _GUARD.attach_settings(settings)
    return _GUARD
