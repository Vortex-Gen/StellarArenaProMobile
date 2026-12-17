import json
import socket
import threading
import time
import urllib.request
from paths import is_android

# Production mein khaali rakho. Sirf debug QA ke liye HTTPS URL daalo.
AD_GUARD_URL = ""
ALLOW_BYPASS_IN_RELEASE = False
CHECK_INTERVAL_SEC = 30.0
HTTP_TIMEOUT_SEC = 1.5
PENDING_GRACE_SEC = 2.2
NET_CACHE_SEC = 1.0


def _tcp_probe(host="8.8.8.8", port=53, timeout=1.2):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


class RemoteAdGuard:
    def __init__(self, url=AD_GUARD_URL):
        self.url = (url or "").strip()
        self._lock = threading.Lock()
        self._debug_cached = None
        self.ads_enabled = True
        self.checking = False
        self.last_check_ts = 0.0
        self.last_transport = ""
        self.last_mode = "default"
        self._pending_since = time.monotonic()
        self._net_cache = ("wifi", True, True)
        self._net_cache_ts = 0.0
        self._req_gen = 0
        self.settled = not self._bypass_url_active()

    def _is_debug_build(self):
        if self._debug_cached is not None:
            return self._debug_cached
        if not is_android():
            self._debug_cached = True
            return True
        try:
            from jnius import autoclass
            PA = autoclass("org.kivy.android.PythonActivity")
            act = PA.mActivity
            if act is None:
                return False
            AI = autoclass("android.content.pm.ApplicationInfo")
            val = (int(act.getApplicationInfo().flags) & AI.FLAG_DEBUGGABLE) != 0
            self._debug_cached = val
            return val
        except Exception:
            return False

    def _bypass_url_active(self, url_val=None):
        u = self.url if url_val is None else url_val
        if not u.startswith("https://"):
            return False
        return bool(ALLOW_BYPASS_IN_RELEASE or self._is_debug_build())

    def set_url(self, url):
        new_url = (url or "").strip()
        bypass_ok = self._bypass_url_active(new_url)
        with self._lock:
            self.url = new_url
            self._req_gen += 1
            self.checking = False
            self.ads_enabled = True
            if not bypass_ok:
                self.settled = True
                self.last_mode = "release_locked" if new_url.startswith("https://") else "no_guard_url"
            else:
                self.settled = False
                self._pending_since = time.monotonic()

    def get_network_state(self, verify_tcp=False):
        now = time.monotonic()
        if (not verify_tcp) and (now - self._net_cache_ts) < NET_CACHE_SEC and self._net_cache_ts > 0.0:
            t, c, v = self._net_cache
            return {"transport": t, "connected": c, "validated": v}
        state = ("wifi", True, True)
        if is_android():
            state = ("unknown", False, False)
            try:
                from jnius import autoclass
                PA = autoclass("org.kivy.android.PythonActivity")
                act = PA.mActivity
                if act is not None:
                    Context = autoclass("android.content.Context")
                    BV = autoclass("android.os.Build$VERSION")
                    NC = autoclass("android.net.NetworkCapabilities")
                    cm = act.getSystemService(Context.CONNECTIVITY_SERVICE)
                    if cm is not None and int(BV.SDK_INT) >= 23:
                        net = cm.getActiveNetwork()
                        caps = cm.getNetworkCapabilities(net) if net is not None else None
                        if net is None or caps is None:
                            state = ("none", False, False)
                        else:
                            has_net = bool(caps.hasCapability(NC.NET_CAPABILITY_INTERNET))
                            val = bool(caps.hasCapability(NC.NET_CAPABILITY_VALIDATED))
                            if caps.hasTransport(NC.TRANSPORT_WIFI):
                                mode = "wifi"
                            elif caps.hasTransport(NC.TRANSPORT_CELLULAR):
                                mode = "mobile"
                            elif caps.hasTransport(NC.TRANSPORT_ETHERNET):
                                mode = "ethernet"
                            elif caps.hasTransport(NC.TRANSPORT_VPN):
                                mode = "vpn"
                            else:
                                mode = "other" if has_net else "none"
                            state = (mode, has_net, val)
                    elif cm is not None:
                        state = ("unknown", True, True)
            except Exception:
                state = ("unknown", False, False)
        t, c, v = state
        if verify_tcp and ((is_android() and c and not v) or t == "unknown" or not is_android()):
            ok = _tcp_probe(timeout=1.2)
            v = ok
            if not is_android() or t == "unknown":
                c = ok
                if not is_android():
                    t = "wifi" if ok else "none"
        self._net_cache = (t, c, v)
        self._net_cache_ts = now
        return {"transport": t, "connected": c, "validated": v}

    def detect_transport(self):
        return self.get_network_state(verify_tcp=False)["transport"]

    def is_online(self, verify_tcp=False):
        st = self.get_network_state(verify_tcp=verify_tcp)
        return bool(st["connected"] and st["validated"])

    def _invalidate_transport_cache(self):
        self._net_cache_ts = 0.0

    def on_foreground(self):
        self._invalidate_transport_cache()
        self.refresh_async(force=True)

    def refresh_async(self, force=False):
        st = self.get_network_state(verify_tcp=False)
        transport = st["transport"]
        connected = st["connected"]
        bypass_ok = self._bypass_url_active()
        with self._lock:
            now = time.monotonic()
            self.last_transport = transport
            if transport == "mobile":
                self._req_gen += 1
                self.checking = False
                self.ads_enabled = True
                self.settled = True
                self.last_mode = "mobile_live"
                self.last_check_ts = now
                return
            if (not connected) or transport == "none":
                self._req_gen += 1
                self.checking = False
                self.ads_enabled = True
                self.settled = True
                self.last_mode = "offline"
                return
            if not bypass_ok:
                self._req_gen += 1
                self.checking = False
                self.ads_enabled = True
                self.settled = True
                self.last_mode = "release_locked" if self.url.startswith("https://") else "no_guard_url"
                return
            if self.checking and not force:
                return
            if (not force) and (now - self.last_check_ts) < CHECK_INTERVAL_SEC:
                return
            self._req_gen += 1
            gen = self._req_gen
            self.checking = True
            self.last_check_ts = now
            url_now = self.url
        self._start_worker(gen, url_now)

    def _start_worker(self, gen, url_now):
        def _worker():
            new_ads = True
            new_mode = "fallback_live"
            try:
                req = urllib.request.Request(
                    url_now, headers={"User-Agent": "StellarArenaOverdrive/1.0"}
                )
                with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SEC) as resp:
                    raw = resp.read(4096).decode("utf-8", errors="ignore")
                    data = json.loads(raw)
                    if isinstance(data, dict) and "ads" in data:
                        new_ads = bool(data["ads"])
                        new_mode = str(data.get("mode", "home_wifi" if not new_ads else "live"))
            except Exception:
                new_ads = True
                new_mode = "timeout_live"
            finally:
                with self._lock:
                    stale = (gen != self._req_gen)
                    if not stale:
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
        st = self.get_network_state(verify_tcp=False)
        transport = st["transport"]
        connected = st["connected"]
        bypass_ok = self._bypass_url_active()
        need_refresh = False
        with self._lock:
            prev = self.last_transport
            if transport != prev:
                self.last_transport = transport
                if transport == "mobile":
                    self._req_gen += 1
                    self.checking = False
                    self.ads_enabled = True
                    self.settled = True
                    self.last_mode = "mobile_live"
                elif (not connected) or transport == "none":
                    self._req_gen += 1
                    self.checking = False
                    self.ads_enabled = True
                    self.settled = True
                    self.last_mode = "offline"
                elif prev in ("", "mobile", "none") and bypass_ok:
                    self.settled = False
                    self._pending_since = time.monotonic()
                    need_refresh = True
        if need_refresh:
            self.refresh_async(force=True)
        return transport

    def wait_settled(self, timeout=1.8):
        transport = self._sync_transport_transition()
        if transport in ("mobile", "none"):
            return
        t0 = time.monotonic()
        while (time.monotonic() - t0) < timeout:
            with self._lock:
                if self.settled:
                    return
            time.sleep(0.05)

    def is_ads_allowed(self):
        transport = self._sync_transport_transition()
        bypass_ok = self._bypass_url_active()
        with self._lock:
            if transport in ("mobile", "none"):
                return True
            if not bypass_ok:
                return True
            if (not self.settled) and (time.monotonic() - self._pending_since) < PENDING_GRACE_SEC:
                return False
            return bool(self.ads_enabled)

    def is_home_bypass(self):
        transport = self._sync_transport_transition()
        bypass_ok = self._bypass_url_active()
        with self._lock:
            if transport in ("mobile", "none"):
                return False
            if not bypass_ok:
                return False
            return bool(self.settled and not self.ads_enabled)


_GUARD = RemoteAdGuard()


def get_ad_guard():
    return _GUARD
