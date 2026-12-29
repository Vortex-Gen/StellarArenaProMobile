import math, random, pygame
from config import ARENA_W, ARENA_H, WIDTH, HEIGHT, WHITE, YELLOW, GOLD, CYAN, RED, GREEN, PURPLE, ORANGE, PANEL_BG, ACHIEVEMENTS
from assets_loader import LRUDict
from paths import is_android

_TXT_CACHE, _GLOW_CACHE = LRUDict(160), LRUDict(96)
_ADD_FLAG = 0 if is_android() else pygame.BLEND_RGB_ADD


def _compact(lst, keep):
    w = 0
    for item in lst:
        if keep(item):
            lst[w] = item
            w += 1
    if w < len(lst):
        del lst[w:]

def wrapped_delta(x1, y1, x2, y2, arena_mode, w=ARENA_W, h=ARENA_H):
    dx, dy = x2 - x1, y2 - y1
    if arena_mode == "warp":
        if abs(dx) > w * 0.5: dx -= math.copysign(w, dx)
        if abs(dy) > h * 0.5: dy -= math.copysign(h, dy)
    return dx, dy

def wrapped_dist(x1, y1, x2, y2, arena_mode, w=ARENA_W, h=ARENA_H):
    return math.hypot(*wrapped_delta(x1, y1, x2, y2, arena_mode, w, h))

def get_wrapped_positions(x, y, margin, arena_mode, w=ARENA_W, h=ARENA_H):
    if arena_mode != "warp": return [(x, y)]
    xs = [x] + ([x + w] if x < margin else ([x - w] if x > w - margin else []))
    ys = [y] + ([y + h] if y < margin else ([y - h] if y > h - margin else []))
    return [(px, py) for px in xs for py in ys]

