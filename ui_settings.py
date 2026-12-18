import math
import pygame
from assets_loader import draw_screen_bg
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GREEN, YELLOW, ORANGE, RED, WHITE, GRAY, GOLD
from storage import save_settings
from monetization import get_ad_manager
from network_guard import get_ad_guard
from ui_menus import draw_btn
from lifecycle import (
    PRIVACY_POLICY_URL, handle_common_event, is_back_event,
    open_external_url, QUIT_TOKEN,
)


def settings_and_hud_screen(screen, canvas, viewport, clock, assets, settings, sfx, touch_ctrl):
    fonts = assets["fonts"]
    bgs = assets.get("bgs") or []
    guard = get_ad_guard()
    guard.refresh_async(force=True)
    back_rect = pygame.Rect(30, 24, 185, 44)
    edit_hud_rect = pygame.Rect(WIDTH - 285, 24, 255, 44)
    policy_rect = pygame.Rect(WIDTH // 2 - 170, HEIGHT - 48, 340, 36)
    hud_edit_mode = False

    rows = [
        ("bg_idx", "BACKGROUND SECTOR"),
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
        ("ad_consent", "AD PREFERENCES"),
    ]
    row_rects = [pygame.Rect(80, 84 + i * 48, WIDTH - 160, 41) for i in range(len(rows))]

    while True:
        draw_screen_bg(canvas, assets, settings.get("bg_idx", 0), dim_alpha=125)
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
                if handle_common_event(ev, sfx, viewport):
                    touch_ctrl._drag_role = None
                    save_settings(settings)
                    return QUIT_TOKEN
                if is_back_event(ev):
                    touch_ctrl._drag_role = None
                    hud_edit_mode = False
                    save_settings(settings)
                    sfx.play("click")
                    break
                pos, is_down, is_up = None, False, False
                if ev.type == pygame.FINGERDOWN:
                    pos, is_down = viewport.norm_to_logical(ev.x, ev.y), True
                elif ev.type == pygame.FINGERMOTION and touch_ctrl._drag_role:
                    pos = viewport.norm_to_logical(ev.x, ev.y)
                elif ev.type == pygame.FINGERUP:
                    pos, is_up = viewport.norm_to_logical(ev.x, ev.y), True
                elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and not getattr(ev, "touch", False):
                    pos, is_down = viewport.screen_to_logical(*ev.pos), True
                elif ev.type == pygame.MOUSEMOTION and touch_ctrl._drag_role and not getattr(ev, "touch", False):
                    pos = viewport.screen_to_logical(*ev.pos)
                elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                    pos, is_up = viewport.screen_to_logical(*ev.pos), True
                if pos:
                    lx, ly = pos
                    if is_down:
                        if done_r.collidepoint(lx, ly):
                            touch_ctrl._drag_role = None
                            hud_edit_mode = False
                            save_settings(settings)
                            sfx.play("win")
                        elif rst_r.collidepoint(lx, ly):
                            touch_ctrl._drag_role = None
                            touch_ctrl.reset_custom_zones()
                            sfx.play("click")
                        else:
                            for zname, (zx, zy, zr) in touch_ctrl.get_all_zones().items():
                                if math.hypot(lx - zx, ly - zy) <= zr * 1.3:
                                    touch_ctrl._drag_role = zname
                                    break
                    elif is_up:
                        touch_ctrl._drag_role = None
                        save_settings(settings)
                    elif touch_ctrl._drag_role:
                        touch_ctrl.update_zone(touch_ctrl._drag_role, lx, ly)
            clock.tick(60)
            continue

        draw_btn(canvas, back_rect, "< SAVE & BACK", fonts["ui_bold"], GREEN)
        hdr = fonts["h1"].render("SETTINGS & CONTROLS", True, CYAN)
        canvas.blit(hdr, (WIDTH // 2 - hdr.get_width() // 2, 24))
        draw_btn(canvas, edit_hud_rect, "CUSTOMIZE TOUCH HUD", fonts["small"], GOLD)

        for rect, (key, label) in zip(row_rects, rows):
            pygame.draw.rect(canvas, PANEL_BG, rect, border_radius=10)
            pygame.draw.rect(canvas, CYAN if key == "bg_idx" else GRAY, rect, width=1, border_radius=10)
            ls = fonts["ui_bold"].render(label, True, WHITE)
            canvas.blit(ls, (rect.x + 24, rect.centery - ls.get_height() // 2))
            val = settings.get(key)
            if key == "bg_idx":
                if bgs:
                    bi = int(settings.get("bg_idx", 0)) % len(bgs)
                    v_txt = f"{bgs[bi][0]} ({bi + 1}/{len(bgs)})"
                else:
                    v_txt = "DEFAULT"
            elif isinstance(val, bool):
                v_txt = "ENABLED" if val else "OFF"
            elif isinstance(val, float):
                v_txt = f"{int(round(val * 100))}%"
            elif key == "ad_consent":
                v_txt = "NON-PERSONALIZED" if val == "non_personalized" else "PERSONALIZED"
            else:
                v_txt = str(val).upper()
            vs = fonts["hud"].render(f"<  {v_txt}  >", True, CYAN)
            canvas.blit(vs, (rect.right - vs.get_width() - 28, rect.centery - vs.get_height() // 2))

        dev_s = fonts["tiny"].render(f"DEV ID: {guard.get_device_id()}", True, GRAY)
        canvas.blit(dev_s, (80, HEIGHT - 36))
        net_s = fonts["tiny"].render(f"NET: {guard.detect_transport().upper()} | {guard.last_mode.upper()}", True, GREEN if not guard.is_ads_allowed() else GRAY)
        canvas.blit(net_s, (WIDTH - 80 - net_s.get_width(), HEIGHT - 36))
        draw_btn(canvas, policy_rect, "PRIVACY POLICY", fonts["small"], GRAY)
        viewport.present(screen, canvas)

        clicked = None
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport):
                save_settings(settings)
                return QUIT_TOKEN
            if is_back_event(ev):
                save_settings(settings)
                return None
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked = viewport.norm_to_logical(ev.x, ev.y)
        if clicked:
            lx, ly = clicked
            if back_rect.collidepoint(lx, ly):
                save_settings(settings)
                sfx.play("click")
                return None
            if edit_hud_rect.collidepoint(lx, ly):
                hud_edit_mode = True
                sfx.play("click")
                continue
            if policy_rect.collidepoint(lx, ly):
                open_external_url(PRIVACY_POLICY_URL)
                sfx.play("click")
                continue
            for rect, (key, _) in zip(row_rects, rows):
                if rect.collidepoint(lx, ly):
                    if key == "bg_idx" and bgs:
                        settings["bg_idx"] = (int(settings.get("bg_idx", 0)) + 1) % len(bgs)
                    elif key == "sfx_volume":
                        nv = round((settings.get("sfx_volume", 0.75) + 0.25) % 1.25, 2)
                        settings["sfx_volume"] = 0.0 if nv > 1.0 else nv
                        sfx.set_volume(settings["sfx_volume"])
                    elif key == "bgm_volume":
                        nv = round((settings.get("bgm_volume", 0.45) + 0.25) % 1.25, 2)
                        settings["bgm_volume"] = 0.0 if nv > 1.0 else nv
                        sfx.set_bgm_volume(settings["bgm_volume"])
                        if settings["bgm_volume"] > 0:
                            sfx.play_bgm("menu")
                    elif key == "muted":
                        settings["muted"] = not settings.get("muted", False)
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
                        settings[key] = opts[(min(range(len(opts)), key=lambda i: abs(opts[i] - cur)) + 1) % len(opts)]
                    elif key == "hud_opacity":
                        opts = [0.45, 0.65, 0.78, 0.95]
                        cur = float(settings.get(key, 0.78))
                        settings[key] = opts[(min(range(len(opts)), key=lambda i: abs(opts[i] - cur)) + 1) % len(opts)]
                    elif key == "ad_consent":
                        settings[key] = "non_personalized" if settings.get(key) != "non_personalized" else "personalized"
                        get_ad_manager().apply_consent(settings)
                    touch_ctrl.sync_from_settings()
                    save_settings(settings)
                    sfx.play("click")
                    break
        clock.tick(60)


def pause_modal(screen, canvas, viewport, clock, fonts, sfx, settings, touch_ctrl, assets=None):
    snapshot = canvas.copy()
    dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dim.fill((4, 6, 14, 185))
    bgs = (assets.get("bgs") or []) if assets else []
    bg_changed = False

    if bgs:
        box = pygame.Rect(WIDTH // 2 - 235, HEIGHT // 2 - 210, 470, 420)
        res_r = pygame.Rect(box.x + 45, box.y + 82, 380, 50)
        af_r = pygame.Rect(box.x + 45, box.y + 146, 380, 50)
        bg_r = pygame.Rect(box.x + 45, box.y + 210, 380, 50)
        rst_r = pygame.Rect(box.x + 45, box.y + 274, 380, 50)
        menu_r = pygame.Rect(box.x + 45, box.y + 338, 380, 50)
    else:
        box = pygame.Rect(WIDTH // 2 - 220, HEIGHT // 2 - 175, 440, 350)
        res_r = pygame.Rect(box.x + 50, box.y + 84, 340, 52)
        af_r = pygame.Rect(box.x + 50, box.y + 150, 340, 52)
        bg_r = None
        rst_r = pygame.Rect(box.x + 50, box.y + 216, 340, 52)
        menu_r = pygame.Rect(box.x + 50, box.y + 282, 340, 52)

    while True:
        if bg_changed and bgs:
            draw_screen_bg(canvas, assets, settings.get("bg_idx", 0), dim_alpha=155)
        else:
            canvas.blit(snapshot, (0, 0))
            canvas.blit(dim, (0, 0))
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
        pygame.draw.rect(canvas, CYAN, box, width=2, border_radius=16)
        pt = fonts["h1"].render("SYSTEM PAUSED", True, CYAN)
        canvas.blit(pt, (box.centerx - pt.get_width() // 2, box.y + 22))
        af_on = bool(settings.get("auto_fire", True))
        draw_btn(canvas, res_r, "RESUME COMBAT", fonts["ui_bold"], GREEN)
        draw_btn(canvas, af_r, f"AUTO-FIRE: {'ON' if af_on else 'OFF'}", fonts["ui_bold"], YELLOW if af_on else GRAY)
        if bg_r is not None:
            bi = int(settings.get("bg_idx", 0)) % len(bgs)
            draw_btn(canvas, bg_r, f"BG: {bgs[bi][0]} ({bi + 1}/{len(bgs)})", fonts["hud"], CYAN)
        draw_btn(canvas, rst_r, "RESTART MATCH", fonts["ui_bold"], ORANGE)
        draw_btn(canvas, menu_r, "ABORT TO MENU", fonts["ui_bold"], RED)
        viewport.present(screen, canvas)
        clicked = None
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport):
                return QUIT_TOKEN
            if is_back_event(ev) or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_p):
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
            elif bg_r is not None and bg_r.collidepoint(lx, ly):
                settings["bg_idx"] = (int(settings.get("bg_idx", 0)) + 1) % len(bgs)
                save_settings(settings)
                bg_changed = True
                sfx.play("click")
            elif rst_r.collidepoint(lx, ly):
                sfx.play("click")
                return "RESTART"
            elif menu_r.collidepoint(lx, ly):
                sfx.play("click")
                return "MENU"
        clock.tick(60)
