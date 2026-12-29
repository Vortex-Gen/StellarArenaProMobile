#!/usr/bin/env bash
set -euo pipefail

if [[ ! -f "main.py" || ! -f "config.py" ]]; then
  echo "[ERROR] Run this script from the repository root (main.py and config.py missing)."
  exit 1
fi

if compgen -G ".backups/deep_upgrade_p2a_*" >/dev/null 2>&1; then
  echo "[WARN] Prior P2A backup found in .backups/. Creating fresh snapshot; earlier backup preserves pre-P2A state."
fi

TS="$(date +%Y%m%d_%H%M%S)"
BKP_DIR=".backups/deep_upgrade_p2a_${TS}"
mkdir -p "$BKP_DIR"

TARGETS=(
  "entities.py"
  "main.py"
  "ai.py"
  "lifecycle.py"
  "match_deep.py"
  "match_combat.py"
  "match_helpers.py"
)

for f in "${TARGETS[@]}"; do
  if [[ ! -f "$f" ]]; then
    echo "[ERROR] Missing target file: $f"
    exit 1
  fi
  cp -p "$f" "${BKP_DIR}/$(basename "$f")"
done
echo "[BACKUP] Saved ${#TARGETS[@]} files to ${BKP_DIR}"

rollback() {
  echo "[ROLLBACK] Restoring files from ${BKP_DIR}..."
  for f in "${TARGETS[@]}"; do
    if [[ -f "${BKP_DIR}/$(basename "$f")" ]]; then
      cp -p "${BKP_DIR}/$(basename "$f")" "$f"
    fi
  done
  echo "[ROLLBACK] Done. Alternatively run: git checkout -- ."
}
trap 'rollback' ERR

python3 - << 'PYEOF'
from pathlib import Path

def replace_exact(path_str, old, new, marker):
    p = Path(path_str)
    src = p.read_text(encoding="utf-8")
    if marker in src:
        print(f"[SKIP] {path_str}: marker present ({marker[:36]})")
        return
    cnt = src.count(old)
    assert cnt == 1, f"{path_str}: expected 1 anchor match for {marker[:36]}, found {cnt}"
    p.write_text(src.replace(old, new, 1), encoding="utf-8")
    print(f"[PATCH] {path_str}: updated ({marker[:36]})")

OLD_ENT_HDR = r'''_BOSS_ROT_CACHE = {}'''
NEW_ENT_HDR = r'''_BOSS_ROT_CACHE = {}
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
            fx.add_beam(x0 + wx, y0 + wy, x1 + wx, y1 + wy, col, width, life)'''

replace_exact("entities.py", OLD_ENT_HDR, NEW_ENT_HDR, "def is_blue_side(")

replace_exact(
    "entities.py",
    r'''        self.angle = 0.0 if side in ("left", "p1", "p3") else 180.0''',
    r'''        self.angle = 0.0 if is_blue_side(side) else 180.0''',
    "0.0 if is_blue_side(side)",
)

OLD_ULT = r'''    def activate_ultimate(self, bullets, missiles, enemies, fx, sfx, arena_mode):
        if not self.ult_ready:
            return False
        self.ult_ready, self.overdrive_charge, self.overdrive_timer = False, 0.0, 300
        self.invuln_timer = max(self.invuln_timer, 24)
        sfx.play("ult")
        fx.trigger_shake(12, 4)
        fx.add_shockwave(self.x, self.y, GOLD, 180)
        rad = math.radians(self.angle)
        if self.ult_type == "orbital_beam":
            fx.add_beam(self.x, self.y, self.x + math.cos(rad) * 1200, self.y - math.sin(rad) * 1200, GOLD, 24, 16)
            for en in (enemies or ()):
                if en.health > 0:
                    dx, dy = wrapped_delta(self.x, self.y, en.x, en.y, arena_mode)
                    if 0 < dx * math.cos(rad) - dy * math.sin(rad) < 1200 and abs(dx * math.sin(rad) + dy * math.cos(rad)) < 38 + en.radius:
                        en.take_damage(78, fx, sfx, self, False, True)
                        fx.add_explosion_sprite(en.x, en.y, 130)
            fx.add_text(self.x, self.y - 34, "ORBITAL BEAM!", GOLD)'''

NEW_ULT = r'''    def activate_ultimate(self, bullets, missiles, enemies, fx, sfx, arena_mode, asteroids=None):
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
            fx.add_text(self.x, self.y - 34, "ORBITAL BEAM!", GOLD)'''

replace_exact("entities.py", OLD_ULT, NEW_ULT, "asteroids=None):\n        if not self.ult_ready:")

OLD_AB_END = r'''        else:
            self.overdrive_timer = max(self.overdrive_timer, 140)
            self.vx += math.cos(rad) * 10.0; self.vy -= math.sin(rad) * 10.0
            for off in (-150, -170, 170, 150):
                self._spawn_bullet(bullets, self.angle + off, 0.85, 9.0, 4.5, 10, 0, "orb", ORANGE)'''

NEW_AB_END = r'''        else:
            self.overdrive_timer = max(self.overdrive_timer, 140)
            self.vx += math.cos(rad) * 10.0; self.vy -= math.sin(rad) * 10.0
            for off in (-150, -170, 170, 150):
                self._spawn_bullet(bullets, self.angle + off, 0.85, 9.0, 4.5, 10, 0, "orb", ORANGE)
        if "hellfire" in getattr(self, "synergies", ()) and missiles is not None:
            valid_hf = [e for e in (enemies or ()) if e.health > 0 and getattr(e, "downed_timer", 0) == 0]
            tgt_hf = min(valid_hf, key=lambda e: wrapped_dist(self.x, self.y, e.x, e.y, arena_mode)) if valid_hf else None
            for off in (-18, 18):
                missiles.append(HomingMissile(self.x, self.y, (self.angle + off) % 360, self.side, tgt_hf, ORANGE, self, 16.0, True, self.proj_assets))
            sfx.play("missile", min_gap=0.06)'''

replace_exact("entities.py", OLD_AB_END, NEW_AB_END, 'if "hellfire" in getattr(self, "synergies"')

replace_exact(
    "entities.py",
    r'''        missiles.append(HomingMissile(mx, my, self.angle, self.side, tgt, YELLOW if self.side == "left" else ORANGE, self, 25.0, False, self.proj_assets))''',
    r'''        missiles.append(HomingMissile(mx, my, self.angle, self.side, tgt, YELLOW if is_blue_side(self.side) else ORANGE, self, 25.0, False, self.proj_assets))''',
    'YELLOW if is_blue_side(self.side)',
)

replace_exact(
    "entities.py",
    r'''        b_col = GOLD if (is_crit or self.overdrive_timer > 0) else (custom_col or (self.bullet_color if self.side == "left" else self.team_color))''',
    r'''        b_col = GOLD if (is_crit or self.overdrive_timer > 0) else (custom_col or (self.bullet_color if is_blue_side(self.side) else self.team_color))''',
    'self.bullet_color if is_blue_side(self.side)',
)

OLD_SHOOT_HEAD = r'''    def shoot(self, bullets, fx, sfx, enemies=None, missiles=None, arena_mode="walls"):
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
                fx.add_lightning(mx, my, hit.x, hit.y, GOLD if ic else CYAN, 8)
                hit.take_damage(15.0 * dm, fx, sfx, self, False, ic)
                nxt = min((e for e in valid if e is not hit), key=lambda e: wrapped_dist(hit.x, hit.y, e.x, e.y, arena_mode), default=None)
                if nxt and wrapped_dist(hit.x, hit.y, nxt.x, nxt.y, arena_mode) < 220:
                    fx.add_lightning(hit.x, hit.y, nxt.x, nxt.y, GOLD, 8)
                    nxt.take_damage(9.5 * dm, fx, sfx, self, False, ic)
            else:
                fx.add_lightning(mx, my, mx + math.cos(rad) * 260, my - math.sin(rad) * 260, CYAN, 6)
            sfx.play("chain")
            cd = 13
        elif wm == "beam":
            mx, my = self._hardpoint_pos(34, 0)
            rad = math.radians(self.angle)
            fx.add_beam(mx, my, mx + math.cos(rad) * 620, my - math.sin(rad) * 620, GOLD if self.overdrive_timer > 0 else CYAN, 9, 5)
            for en in (enemies or ()):
                if en.health > 0:
                    dx, dy = wrapped_delta(mx, my, en.x, en.y, arena_mode)
                    if 0 < dx * math.cos(rad) - dy * math.sin(rad) < 620 and abs(dx * math.sin(rad) + dy * math.cos(rad)) < 14 + en.radius:
                        dm, ic = self._dmg_mult(); en.take_damage(10.5 * dm, fx, sfx, self, False, ic)
            sfx.play("beam", min_gap=0.08)
            cd = 7'''

NEW_SHOOT_HEAD = r'''    def shoot(self, bullets, fx, sfx, enemies=None, missiles=None, arena_mode="walls", asteroids=None):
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
            cd = 7'''

replace_exact("entities.py", OLD_SHOOT_HEAD, NEW_SHOOT_HEAD, "_emit_wrapped_beam(fx, mx, my, rad, 620")