def _get_glow(color, rad, max_alpha=210):
    rq = max(4, int(round(rad / 2.0) * 2))
    ma = max(16, min(255, int(round(max_alpha / 16.0) * 16)))
    key = (tuple(color[:3]), rq, ma)
    s = _GLOW_CACHE.get_hit(key)
    if s is None:
        sz = rq * 2 + 4
        s = pygame.Surface((sz, sz), pygame.SRCALPHA)
        c = (sz // 2, sz // 2)
        steps = 10
        r0, g0, b0 = color[0], color[1], color[2]
        for i in range(steps, 0, -1):
            t = i / float(steps)
            fall = (1.0 - (t * 0.92)) ** 2.1
            a = max(4, min(255, int(ma * fall)))
            core = max(0.0, 1.0 - t * 2.4)
            col = (min(255, int(r0 + (255 - r0) * core)), min(255, int(g0 + (255 - g0) * core)), min(255, int(b0 + (255 - b0) * core)), a)
            pygame.draw.circle(s, col, c, max(1, int(round(rq * t))))
        _GLOW_CACHE[key] = s
    return s

class ParallaxStarfield:
    def __init__(self, w=WIDTH, h=HEIGHT):
        self.w, self.h = float(w), float(h)
        self.dot_sm = pygame.Surface((2, 2)); self.dot_sm.fill((175, 195, 235))
        self.dot_md = pygame.Surface((4, 4), pygame.SRCALPHA)
        pygame.draw.circle(self.dot_md, (215, 235, 255, 220), (2, 2), 2)
        pygame.draw.circle(self.dot_md, (255, 255, 255, 255), (2, 2), 1)
        self.mist = _get_glow((45, 145, 255), 36, max_alpha=64)
        self.layers = [
            (0.08, self.mist, [[random.uniform(0, w), random.uniform(0, h)] for _ in range(5)]),
            (0.14, self.dot_sm, [[random.uniform(0, w), random.uniform(0, h)] for _ in range(30)]),
            (0.32, self.dot_md, [[random.uniform(0, w), random.uniform(0, h)] for _ in range(16)]),
        ]

    def update_and_draw(self, surface, vx_ref, vy_ref):
        w, h = self.w, self.h
        spd_ref = math.hypot(vx_ref, vy_ref)
        for idx, (spd, spr, stars) in enumerate(self.layers):
            dx, dy = -vx_ref * spd - spd * 0.55, -vy_ref * spd
            for s in stars:
                s[0] = (s[0] + dx) % w; s[1] = (s[1] + dy) % h
                if idx == 2 and spd_ref > 0.72:
                    pygame.draw.line(surface, (165, 230, 255), (int(s[0]), int(s[1])), (int(s[0] - dx * 2.4), int(s[1] - dy * 2.4)), 1)
                else:
                    surface.blit(spr, (int(s[0]), int(s[1])), special_flags=_ADD_FLAG if idx == 0 else 0)

class FXManager:
    def __init__(self, fonts, vfx_assets=None, ui_icons=None):
        self.fonts, self.vfx, self.ui_icons = fonts, vfx_assets or {}, ui_icons or {}
        self._vfx_cache, self._orb_cache, self.sprite_fx = LRUDict(96), {}, []
        self.particles, self.shockwaves, self.texts, self.afterimages = [], [], [], []
        self.muzzle_flashes, self.toasts, self.lightnings, self.beams, self.hitmarkers, self.orbs, self.portals = [], [], [], [], [], [], []
        self.shake, self.hitstop, self.slowmo_timer, self.quality, self._pulse_t, self._lan_hook = 0.0, 0, 0, "HIGH", 0.0, None
        self.edge_col, self.edge_t = RED, 0

    def set_vfx_assets(self, vfx_assets): self.vfx = vfx_assets or {}; self._vfx_cache.clear()
    def clear(self):
        for lst in (self.particles, self.shockwaves, self.texts, self.afterimages, self.muzzle_flashes,
                    self.lightnings, self.beams, self.hitmarkers, self.orbs, self.sprite_fx, self.portals): lst.clear()
        self.shake = 0.0; self.hitstop = self.slowmo_timer = 0
    def trigger_edge_flash(self, color=RED, frames=7): self.edge_col, self.edge_t = color, max(self.edge_t, int(frames))
    def trigger_shake(self, amount, hitstop_frames=0):
        self.shake = min(18.0, max(self.shake, amount))
        if hitstop_frames > self.hitstop: self.hitstop = hitstop_frames

    def _get_txt_surf(self, text, color):
        k = (str(text), tuple(color[:3])); s = _TXT_CACHE.get_hit(k)
        if s is None:
            s = self.fonts["dmg"].render(str(text), True, color); _TXT_CACHE[k] = s
        return s

    def add_particles(self, x, y, color, count=10, speed_range=(1.5, 5.5), life=22, radius=2.5):
        cap = 14 if self.quality == "BATTERY" else (24 if self.quality == "HIGH" else 48)
        if len(self.particles) >= cap: return
        n = max(1, count // 3) if self.quality == "BATTERY" else (count if self.quality == "ULTRA" else max(2, int(count * 0.55)))
        for _ in range(n):
            a, sp = random.uniform(0, math.pi * 2), random.uniform(*speed_range)
            self.particles.append([x, y, math.cos(a) * sp, math.sin(a) * sp, life + random.randint(-3, 3), life, color, radius])

    def add_sprite_fx(self, kind, x, y, max_px=130, life=18, spin=0.0):
        if len(self.sprite_fx) < 12 and self.vfx.get(kind):
            self.sprite_fx.append([kind, float(x), float(y), int(max_px), int(life), int(life), float(spin), 0.0])

    def add_explosion_sprite(self, x, y, max_px=130): self.add_sprite_fx("explosion", x, y, max_px, 16, 4.0)
    def add_emp_ring(self, x, y, max_px=200):
        self.add_sprite_fx("emp", x, y, max_px, 18, 6.0)
        if self._lan_hook: self._lan_hook({"t": "emp", "x": round(x, 1), "y": round(y, 1), "r": int(max_px)})
    def add_vortex_fx(self, x, y, max_px=200, life=42):
        self.add_sprite_fx("vortex", x, y, max_px, life, 10.0)
        if self._lan_hook: self._lan_hook({"t": "vtx", "x": round(x, 1), "y": round(y, 1), "r": int(max_px), "l": int(life)})
    def add_spawn_portal(self, x, y, color=CYAN, radius=44, life=42):
        if len(self.portals) < 12:
            self.portals.append([float(x), float(y), tuple(color[:3]), float(radius), int(life), int(life)])
        if self._lan_hook: self._lan_hook({"t": "prt", "x": round(x, 1), "y": round(y, 1), "c": list(color[:3]), "r": int(radius), "l": int(life)})
    def add_shockwave(self, x, y, color, max_radius=120):
        if len(self.shockwaves) < 12: self.shockwaves.append([x, y, 10.0, float(max_radius), color])
    def add_text(self, x, y, text, color=WHITE):
        if len(self.texts) > 14: self.texts.pop(0)
        self.texts.append([x + random.uniform(-8, 8), y - 14, -1.25, self._get_txt_surf(text, color), 34])
    def add_crit_text(self, x, y, dmg): self.add_text(x, y - 8, f"CRIT -{int(round(dmg))}!", GOLD)
    def add_muzzle(self, x, y, color, radius=9):
        if len(self.muzzle_flashes) < 12: self.muzzle_flashes.append([x, y, color, radius, 4])
    def add_hitmarker(self, x, y, crit=False):
        if len(self.hitmarkers) < 10: self.hitmarkers.append([x, y, GOLD if crit else WHITE, 8 if crit else 5, 7])
    def add_lightning(self, x1, y1, x2, y2, color=CYAN, life=8):
        if len(self.lightnings) > 10: return
        pts = [(x1, y1)] + [(x1 + (x2 - x1) * (i / 5.0) + random.uniform(-14, 14), y1 + (y2 - y1) * (i / 5.0) + random.uniform(-14, 14)) for i in range(1, 5)] + [(x2, y2)]
        self.lightnings.append([pts, color, life])
        if self._lan_hook: self._lan_hook({"t": "lt", "x1": round(x1, 1), "y1": round(y1, 1), "x2": round(x2, 1), "y2": round(y2, 1), "c": list(color[:3])})
    def add_beam(self, x1, y1, x2, y2, color=YELLOW, width=8, life=5):
        if len(self.beams) < 8: self.beams.append([x1, y1, x2, y2, color, width, life])
        if self._lan_hook: self._lan_hook({"t": "bm", "x1": round(x1, 1), "y1": round(y1, 1), "x2": round(x2, 1), "y2": round(y2, 1), "c": list(color[:3]), "w": int(width), "l": int(life)})
    def add_kill_fx(self, x, y, fx_id="default"):
        self.add_explosion_sprite(x, y, 165 if fx_id == "gold" else 135)
        if fx_id == "lightning":
            self.add_emp_ring(x, y, 160)
            for _ in range(4):
                ang = random.uniform(0, math.pi * 2); self.add_lightning(x, y, x + math.cos(ang) * 90, y + math.sin(ang) * 90, CYAN, 12)
        elif fx_id == "void": self.add_vortex_fx(x, y, 175, 24); self.add_particles(x, y, PURPLE, 18, (1.5, 6.5), 24, 3.0)
        elif fx_id == "gold": self.add_shockwave(x, y, GOLD, 150); self.add_particles(x, y, GOLD, 22, (2.5, 8.0), 26, 3.2)
        else: self.add_shockwave(x, y, ORANGE, 110); self.add_particles(x, y, ORANGE, 16, (2.0, 6.5), 22, 2.8)
    def spawn_orbs(self, x, y, shard_count=3, energy_count=1):
        if len(self.orbs) > 32: return
        for kind, cnt in (("shard", shard_count), ("energy", energy_count)):
            for _ in range(cnt):
                a, sp = random.uniform(0, math.pi * 2), random.uniform(1.6, 4.0)
                self.orbs.append([x, y, math.cos(a) * sp, math.sin(a) * sp, kind, 420])
    def update_orbs(self, ships, arena_mode, sfx, allow_meta=True):
        collected, w = [], 0
        for o in self.orbs:
            o[0] = (o[0] + o[2]) % ARENA_W if arena_mode == "warp" else max(18.0, min(ARENA_W - 18.0, o[0] + o[2]))
            o[1] = (o[1] + o[3]) % ARENA_H if arena_mode == "warp" else max(80.0, min(ARENA_H - 18.0, o[1] + o[3]))
            o[2] *= 0.94; o[3] *= 0.94; o[5] -= 1
            if o[5] <= 0: continue
            picked = False
            for shp in ships:
                if shp.health <= 0: continue
                mag_r = 240.0 if ("magnet_pro" in getattr(shp, "chips", ()) or getattr(shp, "magnet_timer", 0) > 0) else 115.0
                dx, dy = wrapped_delta(o[0], o[1], shp.x, shp.y, arena_mode); d = math.hypot(dx, dy)
                if d < 28.0: collected.append((shp, o[4])); sfx.play("coin", min_gap=0.05); picked = True; break
                elif 0.1 < d < mag_r: pull = 6.2 * (1.0 - d / mag_r) + 2.2; o[2] += (dx / d) * pull * 0.45; o[3] += (dy / d) * pull * 0.45
            if not picked:
                self.orbs[w] = o
                w += 1
        if w < len(self.orbs):
            del self.orbs[w:]
        return collected
    def add_afterimage(self, surf, x, y, color):
        if self.quality != "BATTERY" and len(self.afterimages) < 8: self.afterimages.append([surf, x, y, 8])
    def add_achievement_toast(self, ach_id):
        info = ACHIEVEMENTS.get(ach_id)
        if info: self.toasts.append({"title": info["title"], "desc": info["desc"], "color": info["color"], "life": 200})
    def update(self):
        self._pulse_t += 0.14
        if self.shake > 0: self.shake = max(0.0, self.shake - 0.85)
        if self.slowmo_timer > 0: self.slowmo_timer -= 1
        if self.edge_t > 0: self.edge_t -= 1
        for attr in ("muzzle_flashes", "afterimages", "lightnings", "beams", "hitmarkers"):
            _compact(getattr(self, attr), lambda it: (it.__setitem__(-1, it[-1] - 1) is None and it[-1] > 0))
        _compact(self.shockwaves, lambda sw: (sw.__setitem__(2, sw[2] + 7.5) is None and sw[2] < sw[3]))
        for pr in self.portals: pr[4] -= 1
        _compact(self.portals, lambda pr: pr[4] > 0)
        for s in self.sprite_fx: s[4] -= 1; s[7] = (s[7] + s[6]) % 360.0
        _compact(self.sprite_fx, lambda s: s[4] > 0)
        for p in self.particles: p[0] += p[2]; p[1] += p[3]; p[2] *= 0.94; p[3] *= 0.94; p[4] -= 1
        _compact(self.particles, lambda p: p[4] > 0)
        for t in self.texts: t[1] += t[2]; t[4] -= 1
        _compact(self.texts, lambda t: t[4] > 0)
        if self.toasts:
            self.toasts[0]["life"] -= 1
            if self.toasts[0]["life"] <= 0: self.toasts.pop(0)
    def _get_sfx_surf(self, kind, sz, ang_q):
        base = self.vfx.get(kind)
        if base is None: return None
        sq, aq = max(24, int(round(sz / 16.0) * 16)), int(round(ang_q / 15.0) * 15) % 360
        k = (kind, sq, aq); s = self._vfx_cache.get_hit(k)
        if s is None:
            s = (pygame.transform.scale if is_android() else pygame.transform.smoothscale)(base, (sq, sq))
            if aq != 0: s = pygame.transform.rotate(s, aq)
            self._vfx_cache[k] = s
        return s
    def draw(self, surface, cam_x=0, cam_y=0):
        sh_im, co_im = self._orb_cache.get("sh"), self._orb_cache.get("co")
        if sh_im is None and self.ui_icons.get("icon_shard"): sh_im = self._orb_cache["sh"] = pygame.transform.smoothscale(self.ui_icons["icon_shard"], (22, 22))
        if co_im is None and self.ui_icons.get("icon_core"): co_im = self._orb_cache["co"] = pygame.transform.smoothscale(self.ui_icons["icon_core"], (22, 22))
        for o in self.orbs:
            ox, oy = int(o[0] - cam_x), int(o[1] - cam_y); im = sh_im if o[4] == "shard" else co_im
            if im: surface.blit(im, (ox - 11, oy - 11))
            else: pygame.draw.polygon(surface, GOLD if o[4] == "shard" else CYAN, [(ox, oy - 6), (ox + 5, oy), (ox, oy + 6), (ox - 5, oy)])
        if self.quality != "BATTERY":
            for surf, x, y, _ in self.afterimages: surface.blit(surf, surf.get_rect(center=(int(x - cam_x), int(y - cam_y))).topleft)
        for kind, x, y, max_px, life, max_l, _, ang in self.sprite_fx:
            prog = 1.0 - (life / float(max(1, max_l)))
            sz = int(max_px * (0.35 + 0.65 * prog)) if kind != "vortex" else int(max_px * (0.9 + 0.1 * math.sin(prog * 9)))
            im = self._get_sfx_surf(kind, sz, ang)
            if im: surface.blit(im, im.get_rect(center=(int(x - cam_x), int(y - cam_y))).topleft)
        for px, py, pcol, prad, plife, pmax in self.portals:
            prog = 1.0 - (plife / float(max(1, pmax)))
            cr = max(8, int(prad * (1.25 - 0.55 * prog)))
            cx_p, cy_p = int(px - cam_x), int(py - cam_y)
            pg = _get_glow(pcol, cr, max_alpha=max(32, int(150 * (1.0 - prog * 0.45))))
            surface.blit(pg, (cx_p - pg.get_width() // 2, cy_p - pg.get_height() // 2))
            rr_p = max(6, int(cr * 0.72))
            for k in range(3):
                a0 = self._pulse_t * 1.1 + k * 2.09
                pygame.draw.arc(surface, pcol, (cx_p - rr_p, cy_p - rr_p, rr_p * 2, rr_p * 2), a0, a0 + 0.95, 2)
            dr = max(4, int(rr_p * 0.45))
            pygame.draw.polygon(surface, WHITE, [(cx_p, cy_p - dr), (cx_p + dr, cy_p), (cx_p, cy_p + dr), (cx_p - dr, cy_p)], 1)
        for sx_w, sy_w, sr, mr, scol in self.shockwaves:
            cx, cy, ri = int(sx_w - cam_x), int(sy_w - cam_y), int(sr); rect = (cx - ri, cy - ri, ri * 2, ri * 2)
            if self.quality == 'BATTERY':
                pygame.draw.circle(surface, scol, (cx, cy), max(2, ri), 2)
            else:
                for k in range(4):
                    a0 = self._pulse_t * 0.4 + k * (math.pi * 0.5)
                    pygame.draw.arc(surface, scol, rect, a0, a0 + 1.05, 3)
        beam_im = self.vfx.get("beam")
        for x1, y1, x2, y2, col, w, _ in self.beams:
            sx1, sy1, sx2, sy2 = int(x1 - cam_x), int(y1 - cam_y), int(x2 - cam_x), int(y2 - cam_y)
            if beam_im and self.quality != 'BATTERY':
                dx, dy = sx2 - sx1, sy2 - sy1; lq = max(64, min(1240, ((int(math.hypot(dx, dy)) + 39) // 40) * 40))
                bw, aq = max(20, int(w * 2.8)), int(round(math.degrees(math.atan2(-dy, dx)) / 3.0) * 3) % 360
                bk = ("bm", lq, bw, aq); bs = self._vfx_cache.get_hit(bk)
                if bs is None:
                    bs = self._vfx_cache[bk] = pygame.transform.rotate((pygame.transform.scale if is_android() else pygame.transform.smoothscale)(beam_im, (lq, bw)), aq)
                surface.blit(bs, bs.get_rect(center=((sx1 + sx2) // 2, (sy1 + sy2) // 2)).topleft, special_flags=_ADD_FLAG)
            pygame.draw.line(surface, col, (sx1, sy1), (sx2, sy2), w); pygame.draw.line(surface, WHITE, (sx1, sy1), (sx2, sy2), max(2, w // 3))
        for pts, col, _ in self.lightnings: pygame.draw.lines(surface, col, False, [(int(px - cam_x), int(py - cam_y)) for px, py in pts], 3)
        for x, y, col, rad, life in self.muzzle_flashes:
            g = _get_glow(col, max(4, int(rad * (life / 3.5)))); surface.blit(g, (int(x - cam_x) - g.get_width() // 2, int(y - cam_y) - g.get_height() // 2), special_flags=_ADD_FLAG)
        for p in self.particles:
            ratio = p[4] / max(1, p[5]); px, py = int(p[0] - cam_x), int(p[1] - cam_y)
            if self.quality == "ULTRA": g = _get_glow(p[6], max(4, int(p[7] * 2.2 * ratio))); surface.blit(g, (px - g.get_width() // 2, py - g.get_height() // 2), special_flags=_ADD_FLAG)
            elif self.quality == "HIGH": pygame.draw.circle(surface, p[6], (px, py), max(2, int(p[7] * 1.3 * ratio)))
            else: pygame.draw.line(surface, p[6], (px, py), (int(px - p[2] * 1.4), int(py - p[3] * 1.4)), 2)
        for hx, hy, col, sz, _ in self.hitmarkers:
            cx, cy = int(hx - cam_x), int(hy - cam_y)
            pygame.draw.line(surface, col, (cx - sz, cy - sz), (cx + sz, cy + sz), 2); pygame.draw.line(surface, col, (cx - sz, cy + sz), (cx + sz, cy - sz), 2)
        for x, y, _, ts, _ in self.texts: surface.blit(ts, (int(x - cam_x - ts.get_width() // 2), int(y - cam_y)))
    def draw_low_hp_edge(self, surface, hp_ratio):
        def _draw_vig(col, alpha=110):
            t = 12
            k = ("vig2", tuple(col[:3]), alpha)
            strips = _GLOW_CACHE.get(k)
            if strips is None:
                top = pygame.Surface((WIDTH, t), pygame.SRCALPHA); bot = pygame.Surface((WIDTH, t), pygame.SRCALPHA)
                lft = pygame.Surface((t, HEIGHT), pygame.SRCALPHA); rgt = pygame.Surface((t, HEIGHT), pygame.SRCALPHA)
                for i in range(t):
                    a = int(alpha * ((1.0 - i / float(t)) ** 1.6))
                    pygame.draw.line(top, (*col[:3], a), (0, i), (WIDTH, i))
                    pygame.draw.line(bot, (*col[:3], a), (0, t - 1 - i), (WIDTH, t - 1 - i))
                    pygame.draw.line(lft, (*col[:3], a), (i, 0), (i, HEIGHT))
                    pygame.draw.line(rgt, (*col[:3], a), (t - 1 - i, 0), (t - 1 - i, HEIGHT))
                strips = _GLOW_CACHE[k] = (top, bot, lft, rgt)
            surface.blit(strips[0], (0, 0)); surface.blit(strips[1], (0, HEIGHT - t))
            surface.blit(strips[2], (0, 0)); surface.blit(strips[3], (WIDTH - t, 0))
        if self.edge_t > 0: _draw_vig(self.edge_col, min(140, self.edge_t * 18))
        if 0 < hp_ratio < 0.25: _draw_vig((255, 35, 65), int(75 + 75 * (0.5 + 0.5 * math.sin(self._pulse_t * 1.6))))
    def draw_toast(self, surface):
        if not self.toasts: return
        toast, box = self.toasts[0], pygame.Rect(WIDTH // 2 - 190, HEIGHT - 84, 380, 60)
        pygame.draw.rect(surface, PANEL_BG, box, border_radius=10); pygame.draw.rect(surface, toast["color"], box, width=2, border_radius=10)
        t1, t2 = self.fonts["small"].render(f"UNLOCKED: {toast['title']}", True, YELLOW), self.fonts["tiny"].render(toast["desc"], True, WHITE)
        surface.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 10)); surface.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 32))
