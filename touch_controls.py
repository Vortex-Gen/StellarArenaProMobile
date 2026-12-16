import math
import pygame
from config import WIDTH, HEIGHT, SAFE_MARGIN_X, CYAN, MAGENTA, YELLOW, ORANGE, GREEN, WHITE, GRAY
from fx import wrapped_delta
from platform_android import get_gyro_turn

DEFAULT_HUD_LAYOUT = {
    "joystick": (SAFE_MARGIN_X + 122, HEIGHT - 135),
    "fire": (WIDTH - SAFE_MARGIN_X - 92, HEIGHT - 118),
    "ability": (WIDTH - SAFE_MARGIN_X - 208, HEIGHT - 158),
    "missile": (WIDTH - SAFE_MARGIN_X - 102, HEIGHT - 238),
    "brake": (WIDTH - SAFE_MARGIN_X - 220, HEIGHT - 68),
}

BTN_RADII = {"joystick": 64, "fire": 52, "ability": 36, "missile": 34, "brake": 28}


class TouchController:
    def __init__(self, settings):
        self.fingers = {}
        self.joy_fid = None
        self.joy_origin = DEFAULT_HUD_LAYOUT["joystick"]
        self.joy_knob = DEFAULT_HUD_LAYOUT["joystick"]
        self.joy_vec = (0.0, 0.0)
        self.p2_joy_fid = None
        self.p2_origin = (WIDTH - SAFE_MARGIN_X - 122, 165)
        self.p2_vec = (0.0, 0.0)
        self.p2_btns = set()
        self.held_btns = set()
        self.tap_ability = False
        self.tap_missile = False
        self.p2_tap_ability = False
        self.p2_tap_missile = False
        self.pos = {}
        self.scale = 1.0
        self.opacity = 0.78
        self.joystick_type = "FLOATING"
        self.control_mode = "JOYSTICK"
        self.gamepads = []
        self.touch_used = True
        self._btn_font_cache = {}
        self._init_gamepads()
        self.apply_settings(settings)

    def _init_gamepads(self):
        self.gamepads = []
        try:
            pygame.joystick.init()
            for i in range(pygame.joystick.get_count()):
                gp = pygame.joystick.Joystick(i)
                gp.init()
                name = (gp.get_name() or "").lower()
                if gp.get_numaxes() >= 2 and gp.get_numbuttons() >= 4 and "fingerprint" not in name and "sensor" not in name:
                    self.gamepads.append(gp)
            if self.gamepads:
                self.touch_used = False
        except Exception:
            self.gamepads = []

    def apply_settings(self, settings):
        self.scale = float(settings.get("hud_scale", 1.0))
        self.opacity = float(settings.get("hud_opacity", 0.78))
        self.joystick_type = settings.get("joystick_type", "FLOATING")
        self.control_mode = settings.get("control_mode", "JOYSTICK")
        self.apply_custom_layout(settings)

    def apply_custom_layout(self, settings):
        custom = settings.get("custom_hud", {})
        self.pos = {k: tuple(custom.get(k, v)) for k, v in DEFAULT_HUD_LAYOUT.items()}
        self.joy_origin = self.pos["joystick"]
        self.joy_knob = self.joy_origin

    def reset_active(self):
        self.fingers.clear()
        self.joy_fid = None
        self.joy_vec = (0.0, 0.0)
        self.joy_origin = self.pos["joystick"]
        self.joy_knob = self.joy_origin
        self.p2_joy_fid = None
        self.p2_vec = (0.0, 0.0)
        self.p2_btns.clear()
        self.held_btns.clear()
        self.tap_ability = False
        self.tap_missile = False
        self.p2_tap_ability = False
        self.p2_tap_missile = False

    def _btn_hit(self, btn_id, tx, ty):
        bx, by = self.pos[btn_id]
        r = BTN_RADII[btn_id] * self.scale + 10
        return math.hypot(tx - bx, ty - by) <= r

    def hit_button(self, tx, ty):
        for k in ("fire", "ability", "missile", "brake", "joystick"):
            if self._btn_hit(k, tx, ty):
                return k
        return None

    def move_button(self, btn_id, tx, ty, settings):
        nx = int(max(SAFE_MARGIN_X + 36, min(WIDTH - SAFE_MARGIN_X - 36, tx)))
        ny = int(max(120, min(HEIGHT - 40, ty)))
        self.pos[btn_id] = (nx, ny)
        settings.setdefault("custom_hud", {})[btn_id] = [nx, ny]
        if btn_id == "joystick":
            self.joy_origin = (nx, ny)
            self.joy_knob = (nx, ny)

    def _dpad_rects(self):
        jx, jy = self.pos["joystick"]
        return {
            "left": pygame.Rect(jx - 92, jy - 26, 62, 54),
            "right": pygame.Rect(jx + 30, jy - 26, 62, 54),
            "thrust": pygame.Rect(jx - 31, jy - 82, 62, 52),
        }

    def handle_event(self, event, viewport, active, tabletop=False):
        if event.type == pygame.KEYDOWN and active:
            if event.key == pygame.K_e:
                self.tap_ability = True
            elif event.key == pygame.K_q:
                self.tap_missile = True
            return

        if not active:
            return

        fid, kind, tx, ty = None, None, 0.0, 0.0
        if event.type == pygame.FINGERDOWN:
            self.touch_used = True
            fid, kind = event.finger_id, "down"
            tx, ty = viewport.norm_to_logical(event.x, event.y)
        elif event.type == pygame.FINGERMOTION:
            fid, kind = event.finger_id, "move"
            tx, ty = viewport.norm_to_logical(event.x, event.y)
        elif event.type == pygame.FINGERUP:
            fid, kind = event.finger_id, "up"
            tx, ty = viewport.norm_to_logical(event.x, event.y)
        elif event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP) and not getattr(event, "touch", False):
            fid = "mouse"
            tx, ty = viewport.screen_to_logical(*event.pos)
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.touch_used = True
                kind = "down"
            elif event.type == pygame.MOUSEMOTION and pygame.mouse.get_pressed()[0]:
                kind = "move"
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                kind = "up"

        if kind is None:
            return
        if kind == "down" and ty < 104 and not tabletop:
            return

        if kind == "down":
            if tabletop and tx > WIDTH * 0.48 and ty < HEIGHT * 0.54:
                p2_fire = (WIDTH - SAFE_MARGIN_X - 68, 172)
                p2_skl = (WIDTH - SAFE_MARGIN_X - 155, 152)
                p2_msl = (WIDTH - SAFE_MARGIN_X - 75, 250)
                if math.hypot(tx - p2_fire[0], ty - p2_fire[1]) < 44:
                    self.fingers[fid] = "p2_fire"
                    self.p2_btns.add("fire")
                elif math.hypot(tx - p2_skl[0], ty - p2_skl[1]) < 34:
                    self.fingers[fid] = "p2_skl"
                    self.p2_tap_ability = True
                elif math.hypot(tx - p2_msl[0], ty - p2_msl[1]) < 34:
                    self.fingers[fid] = "p2_msl"
                    self.p2_tap_missile = True
                else:
                    self.p2_joy_fid = fid
                    self.p2_origin = (tx, ty)
                    self.fingers[fid] = "p2_joy"
                return

            matched = None
            for b in ("fire", "ability", "missile", "brake"):
                if self._btn_hit(b, tx, ty):
                    matched = b
                    break
            if matched:
                self.fingers[fid] = matched
                self.held_btns.add(matched)
                if matched == "ability":
                    self.tap_ability = True
                elif matched == "missile":
                    self.tap_missile = True
            elif self.control_mode == "DPAD":
                for dk, dr in self._dpad_rects().items():
                    if dr.collidepoint(tx, ty):
                        self.fingers[fid] = f"dpad_{dk}"
                        self.held_btns.add(f"dpad_{dk}")
                        break
            else:
                joy_on_right = self.pos["joystick"][0] > WIDTH * 0.5
                in_joy_zone = (tx > WIDTH * 0.48) if joy_on_right else (tx < WIDTH * 0.52)
                if (in_joy_zone or self._btn_hit("joystick", tx, ty)) and self.joy_fid is None:
                    self.joy_fid = fid
                    self.fingers[fid] = "joy"
                    self.joy_origin = (tx, ty) if self.joystick_type == "FLOATING" else self.pos["joystick"]
                    self._update_joy(tx, ty)

        elif kind == "move":
            role = self.fingers.get(fid)
            if role == "joy":
                self._update_joy(tx, ty)
            elif role == "p2_joy":
                dx, dy = tx - self.p2_origin[0], ty - self.p2_origin[1]
                max_r = 56.0
                d = math.hypot(dx, dy)
                if d > max_r:
                    dx, dy = dx / d * max_r, dy / d * max_r
                self.p2_vec = (dx / max_r, dy / max_r)

        elif kind == "up":
            role = self.fingers.pop(fid, None)
            if role == "joy":
                self.joy_fid = None
                self.joy_vec = (0.0, 0.0)
                self.joy_origin = self.pos["joystick"]
                self.joy_knob = self.joy_origin
            elif role == "p2_joy":
                self.p2_joy_fid = None
                self.p2_vec = (0.0, 0.0)
            elif role == "p2_fire":
                self.p2_btns.discard("fire")
            elif role:
                self.held_btns.discard(role)

    def _update_joy(self, tx, ty):
        max_r = BTN_RADII["joystick"] * self.scale
        dx, dy = tx - self.joy_origin[0], ty - self.joy_origin[1]
        d = math.hypot(dx, dy)
        if d > max_r:
            dx, dy = dx / d * max_r, dy / d * max_r
        self.joy_knob = (self.joy_origin[0] + dx, self.joy_origin[1] + dy)
        self.joy_vec = (dx / max(1.0, max_r), dy / max(1.0, max_r))

    def sample_controls(self, ship, enemies, asteroids, arena_mode, settings):
        keys = pygame.key.get_pressed()
        c1 = settings["controls"]["p1"]
        target_angle = None
        thrust = 1.0 if keys[c1["thrust"]] else 0.0
        brake = bool(keys[c1["brake"]]) or ("brake" in self.held_btns)
        turn = float(keys[c1["left"]] - keys[c1["right"]])
        fire = bool(keys[c1["fire"]]) or ("fire" in self.held_btns)
        ability = self.tap_ability
        missile = self.tap_missile
        self.tap_ability = False
        self.tap_missile = False

        if self.control_mode == "DPAD":
            if "dpad_left" in self.held_btns:
                turn = 1.0
            elif "dpad_right" in self.held_btns:
                turn = -1.0
            if "dpad_thrust" in self.held_btns:
                thrust = 1.0
        elif self.control_mode == "GYRO":
            gt = get_gyro_turn()
            if gt != 0.0:
                turn = -gt
            if self.joy_fid is not None:
                mag = math.hypot(*self.joy_vec)
                thrust = max(thrust, min(1.0, mag * 1.25))
        else:
            jx, jy = self.joy_vec
            mag = math.hypot(jx, jy)
            if mag > 0.16:
                target_angle = math.degrees(math.atan2(-jy, jx)) % 360
                thrust = max(thrust, 0.38 if mag < 0.5 else min(1.0, mag * 1.15))

        for gp in self.gamepads:
            try:
                ax, ay = gp.get_axis(0), gp.get_axis(1)
                if math.hypot(ax, ay) > 0.22:
                    target_angle = math.degrees(math.atan2(-ay, ax)) % 360
                    thrust = max(thrust, min(1.0, math.hypot(ax, ay)))
                if gp.get_button(0):
                    fire = True
                if gp.get_button(1):
                    ability = True
                if gp.get_button(2):
                    missile = True
            except Exception:
                pass

        alive_e = [e for e in enemies if getattr(e, "health", 0) > 0]
        if settings.get("auto_fire", False) and not fire and (alive_e or asteroids):
            for tgt in alive_e + list(asteroids):
                dx, dy = wrapped_delta(ship.x, ship.y, tgt.x, tgt.y, arena_mode)
                dist = math.hypot(dx, dy)
                if dist < 660:
                    ang = math.degrees(math.atan2(-dy, dx)) % 360
                    diff = abs((ang - ship.angle + 180) % 360 - 180)
                    if diff < 18:
                        fire = True
                        break

        if settings.get("aim_assist", False) and target_angle is not None and alive_e:
            nearest = min(alive_e, key=lambda e: math.hypot(e.x - ship.x, e.y - ship.y))
            dx, dy = wrapped_delta(ship.x, ship.y, nearest.x, nearest.y, arena_mode)
            e_ang = math.degrees(math.atan2(-dy, dx)) % 360
            diff = (e_ang - target_angle + 180) % 360 - 180
            if abs(diff) < 10:
                target_angle = (target_angle + diff * 0.45) % 360

        return {
            "target_angle": target_angle, "thrust": thrust, "brake": brake,
            "turn": turn, "fire": fire, "ability": ability, "missile": missile,
        }

    def sample_p2_tabletop(self, ship2, arena_mode):
        jx, jy = self.p2_vec
        mag = math.hypot(jx, jy)
        t_ang = math.degrees(math.atan2(-jy, jx)) % 360 if mag > 0.18 else None
        ab, ms = self.p2_tap_ability, self.p2_tap_missile
        self.p2_tap_ability, self.p2_tap_missile = False, False
        return {
            "target_angle": t_ang, "thrust": min(1.0, mag * 1.15) if mag > 0.18 else 0.0,
            "brake": False, "turn": 0.0, "fire": ("fire" in self.p2_btns),
            "ability": ab, "missile": ms,
        }

    def _draw_circle_btn(self, surface, center, rad, color, label, active=False, progress=1.0):
        cx, cy = int(center[0]), int(center[1])
        r = int(rad * self.scale)
        pygame.draw.circle(surface, (18, 28, 48), (cx, cy), r)
        pygame.draw.circle(surface, WHITE if active else color, (cx, cy), r, 3 if active else 2)
        if progress < 1.0:
            rect = pygame.Rect(cx - r + 3, cy - r + 3, (r - 3) * 2, (r - 3) * 2)
            pygame.draw.arc(surface, color, rect, math.pi * 0.5, math.pi * 0.5 + math.pi * 2 * progress, 3)
        f_sz = max(16, int(20 * self.scale))
        if f_sz not in self._btn_font_cache:
            self._btn_font_cache[f_sz] = pygame.font.Font(None, f_sz)
        f = self._btn_font_cache[f_sz]
        t = f.render(label, True, WHITE if active else color)
        surface.blit(t, (cx - t.get_width() // 2, cy - t.get_height() // 2))

    def draw(self, surface, ship, settings, p2_ship=None):
        if self.gamepads and not self.touch_used:
            return
        if self.control_mode == "DPAD":
            for dk, dr in self._dpad_rects().items():
                on = f"dpad_{dk}" in self.held_btns
                pygame.draw.rect(surface, (28, 46, 78) if on else (16, 22, 40), dr, border_radius=8)
                pygame.draw.rect(surface, CYAN, dr, 2, border_radius=8)
        else:
            ox, oy = int(self.joy_origin[0]), int(self.joy_origin[1])
            jr = int(BTN_RADII["joystick"] * self.scale)
            pygame.draw.circle(surface, (40, 120, 160), (ox, oy), jr, 2)
            kx, ky = int(self.joy_knob[0]), int(self.joy_knob[1])
            pygame.draw.circle(surface, CYAN, (kx, ky), int(24 * self.scale), 2)

        self._draw_circle_btn(surface, self.pos["fire"], BTN_RADII["fire"], ORANGE, "FIRE", "fire" in self.held_btns)
        cd_prog = 1.0 - (ship.ability_cd / max(1, ship.ability_max_cd))
        self._draw_circle_btn(surface, self.pos["ability"], BTN_RADII["ability"], YELLOW if cd_prog >= 1.0 else GRAY, "SKILL", "ability" in self.held_btns, cd_prog)
        m_col = GREEN if ship.missiles > 0 else GRAY
        self._draw_circle_btn(surface, self.pos["missile"], BTN_RADII["missile"], m_col, f"M:{ship.missiles}", "missile" in self.held_btns)
        self._draw_circle_btn(surface, self.pos["brake"], BTN_RADII["brake"], CYAN, "BRK", "brake" in self.held_btns)

        if p2_ship is not None:
            self._draw_circle_btn(surface, (WIDTH - SAFE_MARGIN_X - 68, 172), 36, MAGENTA, "P2 FIRE", "fire" in self.p2_btns)
            p2_cd = 1.0 - (p2_ship.ability_cd / max(1, p2_ship.ability_max_cd))
            self._draw_circle_btn(surface, (WIDTH - SAFE_MARGIN_X - 155, 152), 26, YELLOW if p2_cd >= 1.0 else GRAY, "P2 SKL", False, p2_cd)
            self._draw_circle_btn(surface, (WIDTH - SAFE_MARGIN_X - 75, 250), 26, GREEN if p2_ship.missiles > 0 else GRAY, f"M:{p2_ship.missiles}")

    def draw_editor(self, surface, fonts):
        for bid, pos in self.pos.items():
            self._draw_circle_btn(surface, pos, BTN_RADII[bid], YELLOW, bid.upper(), active=True)
