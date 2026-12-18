import math
import pygame
from assets_loader import draw_screen_bg, get_tinted_ship_pack
from config import (
    WIDTH, HEIGHT, PANEL_BG, CYAN, MAGENTA, GREEN, YELLOW,
    ORANGE, RED, WHITE, GRAY, DARK_GRAY, GOLD, PURPLE, APP_TITLE,
    SHIP_CONFIG, UPGRADE_CONFIG, SKINS_CONFIG,
)
from lifecycle import handle_common_event, is_back_event, QUIT_TOKEN
from paths import is_android
from progression import (
    is_ship_unlocked, unlock_ship, get_ship_upgrades,
    get_upgrade_cost, upgrade_ship_stat, get_daily_login_status,
    xp_for_next_level,
)
from shop_ui import store_and_pass_screen
from storage import save_settings, save_db, load_settings

LOCAL2P_HIDDEN_ANDROID = True


def _fit_surf(text, font, color, max_w, alt_font=None):
    surf = font.render(text, True, color)
    if max_w > 0 and surf.get_width() > max_w:
        if alt_font is not None:
            surf = alt_font.render(text, True, color)
        if surf.get_width() > max_w:
            sc = max_w / float(surf.get_width())
            nh = max(10, int(round(surf.get_height() * sc)))
            surf = pygame.transform.smoothscale(surf, (max(1, int(max_w)), nh))
    return surf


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


