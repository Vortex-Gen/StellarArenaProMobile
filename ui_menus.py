import math
import pygame
from assets_loader import draw_screen_bg, get_tinted_ship_pack
from config import (
    WIDTH, HEIGHT, PANEL_BG, CYAN, MAGENTA, GREEN, YELLOW,
    ORANGE, RED, WHITE, GRAY, DARK_GRAY, GOLD, PURPLE, APP_TITLE,
    SHIP_CONFIG, UPGRADE_CONFIG, SKINS_CONFIG,
)
from lifecycle import QUIT_TOKEN
from paths import is_android
from progression import (
    is_ship_unlocked, unlock_ship, get_ship_upgrades,
    get_upgrade_cost, upgrade_ship_stat, get_daily_login_status,
    xp_for_next_level, ensure_daily_missions,
)
from shop_ui import store_and_pass_screen
from storage import save_settings, save_db, load_settings
from ui_kit import (
    fit_surf, wrap_text, draw_aaa_btn, draw_stat_bar, draw_safe_header,
    ScrollView, UITapTracker, hit_tap,
)


def draw_btn(surf, rect, text, font, border_col, bg_col=(18, 28, 52), text_col=WHITE):
    draw_aaa_btn(surf, rect, text, font, border_col, bg_col, text_col)


def _persist_bg(settings, bg_idx):
    if settings is not None:
        settings["bg_idx"] = int(bg_idx)
        save_settings(settings)
        return
    try:
        st = load_settings()
        st["bg_idx"] = int(bg_idx)
        save_settings(st)
    except Exception:
        pass


