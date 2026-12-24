import math, random, pygame
from assets_loader import draw_screen_bg, get_tinted_ship_pack, get_ui_icon, get_hero_rot
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, MAGENTA, GREEN, YELLOW, ORANGE, RED, WHITE, GRAY, GOLD, PURPLE, APP_TITLE, SHIP_CONFIG, PILOTS_CONFIG
from lifecycle import QUIT_TOKEN
from monetization import get_ad_manager
from paths import is_android
from progression import is_ship_unlocked, get_daily_login_status, xp_for_next_level, ensure_daily_missions, get_rank_info, get_ship_evo_level
from shop_ui import store_and_pass_screen
from storage import save_settings
from tutorial_ui import draw_spotlight_overlay
from ui_armory import loadout_armory_screen
from ui_hangar import hangar_select, _persist_bg
from ui_kit import fit_surf, draw_aaa_btn, draw_aaa_card, draw_glass_panel, draw_rank_badge, ScrollView, UITapTracker, hit_tap, edit_callsign_modal

def main_menu(screen, canvas, viewport, clock, assets, db, sfx, settings, init_diff=1, init_arena=0, init_bg=0):
    fonts, bgs, ships = assets["fonts"], (assets.get("bgs") or []), assets["ships"]
    ui_icons = assets.get("ui_icons") or {}
    ped_im = get_ui_icon(assets, "pad_squad", (310, 175)) or get_ui_icon(assets, "pedestal_holo", (296, 158))
    sh_ic, co_ic, hand_ic = get_ui_icon(assets, "icon_shard", 24), get_ui_icon(assets, "icon_core", 24), get_ui_icon(assets, "ui_tap_hand", 76)
    nav_ics = {k: get_ui_icon(assets, f"nav_{k.lower()}", 38) for k in ("ARMORY", "STORE", "MISSIONS", "RECORDS", "SETTINGS")}
    mode_ics = {"RANKED": get_ui_icon(assets, "ui_crown_victory", (34, 28)), "BOSS_RUSH": get_ui_icon(assets, "boss_skull", 32), "LAN": get_ui_icon(assets, "nav_lan", 32)}
    sfx.play_bgm("menu"); ad_mgr = get_ad_manager()
    ai_diffs, arenas = ["EASY", "NORMAL", "HARD", "INSANE"], ["walls", "warp"]
    diff_idx, arena_idx = int(init_diff) % len(ai_diffs), int(init_arena) % len(arenas)
    bg_idx = (int(init_bg) % len(bgs)) if bgs else 0
    if not db.get("callsign_set", False):
        if edit_callsign_modal(screen, canvas, viewport, clock, fonts, sfx, db, first_run=True, bg_draw_fn=lambda: draw_screen_bg(canvas, assets, bg_idx, dim_alpha=125, use_lobby=True)) == QUIT_TOKEN:
            return QUIT_TOKEN, 0, 0, 0
    pulse, spin_ang, spin_vel, tracker, exit_warn_t = 0.0, 0.0, 0.0, UITapTracker(), 0
    left_open, mode_open, l_anim, r_anim = False, False, 0.0, 0.0
    tut_step = 0 if not settings.get("menu_tut_done", False) else -1
    ex_parts = []
    pygame.event.clear()
    ship_keys = [k for k in SHIP_CONFIG if k in ships] or list(ships.keys())
    demo_key = db.get("last_ship", ship_keys[0]) if db.get("last_ship") in ships else ship_keys[0]

    modes = [m for m in [
        ("RANKED", "RANKED DUEL", "Climb Bronze -> Conqueror", GOLD),
        ("ARCADE", "QUICK DUEL", "1v1 AI Tactical Fight", CYAN),
        ("WAVE", "WAVE SURVIVAL", "Waves, Perks & Bosses", MAGENTA),
        ("BOSS_RUSH", "BOSS RUSH", "3 Mega Bosses + Cores", RED),
        ("DAILY", "DAILY CHALLENGE", "60s Modifier + Cores", PURPLE),
        ("CAMPAIGN", "CAMPAIGN", "10 Sectors & 30 Stars", ORANGE),
        ("LAN", "4P WI-FI / LAN", "4P Squad Co-op & PvP", GREEN),
        ("LOCAL2P", "2P LOCAL", "Same-Device Duel", YELLOW),
    ] if not (is_android() and m[0] == "LOCAL2P")]
    sel_mode_idx = 0
    mode_sv = ScrollView(pygame.Rect(788, 174, 444, 370)); mode_sv.set_content_height(len(modes) * 80 + 8)
    ship_zone = pygame.Rect(270, 120, 580, 390)
    left_btns = [("ARMORY", "ARMORY", "Pilots & Chips", CYAN, "chip"), ("STORE", "STORE", "Skins & Royale", GOLD, "store"),
                 ("MISSIONS", "MISSIONS", "Daily Shards", GREEN, "trophy"), ("RECORDS", "RECORDS", "Rank & Guide", MAGENTA, "crown"),
                 ("SETTINGS", "SETTINGS", "Controls & HUD", (110, 185, 255), "gear")]
    prof_r, rank_r, cur_box = pygame.Rect(28, 12, 268, 72), pygame.Rect(302, 12, 72, 72), pygame.Rect(WIDTH - 378, 14, 344, 68)
    mode_card_r = pygame.Rect(850, 368, 400, 126)
    diff_r, arena_r, bg_r = pygame.Rect(850, 504, 126, 54), pygame.Rect(986, 504, 126, 54), pygame.Rect(1122, 504, 128, 54)
    play_r, quit_r = pygame.Rect(850, 572, 400, 96), pygame.Rect(28, 616, 120, 52)
    tut_skip_r = pygame.Rect(WIDTH - 190, 108, 160, 44)

    while True:
        pulse += 0.06
        l_anim += ((1.0 if left_open else 0.0) - l_anim) * 0.24
        r_anim += ((1.0 if mode_open else 0.0) - r_anim) * 0.24
        if int(pulse * 10) % 30 == 0: ad_mgr.poll_preload()
        draw_screen_bg(canvas, assets, bg_idx, dim_alpha=70, use_lobby=True)
        ppos, bg_name = tracker.pressed_pos(), (bgs[bg_idx % len(bgs)][0] if bgs else "DEEP SPACE")

        draw_glass_panel(canvas, pygame.Rect(0, 0, WIDTH, 94), CYAN, 185, cut=0); pygame.draw.line(canvas, CYAN, (0, 94), (WIDTH, 94), 2)
        draw_glass_panel(canvas, prof_r, CYAN, 205, cut=10)
        eq_p = db.get("equipped_pilot", "pilot_nova")
        p_img = (assets.get("pilots") or {}).get(eq_p, {}).get("sm")
        if p_img: canvas.blit(p_img, (36, 21))
        lvl, xp_c = db.get("level", 1), db.get("xp", 0); xp_req = xp_for_next_level(lvl)
        r_name, r_col, _, _ = get_rank_info(db.get("rank_rp", 0))
        draw_glass_panel(canvas, rank_r, r_col, 205, cut=10); draw_rank_badge(canvas, rank_r.centerx, rank_r.centery, r_name, r_col, 24, ui_icons=ui_icons)
        canvas.blit(fit_surf(str(db.get("callsign") or PILOTS_CONFIG.get(eq_p, {}).get("name", "PILOT")).upper(), fonts["ui_bold"], WHITE, 185), (98, 17))
        canvas.blit(fit_surf(f"LV.{lvl} | {r_name} ({db.get('rank_rp', 0)} RP)", fonts["tiny"], r_col, 188), (98, 46))
        pygame.draw.rect(canvas, (6, 10, 20), (98, 68, 178, 8), border_radius=4)
        if xp_c > 0: pygame.draw.rect(canvas, CYAN, (98, 68, max(6, int(178 * min(1.0, xp_c / max(1, xp_req)))), 8), border_radius=4)
        tbox = pygame.Rect(388, 12, 496, 68); draw_glass_panel(canvas, tbox, GOLD, 195, cut=12)
        ttl = fit_surf(APP_TITLE.upper(), fonts["h1"], GOLD, 456, fonts["h2"]); canvas.blit(ttl, (tbox.centerx - ttl.get_width() // 2, tbox.centery - ttl.get_height() // 2))
        draw_glass_panel(canvas, cur_box, GOLD, 205, cut=10)
        if sh_ic: canvas.blit(sh_ic, (cur_box.x + 12, cur_box.y + 9))
        if co_ic: canvas.blit(co_ic, (cur_box.x + 12, cur_box.y + 37))
        canvas.blit(fonts["hud"].render(f"SHARDS: {db.get('shards', 0)}", True, YELLOW), (cur_box.x + (42 if sh_ic else 16), cur_box.y + 8))
        canvas.blit(fonts["hud"].render(f"CORES: {db.get('gems', 0)}", True, CYAN), (cur_box.x + (42 if co_ic else 16), cur_box.y + 37))
        draw_aaa_btn(canvas, pygame.Rect(cur_box.right - 92, cur_box.y + 14, 80, 40), "+SHOP", fonts["tiny"], GOLD, (34, 42, 72))

        cx, cy = 545, 326
        if ped_im: canvas.blit(ped_im, ped_im.get_rect(center=(cx, cy + 92)).topleft)
        if abs(spin_vel) > 0.03: spin_ang = (spin_ang + spin_vel) % 360.0; spin_vel *= 0.945
        else: spin_vel = 0.0
        bob = math.sin(pulse * 1.35) * 6.0; show_ang = (spin_ang + math.sin(pulse * 0.85) * 9.0) % 360.0
        if len(ex_parts) < 18 and random.random() < 0.55: ex_parts.append([cx + random.uniform(-16, 16), cy + 44, random.uniform(-0.5, 0.5), random.uniform(1.0, 2.2), 18])
        for p in ex_parts[:]:
            p[0] += p[2]; p[1] += p[3]; p[4] -= 1
            if p[4] <= 0: ex_parts.remove(p)
            else: pygame.draw.circle(canvas, CYAN if p[4] > 9 else GOLD, (int(p[0]), int(p[1])), max(1, p[4] // 5))
        pack = get_tinted_ship_pack(ships, demo_key, db.get("equipped_skin", "default"))
        rot_demo = get_hero_rot(pack[0], show_ang, 1.28)
        canvas.blit(rot_demo, rot_demo.get_rect(center=(cx, int(cy - 22 + bob))).topleft)
        pet_pack = (assets.get("pets") or {}).get(db.get("equipped_pet", "wingman"))
        if pet_pack: canvas.blit(pet_pack["hi"], pet_pack["hi"].get_rect(center=(cx + int(math.cos(pulse * 0.7) * 145), cy - 68 + int(math.sin(pulse * 1.6) * 12))).topleft)
        scfg = SHIP_CONFIG.get(demo_key, {}); evo_lv, _, _ = get_ship_evo_level(db, demo_key)
        info_pill = pygame.Rect(330, 502, 430, 74); draw_glass_panel(canvas, info_pill, scfg.get("color", CYAN), 185)
        nm_s = fit_surf(f"{scfg.get('name', '').upper()}" + (f" [EVO.{evo_lv}]" if evo_lv > 0 else ""), fonts["h2"], GOLD if evo_lv >= 3 else scfg.get("color", CYAN), 400)
        ab_s = fit_surf(f"{scfg.get('weapon', '').upper()} • {scfg.get('ability', '')}  |  < SWIPE 360 >", fonts["tiny"], WHITE, 400)
        canvas.blit(nm_s, (cx - nm_s.get_width() // 2, info_pill.y + 10)); canvas.blit(ab_s, (cx - ab_s.get_width() // 2, info_pill.y + 44))

        dw = int(96 + 188 * l_anim); l_panel = pygame.Rect(24, 112, dw, 488)
        draw_glass_panel(canvas, l_panel, CYAN, 195 if l_anim > 0.2 else 160, cut=12)
        l_tog = pygame.Rect(l_panel.right - 14, l_panel.centery - 40, 28, 80)
        draw_aaa_btn(canvas, l_tog, "<" if left_open else ">", fonts["ui_bold"], CYAN, (18, 34, 62))
        can_daily, _, _ = get_daily_login_status(db); has_claim = any(t["progress"] >= t["target"] and not t.get("claimed") for t in ensure_daily_missions(db))
        left_rects = []
        for i, (bid, btxt, bsub, bcol, bic) in enumerate(left_btns):
            lr = pygame.Rect(34, 126 + i * 92, dw - 24, 80); left_rects.append((lr, bid))
            has_b = (bid == "STORE" and can_daily) or (bid == "MISSIONS" and has_claim)
            draw_aaa_btn(canvas, lr, "" if l_anim < 0.35 else btxt, fonts["btn"], bcol, PANEL_BG, WHITE, pressed=bool(ppos and lr.collidepoint(*ppos)), accent_bar=l_anim >= 0.35, icon=bic, icon_surf=nav_ics.get(bid), bg_alpha=210, badge=has_b)
            if l_anim < 0.35:
                lbl_s = fit_surf(btxt[:7], fonts["tiny"], bcol, lr.width - 8); canvas.blit(lbl_s, (lr.centerx - lbl_s.get_width() // 2, lr.bottom - 20))
            elif l_anim > 0.75:
                sub_s = fit_surf(bsub, fonts["tiny"], GRAY, lr.width - 68); canvas.blit(sub_s, (lr.x + 62, lr.bottom - 22))

        cur_m_id, cur_m_t, cur_m_d, cur_m_col = modes[sel_mode_idx]
        draw_aaa_card(canvas, mode_card_r, cur_m_col, True, 14, 215)
        canvas.blit(fit_surf("SELECTED MODE", fonts["tiny"], GRAY, 220), (mode_card_r.x + 18, mode_card_r.y + 12))
        canvas.blit(fit_surf(cur_m_t, fonts["h2"], cur_m_col, 260), (mode_card_r.x + 18, mode_card_r.y + 36))
        canvas.blit(fit_surf(cur_m_d, fonts["small"], WHITE, 260), (mode_card_r.x + 18, mode_card_r.y + 72))
        draw_aaa_btn(canvas, pygame.Rect(mode_card_r.right - 134, mode_card_r.y + 24, 118, 76), "MODES ^" if mode_open else "CHANGE", fonts["small"], GOLD, (28, 44, 78))
        draw_aaa_btn(canvas, diff_r, f"AI:{ai_diffs[diff_idx][:4]}", fonts["small"], ORANGE, pressed=bool(ppos and diff_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, arena_r, f"MAP:{arenas[arena_idx].upper()}", fonts["small"], PURPLE, pressed=bool(ppos and arena_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, bg_r, f"BG:{bg_name[:7]}", fonts["small"], CYAN, pressed=bool(ppos and bg_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, play_r, "DEPLOY  >", fonts["h1"], GOLD, (20, 72, 48), WHITE, pressed=bool(ppos and play_r.collidepoint(*ppos)), icon="play", shimmer_t=pulse, bg_alpha=248)
        if any(not is_ship_unlocked(db, k) and SHIP_CONFIG[k].get("unlock_currency") == "shards" and db.get("shards", 0) >= SHIP_CONFIG[k].get("unlock_cost", 99999) for k in SHIP_CONFIG):
            ub = fit_surf("NEW SHIP UNLOCK READY!", fonts["tiny"], GREEN, 380); canvas.blit(ub, (play_r.centerx - ub.get_width() // 2, play_r.y - 22))
        if not is_android(): draw_aaa_btn(canvas, quit_r, "QUIT", fonts["small"], RED)

        m_rects = []
        if r_anim > 0.04:
            dx_m = int((1.0 - r_anim) * 480)
            md_box = pygame.Rect(776 + dx_m, 110, 474, 448); draw_aaa_card(canvas, md_box, GOLD, True, 16, 238)
            canvas.blit(fonts["h2"].render("SELECT BATTLE MODE", True, GOLD), (md_box.x + 22, md_box.y + 14))
            close_m = pygame.Rect(md_box.right - 92, md_box.y + 12, 74, 38); draw_aaa_btn(canvas, close_m, "CLOSE", fonts["tiny"], RED)
            mode_sv.rect.x = md_box.x + 12; canvas.set_clip(mode_sv.rect)
            for i, (mid, m_t, m_d, col) in enumerate(modes):
                mr = pygame.Rect(md_box.x + 16, int(176 + i * 80 - mode_sv.scroll_y), 426, 70); m_rects.append((mr, i)); sel = (i == sel_mode_idx)
                draw_aaa_btn(canvas, mr, "", fonts["ui_bold"], col, (28, 46, 84) if sel else PANEL_BG, WHITE, accent_bar=True, shimmer_t=pulse if sel else 0.0)
                if mode_ics.get(mid): canvas.blit(mode_ics[mid], mode_ics[mid].get_rect(center=(mr.right - 34, mr.centery)).topleft)
                canvas.blit(fit_surf(m_t, fonts["btn"], GOLD if sel else col, mr.width - 72), (mr.x + 20, mr.y + 9)); canvas.blit(fit_surf(m_d, fonts["tiny"], WHITE, mr.width - 72), (mr.x + 20, mr.y + 39))
            canvas.set_clip(None); mode_sv.draw_scrollbar(canvas, GOLD)
        else: close_m = None

        tut_targets = [(ship_zone, "360 HERO SHOWCASE", "Swipe left or right on your starship to inspect it in 360 degrees!"),
                       (pygame.Rect(24, 112, 96, 488), "QUICK DRAWER & DOCK", "Tap icons or '>' handle for Pilots, Tech Chips, Store, Missions & Settings!"),
                       (mode_card_r, "MODE & MAP SELECT", "Tap CHANGE to pick Ranked, Wave Survival, Boss Rush, Campaign or 4P LAN!"),
                       (play_r, "CLICK THIS BUTTON TO START!", "Tap DEPLOY to enter Hangar & launch into your first galactic battle!")]
        if 0 <= tut_step < len(tut_targets): draw_spotlight_overlay(canvas, fonts, *tut_targets[tut_step], pulse, hand_ic, tut_skip_r, f"GUIDE {tut_step + 1}/4")
        if exit_warn_t > 0:
            exit_warn_t -= 1; ew = fit_surf("PRESS BACK AGAIN TO EXIT", fonts["ui_bold"], GOLD, 420); ep = pygame.Rect(WIDTH // 2 - ew.get_width() // 2 - 24, HEIGHT - 122, ew.get_width() + 48, 42)
            draw_glass_panel(canvas, ep, GOLD, 225, cut=10); canvas.blit(ew, (ep.centerx - ew.get_width() // 2, ep.centery - ew.get_height() // 2))
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx, [mode_sv] if mode_open else [])
        if tracker.down_pos and ship_zone.collidepoint(*tracker.down_pos) and abs(tracker.swipe_dx) > 0.15 and not mode_open:
            spin_vel = max(-18.0, min(18.0, -tracker.swipe_dx * 0.65)); spin_ang = (spin_ang + spin_vel) % 360.0
        if quit_req: return QUIT_TOKEN, 0, 0, 0
        if back_req:
            if mode_open: mode_open = False; sfx.play("click")
            elif left_open: left_open = False; sfx.play("click")
            elif exit_warn_t > 0: return "QUIT", diff_idx, arena_idx, bg_idx
            else: exit_warn_t = 120; sfx.play("click")
        if tap:
            if 0 <= tut_step < len(tut_targets):
                if hit_tap(tut_skip_r, tap): tut_step = -1; settings["menu_tut_done"] = True; save_settings(settings); sfx.play("click")
                else:
                    tut_step += 1; sfx.play("click")
                    if tut_step >= len(tut_targets): tut_step = -1; settings["menu_tut_done"] = True; save_settings(settings)
                continue
            if mode_open:
                if close_m and hit_tap(close_m, tap): mode_open = False; sfx.play("click"); continue
                picked = False
                for mr, idx in m_rects:
                    if hit_tap(mr, tap, slop=6, clip_rect=mode_sv.rect): sel_mode_idx = idx; mode_open = False; picked = True; sfx.play("click"); break
                if not picked and not pygame.Rect(776, 110, 474, 448).collidepoint(*tap[1]): mode_open = False
                continue
            if hit_tap(l_tog, tap): left_open = not left_open; sfx.play("click")
            elif hit_tap(prof_r, tap):
                sfx.play("click")
                if loadout_armory_screen(screen, canvas, viewport, clock, assets, db, sfx, settings, bg_idx) == QUIT_TOKEN: return QUIT_TOKEN, 0, 0, 0
            elif hit_tap(rank_r, tap): sfx.play("click"); return "RECORDS", diff_idx, arena_idx, bg_idx
            elif hit_tap(cur_box, tap):
                sfx.play("click")
                if store_and_pass_screen(screen, canvas, viewport, clock, assets, db, sfx, demo_key, "STORE", settings=settings, bg_idx=bg_idx) == QUIT_TOKEN: return QUIT_TOKEN, 0, 0, 0
            elif hit_tap(mode_card_r, tap): mode_open = True; sfx.play("click")
            elif hit_tap(play_r, tap): sfx.play("win"); return cur_m_id, ai_diffs[diff_idx], arenas[arena_idx], bg_idx
            elif hit_tap(diff_r, tap): diff_idx = (diff_idx + 1) % len(ai_diffs); sfx.play("click")
            elif hit_tap(arena_r, tap): arena_idx = (arena_idx + 1) % len(arenas); sfx.play("click")
            elif hit_tap(bg_r, tap) and bgs: bg_idx = (bg_idx + 1) % len(bgs); _persist_bg(settings, bg_idx); sfx.play("click")
            elif not is_android() and hit_tap(quit_r, tap): return "QUIT", diff_idx, arena_idx, bg_idx
            else:
                for lr, bid in left_rects:
                    if hit_tap(lr, tap):
                        sfx.play("click")
                        if bid == "ARMORY":
                            if loadout_armory_screen(screen, canvas, viewport, clock, assets, db, sfx, settings, bg_idx) == QUIT_TOKEN: return QUIT_TOKEN, 0, 0, 0
                        elif bid == "STORE":
                            if store_and_pass_screen(screen, canvas, viewport, clock, assets, db, sfx, demo_key, "PASS & DAILY" if can_daily else "STORE", settings=settings, bg_idx=bg_idx) == QUIT_TOKEN: return QUIT_TOKEN, 0, 0, 0
                        else: return bid, diff_idx, arena_idx, bg_idx
                        break
        clock.tick(60)
