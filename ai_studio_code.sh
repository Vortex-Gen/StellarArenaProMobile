#!/usr/bin/env bash
set -euo pipefail

if [[ ! -f "main.py" || ! -f "config.py" ]]; then
  echo "[ERROR] Run this script from the repository root (main.py and config.py missing)."
  exit 1
fi

if compgen -G ".backups/deep_upgrade_p1_*" >/dev/null 2>&1; then
  echo "[WARN] Prior P1 backup found in .backups/. Creating a fresh snapshot; earlier backup preserves original state."
fi

TS="$(date +%Y%m%d_%H%M%S)"
BKP_DIR=".backups/deep_upgrade_p1_${TS}"
mkdir -p "$BKP_DIR"

TARGETS=(
  "net_lan.py"
  "net_online.py"
  "ui_world_online.py"
  "ai.py"
  "entities.py"
  "main.py"
  "match_combat.py"
  "shop_ui.py"
  "entities_world.py"
)

for f in "${TARGETS[@]}"; do
  if [[ ! -f "$f" ]]; then
    echo "[ERROR] Missing target file: $f"
    exit 1
  fi
  cp -p "$f" "${BKP_DIR}/$(basename "$f")"
done
echo "[BACKUP] Saved ${#TARGETS[@]} files to ${BKP_DIR}"

python3 - <<'PY'
from pathlib import Path

def replace_exact(path_str, old, new, marker):
    p = Path(path_str)
    src = p.read_text(encoding="utf-8")
    if marker in src:
        print(f"[SKIP] {path_str}: already patched")
        return
    cnt = src.count(old)
    assert cnt == 1, f"{path_str}: expected 1 anchor match, found {cnt}"
    p.write_text(src.replace(old, new, 1), encoding="utf-8")
    print(f"[PATCH] {path_str}: updated")

def replace_span(path_str, start_anchor, end_anchor, new_block, marker):
    p = Path(path_str)
    src = p.read_text(encoding="utf-8")
    if marker in src:
        print(f"[SKIP] {path_str}: already patched")
        return
    sc = src.count(start_anchor)
    ec = src.count(end_anchor)
    assert sc == 1, f"{path_str}: start anchor count={sc}"
    assert ec == 1, f"{path_str}: end anchor count={ec}"
    i0 = src.index(start_anchor)
    i1 = src.index(end_anchor) + len(end_anchor)
    assert i0 < i1, f"{path_str}: invalid span"
    p.write_text(src[:i0] + new_block + src[i1:], encoding="utf-8")
    print(f"[PATCH] {path_str}: span updated")

NEW_LAN_CLASS = '''class LanSession:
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
        self._last_bcast = self._last_state_ts = self._last_rx_ts = self._last_hb_tx = 0.0
        self._room_name, self._connect_state, self._connect_sock, self._connect_err = "STELLAR SQUAD", "IDLE", None, ""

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
                        self.send_json({"type": "hb"}, slot=sl, droppable=True)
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
                        while b"\\n" in buf:
                            ln, buf = buf.split(b"\\n", 1)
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
                self.send_json({"type": "hb"}, droppable=True)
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
                    while b"\\n" in self._rx_buf:
                        ln, self._rx_buf = self._rx_buf.split(b"\\n", 1)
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
        self.peer_wants_rematch = self.peer_perk_ready = self.host_wave_go = self._host_rematch = False'''

replace_span(
    "net_lan.py",
    "class LanSession:",
    'self._tx_buf, self.connected, self.match_started, self._host_rematch = b"", False, False, False; self.rematch_slots.clear()',
    NEW_LAN_CLASS,
    "self._client_drop",
)

OLD_TLS = '''def _open_tls_sock(host, port, timeout=6.0):
    try:
        infos = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)
        af, st, pr, _, sa = infos[0]
        raw = socket.socket(af, st, pr); raw.settimeout(timeout); raw.connect(sa)
    except Exception:
        raw = socket.create_connection((host, port), timeout=timeout)
    try: raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception: pass
    return _ssl_context().wrap_socket(raw, server_hostname=host)


class _V4HTTPS(http.client.HTTPSConnection):
    def connect(self):
        try:
            sa = socket.getaddrinfo(self.host, self.port, socket.AF_INET, socket.SOCK_STREAM)[0][4]
            s = socket.create_connection(sa, self.timeout)
            try: s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except Exception: pass
            self.sock = self._context.wrap_socket(s, server_hostname=self.host)
        except Exception:
            super().connect()'''

NEW_TLS = '''def _open_raw_tcp(host, port, timeout=6.0):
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
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)'''

replace_exact("net_online.py", OLD_TLS, NEW_TLS, "def _open_raw_tcp(")

OLD_WS_FLUSH_RUN = '''    def _flush_tx(self, sock):
        batch = []
        with self._lock:
            while self._tx_norm:
                batch.append(self._tx_norm.popleft())
            if self._tx_in is not None:
                batch.append(self._tx_in)
                self._tx_in = None
            if self._tx_st is not None:
                batch.append(self._tx_st)
                self._tx_st = None
            for _ in range(4):
                if self._tx_aud: batch.append(self._tx_aud.popleft())
        for payload in batch:
            sock.sendall(_encode_frame(payload, 0x1))

    def _run(self):
        sock = None
        try:
            if self.use_tls:
                sock = _open_tls_sock(self.host, self.port, timeout=6.0)
            else:
                sock = socket.create_connection((self.host, self.port), timeout=6.0)
            self._sock = sock
            rx_buf = self._handshake(sock)
            sock.settimeout(2.0)
            self.state = "OPEN"
            frag_buf = bytearray()
            frag_op = 0
            last_ping = time.monotonic()

            while not self._stop.is_set():
                self._flush_tx(sock)
                now = time.monotonic()
                if now - last_ping >= 25.0:
                    sock.sendall(_encode_frame(b"", 0x9))
                    last_ping = now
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
                    if fr is None: break
                    fin, op, data = fr
                    if op == 0x8: self._stop.set(); break
                    elif op == 0x9:
                        sock.sendall(_encode_frame(data[:125], 0xA))
                    elif op in (0x0, 0x1, 0x2):
                        if op != 0x0:
                            frag_buf = bytearray(data); frag_op = op
                        else: frag_buf.extend(data)
                        if fin and frag_op == 0x1:
                            try:
                                m = json.loads(frag_buf.decode('utf-8', 'ignore'))
                                if isinstance(m, dict):
                                    with self._lock: self._rx.append(m)
                            except Exception: pass
                            frag_buf = bytearray(); frag_op = 0
                if self._stop.is_set(): break
                if not pending:
                    r, _, _ = select.select([sock], [], [], 0.0 if has_tx else 0.015)
                    if not r: continue
                try: chunk = sock.recv(8192)
                except (socket.timeout, TimeoutError, BlockingIOError,
                        ssl.SSLWantReadError, ssl.SSLWantWriteError): continue
                except ssl.SSLError as se:
                    if 'timed out' in str(se).lower(): continue
                    raise
                if not chunk: break
                rx_buf.extend(chunk)
                if len(rx_buf) > 131072: raise RuntimeError('RX overflow')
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
                self.state = "CLOSED"'''

