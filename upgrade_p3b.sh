#!/usr/bin/env bash
set -euo pipefail

if [[ ! -f "main.py" || ! -f "config.py" ]]; then
  echo "[ERROR] Run from repository root."
  exit 1
fi

if compgen -G ".backups/deep_upgrade_p3b_*" >/dev/null 2>&1; then
  echo "[WARN] Prior P3B backup found in .backups/. Preserving earlier snapshot."
fi

TS="$(date +%Y%m%d_%H%M%S)"
BKP_DIR=".backups/deep_upgrade_p3b_${TS}"
mkdir -p "$BKP_DIR"

TARGETS=(
  "audio.py"
  "camera.py"
  "match_helpers.py"
  "match_combat.py"
  "main.py"
)

for f in "${TARGETS[@]}"; do
  cp -p "$f" "${BKP_DIR}/$(basename "$f")"
done

rollback() {
  for f in "${TARGETS[@]}"; do
    [[ -f "${BKP_DIR}/$(basename "$f")" ]] && cp -p "${BKP_DIR}/$(basename "$f")" "$f"
  done
  echo "[ROLLBACK] Restored from ${BKP_DIR} (or run: git checkout -- .)"
}
trap 'rollback' ERR

python3 - << 'PYEOF'
from pathlib import Path

def replace_exact(path_str, old, new, marker):
    p = Path(path_str)
    src = p.read_text(encoding="utf-8")
    if marker in src:
        print(f"[SKIP] {path_str}: {marker[:36]}")
        return
    cnt = src.count(old)
    assert cnt == 1, f"{path_str}: expected 1 anchor for {marker[:36]}, got {cnt}"
    p.write_text(src.replace(old, new, 1), encoding="utf-8")
    print(f"[PATCH] {path_str}: {marker[:36]}")

OLD_AUDIO = r'''class SoundBank:
    def __init__(self, volume=0.75, bgm_volume=0.45, muted=False):
        self.enabled = False
        self.muted = bool(muted)
        self.volume = max(0.0, min(1.0, float(volume)))
        self.bgm_volume = max(0.0, min(1.0, float(bgm_volume)))
        self.sounds = {}
        self.bgm_tracks = {}
        self.current_bgm = None
        self.bgm_channel = None
        self.last_played = {}
        try:
            if not pygame.mixer.get_init():
                try:
                    pygame.mixer.init(22050, -16, 1, 512)
                except Exception:
                    pygame.mixer.init(44100, -16, 1, 1024)
            pygame.mixer.set_num_channels(16)
            pygame.mixer.set_reserved(1)
            self.bgm_channel = pygame.mixer.Channel(0)
            self.enabled = True
            for k in SFX_KEYS:
                p = resolve_asset("audio", f"sfx_{k}.ogg") or resolve_asset("audio", f"sfx_{k}.wav")
                if p:
                    try:
                        self.sounds[k] = pygame.mixer.Sound(p)
                    except Exception:
                        pass
            for bk in BGM_KEYS:
                p = resolve_asset("audio", f"bgm_{bk}.ogg") or resolve_asset("audio", f"bgm_{bk}.wav")
                if p:
                    try:
                        self.bgm_tracks[bk] = pygame.mixer.Sound(p)
                    except Exception:
                        pass
            self.set_volume(self.volume)
            self.set_bgm_volume(self.bgm_volume)
        except Exception:
            self.enabled = False

    def set_volume(self, vol):
        self.volume = max(0.0, min(1.0, float(vol)))
        if self.enabled:
            v = 0.0 if self.muted else self.volume
            for snd in self.sounds.values():
                snd.set_volume(v)

    def set_bgm_volume(self, vol):
        self.bgm_volume = max(0.0, min(1.0, float(vol)))
        if self.enabled and self.bgm_channel:
            self.bgm_channel.set_volume(0.0 if self.muted else self.bgm_volume)
            if self.bgm_volume <= 0.01:
                self.bgm_channel.stop()
                self.current_bgm = None

    def set_muted(self, muted):
        self.muted = bool(muted)
        self.set_volume(self.volume)
        if self.enabled and self.bgm_channel:
            self.bgm_channel.set_volume(0.0 if self.muted else self.bgm_volume)

    def play_bgm(self, track_name="menu"):
        if not self.enabled or not self.bgm_channel or self.bgm_volume <= 0.01:
            return
        if track_name not in self.bgm_tracks:
            return
        if self.current_bgm == track_name and self.bgm_channel.get_busy():
            return
        try:
            self.current_bgm = track_name
            self.bgm_channel.set_volume(0.0 if self.muted else self.bgm_volume)
            self.bgm_channel.play(self.bgm_tracks[track_name], loops=-1)
        except Exception:
            pass

    def stop_bgm(self):
        self.current_bgm = None
        if self.enabled and self.bgm_channel:
            try:
                self.bgm_channel.stop()
            except Exception:
                pass

    def pause_all(self):
        if self.enabled:
            try:
                pygame.mixer.pause()
            except Exception:
                pass

    def resume_all(self):
        if self.enabled:
            try:
                pygame.mixer.unpause()
                if self.bgm_channel:
                    self.bgm_channel.set_volume(0.0 if self.muted else self.bgm_volume)
            except Exception:
                pass'''

