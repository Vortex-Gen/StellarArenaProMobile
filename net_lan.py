import json
import socket
import threading
import time
from platform_android import acquire_multicast_lock, release_multicast_lock

LAN_TCP_PORT = 45454
LAN_UDP_PORT = 45455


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
            try:
                s.close()
            except Exception:
                pass


def _tune_tcp(sock):
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception:
        pass


class LanSession:
    def __init__(self):
        self.role = None
        self.local_ip = get_local_ip()
        self.server_sock = None
        self.conn_sock = None
        self.udp_sock = None
        self.connected = False
        self.error = ""
        self.latest_input = {}
        self.latest_state = {}
        self.peer_meta = None
        self.latest_match_over = None
        self.peer_wants_rematch = False
        self.peer_perk_ready = False
        self.host_wave_go = False
        self.discovered_rooms = {}
        self._rx_buf = ""
        self._tx_buf = b""
        self._events = []
        self._last_bcast = 0.0
        self._connect_state = "IDLE"
        self._connect_sock = None
        self._connect_err = ""
        self._connect_thread = None

    def host(self, room_name="STELLAR ROOM"):
        self.close()
        acquire_multicast_lock()
        self.role = "host"
        self.peer_meta = None
        self.latest_input = {}
        self.latest_state = {}
        self.discovered_rooms.clear()
        try:
            self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_sock.bind(("0.0.0.0", LAN_TCP_PORT))
            self.server_sock.listen(1)
            self.server_sock.setblocking(False)
            self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            self.udp_sock.setblocking(False)
            self._room_name = room_name
            return True
        except Exception as exc:
            self.error = str(exc)
            return False

    def start_discovery(self):
        acquire_multicast_lock()
        self.role = "client"
        self.discovered_rooms.clear()
        if self.udp_sock:
            try:
                self.udp_sock.close()
            except Exception:
                pass
        try:
            self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.udp_sock.bind(("0.0.0.0", LAN_UDP_PORT))
            self.udp_sock.setblocking(False)
        except Exception as exc:
            self.error = str(exc)

    def poll_discovery(self):
        if self.role == "host" and self.udp_sock and not self.connected:
            now = time.time()
            if now - self._last_bcast >= 0.65:
                self._last_bcast = now
                pkt = json.dumps({"app": "STELLAR_ARENA", "ip": self.local_ip, "name": getattr(self, "_room_name", "ROOM")}).encode("utf-8")
                targets = ["255.255.255.255"]
                parts = str(self.local_ip).split(".")
                if len(parts) == 4 and parts[0] != "127":
                    targets.append(".".join(parts[:3] + ["255"]))
                for tgt in targets:
                    try:
                        self.udp_sock.sendto(pkt, (tgt, LAN_UDP_PORT))
                    except Exception:
                        pass
        if self.role == "host" and self.server_sock and not self.connected:
            try:
                cs, _ = self.server_sock.accept()
                cs.setblocking(False)
                _tune_tcp(cs)
                self.conn_sock = cs
                self.connected = True
            except BlockingIOError:
                pass
            except Exception:
                pass
        if self.role == "client" and self.udp_sock:
            while True:
                try:
                    data, addr = self.udp_sock.recvfrom(512)
                    msg = json.loads(data.decode("utf-8", errors="ignore"))
                    if msg.get("app") == "STELLAR_ARENA":
                        ip = msg.get("ip") or addr[0]
                        self.discovered_rooms[ip] = (msg.get("name", "ROOM"), time.time())
                except BlockingIOError:
                    break
                except Exception:
                    break
            stale = [ip for ip, (_, ts) in self.discovered_rooms.items() if time.time() - ts > 4.0]
            for ip in stale:
                self.discovered_rooms.pop(ip, None)

    def connect_async(self, ip):
        ip = str(ip).strip()
        if not ip:
            self._connect_state = "FAILED"; self._connect_err = "ENTER HOST IP"; return
        self.role = "client"; self._connect_state = "CONNECTING"; self._connect_err = ""; self._connect_sock = None

        def _worker():
            sk = None
            try:
                sk = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sk.settimeout(3.0); sk.connect((ip, LAN_TCP_PORT))
                sk.setblocking(False); _tune_tcp(sk)
                if self.role != "client":
                    sk.close(); return
                self._connect_sock = sk; self._connect_state = "CONNECTED"
            except Exception as exc:
                self._connect_err = str(exc)[:32]; self._connect_state = "FAILED"
                if sk:
                    try: sk.close()
                    except Exception: pass

        self._connect_thread = threading.Thread(target=_worker, daemon=True)
        self._connect_thread.start()

    def poll_connect(self):
        if self._connect_state == "CONNECTED" and self._connect_sock is not None:
            self.conn_sock = self._connect_sock; self._connect_sock = None
            self.connected = True; self._connect_state = "DONE"; return "CONNECTED"
        if self._connect_state == "FAILED":
            self.error = self._connect_err; self._connect_state = "IDLE"; return "FAILED"
        return "CONNECTING" if self._connect_state == "CONNECTING" else "IDLE"

    def connect_to(self, ip):
        self.connect_async(ip)
        t0 = time.time()
        while time.time() - t0 < 3.4:
            st = self.poll_connect()
            if st == "CONNECTED": return True
            if st == "FAILED": return False
            time.sleep(0.03)
        return False

    def _flush_tx(self):
        if not self.conn_sock or not self.connected or not self._tx_buf:
            return
        try:
            sent = self.conn_sock.send(self._tx_buf)
            if sent > 0: self._tx_buf = self._tx_buf[sent:]
        except (BlockingIOError, InterruptedError):
            pass
        except Exception:
            self.connected = False

    def flush_tx_wait(self, timeout=0.45):
        t0 = time.time()
        while self._tx_buf and self.connected and (time.time() - t0) < timeout:
            self._flush_tx(); time.sleep(0.015)

    def send_json(self, obj):
        if not self.conn_sock or not self.connected or len(self._tx_buf) > 98304:
            return
        self._tx_buf += (json.dumps(obj, separators=(",", ":")) + "\n").encode("utf-8")
        self._flush_tx()

    def send_meta(self, meta): self.send_json({"type": "meta", "data": meta})
    def send_input(self, act): self.send_json({"type": "in", "data": act})
    def send_state(self, state): self.send_json({"type": "st", "data": state})
    def send_event(self, evt): self.send_json({"type": "ev", "data": evt})
    def send_match_over(self, payload): self.send_json({"type": "over", "data": payload})
    def send_rematch(self, ready=True): self.send_json({"type": "rematch", "ready": bool(ready)})
    def send_perk_ready(self, ready=True): self.send_json({"type": "perk", "ready": bool(ready)})
    def send_wave_go(self): self.send_json({"type": "wgo", "go": True})

    def reset_match_flags(self):
        self.latest_match_over = None
        self.peer_wants_rematch = False
        self.peer_perk_ready = False
        self.host_wave_go = False
        self._events.clear()

    def pop_events(self):
        if not self._events: return []
        out = self._events[:]; self._events.clear(); return out

    def poll(self):
        if not self.conn_sock: return
        self._flush_tx()
        while True:
            try:
                chunk = self.conn_sock.recv(16384)
                if not chunk: self.connected = False; return
                self._rx_buf += chunk.decode("utf-8", errors="ignore")
            except BlockingIOError: break
            except Exception: self.connected = False; return
        while "\n" in self._rx_buf:
            line, self._rx_buf = self._rx_buf.split("\n", 1)
            if not line.strip(): continue
            try: msg = json.loads(line)
            except Exception: continue
            mt = msg.get("type")
            if mt == "meta": self.peer_meta = msg.get("data")
            elif mt == "in": self.latest_input = msg.get("data", {})
            elif mt == "st": self.latest_state = msg.get("data", {})
            elif mt == "ev" and len(self._events) < 80: self._events.append(msg.get("data", {}))
            elif mt == "over": self.latest_match_over = msg.get("data", {})
            elif mt == "rematch": self.peer_wants_rematch = bool(msg.get("ready", True))
            elif mt == "perk": self.peer_perk_ready = bool(msg.get("ready", True))
            elif mt == "wgo": self.host_wave_go = bool(msg.get("go", True))

    def close(self):
        for s in (self.conn_sock, self.server_sock, self.udp_sock, self._connect_sock):
            if s:
                try: s.close()
                except Exception: pass
        self.conn_sock = self.server_sock = self.udp_sock = self._connect_sock = None
        self.connected = False; self._rx_buf = ""; self._tx_buf = b""; self._events.clear()
        release_multicast_lock()