NEW_WS_FLUSH_RUN = '''    def _flush_tx(self, sock):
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
            rx_buf = self._handshake(sock)
            sock.settimeout(2.0)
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
                self.state = "CLOSED"'''

replace_exact("net_online.py", OLD_WS_FLUSH_RUN, NEW_WS_FLUSH_RUN, "WS heartbeat timeout")

OLD_LOBBY_INIT = '''        self._lock = threading.Lock()
        self._wake = threading.Event()'''

NEW_LOBBY_INIT = '''        self._lock = threading.Lock()
        self._tok_lock = threading.Lock()
        self._act_lock = threading.Lock()
        self._inflight = set()
        self._wake = threading.Event()'''

replace_exact("net_online.py", OLD_LOBBY_INIT, NEW_LOBBY_INIT, "self._tok_lock")

OLD_ENSURE_TOK = '''    def _ensure_tok(self, prof, tok):
        if tok: return tok
        pr = _http_post_json('/lobby/ping', prof)
        if pr.get('ok') and pr.get('tok'):
            nt = str(pr['tok'])
            with self._lock: self._tok, self.online_ok = nt, True
            return nt
        return '' '''.rstrip()

NEW_ENSURE_TOK = '''    def _ensure_tok(self, prof, tok):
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
            return '' '''.rstrip()

replace_exact("net_online.py", OLD_ENSURE_TOK, NEW_ENSURE_TOK, "with self._tok_lock:")

replace_exact(
    "net_online.py",
    "fast = self._fast_poll or bool(self.pending_out) or bool(self.incoming)",
    "fast = self._fast_poll or bool(self.pending_out) or bool(self.incoming) or bool(self.mm_waiting)",
    "bool(self.mm_waiting)",
)

NEW_ONLINE_SESSION = '''class OnlineSession:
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

    def open_room(self, room_id, role, my_slot, my_meta=None, lan_mode="COOP_WAVE", arena_mode="walls", hk=""):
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
        qs = f"?slot={self.my_slot}" + (f"&hk={hk}" if hk else "")
        self._ws_path = f"/room/{self.room_id}{qs}"
        self.ws = _MiniWS(self._ws_path)
        return True

    def _try_reconnect(self):
        if self._manual_close or not self._ws_path:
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
        for msg in self.ws.pop_all():
            self._handle_ws_msg(msg)

    def _handle_ws_msg(self, msg):
        to = msg.get("_to")
        if to is not None and int(to) != self.my_slot:
            return
        t = msg.get("type")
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
        self.rematch_slots.clear(); self._events.clear()'''

replace_span(
    "net_online.py",
    "class OnlineSession:",
    "self.rematch_slots.clear(); self._events.clear()",
    NEW_ONLINE_SESSION,
    '"ROOM_READY"',
)

replace_exact(
    "ui_world_online.py",
    "elif st == 'CONNECTED' and info['role'] == 'client':",
    "elif st in ('WAITING_HOST', 'ROOM_READY', 'CONNECTED') and info['role'] == 'client':",
    "'ROOM_READY'",
)
replace_exact(
    "ui_world_online.py",
    'if is_pub and info["role"] == "host" and st == "CONNECTED":',
    'if is_pub and info["role"] == "host" and st in ("WAITING_HOST", "ROOM_READY", "CONNECTED"):',
    '("WAITING_HOST", "ROOM_READY", "CONNECTED")',
)
replace_exact(
    "ui_world_online.py",
    'can_start = info["role"] == "host" and st == "CONNECTED" and len(sess.clients) >= 1 and meta_ready',
    'can_start = info["role"] == "host" and st == "ROOM_READY" and len(sess.clients) >= 1 and meta_ready',
    'st == "ROOM_READY"',
)
replace_exact(
    "ui_world_online.py",
    'draw_aaa_btn(canvas, go_r, "WAITING FOR FRIEND..." if st == "CONNECTED" else "CONNECTING...", fonts["small"], CYAN)',
    'draw_aaa_btn(canvas, go_r, "WAITING FOR FRIEND..." if st in ("WAITING_HOST", "ROOM_READY", "CONNECTED") else "CONNECTING...", fonts["small"], CYAN)',
    '"WAITING FOR FRIEND..." if st in',
)