NEW_AUDIO = r'''class SoundBank:
    def __init__(self, volume=0.75, bgm_volume=0.45, muted=False):
        self.enabled = False
        self.muted = bool(muted)
        self.volume = max(0.0, min(1.0, float(volume)))
        self.bgm_volume = max(0.0, min(1.0, float(bgm_volume)))
        self.sounds = {}
        self.bgm_paths = {}
        self.current_bgm = None
        self.last_played = {}
        try:
            if not pygame.mixer.get_init():
                try:
                    pygame.mixer.init(22050, -16, 1, 512)
                except Exception:
                    pygame.mixer.init(44100, -16, 1, 1024)
            pygame.mixer.set_num_channels(16)
            self.enabled = True
            for k in SFX_KEYS:
                p = resolve_asset("audio", f"sfx_{k}.ogg") or resolve_asset("audio", f"sfx_{k}.wav")
                if p:
                    try:
                        self.sounds[k] = pygame.mixer.Sound(p)
                    except Exception:
                        pass
            for bk in BGM_KEYS:
                p = resolve_asset("audio", f"bgm_{bk}.ogg") or resolve_asset("audio", f"bgm_{bk}.wav")
                if p:
                    self.bgm_paths[bk] = p
            self.set_volume(self.volume)
            self.set_bgm_volume(self.bgm_volume)
        except Exception:
            self.enabled = False

    def set_volume(self, vol):
        self.volume = max(0.0, min(1.0, float(vol)))
        if self.enabled:
            v = 0.0 if self.muted else self.volume
            for snd in self.sounds.values():
                snd.set_volume(v)

    def set_bgm_volume(self, vol):
        self.bgm_volume = max(0.0, min(1.0, float(vol)))
        if self.enabled:
            try:
                pygame.mixer.music.set_volume(0.0 if self.muted else self.bgm_volume)
                if self.bgm_volume <= 0.01:
                    pygame.mixer.music.stop()
                    self.current_bgm = None
            except Exception:
                pass

    def set_muted(self, muted):
        self.muted = bool(muted)
        self.set_volume(self.volume)
        if self.enabled:
            try:
                pygame.mixer.music.set_volume(0.0 if self.muted else self.bgm_volume)
            except Exception:
                pass

    def play_bgm(self, track_name="menu"):
        if not self.enabled or self.bgm_volume <= 0.01:
            return
        path = self.bgm_paths.get(track_name)
        if not path:
            return
        try:
            if self.current_bgm == track_name and pygame.mixer.music.get_busy():
                return
            pygame.mixer.music.load(path)
            pygame.mixer.music.set_volume(0.0 if self.muted else self.bgm_volume)
            pygame.mixer.music.play(-1)
            self.current_bgm = track_name
        except Exception:
            pass

    def stop_bgm(self):
        self.current_bgm = None
        if self.enabled:
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass

    def pause_all(self):
        if self.enabled:
            try:
                pygame.mixer.pause()
                pygame.mixer.music.pause()
            except Exception:
                pass

    def resume_all(self):
        if self.enabled:
            try:
                pygame.mixer.unpause()
                pygame.mixer.music.unpause()
                pygame.mixer.music.set_volume(0.0 if self.muted else self.bgm_volume)
            except Exception:
                pass'''

replace_exact("audio.py", OLD_AUDIO, NEW_AUDIO, "self.bgm_paths = {}")

OLD_CAM = r'''import random
import pygame
from config import ARENA_W, ARENA_H, CYAN, GREEN, GOLD, RED, PURPLE, YELLOW, WHITE

_RADAR_BASE = None


class Camera2D:
    def __init__(self, view_w, view_h, arena_w, arena_h):
        self.view_w, self.view_h = float(view_w), float(view_h)
        self.arena_w, self.arena_h = float(arena_w), float(arena_h)
        self.x = self.y = 0.0
        self.zoom = self.min_zoom = min(self.view_w / self.arena_w, self.view_h / self.arena_h)

    def reset(self):
        self.x = self.y = 0.0
        self.zoom = 1.0

    def update(self, ships, mode="FOLLOW", shake=0.0):
        self.zoom = self.min_zoom
        sx = random.uniform(-shake, shake) if shake > 0.5 else 0.0
        sy = random.uniform(-shake, shake) if shake > 0.5 else 0.0
        self.x, self.y = sx, sy
        return sx, sy, self.zoom

    def visible_rect(self):
        return 0, 0, int(self.arena_w), int(self.arena_h)


def draw_radar_arrows(canvas, fonts, me_ship, targets, cam_x, cam_y, view_w, view_h, zoom):
    return


def draw_tactical_minimap(canvas, me_ship, allies, enemies, powerups, hazards):
    global _RADAR_BASE
    rx, ry, rad = 64, 122, 38'''

