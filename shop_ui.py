from lifecycle import handle_common_event, QUIT_TOKEN
import math
import pygame
from config import (
    WIDTH, HEIGHT, PANEL_BG, CYAN, YELLOW, GREEN,
    MAGENTA, ORANGE, RED, WHITE, GRAY, GOLD,
    SKINS_CONFIG, TRAILS_CONFIG, CRATES_CONFIG,
)
from assets_loader import get_tinted_ship_pack
from progression import (
    unlock_or_equip_skin, unlock_or_equip_trail,
    get_daily_login_status, claim_daily_login,
    open_supply_crate, claim_pass_tier,
)
from monetization import (
    STORE_BUNDLES, purchase_store_bundle,
    can_claim_free_crate, mark_free_crate_claimed, get_ad_manager,
)


def _draw_btn(surf, rect, text, font, border_col, bg_col=(18, 28, 52), text_col=WHITE):
    pygame.draw.rect(surf, bg_col, rect, border_radius=9)
    pygame.draw.rect(surf, border_col, rect, width=2, border_radius=9)
    ts = font.render(text, True, text_col)
    surf.blit(ts, (rect.centerx - ts.get_width() // 2, rect.centery - ts.get_height() // 2))


def store_and_pass_screen(screen, canvas, viewport, clock, assets, db, sfx, selected_ship="ship_first.png", start_tab="STORE"):
    fonts = assets["fonts"]
    ships = assets["ships"]
    ad_mgr = get_ad_manager()
    tabs = ["STORE", "SKINS & TRAILS", "CRATES", "PASS & DAILY"]
    active_tab = start_tab if start_tab in tabs else "STORE"
    status_msg = ""
    status_col = CYAN
    crate_banner = None
    pulse = 0.0

    back_rect = pygame.Rect(32, 24, 130, 42)
    tab_rects = [pygame.Rect(42 + i * 298, 84, 284, 42) for i in range(4)]

    while True:
        pulse += 0.08
        canvas.fill((6, 10, 22))
        pygame.draw.rect(canvas, (10, 16, 32), (0, 0, WIDTH, 76))
        pygame.draw.line(canvas, CYAN, (0, 76), (WIDTH, 76), 2)

        _draw_btn(canvas, back_rect, "< BACK", fonts["ui_bold"], GRAY)
        title = fonts["h1"].render("GALACTIC EXCHANGE", True, GOLD)
        canvas.blit(title, (WIDTH // 2 - title.get_width() // 2, 18))

        cur_s = fonts["ui_bold"].render(f"SHARDS: {db.get('shards', 0)}   CORES: {db.get('gems', 0)}", True, YELLOW)
        canvas.blit(cur_s, (WIDTH - cur_s.get_width() - 32, 30))

        for idx, (tr, tname) in enumerate(zip(tab_rects, tabs)):
            is_act = (tname == active_tab)
            _draw_btn(canvas, tr, tname, fonts["ui_bold"], GOLD if is_act else GRAY, (26, 40, 72) if is_act else PANEL_BG, GOLD if is_act else WHITE)

        click_actions = []

        if active_tab == "STORE":
            for i, b in enumerate(STORE_BUNDLES):
                col_i, row_i = i % 2, i // 2
                card = pygame.Rect(70 + col_i * 580, 154 + row_i * 225, 560, 200)
                pygame.draw.rect(canvas, PANEL_BG, card, border_radius=14)
                pygame.draw.rect(canvas, b["color"], card, width=2, border_radius=14)
                t1 = fonts["h2"].render(b["title"], True, b["color"])
                t2 = fonts["hud"].render(b["desc"], True, WHITE)
                canvas.blit(t1, (card.x + 24, card.y + 22))
                canvas.blit(t2, (card.x + 24, card.y + 66))

                btn = pygame.Rect(card.x + 24, card.bottom - 62, 260, 44)
                if b["id"] == "vip_pass" and db.get("vip_pass", False):
                    lbl, bc = "ACTIVE VIP PILOT", GREEN
                elif b["ad_required"]:
                    lbl, bc = "WATCH AD (FREE)", GREEN
                elif b["cost_shards"] > 0:
                    lbl, bc = f"{b['cost_shards']} SHARDS", CYAN
                else:
                    lbl, bc = f"{b['cost_gems']} NOVA CORES", GOLD
                _draw_btn(canvas, btn, lbl, fonts["ui_bold"], bc)
                click_actions.append((btn, ("bundle", b)))

        elif active_tab == "SKINS & TRAILS":
            prev_box = pygame.Rect(46, 152, 330, 485)
            pygame.draw.rect(canvas, PANEL_BG, prev_box, border_radius=14)
            pygame.draw.rect(canvas, CYAN, prev_box, width=2, border_radius=14)
            pt = fonts["h2"].render("HULL PREVIEW", True, CYAN)
            canvas.blit(pt, (prev_box.centerx - pt.get_width() // 2, prev_box.y + 18))

            eq_skin = db.get("equipped_skin", "default")
            eq_trail = db.get("equipped_trail", "default")
            s_key = selected_ship if selected_ship in ships else next(iter(ships))
            pack = get_tinted_ship_pack(ships, s_key, eq_skin)
            hi_img = pack[0]
            rot_p = pygame.transform.rotozoom(hi_img, math.sin(pulse * 0.5) * 14, 1.15)
            canvas.blit(rot_p, rot_p.get_rect(center=(prev_box.centerx, prev_box.y + 210)).topleft)

            tr_col = TRAILS_CONFIG.get(eq_trail, {}).get("color")
            if tr_col == "rainbow":
                tr_col = (CYAN, GREEN, YELLOW, MAGENTA)[int(pulse * 2) % 4]
            pygame.draw.circle(canvas, tr_col if tr_col else CYAN, (prev_box.centerx, prev_box.y + 305), 14 + int(math.sin(pulse * 2) * 3))

            s_lbl = fonts["small"].render(f"SKIN: {SKINS_CONFIG.get(eq_skin, {}).get('name', 'STANDARD')}", True, YELLOW)
            t_lbl = fonts["small"].render(f"TRAIL: {TRAILS_CONFIG.get(eq_trail, {}).get('name', 'PLASMA')}", True, GREEN)
            canvas.blit(s_lbl, (prev_box.centerx - s_lbl.get_width() // 2, prev_box.y + 365))
            canvas.blit(t_lbl, (prev_box.centerx - t_lbl.get_width() // 2, prev_box.y + 398))

            y_cursor = 152
            sh_hdr = fonts["ui_bold"].render("CHROMA HULL SKINS", True, GOLD)
            canvas.blit(sh_hdr, (405, y_cursor))
            y_cursor += 30
            for sid, sinfo in SKINS_CONFIG.items():
                row = pygame.Rect(405, y_cursor, 825, 44)
                unlocked = sid in db.get("unlocked_skins", ["default"])
                equipped = (eq_skin == sid)
                pygame.draw.rect(canvas, (22, 32, 58) if equipped else PANEL_BG, row, border_radius=8)
                pygame.draw.rect(canvas, GREEN if equipped else GRAY, row, width=2 if equipped else 1, border_radius=8)
                swatch = sinfo["tint"] if sinfo["tint"] else CYAN
                pygame.draw.circle(canvas, swatch, (row.x + 24, row.centery), 10)
                ns = fonts["hud"].render(sinfo["name"], True, WHITE)
                canvas.blit(ns, (row.x + 48, row.centery - ns.get_height() // 2))
                b_txt = "EQUIPPED" if equipped else ("EQUIP" if unlocked else f"{sinfo['cost']} {'CORES' if sinfo['currency'] == 'gems' else 'SHARDS'}")
                _draw_btn(canvas, pygame.Rect(row.right - 165, row.y + 5, 155, 34), b_txt, fonts["small"], GREEN if equipped else CYAN)
                click_actions.append((row, ("skin", sid)))
                y_cursor += 50

            y_cursor += 14
            tr_hdr = fonts["ui_bold"].render("THRUSTER PLASMA TRAILS", True, MAGENTA)
            canvas.blit(tr_hdr, (405, y_cursor))
            y_cursor += 30
            for tid, tinfo in TRAILS_CONFIG.items():
                row = pygame.Rect(405, y_cursor, 825, 44)
                unlocked = tid in db.get("unlocked_trails", ["default"])
                equipped = (eq_trail == tid)
                pygame.draw.rect(canvas, (22, 32, 58) if equipped else PANEL_BG, row, border_radius=8)
                pygame.draw.rect(canvas, MAGENTA if equipped else GRAY, row, width=2 if equipped else 1, border_radius=8)
                ns = fonts["hud"].render(tinfo["name"], True, WHITE)
                canvas.blit(ns, (row.x + 24, row.centery - ns.get_height() // 2))
                b_txt = "EQUIPPED" if equipped else ("EQUIP" if unlocked else f"{tinfo['cost']} {'CORES' if tinfo['currency'] == 'gems' else 'SHARDS'}")
                _draw_btn(canvas, pygame.Rect(row.right - 165, row.y + 5, 155, 34), b_txt, fonts["small"], MAGENTA if equipped else CYAN)
                click_actions.append((row, ("trail", tid)))
                y_cursor += 50

        elif active_tab == "CRATES":
            can_free, rem_sec = can_claim_free_crate(db)
            crate_cards = [
                ("free_ad", "SPONSORED CRATE", CYAN, "Watch short ad for instant Recon Crate!", "OPEN (WATCH AD)" if can_free else f"READY IN {rem_sec // 60}M {rem_sec % 60}S", can_free),
                ("standard", CRATES_CONFIG["standard"]["name"], YELLOW, CRATES_CONFIG["standard"]["desc"], f"OPEN ({CRATES_CONFIG['standard']['cost']} SHARDS)", True),
                ("cyber", CRATES_CONFIG["cyber"]["name"], MAGENTA, CRATES_CONFIG["cyber"]["desc"], f"OPEN ({CRATES_CONFIG['cyber']['cost']} CORES)", True),
            ]
            for i, (cid, cname, ccol, cdesc, blbl, enabled) in enumerate(crate_cards):
                box = pygame.Rect(58 + i * 396, 165, 372, 360)
                pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
                pygame.draw.rect(canvas, ccol, box, width=2, border_radius=16)
                ct = fonts["h2"].render(cname, True, ccol)
                canvas.blit(ct, (box.centerx - ct.get_width() // 2, box.y + 24))

                rad_c = 44 + int(math.sin(pulse + i) * 4)
                pygame.draw.rect(canvas, (24, 34, 62), (box.centerx - rad_c, box.y + 95, rad_c * 2, rad_c * 2), border_radius=14)
                pygame.draw.rect(canvas, ccol, (box.centerx - rad_c, box.y + 95, rad_c * 2, rad_c * 2), width=3, border_radius=14)
                qm = fonts["h1"].render("?", True, WHITE)
                canvas.blit(qm, (box.centerx - qm.get_width() // 2, box.y + 95 + rad_c - qm.get_height() // 2))

                ds = fonts["small"].render(cdesc, True, WHITE)
                canvas.blit(ds, (box.centerx - ds.get_width() // 2, box.y + 220))

                btn = pygame.Rect(box.x + 28, box.bottom - 66, box.width - 56, 46)
                _draw_btn(canvas, btn, blbl, fonts["ui_bold"], ccol if enabled else GRAY)
                if enabled:
                    click_actions.append((btn, ("crate", cid)))

            if crate_banner:
                b_title, b_item, b_col = crate_banner
                b_rect = pygame.Rect(WIDTH // 2 - 320, 550, 640, 74)
                pygame.draw.rect(canvas, (18, 28, 54), b_rect, border_radius=12)
                pygame.draw.rect(canvas, b_col, b_rect, width=3, border_radius=12)
                bt1 = fonts["ui_bold"].render(f"{b_title} -> {b_item}", True, b_col)
                canvas.blit(bt1, (b_rect.centerx - bt1.get_width() // 2, b_rect.centery - bt1.get_height() // 2))

        elif active_tab == "PASS & DAILY":
            can_claim, next_day, rewards = get_daily_login_status(db)
            dl_hdr = fonts["h2"].render("7-DAY DAILY CHECK-IN", True, GREEN)
            canvas.blit(dl_hdr, (52, 146))
            for idx, (_, _, rlbl) in enumerate(rewards):
                d_num = idx + 1
                dx = 52 + idx * 168
                d_rect = pygame.Rect(dx, 188, 156, 130)
                is_cur = (d_num == next_day)
                pygame.draw.rect(canvas, (22, 36, 62) if is_cur else PANEL_BG, d_rect, border_radius=10)
                pygame.draw.rect(canvas, GREEN if is_cur else GRAY, d_rect, width=2 if is_cur else 1, border_radius=10)
                dt = fonts["ui_bold"].render(f"DAY {d_num}", True, GOLD if d_num == 7 else WHITE)
                rt = fonts["tiny"].render(rlbl, True, CYAN)
                canvas.blit(dt, (d_rect.centerx - dt.get_width() // 2, d_rect.y + 18))
                canvas.blit(rt, (d_rect.centerx - rt.get_width() // 2, d_rect.y + 62))
            claim_dl = pygame.Rect(52, 330, 320, 44)
            _draw_btn(canvas, claim_dl, f"CLAIM DAY {next_day} REWARD" if can_claim else "CHECK-IN COMPLETED", fonts["ui_bold"], GREEN if can_claim else GRAY)
            if can_claim:
                click_actions.append((claim_dl, ("daily_login", None)))

            pxp = db.get("pilot_pass_xp", 0)
            claimed_tiers = db.get("claimed_pass_tiers", [])
            pp_hdr = fonts["h2"].render(f"PILOT PASS TRACK  (PASS XP: {pxp})", True, GOLD)
            canvas.blit(pp_hdr, (52, 398))
            for tier in range(1, 7):
                tx = 52 + (tier - 1) * 198
                t_rect = pygame.Rect(tx, 442, 186, 168)
                req = tier * 300
                unlocked = pxp >= req
                is_claimed = tier in claimed_tiers
                pygame.draw.rect(canvas, PANEL_BG, t_rect, border_radius=10)
                pygame.draw.rect(canvas, GOLD if unlocked else GRAY, t_rect, width=2 if unlocked else 1, border_radius=10)
                tt1 = fonts["ui_bold"].render(f"TIER {tier}", True, GOLD)
                tt2 = fonts["tiny"].render(f"{req} XP", True, GRAY)
                tt3 = fonts["small"].render("+15 CORES" if tier % 5 == 0 else f"+{120 + tier * 20} SHARDS", True, CYAN)
                canvas.blit(tt1, (t_rect.centerx - tt1.get_width() // 2, t_rect.y + 14))
                canvas.blit(tt2, (t_rect.centerx - tt2.get_width() // 2, t_rect.y + 42))
                canvas.blit(tt3, (t_rect.centerx - tt3.get_width() // 2, t_rect.y + 74))
                cbtn = pygame.Rect(t_rect.x + 16, t_rect.bottom - 44, t_rect.width - 32, 32)
                clbl = "CLAIMED" if is_claimed else ("CLAIM" if unlocked else "LOCKED")
                _draw_btn(canvas, cbtn, clbl, fonts["small"], GREEN if (unlocked and not is_claimed) else GRAY)
                if unlocked and not is_claimed:
                    click_actions.append((cbtn, ("pass_tier", tier)))

        if status_msg:
            sm = fonts["ui_bold"].render(status_msg, True, status_col)
            canvas.blit(sm, (WIDTH // 2 - sm.get_width() // 2, HEIGHT - 38))

        viewport.present(screen, canvas)
        clicked_pos = None
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport):
                return QUIT_TOKEN
            if False:
                return
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                sfx.play("click")
                return
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked_pos = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked_pos = viewport.norm_to_logical(ev.x, ev.y)

        if clicked_pos:
            lx, ly = clicked_pos
            if back_rect.collidepoint(lx, ly):
                sfx.play("click")
                return
            for tr, tname in zip(tab_rects, tabs):
                if tr.collidepoint(lx, ly):
                    active_tab = tname
                    status_msg = ""
                    sfx.play("click")
                    break
            for rect, (act_kind, payload) in click_actions:
                if rect.collidepoint(lx, ly):
                    if act_kind == "bundle":
                        if payload["ad_required"]:
                            def _grant_b():
                                purchase_store_bundle(db, payload["id"])
                            ok = ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, payload["desc"], on_reward=_grant_b)
                            status_msg = f"REWARDED: {payload['desc']}" if ok else ("AD UNAVAILABLE - CHECK NET" if getattr(ad_mgr, "last_status", "") == "UNAVAILABLE" else "AD CANCELLED")
                            status_col = GREEN if ok else GRAY
                        else:
                            ok, msg = purchase_store_bundle(db, payload["id"])
                            status_msg, status_col = msg, GREEN if ok else RED
                            sfx.play("upgrade" if ok else "error")
                    elif act_kind == "skin":
                        ok, msg = unlock_or_equip_skin(db, payload)
                        status_msg, status_col = msg, GREEN if ok else RED
                        sfx.play("upgrade" if ok else "error")
                    elif act_kind == "trail":
                        ok, msg = unlock_or_equip_trail(db, payload)
                        status_msg, status_col = msg, GREEN if ok else RED
                        sfx.play("upgrade" if ok else "error")
                    elif act_kind == "crate":
                        if payload == "free_ad":
                            def _open_free():
                                mark_free_crate_claimed(db)
                                _, bt, bi, bc = open_supply_crate(db, "standard", free_ad=True)
                                nonlocal crate_banner
                                crate_banner = (bt, bi, bc)
                            ok = ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, "FREE RECON SUPPLY CRATE", on_reward=_open_free)
                            status_msg = "CRATE UNLOCKED!" if ok else ("AD UNAVAILABLE - CHECK NET" if getattr(ad_mgr, "last_status", "") == "UNAVAILABLE" else "AD CANCELLED")
                            status_col = GOLD if ok else GRAY
                        else:
                            ok, bt, bi, bc = open_supply_crate(db, payload, free_ad=False)
                            if ok:
                                crate_banner = (bt, bi, bc)
                                status_msg, status_col = f"{bt}: {bi}", bc
                                sfx.play("achievement")
                            else:
                                status_msg, status_col = bi, RED
                                sfx.play("error")
                    elif act_kind == "daily_login":
                        ok, msg = claim_daily_login(db)
                        status_msg, status_col = msg, GREEN if ok else RED
                        sfx.play("achievement" if ok else "error")
                    elif act_kind == "pass_tier":
                        ok, msg = claim_pass_tier(db, payload)
                        status_msg, status_col = msg, GREEN if ok else RED
                        sfx.play("achievement" if ok else "error")
                    break

        clock.tick(60)
