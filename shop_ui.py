import math
import time
import pygame
from assets_loader import draw_screen_bg, get_tinted_ship_pack
from config import (
    WIDTH, HEIGHT, PANEL_BG, CYAN, YELLOW, GREEN,
    MAGENTA, RED, WHITE, GRAY, GOLD,
    SKINS_CONFIG, TRAILS_CONFIG, CRATES_CONFIG,
)
from lifecycle import handle_common_event, is_back_event, QUIT_TOKEN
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


def _resolve_bg_idx(settings=None, bg_idx=None):
    if bg_idx is not None:
        return int(bg_idx)
    if settings is not None:
        return int(settings.get("bg_idx", 0))
    try:
        return int(load_settings().get("bg_idx", 0))
    except Exception:
        return 0


def _fit_surf(text, font, color, max_w, alt_font=None):
    surf = font.render(text, True, color)
    if max_w > 0 and surf.get_width() > max_w:
        if alt_font is not None:
            surf = alt_font.render(text, True, color)
        if surf.get_width() > max_w:
            sc = max_w / float(surf.get_width())
            nh = max(10, int(round(surf.get_height() * sc)))
            surf = pygame.transform.smoothscale(surf, (max(1, int(max_w)), nh))
    return surf


def _wrap_lines(text, font, max_w, max_lines=2):
    words = str(text).split()
    if not words:
        return []
    lines, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if cur and font.size(cand)[0] > max_w:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def _draw_btn(surf, rect, text, font, border_col, bg_col=(18, 28, 52), text_col=WHITE):
    pygame.draw.rect(surf, bg_col, rect, border_radius=9)
    pygame.draw.rect(surf, border_col, rect, width=2, border_radius=9)
    ts = _fit_surf(text, font, text_col, rect.width - 14)
    surf.blit(ts, (rect.centerx - ts.get_width() // 2, rect.centery - ts.get_height() // 2))


def store_and_pass_screen(screen, canvas, viewport, clock, assets, db, sfx, selected_ship="ship_first.png", start_tab="STORE", settings=None, bg_idx=None):
    fonts = assets["fonts"]
    ships = assets["ships"]
    ad_mgr = get_ad_manager()
    use_bg = _resolve_bg_idx(settings, bg_idx)
    tabs = ["STORE", "SKINS & TRAILS", "CRATES", "PASS & DAILY"]
    active_tab = start_tab if start_tab in tabs else "STORE"
    status_msg = ""
    status_col = CYAN
    crate_banner = None
    pulse = 0.0

    back_rect = pygame.Rect(32, 17, 130, 42)
    tab_rects = [pygame.Rect(42 + i * 298, 84, 284, 42) for i in range(4)]

    while True:
        pulse += 0.08
        draw_screen_bg(canvas, assets, use_bg, dim_alpha=125)
        pygame.draw.rect(canvas, (10, 16, 32), (0, 0, WIDTH, 76))
        pygame.draw.line(canvas, CYAN, (0, 76), (WIDTH, 76), 2)

        _draw_btn(canvas, back_rect, "< BACK", fonts["ui_bold"], GRAY)
        cur_s = _fit_surf(f"SHARDS: {db.get('shards', 0)}   CORES: {db.get('gems', 0)}", fonts["hud"], YELLOW, 420)
        cur_x = WIDTH - cur_s.get_width() - 32
        canvas.blit(cur_s, (cur_x, 38 - cur_s.get_height() // 2))

        free_left = back_rect.right + 18
        free_right = cur_x - 18
        title = _fit_surf("GALACTIC EXCHANGE", fonts["h1"], GOLD, max(200, free_right - free_left), fonts["h2"])
        tx = max(free_left, min(free_right - title.get_width(), WIDTH // 2 - title.get_width() // 2))
        canvas.blit(title, (tx, 38 - title.get_height() // 2))

        for tr, tname in zip(tab_rects, tabs):
            is_act = (tname == active_tab)
            _draw_btn(canvas, tr, tname, fonts["ui_bold"], GOLD if is_act else GRAY, (26, 40, 72) if is_act else PANEL_BG, GOLD if is_act else WHITE)

        click_actions = []

        if active_tab == "STORE":
            n_rows = max(1, (len(STORE_BUNDLES) + 1) // 2)
            row_step = 225 if n_rows <= 2 else max(115, (HEIGHT - 64 - 154) // n_rows)
            card_h = min(200, row_step - 20)
            for i, b in enumerate(STORE_BUNDLES):
                col_i, row_i = i % 2, i // 2
                card = pygame.Rect(70 + col_i * 580, 154 + row_i * row_step, 560, card_h)
                pygame.draw.rect(canvas, PANEL_BG, card, border_radius=14)
                pygame.draw.rect(canvas, b["color"], card, width=2, border_radius=14)
                t1 = _fit_surf(b["title"], fonts["h2"], b["color"], card.width - 48, fonts["ui_bold"])
                canvas.blit(t1, (card.x + 24, card.y + 20))
                dy = card.y + 62
                for ln in _wrap_lines(b["desc"], fonts["hud"], card.width - 48, max_lines=2):
                    canvas.blit(_fit_surf(ln, fonts["hud"], WHITE, card.width - 48), (card.x + 24, dy))
                    dy += 24

                btn = pygame.Rect(card.x + 24, card.bottom - 60, 290, 44)
                can_click = True
                if b["id"] == "vip_pass" and db.get("vip_pass", False):
                    lbl, bc, can_click = "ACTIVE VIP PILOT", GREEN, False
                elif b["id"] == "free_ad_pack":
                    ok_ad, rem_ad = can_claim_ad_pack(db)
                    if ok_ad:
                        lbl, bc = "WATCH AD (FREE)", GREEN
                    elif rem_ad < 0:
                        lbl, bc, can_click = "DAILY LIMIT (8/8)", GRAY, False
                    else:
                        lbl, bc, can_click = f"READY IN {rem_ad // 60}M {rem_ad % 60:02d}S", GRAY, False
                elif b["id"] == "starter_supply":
                    rem_st = int(max(0.0, 900.0 - (time.time() - float(db.get("last_starter_ts", 0.0)))))
                    if rem_st == 0:
                        lbl, bc = "CLAIM FREE CACHE", GREEN
                    else:
                        lbl, bc, can_click = f"READY IN {rem_st // 60}M {rem_st % 60:02d}S", GRAY, False
                elif b["cost_shards"] > 0:
                    lbl, bc = f"{b['cost_shards']} SHARDS", CYAN
                else:
                    lbl, bc = f"{b['cost_gems']} NOVA CORES", GOLD
                _draw_btn(canvas, btn, lbl, fonts["ui_bold"], bc)
                if can_click:
                    click_actions.append((btn, ("bundle", b)))

        elif active_tab == "SKINS & TRAILS":
            prev_box = pygame.Rect(46, 148, 330, 500)
            pygame.draw.rect(canvas, PANEL_BG, prev_box, border_radius=14)
            pygame.draw.rect(canvas, CYAN, prev_box, width=2, border_radius=14)
            pt = _fit_surf("HULL PREVIEW", fonts["h2"], CYAN, prev_box.width - 28)
            canvas.blit(pt, (prev_box.centerx - pt.get_width() // 2, prev_box.y + 18))

            eq_skin = db.get("equipped_skin", "default")
            eq_trail = db.get("equipped_trail", "default")
            s_key = selected_ship if selected_ship in ships else next(iter(ships))
            pack = get_tinted_ship_pack(ships, s_key, eq_skin)
            rot_p = pygame.transform.rotozoom(pack[0], math.sin(pulse * 0.5) * 14, 1.15)
            canvas.blit(rot_p, rot_p.get_rect(center=(prev_box.centerx, prev_box.y + 200)).topleft)

            tr_col = TRAILS_CONFIG.get(eq_trail, {}).get("color")
            if tr_col == "rainbow":
                tr_col = (CYAN, GREEN, YELLOW, MAGENTA)[int(pulse * 2) % 4]
            pygame.draw.circle(canvas, tr_col if tr_col else CYAN, (prev_box.centerx, prev_box.y + 300), 14 + int(math.sin(pulse * 2) * 3))

            s_lbl = _fit_surf(f"SKIN: {SKINS_CONFIG.get(eq_skin, {}).get('name', 'STANDARD')}", fonts["small"], YELLOW, prev_box.width - 28)
            t_lbl = _fit_surf(f"TRAIL: {TRAILS_CONFIG.get(eq_trail, {}).get('name', 'PLASMA')}", fonts["small"], GREEN, prev_box.width - 28)
            canvas.blit(s_lbl, (prev_box.centerx - s_lbl.get_width() // 2, prev_box.y + 368))
            canvas.blit(t_lbl, (prev_box.centerx - t_lbl.get_width() // 2, prev_box.y + 402))

            n_total = max(1, len(SKINS_CONFIG) + len(TRAILS_CONFIG))
            row_step = min(50, max(32, (HEIGHT - 48 - 148 - 68) // n_total))
            row_h = max(26, row_step - 5)
            btn_h = min(34, row_h - 6)
            y_cursor = 148

            canvas.blit(fonts["ui_bold"].render("CHROMA HULL SKINS", True, GOLD), (405, y_cursor))
            y_cursor += 28
            unlocked_skins = db.get("unlocked_skins", ["default"])
            for sid, sinfo in SKINS_CONFIG.items():
                row = pygame.Rect(405, y_cursor, 825, row_h)
                unlocked = sid in unlocked_skins
                equipped = (eq_skin == sid)
                pygame.draw.rect(canvas, (22, 32, 58) if equipped else PANEL_BG, row, border_radius=8)
                pygame.draw.rect(canvas, GREEN if equipped else GRAY, row, width=2 if equipped else 1, border_radius=8)
                swatch = sinfo.get("tint") or CYAN
                pygame.draw.circle(canvas, swatch, (row.x + 24, row.centery), min(10, row_h // 3))
                ns = _fit_surf(sinfo["name"], fonts["hud"], WHITE, row.width - 240)
                canvas.blit(ns, (row.x + 48, row.centery - ns.get_height() // 2))
                b_txt = "EQUIPPED" if equipped else ("EQUIP" if unlocked else f"{sinfo['cost']} {'CORES' if sinfo['currency'] == 'gems' else 'SHARDS'}")
                b_rect = pygame.Rect(row.right - 175, row.y + (row_h - btn_h) // 2, 165, btn_h)
                _draw_btn(canvas, b_rect, b_txt, fonts["small"], GREEN if equipped else CYAN)
                click_actions.append((row, ("skin", sid)))
                y_cursor += row_step

            y_cursor += 12
            canvas.blit(fonts["ui_bold"].render("THRUSTER PLASMA TRAILS", True, MAGENTA), (405, y_cursor))
            y_cursor += 28
            unlocked_trails = db.get("unlocked_trails", ["default"])
            for tid, tinfo in TRAILS_CONFIG.items():
                row = pygame.Rect(405, y_cursor, 825, row_h)
                unlocked = tid in unlocked_trails
                equipped = (eq_trail == tid)
                pygame.draw.rect(canvas, (22, 32, 58) if equipped else PANEL_BG, row, border_radius=8)
                pygame.draw.rect(canvas, MAGENTA if equipped else GRAY, row, width=2 if equipped else 1, border_radius=8)
                t_dot = tinfo.get("color")
                if t_dot == "rainbow":
                    t_dot = (CYAN, GREEN, YELLOW, MAGENTA)[int(pulse * 2) % 4]
                pygame.draw.circle(canvas, t_dot or CYAN, (row.x + 24, row.centery), min(9, row_h // 3))
                ns = _fit_surf(tinfo["name"], fonts["hud"], WHITE, row.width - 240)
                canvas.blit(ns, (row.x + 48, row.centery - ns.get_height() // 2))
                b_txt = "EQUIPPED" if equipped else ("EQUIP" if unlocked else f"{tinfo['cost']} {'CORES' if tinfo['currency'] == 'gems' else 'SHARDS'}")
                b_rect = pygame.Rect(row.right - 175, row.y + (row_h - btn_h) // 2, 165, btn_h)
                _draw_btn(canvas, b_rect, b_txt, fonts["small"], MAGENTA if equipped else CYAN)
                click_actions.append((row, ("trail", tid)))
                y_cursor += row_step

        elif active_tab == "CRATES":
            can_free, rem_sec = can_claim_free_crate(db)
            rem_sec = max(0, int(rem_sec))
            crate_cards = [
                ("free_ad", "SPONSORED CRATE", CYAN, "Watch short ad for instant Recon Crate!", "OPEN (WATCH AD)" if can_free else f"READY IN {rem_sec // 60}M {rem_sec % 60:02d}S", can_free),
                ("standard", CRATES_CONFIG["standard"]["name"], YELLOW, CRATES_CONFIG["standard"]["desc"], f"OPEN ({CRATES_CONFIG['standard']['cost']} SHARDS)", True),
                ("cyber", CRATES_CONFIG["cyber"]["name"], MAGENTA, CRATES_CONFIG["cyber"]["desc"], f"OPEN ({CRATES_CONFIG['cyber']['cost']} CORES)", True),
            ]
            for i, (cid, cname, ccol, cdesc, blbl, enabled) in enumerate(crate_cards):
                box = pygame.Rect(58 + i * 396, 165, 372, 360)
                pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
                pygame.draw.rect(canvas, ccol, box, width=2, border_radius=16)
                ct = _fit_surf(cname, fonts["h2"], ccol, box.width - 32, fonts["ui_bold"])
                canvas.blit(ct, (box.centerx - ct.get_width() // 2, box.y + 24))
                rad_c = 44 + int(math.sin(pulse + i) * 4)
                pygame.draw.rect(canvas, (24, 34, 62), (box.centerx - rad_c, box.y + 92, rad_c * 2, rad_c * 2), border_radius=14)
                pygame.draw.rect(canvas, ccol, (box.centerx - rad_c, box.y + 92, rad_c * 2, rad_c * 2), width=3, border_radius=14)
                qm = fonts["h1"].render("?", True, WHITE)
                canvas.blit(qm, (box.centerx - qm.get_width() // 2, box.y + 92 + rad_c - qm.get_height() // 2))
                dy = box.y + 214
                for ln in _wrap_lines(cdesc, fonts["small"], box.width - 36, max_lines=2):
                    ds = _fit_surf(ln, fonts["small"], WHITE, box.width - 36)
                    canvas.blit(ds, (box.centerx - ds.get_width() // 2, dy))
                    dy += 24
                btn = pygame.Rect(box.x + 28, box.bottom - 66, box.width - 56, 46)
                _draw_btn(canvas, btn, blbl, fonts["ui_bold"], ccol if enabled else GRAY)
                if enabled:
                    click_actions.append((btn, ("crate", cid)))

            if crate_banner:
                b_title, b_item, b_col = crate_banner
                b_rect = pygame.Rect(WIDTH // 2 - 340, 548, 680, 74)
                pygame.draw.rect(canvas, (18, 28, 54), b_rect, border_radius=12)
                pygame.draw.rect(canvas, b_col, b_rect, width=3, border_radius=12)
                bt1 = _fit_surf(f"{b_title} -> {b_item}", fonts["ui_bold"], b_col, b_rect.width - 36)
                canvas.blit(bt1, (b_rect.centerx - bt1.get_width() // 2, b_rect.centery - bt1.get_height() // 2))

        elif active_tab == "PASS & DAILY":
            can_claim, next_day, rewards = get_daily_login_status(db)
            canvas.blit(fonts["h2"].render("7-DAY DAILY CHECK-IN", True, GREEN), (52, 146))
            for idx, (_, _, rlbl) in enumerate(rewards):
                d_num = idx + 1
                d_rect = pygame.Rect(52 + idx * 168, 188, 156, 130)
                is_cur = (d_num == next_day)
                is_done = (d_num < next_day) or (is_cur and not can_claim)
                pygame.draw.rect(canvas, (22, 36, 62) if (is_cur and can_claim) else PANEL_BG, d_rect, border_radius=10)
                b_col = GREEN if (is_cur and can_claim) else (CYAN if is_done else GRAY)
                pygame.draw.rect(canvas, b_col, d_rect, width=2 if is_cur else 1, border_radius=10)
                dt = fonts["ui_bold"].render(f"DAY {d_num}", True, GOLD if d_num == 7 else WHITE)
                rt = _fit_surf(rlbl, fonts["tiny"], CYAN, d_rect.width - 16)
                canvas.blit(dt, (d_rect.centerx - dt.get_width() // 2, d_rect.y + 18))
                canvas.blit(rt, (d_rect.centerx - rt.get_width() // 2, d_rect.y + 62))
                tag = "TODAY" if (is_cur and can_claim) else ("CLAIMED" if is_done else "")
                if tag:
                    tg = fonts["tiny"].render(tag, True, GREEN if tag == "TODAY" else GRAY)
                    canvas.blit(tg, (d_rect.centerx - tg.get_width() // 2, d_rect.bottom - 26))

            claim_dl = pygame.Rect(52, 330, 350, 44)
            _draw_btn(canvas, claim_dl, f"CLAIM DAY {next_day} REWARD" if can_claim else "CHECK-IN COMPLETED", fonts["ui_bold"], GREEN if can_claim else GRAY)
            if can_claim:
                click_actions.append((claim_dl, ("daily_login", None)))

            pxp = db.get("pilot_pass_xp", 0)
            claimed_tiers = db.get("claimed_pass_tiers", [])
            pp_hdr = _fit_surf(f"PILOT PASS TRACK  (PASS XP: {pxp})", fonts["h2"], GOLD, WIDTH - 104, fonts["ui_bold"])
            canvas.blit(pp_hdr, (52, 398))
            for tier in range(1, 7):
                t_rect = pygame.Rect(52 + (tier - 1) * 198, 442, 186, 168)
                req = tier * 300
                unlocked = pxp >= req
                is_claimed = tier in claimed_tiers
                pygame.draw.rect(canvas, PANEL_BG, t_rect, border_radius=10)
                pygame.draw.rect(canvas, GOLD if unlocked else GRAY, t_rect, width=2 if unlocked else 1, border_radius=10)
                tt1 = fonts["ui_bold"].render(f"TIER {tier}", True, GOLD)
                tt2 = fonts["hud"].render(f"{req} XP", True, GRAY)
                tt3 = _fit_surf("+15 CORES" if tier % 5 == 0 else f"+{120 + tier * 20} SHARDS", fonts["small"], CYAN, t_rect.width - 20)
                canvas.blit(tt1, (t_rect.centerx - tt1.get_width() // 2, t_rect.y + 14))
                canvas.blit(tt2, (t_rect.centerx - tt2.get_width() // 2, t_rect.y + 44))
                canvas.blit(tt3, (t_rect.centerx - tt3.get_width() // 2, t_rect.y + 78))
                cbtn = pygame.Rect(t_rect.x + 16, t_rect.bottom - 44, t_rect.width - 32, 32)
                clbl = "CLAIMED" if is_claimed else ("CLAIM" if unlocked else "LOCKED")
                _draw_btn(canvas, cbtn, clbl, fonts["small"], GREEN if (unlocked and not is_claimed) else GRAY)
                if unlocked and not is_claimed:
                    click_actions.append((cbtn, ("pass_tier", tier)))

        if status_msg:
            sm = _fit_surf(status_msg, fonts["ui_bold"], status_col, WIDTH - 140)
            pill = pygame.Rect(WIDTH // 2 - sm.get_width() // 2 - 20, HEIGHT - 44, sm.get_width() + 40, 34)
            pygame.draw.rect(canvas, (10, 16, 32), pill, border_radius=10)
            pygame.draw.rect(canvas, status_col, pill, width=1, border_radius=10)
            canvas.blit(sm, (pill.centerx - sm.get_width() // 2, pill.centery - sm.get_height() // 2))

        viewport.present(screen, canvas)
        clicked_pos = None
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport):
                return QUIT_TOKEN
            if is_back_event(ev):
                sfx.play("click")
                return None
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked_pos = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked_pos = viewport.norm_to_logical(ev.x, ev.y)

        if clicked_pos:
            lx, ly = clicked_pos
            if back_rect.collidepoint(lx, ly):
                sfx.play("click")
                return None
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
                            ad_res = [False, ""]
                            def _grant_b():
                                ad_res[0], ad_res[1] = purchase_store_bundle(db, payload["id"])
                            ok = ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, payload["desc"], on_reward=_grant_b)
                            if getattr(ad_mgr, "last_status", "") == "QUIT":
                                return QUIT_TOKEN
                            if ok and ad_res[0]:
                                status_msg, status_col = ad_res[1], GREEN
                            elif ok:
                                status_msg, status_col = ad_res[1] or "CLAIM FAILED", RED
                            else:
                                status_msg = "AD UNAVAILABLE - CHECK NET" if getattr(ad_mgr, "last_status", "") == "UNAVAILABLE" else "AD CANCELLED"
                                status_col = GRAY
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
                                nonlocal crate_banner
                                mark_free_crate_claimed(db)
                                _, bt, bi, bc = open_supply_crate(db, "standard", free_ad=True)
                                crate_banner = (bt, bi, bc)
                            ok = ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, "FREE RECON SUPPLY CRATE", on_reward=_open_free)
                            if getattr(ad_mgr, "last_status", "") == "QUIT":
                                return QUIT_TOKEN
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
