import math, time, pygame
from assets_loader import draw_screen_bg, get_tinted_ship_pack, get_ui_icon, get_hero_rot
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, YELLOW, GREEN, MAGENTA, RED, WHITE, GRAY, GOLD, PURPLE, ORANGE, SKINS_CONFIG, TRAILS_CONFIG, CRATES_CONFIG, KILL_FX_CONFIG, SHIP_CONFIG
from lifecycle import QUIT_TOKEN
from monetization import STORE_BUNDLES, purchase_store_bundle, can_claim_free_crate, mark_free_crate_claimed, can_claim_free_spin, can_claim_ad_pack, get_ad_manager
from progression import unlock_or_equip_skin, unlock_or_equip_trail, unlock_or_equip_kill_fx, get_flash_deal, buy_flash_deal, get_daily_login_status, claim_daily_login, open_supply_crate, luck_royale_spin, claim_pass_tier, redeem_gift_code, get_pilot_pass_tiers, PILOT_PASS_MAX_TIER

def clamp_pass_scroll(scroll_x, view_w, total_tiers=PILOT_PASS_MAX_TIER, card_w=184, gap=12):
    total_w = max(0, int(total_tiers) * (int(card_w) + int(gap)) - int(gap))
    max_sc = max(0.0, float(total_w - int(view_w)))
    return max(0.0, min(max_sc, float(scroll_x))), max_sc
from storage import load_settings, save_db
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, draw_aaa_card, draw_glass_panel, draw_safe_header, draw_volumetric_rays, ScrollView, UITapTracker, hit_tap

