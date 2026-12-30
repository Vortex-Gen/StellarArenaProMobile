import math, os, random, pygame
from assets_loader import draw_screen_bg, get_tinted_ship_pack, get_ui_icon, get_hero_rot
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, MAGENTA, GREEN, YELLOW, ORANGE, RED, WHITE, GRAY, GOLD, PURPLE, APP_TITLE, SHIP_CONFIG, PILOTS_CONFIG, PETS_CONFIG, CHIPS_CONFIG, SQUAD_BONDS
from lifecycle import QUIT_TOKEN
from monetization import get_ad_manager
from network_guard import get_ad_guard
from paths import is_android
from progression import is_ship_unlocked, get_daily_login_status, xp_for_next_level, ensure_daily_missions, get_rank_info, get_ship_evo_level
from shop_ui import store_and_pass_screen
from storage import save_settings, save_db
from tutorial_ui import draw_spotlight_overlay
from ui_armory import loadout_armory_screen
from ui_hangar import hangar_select, _persist_bg
from fx import _get_glow
from perks import get_vector_icon
from platform_android import get_display_cutout_insets
from ui_kit import fit_surf, draw_aaa_btn, draw_glass_card, draw_glass_panel, draw_glass_pill, draw_rank_badge, draw_volumetric_rays, ScrollView, UITapTracker, hit_tap, edit_callsign_modal
from net_online import get_world_lobby
from ui_world_online import ONLINE_MODES, build_online_meta, draw_invite_popup, draw_world_drawer, sync_lobby_profile

