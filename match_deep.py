from collections import deque
import math
import random
import pygame
from config import ARENA_W, ARENA_H, WIDTH, HEIGHT, BOSS_KEYS, CYAN, GOLD, GREEN, MAGENTA, ORANGE, RED, WHITE, GRAY
from entities import Spaceship, BossShip
from entities_world import PowerUp
from platform_android import get_display_cutout_insets
from ui_kit import fit_surf, draw_aaa_btn, draw_glass_pill


def spawn_test_targets(ships_assets, count=3, stationary=False, vfx_assets=None, proj_assets=None):
    pool = [k for k in ships_assets if k not in BOSS_KEYS] or list(ships_assets.keys())
    res = []
    for i in range(count):
        y_pos = ARENA_H // 2 if count == 1 else (170 + i * 175)
        e = Spaceship(ships_assets, ARENA_W - 240 - (i % 2) * 90, y_pos, pool[i % len(pool)], "right", vfx_assets=vfx_assets, proj_assets=proj_assets)
        e.max_hp = 600.0 if stationary else 180.0
        e.health = e.max_hp
        e.shield = 120.0 if stationary else 60.0
        e.max_shield = e.shield
        e.is_dummy = bool(stationary)
        e.name = f"TRAINING DUMMY {i + 1}" if stationary else f"TARGET DRONE {i + 1}"
        e.personality = "BALANCED"
        res.append(e)
    return res