OLD_BOSS_UPD = r'''    def update_boss(self, players, bullets, fx, sfx):
        if self.stagger_cd > 0: self.stagger_cd -= 1
        if self.stagger_timer > 0: self.stagger_timer -= 1; return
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
            return
        target = min(alive, key=lambda p: math.hypot(p.x - self.x, p.y - self.y))
        diff = (math.degrees(math.atan2(-(target.y - self.y), target.x - self.x)) % 360 - self.angle + 180) % 360 - 180
        self.angle = (self.angle + max(-2.8 * slow, min(2.8 * slow, diff))) % 360
        self.x = max(100, min(ARENA_W - 100, self.x + math.sin(self.phase_timer * 0.025) * 2.8 * slow))
        self.y = max(135, min(240, self.y + math.cos(self.phase_timer * 0.03) * 1.4 * slow))
        for attr in ("cooldown", "hit_flash", "invuln_timer", "jam_timer", "chrono_timer"):
            v = getattr(self, attr)
            if v > 0:
                setattr(self, attr, v - 1)
        if self.shield < self.max_shield and self.stagger_cd < 300:
            self.shield = min(self.max_shield, self.shield + 0.08)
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
        if self.phase_timer % (75 if self.boss_phase == 3 else 105) == 0 and turrets_alive > 0:
            fx.add_shockwave(self.x, self.y, MAGENTA, 120)
            for a in range(0, 360, 30 if turrets_alive == 2 else 45):
                rad = math.radians(a + self.spiral_ang)
                bullets.append({"x": self.x + math.cos(rad) * 42, "y": self.y - math.sin(rad) * 42, "vx": math.cos(rad) * 7.8 * slow,
                                "vy": -math.sin(rad) * 7.8 * slow, "angle": a + self.spiral_ang, "life": 88, "damage": 9.5,
                                "radius": 4.4, "side": "right", "owner": self, "color": MAGENTA, "shape": "tri", "crit": False, "bounce": 0})
            sfx.play("heavy")'''

NEW_BOSS_UPD = r'''    def update_boss(self, players, bullets, fx, sfx, arena_mode="walls"):
        if self.stagger_cd > 0: self.stagger_cd -= 1
        if self.stagger_timer > 0: self.stagger_timer -= 1; return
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
            return
        target = min(alive, key=lambda p: wrapped_dist(self.x, self.y, p.x, p.y, arena_mode))
        tdx, tdy = wrapped_delta(self.x, self.y, target.x, target.y, arena_mode)
        diff = (math.degrees(math.atan2(-tdy, tdx)) % 360 - self.angle + 180) % 360 - 180
        self.angle = (self.angle + max(-2.8 * slow, min(2.8 * slow, diff))) % 360
        self.x = max(100, min(ARENA_W - 100, self.x + math.sin(self.phase_timer * 0.025) * 2.8 * slow))
        self.y = max(135, min(240, self.y + math.cos(self.phase_timer * 0.03) * 1.4 * slow))
        for attr in ("cooldown", "hit_flash", "invuln_timer", "jam_timer", "chrono_timer"):
            v = getattr(self, attr)
            if v > 0:
                setattr(self, attr, v - 1)
        if self.shield < self.max_shield and self.stagger_cd < 300:
            self.shield = min(self.max_shield, self.shield + 0.08)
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
            sfx.play("boss")'''

replace_exact("entities.py", OLD_BOSS_UPD, NEW_BOSS_UPD, "elif turrets_alive == 0 and self.boss_phase >= 2")

replace_exact(
    "ai.py",
    r'''        ship.shoot(bullets, fx, sfx, [target], missiles, arena_mode)''',
    r'''        ship.shoot(bullets, fx, sfx, [target], missiles, arena_mode, asteroids=asteroids)''',
    "asteroids=asteroids)",
)

OLD_CONSENT_EV = r'''        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport) or is_back_event(ev):
                return False
            if ev.type == pygame.FINGERUP:
                clicked = viewport.norm_to_logical(ev.x, ev.y)
            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked = viewport.screen_to_logical(*ev.pos)'''

NEW_CONSENT_EV = r'''        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport) or is_back_event(ev):
                return False
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and (viewport.sdl_scaled or not getattr(ev, "touch", False)):
                clicked = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP and not viewport.sdl_scaled:
                clicked = viewport.norm_to_logical(ev.x, ev.y)'''

replace_exact("lifecycle.py", OLD_CONSENT_EV, NEW_CONSENT_EV, "viewport.sdl_scaled or not getattr")

OLD_MATCH_DEEP = r'''from config import ARENA_W, ARENA_H, WIDTH, BOSS_KEYS, CYAN, GOLD, GREEN, MAGENTA, ORANGE, RED, WHITE
from entities import Spaceship
from entities_world import PowerUp, HomingMissile'''

NEW_MATCH_DEEP = r'''from config import ARENA_W, ARENA_H, WIDTH, BOSS_KEYS, CYAN, GOLD, GREEN, MAGENTA, ORANGE, RED, WHITE
from entities import Spaceship
from entities_world import PowerUp'''

replace_exact("match_deep.py", OLD_MATCH_DEEP, NEW_MATCH_DEEP, "from entities_world import PowerUp\n")

OLD_DEEP_STEP = r'''def step_deep_combat(me_ship, enemies, missiles, fx, sfx, db, allow_meta, arena_mode):
    if "hellfire" in getattr(me_ship, "synergies", ()):
        acd = getattr(me_ship, "ability_cd", 0)
        if acd >= max(1, me_ship.ability_max_cd - 4) and not getattr(me_ship, "_hf_fired", False):
            me_ship._hf_fired = True; valid = [e for e in enemies if e.health > 0]
            tgt = min(valid, key=lambda e: math.hypot(e.x - me_ship.x, e.y - me_ship.y)) if valid else None
            for off in (-18, 18): missiles.append(HomingMissile(me_ship.x, me_ship.y, (me_ship.angle + off) % 360, me_ship.side, tgt, ORANGE, me_ship, 16.0, True, getattr(me_ship, "proj_assets", None)))
        elif acd < max(1, me_ship.ability_max_cd - 6): me_ship._hf_fired = False
    for en in enemies[:]:
        bt = getattr(en, "bounty_timer", 0)
        if bt > 0 and en.health > 0:
            en.bounty_timer = bt - 1
            if en.bounty_timer <= 0:
                fx.add_shockwave(en.x, en.y, CYAN, 100)
                fx.add_text(en.x, en.y - 26, "BOUNTY WARPED!", RED)
                enemies.remove(en)
        elif en.health <= 0 and getattr(en, "elite_tag", None) == "BOUNTY" and not getattr(en, "_bounty_paid", False):
            en._bounty_paid = True
            if allow_meta:
                db["shards"] = db.get("shards", 0) + 150
                db["gems"] = db.get("gems", 0) + 3
                fx.add_text(en.x, en.y - 46, "+150 SH & +3 CORES!", GOLD)'''

NEW_DEEP_STEP = r'''def grant_bounty_reward(en, fx, db, allow_meta):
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
            grant_bounty_reward(en, fx, db, allow_meta)'''

replace_exact("match_deep.py", OLD_DEEP_STEP, NEW_DEEP_STEP, "def grant_bounty_reward(")

OLD_MC_HDR = r'''import math
import random
import pygame'''

NEW_MC_HDR = r'''import math
import random
import time
import pygame'''

replace_exact("match_combat.py", OLD_MC_HDR, NEW_MC_HDR, "import time\nimport pygame")

OLD_MC_AST = r'''def step_bullets_and_missiles(bullets, missiles, all_ships, asteroids, assets, fx, sfx, db, allow_meta,
                              is_lan_host, lan_sess, haptics_on, p1_ref, p2_ref, arena_mode, on_shard_cb):
    for b in bullets[:]:'''

NEW_MC_AST = r'''def _destroy_asteroid(ast, asteroids, assets, fx, sfx, db, allow_meta, is_lan_host, lan_sess, on_shard_cb, p1_ref):
    if ast not in asteroids:
        return
    asteroids.remove(ast)
    fx.add_explosion_sprite(ast.x, ast.y, 115 if ast.size_tier == "large" else 76)
    fx.add_particles(ast.x, ast.y, GRAY, 12, (1.5, 5))
    sfx.play("explosion")
    fx.spawn_orbs(ast.x, ast.y, 1, 0)
    if is_lan_host:
        emit_lan_fx(lan_sess, {"t": "exp", "x": round(ast.x, 1), "y": round(ast.y, 1), "c": list(GRAY), "r": 50, "sh": 4})
    hitter = getattr(ast, "_last_hitter", None)
    credit_ok = hitter is None or hitter is p1_ref or (p1_ref and getattr(hitter, "side", None) == p1_ref.side)
    if allow_meta and credit_ok:
        db["asteroids_destroyed"] = db.get("asteroids_destroyed", 0) + 1
        advance_daily_mission(db, "asteroids", 1)
        on_shard_cb(SHARD_REWARDS["asteroid"])
        if db["asteroids_destroyed"] >= 10:
            unlock_achievement(db, "asteroid_miner", fx.add_achievement_toast)
    if ast.size_tier == "large":
        for _ in range(2):
            asteroids.append(AnimatedAsteroid(assets["ast_large"], assets["ast_small"], ast.x, ast.y, "small"))


def step_bullets_and_missiles(bullets, missiles, all_ships, asteroids, assets, fx, sfx, db, allow_meta,
                              is_lan_host, lan_sess, haptics_on, p1_ref, p2_ref, arena_mode, on_shard_cb):
    for ast in asteroids[:]:
        if ast.hp <= 0:
            _destroy_asteroid(ast, asteroids, assets, fx, sfx, db, allow_meta, is_lan_host, lan_sess, on_shard_cb, p1_ref)
    for b in bullets[:]:'''

