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
        self.my_slot = 1
        self.local_ip = get_local_ip()
        self.server_sock = None
        self.conn_sock = None
        self.udp_sock = None
        self.clients = {}
        self.slots_meta = {}
        self.client_inputs = {}
        self.connected = False
        self.match_started = False
        self.start_payload = None
        self.lan_mode = "COOP_WAVE"
        self.arena_mode = "walls"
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
        self._room_name = "STELLAR SQUAD"
        self._connect_state = "IDLE"
        self._connect_sock = None
        self._connect_err = ""
        self._connect_thread = None

    def host(self, room_name="STELLAR SQUAD", host_meta=None, lan_mode="COOP_WAVE", arena_mode="walls"):
        self.close()
        acquire_multicast_lock()
        self.role = "host"
        self.my_slot = 1
        self.lan_mode = lan_mode
        self.arena_mode = arena_mode
        self.slots_meta = {1: host_meta} if host_meta else {}
        self.clients.clear()
        self.client_inputs.clear()
        self.discovered_rooms.clear()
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

    def _broadcast_lobby(self):
        if self.role != "host":
            return
        pkt = {"type": "lobby", "mode": self.lan_mode, "arena": self.arena_mode,
               "slots": {str(k): v for k, v in self.slots_meta.items()}}
        self.send_json(pkt)
