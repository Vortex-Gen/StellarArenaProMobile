import math
import pygame
from assets_loader import draw_screen_bg, get_tinted_ship_pack, get_ui_icon
from config import (
    WIDTH, HEIGHT, PANEL_BG, CYAN, MAGENTA, GREEN, YELLOW,
    ORANGE, RED, WHITE, GRAY, DARK_GRAY, GOLD, PURPLE, APP_TITLE,
    SHIP_CONFIG, UPGRADE_CONFIG, SKINS_CONFIG, PILOTS_CONFIG,
)
from lifecycle import QUIT_TOKEN
from monetization import get_ad_manager
from paths import is_android
from progression import (
    is_ship_unlocked, unlock_ship, get_ship_upgrades, get_upgrade_cost, upgrade_ship_stat,
    get_daily_login_status, xp_for_next_level, ensure_daily_missions, get_rank_info, get_ship_evo_level,
)
from shop_ui import store_and_pass_screen
from storage import save_settings, save_db, load_settings
from ui_armory import loadout_armory_screen
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, draw_glass_panel, draw_rank_badge, draw_stat_bar, ScrollView, UITapTracker, hit_tap


def _persist_bg(settings, bg_idx):
    if settings is not None: settings["bg_idx"] = int(bg_idx); save_settings(settings); return
    try: st = load_settings(); st["bg_idx"] = int(bg_idx); save_settings(st)
    except Exception: pass


