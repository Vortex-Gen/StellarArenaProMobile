import math
import time
import pygame
from config import WIDTH, HEIGHT, CYAN, MAGENTA, GREEN, YELLOW, ORANGE, RED, WHITE, GRAY, PANEL_BG
from paths import is_android


class TouchControls:
    def __init__(self, viewport, settings):
        self.viewport = viewport
        self.settings = settings
        self.fingers = {}
        self._tap_ability = False
        self._tap_missile = False
        self.joy_origin = (175.0, float(HEIGHT - 165))
        self.joy_vec = (0.0, 0.0)
        self.joy_mag = 0.0
        self.joy_angle = 0.0
        self.last_touch_ts = time.monotonic() if is_android() else 0.0
        self._pause_trig = False
        self._af_trig = False
        self._hud_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.sync_from_settings()

    def sync_from_settings(self):
        self.hud_scale = max(0.7, min(1.4, float(self.settings.get("hud_scale", 1.0))))
        self.hud_opacity = max(0.2, min(1.0, float(self.settings.get("hud_opacity", 0.78))))
        self.joy_type = self.settings.get("joystick_type", "FLOATING")
        self.control_mode = self.settings.get("control_mode", "JOYSTICK")

    def reset(self):
        self.fingers.clear()
        self.joy_vec = (0.0, 0.0)
        self.joy_mag = 0.0
        self._pause_trig = False
        self._af_trig = False

    def is_touch_active(self):
        if is_android() or self.fingers:
            return True
        return (time.monotonic() - self.last_touch_ts) < 6.0

    def _get_zone(self, name, def_x, def_y, def_r):
        custom = self.settings.get("custom_hud", {})
        if name in custom and isinstance(custom[name], (list, tuple)) and len(custom[name]) >= 2:
            cx, cy = float(custom[name][0]), float(custom[name][1])
        else:
            cx, cy = float(def_x), float(def_y)
        r = def_r * self.hud_scale
        cx = max(r + 12, min(WIDTH - r - 12, cx))
        cy = max(r + 12, min(HEIGHT - r - 12, cy))
        return cx, cy, r

    def get_all_zones(self):
        return {
            "joy": self._get_zone("joy", 175, HEIGHT - 165, 68),
            "fire": self._get_zone("fire", WIDTH - 145, HEIGHT - 155, 56),
            "ability": self._get_zone("ability", WIDTH - 265, HEIGHT - 120, 42),
            "missile": self._get_zone("missile", WIDTH - 235, HEIGHT - 235, 38),
            "brake": self._get_zone("brake", WIDTH - 120, HEIGHT - 275, 36),
            "autofire": self._get_zone("autofire", WIDTH - 155, 86, 26),
            "pause": self._get_zone("pause", WIDTH - 72, 86, 26),
        }

    def update_zone(self, name, lx, ly):
        custom = self.settings.setdefault("custom_hud", {})
        custom[name] = [int(lx), int(ly)]

    def reset_custom_zones(self):
        self.settings["custom_hud"] = {}

    def _classify_touch(self, lx, ly):
        zones = self.get_all_zones()
        for key in ("pause", "autofire", "fire", "ability", "missile", "brake"):
            zx, zy, zr = zones[key]
            if math.hypot(lx - zx, ly - zy) <= zr * 1.25:
                return key
        if lx < WIDTH * 0.48:
            return "joy"
        return None

    def handle_event(self, ev):
        if ev.type == pygame.FINGERDOWN:
            self.last_touch_ts = time.monotonic()
            lx, ly = self.viewport.norm_to_logical(ev.x, ev.y)
            role = self._classify_touch(lx, ly)
            if role:
                self.fingers[ev.finger_id] = [lx, ly, role]
                if role == "joy":
                    jx, jy, _ = self.get_all_zones()["joy"]
                    self.joy_origin = (lx, ly) if self.joy_type == "FLOATING" else (jx, jy)
                    self._update_joy(lx, ly)
                elif role == "pause":
                    self._pause_trig = True
                elif role == "autofire":
                    self._af_trig = True
        elif ev.type == pygame.FINGERMOTION:
            self.last_touch_ts = time.monotonic()
            if ev.finger_id in self.fingers:
                lx, ly = self.viewport.norm_to_logical(ev.x, ev.y)
                self.fingers[ev.finger_id][0] = lx
                self.fingers[ev.finger_id][1] = ly
                if self.fingers[ev.finger_id][2] == "joy":
                    self._update_joy(lx, ly)
        elif ev.type in (pygame.FINGERUP, getattr(pygame, "FINGERLOST", -999)):
            info = self.fingers.pop(ev.finger_id, None)
            if info and info[2] == "joy":
                self.joy_vec = (0.0, 0.0)
                self.joy_mag = 0.0

    def _update_joy(self, lx, ly):
        ox, oy = self.joy_origin
        dx, dy = lx - ox, ly - oy
        max_r = 66.0 * self.hud_scale
        dist = math.hypot(dx, dy)
        if dist > 4.0:
            self.joy_angle = math.degrees(math.atan2(-dy, dx)) % 360
            clamped = min(max_r, dist)
            self.joy_mag = clamped / max_r
            self.joy_vec = ((dx / dist) * clamped, (dy / dist) * clamped)
        else:
            self.joy_vec = (0.0, 0.0)
            self.joy_mag = 0.0

    def consume_pause(self):
        v = self._pause_trig
        self._pause_trig = False
        return v

    def consume_autofire(self):
        if self._af_trig:
            self._af_trig = False
            self.settings["auto_fire"] = not bool(self.settings.get("auto_fire", True))
            return True
        return False

    def get_p1_actions(self, ship):
        roles = {info[2] for info in self.fingers.values()}
        thrust = 0.0
        turn = 0.0
        if "joy" in roles and self.joy_mag > 0.12:
            thrust = min(1.0, self.joy_mag * 1.15)
            diff = (self.joy_angle - ship.angle + 180) % 360 - 180
            turn = max(-1.0, min(1.0, diff / 24.0))
        auto_f = bool(self.settings.get("auto_fire", True))
        return {
            "thrust": thrust,
            "brake": ("brake" in roles),
            "turn": turn,
            "fire": ("fire" in roles) or auto_f,
            "ability": ("ability" in roles),
            "missile": ("missile" in roles),
        }

    def draw(self, surface, fonts, ship, edit_mode=False):
        if not edit_mode and not self.is_touch_active():
            return
        self.sync_from_settings()
        self._hud_surf.fill((0, 0, 0, 0))
        zones = self.get_all_zones()
        active_roles = {info[2] for info in self.fingers.values()}

        jx, jy, jr = zones["joy"]
        ox, oy = self.joy_origin if ("joy" in active_roles and not edit_mode) else (jx, jy)
        pygame.draw.circle(self._hud_surf, (14, 24, 44, 150), (int(ox), int(oy)), int(jr))
        pygame.draw.circle(self._hud_surf, (*CYAN, 210), (int(ox), int(oy)), int(jr), 2)
        kx, ky = int(ox + self.joy_vec[0]), int(oy + self.joy_vec[1])
        pygame.draw.circle(self._hud_surf, (*CYAN, 235), (kx, ky), int(24 * self.hud_scale))

        auto_f = bool(self.settings.get("auto_fire", True))
        btn_specs = [
            ("fire", "FIRE", RED if not auto_f else ORANGE, ("fire" in active_roles) or auto_f),
            ("ability", "SKILL", GREEN if (ship and ship.ability_cd <= 0) else GRAY, "ability" in active_roles),
            ("missile", f"MSL:{ship.missiles if ship else 2}", YELLOW if (ship and ship.missiles > 0) else GRAY, "missile" in active_roles),
            ("brake", "BRK", MAGENTA, "brake" in active_roles),
            ("autofire", "AF:ON" if auto_f else "AF:OFF", GREEN if auto_f else GRAY, auto_f),
            ("pause", "II", WHITE, False),
        ]
        for key, label, col, lit in btn_specs:
            bx, by, br = zones[key]
            fill = (*col, 95) if lit else (12, 18, 34, 165)
            pygame.draw.circle(self._hud_surf, fill, (int(bx), int(by)), int(br))
            pygame.draw.circle(self._hud_surf, (*col, 235), (int(bx), int(by)), int(br), 3 if lit else 2)
            ts = fonts["tiny" if br < 34 else "small"].render(label, True, WHITE)
            self._hud_surf.blit(ts, (int(bx - ts.get_width() // 2), int(by - ts.get_height() // 2)))
            if edit_mode:
                pygame.draw.circle(self._hud_surf, (*YELLOW, 220), (int(bx), int(by)), int(br + 6), 1)

        self._hud_surf.set_alpha(int(self.hud_opacity * 255))
        surface.blit(self._hud_surf, (0, 0))