NEW_CAM = r'''import math
import random
import pygame
from config import ARENA_W, ARENA_H, CYAN, GREEN, GOLD, RED, PURPLE, YELLOW, WHITE
from fx import wrapped_delta
from platform_android import get_display_cutout_insets

_RADAR_BASE = None


class Camera2D:
    def __init__(self, view_w, view_h, arena_w, arena_h):
        self.view_w, self.view_h = float(view_w), float(view_h)
        self.arena_w, self.arena_h = float(arena_w), float(arena_h)
        self.x = self.y = 0.0
        self._cam_x = self._cam_y = 0.0
        self._last_cx = self._last_cy = None
        self.zoom = self.min_zoom = min(self.view_w / self.arena_w, self.view_h / self.arena_h)

    def reset(self):
        self.x = self.y = 0.0
        self._cam_x = self._cam_y = 0.0
        self._last_cx = self._last_cy = None
        self.zoom = self.min_zoom

    def update(self, ships, mode="FOLLOW", shake=0.0):
        alive = [s for s in (ships or ()) if s and getattr(s, "health", 0) > 0]
        if mode == "FOLLOW" and alive:
            cx = sum(s.x for s in alive) / len(alive)
            cy = sum(s.y for s in alive) / len(alive)
            vx = sum(getattr(s, "vx", 0.0) for s in alive) / len(alive)
            vy = sum(getattr(s, "vy", 0.0) for s in alive) / len(alive)
            spd = math.hypot(vx, vy)
            if self._last_cx is not None and (abs(cx - self._last_cx) > self.arena_w * 0.4 or abs(cy - self._last_cy) > self.arena_h * 0.4):
                self._cam_x = self._cam_y = 0.0
            self._last_cx, self._last_cy = cx, cy
            tgt_zoom = min(self.min_zoom * 1.12, max(self.min_zoom, self.min_zoom * (1.08 - min(0.08, spd * 0.006))))
            self.zoom += (tgt_zoom - self.zoom) * 0.08
            if self.arena_w > self.view_w:
                tx = max(0.0, min(self.arena_w - self.view_w, cx + vx * 8.0 - self.view_w * 0.5))
            else:
                tx = max(-18.0, min(18.0, (cx - self.arena_w * 0.5) * 0.03 + vx * 1.4))
            if self.arena_h > self.view_h:
                ty = max(0.0, min(self.arena_h - self.view_h, cy + vy * 8.0 - self.view_h * 0.5))
            else:
                ty = max(-12.0, min(12.0, (cy - self.arena_h * 0.5) * 0.03 + vy * 1.2))
            self._cam_x += (tx - self._cam_x) * 0.12
            self._cam_y += (ty - self._cam_y) * 0.12
        else:
            self.zoom += (self.min_zoom - self.zoom) * 0.1
            self._cam_x *= 0.85
            self._cam_y *= 0.85
        sx = random.uniform(-shake, shake) if shake > 0.5 else 0.0
        sy = random.uniform(-shake, shake) if shake > 0.5 else 0.0
        self.x, self.y = self._cam_x + sx, self._cam_y + sy
        return self.x, self.y, self.zoom

    def visible_rect(self):
        return int(self.x), int(self.y), int(self.view_w), int(self.view_h)


def draw_radar_arrows(canvas, fonts, me_ship, targets, cam_x, cam_y, view_w, view_h, zoom=1.0, arena_mode="walls"):
    if not me_ship or getattr(me_ship, "health", 0) <= 0 or not targets:
        return
    l_in, t_in, r_in, b_in = get_display_cutout_insets()
    min_x = max(26.0, l_in * 0.5 + 22.0)
    max_x = float(view_w) - max(26.0, r_in * 0.5 + 22.0)
    min_y = max(88.0, t_in * 0.5 + 84.0)
    max_y = float(view_h) - max(26.0, b_in * 0.5 + 22.0)
    cx_v, cy_v = (min_x + max_x) * 0.5, (min_y + max_y) * 0.5
    half_w, half_h = max(40.0, (max_x - min_x) * 0.5), max(40.0, (max_y - min_y) * 0.5)
    for tgt in targets:
        if isinstance(tgt, dict):
            hp = float(tgt.get("hp", 0))
            tx_w, ty_w = float(tgt.get("x", 0.0)), float(tgt.get("y", 0.0))
            is_b = bool(tgt.get("b"))
            t_side = tgt.get("sd", "right")
        else:
            hp = float(getattr(tgt, "health", 0))
            tx_w, ty_w = float(tgt.x), float(tgt.y)
            is_b = tgt.__class__.__name__ == "BossShip"
            t_side = getattr(tgt, "side", "right")
        if hp <= 0 or tgt is me_ship:
            continue
        sx, sy = tx_w - cam_x, ty_w - cam_y
        if min_x <= sx <= max_x and min_y <= sy <= max_y:
            continue
        if arena_mode == "warp":
            dx, dy = wrapped_delta(me_ship.x, me_ship.y, tx_w, ty_w, arena_mode)
        else:
            dx, dy = sx - cx_v, sy - cy_v
        dist = math.hypot(dx, dy)
        if dist < 1.0:
            continue
        ux, uy = dx / dist, dy / dist
        scale = min(half_w / max(1e-4, abs(ux)), half_h / max(1e-4, abs(uy)))
        ax = max(min_x, min(max_x, cx_v + ux * scale))
        ay = max(min_y, min(max_y, cy_v + uy * scale))
        col = GREEN if t_side == getattr(me_ship, "side", None) else (GOLD if is_b else RED)
        px, py = -uy, ux
        pts = [(int(ax + ux * 10), int(ay + uy * 10)), (int(ax - ux * 6 + px * 6), int(ay - uy * 6 + py * 6)), (int(ax - ux * 6 - px * 6), int(ay - uy * 6 - py * 6))]
        pygame.draw.polygon(canvas, col, pts)
        pygame.draw.polygon(canvas, WHITE, pts, 1)


def draw_tactical_minimap(canvas, me_ship, allies, enemies, powerups, hazards):
    global _RADAR_BASE
    l_in, t_in, _, _ = get_display_cutout_insets()
    rx, ry, rad = max(64, int(l_in * 0.5) + 52), max(122, int(t_in * 0.5) + 114), 38'''

replace_exact("camera.py", OLD_CAM, NEW_CAM, "def draw_radar_arrows(canvas, fonts, me_ship, targets, cam_x, cam_y, view_w, view_h, zoom=1.0, arena_mode=")

