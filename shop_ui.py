import math
import time
import pygame
from assets_loader import draw_screen_bg, get_tinted_ship_pack
from config import (
    WIDTH, HEIGHT, PANEL_BG, CYAN, YELLOW, GREEN, MAGENTA, RED, WHITE, GRAY, GOLD, PURPLE, ORANGE,
    SKINS_CONFIG, TRAILS_CONFIG, CRATES_CONFIG, KILL_FX_CONFIG,
)
from lifecycle import QUIT_TOKEN
from monetization import (
    STORE_BUNDLES, purchase_store_bundle, can_claim_free_crate, mark_free_crate_claimed,
    can_claim_free_spin, can_claim_ad_pack, get_ad_manager,
)
from progression import (
    unlock_or_equip_skin, unlock_or_equip_trail, unlock_or_equip_kill_fx, get_flash_deal, buy_flash_deal,
    get_daily_login_status, claim_daily_login, open_supply_crate, luck_royale_spin, claim_pass_tier, redeem_gift_code,
)
from storage import load_settings
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, draw_safe_header, ScrollView, UITapTracker, hit_tap


def _redeem_code_modal(screen, canvas, viewport, clock, fonts, sfx, db):
    code_str, msg, msg_col, tracker = "", "TYPE CODE (E.G. VORTEX17, STELLAR100)", CYAN, UITapTracker()
    snap = canvas.copy()
    dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dim.fill((4, 6, 14, 210))
    snap.blit(dim, (0, 0))
    box = pygame.Rect(WIDTH // 2 - 430, HEIGHT // 2 - 265, 860, 530)
    rows_k = ["1234567890", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"]
    key_btns = []
    for ri, rstr in enumerate(rows_k):
        ox = box.centerx - (len(rstr) * 74) // 2
        for ci, ch in enumerate(rstr):
            key_btns.append((pygame.Rect(ox + ci * 74, box.y + 188 + ri * 62, 66, 52), ch))
    del_r, clr_r = pygame.Rect(box.x + 56, box.bottom - 76, 150, 52), pygame.Rect(box.x + 220, box.bottom - 76, 150, 52)
    go_r, cls_r = pygame.Rect(box.x + 410, box.bottom - 76, 220, 52), pygame.Rect(box.right - 196, box.bottom - 76, 140, 52)
    while True:
        canvas.blit(snap, (0, 0))
        ppos = tracker.pressed_pos()
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
        pygame.draw.rect(canvas, GOLD, box, 2, border_radius=16)
        t1 = fonts["h2"].render("REDEEM GIFT / PROMO CODE", True, GOLD)
        canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 20))
        ib = pygame.Rect(box.x + 120, box.y + 72, box.width - 240, 56)
        pygame.draw.rect(canvas, (10, 16, 30), ib, border_radius=10)
        pygame.draw.rect(canvas, CYAN, ib, 2, border_radius=10)
        cs = fit_surf(code_str or "ENTER CODE...", fonts["h2"], WHITE if code_str else GRAY, ib.width - 24)
        canvas.blit(cs, (ib.centerx - cs.get_width() // 2, ib.centery - cs.get_height() // 2))
        ms = fit_surf(msg, fonts["small"], msg_col, box.width - 60)
        canvas.blit(ms, (box.centerx - ms.get_width() // 2, box.y + 144))
        for kr, ch in key_btns:
            draw_aaa_btn(canvas, kr, ch, fonts["ui_bold"], CYAN, pressed=bool(ppos and kr.collidepoint(*ppos)))
        draw_aaa_btn(canvas, del_r, "DEL", fonts["small"], ORANGE)
        draw_aaa_btn(canvas, clr_r, "CLEAR", fonts["small"], GRAY)
        draw_aaa_btn(canvas, go_r, "REDEEM!", fonts["ui_bold"], GREEN)
        draw_aaa_btn(canvas, cls_r, "CLOSE", fonts["small"], RED)
        viewport.present(screen, canvas)
        q, b, tap = tracker.process(viewport, sfx)
        if q: return QUIT_TOKEN
        if b: return None
        if tap:
            if hit_tap(cls_r, tap): sfx.play("click"); return None
            if hit_tap(del_r, tap): code_str = code_str[:-1]; sfx.play("click")
            elif hit_tap(clr_r, tap): code_str = ""; sfx.play("click")
            elif hit_tap(go_r, tap) and code_str:
                ok, msg = redeem_gift_code(db, code_str)
                msg_col = GREEN if ok else RED
                sfx.play("achievement" if ok else "error")
                if ok: code_str = ""
            else:
                for kr, ch in key_btns:
                    if hit_tap(kr, tap, slop=4) and len(code_str) < 14:
                        code_str += ch; sfx.play("click"); break
        clock.tick(60)


def store_and_pass_screen(screen, canvas, viewport, clock, assets, db, sfx, selected_ship="ship_first.png", start_tab="STORE", settings=None, bg_idx=None):
    fonts, ships, ad_mgr = assets["fonts"], assets["ships"], get_ad_manager()
    ui_icons = assets.get("ui_icons") or {}
    use_bg = int(bg_idx if bg_idx is not None else (settings.get("bg_idx", 0) if settings else load_settings().get("bg_idx", 0)))
    tabs = ["STORE", "SKINS & FX", "LUCK ROYALE", "PASS & DAILY"]
    active_tab = start_tab if start_tab in tabs else ("LUCK ROYALE" if start_tab == "CRATES" else "STORE")
    status_msg, status_col, crate_banner, pulse, wheel_ang, spin_vel, spin_cb = "", CYAN, None, 0.0, 0.0, 0.0, None
    tracker, skin_rot_cache = UITapTracker(), {}
    tab_rects = [pygame.Rect(44 + i * 298, 96, 286, 48) for i in range(4)]
    sv, skin_sv = ScrollView(pygame.Rect(44, 156, WIDTH - 88, HEIGHT - 208)), ScrollView(pygame.Rect(396, 156, 840, HEIGHT - 208))

    while True:
        pulse += 0.08
        if spin_vel > 0.02:
            wheel_ang = (wheel_ang + spin_vel) % (math.pi * 2)
            spin_vel *= 0.93
            if int(wheel_ang * 4) != int((wheel_ang - spin_vel) * 4): sfx.play("click", min_gap=0.05)
            if spin_vel <= 0.04 and spin_cb: spin_vel = 0.0; fn = spin_cb; spin_cb = None; fn()
        draw_screen_bg(canvas, assets, use_bg, dim_alpha=115, use_lobby=True)
        ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, "GALACTIC EXCHANGE", "< BACK", f"SHARDS: {db.get('shards', 0)} | CORES: {db.get('gems', 0)}", YELLOW, ppos)
        for tr, tname in zip(tab_rects, tabs):
            act = (tname == active_tab)
            draw_aaa_btn(canvas, tr, tname, fonts["ui_bold"], GOLD if act else GRAY, (28, 42, 76) if act else PANEL_BG, GOLD if act else WHITE, pressed=bool(ppos and tr.collidepoint(*ppos)))
        actions, active_sv = [], (skin_sv if active_tab == "SKINS & FX" else sv)

        if active_tab == "STORE":
            sv.set_content_height(660)
            canvas.set_clip(sv.rect)
            for i, b in enumerate(STORE_BUNDLES):
                card = pygame.Rect(52 + (i % 2) * 594, int(162 + (i // 2) * 230 - sv.scroll_y), 576, 210)
                pygame.draw.rect(canvas, PANEL_BG, card, border_radius=14)
                pygame.draw.rect(canvas, b["color"], card, 2, border_radius=14)
                ic_k = {"free_ad_pack": "crate_recon", "starter_supply": "icon_shard", "shard_vault": "icon_core", "vip_pass": "ks_hypernova"}.get(b["id"])
                ic_b = ui_icons.get(ic_k)
                if ic_b: canvas.blit(pygame.transform.smoothscale(ic_b, (58, 58)), (card.right - 80, card.bottom - 76))
                ic_k = {"free_ad_pack": "crate_recon", "starter_supply": "icon_shard", "shard_vault": "icon_core", "vip_pass": "ks_hypernova"}.get(b["id"])
                ic_b = ui_icons.get(ic_k)
                if ic_b: canvas.blit(pygame.transform.smoothscale(ic_b, (58, 58)), (card.right - 80, card.bottom - 76))
                canvas.blit(fit_surf(b["title"], fonts["h2"], b["color"], card.width - 44), (card.x + 22, card.y + 18))
                dy = card.y + 60
                for ln in wrap_text(b["desc"], fonts["hud"], card.width - 44, 2):
                    canvas.blit(fit_surf(ln, fonts["hud"], WHITE, card.width - 44), (card.x + 22, dy)); dy += 26
                btn = pygame.Rect(card.x + 22, card.bottom - 66, 320, 48)
                can_c = True
                if b["id"] == "vip_pass" and db.get("vip_pass"): lbl, bc, can_c = "ACTIVE VIP PILOT", GREEN, False
                elif b["id"] == "free_ad_pack":
                    ok_ad, rem_ad = can_claim_ad_pack(db)
                    lbl, bc, can_c = ("WATCH AD (FREE)", GREEN, True) if ok_ad else (("DAILY LIMIT" if rem_ad < 0 else f"READY {rem_ad//60}M{rem_ad%60:02d}S"), GRAY, False)
                elif b["id"] == "starter_supply":
                    rem_s = int(max(0.0, 900.0 - (time.time() - float(db.get("last_starter_ts", 0.0)))))
                    lbl, bc, can_c = ("CLAIM FREE CACHE", GREEN, True) if rem_s == 0 else (f"READY {rem_s//60}M{rem_s%60:02d}S", GRAY, False)
                else:
                    lbl, bc = (f"{b['cost_shards']} SHARDS", CYAN) if b["cost_shards"] > 0 else (f"{b['cost_gems']} CORES", GOLD)
                draw_aaa_btn(canvas, btn, lbl, fonts["ui_bold"], bc, pressed=bool(can_c and ppos and btn.collidepoint(*ppos)))
                if can_c: actions.append((btn, ("bundle", b), sv.rect))
            fd = get_flash_deal(db)
            f_card = pygame.Rect(52, int(622 - sv.scroll_y), 576, 178)
            pygame.draw.rect(canvas, PANEL_BG, f_card, border_radius=14)
            pygame.draw.rect(canvas, ORANGE, f_card, 2, border_radius=14)
            canvas.blit(fit_surf(fd["title"], fonts["h2"], ORANGE, 530), (f_card.x + 22, f_card.y + 16))
            canvas.blit(fit_surf(fd["desc"], fonts["small"], WHITE, 530), (f_card.x + 22, f_card.y + 56))
            fb = pygame.Rect(f_card.x + 22, f_card.bottom - 62, 320, 46)
            draw_aaa_btn(canvas, fb, "CLAIMED TODAY" if fd["bought"] else f"BUY ({fd['cost']} {'CORES' if fd['curr'] == 'gems' else 'SHARDS'})", fonts["ui_bold"], GRAY if fd["bought"] else ORANGE)
            if not fd["bought"]: actions.append((fb, ("flash", None), sv.rect))
            g_card = pygame.Rect(646, int(622 - sv.scroll_y), 576, 178)
            pygame.draw.rect(canvas, PANEL_BG, g_card, border_radius=14)
            pygame.draw.rect(canvas, GREEN, g_card, 2, border_radius=14)
            canvas.blit(fit_surf("GIFT / PROMO CODE", fonts["h2"], GREEN, 530), (g_card.x + 22, g_card.y + 16))
            canvas.blit(fit_surf("TRY: VORTEX17, STELLAR100, OVERDRIVE", fonts["small"], WHITE, 530), (g_card.x + 22, g_card.y + 56))
            gb = pygame.Rect(g_card.x + 22, g_card.bottom - 62, 320, 46)
            draw_aaa_btn(canvas, gb, "ENTER CODE >", fonts["ui_bold"], GREEN)
            actions.append((gb, ("redeem_open", None), sv.rect))
            canvas.set_clip(None)
            sv.draw_scrollbar(canvas, GOLD)

        elif active_tab == "SKINS & FX":
            pb = pygame.Rect(44, 158, 336, 496)
            pygame.draw.rect(canvas, PANEL_BG, pb, border_radius=14)
            pygame.draw.rect(canvas, CYAN, pb, 2, border_radius=14)
            eq_sk, eq_tr, eq_kf = db.get("equipped_skin", "default"), db.get("equipped_trail", "default"), db.get("equipped_kill_fx", "default")
            s_key = selected_ship if selected_ship in ships else next(iter(ships))
            ang_q = int(round((math.sin(pulse * 0.5) * 12) / 4.0) * 4)
            sk_rk = (s_key, eq_sk, ang_q)
            rot_p = skin_rot_cache.get(sk_rk)
            if rot_p is None:
                if len(skin_rot_cache) > 48: skin_rot_cache.clear()
                rot_p = pygame.transform.rotozoom(get_tinted_ship_pack(ships, s_key, eq_sk)[0], ang_q, 1.18)
                skin_rot_cache[sk_rk] = rot_p
            canvas.blit(rot_p, rot_p.get_rect(center=(pb.centerx, pb.y + 170)).topleft)
            for lbl_t, col_t, yy in ((f"SKIN: {SKINS_CONFIG.get(eq_sk, {}).get('name', '')}", YELLOW, 320),
                                     (f"TRAIL: {TRAILS_CONFIG.get(eq_tr, {}).get('name', '')}", GREEN, 356),
                                     (f"KILL FX: {KILL_FX_CONFIG.get(eq_kf, {}).get('name', '')}", MAGENTA, 392)):
                ts = fit_surf(lbl_t, fonts["small"], col_t, pb.width - 28)
                canvas.blit(ts, (pb.centerx - ts.get_width() // 2, pb.y + yy))
            skin_sv.set_content_height(120 + (len(SKINS_CONFIG) + len(TRAILS_CONFIG) + len(KILL_FX_CONFIG)) * 58)
            canvas.set_clip(skin_sv.rect)
            yc = int(162 - skin_sv.scroll_y)
            for sec_t, sec_c, cfg, ul_k, eq_v, kind in (("CHROMA HULL SKINS", GOLD, SKINS_CONFIG, "unlocked_skins", eq_sk, "skin"),
                                                        ("THRUSTER TRAILS", CYAN, TRAILS_CONFIG, "unlocked_trails", eq_tr, "trail"),
                                                        ("KILL EXPLOSION FX", MAGENTA, KILL_FX_CONFIG, "unlocked_kill_fx", eq_kf, "kill_fx")):
                canvas.blit(fonts["ui_bold"].render(sec_t, True, sec_c), (404, yc)); yc += 32
                for iid, info in cfg.items():
                    row = pygame.Rect(404, yc, 814, 50)
                    unl, eq = iid in db.get(ul_k, ["default"]), (eq_v == iid)
                    pygame.draw.rect(canvas, (22, 34, 62) if eq else PANEL_BG, row, border_radius=10)
                    pygame.draw.rect(canvas, sec_c if eq else GRAY, row, 2 if eq else 1, border_radius=10)
                    dot = info.get("tint") or info.get("color")
                    if dot == "rainbow": dot = (CYAN, GREEN, YELLOW, MAGENTA)[int(pulse * 2) % 4]
                    pygame.draw.circle(canvas, dot or CYAN, (row.x + 24, row.centery), 10)
                    canvas.blit(fit_surf(info["name"], fonts["hud"], WHITE, row.width - 250), (row.x + 46, row.centery - 11))
                    bt = "EQUIPPED" if eq else ("EQUIP" if unl else f"{info['cost']} {'CORES' if info['currency'] == 'gems' else 'SH'}")
                    draw_aaa_btn(canvas, pygame.Rect(row.right - 186, row.y + 5, 176, 40), bt, fonts["small"], sec_c if eq else CYAN)
                    actions.append((row, (kind, iid), skin_sv.rect)); yc += 58
                yc += 10
            canvas.set_clip(None)
            skin_sv.draw_scrollbar(canvas, MAGENTA)

        elif active_tab == "LUCK ROYALE":
            sv.set_content_height(480)
            cx_w, cy_w, wr = 260, 385, 152
            pygame.draw.circle(canvas, (14, 22, 42), (cx_w, cy_w), wr + 10)
            pygame.draw.circle(canvas, GOLD, (cx_w, cy_w), wr + 10, 3)
            for s_i, sc in enumerate((CYAN, MAGENTA, GOLD, GREEN, PURPLE, ORANGE, RED, YELLOW)):
                a1 = wheel_ang + s_i * (math.pi / 4.0)
                pygame.draw.line(canvas, sc, (cx_w, cy_w), (int(cx_w + math.cos(a1) * wr), int(cy_w + math.sin(a1) * wr)), 3)
                wk = ("icon_shard", "icon_core", "pu_overdrive", "chip_overclock", "crate_recon", "ks_hypernova", "pu_shield", "pu_nuke")[s_i]
                wim = ui_icons.get(wk)
                px_w, py_w = int(cx_w + math.cos(a1 + math.pi / 8.0) * (wr * 0.66)), int(cy_w + math.sin(a1 + math.pi / 8.0) * (wr * 0.66))
                if wim:
                    ws = pygame.transform.smoothscale(wim, (30, 30))
                    canvas.blit(ws, (px_w - 15, py_w - 15))
                else:
                    pygame.draw.circle(canvas, sc, (px_w, py_w), 12)
            cyb_cr = ui_icons.get("crate_cyber")
            if cyb_cr:
                sm_cr = pygame.transform.smoothscale(cyb_cr, (84, 84))
                canvas.blit(sm_cr, sm_cr.get_rect(center=(cx_w, cy_w)).topleft)
            else:
                pygame.draw.circle(canvas, PANEL_BG, (cx_w, cy_w), 34)
                pygame.draw.circle(canvas, GOLD, (cx_w, cy_w), 34, 3)
            pygame.draw.polygon(canvas, RED, [(cx_w, cy_w - wr - 16), (cx_w - 14, cy_w - wr - 34), (cx_w + 14, cy_w - wr - 34)])
            pity = int(db.get("spin_pity", 0))
            pt = fit_surf(f"MYTHIC PITY: {pity} / 10", fonts["ui_bold"], GOLD, 320)
            canvas.blit(pt, (cx_w - pt.get_width() // 2, 168))
            pygame.draw.rect(canvas, (22, 34, 58), (cx_w - 140, 198, 280, 12), border_radius=6)
            pygame.draw.rect(canvas, MAGENTA, (cx_w - 140, 198, max(8, int(280 * (pity / 10.0))), 12), border_radius=6)
            ok_fs, rem_fs = can_claim_free_spin(db)
            ok_fc, rem_fc = can_claim_free_crate(db)
            for i, (oid, ot, od, ob, oc, en, cr_k) in enumerate((
                ("free_spin", "DAILY FREE SPIN (WATCH AD)", "Spin Cyber Wheel for FREE!", "SPIN FREE" if ok_fs else f"READY {rem_fs//60}M{rem_fs%60:02d}S", CYAN, ok_fs, "crate_cyber"),
                ("cyber_spin", "CYBER ROYALE SPIN (15 CORES)", "24% Mythic Ship / Skin / Jackpot!", "SPIN x1 (15 CORES)", MAGENTA, True, "crate_cyber"),
                ("recon", "RECON SUPPLY CRATE", CRATES_CONFIG["standard"]["desc"], f"OPEN ({CRATES_CONFIG['standard']['cost']} SHARDS)", YELLOW, True, "crate_recon"),
                ("free_crate", "AD RECON CRATE", "Bonus Sponsored Recon Crate!", "OPEN FREE" if ok_fc else f"READY {rem_fc//60}M{rem_fc%60:02d}S", GREEN, ok_fc, "crate_recon"),
            )):
                bx = pygame.Rect(468, 166 + i * 108, 760, 92)
                pygame.draw.rect(canvas, PANEL_BG, bx, border_radius=12)
                pygame.draw.rect(canvas, oc, bx, 2, border_radius=12)
                ic = ui_icons.get(cr_k)
                tx_o = bx.x + (88 if ic else 20)
                if ic:
                    ic_s = pygame.transform.smoothscale(ic, (64, 64))
                    canvas.blit(ic_s, ic_s.get_rect(center=(bx.x + 48, bx.centery)).topleft)
                canvas.blit(fit_surf(ot, fonts["ui_bold"], oc, 410), (tx_o, bx.y + 14))
                canvas.blit(fit_surf(od, fonts["small"], WHITE, 410), (tx_o, bx.y + 48))
                btn = pygame.Rect(bx.right - 230, bx.centery - 24, 212, 48)
                draw_aaa_btn(canvas, btn, ob, fonts["small"], oc if en else GRAY)
                if en and spin_vel == 0.0: actions.append((btn, ("royale", oid), None))
            if crate_banner:
                bt, bi, bc = crate_banner
                br = pygame.Rect(468, 600, 760, 56)
                pygame.draw.rect(canvas, (18, 28, 54), br, border_radius=12); pygame.draw.rect(canvas, bc, br, 3, border_radius=12)
                bs = fit_surf(f"REWARD: {bt} -> {bi}", fonts["ui_bold"], bc, 710)
                canvas.blit(bs, (br.centerx - bs.get_width() // 2, br.centery - bs.get_height() // 2))

        elif active_tab == "PASS & DAILY":
            sv.set_content_height(550); canvas.set_clip(sv.rect); y0 = int(162 - sv.scroll_y)
            can_claim, next_day, rewards = get_daily_login_status(db)
            canvas.blit(fonts["h2"].render("7-DAY DAILY CHECK-IN", True, GREEN), (52, y0))
            for idx, (_, _, rlbl) in enumerate(rewards):
                dn = idx + 1; dr = pygame.Rect(52 + idx * 168, y0 + 38, 156, 130); cur = (dn == next_day)
                pygame.draw.rect(canvas, (22, 36, 62) if (cur and can_claim) else PANEL_BG, dr, border_radius=10)
                pygame.draw.rect(canvas, GREEN if (cur and can_claim) else (CYAN if (dn < next_day or not can_claim) else GRAY), dr, 2 if cur else 1, border_radius=10)
                dt, rt = fonts["ui_bold"].render(f"DAY {dn}", True, GOLD if dn == 7 else WHITE), fit_surf(rlbl, fonts["tiny"], CYAN, dr.width - 14)
                canvas.blit(dt, (dr.centerx - dt.get_width() // 2, dr.y + 16)); canvas.blit(rt, (dr.centerx - rt.get_width() // 2, dr.y + 58))
            cdl = pygame.Rect(52, y0 + 182, 360, 48)
            draw_aaa_btn(canvas, cdl, f"CLAIM DAY {next_day}" if can_claim else "CHECK-IN DONE", fonts["ui_bold"], GREEN if can_claim else GRAY)
            if can_claim: actions.append((cdl, ("daily_login", None), sv.rect))
            pxp, cl_t = db.get("pilot_pass_xp", 0), db.get("claimed_pass_tiers", [])
            canvas.blit(fit_surf(f"PILOT PASS (XP: {pxp})", fonts["h2"], GOLD, WIDTH - 120), (52, y0 + 248))
            for tier in range(1, 7):
                tr = pygame.Rect(52 + (tier - 1) * 196, y0 + 290, 184, 170); unl, is_cl = pxp >= tier * 300, tier in cl_t
                pygame.draw.rect(canvas, PANEL_BG, tr, border_radius=10); pygame.draw.rect(canvas, GOLD if unl else GRAY, tr, 2 if unl else 1, border_radius=10)
                t1, t2, t3 = fonts["ui_bold"].render(f"TIER {tier}", True, GOLD), fonts["hud"].render(f"{tier*300} XP", True, GRAY), fit_surf("+15 CORES" if tier % 5 == 0 else f"+{120+tier*20} SH", fonts["small"], CYAN, 160)
                canvas.blit(t1, (tr.centerx - t1.get_width() // 2, tr.y + 14)); canvas.blit(t2, (tr.centerx - t2.get_width() // 2, tr.y + 44)); canvas.blit(t3, (tr.centerx - t3.get_width() // 2, tr.y + 78))
                cb = pygame.Rect(tr.x + 14, tr.bottom - 48, tr.width - 28, 36)
                draw_aaa_btn(canvas, cb, "CLAIMED" if is_cl else ("CLAIM" if unl else "LOCKED"), fonts["small"], GREEN if (unl and not is_cl) else GRAY)
                if unl and not is_cl: actions.append((cb, ("pass_tier", tier), sv.rect))
            canvas.set_clip(None); sv.draw_scrollbar(canvas, GOLD)

        if status_msg:
            sm = fit_surf(status_msg, fonts["ui_bold"], status_col, WIDTH - 140)
            pill = pygame.Rect(WIDTH // 2 - sm.get_width() // 2 - 22, HEIGHT - 46, sm.get_width() + 44, 38)
            pygame.draw.rect(canvas, (10, 16, 32), pill, border_radius=10); pygame.draw.rect(canvas, status_col, pill, 2, border_radius=10)
            canvas.blit(sm, (pill.centerx - sm.get_width() // 2, pill.centery - sm.get_height() // 2))
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx, [active_sv])
        if quit_req: return QUIT_TOKEN
        if back_req: sfx.play("click"); return None
        if tap:
            if hit_tap(back_r, tap): sfx.play("click"); return None
            for tr, tname in zip(tab_rects, tabs):
                if hit_tap(tr, tap): active_tab, status_msg = tname, ""; sv.scroll_y = skin_sv.scroll_y = 0.0; sfx.play("click"); break
            for rect, (ak, pl), cr in actions:
                if hit_tap(rect, tap, slop=6, clip_rect=cr):
                    if ak == "bundle":
                        if pl["ad_required"]:
                            res = [False]
                            ok = ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, pl["desc"], on_reward=lambda: res.__setitem__(0, purchase_store_bundle(db, pl["id"])[0]))
                            if getattr(ad_mgr, "last_status", "") == "QUIT": return QUIT_TOKEN
                            status_msg, status_col = ("REWARD CLAIMED!", GREEN) if (ok and res[0]) else ("AD UNAVAILABLE", RED)
                        else: ok, status_msg = purchase_store_bundle(db, pl["id"]); status_col = GREEN if ok else RED; sfx.play("upgrade" if ok else "error")
                    elif ak == "flash": ok, status_msg = buy_flash_deal(db); status_col = GREEN if ok else RED; sfx.play("achievement" if ok else "error")
                    elif ak == "redeem_open":
                        sfx.play("click")
                        if _redeem_code_modal(screen, canvas, viewport, clock, fonts, sfx, db) == QUIT_TOKEN: return QUIT_TOKEN
                    elif ak in ("skin", "trail", "kill_fx"):
                        fn = {"skin": unlock_or_equip_skin, "trail": unlock_or_equip_trail, "kill_fx": unlock_or_equip_kill_fx}[ak]
                        ok, status_msg = fn(db, pl); status_col = GREEN if ok else RED; sfx.play("upgrade" if ok else "error")
                    elif ak == "royale":
                        def _finish_spin(mode_sp):
                            nonlocal crate_banner, status_msg, status_col
                            ok, bt, bi, bc = luck_royale_spin(db, free_ad=(mode_sp == "free_spin")) if "spin" in mode_sp else open_supply_crate(db, "standard", free_ad=(mode_sp == "free_crate"))
                            if mode_sp == "free_crate" and ok: mark_free_crate_claimed(db)
                            if ok: crate_banner = (bt, bi, bc); status_msg, status_col = f"{bt}: {bi}", bc; sfx.play("achievement")
                            else: status_msg, status_col = bi, RED; sfx.play("error")
                        if pl in ("free_spin", "free_crate"):
                            ok = ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, "LUCK ROYALE SPIN", on_reward=lambda m=pl: _finish_spin(m))
                            if getattr(ad_mgr, "last_status", "") == "QUIT": return QUIT_TOKEN
                        elif pl == "cyber_spin":
                            if db.get("gems", 0) < 15: status_msg, status_col = "NEED 15 NOVA CORES", RED; sfx.play("error")
                            else: spin_vel, spin_cb = 0.65, (lambda: _finish_spin("cyber_spin"))
                        else: _finish_spin("recon")
                    elif ak == "daily_login": ok, status_msg = claim_daily_login(db); status_col = GREEN if ok else RED; sfx.play("achievement" if ok else "error")
                    elif ak == "pass_tier": ok, status_msg = claim_pass_tier(db, pl); status_col = GREEN if ok else RED; sfx.play("achievement" if ok else "error")
                    break
        clock.tick(60)
