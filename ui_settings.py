import math
import pygame
from config import (
    WIDTH, HEIGHT, PANEL_BG, CYAN, GREEN, YELLOW,
    ORANGE, RED, WHITE, GRAY, GOLD,
)
from storage import save_settings
from network_guard import get_ad_guard
from ui_menus import draw_btn


def settings_and_hud_screen(screen, canvas, viewport, clock, assets, settings, sfx, touch_ctrl):
    fonts = assets["fonts"]
    guard = get_ad_guard(settings)
    guard.refresh_async(force=True)
    back_rect = pygame.Rect(34, 24, 150, 44)
    edit_hud_rect = pygame.Rect(WIDTH - 295, 24, 260, 44)
    secret_hdr_rect = pygame.Rect(WIDTH // 2 - 220, 14, 440, 56)
    dragging_zone = None
    hud_edit_mode = False
    shield_modal = False
    secret_taps = 0
    shield_note = ""

    rows = [
        ("sfx_volume", "SFX VOLUME"),
        ("bgm_volume", "MUSIC (BGM) VOLUME"),
        ("muted", "MUTE ALL AUDIO"),
        ("auto_fire", "AUTO-FIRE WEAPONS"),
        ("aim_assist", "SMART AIM ASSIST"),
        ("joystick_type", "JOYSTICK MODE"),
        ("camera_mode", "CAMERA TRACKING"),
        ("gfx_quality", "GRAPHICS QUALITY"),
        ("hud_scale", "TOUCH HUD SIZE"),
        ("hud_opacity", "TOUCH HUD OPACITY"),
    ]
    row_rects = [pygame.Rect(80, 96 + i * 58, WIDTH - 160, 48) for i in range(len(rows))]

    while True:
        canvas.fill((6, 10, 22))
        if shield_modal:
            box = pygame.Rect(WIDTH // 2 - 310, HEIGHT // 2 - 210, 620, 420)
            pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
            pygame.draw.rect(canvas, GOLD, box, width=2, border_radius=16)
            st_title = fonts["h1"].render("DEVELOPER AD-SHIELD", True, GOLD)
            canvas.blit(st_title, (box.centerx - st_title.get_width() // 2, box.y + 22))

            net_lbl, ip_lbl, blocked, mode_lbl = guard.get_status_summary()
            info1 = fonts["hud"].render(f"NETWORK: {net_lbl}   |   IP: {ip_lbl}", True, CYAN)
            info2 = fonts["ui_bold"].render(f"STATUS: {mode_lbl}", True, GREEN if blocked else ORANGE)
            canvas.blit(info1, (box.centerx - info1.get_width() // 2, box.y + 78))
            canvas.blit(info2, (box.centerx - info2.get_width() // 2, box.y + 114))

            own_r = pygame.Rect(box.x + 50, box.y + 162, 520, 50)
            add_r = pygame.Rect(box.x + 50, box.y + 224, 520, 50)
            clr_r = pygame.Rect(box.x + 50, box.y + 286, 250, 48)
            cls_r = pygame.Rect(box.right - 300, box.y + 286, 250, 48)

            own_on = guard.is_owner()
            draw_btn(canvas, own_r, f"OWNER DEVICE (ALWAYS NO-ADS): {'ON' if own_on else 'OFF'}", fonts["ui_bold"], GREEN if own_on else GRAY)
            draw_btn(canvas, add_r, "MARK CURRENT WI-FI AS HOME SAFE", fonts["ui_bold"], CYAN)
            draw_btn(canvas, clr_r, f"CLEAR WI-FIS ({len(settings.get('safe_wifi_ips', []))})", fonts["small"], RED)
            draw_btn(canvas, cls_r, "SAVE & CLOSE", fonts["ui_bold"], GOLD)

            if shield_note:
                nt = fonts["small"].render(shield_note, True, YELLOW)
                canvas.blit(nt, (box.centerx - nt.get_width() // 2, box.bottom - 52))

            viewport.present(screen, canvas)
            clicked = None
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    save_settings(settings)
                    return
                if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                    clicked = viewport.screen_to_logical(*ev.pos)
                elif ev.type == pygame.FINGERUP:
                    clicked = viewport.norm_to_logical(ev.x, ev.y)
            if clicked:
                lx, ly = clicked
                if own_r.collidepoint(lx, ly):
                    guard.set_owner_mode(not own_on)
                    shield_note = "OWNER MODE ENABLED" if not own_on else "OWNER MODE DISABLED"
                    sfx.play("win")
                elif add_r.collidepoint(lx, ly):
                    _, shield_note = guard.register_current_wifi()
                    sfx.play("win")
                elif clr_r.collidepoint(lx, ly):
                    guard.clear_saved_wifis()
                    shield_note = "SAVED WI-FI LIST CLEARED"
                    sfx.play("click")
                elif cls_r.collidepoint(lx, ly):
                    save_settings(settings)
                    shield_modal = False
                    sfx.play("click")
            clock.tick(60)
            continue

        if hud_edit_mode:
            t1 = fonts["h2"].render("DRAG TOUCH BUTTONS TO REPOSITION", True, GOLD)
            canvas.blit(t1, (WIDTH // 2 - t1.get_width() // 2, 24))
            done_r = pygame.Rect(WIDTH // 2 - 195, HEIGHT - 70, 185, 46)
            rst_r = pygame.Rect(WIDTH // 2 + 10, HEIGHT - 70, 185, 46)
            draw_btn(canvas, done_r, "SAVE HUD", fonts["ui_bold"], GREEN)
            draw_btn(canvas, rst_r, "RESET", fonts["ui_bold"], ORANGE)
            touch_ctrl.draw(canvas, fonts, None, edit_mode=True)
            viewport.present(screen, canvas)

            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    save_settings(settings)
                    return
                pos, is_down, is_up = None, False, False
                if ev.type == pygame.FINGERDOWN:
                    pos, is_down = viewport.norm_to_logical(ev.x, ev.y), True
                elif ev.type == pygame.FINGERMOTION and dragging_zone:
                    pos = viewport.norm_to_logical(ev.x, ev.y)
                elif ev.type == pygame.FINGERUP:
                    pos, is_up = viewport.norm_to_logical(ev.x, ev.y), True
                elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and not getattr(ev, "touch", False):
                    pos, is_down = viewport.screen_to_logical(*ev.pos), True
                elif ev.type == pygame.MOUSEMOTION and dragging_zone and not getattr(ev, "touch", False):
                    pos = viewport.screen_to_logical(*ev.pos)
                elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                    pos, is_up = viewport.screen_to_logical(*ev.pos), True

                if pos:
                    lx, ly = pos
                    if is_down:
                        if done_r.collidepoint(lx, ly):
                            hud_edit_mode = False
                            save_settings(settings)
                            sfx.play("win")
                        elif rst_r.collidepoint(lx, ly):
                            touch_ctrl.reset_custom_zones()
                            sfx.play("click")
                        else:
                            for zname, (zx, zy, zr) in touch_ctrl.get_all_zones().items():
                                if math.hypot(lx - zx, ly - zy) <= zr * 1.3:
                                    dragging_zone = zname
                                    break
                    elif is_up:
                        dragging_zone = None
                    elif dragging_zone:
                        touch_ctrl.update_zone(dragging_zone, lx, ly)
            clock.tick(60)
            continue

        draw_btn(canvas, back_rect, "< SAVE & BACK", fonts["ui_bold"], GREEN)
        hdr = fonts["h1"].render("SETTINGS & CONTROLS", True, CYAN)
        canvas.blit(hdr, (WIDTH // 2 - hdr.get_width() // 2, 22))
        draw_btn(canvas, edit_hud_rect, "CUSTOMIZE TOUCH HUD", fonts["small"], GOLD)

        for rect, (key, label) in zip(row_rects, rows):
            pygame.draw.rect(canvas, PANEL_BG, rect, border_radius=10)
            pygame.draw.rect(canvas, GRAY, rect, width=1, border_radius=10)
            ls = fonts["ui_bold"].render(label, True, WHITE)
            canvas.blit(ls, (rect.x + 24, rect.centery - ls.get_height() // 2))
            val = settings.get(key)
            if isinstance(val, float):
                v_txt = f"{int(round(val * 100))}%"
            elif isinstance(val, bool):
                v_txt = "ENABLED" if val else "OFF"
            else:
                v_txt = str(val).upper()
            vs = fonts["ui_bold"].render(f"<  {v_txt}  >", True, CYAN)
            canvas.blit(vs, (rect.right - vs.get_width() - 28, rect.centery - vs.get_height() // 2))

        viewport.present(screen, canvas)
        clicked = None
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE):
                save_settings(settings)
                return
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked = viewport.norm_to_logical(ev.x, ev.y)

        if clicked:
            lx, ly = clicked
            if secret_hdr_rect.collidepoint(lx, ly):
                secret_taps += 1
                if secret_taps >= 5:
                    secret_taps = 0
                    shield_modal = True
                    guard.refresh_async(force=True)
                    sfx.play("achievement")
                continue
            if back_rect.collidepoint(lx, ly):
                save_settings(settings)
                sfx.play("click")
                return
            if edit_hud_rect.collidepoint(lx, ly):
                hud_edit_mode = True
                sfx.play("click")
                continue
            for rect, (key, _) in zip(row_rects, rows):
                if rect.collidepoint(lx, ly):
                    if key == "sfx_volume":
                        nv = round((settings["sfx_volume"] + 0.25) % 1.25, 2)
                        settings["sfx_volume"] = 0.0 if nv > 1.0 else nv
                        sfx.set_volume(settings["sfx_volume"])
                    elif key == "bgm_volume":
                        nv = round((settings.get("bgm_volume", 0.45) + 0.25) % 1.25, 2)
                        settings["bgm_volume"] = 0.0 if nv > 1.0 else nv
                        sfx.set_bgm_volume(settings["bgm_volume"])
                        if settings["bgm_volume"] > 0:
                            sfx.play_bgm("menu")
                    elif key == "muted":
                        settings["muted"] = not settings["muted"]
                        sfx.set_muted(settings["muted"])
                    elif key in ("auto_fire", "aim_assist"):
                        settings[key] = not bool(settings.get(key, True))
                    elif key == "joystick_type":
                        settings[key] = "FIXED" if settings.get(key) == "FLOATING" else "FLOATING"
                    elif key == "camera_mode":
                        settings[key] = "ARENA" if settings.get(key) == "FOLLOW" else "FOLLOW"
                    elif key == "gfx_quality":
                        order = ["HIGH", "ULTRA", "BATTERY"]
                        cur = settings.get(key, "HIGH")
                        settings[key] = order[(order.index(cur) + 1) % len(order)] if cur in order else "HIGH"
                    elif key == "hud_scale":
                        opts = [0.8, 1.0, 1.2, 1.35]
                        cur = float(settings.get(key, 1.0))
                        idx = min(range(len(opts)), key=lambda i: abs(opts[i] - cur))
                        settings[key] = opts[(idx + 1) % len(opts)]
                    elif key == "hud_opacity":
                        opts = [0.45, 0.65, 0.78, 0.95]
                        cur = float(settings.get(key, 0.78))
                        idx = min(range(len(opts)), key=lambda i: abs(opts[i] - cur))
                        settings[key] = opts[(idx + 1) % len(opts)]
                    touch_ctrl.sync_from_settings()
                    sfx.play("click")
                    break
        clock.tick(60)


def pause_modal(screen, canvas, viewport, clock, fonts, sfx, settings, touch_ctrl):
    snapshot = canvas.copy()
    box = pygame.Rect(WIDTH // 2 - 220, HEIGHT // 2 - 175, 440, 350)
    res_r = pygame.Rect(box.x + 50, box.y + 84, 340, 52)
    af_r = pygame.Rect(box.x + 50, box.y + 150, 340, 52)
    rst_r = pygame.Rect(box.x + 50, box.y + 216, 340, 52)
    menu_r = pygame.Rect(box.x + 50, box.y + 282, 340, 52)

    while True:
        canvas.blit(snapshot, (0, 0))
        dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        dim.fill((4, 6, 14, 185))
        canvas.blit(dim, (0, 0))
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
        pygame.draw.rect(canvas, CYAN, box, width=2, border_radius=16)
        pt = fonts["h1"].render("SYSTEM PAUSED", True, CYAN)
        canvas.blit(pt, (box.centerx - pt.get_width() // 2, box.y + 22))

        af_on = bool(settings.get("auto_fire", True))
        draw_btn(canvas, res_r, "RESUME COMBAT", fonts["ui_bold"], GREEN)
        draw_btn(canvas, af_r, f"AUTO-FIRE: {'ON' if af_on else 'OFF'}", fonts["ui_bold"], YELLOW if af_on else GRAY)
        draw_btn(canvas, rst_r, "RESTART MATCH", fonts["ui_bold"], ORANGE)
        draw_btn(canvas, menu_r, "ABORT TO MENU", fonts["ui_bold"], RED)

        viewport.present(screen, canvas)
        clicked = None
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return "MENU"
            if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_ESCAPE, pygame.K_p):
                return "RESUME"
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked = viewport.norm_to_logical(ev.x, ev.y)
        if clicked:
            lx, ly = clicked
            if res_r.collidepoint(lx, ly):
                sfx.play("click")
                return "RESUME"
            if af_r.collidepoint(lx, ly):
                settings["auto_fire"] = not af_on
                save_settings(settings)
                sfx.play("click")
            elif rst_r.collidepoint(lx, ly):
                sfx.play("click")
                return "RESTART"
            elif menu_r.collidepoint(lx, ly):
                sfx.play("click")
                return "MENU"
        clock.tick(60)