OLD_MH_HDR = r'''import math, random, pygame
from config import WIDTH, ARENA_W, ARENA_H, ROT_STEP, BOSS_KEYS, CYAN, MAGENTA, GREEN, YELLOW, GOLD, ORANGE, RED, PURPLE, WHITE, GRAY
from storage import unlock_achievement
from progression import advance_daily_mission
from fx import wrapped_delta, wrapped_dist, get_wrapped_positions, _get_glow, _ADD_FLAG
from entities import Spaceship, BossShip
from entities_world import PowerUp, DefenseDrone, HomingMissile
from campaign import CAMPAIGN_SECTORS

_ARENA_BG_CACHE, _HUD_TXT_CACHE, _ANN_IC_CACHE = {}, {}, {}
_ANN_SURF = pygame.Surface((540, 48), pygame.SRCALPHA)
_TUT_SURF = pygame.Surface((740, 66), pygame.SRCALPHA)

def _hud_txt(font, text, color):
    k = (id(font), str(text), tuple(color[:3]))
    s = _HUD_TXT_CACHE.get(k)
    if s is None:
        if len(_HUD_TXT_CACHE) > 120: _HUD_TXT_CACHE.clear()
        s = font.render(str(text), True, color); _HUD_TXT_CACHE[k] = s
    return s

def get_arena_bg(bg_surf, target_size):
    sw, sh = bg_surf.get_size(); tw, th = target_size
    if sw <= 0 or sh <= 0 or (sw, sh) == (tw, th): return bg_surf
    key = (id(bg_surf), tw, th); hit = _ARENA_BG_CACHE.get(key)
    if hit and hit[0] is bg_surf: return hit[1]
    if len(_ARENA_BG_CACHE) > 6: _ARENA_BG_CACHE.clear()
    sc = max(tw / float(sw), th / float(sh))
    scaled = pygame.transform.smoothscale(bg_surf, (max(tw, int(round(sw * sc))), max(th, int(round(sh * sc)))))
    cropped = scaled.subsurface(((scaled.get_width() - tw) // 2, (scaled.get_height() - th) // 2, tw, th)).copy()
    if pygame.display.get_surface() is not None: cropped = cropped.convert()
    _ARENA_BG_CACHE[key] = (bg_surf, cropped); return cropped'''

NEW_MH_HDR = r'''import math, random, pygame
from assets_loader import LRUDict
from config import WIDTH, ARENA_W, ARENA_H, ROT_STEP, BOSS_KEYS, CYAN, MAGENTA, GREEN, YELLOW, GOLD, ORANGE, RED, PURPLE, WHITE, GRAY
from storage import unlock_achievement
from progression import advance_daily_mission
from fx import wrapped_delta, wrapped_dist, get_wrapped_positions, _get_glow, _ADD_FLAG
from entities import Spaceship, BossShip
from entities_world import PowerUp, DefenseDrone, HomingMissile
from campaign import CAMPAIGN_SECTORS

_ARENA_BG_CACHE, _HUD_TXT_CACHE, _ANN_IC_CACHE = LRUDict(6), LRUDict(160), LRUDict(16)
_HUD_DYN_CACHE = {}
_ANN_SURF = None
_TUT_SURF = None
_HUD_BAR_BG = None


def _get_banner_surf(kind):
    global _ANN_SURF, _TUT_SURF
    has_disp = pygame.display.get_surface() is not None
    if kind == "ann":
        if _ANN_SURF is None:
            s = pygame.Surface((540, 48), pygame.SRCALPHA)
            _ANN_SURF = s.convert_alpha() if has_disp else s
        return _ANN_SURF
    if _TUT_SURF is None:
        s = pygame.Surface((740, 66), pygame.SRCALPHA)
        _TUT_SURF = s.convert_alpha() if has_disp else s
    return _TUT_SURF


def _hud_txt(font, text, color):
    k = (id(font), str(text), tuple(color[:3]))
    s = _HUD_TXT_CACHE.get_hit(k)
    if s is None:
        s = font.render(str(text), True, color)
        _HUD_TXT_CACHE[k] = s
    return s


def _hud_txt_throttled(slot_key, font, text, color, ttl_ms=110):
    now = pygame.time.get_ticks()
    col_t = tuple(color[:3])
    rec = _HUD_DYN_CACHE.get(slot_key)
    if rec is not None:
        ts, prev_t, prev_c, prev_s = rec
        if prev_t == text and prev_c == col_t:
            return prev_s
        if (now - ts) < ttl_ms:
            return prev_s
    s = font.render(str(text), True, color)
    _HUD_DYN_CACHE[slot_key] = (now, str(text), col_t, s)
    return s


def get_arena_bg(bg_surf, target_size):
    sw, sh = bg_surf.get_size(); tw, th = target_size
    if sw <= 0 or sh <= 0 or (sw, sh) == (tw, th): return bg_surf
    key = (id(bg_surf), tw, th); hit = _ARENA_BG_CACHE.get_hit(key)
    if hit and hit[0] is bg_surf: return hit[1]
    sc = max(tw / float(sw), th / float(sh))
    scaled = pygame.transform.smoothscale(bg_surf, (max(tw, int(round(sw * sc))), max(th, int(round(sh * sc)))))
    cropped = scaled.subsurface(((scaled.get_width() - tw) // 2, (scaled.get_height() - th) // 2, tw, th)).copy()
    if pygame.display.get_surface() is not None: cropped = cropped.convert()
    _ARENA_BG_CACHE[key] = (bg_surf, cropped); return cropped'''

replace_exact("match_helpers.py", OLD_MH_HDR, NEW_MH_HDR, "def _hud_txt_throttled(")

OLD_HUD_TOP = r'''def draw_match_hud(canvas, fonts, me_ship, opp_ship, mode, wave_num, score, combo, sector_title, bg_name, kill_feed=None, fps_val=0):
    pygame.draw.rect(canvas, (7, 11, 22), (0, 0, WIDTH, 74))
    pygame.draw.line(canvas, (20, 40, 75), (0, 72), (WIDTH, 72), 3); pygame.draw.line(canvas, CYAN, (0, 73), (WIDTH, 73), 1)
    hp_r, sh_r = max(0.0, me_ship.health / max(1.0, me_ship.max_hp)), max(0.0, me_ship.shield / max(1.0, me_ship.max_shield))
    od_r = 1.0 if (me_ship.overdrive_timer > 0 or getattr(me_ship, "ult_ready", False)) else (me_ship.overdrive_charge / 100.0)
    canvas.blit(_hud_txt(fonts["small"], f"{'P1' if mode == 'LOCAL2P' else 'YOU'}: {me_ship.name.upper()}", CYAN), (22, 5))
    canvas.blit(_hud_txt(fonts["tiny"], f"{int(me_ship.health)}/{int(me_ship.max_hp)}  SH:{int(me_ship.shield)}", WHITE), (188, 6))'''