def draw_btn(surf, rect, text, font, border_col, bg_col=(18, 28, 52), text_col=WHITE):
    pygame.draw.rect(surf, bg_col, rect, border_radius=10)
    pygame.draw.rect(surf, border_col, rect, width=2, border_radius=10)
    ts = _fit_surf(text, font, text_col, rect.width - 16)
    surf.blit(ts, (rect.centerx - ts.get_width() // 2, rect.centery - ts.get_height() // 2))


def main_menu(screen, canvas, viewport, clock, assets, db, sfx, settings, init_diff=1, init_arena=0, init_bg=0):
    fonts = assets["fonts"]
    bgs = assets.get("bgs") or []
    ships = assets["ships"]
    sfx.play_bgm("menu")

    ai_diffs = ["EASY", "NORMAL", "HARD", "INSANE"]
    diff_idx = int(init_diff) % len(ai_diffs)
    arenas = ["walls", "warp"]
    arena_idx = int(init_arena) % len(arenas)
    bg_idx = (int(init_bg) % len(bgs)) if bgs else 0
    pulse = 0.0
    demo_key = "ship_first.png" if "ship_first.png" in ships else next(iter(ships))

    modes = [m for m in [
        ("ARCADE", "1P VS AI DUEL", "Tactical 1v1 against adaptive AI", CYAN),
        ("WAVE", "WAVE SURVIVAL", "Endless waves, Perks & Bosses", MAGENTA),
        ("CAMPAIGN", "SECTOR CAMPAIGN", "10 Story Sectors & Star Ranks", GOLD),
        ("LAN", "2P LAN WI-FI", "Auto-scan Wi-Fi / Hotspot duel", GREEN),
        ("LOCAL2P", "2P LOCAL DUEL", "Same-device / Keyboard 2-Player", ORANGE),
    ] if not (is_android() and m[0] == "LOCAL2P")]
    mode_rects = [pygame.Rect(46, 152 + i * 92, 470, 78) for i in range(len(modes))]

    diff_rect = pygame.Rect(550, 152, 330, 56)
    arena_rect = pygame.Rect(900, 152, 330, 56)
    bg_rect = pygame.Rect(550, 224, 680, 52)
    store_rect = pygame.Rect(550, 296, 330, 74)
    missions_rect = pygame.Rect(900, 296, 330, 74)
    records_rect = pygame.Rect(550, 388, 330, 68)
    settings_rect = pygame.Rect(900, 388, 330, 68)
    quit_rect = pygame.Rect(1080, 476, 150, 48)

    while True:
        pulse += 0.06
        draw_screen_bg(canvas, assets, bg_idx, dim_alpha=82)
        bg_name = bgs[bg_idx % len(bgs)][0] if bgs else "DEEP SPACE"

        pygame.draw.rect(canvas, (8, 14, 28), (0, 0, WIDTH, 118))
        pygame.draw.line(canvas, CYAN, (0, 118), (WIDTH, 118), 2)

        cur_box = pygame.Rect(WIDTH - 390, 20, 346, 78)
        t_main = _fit_surf(APP_TITLE.upper(), fonts["title"], CYAN, cur_box.x - 66, fonts["h1"])
        canvas.blit(t_main, (44, 46 - t_main.get_height() // 2))

        lvl = db.get("level", 1)
        xp_cur = db.get("xp", 0)
        xp_req = xp_for_next_level(lvl)
        vip_tag = "  [VIP 2X]" if db.get("vip_pass", False) else ""
        sub_s = fonts["small"].render(f"PILOT LV.{lvl} ({xp_cur}/{xp_req} XP){vip_tag}", True, GREEN if vip_tag else GRAY)
        canvas.blit(sub_s, (46, 80))

        pygame.draw.rect(canvas, PANEL_BG, cur_box, border_radius=12)
        pygame.draw.rect(canvas, GOLD, cur_box, width=2, border_radius=12)
        canvas.blit(fonts["hud"].render(f"STAR SHARDS: {db.get('shards', 0)}", True, YELLOW), (cur_box.x + 20, cur_box.y + 14))
        canvas.blit(fonts["hud"].render(f"NOVA CORES:  {db.get('gems', 0)}", True, CYAN), (cur_box.x + 20, cur_box.y + 46))

        for rect, (_, m_title, m_desc, col) in zip(mode_rects, modes):
            pygame.draw.rect(canvas, PANEL_BG, rect, border_radius=12)
            pygame.draw.rect(canvas, col, rect, width=2, border_radius=12)
            canvas.blit(_fit_surf(m_title, fonts["h2"], col, rect.width - 66), (rect.x + 20, rect.y + 12))
            canvas.blit(_fit_surf(m_desc, fonts["small"], WHITE, rect.width - 66), (rect.x + 20, rect.y + 46))
            ar = fonts["h2"].render(">", True, col)
            canvas.blit(ar, (rect.right - 34, rect.centery - ar.get_height() // 2))

        draw_btn(canvas, diff_rect, f"AI: {ai_diffs[diff_idx]}", fonts["ui_bold"], ORANGE)
        draw_btn(canvas, arena_rect, f"ARENA: {arenas[arena_idx].upper()}", fonts["ui_bold"], PURPLE)
        bg_lbl = f"SECTOR BG: {bg_name} ({bg_idx + 1}/{len(bgs)})" if bgs else "SECTOR BG: DEFAULT"
        draw_btn(canvas, bg_rect, bg_lbl, fonts["hud"], CYAN)

        can_daily, _, _ = get_daily_login_status(db)
        draw_btn(canvas, store_rect, "STORE / SKINS / CRATES", fonts["ui_bold"], GOLD, (28, 34, 58), GOLD)
        if can_daily:
            badge = pygame.Rect(store_rect.right - 78, store_rect.y - 10, 74, 24)
            pygame.draw.rect(canvas, RED, badge, border_radius=8)
            bt = fonts["tiny"].render("GIFT!", True, WHITE)
            canvas.blit(bt, (badge.centerx - bt.get_width() // 2, badge.centery - bt.get_height() // 2))

        draw_btn(canvas, missions_rect, "DAILY MISSIONS", fonts["ui_bold"], GREEN)
        draw_btn(canvas, records_rect, "RECORDS & MANUAL", fonts["ui_bold"], CYAN)
        draw_btn(canvas, settings_rect, "SETTINGS & HUD", fonts["ui_bold"], MAGENTA)
        if not is_android():
            draw_btn(canvas, quit_rect, "QUIT", fonts["small"], RED)

        pack = get_tinted_ship_pack(ships, demo_key, db.get("equipped_skin", "default"))
        rot_demo = pygame.transform.rotozoom(pack[0], math.sin(pulse) * 18, 1.25)
        canvas.blit(rot_demo, rot_demo.get_rect(center=(890, 575)).topleft)

        viewport.present(screen, canvas)
        clicked = None
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport):
                return QUIT_TOKEN, 0, 0, 0
            if is_back_event(ev):
                return "QUIT", diff_idx, arena_idx, bg_idx
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked = viewport.norm_to_logical(ev.x, ev.y)

        if clicked:
            lx, ly = clicked
            for rect, (m_id, _, _, _) in zip(mode_rects, modes):
                if rect.collidepoint(lx, ly):
                    sfx.play("click")
                    return m_id, ai_diffs[diff_idx], arenas[arena_idx], bg_idx
            if diff_rect.collidepoint(lx, ly):
                diff_idx = (diff_idx + 1) % len(ai_diffs)
                sfx.play("click")
            elif arena_rect.collidepoint(lx, ly):
                arena_idx = (arena_idx + 1) % len(arenas)
                sfx.play("click")
            elif bg_rect.collidepoint(lx, ly) and bgs:
                bg_idx = (bg_idx + 1) % len(bgs)
                _persist_bg(settings, bg_idx)
                sfx.play("click")
            elif store_rect.collidepoint(lx, ly):
                sfx.play("click")
                tab = "PASS & DAILY" if can_daily else "STORE"
                if store_and_pass_screen(screen, canvas, viewport, clock, assets, db, sfx, demo_key, tab, settings=settings, bg_idx=bg_idx) == QUIT_TOKEN:
                    return QUIT_TOKEN, 0, 0, 0
            elif missions_rect.collidepoint(lx, ly):
                sfx.play("click")
                return "MISSIONS", diff_idx, arena_idx, bg_idx
            elif records_rect.collidepoint(lx, ly):
                sfx.play("click")
                return "RECORDS", diff_idx, arena_idx, bg_idx
            elif settings_rect.collidepoint(lx, ly):
                sfx.play("click")
                return "SETTINGS", diff_idx, arena_idx, bg_idx
            elif not is_android() and quit_rect.collidepoint(lx, ly):
                return "QUIT", diff_idx, arena_idx, bg_idx
        clock.tick(60)


def hangar_select(screen, canvas, viewport, clock, assets, db, sfx, two_player=False, mode_label="1P ARCADE", arena_mode="walls", bg_idx=0, settings=None, lock_arena=False):
    fonts = assets["fonts"]
    ships = assets["ships"]
    bgs = assets.get("bgs") or []
    ship_keys = [k for k in SHIP_CONFIG if k in ships] or list(ships.keys())
    thumb_cache = {k: pygame.transform.smoothscale(ships[k][0], (62, 62)) for k in ship_keys}

    p1_idx, p2_idx, active_slot = 0, (1 if len(ship_keys) > 1 else 0), 1
    arenas = ["walls", "warp"]
    ar_idx = arenas.index(arena_mode) if arena_mode in arenas else 0
    bg_idx = (int(bg_idx) % len(bgs)) if bgs else 0
    pulse, status_msg = 0.0, ""

    back_rect = pygame.Rect(28, 18, 120, 42)
    slot_btn = pygame.Rect(160, 18, 175, 42)
    ar_btn = pygame.Rect(732, 18, 178, 42)
    bg_btn = pygame.Rect(922, 18, 330, 42)
    launch_rect = pygame.Rect(WIDTH - 275, HEIGHT - 72, 245, 52)
    unlock_btn = pygame.Rect(42, HEIGHT - 72, 310, 52)
    skin_btn = pygame.Rect(370, HEIGHT - 72, 290, 52)

    card_rects = [pygame.Rect(42 + (i % 5) * 152, 86 + (i // 5) * 145, 140, 134) for i in range(len(ship_keys))]
    upg_stats = [("hp", "HULL HP"), ("shield", "SHIELD"), ("speed", "THRUST"), ("cd", "SKILL CD")]
    upg_rects = [pygame.Rect(42 + i * 188, 392, 176, 86) for i in range(4)]

    while True:
        pulse += 0.07
        draw_screen_bg(canvas, assets, bg_idx, dim_alpha=95)
        bg_name = bgs[bg_idx % len(bgs)][0] if bgs else "DEFAULT"

        draw_btn(canvas, back_rect, "< MENU", fonts["ui_bold"], GRAY)
        title_x = 350 if two_player else 164
        if two_player:
            draw_btn(canvas, slot_btn, f"SELECT: P{active_slot}", fonts["ui_bold"], CYAN if active_slot == 1 else MAGENTA)
        t_hang = _fit_surf(f"{mode_label} HANGAR", fonts["h2"], CYAN, ar_btn.x - title_x - 14, fonts["ui_bold"])
        canvas.blit(t_hang, (title_x, 39 - t_hang.get_height() // 2))
        draw_btn(canvas, ar_btn, f"SECTOR: {arenas[ar_idx].upper()}" if lock_arena else f"ARENA: {arenas[ar_idx].upper()}", fonts["small"], GRAY if lock_arena else PURPLE)
        bg_lbl = f"BG: {bg_name} ({bg_idx + 1}/{len(bgs)})" if bgs else "BG: DEFAULT"
        draw_btn(canvas, bg_btn, bg_lbl, fonts["small"], YELLOW)

        sel_key = ship_keys[p1_idx if active_slot == 1 else p2_idx]
        sel_cfg = SHIP_CONFIG.get(sel_key, {})
        unlocked = is_ship_unlocked(db, sel_key)

        for idx, (rect, sk) in enumerate(zip(card_rects, ship_keys)):
            scfg = SHIP_CONFIG.get(sk, {})
            is_u = is_ship_unlocked(db, sk)
            is_p1, is_p2 = (idx == p1_idx), (two_player and idx == p2_idx)
            bcol = CYAN if is_p1 else (MAGENTA if is_p2 else (GREEN if is_u else DARK_GRAY))
            pygame.draw.rect(canvas, (22, 32, 56) if (is_p1 or is_p2) else PANEL_BG, rect, border_radius=12)
            pygame.draw.rect(canvas, bcol, rect, width=3 if (is_p1 or is_p2) else 1, border_radius=12)
            th = thumb_cache[sk]
            canvas.blit(th, th.get_rect(center=(rect.centerx, rect.y + 46)).topleft)
            nm = _fit_surf(scfg.get("name", sk).upper(), fonts["tiny"], WHITE if is_u else GRAY, rect.width - 12)
            canvas.blit(nm, (rect.centerx - nm.get_width() // 2, rect.y + 86))
            if not is_u:
                cost_s = f"{scfg.get('unlock_cost', 0)} {'C' if scfg.get('unlock_currency') == 'gems' else 'SH'}"
                lk = fonts["tiny"].render(f"LOCK {cost_s}", True, GOLD)
                canvas.blit(lk, (rect.centerx - lk.get_width() // 2, rect.y + 106))
            elif is_p1 or is_p2:
                tag = "P1 & P2" if (is_p1 and is_p2) else ("P1" if is_p1 else "P2")
                pt = fonts["tiny"].render(tag, True, bcol)
                canvas.blit(pt, (rect.centerx - pt.get_width() // 2, rect.y + 106))

        upgs = get_ship_upgrades(db, sel_key)
        for urect, (st_key, st_lbl) in zip(upg_rects, upg_stats):
            lv = upgs.get(st_key, 0)
            max_lv = UPGRADE_CONFIG["max_level"]
            pygame.draw.rect(canvas, PANEL_BG, urect, border_radius=10)
            pygame.draw.rect(canvas, GREEN if lv >= max_lv else CYAN, urect, width=1, border_radius=10)
            t1 = fonts["small"].render(f"{st_lbl} LV.{lv}/{max_lv}", True, WHITE)
            t2 = fonts["tiny"].render("MAXED" if lv >= max_lv else f"+UPG ({get_upgrade_cost(lv)} SH)", True, GOLD if lv >= max_lv else YELLOW)
            canvas.blit(t1, (urect.centerx - t1.get_width() // 2, urect.y + 18))
            canvas.blit(t2, (urect.centerx - t2.get_width() // 2, urect.y + 50))

        prev_box = pygame.Rect(815, 86, 435, 535)
        pygame.draw.rect(canvas, PANEL_BG, prev_box, border_radius=16)
        pygame.draw.rect(canvas, sel_cfg.get("color", CYAN), prev_box, width=2, border_radius=16)
        eq_skin = db.get("equipped_skin", "default")
        pack = get_tinted_ship_pack(ships, sel_key, eq_skin)
        rot_s = pygame.transform.rotozoom(pack[0], math.sin(pulse) * 16, 1.35)
        canvas.blit(rot_s, rot_s.get_rect(center=(prev_box.centerx, prev_box.y + 145)).topleft)

        stitle = _fit_surf(sel_cfg.get("name", sel_key).upper(), fonts["h2"], sel_cfg.get("color", CYAN), prev_box.width - 36, fonts["ui_bold"])
        canvas.blit(stitle, (prev_box.centerx - stitle.get_width() // 2, prev_box.y + 245))
        tier_t = _fit_surf(f"TIER: {sel_cfg.get('tier', 'PRO')}  |  WEAPON: {sel_cfg.get('weapon', '').upper()}", fonts["small"], GOLD, prev_box.width - 36)
        ab_t = _fit_surf(f"ABILITY: {sel_cfg.get('ability', '')}", fonts["small"], GREEN, prev_box.width - 36)
        canvas.blit(tier_t, (prev_box.centerx - tier_t.get_width() // 2, prev_box.y + 286))
        canvas.blit(ab_t, (prev_box.centerx - ab_t.get_width() // 2, prev_box.y + 314))

        dline, dy = "", prev_box.y + 354
        for w in sel_cfg.get("desc", "").split():
            cand = (dline + " " + w).strip()
            if dline and fonts["small"].size(cand)[0] > prev_box.width - 48:
                ds = fonts["small"].render(dline, True, GRAY)
                canvas.blit(ds, (prev_box.centerx - ds.get_width() // 2, dy))
                dy += 22
                dline = w
            else:
                dline = cand
        if dline:
            ds = fonts["small"].render(dline, True, GRAY)
            canvas.blit(ds, (prev_box.centerx - ds.get_width() // 2, dy))

        wallet = _fit_surf(f"SHARDS: {db.get('shards', 0)}  |  CORES: {db.get('gems', 0)}", fonts["hud"], YELLOW, prev_box.width - 36)
        canvas.blit(wallet, (prev_box.centerx - wallet.get_width() // 2, prev_box.bottom - 48))

        if not unlocked:
            c_val = sel_cfg.get("unlock_cost", 0)
            c_unit = "CORES" if sel_cfg.get("unlock_currency") == "gems" else "SHARDS"
            draw_btn(canvas, unlock_btn, f"UNLOCK ({c_val} {c_unit})", fonts["ui_bold"], GOLD, (35, 30, 52), GOLD)
        else:
            draw_btn(canvas, unlock_btn, "SHIP READY", fonts["ui_bold"], GREEN)

        draw_btn(canvas, skin_btn, f"SKIN: {SKINS_CONFIG.get(eq_skin, {}).get('name', 'DEFAULT')[:14]}", fonts["small"], MAGENTA)
        p1_ok = is_ship_unlocked(db, ship_keys[p1_idx])
        p2_ok = (not two_player) or is_ship_unlocked(db, ship_keys[p2_idx])
        draw_btn(canvas, launch_rect, "LAUNCH BATTLE >" if (p1_ok and p2_ok) else "UNLOCK SHIP FIRST", fonts["ui_bold"], GREEN if (p1_ok and p2_ok) else GRAY)

        if status_msg:
            canvas.blit(_fit_surf(status_msg, fonts["small"], GOLD, 740), (42, 505))

        viewport.present(screen, canvas)
        clicked = None
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport):
                return QUIT_TOKEN
            if is_back_event(ev):
                return None
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked = viewport.norm_to_logical(ev.x, ev.y)

        if clicked:
            lx, ly = clicked
            if back_rect.collidepoint(lx, ly):
                sfx.play("click")
                return None
            if two_player and slot_btn.collidepoint(lx, ly):
                active_slot = 2 if active_slot == 1 else 1
                sfx.play("click")
            elif ar_btn.collidepoint(lx, ly) and not lock_arena:
                ar_idx = (ar_idx + 1) % len(arenas)
                sfx.play("click")
            elif bg_btn.collidepoint(lx, ly) and bgs:
                bg_idx = (bg_idx + 1) % len(bgs)
                _persist_bg(settings, bg_idx)
                sfx.play("click")
            elif unlock_btn.collidepoint(lx, ly) and not unlocked:
                ok, msg = unlock_ship(db, sel_key)
                status_msg = msg
                sfx.play("achievement" if ok else "error")
            elif skin_btn.collidepoint(lx, ly):
                unlocked_s = db.get("unlocked_skins", ["default"])
                if unlocked_s:
                    db["equipped_skin"] = unlocked_s[(unlocked_s.index(eq_skin) + 1) % len(unlocked_s)] if eq_skin in unlocked_s else "default"
                    save_db(db)
                    sfx.play("click")
            elif launch_rect.collidepoint(lx, ly) and p1_ok and p2_ok:
                sfx.play("win")
                return ship_keys[p1_idx], ship_keys[p2_idx], arenas[ar_idx], bg_idx
            for idx, rect in enumerate(card_rects):
                if rect.collidepoint(lx, ly):
                    if active_slot == 1:
                        p1_idx = idx
                    else:
                        p2_idx = idx
                    status_msg = ""
                    sfx.play("click")
                    break
            for urect, (st_key, _) in zip(upg_rects, upg_stats):
                if urect.collidepoint(lx, ly):
                    status_msg = f"UPGRADED {st_key.upper()}!" if upgrade_ship_stat(db, sel_key, st_key) else "INSUFFICIENT SHARDS OR MAXED"
                    sfx.play("upgrade" if "UPGRADED" in status_msg else "error")
                    break
        clock.tick(60)
