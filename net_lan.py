import json
import socket
import time

TCP_GAME_PORT = 5577
UDP_DISCOVERY_PORT = 5578


def get_local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    finally:
        s.close()
    try:
        hostname_ips = socket.gethostbyname_ex(socket.gethostname())[2]
        for ip in hostname_ips:
            if not ip.startswith("127."):
                return ip
    except Exception:
        pass
    return "127.0.0.1"


class LanRoomScanner:
    def __init__(self):
        self.sock = None
        self.rooms = {}
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind(("", UDP_DISCOVERY_PORT))
            self.sock.setblocking(False)
        except Exception:
            self.sock = None

    def poll(self):
        now = time.monotonic()
        if self.sock:
            while True:
                try:
                    data, addr = self.sock.recvfrom(1024)
                    msg = json.loads(data.decode("utf-8", errors="ignore"))
                    if msg.get("app") == "STELLAR_ARENA_OD":
                        ip = msg.get("ip") or addr[0]
                        self.rooms[ip] = {
                            "ip": ip,
                            "port": int(msg.get("port", TCP_GAME_PORT)),
                            "host": str(msg.get("host", "PILOT"))[:16],
                            "arena": str(msg.get("arena", "walls")).upper(),
                            "ts": now,
                        }
                except BlockingIOError:
                    break
                except Exception:
                    break
        for ip in [k for k, v in self.rooms.items() if now - v["ts"] > 3.5]:
            del self.rooms[ip]
        return list(self.rooms.values())

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None


class LanSession:
    def __init__(self):
        self.role = None
        self.server_sock = None
        self.conn_sock = None
        self.bcast_sock = None
        self.connected = False
        self._tx_buf = b''
        self.peer_ip = ""
        self.error = ""
        self._rx_buf = ""
        self.latest_state = None
        self.latest_input = {}
        self.peer_meta = {}
        self._last_bcast = 0.0
        self.host_label = "PILOT"
        self.arena_label = "walls"

    def start_host(self, port=TCP_GAME_PORT, host_name="PILOT", arena_mode="walls"):
        self.close()
        self.role = "host"
        self.host_label = host_name
        self.arena_label = arena_mode
        try:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(("0.0.0.0", port))
            srv.listen(1)
            srv.setblocking(False)
            self.server_sock = srv

            bs = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            bs.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            self.bcast_sock = bs
            return True
        except Exception as exc:
            self.error = str(exc)
            self.close()
            return False

    def connect_to(self, ip, port=TCP_GAME_PORT, timeout=3.0):
        self.close()
        self.role = "client"
        try:
            cli = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            cli.settimeout(timeout)
            cli.connect((ip.strip(), port))
            cli.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            cli.setblocking(False)
            self.conn_sock = cli
            self.peer_ip = ip.strip()
            self.connected = True
            return True
        except Exception as exc:
            self.error = f"FAILED: {exc}"
            self.close()
            return False

    def _broadcast_beacon(self):
        if self.role != "host" or self.connected or not self.bcast_sock:
            return
        now = time.monotonic()
        if now - self._last_bcast < 0.75:
            return
        self._last_bcast = now
        local_ip = get_local_ip()
        payload = json.dumps({
            "app": "STELLAR_ARENA_OD",
            "ip": local_ip,
            "port": TCP_GAME_PORT,
            "host": self.host_label,
            "arena": self.arena_label,
        }).encode("utf-8")
        targets = {"255.255.255.255"}
        parts = local_ip.split(".")
        if len(parts) == 4:
            targets.add(f"{parts[0]}.{parts[1]}.{parts[2]}.255")
        for tgt in targets:
            try:
                self.bcast_sock.sendto(payload, (tgt, UDP_DISCOVERY_PORT))
            except Exception:
                pass

    def poll(self):
        if self.role == "host" and self.server_sock and not self.connected:
            self._broadcast_beacon()
            try:
                conn, addr = self.server_sock.accept()
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                conn.setblocking(False)
                self.conn_sock = conn
                self.peer_ip = addr[0]
                self.connected = True
            except BlockingIOError:
                pass
            except Exception as exc:
                self.error = str(exc)

        if not self.conn_sock:
            return
        self._flush_tx()
        try:
            while True:
                chunk = self.conn_sock.recv(16384)
                if not chunk:
                    self.connected = False
                    self.error = "PEER DISCONNECTED"
                    break
                self._rx_buf += chunk.decode("utf-8", errors="ignore")
                while "\n" in self._rx_buf:
                    line, self._rx_buf = self._rx_buf.split("\n", 1)
                    if not line.strip():
                        continue
                    pkt = json.loads(line)
                    ptype = pkt.get("t")
                    if ptype == "state":
                        self.latest_state = pkt.get("d")
                    elif ptype == "input":
                        self.latest_input = pkt.get("d", {})
                    elif ptype == "meta":
                        self.peer_meta = pkt.get("d", {})
        except BlockingIOError:
            pass
        except (BlockingIOError, InterruptedError):
            pass
        except Exception:
            self.connected = False

    def _flush_tx(self):
        if not self.conn_sock or not self.connected or not self._tx_buf:
            return
        try:
            sent = self.conn_sock.send(self._tx_buf)
            if sent > 0:
                self._tx_buf = self._tx_buf[sent:]
        except (BlockingIOError, InterruptedError):
            pass
        except Exception:
            self.connected = False

    def send_json(self, obj):
        if not self.conn_sock or not self.connected or len(self._tx_buf) > 32768:
            return
        self._tx_buf += (json.dumps(obj, separators=(",", ":")) + "\n").encode("utf-8")
        self._flush_tx()


    def send_meta(self, ship_key, skin_id="default", trail_id="default", arena_mode="walls"):
        self.send_json({"t": "meta", "d": {"ship": ship_key, "skin": skin_id, "trail": trail_id, "arena": arena_mode}})

    def send_input(self, actions_dict):
        self.send_json({"t": "input", "d": actions_dict})

    def send_state(self, state_dict):
        self.send_json({"t": "state", "d": state_dict})

    def close(self):
        for s in (self.conn_sock, self.server_sock, self.bcast_sock):
            if s:
                try:
                    s.close()
                except Exception:
                    pass
        self.conn_sock = None
        self.server_sock = None
        self.bcast_sock = None
        self.connected = False
        self._rx_buf = ""
        self.latest_state = None
        self.latest_input = {}
        self.peer_meta = {}