replace_exact("match_combat.py", OLD_MC_AST, NEW_MC_AST, "def _destroy_asteroid(")

OLD_MC_AST_HIT = r'''            if ast.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                ast.hp -= b["damage"]
                ast.hit_flash = 3
                if b in bullets:
                    bullets.remove(b)
                if ast.hp <= 0:
                    asteroids.remove(ast)
                    fx.add_explosion_sprite(ast.x, ast.y, 115 if ast.size_tier == "large" else 76)
                    fx.add_particles(ast.x, ast.y, GRAY, 12, (1.5, 5))
                    sfx.play("explosion")
                    fx.spawn_orbs(ast.x, ast.y, 1, 0)
                    if is_lan_host:
                        emit_lan_fx(lan_sess, {"t": "exp", "x": round(ast.x, 1), "y": round(ast.y, 1), "c": list(GRAY), "r": 50, "sh": 4})
                    if allow_meta:
                        db["asteroids_destroyed"] = db.get("asteroids_destroyed", 0) + 1
                        advance_daily_mission(db, "asteroids", 1)
                        on_shard_cb(SHARD_REWARDS["asteroid"])
                        if db["asteroids_destroyed"] >= 10:
                            unlock_achievement(db, "asteroid_miner", fx.add_achievement_toast)
                    if ast.size_tier == "large":
                        for _ in range(2):
                            asteroids.append(AnimatedAsteroid(assets["ast_large"], assets["ast_small"], ast.x, ast.y, "small"))
                break'''

NEW_MC_AST_HIT = r'''            if ast.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                ast.hp -= b["damage"]
                ast.hit_flash = 3
                ast._last_hitter = b.get("owner")
                if b in bullets:
                    bullets.remove(b)
                if ast.hp <= 0:
                    _destroy_asteroid(ast, asteroids, assets, fx, sfx, db, allow_meta, is_lan_host, lan_sess, on_shard_cb, p1_ref)
                break'''

replace_exact("match_combat.py", OLD_MC_AST_HIT, NEW_MC_AST_HIT, 'ast._last_hitter = b.get("owner")')

OLD_PACK_AND_DRAW = r'''def pack_lan_state(p1, p2, enemies, bullets, asteroids, missiles, powerups, fx, hazards, wave_num, score, players_map=None):
    def _ps(s):
        return {"x": round(s.x, 1), "y": round(s.y, 1), "a": round(s.angle, 1), "vx": round(s.vx, 2), "vy": round(s.vy, 2),
                "hp": round(s.health, 1), "mhp": round(s.max_hp, 1), "sh": round(s.shield, 1), "msh": round(s.max_shield, 1), "od": s.overdrive_timer,
                "odc": round(s.overdrive_charge, 1), "ur": bool(s.ult_ready), "rf": s.reflect_timer, "msl": s.missiles,
                "acd": s.ability_cd, "thr": s.thrusting, "inv": s.invuln_timer, "hf": s.hit_flash, "dn": s.downed_timer,
                "rp": s.revive_prog, "dmg": int(s.damage_dealt), "dr": 1 if s.drone else 0,
                "da": round(s.drone.orbit_ang, 2) if s.drone else 0, "sd": s.side}

    pmap = players_map or {k: v for k, v in ((1, p1), (2, p2)) if v is not None}
    pl_set = set(pmap.values())
    en_pkt = [{"x": round(e.x, 1), "y": round(e.y, 1), "a": round(e.angle, 1), "hp": round(e.health, 1), "mhp": round(e.max_hp, 1),
               "sh": round(e.shield, 1), "key": e.image_key, "b": 1 if e.__class__.__name__ == "BossShip" else 0,
               "tl": int(getattr(e, "turret_l_hp", 0)), "tr": int(getattr(e, "turret_r_hp", 0)), "hf": e.hit_flash,
               "el": 1 if getattr(e, "elite_tag", None) else 0}
              for e in enemies if e not in pl_set and e.health > 0]
    hz_pkt = {"k": hazards.active_kind, "t": hazards.timer, "p1": list(hazards.pos1), "p2": list(hazards.pos2),
              "fy": hazards.flare_y, "m": hazards.mines} if hazards.active_kind else None
    return {
        "p1": _ps(p1), "p2": _ps(p2) if p2 else None, "pl": {str(k): _ps(v) for k, v in pmap.items()},
        "en": en_pkt, "w": wave_num, "sc": score,
        "b": [{"x": round(b["x"], 1), "y": round(b["y"], 1), "vx": round(b["vx"], 1), "vy": round(b["vy"], 1),
               "shape": b.get("shape", "bolt"), "angle": round(b.get("angle", 0.0), 1), "radius": b["radius"], "color": list(b["color"])} for b in bullets[:88]],
        "ast": [{"x": round(a.x, 1), "y": round(a.y, 1), "r": int(a.radius), "t": 1 if a.size_tier == "large" else 0, "f": int(a.frame_idx)} for a in asteroids[:8]],
        "msl": [{"x": round(m.x, 1), "y": round(m.y, 1), "a": round(m.angle, 1), "c": list(m.color)} for m in missiles[:12]],
        "pu": [{"x": round(p.x, 1), "y": round(p.y, 1), "k": p.kind, "l": int(p.life)} for p in powerups[:5]],
        "orbs": [[round(o[0], 1), round(o[1], 1), "s" if o[4] == "shard" else "e"] for o in fx.orbs[:32]],
        "hz": hz_pkt,
    }


def draw_lan_enemies(surface, ships_assets, en_snap, arena_mode):
    for e in en_snap:
        key = e.get("key") or "ship_first.png"
        if key not in ships_assets:
            key = next(iter(ships_assets))
        pack = ensure_ship_rot_cache(ships_assets[key])
        ang = int(round(float(e["a"]) / float(ROT_STEP)) * ROT_STEP) % 360
        is_b = bool(e.get("b"))
        if is_b:
            ck = (key, ang, 1 if e.get("hf", 0) > 0 else 0)
            rot = _LAN_BOSS_ROT.get(ck)
            if rot is None:
                if len(_LAN_BOSS_ROT) > 120:
                    _LAN_BOSS_ROT.clear()
                rot = pygame.transform.rotozoom(pack[1] if e.get("hf", 0) > 0 else pack[0], ang - 90, 0.66)
                _LAN_BOSS_ROT[ck] = rot
        else:
            rot = (pack[5] if e.get("hf", 0) > 0 else pack[4])[ang]
        sx, sy = int(e["x"]), int(e["y"])
        surface.blit(rot, rot.get_rect(center=(sx, sy)).topleft)
        if e.get("el"):
            pygame.draw.circle(surface, GOLD, (sx, sy), 38, 2)
        if is_b:
            pygame.draw.circle(surface, RED, (sx, sy), 60, 2)
            if e.get("tl", 0) > 0:
                pygame.draw.circle(surface, ORANGE, (sx - 42, sy), 7, 2)
            if e.get("tr", 0) > 0:
                pygame.draw.circle(surface, ORANGE, (sx + 42, sy), 7, 2)
        else:
            hp_r = max(0.0, e["hp"] / max(1.0, e["mhp"]))
            pygame.draw.rect(surface, (30, 14, 22), (sx - 22, sy - 34, 44, 5))
            pygame.draw.rect(surface, RED, (sx - 22, sy - 34, int(44 * hp_r), 5))
            sh_v = float(e.get("sh", 0))
            if sh_v > 0: pygame.draw.rect(surface, CYAN, (sx - 22, sy - 28, int(44 * min(1.0, sh_v / max(1.0, e["mhp"] * 0.6))), 3))'''

