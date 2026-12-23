import pygame
from assets_loader import draw_screen_bg
from config import (
    WIDTH, HEIGHT, PANEL_BG, CYAN, YELLOW, GREEN, MAGENTA, RED, WHITE, GRAY, GOLD, ORANGE,
    PILOTS_CONFIG, PETS_CONFIG, CHIPS_CONFIG, SQUAD_BONDS,
)
from lifecycle import QUIT_TOKEN
from progression import unlock_or_equip_pilot, unlock_or_equip_pet, unlock_or_toggle_chip
from storage import load_settings, save_db
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, draw_safe_header, ScrollView, UITapTracker, hit_tap


def loadout_armory_screen(screen, canvas, viewport, clock, assets, db, sfx, settings=None, bg_idx=None):
    fonts = assets["fonts"]
    ui_icons = assets.get("ui_icons") or {}
    use_bg = int(bg_idx if bg_idx is not None else (settings.get("bg_idx", 0) if settings else load_settings().get("bg_idx", 0)))
    tabs = ["PILOTS", "COMPANION PETS", "TECH CHIPS"]
    active_tab, status_msg, status_col = "PILOTS", "", CYAN
    tracker = UITapTracker()
    tab_rects = [pygame.Rect(44 + i * 400, 96, 388, 48) for i in range(3)]
    save_mode = False
    pre_rects = [pygame.Rect(44 + i * 140, HEIGHT - 50, 130, 38) for i in range(3)]
    save_tog_r = pygame.Rect(468, HEIGHT - 50, 150, 38)
    sv = ScrollView(pygame.Rect(44, 156, WIDTH - 88, HEIGHT - 208))

    while True:
        draw_screen_bg(canvas, assets, use_bg, dim_alpha=115, use_lobby=True)
        ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, "SQUADRON ARMORY", "< BACK", f"SHARDS: {db.get('shards', 0)} | CORES: {db.get('gems', 0)}", YELLOW, ppos)
        for tr, tname in zip(tab_rects, tabs):
            act = (tname == active_tab)
            draw_aaa_btn(canvas, tr, tname, fonts["ui_bold"], GOLD if act else GRAY, (28, 42, 76) if act else PANEL_BG, GOLD if act else WHITE, pressed=bool(ppos and tr.collidepoint(*ppos)))

        actions = []
        if active_tab == "PILOTS":
            items = list(PILOTS_CONFIG.items())
            sv.set_content_height(((len(items) + 1) // 2) * 238 + 12)
            eq_p, ul_p = db.get("equipped_pilot", "pilot_nova"), db.get("unlocked_pilots", ["pilot_nova"])
            pilots_art = assets.get("pilots") or {}
            canvas.set_clip(sv.rect)
            for i, (pid, pcfg) in enumerate(items):
                c, r = i % 2, i // 2
                card = pygame.Rect(52 + c * 594, int(162 + r * 238 - sv.scroll_y), 576, 218)
                eq, unl = (pid == eq_p), (pid in ul_p or pcfg["cost"] <= 0)
                col = GREEN if eq else pcfg["color"]
                pygame.draw.rect(canvas, (22, 34, 62) if eq else PANEL_BG, card, border_radius=14)
                pygame.draw.rect(canvas, col, card, width=3 if eq else 2, border_radius=14)
                av = pilots_art.get(pid, {}).get("lg")
                if av:
                    av_r = pygame.Rect(card.x + 20, card.y + 34, 144, 144)
                    pygame.draw.rect(canvas, col, av_r.inflate(4, 4), 2, border_radius=10)
                    canvas.blit(av, av_r.topleft)
                canvas.blit(fit_surf(pcfg["name"], fonts["h2"], col, 360), (card.x + 184, card.y + 24))
                dy = card.y + 66
                for ln in wrap_text(pcfg["perk"], fonts["hud"], 366, 2):
                    canvas.blit(fit_surf(ln, fonts["hud"], WHITE, 366), (card.x + 184, dy)); dy += 28
                b_txt = "EQUIPPED" if eq else ("EQUIP PILOT" if unl else f"UNLOCK ({pcfg['cost']} {'CORES' if pcfg['currency'] == 'gems' else 'SHARDS'})")
                btn = pygame.Rect(card.x + 184, card.bottom - 66, 366, 48)
                draw_aaa_btn(canvas, btn, b_txt, fonts["ui_bold"], GREEN if eq else col, pressed=bool(ppos and btn.collidepoint(*ppos)))
                actions.append((btn, ("pilot", pid), sv.rect))
            canvas.set_clip(None)
            sv.draw_scrollbar(canvas, CYAN)

        elif active_tab == "COMPANION PETS":
            items = list(PETS_CONFIG.items())
            sv.set_content_height(((len(items) + 1) // 2) * 238 + 12)
            eq_pet, ul_pet = db.get("equipped_pet", "wingman"), db.get("unlocked_pets", ["none", "wingman"])
            pets_art = assets.get("pets") or {}
            canvas.set_clip(sv.rect)
            for i, (pid, pcfg) in enumerate(items):
                c, r = i % 2, i // 2
                card = pygame.Rect(52 + c * 594, int(162 + r * 238 - sv.scroll_y), 576, 218)
                eq, unl = (pid == eq_pet), (pid in ul_pet or pcfg["cost"] <= 0)
                col = GREEN if eq else pcfg["color"]
                pygame.draw.rect(canvas, (22, 34, 62) if eq else PANEL_BG, card, border_radius=14)
                pygame.draw.rect(canvas, col, card, width=3 if eq else 2, border_radius=14)
                pr = pets_art.get(pid, {}).get("prev")
                if pr:
                    canvas.blit(pr, pr.get_rect(center=(card.x + 92, card.centery)).topleft)
                else:
                    pygame.draw.circle(canvas, GRAY, (card.x + 92, card.centery), 36, 2)
                canvas.blit(fit_surf(pcfg["name"], fonts["h2"], col, 360), (card.x + 178, card.y + 24))
                dy = card.y + 66
                for ln in wrap_text(pcfg["desc"], fonts["hud"], 370, 2):
                    canvas.blit(fit_surf(ln, fonts["hud"], WHITE, 370), (card.x + 178, dy)); dy += 28
                b_txt = "EQUIPPED" if eq else ("EQUIP PET" if unl else f"UNLOCK ({pcfg['cost']} {'CORES' if pcfg['currency'] == 'gems' else 'SHARDS'})")
                btn = pygame.Rect(card.x + 178, card.bottom - 66, 370, 48)
                draw_aaa_btn(canvas, btn, b_txt, fonts["ui_bold"], GREEN if eq else col, pressed=bool(ppos and btn.collidepoint(*ppos)))
                actions.append((btn, ("pet", pid), sv.rect))
            canvas.set_clip(None)
            sv.draw_scrollbar(canvas, GREEN)

        else:
            eq_chips, ul_chips = db.get("equipped_chips", []), db.get("unlocked_chips", [])
            items = list(CHIPS_CONFIG.items())
            sv.set_content_height(60 + ((len(items) + 1) // 2) * 168)
            canvas.set_clip(sv.rect)
            y0 = int(162 - sv.scroll_y)
            canvas.blit(fit_surf(f"EQUIPPED MODULES: {len(eq_chips)} / 4 SLOTS ACTIVE", fonts["h2"], GOLD, WIDTH - 120), (52, y0))
            for i, (cid, ccfg) in enumerate(items):
                c, r = i % 2, i // 2
                card = pygame.Rect(52 + c * 594, y0 + 44 + r * 168, 576, 150)
                eq, unl = cid in eq_chips, cid in ul_chips
                col = GREEN if eq else ccfg["col"]
                pygame.draw.rect(canvas, (22, 36, 64) if eq else PANEL_BG, card, border_radius=12)
                pygame.draw.rect(canvas, col, card, width=3 if eq else 1, border_radius=12)
                ch_ic = ui_icons.get(f"chip_{cid}")
                tx = card.x + (86 if ch_ic else 20)
                if ch_ic:
                    pygame.draw.rect(canvas, (14, 22, 40), (card.x + 14, card.centery - 30, 60, 60), border_radius=10)
                    pygame.draw.rect(canvas, col, (card.x + 14, card.centery - 30, 60, 60), 1, border_radius=10)
                    canvas.blit(ch_ic, ch_ic.get_rect(center=(card.x + 44, card.centery)).topleft)
                canvas.blit(fit_surf(f"[{ccfg['slot']}] {ccfg['name']}", fonts["ui_bold"], col, 300), (tx, card.y + 16))
                dy = card.y + 52
                for ln in wrap_text(ccfg["desc"], fonts["small"], 290, 2):
                    canvas.blit(fit_surf(ln, fonts["small"], WHITE, 290), (tx, dy)); dy += 24
                b_txt = "UNEQUIP" if eq else ("EQUIP" if unl else f"{ccfg['cost']} SH")
                btn = pygame.Rect(card.right - 178, card.centery - 26, 160, 52)
                draw_aaa_btn(canvas, btn, b_txt, fonts["ui_bold"], GREEN if eq else col, pressed=bool(ppos and btn.collidepoint(*ppos)))
                actions.append((btn, ("chip", cid), sv.rect))
            canvas.set_clip(None)
            sv.draw_scrollbar(canvas, MAGENTA)

        if status_msg:
            sm = fit_surf(status_msg, fonts["ui_bold"], status_col, WIDTH - 140)
            pill = pygame.Rect(WIDTH // 2 - sm.get_width() // 2 - 22, HEIGHT - 46, sm.get_width() + 44, 38)
            pygame.draw.rect(canvas, (10, 16, 32), pill, border_radius=10)
            pygame.draw.rect(canvas, status_col, pill, width=2, border_radius=10)
            canvas.blit(sm, (pill.centerx - sm.get_width() // 2, pill.centery - sm.get_height() // 2))

        bond = SQUAD_BONDS.get((db.get("equipped_pilot", "pilot_nova"), db.get("equipped_pet", "wingman")))
        if bond:
            bt = fit_surf(f"BOND ACTIVE: {bond['name']} ({bond['desc']})", fonts["tiny"], GOLD, 580)
            canvas.blit(bt, (WIDTH - 44 - bt.get_width(), HEIGHT - 42))
        presets = db.setdefault("presets", [{}, {}, {}])
        for pi, pr in enumerate(pre_rects):
            has_p = bool(pi < len(presets) and presets[pi])
            draw_aaa_btn(canvas, pr, f"{'SAVE' if save_mode else 'LOAD'} P{pi+1}", fonts["tiny"], GOLD if save_mode else (GREEN if has_p else GRAY))
        draw_aaa_btn(canvas, save_tog_r, "SAVE MODE: ON" if save_mode else "EDIT PRESETS", fonts["tiny"], ORANGE if save_mode else CYAN)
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
                        db["equipped_pilot"] = presets[pi].get("pilot", "pilot_nova"); db["equipped_pet"] = presets[pi].get("pet", "wingman"); db["equipped_chips"] = list(presets[pi].get("chips", []))
                        save_db(db); status_msg, status_col = f"LOADED PRESET P{pi+1}!", CYAN; sfx.play("win")
                    else: status_msg, status_col = f"PRESET P{pi+1} EMPTY — TAP EDIT PRESETS", GRAY; sfx.play("error")
                    break
            for tr, tname in zip(tab_rects, tabs):
                if hit_tap(tr, tap): active_tab, sv.scroll_y, status_msg = tname, 0.0, ""; sfx.play("click"); break
            for rect, (kind, val), clip_r in actions:
                if hit_tap(rect, tap, slop=6, clip_rect=clip_r):
                    if kind == "pilot": ok, status_msg = unlock_or_equip_pilot(db, val)
                    elif kind == "pet": ok, status_msg = unlock_or_equip_pet(db, val)
                    else: ok, status_msg = unlock_or_toggle_chip(db, val)
                    status_col = GREEN if ok else RED
                    sfx.play("upgrade" if ok else "error"); break
        clock.tick(60)
