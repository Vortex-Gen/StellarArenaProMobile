import math
import random
from collections import deque
import pygame
from config import (
    ARENA_W, ARENA_H, ROT_STEP, SHIP_CONFIG, UPGRADE_CONFIG, TRAILS_CONFIG,
    PILOTS_CONFIG, CHIPS_CONFIG, SQUAD_BONDS, BOSS_ASSET_KEY, BOSS_KEYS, WHITE, CYAN, MAGENTA, GREEN, YELLOW, GOLD, ORANGE, RED, PURPLE,
)
from assets_loader import get_tinted_ship_pack, ensure_ship_rot_cache, LRUDict, _LazyRotDict
from fx import wrapped_delta, wrapped_dist, get_wrapped_positions, _get_glow
from entities_world import HomingMissile, DefenseDrone

_BOSS_ROT_CACHE = LRUDict(8)
BLUE_SIDES = ("left", "p1", "p3")


def is_blue_side(side):
    return side in BLUE_SIDES


def _emit_wrapped_beam(fx, x0, y0, rad, length, col, width, life, arena_mode):
    ux, uy = math.cos(rad), -math.sin(rad)
    x1, y1 = x0 + ux * length, y0 + uy * length
    fx.add_beam(x0, y0, x1, y1, col, width, life)
    if arena_mode == "warp":
        wx = -ARENA_W if x1 > ARENA_W else (ARENA_W if x1 < 0 else 0)
        wy = -ARENA_H if y1 > ARENA_H else (ARENA_H if y1 < 0 else 0)
        if wx or wy:
            fx.add_beam(x0 + wx, y0 + wy, x1 + wx, y1 + wy, col, width, life)


def _boss_rots(hi_img, fl_img):
    key = (id(hi_img), id(fl_img), ROT_STEP)
    hit = _BOSS_ROT_CACHE.get(key)
    if hit and hit[0] is hi_img and hit[1] is fl_img:
        return hit[2], hit[3]
    if len(_BOSS_ROT_CACHE) > 8:
        _BOSS_ROT_CACHE.clear()
    r_hi, r_fl = _LazyRotDict(hi_img, 0.66), _LazyRotDict(fl_img, 0.66)
    for d in range(0, 360, ROT_STEP):
        if d not in r_hi: _ = r_hi[d]
        if d not in r_fl: _ = r_fl[d]
    _BOSS_ROT_CACHE[key] = (hi_img, fl_img, r_hi, r_fl)
    return r_hi, r_fl


