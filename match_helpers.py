import math, random, pygame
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
    _ARENA_BG_CACHE[key] = (bg_surf, cropped); return cropped

def handle_ship_pair_collision(s1, s2, fx, sfx, arena_mode="walls"):
    if not s1 or not s2 or s1.health <= 0 or s2.health <= 0 or getattr(s1, "downed_timer", 0) > 0 or getattr(s2, "downed_timer", 0) > 0: return
    dx, dy = wrapped_delta(s1.x, s1.y, s2.x, s2.y, arena_mode); dist, min_d = math.hypot(dx, dy), s1.radius + s2.radius
    if 0 < dist < min_d:
        nx, ny = dx / dist, dy / dist; ov = (min_d - dist) * 0.5
        s1.x -= nx * ov; s1.y -= ny * ov; s2.x += nx * ov; s2.y += ny * ov
        if arena_mode == "warp": s1.x %= ARENA_W; s1.y %= ARENA_H; s2.x %= ARENA_W; s2.y %= ARENA_H
        vel_along = (s2.vx - s1.vx) * nx + (s2.vy - s1.vy) * ny
        if vel_along < 0:
            imp = -vel_along * 0.85; s1.vx -= imp * nx; s1.vy -= imp * ny; s2.vx += imp * nx; s2.vy += imp * ny
            if s1.side != s2.side:
                if "thorns" in getattr(s1, "chips", ()): s2.take_damage(7.0, fx, sfx, s1, False)
                if "thorns" in getattr(s2, "chips", ()): s1.take_damage(7.0, fx, sfx, s2, False)
            fx.add_particles((s1.x + s2.x) * 0.5, (s1.y + s2.y) * 0.5, CYAN, 7, (1, 4), 10); sfx.play("hit", min_gap=0.12)

