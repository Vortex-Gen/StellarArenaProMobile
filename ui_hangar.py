import math, pygame
from assets_loader import draw_screen_bg, get_tinted_ship_pack, get_ui_icon
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, MAGENTA, GREEN, YELLOW, RED, WHITE, GRAY, DARK_GRAY, GOLD, PURPLE, SHIP_CONFIG, UPGRADE_CONFIG, SKINS_CONFIG
from lifecycle import QUIT_TOKEN
from progression import is_ship_unlocked, unlock_ship, get_ship_upgrades, get_upgrade_cost, upgrade_ship_stat, get_ship_evo_level
from storage import save_settings, save_db, load_settings
from ui_armory import loadout_armory_screen
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, draw_glass_panel, draw_stat_bar, ScrollView, UITapTracker, hit_tap

def _persist_bg(settings, bg_idx):
    if settings is not None: settings["bg_idx"] = int(bg_idx); save_settings(settings); return
    try: st = load_settings(); st["bg_idx"] = int(bg_idx); save_settings(st)
    except Exception: pass

def hangar_select(screen, canvas, viewport, clock, assets, db, sfx, two_player=False, mode_label="1P ARCADE", arena_mode="walls", bg_idx=0, settings=None, lock_arena=False):
    fonts, ships, bgs = assets["fonts"], assets["ships"], (assets.get("bgs") or [])
    ped_sm = get_ui_icon(assets, "pedestal_holo", (220, 118))
    arm_ic = get_ui_icon(assets, "nav_armory", 26)
    ship_keys = [k for k in SHIP_CONFIG if k in ships] or list(ships.keys())
    thumb_cache = {k: pygame.transform.smoothscale(ships[k][0], (68, 68)) for k in ship_keys}
    p1_idx = ship_keys.index(db["last_ship"]) if db.get("last_ship") in ship_keys else 0
    p2_idx, active_slot, arenas = (1 if len(ship_keys) > 1 else 0), 1, ["walls", "warp"]
    ar_idx, bg_idx = (arenas.index(arena_mode) if arena_mode in arenas else 0), ((int(bg_idx) % len(bgs)) if bgs else 0)
    pulse, h_ang, h_vel, status_msg, tracker = 0.0, 0.0, 0.0, "", UITapTracker()

    grid_panel = pygame.Rect(34, 98, 708, 522)
    hangar_sv = ScrollView(pygame.Rect(44, 104, 692, 510)); hangar_sv.set_content_height(((len(ship_keys) + 2) // 3) * 156 + 12)
    back_r, slot_btn = pygame.Rect(44, 18, 146, 54), pygame.Rect(454, 18, 180, 54)
    ar_btn, bg_btn, armory_btn = pygame.Rect(648, 18, 198, 54), pygame.Rect(860, 18, 224, 54), pygame.Rect(1098, 18, 140, 54)
    unlock_btn, skin_btn, test_btn, launch_rect = pygame.Rect(44, 632, 232, 58), pygame.Rect(288, 632, 260, 58), pygame.Rect(560, 632, 180, 58), pygame.Rect(760, 632, 478, 58)
    upg_stats, prev_box = [("hp", "HULL"), ("shield", "SHLD"), ("speed", "SPD"), ("cd", "CD")], pygame.Rect(760, 98, 478, 522)

    while True:
        pulse += 0.065
        draw_screen_bg(canvas, assets, bg_idx, dim_alpha=88, use_lobby=True)
        bg_name, ppos = (bgs[bg_idx % len(bgs)][0] if bgs else "DEFAULT"), tracker.pressed_pos()
        draw_glass_panel(canvas, pygame.Rect(0, 0, WIDTH, 90), CYAN, 185, cut=0); pygame.draw.line(canvas, CYAN, (0, 90), (WIDTH, 90), 2)
        draw_aaa_btn(canvas, back_r, "< MENU", fonts["ui_bold"], GRAY, (22, 34, 60), WHITE, pressed=bool(ppos and back_r.collidepoint(*ppos)))
        canvas.blit(fit_surf(f"{mode_label} HANGAR", fonts["h2"], GOLD, 236), (204, 30))
        if two_player: draw_aaa_btn(canvas, slot_btn, f"SLOT: P{active_slot}", fonts["small"], CYAN if active_slot == 1 else MAGENTA, pressed=bool(ppos and slot_btn.collidepoint(*ppos)))
        draw_aaa_btn(canvas, ar_btn, f"MAP: {arenas[ar_idx].upper()}", fonts["small"], GRAY if lock_arena else PURPLE, pressed=bool(ppos and ar_btn.collidepoint(*ppos)))
        draw_aaa_btn(canvas, bg_btn, f"BG: {bg_name[:12]}", fonts["small"], YELLOW, pressed=bool(ppos and bg_btn.collidepoint(*ppos)))
        draw_aaa_btn(canvas, armory_btn, "CHIPS", fonts["small"], CYAN, icon="chip", icon_surf=arm_ic, pressed=bool(ppos and armory_btn.collidepoint(*ppos)))

        sel_key = ship_keys[p1_idx if active_slot == 1 else p2_idx]
        sel_cfg, unlocked = SHIP_CONFIG.get(sel_key, {}), is_ship_unlocked(db, sel_key)
        draw_glass_panel(canvas, grid_panel, CYAN, 118)
        canvas.set_clip(hangar_sv.rect)
        card_rects = []
        for idx, sk in enumerate(ship_keys):
            scfg, is_u = SHIP_CONFIG.get(sk, {}), is_ship_unlocked(db, sk)
            is_p1, is_p2 = (idx == p1_idx), (two_player and idx == p2_idx)
            bcol = CYAN if is_p1 else (MAGENTA if is_p2 else (GREEN if is_u else DARK_GRAY))
            rect = pygame.Rect(44 + (idx % 3) * 224, int(106 + (idx // 3) * 156 - hangar_sv.scroll_y), 212, 144)
            card_rects.append(rect)
            draw_aaa_btn(canvas, rect, "", fonts["small"], bcol, (22, 38, 72) if (is_p1 or is_p2) else PANEL_BG, WHITE, bg_alpha=225 if (is_p1 or is_p2) else 190, shimmer_t=pulse if (is_p1 or is_p2) else 0.0)
            canvas.blit(thumb_cache[sk], thumb_cache[sk].get_rect(center=(rect.centerx, rect.y + 46)).topleft)
            nm = fit_surf(scfg.get("name", sk).upper(), fonts["small"], WHITE if is_u else GRAY, rect.width - 16)
            canvas.blit(nm, (rect.centerx - nm.get_width() // 2, rect.y + 88))
            tag = ("P1 & P2" if (is_p1 and is_p2) else ("P1 READY" if is_p1 else ("P2 READY" if is_p2 else scfg.get("tier", "")))) if is_u else f"{scfg.get('unlock_cost', 0)} {'C' if scfg.get('unlock_currency') == 'gems' else 'SH'}"
            tg = fit_surf(tag, fonts["tiny"], bcol if (is_p1 or is_p2) else (GOLD if not is_u else GRAY), rect.width - 16)
            canvas.blit(tg, (rect.centerx - tg.get_width() // 2, rect.y + 116))
        canvas.set_clip(None); hangar_sv.draw_scrollbar(canvas, CYAN)

        draw_glass_panel(canvas, prev_box, sel_cfg.get("color", CYAN), 135)
        if abs(h_vel) > 0.03: h_ang = (h_ang + h_vel) % 360.0; h_vel *= 0.945
        else: h_vel = 0.0
        eq_skin = db.get("equipped_skin", "default")
        pack = get_tinted_ship_pack(ships, sel_key, eq_skin)
        bob = math.sin(pulse * 1.45) * 4.0
        smooth_ang = (h_ang + math.sin(pulse * 0.8) * 9.0) % 360.0
        if ped_sm: canvas.blit(ped_sm, ped_sm.get_rect(center=(prev_box.centerx, prev_box.y + 116)).topleft)
        sh_w = int(96 - bob * 1.5); pygame.draw.ellipse(canvas, (8, 14, 28), (prev_box.centerx - sh_w // 2, prev_box.y + 124, sh_w, 16))
        rot_s = pygame.transform.rotozoom(pack[0], smooth_ang, 0.82)
        canvas.blit(rot_s, rot_s.get_rect(center=(prev_box.centerx, int(prev_box.y + 72 + bob))).topleft)
        evo_lv, wins, nxt_w = get_ship_evo_level(db, sel_key)
        stitle = fit_surf(f"{sel_cfg.get('name', '').upper()} (EVO {evo_lv})", fonts["h2"], GOLD if evo_lv >= 3 else sel_cfg.get("color", CYAN), prev_box.width - 28)
        canvas.blit(stitle, (prev_box.centerx - stitle.get_width() // 2, prev_box.y + 168))
        ab_t = fit_surf(f"{sel_cfg.get('weapon', '').upper()} | {sel_cfg.get('ability', '')} | WINS {wins}/{nxt_w}", fonts["tiny"], GOLD, prev_box.width - 28)
        canvas.blit(ab_t, (prev_box.centerx - ab_t.get_width() // 2, prev_box.y + 199))

        bx, bw = prev_box.x + 24, prev_box.width - 48
        draw_stat_bar(canvas, bx, prev_box.y + 224, bw, 8, sel_cfg.get("max_hp", 110) / 160.0, GREEN, "HULL", str(sel_cfg.get("max_hp", 110)), fonts["tiny"])
        draw_stat_bar(canvas, bx, prev_box.y + 260, bw, 8, sel_cfg.get("max_shield", 65) / 105.0, CYAN, "SHIELD", str(sel_cfg.get("max_shield", 65)), fonts["tiny"])
        draw_stat_bar(canvas, bx, prev_box.y + 296, bw, 8, sel_cfg.get("speed", 0.7) / 0.9, YELLOW, "THRUST", f"{int(sel_cfg.get('speed', 0.7) * 100)}", fonts["tiny"])
        dy = prev_box.y + 334
        for ln in wrap_text(sel_cfg.get("desc", ""), fonts["tiny"], bw, 2):
            ds = fit_surf(ln, fonts["tiny"], GRAY, bw); canvas.blit(ds, (prev_box.centerx - ds.get_width() // 2, dy)); dy += 19
        upgs, upg_rects = get_ship_upgrades(db, sel_key), []
        for i, (sk_u, slbl) in enumerate(upg_stats):
            ur = pygame.Rect(bx + i * 110, prev_box.y + 384, 102, 74); upg_rects.append((ur, sk_u))
            lv, mlv = upgs.get(sk_u, 0), UPGRADE_CONFIG["max_level"]
            draw_aaa_btn(canvas, ur, "", fonts["tiny"], GREEN if lv >= mlv else CYAN, (18, 30, 56))
            t1, t2 = fonts["tiny"].render(f"{slbl} {lv}/{mlv}", True, WHITE), fonts["tiny"].render("MAX" if lv >= mlv else f"{get_upgrade_cost(lv)}SH", True, GOLD if lv >= mlv else YELLOW)
            canvas.blit(t1, (ur.centerx - t1.get_width() // 2, ur.y + 12)); canvas.blit(t2, (ur.centerx - t2.get_width() // 2, ur.y + 42))
        wl = fit_surf(status_msg or f"SHARDS: {db.get('shards', 0)}  |  CORES: {db.get('gems', 0)}", fonts["hud"], GOLD if status_msg else YELLOW, bw)
        canvas.blit(wl, (prev_box.centerx - wl.get_width() // 2, prev_box.bottom - 34))

        if not unlocked:
            c_val = sel_cfg.get("unlock_cost", 0)
            draw_aaa_btn(canvas, unlock_btn, f"UNLOCK ({c_val} {'CORES' if sel_cfg.get('unlock_currency') == 'gems' else 'SHARDS'})", fonts["ui_bold"], GOLD, (35, 30, 52), GOLD)
        else: draw_aaa_btn(canvas, unlock_btn, "SHIP READY", fonts["ui_bold"], GREEN, (16, 48, 42))
        draw_aaa_btn(canvas, skin_btn, f"SKIN: {SKINS_CONFIG.get(eq_skin, {}).get('name', 'DEFAULT')[:12]}", fonts["small"], MAGENTA)
        draw_aaa_btn(canvas, test_btn, "TEST FLY", fonts["ui_bold"], CYAN, icon="play", pressed=bool(ppos and test_btn.collidepoint(*ppos)))
        p1_ok, p2_ok = is_ship_unlocked(db, ship_keys[p1_idx]), (not two_player) or is_ship_unlocked(db, ship_keys[p2_idx])
        draw_aaa_btn(canvas, launch_rect, "LAUNCH BATTLE >" if (p1_ok and p2_ok) else "UNLOCK SHIP FIRST", fonts["h2"], GREEN if (p1_ok and p2_ok) else GRAY, (18, 62, 48) if (p1_ok and p2_ok) else PANEL_BG, shimmer_t=pulse if (p1_ok and p2_ok) else 0.0)
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx, [hangar_sv])
        if tracker.down_pos and prev_box.collidepoint(*tracker.down_pos) and abs(tracker.swipe_dx) > 0.15:
            h_vel = max(-18.0, min(18.0, -tracker.swipe_dx * 0.65)); h_ang = (h_ang + h_vel) % 360.0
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