NEW_HUD_TOP = r'''def draw_match_hud(canvas, fonts, me_ship, opp_ship, mode, wave_num, score, combo, sector_title, bg_name, kill_feed=None, fps_val=0):
    global _HUD_BAR_BG
    if _HUD_BAR_BG is None:
        bar = pygame.Surface((WIDTH, 74))
        bar.fill((7, 11, 22))
        pygame.draw.line(bar, (20, 40, 75), (0, 71), (WIDTH, 71), 3)
        pygame.draw.line(bar, CYAN, (0, 73), (WIDTH, 73), 1)
        _HUD_BAR_BG = bar.convert() if pygame.display.get_surface() is not None else bar
    canvas.blit(_HUD_BAR_BG, (0, 0))
    hp_r, sh_r = max(0.0, me_ship.health / max(1.0, me_ship.max_hp)), max(0.0, me_ship.shield / max(1.0, me_ship.max_shield))
    od_r = 1.0 if (me_ship.overdrive_timer > 0 or getattr(me_ship, "ult_ready", False)) else (me_ship.overdrive_charge / 100.0)
    canvas.blit(_hud_txt(fonts["small"], f"{'P1' if mode == 'LOCAL2P' else 'YOU'}: {me_ship.name.upper()}", CYAN), (22, 5))
    canvas.blit(_hud_txt_throttled("p1_v", fonts["tiny"], f"{int(me_ship.health)}/{int(me_ship.max_hp)}  SH:{int(me_ship.shield)}", WHITE, 95), (188, 6))'''

replace_exact("match_helpers.py", OLD_HUD_TOP, NEW_HUD_TOP, "_HUD_BAR_BG")

replace_exact(
    "match_helpers.py",
    r'''    if fps_val > 0: canvas.blit(_hud_txt(fonts["tiny"], f"{int(fps_val)} FPS", GREEN if fps_val >= 50 else YELLOW), (WIDTH - 86, 56))''',
    r'''    if fps_val > 0: canvas.blit(_hud_txt_throttled("fps", fonts["tiny"], f"{int(fps_val)} FPS", GREEN if fps_val >= 50 else YELLOW, 220), (WIDTH - 86, 56))''',
    '_hud_txt_throttled("fps"',
)

OLD_ANN_TUT = r'''def draw_announcer_banner(canvas, fonts, txt, col, timer, ui_icons=None):
    if timer <= 0 or not txt: return
    bg_a, rim_a = min(72, timer * 5), min(195, timer * 10); _ANN_SURF.fill((0, 0, 0, 0))
    pygame.draw.rect(_ANN_SURF, (8, 14, 28, bg_a), (0, 0, 540, 48), border_radius=12)
    pygame.draw.rect(_ANN_SURF, (*col[:3], rim_a), (0, 0, 540, 48), 2, border_radius=12)
    ik = None
    if ui_icons:
        u = txt.upper()
        ik = "boss_skull" if ("BOSS" in u or "WARNING" in u or "OVERLORD" in u) else ("ks_double" if "DOUBLE" in u else ("ks_triple" if "TRIPLE" in u else ("ks_godlike" if "GODLIKE" in u else ("ks_hypernova" if ("HYPERNOVA" in u or "OBLITERATED" in u) else None))))
    ic = (_ANN_IC_CACHE.get(ik) or _ANN_IC_CACHE.setdefault(ik, pygame.transform.smoothscale(ui_icons[ik], (36, 36)))) if (ik and ui_icons and ui_icons.get(ik)) else None
    ts = _hud_txt(fonts["h2"], txt, col); sh = _hud_txt(fonts["h2"], txt, (6, 10, 20))
    _ANN_SURF.set_alpha(min(220, timer * 12))
    if ic:
        sx = 270 - (44 + ts.get_width()) // 2; _ANN_SURF.blit(ic, (sx, 6))
        _ANN_SURF.blit(sh, (sx + 45, 25 - ts.get_height() // 2)); _ANN_SURF.blit(ts, (sx + 44, 24 - ts.get_height() // 2))
    else:
        _ANN_SURF.blit(sh, (271 - ts.get_width() // 2, 25 - ts.get_height() // 2)); _ANN_SURF.blit(ts, (270 - ts.get_width() // 2, 24 - ts.get_height() // 2))
    canvas.blit(_ANN_SURF, (WIDTH // 2 - 270, 76))

def draw_tutorial_banner(canvas, fonts, timer_frames):
    if timer_frames <= 0: return
    bg_a, rim_a = min(84, timer_frames * 3), min(200, timer_frames * 5); _TUT_SURF.fill((0, 0, 0, 0))
    pygame.draw.rect(_TUT_SURF, (10, 18, 34, bg_a), (0, 0, 740, 66), border_radius=12)
    pygame.draw.rect(_TUT_SURF, (0, 240, 255, rim_a), (0, 0, 740, 66), 2, border_radius=12)
    t1, t2 = _hud_txt(fonts["small"], "LEFT STICK: STEER & SPRINT  |  DRAG FIRE: 360 AIM STICK", GOLD), _hud_txt(fonts["tiny"], "DODGE CLOSE TO BULLETS FOR GRAZE +ULT! COLLECT SHARD ORBS!", WHITE)
    _TUT_SURF.blit(t1, (370 - t1.get_width() // 2, 10)); _TUT_SURF.blit(t2, (370 - t2.get_width() // 2, 38)); canvas.blit(_TUT_SURF, (WIDTH // 2 - 370, 78))'''