NEW_PACK_AND_DRAW = r'''def pack_lan_state(p1, p2, enemies, bullets, asteroids, missiles, powerups, fx, hazards, wave_num, score, players_map=None):
    def _ps(s):
        return {
            "x": round(s.x, 1), "y": round(s.y, 1), "a": round(s.angle, 1),
            "vx": round(s.vx, 2), "vy": round(s.vy, 2),
            "hp": round(s.health, 1), "mhp": round(s.max_hp, 1),
            "sh": round(s.shield, 1), "msh": round(s.max_shield, 1),
            "od": s.overdrive_timer, "odc": round(s.overdrive_charge, 1),
            "ur": bool(s.ult_ready), "rf": s.reflect_timer, "msl": s.missiles,
            "acd": s.ability_cd, "amcd": s.ability_max_cd, "dcd": getattr(s, "dash_cd", 0),
            "jm": getattr(s, "jam_timer", 0), "ch": getattr(s, "chrono_timer", 0),
            "fv": getattr(s, "fever_timer", 0), "gz": getattr(s, "graze_count", 0),
            "thr": s.thrusting, "inv": s.invuln_timer, "hf": s.hit_flash,
            "dn": s.downed_timer, "rp": s.revive_prog, "dmg": int(s.damage_dealt),
            "dr": 1 if s.drone else 0, "da": round(s.drone.orbit_ang, 2) if s.drone else 0, "sd": s.side,
        }

    def _pb(b):
        d = {"x": round(b["x"], 1), "y": round(b["y"], 1), "vx": round(b["vx"], 1), "vy": round(b["vy"], 1), "c": list(b["color"])}
        sh = b.get("shape", "bolt")
        if sh != "bolt":
            d["s"] = sh
        if sh in ("rail", "tri", "flak"):
            d["a"] = round(b.get("angle", 0.0), 1)
        r = float(b.get("radius", 4.0))
        if abs(r - 4.0) > 0.2:
            d["r"] = round(r, 1)
        return d

    pmap = players_map or {k: v for k, v in ((1, p1), (2, p2)) if v is not None}
    pl_set = set(pmap.values())
    en_pkt = []
    for e in enemies:
        if e not in pl_set and e.health > 0:
            et = str(getattr(e, "elite_tag", "") or "")
            en_pkt.append({
                "x": round(e.x, 1), "y": round(e.y, 1), "a": round(e.angle, 1),
                "vx": round(e.vx, 2), "vy": round(e.vy, 2),
                "hp": round(e.health, 1), "mhp": round(e.max_hp, 1),
                "sh": round(e.shield, 1), "msh": round(e.max_shield, 1),
                "key": e.image_key, "b": 1 if e.__class__.__name__ == "BossShip" else 0,
                "bp": int(getattr(e, "boss_phase", 1)), "sg": int(getattr(e, "stagger_timer", 0)),
                "jm": int(getattr(e, "jam_timer", 0)), "ch": int(getattr(e, "chrono_timer", 0)),
                "tl": int(getattr(e, "turret_l_hp", 0)), "tr": int(getattr(e, "turret_r_hp", 0)),
                "hf": e.hit_flash, "el": 1 if et else 0, "et": et,
            })
    hz_pkt = {"k": hazards.active_kind, "t": hazards.timer, "p1": list(hazards.pos1), "p2": list(hazards.pos2),
              "fy": hazards.flare_y, "m": hazards.mines} if hazards.active_kind else None
    return {
        "v": 2, "ts": int(time.monotonic() * 1000) & 0xFFFFFF,
        "pl": {str(k): _ps(v) for k, v in pmap.items()},
        "en": en_pkt, "w": wave_num, "sc": score,
        "b": [_pb(b) for b in bullets[:88]],
        "ast": [{"x": round(a.x, 1), "y": round(a.y, 1), "r": int(a.radius), "t": 1 if a.size_tier == "large" else 0, "f": int(a.frame_idx)} for a in asteroids[:8]],
        "msl": [{"x": round(m.x, 1), "y": round(m.y, 1), "a": round(m.angle, 1), "c": list(m.color)} for m in missiles[:12]],
        "pu": [{"x": round(p.x, 1), "y": round(p.y, 1), "k": p.kind, "l": int(p.life)} for p in powerups[:5]],
        "orbs": [[round(o[0], 1), round(o[1], 1), "s" if o[4] == "shard" else "e"] for o in fx.orbs[:32]],
        "hz": hz_pkt,
    }


def draw_lan_enemies(surface, ships_assets, en_snap, arena_mode):
    for e in en_snap:
        key = e.get("key") or "ship_first.png"
        if key not in ships_assets:
            key = next(iter(ships_assets))
        pack = ensure_ship_rot_cache(ships_assets[key])
        ang = int(round(float(e["a"]) / float(ROT_STEP)) * ROT_STEP) % 360
        is_b = bool(e.get("b"))
        if is_b:
            ck = (key, ang, 1 if e.get("hf", 0) > 0 else 0)
            rot = _LAN_BOSS_ROT.get(ck)
            if rot is None:
                if len(_LAN_BOSS_ROT) > 120:
                    _LAN_BOSS_ROT.clear()
                rot = pygame.transform.rotozoom(pack[1] if e.get("hf", 0) > 0 else pack[0], ang - 90, 0.66)
                _LAN_BOSS_ROT[ck] = rot
        else:
            rot = (pack[5] if e.get("hf", 0) > 0 else pack[4])[ang]
        sx, sy = int(e["x"]), int(e["y"])
        surface.blit(rot, rot.get_rect(center=(sx, sy)).topleft)
        if e.get("el") or e.get("et"):
            pygame.draw.circle(surface, GOLD, (sx, sy), 38, 2)
        if is_b:
            bp = int(e.get("bp", 1))
            sg = int(e.get("sg", 0))
            bc = GOLD if sg > 0 else (ORANGE if bp == 2 else RED)
            pygame.draw.circle(surface, bc, (sx, sy), 64 if sg > 0 else 60, 3 if sg > 0 else 2)
            if e.get("tl", 0) > 0:
                pygame.draw.circle(surface, ORANGE, (sx - 42, sy), 7, 2)
            if e.get("tr", 0) > 0:
                pygame.draw.circle(surface, ORANGE, (sx + 42, sy), 7, 2)
        else:
            hp_r = max(0.0, e["hp"] / max(1.0, e["mhp"]))
            pygame.draw.rect(surface, (30, 14, 22), (sx - 22, sy - 34, 44, 5))
            pygame.draw.rect(surface, RED, (sx - 22, sy - 34, int(44 * hp_r), 5))
            sh_v = float(e.get("sh", 0))
            if sh_v > 0:
                msh = max(1.0, float(e.get("msh", e["mhp"] * 0.6)))
                pygame.draw.rect(surface, CYAN, (sx - 22, sy - 28, int(44 * min(1.0, sh_v / msh)), 3))'''

replace_exact("match_combat.py", OLD_PACK_AND_DRAW, NEW_PACK_AND_DRAW, '"bp": int(getattr(e, "boss_phase"')

OLD_SYNC_HELP = r'''def sync_lan_ship_visuals(shp, sd, fx):
    ox, oy, nx, ny = shp.x, shp.y, float(sd["x"]), float(sd["y"])
    if abs(nx - ox) > ARENA_W * 0.4 or abs(ny - oy) > ARENA_H * 0.4: shp.trail.clear()
    shp.x, shp.y, shp.angle = nx, ny, float(sd["a"]); shp.vx, shp.vy = float(sd.get("vx", 0.0)), float(sd.get("vy", 0.0))
    shp.max_hp, shp.max_shield = max(1.0, float(sd.get("mhp", shp.max_hp))), max(1.0, float(sd.get("msh", shp.max_shield))); shp.health, shp.shield = float(sd["hp"]), float(sd["sh"]); shp.overdrive_timer, shp.overdrive_charge = int(sd.get("od", 0)), float(sd.get("odc", shp.overdrive_charge))
    shp.ult_ready, shp.reflect_timer, shp.missiles, shp.ability_cd = bool(sd.get("ur", False)), int(sd.get("rf", 0)), int(sd.get("msl", shp.missiles)), int(sd.get("acd", 0))
    shp.thrusting, shp.invuln_timer, shp.hit_flash = bool(sd.get("thr", False)), int(sd.get("inv", 0)), int(sd.get("hf", 0))
    shp.downed_timer, shp.revive_prog, shp.damage_dealt = int(sd.get("dn", 0)), int(sd.get("rp", 0)), int(sd.get("dmg", shp.damage_dealt))
    shp.trail.append(shp._hardpoint_pos(shp.thrusters[0][0] + 4, 0))
    if sd.get("dr"):
        if shp.drone is None: shp.drone = DefenseDrone(shp)
        ang = float(sd.get("da", 0.0)); shp.drone.orbit_ang, shp.drone.x, shp.drone.y = ang, shp.x + math.cos(ang) * 52, shp.y + math.sin(ang) * 52
    else: shp.drone = None'''

