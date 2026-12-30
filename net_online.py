import math
import base64, hashlib, json, os, select, socket, ssl, struct
import http.client, re, threading, time, urllib.error, urllib.request
from collections import deque
from urllib.parse import urlparse, quote

ONLINE_WORKER_URL = "https://stellararenapromobile.syedmohammedali1412.workers.dev"
_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC5B111"
_UA = "StellarArenaOverdrive/1.0"


def _ws_accept(key):
    return base64.b64encode(hashlib.sha1((key + _WS_GUID).encode("ascii")).digest()).decode("ascii")


def _mask_bytes(data, mask):
    n = len(data)
    if n == 0:
        return b""
    rep = (mask * ((n + 3) // 4))[:n]
    return (int.from_bytes(data, "big") ^ int.from_bytes(rep, "big")).to_bytes(n, "big")


def _encode_frame(payload, opcode=0x1):
    n = len(payload)
    hdr = bytearray([0x80 | (opcode & 0x0F)])
    if n < 126:
        hdr.append(0x80 | n)
    elif n < 65536:
        hdr.extend(struct.pack("!BH", 0x80 | 126, n))
    else:
        hdr.extend(struct.pack("!BQ", 0x80 | 127, n))
    mask = os.urandom(4)
    hdr.extend(mask)
    hdr.extend(_mask_bytes(payload, mask))
    return bytes(hdr)


def _try_pop_frame(buf):
    if len(buf) < 2:
        return None
    b0, b1 = buf[0], buf[1]
    fin, op = bool(b0 & 0x80), b0 & 0x0F
    masked, ln = bool(b1 & 0x80), b1 & 0x7F
    idx = 2
    if ln == 126:
        if len(buf) < 4:
            return None
        ln = struct.unpack_from("!H", buf, 2)[0]
        idx = 4
    elif ln == 127:
        if len(buf) < 10:
            return None
        ln = struct.unpack_from("!Q", buf, 2)[0]
        idx = 10
    need = idx + (4 if masked else 0) + ln
    if len(buf) < need:
        return None
    if masked:
        mask = bytes(buf[idx:idx + 4])
        idx += 4
        data = _mask_bytes(bytes(buf[idx:idx + ln]), mask)
    else:
        data = bytes(buf[idx:idx + ln])
    del buf[:need]
    return fin, op, data


def _ssl_context():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass
    for cap in ("/apex/com.android.conscrypt/cacerts", "/system/etc/security/cacerts"):
        if os.path.isdir(cap):
            try: return ssl.create_default_context(capath=cap)
            except Exception: pass
    return ssl.create_default_context()

def _open_raw_tcp(host, port, timeout=6.0):
    last_err = None
    per_t = min(float(timeout), 3.0)
    try:
        infos = socket.getaddrinfo(host, port, socket.AF_UNSPEC, socket.SOCK_STREAM)
    except Exception:
        infos = []
    for af, st, pr, _, sa in infos:
        s = None
        try:
            s = socket.socket(af, st, pr)
            s.settimeout(per_t)
            s.connect(sa)
            s.settimeout(timeout)
            try: s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except Exception: pass
            return s
        except Exception as exc:
            last_err = exc
            if s:
                try: s.close()
                except Exception: pass
    raw = socket.create_connection((host, port), timeout=timeout)
    try: raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception: pass
    if last_err and raw is None:
        raise last_err
    return raw


def _open_tls_sock(host, port, timeout=6.0):
    raw = _open_raw_tcp(host, port, timeout=timeout)
    return _ssl_context().wrap_socket(raw, server_hostname=host)


class _V4HTTPS(http.client.HTTPSConnection):
    def connect(self):
        raw = _open_raw_tcp(self.host, self.port, timeout=self.timeout or 5.5)
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)

def _http_post_json(path, payload, timeout=5.5):
    u = urlparse(ONLINE_WORKER_URL.rstrip("/") + path)
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    hdrs = {"Content-Type": "application/json", "User-Agent": _UA}
    if u.scheme == "https":
        conn = _V4HTTPS(u.hostname, u.port or 443, timeout=timeout, context=_ssl_context())
        try:
            conn.request("POST", u.path + (f"?{u.query}" if u.query else ""), body=body, headers=hdrs)
            raw = conn.getresponse().read(262144).decode("utf-8", errors="ignore")
            return json.loads(raw or "{}")
        finally:
            conn.close()
    req = urllib.request.Request(u.geturl(), data=body, method="POST", headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as resp:
        return json.loads(resp.read(262144).decode("utf-8", errors="ignore") or "{}")

def _http_get_json(path, timeout=5.0):
    u = urlparse(ONLINE_WORKER_URL.rstrip("/") + path)
    if u.scheme == "https":
        conn = _V4HTTPS(u.hostname, u.port or 443, timeout=timeout, context=_ssl_context())
        try:
            conn.request("GET", u.path + (f"?{u.query}" if u.query else ""), headers={"User-Agent": _UA})
            return json.loads(conn.getresponse().read(262144).decode("utf-8", errors="ignore") or "{}")
        finally: conn.close()
    with urllib.request.urlopen(urllib.request.Request(u.geturl(), headers={"User-Agent": _UA}), timeout=timeout, context=_ssl_context()) as resp:
        return json.loads(resp.read(262144).decode("utf-8", errors="ignore") or "{}")

_ONLINE_UID = ""
def get_online_dev_id(base_dev=""):
    global _ONLINE_UID
    if not _ONLINE_UID:
        try:
            from paths import get_user_data_dir
            up = os.path.join(get_user_data_dir(), "online_uid.key")
            if os.path.isfile(up):
                v = re.sub(r"[^A-Za-z0-9]", "", open(up, "r", encoding="utf-8").read())
                if len(v) >= 8: _ONLINE_UID = v[:8].upper()
            if not _ONLINE_UID:
                _ONLINE_UID = os.urandom(4).hex().upper()
                open(up, "w", encoding="utf-8").write(_ONLINE_UID)
        except Exception:
            _ONLINE_UID = os.urandom(4).hex().upper()
    pfx = re.sub(r"[^A-Za-z0-9_-]", "", str(base_dev or ""))[:8] or "PILOT"
    return (pfx + _ONLINE_UID)[:16]


def _get_online_sec():
    try:
        from paths import get_user_data_dir
        kp = os.path.join(get_user_data_dir(), "online_sec.key")
        if os.path.isfile(kp):
            v = open(kp, "r", encoding="utf-8").read().strip()
            if len(v) >= 16: return v
        v = os.urandom(16).hex()
        open(kp, "w", encoding="utf-8").write(v)
        return v
    except Exception:
        return os.urandom(16).hex()



def _san_in(d):
    if not isinstance(d, dict): return {}
    def _cn(v, lo, hi, df=0.0):
        try: f = float(v); return max(lo, min(hi, f)) if math.isfinite(f) else df
        except Exception: return df
    aa = d.get("aim_angle")
    return {
        "thrust": _cn(d.get("thrust", 0.0), 0.0, 1.3), "turn": _cn(d.get("turn", 0.0), -2.0, 2.0),
        "aim_angle": _cn(aa, -360.0, 720.0) if aa is not None else None,
        "brake": bool(d.get("brake", False)), "fire": bool(d.get("fire", False)),
        "ability": bool(d.get("ability", False)), "missile": bool(d.get("missile", False)),
        "ult": bool(d.get("ult", False)), "dash": bool(d.get("dash", False)),
    }

class _MiniWS:
    def __init__(self, path):
        u = urlparse(ONLINE_WORKER_URL)
        self.host = u.hostname or ""
        self.port = u.port or (443 if u.scheme == "https" else 80)
        self.use_tls = (u.scheme == "https")
        self.path = path
        self.state = "CONNECTING"
        self.stage = "RESOLVING"
        self.error = ""
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._tx_norm = deque(maxlen=64)
        self._tx_st = None
        self._tx_in = None
        self._tx_aud = deque(maxlen=6)
        self._rx = deque(maxlen=128)
        self._sock = None
        threading.Thread(target=self._run, daemon=True).start()

    def send_json(self, obj, droppable_key=None):
        if self.state in ("CLOSED", "FAILED"):
            return
        raw = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        with self._lock:
            if droppable_key == "st":
                self._tx_st = raw
            elif droppable_key == "in":
                self._tx_in = raw
            elif droppable_key == "aud":
                self._tx_aud.append(raw)
            else:
                self._tx_norm.append(raw)

    def pop_all(self):
        out = []
        with self._lock:
            while self._rx:
                out.append(self._rx.popleft())
        return out

    def close(self):
        self._stop.set()
        if self.state != "FAILED":
            self.state = "CLOSED"
        sock = self._sock
        if sock:
            try:
                sock.close()
            except Exception:
                pass

    def _handshake(self, sock):
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET {self.path} HTTP/1.1\r\n"
            f"Host: {self.host}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            f"User-Agent: {_UA}\r\n\r\n"
        ).encode("ascii")
        sock.sendall(req)
        raw = bytearray()
        while b"\r\n\r\n" not in raw:
            chunk = sock.recv(4096)
            if not chunk:
                raise RuntimeError("WS handshake closed")
            raw.extend(chunk)
            if len(raw) > 16384:
                raise RuntimeError("WS header too large")
        end = raw.find(b"\r\n\r\n")
        lines = raw[:end].decode("latin-1", errors="ignore").split("\r\n")
        if not lines or " 101 " not in (lines[0] + " "):
            body_hint = raw[end + 4:end + 68].decode("latin-1", errors="ignore").strip()
            raise RuntimeError(f"WS reject: {lines[0] if lines else 'empty'}" + (f" ({body_hint})" if body_hint else ""))
        hdrs = {}
        for ln in lines[1:]:
            if ":" in ln:
                k, v = ln.split(":", 1)
                hdrs[k.strip().lower()] = v.strip()
        if hdrs.get("sec-websocket-accept", "") != _ws_accept(key):
            raise RuntimeError("WS bad accept")
        return bytearray(raw[end + 4:])

    def _flush_tx(self, sock):
        batch = []
        with self._lock:
            while self._tx_norm:
                batch.append((True, self._tx_norm.popleft()))
            if self._tx_in is not None:
                batch.append((False, self._tx_in))
                self._tx_in = None
            if self._tx_st is not None:
                batch.append((False, self._tx_st))
                self._tx_st = None
            for _ in range(4):
                if self._tx_aud:
                    batch.append((False, self._tx_aud.popleft()))
        for idx, (is_norm, payload) in enumerate(batch):
            try:
                sock.sendall(_encode_frame(payload, 0x1))
            except (ssl.SSLWantWriteError, ssl.SSLWantReadError, BlockingIOError, socket.timeout):
                with self._lock:
                    for r_norm, r_pay in reversed(batch[idx:]):
                        if r_norm:
                            self._tx_norm.appendleft(r_pay)
                return
            except ssl.SSLError as se:
                if "timed out" in str(se).lower() or "want" in str(se).lower():
                    with self._lock:
                        for r_norm, r_pay in reversed(batch[idx:]):
                            if r_norm:
                                self._tx_norm.appendleft(r_pay)
                    return
                raise

    def _run(self):
        sock = None
        try:
            if self.use_tls:
                sock = _open_tls_sock(self.host, self.port, timeout=6.0)
            else:
                sock = socket.create_connection((self.host, self.port), timeout=6.0)
            self._sock = sock
            self.stage = "CONNECTING"
            rx_buf = self._handshake(sock)
            sock.settimeout(2.0)
            self.stage = "OPEN"
            self.state = "OPEN"
            frag_buf = bytearray()
            frag_op = 0
            last_ping = time.monotonic()
            last_rx = last_ping

            while not self._stop.is_set():
                self._flush_tx(sock)
                now = time.monotonic()
                if now - last_ping >= 15.0:
                    try:
                        sock.sendall(_encode_frame(b"", 0x9))
                    except (ssl.SSLWantWriteError, BlockingIOError, socket.timeout):
                        pass
                    last_ping = now
                if now - last_rx > 48.0:
                    raise RuntimeError("WS heartbeat timeout")
                with self._lock:
                    has_tx = bool(self._tx_norm or self._tx_st is not None or self._tx_in is not None or self._tx_aud)
                pending = False
                if self.use_tls:
                    try:
                        pending = sock.pending() > 0
                    except Exception:
                        pending = False
                while True:
                    fr = _try_pop_frame(rx_buf)
                    if fr is None:
                        break
                    last_rx = now
                    fin, op, data = fr
                    if op == 0x8:
                        self._stop.set()
                        break
                    elif op == 0x9:
                        try:
                            sock.sendall(_encode_frame(data[:125], 0xA))
                        except Exception:
                            pass
                    elif op == 0xA:
                        continue
                    elif op in (0x0, 0x1, 0x2):
                        if op != 0x0:
                            frag_buf = bytearray(data)
                            frag_op = op
                        else:
                            if len(frag_buf) + len(data) > 262144:
                                raise RuntimeError("WS frag overflow")
                            frag_buf.extend(data)
                        if fin and frag_op == 0x1:
                            try:
                                m = json.loads(frag_buf.decode("utf-8", "ignore"))
                                if isinstance(m, dict):
                                    with self._lock:
                                        self._rx.append(m)
                            except Exception:
                                pass
                            frag_buf = bytearray()
                            frag_op = 0
                if self._stop.is_set():
                    break
                if not pending:
                    r, _, _ = select.select([sock], [], [], 0.0 if has_tx else 0.015)
                    if not r:
                        continue
                try:
                    chunk = sock.recv(8192)
                except (socket.timeout, TimeoutError, BlockingIOError, ssl.SSLWantReadError, ssl.SSLWantWriteError):
                    continue
                except ssl.SSLError as se:
                    if "timed out" in str(se).lower():
                        continue
                    raise
                if not chunk:
                    break
                last_rx = time.monotonic()
                rx_buf.extend(chunk)
                while True:
                    fr = _try_pop_frame(rx_buf)
                    if fr is None:
                        break
                    fin, op, data = fr
                    if op == 0x8:
                        self._stop.set()
                        break
                    elif op == 0x9:
                        try:
                            sock.sendall(_encode_frame(data[:125], 0xA))
                        except Exception:
                            pass
                    elif op in (0x0, 0x1, 0x2):
                        if op != 0x0:
                            frag_buf = bytearray(data)
                            frag_op = op
                        else:
                            if len(frag_buf) + len(data) > 262144:
                                raise RuntimeError("WS frag overflow")
                            frag_buf.extend(data)
                        if fin and frag_op == 0x1:
                            try:
                                m = json.loads(frag_buf.decode("utf-8", "ignore"))
                                if isinstance(m, dict):
                                    with self._lock:
                                        self._rx.append(m)
                            except Exception:
                                pass
                            frag_buf = bytearray()
                            frag_op = 0
                if len(rx_buf) > 262144:
                    raise RuntimeError("RX overflow")
        except Exception as exc:
            if not self._stop.is_set():
                self.error = str(exc)[:80]
                self.state = "FAILED"
        finally:
            if sock:
                try:
                    sock.close()
                except Exception:
                    pass
            if self.state != "FAILED":
                self.state = "CLOSED"


class WorldLobby:
    def __init__(self):
        self._lock = threading.Lock()
        self._tok_lock = threading.Lock()
        self._act_lock = threading.Lock()
        self._inflight = set()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._started = False
        self._profile = {"dev": "", "name": "PILOT", "ship": "ship_first.png", "rank": "BRONZE", "rp": 0, "status": "IDLE", "sec": _get_online_sec()}
        self._fast_poll = False
        self.players = []
        self.count = 0
        self.incoming = None
        self.pending_out = ""
        self.online_ok = False
        self.error = ""
        self.toast = ""
        self._toast_until = 0.0
        self._match_ready = None
        self.rooms = []
        self.mm_waiting = False
        self._cb_fails = 0
        self._cb_until = 0.0
        self._act_ts = {}
        self._tok = ''
        self.room_pub_ok = False
        self.top_players = []
        self._top_ts = 0.0
        self._top_busy = False
        self.top_status = 'LOADING'

    def fetch_top_async(self, force=False):
        now = time.monotonic()
        if self._top_busy or (not force and now - self._top_ts < 15.0): return
        self._top_busy = True
        def _w():
            try:
                res = _http_get_json('/lobby/top')
                if res.get('ok'):
                    with self._lock: self.top_players = list(res.get('top') or [])[:20]; self._top_ts = time.monotonic(); self.top_status = 'OK'
                else: self.top_status = 'ERROR'
            except Exception: self.top_status = 'ERROR'
            finally: self._top_busy = False
        threading.Thread(target=_w, daemon=True).start()

    def get_top_players(self):
        with self._lock: return list(self.top_players)

    def start(self):
        if self._started:
            return
        self._started = True
        self._stop.clear()
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self):
        self._stop.set()
        self._wake.set()

    def set_profile(self, dev, name, ship="ship_first.png", rank="BRONZE", rp=0, status="IDLE"):
        changed = False
        with self._lock:
            nxt = {
                "dev": get_online_dev_id(dev),
                "name": str(name or "PILOT")[:12],
                "ship": str(ship or "ship_first.png"),
                "rank": str(rank or "BRONZE")[:14],
                "rp": int(rp or 0),
                "status": str(status or "IDLE")[:12],
                "sec": self._profile["sec"],
            }
            if nxt["status"] != self._profile["status"] or nxt["dev"] != self._profile["dev"]:
                changed = True
            self._profile = nxt
        if changed:
            self._wake.set()

    def set_fast_poll(self, active):
        flag = bool(active)
        if flag and not self._fast_poll:
            self._fast_poll = True
            self._wake.set()
        else:
            self._fast_poll = flag

    def _set_toast(self, txt, secs=3.2):
        with self._lock:
            self.toast = str(txt or "")[:40]
            self._toast_until = time.monotonic() + secs

    def get_snapshot(self):
        now = time.monotonic()
        with self._lock:
            my_dev = self._profile["dev"]
            toast = self.toast if now < self._toast_until else ""
            if not toast:
                self.toast = ""
            return {
                "players": [p for p in self.players if p.get("dev") != my_dev],
                "count": len([p for p in self.players if p.get("dev") != my_dev]),
                "rooms": list(self.rooms), "mm_waiting": self.mm_waiting,
                "incoming": dict(self.incoming) if self.incoming else None,
                "pending_out": self.pending_out,
                "online_ok": self.online_ok,
                "error": self.error,
                "toast": toast,
            }

    def pop_match_ready(self):
        with self._lock:
            m = self._match_ready
            self._match_ready = None
            return m

    def _ensure_tok(self, prof, tok):
        with self._tok_lock:
            with self._lock:
                cur = self._tok or tok
            if cur:
                return cur
            pr = _http_post_json('/lobby/ping', prof)
            if pr.get('ok') and pr.get('tok'):
                nt = str(pr['tok'])
                with self._lock:
                    self._tok, self.online_ok = nt, True
                return nt
            return ''

    def send_invite(self, to_dev, mode="ARCADE", arena="walls", meta=None, room_id=""):
        with self._lock:
            prof, tok = dict(self._profile), self._tok
            self.pending_out = str(to_dev)
        def _work(tok=tok):
            try:
                tok = self._ensure_tok(prof, tok)
                res = _http_post_json("/lobby/invite", {
                    "from_dev": prof["dev"], "tok": tok, "from_name": prof["name"],
                    "from_rank": prof["rank"], "to_dev": str(to_dev),
                    "mode": str(mode), "arena": str(arena), "room_id": str(room_id or ""), "meta": meta or {},
                })
                if res.get("ok"):
                    self._set_toast("INVITE SENT", 4.0)
                    self._wake.set()
                else:
                    with self._lock:
                        self.pending_out = ""
                    self._set_toast(res.get("err", "INVITE FAILED"), 3.2)
            except Exception:
                with self._lock:
                    self.pending_out = ""
                self._set_toast("NETWORK ERROR", 3.0)
        threading.Thread(target=_work, daemon=True).start()

    def respond_invite(self, invite_id, action, meta=None):
        act = str(action).upper()
        with self._lock:
            prof, tok = dict(self._profile), self._tok
            self.incoming = None
        def _work(tok=tok):
            try:
                tok = self._ensure_tok(prof, tok)
                res = _http_post_json("/lobby/respond", {
                    "dev": prof["dev"], "tok": tok, "invite_id": str(invite_id),
                    "action": act, "meta": meta or {},
                })
                if not res.get("ok"):
                    self._set_toast(res.get("err", "INVITE EXPIRED"), 3.0)
                    return
                if res.get("state") == "ACCEPTED" and res.get("room_id"):
                    with self._lock:
                        self._match_ready = {
                            "room_id": str(res["room_id"]),
                            "role": "client",
                            "my_slot": 2,
                            "mode": str(res.get("mode", "ARCADE")),
                            "arena": str(res.get("arena", "walls")),
                            "jk": str(res.get("jk", "")),
                            "peer_meta": res.get("host_meta") or {},
                        }
                else:
                    self._set_toast("INVITE DECLINED", 2.0)
            except Exception:
                self._set_toast("NETWORK ERROR", 3.0)
        threading.Thread(target=_work, daemon=True).start()

    def quick_match(self, mode="DUEL", arena="walls", meta=None, cancel=False):
        now = time.monotonic()
        if not cancel and now - self._act_ts.get("mm", 0.0) < 0.6: return
        self._act_ts["mm"] = now
        with self._lock:
            prof, tok = dict(self._profile), self._tok; self.mm_waiting = not cancel
        def _work(tok=tok):
            try:
                tok = self._ensure_tok(prof, tok)
                res = _http_post_json("/lobby/matchmake", {"dev": prof["dev"], "tok": tok, "mode": str(mode), "arena": str(arena), "meta": meta or {}, "cancel": bool(cancel)})
                if res.get("state") == "MATCHED" and res.get("room_id"):
                    with self._lock:
                        self.mm_waiting = False
                        self._match_ready = {"room_id": str(res["room_id"]), "role": "client", "my_slot": int(res.get("slot", 2)), "mode": str(res.get("mode", mode)), "arena": str(res.get("arena", arena)), "jk": str(res.get("jk", "")), "peer_meta": res.get("host_meta") or {}}
                elif cancel:
                    with self._lock: self.mm_waiting = False
                    self._set_toast("SEARCH CANCELLED", 2.0)
                elif res.get("ok"): self._set_toast("FINDING RIVAL...", 3.0); self._wake.set()
                else:
                    with self._lock: self.mm_waiting = False
                    self._set_toast(res.get("err", "MM ERROR"), 3.0)
            except Exception:
                with self._lock: self.mm_waiting = False
                self._set_toast("NETWORK ERROR", 3.0)
        threading.Thread(target=_work, daemon=True).start()

    def open_public_room(self, room_id, mode="COOP_WAVE", arena="walls", cnt=1, close=False):
        with self._lock: prof, tok = dict(self._profile), self._tok
        if close: self.room_pub_ok = False
        def _work(tok=tok):
            try:
                if prof.get("dev"):
                    tok = self._ensure_tok(prof, tok)
                res = _http_post_json("/lobby/room_open", {"room_id": str(room_id), "dev": prof["dev"], "tok": tok, "host_name": prof["name"], "mode": str(mode), "arena": str(arena), "cnt": int(cnt), "close": bool(close)})
                if not close:
                    self.room_pub_ok = bool(res.get("ok"))
                    if not res.get("ok") and res.get("err"): self._set_toast(res["err"], 3.0)
            except Exception:
                if not close: self.room_pub_ok = False
        threading.Thread(target=_work, daemon=True).start()

    def _loop(self):
        while not self._stop.is_set():
            with self._lock:
                prof = dict(self._profile)
                fast = self._fast_poll or bool(self.pending_out) or bool(self.incoming) or bool(self.mm_waiting)
            if prof["dev"] and time.monotonic() >= self._cb_until:
                try:
                    res = _http_post_json("/lobby/ping", prof)
                    if res.get("ok"):
                        with self._lock:
                            self._cb_fails = 0; self._tok = str(res.get("tok") or self._tok); self.rooms = list(res.get("rooms") or []); self.players = list(res.get("players") or [])
                            self.count = int(res.get("count", len(self.players)))
                            self.incoming = res.get("incoming")
                            if self.mm_waiting and not res.get("mm_active") and not res.get("outcome") and (time.monotonic() - self._act_ts.get("mm", 0.0)) > 4.0: self.mm_waiting = False
                            self.online_ok = True
                            self.error = ""
                        out = res.get("outcome")
                        if isinstance(out, dict):
                            st = out.get("state")
                            with self._lock:
                                self.pending_out = ""
                            if st == "ACCEPTED" and out.get("room_id"):
                                with self._lock:
                                    self._match_ready = {
                                        "room_id": str(out["room_id"]),
                                        "role": "host",
                                        "my_slot": 1,
                                        "mode": str(out.get("mode", "ARCADE")),
                                        "arena": str(out.get("arena", "walls")),
                                        "hk": str(out.get("hk", "")),
                                        "jk": str(out.get("jk", "")),
                                        "peer_meta": out.get("peer_meta") or {},
                                    }
                            elif st == "DECLINED":
                                self._set_toast(f"{out.get('peer_name', 'PILOT')} DECLINED", 3.2)
                except Exception as exc:
                    with self._lock:
                        self.online_ok = False; self._cb_fails += 1
                        if self._cb_fails >= 3: self._cb_until = time.monotonic() + 12.0; self.error = "RECONNECTING (12S)..."
                        else: self.error = str(exc)[:60]
            if prof["status"] == "IN MATCH":
                delay = 10.0
            elif fast or prof["status"] == "IN ROOM":
                delay = 2.5
            else:
                delay = 4.5
            self._wake.wait(delay)
            self._wake.clear()