NEW_ANN_TUT = r'''def draw_announcer_banner(canvas, fonts, txt, col, timer, ui_icons=None):
    if timer <= 0 or not txt: return
    ann_s = _get_banner_surf("ann")
    bg_a, rim_a = min(72, timer * 5), min(195, timer * 10); ann_s.fill((0, 0, 0, 0))
    pygame.draw.rect(ann_s, (8, 14, 28, bg_a), (0, 0, 540, 48), border_radius=12)
    pygame.draw.rect(ann_s, (*col[:3], rim_a), (0, 0, 540, 48), 2, border_radius=12)
    ik = None
    if ui_icons:
        u = txt.upper()
        ik = "boss_skull" if ("BOSS" in u or "WARNING" in u or "OVERLORD" in u) else ("ks_double" if "DOUBLE" in u else ("ks_triple" if "TRIPLE" in u else ("ks_godlike" if "GODLIKE" in u else ("ks_hypernova" if ("HYPERNOVA" in u or "OBLITERATED" in u) else None))))
    ic = (_ANN_IC_CACHE.get_hit(ik) or _ANN_IC_CACHE.setdefault(ik, pygame.transform.smoothscale(ui_icons[ik], (36, 36)))) if (ik and ui_icons and ui_icons.get(ik)) else None
    ts = _hud_txt(fonts["h2"], txt, col); sh = _hud_txt(fonts["h2"], txt, (6, 10, 20))
    ann_s.set_alpha(min(220, timer * 12))
    if ic:
        sx = 270 - (44 + ts.get_width()) // 2; ann_s.blit(ic, (sx, 6))
        ann_s.blit(sh, (sx + 45, 25 - ts.get_height() // 2)); ann_s.blit(ts, (sx + 44, 24 - ts.get_height() // 2))
    else:
        ann_s.blit(sh, (271 - ts.get_width() // 2, 25 - ts.get_height() // 2)); ann_s.blit(ts, (270 - ts.get_width() // 2, 24 - ts.get_height() // 2))
    canvas.blit(ann_s, (WIDTH // 2 - 270, 76))

def draw_tutorial_banner(canvas, fonts, timer_frames):
    if timer_frames <= 0: return
    tut_s = _get_banner_surf("tut")
    bg_a, rim_a = min(84, timer_frames * 3), min(200, timer_frames * 5); tut_s.fill((0, 0, 0, 0))
    pygame.draw.rect(tut_s, (10, 18, 34, bg_a), (0, 0, 740, 66), border_radius=12)
    pygame.draw.rect(tut_s, (0, 240, 255, rim_a), (0, 0, 740, 66), 2, border_radius=12)
    t1, t2 = _hud_txt(fonts["small"], "LEFT STICK: STEER & SPRINT  |  DRAG FIRE: 360 AIM STICK", GOLD), _hud_txt(fonts["tiny"], "DODGE CLOSE TO BULLETS FOR GRAZE +ULT! COLLECT SHARD ORBS!", WHITE)
    tut_s.blit(t1, (370 - t1.get_width() // 2, 10)); tut_s.blit(t2, (370 - t2.get_width() // 2, 38)); canvas.blit(tut_s, (WIDTH // 2 - 370, 78))'''

replace_exact("match_helpers.py", OLD_ANN_TUT, NEW_ANN_TUT, 'ann_s = _get_banner_surf("ann")')

replace_exact(
    "match_helpers.py",
    r'''    shp.max_hp, shp.max_shield = max(1.0, float(sd.get("mhp", shp.max_hp))), max(1.0, float(sd.get("msh", shp.max_shield)))
    shp.health, shp.shield = float(sd["hp"]), float(sd["sh"])''',
    r'''    prev_sh = float(getattr(shp, "shield", 0.0))
    shp.max_hp, shp.max_shield = max(1.0, float(sd.get("mhp", shp.max_hp))), max(1.0, float(sd.get("msh", shp.max_shield)))
    shp.health, shp.shield = float(sd["hp"]), float(sd["sh"])
    if shp.shield < prev_sh - 0.5:
        shp.shield_flash = 18''',
    "shp.shield_flash = 18",
)

OLD_MC_COMPACT = r'''    for b in bullets[:]:
        b["x"] += b["vx"]
        b["y"] += b["vy"]
        b["life"] -= 1'''

NEW_MC_COMPACT = r'''    keep_b, flak_b = [], []
    for b in bullets:
        b["x"] += b["vx"]
        b["y"] += b["vy"]
        b["life"] -= 1'''

replace_exact("match_combat.py", OLD_MC_COMPACT, NEW_MC_COMPACT, "keep_b, flak_b = [], []")

OLD_MC_B_END = r'''        elif b["x"] < 0 or b["x"] > ARENA_W or b["y"] < 72 or b["y"] > ARENA_H:
            if b.get("shape") == "flak":
                _burst_flak(b, bullets)
            bullets.remove(b)
            continue
        if b["life"] <= 0:
            if b.get("shape") == "flak":
                _burst_flak(b, bullets)
            bullets.remove(b)
            continue'''

NEW_MC_B_END = r'''        elif b["x"] < 0 or b["x"] > ARENA_W or b["y"] < 72 or b["y"] > ARENA_H:
            if b.get("shape") == "flak":
                _burst_flak(b, flak_b)
            continue
        if b["life"] <= 0:
            if b.get("shape") == "flak":
                _burst_flak(b, flak_b)
            continue'''

