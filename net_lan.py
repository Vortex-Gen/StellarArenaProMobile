import json
import socket
import threading
import pygame
from config import WIDTH, HEIGHT, ARENA_W, ARENA_H, FPS, CYAN, MAGENTA, YELLOW, RED, GREEN
from entities import AnimatedAsteroid, Spaceship, resolve_asteroid_collisions
from camera import Camera2D
from ui import draw_bullet, draw_hud, round_or_match_overlay


def get_local_ip():
    for probe in (("8.8.8.8", 80), ("192.168.43.255", 9), ("10.255.255.255", 9)):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(probe)
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
        except Exception:
            pass
        finally:
            s.close()
    return "192.168.43.1"


class LANRoom:
    def __init__(self, is_host=True, port=5577):
        self.is_host = is_host
        self.port = port
        self.sock = None
        self.conn = None
        self.connected = False
        self.connecting = False
        self.connect_error = ""
        self.running = False
        self._lock = threading.Lock()
        self._latest = None

    def start_host(self):
        self.running = True
        threading.Thread(target=self._host_loop, daemon=True).start()

    def _host_loop(self):
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind(("0.0.0.0", self.port))
            self.sock.listen(1)
            self.sock.settimeout(1.0)
            while self.running and not self.connected:
                try:
                    c, _ = self.sock.accept()
                    c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    self.conn = c
                    self.connected = True
                    self._recv_loop()
                except socket.timeout:
                    continue
        except Exception:
            self.connected = False

    def start_connect(self, ip_str):
        self.connecting = True
        self.connect_error = ""
        threading.Thread(target=self.connect_to, args=(ip_str,), daemon=True).start()

    def connect_to(self, ip_str):
        try:
            c = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            c.settimeout(2.5)
            c.connect((ip_str.strip(), self.port))
            c.settimeout(None)
            c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.conn = c
            self.connected = True
            self.connecting = False
            self.running = True
            threading.Thread(target=self._recv_loop, daemon=True).start()
            return True
        except Exception:
            self.connecting = False
            self.connect_error = f"COULD NOT REACH {ip_str.strip()}:{self.port}"
            self.close()
            return False

    def _recv_loop(self):
        buf = b""
        while self.running and self.conn:
            try:
                chunk = self.conn.recv(4096)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if line:
                        obj = json.loads(line.decode("utf-8"))
                        with self._lock:
                            self._latest = obj
            except Exception:
                break
        self.connected = False

    def send(self, obj):
        if not self.connected or not self.conn:
            return
        try:
            data = (json.dumps(obj, separators=(",", ":")) + "\n").encode("utf-8")
            self.conn.sendall(data)
        except Exception:
            self.connected = False

    def pop_latest(self):
        with self._lock:
            pkt = self._latest
            self._latest = None
            return pkt

    def close(self):
        self.running = False
        self.connected = False
        for s in (self.conn, self.sock):
            if s:
                try:
                    s.close()
                except Exception:
                    pass
        self.conn = None
        self.sock = None


