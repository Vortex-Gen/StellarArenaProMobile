import json
import threading
import time
import urllib.request
from paths import is_android

AD_GUARD_URL = ""
CHECK_INTERVAL_SEC = 30.0
HTTP_TIMEOUT_SEC = 1.5
PENDING_GRACE_SEC = 2.2


class RemoteAdGuard:
    def __init__(self, url=AD_GUARD_URL):
        self.url = (url or "").strip()
        self._lock = threading.Lock()
        self.ads_enabled = True
        self.settled = not self.url.startswith("https://")
        self.checking = False
        self.last_check_ts = 0.0
        self.last_transport = ""
        self.last_mode = "default"
        self._pending_since = time.time()
        self._transport_cache = ""
        self._transport_cache_ts = 0.0

    def set_url(self, url):
        with self._lock:
            self.url = (url or "").strip()
            if not self.url.startswith("https://"):
                self.ads_enabled = True
                self.settled = True
                self.last_mode = "no_guard_url"
            else:
                self.settled = False
                self._pending_since = time.time()

    def detect_transport(self):
        now = time.time()
        if self._transport_cache and (now - self._transport_cache_ts) < 1.0:
            return self._transport_cache
        mode = "wifi"
        if is_android():
            mode = "unknown"
            try:
                from jnius import autoclass
                PythonActivity = autoclass("org.kivy.android.PythonActivity")
                Context = autoclass("android.content.Context")
                cm = PythonActivity.mActivity.getSystemService(Context.CONNECTIVITY_SERVICE)
                if cm:
                    net = cm.getActiveNetwork()
                    if net:
                        caps = cm.getNetworkCapabilities(net)
                        if caps:
                            if caps.hasTransport(1):
                                mode = "wifi"
                            elif caps.hasTransport(0):
                                mode = "mobile"
                    if mode == "unknown":
                        info = cm.getActiveNetworkInfo()
                        if info and info.isConnected():
                            t = int(info.getType())
                            if t == 1:
                                mode = "wifi"
                            elif t == 0:
                                mode = "mobile"
            except Exception:
                mode = "unknown"
        self._transport_cache = mode
        self._transport_cache_ts = now
        return mode

    def _invalidate_transport_cache(self):
        self._transport_cache_ts = 0.0

    def on_foreground(self):
        self._invalidate_transport_cache()
        self.refresh_async(force=True)

    def refresh_async(self, force=False):
        transport = self.detect_transport()
        with self._lock:
            now = time.time()
            self.last_transport = transport
            if transport == "mobile":
                self.ads_enabled = True
                self.settled = True
                self.last_mode = "mobile_live"
                self.last_check_ts = now
                return
            if not self.url.startswith("https://"):
                self.ads_enabled = True
                self.settled = True
                self.last_mode = "no_guard_url"
                return
            if self.checking:
                return
            if not force and (now - self.last_check_ts) < CHECK_INTERVAL_SEC:
                return
            self.checking = True
            self.last_check_ts = now
            url_now = self.url

        def _worker():
            new_ads = True
            new_mode = "fallback_live"
            try:
                req = urllib.request.Request(
                    url_now,
                    headers={"User-Agent": "StellarArenaOverdrive/1.0"},
                )
                with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SEC) as resp:
                    raw = resp.read().decode("utf-8", errors="ignore")
                    data = json.loads(raw)
                    if isinstance(data, dict) and "ads" in data:
                        new_ads = bool(data["ads"])
                        new_mode = str(data.get("mode", "home_wifi" if not new_ads else "live"))
            except Exception:
                new_ads = True
                new_mode = "timeout_live"
            finally:
                with self._lock:
                    if self.last_transport == "mobile":
                        self.ads_enabled = True
                        self.last_mode = "mobile_live"
                    else:
                        self.ads_enabled = new_ads
                        self.last_mode = new_mode
                    self.settled = True
                    self.checking = False

        threading.Thread(target=_worker, daemon=True).start()

    def _sync_transport_transition(self):
        transport = self.detect_transport()
        need_refresh = False
        with self._lock:
            prev = self.last_transport
            if transport != prev:
                self.last_transport = transport
                if transport == "mobile":
                    self.ads_enabled = True
                    self.settled = True
                    self.last_mode = "mobile_live"
                elif prev in ("", "mobile") and self.url.startswith("https://"):
                    self.settled = False
                    self._pending_since = time.time()
                    need_refresh = True
        if need_refresh:
            self.refresh_async(force=True)
        return transport

    def wait_settled(self, timeout=1.8):
        transport = self._sync_transport_transition()
        if transport == "mobile":
            return
        t0 = time.time()
        while (time.time() - t0) < timeout:
            with self._lock:
                if self.settled:
                    return
            time.sleep(0.05)

    def is_ads_allowed(self):
        transport = self._sync_transport_transition()
        with self._lock:
            if transport == "mobile":
                return True
            if not self.url.startswith("https://"):
                return True
            if not self.settled and (time.time() - self._pending_since) < PENDING_GRACE_SEC:
                return False
            return bool(self.ads_enabled)

    def is_home_bypass(self):
        transport = self._sync_transport_transition()
        with self._lock:
            if transport == "mobile":
                return False
            if not self.url.startswith("https://"):
                return False
            return bool(self.settled and not self.ads_enabled)


_GUARD = RemoteAdGuard()


def get_ad_guard():
    return _GUARD