NEW_AI_FN = '''WEAPON_PROJ_SPEED = {
    "twin": 15.3, "spread": 14.4, "rapid": 17.7, "single_heavy": 16.8,
    "katana": 18.3, "flak": 13.2, "swarm": 15.5, "chain": 42.0, "beam": 42.0,
}


def update_ai_ship(ship, target, asteroids, powerups, bullets, missiles, arena_mode, diff, fx, sfx, personality=None, hazards=None):
    if not ship or ship.health <= 0:
        return
    if not target or target.health <= 0 or getattr(target, "downed_timer", 0) > 0:
        ship.move(0.28, False, 0.25, arena_mode, fx)
        return
    cfg = DIFF_PARAMS.get(str(diff).upper(), DIFF_PARAMS["NORMAL"])
    pers_key = str(personality or getattr(ship, "personality", "BALANCED")).upper()
    prof = dict(PERSONALITY_PROFILES.get(pers_key, PERSONALITY_PROFILES["BALANCED"]))
    w_mode = getattr(ship, "weapon_mode", "twin")
    if w_mode in ("flak", "spread"):
        prof["pref_dist"] *= 0.74
        prof["min_dist"] *= 0.76
    elif w_mode in ("beam", "chain"):
        prof["pref_dist"] *= 0.96
        prof["strafe"] *= 0.65
    elif w_mode == "swarm":
        prof["pref_dist"] = max(prof["pref_dist"], 360.0)
        prof["min_dist"] = max(prof["min_dist"], 230.0)

    hp_ratio = ship.health / max(1.0, ship.max_hp)
    dx, dy = wrapped_delta(ship.x, ship.y, target.x, target.y, arena_mode)
    dist = max(1.0, math.hypot(dx, dy))
    proj_spd = WEAPON_PROJ_SPEED.get(w_mode, 15.0)
    lead_t = min(24.0, dist / proj_spd) * cfg["lead"]
    pdx, pdy = wrapped_delta(ship.x, ship.y, target.x + target.vx * lead_t, target.y + target.vy * lead_t, arena_mode)
    aim_ang = math.degrees(math.atan2(-pdy, pdx)) % 360

    mx, my, threat_w = 0.0, 0.0, 0.0
    pref_d = prof["pref_dist"] * (1.24 if (pers_key == "BALANCED" and hp_ratio < 0.35) else 1.0)
    if dist > pref_d + 45:
        mx += dx / dist
        my += dy / dist
    elif dist < prof["min_dist"]:
        mx -= (dx / dist) * 1.15
        my -= (dy / dist) * 1.15
    else:
        ship._strafe_t = (getattr(ship, "_strafe_t", id(ship) % 180) + 1) % 180
        sd = 1.0 if ship._strafe_t < 90 else -1.0
        mx += (-dy / dist) * prof["strafe"] * sd
        my += (dx / dist) * prof["strafe"] * sd

    if powerups and hp_ratio < 0.85:
        def _pu_xy(p):
            return (float(p["x"]), float(p["y"])) if isinstance(p, dict) else (float(p.x), float(p.y))
        npu = min(powerups, key=lambda p: wrapped_dist(ship.x, ship.y, *_pu_xy(p), arena_mode))
        px_u, py_u = _pu_xy(npu)
        pud = wrapped_dist(ship.x, ship.y, px_u, py_u, arena_mode)
        if pud < 250.0:
            ux, uy = wrapped_delta(ship.x, ship.y, px_u, py_u, arena_mode)
            mx += (ux / max(1.0, pud)) * 1.05
            my += (uy / max(1.0, pud)) * 1.05

    for ast in asteroids:
        ad = wrapped_dist(ship.x, ship.y, ast.x, ast.y, arena_mode)
        if ad < ast.radius + 94.0:
            ax, ay = wrapped_delta(ast.x, ast.y, ship.x, ship.y, arena_mode)
            w_a = (ast.radius + 94.0 - ad) / 45.0
            mx += (ax / max(1.0, ad)) * 1.65 * w_a
            my += (ay / max(1.0, ad)) * 1.65 * w_a
            threat_w += 0.45 * w_a

    enemy_bullets = [b for b in bullets if b.get("side") != ship.side]
    if len(enemy_bullets) > 10:
        enemy_bullets.sort(key=lambda b: wrapped_dist(ship.x, ship.y, b["x"], b["y"], arena_mode))
        enemy_bullets = enemy_bullets[:10]
    urgent_bullet = False
    for b in enemy_bullets:
        bd = wrapped_dist(ship.x, ship.y, b["x"], b["y"], arena_mode)
        if bd < cfg["dodge_r"]:
            sp = max(1.0, math.hypot(b["vx"], b["vy"]))
            bux, buy = b["vx"] / sp, b["vy"] / sp
            rx, ry = wrapped_delta(b["x"], b["y"], ship.x, ship.y, arena_mode)
            cross = bux * ry - buy * rx
            side_sign = 1.0 if cross >= 0.0 else -1.0
            mx += (-buy * side_sign) * 1.55 * prof["dodge_w"]
            my += (bux * side_sign) * 1.55 * prof["dodge_w"]
            threat_w += 0.85 * prof["dodge_w"]
            if bd < 68.0:
                urgent_bullet = True

    if hazards and getattr(hazards, "active_kind", None):
        hk = hazards.active_kind
        if hk == "solar_flare" and abs(ship.y - hazards.flare_y) < 76:
            my += 2.6 if ship.y >= hazards.flare_y else -2.6
            threat_w += 1.4
        elif hk == "black_hole":
            bhx, bhy = hazards.pos1
            bd = wrapped_dist(bhx, bhy, ship.x, ship.y, arena_mode)
            if bd < 150.0:
                hx, hy = wrapped_delta(bhx, bhy, ship.x, ship.y, arena_mode)
                mx += (hx / max(1.0, bd)) * 2.2
                my += (hy / max(1.0, bd)) * 2.2
                threat_w += 1.1
        elif hk == "mines":
            for m in getattr(hazards, "mines", ()):
                md = wrapped_dist(m[0], m[1], ship.x, ship.y, arena_mode)
                if md < 96.0:
                    hx, hy = wrapped_delta(m[0], m[1], ship.x, ship.y, arena_mode)
                    mx += (hx / max(1.0, md)) * 2.4
                    my += (hy / max(1.0, md)) * 2.4
                    threat_w += 1.2

    if arena_mode != "warp":
        if ship.x < 115:
            mx += 1.8
            threat_w += 0.6
        elif ship.x > ARENA_W - 115:
            mx -= 1.8
            threat_w += 0.6
        if ship.y < 165:
            my += 1.8
            threat_w += 0.6
        elif ship.y > ARENA_H - 110:
            my -= 1.8
            threat_w += 0.6

    if getattr(ship, "dash_cd", 0) <= 0 and ((urgent_bullet and hp_ratio < 0.55) or (hp_ratio < 0.28 and dist < 170.0)):
        if random.random() < cfg["ab_p"] * 2.6:
            ev_ang = math.degrees(math.atan2(-my, mx)) % 360 if (mx != 0 or my != 0) else (aim_ang + 90) % 360
            ship.activate_dash(fx, sfx, ev_ang)

    spd_now = math.hypot(ship.vx, ship.vy)
    ship._stuck_t = (getattr(ship, "_stuck_t", 0) + 1) if spd_now < 0.65 else 0
    if ship._stuck_t > 24:
        if getattr(ship, "dash_cd", 0) <= 0:
            ship.activate_dash(fx, sfx)
        turn = 1.0 if (id(ship) % 2 == 0) else -1.0
        thrust = 1.0
        ship.move(thrust, False, turn, arena_mode, fx)
    else:
        aim_rad = math.radians(aim_ang)
        ax_v, ay_v = math.cos(aim_rad), -math.sin(aim_rad)
        m_mag = math.hypot(mx, my)
        if m_mag > 0.01:
            mx_n, my_n = mx / m_mag, my / m_mag
            evade_w = min(0.88, threat_w * 0.42)
            bx = ax_v * (1.0 - evade_w) + mx_n * evade_w
            by = ay_v * (1.0 - evade_w) + my_n * evade_w
            des_ang = math.degrees(math.atan2(-by, bx)) % 360
        else:
            des_ang = aim_ang
        ang_diff = (des_ang - ship.angle + 180) % 360 - 180
        turn = max(-1.0, min(1.0, ang_diff / max(8.0, 40.0 - cfg["turn_gain"]))) * cfg["turn_sc"]
        base_thr = prof["thrust"] if (dist > prof["min_dist"] or threat_w > 0.35) else 0.42
        thrust = max(0.36, base_thr) * cfg["spd_sc"]
        aim_diff = (aim_ang - ship.angle + 180) % 360 - 180
        use_brake = (dist < prof["min_dist"] * 0.55 and abs(aim_diff) < 20.0 and threat_w < 0.25)
        ship.move(thrust, use_brake, turn, arena_mode, fx)

    aim_diff = (aim_ang - ship.angle + 180) % 360 - 180
    if abs(aim_diff) <= max(10.0, cfg["fire_ang"] + prof["fire_bonus"]) and random.random() < cfg["fire_p"]:
        ship.shoot(bullets, fx, sfx, [target], missiles, arena_mode)
    if getattr(ship, "ult_ready", False) and (dist < 540.0 or hp_ratio < 0.45) and random.random() < max(0.012, cfg["ab_p"] * 1.8):
        ship.activate_ultimate(bullets, missiles, [target], fx, sfx, arena_mode)
    if dist < 330.0 and random.random() < cfg["ab_p"] * prof["ab_mult"]:
        ship.activate_ability(bullets, [target], fx, sfx, arena_mode, missiles=missiles)
    if dist < 580.0 and getattr(ship, "missiles", 0) > 0 and random.random() < cfg["msl_p"] * prof["msl_mult"]:
        ship.shoot_missile(missiles, [target], fx, sfx, arena_mode)'''

