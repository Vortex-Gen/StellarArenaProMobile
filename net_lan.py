import math
import json, socket, threading, time, weakref
from paths import is_android
from platform_android import acquire_multicast_lock, release_multicast_lock

LAN_TCP_PORT, LAN_UDP_PORT, MAX_LAN_PLAYERS = 45454, 45455, 4
_ACTIVE_LAN_SESSIONS = weakref.WeakSet()

def get_active_lan_sessions():
    return [s for s in list(_ACTIVE_LAN_SESSIONS) if s.connected or s.role == "host"]

def _all_local_ips():
    ips = []
    if is_android():
        try:
            from jnius import autoclass
            ifaces = autoclass("java.net.NetworkInterface").getNetworkInterfaces()
            while ifaces and ifaces.hasMoreElements():
                addrs = ifaces.nextElement().getInetAddresses()
                while addrs and addrs.hasMoreElements():
                    a = addrs.nextElement()
                    ha = str(a.getHostAddress() or "")
                    if "." in ha and not ha.startswith("127.") and ":" not in ha:
                        ips.append(ha)
        except Exception: pass
        try:
            from jnius import autoclass
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            wm = act.getApplicationContext().getSystemService(autoclass("android.content.Context").WIFI_SERVICE)
            ip_i = int(wm.getConnectionInfo().getIpAddress())
            if ip_i:
                w_ip = ".".join(str((ip_i >> (8 * k)) & 0xFF) for k in range(4))
                if not w_ip.startswith("0.") and w_ip not in ips: ips.insert(0, w_ip)
        except Exception: pass
    for target in ("8.8.8.8", "192.168.43.1", "192.168.1.1", "192.168.0.1", "10.0.0.1"):
        s = None
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect((target, 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127.") and ip not in ips: ips.append(ip)
        except Exception: pass
        finally:
            if s:
                try: s.close()
                except Exception: pass
    return ips

def get_local_ip():
    ips = _all_local_ips()
    for pfx in ("192.168.", "10.", "172."):
        for ip in ips:
            if ip.startswith(pfx): return ip
    if ips: return ips[0]
    try: return socket.gethostbyname(socket.gethostname())
    except Exception: return "127.0.0.1"

def _tune_tcp(sock):
    for opt in ((socket.IPPROTO_TCP, socket.TCP_NODELAY, 1), (socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)):
        try: sock.setsockopt(*opt)
        except Exception: pass

def _reuse_sock(sock):
    for name in ("SO_REUSEADDR", "SO_REUSEPORT"):
        if hasattr(socket, name):
            try: sock.setsockopt(socket.SOL_SOCKET, getattr(socket, name), 1)
            except Exception: pass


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

class LanSession:
    def __init__(self):
        self._lock = threading.Lock()
        self._conn_gen = 0
        self.role, self.my_slot, self.local_ip = None, 1, get_local_ip()
        self.server_sock = self.conn_sock = self.udp_sock = None
        self.clients, self.slots_meta, self.client_inputs = {}, {}, {}
        self._client_rx, self._client_tx, self._client_drop, self._client_last_rx = {}, {}, {}, {}
        self.connected = self.match_started = False
        self.start_payload = self.peer_meta = self.latest_match_over = None
        self.lan_mode, self.arena_mode, self.error = "COOP_WAVE", "walls", ""
        self.latest_input, self.latest_state, self.discovered_rooms = {}, {}, {}
        self.peer_wants_rematch = self.peer_perk_ready = self.host_wave_go = self._host_rematch = False
        self.rematch_slots = set()
        self._rx_buf, self._tx_buf, self._tx_drop = b"", b"", b""
        self._events, self._pings, self._audio, self._chats = [], [], [], []
        self.rtt_ms = 0
        self._last_bcast = self._last_state_ts = self._last_rx_ts = self._last_hb_tx = 0.0
        self._last_poll_ts = time.monotonic()
        self._room_name, self._connect_state, self._connect_sock, self._connect_err = "STELLAR SQUAD", "IDLE", None, ""
        _ACTIVE_LAN_SESSIONS.add(self)

    def host(self, room_name="STELLAR SQUAD", host_meta=None, lan_mode="COOP_WAVE", arena_mode="walls"):
        self.close()
        acquire_multicast_lock()
        self.local_ip = get_local_ip()
        self.role, self.my_slot, self.lan_mode, self.arena_mode = "host", 1, lan_mode, arena_mode
        self.slots_meta, self._room_name = ({1: host_meta} if host_meta else {}), room_name
        try:
            self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            _reuse_sock(self.server_sock)
            self.server_sock.bind(("0.0.0.0", LAN_TCP_PORT))
            self.server_sock.listen(4)
            self.server_sock.setblocking(False)
            self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            self.udp_sock.setblocking(False)
            return True
        except Exception as exc:
            self.error = str(exc)
            self.close()
            return False

    def start_discovery(self):
        self.close()
        acquire_multicast_lock()
        self.role = "client"
        self.local_ip = get_local_ip()
        try:
            self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            _reuse_sock(self.udp_sock)
            self.udp_sock.bind(("0.0.0.0", LAN_UDP_PORT))
            self.udp_sock.setblocking(False)
        except Exception as exc:
            self.error = str(exc)

    def poll_discovery(self):
        if not self.udp_sock or self.role == "host":
            return
        now = time.monotonic()
        for _ in range(16):
            try:
                data, addr = self.udp_sock.recvfrom(512)
                info = json.loads(data.decode("utf-8", errors="ignore"))
                if isinstance(info, dict) and "room" in info:
                    self.discovered_rooms[addr[0]] = {
                        "name": str(info["room"])[:16],
                        "cnt": int(info.get("cnt", 1)),
                        "max": int(info.get("max", MAX_LAN_PLAYERS)),
                        "ts": now,
                    }
            except Exception:
                break
        for rip in [k for k, v in self.discovered_rooms.items() if now - v["ts"] > 4.0]:
            del self.discovered_rooms[rip]

    def connect_async(self, ip):
        with self._lock:
            self._conn_gen += 1
            gen = self._conn_gen
            if self._connect_sock:
                try: self._connect_sock.close()
                except Exception: pass
                self._connect_sock = None
            self.role = "client"
            self._connect_state, self._connect_err, self.error = "CONNECTING", "", ""
        target_ip = ip.strip()

        def _worker():
            s = None
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(3.2)
                s.connect((target_ip, LAN_TCP_PORT))
                _tune_tcp(s)
                s.setblocking(False)
                with self._lock:
                    if gen == self._conn_gen and self.role == "client":
                        self._connect_sock, self._connect_state = s, "CONNECTED"
                        s = None
            except Exception as exc:
                with self._lock:
                    if gen == self._conn_gen:
                        self._connect_err, self._connect_state = str(exc), "FAILED"
            finally:
                if s:
                    try: s.close()
                    except Exception: pass

        threading.Thread(target=_worker, daemon=True).start()

    def poll_connect(self):
        with self._lock:
            st = self._connect_state
            if st == "CONNECTED" and self._connect_sock:
                if self.conn_sock:
                    try: self.conn_sock.close()
                    except Exception: pass
                self.conn_sock, self._connect_sock = self._connect_sock, None
                self.connected, self._connect_state = True, "IDLE"
                self._tx_buf, self._tx_drop, self._rx_buf = b"", b"", b""
                now = time.monotonic()
                self._last_rx_ts = self._last_hb_tx = now
                return "CONNECTED"
            if st == "FAILED":
                self.error, self._connect_state = self._connect_err, "IDLE"
                return "FAILED"
            return st

    def _flush_sock(self, sock, buf):
        if not sock or not buf:
            return buf, True
        try:
            sent = sock.send(buf)
            return (buf[sent:], True) if sent > 0 else (buf, False)
        except BlockingIOError:
            return buf, True
        except Exception:
            return b"", False

    def _drop_client(self, slot):
        cs = self.clients.pop(slot, None)
        if cs:
            try: cs.close()
            except Exception: pass
        for d in (self._client_rx, self._client_tx, self._client_drop, self._client_last_rx, self.slots_meta, self.client_inputs):
            d.pop(slot, None)
        self.rematch_slots.discard(slot)
        if self._host_rematch and self.clients and all(s in self.rematch_slots for s in self.clients):
            self.peer_wants_rematch = True
            self.send_json({"type": "rematch", "v": True, "all": True})
        self._broadcast_lobby()
        if self.match_started and not self.clients:
            self.connected = False

    def send_json(self, obj, slot=None, droppable=False):
        raw = (json.dumps(obj, separators=(",", ":")) + "\n").encode("utf-8")
        if self.role == "host":
            targets = [slot] if slot is not None else list(self.clients.keys())
            for sl in targets:
                cs = self.clients.get(sl)
                if not cs:
                    continue
                rel = self._client_tx.get(sl, b"")
                if droppable:
                    if len(rel) < 32768:
                        self._client_drop[sl] = raw
                else:
                    if len(rel) + len(raw) > 262144:
                        self._drop_client(sl)
                        continue
                    rel += raw
                rel, ok = self._flush_sock(cs, rel)
                if not ok:
                    self._drop_client(sl)
                    continue
                self._client_tx[sl] = rel
                if not rel and self._client_drop.get(sl):
                    drp, ok2 = self._flush_sock(cs, self._client_drop[sl])
                    if not ok2:
                        self._drop_client(sl)
                        continue
                    self._client_drop[sl] = drp
        elif self.conn_sock:
            if droppable:
                if len(self._tx_buf) < 8192:
                    self._tx_drop = raw
            else:
                if len(self._tx_buf) + len(raw) > 262144:
                    self.connected = False
                    return
                self._tx_buf += raw
            self._tx_buf, ok = self._flush_sock(self.conn_sock, self._tx_buf)
            if not ok:
                self.connected = False
                return
            if not self._tx_buf and self._tx_drop:
                self._tx_drop, ok2 = self._flush_sock(self.conn_sock, self._tx_drop)
                if not ok2:
                    self.connected = False

    def _broadcast_lobby(self):
        if self.role == "host":
            self.send_json({"type": "lobby", "mode": self.lan_mode, "arena": self.arena_mode, "slots": {str(k): v for k, v in self.slots_meta.items()}})

    def poll(self):
        now = time.monotonic()
        if self._last_poll_ts > 0.0 and now - self._last_poll_ts > 1.5:
            self._last_rx_ts = now
            for k_rx in list(self._client_last_rx.keys()):
                self._client_last_rx[k_rx] = now
        self._last_poll_ts = now
        if self.role == "host":
            if self.udp_sock and not self.match_started and now - self._last_bcast > 0.75:
                self._last_bcast = now
                pkt = json.dumps({"room": self._room_name, "cnt": 1 + len(self.clients), "max": MAX_LAN_PLAYERS}).encode("utf-8")
                bcasts = {"255.255.255.255", "192.168.43.255", "192.168.49.255"}
                for lip in _all_local_ips() + [self.local_ip]:
                    if lip.count(".") == 3 and not lip.startswith("127."):
                        bcasts.add(lip.rsplit(".", 1)[0] + ".255")
                for b_ip in bcasts:
                    try: self.udp_sock.sendto(pkt, (b_ip, LAN_UDP_PORT))
                    except Exception: pass
            while self.server_sock and len(self.clients) < MAX_LAN_PLAYERS - 1:
                try:
                    cs, _ = self.server_sock.accept()
                    _tune_tcp(cs)
                    cs.setblocking(False)
                    slot = next((s for s in (2, 3, 4) if s not in self.clients), None)
                    if slot is None:
                        cs.close()
                        break
                    self.clients[slot] = cs
                    self._client_rx[slot], self._client_tx[slot], self._client_drop[slot] = b"", b"", b""
                    self._client_last_rx[slot] = now
                    self.connected = True
                    self.send_json({"type": "assign", "slot": slot, "mode": self.lan_mode, "arena": self.arena_mode}, slot)
                    self._broadcast_lobby()
                except Exception:
                    break
            if self.clients and now - self._last_hb_tx > 1.2:
                self._last_hb_tx = now
                for sl in list(self.clients.keys()):
                    if not self._client_tx.get(sl) and not self._client_drop.get(sl):
                        self.send_json({"type": "hb", "t": round(now, 4)}, slot=sl, droppable=True)
            for slot, cs in list(self.clients.items()):
                if self._client_tx.get(slot):
                    rem, ok = self._flush_sock(cs, self._client_tx[slot])
                    if not ok:
                        self._drop_client(slot)
                        continue
                    self._client_tx[slot] = rem
                if not self._client_tx.get(slot) and self._client_drop.get(slot):
                    rem_d, ok_d = self._flush_sock(cs, self._client_drop[slot])
                    if not ok_d:
                        self._drop_client(slot)
                        continue
                    self._client_drop[slot] = rem_d
                try:
                    for _ in range(8):
                        chunk = cs.recv(8192)
                        if not chunk:
                            raise ConnectionError()
                        self._client_last_rx[slot] = now
                        buf = self._client_rx.get(slot, b"") + chunk
                        if len(buf) > 131072:
                            raise ConnectionError()
                        while b"\n" in buf:
                            ln, buf = buf.split(b"\n", 1)
                            txt = ln.decode("utf-8", errors="ignore").strip()
                            if txt:
                                try: self._handle_host_msg(slot, json.loads(txt))
                                except json.JSONDecodeError: pass
                        self._client_rx[slot] = buf
                except BlockingIOError:
                    if now - self._client_last_rx.get(slot, now) > 5.0:
                        self._drop_client(slot)
                except Exception:
                    self._drop_client(slot)
        elif self.conn_sock:
            if now - self._last_hb_tx > 1.2 and not self._tx_buf and not self._tx_drop:
                self._last_hb_tx = now
                self.send_json({"type": "hb", "t": round(now, 4)}, droppable=True)
            if self._tx_buf:
                self._tx_buf, ok = self._flush_sock(self.conn_sock, self._tx_buf)
                if not ok:
                    self.connected = False
                    return
            if not self._tx_buf and self._tx_drop:
                self._tx_drop, ok2 = self._flush_sock(self.conn_sock, self._tx_drop)
                if not ok2:
                    self.connected = False
                    return
            try:
                for _ in range(12):
                    chunk = self.conn_sock.recv(16384)
                    if not chunk:
                        self.connected = False
                        return
                    self._last_rx_ts = now
                    self._rx_buf += chunk
                    if len(self._rx_buf) > 131072:
                        self.connected = False
                        return
                    while b"\n" in self._rx_buf:
                        ln, self._rx_buf = self._rx_buf.split(b"\n", 1)
                        txt = ln.decode("utf-8", errors="ignore").strip()
                        if txt:
                            try: self._handle_client_msg(json.loads(txt))
                            except json.JSONDecodeError: pass
            except BlockingIOError:
                if self.connected and now - self._last_rx_ts > 5.0:
                    self.connected = False
            except Exception:
                self.connected = False

    def _handle_host_msg(self, slot, msg):
        t = msg.get("type")
        if t == "hb":
            if "t" in msg:
                self.send_json({"type": "hba", "t": msg["t"]}, slot=slot, droppable=True)
            return
        if t == "hba":
            if "t" in msg:
                self.rtt_ms = max(1, min(999, int((time.monotonic() - float(msg["t"])) * 1000)))
            return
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
        elif t == "aud":
            pkt = msg.get("d", {})
            if isinstance(pkt, dict):
                pkt["slot"] = slot
                self._audio.append(pkt)
                for o_sl in list(self.clients.keys()):
                    if o_sl != slot:
                        self.send_json({"type": "aud", "d": pkt}, slot=o_sl, droppable=True)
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
        if t == "hb":
            if "t" in msg:
                self.send_json({"type": "hba", "t": msg["t"]}, droppable=True)
            return
        if t == "hba":
            if "t" in msg:
                self.rtt_ms = max(1, min(999, int((time.monotonic() - float(msg["t"])) * 1000)))
            return
        if t == "assign":
            self.my_slot = int(msg.get("slot", 2))
            self.lan_mode = msg.get("mode", self.lan_mode)
            self.arena_mode = msg.get("arena", self.arena_mode)
        elif t == "lobby":
            self.lan_mode = msg.get("mode", self.lan_mode)
            self.arena_mode = msg.get("arena", self.arena_mode)
            self.slots_meta = {int(k): v for k, v in msg.get("slots", {}).items()}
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
        elif t == "aud":
            pkt = msg.get("d", {})
            if isinstance(pkt, dict):
                self._audio.append(pkt)
        elif t == "rematch":
            if msg.get("all"):
                self.peer_wants_rematch = True
            elif not msg.get("v", True):
                self.peer_wants_rematch = False

    def send_meta(self, meta): self.send_json({"type": "meta", "d": meta})
    def send_start_match(self, lan_mode, arena_mode):
        self.lan_mode, self.arena_mode, self.match_started = lan_mode, arena_mode, True
        self.send_json({"type": "start", "mode": lan_mode, "arena": arena_mode, "slots": {str(k): v for k, v in self.slots_meta.items()}})
    def send_input(self, inp): self.send_json({"type": "in", "d": inp}, droppable=True)
    def send_state(self, state):
        now = time.monotonic()
        if now - self._last_state_ts >= 0.032:
            self._last_state_ts = now
            self.send_json({"type": "st", "d": state}, droppable=True)
    def send_event(self, ev): self.send_json({"type": "ev", "d": ev})
    def pop_events(self): evs = list(self._events); self._events.clear(); return evs
    def send_ping(self, txt):
        if self.role == "host":
            self._pings.append({"slot": 1, "txt": str(txt)[:18]})
            self.send_json({"type": "ping", "slot": 1, "txt": str(txt)[:18]})
        else:
            self.send_json({"type": "ping", "txt": str(txt)[:18]})
    def pop_pings(self): p = list(self._pings); self._pings.clear(); return p
    def send_chat(self, name, txt):
        pkt = {"slot": self.my_slot, "name": str(name)[:12], "txt": str(txt)[:36]}
        if self.role == "host":
            self._chats.append(pkt)
        self.send_json({"type": "chat", **pkt})
    def pop_chat(self): c = list(self._chats); self._chats.clear(); return c
    def send_audio(self, pkt): self.send_json({"type": "aud", "d": pkt}, droppable=True)
    def pop_audio(self): a = list(self._audio); self._audio.clear(); return a
    def send_match_over(self, payload): self.send_json({"type": "over", "d": payload})
    def flush_tx_wait(self, sec=0.4):
        t0 = time.monotonic()
        while time.monotonic() - t0 < min(0.4, float(sec)):
            self.poll()
            time.sleep(0.02)
    def send_rematch(self, val=True):
        if self.role == "host":
            self._host_rematch = bool(val)
            if not val:
                self.send_json({"type": "rematch", "v": False, "all": False})
            elif self.clients and all(s in self.rematch_slots for s in self.clients):
                self.peer_wants_rematch = True
                self.send_json({"type": "rematch", "v": True, "all": True})
        else:
            self.send_json({"type": "rematch", "v": bool(val)})
    def reset_match_flags(self):
        self.latest_match_over, self.latest_state = None, {}
        self.peer_wants_rematch = self.peer_perk_ready = self.host_wave_go = self._host_rematch = False
        self.rematch_slots.clear()
        self._events.clear()
    def close(self):
        release_multicast_lock()
        with self._lock:
            self._conn_gen += 1
            csock = self._connect_sock
            self._connect_sock = None
            self._connect_state = "IDLE"
            self._connect_err = ""
        for s in [self.server_sock, self.conn_sock, self.udp_sock, csock] + list(self.clients.values()):
            if s:
                try: s.close()
                except Exception: pass
        self.server_sock = self.conn_sock = self.udp_sock = None
        for d in (self.clients, self._client_rx, self._client_tx, self._client_drop, self._client_last_rx,
                  self.slots_meta, self.client_inputs, self.discovered_rooms):
            d.clear()
        for lst in (self._events, self._pings, self._audio, self._chats):
            lst.clear()
        self.rematch_slots.clear()
        self._rx_buf, self._tx_buf, self._tx_drop = b"", b"", b""
        self.role, self.my_slot = None, 1
        self.lan_mode, self.arena_mode, self.error = "COOP_WAVE", "walls", ""
        self.start_payload = self.peer_meta = self.latest_match_over = None
        self.latest_input, self.latest_state = {}, {}
        self.connected = self.match_started = False
        self.rtt_ms = 0
        self.peer_wants_rematch = self.peer_perk_ready = self.host_wave_go = self._host_rematch = False

    def get_conn_stage(self, connecting=False):
        if connecting:
            return "CONNECTING"
        if self.role is None:
            return "DISCOVERING" if self.udp_sock else "IDLE"
        if self.role == "client":
            if not self.connected:
                return "DISCOVERING" if self.udp_sock else "IDLE"
            if not self.slots_meta:
                return "HANDSHAKE"
            if self.my_slot not in self.slots_meta:
                return "SYNCING"
            return "LIVE"
        if not self.clients:
            return "DISCOVERING"
        if not all(sl in self.slots_meta for sl in self.clients):
            return "SYNCING"
        return "LIVE"