class Spaceship:
    def __init__(self, ship_assets, x, y, image_key, side, upgrades=None, skin_id="default", trail_id="default",
                 pilot_id="pilot_nova", pet_id="none", pet_assets=None, chips=None, evo_lv=0, vfx_assets=None, proj_assets=None):
        cfg = SHIP_CONFIG.get(image_key, next(iter(SHIP_CONFIG.values())))
        raw_upg, bon = upgrades or {}, UPGRADE_CONFIG["bonuses"]
        mlv = UPGRADE_CONFIG["max_level"]
        upg = {k: max(0, min(mlv, int(raw_upg.get(k, 0) or 0))) for k in ("hp", "shield", "speed", "cd")}
        p_bon = PILOTS_CONFIG.get(pilot_id, {}).get("bonus", {})
        self.chips, self.evo_lv = set([c for c in (chips or ()) if c in CHIPS_CONFIG][:4]), max(0, min(3, int(evo_lv)))
        self.vfx_assets, self.proj_assets = vfx_assets or {}, proj_assets or {}
        self.x, self.y, self.vx, self.vy = float(x), float(y), 0.0, 0.0
        self.angle = 0.0 if is_blue_side(side) else 180.0
        self.image_key, self.name = image_key, cfg["name"]
        pack = ensure_ship_rot_cache(get_tinted_ship_pack(ship_assets, image_key, skin_id))
        self.high_img, self.flash_img, self.prev_img, self.hud_img, self.rot_hi, self.rot_fl = pack
        self.trail_id, self.pilot_bonus = trail_id, p_bon
        bond = SQUAD_BONDS.get((pilot_id, pet_id), {})
        self.squad_bond = bond.get("name")
        self.pilot_bonus = dict(p_bon)
        for bk, bv in (("crit", 0.0), ("od_mult", 1.0), ("shield_regen", 1.0)):
            if bk == "crit" and "crit" in bond: self.pilot_bonus["crit"] = self.pilot_bonus.get("crit", 0.0) + bond["crit"]
        if "od" in bond: self.pilot_bonus["od_mult"] = self.pilot_bonus.get("od_mult", 1.0) * bond["od"]
        if "regen" in bond: self.pilot_bonus["shield_regen"] = self.pilot_bonus.get("shield_regen", 1.0) * bond["regen"]
        self.max_hp = float(cfg["max_hp"] + upg.get("hp", 0) * bon["hp"]) * p_bon.get("hp", 1.0) * bond.get("hp", 1.0)
        self.max_shield = float(cfg["max_shield"] + upg.get("shield", 0) * bon["shield"]) * bond.get("sh", 1.0)
        self.health, self.shield = self.max_hp, self.max_shield
        self.speed = (cfg["speed"] + upg.get("speed", 0) * bon["speed"]) * p_bon.get("speed", 1.0) * bond.get("speed", 1.0)
        self.weapon_mode, self.ability_name, self.ult_type = cfg["weapon"], cfg["ability"], cfg.get("ult", "meteor_rain")
        self.accent_color, self.bullet_color = cfg["color"], cfg.get("bullet_color", cfg["color"])
        self.muzzles = cfg.get("muzzles", [(28, -6, 1.0), (28, 6, 1.0)])
        self.thrusters = cfg.get("thrusters", [(-26, 0, 6, ORANGE)])
        self.radius = int(cfg.get("radius", 26))
        self._sh_flare = None
        self.shield_flash = 0
        self.side, self.team_color = side, {"left": CYAN, "p1": CYAN, "p2": MAGENTA, "p3": GREEN, "p4": GOLD}.get(side, MAGENTA)
        base_cd = max(110, 235 - upg.get("cd", 0) * bon["cd"]) * p_bon.get("cd", 1.0) * bond.get("cd", 1.0)
        self.cooldown, self.ability_cd, self.ability_max_cd = 0, 0, int(base_cd)
        self.max_missiles = 4 + (2 if "double_msl" in self.chips else 0)
        self.missiles = 2 + (2 if "double_msl" in self.chips else 0)
        self.missile_cd, self.msl_refill_t = 0, 1080
        self.overdrive_timer, self.overdrive_charge, self.ult_ready = 0, 0.0, False
        self.perks, self.drone_timer, self.drone = {}, 0, None
        if pet_id and pet_id != "none":
            self.drone = DefenseDrone(self, pet_id, pet_assets.get(pet_id) if pet_assets else None, permanent=True)
        self.invuln_timer = self.hit_flash = self.jam_timer = self.reflect_timer = self.chrono_timer = self.magnet_timer = 0
        self.downed_timer = self.revive_prog = 0
        self._phoenix_used = self._cloak_used = False
        self.thrusting, self.damage_dealt, self.dash_cd, self.graze_count, self.crit_count, self.dmg_mult, self.fever_timer = False, 0, 0, 0, 0, 1.0, 0
        self.trail = deque(maxlen=10)

    def _hardpoint_pos(self, fwd, side_off):
        r1, r2 = math.radians(self.angle), math.radians(self.angle + 90)
        return self.x + math.cos(r1) * fwd + math.cos(r2) * side_off, self.y - math.sin(r1) * fwd - math.sin(r2) * side_off

    def hits_point(self, px, py, pr, arena_mode):
        return wrapped_dist(self.x, self.y, px, py, arena_mode) < (self.radius + pr)

    def charge_overdrive(self, dmg, fx, sfx):
        if self.ult_ready or self.overdrive_timer > 0:
            return
        mult = (1.4 if self.perks.get("overdrive_boost") else 1.0) * self.pilot_bonus.get("od_mult", 1.0) * (1.25 if "overclock" in self.chips else 1.0)
        self.overdrive_charge = min(100.0, self.overdrive_charge + dmg * 0.9 * mult)
        if self.overdrive_charge >= 100.0:
            self.ult_ready = True
            fx.add_shockwave(self.x, self.y, GOLD, 120)
            fx.add_text(self.x, self.y - 32, "ULTIMATE READY!", GOLD)
            sfx.play("ult_ready")

    def on_enemy_destroyed(self, fx):
        heal = 14.0 * self.perks.get("vampiric", 0) + (8.0 if "vampire" in self.chips else 0.0)
        sh = 5.0 if "vampire" in self.chips else 0.0
        if heal > 0 and self.health > 0:
            self.health = min(self.max_hp, self.health + heal)
            self.shield = min(self.max_shield, self.shield + sh)
            fx.add_text(self.x, self.y - 26, f"+{int(heal)} HP", GREEN)

    def take_damage(self, amount, fx, sfx, source_ship=None, grant_invuln=True, is_crit=False, show_text=True):
        if self.invuln_timer > 0 or self.health <= 0 or self.downed_timer > 0:
            return 0
        if source_ship and isinstance(self, BossShip):
            amount *= source_ship.pilot_bonus.get("boss_dmg", 1.0)
        had_sh = self.shield > 0
        if had_sh:
            self.shield_flash = 20
        if self.shield > 0:
            abs_d = min(self.shield, amount)
            self.shield -= abs_d
            if amount - abs_d > 0:
                self.health -= (amount - abs_d)
            if had_sh and self.shield <= 0:
                fx.add_text(self.x, self.y - 24, "SHIELD DOWN!", ORANGE)
                fx.add_shockwave(self.x, self.y, self.team_color, 75)
                sfx.play("shield_break")
        else:
            self.health -= amount
        self.health, self.hit_flash = max(0.0, self.health), 4
        if grant_invuln:
            self.invuln_timer = 4
        if 0 < self.health < self.max_hp * 0.25:
            if "phoenix" in self.chips and not self._phoenix_used:
                self._phoenix_used = True
                self.shield = min(self.max_shield, self.shield + 35)
                self.invuln_timer = 60
                fx.add_shockwave(self.x, self.y, PURPLE, 110)
                fx.add_text(self.x, self.y - 28, "EMERGENCY SHIELD!", PURPLE)
            if self.pilot_bonus.get("cloak") and not self._cloak_used:
                self._cloak_used = True
                self.invuln_timer = max(self.invuln_timer, 90)
                fx.add_text(self.x, self.y - 44, "PHASE CLOAK!", CYAN)
        if source_ship is not None:
            source_ship.damage_dealt += int(round(amount))
            source_ship.charge_overdrive(amount, fx, sfx)
            sip = source_ship.perks.get("shield_siphon", 0)
            if sip > 0:
                source_ship.shield = min(source_ship.max_shield, source_ship.shield + 3.0 * sip)
        if is_crit:
            if source_ship is not None: source_ship.crit_count = getattr(source_ship, "crit_count", 0) + 1
            fx.add_crit_text(self.x, self.y, amount); sfx.play("crit", min_gap=0.07)
        elif show_text and amount >= 0.5:
            fx.add_text(self.x, self.y - 16, f"-{int(round(amount))}", RED if not had_sh else CYAN)
        return amount

    def activate_ultimate(self, bullets, missiles, enemies, fx, sfx, arena_mode, asteroids=None):
        if not self.ult_ready:
            return False
        self.ult_ready, self.overdrive_charge, self.overdrive_timer = False, 0.0, 300
        self.invuln_timer = max(self.invuln_timer, 24)
        sfx.play("ult")
        fx.trigger_shake(12, 4)
        fx.add_shockwave(self.x, self.y, GOLD, 180)
        rad = math.radians(self.angle)
        if self.ult_type == "orbital_beam":
            _emit_wrapped_beam(fx, self.x, self.y, rad, 1200, GOLD, 24, 16, arena_mode)
            for en in (enemies or ()):
                if en.health > 0:
                    dx, dy = wrapped_delta(self.x, self.y, en.x, en.y, arena_mode)
                    if 0 < dx * math.cos(rad) - dy * math.sin(rad) < 1200 and abs(dx * math.sin(rad) + dy * math.cos(rad)) < 38 + en.radius:
                        en.take_damage(78, fx, sfx, self, False, True)
                        fx.add_explosion_sprite(en.x, en.y, 130)
            for ast in (asteroids or ()):
                dx, dy = wrapped_delta(self.x, self.y, ast.x, ast.y, arena_mode)
                if 0 < dx * math.cos(rad) - dy * math.sin(rad) < 1200 and abs(dx * math.sin(rad) + dy * math.cos(rad)) < 34 + ast.radius:
                    ast.hp -= 78.0
                    ast.hit_flash = 4
                    ast._last_hitter = self
            fx.add_text(self.x, self.y - 34, "ORBITAL BEAM!", GOLD)
        elif self.ult_type == "time_freeze":
            fx.add_emp_ring(self.x, self.y, 260)
            for en in (enemies or ()):
                if en.health > 0:
                    en.chrono_timer = 260
                    en.take_damage(26, fx, sfx, self, False)
            fx.add_text(self.x, self.y - 34, "CHRONO FREEZE!", CYAN)
        elif self.ult_type == "emp_storm":
            fx.add_emp_ring(self.x, self.y, 260)
            for b in bullets[:]:
                if b["side"] != self.side:
                    bullets.remove(b)
            for en in (enemies or ()):
                if en.health > 0:
                    fx.add_lightning(self.x, self.y, en.x, en.y, CYAN, 14)
                    en.jam_timer = 150
                    en.take_damage(55, fx, sfx, self, False, True)
            fx.add_text(self.x, self.y - 34, "EMP STORM!", CYAN)
        elif self.ult_type in ("drone_swarm", "meteor_rain"):
            valid = [e for e in (enemies or ()) if e.health > 0 and getattr(e, "downed_timer", 0) == 0]
            for off in range(-45, 50, 15):
                missiles.append(HomingMissile(self.x, self.y, (self.angle + off) % 360, self.side,
                                              random.choice(valid) if valid else None, GOLD, self, 20.0, True, self.proj_assets))
            fx.add_text(self.x, self.y - 34, "HYPER SALVO!", GOLD)
        else:
            fx.add_vortex_fx(self.x, self.y, 230, 32)
            fx.add_explosion_sprite(self.x, self.y, 180)
            for a in range(0, 360, 20):
                self._spawn_bullet(bullets, self.angle + a, 1.05, 16.0, 5.5, 22, 0, "orb", GOLD)
            fx.add_text(self.x, self.y - 34, "SUPERNOVA!", ORANGE)
        return True

    def activate_ability(self, bullets, enemies, fx, sfx, arena_mode, missiles=None):
        if self.ability_cd > 0:
            return
        self.ability_cd = self.ability_max_cd
        rad = math.radians(self.angle)
        sfx.play("ability")
        ab = self.ability_name
        if ab == "Phase Dash":
            self.vx += math.cos(rad) * 16.0
            self.vy -= math.sin(rad) * 16.0
            self.invuln_timer = 26
            rot = self.rot_hi[int(round(self.angle / float(ROT_STEP)) * ROT_STEP) % 360]
            for st in range(3):
                fx.add_afterimage(rot, self.x - math.cos(rad) * st * 18, self.y + math.sin(rad) * st * 18, self.accent_color)
            fx.add_particles(self.x, self.y, self.accent_color, 18, (2, 7))
            fx.add_shockwave(self.x, self.y, self.accent_color, 95)
            fx.trigger_shake(5)
        elif ab == "EMP Pulse":
            fx.add_emp_ring(self.x, self.y, 220)
            fx.trigger_shake(7, 2)
            sfx.play("chain")
            for b in bullets[:]:
                if b["side"] != self.side and wrapped_dist(b["x"], b["y"], self.x, self.y, arena_mode) < 190:
                    bullets.remove(b)
            for en in (enemies or ()):
                if en.health > 0 and wrapped_dist(self.x, self.y, en.x, en.y, arena_mode) < 190:
                    en.jam_timer = 105
                    en.take_damage(16, fx, sfx, self, False)
                    fx.add_lightning(self.x, self.y, en.x, en.y, CYAN, 10)
        elif ab == "Aegis Overcharge":
            self.shield = min(self.max_shield, self.shield + 45)
            self.health = min(self.max_hp, self.health + 16)
            self.reflect_timer = 135
            fx.add_shockwave(self.x, self.y, GREEN, 115)
            fx.add_text(self.x, self.y - 26, "REFLECT SHIELD!", GREEN)
        elif ab == "Solar Nova":
            fx.add_explosion_sprite(self.x, self.y, 175)
            fx.add_shockwave(self.x, self.y, ORANGE, 145)
            fx.trigger_shake(6, 2)
            for off in range(0, 360, 30):
                self._spawn_bullet(bullets, self.angle + off, 0.9, 11.0, 5.0, 26, 0, "orb", ORANGE)
        elif ab == "Hyper Rail":
            fx.add_shockwave(self.x, self.y, CYAN, 110)
            fx.trigger_shake(6, 2)
            for sp in (-4, 0, 4):
                self._spawn_bullet(bullets, self.angle + sp, 1.85, 14.0, 5.2, 34, 0, "rail", (150, 245, 255))
        elif ab == "Missile Salvo":
            valid = [e for e in enemies if e.health > 0 and getattr(e, "downed_timer", 0) == 0]
            if missiles is not None and valid:
                tgt = min(valid, key=lambda e: wrapped_dist(self.x, self.y, e.x, e.y, arena_mode))
                for off in (-22, 0, 22):
                    missiles.append(HomingMissile(self.x, self.y, (self.angle + off) % 360, self.side, tgt, self.accent_color, self, 16.0, False, self.proj_assets))
            else:
                for off in (-18, -6, 6, 18):
                    self._spawn_bullet(bullets, self.angle + off, 1.15, 11.0, 4.8, 28, 0, "orb", self.accent_color)
        elif ab == "Void Singularity":
            fx.add_vortex_fx(self.x, self.y, 230, 42)
            fx.trigger_shake(7, 2)
            for b in bullets[:]:
                if b["side"] != self.side and wrapped_dist(b["x"], b["y"], self.x, self.y, arena_mode) < 210:
                    bullets.remove(b)
            for en in (enemies or ()):
                if en.health > 0:
                    dx, dy = wrapped_delta(en.x, en.y, self.x, self.y, arena_mode)
                    d = math.hypot(dx, dy)
                    if 20 < d < 240:
                        en.vx += (dx / d) * 8.5; en.vy += (dy / d) * 8.5
                        en.jam_timer = 85
                        en.take_damage(16, fx, sfx, self, False)
        else:
            self.overdrive_timer = max(self.overdrive_timer, 140)
            self.vx += math.cos(rad) * 10.0; self.vy -= math.sin(rad) * 10.0
            for off in (-150, -170, 170, 150):
                self._spawn_bullet(bullets, self.angle + off, 0.85, 9.0, 4.5, 10, 0, "orb", ORANGE)
        if "hellfire" in getattr(self, "synergies", ()) and missiles is not None:
            valid_hf = [e for e in (enemies or ()) if e.health > 0 and getattr(e, "downed_timer", 0) == 0]
            tgt_hf = min(valid_hf, key=lambda e: wrapped_dist(self.x, self.y, e.x, e.y, arena_mode)) if valid_hf else None
            for off in (-18, 18):
                missiles.append(HomingMissile(self.x, self.y, (self.angle + off) % 360, self.side, tgt_hf, ORANGE, self, 16.0, True, self.proj_assets))
            sfx.play("missile", min_gap=0.06)

    def shoot_missile(self, missiles, enemies, fx, sfx, arena_mode):
        if self.missiles <= 0 or self.missile_cd > 0:
            return
        valid = [e for e in enemies if e.health > 0 and getattr(e, "downed_timer", 0) == 0]
        tgt = min(valid, key=lambda e: wrapped_dist(self.x, self.y, e.x, e.y, arena_mode)) if valid else None
        mx, my = self._hardpoint_pos(30, 0)
        missiles.append(HomingMissile(mx, my, self.angle, self.side, tgt, YELLOW if is_blue_side(self.side) else ORANGE, self, 25.0, False, self.proj_assets))
        self.missiles -= 1
        self.missile_cd = 42
        fx.add_muzzle(mx, my, ORANGE, 10)
        sfx.play("missile")

    def activate_dash(self, fx, sfx, move_ang=None):
        if self.dash_cd > 0 or self.downed_timer > 0 or self.health <= 0: return False
        self.dash_cd = 105; ang = self.angle if move_ang is None else move_ang; rad = math.radians(ang)
        self.vx = math.cos(rad) * 14.5; self.vy = -math.sin(rad) * 14.5; self.invuln_timer = max(self.invuln_timer, 18)
        rot = self.rot_hi[int(round(self.angle / float(ROT_STEP)) * ROT_STEP) % 360]
        for st in range(3): fx.add_afterimage(rot, self.x - math.cos(rad) * st * 14, self.y + math.sin(rad) * st * 14, CYAN)
        fx.add_shockwave(self.x, self.y, CYAN, 75); fx.add_text(self.x, self.y - 24, "EVADE!", CYAN); sfx.play("warp"); return True

    def grant_drone(self):
        if self.drone is None:
            self.drone_timer = 720; self.drone = DefenseDrone(self)
        else:
            if not self.drone.permanent: self.drone_timer = 720
            self.drone.cooldown = 0
            self.shield = min(self.max_shield, self.shield + 20.0)
            self.ability_cd = max(0, self.ability_cd - 90)

    def move(self, thrust, brake, turn, arena_mode, fx):
        if self.downed_timer > 0:
            self.vx *= 0.88; self.vy *= 0.88
            self.x = max(40, min(ARENA_W - 40, self.x + self.vx))
            self.y = max(90, min(ARENA_H - 40, self.y + self.vy))
            self.downed_timer -= 1
            if self.downed_timer == 0:
                self.health = 0.0; self._bled_out = True
            return
        slow = 0.5 if self.chrono_timer > 0 else 1.0
        t_amt = float(thrust) if isinstance(thrust, (int, float)) else (1.0 if thrust else 0.0)
        self.thrusting = t_amt > 0.15
        self.angle = (self.angle + turn * (4.5 if self.jam_timer > 0 else 6.2) * slow) % 360
        rad = math.radians(self.angle)
        if self.thrusting:
            acc = self.speed * t_amt * (1.26 if self.overdrive_timer > 0 else 1.0) * (0.65 if self.jam_timer > 0 else 1.0)
            self.vx += math.cos(rad) * acc; self.vy -= math.sin(rad) * acc
            for bo, so, sz, tcol in self.thrusters[:2]:
                tx, ty = self._hardpoint_pos(bo, so)
                fx.add_particles(tx, ty, GOLD if self.overdrive_timer > 0 else tcol, 1, (1.0, 2.8), 10, max(1.8, sz * 0.45))
        elif brake:
            self.vx = self.vx * 0.86 - math.cos(rad) * (self.speed * 0.28)
            self.vy = self.vy * 0.86 + math.sin(rad) * (self.speed * 0.28)
        self.vx *= 0.945; self.vy *= 0.945
        spd = math.hypot(self.vx, self.vy)
        max_s = 13.4 if (self.overdrive_timer > 0 or t_amt > 1.05) else 10.8
        if spd > max_s and self.invuln_timer < 15:
            self.vx *= max_s / spd; self.vy *= max_s / spd
        self.x += self.vx * slow; self.y += self.vy * slow
        if not (math.isfinite(self.x) and math.isfinite(self.y)): self.x, self.y, self.vx, self.vy = ARENA_W * 0.5, ARENA_H * 0.5, 0.0, 0.0
        if arena_mode == "warp":
            wr = False
            if self.x < 0: self.x += ARENA_W; wr = True
            elif self.x >= ARENA_W: self.x -= ARENA_W; wr = True
            if self.y < 0: self.y += ARENA_H; wr = True
            elif self.y >= ARENA_H: self.y -= ARENA_H; wr = True
            if wr: self.trail.clear()
        else:
            if self.x < self.radius: self.x, self.vx = self.radius, abs(self.vx) * 0.75
            elif self.x > ARENA_W - self.radius: self.x, self.vx = ARENA_W - self.radius, -abs(self.vx) * 0.75
            if self.y < self.radius + 72: self.y, self.vy = self.radius + 72, abs(self.vy) * 0.75
            elif self.y > ARENA_H - self.radius: self.y, self.vy = ARENA_H - self.radius, -abs(self.vy) * 0.75
        self.trail.append(self._hardpoint_pos(self.thrusters[0][0] + 4, 0))
        for attr in ("cooldown", "ability_cd", "missile_cd", "overdrive_timer", "invuln_timer",
                     "hit_flash", "shield_flash", "jam_timer", "reflect_timer", "chrono_timer", "magnet_timer", "dash_cd", "fever_timer"):
            v = getattr(self, attr)
            if v > 0:
                setattr(self, attr, v - 1)
        if "double_msl" in self.chips and self.missiles < self.max_missiles:
            self.msl_refill_t -= 1
            if self.msl_refill_t <= 0:
                self.missiles += 1; self.msl_refill_t = 1080
        if self.drone_timer > 0:
            self.drone_timer -= 1
            if self.drone_timer == 0 and self.drone and not self.drone.permanent:
                self.drone = None
        if self.shield < self.max_shield and self.jam_timer <= 0:
            self.shield = min(self.max_shield, self.shield + 0.05 * self.pilot_bonus.get("shield_regen", 1.0))
        if 0 < self.health < self.max_hp * 0.35 and random.random() < 0.18:
            fx.add_particles(self.x + random.uniform(-10, 10), self.y + random.uniform(-10, 10), RED if self.health < self.max_hp * 0.18 else ORANGE, 1, (0.3, 1.4), 14, 2.2)

    def _dmg_mult(self):
        crit_p = 0.22 * self.perks.get("crit_core", 0) + self.pilot_bonus.get("crit", 0.0)
        is_crit = crit_p > 0 and random.random() < min(0.7, crit_p)
        return (1.25 if self.overdrive_timer > 0 else 1.0) * (1.10 if self.evo_lv >= 3 else 1.0) * (2.0 if is_crit else 1.0), is_crit

    def _spawn_bullet(self, bullets, angle_deg, speed_mult=1.0, dmg=13.0, b_rad=4.0, fwd=28.0, side_o=0.0, shape="bolt", custom_col=None):
        bx, by = self._hardpoint_pos(fwd, side_o)
        rad = math.radians(angle_deg)
        crit_p = 0.22 * self.perks.get("crit_core", 0) + self.pilot_bonus.get("crit", 0.0)
        is_crit = crit_p > 0 and random.random() < min(0.7, crit_p)
        final_d = dmg * getattr(self, "dmg_mult", 1.0) * (1.25 if self.overdrive_timer > 0 else 1.0) * (1.10 if self.evo_lv >= 3 else 1.0) * (2.0 if is_crit else 1.0)
        b_col = GOLD if (is_crit or self.overdrive_timer > 0) else (custom_col or (self.bullet_color if is_blue_side(self.side) else self.team_color))
        bullets.append({"x": bx, "y": by, "vx": self.vx * 0.28 + math.cos(rad) * 15.0 * speed_mult,
                        "vy": self.vy * 0.28 - math.sin(rad) * 15.0 * speed_mult, "angle": angle_deg,
                        "life": 54, "damage": final_d, "radius": b_rad + (1.0 if is_crit else 0.0),
                        "side": self.side, "color": b_col, "shape": shape, "crit": is_crit, "owner": self,
                        "bounce": 1 if "ricochet" in self.chips else 0})
        return bx, by, b_col

    def shoot(self, bullets, fx, sfx, enemies=None, missiles=None, arena_mode="walls", asteroids=None):
        if self.cooldown > 0 or self.downed_timer > 0:
            return
        mz, wm = self.muzzles or [(28, 0, 1.0)], self.weapon_mode
        if wm == "chain":
            mx, my = self._hardpoint_pos(30, 0)
            rad = math.radians(self.angle)
            valid = [e for e in (enemies or ()) if e.health > 0 and getattr(e, "downed_timer", 0) == 0 and wrapped_dist(mx, my, e.x, e.y, arena_mode) < 440]
            hit = next((e for e in sorted(valid, key=lambda x: wrapped_dist(mx, my, x.x, x.y, arena_mode))
                        if abs((math.degrees(math.atan2(-wrapped_delta(mx, my, e.x, e.y, arena_mode)[1], wrapped_delta(mx, my, e.x, e.y, arena_mode)[0])) - self.angle + 180) % 360 - 180) < 32), None)
            if hit:
                dm, ic = self._dmg_mult()
                hdx, hdy = wrapped_delta(mx, my, hit.x, hit.y, arena_mode)
                fx.add_lightning(mx, my, mx + hdx, my + hdy, GOLD if ic else CYAN, 8)
                hit.take_damage(15.0 * dm, fx, sfx, self, False, ic)
                nxt = min((e for e in valid if e is not hit), key=lambda e: wrapped_dist(hit.x, hit.y, e.x, e.y, arena_mode), default=None)
                if nxt and wrapped_dist(hit.x, hit.y, nxt.x, nxt.y, arena_mode) < 220:
                    ndx, ndy = wrapped_delta(hit.x, hit.y, nxt.x, nxt.y, arena_mode)
                    fx.add_lightning(hit.x, hit.y, hit.x + ndx, hit.y + ndy, GOLD, 8)
                    nxt.take_damage(9.5 * dm, fx, sfx, self, False, ic)
            else:
                ast_valid = [a for a in (asteroids or ()) if a.hp > 0 and wrapped_dist(mx, my, a.x, a.y, arena_mode) < 400]
                ahit = next((a for a in sorted(ast_valid, key=lambda x: wrapped_dist(mx, my, x.x, x.y, arena_mode))
                             if abs((math.degrees(math.atan2(-wrapped_delta(mx, my, a.x, a.y, arena_mode)[1], wrapped_delta(mx, my, a.x, a.y, arena_mode)[0])) - self.angle + 180) % 360 - 180) < 28), None)
                if ahit:
                    dm, _ = self._dmg_mult()
                    adx, ady = wrapped_delta(mx, my, ahit.x, ahit.y, arena_mode)
                    fx.add_lightning(mx, my, mx + adx, my + ady, CYAN, 8)
                    ahit.hp -= 15.0 * dm
                    ahit.hit_flash = 3
                    ahit._last_hitter = self
                else:
                    fx.add_lightning(mx, my, mx + math.cos(rad) * 260, my - math.sin(rad) * 260, CYAN, 6)
            sfx.play("chain")
            cd = 13
        elif wm == "beam":
            mx, my = self._hardpoint_pos(34, 0)
            rad = math.radians(self.angle)
            _emit_wrapped_beam(fx, mx, my, rad, 620, GOLD if self.overdrive_timer > 0 else CYAN, 9, 5, arena_mode)
            for en in (enemies or ()):
                if en.health > 0:
                    dx, dy = wrapped_delta(mx, my, en.x, en.y, arena_mode)
                    if 0 < dx * math.cos(rad) - dy * math.sin(rad) < 620 and abs(dx * math.sin(rad) + dy * math.cos(rad)) < 14 + en.radius:
                        dm, ic = self._dmg_mult(); en.take_damage(10.5 * dm, fx, sfx, self, False, ic)
            for ast in (asteroids or ()):
                if ast.hp > 0:
                    dx, dy = wrapped_delta(mx, my, ast.x, ast.y, arena_mode)
                    if 0 < dx * math.cos(rad) - dy * math.sin(rad) < 620 and abs(dx * math.sin(rad) + dy * math.cos(rad)) < 12 + ast.radius:
                        dm, _ = self._dmg_mult()
                        ast.hp -= 10.5 * dm
                        ast.hit_flash = 3
                        ast._last_hitter = self
                        fx.add_hitmarker(ast.x, ast.y, False)
            sfx.play("beam", min_gap=0.08)
            cd = 7
        elif wm == "swarm":
            valid = [e for e in (enemies or ()) if e.health > 0 and getattr(e, "downed_timer", 0) == 0]
            if missiles is not None and len([m for m in missiles if m.owner is self and m.is_drone]) < 4:
                tgt = min(valid, key=lambda e: wrapped_dist(self.x, self.y, e.x, e.y, arena_mode)) if valid else None
                for fwd, side_o, _ in mz[:2]:
                    bx, by = self._hardpoint_pos(fwd, side_o)
                    missiles.append(HomingMissile(bx, by, self.angle + (-12 if side_o < 0 else 12), self.side, tgt, GREEN, self, 10.5, True, self.proj_assets))
                    fx.add_muzzle(bx, by, GREEN, 7)
                sfx.play("missile")
                cd = 22
            else:
                for fwd, side_o, sc in mz[:2]:
                    bx, by, c = self._spawn_bullet(bullets, self.angle, 1.05, 8.0 * sc, 3.6, fwd, side_o, "bolt", GREEN)
                    fx.add_muzzle(bx, by, c, 6)
                sfx.play("rapid")
                cd = 12
        elif wm == "flak":
            bx, by, c = self._spawn_bullet(bullets, self.angle, 0.88, 17.0, 6.8, 30, 0, "flak")
            rad = math.radians(self.angle); self.vx -= math.cos(rad) * 0.45; self.vy += math.sin(rad) * 0.45
            fx.add_muzzle(bx, by, c, 10)
            sfx.play("flak")
            cd = 18
        elif wm == "katana":
            for fwd, side_o, sc in mz:
                bx, by, c = self._spawn_bullet(bullets, self.angle, 1.22, 11.5 * sc, 4.2, fwd, side_o, "rail")
                fx.add_muzzle(bx, by, c, 8)
            sfx.play("laser")
            cd = 10
        elif wm == "twin":
            base_d = 18.0 / max(1, len(mz))
            for i, (fwd, side_o, sc) in enumerate(mz):
                bx, by, c = self._spawn_bullet(bullets, self.angle, 1.02, base_d * sc, 3.8, fwd, side_o, "bolt")
                if i < 2:
                    fx.add_muzzle(bx, by, c, 7)
            cd = 11
            sfx.play("laser")
        elif wm == "spread":
            angs = (-10, 0, 10) if len(mz) == 1 else ((-8, 8) if len(mz) == 2 else (0,))
            for i, (fwd, side_o, sc) in enumerate(mz):
                for a_off in angs:
                    sp = a_off if len(mz) < 3 else (-9 if side_o < -5 else (9 if side_o > 5 else 0))
                    bx, by, c = self._spawn_bullet(bullets, self.angle + sp, 0.96, (6.4 if len(mz) == 2 else 7.8) * sc, 3.8, fwd, side_o, "tri")
                if i < 2:
                    fx.add_muzzle(bx, by, c, 8)
            cd = 14
            sfx.play("laser")
        elif wm == "rapid":
            for i, (fwd, side_o, sc) in enumerate(mz):
                bx, by, c = self._spawn_bullet(bullets, self.angle + random.uniform(-1.5, 1.5), 1.18, (8.5 / max(1, len(mz) * 0.6)) * sc, 3.2, fwd, side_o, "bolt")
                if i < 2:
                    fx.add_muzzle(bx, by, c, 6)
            cd = 7
            sfx.play("rapid", min_gap=0.045)
        else:
            for i, (fwd, side_o, sc) in enumerate(mz):
                bx, by, c = self._spawn_bullet(bullets, self.angle, 1.12 if i == 0 else 1.0, (17.5 if i == 0 else 6.5) * sc,
                                               5.6 if i == 0 else 3.4, fwd, side_o, "orb" if i == 0 else "bolt")
                if i < 2:
                    fx.add_muzzle(bx, by, c, 10 if i == 0 else 6)
            rad = math.radians(self.angle); self.vx -= math.cos(rad) * 0.55; self.vy += math.sin(rad) * 0.55
            cd = 16
            sfx.play("heavy")
        for sp in range(1, min(3, self.perks.get("split_shot", 0)) + 1):
            self._spawn_bullet(bullets, self.angle + (6.5 if sp % 2 == 1 else -6.5) * ((sp + 1) // 2), 1.0, 7.5, 3.4, 28, 0, "bolt")
        if self.perks.get("rapid_core", 0) > 0:
            cd = max(4, int(cd * (0.82 ** self.perks["rapid_core"])))
        if "overclock" in self.chips:
            cd = max(4, int(cd * 0.84))
        if self.overdrive_timer > 0:
            cd = max(4, int(cd * 0.68))
        elif self.jam_timer > 0:
            cd = int(cd * 1.4)
        self.cooldown = cd

    def draw(self, surface, arena_mode, cam_x=0, cam_y=0):
        if self.downed_timer > 0:
            sx, sy = int(self.x - cam_x), int(self.y - cam_y)
            bcol = RED if (self.downed_timer // 8) % 2 == 0 else GOLD
            dg = _get_glow(bcol, 24, max_alpha=128)
            surface.blit(dg, (sx - dg.get_width() // 2, sy - dg.get_height() // 2))
            if self.revive_prog > 0:
                pygame.draw.arc(surface, GREEN, (sx - 28, sy - 28, 56, 56), math.pi / 2, math.pi / 2 + (self.revive_prog / 150.0) * math.pi * 2, 3)
            return
        if len(self.trail) >= 2:
            pts = [(int(tx - cam_x), int(ty - cam_y)) for tx, ty in self.trail]
            c_cfg = TRAILS_CONFIG.get(self.trail_id, {}).get("color")
            for i in range(1, len(pts)):
                tc = GOLD if (self.overdrive_timer > 0 or self.evo_lv >= 3) else ((CYAN, GREEN, YELLOW, ORANGE, MAGENTA, PURPLE)[i % 6] if c_cfg == "rainbow" else (c_cfg or self.team_color))
                pygame.draw.line(surface, tc, pts[i - 1], pts[i], max(1, int(4 * (i / len(pts)))))
        cache = self.rot_fl if self.hit_flash > 0 else self.rot_hi
        rot = cache[int(round(self.angle / float(ROT_STEP)) * ROT_STEP) % 360]
        rad, rad_p = math.radians(self.angle), math.radians(self.angle + 90)
        for px, py in get_wrapped_positions(self.x, self.y, 46, arena_mode):
            sx, sy = px - cam_x, py - cam_y
            ix, iy = int(sx), int(sy)
            if self.overdrive_timer > 0 or self.evo_lv >= 3:
                ug = _get_glow(GOLD, self.radius + 14, max_alpha=96 if self.overdrive_timer > 0 else 64)
                surface.blit(ug, (ix - ug.get_width() // 2, iy - ug.get_height() // 2))
            if getattr(self, "elite_tag", None):
                eg = _get_glow(GOLD, self.radius + 10, max_alpha=64)
                surface.blit(eg, (ix - eg.get_width() // 2, iy - eg.get_height() // 2))
                br = self.radius + 10
                for sx_b, sy_b in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                    cx_b, cy_b = ix + sx_b * br, iy + sy_b * br
                    pygame.draw.line(surface, GOLD, (cx_b, cy_b), (cx_b - sx_b * 8, cy_b), 2)
                    pygame.draw.line(surface, GOLD, (cx_b, cy_b), (cx_b, cy_b - sy_b * 8), 2)
            if self.thrusting:
                for bo, so, sz, tcol in self.thrusters:
                    nx, ny = sx + math.cos(rad) * bo + math.cos(rad_p) * so, sy - math.sin(rad) * bo - math.sin(rad_p) * so
                    fl = random.randint(11, 19) + sz + (5 if self.overdrive_timer > 0 else 0)
                    pygame.draw.polygon(surface, GOLD if self.overdrive_timer > 0 else tcol,
                                        [(int(nx - math.cos(rad) * fl), int(ny + math.sin(rad) * fl)),
                                         (int(nx + math.cos(rad_p) * sz), int(ny - math.sin(rad_p) * sz)),
                                         (int(nx - math.cos(rad_p) * sz), int(ny + math.sin(rad_p) * sz))])
            if self.invuln_timer == 0 or self.hit_flash > 0 or (self.invuln_timer // 2) % 2 == 1:
                surface.blit(rot, rot.get_rect(center=(ix, iy)).topleft)
            if self.reflect_timer > 0:
                rg = _get_glow(GREEN, self.radius + 14, max_alpha=96)
                surface.blit(rg, (ix - rg.get_width() // 2, iy - rg.get_height() // 2))
                sr = self.radius + 8
                ba = pygame.time.get_ticks() * 0.006
                for k in range(4):
                    pygame.draw.arc(surface, GREEN, (ix - sr, iy - sr, sr * 2, sr * 2), ba + k * 1.57, ba + k * 1.57 + 0.72, 2)
            elif self.shield_flash > 0 and self.shield > 0:
                flare = self._sh_flare
                if flare is None:
                    flare = self._sh_flare = _get_glow(getattr(self, "team_color", CYAN if is_blue_side(self.side) else ORANGE), self.radius + 14, max_alpha=96)
                surface.blit(flare, (ix - flare.get_width() // 2, iy - flare.get_height() // 2))
        if self.drone:
            self.drone.draw(surface, cam_x, cam_y)


class BossShip(Spaceship):
    def __init__(self, ship_assets, wave_num, boss_key=None, vfx_assets=None, proj_assets=None):
        avail = [k for k in BOSS_KEYS if k in ship_assets] or [BOSS_ASSET_KEY if BOSS_ASSET_KEY in ship_assets else next(iter(ship_assets))]
        key = boss_key if (boss_key in ship_assets) else avail[(max(0, wave_num // 5 - 1)) % len(avail)]
        super().__init__(ship_assets, ARENA_W // 2, 155, key, "right", vfx_assets=vfx_assets, proj_assets=proj_assets)
        titles = {"ship_overlord.png": "OMEGA OVERLORD", "boss_leviathan.png": "ABYSSAL LEVIATHAN", "boss_void_emperor.png": "VOID EMPEROR"}
        self.name = f"{titles.get(key, 'OVERLORD')} MK-{max(1, wave_num // 5)}"
        self.max_hp, self.max_shield = float(320 + wave_num * 55), float(130 + wave_num * 24)
        self.health, self.shield, self.radius, self.team_color = self.max_hp, self.max_shield, 54, RED
        self.turret_l_hp, self.turret_r_hp = 90.0 + wave_num * 10, 90.0 + wave_num * 10
        self.phase_timer, self.spiral_ang, self.boss_phase, self.stagger_timer, self.stagger_cd = 0, 0.0, 1, 0, 0
        self.telegraph_timer, self.telegraph_angle, self.telegraph_cd = 0, self.angle, 210
        self.boss_rot_hi, self.boss_rot_fl = _boss_rots(self.high_img, self.flash_img)
        self._boss_flare = _get_glow(RED, 74, max_alpha=96)

    def turret_world_pos(self, which):
        rad = math.radians(self.angle)
        rad_p = math.radians(self.angle + 90)
        so = -42.0 if which == "l" else 42.0
        return (self.x + math.cos(rad) * 6.0 + math.cos(rad_p) * so,
                self.y - math.sin(rad) * 6.0 - math.sin(rad_p) * so)

    def take_damage(self, amount, fx, sfx, source_ship=None, grant_invuln=True, is_crit=False, show_text=True):
        if self.turret_l_hp > 0 and random.random() < 0.35:
            self.turret_l_hp = max(0.0, self.turret_l_hp - amount)
            if self.turret_l_hp == 0:
                tx, ty = self.turret_world_pos("l")
                fx.add_explosion_sprite(tx, ty, 120)
                fx.add_text(tx, ty - 25, "LEFT TURRET BROKEN!", GOLD)
                sfx.play("explosion")
        elif self.turret_r_hp > 0 and random.random() < 0.35:
            self.turret_r_hp = max(0.0, self.turret_r_hp - amount)
            if self.turret_r_hp == 0:
                tx, ty = self.turret_world_pos("r")
                fx.add_explosion_sprite(tx, ty, 120)
                fx.add_text(tx, ty - 25, "RIGHT TURRET BROKEN!", GOLD)
                sfx.play("explosion")
        had_sh = self.shield > 0
        if self.stagger_timer > 0: amount *= 2.0; is_crit = True
        res = super().take_damage(amount, fx, sfx, source_ship, grant_invuln, is_crit, show_text)
        if had_sh and self.shield <= 0 and self.health > 0 and self.stagger_timer <= 0 and self.stagger_cd <= 0:
            self.stagger_timer = 150; self.stagger_cd = 540; fx.trigger_shake(12, 3); fx.add_shockwave(self.x, self.y, GOLD, 190); fx.add_text(self.x, self.y - 54, "STAGGERED! 2X DMG!", GOLD); sfx.play("shield_break")
        return res

    def update_boss(self, players, bullets, fx, sfx, arena_mode="walls"):
        if self.stagger_cd > 0: self.stagger_cd -= 1
        if self.stagger_timer > 0:
            self.stagger_timer -= 1
            self.telegraph_timer = 0
            return
        hp_pct = self.health / max(1.0, self.max_hp)
        if hp_pct <= 0.30 and self.boss_phase < 3:
            self.boss_phase = 3
            self.shield = min(self.max_shield, self.shield + 65)
            fx.add_shockwave(self.x, self.y, RED, 190)
            fx.add_text(self.x, self.y - 44, "PHASE 3: OVERLORD FURY!", RED)
            sfx.play("boss")
        elif hp_pct <= 0.65 and self.boss_phase < 2:
            self.boss_phase = 2
            fx.add_shockwave(self.x, self.y, ORANGE, 150)
            fx.add_text(self.x, self.y - 44, "PHASE 2: OVERCLOCK!", ORANGE)
            sfx.play("boss")
        slow = 0.5 if self.chrono_timer > 0 else 1.0
        self.phase_timer += 1
        self.spiral_ang = (self.spiral_ang + (14 + self.boss_phase * 4) * slow) % 360
        alive = [p for p in players if p.health > 0 and p.downed_timer == 0]
        if not alive:
            self.telegraph_timer = 0
            return
        target = min(alive, key=lambda p: wrapped_dist(self.x, self.y, p.x, p.y, arena_mode))
        tdx, tdy = wrapped_delta(self.x, self.y, target.x, target.y, arena_mode)
        t_ang = math.degrees(math.atan2(-tdy, tdx)) % 360
        locked_aim = False
        if getattr(self, "telegraph_timer", 0) > 0:
            self.telegraph_timer -= 1
            if self.telegraph_timer > 18:
                t_diff = (t_ang - self.telegraph_angle + 180) % 360 - 180
                self.telegraph_angle = (self.telegraph_angle + max(-0.45 * slow, min(0.45 * slow, t_diff))) % 360
            self.angle = self.telegraph_angle
            if self.telegraph_timer == 0:
                rad_b = math.radians(self.telegraph_angle)
                _emit_wrapped_beam(fx, self.x, self.y, rad_b, 1150, RED, 20, 16, arena_mode)
                for pl in alive:
                    pdx, pdy = wrapped_delta(self.x, self.y, pl.x, pl.y, arena_mode)
                    if 0 < pdx * math.cos(rad_b) - pdy * math.sin(rad_b) < 1150 and abs(pdx * math.sin(rad_b) + pdy * math.cos(rad_b)) < 26 + pl.radius:
                        pl.take_damage(24.0, fx, sfx, self, False, True)
                fx.trigger_shake(10, 2)
                sfx.play("beam", min_gap=0.1)
                self.telegraph_cd = 240 if self.boss_phase < 3 else 185
            if self.telegraph_timer <= 18:
                locked_aim = True
        else:
            if getattr(self, "telegraph_cd", 0) > 0:
                self.telegraph_cd -= 1
            if getattr(self, "telegraph_cd", 0) <= 0:
                self.telegraph_timer = 52 if self.boss_phase < 3 else 42
                self.telegraph_angle = t_ang
                sfx.play("boss", min_gap=0.5)
        if not locked_aim:
            diff = (t_ang - self.angle + 180) % 360 - 180
            self.angle = (self.angle + max(-2.8 * slow, min(2.8 * slow, diff))) % 360
            self.x = max(100, min(ARENA_W - 100, self.x + math.sin(self.phase_timer * 0.025) * 2.8 * slow))
            self.y = max(135, min(240, self.y + math.cos(self.phase_timer * 0.03) * 1.4 * slow))
        for attr in ("cooldown", "hit_flash", "invuln_timer", "jam_timer", "chrono_timer", "shield_flash"):
            v = getattr(self, attr)
            if v > 0:
                setattr(self, attr, v - 1)
        if self.shield < self.max_shield and self.stagger_cd < 300:
            self.shield = min(self.max_shield, self.shield + 0.08)
        if locked_aim:
            return
        turrets_alive = (1 if self.turret_l_hp > 0 else 0) + (1 if self.turret_r_hp > 0 else 0)
        j_m = 1.5 if self.jam_timer > 0 else 1.0
        if self.phase_timer % max(12, int((22 - self.boss_phase * 3) * j_m / slow)) == 0:
            spread = (-22, -11, 0, 11, 22) if (self.boss_phase >= 2 and turrets_alive > 0) else (-14, 0, 14)
            for off in spread:
                rad = math.radians(self.angle + off)
                bullets.append({"x": self.x + math.cos(rad) * 46, "y": self.y - math.sin(rad) * 46, "vx": math.cos(rad) * 10.2 * slow,
                                "vy": -math.sin(rad) * 10.2 * slow, "angle": self.angle + off, "life": 75, "damage": 11.0,
                                "radius": 5.0, "side": "right", "owner": self, "color": RED, "shape": "orb", "crit": False, "bounce": 0})
            sfx.play("laser")
        if turrets_alive > 0 and self.phase_timer % (75 if self.boss_phase == 3 else 105) == 0:
            fx.add_shockwave(self.x, self.y, MAGENTA, 120)
            for a in range(0, 360, 30 if turrets_alive == 2 else 45):
                rad = math.radians(a + self.spiral_ang)
                bullets.append({"x": self.x + math.cos(rad) * 42, "y": self.y - math.sin(rad) * 42, "vx": math.cos(rad) * 7.8 * slow,
                                "vy": -math.sin(rad) * 7.8 * slow, "angle": a + self.spiral_ang, "life": 88, "damage": 9.5,
                                "radius": 4.4, "side": "right", "owner": self, "color": MAGENTA, "shape": "tri", "crit": False, "bounce": 0})
            sfx.play("heavy")
        elif turrets_alive == 0 and self.boss_phase >= 2 and self.phase_timer % 90 == 0:
            fx.add_shockwave(self.x, self.y, GOLD, 145)
            for a in range(0, 360, 36):
                rad = math.radians(a + self.spiral_ang)
                bullets.append({"x": self.x + math.cos(rad) * 38, "y": self.y - math.sin(rad) * 38, "vx": math.cos(rad) * 9.0 * slow,
                                "vy": -math.sin(rad) * 9.0 * slow, "angle": a + self.spiral_ang, "life": 84, "damage": 11.5,
                                "radius": 4.8, "side": "right", "owner": self, "color": GOLD, "shape": "orb", "crit": False, "bounce": 0})
            sfx.play("boss")

    def draw(self, surface, arena_mode, cam_x=0, cam_y=0):
        ang = int(round(self.angle / float(ROT_STEP)) * ROT_STEP) % 360
        rot = self.boss_rot_fl[ang] if self.hit_flash > 0 else self.boss_rot_hi[ang]
        tlx, tly = self.turret_world_pos("l")
        trx, try_ = self.turret_world_pos("r")
        dx_l, dy_l = tlx - self.x, tly - self.y
        dx_r, dy_r = trx - self.x, try_ - self.y
        pcol = GOLD if self.boss_phase == 3 else (ORANGE if self.boss_phase == 2 else RED)
        pglow = _get_glow(pcol, 68, max_alpha=64 if self.boss_phase == 1 else 96)
        for px, py in get_wrapped_positions(self.x, self.y, 64, arena_mode):
            sx, sy = int(px - cam_x), int(py - cam_y)
            surface.blit(pglow, (sx - pglow.get_width() // 2, sy - pglow.get_height() // 2))
            surface.blit(rot, rot.get_rect(center=(sx, sy)).topleft)
            if self.shield_flash > 0 and self.shield > 0:
                surface.blit(self._boss_flare, (sx - self._boss_flare.get_width() // 2, sy - self._boss_flare.get_height() // 2))
            tg_t = int(getattr(self, "telegraph_timer", 0))
            if tg_t > 0:
                prog = max(0.0, min(1.0, 1.0 - tg_t / 52.0))
                tcol = (255, 210, 210) if tg_t <= 12 else (RED if tg_t <= 26 else ORANGE)
                rad_t = math.radians(getattr(self, "telegraph_angle", self.angle))
                ux, uy = math.cos(rad_t), -math.sin(rad_t)
                mx, my = int(sx + ux * 36), int(sy + uy * 36)
                mg = _get_glow(tcol, int(12 + 12 * prog), max_alpha=int(120 + 96 * prog))
                surface.blit(mg, (mx - mg.get_width() // 2, my - mg.get_height() // 2))
                if tg_t > 12 or (tg_t // 2) % 2 == 0:
                    ex_w, ey_w = px + ux * 1150, py + uy * 1150
                    ex, ey = int(ex_w - cam_x), int(ey_w - cam_y)
                    lw = 2 if tg_t <= 20 else 1
                    pygame.draw.line(surface, tcol, (mx, my), (ex, ey), lw)
                    if arena_mode == "warp":
                        w_ox = -ARENA_W if ex_w > ARENA_W else (ARENA_W if ex_w < 0 else 0)
                        w_oy = -ARENA_H if ey_w > ARENA_H else (ARENA_H if ey_w < 0 else 0)
                        if w_ox or w_oy:
                            pygame.draw.line(surface, tcol, (mx + w_ox, my + w_oy), (ex + w_ox, ey + w_oy), lw)
                    tx_w, ty_w = px + ux * 420, py + uy * 420
                    tx_r = int((tx_w % ARENA_W if arena_mode == "warp" else tx_w) - cam_x)
                    ty_r = int((ty_w % ARENA_H if arena_mode == "warp" else ty_w) - cam_y)
                    pygame.draw.polygon(surface, tcol, [(tx_r, ty_r - 9), (tx_r + 9, ty_r), (tx_r, ty_r + 9), (tx_r - 9, ty_r)], 1)
            if self.stagger_timer > 0:
                for sx_b, sy_b in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                    cx_b, cy_b = sx + sx_b * 60, sy + sy_b * 60
                    pygame.draw.line(surface, GOLD, (cx_b, cy_b), (cx_b - sx_b * 16, cy_b), 3)
                    pygame.draw.line(surface, GOLD, (cx_b, cy_b), (cx_b, cy_b - sy_b * 16), 3)
            for ox, oy, thp in ((dx_l, dy_l, self.turret_l_hp), (dx_r, dy_r, self.turret_r_hp)):
                if thp > 0:
                    tx, ty = int(sx + ox), int(sy + oy)
                    tg = _get_glow(ORANGE, 10, max_alpha=128)
                    surface.blit(tg, (tx - tg.get_width() // 2, ty - tg.get_height() // 2))
                    pygame.draw.polygon(surface, ORANGE, [(tx, ty - 6), (tx + 6, ty), (tx, ty + 6), (tx - 6, ty)], 2)