NEW_SYNC_HELP = r'''def unpack_lan_state(st):
    if not isinstance(st, dict):
        return {}
    out = dict(st)
    if "pl" not in out:
        pl = {}
        if isinstance(out.get("p1"), dict):
            pl["1"] = out["p1"]
        if isinstance(out.get("p2"), dict):
            pl["2"] = out["p2"]
        out["pl"] = pl
    raw_b = out.get("b") or []
    norm_b = []
    for b in raw_b:
        if not isinstance(b, dict):
            continue
        nb = {
            "x": float(b.get("x", 0.0)), "y": float(b.get("y", 0.0)),
            "vx": float(b.get("vx", 0.0)), "vy": float(b.get("vy", 0.0)),
            "shape": b.get("shape", b.get("s", "bolt")),
            "angle": float(b.get("angle", b.get("a", 0.0))),
            "radius": float(b.get("radius", b.get("r", 4.0))),
            "color": list(b.get("color", b.get("c", [0, 245, 255]))),
        }
        norm_b.append(nb)
    out["b"] = norm_b
    return out


def sync_lan_ship_visuals(shp, sd, fx):
    ox, oy = shp.x, shp.y
    nx, ny, na = float(sd["x"]), float(sd["y"]), float(sd["a"])
    nvx, nvy = float(sd.get("vx", 0.0)), float(sd.get("vy", 0.0))
    first_init = not getattr(shp, "_lan_init", False)
    shp._lan_init = True
    big_jump = abs(nx - ox) > ARENA_W * 0.35 or abs(ny - oy) > ARENA_H * 0.35 or math.hypot(nx - ox, ny - oy) > 170.0
    if first_init or big_jump:
        shp.trail.clear()
        shp.x, shp.y, shp.angle = nx, ny, na
    else:
        shp.x += (nx - ox) * 0.48
        shp.y += (ny - oy) * 0.48
        da = (na - shp.angle + 180.0) % 360.0 - 180.0
        shp.angle = (shp.angle + da * 0.52) % 360.0
    shp._net_tx, shp._net_ty, shp._net_ta = nx, ny, na
    shp.vx, shp.vy = nvx, nvy
    shp.max_hp, shp.max_shield = max(1.0, float(sd.get("mhp", shp.max_hp))), max(1.0, float(sd.get("msh", shp.max_shield)))
    shp.health, shp.shield = float(sd["hp"]), float(sd["sh"])
    shp.overdrive_timer, shp.overdrive_charge = int(sd.get("od", 0)), float(sd.get("odc", shp.overdrive_charge))
    shp.ult_ready, shp.reflect_timer, shp.missiles, shp.ability_cd = bool(sd.get("ur", False)), int(sd.get("rf", 0)), int(sd.get("msl", shp.missiles)), int(sd.get("acd", 0))
    if "amcd" in sd:
        shp.ability_max_cd = max(1, int(sd["amcd"]))
    shp.dash_cd = int(sd.get("dcd", getattr(shp, "dash_cd", 0)))
    shp.jam_timer = int(sd.get("jm", 0))
    shp.chrono_timer = int(sd.get("ch", 0))
    shp.fever_timer = int(sd.get("fv", 0))
    shp.graze_count = int(sd.get("gz", getattr(shp, "graze_count", 0)))
    shp.thrusting, shp.invuln_timer, shp.hit_flash = bool(sd.get("thr", False)), int(sd.get("inv", 0)), int(sd.get("hf", 0))
    shp.downed_timer, shp.revive_prog, shp.damage_dealt = int(sd.get("dn", 0)), int(sd.get("rp", 0)), int(sd.get("dmg", shp.damage_dealt))
    shp.trail.append(shp._hardpoint_pos(shp.thrusters[0][0] + 4, 0))
    if sd.get("dr"):
        if shp.drone is None:
            shp.drone = DefenseDrone(shp)
        ang = float(sd.get("da", 0.0))
        shp.drone.orbit_ang, shp.drone.x, shp.drone.y = ang, shp.x + math.cos(ang) * 52, shp.y + math.sin(ang) * 52
    else:
        shp.drone = None


def step_lan_client_interp(players_map, lan_en, bullets, lan_st_age):
    if lan_st_age > 6:
        return
    decay = 0.85 if lan_st_age <= 3 else 0.55
    for b in bullets:
        b["x"] += b.get("vx", 0.0) * decay
        b["y"] += b.get("vy", 0.0) * decay
    for shp in players_map.values():
        if shp.health > 0 and shp.downed_timer == 0:
            shp.x += shp.vx * 0.78 * decay
            shp.y += shp.vy * 0.78 * decay
    for e in lan_en:
        if e.get("hp", 0) > 0:
            e["x"] = float(e.get("x", 0.0)) + float(e.get("vx", 0.0)) * 0.75 * decay
            e["y"] = float(e.get("y", 0.0)) + float(e.get("vy", 0.0)) * 0.75 * decay'''

replace_exact("match_helpers.py", OLD_SYNC_HELP, NEW_SYNC_HELP, "def step_lan_client_interp(")

OLD_MAIN_IMP = r'''from match_helpers import (
    get_arena_bg, handle_ship_pair_collision, draw_match_hud, draw_bullet_fx,
    draw_announcer_banner, draw_tutorial_banner, apply_powerup_pickup,
    spawn_wave_enemies, emit_lan_fx, apply_lan_fx, sync_lan_ship_visuals,
    draw_lan_asteroids, draw_lan_powerups, draw_lan_missiles, draw_lan_orbs,
    trigger_killstreak, draw_threat_arrows,
    VOICE_MIC_RECT, VOICE_SPK_RECT, draw_voice_hud,
)
from match_combat import step_bullets_and_missiles, step_coop_revive_and_orbs, pack_lan_state, draw_lan_enemies
from match_deep import spawn_test_targets, maybe_spawn_wave_event, step_deep_combat, draw_deep_hud

class _HudEnemyProxy:
    def __init__(self, e):
        self.name = "OVERLORD BOSS" if e.get("b") else "ENEMY ACE"
        self.health, self.max_hp = float(e.get("hp", 1)), float(e.get("mhp", 1))
        self.shield, self.max_shield, self.is_boss = float(e.get("sh", 0)), max(50.0, float(e.get("sh", 0))), bool(e.get("b"))'''

NEW_MAIN_IMP = r'''from match_helpers import (
    get_arena_bg, handle_ship_pair_collision, draw_match_hud, draw_bullet_fx,
    draw_announcer_banner, draw_tutorial_banner, apply_powerup_pickup,
    spawn_wave_enemies, emit_lan_fx, apply_lan_fx, sync_lan_ship_visuals,
    unpack_lan_state, step_lan_client_interp,
    draw_lan_asteroids, draw_lan_powerups, draw_lan_missiles, draw_lan_orbs,
    trigger_killstreak, draw_threat_arrows,
    VOICE_MIC_RECT, VOICE_SPK_RECT, draw_voice_hud,
)
from match_combat import step_bullets_and_missiles, step_coop_revive_and_orbs, pack_lan_state, draw_lan_enemies
from match_deep import spawn_test_targets, maybe_spawn_wave_event, step_deep_combat, draw_deep_hud, grant_bounty_reward

class _HudEnemyProxy:
    def __init__(self, e):
        et = str(e.get("et", "") or "")
        self.name = "BOUNTY ACE" if et == "BOUNTY" else (f"ELITE {et}" if et else ("OVERLORD BOSS" if e.get("b") else "ENEMY ACE"))
        self.health, self.max_hp = float(e.get("hp", 1)), float(e.get("mhp", 1))
        self.shield = float(e.get("sh", 0))
        self.max_shield = max(50.0, float(e.get("msh", self.shield)))
        self.is_boss = bool(e.get("b"))
        self.boss_phase = int(e.get("bp", 1))
        self.stagger_timer = int(e.get("sg", 0))'''

replace_exact("main.py", OLD_MAIN_IMP, NEW_MAIN_IMP, "unpack_lan_state, step_lan_client_interp")

OLD_MAIN_KILL = r'''        if allow_meta:
            db["best_combo"] = max(db.get("best_combo", 0), combo); mult = 2 if getattr(me_ship, "fever_timer", 0) > 0 else 1'''

NEW_MAIN_KILL = r'''        grant_bounty_reward(en, fx, db, allow_meta)
        if allow_meta:
            db["best_combo"] = max(db.get("best_combo", 0), combo); mult = 2 if getattr(me_ship, "fever_timer", 0) > 0 else 1'''

replace_exact("main.py", OLD_MAIN_KILL, NEW_MAIN_KILL, "grant_bounty_reward(en, fx, db, allow_meta)")

OLD_MAIN_VOICE_EV = r'''            if mode == "LAN" and ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN) and lan_sess:
                lp = viewport.norm_to_logical(ev.x, ev.y) if ev.type == pygame.FINGERDOWN else viewport.screen_to_logical(*ev.pos)
                if VOICE_MIC_RECT.inflate(16, 12).collidepoint(*lp):
                    voice.toggle_mic_quick(); sfx.play("click"); continue
                if VOICE_SPK_RECT.inflate(16, 12).collidepoint(*lp):
                    voice.toggle_speaker(); sfx.play("click"); continue
                hit_q = False
                for pi, pt in enumerate(("HELP!", "BOSS!", "ULT!", "NICE!")):
                    if pygame.Rect(420 + pi * 112, HEIGHT - 48, 102, 34).collidepoint(*lp):
                        lan_sess.send_ping(pt); sfx.play("click"); hit_q = True; break
                if hit_q: continue'''

NEW_MAIN_VOICE_EV = r'''            if mode == "LAN" and lan_sess:
                lp = None
                if ev.type == pygame.FINGERDOWN and not viewport.sdl_scaled:
                    lp = viewport.norm_to_logical(ev.x, ev.y)
                elif ev.type == pygame.MOUSEBUTTONDOWN and getattr(ev, "button", 1) == 1 and (viewport.sdl_scaled or not getattr(ev, "touch", False)):
                    lp = viewport.screen_to_logical(*ev.pos)
                if lp is not None:
                    if voice and VOICE_MIC_RECT.inflate(16, 12).collidepoint(*lp):
                        voice.toggle_mic_quick(); sfx.play("click"); continue
                    if voice and VOICE_SPK_RECT.inflate(16, 12).collidepoint(*lp):
                        voice.toggle_speaker(); sfx.play("click"); continue
                    hit_q = False
                    for pi, pt in enumerate(("HELP!", "BOSS!", "ULT!", "NICE!")):
                        if pygame.Rect(420 + pi * 112, HEIGHT - 48, 102, 34).collidepoint(*lp):
                            lan_sess.send_ping(pt); sfx.play("click"); hit_q = True; break
                    if hit_q: continue'''

replace_exact("main.py", OLD_MAIN_VOICE_EV, NEW_MAIN_VOICE_EV, "and not viewport.sdl_scaled:")

