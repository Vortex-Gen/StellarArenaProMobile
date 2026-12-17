import math
import pygame
from config import WIDTH, HEIGHT, CYAN, MAGENTA, GREEN, YELLOW, GOLD, ORANGE, RED, WHITE, GRAY
from storage import save_settings

DEFAULT_HUD_LAYOUT = {
    "joy": [155, 555, 84],
    "brake": [305, 618, 40],
    "fire": [1135, 565, 62],
    "ability": [1005, 608, 46],
    "missile": [1148, 428, 44],
    "autofire": [1042, 108, 32],
    "pause": [1216, 108, 32],
}


class TouchControls:
    def __init__(self, viewport, settings):
        self.viewport = viewport
        self.settings = settings
        self.fingers = {}
        self.joy_vec = (0.0, 0.0)
        self.joy_mag = 0.0
        self.joy_angle = 0.0
        self._joy_origin = None
        self._pause_trig = False
        self._af_trig = False
        self._tap_ability = False
        self._tap_missile = False
        self._drag_role = None
        self._drag_off = (0.0, 0.0)
        self.get_layout()
        self.sync_from_settings()

    def get_layout(self):
        lay = self.settings.get("hud_layout")
        if not isinstance(lay, dict):
            lay = {}
            self.settings["hud_layout"] = lay
        for k, v in DEFAULT_HUD_LAYOUT.items():
            if k not in lay or len(lay[k]) < 3:
                lay[k] = list(v)
        return lay

    def reset_layout(self):
        self.settings["hud_layout"] = {k: list(v) for k, v in DEFAULT_HUD_LAYOUT.items()}
        save_settings(self.settings)

    def sync_from_settings(self):
        self.settings["dynamic_joy"] = (self.settings.get("joystick_type", "FLOATING") == "FLOATING")

    def get_all_zones(self):
        lay = self.get_layout()
        sc = float(self.settings.get("hud_scale", 1.0))
        return {k: (float(v[0]), float(v[1]), float(v[2]) * sc) for k, v in lay.items()}

    def update_zone(self, name, lx, ly):
        lay = self.get_layout()
        if name in lay:
            lay[name][0] = round(max(44.0, min(float(WIDTH - 44), float(lx))), 1)
            lay[name][1] = round(max(84.0, min(float(HEIGHT - 44), float(ly))), 1)

    def reset_custom_zones(self):
        self.reset_layout()

    def reset(self):
        self.fingers.clear()
        self.joy_vec = (0.0, 0.0)
        self.joy_mag = 0.0
        self._joy_origin = None
        self._pause_trig = False
        self._af_trig = False
        self._tap_ability = False
        self._tap_missile = False
        self._drag_role = None

    def consume_pause(self):
        v = self._pause_trig
        self._pause_trig = False
        return v

    def consume_autofire(self):
        v = self._af_trig
        self._af_trig = False
        return v

    def _ev_pos(self, ev):
        if ev.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
            fid = (getattr(ev, "touch_id", 0), ev.finger_id)
            return fid, self.viewport.norm_to_logical(ev.x, ev.y)
        if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
            if getattr(ev, "touch", False):
                return None, None
            if ev.type != pygame.MOUSEMOTION and getattr(ev, "button", 1) != 1:
                return None, None
            if ev.type == pygame.MOUSEMOTION and not getattr(ev, "buttons", (0,))[0]:
                return None, None
            return "mouse", self.viewport.screen_to_logical(*ev.pos)
        return None, None

    def _hit_role(self, lx, ly, mult=1.25):
        lay = self.get_layout()
        sc = float(self.settings.get("hud_scale", 1.0))
        order = ("pause", "autofire", "ability", "missile", "fire", "brake", "joy")
        best_r = None
        best_d = 99999.0
        for role in order:
            cx, cy, rad = lay[role]
            d = math.hypot(lx - cx, ly - cy)
            if d <= rad * sc * mult and d < best_d:
                best_d = d
                best_r = role
        return best_r

    def handle_event(self, ev, edit_mode=False):
        fid, pos = self._ev_pos(ev)
        if fid is None or pos is None:
            return
        lx, ly = pos
        lay = self.get_layout()

        if edit_mode:
            if ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN):
                role = self._hit_role(lx, ly, mult=1.35)
                if role:
                    self._drag_role = role
                    self._drag_off = (lay[role][0] - lx, lay[role][1] - ly)
            elif ev.type in (pygame.FINGERMOTION, pygame.MOUSEMOTION) and self._drag_role:
                nx = max(44.0, min(float(WIDTH - 44), lx + self._drag_off[0]))
                ny = max(84.0, min(float(HEIGHT - 44), ly + self._drag_off[1]))
                lay[self._drag_role][0] = round(nx, 1)
                lay[self._drag_role][1] = round(ny, 1)
            elif ev.type in (pygame.FINGERUP, pygame.MOUSEBUTTONUP) and self._drag_role:
                self._drag_role = None
                save_settings(self.settings)
            return

        if ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN):
            role = self._hit_role(lx, ly, mult=1.28)
            if role is None and lx < WIDTH * 0.46 and ly > 85:
                role = "joy"
            if role:
                self.fingers[fid] = [lx, ly, role]
                if role == "joy":
                    if self.settings.get("dynamic_joy", True):
                        self._joy_origin = (lx, ly)
                    else:
                        self._joy_origin = (lay["joy"][0], lay["joy"][1])
                    self._update_joy(lx, ly)
                elif role == "ability":
                    self._tap_ability = True
                elif role == "missile":
                    self._tap_missile = True
                elif role == "pause":
                    self._pause_trig = True
                elif role == "autofire":
                    self.settings["auto_fire"] = not bool(self.settings.get("auto_fire", True))
                    save_settings(self.settings)
                    self._af_trig = True

        elif ev.type in (pygame.FINGERMOTION, pygame.MOUSEMOTION):
            info = self.fingers.get(fid)
            if info:
                info[0], info[1] = lx, ly
                if info[2] == "joy":
                    self._update_joy(lx, ly)

        elif ev.type in (pygame.FINGERUP, pygame.MOUSEBUTTONUP):
            info = self.fingers.pop(fid, None)
            if info and info[2] == "joy":
                self.joy_vec = (0.0, 0.0)
                self.joy_mag = 0.0
                self._joy_origin = None

    def handle_edit_event(self, ev):
        self.handle_event(ev, edit_mode=True)

    def _update_joy(self, lx, ly):
        lay = self.get_layout()
        ox, oy = self._joy_origin or (lay["joy"][0], lay["joy"][1])
        sc = float(self.settings.get("hud_scale", 1.0))
        max_r = max(24.0, lay["joy"][2] * sc)
        dx, dy = lx - ox, ly - oy
        dist = math.hypot(dx, dy)
        self.joy_mag = min(1.0, dist / max_r)
        if dist > 2.0:
            self.joy_angle = math.degrees(math.atan2(-dy, dx)) % 360
            clamped = min(dist, max_r)
            self.joy_vec = ((dx / dist) * (clamped / max_r), (dy / dist) * (clamped / max_r))
        else:
            self.joy_vec = (0.0, 0.0)

    def get_p1_actions(self, ship):
        roles = {info[2] for info in self.fingers.values()}
        tap_ab = self._tap_ability
        tap_msl = self._tap_missile
        self._tap_ability = False
        self._tap_missile = False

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
            "ability": ("ability" in roles) or tap_ab,
            "missile": ("missile" in roles) or tap_msl,
        }

    def draw(self, canvas, fonts, ship=None, edit_mode=False):
        lay = self.get_layout()
        sc = float(self.settings.get("hud_scale", 1.0))
        op = max(0.2, min(1.0, float(self.settings.get("hud_opacity", 0.65))))
        alpha = int(215 * op)
        active_roles = {info[2] for info in self.fingers.values()}
        auto_on = bool(self.settings.get("auto_fire", True))

        btn_cache = getattr(self, "_btn_surf_cache", None)
        if btn_cache is None:
            btn_cache = {}
            self._btn_surf_cache = btn_cache
        lbl_cache = getattr(self, "_lbl_surf_cache", None)
        if lbl_cache is None:
            lbl_cache = {}
            self._lbl_surf_cache = lbl_cache
        knob_cache = getattr(self, "_knob_surf_cache", None)
        if knob_cache is None:
            knob_cache = {}
            self._knob_surf_cache = knob_cache
        if len(btn_cache) > 48:
            btn_cache.clear()
        if len(lbl_cache) > 96:
            lbl_cache.clear()
        if len(knob_cache) > 16:
            knob_cache.clear()

        specs = [
            ("joy", CYAN, "THRUST"),
            ("brake", YELLOW, "BRAKE"),
            ("fire", RED, "FIRE"),
            ("ability", MAGENTA, "SKILL"),
            ("missile", ORANGE, "MSL"),
            ("autofire", GREEN if auto_on else GRAY, "AUTO:ON" if auto_on else "AUTO:OFF"),
            ("pause", WHITE, "II"),
        ]

        fnt = fonts.get("tiny") or fonts.get("small")
        fnt_id = id(fnt) if fnt else 0

        for role, col, lbl in specs:
            cx, cy, rad = lay[role]
            if role == "joy" and self._joy_origin and not edit_mode:
                cx, cy = self._joy_origin
            r = max(16, int(rad * sc))
            pressed = (role in active_roles) or (edit_mode and self._drag_role == role)
            bkey = (role, r, col, alpha, pressed)
            surf = btn_cache.get(bkey)
            if surf is None:
                surf = pygame.Surface((r * 2 + 8, r * 2 + 8), pygame.SRCALPHA)
                center = (r + 4, r + 4)
                fill_a = min(230, alpha // 2 + (55 if pressed else 0))
                pygame.draw.circle(surf, (col[0], col[1], col[2], fill_a), center, r)
                pygame.draw.circle(surf, (col[0], col[1], col[2], min(255, alpha + 35)), center, r, 3 if pressed else 2)
                btn_cache[bkey] = surf

            ox, oy = int(cx - r - 4), int(cy - r - 4)
            canvas.blit(surf, (ox, oy))
            center_x = ox + r + 4
            center_y = oy + r + 4

            if role == "joy":
                kr = max(12, int(r * 0.36))
                kkey = (kr, alpha)
                ksurf = knob_cache.get(kkey)
                if ksurf is None:
                    ksurf = pygame.Surface((kr * 2 + 2, kr * 2 + 2), pygame.SRCALPHA)
                    pygame.draw.circle(ksurf, (0, 240, 255, min(255, alpha + 40)), (kr + 1, kr + 1), kr)
                    knob_cache[kkey] = ksurf
                kx = int(center_x + self.joy_vec[0] * (r * 0.62))
                ky = int(center_y + self.joy_vec[1] * (r * 0.62))
                canvas.blit(ksurf, (kx - kr - 1, ky - kr - 1))

            sub = lbl
            if ship is not None and not edit_mode:
                if role == "ability" and getattr(ship, "ability_cd", 0) > 0:
                    sub = f"{ship.ability_cd / 60.0:.1f}S"
                elif role == "missile":
                    sub = f"MSL {getattr(ship, 'missiles', 0)}"

            if fnt:
                tkey = (sub, fnt_id)
                ts = lbl_cache.get(tkey)
                if ts is None:
                    ts = fnt.render(sub, True, WHITE)
                    lbl_cache[tkey] = ts
                canvas.blit(ts, (center_x - ts.get_width() // 2, center_y - ts.get_height() // 2))
