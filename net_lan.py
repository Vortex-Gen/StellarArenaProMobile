import json
import socket
import threading
import time
from platform_android import acquire_multicast_lock, release_multicast_lock

LAN_TCP_PORT = 45454
LAN_UDP_PORT = 45455
MAX_LAN_PLAYERS = 4


def get_local_ip():
    s = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"
    finally:
        if s:
            try: s.close()
            except Exception: pass


def _tune_tcp(sock):
    try: sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception: pass


class LanSession:
    def __init__(self):
        self.role, self.my_slot, self.local_ip = None, 1, get_local_ip()
        self.server_sock = self.conn_sock = self.udp_sock = None
        self.clients, self.slots_meta, self.client_inputs, self._client_rx = {}, {}, {}, {}
        self.connected = self.match_started = False
        self.start_payload = self.peer_meta = self.latest_match_over = None
        self.lan_mode, self.arena_mode, self.error = "COOP_WAVE", "walls", ""
        self.latest_input, self.latest_state, self.discovered_rooms = {}, {}, {}
        self.peer_wants_rematch = self.peer_perk_ready = self.host_wave_go = False
        self._rx_buf, self._events, self._last_bcast, self._room_name = "", [], 0.0, "STELLAR SQUAD"
        self._connect_state, self._connect_sock, self._connect_err = "IDLE", None, ""

    def host(self, room_name="STELLAR SQUAD", host_meta=None, lan_mode="COOP_WAVE", arena_mode="walls"):
        self.close()
        acquire_multicast_lock()
        self.role, self.my_slot, self.lan_mode, self.arena_mode = "host", 1, lan_mode, arena_mode
        self.slots_meta = {1: host_meta} if host_meta else {}
        self._room_name = room_name
        try:
            self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_sock.bind(("0.0.0.0", LAN_TCP_PORT))
            self.server_sock.listen(4)
            self.server_sock.setblocking(False)
            self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            self.udp_sock.setblocking(False)
            return True
        except Exception as exc:
            self.error = str(exc)
            return False

    def start_discovery(self):
        acquire_multicast_lock()
        self.role = "client"
        self.discovered_rooms.clear()
        if self.udp_sock:
            try: self.udp_sock.close()
            except Exception: pass
        try:
            self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.udp_sock.bind(("0.0.0.0", LAN_UDP_PORT))
            self.udp_sock.setblocking(False)
        except Exception as exc:
            self.error = str(exc)

    def poll_discovery(self):
        if not self.udp_sock or self.role == "host":
            return
        now = time.monotonic()
        while True:
            try:
                data, addr = self.udp_sock.recvfrom(512)
                info = json.loads(data.decode("utf-8", errors="ignore"))
                if isinstance(info, dict) and "room" in info:
                    self.discovered_rooms[addr[0]] = {
                        "name": str(info["room"])[:16], "cnt": int(info.get("cnt", 1)),
                        "max": int(info.get("max", MAX_LAN_PLAYERS)), "ts": now,
                    }
            except BlockingIOError:
                break
            except Exception:
                break
        for rip in [k for k, v in self.discovered_rooms.items() if now - v["ts"] > 4.0]:
            del self.discovered_rooms[rip]

    def connect_async(self, ip):
        self._connect_state, self._connect_err = "CONNECTING", ""
        def _worker():
            s = None
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(3.5)
                s.connect((ip.strip(), LAN_TCP_PORT))
                _tune_tcp(s)
                s.setblocking(False)
                self._connect_sock, self._connect_state = s, "CONNECTED"
            except Exception as exc:
                if s:
                    try: s.close()
                    except Exception: pass
                self._connect_err, self._connect_state = str(exc), "FAILED"
        threading.Thread(target=_worker, daemon=True).start()

    def poll_connect(self):
        if self._connect_state == "CONNECTED" and self._connect_sock:
            self.conn_sock, self._connect_sock = self._connect_sock, None
            self.connected, self._connect_state = True, "IDLE"
            return "CONNECTED"
        if self._connect_state == "FAILED":
            self.error, self._connect_state = self._connect_err, "IDLE"
            return "FAILED"
        return self._connect_state

    def _send_sock(self, sock, raw):
        if not sock:
            return False
        try:
            sock.sendall(raw)
            return True
        except BlockingIOError:
            return True
        except Exception:
            return False

    def send_json(self, obj, slot=None):
        raw = (json.dumps(obj, separators=(",", ":")) + "\n").encode("utf-8")
        if self.role == "host":
            if slot is not None:
                self._send_sock(self.clients.get(slot), raw)
            else:
                for cs in list(self.clients.values()):
                    self._send_sock(cs, raw)
        elif self.conn_sock:
            if not self._send_sock(self.conn_sock, raw):
                self.connected = False

    def _broadcast_lobby(self):
        if self.role == "host":
            self.send_json({"type": "lobby", "mode": self.lan_mode, "arena": self.arena_mode,
                            "slots": {str(k): v for k, v in self.slots_meta.items()}})

    def poll(self):
        if self.role == "host":
            now = time.monotonic()
            if self.udp_sock and not self.match_started and now - self._last_bcast > 1.0:
                self._last_bcast = now
                try:
                    b = json.dumps({"room": self._room_name, "cnt": 1 + len(self.clients), "max": MAX_LAN_PLAYERS}).encode("utf-8")
                    self.udp_sock.sendto(b, ("255.255.255.255", LAN_UDP_PORT))
                except Exception: pass
            while self.server_sock and len(self.clients) < MAX_LAN_PLAYERS - 1:
                try:
                    cs, _ = self.server_sock.accept()
                    _tune_tcp(cs)
                    cs.setblocking(False)
                    slot = next((s for s in (2, 3, 4) if s not in self.clients), None)
                    if slot is None:
                        cs.close(); break
                    self.clients[slot], self._client_rx[slot], self.connected = cs, "", True
                    self.send_json({"type": "assign", "slot": slot, "mode": self.lan_mode, "arena": self.arena_mode}, slot)
                    self._broadcast_lobby()
                except BlockingIOError: break
                except Exception: break
            for slot, cs in list(self.clients.items()):
                try:
                    chunk = cs.recv(4096)
                    if not chunk: raise ConnectionError()
                    buf = self._client_rx.get(slot, "") + chunk.decode("utf-8", errors="ignore")
                    while "\n" in buf:
                        ln, buf = buf.split("\n", 1)
                        if ln.strip(): self._handle_host_msg(slot, json.loads(ln))
                    self._client_rx[slot] = buf
                except BlockingIOError: pass
                except Exception:
                    try: cs.close()
                    except Exception: pass
                    for d in (self.clients, self._client_rx, self.slots_meta, self.client_inputs): d.pop(slot, None)
                    self._broadcast_lobby()
                    if self.match_started and not self.clients: self.connected = False
        elif self.conn_sock:
            try:
                chunk = self.conn_sock.recv(16384)
                if not chunk: self.connected = False; return
                self._rx_buf += chunk.decode("utf-8", errors="ignore")
                while "\n" in self._rx_buf:
                    ln, self._rx_buf = self._rx_buf.split("\n", 1)
                    if ln.strip(): self._handle_client_msg(json.loads(ln))
            except BlockingIOError: pass
            except Exception: self.connected = False

    def _handle_host_msg(self, slot, msg):
        t = msg.get("type")
        if t == "meta":
            self.slots_meta[slot] = msg.get("d", {}); self.peer_meta = msg.get("d"); self._broadcast_lobby()
        elif t == "in":
            self.client_inputs[slot] = msg.get("d", {})
            if slot == 2: self.latest_input = msg.get("d", {})
        elif t == "rematch":
            self.peer_wants_rematch = bool(msg.get("v", True))

    def _handle_client_msg(self, msg):
        t = msg.get("type")
        if t == "assign":
            self.my_slot = int(msg.get("slot", 2))
            self.lan_mode, self.arena_mode = msg.get("mode", self.lan_mode), msg.get("arena", self.arena_mode)
        elif t == "lobby":
            self.lan_mode, self.arena_mode = msg.get("mode", self.lan_mode), msg.get("arena", self.arena_mode)
            self.slots_meta = {int(k): v for k, v in msg.get("slots", {}).items()}
        elif t == "start": self.match_started, self.start_payload = True, msg
        elif t == "st": self.latest_state = msg.get("d", {})
        elif t == "ev": self._events.append(msg.get("d", {}))
        elif t == "over": self.latest_match_over = msg.get("d", {})
        elif t == "rematch": self.peer_wants_rematch = bool(msg.get("v", True))

    def send_meta(self, meta): self.send_json({"type": "meta", "d": meta})
    def send_start_match(self, lan_mode, arena_mode):
        self.lan_mode, self.arena_mode, self.match_started = lan_mode, arena_mode, True
        self.send_json({"type": "start", "mode": lan_mode, "arena": arena_mode, "slots": {str(k): v for k, v in self.slots_meta.items()}})
    def send_input(self, inp): self.send_json({"type": "in", "d": inp})
    def send_state(self, state): self.send_json({"type": "st", "d": state})
    def send_event(self, ev): self.send_json({"type": "ev", "d": ev})
    def pop_events(self): evs = list(self._events); self._events.clear(); return evs
    def send_match_over(self, payload): self.send_json({"type": "over", "d": payload})
    def flush_tx_wait(self, sec=0.4): time.sleep(min(0.4, float(sec)))
    def send_rematch(self, val=True): self.send_json({"type": "rematch", "v": bool(val)})
    def reset_match_flags(self):
        self.latest_match_over = None
        self.peer_wants_rematch = self.peer_perk_ready = self.host_wave_go = False
        self._events.clear()

    def close(self):
        release_multicast_lock()
        for s in [self.server_sock, self.conn_sock, self.udp_sock, self._connect_sock] + list(self.clients.values()):
            if s:
                try: s.close()
                except Exception: pass
        self.server_sock = self.conn_sock = self.udp_sock = self._connect_sock = None
        self.clients.clear(); self._client_rx.clear(); self.slots_meta.clear(); self.client_inputs.clear()
        self.connected = self.match_started = False