replace_exact("match_combat.py", OLD_MC_B_END, NEW_MC_B_END, "_burst_flak(b, flak_b)")

OLD_MC_FLAK_HIT = r'''                if b.get("shape") == "flak":
                    _burst_flak(b, bullets)
                if is_lan_host:'''

NEW_MC_FLAK_HIT = r'''                if b.get("shape") == "flak":
                    _burst_flak(b, flak_b)
                if is_lan_host:'''

replace_exact("match_combat.py", OLD_MC_FLAK_HIT, NEW_MC_FLAK_HIT, "_burst_flak(b, flak_b)\n                if is_lan_host:")

OLD_MC_HIT_END = r'''        if hit_done and b in bullets:
            bullets.remove(b)
            continue

        for ast in asteroids[:]:
            if ast.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                ast.hp -= b["damage"]
                ast.hit_flash = 3
                ast._last_hitter = b.get("owner")
                if b in bullets:
                    bullets.remove(b)
                if ast.hp <= 0:
                    _destroy_asteroid(ast, asteroids, assets, fx, sfx, db, allow_meta, is_lan_host, lan_sess, on_shard_cb, p1_ref)
                break

    for m in missiles[:]:
        if not m.update(arena_mode, fx):
            missiles.remove(m)
            continue
        for shp in all_ships:
            if shp.side != m.side and getattr(shp, "downed_timer", 0) == 0 and shp.hits_point(m.x, m.y, m.radius, arena_mode):
                shp.take_damage(m.damage, fx, sfx, source_ship=m.owner, grant_invuln=False)
                fx.add_explosion_sprite(m.x, m.y, 108)
                fx.add_shockwave(m.x, m.y, ORANGE, 85)
                fx.trigger_shake(7, 2)
                if shp is p1_ref: fx.trigger_edge_flash(RED, 8); trigger_haptic(haptics_on, 24)
                sfx.play("explosion")
                if is_lan_host:
                    emit_lan_fx(lan_sess, {"t": "exp", "x": round(m.x, 1), "y": round(m.y, 1), "c": list(ORANGE), "r": 80, "sh": 7})
                    emit_lan_fx(lan_sess, {"t": "sfx", "k": "explosion"})
                if (m.owner is p1_ref or (p1_ref and m.side == p1_ref.side)) and allow_meta and not m.is_drone:
                    unlock_achievement(db, "missile_ace", fx.add_achievement_toast)
                missiles.remove(m)
                break'''

NEW_MC_HIT_END = r'''        if hit_done:
            continue

        ast_hit = False
        for ast in asteroids[:]:
            if ast.hits_point(b["x"], b["y"], b["radius"], arena_mode):
                ast.hp -= b["damage"]
                ast.hit_flash = 3
                ast._last_hitter = b.get("owner")
                ast_hit = True
                if ast.hp <= 0:
                    _destroy_asteroid(ast, asteroids, assets, fx, sfx, db, allow_meta, is_lan_host, lan_sess, on_shard_cb, p1_ref)
                break
        if not ast_hit:
            keep_b.append(b)
    if flak_b:
        keep_b.extend(flak_b)
    bullets[:] = keep_b

    keep_m = []
    for m in missiles:
        if not m.update(arena_mode, fx):
            continue
        m_hit = False
        for shp in all_ships:
            if shp.side != m.side and getattr(shp, "downed_timer", 0) == 0 and shp.hits_point(m.x, m.y, m.radius, arena_mode):
                shp.take_damage(m.damage, fx, sfx, source_ship=m.owner, grant_invuln=False)
                fx.add_explosion_sprite(m.x, m.y, 108)
                fx.add_shockwave(m.x, m.y, ORANGE, 85)
                fx.trigger_shake(7, 2)
                if shp is p1_ref: fx.trigger_edge_flash(RED, 8); trigger_haptic(haptics_on, 24)
                sfx.play("explosion")
                if is_lan_host:
                    emit_lan_fx(lan_sess, {"t": "exp", "x": round(m.x, 1), "y": round(m.y, 1), "c": list(ORANGE), "r": 80, "sh": 7})
                    emit_lan_fx(lan_sess, {"t": "sfx", "k": "explosion"})
                if (m.owner is p1_ref or (p1_ref and m.side == p1_ref.side)) and allow_meta and not m.is_drone:
                    unlock_achievement(db, "missile_ace", fx.add_achievement_toast)
                m_hit = True
                break
        if not m_hit:
            keep_m.append(m)
    missiles[:] = keep_m'''

replace_exact("match_combat.py", OLD_MC_HIT_END, NEW_MC_HIT_END, "bullets[:] = keep_b")

replace_exact(
    "main.py",
    r'''from camera import Camera2D, draw_tactical_minimap''',
    r'''from camera import Camera2D, draw_tactical_minimap, draw_radar_arrows''',
    "draw_tactical_minimap, draw_radar_arrows",
)

replace_exact(
    "main.py",
    r'''def _warm_list(ships):
    if is_android(): return
    for s in ships:
        if s: prewarm_ship_rot((s.high_img, s.flash_img, s.prev_img, s.hud_img, s.rot_hi, s.rot_fl))''',
    r'''def _warm_list(ships):
    for s in ships[:8]:
        if s:
            rhi, rfl = prewarm_ship_rot((s.high_img, s.flash_img, s.prev_img, s.hud_img, s.rot_hi, s.rot_fl))[4:6]
            s.rot_hi, s.rot_fl = rhi, rfl''',
    "s.rot_hi, s.rot_fl = rhi, rfl",
)