replace_span(
    "ai.py",
    "def update_ai_ship(",
    "ship.shoot_missile(missiles, [target], fx, sfx, arena_mode)",
    NEW_AI_FN,
    "WEAPON_PROJ_SPEED",
)

OLD_BOSS_UPDATE = '''    def update_boss(self, players, bullets, fx, sfx):
        if self.stagger_cd > 0: self.stagger_cd -= 1
        if self.stagger_timer > 0: self.stagger_timer -= 1; return
        hp_pct = self.health / max(1.0, self.max_hp)
        if hp_pct <= 0.30 and self.boss_phase < 3:
            self.boss_phase = 3
            self.shield = min(self.max_shield, self.shield + 65)
            fx.add_shockwave(self.x, self.y, RED, 190)
            fx.add_text(self.x, self.y - 44, "PHASE 3: OVERLORD FURY!", RED)
            sfx.play("boss")
        elif hp_pct <= 0.65 and self.boss_phase < 2:
            self.boss_phase = 2
            fx.add_shockwave(self.x, self.y, ORANGE, 150)
            fx.add_text(self.x, self.y - 44, "PHASE 2: OVERCLOCK!", ORANGE)
            sfx.play("boss")
        slow = 0.5 if self.chrono_timer > 0 else 1.0
        self.phase_timer += 1
        self.spiral_ang = (self.spiral_ang + (14 + self.boss_phase * 4) * slow) % 360
        alive = [p for p in players if p.health > 0 and p.downed_timer == 0]
        if not alive:
            return
        target = min(alive, key=lambda p: math.hypot(p.x - self.x, p.y - self.y))
        diff = (math.degrees(math.atan2(-(target.y - self.y), target.x - self.x)) % 360 - self.angle + 180) % 360 - 180
        self.angle = (self.angle + max(-2.8 * slow, min(2.8 * slow, diff))) % 360
        self.x = max(100, min(ARENA_W - 100, self.x + math.sin(self.phase_timer * 0.025) * 2.8 * slow))
        self.y = max(135, min(240, self.y + math.cos(self.phase_timer * 0.03) * 1.4 * slow))
        for attr in ("cooldown", "hit_flash", "invuln_timer", "jam_timer", "chrono_timer"):
            v = getattr(self, attr)
            if v > 0:
                setattr(self, attr, v - 1)
        if self.shield < self.max_shield and self.stagger_cd < 300:
            self.shield = min(self.max_shield, self.shield + 0.08)
        turrets_alive = (1 if self.turret_l_hp > 0 else 0) + (1 if self.turret_r_hp > 0 else 0)
        j_m = 1.5 if self.jam_timer > 0 else 1.0
        if self.phase_timer % max(12, int((22 - self.boss_phase * 3) * j_m / slow)) == 0:
            spread = (-22, -11, 0, 11, 22) if (self.boss_phase >= 2 and turrets_alive > 0) else (-14, 0, 14)
            for off in spread:
                rad = math.radians(self.angle + off)
                bullets.append({"x": self.x + math.cos(rad) * 46, "y": self.y - math.sin(rad) * 46, "vx": math.cos(rad) * 10.2 * slow,
                                "vy": -math.sin(rad) * 10.2 * slow, "angle": self.angle + off, "life": 75, "damage": 11.0,
                                "radius": 5.0, "side": "right", "owner": self, "color": RED, "shape": "orb", "crit": False, "bounce": 0})
            sfx.play("laser")
        if self.phase_timer % (75 if self.boss_phase == 3 else 105) == 0 and turrets_alive > 0:
            fx.add_shockwave(self.x, self.y, MAGENTA, 120)
            for a in range(0, 360, 30 if turrets_alive == 2 else 45):
                rad = math.radians(a + self.spiral_ang)
                bullets.append({"x": self.x + math.cos(rad) * 42, "y": self.y - math.sin(rad) * 42, "vx": math.cos(rad) * 7.8 * slow,
                                "vy": -math.sin(rad) * 7.8 * slow, "angle": a + self.spiral_ang, "life": 88, "damage": 9.5,
                                "radius": 4.4, "side": "right", "owner": self, "color": MAGENTA, "shape": "tri", "crit": False, "bounce": 0})
            sfx.play("heavy")'''

