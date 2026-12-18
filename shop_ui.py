import math
import time
import pygame
from assets_loader import draw_screen_bg, get_tinted_ship_pack
from config import (
    WIDTH, HEIGHT, PANEL_BG, CYAN, YELLOW, GREEN,
    MAGENTA, RED, WHITE, GRAY, GOLD,
    SKINS_CONFIG, TRAILS_CONFIG, CRATES_CONFIG,
)
from lifecycle import QUIT_TOKEN
from monetization import (
    STORE_BUNDLES, purchase_store_bundle,
    can_claim_free_crate, mark_free_crate_claimed,
    can_claim_ad_pack, get_ad_manager,
)
from progression import (
    unlock_or_equip_skin, unlock_or_equip_trail,
    get_daily_login_status, claim_daily_login,
    open_supply_crate, claim_pass_tier,
)
from storage import load_settings
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, draw_safe_header, ScrollView, UITapTracker, hit_tap


def _resolve_bg_idx(settings=None, bg_idx=None):
    if bg_idx is not None:
        return int(bg_idx)
    if settings is not None:
        return int(settings.get("bg_idx", 0))
    try:
        return int(load_settings().get("bg_idx", 0))
    except Exception:
        return 0


def store_and_pass_screen(screen, canvas, viewport, clock, assets, db, sfx, selected_ship="ship_first.png", start_tab="STORE", settings=None, bg_idx=None):
    fonts, ships, ad_mgr = assets["fonts"], assets["ships"], get_ad_manager()
    use_bg = _resolve_bg_idx(settings, bg_idx)
    tabs = ["STORE", "SKINS & TRAILS", "CRATES", "PASS & DAILY"]
    active_tab = start_tab if start_tab in tabs else "STORE"
    status_msg, status_col, crate_banner, pulse = "", CYAN, None, 0.0
    tracker = UITapTracker()
    tab_rects = [pygame.Rect(44 + i * 298, 96, 286, 48) for i in range(4)]
    sv = ScrollView(pygame.Rect(44, 156, WIDTH - 88, HEIGHT - 208))
    skin_sv = ScrollView(pygame.Rect(396, 156, 840, HEIGHT - 208))

    while True:
        pulse += 0.08
        draw_screen_bg(canvas, assets, use_bg, dim_alpha=125)
        ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, "GALACTIC EXCHANGE", "< BACK", f"SHARDS: {db.get('shards', 0)}  |  CORES: {db.get('gems', 0)}", YELLOW, ppos)
        for tr, tname in zip(tab_rects, tabs):
            act = (tname == active_tab)
            draw_aaa_btn(canvas, tr, tname, fonts["ui_bold"], GOLD if act else GRAY, (28, 42, 76) if act else PANEL_BG, GOLD if act else WHITE, pressed=bool(ppos and tr.collidepoint(*ppos)))

        click_actions = []
        active_sv = skin_sv if active_tab == "SKINS & TRAILS" else sv

        if active_tab == "STORE":
            sv.set_content_height(((len(STORE_BUNDLES) + 1) // 2) * 234 + 12)
            canvas.set_clip(sv.rect)
            for i, b in enumerate(STORE_BUNDLES):
                c, r = i % 2, i // 2
                card = pygame.Rect(52 + c * 594, int(162 + r * 234 - sv.scroll_y), 576, 214)
                pygame.draw.rect(canvas, PANEL_BG, card, border_radius=14)
                pygame.draw.rect(canvas, b["color"], card, width=2, border_radius=14)
                canvas.blit(fit_surf(b["title"], fonts["h2"], b["color"], card.width - 44), (card.x + 22, card.y + 18))
                dy = card.y + 62
                for ln in wrap_text(b["desc"], fonts["hud"], card.width - 44, max_lines=2):
                    canvas.blit(fit_surf(ln, fonts["hud"], WHITE, card.width - 44), (card.x + 22, dy))
                    dy += 28
                btn = pygame.Rect(card.x + 22, card.bottom - 68, 320, 50)
                can_click = True
                if b["id"] == "vip_pass" and db.get("vip_pass", False):
                    lbl, bc, can_click = "ACTIVE VIP PILOT", GREEN, False
                elif b["id"] == "free_ad_pack":
                    ok_ad, rem_ad = can_claim_ad_pack(db)
                    lbl, bc = ("WATCH AD (FREE)", GREEN) if ok_ad else (("DAILY LIMIT (8/8)" if rem_ad < 0 else f"READY IN {rem_ad // 60}M {rem_ad % 60:02d}S"), GRAY)
                    can_click = ok_ad
                elif b["id"] == "starter_supply":
                    rem_st = int(max(0.0, 900.0 - (time.time() - float(db.get("last_starter_ts", 0.0)))))
                    lbl, bc = ("CLAIM FREE CACHE", GREEN) if rem_st == 0 else (f"READY IN {rem_st // 60}M {rem_st % 60:02d}S", GRAY)
                    can_click = (rem_st == 0)
                elif b["cost_shards"] > 0:
                    lbl, bc = f"{b['cost_shards']} SHARDS", CYAN
                else:
                    lbl, bc = f"{b['cost_gems']} NOVA CORES", GOLD
                draw_aaa_btn(canvas, btn, lbl, fonts["ui_bold"], bc, pressed=bool(can_click and ppos and btn.collidepoint(*ppos)))
                if can_click:
                    click_actions.append((btn, ("bundle", b), sv.rect))
            canvas.set_clip(None)
            sv.draw_scrollbar(canvas, GOLD)

        elif active_tab == "SKINS & TRAILS":
            prev_box = pygame.Rect(44, 158, 336, 496)
            pygame.draw.rect(canvas, PANEL_BG, prev_box, border_radius=14)
            pygame.draw.rect(canvas, CYAN, prev_box, width=2, border_radius=14)
            pt = fit_surf("HULL PREVIEW", fonts["h2"], CYAN, prev_box.width - 28)
            canvas.blit(pt, (prev_box.centerx - pt.get_width() // 2, prev_box.y + 18))
            eq_skin, eq_trail = db.get("equipped_skin", "default"), db.get("equipped_trail", "default")
            s_key = selected_ship if selected_ship in ships else next(iter(ships))
            pack = get_tinted_ship_pack(ships, s_key, eq_skin)
            rot_p = pygame.transform.rotozoom(pack[0], math.sin(pulse * 0.5) * 14, 1.2)
            canvas.blit(rot_p, rot_p.get_rect(center=(prev_box.centerx, prev_box.y + 195)).topleft)
            tr_col = TRAILS_CONFIG.get(eq_trail, {}).get("color")
            if tr_col == "rainbow":
                tr_col = (CYAN, GREEN, YELLOW, MAGENTA)[int(pulse * 2) % 4]
            pygame.draw.circle(canvas, tr_col if tr_col else CYAN, (prev_box.centerx, prev_box.y + 300), 15 + int(math.sin(pulse * 2) * 3))
            s_lbl = fit_surf(f"SKIN: {SKINS_CONFIG.get(eq_skin, {}).get('name', 'STANDARD')}", fonts["small"], YELLOW, prev_box.width - 28)
            t_lbl = fit_surf(f"TRAIL: {TRAILS_CONFIG.get(eq_trail, {}).get('name', 'PLASMA')}", fonts["small"], GREEN, prev_box.width - 28)
            canvas.blit(s_lbl, (prev_box.centerx - s_lbl.get_width() // 2, prev_box.y + 368))
            canvas.blit(t_lbl, (prev_box.centerx - t_lbl.get_width() // 2, prev_box.y + 408))

            total_h = 84 + (len(SKINS_CONFIG) + len(TRAILS_CONFIG)) * 60
            skin_sv.set_content_height(total_h)
            canvas.set_clip(skin_sv.rect)
            yc = int(162 - skin_sv.scroll_y)
            canvas.blit(fonts["ui_bold"].render("CHROMA HULL SKINS", True, GOLD), (404, yc))
            yc += 34
            for sid, sinfo in SKINS_CONFIG.items():
                row = pygame.Rect(404, yc, 814, 52)
                unl, eq = sid in db.get("unlocked_skins", ["default"]), (eq_skin == sid)
                pygame.draw.rect(canvas, (22, 34, 62) if eq else PANEL_BG, row, border_radius=10)
                pygame.draw.rect(canvas, GREEN if eq else GRAY, row, width=2 if eq else 1, border_radius=10)
                pygame.draw.circle(canvas, sinfo.get("tint") or CYAN, (row.x + 26, row.centery), 11)
                canvas.blit(fit_surf(sinfo["name"], fonts["hud"], WHITE, row.width - 260), (row.x + 50, row.centery - 11))
                b_txt = "EQUIPPED" if eq else ("EQUIP" if unl else f"{sinfo['cost']} {'CORES' if sinfo['currency'] == 'gems' else 'SHARDS'}")
                b_r = pygame.Rect(row.right - 190, row.y + 6, 180, 40)
                draw_aaa_btn(canvas, b_r, b_txt, fonts["small"], GREEN if eq else CYAN)
                click_actions.append((row, ("skin", sid), skin_sv.rect))
                yc += 60
            yc += 14
            canvas.blit(fonts["ui_bold"].render("THRUSTER PLASMA TRAILS", True, MAGENTA), (404, yc))
            yc += 34
            for tid, tinfo in TRAILS_CONFIG.items():
                row = pygame.Rect(404, yc, 814, 52)
                unl, eq = tid in db.get("unlocked_trails", ["default"]), (eq_trail == tid)
                pygame.draw.rect(canvas, (22, 34, 62) if eq else PANEL_BG, row, border_radius=10)
                pygame.draw.rect(canvas, MAGENTA if eq else GRAY, row, width=2 if eq else 1, border_radius=10)
                t_dot = tinfo.get("color")
                if t_dot == "rainbow":
                    t_dot = (CYAN, GREEN, YELLOW, MAGENTA)[int(pulse * 2) % 4]
                pygame.draw.circle(canvas, t_dot or CYAN, (row.x + 26, row.centery), 11)
                canvas.blit(fit_surf(tinfo["name"], fonts["hud"], WHITE, row.width - 260), (row.x + 50, row.centery - 11))
                b_txt = "EQUIPPED" if eq else ("EQUIP" if unl else f"{tinfo['cost']} {'CORES' if tinfo['currency'] == 'gems' else 'SHARDS'}")
                b_r = pygame.Rect(row.right - 190, row.y + 6, 180, 40)
                draw_aaa_btn(canvas, b_r, b_txt, fonts["small"], MAGENTA if eq else CYAN)
                click_actions.append((row, ("trail", tid), skin_sv.rect))
                yc += 60
            canvas.set_clip(None)
            skin_sv.draw_scrollbar(canvas, MAGENTA)

        elif active_tab == "CRATES":
            sv.set_content_height(460)
            can_free, rem_sec = can_claim_free_crate(db)
            rem_sec = max(0, int(rem_sec))
            crate_cards = [
                ("free_ad", "SPONSORED CRATE", CYAN, "Watch short ad for instant Recon Crate!", "OPEN (WATCH AD)" if can_free else f"READY IN {rem_sec // 60}M {rem_sec % 60:02d}S", can_free),
                ("standard", CRATES_CONFIG["standard"]["name"], YELLOW, CRATES_CONFIG["standard"]["desc"], f"OPEN ({CRATES_CONFIG['standard']['cost']} SHARDS)", True),
                ("cyber", CRATES_CONFIG["cyber"]["name"], MAGENTA, CRATES_CONFIG["cyber"]["desc"], f"OPEN ({CRATES_CONFIG['cyber']['cost']} CORES)", True),
            ]
            for i, (cid, cname, ccol, cdesc, blbl, enabled) in enumerate(crate_cards):
                box = pygame.Rect(52 + i * 398, 168, 378, 376)
                pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
                pygame.draw.rect(canvas, ccol, box, width=2, border_radius=16)
                ct = fit_surf(cname, fonts["h2"], ccol, box.width - 32)
                canvas.blit(ct, (box.centerx - ct.get_width() // 2, box.y + 22))
                rad_c = 44 + int(math.sin(pulse + i) * 4)
                pygame.draw.rect(canvas, (24, 34, 62), (box.centerx - rad_c, box.y + 92, rad_c * 2, rad_c * 2), border_radius=14)
                pygame.draw.rect(canvas, ccol, (box.centerx - rad_c, box.y + 92, rad_c * 2, rad_c * 2), width=3, border_radius=14)
                qm = fonts["h1"].render("?", True, WHITE)
                canvas.blit(qm, (box.centerx - qm.get_width() // 2, box.y + 92 + rad_c - qm.get_height() // 2))
                dy = box.y + 214
                for ln in wrap_text(cdesc, fonts["small"], box.width - 36, max_lines=2):
                    ds = fit_surf(ln, fonts["small"], WHITE, box.width - 36)
                    canvas.blit(ds, (box.centerx - ds.get_width() // 2, dy)); dy += 26
                btn = pygame.Rect(box.x + 24, box.bottom - 72, box.width - 48, 52)
                draw_aaa_btn(canvas, btn, blbl, fonts["ui_bold"], ccol if enabled else GRAY, pressed=bool(enabled and ppos and btn.collidepoint(*ppos)))
                if enabled:
                    click_actions.append((btn, ("crate", cid), None))
            if crate_banner:
                b_title, b_item, b_col = crate_banner
                b_rect = pygame.Rect(WIDTH // 2 - 360, 562, 720, 74)
                pygame.draw.rect(canvas, (18, 28, 54), b_rect, border_radius=12)
                pygame.draw.rect(canvas, b_col, b_rect, width=3, border_radius=12)
                bt1 = fit_surf(f"{b_title} -> {b_item}", fonts["ui_bold"], b_col, b_rect.width - 36)
                canvas.blit(bt1, (b_rect.centerx - bt1.get_width() // 2, b_rect.centery - bt1.get_height() // 2))

        elif active_tab == "PASS & DAILY":
            sv.set_content_height(560)
            canvas.set_clip(sv.rect)
            y0 = int(162 - sv.scroll_y)
            can_claim, next_day, rewards = get_daily_login_status(db)
            canvas.blit(fonts["h2"].render("7-DAY DAILY CHECK-IN", True, GREEN), (52, y0))
            for idx, (_, _, rlbl) in enumerate(rewards):
                d_num = idx + 1
                d_rect = pygame.Rect(52 + idx * 168, y0 + 38, 156, 134)
                is_cur, is_done = (d_num == next_day), (d_num < next_day) or (d_num == next_day and not can_claim)
                pygame.draw.rect(canvas, (22, 36, 62) if (is_cur and can_claim) else PANEL_BG, d_rect, border_radius=10)
                pygame.draw.rect(canvas, GREEN if (is_cur and can_claim) else (CYAN if is_done else GRAY), d_rect, width=2 if is_cur else 1, border_radius=10)
                dt = fonts["ui_bold"].render(f"DAY {d_num}", True, GOLD if d_num == 7 else WHITE)
                rt = fit_surf(rlbl, fonts["tiny"], CYAN, d_rect.width - 16)
                canvas.blit(dt, (d_rect.centerx - dt.get_width() // 2, d_rect.y + 18))
                canvas.blit(rt, (d_rect.centerx - rt.get_width() // 2, d_rect.y + 62))
                tag = "TODAY" if (is_cur and can_claim) else ("CLAIMED" if is_done else "")
                if tag:
                    tg = fonts["tiny"].render(tag, True, GREEN if tag == "TODAY" else GRAY)
                    canvas.blit(tg, (d_rect.centerx - tg.get_width() // 2, d_rect.bottom - 28))
            claim_dl = pygame.Rect(52, y0 + 184, 380, 50)
            draw_aaa_btn(canvas, claim_dl, f"CLAIM DAY {next_day} REWARD" if can_claim else "CHECK-IN COMPLETED", fonts["ui_bold"], GREEN if can_claim else GRAY)
            if can_claim:
                click_actions.append((claim_dl, ("daily_login", None), sv.rect))
            pxp, claimed_tiers = db.get("pilot_pass_xp", 0), db.get("claimed_pass_tiers", [])
            canvas.blit(fit_surf(f"PILOT PASS TRACK  (PASS XP: {pxp})", fonts["h2"], GOLD, WIDTH - 120), (52, y0 + 252))
            for tier in range(1, 7):
                t_rect = pygame.Rect(52 + (tier - 1) * 196, y0 + 294, 184, 174)
                req = tier * 300
                unl, is_cl = pxp >= req, tier in claimed_tiers
                pygame.draw.rect(canvas, PANEL_BG, t_rect, border_radius=10)
                pygame.draw.rect(canvas, GOLD if unl else GRAY, t_rect, width=2 if unl else 1, border_radius=10)
                tt1, tt2 = fonts["ui_bold"].render(f"TIER {tier}", True, GOLD), fonts["hud"].render(f"{req} XP", True, GRAY)
                tt3 = fit_surf("+15 CORES" if tier % 5 == 0 else f"+{120 + tier * 20} SHARDS", fonts["small"], CYAN, t_rect.width - 18)
                canvas.blit(tt1, (t_rect.centerx - tt1.get_width() // 2, t_rect.y + 14))
                canvas.blit(tt2, (t_rect.centerx - tt2.get_width() // 2, t_rect.y + 44))
                canvas.blit(tt3, (t_rect.centerx - tt3.get_width() // 2, t_rect.y + 80))
                cbtn = pygame.Rect(t_rect.x + 14, t_rect.bottom - 50, t_rect.width - 28, 38)
                draw_aaa_btn(canvas, cbtn, "CLAIMED" if is_cl else ("CLAIM" if unl else "LOCKED"), fonts["small"], GREEN if (unl and not is_cl) else GRAY)
                if unl and not is_cl:
                    click_actions.append((cbtn, ("pass_tier", tier), sv.rect))
            canvas.set_clip(None)
            sv.draw_scrollbar(canvas, GOLD)

        if status_msg:
            sm = fit_surf(status_msg, fonts["ui_bold"], status_col, WIDTH - 140)
            pill = pygame.Rect(WIDTH // 2 - sm.get_width() // 2 - 22, HEIGHT - 46, sm.get_width() + 44, 38)
            pygame.draw.rect(canvas, (10, 16, 32), pill, border_radius=10)
            pygame.draw.rect(canvas, status_col, pill, width=2, border_radius=10)
            canvas.blit(sm, (pill.centerx - sm.get_width() // 2, pill.centery - sm.get_height() // 2))

        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx, [active_sv])
        if quit_req:
            return QUIT_TOKEN
        if back_req:
            sfx.play("click"); return None
        if tap:
            if hit_tap(back_r, tap):
                sfx.play("click"); return None
            for tr, tname in zip(tab_rects, tabs):
                if hit_tap(tr, tap):
                    active_tab, status_msg = tname, ""
                    sv.scroll_y = skin_sv.scroll_y = 0.0
                    sfx.play("click"); break
            for rect, (act_kind, payload), clip_r in click_actions:
                if hit_tap(rect, tap, slop=6, clip_rect=clip_r):
                    if act_kind == "bundle":
                        if payload["ad_required"]:
                            ad_res = [False, ""]
                            ok = ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, payload["desc"], on_reward=lambda: ad_res.__setitem__(0, purchase_store_bundle(db, payload["id"])[0]))
                            if getattr(ad_mgr, "last_status", "") == "QUIT": return QUIT_TOKEN
                            status_msg, status_col = ("REWARD CLAIMED!", GREEN) if (ok and ad_res[0]) else ("AD UNAVAILABLE" if not ok else "CLAIM FAILED", RED)
                        else:
                            ok, msg = purchase_store_bundle(db, payload["id"])
                            status_msg, status_col = msg, GREEN if ok else RED
                            sfx.play("upgrade" if ok else "error")
                    elif act_kind == "skin":
                        ok, msg = unlock_or_equip_skin(db, payload)
                        status_msg, status_col = msg, GREEN if ok else RED; sfx.play("upgrade" if ok else "error")
                    elif act_kind == "trail":
                        ok, msg = unlock_or_equip_trail(db, payload)
                        status_msg, status_col = msg, GREEN if ok else RED; sfx.play("upgrade" if ok else "error")
                    elif act_kind == "crate":
                        if payload == "free_ad":
                            def _open_free():
                                nonlocal crate_banner
                                mark_free_crate_claimed(db)
                                _, bt, bi, bc = open_supply_crate(db, "standard", free_ad=True)
                                crate_banner = (bt, bi, bc)
                            ok = ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, "FREE RECON CRATE", on_reward=_open_free)
                            if getattr(ad_mgr, "last_status", "") == "QUIT": return QUIT_TOKEN
                            status_msg, status_col = ("CRATE UNLOCKED!", GOLD) if ok else ("AD CANCELLED", GRAY)
                        else:
                            ok, bt, bi, bc = open_supply_crate(db, payload, free_ad=False)
                            if ok: crate_banner = (bt, bi, bc); status_msg, status_col = f"{bt}: {bi}", bc; sfx.play("achievement")
                            else: status_msg, status_col = bi, RED; sfx.play("error")
                    elif act_kind == "daily_login":
                        ok, msg = claim_daily_login(db); status_msg, status_col = msg, GREEN if ok else RED; sfx.play("achievement" if ok else "error")
                    elif act_kind == "pass_tier":
                        ok, msg = claim_pass_tier(db, payload); status_msg, status_col = msg, GREEN if ok else RED; sfx.play("achievement" if ok else "error")
                    break
        clock.tick(60)
