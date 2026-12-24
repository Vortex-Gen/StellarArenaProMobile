import pygame
from assets_loader import draw_screen_bg, get_ui_icon
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GREEN, MAGENTA, RED, WHITE, GRAY, GOLD, ORANGE, PILOTS_CONFIG, PETS_CONFIG, CHIPS_CONFIG, SQUAD_BONDS
from lifecycle import QUIT_TOKEN
from progression import unlock_or_equip_pilot, unlock_or_equip_pet, unlock_or_toggle_chip
from storage import load_settings, save_db
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, draw_aaa_card, draw_glass_panel, draw_safe_header, ScrollView, UITapTracker, hit_tap

def loadout_armory_screen(screen, canvas, viewport, clock, assets, db, sfx, settings=None, bg_idx=None):
    fonts = assets["fonts"]
    use_bg = int(bg_idx if bg_idx is not None else (settings.get("bg_idx", 0) if settings else load_settings().get("bg_idx", 0)))
    tabs = ["PILOTS", "COMPANION PETS", "TECH CHIPS"]
    active_tab, status_msg, status_col, save_mode = "PILOTS", "", CYAN, False
    tracker, tab_rects = UITapTracker(), [pygame.Rect(44 + i * 400, 96, 388, 48) for i in range(3)]
    pre_rects = [pygame.Rect(44 + i * 136, HEIGHT - 52, 128, 40) for i in range(3)]
    save_tog_r, sv = pygame.Rect(456, HEIGHT - 52, 162, 40), ScrollView(pygame.Rect(44, 156, WIDTH - 88, HEIGHT - 224))
    arm_ic = get_ui_icon(assets, "nav_armory", 28)
    chip_ics = {cid: get_ui_icon(assets, f"chip_{cid}", 52) for cid in CHIPS_CONFIG}

    while True:
        draw_screen_bg(canvas, assets, use_bg, dim_alpha=105, use_lobby=True)
        ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, "SQUADRON ARMORY", "< BACK", f"SHARDS: {db.get('shards', 0)} | CORES: {db.get('gems', 0)}", GOLD, ppos)
        for ti, (tr, tname) in enumerate(zip(tab_rects, tabs)):
            act = (tname == active_tab)
            draw_aaa_btn(canvas, tr, tname, fonts["btn"], GOLD if act else GRAY, (28, 46, 84) if act else PANEL_BG, GOLD if act else WHITE, pressed=bool(ppos and tr.collidepoint(*ppos)), icon_surf=arm_ic if ti == 0 else None)

        actions = []
        if active_tab == "PILOTS":
            items = list(PILOTS_CONFIG.items()); sv.set_content_height(((len(items) + 1) // 2) * 234 + 12)
            eq_p, ul_p, pilots_art = db.get("equipped_pilot", "pilot_nova"), db.get("unlocked_pilots", ["pilot_nova"]), assets.get("pilots") or {}
            canvas.set_clip(sv.rect)
            for i, (pid, pcfg) in enumerate(items):
                card = pygame.Rect(52 + (i % 2) * 594, int(162 + (i // 2) * 234 - sv.scroll_y), 576, 214)
                eq, unl = (pid == eq_p), (pid in ul_p or pcfg["cost"] <= 0); col = GREEN if eq else pcfg["color"]
                draw_aaa_card(canvas, card, col, eq, 14, 225 if eq else 198)
                av = pilots_art.get(pid, {}).get("lg")
                if av:
                    av_r = pygame.Rect(card.x + 20, card.y + 32, 144, 144); pygame.draw.rect(canvas, col, av_r.inflate(4, 4), 2, border_radius=10); canvas.blit(av, av_r.topleft)
                canvas.blit(fit_surf(pcfg["name"], fonts["h2"], col, 360), (card.x + 184, card.y + 22))
                dy = card.y + 64
                for ln in wrap_text(pcfg["perk"], fonts["small"], 366, 2): canvas.blit(fit_surf(ln, fonts["small"], WHITE, 366), (card.x + 184, dy)); dy += 26
                b_txt = "EQUIPPED" if eq else ("EQUIP PILOT" if unl else f"UNLOCK ({pcfg['cost']} {'CORES' if pcfg['currency'] == 'gems' else 'SHARDS'})")
                btn = pygame.Rect(card.x + 184, card.bottom - 64, 366, 48); draw_aaa_btn(canvas, btn, b_txt, fonts["ui_bold"], GREEN if eq else col, pressed=bool(ppos and btn.collidepoint(*ppos)))
                actions.append((btn, ("pilot", pid), sv.rect))
            canvas.set_clip(None); sv.draw_scrollbar(canvas, CYAN)
        elif active_tab == "COMPANION PETS":
            items = list(PETS_CONFIG.items()); sv.set_content_height(((len(items) + 1) // 2) * 234 + 12)
            eq_pet, ul_pet, pets_art = db.get("equipped_pet", "wingman"), db.get("unlocked_pets", ["none", "wingman"]), assets.get("pets") or {}
            canvas.set_clip(sv.rect)
            for i, (pid, pcfg) in enumerate(items):
                card = pygame.Rect(52 + (i % 2) * 594, int(162 + (i // 2) * 234 - sv.scroll_y), 576, 214)
                eq, unl = (pid == eq_pet), (pid in ul_pet or pcfg["cost"] <= 0); col = GREEN if eq else pcfg["color"]
                draw_aaa_card(canvas, card, col, eq, 14, 225 if eq else 198)
                pr = pets_art.get(pid, {}).get("prev")
                if pr: canvas.blit(pr, pr.get_rect(center=(card.x + 92, card.centery)).topleft)
                else: pygame.draw.circle(canvas, GRAY, (card.x + 92, card.centery), 36, 2)
                canvas.blit(fit_surf(pcfg["name"], fonts["h2"], col, 360), (card.x + 178, card.y + 22))
                dy = card.y + 64
                for ln in wrap_text(pcfg["desc"], fonts["small"], 370, 2): canvas.blit(fit_surf(ln, fonts["small"], WHITE, 370), (card.x + 178, dy)); dy += 26
                b_txt = "EQUIPPED" if eq else ("EQUIP PET" if unl else f"UNLOCK ({pcfg['cost']} {'CORES' if pcfg['currency'] == 'gems' else 'SHARDS'})")
                btn = pygame.Rect(card.x + 178, card.bottom - 64, 370, 48); draw_aaa_btn(canvas, btn, b_txt, fonts["ui_bold"], GREEN if eq else col, pressed=bool(ppos and btn.collidepoint(*ppos)))
                actions.append((btn, ("pet", pid), sv.rect))
            canvas.set_clip(None); sv.draw_scrollbar(canvas, GREEN)
        else:
            eq_chips, ul_chips, items = db.get("equipped_chips", []), db.get("unlocked_chips", []), list(CHIPS_CONFIG.items())
            sv.set_content_height(58 + ((len(items) + 1) // 2) * 162); canvas.set_clip(sv.rect); y0 = int(160 - sv.scroll_y)
            canvas.blit(fit_surf(f"EQUIPPED MODULES: {len(eq_chips)} / 4 SLOTS ACTIVE", fonts["h2"], GOLD, WIDTH - 120), (52, y0))
            for i, (cid, ccfg) in enumerate(items):
                card = pygame.Rect(52 + (i % 2) * 594, y0 + 42 + (i // 2) * 162, 576, 146)
                eq, unl = cid in eq_chips, cid in ul_chips; col = GREEN if eq else ccfg["col"]
                draw_aaa_card(canvas, card, col, eq, 12, 225 if eq else 198)
                slot_r = pygame.Rect(card.x + 14, card.centery - 34, 68, 68); draw_glass_panel(canvas, slot_r, col, 230, 10)
                if chip_ics.get(cid): canvas.blit(chip_ics[cid], chip_ics[cid].get_rect(center=slot_r.center).topleft)
                tx = slot_r.right + 14
                canvas.blit(fit_surf(f"[{ccfg['slot']}] {ccfg['name']}", fonts["ui_bold"], col, 294), (tx, card.y + 18))
                dy = card.y + 54
                for ln in wrap_text(ccfg["desc"], fonts["small"], 292, 2): canvas.blit(fit_surf(ln, fonts["small"], WHITE, 292), (tx, dy)); dy += 24
                btn = pygame.Rect(card.right - 166, card.centery - 26, 150, 52)
                draw_aaa_btn(canvas, btn, "ACTIVE" if eq else ("EQUIP" if unl else f"{ccfg['cost']} SH"), fonts["ui_bold"], GREEN if eq else col, (16, 56, 42) if eq else PANEL_BG, pressed=bool(ppos and btn.collidepoint(*ppos)))
                actions.append((btn, ("chip", cid), sv.rect))
            canvas.set_clip(None); sv.draw_scrollbar(canvas, MAGENTA)

        draw_glass_panel(canvas, pygame.Rect(0, HEIGHT - 60, WIDTH, 60), CYAN, 190, cut=0)
        presets = db.setdefault("presets", [{}, {}, {}])
        for pi, pr in enumerate(pre_rects): draw_aaa_btn(canvas, pr, f"{'SAVE' if save_mode else 'LOAD'} P{pi+1}", fonts["tiny"], GOLD if save_mode else (GREEN if (pi < len(presets) and presets[pi]) else GRAY))
        draw_aaa_btn(canvas, save_tog_r, "SAVE MODE: ON" if save_mode else "EDIT PRESETS", fonts["tiny"], ORANGE if save_mode else CYAN)
        bond = SQUAD_BONDS.get((db.get("equipped_pilot", "pilot_nova"), db.get("equipped_pet", "wingman")))
        if status_msg:
            sm = fit_surf(status_msg, fonts["small"], status_col, 580); canvas.blit(sm, (WIDTH - 44 - sm.get_width(), HEIGHT - 42))
        elif bond:
            bt = fit_surf(f"BOND ACTIVE: {bond['name']} ({bond['desc']})", fonts["tiny"], GOLD, 590); canvas.blit(bt, (WIDTH - 44 - bt.get_width(), HEIGHT - 40))

        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx, [sv])
        if quit_req: return QUIT_TOKEN
        if back_req: sfx.play("click"); return None
        if tap:
            if hit_tap(back_r, tap): sfx.play("click"); return None
            if hit_tap(save_tog_r, tap): save_mode = not save_mode; sfx.play("click"); continue
            for pi, pr in enumerate(pre_rects):
                if hit_tap(pr, tap):
                    presets = db.setdefault("presets", [{}, {}, {}])
                    while len(presets) < 3: presets.append({})
                    if save_mode:
                        presets[pi] = {"pilot": db.get("equipped_pilot", "pilot_nova"), "pet": db.get("equipped_pet", "wingman"), "chips": list(db.get("equipped_chips", []))}
                        save_db(db); save_mode = False; status_msg, status_col = f"SAVED PRESET P{pi+1}!", GREEN; sfx.play("upgrade")
                    elif presets[pi]:
                        db["equipped_pilot"], db["equipped_pet"], db["equipped_chips"] = presets[pi].get("pilot", "pilot_nova"), presets[pi].get("pet", "wingman"), list(presets[pi].get("chips", []))
                        save_db(db); status_msg, status_col = f"LOADED PRESET P{pi+1}!", CYAN; sfx.play("win")
                    else: status_msg, status_col = f"PRESET P{pi+1} EMPTY", GRAY; sfx.play("error")
                    break
            for tr, tname in zip(tab_rects, tabs):
                if hit_tap(tr, tap): active_tab, sv.scroll_y, status_msg = tname, 0.0, ""; sfx.play("click"); break
            for rect, (kind, val), clip_r in actions:
                if hit_tap(rect, tap, slop=6, clip_rect=clip_r):
                    ok, status_msg = (unlock_or_equip_pilot if kind == "pilot" else (unlock_or_equip_pet if kind == "pet" else unlock_or_toggle_chip))(db, val)
                    status_col = GREEN if ok else RED; sfx.play("upgrade" if ok else "error"); break
        clock.tick(60)
