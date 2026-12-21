import math
import pygame
from config import WIDTH, HEIGHT, CYAN, MAGENTA, GREEN, YELLOW, GOLD, ORANGE, RED, WHITE, GRAY
from storage import save_settings

DEFAULT_HUD_LAYOUT = {
    "joy": [165, 545, 84],
    "brake": [315, 616, 40],
    "fire": [1135, 560, 64],
    "ability": [986, 610, 48],
    "missile": [1152, 412, 46],
    "ult": [1004, 466, 46],
    "autofire": [1032, 118, 36],
    "pause": [1192, 118, 38],
}


def _draw_hud_icon(surf, role, cx, cy, r, col):
    if role == "fire":
        ir = max(10, int(r * 0.42))
        pygame.draw.circle(surf, col, (cx, cy), ir, 2)
        pygame.draw.circle(surf, WHITE, (cx, cy), max(3, ir // 3))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            pygame.draw.line(surf, WHITE, (cx + dx * (ir - 4), cy + dy * (ir - 4)), (cx + dx * (ir + 5), cy + dy * (ir + 5)), 2)
    elif role == "missile":
        s = max(10, int(r * 0.42))
        pygame.draw.polygon(surf, WHITE, [(cx + s, cy - s), (cx - s // 3, cy - s // 4), (cx + s // 4, cy + s // 3)])
        pygame.draw.polygon(surf, col, [(cx - s // 3, cy - s // 4), (cx - s, cy + s), (cx + s // 4, cy + s // 3)])
    elif role == "ability":
        s = max(10, int(r * 0.44))
        pygame.draw.polygon(surf, WHITE, [(cx + 2, cy - s), (cx - s // 2 - 2, cy + 2), (cx + 1, cy + 2),
                                          (cx - 2, cy + s), (cx + s // 2 + 2, cy - 2), (cx - 1, cy - 2)])
    elif role == "ult":
        s = max(11, int(r * 0.46))
        pts = [(int(cx + math.cos(i * math.pi / 4) * (s if i % 2 == 0 else s * 0.45)),
                int(cy + math.sin(i * math.pi / 4) * (s if i % 2 == 0 else s * 0.45))) for i in range(8)]
        pygame.draw.polygon(surf, col, pts)
        pygame.draw.circle(surf, WHITE, (cx, cy), max(3, s // 4))
    elif role == "brake":
        s = max(8, int(r * 0.36))
        for off in (-4, 5):
            pygame.draw.lines(surf, WHITE, False, [(cx + off + s // 2, cy - s), (cx + off - s // 2, cy), (cx + off + s // 2, cy + s)], 3)
    elif role == "pause":
        w, h = max(4, r // 6), max(10, int(r * 0.40))
        pygame.draw.rect(surf, WHITE, (cx - w - 3, cy - h, w, h * 2), border_radius=2)
        pygame.draw.rect(surf, WHITE, (cx + 3, cy - h, w, h * 2), border_radius=2)


class TouchControls:
    def __init__(self, viewport, settings):
        self.viewport, self.settings = viewport, settings
        self.fingers = {}
        self.joy_vec, self.joy_mag, self.joy_angle, self._joy_origin = (0.0, 0.0), 0.0, 0.0, None
        self.fire_aim_vec, self.fire_aim_angle, self._fire_origin = (0.0, 0.0), None, None
        self._pause_trig = self._af_trig = False
        self._buf_ab = self._buf_msl = self._buf_ult = 0
        self._drag_role, self._drag_off = None, (0.0, 0.0)
        self._btn_cache, self._lbl_cache, self._knob_cache = {}, {}, {}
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
        lay["autofire"][2] = max(36, int(lay["autofire"][2]))
        lay["pause"][2] = max(38, int(lay["pause"][2]))
        for rk in ("autofire", "pause"):
            lay[rk][0] = min(float(WIDTH - 56), max(56.0, float(lay[rk][0])))
            lay[rk][1] = max(110.0, float(lay[rk][1]))
        lay["joy"][0] = max(118.0, min(WIDTH * 0.42, float(lay["joy"][0])))
        lay["joy"][1] = max(180.0, min(float(HEIGHT - 102), float(lay["joy"][1])))
        return lay

    def reset_layout(self):
        self.settings["hud_layout"] = {k: list(v) for k, v in DEFAULT_HUD_LAYOUT.items()}
        save_settings(self.settings)

    def sync_from_settings(self):
        self.settings["dynamic_joy"] = (self.settings.get("joystick_type", "FLOATING") == "FLOATING")

    def get_all_zones(self):
        sc = float(self.settings.get("hud_scale", 1.0))
        return {k: (float(v[0]), float(v[1]), float(v[2]) * sc) for k, v in self.get_layout().items()}

    def update_zone(self, name, lx, ly):
        lay = self.get_layout()
        if name in lay:
            lay[name][0] = round(max(52.0, min(float(WIDTH - 52), float(lx))), 1)
            lay[name][1] = round(max(96.0, min(float(HEIGHT - 48), float(ly))), 1)

    def reset_custom_zones(self):
        self.reset_layout()

    def reset(self):
        self.fingers.clear()
        self.joy_vec, self.joy_mag, self._joy_origin = (0.0, 0.0), 0.0, None
        self.fire_aim_vec, self.fire_aim_angle, self._fire_origin = (0.0, 0.0), None, None
        self._pause_trig = self._af_trig = False
        self._buf_ab = self._buf_msl = self._buf_ult = 0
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
            return ("f", getattr(ev, "touch_id", 0), ev.finger_id), self.viewport.norm_to_logical(ev.x, ev.y)
        if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
            if getattr(ev, "touch", False):
                return None, None
            if ev.type != pygame.MOUSEMOTION and getattr(ev, "button", 1) != 1:
                return None, None
            if ev.type == pygame.MOUSEMOTION and not getattr(ev, "buttons", (0,))[0]:
                return None, None
            return "mouse", self.viewport.screen_to_logical(*ev.pos)
        return None, None

    def _hit_role(self, lx, ly, mult=1.22, exclude=()):
        lay, sc = self.get_layout(), float(self.settings.get("hud_scale", 1.0))
        best_r, best_score = None, 99999.0
        for role in ("pause", "autofire", "ult", "ability", "missile", "brake", "fire", "joy"):
            if role in exclude:
                continue
            cx, cy, rad = lay[role]
            hit_r = max(48.0, rad * sc * mult) if role in ("pause", "autofire") else rad * sc * mult
            d = math.hypot(lx - cx, ly - cy)
            if d <= hit_r:
                score = d / max(1.0, rad)
                if score < best_score:
                    best_score, best_r = score, role
        return best_r

    def handle_event(self, ev, edit_mode=False):
        fid, pos = self._ev_pos(ev)
        if fid is None or pos is None:
            return
        lx, ly = pos
        lay = self.get_layout()
        if edit_mode:
            if ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN):
                role = self._hit_role(lx, ly, 1.32)
                if role:
                    self._drag_role = role
                    self._drag_off = (lay[role][0] - lx, lay[role][1] - ly)
            elif ev.type in (pygame.FINGERMOTION, pygame.MOUSEMOTION) and self._drag_role:
                lay[self._drag_role][0] = round(max(52.0, min(float(WIDTH - 52), lx + self._drag_off[0])), 1)
                lay[self._drag_role][1] = round(max(96.0, min(float(HEIGHT - 48), ly + self._drag_off[1])), 1)
            elif ev.type in (pygame.FINGERUP, pygame.MOUSEBUTTONUP) and self._drag_role:
                self._drag_role = None
                save_settings(self.settings)
            return

        if ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN):
            active_roles = {info[2] for info in self.fingers.values()}
            excl = tuple(r for r in ("joy", "fire") if r in active_roles)
            role = self._hit_role(lx, ly, 1.24, exclude=excl)
            if role is None and "joy" not in active_roles and lx < WIDTH * 0.44 and ly > 95:
                role = "joy"
            if role:
                self.fingers[fid] = [lx, ly, role]
                if role == "joy":
                    if self.settings.get("dynamic_joy", True):
                        self._joy_origin = (max(118.0, min(WIDTH * 0.40, lx)), max(185.0, min(HEIGHT - 105.0, ly)))
                    else:
                        self._joy_origin = (lay["joy"][0], lay["joy"][1])
                    self._update_joy(lx, ly)
                elif role == "fire":
                    self._fire_origin = (lay["fire"][0], lay["fire"][1])
                    self._update_fire_aim(lx, ly)
                elif role == "ability":
                    self._buf_ab = 8
                elif role == "missile":
                    self._buf_msl = 8
                elif role == "ult":
                    self._buf_ult = 8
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
                elif info[2] == "fire":
                    self._update_fire_aim(lx, ly)
        elif ev.type in (pygame.FINGERUP, pygame.MOUSEBUTTONUP):
            info = self.fingers.pop(fid, None)
            if info and info[2] == "joy":
                self.joy_vec, self.joy_mag, self._joy_origin = (0.0, 0.0), 0.0, None
            elif info and info[2] == "fire":
                self.fire_aim_vec, self.fire_aim_angle, self._fire_origin = (0.0, 0.0), None, None

    def handle_edit_event(self, ev):
        self.handle_event(ev, edit_mode=True)

    def _update_joy(self, lx, ly):
        lay = self.get_layout()
        ox, oy = self._joy_origin or (lay["joy"][0], lay["joy"][1])
        max_r = max(24.0, lay["joy"][2] * float(self.settings.get("hud_scale", 1.0)))
        dx, dy = lx - ox, ly - oy
        dist = math.hypot(dx, dy)
        self.joy_mag = min(1.0, dist / max_r)
        if dist > 2.0:
            self.joy_angle = math.degrees(math.atan2(-dy, dx)) % 360
            sc = min(dist, max_r) / (dist * max_r)
            self.joy_vec = (dx * sc, dy * sc)
        else:
            self.joy_vec = (0.0, 0.0)

    def _update_fire_aim(self, lx, ly):
        ox, oy = self._fire_origin or (self.get_layout()["fire"][0], self.get_layout()["fire"][1])
        max_r = max(28.0, self.get_layout()["fire"][2] * float(self.settings.get("hud_scale", 1.0)))
        dx, dy = lx - ox, ly - oy
        dist = math.hypot(dx, dy)
        if dist >= 12.0:
            self.fire_aim_angle = math.degrees(math.atan2(-dy, dx)) % 360
            sc = min(dist, max_r) / (dist * max_r)
            self.fire_aim_vec = (dx * sc, dy * sc)
        else:
            self.fire_aim_angle = None
            self.fire_aim_vec = (0.0, 0.0)

    def get_p1_actions(self, ship):
        roles = {info[2] for info in self.fingers.values()}
        ab = ("ability" in roles) or (self._buf_ab > 0)
        msl = ("missile" in roles) or (self._buf_msl > 0)
        ult = ("ult" in roles) or (self._buf_ult > 0)
        if self._buf_ab > 0:
            self._buf_ab -= 1
        if self._buf_msl > 0:
            self._buf_msl -= 1
        if self._buf_ult > 0:
            self._buf_ult -= 1
        thrust = turn = 0.0
        if "joy" in roles and self.joy_mag > 0.10:
            thrust = 1.18 if self.joy_mag >= 0.84 else min(1.0, self.joy_mag * 1.15)
            turn = max(-1.0, min(1.0, ((self.joy_angle - ship.angle + 180) % 360 - 180) / 22.0))
        return {
            "thrust": thrust, "brake": ("brake" in roles), "turn": turn, "aim_angle": self.fire_aim_angle,
            "fire": ("fire" in roles) or bool(self.settings.get("auto_fire", True)),
            "ability": ab, "missile": msl, "ult": ult,
        }

    def draw(self, canvas, fonts, ship=None, edit_mode=False):
        lay, sc = self.get_layout(), float(self.settings.get("hud_scale", 1.0))
        alpha = int(225 * max(0.30, min(1.0, float(self.settings.get("hud_opacity", 0.80)))))
        active_roles = {info[2] for info in self.fingers.values()}
        auto_on = bool(self.settings.get("auto_fire", True))
        if len(self._btn_cache) > 64:
            self._btn_cache.clear()
        if len(self._lbl_cache) > 96:
            self._lbl_cache.clear()
        fnt = fonts.get("tiny") or fonts.get("small")
        ult_ready = bool(ship and (getattr(ship, "ult_ready", False) or getattr(ship, "overdrive_charge", 0.0) >= 100.0))
        sprint = ("joy" in active_roles and self.joy_mag >= 0.84)
        specs = [
            ("joy", GOLD if sprint else CYAN, ""), ("brake", YELLOW, "BRAKE"),
            ("fire", RED, "AIM" if self.fire_aim_angle is not None else "FIRE"),
            ("ability", MAGENTA, "SKILL"), ("missile", ORANGE, "MSL"),
            ("ult", GOLD if ult_ready else GRAY, "ULT"),
            ("autofire", GREEN if auto_on else GRAY, "AUTO:ON" if auto_on else "AUTO:OFF"), ("pause", CYAN, ""),
        ]
        for role, col, lbl in specs:
            cx, cy, rad = lay[role]
            if role == "joy" and self._joy_origin and not edit_mode:
                cx, cy = self._joy_origin
            pressed = (role in active_roles) or (edit_mode and self._drag_role == role)
            r = max(18, int(rad * sc * (0.93 if pressed and role not in ("joy", "fire") else 1.0)))
            bkey = (role, r, col, alpha, pressed)
            surf = self._btn_cache.get(bkey)
            if surf is None:
                surf = pygame.Surface((r * 2 + 16, r * 2 + 16), pygame.SRCALPHA)
                c = (r + 8, r + 8)
                pygame.draw.circle(surf, (*col[:3], 44 if pressed else 24), c, r + 4)
                pygame.draw.circle(surf, (10, 16, 32, min(240, alpha + 30)), c, r)
                pygame.draw.circle(surf, (*col[:3], min(220, alpha // 2 + (80 if pressed else 32))), c, max(4, r - 5))
                pygame.draw.circle(surf, (255, 255, 255, 240) if pressed else (*col[:3], min(255, alpha + 40)), c, r, 3 if pressed else 2)
                if role != "joy":
                    _draw_hud_icon(surf, role, c[0], c[1] - (5 if lbl else 0), r, col)
                self._btn_cache[bkey] = surf
            ox, oy = int(cx - r - 8), int(cy - r - 8)
            canvas.blit(surf, (ox, oy))
            mx, my = ox + r + 8, oy + r + 8
            if role == "joy":
                if "joy" in active_roles and self.joy_mag > 0.10:
                    ar = math.radians(self.joy_angle)
                    pygame.draw.arc(canvas, GOLD if sprint else CYAN, (mx - r - 3, my - r - 3, (r + 3) * 2, (r + 3) * 2), ar - 0.55, ar + 0.55, 4)
                kr = max(14, int(r * 0.36))
                ks = self._knob_cache.get((kr, alpha))
                if ks is None:
                    ks = pygame.Surface((kr * 2 + 4, kr * 2 + 4), pygame.SRCALPHA)
                    pygame.draw.circle(ks, (0, 240, 255, min(255, alpha + 45)), (kr + 2, kr + 2), kr)
                    pygame.draw.circle(ks, (255, 255, 255, min(255, alpha + 60)), (kr + 2, kr + 2), max(4, kr // 2), 2)
                    self._knob_cache[(kr, alpha)] = ks
                canvas.blit(ks, (int(mx + self.joy_vec[0] * (r * 0.62) - kr - 2), int(my + self.joy_vec[1] * (r * 0.62) - kr - 2)))
                continue
            if role == "fire" and self.fire_aim_angle is not None:
                ax, ay = int(mx + self.fire_aim_vec[0] * (r * 0.55)), int(my + self.fire_aim_vec[1] * (r * 0.55))
                pygame.draw.line(canvas, GOLD, (mx, my), (ax, ay), 3)
                pygame.draw.circle(canvas, WHITE, (ax, ay), 9, 2)
            pct, sub = 1.0, lbl
            if ship is not None and not edit_mode:
                if role == "ability" and getattr(ship, "ability_cd", 0) > 0:
                    pct = 1.0 - ship.ability_cd / float(max(1, ship.ability_max_cd))
                    sub = f"{int(math.ceil(ship.ability_cd / 60.0))}S"
                elif role == "missile":
                    sub = f"x{getattr(ship, 'missiles', 0)}"
                elif role == "ult":
                    pct = 1.0 if ult_ready else max(0.0, getattr(ship, "overdrive_charge", 0.0) / 100.0)
                    sub = "ULT!" if ult_ready else f"{int(pct * 100)}%"
            if 0.02 < pct < 0.99:
                pygame.draw.arc(canvas, GOLD if role == "ult" else WHITE, (mx - r, my - r, r * 2, r * 2), math.pi / 2, math.pi / 2 + pct * math.pi * 2, 3)
            if sub and fnt:
                ts = self._lbl_cache.get((sub, id(fnt)))
                if ts is None:
                    ts = fnt.render(sub, True, WHITE)
                    self._lbl_cache[(sub, id(fnt))] = ts
                canvas.blit(ts, (mx - ts.get_width() // 2, my + r - ts.get_height() - 5 if role != "autofire" else my - ts.get_height() // 2))