def run_lan_match(screen, canvas, viewport, clock, assets, stars, fx, sfx, db, settings, touch_ui, cfg, role, room):
    fonts = assets["fonts"]
    _, bg_surf = assets["bgs"][cfg["bg_idx"]]
    arena_mode = cfg["arena_mode"]
    is_host = (role == "host")

    touch_ui.reset_active()
    p1_key = cfg["p1"]
    p2_key = cfg["p2"]
    p1 = Spaceship(assets["ships"], 220, ARENA_H // 2, p1_key, "left")
    p2 = Spaceship(assets["ships"], ARENA_W - 220, ARENA_H // 2, p2_key, "right")
    asteroids = [AnimatedAsteroid(assets["ast_large"], assets["ast_small"], size_tier="large") for _ in range(3)]
    bullets, missiles = [], []
    p1_rounds, p2_rounds = 0, 0
    match_over = False
    last_ctrl = {}
    cam = Camera2D(ARENA_W, ARENA_H, WIDTH, HEIGHT)

    if not is_host:
        room.send({"hello": p2_key})

    try:
        while (room.connected or match_over) and not match_over:
            events = pygame.event.get()
            for ev in events:
                if ev.type == pygame.QUIT or (ev.type == pygame.KEYDOWN and ev.key in (pygame.K_ESCAPE, pygame.K_AC_BACK)):
                    return "menu"
                touch_ui.handle_event(ev, viewport, True)

            my_ship = p1 if is_host else p2
            opp_ship = p2 if is_host else p1
            ctrl = touch_ui.sample_controls(my_ship, [opp_ship], asteroids, arena_mode, settings)

            if is_host:
                if ctrl["target_angle"] is not None:
                    p1.steer_toward(ctrl["target_angle"], ctrl["thrust"], ctrl["brake"], arena_mode, fx)
                else:
                    p1.move(ctrl["thrust"], ctrl["brake"], ctrl["turn"], arena_mode, fx)
                if ctrl["fire"]:
                    p1.shoot(bullets, fx, sfx)
                if ctrl["ability"]:
                    p1.activate_ability(bullets, [p2], fx, sfx, arena_mode)
                if ctrl["missile"]:
                    p1.shoot_missile(missiles, [p2], fx, sfx, arena_mode)

                pkt = room.pop_latest()
                if pkt is not None:
                    if "hello" in pkt and pkt["hello"] in assets["ships"]:
                        p2_key = pkt["hello"]
                        p2 = Spaceship(assets["ships"], p2.x, p2.y, p2_key, "right")
                    else:
                        last_ctrl = pkt
                c2 = last_ctrl
                if c2.get("target_angle") is not None:
                    p2.steer_toward(c2["target_angle"], c2.get("thrust", 0.0), c2.get("brake", False), arena_mode, fx)
                else:
                    p2.move(c2.get("thrust", 0.0), c2.get("brake", False), c2.get("turn", 0.0), arena_mode, fx)
                if c2.get("fire"):
                    p2.shoot(bullets, fx, sfx)
                if c2.get("ability"):
                    p2.activate_ability(bullets, [p1], fx, sfx, arena_mode)
                if c2.get("missile"):
                    p2.shoot_missile(missiles, [p1], fx, sfx, arena_mode)

                for ast in asteroids:
                    ast.update(arena_mode)
                resolve_asteroid_collisions(asteroids, arena_mode)

                for m in missiles[:]:
                    if not m.update(arena_mode, fx):
                        missiles.remove(m)
                        continue
                    tgt = p2 if m.side == "left" else p1
                    if tgt.hits_point(m.x, m.y, m.radius, arena_mode):
                        tgt.take_damage(m.damage, fx, sfx)
                        sfx.play("explosion")
                        missiles.remove(m)

                for b in bullets[:]:
                    b["x"] += b["vx"]
                    b["y"] += b["vy"]
                    b["life"] -= 1
                    if arena_mode == "warp":
                        b["x"] %= ARENA_W
                        b["y"] %= ARENA_H
                    elif b["x"] < -24 or b["x"] > ARENA_W + 24 or b["y"] < -24 or b["y"] > ARENA_H + 24:
                        bullets.remove(b)
                        continue
                    tgt = p2 if b["side"] == "left" else p1
                    if tgt.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                        tgt.take_damage(b["damage"], fx, sfx)
                        bullets.remove(b)
                        continue
                    hit_ast = False
                    for ast in asteroids[:]:
                        if ast.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                            ast.hp -= b["damage"]
                            ast.hit_flash = 4
                            hit_ast = True
                            if ast.hp <= 0:
                                asteroids.remove(ast)
                                asteroids.append(AnimatedAsteroid(assets["ast_large"], assets["ast_small"], size_tier="large"))
                            break
                    if hit_ast or b["life"] <= 0:
                        bullets.remove(b)

                if p1.health <= 0 or p2.health <= 0:
                    if p2.health <= 0:
                        p1_rounds += 1
                    else:
                        p2_rounds += 1
                    p1.x, p1.y, p1.health, p1.shield = 220.0, ARENA_H / 2, p1.max_hp, p1.max_shield
                    p2.x, p2.y, p2.health, p2.shield = ARENA_W - 220.0, ARENA_H / 2, p2.max_hp, p2.max_shield
                    bullets.clear()
                    missiles.clear()
                    if p1_rounds >= 2 or p2_rounds >= 2:
                        match_over = True

                room.send({
                    "s1": p1_key,
                    "s2": p2_key,
                    "p1": [round(p1.x, 1), round(p1.y, 1), round(p1.angle, 1), round(p1.health, 1), round(p1.shield, 1)],
                    "p2": [round(p2.x, 1), round(p2.y, 1), round(p2.angle, 1), round(p2.health, 1), round(p2.shield, 1)],
                    "r": [p1_rounds, p2_rounds],
                    "over": match_over,
                    "b": [[round(b["x"], 1), round(b["y"], 1), round(b["vx"], 1), round(b["vy"], 1), b["side"]] for b in bullets[:35]],
                    "m": [[round(m.x, 1), round(m.y, 1), round(m.angle, 1), m.side] for m in missiles[:10]],
                    "a": [[round(a.x, 1), round(a.y, 1)] for a in asteroids],
                })
            else:
                room.send(ctrl)
                st = room.pop_latest()
                if st:
                    if st.get("s1") and st["s1"] != p1_key and st["s1"] in assets["ships"]:
                        p1_key = st["s1"]
                        p1 = Spaceship(assets["ships"], p1.x, p1.y, p1_key, "left")
                    p1.x, p1.y, p1.angle, p1.health, p1.shield = st["p1"]
                    p2.x, p2.y, p2.angle, p2.health, p2.shield = st["p2"]
                    p1_rounds, p2_rounds = st["r"]
                    bullets = [
                        {"x": bx, "y": by, "vx": bvx, "vy": bvy, "radius": 4, "side": bs, "color": CYAN if bs == "left" else MAGENTA, "shape": "bolt"}
                        for bx, by, bvx, bvy, bs in st.get("b", [])
                    ]
                    for idx, (ax, ay) in enumerate(st.get("a", [])):
                        if idx < len(asteroids):
                            asteroids[idx].x, asteroids[idx].y = ax, ay
                    if st.get("over"):
                        match_over = True

            fx.update()
            cam.update(my_ship.x, my_ship.y, settings.get("camera_mode", "FOLLOW"))
            canvas.blit(bg_surf, (-15, -15))
            stars.update_and_draw(canvas, 0.2, 0.1)
            for ast in asteroids:
                ast.draw(canvas, arena_mode, cam.x, cam.y)
            for b in bullets:
                draw_bullet(canvas, b, cam.x, cam.y)
            for m in missiles:
                m.draw(canvas, cam.x, cam.y)
            p1.draw(canvas, arena_mode, cam.x, cam.y)
            p2.draw(canvas, arena_mode, cam.x, cam.y)
            fx.draw(canvas, cam.x, cam.y)
            cam.draw_radar_arrows(canvas, fonts, [opp_ship], MAGENTA if is_host else CYAN)
            draw_hud(canvas, fonts, p1, p2, p1_rounds, p2_rounds, 2, "LAN P2", arena_mode, sfx.muted, auto_fire=settings["auto_fire"])
            touch_ui.draw(canvas, my_ship, settings)
            viewport.present(screen, canvas)
            clock.tick(FPS)

        win_txt = "LAN CONNECTION LOST" if not match_over else ("PLAYER 1 WINS!" if p1_rounds > p2_rounds else "PLAYER 2 WINS!")
        return round_or_match_overlay(screen, canvas, viewport, clock, fonts, "LAN MATCH OVER", win_txt, [f"SCORE: {p1_rounds} - {p2_rounds}"], is_match_end=True)
    finally:
        touch_ui.reset_active()
        room.close()