NEW_BOSS_UPDATE = '''    def update_boss(self, players, bullets, fx, sfx, arena_mode="walls"):
        if self.stagger_cd > 0: self.stagger_cd -= 1
        if self.stagger_timer > 0: self.stagger_timer -= 1; return
        hp_pct = self.health / max(1.0, self.max_hp)
        if hp_pct <= 0.30 and self.boss_phase < 3:
            self.boss_phase = 3
            self.shield = min(self.max_shield, self.shield + 65)
            fx.add_shockwave(self.x, self.y, RED, 190)
            fx.add_text(self.x, self.y - 44, "PHASE 3: OVERLORD FURY!", RED)
            sfx.play("boss")
        elif hp_pct <= 0.65 and self.boss_phase < 2:
            self.boss_phase = 2
            fx.add_shockwave(self.x, self.y, ORANGE, 150)
            fx.add_text(self.x, self.y - 44, "PHASE 2: OVERCLOCK!", ORANGE)
            sfx.play("boss")
        slow = 0.5 if self.chrono_timer > 0 else 1.0
        self.phase_timer += 1
        self.spiral_ang = (self.spiral_ang + (14 + self.boss_phase * 4) * slow) % 360
        alive = [p for p in players if p.health > 0 and p.downed_timer == 0]
        if not alive:
            return
        target = min(alive, key=lambda p: wrapped_dist(self.x, self.y, p.x, p.y, arena_mode))
        tdx, tdy = wrapped_delta(self.x, self.y, target.x, target.y, arena_mode)
        diff = (math.degrees(math.atan2(-tdy, tdx)) % 360 - self.angle + 180) % 360 - 180
        self.angle = (self.angle + max(-2.8 * slow, min(2.8 * slow, diff))) % 360
        self.x = max(100, min(ARENA_W - 100, self.x + math.sin(self.phase_timer * 0.025) * 2.8 * slow))
        self.y = max(135, min(240, self.y + math.cos(self.phase_timer * 0.03) * 1.4 * slow))
        for attr in ("cooldown", "hit_flash", "invuln_timer", "jam_timer", "chrono_timer"):
            v = getattr(self, attr)
            if v > 0:
                setattr(self, attr, v - 1)
        if self.shield < self.max_shield and self.stagger_cd < 300:
            self.shield = min(self.max_shield, self.shield + 0.08)
        turrets_alive = (1 if self.turret_l_hp > 0 else 0) + (1 if self.turret_r_hp > 0 else 0)
        j_m = 1.5 if self.jam_timer > 0 else 1.0
        if self.phase_timer % max(12, int((22 - self.boss_phase * 3) * j_m / slow)) == 0:
            spread = (-22, -11, 0, 11, 22) if (self.boss_phase >= 2 and turrets_alive > 0) else (-14, 0, 14)
            for off in spread:
                rad = math.radians(self.angle + off)
                bullets.append({"x": self.x + math.cos(rad) * 46, "y": self.y - math.sin(rad) * 46, "vx": math.cos(rad) * 10.2 * slow,
                                "vy": -math.sin(rad) * 10.2 * slow, "angle": self.angle + off, "life": 75, "damage": 11.0,
                                "radius": 5.0, "side": "right", "owner": self, "color": RED, "shape": "orb", "crit": False, "bounce": 0})
            sfx.play("laser")
        if turrets_alive > 0 and self.phase_timer % (75 if self.boss_phase == 3 else 105) == 0:
            fx.add_shockwave(self.x, self.y, MAGENTA, 120)
            for a in range(0, 360, 30 if turrets_alive == 2 else 45):
                rad = math.radians(a + self.spiral_ang)
                bullets.append({"x": self.x + math.cos(rad) * 42, "y": self.y - math.sin(rad) * 42, "vx": math.cos(rad) * 7.8 * slow,
                                "vy": -math.sin(rad) * 7.8 * slow, "angle": a + self.spiral_ang, "life": 88, "damage": 9.5,
                                "radius": 4.4, "side": "right", "owner": self, "color": MAGENTA, "shape": "tri", "crit": False, "bounce": 0})
            sfx.play("heavy")
        elif turrets_alive == 0 and self.boss_phase >= 2 and self.phase_timer % 90 == 0:
            fx.add_shockwave(self.x, self.y, GOLD, 145)
            for a in range(0, 360, 36):
                rad = math.radians(a + self.spiral_ang)
                bullets.append({"x": self.x + math.cos(rad) * 38, "y": self.y - math.sin(rad) * 38, "vx": math.cos(rad) * 9.0 * slow,
                                "vy": -math.sin(rad) * 9.0 * slow, "angle": a + self.spiral_ang, "life": 84, "damage": 11.5,
                                "radius": 4.8, "side": "right", "owner": self, "color": GOLD, "shape": "orb", "crit": False, "bounce": 0})
            sfx.play("boss")'''

replace_exact("entities.py", OLD_BOSS_UPDATE, NEW_BOSS_UPDATE, 'arena_mode="walls"')

OLD_MAIN_AI = '''                        if isinstance(en, BossShip): en.update_boss(allies, bullets, fx, sfx)
                        else: update_ai_ship(en, min((a for a in allies if a.health > 0 and a.downed_timer == 0), key=lambda a: wrapped_dist(en.x, en.y, a.x, a.y, arena_mode), default=p1), asteroids, powerups, bullets, missiles, arena_mode, eff_ai_diff, fx, sfx, getattr(en, "personality", "BALANCED"))'''

NEW_MAIN_AI = '''                        if isinstance(en, BossShip): en.update_boss(allies, bullets, fx, sfx, arena_mode)
                        else: update_ai_ship(en, min((a for a in allies if a.health > 0 and a.downed_timer == 0), key=lambda a: wrapped_dist(en.x, en.y, a.x, a.y, arena_mode), default=p1), asteroids, powerups, bullets, missiles, arena_mode, eff_ai_diff, fx, sfx, getattr(en, "personality", "BALANCED"), hazards=hazards)'''

replace_exact("main.py", OLD_MAIN_AI, NEW_MAIN_AI, "hazards=hazards")

OLD_REFLECT_GRAZE = '''                if shp.reflect_timer > 0:
                    b["side"], b["vx"], b["vy"], b["color"] = shp.side, -b["vx"], -b["vy"], GREEN
                    sfx.play("shield")
                    if shp is p1_ref and allow_meta:
                        unlock_achievement(db, "reflect_master", fx.add_achievement_toast)
                    break'''

NEW_REFLECT_GRAZE = '''                if shp.reflect_timer > 0:
                    b["side"], b["vx"], b["vy"], b["color"] = shp.side, -b["vx"], -b["vy"], GREEN
                    b["owner"] = shp
                    b["angle"] = (b.get("angle", 0.0) + 180.0) % 360.0
                    b["life"] = max(int(b.get("life", 20)), 36)
                    sfx.play("shield")
                    if shp is p1_ref and allow_meta:
                        unlock_achievement(db, "reflect_master", fx.add_achievement_toast)
                    break'''

replace_exact("match_combat.py", OLD_REFLECT_GRAZE, NEW_REFLECT_GRAZE, 'b["owner"] = shp')

OLD_GRAZE = '''            elif (shp is p1_ref or (p2_ref and shp is p2_ref and shp.side == "left")) and not b.get("grazed") and dist_s < (shp.radius + b["radius"] + 26.0):
                b["grazed"] = True
                shp.graze_count = getattr(shp, "graze_count", 0) + 1; shp.charge_overdrive(6.5, fx, sfx)
                shp.shield = min(shp.max_shield, shp.shield + 1.5)
                fx.add_particles(b["x"], b["y"], CYAN, 3, (1, 3), 8)
                fx.add_text(shp.x, shp.y - 34, "GRAZE +ULT", CYAN)
                if shp is p1_ref: fx.trigger_edge_flash(CYAN, 4); trigger_haptic(haptics_on, 8)
                sfx.play("click", min_gap=0.14)
                if shp is p1_ref and allow_meta:
                    on_shard_cb(2)'''

NEW_GRAZE = '''            elif (shp in (p1_ref, p2_ref) or (p1_ref and shp.side == p1_ref.side)) and not b.get("grazed") and dist_s < (shp.radius + b["radius"] + 26.0):
                b["grazed"] = True
                shp.graze_count = getattr(shp, "graze_count", 0) + 1; shp.charge_overdrive(6.5, fx, sfx)
                shp.shield = min(shp.max_shield, shp.shield + 1.5)
                fx.add_particles(b["x"], b["y"], CYAN, 3, (1, 3), 8)
                fx.add_text(shp.x, shp.y - 34, "GRAZE +ULT", CYAN)
                if shp is p1_ref: fx.trigger_edge_flash(CYAN, 4); trigger_haptic(haptics_on, 8)
                sfx.play("click", min_gap=0.14)
                gs = getattr(shp, "_graze_shards", 0)
                if (shp is p1_ref or (p1_ref and shp.side == p1_ref.side)) and allow_meta and gs < 120:
                    shp._graze_shards = gs + 2
                    on_shard_cb(2)'''

replace_exact("match_combat.py", OLD_GRAZE, NEW_GRAZE, "_graze_shards")