def main_menu(screen, canvas, viewport, clock, assets, db, sfx, settings, init_diff=1, init_arena=0, init_bg=0):
    fonts, bgs, ships = assets["fonts"], (assets.get("bgs") or []), assets["ships"]
    sfx.play_bgm("menu")
    ai_diffs, arenas = ["EASY", "NORMAL", "HARD", "INSANE"], ["walls", "warp"]
    diff_idx, arena_idx = int(init_diff) % len(ai_diffs), int(init_arena) % len(arenas)
    bg_idx = (int(init_bg) % len(bgs)) if bgs else 0
    pulse, tracker = 0.0, UITapTracker()
    ship_keys = [k for k in SHIP_CONFIG if k in ships] or list(ships.keys())
    demo_key = db.get("last_ship", ship_keys[0])
    if demo_key not in ships:
        demo_key = ship_keys[0]

    modes = [m for m in [
        ("ARCADE", "1P VS AI DUEL", "Tactical 1v1 vs adaptive AI", CYAN),
        ("WAVE", "WAVE SURVIVAL", "Endless waves, Perks & Boss", MAGENTA),
        ("CAMPAIGN", "SECTOR CAMPAIGN", "10 Story Sectors & Stars", GOLD),
        ("LAN", "2P LAN WI-FI", "Hotspot / Wi-Fi local duel", GREEN),
        ("LOCAL2P", "2P LOCAL DUEL", "Same-device 2-Player", ORANGE),
    ] if not (is_android() and m[0] == "LOCAL2P")]
    mode_sv = ScrollView(pygame.Rect(44, 118, 396, 566))
    mode_sv.set_content_height(len(modes) * 102 + 10)

    diff_r = pygame.Rect(852, 118, 186, 58)
    arena_r = pygame.Rect(1050, 118, 186, 58)
    bg_r = pygame.Rect(852, 188, 384, 54)
    store_r = pygame.Rect(852, 256, 384, 72)
    missions_r = pygame.Rect(852, 342, 384, 68)
    records_r = pygame.Rect(852, 424, 384, 68)
    settings_r = pygame.Rect(852, 506, 384, 68)
    play_r = pygame.Rect(466, 594, 360, 74)
    quit_r = pygame.Rect(1086, 594, 150, 62)

    while True:
        pulse += 0.06
        draw_screen_bg(canvas, assets, bg_idx, dim_alpha=88)
        bg_name = bgs[bg_idx % len(bgs)][0] if bgs else "DEEP SPACE"
        ppos = tracker.pressed_pos()

        pygame.draw.rect(canvas, (8, 14, 28), (0, 0, WIDTH, 98))
        pygame.draw.line(canvas, CYAN, (0, 98), (WIDTH, 98), 2)
        lvl, xp_c = db.get("level", 1), db.get("xp", 0)
        xp_req = xp_for_next_level(lvl)
        vip = " [VIP 2X]" if db.get("vip_pass", False) else ""
        canvas.blit(fit_surf(APP_TITLE.upper(), fonts["h1"], CYAN, 700, fonts["h2"]), (44, 18))
        canvas.blit(fonts["small"].render(f"PILOT LV.{lvl}  ({xp_c}/{xp_req} XP){vip}", True, GREEN if vip else GRAY), (46, 62))
        pygame.draw.rect(canvas, (22, 34, 60), (290, 67, 170, 10), border_radius=5)
        pygame.draw.rect(canvas, GREEN if vip else CYAN, (290, 67, max(8, int(170 * min(1.0, xp_c / max(1, xp_req)))), 10), border_radius=5)

        cur_box = pygame.Rect(WIDTH - 404, 16, 360, 68)
        pygame.draw.rect(canvas, PANEL_BG, cur_box, border_radius=12)
        pygame.draw.rect(canvas, GOLD, cur_box, width=2, border_radius=12)
        canvas.blit(fonts["hud"].render(f"SHARDS: {db.get('shards', 0)}", True, YELLOW), (cur_box.x + 18, cur_box.y + 10))
        canvas.blit(fonts["hud"].render(f"CORES: {db.get('gems', 0)}", True, CYAN), (cur_box.x + 18, cur_box.y + 38))

        canvas.set_clip(mode_sv.rect)
        mode_rects = []
        for i, (m_id, m_t, m_d, col) in enumerate(modes):
            mr = pygame.Rect(44, int(122 + i * 102 - mode_sv.scroll_y), 378, 88)
            mode_rects.append((mr, m_id))
            pr = bool(ppos and mode_sv.rect.collidepoint(*ppos) and mr.inflate(8, 8).collidepoint(*ppos))
            draw_aaa_btn(canvas, mr, "", fonts["h2"], col, (16, 26, 48), WHITE, pressed=pr, accent_bar=True)
            canvas.blit(fit_surf(m_t, fonts["h2"], col, mr.width - 54), (mr.x + 20, mr.y + 14))
            canvas.blit(fit_surf(m_d, fonts["small"], WHITE, mr.width - 54), (mr.x + 20, mr.y + 50))
            ar = fonts["h2"].render(">", True, col)
            canvas.blit(ar, (mr.right - 30, mr.centery - ar.get_height() // 2))
        canvas.set_clip(None)
        mode_sv.draw_scrollbar(canvas, CYAN)

        # Free-Fire Center Hero Showcase
        cx, cy = 646, 365
        for rad, w, col in ((152, 2, (25, 55, 95)), (118 + int(math.sin(pulse) * 6), 2, CYAN)):
            pygame.draw.circle(canvas, col, (cx, cy), rad, w)
        pack = get_tinted_ship_pack(ships, demo_key, db.get("equipped_skin", "default"))
        rot_demo = pygame.transform.rotozoom(pack[0], math.sin(pulse * 0.7) * 16, 1.75)
        canvas.blit(rot_demo, rot_demo.get_rect(center=(cx, cy - 10)).topleft)
        scfg = SHIP_CONFIG.get(demo_key, {})
        nm_s = fit_surf(scfg.get("name", "STARFIGHTER").upper(), fonts["h2"], scfg.get("color", CYAN), 360)
        ab_s = fit_surf(f"ABILITY: {scfg.get('ability', '')}", fonts["small"], GOLD, 360)
        canvas.blit(nm_s, (cx - nm_s.get_width() // 2, 514))
        canvas.blit(ab_s, (cx - ab_s.get_width() // 2, 548))

        draw_aaa_btn(canvas, play_r, "DEPLOY SQUADRON >", fonts["h2"], GREEN, (16, 48, 44), GREEN, pressed=bool(ppos and play_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, diff_r, f"AI: {ai_diffs[diff_idx]}", fonts["ui_bold"], ORANGE, pressed=bool(ppos and diff_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, arena_r, f"MAP: {arenas[arena_idx].upper()}", fonts["ui_bold"], PURPLE, pressed=bool(ppos and arena_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, bg_r, f"BG: {bg_name} ({bg_idx + 1}/{len(bgs)})" if bgs else "BG: DEFAULT", fonts["small"], CYAN, pressed=bool(ppos and bg_r.collidepoint(*ppos)))

        can_daily, _, _ = get_daily_login_status(db)
        draw_aaa_btn(canvas, store_r, "STORE / SKINS / CRATES", fonts["ui_bold"], GOLD, (30, 32, 56), GOLD, pressed=bool(ppos and store_r.collidepoint(*ppos)), accent_bar=True)
        if can_daily:
            pygame.draw.rect(canvas, RED, (store_r.right - 84, store_r.y - 10, 78, 26), border_radius=8)
            gt = fonts["tiny"].render("GIFT!", True, WHITE)
            canvas.blit(gt, (store_r.right - 45 - gt.get_width() // 2, store_r.y - 10 + 13 - gt.get_height() // 2))

        tasks = ensure_daily_missions(db)
        has_claim = any(t["progress"] >= t["target"] and not t.get("claimed", False) for t in tasks)
        draw_aaa_btn(canvas, missions_r, "DAILY MISSIONS", fonts["ui_bold"], GREEN, pressed=bool(ppos and missions_r.collidepoint(*ppos)), accent_bar=True)
        if has_claim:
            pygame.draw.circle(canvas, RED, (missions_r.right - 22, missions_r.y + 18), 9)
        draw_aaa_btn(canvas, records_r, "RECORDS & MANUAL", fonts["ui_bold"], CYAN, pressed=bool(ppos and records_r.collidepoint(*ppos)), accent_bar=True)
        draw_aaa_btn(canvas, settings_r, "SETTINGS & HUD", fonts["ui_bold"], MAGENTA, pressed=bool(ppos and settings_r.collidepoint(*ppos)), accent_bar=True)
        if not is_android():
            draw_aaa_btn(canvas, quit_r, "QUIT", fonts["ui_bold"], RED, pressed=bool(ppos and quit_r.collidepoint(*ppos)))

        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx, [mode_sv])
        if quit_req:
            return QUIT_TOKEN, 0, 0, 0
        if back_req:
            return "QUIT", diff_idx, arena_idx, bg_idx
        if tap:
            for mr, m_id in mode_rects:
                if hit_tap(mr, tap, slop=6, clip_rect=mode_sv.rect):
                    sfx.play("click")
                    return m_id, ai_diffs[diff_idx], arenas[arena_idx], bg_idx
            if hit_tap(play_r, tap):
                sfx.play("click")
                return "ARCADE", ai_diffs[diff_idx], arenas[arena_idx], bg_idx
            if hit_tap(diff_r, tap):
                diff_idx = (diff_idx + 1) % len(ai_diffs); sfx.play("click")
            elif hit_tap(arena_r, tap):
                arena_idx = (arena_idx + 1) % len(arenas); sfx.play("click")
            elif hit_tap(bg_r, tap) and bgs:
                bg_idx = (bg_idx + 1) % len(bgs); _persist_bg(settings, bg_idx); sfx.play("click")
            elif hit_tap(store_r, tap):
                sfx.play("click")
                if store_and_pass_screen(screen, canvas, viewport, clock, assets, db, sfx, demo_key, "PASS & DAILY" if can_daily else "STORE", settings=settings, bg_idx=bg_idx) == QUIT_TOKEN:
                    return QUIT_TOKEN, 0, 0, 0
            elif hit_tap(missions_r, tap):
                sfx.play("click"); return "MISSIONS", diff_idx, arena_idx, bg_idx
            elif hit_tap(records_r, tap):
                sfx.play("click"); return "RECORDS", diff_idx, arena_idx, bg_idx
            elif hit_tap(settings_r, tap):
                sfx.play("click"); return "SETTINGS", diff_idx, arena_idx, bg_idx
            elif not is_android() and hit_tap(quit_r, tap):
                return "QUIT", diff_idx, arena_idx, bg_idx
        clock.tick(60)


def hangar_select(screen, canvas, viewport, clock, assets, db, sfx, two_player=False, mode_label="1P ARCADE", arena_mode="walls", bg_idx=0, settings=None, lock_arena=False):
    fonts, ships, bgs = assets["fonts"], assets["ships"], (assets.get("bgs") or [])
    ship_keys = [k for k in SHIP_CONFIG if k in ships] or list(ships.keys())
    thumb_cache = {k: pygame.transform.smoothscale(ships[k][0], (74, 74)) for k in ship_keys}
    p1_idx = ship_keys.index(db["last_ship"]) if db.get("last_ship") in ship_keys else 0
    p2_idx, active_slot = (1 if len(ship_keys) > 1 else 0), 1
    arenas = ["walls", "warp"]
    ar_idx = arenas.index(arena_mode) if arena_mode in arenas else 0
    bg_idx = (int(bg_idx) % len(bgs)) if bgs else 0
    pulse, status_msg, tracker = 0.0, "", UITapTracker()

    hangar_sv = ScrollView(pygame.Rect(44, 102, 696, 514))
    rows_n = (len(ship_keys) + 2) // 3
    hangar_sv.set_content_height(rows_n * 164 + 148)
    ar_btn = pygame.Rect(690, 20, 210, 52)
    bg_btn = pygame.Rect(914, 20, 322, 52)
    slot_btn = pygame.Rect(470, 20, 206, 52)
    unlock_btn = pygame.Rect(44, 632, 310, 58)
    skin_btn = pygame.Rect(370, 632, 370, 58)
    launch_rect = pygame.Rect(764, 632, 472, 58)
    upg_stats = [("hp", "HULL"), ("shield", "SHIELD"), ("speed", "THRUST"), ("cd", "SKILL CD")]

    while True:
        pulse += 0.07
        draw_screen_bg(canvas, assets, bg_idx, dim_alpha=100)
        bg_name = bgs[bg_idx % len(bgs)][0] if bgs else "DEFAULT"
        ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, f"{mode_label} HANGAR", "< MENU", None, GOLD, ppos)
        if two_player:
            draw_aaa_btn(canvas, slot_btn, f"SLOT: P{active_slot}", fonts["ui_bold"], CYAN if active_slot == 1 else MAGENTA, pressed=bool(ppos and slot_btn.collidepoint(*ppos)))
        draw_aaa_btn(canvas, ar_btn, f"MAP: {arenas[ar_idx].upper()}", fonts["small"], GRAY if lock_arena else PURPLE, pressed=bool((not lock_arena) and ppos and ar_btn.collidepoint(*ppos)))
        draw_aaa_btn(canvas, bg_btn, f"BG: {bg_name}", fonts["small"], YELLOW, pressed=bool(ppos and bg_btn.collidepoint(*ppos)))

        sel_key = ship_keys[p1_idx if active_slot == 1 else p2_idx]
        sel_cfg = SHIP_CONFIG.get(sel_key, {})
        unlocked = is_ship_unlocked(db, sel_key)

        canvas.set_clip(hangar_sv.rect)
        card_rects = []
        for idx, sk in enumerate(ship_keys):
            scfg = SHIP_CONFIG.get(sk, {})
            is_u = is_ship_unlocked(db, sk)
            is_p1, is_p2 = (idx == p1_idx), (two_player and idx == p2_idx)
            bcol = CYAN if is_p1 else (MAGENTA if is_p2 else (GREEN if is_u else DARK_GRAY))
            rect = pygame.Rect(44 + (idx % 3) * 224, int(106 + (idx // 3) * 164 - hangar_sv.scroll_y), 212, 152)
            card_rects.append(rect)
            pygame.draw.rect(canvas, (22, 34, 62) if (is_p1 or is_p2) else PANEL_BG, rect, border_radius=12)
            pygame.draw.rect(canvas, bcol, rect, width=3 if (is_p1 or is_p2) else 1, border_radius=12)
            canvas.blit(thumb_cache[sk], thumb_cache[sk].get_rect(center=(rect.centerx, rect.y + 52)).topleft)
            nm = fit_surf(scfg.get("name", sk).upper(), fonts["small"], WHITE if is_u else GRAY, rect.width - 16)
            canvas.blit(nm, (rect.centerx - nm.get_width() // 2, rect.y + 98))
            tag = ("P1 & P2" if (is_p1 and is_p2) else ("SELECTED P1" if is_p1 else ("SELECTED P2" if is_p2 else scfg.get("tier", "")))) if is_u else f"LOCK {scfg.get('unlock_cost', 0)} {'C' if scfg.get('unlock_currency') == 'gems' else 'SH'}"
            tg = fit_surf(tag, fonts["tiny"], bcol if (is_p1 or is_p2) else (GOLD if not is_u else GRAY), rect.width - 16)
            canvas.blit(tg, (rect.centerx - tg.get_width() // 2, rect.y + 124))

        upgs = get_ship_upgrades(db, sel_key)
        upg_rects = []
        uy = int(112 + rows_n * 164 - hangar_sv.scroll_y)
        for i, (st_key, st_lbl) in enumerate(upg_stats):
            ur = pygame.Rect(44 + i * 168, uy, 158, 114)
            upg_rects.append((ur, st_key))
            lv, max_lv = upgs.get(st_key, 0), UPGRADE_CONFIG["max_level"]
            draw_aaa_btn(canvas, ur, "", fonts["small"], GREEN if lv >= max_lv else CYAN, PANEL_BG)
            t1 = fonts["small"].render(f"{st_lbl} {lv}/{max_lv}", True, WHITE)
            t2 = fonts["tiny"].render("MAXED" if lv >= max_lv else f"+{get_upgrade_cost(lv)} SH", True, GOLD if lv >= max_lv else YELLOW)
            canvas.blit(t1, (ur.centerx - t1.get_width() // 2, ur.y + 20))
            canvas.blit(t2, (ur.centerx - t2.get_width() // 2, ur.y + 62))
        canvas.set_clip(None)
        hangar_sv.draw_scrollbar(canvas, CYAN)

        prev_box = pygame.Rect(764, 102, 472, 514)
        pygame.draw.rect(canvas, PANEL_BG, prev_box, border_radius=16)
        pygame.draw.rect(canvas, sel_cfg.get("color", CYAN), prev_box, width=2, border_radius=16)
        eq_skin = db.get("equipped_skin", "default")
        pack = get_tinted_ship_pack(ships, sel_key, eq_skin)
        rot_s = pygame.transform.rotozoom(pack[0], math.sin(pulse) * 16, 1.38)
        canvas.blit(rot_s, rot_s.get_rect(center=(prev_box.centerx, prev_box.y + 106)).topleft)
        stitle = fit_surf(sel_cfg.get("name", sel_key).upper(), fonts["h2"], sel_cfg.get("color", CYAN), prev_box.width - 32)
        canvas.blit(stitle, (prev_box.centerx - stitle.get_width() // 2, prev_box.y + 188))
        ab_t = fit_surf(f"{sel_cfg.get('tier', '')}  |  {sel_cfg.get('weapon', '').upper()}  |  {sel_cfg.get('ability', '')}", fonts["tiny"], GOLD, prev_box.width - 32)
        canvas.blit(ab_t, (prev_box.centerx - ab_t.get_width() // 2, prev_box.y + 220))

        bx, bw = prev_box.x + 28, prev_box.width - 56
        draw_stat_bar(canvas, bx, prev_box.y + 252, bw, 10, sel_cfg.get("max_hp", 110) / 160.0, GREEN, "HULL ARMOR", str(sel_cfg.get("max_hp", 110)), fonts["tiny"])
        draw_stat_bar(canvas, bx, prev_box.y + 298, bw, 10, sel_cfg.get("max_shield", 65) / 105.0, CYAN, "ENERGY SHIELD", str(sel_cfg.get("max_shield", 65)), fonts["tiny"])
        draw_stat_bar(canvas, bx, prev_box.y + 344, bw, 10, sel_cfg.get("speed", 0.7) / 0.9, YELLOW, "THRUSTER SPEED", f"{int(sel_cfg.get('speed', 0.7) * 100)}", fonts["tiny"])
        dy = prev_box.y + 398
        for ln in wrap_text(sel_cfg.get("desc", ""), fonts["tiny"], bw, max_lines=2):
            ds = fit_surf(ln, fonts["tiny"], GRAY, bw)
            canvas.blit(ds, (prev_box.centerx - ds.get_width() // 2, dy))
            dy += 22
        wl = fit_surf(status_msg or f"SHARDS: {db.get('shards', 0)}   |   CORES: {db.get('gems', 0)}", fonts["small"], GOLD if status_msg else YELLOW, bw)
        canvas.blit(wl, (prev_box.centerx - wl.get_width() // 2, prev_box.bottom - 36))

        if not unlocked:
            c_val = sel_cfg.get("unlock_cost", 0)
            draw_aaa_btn(canvas, unlock_btn, f"UNLOCK ({c_val} {'CORES' if sel_cfg.get('unlock_currency') == 'gems' else 'SHARDS'})", fonts["ui_bold"], GOLD, (35, 30, 52), GOLD)
        else:
            draw_aaa_btn(canvas, unlock_btn, "SHIP READY", fonts["ui_bold"], GREEN)
        draw_aaa_btn(canvas, skin_btn, f"SKIN: {SKINS_CONFIG.get(eq_skin, {}).get('name', 'DEFAULT')[:15]}", fonts["small"], MAGENTA)
        p1_ok = is_ship_unlocked(db, ship_keys[p1_idx])
        p2_ok = (not two_player) or is_ship_unlocked(db, ship_keys[p2_idx])
        draw_aaa_btn(canvas, launch_rect, "LAUNCH BATTLE >" if (p1_ok and p2_ok) else "UNLOCK SHIP FIRST", fonts["h2"], GREEN if (p1_ok and p2_ok) else GRAY, (16, 48, 44) if (p1_ok and p2_ok) else PANEL_BG)

        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx, [hangar_sv])
        if quit_req:
            return QUIT_TOKEN
        if back_req:
            return None
        if tap:
            if hit_tap(back_r, tap):
                sfx.play("click"); return None
            if two_player and hit_tap(slot_btn, tap):
                active_slot = 2 if active_slot == 1 else 1; sfx.play("click")
            elif hit_tap(ar_btn, tap) and not lock_arena:
                ar_idx = (ar_idx + 1) % len(arenas); sfx.play("click")
            elif hit_tap(bg_btn, tap) and bgs:
                bg_idx = (bg_idx + 1) % len(bgs); _persist_bg(settings, bg_idx); sfx.play("click")
            elif hit_tap(unlock_btn, tap) and not unlocked:
                ok, msg = unlock_ship(db, sel_key); status_msg = msg
                sfx.play("achievement" if ok else "error")
            elif hit_tap(skin_btn, tap):
                ul_s = db.get("unlocked_skins", ["default"])
                if ul_s:
                    db["equipped_skin"] = ul_s[(ul_s.index(eq_skin) + 1) % len(ul_s)] if eq_skin in ul_s else "default"
                    save_db(db); sfx.play("click")
            elif hit_tap(launch_rect, tap) and p1_ok and p2_ok:
                db["last_ship"] = ship_keys[p1_idx]; save_db(db)
                sfx.play("win"); return ship_keys[p1_idx], ship_keys[p2_idx], arenas[ar_idx], bg_idx
            for idx, rect in enumerate(card_rects):
                if hit_tap(rect, tap, slop=4, clip_rect=hangar_sv.rect):
                    if active_slot == 1: p1_idx = idx
                    else: p2_idx = idx
                    status_msg = ""; sfx.play("click"); break
            for ur, st_key in upg_rects:
                if hit_tap(ur, tap, slop=4, clip_rect=hangar_sv.rect):
                    status_msg = f"UPGRADED {st_key.upper()}!" if upgrade_ship_stat(db, sel_key, st_key) else "NEED MORE SHARDS OR MAXED"
                    sfx.play("upgrade" if "UPGRADED" in status_msg else "error"); break
        clock.tick(60)