def main_menu(screen, canvas, viewport, clock, assets, db, sfx, settings, init_diff=1, init_arena=0, init_bg=0):
    fonts, bgs, ships = assets["fonts"], (assets.get("bgs") or []), assets["ships"]
    ui_icons = assets.get("ui_icons") or {}
    ped_im = get_ui_icon(assets, "pad_squad", (330, 186)) or get_ui_icon(assets, "pedestal_holo", (310, 165))
    sh_ic, co_ic, hand_ic = get_ui_icon(assets, "icon_shard", 24), get_ui_icon(assets, "icon_core", 24), get_ui_icon(assets, "ui_tap_hand", 76)
    nav_ics = {k: get_ui_icon(assets, f"nav_{k.lower()}", 36) for k in ("ARMORY", "STORE", "MISSIONS", "RECORDS", "SETTINGS")}
    mode_ics = {"RANKED": get_ui_icon(assets, "ui_crown_victory", (34, 28)), "BOSS_RUSH": get_ui_icon(assets, "boss_skull", 32), "LAN": get_ui_icon(assets, "nav_lan", 32)}
    dim_veil = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA); dim_veil.fill((4, 8, 18, 130))
    sfx.play_bgm("menu"); ad_mgr = get_ad_manager()
    ai_diffs, arenas = ["EASY", "NORMAL", "HARD", "INSANE"], ["walls", "warp"]
    diff_idx, arena_idx = int(init_diff) % len(ai_diffs), int(init_arena) % len(arenas)
    bg_idx = (int(init_bg) % len(bgs)) if bgs else 0
    if not db.get("callsign_set", False):
        if edit_callsign_modal(screen, canvas, viewport, clock, fonts, sfx, db, first_run=True, bg_draw_fn=lambda: draw_screen_bg(canvas, assets, bg_idx, dim_alpha=125, use_lobby=True)) == QUIT_TOKEN:
            return QUIT_TOKEN, 0, 0, 0

    pulse, spin_ang, spin_vel, tracker, exit_warn_t = 0.0, 0.0, 0.0, UITapTracker(), 0
    cmd_open, mode_open, l_anim, r_anim = False, False, 0.0, 0.0
    tut_step = 0 if not settings.get("menu_tut_done", False) else -1
    ex_parts = []; pygame.event.clear(); last_prof_k = None; warm_a = 0
    ship_keys = [k for k in SHIP_CONFIG if k in ships] or list(ships.keys())
    unlocked_keys = [k for k in ship_keys if is_ship_unlocked(db, k)] or [ship_keys[0]]
    demo_key = db.get("last_ship", unlocked_keys[0]) if db.get("last_ship") in unlocked_keys else unlocked_keys[0]

    modes = [m for m in [
        ("RANKED", "RANKED DUEL", "Climb Bronze -> Conqueror", GOLD), ("ARCADE", "QUICK DUEL", "1v1 AI Tactical Fight", CYAN),
        ("WAVE", "WAVE SURVIVAL", "Waves, Perks & Bosses", MAGENTA), ("BOSS_RUSH", "BOSS RUSH", "3 Mega Bosses + Cores", RED),
        ("DAILY", "DAILY CHALLENGE", "60s Modifier + Cores", PURPLE), ("CAMPAIGN", "CAMPAIGN", "10 Sectors & 30 Stars", ORANGE),
        ("LAN", "4P WI-FI / LAN", "4P Squad Co-op & PvP", GREEN), ("LOCAL2P", "2P LOCAL", "Same-Device Duel", YELLOW),
    ] if not (is_android() and m[0] == "LOCAL2P")]
    sel_mode_idx = 0
    l_in, _, r_in, _ = get_display_cutout_insets()
    lx = max(28, min(64, l_in + 14 if l_in else 28))
    rx = max(30, min(64, r_in + 14 if r_in else 30))
    md_x = WIDTH - rx - 474
    mode_sv = ScrollView(pygame.Rect(md_x + 12, 174, 444, 370)); mode_sv.set_content_height(len(modes) * 80 + 8)
    ship_zone = pygame.Rect(180, 114, 590, 360)
    prv_h_r, nxt_h_r = pygame.Rect(194, 260, 56, 76), pygame.Rect(680, 260, 56, 76)
    dock_items = [("ARMORY", "ARMORY", CYAN, "chip"), ("STORE", "STORE", GOLD, "store"), ("MISSIONS", "MISSIONS", GREEN, "trophy"), ("RECORDS", "RECORDS", MAGENTA, "crown"), ("SETTINGS", "CONFIG", (110, 185, 255), "gear")]
    dock_w_tot = min(710, 818 - lx)
    dock_step = dock_w_tot // 5
    dock_bw = dock_step - 10
    dock_rects = [(pygame.Rect(lx + i * dock_step, 588, dock_bw, 88), bid, blbl, bcol, bic) for i, (bid, blbl, bcol, bic) in enumerate(dock_items)]
    prof_w = max(220, 296 - lx)
    cur_w = max(300, 374 - rx)
    prof_r, rank_r, cur_box = pygame.Rect(lx, 12, prof_w, 72), pygame.Rect(302, 12, 72, 72), pygame.Rect(WIDTH - rx - cur_w, 14, cur_w, 68)
    cmd_tab_r = pygame.Rect(lx, 250, 44, 150)
    world_btn_r = pygame.Rect(WIDTH - rx - 190, 108, 190, 44)
    w_mm_r = pygame.Rect(world_btn_r.x - 194, 108, 184, 44)
    w_panel = pygame.Rect(WIDTH - rx - 386, 160, 386, 430)
    w_close = pygame.Rect(w_panel.right - 52, w_panel.y + 12, 38, 38)
    w_mode_r = pygame.Rect(w_panel.x + 14, w_panel.y + 58, w_panel.width - 28, 36)
    acc_r, dec_r = pygame.Rect(WIDTH // 2 - 210, HEIGHT // 2 + 42, 192, 50), pygame.Rect(WIDTH // 2 + 18, HEIGHT // 2 + 42, 192, 50)
    world_open, world_sv, w_mode_idx, w_inv_rects, w_join_rects = False, ScrollView(pygame.Rect(0, 0, 10, 10)), 0, [], []
    w_host_r = pygame.Rect(w_panel.x + 14, w_panel.bottom - 74, w_panel.width - 28, 36)
    dev_id = get_ad_guard().get_device_id()
    rc_right = WIDTH - rx
    rc_x = max(808, rc_right - 412)
    rc_w = rc_right - rc_x
    sub_w = (rc_w - 22) // 3
    mode_card_r = pygame.Rect(rc_x, 356, rc_w, 134)
    diff_r, arena_r, bg_r = pygame.Rect(rc_x, 500, sub_w, 54), pygame.Rect(rc_x + sub_w + 11, 500, sub_w, 54), pygame.Rect(rc_x + 2 * (sub_w + 11), 500, rc_w - 2 * (sub_w + 11), 54)
    play_r, quit_r, tut_skip_r = pygame.Rect(rc_x, 568, rc_w, 108), pygame.Rect(max(18, lx), 104, 86, 36), pygame.Rect(WIDTH - rx - 160, 108, 160, 44)

    while True:
        pulse += 0.06
        l_anim += ((1.0 if cmd_open else 0.0) - l_anim) * 0.45
        if abs((1.0 if cmd_open else 0.0) - l_anim) < 0.01: l_anim = 1.0 if cmd_open else 0.0
        r_anim += ((1.0 if mode_open else 0.0) - r_anim) * 0.45
        if abs((1.0 if mode_open else 0.0) - r_anim) < 0.01: r_anim = 1.0 if mode_open else 0.0
        if int(pulse * 10) % 30 == 0: ad_mgr.poll_preload()
        pk = (demo_key, int(db.get('rank_rp', 0) or 0), str(db.get('callsign', '')))
        if pk != last_prof_k: lobby = sync_lobby_profile(db, demo_key, 'IDLE', dev_id); last_prof_k = pk
        else: lobby = get_world_lobby()
        w_snap = lobby.get_snapshot()
        lobby.set_fast_poll(world_open or bool(w_snap.get('mm_waiting')))
        ready_m = lobby.pop_match_ready()
        if ready_m: return ('ONLINE_INVITE', ready_m, arenas[arena_idx], bg_idx)
        unlocked_keys = [k for k in ship_keys if is_ship_unlocked(db, k)] or [ship_keys[0]]
        if demo_key not in unlocked_keys: demo_key = unlocked_keys[0]
        draw_screen_bg(canvas, assets, bg_idx, dim_alpha=68, use_lobby=True); draw_volumetric_rays(canvas, pulse)
        ppos, bg_name = tracker.pressed_pos(), (bgs[bg_idx % len(bgs)][0] if bgs else "DEEP SPACE")

        draw_glass_panel(canvas, pygame.Rect(0, 0, WIDTH, 94), CYAN, 190, cut=0); pygame.draw.line(canvas, CYAN, (0, 94), (WIDTH, 94), 2)
        draw_glass_panel(canvas, prof_r, CYAN, 210, cut=10)
        eq_p, eq_pet = db.get("equipped_pilot", "pilot_nova"), db.get("equipped_pet", "wingman")
        p_img = (assets.get("pilots") or {}).get(eq_p, {}).get("sm")
        if p_img: canvas.blit(p_img, (prof_r.x + 8, 21))
        lvl, xp_c = db.get("level", 1), db.get("xp", 0); xp_req = xp_for_next_level(lvl)
        r_name, r_col, _, _ = get_rank_info(db.get("rank_rp", 0))
        draw_glass_panel(canvas, rank_r, r_col, 210, cut=10); draw_rank_badge(canvas, rank_r.centerx, rank_r.centery, r_name, r_col, 24, ui_icons=ui_icons)
        tx_p = prof_r.x + 70
        tw_p = max(120, prof_r.width - 80)
        canvas.blit(fit_surf(str(db.get("callsign") or PILOTS_CONFIG.get(eq_p, {}).get("name", "PILOT")).upper(), fonts["ui_bold"], WHITE, tw_p), (tx_p, 17))
        canvas.blit(fit_surf(f"LV.{lvl} | {r_name} ({db.get('rank_rp', 0)} RP)", fonts["tiny"], r_col, tw_p), (tx_p, 46))
        xp_w = max(90, prof_r.width - 84)
        pygame.draw.rect(canvas, (6, 10, 20), (tx_p, 68, xp_w, 8), border_radius=4)
        if xp_c > 0: pygame.draw.rect(canvas, CYAN, (tx_p, 68, max(6, int(xp_w * min(1.0, xp_c / max(1, xp_req)))), 8), border_radius=4)
        tbox = pygame.Rect(388, 12, 496, 68); draw_glass_panel(canvas, tbox, GOLD, 200, cut=12)
        ttl = fit_surf(APP_TITLE.upper(), fonts["h1"], GOLD, 456, fonts["h2"]); canvas.blit(ttl, (tbox.centerx - ttl.get_width() // 2, tbox.centery - ttl.get_height() // 2))
        draw_glass_panel(canvas, cur_box, GOLD, 210, cut=10)
        if sh_ic: canvas.blit(sh_ic, (cur_box.x + 12, cur_box.y + 9))
        if co_ic: canvas.blit(co_ic, (cur_box.x + 12, cur_box.y + 37))
        _cw = max(80, cur_box.width - 144)
        canvas.blit(fit_surf(f"SHARDS: {db.get('shards', 0)}", fonts["hud"], YELLOW, _cw), (cur_box.x + (42 if sh_ic else 16), cur_box.y + 8))
        canvas.blit(fit_surf(f"CORES: {db.get('gems', 0)}", fonts["hud"], CYAN, _cw), (cur_box.x + (42 if co_ic else 16), cur_box.y + 37))
        draw_aaa_btn(canvas, pygame.Rect(cur_box.right - 92, cur_box.y + 14, 80, 40), "+SHOP", fonts["tiny"], GOLD, (34, 42, 72))

        cx, cy = 465, 314
        h_col = SHIP_CONFIG.get(demo_key, {}).get("color", CYAN)
        hg = _get_glow(h_col, 92, max_alpha=54)
        canvas.blit(hg, (cx - hg.get_width() // 2, cy + 28 - hg.get_height() // 2))
        if ped_im: canvas.blit(ped_im, ped_im.get_rect(center=(cx, cy + 92)).topleft)
        for k in range(3): pygame.draw.arc(canvas, h_col, (cx - 138, cy + 28, 276, 118), pulse * 0.7 + k * 2.09, pulse * 0.7 + k * 2.09 + 1.05, 1)
        if abs(spin_vel) > 0.03: spin_ang = (spin_ang + spin_vel) % 360.0; spin_vel *= 0.945
        else: spin_vel = 0.0
        bob = math.sin(pulse * 1.35) * 6.0; show_ang = (spin_ang + math.sin(pulse * 0.85) * 9.0) % 360.0
        if len(ex_parts) < 14 and random.random() < 0.45: ex_parts.append([cx + random.uniform(-16, 16), cy + 44, random.uniform(-0.4, 0.4), random.uniform(1.0, 2.0), 16])
        for p in ex_parts[:]:
            p[0] += p[2]; p[1] += p[3]; p[4] -= 1
            if p[4] <= 0: ex_parts.remove(p)
            else: pygame.draw.circle(canvas, CYAN if p[4] > 8 else GOLD, (int(p[0]), int(p[1])), max(1, p[4] // 5))
        pack = get_tinted_ship_pack(ships, demo_key, db.get("equipped_skin", "default"))
        if not is_android():
            for _ in range(2):
                get_hero_rot(pack[0], warm_a, 1.32); warm_a = (warm_a + 4) % 360
        rot_demo = get_hero_rot(pack[0], show_ang, 1.32)
        canvas.blit(rot_demo, rot_demo.get_rect(center=(cx, int(cy - 22 + bob))).topleft)
        pet_pack = (assets.get("pets") or {}).get(eq_pet)
        if pet_pack: canvas.blit(pet_pack["hi"], pet_pack["hi"].get_rect(center=(cx + int(math.cos(pulse * 0.7) * 145), cy - 68 + int(math.sin(pulse * 1.6) * 12))).topleft)
        draw_aaa_btn(canvas, prv_h_r, "<", fonts["h2"], CYAN, (18, 30, 56), bg_alpha=205)
        draw_aaa_btn(canvas, nxt_h_r, ">", fonts["h2"], CYAN, (18, 30, 56), bg_alpha=205)

        scfg = SHIP_CONFIG.get(demo_key, {}); evo_lv, _, _ = get_ship_evo_level(db, demo_key)
        info_pill = pygame.Rect(245, 488, 440, 74); draw_glass_panel(canvas, info_pill, scfg.get("color", CYAN), 195)
        nm_s = fit_surf(f"{scfg.get('name', '').upper()}" + (f" [EVO.{evo_lv}]" if evo_lv > 0 else ""), fonts["h2"], GOLD if evo_lv >= 3 else scfg.get("color", CYAN), 410)
        ab_s = fit_surf(f"{scfg.get('weapon', '').upper()} • {scfg.get('ability', '')}  |  SWIPE 360", fonts["tiny"], WHITE, 410)
        canvas.blit(nm_s, (cx - nm_s.get_width() // 2, info_pill.y + 10)); canvas.blit(ab_s, (cx - ab_s.get_width() // 2, info_pill.y + 44))

        can_daily, _, _ = get_daily_login_status(db); has_claim = any(t["progress"] >= t["target"] and not t.get("claimed") for t in ensure_daily_missions(db))
        for dr, bid, blbl, bcol, bic in dock_rects:
            has_b = (bid == "STORE" and can_daily) or (bid == "MISSIONS" and has_claim)
            draw_aaa_btn(canvas, dr, "", fonts["tiny"], bcol, (22, 42, 78), WHITE, pressed=bool(ppos and dr.collidepoint(*ppos)), icon=None, icon_surf=None, bg_alpha=230, badge=has_b)
            ic_s = nav_ics.get(bid)
            if ic_s: canvas.blit(ic_s, ic_s.get_rect(center=(dr.centerx, dr.y + 32)).topleft)
            lt = fit_surf(blbl, fonts["tiny"], bcol, dr.width - 12); canvas.blit(lt, (dr.centerx - lt.get_width() // 2, dr.bottom - 24))

        cur_m_id, cur_m_t, cur_m_d, cur_m_col = modes[sel_mode_idx]
        draw_glass_card(canvas, mode_card_r, cur_m_col, True, 14, 218)
        canvas.blit(fit_surf("BATTLE MODE", fonts["tiny"], GRAY, 220), (mode_card_r.x + 18, mode_card_r.y + 14))
        canvas.blit(fit_surf(cur_m_t, fonts["h2"], cur_m_col, 255), (mode_card_r.x + 18, mode_card_r.y + 40))
        canvas.blit(fit_surf(cur_m_d, fonts["small"], WHITE, 255), (mode_card_r.x + 18, mode_card_r.y + 78))
        draw_aaa_btn(canvas, pygame.Rect(mode_card_r.right - 134, mode_card_r.y + 26, 118, 80), "MODES" if not mode_open else "CLOSE", fonts["small"], GOLD, (28, 44, 78))
        draw_aaa_btn(canvas, diff_r, f"AI:{ai_diffs[diff_idx][:4]}", fonts["small"], ORANGE, pressed=bool(ppos and diff_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, arena_r, f"MAP:{arenas[arena_idx].upper()}", fonts["small"], PURPLE, pressed=bool(ppos and arena_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, bg_r, f"BG:{bg_name[:7]}", fonts["small"], CYAN, pressed=bool(ppos and bg_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, play_r, "DEPLOY  >", fonts["h1"], GOLD, (20, 128, 74), WHITE, pressed=bool(ppos and play_r.collidepoint(*ppos)), icon="play", shimmer_t=pulse, bg_alpha=248)
        if not is_android(): draw_aaa_btn(canvas, quit_r, "QUIT", fonts["tiny"], RED)
        if tut_step < 0:
            draw_aaa_btn(canvas, w_mm_r, 'FINDING...' if w_snap.get('mm_waiting') else 'QUICK MATCH', fonts['small'], GOLD if w_snap.get('mm_waiting') else CYAN, (24, 44, 72))
            r_cnt = len(w_snap.get("rooms", []))
            w_lbl = f"WORLD ({w_snap['count']}P/{r_cnt}R)" if w_snap.get("online_ok") else ("WORLD (OFFLINE)" if w_snap.get("error") else "WORLD (SYNC...)")
            draw_aaa_btn(canvas, world_btn_r, w_lbl, fonts["small"], GREEN if w_snap.get("online_ok") else ORANGE, (16, 48, 44), shimmer_t=pulse if (w_snap["count"] + r_cnt) > 0 else 0.0)

        
        draw_aaa_btn(canvas, cmd_tab_r.move(int(l_anim * 316), 0), "<" if cmd_open else ">", fonts["h2"], CYAN, (18, 34, 64))
        cmd_arm_r = cmd_store_r = None
        if l_anim > 0.04:
            dx_l = int((1.0 - l_anim) * -320); cbox = pygame.Rect(16 + dx_l, 110, 312, 464); canvas.blit(dim_veil, (0, 0)); draw_glass_card(canvas, cbox, CYAN, True, 16, 246)
            canvas.blit(fonts["h2"].render("COMMANDER LOADOUT", True, GOLD), (cbox.x + 18, cbox.y + 16))
            pil_nm, pet_nm = PILOTS_CONFIG.get(eq_p, {}).get("name", ""), PETS_CONFIG.get(eq_pet, {}).get("name", "")
            canvas.blit(fit_surf(f"PILOT: {pil_nm}", fonts["small"], CYAN, 276), (cbox.x + 18, cbox.y + 58))
            canvas.blit(fit_surf(f"DRONE: {pet_nm}", fonts["small"], GREEN, 276), (cbox.x + 18, cbox.y + 88))
            ch_l = db.get("equipped_chips", []); canvas.blit(fit_surf(f"TECH CHIPS ({len(ch_l)}/4):", fonts["small"], MAGENTA, 276), (cbox.x + 18, cbox.y + 124))
            for ci, cid in enumerate(ch_l[:4]):
                ccol = CHIPS_CONFIG.get(cid, {}).get("col", CYAN)
                cr_i = pygame.Rect(cbox.x + 18 + ci * 68, cbox.y + 158, 60, 60); draw_glass_panel(canvas, cr_i, ccol, 220, 8)
                cic = get_ui_icon(assets, f"chip_{cid}", 46) or get_vector_icon(cid, 44, ccol)
                canvas.blit(cic, cic.get_rect(center=cr_i.center).topleft)
            bond = SQUAD_BONDS.get((eq_p, eq_pet))
            canvas.blit(fit_surf(f"BOND: {bond['name']}" if bond else "NO SQUAD BOND", fonts["small"], GOLD if bond else GRAY, 276), (cbox.x + 18, cbox.y + 236))
            canvas.blit(fit_surf(f"WINS: {db.get('p1_wins', 0)}  |  STREAK: {db.get('best_streak', 0)}", fonts["small"], WHITE, 276), (cbox.x + 18, cbox.y + 272))
            cmd_arm_r = pygame.Rect(cbox.x + 18, cbox.bottom - 128, 276, 52); cmd_store_r = pygame.Rect(cbox.x + 18, cbox.bottom - 66, 276, 52)
            draw_aaa_btn(canvas, cmd_arm_r, "EDIT PILOTS & CHIPS", fonts["small"], CYAN, (18, 42, 72))
            draw_aaa_btn(canvas, cmd_store_r, "OPEN GALACTIC STORE", fonts["small"], GOLD, (42, 34, 18))

        m_rects, close_m = [], None
        if r_anim > 0.04:
            dx_m = int((1.0 - r_anim) * 490); md_box = pygame.Rect(md_x + dx_m, 110, 474, 448); canvas.blit(dim_veil, (0, 0)); draw_glass_card(canvas, md_box, GOLD, True, 16, 246)
            canvas.blit(fonts["h2"].render("SELECT BATTLE MODE", True, GOLD), (md_box.x + 22, md_box.y + 14))
            close_m = pygame.Rect(md_box.right - 92, md_box.y + 12, 74, 38); draw_aaa_btn(canvas, close_m, "CLOSE", fonts["tiny"], RED)
            mode_sv.rect.x = md_box.x + 12; canvas.set_clip(mode_sv.rect)
            for i, (mid, m_t, m_d, col) in enumerate(modes):
                mr = pygame.Rect(md_box.x + 16, int(176 + i * 80 - mode_sv.scroll_y), 426, 70); m_rects.append((mr, i)); sel = (i == sel_mode_idx)
                draw_aaa_btn(canvas, mr, "", fonts["ui_bold"], col, (28, 46, 84) if sel else PANEL_BG, WHITE, accent_bar=True)
                if mode_ics.get(mid): canvas.blit(mode_ics[mid], mode_ics[mid].get_rect(center=(mr.right - 34, mr.centery)).topleft)
                canvas.blit(fit_surf(m_t, fonts["btn"], GOLD if sel else col, mr.width - 72), (mr.x + 20, mr.y + 9)); canvas.blit(fit_surf(m_d, fonts["tiny"], WHITE, mr.width - 72), (mr.x + 20, mr.y + 39))
            canvas.set_clip(None); mode_sv.draw_scrollbar(canvas, GOLD)

        tut_targets = [(ship_zone, "360 HERO SHOWCASE", "Swipe on your starship to rotate 360 deg, or tap < > to swap ships!"),
                       (pygame.Rect(28, 588, 710, 88), "TACTICAL BOTTOM DOCK", "Tap Armory, Store, Missions, Records or Settings — plus '<' Commander Drawer!"),
                       (mode_card_r, "MODE & MAP SELECT", "Tap CHANGE to pick Ranked, Wave Survival, Boss Rush, Campaign or 4P LAN!"),
                       (play_r, "CLICK THIS BUTTON TO START!", "Tap DEPLOY to enter Hangar & launch into your first galactic battle!")]
        if 0 <= tut_step < len(tut_targets): draw_spotlight_overlay(canvas, fonts, *tut_targets[tut_step], pulse, hand_ic, tut_skip_r, f"GUIDE {tut_step + 1}/4")
        if world_open:
            canvas.blit(dim_veil, (0, 0)); draw_world_drawer(canvas, fonts, w_snap, world_sv, w_panel, w_close, w_mode_r, ONLINE_MODES[w_mode_idx], w_inv_rects, w_host_r, w_join_rects)
        if w_snap['incoming']:
            draw_invite_popup(canvas, fonts, w_snap['incoming'], acc_r, dec_r)
        if w_snap.get('toast') and not world_open:
            tw = fit_surf(w_snap['toast'], fonts['ui_bold'], GOLD, 440)
            tp = pygame.Rect(WIDTH // 2 - tw.get_width() // 2 - 22, 102, tw.get_width() + 44, 38)
            draw_glass_pill(canvas, tp, GOLD, 230)
            canvas.blit(tw, (tp.centerx - tw.get_width() // 2, tp.centery - tw.get_height() // 2))
        if exit_warn_t > 0:
            exit_warn_t -= 1; ew = fit_surf("PRESS BACK AGAIN TO EXIT", fonts["ui_bold"], GOLD, 420); ep = pygame.Rect(WIDTH // 2 - ew.get_width() // 2 - 24, HEIGHT - 122, ew.get_width() + 48, 42)
            draw_glass_panel(canvas, ep, GOLD, 225, cut=10); canvas.blit(ew, (ep.centerx - ew.get_width() // 2, ep.centery - ew.get_height() // 2))
        viewport.present(screen, canvas)
        sv_list = [world_sv] if world_open else ([mode_sv] if mode_open else [])
        quit_req, back_req, tap = tracker.process(viewport, sfx, sv_list)
        if tracker.down_pos and ship_zone.collidepoint(*tracker.down_pos) and abs(tracker.swipe_dx) > 0.15 and not mode_open and not cmd_open:
            spin_vel = max(-18.0, min(18.0, -tracker.swipe_dx * 0.65)); spin_ang = (spin_ang + spin_vel) % 360.0
        if quit_req: return QUIT_TOKEN, 0, 0, 0
        if back_req:
            if world_open: world_open = False; sfx.play("click")
            elif mode_open: mode_open = False; sfx.play("click")
            elif cmd_open: cmd_open = False; sfx.play("click")
            elif exit_warn_t > 0: return "QUIT", diff_idx, arena_idx, bg_idx
            else: exit_warn_t = 120; sfx.play("click")
        if tap:
            if w_snap['incoming']:
                inv = w_snap['incoming']
                if hit_tap(acc_r, tap):
                    meta = build_online_meta(db, demo_key, inv.get('arena', arenas[arena_idx]), inv.get('mode', 'DUEL'), dev_id)
                    lobby.respond_invite(inv['id'], 'ACCEPT', meta); sfx.play('click')
                elif hit_tap(dec_r, tap):
                    lobby.respond_invite(inv['id'], 'DECLINE', {'name': db.get('callsign') or 'ACE'}); sfx.play('click')
                continue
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
                if not picked and not pygame.Rect(md_x, 110, 474, 448).collidepoint(*tap[1]): mode_open = False
                continue
            if cmd_open:
                if cmd_arm_r and hit_tap(cmd_arm_r, tap):
                    sfx.play("click"); cmd_open = False
                    if loadout_armory_screen(screen, canvas, viewport, clock, assets, db, sfx, settings, bg_idx) == QUIT_TOKEN: return QUIT_TOKEN, 0, 0, 0
                    continue
                if cmd_store_r and hit_tap(cmd_store_r, tap):
                    sfx.play("click"); cmd_open = False
                    if store_and_pass_screen(screen, canvas, viewport, clock, assets, db, sfx, demo_key, "STORE", settings=settings, bg_idx=bg_idx) == QUIT_TOKEN: return QUIT_TOKEN, 0, 0, 0
                    continue
                if hit_tap(cmd_tab_r.move(316, 0), tap) or not pygame.Rect(16, 110, 340, 464).collidepoint(*tap[1]): cmd_open = False; sfx.play("click"); continue
            if world_open:
                if hit_tap(w_close, tap) or not w_panel.collidepoint(*tap[1]): world_open = False; sfx.play('click'); continue
                if hit_tap(w_mode_r, tap): w_mode_idx = (w_mode_idx + 1) % len(ONLINE_MODES); sfx.play('click'); continue
                if hit_tap(w_host_r, tap):
                    rid = f"pub_{dev_id[:4]}_{os.urandom(4).hex()}"; hk = os.urandom(8).hex()
                    sfx.play('win'); return ('ONLINE_INVITE', {'room_id': rid, 'hk': hk, 'role': 'host', 'my_slot': 1, 'mode': ONLINE_MODES[w_mode_idx], 'arena': arenas[arena_idx], 'public': True, 'auto_go': False}, arenas[arena_idx], bg_idx)
                for jr, rm in w_join_rects:
                    if hit_tap(jr, tap, slop=6, clip_rect=world_sv.rect):
                        sfx.play('win'); return ('ONLINE_INVITE', {'room_id': rm['room_id'], 'role': 'client', 'my_slot': 0, 'mode': rm.get('mode', 'COOP_WAVE'), 'arena': rm.get('arena', 'walls'), 'auto_go': False}, rm.get('arena', 'walls'), bg_idx)
                for br, td in w_inv_rects:
                    if hit_tap(br, tap, slop=6, clip_rect=world_sv.rect):
                        om = ONLINE_MODES[w_mode_idx]
                        lobby.send_invite(td, om, arenas[arena_idx], build_online_meta(db, demo_key, arenas[arena_idx], om, dev_id)); sfx.play('click'); break
                continue
            if hit_tap(w_mm_r, tap): lobby.quick_match(ONLINE_MODES[w_mode_idx], arenas[arena_idx], build_online_meta(db, demo_key, arenas[arena_idx], ONLINE_MODES[w_mode_idx], dev_id), cancel=bool(w_snap.get('mm_waiting'))); sfx.play('click')
            elif hit_tap(world_btn_r, tap): world_open, mode_open, cmd_open = True, False, False; sfx.play('click')
            elif hit_tap(cmd_tab_r, tap): cmd_open = True; sfx.play("click")
            elif hit_tap(prv_h_r, tap): demo_key = unlocked_keys[(unlocked_keys.index(demo_key) - 1) % len(unlocked_keys)]; db["last_ship"] = demo_key; save_db(db); sfx.play("click")
            elif hit_tap(nxt_h_r, tap): demo_key = unlocked_keys[(unlocked_keys.index(demo_key) + 1) % len(unlocked_keys)]; db["last_ship"] = demo_key; save_db(db); sfx.play("click")
            elif hit_tap(prof_r, tap):
                sfx.play("click")
                if loadout_armory_screen(screen, canvas, viewport, clock, assets, db, sfx, settings, bg_idx) == QUIT_TOKEN: return QUIT_TOKEN, 0, 0, 0
            elif hit_tap(rank_r, tap): sfx.play("click"); return "RECORDS", diff_idx, arena_idx, bg_idx
            elif hit_tap(cur_box, tap):
                sfx.play("click")
                if store_and_pass_screen(screen, canvas, viewport, clock, assets, db, sfx, demo_key, "STORE", settings=settings, bg_idx=bg_idx) == QUIT_TOKEN: return QUIT_TOKEN, 0, 0, 0
            elif hit_tap(mode_card_r, tap): mode_open = True; sfx.play("click")
            elif hit_tap(play_r, tap) or hit_tap(pygame.Rect(245, 488, 440, 74), tap): sfx.play("win"); return cur_m_id, ai_diffs[diff_idx], arenas[arena_idx], bg_idx
            elif hit_tap(diff_r, tap): diff_idx = (diff_idx + 1) % len(ai_diffs); sfx.play("click")
            elif hit_tap(arena_r, tap): arena_idx = (arena_idx + 1) % len(arenas); sfx.play("click")
            elif hit_tap(bg_r, tap) and bgs: bg_idx = (bg_idx + 1) % len(bgs); _persist_bg(settings, bg_idx); sfx.play("click")
            elif not is_android() and hit_tap(quit_r, tap): return "QUIT", diff_idx, arena_idx, bg_idx
            else:
                for dr, bid, _, _, _ in dock_rects:
                    if hit_tap(dr, tap):
                        sfx.play("click")
                        if bid == "ARMORY":
                            if loadout_armory_screen(screen, canvas, viewport, clock, assets, db, sfx, settings, bg_idx) == QUIT_TOKEN: return QUIT_TOKEN, 0, 0, 0
                        elif bid == "STORE":
                            if store_and_pass_screen(screen, canvas, viewport, clock, assets, db, sfx, demo_key, "PASS & DAILY" if can_daily else "STORE", settings=settings, bg_idx=bg_idx) == QUIT_TOKEN: return QUIT_TOKEN, 0, 0, 0
                        else: return bid, diff_idx, arena_idx, bg_idx
                        break
        clock.tick(60)