def draw_bullet_fx(surface, b, proj_assets=None, fast_mode=False):
    bx, by = int(b["x"]), int(b["y"])
    col, shape, r = tuple(b.get("color", CYAN)), b.get("shape", "bolt"), max(2, int(b.get("radius", 4)))
    if not fast_mode and (_ADD_FLAG != 0 or shape in ('orb', 'flak', 'rail') or r >= 5):
        gl = _get_glow(col, max(6, r * 2)); surface.blit(gl, (bx - gl.get_width() // 2, by - gl.get_height() // 2), special_flags=_ADD_FLAG)
    if proj_assets:
        if shape == "flak" and proj_assets.get("flak"): im = proj_assets["flak"]; surface.blit(im, im.get_rect(center=(bx, by)).topleft); return
        if shape == "rail" and proj_assets.get("katana_rots"):
            im = proj_assets["katana_rots"][int(round(float(b.get("angle", 0)) / float(ROT_STEP)) * ROT_STEP) % 360]
            surface.blit(im, im.get_rect(center=(bx, by)).topleft); return
        if shape == "orb" and proj_assets.get("plasma") and r >= 5:
            im = proj_assets["plasma"]; surface.blit(im, im.get_rect(center=(bx, by)).topleft); return
    if shape in ("bolt", "rail") and "vx" in b:
        vx, vy = b["vx"], b["vy"]; spd = max(1.0, math.hypot(vx, vy)); ln = 18 if shape == "rail" else 11; nx, ny = vx / spd, vy / spd
        pygame.draw.line(surface, col, (int(bx - nx * ln), int(by - ny * ln)), (int(bx + nx * 4), int(by + ny * 4)), 4 if shape == "rail" else 3)
        pygame.draw.circle(surface, WHITE, (bx, by), max(1, r - 1))
    elif shape == "flak": pygame.draw.circle(surface, MAGENTA, (bx, by), r + 2); pygame.draw.circle(surface, WHITE, (bx, by), max(2, r - 2))
    else: pygame.draw.circle(surface, col, (bx, by), r + 1); pygame.draw.circle(surface, WHITE, (bx, by), max(1, r // 2))

def draw_threat_arrows(canvas, me_ship, missiles, arena_mode):
    if not me_ship or me_ship.health <= 0: return
    for m in missiles:
        if m.side == me_ship.side: continue
        d = wrapped_dist(me_ship.x, me_ship.y, m.x, m.y, arena_mode)
        if 45 < d < 320:
            dx, dy = wrapped_delta(me_ship.x, me_ship.y, m.x, m.y, arena_mode); rad = math.atan2(-dy, dx)
            cx, cy = me_ship.x + math.cos(rad) * 52, me_ship.y - math.sin(rad) * 52
            pygame.draw.polygon(canvas, RED, [(int(cx + math.cos(rad) * 10), int(cy - math.sin(rad) * 10)),
                                              (int(cx + math.cos(rad + 2.3) * 8), int(cy - math.sin(rad + 2.3) * 8)),
                                              (int(cx + math.cos(rad - 2.3) * 8), int(cy - math.sin(rad - 2.3) * 8))])

def trigger_killstreak(ship, streak, enemies, missiles, fx, sfx, arena_mode):
    if not ship or ship.health <= 0: return None
    if streak == 3: ship.overdrive_timer = max(ship.overdrive_timer, 180); fx.add_text(ship.x, ship.y - 42, "3-KILL: OVERCLOCK!", CYAN); return "3-KILLSTREAK: OVERCLOCK!"
    if streak == 5: ship.shield = ship.max_shield; ship.missiles = min(ship.max_missiles, ship.missiles + 1); fx.add_shockwave(ship.x, ship.y, GREEN, 110); fx.add_text(ship.x, ship.y - 42, "5-KILL: AEGIS + MSL!", GREEN); return "5-KILLSTREAK: AEGIS REFILL!"
    if streak == 7:
        valid = [e for e in (enemies or ()) if e.health > 0]
        tgt = min(valid, key=lambda e: wrapped_dist(ship.x, ship.y, e.x, e.y, arena_mode)) if valid else None
        for off in (-30, -10, 10, 30): missiles.append(HomingMissile(ship.x, ship.y, (ship.angle + off) % 360, ship.side, tgt, GOLD, ship, 20.0, True, getattr(ship, "proj_assets", None)))
        sfx.play("missile"); fx.add_text(ship.x, ship.y - 42, "7-KILL: PREDATOR SALVO!", GOLD); return "7-KILLSTREAK: PREDATOR SALVO!"
    if streak >= 10 and streak % 5 == 0:
        ship.fever_timer = 600; fx.add_shockwave(ship.x, ship.y, MAGENTA, 260); sfx.play("nuke")
        for en in (enemies or ()):
            if en.health > 0: en.take_damage(45.0, fx, sfx, ship, False)
        fx.add_text(ship.x, ship.y - 44, "HYPERNOVA: 2X SHARDS!", MAGENTA); return f"{streak}-KILL: 2X SHARDS FEVER!"
    return None

VOICE_MIC_RECT = pygame.Rect(24, 172, 92, 36)
VOICE_SPK_RECT = pygame.Rect(24, 214, 92, 32)

def draw_voice_hud(canvas, fonts, voice):
    if not voice: return
    tx = voice.is_transmitting()
    mc = GREEN if tx else (GOLD if voice.mic_mode == "PTT" else GRAY)
    pygame.draw.rect(canvas, (10, 18, 34), VOICE_MIC_RECT, border_radius=8)
    pygame.draw.rect(canvas, mc, VOICE_MIC_RECT, 2, border_radius=8)
    mt = _hud_txt(fonts["tiny"], f"MIC:{voice.mic_mode}", mc)
    canvas.blit(mt, (VOICE_MIC_RECT.centerx - mt.get_width() // 2, VOICE_MIC_RECT.centery - mt.get_height() // 2))
    sc = RED if voice.spk_muted else CYAN
    pygame.draw.rect(canvas, (10, 18, 34), VOICE_SPK_RECT, border_radius=8)
    pygame.draw.rect(canvas, sc, VOICE_SPK_RECT, 1, border_radius=8)
    st = _hud_txt(fonts["tiny"], "SPK:OFF" if voice.spk_muted else "SPK:ON", sc)
    canvas.blit(st, (VOICE_SPK_RECT.centerx - st.get_width() // 2, VOICE_SPK_RECT.centery - st.get_height() // 2))
    yy = 252
    for _, nm, lv in voice.get_active_speakers()[:3]:
        pr = pygame.Rect(24, yy, 134, 24)
        pygame.draw.rect(canvas, (12, 36, 28), pr, border_radius=6)
        pygame.draw.rect(canvas, GREEN, pr, 1, border_radius=6)
        canvas.blit(_hud_txt(fonts["tiny"], nm[:8], GREEN), (pr.x + 8, pr.y + 3))
        for bi in range(4):
            bh = 4 + int((lv / 100.0) * 12 * ((bi % 2) + 1))
            pygame.draw.rect(canvas, GREEN, (pr.right - 28 + bi * 5, pr.bottom - 5 - bh, 3, bh))
        yy += 27

def draw_match_hud(canvas, fonts, me_ship, opp_ship, mode, wave_num, score, combo, sector_title, bg_name, kill_feed=None, fps_val=0):
    pygame.draw.rect(canvas, (7, 11, 22), (0, 0, WIDTH, 74))
    pygame.draw.line(canvas, (20, 40, 75), (0, 72), (WIDTH, 72), 3); pygame.draw.line(canvas, CYAN, (0, 73), (WIDTH, 73), 1)
    hp_r, sh_r = max(0.0, me_ship.health / max(1.0, me_ship.max_hp)), max(0.0, me_ship.shield / max(1.0, me_ship.max_shield))
    od_r = 1.0 if (me_ship.overdrive_timer > 0 or getattr(me_ship, "ult_ready", False)) else (me_ship.overdrive_charge / 100.0)
    canvas.blit(_hud_txt(fonts["small"], f"{'P1' if mode == 'LOCAL2P' else 'YOU'}: {me_ship.name.upper()}", CYAN), (22, 5))
    canvas.blit(_hud_txt(fonts["tiny"], f"{int(me_ship.health)}/{int(me_ship.max_hp)}  SH:{int(me_ship.shield)}", WHITE), (188, 6))
    for bx, by, bw, bh, r, fg, bg in ((22, 28, 270, 13, hp_r, GREEN if hp_r > 0.3 else RED, (28, 14, 22)),
                                      (22, 44, 270, 9, sh_r, CYAN, (12, 24, 42)), (22, 56, 270, 7, od_r, GOLD, (32, 24, 10))):
        pygame.draw.rect(canvas, bg, (bx, by, bw, bh), border_radius=4)
        if r > 0:
            fw = max(4, int(bw * r))
            pygame.draw.rect(canvas, fg, (bx, by, fw, bh), border_radius=4)
            pygame.draw.line(canvas, WHITE, (bx + 2, by + 1), (bx + fw - 2, by + 1), 1)
    for sx in range(76, 292, 54): pygame.draw.line(canvas, (7, 11, 22), (sx, 28), (sx, 41), 2)
    if getattr(me_ship, 'ult_ready', False) or me_ship.overdrive_timer > 0:
        ut = 'OVERDRIVE!' if me_ship.overdrive_timer > 0 else 'ULT READY!'
        canvas.blit(_hud_txt(fonts['tiny'], ut, GOLD), (302, 46))
    if getattr(me_ship, "fever_timer", 0) > 0: canvas.blit(_hud_txt(fonts["tiny"], "2X SHARDS FEVER!", MAGENTA), (116, 82))
    elif getattr(me_ship, "graze_count", 0) > 0: canvas.blit(_hud_txt(fonts["tiny"], f"GRAZE x{me_ship.graze_count}", CYAN), (116, 82))
    if mode in ("WAVE", "CAMPAIGN", "COOP_WAVE", "BOSS_RAID", "COOP_CAMP", "BOSS_RUSH", "TDM_2V2"):
        top_lbl = sector_title if mode in ("CAMPAIGN", "COOP_CAMP") else (f"BOSS RUSH {wave_num}" if mode == "BOSS_RUSH" else f"WAVE {wave_num}  |  SCORE {score}")
        t_c = _hud_txt(fonts["ui_bold"], top_lbl, GOLD); canvas.blit(t_c, (WIDTH // 2 - t_c.get_width() // 2, 10))
        t_s = _hud_txt(fonts["tiny"], f"COMBO {combo}x  |  {bg_name}" if combo > 1 else f"SECTOR: {bg_name}", YELLOW if combo > 1 else GRAY)
        canvas.blit(t_s, (WIDTH // 2 - t_s.get_width() // 2, 42))
    else:
        t_c = _hud_txt(fonts["ui_bold"], f"{'FFA DUEL' if mode == 'DUEL' else f'{mode} DUEL'}  |  {bg_name}", GOLD)
        canvas.blit(t_c, (WIDTH // 2 - t_c.get_width() // 2, 22))
    if opp_ship and opp_ship.health > 0:
        rx = WIDTH - 292; hp2_r, sh2_r = max(0.0, opp_ship.health / max(1.0, opp_ship.max_hp)), max(0.0, opp_ship.shield / max(1.0, opp_ship.max_shield))
        is_b = isinstance(opp_ship, BossShip) or opp_ship.__class__.__name__ == "BossShip" or getattr(opp_ship, "is_boss", False)
        b_lbl = opp_ship.name.upper()
        if is_b: b_lbl = "STAGGERED! 2X DMG" if getattr(opp_ship, "stagger_timer", 0) > 0 else f"{b_lbl} [P{getattr(opp_ship, 'boss_phase', 1)}]"
        nm2 = _hud_txt(fonts["small"], b_lbl, GOLD if (is_b and getattr(opp_ship, "stagger_timer", 0) > 0) else (RED if is_b else MAGENTA)); canvas.blit(nm2, (WIDTH - 22 - nm2.get_width(), 6))
        pygame.draw.rect(canvas, (30, 16, 24), (rx, 28, 270, 13), border_radius=4); pygame.draw.rect(canvas, RED if is_b else MAGENTA, (rx, 28, int(270 * hp2_r), 13), border_radius=4)
        if is_b:
            for mk in (0.30, 0.65): pygame.draw.line(canvas, GOLD, (rx + int(270 * mk), 28), (rx + int(270 * mk), 41), 2)
        pygame.draw.rect(canvas, (14, 26, 44), (rx, 44, 270, 9), border_radius=3); pygame.draw.rect(canvas, ORANGE, (rx, 44, int(270 * sh2_r), 9), border_radius=3)
    if fps_val > 0: canvas.blit(_hud_txt_throttled("fps", fonts["tiny"], f"{int(fps_val)} FPS", GREEN if fps_val >= 50 else YELLOW, 220), (WIDTH - 86, 56))
    if kill_feed:
        for i, (msg, col, _) in enumerate(kill_feed[-3:]):
            ks = _hud_txt(fonts["tiny"], msg, col); canvas.blit(ks, (WIDTH - 22 - ks.get_width(), 172 + i * 20))

def draw_announcer_banner(canvas, fonts, txt, col, timer, ui_icons=None):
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
    tut_s.blit(t1, (370 - t1.get_width() // 2, 10)); tut_s.blit(t2, (370 - t2.get_width() // 2, 38)); canvas.blit(tut_s, (WIDTH // 2 - 370, 78))

def apply_powerup_pickup(ship, pu, enemies, asteroids, bullets, fx, sfx, db, on_kill_cb, allow_meta=True):
    k = pu.kind
    if k == "shield": ship.shield = min(ship.max_shield, ship.shield + 45); fx.add_text(ship.x, ship.y - 24, "+SHIELD", CYAN)
    elif k == "repair": ship.health = min(ship.max_hp, ship.health + 35); fx.add_text(ship.x, ship.y - 24, "+REPAIR", GREEN)
    elif k == "overdrive": ship.overdrive_timer = 360; ship.ult_ready = True; fx.add_text(ship.x, ship.y - 24, "OVERDRIVE + ULT!", GOLD)
    elif k == "missile": ship.missiles = min(ship.max_missiles, ship.missiles + 2); fx.add_text(ship.x, ship.y - 24, "+2 MISSILES", ORANGE)
    elif k == "drone": ship.grant_drone(); fx.add_text(ship.x, ship.y - 24, "DRONE ACTIVE", PURPLE)
    elif k == "chrono":
        for en in enemies:
            if en is not ship and getattr(en, "side", None) != getattr(ship, "side", object()): en.chrono_timer = 300
        fx.add_text(ship.x, ship.y - 24, "CHRONO SLOW!", CYAN)
    elif k == "magnet": ship.magnet_timer = 420; fx.add_text(ship.x, ship.y - 24, "MEGA MAGNET!", MAGENTA)
    elif k == "nuke":
        fx.add_explosion_sprite(ship.x, ship.y, 260); fx.add_shockwave(ship.x, ship.y, RED, 340); fx.add_particles(ship.x, ship.y, ORANGE, 36, (3, 9))
        fx.trigger_shake(14, 4); sfx.play("nuke")
        for b in bullets[:]:
            if b["side"] != ship.side: bullets.remove(b)
        for en in enemies[:]:
            if en is not ship and getattr(en, "side", None) != getattr(ship, "side", object()) and en.health > 0:
                en.take_damage(75.0, fx, sfx, source_ship=ship, grant_invuln=False)
                if en.health <= 0 and not getattr(en, "_kill_counted", False): en._kill_counted = True; on_kill_cb(en)
        for ast in asteroids[:]:
            asteroids.remove(ast)
            if allow_meta:
                db["asteroids_destroyed"] = db.get("asteroids_destroyed", 0) + 1
                if db["asteroids_destroyed"] >= 10: unlock_achievement(db, "asteroid_miner", fx.add_achievement_toast)
                advance_daily_mission(db, "asteroids", 1)
    sfx.play("powerup")

def spawn_wave_enemies(ships_assets, wave_num, campaign_sector=None, boss_raid=False, vfx_assets=None, proj_assets=None):
    pool = [k for k in ships_assets if k not in BOSS_KEYS] or list(ships_assets.keys())
    avail_boss = [k for k in BOSS_KEYS if k in ships_assets] or [pool[0]]
    if boss_raid:
        b = BossShip(ships_assets, max(6, wave_num * 5), avail_boss[(wave_num - 1) % len(avail_boss)], vfx_assets, proj_assets)
        b.max_hp *= 1.40; b.health = b.max_hp; b.personality = "TANK"; return [b]
    if campaign_sector is not None:
        sec = CAMPAIGN_SECTORS[campaign_sector % len(CAMPAIGN_SECTORS)]; pers = sec.get("personality", "BALANCED")
        if sec.get("boss", sec.get("is_boss", False)):
            bk = avail_boss[1 % len(avail_boss)] if campaign_sector >= 8 else avail_boss[0]
            b = BossShip(ships_assets, max(5, (campaign_sector + 1) * 2), bk, vfx_assets, proj_assets); b.personality = pers; res = [b]
            for i in range(max(0, int(sec.get("enemies", 1)) - 1)):
                e = Spaceship(ships_assets, ARENA_W - 220, 160 + i * 220, pool[(campaign_sector + i) % len(pool)], "right", vfx_assets=vfx_assets, proj_assets=proj_assets)
                e.max_hp *= (0.9 + campaign_sector * 0.05); e.health = e.max_hp; e.personality = pers; res.append(e)
            return res
        count = max(1, int(sec.get("enemies", 1))); res = []
        for i in range(count):
            ey = ARENA_H // 2 if count == 1 else (160 + i * ((ARENA_H - 260) // max(1, count - 1)))
            e = Spaceship(ships_assets, ARENA_W - 180 - (i % 2) * 65, ey, pool[(campaign_sector + i) % len(pool)], "right", vfx_assets=vfx_assets, proj_assets=proj_assets)
            e.max_hp *= (0.85 + campaign_sector * 0.07); e.health = e.max_hp; e.personality = pers; res.append(e)
        return res
    if wave_num % 5 == 0:
        b = BossShip(ships_assets, wave_num, avail_boss[(wave_num // 5 - 1) % len(avail_boss)], vfx_assets, proj_assets); b.personality = "TANK"; return [b]
    pers_pool = ("BALANCED", "RUSHER", "SNIPER", "TANK"); res = []
    hp_sc = 0.82 if wave_num == 1 else (0.94 if wave_num == 2 else (1.0 + (wave_num - 2) * 0.10))
    for i in range(min(4, 1 + wave_num // 2)):
        e = Spaceship(ships_assets, ARENA_W - 160 - (i % 2) * 85, 150 + i * 145, random.choice(pool), "right", vfx_assets=vfx_assets, proj_assets=proj_assets)
        e.max_hp *= hp_sc; e.health = e.max_hp; e.personality = pers_pool[(wave_num + i) % 4]; res.append(e)
    if wave_num >= 2 and res:
        res[0].elite_tag = random.choice(("JUGGERNAUT", "PHANTOM", "OVERCHARGED")); res[0].max_hp *= 1.22; res[0].health = res[0].max_hp; res[0].name = f"ELITE {res[0].name}"
    return res

def emit_lan_fx(sess, payload):
    if sess and sess.connected: sess.send_event(payload)

def apply_lan_fx(ev, fx, sfx):
    t = ev.get("t")
    if t == "exp": fx.add_explosion_sprite(ev["x"], ev["y"], ev.get("r", 110) + 25); fx.add_shockwave(ev["x"], ev["y"], tuple(ev["c"]), ev.get("r", 95)); fx.add_particles(ev["x"], ev["y"], tuple(ev["c"]), 16, (2, 6)); fx.trigger_shake(ev.get("sh", 7), 2)
    elif t == "hit": fx.add_particles(ev["x"], ev["y"], tuple(ev["c"]), 5, (1, 4), 10); fx.add_hitmarker(ev["x"], ev["y"])
    elif t == "txt": fx.add_text(ev["x"], ev["y"], ev["s"], tuple(ev["c"]))
    elif t == "lt": fx.add_lightning(ev["x1"], ev["y1"], ev["x2"], ev["y2"], tuple(ev["c"]), 8)
    elif t == "bm": fx.add_beam(ev["x1"], ev["y1"], ev["x2"], ev["y2"], tuple(ev["c"]), ev.get("w", 8), ev.get("l", 5))
    elif t == "emp": fx.add_emp_ring(ev["x"], ev["y"], ev.get("r", 200))
    elif t == "vtx": fx.add_vortex_fx(ev["x"], ev["y"], ev.get("r", 200), ev.get("l", 40))
    elif t == "prt": fx.add_spawn_portal(ev["x"], ev["y"], tuple(ev.get("c", list(CYAN))), ev.get("r", 44), ev.get("l", 42))
    elif t == "sfx": sfx.play(ev["k"], min_gap=0.05)

def unpack_lan_state(st):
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
    prev_sh = float(getattr(shp, "shield", 0.0))
    shp.max_hp, shp.max_shield = max(1.0, float(sd.get("mhp", shp.max_hp))), max(1.0, float(sd.get("msh", shp.max_shield)))
    shp.health, shp.shield = float(sd["hp"]), float(sd["sh"])
    if shp.shield < prev_sh - 0.5:
        shp.shield_flash = 18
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
            e["y"] = float(e.get("y", 0.0)) + float(e.get("vy", 0.0)) * 0.75 * decay

def draw_lan_asteroids(arena_surf, assets, lan_ast_snap, arena_mode):
    for a in lan_ast_snap:
        ax, ay, rad = float(a["x"]), float(a["y"]), int(a.get("r", 35)); frames = assets["ast_large"] if a.get("t", 1) else assets["ast_small"]
        for px, py in get_wrapped_positions(ax, ay, rad + 6, arena_mode):
            sx, sy = int(px), int(py)
            if frames: fr = frames[int(a.get("f", 0)) % len(frames)]; arena_surf.blit(fr, fr.get_rect(center=(sx, sy)).topleft)
            else: pygame.draw.circle(arena_surf, GRAY, (sx, sy), rad)

def draw_lan_powerups(arena_surf, fonts, lan_pu_snap, pu_cache, ui_icons=None):
    for p in lan_pu_snap:
        k = p.get("k", "shield"); pu = pu_cache.setdefault(k, PowerUp(fonts, kind=k, ui_icons=ui_icons))
        pu.x, pu.y, pu.life = float(p["x"]), float(p["y"]), int(p.get("l", 300)); pu.pulse += 0.1; pu.draw(arena_surf, 0.0, 0.0)

def draw_lan_missiles(arena_surf, lan_msl_snap, fx, proj_assets=None):
    rots = proj_assets.get("missile_rots") if proj_assets else None
    for m in lan_msl_snap:
        sx, sy, ang = int(m["x"]), int(m["y"]), float(m.get("a", 0.0))
        if rots: im = rots[int(round(ang / float(ROT_STEP)) * ROT_STEP) % 360]; arena_surf.blit(im, im.get_rect(center=(sx, sy)).topleft); continue
        rad = math.radians(ang)
        pygame.draw.polygon(arena_surf, tuple(m.get("c", list(ORANGE))), [(int(sx + math.cos(rad) * 11), int(sy - math.sin(rad) * 11)), (int(sx + math.cos(rad + 2.4) * 7), int(sy - math.sin(rad + 2.4) * 7)), (int(sx + math.cos(rad - 2.4) * 7), int(sy - math.sin(rad - 2.4) * 7))])

def draw_lan_orbs(arena_surf, lan_orbs):
    for ox, oy, kind in lan_orbs:
        pygame.draw.polygon(arena_surf, GOLD if kind == "s" else CYAN, [(int(ox), int(oy) - 6), (int(ox) + 5, int(oy)), (int(ox), int(oy) + 6), (int(ox) - 5, int(oy))])
        pygame.draw.circle(arena_surf, WHITE, (int(ox), int(oy)), 2)