class TestFlightSandbox:
    def __init__(self, window_ms=2500):
        self.god_mode = False
        self.dummy_stationary = True
        self.boss_active = False
        self.window_ms = max(500, int(window_ms))
        self.hits = deque()
        self.last_dmg_total = 0
        self.last_hit_dmg = 0.0
        self.cur_dps = 0.0
        self.peak_dps = 0.0
        self._active_fid = None
        self._btn_rects = self._make_rects()

    def _make_rects(self):
        _, _, _, b_in = get_display_cutout_insets()
        by = HEIGHT - max(50, b_in // 2 + 48)
        x0 = 394
        return {
            "dummy": pygame.Rect(x0, by, 118, 38),
            "god": pygame.Rect(x0 + 124, by, 118, 38),
            "boss": pygame.Rect(x0 + 248, by, 118, 38),
            "ult": pygame.Rect(x0 + 372, by, 118, 38),
        }

    def record_damage(self, total_dealt, now_ms):
        t_now = int(now_ms)
        tot = float(total_dealt)
        if tot > self.last_dmg_total:
            delta = tot - self.last_dmg_total
            self.last_hit_dmg = delta
            self.last_dmg_total = tot
            self.hits.append((t_now, delta))
        elif tot < self.last_dmg_total:
            self.last_dmg_total = tot
        cutoff = t_now - self.window_ms
        while self.hits and self.hits[0][0] < cutoff:
            self.hits.popleft()
        self.cur_dps = sum(d for _, d in self.hits) / (self.window_ms / 1000.0)
        if self.cur_dps > self.peak_dps:
            self.peak_dps = self.cur_dps
        return self.cur_dps

    def reset_dps(self):
        self.hits.clear()
        self.cur_dps = 0.0
        self.peak_dps = 0.0
        self.last_hit_dmg = 0.0

    def toggle_invuln(self, ship=None):
        self.god_mode = not self.god_mode
        if self.god_mode and ship is not None:
            ship.health = ship.max_hp
            ship.shield = ship.max_shield
        return self.god_mode

    def apply_god_mode(self, ship):
        if self.god_mode and ship is not None:
            ship.health = ship.max_hp
            ship.shield = ship.max_shield
            ship.invuln_timer = max(ship.invuln_timer, 12)

    def instant_ult(self, ship, fx=None, sfx=None):
        if ship is None:
            return
        ship.overdrive_charge = 100.0
        ship.ult_ready = True
        ship.ability_cd = 0
        ship.dash_cd = 0
        ship.missiles = ship.max_missiles
        if fx:
            fx.add_text(ship.x, ship.y - 30, "SANDBOX ULT READY!", GOLD)
        if sfx:
            sfx.play("ult_ready")

    def respawn_dummy(self, ships_assets, enemies, fx=None, sfx=None, toggle_mode=False, vfx_assets=None, proj_assets=None):
        if toggle_mode:
            self.dummy_stationary = not self.dummy_stationary
        self.boss_active = False
        enemies[:] = spawn_test_targets(ships_assets, 2 if self.dummy_stationary else 3, stationary=self.dummy_stationary, vfx_assets=vfx_assets, proj_assets=proj_assets)
        if fx:
            for e in enemies:
                fx.add_spawn_portal(e.x, e.y, CYAN, 44, 40)
        if sfx:
            sfx.play("warp", min_gap=0.12)

    def toggle_boss(self, ships_assets, enemies, fx=None, sfx=None, vfx_assets=None, proj_assets=None):
        if self.boss_active and any(isinstance(e, BossShip) and e.health > 0 for e in enemies):
            self.respawn_dummy(ships_assets, enemies, fx, sfx, toggle_mode=False, vfx_assets=vfx_assets, proj_assets=proj_assets)
            return False
        b = BossShip(ships_assets, 5, vfx_assets=vfx_assets, proj_assets=proj_assets)
        b.personality = "TANK"
        enemies[:] = [b]
        self.boss_active = True
        if fx:
            fx.add_spawn_portal(b.x, b.y, RED, 78, 48)
            fx.add_text(b.x, b.y - 54, "SANDBOX OVERLORD!", RED)
        if sfx:
            sfx.play("boss")
        return True

    def _ev_pos(self, ev, viewport):
        sdl_sc = getattr(viewport, "sdl_scaled", False)
        if ev.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
            if sdl_sc:
                return None, None
            return ("f", getattr(ev, "touch_id", 0), ev.finger_id), viewport.norm_to_logical(ev.x, ev.y)
        if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
            if (not sdl_sc and getattr(ev, "touch", False)) or (ev.type != pygame.MOUSEMOTION and getattr(ev, "button", 1) != 1):
                return None, None
            return "mouse", viewport.screen_to_logical(*ev.pos)
        return None, None

    def handle_event(self, ev, viewport, ship, ships_assets, enemies, fx, sfx, vfx_assets=None, proj_assets=None):
        fid, lp = self._ev_pos(ev, viewport)
        if fid is None or lp is None:
            return False
        if ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN):
            if self._active_fid is None:
                for name, rect in self._btn_rects.items():
                    if rect.inflate(10, 10).collidepoint(*lp):
                        self._active_fid = fid
                        if name == "dummy":
                            self.respawn_dummy(ships_assets, enemies, fx, sfx, toggle_mode=True, vfx_assets=vfx_assets, proj_assets=proj_assets)
                        elif name == "god":
                            self.toggle_invuln(ship)
                            sfx.play("shield" if self.god_mode else "click")
                        elif name == "boss":
                            self.toggle_boss(ships_assets, enemies, fx, sfx, vfx_assets=vfx_assets, proj_assets=proj_assets)
                        elif name == "ult":
                            self.instant_ult(ship, fx, sfx)
                        return True
            return False
        if self._active_fid is not None and fid == self._active_fid:
            if ev.type in (pygame.FINGERUP, pygame.MOUSEBUTTONUP):
                self._active_fid = None
            return True
        return False

    def draw(self, canvas, fonts, ship):
        pill = pygame.Rect(WIDTH // 2 - 265, 76, 530, 32)
        draw_glass_pill(canvas, pill, GREEN if self.god_mode else CYAN, 205)
        dps_txt = f"DPS: {self.cur_dps:.0f}  |  PEAK: {self.peak_dps:.0f}  |  LAST: {self.last_hit_dmg:.0f}  |  TOTAL: {int(ship.damage_dealt)}"
        ds = fit_surf(dps_txt, fonts["tiny"], WHITE, pill.width - 24)
        canvas.blit(ds, (pill.centerx - ds.get_width() // 2, pill.centery - ds.get_height() // 2))
        labels = [
            ("dummy", "DUMMY:STILL" if self.dummy_stationary else "DUMMY:DRIFT", CYAN),
            ("god", "GOD:ON" if self.god_mode else "GOD:OFF", GREEN if self.god_mode else GRAY),
            ("boss", "CLEAR BOSS" if self.boss_active else "SPAWN BOSS", RED if self.boss_active else ORANGE),
            ("ult", "MAX ULT", GOLD),
        ]
        for key, txt, col in labels:
            draw_aaa_btn(canvas, self._btn_rects[key], txt, fonts["tiny"], col, (16, 26, 48))


def maybe_spawn_wave_event(wave_num, ships_assets, enemies, powerups, fonts, ui_icons, fx, sfx):
    if wave_num < 2:
        return None
    roll = random.random()
    if wave_num % 3 == 0 or roll < 0.35:
        pool = [k for k in ships_assets if k not in BOSS_KEYS] or list(ships_assets.keys())
        b = Spaceship(ships_assets, ARENA_W - 140, random.randint(150, ARENA_H - 130), random.choice(pool), "right")
        b.name = "BOUNTY ACE"; b.max_hp *= 1.15; b.health = b.max_hp; b.speed *= 1.18
        b.elite_tag = "BOUNTY"; b.bounty_timer = 900
        b.personality = "RUSHER"
        enemies.append(b)
        fx.add_spawn_portal(b.x, b.y, GOLD, 54, 48)
        fx.add_shockwave(b.x, b.y, GOLD, 130)
        fx.add_text(b.x, b.y - 34, "BOUNTY ACE! (15s)", GOLD)
        sfx.play("boss")
        return ("BOUNTY ACE INBOUND! KILL IN 15s -> +3 CORES!", GOLD)
    if roll < 0.65:
        for _ in range(2):
            powerups.append(PowerUp(fonts, x=random.randint(360, ARENA_W - 360), y=random.randint(180, ARENA_H - 140), ui_icons=ui_icons))
        fx.add_text(ARENA_W // 2, 140, "SUPPLY CONVOY DROPPED!", CYAN)
        return ("SUPPLY CONVOY: BONUS POWERUPS!", CYAN)
    fx.spawn_orbs(ARENA_W // 2, ARENA_H // 2, 8, 2)
    fx.add_text(ARENA_W // 2, 140, "SHARD METEOR CACHE!", MAGENTA)
    return ("METEOR CACHE: BONUS SHARD ORBS!", MAGENTA)


def grant_bounty_reward(en, fx, db, allow_meta):
    if getattr(en, "elite_tag", None) == "BOUNTY" and not getattr(en, "_bounty_paid", False):
        en._bounty_paid = True
        if allow_meta:
            db["shards"] = db.get("shards", 0) + 150
            db["gems"] = db.get("gems", 0) + 3
            fx.add_text(en.x, en.y - 46, "+150 SH & +3 CORES!", GOLD)


def step_deep_combat(me_ship, enemies, missiles, fx, sfx, db, allow_meta, arena_mode):
    for en in enemies[:]:
        bt = getattr(en, "bounty_timer", 0)
        if bt > 0 and en.health > 0:
            en.bounty_timer = bt - 1
            if en.bounty_timer <= 0:
                fx.add_shockwave(en.x, en.y, CYAN, 100)
                fx.add_text(en.x, en.y - 26, "BOUNTY WARPED!", RED)
                enemies.remove(en)
        elif en.health <= 0:
            grant_bounty_reward(en, fx, db, allow_meta)


def draw_deep_hud(canvas, fonts, me_ship, enemies, mode, sandbox=None):
    bounty = next((e for e in enemies if e.health > 0 and getattr(e, "bounty_timer", 0) > 0), None)
    if bounty:
        sec = int(math.ceil(bounty.bounty_timer / 60.0))
        ts = fonts["small"].render(f"BOUNTY WARP: {sec}S (+3 CORES)", True, GOLD if sec > 5 else RED)
        canvas.blit(ts, (WIDTH // 2 - ts.get_width() // 2, 76))
    if mode == "TEST_FLIGHT":
        if sandbox is not None:
            sandbox.draw(canvas, fonts, me_ship)
        else:
            info = fonts["small"].render(f"TEST FLIGHT SANDBOX  |  TOTAL DMG: {me_ship.damage_dealt}  |  PAUSE TO EXIT", True, GREEN)
            canvas.blit(info, (WIDTH // 2 - info.get_width() // 2, 76))
