import math, pygame
from assets_loader import draw_screen_bg, get_tinted_ship_pack, get_ui_icon, get_hero_rot
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, MAGENTA, GREEN, YELLOW, RED, WHITE, GRAY, GOLD, PURPLE, SHIP_CONFIG, UPGRADE_CONFIG, SKINS_CONFIG
from lifecycle import QUIT_TOKEN
from progression import is_ship_unlocked, unlock_ship, get_ship_upgrades, get_upgrade_cost, upgrade_ship_stat, get_ship_evo_level
from storage import save_settings, save_db, load_settings
from ui_armory import loadout_armory_screen
from fx import _get_glow
from perks import get_vector_icon
from platform_android import get_display_cutout_insets
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, draw_glass_card, draw_glass_panel, draw_glass_pill, draw_stat_bar, draw_volumetric_rays, ScrollView, UITapTracker, hit_tap

def _persist_bg(settings, bg_idx):
    if settings is not None: settings["bg_idx"] = int(bg_idx); save_settings(settings); return
    try: st = load_settings(); st["bg_idx"] = int(bg_idx); save_settings(st)
    except Exception: pass

def hangar_select(screen, canvas, viewport, clock, assets, db, sfx, two_player=False, mode_label="1P ARCADE", arena_mode="walls", bg_idx=0, settings=None, lock_arena=False):
    fonts, ships, bgs = assets["fonts"], assets["ships"], (assets.get("bgs") or [])
    ped_im = get_ui_icon(assets, "pad_squad", (320, 184)) or get_ui_icon(assets, "pedestal_holo", (300, 160))
    arm_ic = get_ui_icon(assets, "nav_armory", 26)
    ship_keys = [k for k in SHIP_CONFIG if k in ships] or list(ships.keys())
    thumb_cache = {k: pygame.transform.smoothscale(ships[k][0], (66, 66)) for k in ship_keys}
    p1_idx = ship_keys.index(db["last_ship"]) if db.get("last_ship") in ship_keys else 0
    p2_idx, active_slot, arenas = (1 if len(ship_keys) > 1 else 0), 1, ["walls", "warp"]
    ar_idx, bg_idx = (arenas.index(arena_mode) if arena_mode in arenas else 0), ((int(bg_idx) % len(bgs)) if bgs else 0)
    pulse, h_ang, slide_off, status_msg, tracker = 0.0, 0.0, 0.0, "", UITapTracker()
    drawer_open, d_anim, swipe_locked = False, 0.0, False

    l_in, _, r_in, _ = get_display_cutout_insets()
    lx = max(34, min(64, l_in + 14 if l_in else 34))
    rx = max(34, min(64, r_in + 14 if r_in else 34))
    hangar_sv = ScrollView(pygame.Rect(lx + 8, 164, 412, 444)); hangar_sv.set_content_height(((len(ship_keys) + 1) // 2) * 144 + 12)
    back_r, fleet_tog_r, slot_btn = pygame.Rect(lx, 18, 132, 54), pygame.Rect(lx + 142, 18, 178, 54), pygame.Rect(lx + 330, 18, 142, 54)
    armory_btn = pygame.Rect(WIDTH - rx - 156, 18, 156, 54)
    bg_btn = pygame.Rect(armory_btn.x - 208, 18, 198, 54)
    ar_btn = pygame.Rect(bg_btn.x - 188, 18, 178, 54)
    sx0, ex0 = lx + 8, WIDTH - rx
    spec_w = min(484, max(430, int((ex0 - sx0) * 0.41)))
    spec_x = ex0 - spec_w
    stage_w = (spec_x - 20) - sx0
    stage_box = pygame.Rect(sx0, 108, stage_w, 502)
    prev_ship_r, next_ship_r = pygame.Rect(stage_box.x + 18, 306, 64, 96), pygame.Rect(stage_box.right - 82, 306, 64, 96)
    spec_box = pygame.Rect(spec_x, 108, spec_w, 502)
    lu_tot = stage_w - 24
    uw0, uw1 = int(lu_tot * 0.34), int(lu_tot * 0.39)
    uw2 = lu_tot - uw0 - uw1
    unlock_btn = pygame.Rect(sx0, 626, uw0, 62)
    skin_btn = pygame.Rect(sx0 + uw0 + 12, 626, uw1, 62)
    test_btn = pygame.Rect(sx0 + uw0 + uw1 + 24, 626, uw2, 62)
    launch_rect = pygame.Rect(spec_x, 626, spec_w, 62)
    upg_stats = [("hp", "HULL"), ("shield", "SHLD"), ("speed", "SPD"), ("cd", "CD")]

    def _swap_ship(step):
        nonlocal p1_idx, p2_idx, slide_off, status_msg
        if active_slot == 1: p1_idx = (p1_idx + step) % len(ship_keys)
        else: p2_idx = (p2_idx + step) % len(ship_keys)
        slide_off = 110.0 if step > 0 else -110.0; status_msg = ""; sfx.play("click")

    while True:
        pulse += 0.065; slide_off *= 0.72
        if abs(slide_off) < 1.0: slide_off = 0.0
        d_anim += ((1.0 if drawer_open else 0.0) - d_anim) * 0.24
        draw_screen_bg(canvas, assets, bg_idx, dim_alpha=82, use_lobby=True); draw_volumetric_rays(canvas, pulse)
        bg_name, ppos = (bgs[bg_idx % len(bgs)][0] if bgs else "DEFAULT"), tracker.pressed_pos()

        draw_glass_panel(canvas, pygame.Rect(0, 0, WIDTH, 90), CYAN, 185, cut=0); pygame.draw.line(canvas, CYAN, (0, 90), (WIDTH, 90), 2)
        draw_aaa_btn(canvas, back_r, "< MENU", fonts["ui_bold"], GRAY, (22, 34, 60), WHITE, pressed=bool(ppos and back_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, fleet_tog_r, "CLOSE LIST" if drawer_open else f"FLEET ({len(ship_keys)})", fonts["small"], GOLD if drawer_open else CYAN)
        if two_player: draw_aaa_btn(canvas, slot_btn, f"SLOT: P{active_slot}", fonts["small"], CYAN if active_slot == 1 else MAGENTA)
        draw_aaa_btn(canvas, ar_btn, f"MAP: {arenas[ar_idx].upper()}", fonts["small"], GRAY if lock_arena else PURPLE)
        draw_aaa_btn(canvas, bg_btn, f"BG: {bg_name[:10]}", fonts["small"], YELLOW)
        draw_aaa_btn(canvas, armory_btn, "ARMORY", fonts["small"], CYAN, icon="chip", icon_surf=arm_ic)

        cur_idx = p1_idx if active_slot == 1 else p2_idx
        sel_key = ship_keys[cur_idx]; sel_cfg, unlocked = SHIP_CONFIG.get(sel_key, {}), is_ship_unlocked(db, sel_key)
        scol, eq_skin = sel_cfg.get("color", CYAN), db.get("equipped_skin", "default")
        draw_glass_card(canvas, stage_box, scol, True, cut=16, alpha=145)
        pack = get_tinted_ship_pack(ships, sel_key, eq_skin)
        bob = math.sin(pulse * 1.4) * 5.0; show_ang = (h_ang + math.sin(pulse * 0.75) * 12.0) % 360.0
        scx, scy = int(stage_box.centerx + slide_off), stage_box.y + 236
        sg = _get_glow(scol, 96, max_alpha=58)
        canvas.blit(sg, (scx - sg.get_width() // 2, scy + 24 - sg.get_height() // 2))
        if ped_im: canvas.blit(ped_im, ped_im.get_rect(center=(scx, scy + 92)).topleft)
        for k in range(3):
            a0 = pulse * 0.8 + k * 2.09
            pygame.draw.arc(canvas, scol, (scx - 140, scy + 24, 280, 114), a0, a0 + 1.0, 1)
        rot_s = get_hero_rot(pack[0], show_ang, 1.32)
        canvas.blit(rot_s, rot_s.get_rect(center=(scx, int(scy - 24 + bob))).topleft)
        draw_aaa_btn(canvas, prev_ship_r, "<", fonts["h1"], CYAN, (18, 30, 56))
        draw_aaa_btn(canvas, next_ship_r, ">", fonts["h1"], CYAN, (18, 30, 56))
        evo_lv, wins, nxt_w = get_ship_evo_level(db, sel_key)
        tag_top = fit_surf(f"{mode_label}  |  SHIP {cur_idx + 1}/{len(ship_keys)}  |  TIER: {sel_cfg.get('tier', 'PRO')}", fonts["small"], GOLD, 540)
        canvas.blit(tag_top, (stage_box.centerx - tag_top.get_width() // 2, stage_box.y + 18))
        stitle = fit_surf(f"{sel_cfg.get('name', '').upper()} (EVO {evo_lv})", fonts["h1"], GOLD if evo_lv >= 3 else scol, 580)
        canvas.blit(stitle, (stage_box.centerx - stitle.get_width() // 2, stage_box.bottom - 102))
        hint = fit_surf("< SWIPE LEFT OR RIGHT TO SWAP SHIPS >", fonts["tiny"], CYAN, 480)
        canvas.blit(hint, (stage_box.centerx - hint.get_width() // 2, stage_box.bottom - 52))

        draw_glass_card(canvas, spec_box, scol, True, cut=14, alpha=175)
        bx, bw = spec_box.x + 24, spec_box.width - 48
        canvas.blit(fit_surf(f"WEAPON: {sel_cfg.get('weapon', '').upper()}  |  SKILL: {sel_cfg.get('ability', '')}", fonts["hud"], GOLD, bw), (bx, spec_box.y + 20))
        canvas.blit(fit_surf(f"ULTIMATE: {sel_cfg.get('ult', '').replace('_', ' ').upper()}  |  WINS: {wins}/{nxt_w}", fonts["tiny"], CYAN, bw), (bx, spec_box.y + 52))
        draw_stat_bar(canvas, bx, spec_box.y + 84, bw, 10, sel_cfg.get("max_hp", 110) / 160.0, GREEN, "HULL ARMOR", str(sel_cfg.get("max_hp", 110)), fonts["small"])
        draw_stat_bar(canvas, bx, spec_box.y + 128, bw, 10, sel_cfg.get("max_shield", 65) / 105.0, CYAN, "ENERGY SHIELD", str(sel_cfg.get("max_shield", 65)), fonts["small"])
        draw_stat_bar(canvas, bx, spec_box.y + 172, bw, 10, sel_cfg.get("speed", 0.7) / 0.9, YELLOW, "THRUSTER SPEED", f"{int(sel_cfg.get('speed', 0.7) * 100)}", fonts["small"])
        dy = spec_box.y + 224
        for ln in wrap_text(sel_cfg.get("desc", ""), fonts["small"], bw, 2): canvas.blit(fit_surf(ln, fonts["small"], WHITE, bw), (bx, dy)); dy += 24
        upgs, upg_rects = get_ship_upgrades(db, sel_key), []
        u_w = (bw - 24) // 4
        for i, (sk_u, slbl) in enumerate(upg_stats):
            ur = pygame.Rect(bx + i * (u_w + 8), spec_box.y + 306, u_w, 92); upg_rects.append((ur, sk_u))
            lv, mlv = upgs.get(sk_u, 0), UPGRADE_CONFIG["max_level"]
            uc = GREEN if lv >= mlv else CYAN
            draw_aaa_btn(canvas, ur, "", fonts["tiny"], uc, (18, 30, 56))
            uic = get_vector_icon(sk_u, 26, uc)
            canvas.blit(uic, (ur.centerx - 13, ur.y + 7))
            t1, t2 = fonts["small"].render(f"{slbl} {lv}/{mlv}", True, WHITE), fonts["tiny"].render("MAX" if lv >= mlv else f"{get_upgrade_cost(lv)}SH", True, GOLD if lv >= mlv else YELLOW)
            canvas.blit(t1, (ur.centerx - t1.get_width() // 2, ur.y + 36)); canvas.blit(t2, (ur.centerx - t2.get_width() // 2, ur.y + 62))
        wl = fit_surf(status_msg or f"SHARDS: {db.get('shards', 0)}  |  CORES: {db.get('gems', 0)}", fonts["hud"], GOLD if status_msg else YELLOW, bw)
        canvas.blit(wl, (spec_box.centerx - wl.get_width() // 2, spec_box.bottom - 44))

        card_rects = []
        if d_anim > 0.04:
            dx_d = int((1.0 - d_anim) * -460); dr_box = pygame.Rect(lx + dx_d, 104, 434, 510)
            dv = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA); dv.fill((4, 8, 18, 130)); canvas.blit(dv, (0, 0))
            draw_glass_card(canvas, dr_box, GOLD, True, 16, 246); canvas.blit(fonts["h2"].render("STARFLEET DRAWER", True, GOLD), (dr_box.x + 20, dr_box.y + 14))
            dr_cls = pygame.Rect(dr_box.right - 90, dr_box.y + 12, 74, 38); draw_aaa_btn(canvas, dr_cls, "CLOSE", fonts["tiny"], RED)
            hangar_sv.rect.x = dr_box.x + 12; canvas.set_clip(hangar_sv.rect)
            for idx, sk in enumerate(ship_keys):
                scfg, is_u = SHIP_CONFIG.get(sk, {}), is_ship_unlocked(db, sk); is_p1, is_p2 = (idx == p1_idx), (two_player and idx == p2_idx)
                bcol = CYAN if is_p1 else (MAGENTA if is_p2 else (GREEN if is_u else GRAY))
                rect = pygame.Rect(dr_box.x + 14 + (idx % 2) * 198, int(168 + (idx // 2) * 144 - hangar_sv.scroll_y), 186, 134); card_rects.append(rect)
                draw_aaa_btn(canvas, rect, "", fonts["small"], bcol, (22, 38, 72) if (is_p1 or is_p2) else PANEL_BG, bg_alpha=225)
                canvas.blit(thumb_cache[sk], thumb_cache[sk].get_rect(center=(rect.centerx, rect.y + 42)).topleft)
                nm = fit_surf(scfg.get("name", sk).upper(), fonts["tiny"], WHITE if is_u else GRAY, 170); canvas.blit(nm, (rect.centerx - nm.get_width() // 2, rect.y + 82))
                tg = fit_surf("READY" if (is_p1 or is_p2) else (scfg.get("tier", "") if is_u else f"{scfg.get('unlock_cost', 0)} {'C' if scfg.get('unlock_currency') == 'gems' else 'SH'}"), fonts["tiny"], bcol if (is_p1 or is_p2) else GOLD, 170)
                canvas.blit(tg, (rect.centerx - tg.get_width() // 2, rect.y + 106))
            canvas.set_clip(None); hangar_sv.draw_scrollbar(canvas, GOLD)
        else: dr_cls = None

        if not unlocked:
            c_val = sel_cfg.get("unlock_cost", 0)
            draw_aaa_btn(canvas, unlock_btn, f"UNLOCK ({c_val} {'CORES' if sel_cfg.get('unlock_currency') == 'gems' else 'SHARDS'})", fonts["ui_bold"], GOLD, (35, 30, 52), GOLD)
        else: draw_aaa_btn(canvas, unlock_btn, "SHIP READY", fonts["ui_bold"], GREEN, (16, 48, 42))
        draw_aaa_btn(canvas, skin_btn, f"SKIN: {SKINS_CONFIG.get(eq_skin, {}).get('name', 'DEFAULT')[:12]}", fonts["small"], MAGENTA)
        draw_aaa_btn(canvas, test_btn, "TEST FLY" if unlocked else "TRY FREE", fonts["ui_bold"], CYAN if unlocked else GOLD, icon="play")
        p1_ok, p2_ok = is_ship_unlocked(db, ship_keys[p1_idx]), (not two_player) or is_ship_unlocked(db, ship_keys[p2_idx])
        draw_aaa_btn(canvas, launch_rect, "LAUNCH BATTLE >" if (p1_ok and p2_ok) else "UNLOCK SHIP FIRST", fonts["h2"], GREEN if (p1_ok and p2_ok) else GRAY, (18, 62, 48) if (p1_ok and p2_ok) else PANEL_BG, shimmer_t=pulse if (p1_ok and p2_ok) else 0.0)
        viewport.present(screen, canvas)

        quit_req, back_req, tap = tracker.process(viewport, sfx, [hangar_sv] if drawer_open else [])
        if tracker.down_pos is None: swipe_locked = False
        elif not drawer_open and not swipe_locked and stage_box.collidepoint(*tracker.down_pos) and tracker.cur_pos and abs(tracker.cur_pos[0] - tracker.down_pos[0]) > 48.0:
            _swap_ship(-1 if tracker.swipe_dx > 0 else 1); swipe_locked = True
        if quit_req: return QUIT_TOKEN
        if back_req:
            if drawer_open: drawer_open = False; sfx.play("click")
            else: return None
        if tap:
            if hit_tap(back_r, tap): sfx.play("click"); return None
            if hit_tap(fleet_tog_r, tap): drawer_open = not drawer_open; sfx.play("click"); continue
            if drawer_open:
                if dr_cls and hit_tap(dr_cls, tap): drawer_open = False; sfx.play("click"); continue
                picked = False
                for idx, rect in enumerate(card_rects):
                    if hit_tap(rect, tap, slop=4, clip_rect=hangar_sv.rect):
                        if active_slot == 1: p1_idx = idx
                        else: p2_idx = idx
                        drawer_open = False; status_msg = ""; picked = True; sfx.play("click"); break
                if not picked and not pygame.Rect(lx, 104, 434, 510).collidepoint(*tap[1]):
                    drawer_open = False; sfx.play("click")
                continue
            if hit_tap(prev_ship_r, tap): _swap_ship(-1)
            elif hit_tap(next_ship_r, tap): _swap_ship(1)
            elif two_player and hit_tap(slot_btn, tap): active_slot = 2 if active_slot == 1 else 1; sfx.play("click")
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
            for ur, sk_u in upg_rects:
                if hit_tap(ur, tap, slop=6):
                    status_msg = f"UPGRADED {sk_u.upper()}!" if upgrade_ship_stat(db, sel_key, sk_u) else "NEED SHARDS OR MAXED"
                    sfx.play("upgrade" if "UPGRADED" in status_msg else "error"); break
        clock.tick(60)
