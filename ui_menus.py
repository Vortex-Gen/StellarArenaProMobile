import math, pygame
from assets_loader import draw_screen_bg, get_tinted_ship_pack, get_ui_icon
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, MAGENTA, GREEN, YELLOW, ORANGE, RED, WHITE, GRAY, GOLD, PURPLE, APP_TITLE, SHIP_CONFIG, PILOTS_CONFIG
from lifecycle import QUIT_TOKEN
from monetization import get_ad_manager
from paths import is_android
from progression import is_ship_unlocked, get_daily_login_status, xp_for_next_level, ensure_daily_missions, get_rank_info, get_ship_evo_level
from shop_ui import store_and_pass_screen
from ui_armory import loadout_armory_screen
from ui_hangar import hangar_select, _persist_bg
from ui_kit import fit_surf, draw_aaa_btn, draw_glass_panel, draw_rank_badge, ScrollView, UITapTracker, hit_tap

def main_menu(screen, canvas, viewport, clock, assets, db, sfx, settings, init_diff=1, init_arena=0, init_bg=0):
    fonts, bgs, ships = assets["fonts"], (assets.get("bgs") or []), assets["ships"]
    ui_icons = assets.get("ui_icons") or {}
    pedestal_im = get_ui_icon(assets, "pedestal_holo", (296, 158))
    sh_ic, co_ic = get_ui_icon(assets, "icon_shard", 24), get_ui_icon(assets, "icon_core", 24)
    nav_ics = {k: get_ui_icon(assets, f"nav_{k.lower()}", 36) for k in ("ARMORY", "STORE", "MISSIONS", "RECORDS", "SETTINGS")}
    mode_ics = {"RANKED": get_ui_icon(assets, "ui_crown_victory", (34, 26)), "BOSS_RUSH": get_ui_icon(assets, "boss_skull", 30), "LAN": get_ui_icon(assets, "nav_lan", 30)}
    sfx.play_bgm("menu"); ad_mgr = get_ad_manager()
    ai_diffs, arenas = ["EASY", "NORMAL", "HARD", "INSANE"], ["walls", "warp"]
    diff_idx, arena_idx = int(init_diff) % len(ai_diffs), int(init_arena) % len(arenas)
    bg_idx = (int(init_bg) % len(bgs)) if bgs else 0
    pulse, spin_ang, spin_vel, tracker, exit_warn_t = 0.0, 0.0, 0.0, UITapTracker(), 0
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
        ("LAN", "4P WI-FI / LAN", "4-Player Co-op, Raid & PvP", GREEN),
        ("LOCAL2P", "2P LOCAL", "Same-Device Duel", YELLOW),
    ] if not (is_android() and m[0] == "LOCAL2P")]
    sel_mode_idx = 0
    left_panel, right_panel = pygame.Rect(28, 104, 290, 486), pygame.Rect(846, 104, 406, 456)
    mode_sv = ScrollView(pygame.Rect(858, 112, 382, 438)); mode_sv.set_content_height(len(modes) * 86 + 8)
    ship_zone = pygame.Rect(334, 116, 496, 366)
    left_btns = [("ARMORY", "PILOTS & CHIPS", CYAN, "chip"), ("STORE", "STORE & ROYALE", GOLD, "store"),
                 ("MISSIONS", "MISSIONS", GREEN, "trophy"), ("RECORDS", "RECORDS", MAGENTA, "crown"), ("SETTINGS", "SETTINGS", (110, 185, 255), "gear")]
    left_rects = [(pygame.Rect(42, 116 + i * 92, 262, 78), bid, btxt, bcol, bic) for i, (bid, btxt, bcol, bic) in enumerate(left_btns)]
    prof_r, rank_r, cur_box = pygame.Rect(34, 12, 268, 72), pygame.Rect(308, 12, 72, 72), pygame.Rect(WIDTH - 384, 14, 342, 68)
    diff_r, arena_r, bg_r = pygame.Rect(334, 608, 152, 56), pygame.Rect(496, 608, 152, 56), pygame.Rect(658, 608, 184, 56)
    play_r, quit_r = pygame.Rect(850, 586, 400, 82), pygame.Rect(42, 608, 140, 56)
    info_pill = pygame.Rect(354, 474, 456, 74)

    while True:
        pulse += 0.06
        if int(pulse * 10) % 30 == 0: ad_mgr.poll_preload()
        draw_screen_bg(canvas, assets, bg_idx, dim_alpha=74, use_lobby=True)
        ppos, bg_name = tracker.pressed_pos(), (bgs[bg_idx % len(bgs)][0] if bgs else "DEEP SPACE")

        draw_glass_panel(canvas, pygame.Rect(0, 0, WIDTH, 94), CYAN, 175, cut=0); pygame.draw.line(canvas, CYAN, (0, 94), (WIDTH, 94), 2)
        draw_glass_panel(canvas, prof_r, CYAN, 200, cut=10)
        eq_p = db.get("equipped_pilot", "pilot_nova")
        p_img = (assets.get("pilots") or {}).get(eq_p, {}).get("sm")
        if p_img: canvas.blit(p_img, (42, 21))
        lvl, xp_c = db.get("level", 1), db.get("xp", 0); xp_req = xp_for_next_level(lvl)
        r_name, r_col, _, _ = get_rank_info(db.get("rank_rp", 0))
        draw_glass_panel(canvas, rank_r, r_col, 200, cut=10); draw_rank_badge(canvas, rank_r.centerx, rank_r.centery, r_name, r_col, 24, ui_icons=ui_icons)
        canvas.blit(fit_surf(str(db.get("callsign") or PILOTS_CONFIG.get(eq_p, {}).get("name", "PILOT")).upper(), fonts["ui_bold"], WHITE, 185), (104, 17))
        canvas.blit(fit_surf(f"LV.{lvl} | {r_name} ({db.get('rank_rp', 0)} RP)", fonts["tiny"], r_col, 188), (104, 46))
        pygame.draw.rect(canvas, (6, 10, 20), (104, 68, 178, 8), border_radius=4)
        if xp_c > 0: pygame.draw.rect(canvas, CYAN, (104, 68, max(6, int(178 * min(1.0, xp_c / max(1, xp_req)))), 8), border_radius=4)

        tbox = pygame.Rect(390, 12, 496, 68); draw_glass_panel(canvas, tbox, GOLD, 190, cut=12)
        ttl = fit_surf(APP_TITLE.upper(), fonts["h1"], GOLD, 456, fonts["h2"]); canvas.blit(ttl, (tbox.centerx - ttl.get_width() // 2, tbox.centery - ttl.get_height() // 2))
        draw_glass_panel(canvas, cur_box, GOLD, 205, cut=10)
        if sh_ic: canvas.blit(sh_ic, (cur_box.x + 12, cur_box.y + 9))
        if co_ic: canvas.blit(co_ic, (cur_box.x + 12, cur_box.y + 37))
        canvas.blit(fonts["hud"].render(f"SHARDS: {db.get('shards', 0)}", True, YELLOW), (cur_box.x + (42 if sh_ic else 16), cur_box.y + 8))
        canvas.blit(fonts["hud"].render(f"CORES: {db.get('gems', 0)}", True, CYAN), (cur_box.x + (42 if co_ic else 16), cur_box.y + 37))
        draw_aaa_btn(canvas, pygame.Rect(cur_box.right - 96, cur_box.y + 14, 84, 38), "+SHOP", fonts["tiny"], GOLD, (34, 42, 72))

        draw_glass_panel(canvas, left_panel, CYAN, 105); draw_glass_panel(canvas, right_panel, GOLD, 105)
        can_daily, _, _ = get_daily_login_status(db)
        has_claim = any(t["progress"] >= t["target"] and not t.get("claimed") for t in ensure_daily_missions(db))
        for lr, bid, btxt, bcol, bic in left_rects:
            has_b = (bid == "STORE" and can_daily) or (bid == "MISSIONS" and has_claim)
            draw_aaa_btn(canvas, lr, btxt, fonts["btn"], bcol, PANEL_BG, WHITE, pressed=bool(ppos and lr.collidepoint(*ppos)), accent_bar=True, icon=bic, icon_surf=nav_ics.get(bid), bg_alpha=195, badge=has_b)

        cx, cy = 582, 306
        if pedestal_im: canvas.blit(pedestal_im, pedestal_im.get_rect(center=(cx, cy + 84)).topleft)
        if abs(spin_vel) > 0.03: spin_ang = (spin_ang + spin_vel) % 360.0; spin_vel *= 0.945
        else: spin_vel = 0.0
        bob = math.sin(pulse * 1.35) * 6.0
        show_ang = (spin_ang + math.sin(pulse * 0.85) * 10.0) % 360.0
        sh_w = int(124 - bob * 2.2); pygame.draw.ellipse(canvas, (6, 12, 26), (cx - sh_w // 2, cy + 92, sh_w, 20))
        pack = get_tinted_ship_pack(ships, demo_key, db.get("equipped_skin", "default"))
        rot_demo = pygame.transform.rotozoom(pack[0], show_ang, 1.18)
        canvas.blit(rot_demo, rot_demo.get_rect(center=(cx, int(cy - 26 + bob))).topleft)
        pet_pack = (assets.get("pets") or {}).get(db.get("equipped_pet", "wingman"))
        if pet_pack:
            px_d = cx + int(math.cos(pulse * 0.7) * 124); py_d = cy - 64 + int(math.sin(pulse * 1.6) * 12)
            canvas.blit(pet_pack["hi"], pet_pack["hi"].get_rect(center=(px_d, py_d)).topleft)

        scfg = SHIP_CONFIG.get(demo_key, {}); evo_lv, _, _ = get_ship_evo_level(db, demo_key)
        draw_glass_panel(canvas, info_pill, scfg.get("color", CYAN), 165)
        nm_s = fit_surf(("* " if evo_lv >= 3 else "") + f"{scfg.get('name', '').upper()}" + (f" [EVO LV.{evo_lv}]" if evo_lv > 0 else ""), fonts["h2"], GOLD if evo_lv >= 3 else scfg.get("color", CYAN), 426)
        ab_s = fit_surf(f"SKILL: {scfg.get('ability', '')}  |  < SWIPE TO SPIN 360 >", fonts["tiny"], WHITE, 426)
        canvas.blit(nm_s, (cx - nm_s.get_width() // 2, info_pill.y + 10)); canvas.blit(ab_s, (cx - ab_s.get_width() // 2, info_pill.y + 44))

        canvas.set_clip(mode_sv.rect); m_rects = []
        for i, (mid, m_t, m_d, col) in enumerate(modes):
            mr = pygame.Rect(860, int(116 + i * 86 - mode_sv.scroll_y), 360, 76); m_rects.append((mr, i)); sel = (i == sel_mode_idx)
            draw_aaa_btn(canvas, mr, "", fonts["ui_bold"], col, (28, 46, 84) if sel else PANEL_BG, WHITE, pressed=bool(ppos and mode_sv.rect.collidepoint(*ppos) and mr.collidepoint(*ppos)), accent_bar=True, shimmer_t=pulse if sel else 0.0, bg_alpha=225 if sel else 178)
            mic = mode_ics.get(mid)
            if mic: canvas.blit(mic, mic.get_rect(center=(mr.right - 34, mr.centery)).topleft)
            canvas.blit(fit_surf(m_t, fonts["btn"], GOLD if sel else col, mr.width - 68), (mr.x + 20, mr.y + 11))
            canvas.blit(fit_surf(m_d, fonts["tiny"], WHITE, mr.width - 68), (mr.x + 20, mr.y + 43))
        canvas.set_clip(None); mode_sv.draw_scrollbar(canvas, CYAN)

        cur_m_id, cur_m_t, _, _ = modes[sel_mode_idx]
        draw_aaa_btn(canvas, play_r, f"DEPLOY: {cur_m_t} >", fonts["h2"], GOLD, (22, 68, 48), WHITE, pressed=bool(ppos and play_r.collidepoint(*ppos)), icon="play", shimmer_t=pulse, bg_alpha=240)
        if any(not is_ship_unlocked(db, k) and SHIP_CONFIG[k].get("unlock_currency") == "shards" and db.get("shards", 0) >= SHIP_CONFIG[k].get("unlock_cost", 99999) for k in SHIP_CONFIG):
            ub = fit_surf("NEW SHIP UNLOCK READY IN HANGAR!", fonts["tiny"], GREEN, 380); canvas.blit(ub, (play_r.centerx - ub.get_width() // 2, play_r.y - 20))
        draw_aaa_btn(canvas, diff_r, f"AI: {ai_diffs[diff_idx]}", fonts["small"], ORANGE, pressed=bool(ppos and diff_r.collidepoint(*ppos)), bg_alpha=205)
        draw_aaa_btn(canvas, arena_r, f"MAP: {arenas[arena_idx].upper()}", fonts["small"], PURPLE, pressed=bool(ppos and arena_r.collidepoint(*ppos)), bg_alpha=205)
        draw_aaa_btn(canvas, bg_r, f"BG: {bg_name[:12]}", fonts["small"], CYAN, pressed=bool(ppos and bg_r.collidepoint(*ppos)), bg_alpha=205)
        if not is_android(): draw_aaa_btn(canvas, quit_r, "QUIT", fonts["ui_bold"], RED, pressed=bool(ppos and quit_r.collidepoint(*ppos)))
        if exit_warn_t > 0:
            exit_warn_t -= 1; ew = fit_surf("PRESS BACK AGAIN TO EXIT", fonts["ui_bold"], GOLD, 420); ep = pygame.Rect(WIDTH // 2 - ew.get_width() // 2 - 24, HEIGHT - 122, ew.get_width() + 48, 42)
            draw_glass_panel(canvas, ep, GOLD, 225, cut=10); canvas.blit(ew, (ep.centerx - ew.get_width() // 2, ep.centery - ew.get_height() // 2))
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx, [mode_sv])
        if tracker.down_pos and ship_zone.collidepoint(*tracker.down_pos) and abs(tracker.swipe_dx) > 0.15:
            spin_vel = max(-18.0, min(18.0, -tracker.swipe_dx * 0.65)); spin_ang = (spin_ang + spin_vel) % 360.0
        if quit_req: return QUIT_TOKEN, 0, 0, 0
        if back_req:
            if exit_warn_t > 0: return "QUIT", diff_idx, arena_idx, bg_idx
            exit_warn_t = 120; sfx.play("click")
        if tap:
            if hit_tap(prof_r, tap):
                sfx.play("click")
                if loadout_armory_screen(screen, canvas, viewport, clock, assets, db, sfx, settings, bg_idx) == QUIT_TOKEN: return QUIT_TOKEN, 0, 0, 0
            elif hit_tap(rank_r, tap): sfx.play("click"); return "RECORDS", diff_idx, arena_idx, bg_idx
            elif hit_tap(cur_box, tap):
                sfx.play("click")
                if store_and_pass_screen(screen, canvas, viewport, clock, assets, db, sfx, demo_key, "STORE", settings=settings, bg_idx=bg_idx) == QUIT_TOKEN: return QUIT_TOKEN, 0, 0, 0
            for lr, bid, _, _, _ in left_rects:
                if hit_tap(lr, tap):
                    sfx.play("click")
                    if bid == "ARMORY":
                        if loadout_armory_screen(screen, canvas, viewport, clock, assets, db, sfx, settings, bg_idx) == QUIT_TOKEN: return QUIT_TOKEN, 0, 0, 0
                    elif bid == "STORE":
                        if store_and_pass_screen(screen, canvas, viewport, clock, assets, db, sfx, demo_key, "PASS & DAILY" if can_daily else "STORE", settings=settings, bg_idx=bg_idx) == QUIT_TOKEN: return QUIT_TOKEN, 0, 0, 0
                    else: return bid, diff_idx, arena_idx, bg_idx
                    break
            for mr, idx in m_rects:
                if hit_tap(mr, tap, slop=6, clip_rect=mode_sv.rect):
                    if sel_mode_idx == idx: sfx.play("win"); return modes[idx][0], ai_diffs[diff_idx], arenas[arena_idx], bg_idx
                    sel_mode_idx = idx; sfx.play("click"); break
            if hit_tap(play_r, tap): sfx.play("win"); return cur_m_id, ai_diffs[diff_idx], arenas[arena_idx], bg_idx
            elif hit_tap(diff_r, tap): diff_idx = (diff_idx + 1) % len(ai_diffs); sfx.play("click")
            elif hit_tap(arena_r, tap): arena_idx = (arena_idx + 1) % len(arenas); sfx.play("click")
            elif hit_tap(bg_r, tap) and bgs: bg_idx = (bg_idx + 1) % len(bgs); _persist_bg(settings, bg_idx); sfx.play("click")
            elif not is_android() and hit_tap(quit_r, tap): return "QUIT", diff_idx, arena_idx, bg_idx
        clock.tick(60)
