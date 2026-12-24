import math, pygame
from config import WIDTH, HEIGHT, CYAN, MAGENTA, GREEN, YELLOW, GOLD, ORANGE, RED, WHITE, GRAY
from storage import save_settings

DEFAULT_HUD_LAYOUT = {
    "joy": [168, 542, 86], "brake": [318, 616, 40], "dash": [292, 492, 38], "fire": [1132, 558, 66], "ability": [982, 608, 48],
    "missile": [1148, 408, 46], "ult": [1000, 462, 48], "autofire": [1032, 118, 36], "pause": [1192, 118, 38],
}

def _poly_pts(cx, cy, r, sides=8, rot=math.pi / 8.0):
    return [(int(cx + math.cos(rot + i * 2 * math.pi / sides) * r), int(cy + math.sin(rot + i * 2 * math.pi / sides) * r)) for i in range(sides)]

def _draw_hud_icon(surf, role, cx, cy, r, col):
    if role == "fire":
        ir = max(12, int(r * 0.40))
        pygame.draw.circle(surf, col, (cx, cy), ir, 2); pygame.draw.circle(surf, WHITE, (cx, cy), max(3, ir // 4))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)): pygame.draw.line(surf, WHITE, (cx + dx * (ir - 4), cy + dy * (ir - 4)), (cx + dx * (ir + 6), cy + dy * (ir + 6)), 2)
    elif role == "missile":
        s = max(11, int(r * 0.44))
        pygame.draw.polygon(surf, WHITE, [(cx + s, cy - s), (cx - s // 3, cy - s // 4), (cx + s // 4, cy + s // 3)])
        pygame.draw.polygon(surf, col, [(cx - s // 3, cy - s // 4), (cx - s, cy + s), (cx + s // 4, cy + s // 3)])
    elif role == "ability":
        s = max(11, int(r * 0.45))
        pygame.draw.polygon(surf, WHITE, [(cx + 2, cy - s), (cx - s // 2 - 2, cy + 2), (cx + 1, cy + 2), (cx - 2, cy + s), (cx + s // 2 + 2, cy - 2), (cx - 1, cy - 2)])
    elif role == "ult":
        s = max(12, int(r * 0.46))
        pts = [(int(cx + math.cos(i * math.pi / 4) * (s if i % 2 == 0 else s * 0.44)), int(cy + math.sin(i * math.pi / 4) * (s if i % 2 == 0 else s * 0.44))) for i in range(8)]
        pygame.draw.polygon(surf, col, pts); pygame.draw.circle(surf, WHITE, (cx, cy), max(3, s // 4))
    elif role == "dash":
        s = max(9, int(r * 0.40))
        pygame.draw.lines(surf, WHITE, False, [(cx - s, cy - s // 2), (cx + s // 2, cy), (cx - s, cy + s // 2)], 3)
        pygame.draw.lines(surf, col, False, [(cx - 1, cy - s // 2), (cx + s, cy), (cx - 1, cy + s // 2)], 3)
    elif role == "brake":
        s = max(9, int(r * 0.36))
        for off in (-4, 5): pygame.draw.lines(surf, WHITE, False, [(cx + off + s // 2, cy - s), (cx + off - s // 2, cy), (cx + off + s // 2, cy + s)], 3)
    elif role == "pause":
        w, h = max(4, r // 6), max(10, int(r * 0.40))
        pygame.draw.rect(surf, WHITE, (cx - w - 3, cy - h, w, h * 2), border_radius=2); pygame.draw.rect(surf, WHITE, (cx + 3, cy - h, w, h * 2), border_radius=2)

def _bake_layered_ctrl(role, r, col, alpha, pressed, has_lbl):
    surf = pygame.Surface((r * 2 + 24, r * 2 + 24), pygame.SRCALPHA); c = (r + 12, r + 12)
    cx, cy = c
    if role in ("joy", "fire"):
        pygame.draw.circle(surf, (2, 4, 10, min(195, alpha)), (cx, cy + 4), r + 4)
        pygame.draw.circle(surf, (*col[:3], 64 if pressed else 30), c, r + 8, 4)
        pygame.draw.circle(surf, (18, 28, 48, min(240, alpha + 30)), c, r)
        pygame.draw.circle(surf, (6, 11, 22, min(235, alpha + 20)), c, max(10, r - 7))
        pygame.draw.circle(surf, (14, 24, 46, min(195, alpha)), c, max(8, int(r * 0.68)))
        pygame.draw.circle(surf, (*col[:3], 88), c, max(8, int(r * 0.56)), 1)
        pygame.draw.arc(surf, (255, 255, 255, min(180, alpha)), (cx - r + 4, cy - r + 4, (r - 4) * 2, (r - 4) * 2), 0.35, 2.75, 2)
        pygame.draw.circle(surf, (255, 255, 255, 245) if pressed else (*col[:3], min(255, alpha + 45)), c, r, 3 if pressed else 2)
        for a in range(0, 360, 45):
            ar = math.radians(a)
            pygame.draw.line(surf, (*col[:3], min(255, alpha)), (int(cx + math.cos(ar) * (r - 12)), int(cy + math.sin(ar) * (r - 12))), (int(cx + math.cos(ar) * (r - 2)), int(cy + math.sin(ar) * (r - 2))), 2)
        if role == "fire": _draw_hud_icon(surf, role, cx, cy - 6, r, col)
    else:
        pts_o, pts_m, pts_i = _poly_pts(cx, cy, r), _poly_pts(cx, cy, max(8, r - 5)), _poly_pts(cx, cy, max(6, r - 10))
        if not pressed:
            pygame.draw.polygon(surf, (2, 4, 10, min(200, alpha)), _poly_pts(cx, cy + 4, r))
            pygame.draw.polygon(surf, (*col[:3], 42), _poly_pts(cx, cy, r + 5), 2)
        pygame.draw.polygon(surf, (22, 34, 58, min(245, alpha + 35)), pts_o)
        pygame.draw.polygon(surf, (8, 14, 28, min(240, alpha + 25)), pts_m)
        pygame.draw.polygon(surf, (*col[:3], min(215, alpha // 2 + (85 if pressed else 36))), pts_i)
        pygame.draw.arc(surf, (255, 255, 255, min(160, alpha)), (cx - r + 6, cy - r + 6, (r - 6) * 2, (r - 6) * 2), 0.5, 2.6, 2)
        pygame.draw.polygon(surf, (255, 255, 255, 245) if pressed else (*col[:3], min(255, alpha + 45)), pts_o, 2)
        _draw_hud_icon(surf, role, cx, cy - (6 if has_lbl else 0), r, col)
    return surf

class TouchControls:
    def __init__(self, viewport, settings):
        self.viewport, self.settings, self.fingers = viewport, settings, {}
        self.joy_vec, self.joy_mag, self.joy_angle, self._joy_origin = (0.0, 0.0), 0.0, 0.0, None
        self.fire_aim_vec, self.fire_aim_angle, self._fire_origin = (0.0, 0.0), None, None
        self._pause_trig = self._af_trig = False
        self._buf_ab = self._buf_msl = self._buf_ult = self._buf_dash = 0
        self._drag_role, self._drag_off = None, (0.0, 0.0)
        self._btn_cache, self._lbl_cache, self._knob_cache = {}, {}, {}
        self.get_layout(); self.sync_from_settings()

    def get_layout(self):
        lay = self.settings.get("hud_layout")
        if not isinstance(lay, dict): lay = {}; self.settings["hud_layout"] = lay
        for k, v in DEFAULT_HUD_LAYOUT.items():
            if k not in lay or len(lay[k]) < 3: lay[k] = list(v)
        lay["autofire"][2] = max(36, int(lay["autofire"][2])); lay["pause"][2] = max(38, int(lay["pause"][2]))
        for rk in ("autofire", "pause"):
            lay[rk][0] = min(float(WIDTH - 56), max(56.0, float(lay[rk][0]))); lay[rk][1] = max(116.0, float(lay[rk][1]))
        lay["joy"][0] = max(118.0, min(WIDTH * 0.42, float(lay["joy"][0]))); lay["joy"][1] = max(180.0, min(float(HEIGHT - 102), float(lay["joy"][1])))
        return lay

    def reset_layout(self): self.settings["hud_layout"] = {k: list(v) for k, v in DEFAULT_HUD_LAYOUT.items()}; save_settings(self.settings)
    def sync_from_settings(self): self.settings["dynamic_joy"] = (self.settings.get("joystick_type", "FLOATING") == "FLOATING")
    def get_all_zones(self): sc = float(self.settings.get("hud_scale", 1.0)); return {k: (float(v[0]), float(v[1]), float(v[2]) * sc) for k, v in self.get_layout().items()}
    def update_zone(self, name, lx, ly):
        lay = self.get_layout()
        if name in lay: lay[name][0] = round(max(52.0, min(float(WIDTH - 52), float(lx))), 1); lay[name][1] = round(max(114.0, min(float(HEIGHT - 48), float(ly))), 1)
    def reset_custom_zones(self): self.reset_layout()
    def reset(self):
        self.fingers.clear(); self.joy_vec, self.joy_mag, self._joy_origin = (0.0, 0.0), 0.0, None
        self.fire_aim_vec, self.fire_aim_angle, self._fire_origin = (0.0, 0.0), None, None
        self._pause_trig = self._af_trig = False; self._buf_ab = self._buf_msl = self._buf_ult = self._buf_dash = 0; self._drag_role = None
    def consume_pause(self): v = self._pause_trig; self._pause_trig = False; return v
    def consume_autofire(self): v = self._af_trig; self._af_trig = False; return v

    def _ev_pos(self, ev):
        if ev.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP): return ("f", getattr(ev, "touch_id", 0), ev.finger_id), self.viewport.norm_to_logical(ev.x, ev.y)
        if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
            if getattr(ev, "touch", False) or (ev.type != pygame.MOUSEMOTION and getattr(ev, "button", 1) != 1) or (ev.type == pygame.MOUSEMOTION and not getattr(ev, "buttons", (0,))[0]): return None, None
            return "mouse", self.viewport.screen_to_logical(*ev.pos)
        return None, None

    def _hit_role(self, lx, ly, mult=1.22, exclude=()):
        lay, sc, best_r, best_score = self.get_layout(), float(self.settings.get("hud_scale", 1.0)), None, 99999.0
        for role in ("pause", "autofire", "dash", "ult", "ability", "missile", "brake", "fire", "joy"):
            if role in exclude: continue
            cx, cy, rad = lay[role]; hit_r = max(48.0, rad * sc * mult) if role in ("pause", "autofire") else rad * sc * mult; d = math.hypot(lx - cx, ly - cy)
            if d <= hit_r and (d / max(1.0, rad)) < best_score: best_score, best_r = d / max(1.0, rad), role
        return best_r

    def handle_event(self, ev, edit_mode=False):
        fid, pos = self._ev_pos(ev)
        if fid is None or pos is None: return
        lx, ly = pos; lay = self.get_layout()
        if edit_mode:
            if ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN):
                role = self._hit_role(lx, ly, 1.32)
                if role: self._drag_role, self._drag_off = role, (lay[role][0] - lx, lay[role][1] - ly)
            elif ev.type in (pygame.FINGERMOTION, pygame.MOUSEMOTION) and self._drag_role:
                lay[self._drag_role][0] = round(max(52.0, min(float(WIDTH - 52), lx + self._drag_off[0])), 1)
                lay[self._drag_role][1] = round(max(114.0, min(float(HEIGHT - 48), ly + self._drag_off[1])), 1)
            elif ev.type in (pygame.FINGERUP, pygame.MOUSEBUTTONUP) and self._drag_role: self._drag_role = None; save_settings(self.settings)
            return
        if ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN):
            active_roles = {info[2] for info in self.fingers.values()}
            role = self._hit_role(lx, ly, 1.24, exclude=tuple(r for r in ("joy", "fire") if r in active_roles))
            if role is None and "joy" not in active_roles and lx < WIDTH * 0.44 and ly > 95: role = "joy"
            if role:
                self.fingers[fid] = [lx, ly, role]
                if role == "joy":
                    self._joy_origin = (max(118.0, min(WIDTH * 0.40, lx)), max(185.0, min(HEIGHT - 105.0, ly))) if self.settings.get("dynamic_joy", True) else (lay["joy"][0], lay["joy"][1])
                    self._update_joy(lx, ly)
                elif role == "fire": self._fire_origin = (lx, ly); self._update_fire_aim(lx, ly)
                elif role == "ability": self._buf_ab = 8
                elif role == "missile": self._buf_msl = 8
                elif role == "ult": self._buf_ult = 8
                elif role == "dash": self._buf_dash = 8
                elif role == "pause": self._pause_trig = True
                elif role == "autofire": self.settings["auto_fire"] = not bool(self.settings.get("auto_fire", True)); save_settings(self.settings); self._af_trig = True
        elif ev.type in (pygame.FINGERMOTION, pygame.MOUSEMOTION) and fid in self.fingers:
            info = self.fingers[fid]; info[0], info[1] = lx, ly
            if info[2] == "joy": self._update_joy(lx, ly)
            elif info[2] == "fire": self._update_fire_aim(lx, ly)
        elif ev.type in (pygame.FINGERUP, pygame.MOUSEBUTTONUP):
            info = self.fingers.pop(fid, None)
            if info and info[2] == "joy": self.joy_vec, self.joy_mag, self._joy_origin = (0.0, 0.0), 0.0, None
            elif info and info[2] == "fire": self.fire_aim_vec, self.fire_aim_angle, self._fire_origin = (0.0, 0.0), None, None

    def handle_edit_event(self, ev): self.handle_event(ev, edit_mode=True)

    def _update_joy(self, lx, ly):
        lay = self.get_layout(); ox, oy = self._joy_origin or (lay["joy"][0], lay["joy"][1])
        max_r = max(24.0, lay["joy"][2] * float(self.settings.get("hud_scale", 1.0))); dx, dy = lx - ox, ly - oy; dist = math.hypot(dx, dy); self.joy_mag = min(1.0, dist / max_r)
        if dist > 2.0: self.joy_angle = math.degrees(math.atan2(-dy, dx)) % 360; sc = min(dist, max_r) / (dist * max_r); self.joy_vec = (dx * sc, dy * sc)
        else: self.joy_vec = (0.0, 0.0)

    def _update_fire_aim(self, lx, ly):
        ox, oy = self._fire_origin or (self.get_layout()["fire"][0], self.get_layout()["fire"][1])
        max_r = max(28.0, self.get_layout()["fire"][2] * float(self.settings.get("hud_scale", 1.0))); dx, dy = lx - ox, ly - oy; dist = math.hypot(dx, dy)
        if dist >= 16.0: self.fire_aim_angle = math.degrees(math.atan2(-dy, dx)) % 360; sc = min(dist, max_r) / (dist * max_r); self.fire_aim_vec = (dx * sc, dy * sc)
        else: self.fire_aim_angle, self.fire_aim_vec = None, (0.0, 0.0)

    def get_p1_actions(self, ship):
        roles = {info[2] for info in self.fingers.values()}
        ab, msl, ult, dsh = ("ability" in roles) or (self._buf_ab > 0), ("missile" in roles) or (self._buf_msl > 0), ("ult" in roles) or (self._buf_ult > 0), ("dash" in roles) or (self._buf_dash > 0)
        if self._buf_ab > 0: self._buf_ab -= 1
        if self._buf_msl > 0: self._buf_msl -= 1
        if self._buf_ult > 0: self._buf_ult -= 1
        if self._buf_dash > 0: self._buf_dash -= 1
        thrust = turn = 0.0
        if "joy" in roles and self.joy_mag > 0.10:
            thrust = 1.18 if self.joy_mag >= 0.84 else min(1.0, self.joy_mag * 1.15)
            turn = max(-1.0, min(1.0, ((self.joy_angle - ship.angle + 180) % 360 - 180) / 22.0))
        return {"thrust": thrust, "brake": ("brake" in roles), "turn": turn, "aim_angle": self.fire_aim_angle, "fire": ("fire" in roles) or bool(self.settings.get("auto_fire", True)), "ability": ab, "missile": msl, "ult": ult, "dash": dsh}

    def draw(self, canvas, fonts, ship=None, edit_mode=False):
        lay, sc = self.get_layout(), float(self.settings.get("hud_scale", 1.0))
        alpha = int(225 * max(0.30, min(1.0, float(self.settings.get("hud_opacity", 0.80)))))
        active_roles, auto_on = {info[2] for info in self.fingers.values()}, bool(self.settings.get("auto_fire", True))
        if len(self._btn_cache) > 72: self._btn_cache.clear()
        if len(self._lbl_cache) > 96: self._lbl_cache.clear()
        fnt = fonts.get("tiny") or fonts.get("small")
        ult_ready = bool(ship and (getattr(ship, "ult_ready", False) or getattr(ship, "overdrive_charge", 0.0) >= 100.0))
        sprint = ("joy" in active_roles and self.joy_mag >= 0.84)
        for role, col, lbl in (("joy", GOLD if sprint else CYAN, ""), ("brake", YELLOW, "BRAKE"), ("dash", CYAN if (not ship or getattr(ship, "dash_cd", 0) <= 0) else GRAY, "DASH"), ("fire", RED, "AIM" if self.fire_aim_angle is not None else "FIRE"),
                               ("ability", MAGENTA, "SKILL"), ("missile", ORANGE, "MSL"), ("ult", GOLD if ult_ready else GRAY, "ULT"),
                               ("autofire", GREEN if auto_on else GRAY, "AUTO:ON" if auto_on else "AUTO:OFF"), ("pause", CYAN, "")):
            cx, cy, rad = lay[role]
            if role == "joy" and self._joy_origin and not edit_mode: cx, cy = self._joy_origin
            pressed = (role in active_roles) or (edit_mode and self._drag_role == role)
            r = max(18, int(rad * sc * (0.93 if pressed and role not in ("joy", "fire") else 1.0)))
            bkey = (role, r, col, alpha, pressed, bool(lbl))
            surf = self._btn_cache.get(bkey)
            if surf is None: surf = self._btn_cache[bkey] = _bake_layered_ctrl(role, r, col, alpha, pressed, bool(lbl))
            ox, oy = int(cx - r - 12), int(cy - r - 12); canvas.blit(surf, (ox, oy)); mx, my = ox + r + 12, oy + r + 12
            if role == "joy":
                if "joy" in active_roles and self.joy_mag > 0.10:
                    ar = math.radians(self.joy_angle)
                    pygame.draw.arc(canvas, GOLD if sprint else CYAN, (mx - r - 4, my - r - 4, (r + 4) * 2, (r + 4) * 2), ar - 0.58, ar + 0.58, 5 if sprint else 3)
                kr = max(17, int(r * 0.37)); ks = self._knob_cache.get((kr, alpha, sprint))
                if ks is None:
                    ks = pygame.Surface((kr * 2 + 12, kr * 2 + 12), pygame.SRCALPHA); kc, kcol = (kr + 6, kr + 6), (GOLD if sprint else CYAN)
                    pygame.draw.circle(ks, (2, 4, 10, 175), (kc[0], kc[1] + 3), kr + 2)
                    pygame.draw.circle(ks, (*kcol[:3], 78), kc, kr + 4)
                    pygame.draw.circle(ks, (*kcol[:3], min(255, alpha + 45)), kc, kr)
                    pygame.draw.circle(ks, (16, 28, 52, 235), kc, max(5, kr - 5))
                    pygame.draw.circle(ks, (*kcol[:3], 180), kc, max(4, kr - 8), 2)
                    pygame.draw.circle(ks, (255, 255, 255, 240), (kc[0] - kr // 5, kc[1] - kr // 5), max(3, kr // 3))
                    self._knob_cache[(kr, alpha, sprint)] = ks
                canvas.blit(ks, (int(mx + self.joy_vec[0] * (r * 0.62) - kr - 6), int(my + self.joy_vec[1] * (r * 0.62) - kr - 6)))
                continue
            if role == "fire" and self.fire_aim_angle is not None:
                ax, ay = int(mx + self.fire_aim_vec[0] * (r * 0.60)), int(my + self.fire_aim_vec[1] * (r * 0.60))
                pygame.draw.line(canvas, GOLD, (mx, my), (ax, ay), 3); pygame.draw.circle(canvas, WHITE, (ax, ay), 9, 2)
            pct, sub = 1.0, lbl
            if ship is not None and not edit_mode:
                if role == "ability" and getattr(ship, "ability_cd", 0) > 0: pct, sub = 1.0 - ship.ability_cd / float(max(1, ship.ability_max_cd)), f"{int(math.ceil(ship.ability_cd / 60.0))}S"
                elif role == "dash" and getattr(ship, "dash_cd", 0) > 0: pct, sub = 1.0 - ship.dash_cd / 105.0, f"{ship.dash_cd / 60.0:.1f}S"
                elif role == "missile": sub = f"x{getattr(ship, 'missiles', 0)}"
                elif role == "ult": pct, sub = (1.0 if ult_ready else max(0.0, getattr(ship, "overdrive_charge", 0.0) / 100.0)), ("ULT!" if ult_ready else f"{int(pct * 100)}%")
            if 0.02 < pct < 0.99: pygame.draw.arc(canvas, GOLD if role == "ult" else WHITE, (mx - r, my - r, r * 2, r * 2), math.pi / 2, math.pi / 2 + pct * math.pi * 2, 3)
            if sub and fnt:
                ts = self._lbl_cache.get((sub, id(fnt))) or self._lbl_cache.setdefault((sub, id(fnt)), fnt.render(sub, True, WHITE))
                canvas.blit(ts, (mx - ts.get_width() // 2, my + r - ts.get_height() - 5 if role != "autofire" else my - ts.get_height() // 2))