OLD_MAIN_CLIENT = r'''                lan_sess.send_input(t_act); st = lan_sess.latest_state
                if st and st is not last_lan_st:
                    last_lan_st = st; lan_st_age = 0; pl_snap = st.get("pl") or {}
                    for sl, shp in players_map.items():
                        if pl_snap and str(sl) not in pl_snap: shp.health = 0.0; continue
                        sd = pl_snap.get(str(sl)) or (st.get("p1") if sl == 1 else st.get("p2"))
                        if sd: sync_lan_ship_visuals(shp, sd, fx)
                    bullets = [dict(b) for b in st.get("b", [])]; lan_ast, lan_msl, lan_pu, lan_en, lan_orbs = st.get("ast", []), st.get("msl", []), st.get("pu", []), st.get("en", []), st.get("orbs", [])
                    wave_num, score = int(st.get("w", wave_num)), int(st.get("sc", score)); hz = st.get("hz"); hazards.pulse += 0.08
                    if hz: hazards.active_kind, hazards.timer, hazards.pos1, hazards.pos2, hazards.flare_y, hazards.mines = hz.get("k"), hz.get("t", 0), tuple(hz.get("p1", (ARENA_W // 2, ARENA_H // 2))), tuple(hz.get("p2", (ARENA_W // 2, ARENA_H // 2))), hz.get("fy", ARENA_H // 2), hz.get("m", [])
                    else: hazards.active_kind = None
                elif st:
                    lan_st_age += 1
                    if lan_st_age <= 2:
                        for b in bullets:
                            b["x"] += b.get("vx", 0.0) * 0.85
                            b["y"] += b.get("vy", 0.0) * 0.85
                        for shp in players_map.values():
                            if shp.health > 0 and shp.downed_timer == 0:
                                shp.x += shp.vx * 0.72
                                shp.y += shp.vy * 0.72'''

NEW_MAIN_CLIENT = r'''                lan_sess.send_input(t_act); raw_st = lan_sess.latest_state
                if raw_st and raw_st is not last_lan_st:
                    last_lan_st = raw_st; lan_st_age = 0; st = unpack_lan_state(raw_st); pl_snap = st.get("pl") or {}
                    for sl, shp in players_map.items():
                        if pl_snap and str(sl) not in pl_snap: shp.health = 0.0; continue
                        sd = pl_snap.get(str(sl)) or (st.get("p1") if sl == 1 else st.get("p2"))
                        if sd: sync_lan_ship_visuals(shp, sd, fx)
                    bullets = st.get("b", []); lan_ast, lan_msl, lan_pu, lan_en, lan_orbs = st.get("ast", []), st.get("msl", []), st.get("pu", []), [dict(e) for e in st.get("en", [])], st.get("orbs", [])
                    wave_num, score = int(st.get("w", wave_num)), int(st.get("sc", score)); hz = st.get("hz"); hazards.pulse += 0.08
                    if hz: hazards.active_kind, hazards.timer, hazards.pos1, hazards.pos2, hazards.flare_y, hazards.mines = hz.get("k"), hz.get("t", 0), tuple(hz.get("p1", (ARENA_W // 2, ARENA_H // 2))), tuple(hz.get("p2", (ARENA_W // 2, ARENA_H // 2))), hz.get("fy", ARENA_H // 2), hz.get("m", [])
                    else: hazards.active_kind = None
                elif raw_st:
                    lan_st_age += 1
                    step_lan_client_interp(players_map, lan_en, bullets, lan_st_age)'''

replace_exact("main.py", OLD_MAIN_CLIENT, NEW_MAIN_CLIENT, "step_lan_client_interp(players_map")

OLD_MAIN_SIM_LOOP = r'''                        p1.shoot(bullets, fx, sfx, p1_tgts, missiles, arena_mode)
                    if bool(keys[c1["ability"]]) or t_act["ability"]: p1.activate_ability(bullets, p1_tgts, fx, sfx, arena_mode, missiles=missiles)
                    if bool(keys[c1["missile"]]) or t_act["missile"]: p1.shoot_missile(missiles, p1_tgts, fx, sfx, arena_mode)
                    if bool(keys[pygame.K_r]) or t_act.get("ult"): p1.activate_ultimate(bullets, missiles, p1_tgts, fx, sfx, arena_mode)
                    if bool(keys[pygame.K_LSHIFT]) or t_act.get("dash"): p1.activate_dash(fx, sfx, (aim_a if aim_a is not None else (touch_ctrl.joy_angle if touch_ctrl.joy_mag > 0.1 else None)))
                if p1.drone: p1.drone.update(p1_tgts, bullets, arena_mode, sfx, fx, missiles)
            if is_lan_host:
                lan_sess.poll()
                for pg in lan_sess.pop_pings(): lan_pings[int(pg["slot"])] = [pg["txt"], 150]
                for ks_p in list(lan_pings):
                    lan_pings[ks_p][1] -= 1
                    if lan_pings[ks_p][1] <= 0: del lan_pings[ks_p]
                if not lan_sess.connected:
                    et = fonts["h2"].render("SQUAD DISCONNECTED" + (f": {lan_sess.error[:24]}" if getattr(lan_sess, "error", "") else ""), True, RED)
                    canvas.blit(et, (WIDTH // 2 - et.get_width() // 2, HEIGHT // 2 - 14)); viewport.present(screen, canvas); pygame.time.wait(900)
                    return "MENU", sector_idx
                for dead_sl in [k for k in list(players_map) if k != 1 and k not in lan_sess.clients]:
                    rm = players_map.pop(dead_sl, None)
                    if rm in allies: allies.remove(rm)
                    if rm in enemies: enemies.remove(rm)
                    if rm is opp_ship: opp_ship = None
                for sl, shp in players_map.items():
                    if sl == 1 or shp.health <= 0: continue
                    rin = lan_sess.client_inputs.get(sl) or (lan_sess.latest_input if sl == 2 else {})
                    if rin:
                        ra = rin.get("aim_angle"); rt = max(-1.5, min(1.5, ((ra - shp.angle + 180) % 360 - 180) / 14.0)) if ra is not None else rin.get("turn", 0.0)
                        shp.move(rin.get("thrust", 0.0), rin.get("brake", False), rt, arena_mode, fx)
                        tgts = enemies if is_coop else [o for o in players_map.values() if o.side != shp.side and o.health > 0]
                        if shp.downed_timer == 0:
                            if rin.get("fire"): shp.shoot(bullets, fx, sfx, tgts, missiles, arena_mode)
                            if rin.get("ability"): shp.activate_ability(bullets, tgts, fx, sfx, arena_mode, missiles=missiles)
                            if rin.get("missile"): shp.shoot_missile(missiles, tgts, fx, sfx, arena_mode)
                            if rin.get("ult"): shp.activate_ultimate(bullets, missiles, tgts, fx, sfx, arena_mode)
                            if rin.get("dash"): shp.activate_dash(fx, sfx)
                        if shp.drone: shp.drone.update(tgts, bullets, arena_mode, sfx, fx, missiles)
            elif mode == "LOCAL2P" and p2 and p2.health > 0:
                c2 = settings["controls"]["p2"]
                p2.move(1.0 if keys[c2["thrust"]] else 0.0, bool(keys[c2["brake"]]), (1.0 if keys[c2["left"]] else 0.0) - (1.0 if keys[c2["right"]] else 0.0), arena_mode, fx)
                if keys[c2["fire"]]: p2.shoot(bullets, fx, sfx, [p1], missiles, arena_mode)
                if keys[c2["ability"]]: p2.activate_ability(bullets, [p1], fx, sfx, arena_mode, missiles=missiles)
                if keys[c2["missile"]]: p2.shoot_missile(missiles, [p1], fx, sfx, arena_mode)
                if p2.drone: p2.drone.update([p1], bullets, arena_mode, sfx, fx, missiles)
            else:
                for en in enemies:
                    if en.health > 0:
                        if isinstance(en, BossShip): en.update_boss(allies, bullets, fx, sfx, arena_mode)
                        else: update_ai_ship(en, min((a for a in allies if a.health > 0 and a.downed_timer == 0), key=lambda a: wrapped_dist(en.x, en.y, a.x, a.y, arena_mode), default=p1), asteroids, powerups, bullets, missiles, arena_mode, eff_ai_diff, fx, sfx, getattr(en, "personality", "BALANCED"), hazards=hazards)'''