def main_menu(screen, canvas, viewport, clock, assets, db, sfx, settings, init_diff=1, init_arena=0, init_bg=0):
    fonts, bgs, ships = assets["fonts"], (assets.get("bgs") or []), assets["ships"]
    ui_icons = assets.get("ui_icons") or {}
    pedestal_im = get_ui_icon(assets, "pedestal_holo", (270, 148))
    sh_ic, co_ic = get_ui_icon(assets, "icon_shard", 24), get_ui_icon(assets, "icon_core", 24)
    sfx.play_bgm("menu"); ad_mgr = get_ad_manager()
    ai_diffs, arenas = ["EASY", "NORMAL", "HARD", "INSANE"], ["walls", "warp"]
    diff_idx, arena_idx = int(init_diff) % len(ai_diffs), int(init_arena) % len(arenas)
    bg_idx = (int(init_bg) % len(bgs)) if bgs else 0
    pulse, spin_ang, spin_vel, tracker, rot_cache, exit_warn_t = 0.0, 0.0, 0.0, UITapTracker(), {}, 0
    pygame.event.clear()
    ship_keys = [k for k in SHIP_CONFIG if k in ships] or list(ships.keys())
    demo_key = db.get("last_ship", ship_keys[0])
    if demo_key not in ships: demo_key = ship_keys[0]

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
    left_panel, right_panel = pygame.Rect(28, 106, 288, 484), pygame.Rect(848, 106, 404, 452)
    mode_sv = ScrollView(pygame.Rect(860, 114, 380, 434))
    mode_sv.set_content_height(len(modes) * 86 + 8)
    ship_zone = pygame.Rect(340, 120, 480, 360)
    left_btns = [("ARMORY", "PILOTS & CHIPS", CYAN, "chip"), ("STORE", "STORE & ROYALE", GOLD, "store"),
                 ("MISSIONS", "MISSIONS", GREEN, "trophy"), ("RECORDS", "RECORDS", MAGENTA, "crown"), ("SETTINGS", "SETTINGS", (110, 185, 255), "gear")]
    left_rects = [(pygame.Rect(42, 118 + i * 92, 260, 76), bid, btxt, bcol, bic) for i, (bid, btxt, bcol, bic) in enumerate(left_btns)]
    prof_r, rank_r, cur_box = pygame.Rect(34, 14, 266, 70), pygame.Rect(306, 14, 70, 70), pygame.Rect(WIDTH - 380, 16, 336, 66)
    diff_r, arena_r, bg_r = pygame.Rect(334, 608, 152, 56), pygame.Rect(496, 608, 152, 56), pygame.Rect(658, 608, 184, 56)
    play_r, quit_r = pygame.Rect(852, 588, 396, 80), pygame.Rect(42, 608, 140, 56)
    info_pill = pygame.Rect(364, 474, 436, 72)

    while True:
        pulse += 0.06
        if int(pulse * 10) % 30 == 0: ad_mgr.poll_preload()
        draw_screen_bg(canvas, assets, bg_idx, dim_alpha=34, use_lobby=True)
        ppos = tracker.pressed_pos()
        bg_name = bgs[bg_idx % len(bgs)][0] if bgs else "DEEP SPACE"

        draw_glass_panel(canvas, pygame.Rect(0, 0, WIDTH, 94), CYAN, 148, cut=0); pygame.draw.line(canvas, CYAN, (0, 94), (WIDTH, 94), 2)
        pygame.draw.rect(canvas, (18, 30, 56), prof_r, border_radius=12); pygame.draw.rect(canvas, CYAN, prof_r, 1, border_radius=12)
        eq_p = db.get("equipped_pilot", "pilot_nova")
        p_img = (assets.get("pilots") or {}).get(eq_p, {}).get("sm")
        if p_img: canvas.blit(p_img, (42, 22))
        lvl, xp_c = db.get("level", 1), db.get("xp", 0); xp_req = xp_for_next_level(lvl)
        r_name, r_col, _, _ = get_rank_info(db.get("rank_rp", 0))
        pygame.draw.rect(canvas, (18, 28, 52), rank_r, border_radius=12); pygame.draw.rect(canvas, r_col, rank_r, 1, border_radius=12)
        draw_rank_badge(canvas, rank_r.centerx, rank_r.centery, r_name, r_col, 24, ui_icons=ui_icons)
        canvas.blit(fit_surf(str(db.get("callsign") or PILOTS_CONFIG.get(eq_p, {}).get("name", "PILOT")).upper(), fonts["ui_bold"], WHITE, 185), (104, 18))
        canvas.blit(fit_surf(f"LV.{lvl} | {r_name} ({db.get('rank_rp', 0)} RP)", fonts["tiny"], r_col, 188), (104, 46))
        pygame.draw.rect(canvas, (6, 10, 20), (104, 67, 178, 8), border_radius=4)
        if xp_c > 0: pygame.draw.rect(canvas, CYAN, (104, 67, max(6, int(178 * min(1.0, xp_c / max(1, xp_req)))), 8), border_radius=4)
        pygame.draw.rect(canvas, (55, 85, 130), (104, 67, 178, 8), 1, border_radius=4)

        tbox = pygame.Rect(390, 14, 496, 66)
        draw_glass_panel(canvas, tbox, GOLD, 165, cut=10)
        ttl = fit_surf(APP_TITLE.upper(), fonts["h1"], GOLD, 456, fonts["h2"])
        canvas.blit(ttl, (tbox.centerx - ttl.get_width() // 2, tbox.centery - ttl.get_height() // 2))
        pygame.draw.rect(canvas, PANEL_BG, cur_box, border_radius=12); pygame.draw.rect(canvas, GOLD, cur_box, width=2, border_radius=12)
        if sh_ic: canvas.blit(sh_ic, (cur_box.x + 12, cur_box.y + 8))
        if co_ic: canvas.blit(co_ic, (cur_box.x + 12, cur_box.y + 35))
        canvas.blit(fonts["hud"].render(f"SHARDS: {db.get('shards', 0)}", True, YELLOW), (cur_box.x + (42 if sh_ic else 16), cur_box.y + 8))
        canvas.blit(fonts["hud"].render(f"CORES: {db.get('gems', 0)}", True, CYAN), (cur_box.x + (42 if co_ic else 16), cur_box.y + 36))
        canvas.blit(fonts["tiny"].render("+ STORE", True, GOLD), (cur_box.right - 88, cur_box.y + 22))

        draw_glass_panel(canvas, left_panel, CYAN, 84)
        draw_glass_panel(canvas, right_panel, GOLD, 84)
        can_daily, _, _ = get_daily_login_status(db)
        has_claim = any(t["progress"] >= t["target"] and not t.get("claimed") for t in ensure_daily_missions(db))
        for lr, bid, btxt, bcol, bic in left_rects:
            draw_aaa_btn(canvas, lr, btxt, fonts["ui_bold"], bcol, PANEL_BG, WHITE, pressed=bool(ppos and lr.collidepoint(*ppos)), accent_bar=True, icon=bic, bg_alpha=145)
            if (bid == "STORE" and can_daily) or (bid == "MISSIONS" and has_claim): pygame.draw.polygon(canvas, RED, [(lr.right - 16, lr.y + 8), (lr.right - 9, lr.y + 15), (lr.right - 16, lr.y + 22), (lr.right - 23, lr.y + 15)])

        cx, cy = 582, 304
        if pedestal_im: canvas.blit(pedestal_im, pedestal_im.get_rect(center=(cx, cy + 78)).topleft)
        if abs(spin_vel) > 0.05: spin_ang = (spin_ang + spin_vel) % 360.0; spin_vel *= 0.94
        else: spin_vel = 0.0
        show_ang = (spin_ang + math.sin(pulse * 0.9) * 10.0) % 360.0
        pack = get_tinted_ship_pack(ships, demo_key, db.get("equipped_skin", "default"))
        aq = int(round(show_ang / 2.0) * 2) % 360
        rk = (demo_key, db.get("equipped_skin", "default"), aq)
        if rk not in rot_cache:
            if len(rot_cache) > 180: rot_cache.clear()
            rot_cache[rk] = pygame.transform.rotozoom(pack[0], aq, 1.15)
        rot_demo = rot_cache[rk]
        canvas.blit(rot_demo, rot_demo.get_rect(center=(cx, cy - 26 + int(math.sin(pulse * 1.4) * 5))).topleft)
        pet_pack = (assets.get("pets") or {}).get(db.get("equipped_pet", "wingman"))
        if pet_pack: canvas.blit(pet_pack["hi"], pet_pack["hi"].get_rect(center=(cx + 116, cy - 68 + int(math.sin(pulse * 2.2) * 8))).topleft)

        scfg = SHIP_CONFIG.get(demo_key, {})
        evo_lv, _, _ = get_ship_evo_level(db, demo_key)
        draw_glass_panel(canvas, info_pill, scfg.get("color", CYAN), 102)
        nm_s = fit_surf(("* " if evo_lv >= 3 else "") + f"{scfg.get('name', '').upper()}" + (f" [EVO LV.{evo_lv}]" if evo_lv > 0 else ""), fonts["h2"], GOLD if evo_lv >= 3 else scfg.get("color", CYAN), 408)
        ab_s = fit_surf(f"SKILL: {scfg.get('ability', '')}  |  < SWIPE TO SPIN 360 >", fonts["tiny"], WHITE, 412)
        canvas.blit(nm_s, (cx - nm_s.get_width() // 2, info_pill.y + 10)); canvas.blit(ab_s, (cx - ab_s.get_width() // 2, info_pill.y + 44))

        canvas.set_clip(mode_sv.rect)
        m_rects = []
        for i, (_, m_t, m_d, col) in enumerate(modes):
            mr = pygame.Rect(862, int(118 + i * 86 - mode_sv.scroll_y), 358, 76)
            m_rects.append((mr, i)); sel = (i == sel_mode_idx)
            draw_aaa_btn(canvas, mr, "", fonts["ui_bold"], col, (28, 44, 78) if sel else PANEL_BG, WHITE, pressed=bool(ppos and mode_sv.rect.collidepoint(*ppos) and mr.collidepoint(*ppos)), accent_bar=True, shimmer_t=pulse if sel else 0.0, bg_alpha=172 if sel else 138)
            canvas.blit(fit_surf(m_t, fonts["ui_bold"], GOLD if sel else col, mr.width - 42), (mr.x + 20, mr.y + 12))
            canvas.blit(fit_surf(m_d, fonts["tiny"], WHITE, mr.width - 42), (mr.x + 20, mr.y + 44))
        canvas.set_clip(None); mode_sv.draw_scrollbar(canvas, CYAN)

        cur_m_id, cur_m_t, _, _ = modes[sel_mode_idx]
        draw_aaa_btn(canvas, play_r, f"DEPLOY: {cur_m_t} >", fonts["h2"], GOLD, (22, 62, 46), WHITE, pressed=bool(ppos and play_r.collidepoint(*ppos)), icon="play", shimmer_t=pulse, bg_alpha=195)
        if any(not is_ship_unlocked(db, k) and SHIP_CONFIG[k].get("unlock_currency") == "shards" and db.get("shards", 0) >= SHIP_CONFIG[k].get("unlock_cost", 99999) for k in SHIP_CONFIG):
            ub = fit_surf("NEW SHIP UNLOCK READY IN HANGAR!", fonts["tiny"], GREEN, 380)
            canvas.blit(ub, (play_r.centerx - ub.get_width() // 2, play_r.y - 20))
        draw_aaa_btn(canvas, diff_r, f"AI: {ai_diffs[diff_idx]}", fonts["small"], ORANGE, pressed=bool(ppos and diff_r.collidepoint(*ppos)), bg_alpha=160)
        draw_aaa_btn(canvas, arena_r, f"MAP: {arenas[arena_idx].upper()}", fonts["small"], PURPLE, pressed=bool(ppos and arena_r.collidepoint(*ppos)), bg_alpha=160)
        draw_aaa_btn(canvas, bg_r, f"BG: {bg_name[:12]}", fonts["small"], CYAN, pressed=bool(ppos and bg_r.collidepoint(*ppos)), bg_alpha=160)
        if not is_android(): draw_aaa_btn(canvas, quit_r, "QUIT", fonts["ui_bold"], RED, pressed=bool(ppos and quit_r.collidepoint(*ppos)))
        if exit_warn_t > 0:
            exit_warn_t -= 1; ew = fit_surf("PRESS BACK AGAIN TO EXIT", fonts["ui_bold"], GOLD, 420)
            ep = pygame.Rect(WIDTH // 2 - ew.get_width() // 2 - 24, HEIGHT - 122, ew.get_width() + 48, 42)
            pygame.draw.rect(canvas, (14, 20, 38), ep, border_radius=10); pygame.draw.rect(canvas, GOLD, ep, 2, border_radius=10)
            canvas.blit(ew, (ep.centerx - ew.get_width() // 2, ep.centery - ew.get_height() // 2))
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx, [mode_sv])
        if tracker.down_pos and ship_zone.collidepoint(*tracker.down_pos) and abs(tracker.swipe_dx) > 0.2:
            spin_vel = max(-18.0, min(18.0, -tracker.swipe_dx * 0.55)); spin_ang = (spin_ang + spin_vel) % 360.0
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


def hangar_select(screen, canvas, viewport, clock, assets, db, sfx, two_player=False, mode_label="1P ARCADE", arena_mode="walls", bg_idx=0, settings=None, lock_arena=False):
    fonts, ships, bgs = assets["fonts"], assets["ships"], (assets.get("bgs") or [])
    ped_sm = get_ui_icon(assets, "pedestal_holo", (200, 108))
    ship_keys = [k for k in SHIP_CONFIG if k in ships] or list(ships.keys())
    thumb_cache = {k: pygame.transform.smoothscale(ships[k][0], (68, 68)) for k in ship_keys}
    p1_idx = ship_keys.index(db["last_ship"]) if db.get("last_ship") in ship_keys else 0
    p2_idx, active_slot, arenas = (1 if len(ship_keys) > 1 else 0), 1, ["walls", "warp"]
    ar_idx, bg_idx = (arenas.index(arena_mode) if arena_mode in arenas else 0), ((int(bg_idx) % len(bgs)) if bgs else 0)
    pulse, h_ang, h_vel, status_msg, tracker, rot_cache = 0.0, 0.0, 0.0, "", UITapTracker(), {}

    grid_panel = pygame.Rect(34, 98, 708, 522)
    hangar_sv = ScrollView(pygame.Rect(44, 104, 692, 510))
    hangar_sv.set_content_height(((len(ship_keys) + 2) // 3) * 156 + 12)
    back_r, slot_btn = pygame.Rect(44, 20, 146, 54), pygame.Rect(454, 20, 180, 54)
    ar_btn, bg_btn, armory_btn = pygame.Rect(648, 20, 198, 54), pygame.Rect(860, 20, 224, 54), pygame.Rect(1098, 20, 140, 54)
    unlock_btn, skin_btn, test_btn, launch_rect = pygame.Rect(44, 632, 232, 58), pygame.Rect(288, 632, 260, 58), pygame.Rect(560, 632, 180, 58), pygame.Rect(760, 632, 478, 58)
    upg_stats, prev_box = [("hp", "HULL"), ("shield", "SHLD"), ("speed", "SPD"), ("cd", "CD")], pygame.Rect(760, 98, 478, 522)

    while True:
        pulse += 0.07
        draw_screen_bg(canvas, assets, bg_idx, dim_alpha=40, use_lobby=True)
        bg_name, ppos = (bgs[bg_idx % len(bgs)][0] if bgs else "DEFAULT"), tracker.pressed_pos()
        pygame.draw.rect(canvas, (8, 14, 28), (0, 0, WIDTH, 90)); pygame.draw.line(canvas, CYAN, (0, 90), (WIDTH, 90), 2)
        draw_aaa_btn(canvas, back_r, "< MENU", fonts["ui_bold"], GRAY, (20, 30, 52), WHITE, pressed=bool(ppos and back_r.collidepoint(*ppos)))
        canvas.blit(fit_surf(f"{mode_label} HANGAR", fonts["h2"], GOLD, 236), (204, 32))
        if two_player: draw_aaa_btn(canvas, slot_btn, f"SLOT: P{active_slot}", fonts["small"], CYAN if active_slot == 1 else MAGENTA, pressed=bool(ppos and slot_btn.collidepoint(*ppos)))
        draw_aaa_btn(canvas, ar_btn, f"MAP: {arenas[ar_idx].upper()}", fonts["small"], GRAY if lock_arena else PURPLE, pressed=bool(ppos and ar_btn.collidepoint(*ppos)))
        draw_aaa_btn(canvas, bg_btn, f"BG: {bg_name[:12]}", fonts["small"], YELLOW, pressed=bool(ppos and bg_btn.collidepoint(*ppos)))
        draw_aaa_btn(canvas, armory_btn, "CHIPS", fonts["small"], CYAN, icon="chip", pressed=bool(ppos and armory_btn.collidepoint(*ppos)))

        sel_key = ship_keys[p1_idx if active_slot == 1 else p2_idx]
        sel_cfg, unlocked = SHIP_CONFIG.get(sel_key, {}), is_ship_unlocked(db, sel_key)
        draw_glass_panel(canvas, grid_panel, CYAN, 86)
        canvas.set_clip(hangar_sv.rect)
        card_rects = []
        for idx, sk in enumerate(ship_keys):
            scfg, is_u = SHIP_CONFIG.get(sk, {}), is_ship_unlocked(db, sk)
            is_p1, is_p2 = (idx == p1_idx), (two_player and idx == p2_idx)
            bcol = CYAN if is_p1 else (MAGENTA if is_p2 else (GREEN if is_u else DARK_GRAY))
            rect = pygame.Rect(44 + (idx % 3) * 224, int(106 + (idx // 3) * 156 - hangar_sv.scroll_y), 212, 144)
            card_rects.append(rect)
            pygame.draw.rect(canvas, (22, 36, 66) if (is_p1 or is_p2) else PANEL_BG, rect, border_radius=12)
            pygame.draw.rect(canvas, bcol, rect, width=3 if (is_p1 or is_p2) else 1, border_radius=12)
            canvas.blit(thumb_cache[sk], thumb_cache[sk].get_rect(center=(rect.centerx, rect.y + 48)).topleft)
            nm = fit_surf(scfg.get("name", sk).upper(), fonts["small"], WHITE if is_u else GRAY, rect.width - 16)
            canvas.blit(nm, (rect.centerx - nm.get_width() // 2, rect.y + 92))
            tag = ("P1 & P2" if (is_p1 and is_p2) else ("P1 READY" if is_p1 else ("P2 READY" if is_p2 else scfg.get("tier", "")))) if is_u else f"{scfg.get('unlock_cost', 0)} {'C' if scfg.get('unlock_currency') == 'gems' else 'SH'}"
            tg = fit_surf(tag, fonts["tiny"], bcol if (is_p1 or is_p2) else (GOLD if not is_u else GRAY), rect.width - 16)
            canvas.blit(tg, (rect.centerx - tg.get_width() // 2, rect.y + 118))
        canvas.set_clip(None); hangar_sv.draw_scrollbar(canvas, CYAN)

        draw_glass_panel(canvas, prev_box, sel_cfg.get("color", CYAN), 104)
        if abs(h_vel) > 0.05: h_ang = (h_ang + h_vel) % 360.0; h_vel *= 0.94
        else: h_vel = 0.0
        eq_skin = db.get("equipped_skin", "default")
        pack = get_tinted_ship_pack(ships, sel_key, eq_skin)
        aq = int(round(((h_ang + pulse * 10.0) % 360.0) / 2.0) * 2) % 360
        rk = (sel_key, eq_skin, aq)
        if rk not in rot_cache:
            if len(rot_cache) > 180: rot_cache.clear()
            rot_cache[rk] = pygame.transform.rotozoom(pack[0], aq, 0.78)
        if ped_sm: canvas.blit(ped_sm, ped_sm.get_rect(center=(prev_box.centerx, prev_box.y + 110)).topleft)
        rot_s = rot_cache[rk]
        canvas.blit(rot_s, rot_s.get_rect(center=(prev_box.centerx, prev_box.y + 72 + int(math.sin(pulse * 1.4) * 3))).topleft)
        evo_lv, wins, nxt_w = get_ship_evo_level(db, sel_key)
        stitle = fit_surf(f"{sel_cfg.get('name', '').upper()} (EVO {evo_lv})", fonts["h2"], GOLD if evo_lv >= 3 else sel_cfg.get("color", CYAN), prev_box.width - 28)
        canvas.blit(stitle, (prev_box.centerx - stitle.get_width() // 2, prev_box.y + 168))
        ab_t = fit_surf(f"{sel_cfg.get('weapon', '').upper()} | {sel_cfg.get('ability', '')} | WINS {wins}/{nxt_w}", fonts["tiny"], GOLD, prev_box.width - 28)
        canvas.blit(ab_t, (prev_box.centerx - ab_t.get_width() // 2, prev_box.y + 200))

        bx, bw = prev_box.x + 24, prev_box.width - 48
        draw_stat_bar(canvas, bx, prev_box.y + 226, bw, 8, sel_cfg.get("max_hp", 110) / 160.0, GREEN, "HULL", str(sel_cfg.get("max_hp", 110)), fonts["tiny"])
        draw_stat_bar(canvas, bx, prev_box.y + 262, bw, 8, sel_cfg.get("max_shield", 65) / 105.0, CYAN, "SHIELD", str(sel_cfg.get("max_shield", 65)), fonts["tiny"])
        draw_stat_bar(canvas, bx, prev_box.y + 298, bw, 8, sel_cfg.get("speed", 0.7) / 0.9, YELLOW, "THRUST", f"{int(sel_cfg.get('speed', 0.7) * 100)}", fonts["tiny"])
        dy = prev_box.y + 336
        for ln in wrap_text(sel_cfg.get("desc", ""), fonts["tiny"], bw, 2):
            ds = fit_surf(ln, fonts["tiny"], GRAY, bw)
            canvas.blit(ds, (prev_box.centerx - ds.get_width() // 2, dy)); dy += 19
        upgs, upg_rects = get_ship_upgrades(db, sel_key), []
        for i, (sk_u, slbl) in enumerate(upg_stats):
            ur = pygame.Rect(bx + i * 110, prev_box.y + 384, 102, 74)
            upg_rects.append((ur, sk_u)); lv, mlv = upgs.get(sk_u, 0), UPGRADE_CONFIG["max_level"]
            draw_aaa_btn(canvas, ur, "", fonts["tiny"], GREEN if lv >= mlv else CYAN, (18, 28, 52))
            t1, t2 = fonts["tiny"].render(f"{slbl} {lv}/{mlv}", True, WHITE), fonts["tiny"].render("MAX" if lv >= mlv else f"{get_upgrade_cost(lv)}SH", True, GOLD if lv >= mlv else YELLOW)
            canvas.blit(t1, (ur.centerx - t1.get_width() // 2, ur.y + 12)); canvas.blit(t2, (ur.centerx - t2.get_width() // 2, ur.y + 42))
        wl = fit_surf(status_msg or f"SHARDS: {db.get('shards', 0)}  |  CORES: {db.get('gems', 0)}", fonts["small"], GOLD if status_msg else YELLOW, bw)
        canvas.blit(wl, (prev_box.centerx - wl.get_width() // 2, prev_box.bottom - 34))

        if not unlocked:
            c_val = sel_cfg.get("unlock_cost", 0)
            draw_aaa_btn(canvas, unlock_btn, f"UNLOCK ({c_val} {'CORES' if sel_cfg.get('unlock_currency') == 'gems' else 'SHARDS'})", fonts["ui_bold"], GOLD, (35, 30, 52), GOLD)
        else: draw_aaa_btn(canvas, unlock_btn, "SHIP READY", fonts["ui_bold"], GREEN)
        draw_aaa_btn(canvas, skin_btn, f"SKIN: {SKINS_CONFIG.get(eq_skin, {}).get('name', 'DEFAULT')[:12]}", fonts["small"], MAGENTA)
        draw_aaa_btn(canvas, test_btn, "TEST FLY", fonts["ui_bold"], CYAN, icon="play", pressed=bool(ppos and test_btn.collidepoint(*ppos)))
        p1_ok, p2_ok = is_ship_unlocked(db, ship_keys[p1_idx]), (not two_player) or is_ship_unlocked(db, ship_keys[p2_idx])
        draw_aaa_btn(canvas, launch_rect, "LAUNCH BATTLE >" if (p1_ok and p2_ok) else "UNLOCK SHIP FIRST", fonts["h2"], GREEN if (p1_ok and p2_ok) else GRAY, (16, 48, 44) if (p1_ok and p2_ok) else PANEL_BG, shimmer_t=pulse if (p1_ok and p2_ok) else 0.0)
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx, [hangar_sv])
        if tracker.down_pos and prev_box.collidepoint(*tracker.down_pos) and abs(tracker.swipe_dx) > 0.2:
            h_vel = max(-18.0, min(18.0, -tracker.swipe_dx * 0.55)); h_ang = (h_ang + h_vel) % 360.0
        if quit_req: return QUIT_TOKEN
        if back_req: return None
        if tap:
            if hit_tap(back_r, tap): sfx.play("click"); return None
            if two_player and hit_tap(slot_btn, tap): active_slot = 2 if active_slot == 1 else 1; sfx.play("click")
            elif hit_tap(ar_btn, tap) and not lock_arena: ar_idx = (ar_idx + 1) % len(arenas); sfx.play("click")
            elif hit_tap(bg_btn, tap) and bgs: bg_idx = (bg_idx + 1) % len(bgs); _persist_bg(settings, bg_idx); sfx.play("click")
            elif hit_tap(armory_btn, tap):
                sfx.play("click")
                if loadout_armory_screen(screen, canvas, viewport, clock, assets, db, sfx, settings, bg_idx) == QUIT_TOKEN: return QUIT_TOKEN
            elif hit_tap(unlock_btn, tap) and not unlocked: ok, status_msg = unlock_ship(db, sel_key); sfx.play("achievement" if ok else "error")
            elif hit_tap(skin_btn, tap):
                ul_s = db.get("unlocked_skins", ["default"])
                if ul_s: db["equipped_skin"] = ul_s[(ul_s.index(eq_skin) + 1) % len(ul_s)] if eq_skin in ul_s else "default"; save_db(db); sfx.play("click")
            elif hit_tap(test_btn, tap): sfx.play("win"); return sel_key, "__TEST__", arenas[ar_idx], bg_idx
            elif hit_tap(launch_rect, tap) and p1_ok and p2_ok:
                db["last_ship"] = ship_keys[p1_idx]; save_db(db); sfx.play("win"); return ship_keys[p1_idx], ship_keys[p2_idx], arenas[ar_idx], bg_idx
            for idx, rect in enumerate(card_rects):
                if hit_tap(rect, tap, slop=4, clip_rect=hangar_sv.rect):
                    if active_slot == 1: p1_idx = idx
                    else: p2_idx = idx
                    status_msg = ""; sfx.play("click"); break
            for ur, sk_u in upg_rects:
                if hit_tap(ur, tap, slop=6):
                    status_msg = f"UPGRADED {sk_u.upper()}!" if upgrade_ship_stat(db, sel_key, sk_u) else "NEED SHARDS OR MAXED"
                    sfx.play("upgrade" if "UPGRADED" in status_msg else "error"); break
        clock.tick(60)