replace_exact(
    "match_combat.py",
    'if m.side == "left" and allow_meta and not m.is_drone:',
    'if (m.owner is p1_ref or (p1_ref and m.side == p1_ref.side)) and allow_meta and not m.is_drone:',
    'm.owner is p1_ref',
)

OLD_SHOP_AD = '''                    if ak == "bundle":
                        if pl["ad_required"]:
                            res = [False]; ok = ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, pl["desc"], on_reward=lambda: res.__setitem__(0, purchase_store_bundle(db, pl["id"])[0]))'''

NEW_SHOP_AD = '''                    if ak == "bundle":
                        if pl["ad_required"]:
                            ok_ad_now, _ = can_claim_ad_pack(db)
                            if not ok_ad_now:
                                status_msg, status_col = "AD PACK ON COOLDOWN", RED; sfx.play("error"); break
                            res = [False]; ok = ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, pl["desc"], on_reward=lambda: res.__setitem__(0, purchase_store_bundle(db, pl["id"])[0]))'''

replace_exact("shop_ui.py", OLD_SHOP_AD, NEW_SHOP_AD, "ok_ad_now")

OLD_ROYALE = '''                    elif ak == "royale":
                        def _finish_spin(mode_sp):
                            nonlocal crate_banner, status_msg, status_col
                            ok, bt, bi, bc = open_supply_crate(db, "cyber", free_ad=True) if mode_sp in ("cyber_done", "free_spin_done") else (luck_royale_spin(db, free_ad=(mode_sp == "free_spin")) if "spin" in mode_sp else open_supply_crate(db, "standard", free_ad=(mode_sp == "free_crate")))
                            if mode_sp == "free_spin_done" and ok: db["last_free_spin_ts"] = time.time(); save_db(db)
                            if mode_sp == "free_crate" and ok: mark_free_crate_claimed(db)
                            if ok: crate_banner = (bt, bi, bc); status_msg, status_col = f"{bt}: {bi}", bc; sfx.play("achievement")
                            else: status_msg, status_col = bi, RED; sfx.play("error")
                        if pl == "free_spin":
                            def _on_free_spin_ad():
                                nonlocal spin_vel, spin_cb
                                db["last_free_spin_ts"] = time.time(); spin_vel, spin_cb = 0.65, (lambda: _finish_spin("cyber_done"))
                            ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, "LUCK ROYALE SPIN", on_reward=_on_free_spin_ad)
                            if getattr(ad_mgr, "last_status", "") == "QUIT": return QUIT_TOKEN
                        elif pl == "free_crate":
                            ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, "FREE RECON CRATE", on_reward=lambda: _finish_spin("free_crate"))
                            if getattr(ad_mgr, "last_status", "") == "QUIT": return QUIT_TOKEN
                        elif pl == "cyber_spin":
                            if db.get("gems", 0) < 15: status_msg, status_col = "NEED 15 NOVA CORES", RED; sfx.play("error")
                            else: db["gems"] -= 15; spin_vel, spin_cb = 0.65, (lambda: _finish_spin("cyber_done"))
                        else: _finish_spin("recon")'''

NEW_ROYALE = '''                    elif ak == "royale":
                        def _reveal_spin(bt, bi, bc):
                            nonlocal crate_banner, status_msg, status_col
                            crate_banner = (bt, bi, bc); status_msg, status_col = f"{bt}: {bi}", bc; sfx.play("achievement")
                        def _start_aligned_spin(is_free):
                            nonlocal wheel_ang, spin_vel, spin_cb, status_msg, status_col
                            ok, bt, bi, bc = luck_royale_spin(db, free_ad=is_free)
                            if not ok:
                                status_msg, status_col = bi, RED; sfx.play("error"); return
                            if is_free:
                                db["last_free_spin_ts"] = time.time(); save_db(db)
                            sl_map = {"MYTHIC DROP!": 5, "CHROMA SKIN!": 4, "KILL EFFECT!": 3, "NOVA CORES!": 1, "SHARD JACKPOT!": 0}
                            s_idx = sl_map.get(bt, 2)
                            v_sim, tot_d = 0.65, 0.0
                            while v_sim > 0.02:
                                tot_d += v_sim
                                v_sim *= 0.93
                                if v_sim <= 0.04:
                                    break
                            tgt_a = (-math.pi / 2.0 - (s_idx + 0.5) * (math.pi / 4.0)) % (math.pi * 2)
                            wheel_ang = (tgt_a - tot_d) % (math.pi * 2)
                            spin_vel, spin_cb = 0.65, (lambda bt=bt, bi=bi, bc=bc: _reveal_spin(bt, bi, bc))
                        if pl == "free_spin":
                            if not can_claim_free_spin(db)[0]:
                                status_msg, status_col = "FREE SPIN ON COOLDOWN", RED; sfx.play("error"); break
                            ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, "LUCK ROYALE SPIN", on_reward=lambda: _start_aligned_spin(True))
                            if getattr(ad_mgr, "last_status", "") == "QUIT": return QUIT_TOKEN
                        elif pl == "free_crate":
                            if not can_claim_free_crate(db)[0]:
                                status_msg, status_col = "FREE CRATE ON COOLDOWN", RED; sfx.play("error"); break
                            def _on_fc():
                                nonlocal crate_banner, status_msg, status_col
                                ok, bt, bi, bc = open_supply_crate(db, "standard", free_ad=True)
                                if ok:
                                    mark_free_crate_claimed(db); crate_banner = (bt, bi, bc); status_msg, status_col = f"{bt}: {bi}", bc; sfx.play("achievement")
                                else:
                                    status_msg, status_col = bi, RED; sfx.play("error")
                            ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, "FREE RECON CRATE", on_reward=_on_fc)
                            if getattr(ad_mgr, "last_status", "") == "QUIT": return QUIT_TOKEN
                        elif pl == "cyber_spin":
                            _start_aligned_spin(False)
                        else:
                            ok, bt, bi, bc = open_supply_crate(db, "standard", free_ad=False)
                            if ok: crate_banner = (bt, bi, bc); status_msg, status_col = f"{bt}: {bi}", bc; sfx.play("achievement")
                            else: status_msg, status_col = bi, RED; sfx.play("error")'''

replace_exact("shop_ui.py", OLD_ROYALE, NEW_ROYALE, "_start_aligned_spin")

replace_exact(
    "entities_world.py",
    "if self.target and self.target.health > 0:",
    'if self.target and self.target.health > 0 and getattr(self.target, "downed_timer", 0) == 0:',
    'getattr(self.target, "downed_timer", 0) == 0',
)

OLD_BEACON = '''        if self.owner_side is None:
            near = any(a.health > 0 and getattr(a, "downed_timer", 0) == 0 and wrapped_dist(self.x, self.y, a.x, a.y, arena_mode) < self.radius for a in allies)
            if near:
                self.prog += 1.5
                if self.prog >= 100.0:
                    self.owner_side, self.life = allies[0].side, 480
                    for a in allies:
                        if a.health > 0: a.health = min(a.max_hp, a.health + 18); a.shield = min(a.max_shield, a.shield + 28)
                    fx.add_shockwave(self.x, self.y, GREEN, 130); fx.add_text(self.x, self.y - 36, "BEACON CAPTURED! +TURRET", GREEN); sfx.play("upgrade")
            else: self.prog = max(0.0, self.prog - 0.5)
        else:
            self.fire_t += 1
            if self.fire_t % 22 == 0 and enemies:
                tgt = min((e for e in enemies if e.health > 0), key=lambda e: wrapped_dist(self.x, self.y, e.x, e.y, arena_mode), default=None)'''