NEW_MAIN_SIM_LOOP = r'''                        p1.shoot(bullets, fx, sfx, p1_tgts, missiles, arena_mode, asteroids=asteroids)
                    if bool(keys[c1["ability"]]) or t_act["ability"]: p1.activate_ability(bullets, p1_tgts, fx, sfx, arena_mode, missiles=missiles)
                    if bool(keys[c1["missile"]]) or t_act["missile"]: p1.shoot_missile(missiles, p1_tgts, fx, sfx, arena_mode)
                    if bool(keys[pygame.K_r]) or t_act.get("ult"): p1.activate_ultimate(bullets, missiles, p1_tgts, fx, sfx, arena_mode, asteroids=asteroids)
                    if bool(keys[pygame.K_LSHIFT]) or t_act.get("dash"): p1.activate_dash(fx, sfx, (aim_a if aim_a is not None else (touch_ctrl.joy_angle if touch_ctrl.joy_mag > 0.1 else None)))
                if p1.drone: p1.drone.update(p1_tgts, bullets, arena_mode, sfx, fx, missiles)
            if is_lan_host:
                lan_sess.poll()
                for pg in lan_sess.pop_pings(): lan_pings[int(pg["slot"])] = [pg["txt"], 150]
                for ks_p in list(lan_pings):
                    lan_pings[ks_p][1] -= 1
                    if lan_pings[ks_p][1] <= 0: del lan_pings[ks_p]
                if not lan_sess.connected:
                    et = fonts["h2"].render("SQUAD DISCONNECTED" + (f": {lan_sess.error[:24]}" if getattr(lan_sess, "error", "") else ""), True, RED)
                    canvas.blit(et, (WIDTH // 2 - et.get_width() // 2, HEIGHT // 2 - 14)); viewport.present(screen, canvas); pygame.time.wait(900)
                    return "MENU", sector_idx
                for dead_sl in [k for k in list(players_map) if k != 1 and k not in lan_sess.clients]:
                    rm = players_map.pop(dead_sl, None)
                    if rm in allies: allies.remove(rm)
                    if rm in enemies: enemies.remove(rm)
                    if rm is opp_ship: opp_ship = None
                for sl, shp in players_map.items():
                    if sl == 1 or shp.health <= 0: continue
                    rin = lan_sess.client_inputs.get(sl) or (lan_sess.latest_input if sl == 2 else {})
                    if rin:
                        ra = rin.get("aim_angle"); rt = max(-1.5, min(1.5, ((ra - shp.angle + 180) % 360 - 180) / 14.0)) if ra is not None else rin.get("turn", 0.0)
                        shp.move(rin.get("thrust", 0.0), rin.get("brake", False), rt, arena_mode, fx)
                        tgts = enemies if is_coop else [o for o in players_map.values() if o.side != shp.side and o.health > 0]
                        if shp.downed_timer == 0:
                            if rin.get("fire"): shp.shoot(bullets, fx, sfx, tgts, missiles, arena_mode, asteroids=asteroids)
                            if rin.get("ability"): shp.activate_ability(bullets, tgts, fx, sfx, arena_mode, missiles=missiles)
                            if rin.get("missile"): shp.shoot_missile(missiles, tgts, fx, sfx, arena_mode)
                            if rin.get("ult"): shp.activate_ultimate(bullets, missiles, tgts, fx, sfx, arena_mode, asteroids=asteroids)
                            if rin.get("dash"): shp.activate_dash(fx, sfx)
                        if shp.drone: shp.drone.update(tgts, bullets, arena_mode, sfx, fx, missiles)
            elif mode == "LOCAL2P" and p2 and p2.health > 0:
                c2 = settings["controls"]["p2"]
                p2.move(1.0 if keys[c2["thrust"]] else 0.0, bool(keys[c2["brake"]]), (1.0 if keys[c2["left"]] else 0.0) - (1.0 if keys[c2["right"]] else 0.0), arena_mode, fx)
                if keys[c2["fire"]]: p2.shoot(bullets, fx, sfx, [p1], missiles, arena_mode, asteroids=asteroids)
                if keys[c2["ability"]]: p2.activate_ability(bullets, [p1], fx, sfx, arena_mode, missiles=missiles)
                if keys[c2["missile"]]: p2.shoot_missile(missiles, [p1], fx, sfx, arena_mode)
                if p2.drone: p2.drone.update([p1], bullets, arena_mode, sfx, fx, missiles)
            if not is_lan_client and mode != "LOCAL2P":
                pl_humans = set(players_map.values())
                for en in enemies:
                    if en.health > 0 and en not in pl_humans:
                        if isinstance(en, BossShip): en.update_boss(allies, bullets, fx, sfx, arena_mode)
                        else: update_ai_ship(en, min((a for a in allies if a.health > 0 and a.downed_timer == 0), key=lambda a: wrapped_dist(en.x, en.y, a.x, a.y, arena_mode), default=p1), asteroids, powerups, bullets, missiles, arena_mode, eff_ai_diff, fx, sfx, getattr(en, "personality", "BALANCED"), hazards=hazards)'''

replace_exact("main.py", OLD_MAIN_SIM_LOOP, NEW_MAIN_SIM_LOOP, "if not is_lan_client and mode != \"LOCAL2P\":")

OLD_MAIN_EXIT = r'''def _log_crash(exc):
    try:
        with open(os.path.join(get_user_data_dir(), "crash.log"), "a", encoding="utf-8") as f: f.write("\n--- CRASH ---\n" + traceback.format_exc())
    except Exception: pass'''

NEW_MAIN_EXIT = r'''def _cleanup_net(lan_sess=None, db=None, stop_lobby=False):
    if lan_sess is not None:
        try: lan_sess.close()
        except Exception: pass
    try: get_voice_chat().stop()
    except Exception: pass
    if lan_sess is not None and getattr(lan_sess, "is_online", False) and db is not None:
        try:
            from network_guard import get_ad_guard as _gag_c
            from ui_world_online import sync_lobby_profile as _slp_c
            _slp_c(db, db.get("last_ship", "ship_first.png"), "IDLE", _gag_c().get_device_id())
        except Exception: pass
    if stop_lobby:
        try:
            from net_online import get_world_lobby
            get_world_lobby().stop()
        except Exception: pass


def _log_crash(exc):
    try:
        with open(os.path.join(get_user_data_dir(), "crash.log"), "a", encoding="utf-8") as f: f.write("\n--- CRASH ---\n" + traceback.format_exc())
    except Exception: pass'''

replace_exact("main.py", OLD_MAIN_EXIT, NEW_MAIN_EXIT, "def _cleanup_net(")

OLD_MAIN_FIN = r'''        except Exception as exc:
            if locals().get("lan_info"): lan_info[0].close()
            _log_crash(exc)
            try:
                canvas.fill((12, 10, 22)); et = assets["fonts"]["small"].render(f"RECOVERED FROM ERROR: {str(exc)[:68]}", True, RED)
                canvas.blit(et, (WIDTH // 2 - et.get_width() // 2, HEIGHT // 2 - 12)); viewport.present(screen, canvas); pygame.time.wait(1400)
            except Exception: pass
            sfx.play_bgm("menu"); pygame.time.wait(250)
    pygame.quit()'''

NEW_MAIN_FIN = r'''        except Exception as exc:
            _li = locals().get("lan_info")
            _cleanup_net(_li[0] if _li else None, db=db, stop_lobby=False)
            _log_crash(exc)
            try:
                canvas.fill((12, 10, 22)); et = assets["fonts"]["small"].render(f"RECOVERED FROM ERROR: {str(exc)[:68]}", True, RED)
                canvas.blit(et, (WIDTH // 2 - et.get_width() // 2, HEIGHT // 2 - 12)); viewport.present(screen, canvas); pygame.time.wait(1400)
            except Exception: pass
            sfx.play_bgm("menu"); pygame.time.wait(250)
    _cleanup_net(None, db=db, stop_lobby=True)
    pygame.quit()'''

replace_exact("main.py", OLD_MAIN_FIN, NEW_MAIN_FIN, "_cleanup_net(None, db=db, stop_lobby=True)")
PYEOF

echo "[COMPILE] Compiling all root Python files..."
python3 -m py_compile *.py
echo "[PASS] py_compile passed on all root .py files"

if command -v node >/dev/null 2>&1; then
  node --check cloudflare_online/worker.js
  node --check cloudflare_worker/worker.js
  echo "[PASS] node --check passed on Cloudflare workers"
else
  echo "[SKIP] node not installed; skipped worker.js syntax check"
fi

echo "[TEST] Running Termux-safe P2A behavioral smoke tests..."
python3 - << 'PYEOF'
import sys
import types

has_real_pygame = True
try:
    import pygame