_LOBBY = None


def get_world_lobby():
    global _LOBBY
    if _LOBBY is None:
        _LOBBY = WorldLobby()
    return _LOBBY


class OnlineSession:
    def __init__(self):
        self.is_online = True
        self.role, self.my_slot, self.local_ip = None, 1, "ONLINE"
        self.ws = None
        self.clients, self.slots_meta, self.client_inputs = {}, {}, {}
        self.connected = self.match_started = False
        self.start_payload = self.peer_meta = self.latest_match_over = None
        self.lan_mode, self.arena_mode, self.error = "COOP_WAVE", "walls", ""
        self.latest_input, self.latest_state = {}, {}
        self.peer_wants_rematch = self.peer_perk_ready = self.host_wave_go = self._host_rematch = False
        self.rematch_slots = set()
        self._events, self._pings, self._audio, self._chats = [], [], [], []
        self._last_state_ts = self._last_input_ts = 0.0
        self._my_meta = {}
        self._meta_sent = False
        self._host_confirmed_me = False
        self.room_id = ""
        self._ws_path = ""
        self._manual_close = False
        self._reconnect_tries = 0
        self._next_reconnect_at = 0.0
        self.rtt_ms = 0
        self._last_hb_ts = 0.0

    def open_room(self, room_id, role, my_slot, my_meta=None, lan_mode="COOP_WAVE", arena_mode="walls", hk="", jk=""):
        self.close()
        self._manual_close = False
        self.room_id = str(room_id)
        self.role = role
        self.my_slot = int(my_slot)
        self.lan_mode, self.arena_mode = lan_mode, arena_mode
        self._my_meta = dict(my_meta or {})
        self.slots_meta = {self.my_slot: dict(self._my_meta)} if self._my_meta else {}
        self._meta_sent = False
        self._host_confirmed_me = False
        self._reconnect_tries = 0
        self._next_reconnect_at = 0.0
        qs = f"?slot={self.my_slot}" + (f"&hk={quote(str(hk), safe='')}" if hk else "") + (f"&jk={quote(str(jk), safe='')}" if jk else "")
        self._ws_path = f"/room/{quote(self.room_id, safe='')}{qs}"
        self.ws = _MiniWS(self._ws_path)
        return True

    def _try_reconnect(self):
        if self._manual_close or not self._ws_path:
            return False
        low_e = str(getattr(self.ws, "error", "") or "").lower()
        if any(tok in low_e for tok in ("403", "409", "room full", "host active", "forbidden")):
            return False
        now = time.monotonic()
        if self._reconnect_tries >= 3:
            return False
        if self._next_reconnect_at <= 0.0:
            delay = (0.6, 1.2, 2.4)[self._reconnect_tries]
            self._next_reconnect_at = now + delay
            self.error = f"RECONNECTING ({self._reconnect_tries + 1}/3)..."
            return True
        if now >= self._next_reconnect_at:
            self._reconnect_tries += 1
            self._next_reconnect_at = 0.0
            self._meta_sent = False
            self._host_confirmed_me = False
            self.ws = _MiniWS(self._ws_path)
        return True

    def poll_connect(self):
        if not self.ws:
            return "IDLE"
        if self.ws.state == "OPEN":
            self._reconnect_tries = 0
            self._next_reconnect_at = 0.0
            return "ROOM_READY" if self.connected else "WAITING_HOST"
        if self.ws.state in ("FAILED", "CLOSED"):
            if not self._manual_close and self._try_reconnect():
                return "CONNECTING"
            self.error = self.ws.error or "DISCONNECTED"
            return "FAILED"
        return "CONNECTING"

    def send_json(self, obj, slot=None, droppable=False):
        if not self.ws:
            return
        pkt = dict(obj)
        pkt["_slot"] = self.my_slot
        if slot is not None:
            pkt["_to"] = int(slot)
        t = pkt.get("type")
        dkey = t if (droppable and t in ("st", "in", "aud")) else None
        self.ws.send_json(pkt, droppable_key=dkey)

    def _broadcast_lobby(self):
        if self.role == "host":
            self.send_json({
                "type": "lobby", "mode": self.lan_mode, "arena": self.arena_mode,
                "slots": {str(k): v for k, v in self.slots_meta.items()},
            })

    def poll(self):
        if not self.ws:
            return
        if self.ws.state == "OPEN":
            self._reconnect_tries = 0
            self._next_reconnect_at = 0.0
        elif self.ws.state in ("FAILED", "CLOSED"):
            if not self._manual_close and self._try_reconnect():
                return
            self.error = self.ws.error or "CONNECTION LOST"
            self.connected = False
            return
        now = time.monotonic()
        if self.ws.state == "OPEN" and self.clients and (now - self._last_hb_ts) > 1.5:
            self._last_hb_ts = now
            self.send_json({"type": "hb", "t": round(now, 4)})
        for msg in self.ws.pop_all():
            self._handle_ws_msg(msg)

    def _handle_ws_msg(self, msg):
        to = msg.get("_to")
        if to is not None and int(to) != self.my_slot:
            return
        t = msg.get("type")
        if t == "hb":
            if "t" in msg and "_slot" in msg:
                self.send_json({"type": "hba", "t": msg["t"]}, slot=int(msg["_slot"]))
            return
        if t == "hba":
            if "t" in msg:
                self.rtt_ms = max(1, min(999, int((time.monotonic() - float(msg["t"])) * 1000)))
            return
        if t == "peers":
            if msg.get("you"):
                old_sl = self.my_slot
                self.my_slot = int(msg["you"])
                self._host_confirmed_me = False
                self.slots_meta.pop(0, None)
                if old_sl != self.my_slot:
                    self.slots_meta.pop(old_sl, None)
                    self._meta_sent = False
                if self._my_meta:
                    self.slots_meta[self.my_slot] = dict(self._my_meta)
            for s in msg.get("slots", []):
                sl = int(s)
                if sl != self.my_slot:
                    self.clients[sl] = True
            self.connected = bool(self.clients)
            if self.role == "host" and self.clients:
                for sl in list(self.clients.keys()):
                    self.send_json({"type": "assign", "slot": sl, "mode": self.lan_mode, "arena": self.arena_mode}, sl)
                self._broadcast_lobby()
            elif self.role == "client" and 1 in self.clients and self._my_meta and not self._meta_sent:
                self.send_meta(self._my_meta)
                self._meta_sent = True
            return
        if t == "joined":
            sl = int(msg.get("slot", 0))
            if sl and sl != self.my_slot:
                self.clients[sl] = True
                self.connected = True
                if self.role == "host":
                    self.send_json({"type": "assign", "slot": sl, "mode": self.lan_mode, "arena": self.arena_mode}, sl)
                    self._broadcast_lobby()
                elif self.role == "client" and sl == 1 and self._my_meta and not self._meta_sent:
                    self.send_meta(self._my_meta)
                    self._meta_sent = True
            return
        if t == "left":
            sl = int(msg.get("slot", 0))
            for d in (self.clients, self.slots_meta, self.client_inputs):
                d.pop(sl, None)
            self.rematch_slots.discard(sl)
            if self.role == "host":
                if self._host_rematch and self.clients and all(s in self.rematch_slots for s in self.clients):
                    self.peer_wants_rematch = True
                    self.send_json({"type": "rematch", "v": True, "all": True})
                self._broadcast_lobby()
                self.connected = bool(self.clients)
            elif sl == 1:
                self._meta_sent = False
                self._host_confirmed_me = False
                self.connected = False
            return
        if t == "aud":
            pkt = msg.get("d", {})
            if isinstance(pkt, dict):
                pkt["slot"] = int(msg.get("_slot", 2))
                self._audio.append(pkt)
            return
        if "_slot" not in msg:
            return
        src = int(msg["_slot"])
        if self.role == "client" and src != 1 and t in ("start", "over", "st", "lobby", "assign", "ev", "rematch"):
            return
        if self.role == "host":
            self._handle_host_msg(src, msg)
        else:
            self._handle_client_msg(msg)

    def _handle_host_msg(self, slot, msg):
        t = msg.get("type")
        if t == "meta":
            d = msg.get("d")
            if isinstance(d, dict):
                self.slots_meta[slot] = d
            self.peer_meta = d
            self._broadcast_lobby()
        elif t == "in":
            self.client_inputs[slot] = _san_in(msg.get("d"))
            if slot == 2:
                self.latest_input = self.client_inputs[slot]
        elif t == "ping":
            pkt = {"slot": slot, "txt": str(msg.get("txt", ""))[:18]}
            self._pings.append(pkt)
            self.send_json({"type": "ping", **pkt})
        elif t == "chat":
            pkt = {"slot": slot, "name": str(msg.get("name", f"P{slot}"))[:12], "txt": str(msg.get("txt", ""))[:36]}
            self._chats.append(pkt)
            self.send_json({"type": "chat", **pkt})
        elif t == "rematch":
            if msg.get("v", True):
                self.rematch_slots.add(slot)
            else:
                self.rematch_slots.discard(slot)
            if self._host_rematch and self.clients and all(s in self.rematch_slots for s in self.clients):
                self.peer_wants_rematch = True
                self.send_json({"type": "rematch", "v": True, "all": True})

    def _handle_client_msg(self, msg):
        t = msg.get("type")
        if t == "assign":
            old_sl = self.my_slot
            new_sl = int(msg.get("slot", 2))
            if old_sl != new_sl:
                self.slots_meta.pop(old_sl, None)
                self._host_confirmed_me = False
                self._meta_sent = False
            self.my_slot = new_sl
            self.lan_mode = msg.get("mode", self.lan_mode)
            self.arena_mode = msg.get("arena", self.arena_mode)
            if self._my_meta:
                self.slots_meta[self.my_slot] = dict(self._my_meta)
            if self.my_slot and self._my_meta and not self._host_confirmed_me and not self._meta_sent:
                self.send_meta(self._my_meta)
                self._meta_sent = True
        elif t == "lobby":
            self.lan_mode = msg.get("mode", self.lan_mode)
            self.arena_mode = msg.get("arena", self.arena_mode)
            raw_slots = {int(k): v for k, v in msg.get("slots", {}).items()}
            self._host_confirmed_me = (self.my_slot in raw_slots)
            self.slots_meta = raw_slots
            if self._my_meta and self.my_slot not in self.slots_meta:
                self.slots_meta[self.my_slot] = dict(self._my_meta)
        elif t == "start":
            self.match_started, self.start_payload = True, msg
        elif t == "st":
            self.latest_state = msg.get("d", {})
        elif t == "ev":
            self._events.append(msg.get("d", {}))
        elif t == "over":
            self.latest_match_over = msg.get("d", {})
        elif t == "ping":
            self._pings.append({"slot": int(msg.get("slot", 1)), "txt": str(msg.get("txt", ""))[:18]})
        elif t == "chat":
            self._chats.append({"slot": int(msg.get("slot", 1)), "name": str(msg.get("name", "PILOT"))[:12], "txt": str(msg.get("txt", ""))[:36]})
        elif t == "rematch":
            if msg.get("all"):
                self.peer_wants_rematch = True
            elif not msg.get("v", True):
                self.peer_wants_rematch = False

    def send_meta(self, meta):
        self.send_json({"type": "meta", "d": meta})

    def send_start_match(self, lan_mode, arena_mode):
        self.lan_mode, self.arena_mode, self.match_started = lan_mode, arena_mode, True
        self.send_json({
            "type": "start", "mode": lan_mode, "arena": arena_mode,
            "slots": {str(k): v for k, v in self.slots_meta.items()},
        })

    def send_input(self, inp):
        now = time.monotonic()
        if now - self._last_input_ts >= 0.04:
            self._last_input_ts = now
            self.send_json({"type": "in", "d": inp}, droppable=True)

    def send_state(self, state):
        now = time.monotonic()
        if now - self._last_state_ts >= 0.048:
            self._last_state_ts = now
            self.send_json({"type": "st", "d": state}, droppable=True)

    def send_event(self, ev):
        self.send_json({"type": "ev", "d": ev})

    def send_audio(self, pkt): self.send_json({"type": "aud", "d": pkt}, droppable=True)
    def pop_audio(self): a = list(self._audio); self._audio.clear(); return a
    def pop_events(self):
        evs = list(self._events)
        self._events.clear()
        return evs

    def close(self):
        self._manual_close = True
        if self.ws:
            try:
                self.ws.close()
            except Exception:
                pass
            self.ws = None
        for d in (self.clients, self.slots_meta, self.client_inputs):
            d.clear()
        for lst in (self._events, self._pings, self._audio, self._chats):
            lst.clear()
        self.rematch_slots.clear()
        self.connected = False
        self.match_started = False
        self.start_payload = self.peer_meta = self.latest_match_over = None
        self.latest_input, self.latest_state = {}, {}
        self.peer_wants_rematch = self.peer_perk_ready = self.host_wave_go = self._host_rematch = False
        self._meta_sent = self._host_confirmed_me = False
        self.error = ""
        self.role, self.my_slot, self.room_id, self._ws_path = None, 1, "", ""
        self._reconnect_tries = 0
        self._next_reconnect_at = 0.0
        self.rtt_ms = 0
        self._last_hb_ts = 0.0

    def get_conn_stage(self):
        if not self.ws:
            return "IDLE"
        st = self.poll_connect()
        if st == "FAILED":
            return "FAILED"
        if st == "CONNECTING":
            return "CONNECTING" if self._reconnect_tries > 0 else getattr(self.ws, "stage", "RESOLVING")
        if st == "WAITING_HOST":
            return "HANDSHAKE"
        if st == "ROOM_READY":
            if self.role == "host":
                if self.clients and all(sl in self.slots_meta for sl in self.clients):
                    return "LIVE"
            elif 1 in self.slots_meta and getattr(self, "_host_confirmed_me", False):
                return "LIVE"
            return "SYNCING"
        return "IDLE"

    def send_ping(self, txt):
        pkt = {"slot": self.my_slot, "txt": str(txt)[:18]}
        if self.role == "host":
            self._pings.append(pkt)
        self.send_json({"type": "ping", "txt": pkt["txt"]})

    def pop_pings(self):
        out = list(self._pings); self._pings.clear(); return out

    def send_chat(self, name, txt):
        pkt = {"slot": self.my_slot, "name": str(name)[:12], "txt": str(txt)[:36]}
        if self.role == "host": self._chats.append(pkt)
        self.send_json({"type": "chat", "name": pkt["name"], "txt": pkt["txt"]})

    def pop_chat(self):
        out = list(self._chats); self._chats.clear(); return out

    def send_match_over(self, payload): self.send_json({"type": "over", "d": payload})

    def flush_tx_wait(self, sec=0.4):
        t0 = time.monotonic()
        while time.monotonic() - t0 < min(0.6, float(sec)):
            self.poll()
            ws = self.ws
            if ws:
                with ws._lock:
                    if not ws._tx_norm:
                        break
            time.sleep(0.02)
        time.sleep(0.04)

    def send_rematch(self, val=True):
        if self.role == "host":
            self._host_rematch = bool(val)
            if not val: self.send_json({"type": "rematch", "v": False, "all": False})
            elif self.clients and all(s in self.rematch_slots for s in self.clients):
                self.peer_wants_rematch = True; self.send_json({"type": "rematch", "v": True, "all": True})
        else:
            self.send_json({"type": "rematch", "v": bool(val)})

    def reset_match_flags(self):
        self.latest_match_over, self.latest_state = None, {}
        self.peer_wants_rematch = self.peer_perk_ready = self.host_wave_go = self._host_rematch = False
        self.rematch_slots.clear(); self._events.clear()