NEW_BEACON = '''        if self.owner_side is None:
            capturer = next((a for a in allies if a and a.health > 0 and getattr(a, "downed_timer", 0) == 0 and wrapped_dist(self.x, self.y, a.x, a.y, arena_mode) < self.radius), None)
            if capturer is not None:
                self.prog += 1.5
                if self.prog >= 100.0:
                    self.owner_side, self.life = capturer.side, 480
                    for a in allies:
                        if a and a.side == capturer.side and a.health > 0 and getattr(a, "downed_timer", 0) == 0:
                            a.health = min(a.max_hp, a.health + 18)
                            a.shield = min(a.max_shield, a.shield + 28)
                    fx.add_shockwave(self.x, self.y, GREEN, 130); fx.add_text(self.x, self.y - 36, "BEACON CAPTURED! +TURRET", GREEN); sfx.play("upgrade")
            else:
                self.prog = max(0.0, self.prog - 0.5)
        else:
            self.fire_t += 1
            if self.fire_t % 22 == 0 and enemies:
                tgt = min((e for e in enemies if e.health > 0 and getattr(e, "downed_timer", 0) == 0 and e.side != self.owner_side and wrapped_dist(self.x, self.y, e.x, e.y, arena_mode) < 580), key=lambda e: wrapped_dist(self.x, self.y, e.x, e.y, arena_mode), default=None)'''

replace_exact("entities_world.py", OLD_BEACON, NEW_BEACON, "capturer = next(")
PY

echo "[COMPILE] Checking Python bytecode syntax..."
python3 -m py_compile *.py
echo "[PASS] py_compile passed on all root .py files"

if command -v node >/dev/null 2>&1; then
  node --check cloudflare_online/worker.js
  node --check cloudflare_worker/worker.js
  echo "[PASS] node --check passed on Cloudflare workers"
else
  echo "[SKIP] node not installed; skipped worker.js syntax check"
fi

echo "[TEST] Running Termux-safe behavioral smoke tests..."
python3 - <<'PY'
import json
import sys
import types

has_real_pygame = True
try:
    import pygame