replace_exact(
    "main.py",
    r'''        draw_tactical_minimap(canvas, me_ship, allies, (lan_en if is_coop else enemies) if is_lan_client else enemies, lan_pu if is_lan_client else powerups, hazards)''',
    r'''        radar_tgts = (lan_en if is_coop else enemies) if is_lan_client else enemies
        draw_radar_arrows(canvas, fonts, me_ship, radar_tgts, cx, cy, WIDTH, HEIGHT, 1.0, arena_mode)
        draw_tactical_minimap(canvas, me_ship, allies, radar_tgts, lan_pu if is_lan_client else powerups, hazards)''',
    "draw_radar_arrows(canvas, fonts, me_ship, radar_tgts",
)
PYEOF

python3 -m py_compile *.py
if command -v node >/dev/null 2>&1; then
  node --check cloudflare_online/worker.js
  node --check cloudflare_worker/worker.js
fi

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
            if isinstance(x, _Rect): self.x, self.y, self.width, self.height = x.x, x.y, x.width, x.height
            elif isinstance(x, (tuple, list)): self.x, self.y, self.width, self.height = int(x[0]), int(x[1]), int(x[2]), int(x[3])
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
        def clip(self, o):
            x0, y0 = max(self.x, o.x), max(self.y, o.y)
            x1, y1 = min(self.right, o.right), min(self.bottom, o.bottom)
            return _Rect(x0, y0, max(0, x1 - x0), max(0, y1 - y0))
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
    _tk = [1000]
    pg.time = types.SimpleNamespace(get_ticks=lambda: _tk[0], wait=lambda ms: None, Clock=lambda: None)
    pg.display = types.SimpleNamespace(get_surface=lambda: None)
    pg.event = types.SimpleNamespace(get=lambda: [], clear=lambda: None)
    _loads, _snd_calls, _busy = [], [], [False]
    def _m_load(p): _loads.append(p)
    def _m_play(*a): _busy[0] = True
    def _m_stop(): _busy[0] = False
    pg.mixer = types.SimpleNamespace(
        get_init=lambda: True, set_num_channels=lambda *a: None,
        music=types.SimpleNamespace(load=_m_load, play=_m_play, stop=_m_stop, set_volume=lambda *a: None, get_busy=lambda: _busy[0], pause=lambda: None, unpause=lambda: None, fadeout=lambda *a: None),
        Sound=lambda p: _snd_calls.append(p) or types.SimpleNamespace(play=lambda *x: None, set_volume=lambda *x: None),
    )
    pg.image = types.SimpleNamespace(fromstring=lambda *a: _Surf((64, 64)), load=lambda *a: _Surf((64, 64)))
    pg.mask = types.SimpleNamespace(from_surface=lambda s: types.SimpleNamespace(to_surface=lambda **kw: _Surf(s.get_size())))
    pg.error = RuntimeError
    sys.modules["pygame"] = pg
    pygame = pg

import audio
import camera
import match_helpers

orig_resolve = audio.resolve_asset
audio.resolve_asset = lambda *parts: "/tmp/fake_bgm.ogg" if (len(parts) >= 2 and str(parts[1]).startswith("bgm_")) else None
if has_real_pygame:
    print("[SKIP] audio mixer.music mock skipped when real pygame is installed")
else:
    sb = audio.SoundBank(0.7, 0.5, False)
    sb.play_bgm("menu")
    sb.play_bgm("menu")
    sb.play_bgm("boss")
    assert sb.bgm_paths.get("menu") == "/tmp/fake_bgm.ogg"
    assert len(_loads) == 2 and not _snd_calls
    sb.play_bgm("missing_track")
    sb.stop_bgm()
    assert sb.current_bgm is None
    print("[PASS] audio.py streams BGM via mixer.music and skips redundant reload")
audio.resolve_asset = orig_resolve

cam = camera.Camera2D(1280, 720, 2000, 1200)
s_f = types.SimpleNamespace(x=1200.0, y=700.0, vx=6.0, vy=3.0, health=100.0)
x1, y1, z1 = cam.update([s_f], "FOLLOW", 0.0)
assert 0.0 < x1 < 400.0 and z1 > cam.min_zoom - 0.01

drawn_arrows = []
orig_poly = pygame.draw.polygon
pygame.draw.polygon = lambda surf, col, pts, w=0: drawn_arrows.append(pts) if w == 0 else None
try:
    t_on = types.SimpleNamespace(x=500.0, y=360.0, health=50.0, side="right")
    t_off = types.SimpleNamespace(x=1900.0, y=1100.0, health=50.0, side="right")
    camera.draw_radar_arrows(pygame.Surface((1280, 720)), {}, s_f, [t_on, t_off], 0.0, 0.0, 1280, 720, 1.0, "walls")
    assert len(drawn_arrows) == 1
    for px, py in drawn_arrows[0]:
        assert 0 <= px <= 1280 and 60 <= py <= 720
finally:
    pygame.draw.polygon = orig_poly
print("[PASS] camera.py smooth FOLLOW + draw_radar_arrows clamped edge chevrons")

f_cnt = [0]
class _FakeFont:
    def render(self, t, aa, c):
        f_cnt[0] += 1
        return pygame.Surface((len(t) * 8, 18))

ff = _FakeFont()
surf_a = match_helpers._hud_txt_throttled("hp", ff, "100/100", (255, 255, 255), 100)
surf_b = match_helpers._hud_txt_throttled("hp", ff, "100/100", (255, 255, 255), 100)
assert surf_a is surf_b and f_cnt[0] == 1
if not has_real_pygame:
    _tk[0] += 150
    surf_c = match_helpers._hud_txt_throttled("hp", ff, "90/100", (255, 255, 255), 100)
    assert surf_c is not surf_a and f_cnt[0] == 2
print("[PASS] match_helpers HUD dynamic text cache hits and refreshes")
PYEOF

trap - ERR
echo "[DONE] upgrade_p3b_audio_cam_hud.sh completed."