def _redeem_code_modal(screen, canvas, viewport, clock, fonts, sfx, db):
    code_str, msg, msg_col, tracker = "", "TYPE CODE (E.G. VORTEX17, STELLAR100)", CYAN, UITapTracker()
    snap = canvas.copy(); dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA); dim.fill((4, 6, 14, 210)); snap.blit(dim, (0, 0))
    box = pygame.Rect(WIDTH // 2 - 430, HEIGHT // 2 - 265, 860, 530)
    key_btns = [(pygame.Rect(box.centerx - (len(r) * 74) // 2 + ci * 74, box.y + 188 + ri * 62, 66, 52), ch) for ri, r in enumerate(("1234567890", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM")) for ci, ch in enumerate(r)]
    del_r, clr_r = pygame.Rect(box.x + 56, box.bottom - 76, 150, 52), pygame.Rect(box.x + 220, box.bottom - 76, 150, 52)
    go_r, cls_r = pygame.Rect(box.x + 410, box.bottom - 76, 220, 52), pygame.Rect(box.right - 196, box.bottom - 76, 140, 52)
    while True:
        canvas.blit(snap, (0, 0)); ppos = tracker.pressed_pos(); draw_aaa_card(canvas, box, GOLD, True, 16, 238)
        t1 = fonts["h2"].render("REDEEM GIFT / PROMO CODE", True, GOLD); canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 20))
        ib = pygame.Rect(box.x + 120, box.y + 72, box.width - 240, 56); draw_glass_panel(canvas, ib, CYAN, 220, 10)
        cs = fit_surf(code_str or "ENTER CODE...", fonts["h2"], WHITE if code_str else GRAY, ib.width - 24); canvas.blit(cs, (ib.centerx - cs.get_width() // 2, ib.centery - cs.get_height() // 2))
        ms = fit_surf(msg, fonts["small"], msg_col, box.width - 60); canvas.blit(ms, (box.centerx - ms.get_width() // 2, box.y + 144))
        for kr, ch in key_btns: draw_aaa_btn(canvas, kr, ch, fonts["ui_bold"], CYAN, pressed=bool(ppos and kr.collidepoint(*ppos)))
        draw_aaa_btn(canvas, del_r, "DEL", fonts["small"], ORANGE); draw_aaa_btn(canvas, clr_r, "CLEAR", fonts["small"], GRAY)
        draw_aaa_btn(canvas, go_r, "REDEEM!", fonts["ui_bold"], GREEN, (16, 56, 42)); draw_aaa_btn(canvas, cls_r, "CLOSE", fonts["small"], RED)
        viewport.present(screen, canvas)
        q, b, tap = tracker.process(viewport, sfx)
        if q: return QUIT_TOKEN
        if b: return None
        if tap:
            if hit_tap(cls_r, tap): sfx.play("click"); return None
            if hit_tap(del_r, tap): code_str = code_str[:-1]; sfx.play("click")
            elif hit_tap(clr_r, tap): code_str = ""; sfx.play("click")
            elif hit_tap(go_r, tap) and code_str:
                ok, msg = redeem_gift_code(db, code_str); msg_col = GREEN if ok else RED; sfx.play("achievement" if ok else "error")
                if ok: code_str = ""
            else:
                for kr, ch in key_btns:
                    if hit_tap(kr, tap, slop=4) and len(code_str) < 14: code_str += ch; sfx.play("click"); break
        clock.tick(60)

def store_and_pass_screen(screen, canvas, viewport, clock, assets, db, sfx, selected_ship="ship_first.png", start_tab="STORE", settings=None, bg_idx=None):
    fonts, ships, ad_mgr = assets["fonts"], assets["ships"], get_ad_manager()
    use_bg = int(bg_idx if bg_idx is not None else (settings.get("bg_idx", 0) if settings else load_settings().get("bg_idx", 0)))
    tabs = ["STORE", "SKINS & FX", "LUCK ROYALE", "PASS & DAILY"]
    active_tab = start_tab if start_tab in tabs else ("LUCK ROYALE" if start_tab == "CRATES" else "STORE")
    ship_keys = [k for k in SHIP_CONFIG if k in ships] or list(ships.keys())
    prev_idx = ship_keys.index(selected_ship) if selected_ship in ship_keys else 0
    fx_cat, fx_slide, swipe_lock = "ALL", 0.0, False
    status_msg, status_col, crate_banner, pulse, wheel_ang, spin_vel, spin_cb = "", CYAN, None, 0.0, 0.0, 0.0, None
    tracker, tab_rects = UITapTracker(), [pygame.Rect(44 + i * 298, 96, 286, 48) for i in range(4)]
    sv, skin_sv = ScrollView(pygame.Rect(44, 156, WIDTH - 88, HEIGHT - 208)), ScrollView(pygame.Rect(456, 206, 780, HEIGHT - 258))
    pass_sv = ScrollView(pygame.Rect(52, 492, WIDTH - 104, 174), horiz=True)
    pass_prev_r, pass_next_r = pygame.Rect(WIDTH - 188, 448, 56, 36), pygame.Rect(WIDTH - 122, 448, 56, 36)
    wheel_icons = [get_ui_icon(assets, wk, 30) for wk in ("icon_shard", "icon_core", "pu_overdrive", "chip_overclock", "crate_recon", "ks_hypernova", "pu_shield", "pu_nuke")]
    cyb_84, cyb_64, rec_64 = get_ui_icon(assets, "crate_cyber", 84), get_ui_icon(assets, "crate_cyber", 64), get_ui_icon(assets, "crate_recon", 64)
    mega_ic = get_ui_icon(assets, "ui_daily_megapack", 84)
    ped_sm = get_ui_icon(assets, "pad_squad", (260, 145)) or get_ui_icon(assets, "pedestal_holo", (240, 128))
    sh_34, co_34, st_34 = get_ui_icon(assets, "icon_shard", 34), get_ui_icon(assets, "icon_core", 34), get_ui_icon(assets, "ui_star_on", 34)
    pb = pygame.Rect(44, 158, 396, 502)
    prv_sh_r, nxt_sh_r = pygame.Rect(pb.x + 12, pb.y + 168, 46, 72), pygame.Rect(pb.right - 58, pb.y + 168, 46, 72)
    fx_pills = [(pygame.Rect(456 + i * 196, 156, 186, 40), c) for i, c in enumerate(("ALL", "SKINS", "TRAILS", "KILL FX"))]

    while True:
        pulse += 0.075; fx_slide *= 0.72
        if spin_vel > 0.02:
            wheel_ang = (wheel_ang + spin_vel) % (math.pi * 2); spin_vel *= 0.93
            if int(wheel_ang * 4) != int((wheel_ang - spin_vel) * 4): sfx.play("click", min_gap=0.05)
            if spin_vel <= 0.04 and spin_cb: spin_vel = 0.0; fn = spin_cb; spin_cb = None; fn()
        draw_screen_bg(canvas, assets, use_bg, dim_alpha=105, use_lobby=True); draw_volumetric_rays(canvas, pulse); ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, "GALACTIC EXCHANGE", "< BACK", f"SHARDS: {db.get('shards', 0)} | CORES: {db.get('gems', 0)}", YELLOW, ppos)
        for tr, tname in zip(tab_rects, tabs):
            act = (tname == active_tab)
            draw_aaa_btn(canvas, tr, tname, fonts["btn"], GOLD if act else GRAY, (28, 46, 84) if act else PANEL_BG, GOLD if act else WHITE, pressed=bool(ppos and tr.collidepoint(*ppos)), shimmer_t=pulse if act else 0.0)
        actions, active_sv = [], (skin_sv if active_tab == "SKINS & FX" else sv)

        if active_tab == "STORE":
            sv.set_content_height(660); canvas.set_clip(sv.rect)
            for i, b in enumerate(STORE_BUNDLES):
                card = pygame.Rect(52 + (i % 2) * 594, int(162 + (i // 2) * 230 - sv.scroll_y), 576, 210); draw_aaa_card(canvas, card, b["color"], True, 14, 210)
                ic_b = get_ui_icon(assets, {"free_ad_pack": "crate_recon", "starter_supply": "icon_shard", "shard_vault": "icon_core", "vip_pass": "ks_hypernova"}.get(b["id"], ""), 64)
                if ic_b: canvas.blit(ic_b, (card.right - 84, card.bottom - 80))
                canvas.blit(fit_surf(b["title"], fonts["h2"], b["color"], card.width - 44), (card.x + 22, card.y + 18))
                dy = card.y + 60
                for ln in wrap_text(b["desc"], fonts["small"], card.width - 44, 2): canvas.blit(fit_surf(ln, fonts["small"], WHITE, card.width - 44), (card.x + 22, dy)); dy += 26
                btn, can_c = pygame.Rect(card.x + 22, card.bottom - 66, 320, 48), True
                if b["id"] == "vip_pass" and db.get("vip_pass"): lbl, bc, can_c = "ACTIVE VIP PILOT", GREEN, False
                elif b["id"] == "free_ad_pack":
                    ok_ad, rem_ad = can_claim_ad_pack(db); lbl, bc, can_c = ("WATCH AD (FREE)", GREEN, True) if ok_ad else (("DAILY LIMIT" if rem_ad < 0 else f"READY {rem_ad//60}M{rem_ad%60:02d}S"), GRAY, False)
                elif b["id"] == "starter_supply":
                    rem_s = int(max(0.0, 900.0 - (time.time() - float(db.get("last_starter_ts", 0.0)))))
                    lbl, bc, can_c = ("CLAIM FREE CACHE", GREEN, True) if rem_s == 0 else (f"READY {rem_s//60}M{rem_s%60:02d}S", GRAY, False)
                else: lbl, bc = (f"{b['cost_shards']} SHARDS", CYAN) if b["cost_shards"] > 0 else (f"{b['cost_gems']} CORES", GOLD)
                draw_aaa_btn(canvas, btn, lbl, fonts["ui_bold"], bc, pressed=bool(can_c and ppos and btn.collidepoint(*ppos)))
                if can_c: actions.append((btn, ("bundle", b), sv.rect))
            fd = get_flash_deal(db); f_card, g_card = pygame.Rect(52, int(622 - sv.scroll_y), 576, 178), pygame.Rect(646, int(622 - sv.scroll_y), 576, 178)
            for crd, cc, tt, dd in ((f_card, ORANGE, fd["title"], fd["desc"]), (g_card, GREEN, "GIFT / PROMO CODE", "TRY: VORTEX17, STELLAR100, OVERDRIVE")):
                draw_aaa_card(canvas, crd, cc, True, 14, 210); canvas.blit(fit_surf(tt, fonts["h2"], cc, 530), (crd.x + 22, crd.y + 16)); canvas.blit(fit_surf(dd, fonts["small"], WHITE, 530), (crd.x + 22, crd.y + 56))
            fb, gb = pygame.Rect(f_card.x + 22, f_card.bottom - 62, 320, 46), pygame.Rect(g_card.x + 22, g_card.bottom - 62, 320, 46)
            draw_aaa_btn(canvas, fb, "CLAIMED TODAY" if fd["bought"] else f"BUY ({fd['cost']} {'CORES' if fd['curr'] == 'gems' else 'SHARDS'})", fonts["ui_bold"], GRAY if fd["bought"] else ORANGE)
            draw_aaa_btn(canvas, gb, "ENTER CODE >", fonts["ui_bold"], GREEN, (16, 54, 42))
            if not fd["bought"]: actions.append((fb, ("flash", None), sv.rect))
            actions.append((gb, ("redeem_open", None), sv.rect)); canvas.set_clip(None); sv.draw_scrollbar(canvas, GOLD)

        elif active_tab == "SKINS & FX":
            draw_aaa_card(canvas, pb, CYAN, True, 14, 205)
            eq_sk, eq_tr, eq_kf = db.get("equipped_skin", "default"), db.get("equipped_trail", "default"), db.get("equipped_kill_fx", "default")
            s_key = ship_keys[prev_idx]; sx_c = int(pb.centerx + fx_slide)
            if ped_sm: canvas.blit(ped_sm, ped_sm.get_rect(center=(sx_c, pb.y + 242)).topleft)
            rot_p = get_hero_rot(get_tinted_ship_pack(ships, s_key, eq_sk)[0], math.sin(pulse * 0.7) * 12.0, 1.08)
            canvas.blit(rot_p, rot_p.get_rect(center=(sx_c, int(pb.y + 178 + math.sin(pulse * 1.4) * 4))).topleft)
            draw_aaa_btn(canvas, prv_sh_r, "<", fonts["h2"], CYAN); draw_aaa_btn(canvas, nxt_sh_r, ">", fonts["h2"], CYAN)
            sn = fit_surf(SHIP_CONFIG.get(s_key, {}).get("name", s_key).upper(), fonts["h2"], GOLD, pb.width - 28); canvas.blit(sn, (pb.centerx - sn.get_width() // 2, pb.y + 16))
            for lbl_t, col_t, yy in ((f"SKIN: {SKINS_CONFIG.get(eq_sk, {}).get('name', '')}", YELLOW, 344), (f"TRAIL: {TRAILS_CONFIG.get(eq_tr, {}).get('name', '')}", GREEN, 380), (f"KILL FX: {KILL_FX_CONFIG.get(eq_kf, {}).get('name', '')}", MAGENTA, 416), ("< SWIPE TO SWAP PREVIEW SHIP >", CYAN, 460)):
                ts = fit_surf(lbl_t, fonts["small"], col_t, pb.width - 28); canvas.blit(ts, (pb.centerx - ts.get_width() // 2, pb.y + yy))
            for pr, cname in fx_pills:
                draw_aaa_btn(canvas, pr, cname, fonts["small"], GOLD if fx_cat == cname else GRAY, (28, 44, 78) if fx_cat == cname else PANEL_BG)
            groups = [("CHROMA HULL SKINS", GOLD, SKINS_CONFIG, "unlocked_skins", eq_sk, "skin", "SKINS"), ("THRUSTER TRAILS", CYAN, TRAILS_CONFIG, "unlocked_trails", eq_tr, "trail", "TRAILS"), ("KILL EXPLOSION FX", MAGENTA, KILL_FX_CONFIG, "unlocked_kill_fx", eq_kf, "kill_fx", "KILL FX")]
            vis_g = [g for g in groups if fx_cat in ("ALL", g[6])]
            skin_sv.set_content_height(sum(46 + len(g[2]) * 58 for g in vis_g)); canvas.set_clip(skin_sv.rect); yc = int(212 - skin_sv.scroll_y)
            for sec_t, sec_c, cfg, ul_k, eq_v, kind, _ in vis_g:
                canvas.blit(fonts["ui_bold"].render(sec_t, True, sec_c), (460, yc)); yc += 32
                for iid, info in cfg.items():
                    row, unl, eq = pygame.Rect(460, yc, 756, 50), iid in db.get(ul_k, ["default"]), (eq_v == iid)
                    draw_aaa_btn(canvas, row, "", fonts["hud"], sec_c if eq else GRAY, (22, 36, 66) if eq else PANEL_BG, bg_alpha=225 if eq else 190)
                    dot = info.get("tint") or info.get("color"); dot = (CYAN, GREEN, YELLOW, MAGENTA)[int(pulse * 2) % 4] if dot == "rainbow" else (dot or CYAN)
                    pygame.draw.circle(canvas, dot, (row.x + 24, row.centery), 10); canvas.blit(fit_surf(info["name"], fonts["hud"], WHITE, row.width - 250), (row.x + 46, row.centery - 11))
                    act_b = pygame.Rect(row.right - 186, row.y + 5, 176, 40)
                    draw_aaa_btn(canvas, act_b, "EQUIPPED" if eq else ("EQUIP" if unl else f"{info['cost']} {'CORES' if info['currency'] == 'gems' else 'SH'}"), fonts["small"], sec_c if eq else CYAN)
                    actions.append((row if unl else act_b, (kind, iid), skin_sv.rect)); yc += 58
                yc += 10
            canvas.set_clip(None); skin_sv.draw_scrollbar(canvas, MAGENTA)

        elif active_tab == "LUCK ROYALE":
            cx_w, cy_w, wr = 260, 390, 152; pygame.draw.circle(canvas, (14, 22, 42), (cx_w, cy_w), wr + 12); pygame.draw.circle(canvas, GOLD, (cx_w, cy_w), wr + 12, 3)
            for s_i, sc in enumerate((CYAN, MAGENTA, GOLD, GREEN, PURPLE, ORANGE, RED, YELLOW)):
                a1 = wheel_ang + s_i * (math.pi / 4.0); pygame.draw.line(canvas, sc, (cx_w, cy_w), (int(cx_w + math.cos(a1) * wr), int(cy_w + math.sin(a1) * wr)), 3)
                px_w, py_w = int(cx_w + math.cos(a1 + math.pi / 8.0) * (wr * 0.66)), int(cy_w + math.sin(a1 + math.pi / 8.0) * (wr * 0.66))
                if wheel_icons[s_i]: canvas.blit(wheel_icons[s_i], (px_w - 15, py_w - 15))
            if cyb_84: canvas.blit(cyb_84, cyb_84.get_rect(center=(cx_w, cy_w)).topleft)
            pygame.draw.polygon(canvas, RED, [(cx_w, cy_w - wr - 16), (cx_w - 14, cy_w - wr - 34), (cx_w + 14, cy_w - wr - 34)])
            pity = int(db.get("spin_pity", 0)); pt = fit_surf(f"MYTHIC PITY: {pity} / 10", fonts["ui_bold"], GOLD, 320); canvas.blit(pt, (cx_w - pt.get_width() // 2, 168))
            pygame.draw.rect(canvas, (22, 34, 58), (cx_w - 140, 198, 280, 12), border_radius=6); pygame.draw.rect(canvas, MAGENTA, (cx_w - 140, 198, max(8, int(280 * (pity / 10.0))), 12), border_radius=6)
            ok_fs, rem_fs = can_claim_free_spin(db); ok_fc, rem_fc = can_claim_free_crate(db)
            for i, (oid, ot, od, ob, oc, en, ic) in enumerate((("free_spin", "DAILY FREE SPIN (WATCH AD)", "Spin Cyber Wheel for FREE!", "SPIN FREE" if ok_fs else f"READY {rem_fs//60}M{rem_fs%60:02d}S", CYAN, ok_fs, cyb_64), ("cyber_spin", "CYBER ROYALE SPIN (15 CORES)", "24% Mythic Ship / Skin / Jackpot!", "SPIN x1 (15 CORES)", MAGENTA, True, cyb_64), ("recon", "RECON SUPPLY CRATE", CRATES_CONFIG["standard"]["desc"], f"OPEN ({CRATES_CONFIG['standard']['cost']} SHARDS)", YELLOW, True, rec_64), ("free_crate", "AD RECON CRATE", "Bonus Sponsored Recon Crate!", "OPEN FREE" if ok_fc else f"READY {rem_fc//60}M{rem_fc%60:02d}S", GREEN, ok_fc, rec_64))):
                bx = pygame.Rect(468, 166 + i * 108, 760, 92); draw_aaa_card(canvas, bx, oc, True, 12, 210)
                if ic: canvas.blit(ic, ic.get_rect(center=(bx.x + 48, bx.centery)).topleft)
                tx_o = bx.x + (88 if ic else 20); canvas.blit(fit_surf(ot, fonts["ui_bold"], oc, 410), (tx_o, bx.y + 14)); canvas.blit(fit_surf(od, fonts["small"], WHITE, 410), (tx_o, bx.y + 48))
                btn = pygame.Rect(bx.right - 230, bx.centery - 24, 212, 48); draw_aaa_btn(canvas, btn, ob, fonts["small"], oc if en else GRAY)
                if en and spin_vel == 0.0: actions.append((btn, ("royale", oid), None))
            if crate_banner:
                bt, bi, bc = crate_banner; br = pygame.Rect(468, 600, 760, 56); draw_aaa_card(canvas, br, bc, True, 12, 235)
                bs = fit_surf(f"REWARD: {bt} -> {bi}", fonts["ui_bold"], bc, 710); canvas.blit(bs, (br.centerx - bs.get_width() // 2, br.centery - bs.get_height() // 2))

        elif active_tab == "PASS & DAILY":
            sv.scroll_y = 0.0; sv.set_content_height(sv.rect.height); y0 = 162
            can_claim, next_day, rewards = get_daily_login_status(db); canvas.blit(fonts["h2"].render("7-DAY DAILY CHECK-IN", True, GREEN), (52, y0))
            for idx, (rk_d, _, rlbl) in enumerate(rewards):
                dn = idx + 1; cur, is_7 = (dn == next_day), (dn == 7)
                dr = pygame.Rect(52 + (idx % 3) * 244, y0 + 38 + (idx // 3) * 96, 232, 86) if not is_7 else pygame.Rect(784, y0 + 38, 434, 182)
                col_d = GOLD if is_7 else (GREEN if (cur and can_claim) else (CYAN if (dn < next_day or not can_claim) else GRAY))
                draw_aaa_card(canvas, dr, col_d, cur or is_7, 12, 220)
                if is_7:
                    if mega_ic: canvas.blit(mega_ic, (dr.x + 22, dr.centery - 42))
                    canvas.blit(fonts["h2"].render("DAY 7 MEGA PACK", True, GOLD), (dr.x + 124, dr.y + 34)); canvas.blit(fit_surf(rlbl + " JACKPOT!", fonts["ui_bold"], CYAN, 290), (dr.x + 124, dr.y + 78))
                else:
                    dic = co_34 if rk_d == "gems" else (st_34 if rk_d == "skin" else sh_34)
                    if dic: canvas.blit(dic, (dr.x + 12, dr.centery - 17))
                    canvas.blit(fonts["ui_bold"].render(f"DAY {dn}", True, WHITE), (dr.x + 56, dr.y + 14)); canvas.blit(fit_surf(rlbl, fonts["small"], CYAN, dr.width - 66), (dr.x + 56, dr.y + 44))
            cdl = pygame.Rect(52, y0 + 230, 360, 46); draw_aaa_btn(canvas, cdl, f"CLAIM DAY {next_day}" if can_claim else "CHECK-IN DONE", fonts["ui_bold"], GREEN if can_claim else GRAY, (16, 54, 42) if can_claim else PANEL_BG)
            if can_claim: actions.append((cdl, ("daily_login", None), None))
            pxp, pt_list = db.get("pilot_pass_xp", 0), get_pilot_pass_tiers(db)
            pass_sv.set_content_size(len(pt_list) * 196 - 12)
            pass_sv.scroll_y, _ = clamp_pass_scroll(pass_sv.scroll_y, pass_sv.rect.width, len(pt_list))
            canvas.blit(fit_surf(f"PILOT PASS TIERS 1-{PILOT_PASS_MAX_TIER} (XP: {pxp})", fonts["h2"], GOLD, WIDTH - 280), (52, 450))
            draw_aaa_btn(canvas, pass_prev_r, "<", fonts["ui_bold"], CYAN if pass_sv.scroll_y > 2 else GRAY)
            draw_aaa_btn(canvas, pass_next_r, ">", fonts["ui_bold"], CYAN if pass_sv.scroll_y < pass_sv.max_scroll - 2 else GRAY)
            canvas.set_clip(pass_sv.rect)
            for td in pt_list:
                tier = td["tier"]
                tr = pygame.Rect(int(pass_sv.rect.x + (tier - 1) * 196 - pass_sv.scroll_y), pass_sv.rect.y, 184, 162)
                if tr.right < pass_sv.rect.x or tr.x > pass_sv.rect.right: continue
                unl, is_cl, col_t = td["unlocked"], td["claimed"], (GOLD if td["milestone"] else CYAN)
                draw_aaa_card(canvas, tr, col_t if unl else GRAY, unl or td["milestone"], 12, 215 if unl else 185)
                t1 = fonts["ui_bold"].render(f"TIER {tier}", True, GOLD if td["milestone"] else WHITE)
                t2 = fonts["hud"].render(f"{td['req_xp']} XP", True, GRAY)
                t3 = fit_surf(td["reward_txt"], fonts["small"], GOLD if td["milestone"] else CYAN, 164)
                canvas.blit(t1, (tr.centerx - t1.get_width() // 2, tr.y + 12)); canvas.blit(t2, (tr.centerx - t2.get_width() // 2, tr.y + 42)); canvas.blit(t3, (tr.centerx - t3.get_width() // 2, tr.y + 74))
                cb = pygame.Rect(tr.x + 14, tr.bottom - 46, tr.width - 28, 36)
                draw_aaa_btn(canvas, cb, "CLAIMED" if is_cl else ("CLAIM" if unl else "LOCKED"), fonts["small"], GREEN if (unl and not is_cl) else GRAY)
                if unl and not is_cl: actions.append((cb, ("pass_tier", tier), pass_sv.rect))
            canvas.set_clip(None); pass_sv.draw_scrollbar(canvas, GOLD)

        if status_msg:
            sm = fit_surf(status_msg, fonts["ui_bold"], status_col, WIDTH - 140); pill = pygame.Rect(WIDTH // 2 - sm.get_width() // 2 - 22, HEIGHT - 46, sm.get_width() + 44, 38)
            draw_glass_panel(canvas, pill, status_col, 235, 10); canvas.blit(sm, (pill.centerx - sm.get_width() // 2, pill.centery - sm.get_height() // 2))
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx, [pass_sv] if active_tab == "PASS & DAILY" else [active_sv])
        if tracker.down_pos is None: swipe_lock = False
        elif active_tab == "SKINS & FX" and not swipe_lock and pb.collidepoint(*tracker.down_pos) and tracker.cur_pos and abs(tracker.cur_pos[0] - tracker.down_pos[0]) > 48.0:
            prev_idx = (prev_idx + (-1 if tracker.swipe_dx > 0 else 1)) % len(ship_keys); fx_slide = -90.0 if tracker.swipe_dx > 0 else 90.0; swipe_lock = True; sfx.play("click")
        if quit_req: return QUIT_TOKEN
        if back_req and spin_vel == 0.0: sfx.play("click"); return None
        if tap and spin_vel == 0.0:
            if hit_tap(back_r, tap): sfx.play("click"); return None
            if active_tab == "SKINS & FX" and hit_tap(prv_sh_r, tap): prev_idx = (prev_idx - 1) % len(ship_keys); fx_slide = -90.0; sfx.play("click"); continue
            if active_tab == "SKINS & FX" and hit_tap(nxt_sh_r, tap): prev_idx = (prev_idx + 1) % len(ship_keys); fx_slide = 90.0; sfx.play("click"); continue
            if active_tab == "PASS & DAILY":
                if hit_tap(pass_prev_r, tap): pass_sv.scroll_y, _ = clamp_pass_scroll(pass_sv.scroll_y - 588, pass_sv.rect.width); sfx.play("click"); continue
                if hit_tap(pass_next_r, tap): pass_sv.scroll_y, _ = clamp_pass_scroll(pass_sv.scroll_y + 588, pass_sv.rect.width); sfx.play("click"); continue
            if active_tab == "SKINS & FX":
                for pr, cname in fx_pills:
                    if hit_tap(pr, tap): fx_cat = cname; skin_sv.scroll_y = 0.0; sfx.play("click"); break
            for tr, tname in zip(tab_rects, tabs):
                if hit_tap(tr, tap): active_tab, status_msg = tname, ""; sv.scroll_y = skin_sv.scroll_y = 0.0; sfx.play("click"); break
            for rect, (ak, pl), cr in actions:
                if hit_tap(rect, tap, slop=6, clip_rect=cr):
                    if ak == "bundle":
                        if pl["ad_required"]:
                            ok_ad_now, _ = can_claim_ad_pack(db)
                            if not ok_ad_now:
                                status_msg, status_col = "AD PACK ON COOLDOWN", RED; sfx.play("error"); break
                            res = [False]; ok = ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, pl["desc"], on_reward=lambda: res.__setitem__(0, purchase_store_bundle(db, pl["id"])[0]))
                            if getattr(ad_mgr, "last_status", "") == "QUIT": return QUIT_TOKEN
                            status_msg, status_col = ("REWARD CLAIMED!", GREEN) if (ok and res[0]) else ("AD UNAVAILABLE", RED)
                        else: ok, status_msg = purchase_store_bundle(db, pl["id"]); status_col = GREEN if ok else RED; sfx.play("upgrade" if ok else "error")
                    elif ak == "flash": ok, status_msg = buy_flash_deal(db); status_col = GREEN if ok else RED; sfx.play("achievement" if ok else "error")
                    elif ak == "redeem_open":
                        sfx.play("click")
                        if _redeem_code_modal(screen, canvas, viewport, clock, fonts, sfx, db) == QUIT_TOKEN: return QUIT_TOKEN
                    elif ak in ("skin", "trail", "kill_fx"):
                        ok, status_msg = {"skin": unlock_or_equip_skin, "trail": unlock_or_equip_trail, "kill_fx": unlock_or_equip_kill_fx}[ak](db, pl)
                        status_col = GREEN if ok else RED; sfx.play("upgrade" if ok else "error")
                    elif ak == "royale":
                        def _reveal_spin(bt, bi, bc):
                            nonlocal crate_banner, status_msg, status_col
                            crate_banner = (bt, bi, bc); status_msg, status_col = f"{bt}: {bi}", bc; sfx.play("achievement")
                        def _start_aligned_spin(is_free):
                            nonlocal wheel_ang, spin_vel, spin_cb, status_msg, status_col
                            ok, bt, bi, bc = luck_royale_spin(db, free_ad=is_free)
                            if not ok:
                                status_msg, status_col = bi, RED; sfx.play("error"); return
                            if is_free:
                                db["last_free_spin_ts"] = time.time(); save_db(db)
                            sl_map = {"MYTHIC DROP!": 5, "CHROMA SKIN!": 4, "KILL EFFECT!": 3, "NOVA CORES!": 1, "SHARD JACKPOT!": 0}
                            s_idx = sl_map.get(bt, 2)
                            v_sim, tot_d = 0.65, 0.0
                            while v_sim > 0.02:
                                tot_d += v_sim
                                v_sim *= 0.93
                                if v_sim <= 0.04:
                                    break
                            tgt_a = (-math.pi / 2.0 - (s_idx + 0.5) * (math.pi / 4.0)) % (math.pi * 2)
                            wheel_ang = (tgt_a - tot_d) % (math.pi * 2)
                            spin_vel, spin_cb = 0.65, (lambda bt=bt, bi=bi, bc=bc: _reveal_spin(bt, bi, bc))
                        if pl == "free_spin":
                            if not can_claim_free_spin(db)[0]:
                                status_msg, status_col = "FREE SPIN ON COOLDOWN", RED; sfx.play("error"); break
                            ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, "LUCK ROYALE SPIN", on_reward=lambda: _start_aligned_spin(True))
                            if getattr(ad_mgr, "last_status", "") == "QUIT": return QUIT_TOKEN
                        elif pl == "free_crate":
                            if not can_claim_free_crate(db)[0]:
                                status_msg, status_col = "FREE CRATE ON COOLDOWN", RED; sfx.play("error"); break
                            def _on_fc():
                                nonlocal crate_banner, status_msg, status_col
                                ok, bt, bi, bc = open_supply_crate(db, "standard", free_ad=True)
                                if ok:
                                    mark_free_crate_claimed(db); crate_banner = (bt, bi, bc); status_msg, status_col = f"{bt}: {bi}", bc; sfx.play("achievement")
                                else:
                                    status_msg, status_col = bi, RED; sfx.play("error")
                            ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, "FREE RECON CRATE", on_reward=_on_fc)
                            if getattr(ad_mgr, "last_status", "") == "QUIT": return QUIT_TOKEN
                        elif pl == "cyber_spin":
                            _start_aligned_spin(False)
                        else:
                            ok, bt, bi, bc = open_supply_crate(db, "standard", free_ad=False)
                            if ok: crate_banner = (bt, bi, bc); status_msg, status_col = f"{bt}: {bi}", bc; sfx.play("achievement")
                            else: status_msg, status_col = bi, RED; sfx.play("error")
                    elif ak == "daily_login": ok, status_msg = claim_daily_login(db); status_col = GREEN if ok else RED; sfx.play("achievement" if ok else "error")
                    elif ak == "pass_tier": ok, status_msg = claim_pass_tier(db, pl); status_col = GREEN if ok else RED; sfx.play("achievement" if ok else "error")
                    break
        clock.tick(60)