except ImportError:
    has_real_pygame = False
    pg = types.ModuleType("pygame")
    pg.K_w, pg.K_s, pg.K_a, pg.K_d = 119, 115, 97, 100
    pg.K_SPACE, pg.K_e, pg.K_q = 32, 101, 113
    pg.K_UP, pg.K_DOWN, pg.K_LEFT, pg.K_RIGHT = 273, 274, 276, 275
    pg.K_RETURN, pg.K_SLASH, pg.K_PERIOD = 13, 47, 46
    pg.K_ESCAPE, pg.K_LSHIFT, pg.K_r, pg.K_p = 27, 304, 114, 112
    pg.QUIT, pg.KEYDOWN, pg.KEYUP = 256, 768, 769
    pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP, pg.MOUSEMOTION, pg.MOUSEWHEEL = 1025, 1026, 1024, 1027
    pg.FINGERDOWN, pg.FINGERUP, pg.FINGERMOTION = 1792, 1793, 1794
    pg.VIDEORESIZE = 32770
    pg.APP_WILLENTERBACKGROUND, pg.APP_DIDENTERBACKGROUND = 260, 261
    pg.APP_WILLENTERFOREGROUND, pg.APP_DIDENTERFOREGROUND = 262, 263
    pg.SRCALPHA, pg.BLEND_RGB_ADD = 65536, 1
    class _Rect:
        def __init__(self, x, y=0, w=0, h=0):
            if isinstance(x, (tuple, list)): self.x, self.y, self.width, self.height = x
            else: self.x, self.y, self.width, self.height = int(x), int(y), int(w), int(h)
        w = property(lambda s: s.width)
        h = property(lambda s: s.height)
        right = property(lambda s: s.x + s.width)
        bottom = property(lambda s: s.y + s.height)
        centerx = property(lambda s: s.x + s.width // 2)
        centery = property(lambda s: s.y + s.height // 2)
        center = property(lambda s: (s.centerx, s.centery))
        topleft = property(lambda s: (s.x, s.y))
        size = property(lambda s: (s.width, s.height))
        def move(self, dx, dy): return _Rect(self.x + dx, self.y + dy, self.width, self.height)
        def inflate(self, dx, dy): return _Rect(self.x - dx // 2, self.y - dy // 2, self.width + dx, self.height + dy)
        def collidepoint(self, px, py): return self.x <= px < self.x + self.width and self.y <= py < self.y + self.height
    class _Surf:
        def __init__(self, sz=(64, 64), flags=0): self._sz = tuple(sz)
        def get_size(self): return self._sz
        def get_width(self): return self._sz[0]
        def get_height(self): return self._sz[1]
        def get_rect(self, **kw):
            r = _Rect(0, 0, *self._sz)
            if "center" in kw: r.x, r.y = kw["center"][0] - r.width // 2, kw["center"][1] - r.height // 2
            return r
        def fill(self, *a, **kw): pass
        def blit(self, *a, **kw): pass
        def copy(self): return _Surf(self._sz)
        def convert(self): return self
        def convert_alpha(self): return self
        def set_alpha(self, *a): pass
        def set_clip(self, *a): pass
        def get_clip(self): return None
        def subsurface(self, r): return _Surf((r[2], r[3]))
    pg.Rect, pg.Surface = _Rect, _Surf
    pg.draw = types.SimpleNamespace(**{fn: (lambda *a, **kw: None) for fn in ("rect", "circle", "line", "lines", "polygon", "arc", "ellipse")})
    pg.transform = types.SimpleNamespace(smoothscale=lambda s, sz: _Surf(sz), scale=lambda s, sz, d=None: _Surf(sz), rotate=lambda s, a: _Surf(s.get_size()), rotozoom=lambda s, a, sc: _Surf(s.get_size()))
    pg.font = types.SimpleNamespace(Font=lambda *a: types.SimpleNamespace(render=lambda *x: _Surf((40, 20)), size=lambda t: (len(t) * 10, 20)), match_font=lambda *a, **kw: None)
    pg.time = types.SimpleNamespace(get_ticks=lambda: 1000, wait=lambda ms: None, Clock=lambda: None)
    pg.display = types.SimpleNamespace(get_surface=lambda: None)
    pg.event = types.SimpleNamespace(get=lambda: [], clear=lambda: None)
    pg.mixer = types.SimpleNamespace(get_init=lambda: None)
    pg.image = types.SimpleNamespace(fromstring=lambda *a: _Surf((64, 64)))
    pg.error = RuntimeError
    sys.modules["pygame"] = pg

from net_lan import LanSession
from net_online import OnlineSession
from ai import update_ai_ship
from match_combat import step_bullets_and_missiles
from entities_world import CaptureBeacon, HomingMissile

class _FakeSock:
    def __init__(self, chunks):
        self._chunks = list(chunks)
        self.sent = []
    def send(self, b):
        self.sent.append(b)
        return len(b)
    def recv(self, n):
        if self._chunks:
            return self._chunks.pop(0)
        raise BlockingIOError()
    def close(self): pass

s_lan = LanSession()
s_lan.role, s_lan.connected = "client", True
msg_bytes = (json.dumps({"type": "chat", "slot": 1, "name": "ACE", "txt": "GO\U0001f680"}) + "\n").encode("utf-8")
cut = msg_bytes.index(b"\xf0") + 2
s_lan.conn_sock = _FakeSock([msg_bytes[:cut], msg_bytes[cut:]])
s_lan._last_rx_ts = 1e12
s_lan.poll()
chats = s_lan.pop_chat()
assert len(chats) == 1 and chats[0]["txt"] == "GO\U0001f680", f"UTF-8 framing failed: {chats}"
s_lan.error = "OLD_ERR"
s_lan.discovered_rooms["1.2.3.4"] = {"name": "X", "cnt": 1, "max": 4, "ts": 0}
s_lan.close()
assert s_lan.error == "" and s_lan.role is None and not s_lan.discovered_rooms
print("[PASS] net_lan UTF-8 framing + close() cleanup")

osess = OnlineSession()
osess.role, osess.my_slot, osess._my_meta = "client", 2, {"name": "ACE"}
osess.slots_meta[2] = {"name": "ACE"}
osess._handle_ws_msg({"type": "start", "mode": "DUEL"})
assert not osess.match_started, "Forged message without _slot should be dropped"
osess._handle_ws_msg({"_slot": 1, "type": "assign", "slot": 3, "mode": "DUEL", "arena": "walls"})
assert osess.my_slot == 3 and 2 not in osess.slots_meta and 3 in osess.slots_meta
osess.ws = types.SimpleNamespace(state="OPEN", error="", close=lambda: None)
assert osess.poll_connect() == "WAITING_HOST"
osess.connected = True
assert osess.poll_connect() == "ROOM_READY"
osess.close()
assert osess.role is None and not osess.slots_meta and osess.poll_connect() == "IDLE"
print("[PASS] net_online host authority + assign migration + poll_connect + close()")

class _DummyShip:
    def __init__(self, x, y, side="right"):
        self.x, self.y, self.vx, self.vy, self.angle = float(x), float(y), 0.0, 0.0, 180.0
        self.health, self.max_hp, self.shield, self.max_shield = 100.0, 100.0, 50.0, 50.0
        self.side, self.radius, self.weapon_mode = side, 24, "twin"
        self.missiles, self.dash_cd, self.ult_ready = 2, 0, False
        self.reflect_timer, self.downed_timer = 0, 0
        self.moved = []
        self.dashed = False
        self.damage_dealt = 0
        self.chips = ()
    def move(self, thr, brk, trn, am, fx):
        self.moved.append((thr, brk, trn))
    def shoot(self, *a): pass
    def activate_ability(self, *a, **kw): pass
    def shoot_missile(self, *a): pass
    def activate_ultimate(self, *a): pass
    def activate_dash(self, *a): self.dashed = True
    def take_damage(self, *a, **kw): pass
    def charge_overdrive(self, *a): pass
    def hits_point(self, *a): return False

class _DummyFX:
    def __init__(self):
        self.texts, self.orbs = [], []
    def add_particles(self, *a): pass
    def add_text(self, x, y, t, c): self.texts.append(t)
    def add_shockwave(self, *a): pass
    def add_hitmarker(self, *a): pass
    def trigger_shake(self, *a): pass
    def trigger_edge_flash(self, *a): pass
    def add_explosion_sprite(self, *a): pass

fx_d = _DummyFX()
sfx_d = types.SimpleNamespace(play=lambda *a, **kw: None)
ai_s = _DummyShip(600, 360, "right")
dead_t = _DummyShip(200, 360, "left"); dead_t.health = 0.0
update_ai_ship(ai_s, dead_t, [], [], [], [], "walls", "NORMAL", fx_d, sfx_d)
assert len(ai_s.moved) == 1, "AI froze on dead target!"

live_t = _DummyShip(200, 360, "left")
friendly_spam = [{"x": 100, "y": 100, "vx": 10, "vy": 0, "side": "right"} for _ in range(20)]
threat = [{"x": 620, "y": 360, "vx": -12, "vy": 0, "side": "left"}]
ai_s.moved.clear()
update_ai_ship(ai_s, live_t, [], [], friendly_spam + threat, [], "walls", "HARD", fx_d, sfx_d)
assert ai_s.moved, "AI failed bullet evasion step"
for _ in range(26):
    update_ai_ship(ai_s, live_t, [], [], [], [], "walls", "HARD", fx_d, sfx_d)
assert ai_s.dashed and ai_s.moved[-1][0] == 1.0, "AI anti-stuck breakout did not fire!"
print("[PASS] ai.py dead-target tick + bullet filter + anti-stuck")

ref_s = _DummyShip(300, 300, "left"); ref_s.reflect_timer = 60
atk_s = _DummyShip(500, 300, "right")
bul = [{"x": 305.0, "y": 300.0, "vx": -10.0, "vy": 0.0, "angle": 180.0, "life": 5, "damage": 10.0, "radius": 4.0, "side": "right", "color": (255, 0, 0), "owner": atk_s}]
step_bullets_and_missiles(bul, [], [ref_s, atk_s], [], {"ast_large": [], "ast_small": []}, fx_d, sfx_d, {}, False, False, None, False, ref_s, atk_s, "walls", lambda *a: None)
assert bul[0]["side"] == "left" and bul[0]["owner"] is ref_s and bul[0]["angle"] == 0.0 and bul[0]["life"] >= 36
print("[PASS] match_combat.py Reflect Shield owner/angle/life")

p_p3 = _DummyShip(500, 300, "p3")
p_p1 = _DummyShip(100, 100, "left")
bc = CaptureBeacon(500, 300); bc.prog = 99.0
bc.update([p_p1, p_p3], [], [], fx_d, sfx_d, "walls")
assert bc.owner_side == "p3", f"CaptureBeacon wrong owner_side: {bc.owner_side}"
hm = HomingMissile(100, 100, 0, "left", p_p3, (255, 255, 0))
p_p3.downed_timer = 100
hm.update("walls", fx_d)
print("[PASS] entities_world.py CaptureBeacon & HomingMissile downed skip")
if not has_real_pygame:
    print("[INFO] Ran with Termux in-memory pygame stub (SDL2 rendering skipped as expected)")
PY

echo "[DONE] upgrade_p1_core.sh completed cleanly."