except ImportError:
    has_real_pygame = False
    pg = types.ModuleType("pygame")
    pg.K_w, pg.K_s, pg.K_a, pg.K_d = 119, 115, 97, 100
    pg.K_SPACE, pg.K_e, pg.K_q = 32, 101, 113
    pg.K_UP, pg.K_DOWN, pg.K_LEFT, pg.K_RIGHT = 273, 274, 276, 275
    pg.K_RETURN, pg.K_SLASH, pg.K_PERIOD = 13, 47, 46
    pg.K_ESCAPE, pg.K_LSHIFT, pg.K_r, pg.K_p = 27, 304, 114, 112
    pg.QUIT, pg.KEYDOWN, pg.KEYUP = 256, 768, 769
    pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP, pg.MOUSEMOTION, pg.MOUSEWHEEL = 1025, 1026, 1024, 1027
    pg.FINGERDOWN, pg.FINGERUP, pg.FINGERMOTION = 1792, 1793, 1794
    pg.VIDEORESIZE = 32770
    pg.APP_WILLENTERBACKGROUND, pg.APP_DIDENTERBACKGROUND = 260, 261
    pg.APP_WILLENTERFOREGROUND, pg.APP_DIDENTERFOREGROUND = 262, 263
    pg.SRCALPHA, pg.BLEND_RGB_ADD = 65536, 1
    class _Rect:
        def __init__(self, x, y=0, w=0, h=0):
            if isinstance(x, (tuple, list)): self.x, self.y, self.width, self.height = x
            else: self.x, self.y, self.width, self.height = int(x), int(y), int(w), int(h)
        w = property(lambda s: s.width)
        h = property(lambda s: s.height)
        right = property(lambda s: s.x + s.width)
        bottom = property(lambda s: s.y + s.height)
        centerx = property(lambda s: s.x + s.width // 2)
        centery = property(lambda s: s.y + s.height // 2)
        center = property(lambda s: (s.centerx, s.centery))
        topleft = property(lambda s: (s.x, s.y))
        size = property(lambda s: (s.width, s.height))
        def move(self, dx, dy): return _Rect(self.x + dx, self.y + dy, self.width, self.height)
        def inflate(self, dx, dy): return _Rect(self.x - dx // 2, self.y - dy // 2, self.width + dx, self.height + dy)
        def collidepoint(self, px, py): return self.x <= px < self.x + self.width and self.y <= py < self.y + self.height
    class _Surf:
        def __init__(self, sz=(64, 64), flags=0): self._sz = tuple(sz)
        def get_size(self): return self._sz
        def get_width(self): return self._sz[0]
        def get_height(self): return self._sz[1]
        def get_rect(self, **kw):
            r = _Rect(0, 0, *self._sz)
            if "center" in kw: r.x, r.y = kw["center"][0] - r.width // 2, kw["center"][1] - r.height // 2
            return r
        def fill(self, *a, **kw): pass
        def blit(self, *a, **kw): pass
        def copy(self): return _Surf(self._sz)
        def convert(self): return self
        def convert_alpha(self): return self
        def set_alpha(self, *a): pass
        def set_clip(self, *a): pass
        def get_clip(self): return None
        def subsurface(self, r): return _Surf((r[2], r[3]))
    pg.Rect, pg.Surface = _Rect, _Surf
    pg.draw = types.SimpleNamespace(**{fn: (lambda *a, **kw: None) for fn in ("rect", "circle", "line", "lines", "polygon", "arc", "ellipse")})
    pg.transform = types.SimpleNamespace(smoothscale=lambda s, sz: _Surf(sz), scale=lambda s, sz, d=None: _Surf(sz), rotate=lambda s, a: _Surf(s.get_size()), rotozoom=lambda s, a, sc: _Surf(s.get_size()))
    pg.font = types.SimpleNamespace(Font=lambda *a: types.SimpleNamespace(render=lambda *x: _Surf((40, 20)), size=lambda t: (len(t) * 10, 20)), match_font=lambda *a, **kw: None)
    pg.time = types.SimpleNamespace(get_ticks=lambda: 1000, wait=lambda ms: None, Clock=lambda: None)
    pg.display = types.SimpleNamespace(get_surface=lambda: None)
    pg.event = types.SimpleNamespace(get=lambda: [], clear=lambda: None)
    pg.mixer = types.SimpleNamespace(get_init=lambda: None)
    pg.image = types.SimpleNamespace(fromstring=lambda *a: _Surf((64, 64)))
    pg.mask = types.SimpleNamespace(from_surface=lambda s: types.SimpleNamespace(to_surface=lambda **kw: _Surf(s.get_size())))
    pg.error = RuntimeError
    sys.modules["pygame"] = pg
    pygame = pg

import entities
from entities import Spaceship, BossShip, is_blue_side
from match_deep import grant_bounty_reward, step_deep_combat
from match_combat import pack_lan_state, step_bullets_and_missiles
from match_helpers import unpack_lan_state, sync_lan_ship_visuals, step_lan_client_interp
from main import _HudEnemyProxy

assert is_blue_side("left") and is_blue_side("p1") and is_blue_side("p3")
assert not is_blue_side("right") and not is_blue_side("p2") and not is_blue_side("p4")
print("[PASS] entities.is_blue_side supports left/p1/p3 vs right/p2/p4")

class _MockFX:
    def __init__(self):
        self.beams, self.texts, self.orbs, self.shocks, self.exps, self.hits = [], [], [], [], [], []
    def add_beam(self, x1, y1, x2, y2, c, w, l): self.beams.append((x1, y1, x2, y2))
    def add_text(self, x, y, t, c): self.texts.append(t)
    def add_shockwave(self, *a): self.shocks.append(a)
    def add_explosion_sprite(self, *a): self.exps.append(a)
    def add_particles(self, *a): pass
    def add_hitmarker(self, *a): self.hits.append(a)
    def trigger_shake(self, *a): pass
    def add_lightning(self, *a): pass
    def spawn_orbs(self, *a): pass
    def add_achievement_toast(self, *a): pass

class _MockAst:
    def __init__(self, x, y):
        self.x, self.y, self.radius, self.hp, self.hit_flash, self.size_tier = float(x), float(y), 35, 20.0, 0, "small"
    def hits_point(self, *a): return False

sfx_m = types.SimpleNamespace(play=lambda *a, **kw: None)
fx_m = _MockFX()
dummy_surf = pygame.Surface((210, 210))
fake_assets = {"ship_overlord.png": (dummy_surf, dummy_surf, dummy_surf, dummy_surf, {}, {})}
fake_assets["ship_prism.png"] = fake_assets["ship_overlord.png"]

boss = BossShip(fake_assets, 5, "ship_overlord.png")
boss.turret_l_hp = 0.0
boss.turret_r_hp = 0.0
boss.boss_phase = 2
boss.phase_timer = 89
p_t = Spaceship(fake_assets, 300.0, 300.0, "ship_prism.png", "p1")
boss_bul = []
boss.update_boss([p_t], boss_bul, fx_m, sfx_m, "warp")
assert len(boss_bul) >= 10, f"Core rage spiral did not fire at turrets_alive==0: {len(boss_bul)}"
print("[PASS] BossShip.update_boss Core Rage burst + arena_mode wrap")

beam_ship = Spaceship(fake_assets, 1200.0, 360.0, "ship_prism.png", "p1")
beam_ship.angle = 0.0
beam_ship.cooldown = 0
ast = _MockAst(80.0, 360.0)
beam_ship.shoot([], fx_m, sfx_m, [], [], "warp", asteroids=[ast])
assert len(fx_m.beams) == 2, f"Expected wrapped beam segments in warp mode, got {len(fx_m.beams)}"
assert ast.hp < 20.0, "Beam did not damage asteroid across warp boundary"

beam_ship.synergies = {"hellfire"}
beam_ship.ability_cd = 0
msl_out = []
beam_ship.activate_ability([], [boss], fx_m, sfx_m, "walls", missiles=msl_out)
assert len(msl_out) == 2, f"Hellfire synergy did not fire in activate_ability: {len(msl_out)}"
print("[PASS] Beam warp wrap + asteroid damage + Hellfire activate_ability hook")

b_en = types.SimpleNamespace(x=400.0, y=300.0, health=0.0, elite_tag="BOUNTY", bounty_timer=120)
db_m = {"shards": 0, "gems": 0, "asteroids_destroyed": 0}
grant_bounty_reward(b_en, fx_m, db_m, True)
step_deep_combat(beam_ship, [b_en], [], fx_m, sfx_m, db_m, True, "walls")
assert db_m["shards"] == 150 and db_m["gems"] == 3, f"Bounty payout error: {db_m}"

dead_ast = _MockAst(500.0, 300.0); dead_ast.hp = -5.0; dead_ast._last_hitter = p_t
ast_list = [dead_ast]
sh_got = []
step_bullets_and_missiles([], [], [p_t], ast_list, {"ast_large": [], "ast_small": []}, fx_m, sfx_m, db_m, True, False, None, False, p_t, None, "walls", lambda a: sh_got.append(a))
assert len(ast_list) == 0 and db_m["asteroids_destroyed"] == 1 and len(sh_got) == 1
print("[PASS] Bounty Ace idempotent payout + beam asteroid sweep destruction")

boss.stagger_timer = 45
p_t.graze_count = 7
p_t.jam_timer = 15
b_ship_pkt = [{"x": 120.0, "y": 240.0, "vx": 10.0, "vy": 0.0, "shape": "bolt", "angle": 0.0, "radius": 4.0, "color": (0, 245, 255)}]
pkt = pack_lan_state(p_t, None, [boss], b_ship_pkt, [], [], [], fx_m, types.SimpleNamespace(active_kind=None), 3, 900, players_map={1: p_t})
assert pkt["v"] == 2 and pkt["pl"]["1"]["gz"] == 7 and pkt["pl"]["1"]["jm"] == 15 and pkt["en"][0]["bp"] == 2 and pkt["en"][0]["sg"] == 45
dec = unpack_lan_state(pkt)
assert dec["b"][0]["shape"] == "bolt" and dec["b"][0]["radius"] == 4.0
proxy = _HudEnemyProxy(dec["en"][0])
assert proxy.boss_phase == 2 and proxy.stagger_timer == 45
print("[PASS] pack_lan_state v2 + unpack_lan_state + _HudEnemyProxy sync")

cli = Spaceship(fake_assets, 100.0, 100.0, "ship_prism.png", "p1")
sd1 = {"x": 200.0, "y": 200.0, "a": 0.0, "vx": 5.0, "vy": 0.0, "hp": 100, "mhp": 100, "sh": 50, "msh": 50, "jm": 9, "gz": 3}
sync_lan_ship_visuals(cli, sd1, fx_m)
assert cli.x == 200.0 and cli.jam_timer == 9 and cli.graze_count == 3
sd2 = dict(sd1, x=240.0, y=200.0)
sync_lan_ship_visuals(cli, sd2, fx_m)
assert 200.0 < cli.x < 240.0, f"Expected smooth lerp, got {cli.x}"
sd3 = dict(sd1, x=900.0, y=200.0)
sync_lan_ship_visuals(cli, sd3, fx_m)
assert cli.x == 900.0, f"Expected warp snap on large jump, got {cli.x}"
en_snap = [{"x": 500.0, "y": 200.0, "vx": 4.0, "vy": 0.0, "hp": 50.0}]
step_lan_client_interp({1: cli}, en_snap, dec["b"], 1)
assert en_snap[0]["x"] > 500.0
print("[PASS] sync_lan_ship_visuals smooth lerp + warp snap + client interp")

if not has_real_pygame:
    print("[INFO] Ran with Termux in-memory pygame stub (SDL2 surface rendering skipped)")
PYEOF

trap - ERR
echo "[DONE] upgrade_p2a_sync_entities.sh completed cleanly."