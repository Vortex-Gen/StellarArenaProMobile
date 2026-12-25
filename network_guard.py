import hashlib
import json
import socket
import threading
import time
import urllib.parse
import urllib.request
from paths import is_android

# Apna Cloudflare Worker HTTPS URL yahan daalo deploy karne ke baad:
AD_GUARD_URL = "https://stellar-guard.syedmohammedali1412.workers.dev"
ALLOW_BYPASS_IN_RELEASE = False
# Optional: Apna 16-char DEV ID (Settings ke bottom me dikhega) yahan bhi daal sakte ho:
OWNER_DEVICE_IDS = set()
CHECK_INTERVAL_SEC = 30.0
HTTP_TIMEOUT_SEC = 1.6
PENDING_GRACE_SEC = 2.2
NET_CACHE_SEC = 12.0



def _get_ssl_ctx():
    try:
        from net_online import _ssl_context
        return _ssl_context()
    except Exception:
        import ssl; return ssl.create_default_context()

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
        self._dev_id_cached = None
        self.ads_enabled = True
        self.checking = False
        self.last_check_ts = 0.0
        self.last_transport = ""
        self.last_mode = "default"
        self._pending_since = time.monotonic()
        self._net_cache = ("wifi", True, True)
        self._net_cache_ts = 0.0
        self._req_gen = 0
        self.settled = False
        self._apply_local_owner_check()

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

    def get_device_id(self):
        if self._dev_id_cached:
            return self._dev_id_cached
        raw = ""
        if is_android():
            try:
                from jnius import autoclass
                PA = autoclass("org.kivy.android.PythonActivity")
                act = PA.mActivity
                if act is not None:
                    Secure = autoclass("android.provider.Settings$Secure")
                    aid = Secure.getString(act.getContentResolver(), Secure.ANDROID_ID)
                    if aid:
                        raw = f"AND:{aid}"
            except Exception:
                raw = ""
        if not raw:
            try:
                raw = f"HOST:{socket.gethostname()}"
            except Exception:
                raw = "HOST:LOCAL"
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16].upper()
        if is_android() and raw.startswith("AND:"):
            self._dev_id_cached = digest
        return digest

    def _is_local_owner(self):
        if not OWNER_DEVICE_IDS:
            return False
        return self.get_device_id() in {x.strip().upper() for x in OWNER_DEVICE_IDS}

    def _apply_local_owner_check(self):
        if self._is_local_owner():
            self.ads_enabled = False
            self.settled = True
            self.last_mode = "owner_device"
            return True
        self.settled = not self._bypass_url_active()
        return False

    def _bypass_url_active(self, url_val=None):
        u = (self.url if url_val is None else url_val).strip()
        if not u.startswith("https://") or "YOUR-WORKER" in u:
            return False
        return bool(ALLOW_BYPASS_IN_RELEASE or self._is_debug_build())

    def set_url(self, url):
        new_url = (url or "").strip()
        with self._lock:
            self.url = new_url
            self._req_gen += 1
            self.checking = False
            if self._apply_local_owner_check():
                return
            self.ads_enabled = True
            if not self._bypass_url_active(new_url):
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

    def on_foreground(self):
        self._net_cache_ts = 0.0
        self.refresh_async(force=True)

    def refresh_async(self, force=False):
        is_owner = self._is_local_owner()
        st = self.get_network_state(verify_tcp=False)
        transport, connected = st["transport"], st["connected"]
        bypass_ok = self._bypass_url_active()
        with self._lock:
            now = time.monotonic()
            self.last_transport = transport
            if is_owner:
                self.ads_enabled = False
                self.settled = True
                self.last_mode = "owner_device"
                if (not bypass_ok) or (not connected) or transport == "none":
                    return
            elif (not connected) or transport == "none":
                self._req_gen += 1
                self.checking = False
                self.ads_enabled = True
                self.settled = True
                self.last_mode = "offline"
                return
            elif not bypass_ok:
                self._req_gen += 1
                self.checking = False
                self.ads_enabled = True
                self.settled = True
                self.last_mode = "mobile_live" if transport == "mobile" else "no_guard_url"
                return
            if self.checking and not force:
                return
            if (not force) and (now - self.last_check_ts) < CHECK_INTERVAL_SEC:
                return
            self._req_gen += 1
            gen = self._req_gen
            self.checking = True
            self.last_check_ts = now
            sep = "&" if "?" in self.url else "?"
            dev_q = urllib.parse.quote(self.get_device_id())
            url_now = f"{self.url}{sep}dev={dev_q}&t={urllib.parse.quote(transport)}"
        self._start_worker(gen, url_now)

    def _start_worker(self, gen, url_now):
        is_owner_now = self._is_local_owner()
        def _worker():
            new_ads = True
            new_mode = "fallback_live"
            try:
                req = urllib.request.Request(url_now, headers={"User-Agent": "StellarArenaOverdrive/1.0"})
                with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SEC, context=_get_ssl_ctx()) as resp:
                    data = json.loads(resp.read(4096).decode("utf-8", errors="ignore"))
                    if isinstance(data, dict) and "ads" in data:
                        new_ads = bool(data["ads"])
                        new_mode = str(data.get("mode", "bypass" if not new_ads else "live"))
            except Exception:
                new_ads = True
                new_mode = "timeout_live"
            finally:
                with self._lock:
                    if gen == self._req_gen:
                        if is_owner_now:
                            self.ads_enabled = False
                            self.last_mode = "owner_device"
                        else:
                            self.ads_enabled = new_ads
                            self.last_mode = new_mode
                        self.settled = True
                        self.checking = False
        threading.Thread(target=_worker, daemon=True).start()

    def _sync_transport_transition(self):
        is_owner = self._is_local_owner()
        st = self.get_network_state(verify_tcp=False)
        transport, connected = st["transport"], st["connected"]
        bypass_ok = self._bypass_url_active()
        need_refresh = False
        with self._lock:
            if is_owner:
                self.ads_enabled = False
                self.settled = True
                self.last_mode = "owner_device"
            if transport != self.last_transport:
                self.last_transport = transport
                if is_owner:
                    need_refresh = bool(bypass_ok and connected and transport != "none")
                elif (not connected) or transport == "none":
                    self._req_gen += 1
                    self.checking = False
                    self.ads_enabled = True
                    self.settled = True
                    self.last_mode = "offline"
                elif bypass_ok:
                    self.settled = False
                    self._pending_since = time.monotonic()
                    need_refresh = True
        if need_refresh:
            self.refresh_async(force=True)
        return transport

    def wait_settled(self, timeout=1.8):
        if self._is_local_owner():
            return
        transport = self._sync_transport_transition()
        if transport == "none":
            return
        t0 = time.monotonic()
        while (time.monotonic() - t0) < timeout:
            with self._lock:
                if self.settled:
                    return
            time.sleep(0.05)

    def is_ads_allowed(self):
        if self._is_local_owner():
            return False
        self._sync_transport_transition()
        bypass_ok = self._bypass_url_active()
        with self._lock:
            if not bypass_ok:
                return True
            if (not self.settled) and (time.monotonic() - self._pending_since) < PENDING_GRACE_SEC:
                return False
            return bool(self.ads_enabled)

    def is_home_bypass(self):
        if self._is_local_owner():
            return True
        transport = self._sync_transport_transition()
        if transport == "none" or not self._bypass_url_active():
            return False
        with self._lock:
            return bool(self.settled and not self.ads_enabled)


_GUARD = RemoteAdGuard()


def get_ad_guard():
    return _GUARD
