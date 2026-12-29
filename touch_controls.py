import math, pygame
try:
    from PIL import Image, ImageDraw, ImageFilter
    _HAS_PIL = True
except Exception:
    _HAS_PIL = False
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
        ir = max(12, int(r * 0.38))
        pygame.draw.circle(surf, col, (cx, cy), ir, 2); pygame.draw.circle(surf, WHITE, (cx, cy), max(3, ir // 4))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)): pygame.draw.line(surf, WHITE, (cx + dx * (ir - 4), cy + dy * (ir - 4)), (cx + dx * (ir + 6), cy + dy * (ir + 6)), 2)
    elif role == "missile":
        s = max(11, int(r * 0.42))
        pygame.draw.polygon(surf, WHITE, [(cx + s, cy - s), (cx - s // 3, cy - s // 4), (cx + s // 4, cy + s // 3)])
        pygame.draw.polygon(surf, col, [(cx - s // 3, cy - s // 4), (cx - s, cy + s), (cx + s // 4, cy + s // 3)])
    elif role == "ability":
        s = max(11, int(r * 0.44))
        pygame.draw.polygon(surf, WHITE, [(cx + 2, cy - s), (cx - s // 2 - 2, cy + 2), (cx + 1, cy + 2), (cx - 2, cy + s), (cx + s // 2 + 2, cy - 2), (cx - 1, cy - 2)])
    elif role == "ult":
        s = max(12, int(r * 0.45))
        pts = [(int(cx + math.cos(i * math.pi / 4) * (s if i % 2 == 0 else s * 0.44)), int(cy + math.sin(i * math.pi / 4) * (s if i % 2 == 0 else s * 0.44))) for i in range(8)]
        pygame.draw.polygon(surf, WHITE, pts); pygame.draw.circle(surf, col, (cx, cy), max(3, s // 4))
    elif role == "dash":
        s = max(9, int(r * 0.38))
        pygame.draw.lines(surf, WHITE, False, [(cx - s, cy - s // 2), (cx + s // 2, cy), (cx - s, cy + s // 2)], 3)
        pygame.draw.lines(surf, col, False, [(cx - 1, cy - s // 2), (cx + s, cy), (cx - 1, cy + s // 2)], 3)
    elif role == "brake":
        s = max(9, int(r * 0.34))
        for off in (-4, 5): pygame.draw.lines(surf, WHITE, False, [(cx + off + s // 2, cy - s), (cx + off - s // 2, cy), (cx + off + s // 2, cy + s)], 3)
    elif role == "pause":
        w, h = max(4, r // 6), max(10, int(r * 0.38))
        pygame.draw.rect(surf, WHITE, (cx - w - 3, cy - h, w, h * 2), border_radius=2); pygame.draw.rect(surf, WHITE, (cx + 3, cy - h, w, h * 2), border_radius=2)

def _bake_layered_ctrl(role, r, col, alpha, pressed, has_lbl):
    sz = r * 2 + 24; cx = cy = r + 12
    if _HAS_PIL:
        im = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        glow = Image.new("RGBA", (sz, sz), (0, 0, 0, 0)); gd = ImageDraw.Draw(glow)
        if not pressed: gd.ellipse((cx - r, cy - r + 4, cx + r, cy + r + 4), fill=(2, 4, 10, min(210, alpha)))
        gd.ellipse((cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2), outline=(*col[:3], 180 if pressed else 120), width=5)
        im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(4)))
        d = ImageDraw.Draw(im)
        if role in ("joy", "fire"):
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(22, 34, 58, min(242, alpha + 30)))
            d.ellipse((cx - r + 6, cy - r + 6, cx + r - 6, cy + r - 6), fill=(7, 13, 28, min(238, alpha + 22)))
            d.ellipse((cx - int(r * 0.65), cy - int(r * 0.65), cx + int(r * 0.65), cy + int(r * 0.65)), fill=(*col[:3], 55 if pressed else 26), outline=(*col[:3], 95), width=1)
            d.arc((cx - r + 5, cy - r + 5, cx + r - 5, cy + r - 5), 210, 330, fill=(255, 255, 255, 130), width=2)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 255, 255, 240) if pressed else (*col[:3], min(255, alpha + 45)), width=3 if pressed else 2)
            for a in range(0, 360, 45):
                ar = math.radians(a)
                d.line([(int(cx + math.cos(ar) * (r - 12)), int(cy + math.sin(ar) * (r - 12))), (int(cx + math.cos(ar) * (r - 2)), int(cy + math.sin(ar) * (r - 2)))], fill=(*col[:3], min(255, alpha)), width=2)
        else:
            if not pressed: d.ellipse((cx - r, cy - r + 4, cx + r, cy + r + 4), fill=(max(0, col[0] // 4), max(0, col[1] // 4), max(0, col[2] // 4), min(250, alpha + 20)))
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(22, 34, 60, min(246, alpha + 32)))
            ir = max(8, r - 5)
            d.ellipse((cx - ir, cy - ir, cx + ir, cy + ir), fill=(min(255, 14 + col[0] // 3), min(255, 22 + col[1] // 3), min(255, 42 + col[2] // 3), min(242, alpha + 25)))
            d.pieslice((cx - ir + 2, cy - ir + 2, cx + ir - 2, cy + ir - 2), 185, 355, fill=(255, 255, 255, 36 if not pressed else 62))
            d.arc((cx - ir + 2, cy - ir + 2, cx + ir - 2, cy + ir - 2), 210, 330, fill=(255, 255, 255, 175), width=2)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 255, 255, 245) if pressed else (*col[:3], min(255, alpha + 45)), width=2)
        surf = pygame.image.fromstring(im.tobytes(), im.size, "RGBA").convert_alpha()
    else:
        surf = pygame.Surface((sz, sz), pygame.SRCALPHA)
        pygame.draw.circle(surf, (12, 20, 38, alpha), (cx, cy), r); pygame.draw.circle(surf, col, (cx, cy), r, 2)
    _draw_hud_icon(surf, role, cx, cy - (6 if has_lbl and role != "fire" else (6 if role == "fire" else 0)), r, col)
    return surf

def _bake_knob(kr, kcol, alpha):
    sz = kr * 2 + 16; cx = cy = kr + 8
    if _HAS_PIL:
        im = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        gl = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        ImageDraw.Draw(gl).ellipse((cx - kr - 1, cy - kr - 1, cx + kr + 1, cy + kr + 1), fill=(*kcol[:3], 150))
        im = Image.alpha_composite(im, gl.filter(ImageFilter.GaussianBlur(4)))
        d = ImageDraw.Draw(im)
        d.ellipse((cx - kr, cy - kr, cx + kr, cy + kr), fill=(*kcol[:3], min(255, alpha + 40)))
        d.ellipse((cx - kr + 4, cy - kr + 4, cx + kr - 4, cy + kr - 4), fill=(18, 30, 56, 242), outline=(*kcol[:3], 220), width=2)
        d.ellipse((cx - kr // 2, cy - kr // 2, cx + kr // 3, cy + kr // 3), fill=(255, 255, 255, 195))
        return pygame.image.fromstring(im.tobytes(), im.size, "RGBA").convert_alpha()
    ks = pygame.Surface((sz, sz), pygame.SRCALPHA); pygame.draw.circle(ks, kcol, (cx, cy), kr); return ks

class TouchControls:
    def __init__(self, viewport, settings):
        self.viewport, self.settings, self.fingers = viewport, settings, {}
        self.joy_vec, self.joy_mag, self.joy_angle, self._joy_origin = (0.0, 0.0), 0.0, 0.0, None
        self.fire_aim_vec, self.fire_aim_angle, self._fire_origin = (0.0, 0.0), None, None
        self._pause_trig = self._af_trig = False
        self._buf_ab = self._buf_msl = self._buf_ult = self._buf_dash = 0
        self._drag_role, self._drag_fid, self._drag_off = None, None, (0.0, 0.0)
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
        self._pause_trig = self._af_trig = False; self._buf_ab = self._buf_msl = self._buf_ult = self._buf_dash = 0; self._drag_role = self._drag_fid = None
    def consume_pause(self): v = self._pause_trig; self._pause_trig = False; return v
    def consume_autofire(self): v = self._af_trig; self._af_trig = False; return v

    def _ev_pos(self, ev):
        sdl_sc = getattr(self.viewport, "sdl_scaled", False)
        if ev.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
            if sdl_sc: return None, None
            return ("f", getattr(ev, "touch_id", 0), ev.finger_id), self.viewport.norm_to_logical(ev.x, ev.y)
        if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
            if (not sdl_sc and getattr(ev, "touch", False)) or (ev.type != pygame.MOUSEMOTION and getattr(ev, "button", 1) != 1) or (ev.type == pygame.MOUSEMOTION and not getattr(ev, "buttons", (0,))[0]): return None, None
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
                if self._drag_fid is None:
                    role = self._hit_role(lx, ly, 1.32)
                    if role:
                        self._drag_role, self._drag_fid = role, fid
                        self._drag_off = (lay[role][0] - lx, lay[role][1] - ly)
            elif ev.type in (pygame.FINGERMOTION, pygame.MOUSEMOTION):
                if self._drag_role and fid == self._drag_fid:
                    lay[self._drag_role][0] = round(max(52.0, min(float(WIDTH - 52), lx + self._drag_off[0])), 1)
                    lay[self._drag_role][1] = round(max(114.0, min(float(HEIGHT - 48), ly + self._drag_off[1])), 1)
            elif ev.type in (pygame.FINGERUP, pygame.MOUSEBUTTONUP):
                if self._drag_role and fid == self._drag_fid:
                    self._drag_role = None
                    self._drag_fid = None
                    save_settings(self.settings)
            return
        if ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN):
            active_roles = {info[2] for info in self.fingers.values()}
            role = self._hit_role(lx, ly, 1.24, exclude=tuple(r for r in ("joy", "fire") if r in active_roles))
            if role is None and "joy" not in active_roles and lx < WIDTH * 0.44 and ly > 95: role = "joy"
            if role in ("pause", "autofire"):
                if role == "pause":
                    self._pause_trig = True
                else:
                    self.settings["auto_fire"] = not bool(
                        self.settings.get("auto_fire", True))
                    save_settings(self.settings)
                    self._af_trig = True
            elif role:
                self.fingers[fid] = [lx, ly, role]
                if role == "joy":
                    self._joy_origin = (max(118.0, min(WIDTH * 0.40, lx)), max(185.0, min(HEIGHT - 105.0, ly))) if self.settings.get("dynamic_joy", True) else (lay["joy"][0], lay["joy"][1])
                    self._update_joy(lx, ly)
                elif role == "fire": self._fire_origin = (lx, ly); self._update_fire_aim(lx, ly)
                elif role == "ability": self._buf_ab = 8
                elif role == "missile": self._buf_msl = 8
                elif role == "ult": self._buf_ult = 8
                elif role == "dash": self._buf_dash = 8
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
                    ar = math.radians(self.joy_angle); pygame.draw.arc(canvas, GOLD if sprint else CYAN, (mx - r - 4, my - r - 4, (r + 4) * 2, (r + 4) * 2), ar - 0.58, ar + 0.58, 5 if sprint else 3)
                kr = max(17, int(r * 0.37)); kcol = GOLD if sprint else CYAN
                ks = self._knob_cache.get((kr, alpha, kcol)) or self._knob_cache.setdefault((kr, alpha, kcol), _bake_knob(kr, kcol, alpha))
                canvas.blit(ks, (int(mx + self.joy_vec[0] * (r * 0.62) - kr - 8), int(my + self.joy_vec[1] * (r * 0.62) - kr - 8))); continue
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
