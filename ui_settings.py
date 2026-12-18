import pygame
from assets_loader import draw_screen_bg
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GREEN, YELLOW, ORANGE, RED, WHITE, GRAY, GOLD
from storage import save_settings
from monetization import get_ad_manager
from network_guard import get_ad_guard
from lifecycle import PRIVACY_POLICY_URL, handle_common_event, is_back_event, open_external_url, QUIT_TOKEN
from ui_kit import fit_surf, draw_aaa_btn, draw_safe_header, ScrollView, UITapTracker, hit_tap


def settings_and_hud_screen(screen, canvas, viewport, clock, assets, settings, sfx, touch_ctrl):
    fonts = assets["fonts"]
    bgs = assets.get("bgs") or []
    guard = get_ad_guard()
    guard.refresh_async(force=True)
    edit_hud_rect = pygame.Rect(WIDTH - 320, 20, 276, 52)
    policy_rect = pygame.Rect(WIDTH // 2 - 180, HEIGHT - 58, 360, 44)
    sv = ScrollView(pygame.Rect(54, 102, WIDTH - 108, HEIGHT - 172))
    tracker = UITapTracker()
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
    sv.set_content_height(len(rows) * 66 + 10)

    while True:
        draw_screen_bg(canvas, assets, settings.get("bg_idx", 0), dim_alpha=125)
        if hud_edit_mode:
            t1 = fonts["h2"].render("DRAG TOUCH BUTTONS TO REPOSITION", True, GOLD)
            canvas.blit(t1, (WIDTH // 2 - t1.get_width() // 2, 26))
            done_r = pygame.Rect(WIDTH // 2 - 210, HEIGHT - 78, 198, 54)
            rst_r = pygame.Rect(WIDTH // 2 + 12, HEIGHT - 78, 198, 54)
            draw_aaa_btn(canvas, done_r, "SAVE HUD", fonts["ui_bold"], GREEN)
            draw_aaa_btn(canvas, rst_r, "RESET", fonts["ui_bold"], ORANGE)
            touch_ctrl.draw(canvas, fonts, None, edit_mode=True)
            viewport.present(screen, canvas)
            for ev in pygame.event.get():
                if handle_common_event(ev, sfx, viewport):
                    touch_ctrl._drag_role = None; save_settings(settings); return QUIT_TOKEN
                if is_back_event(ev):
                    touch_ctrl._drag_role = None; hud_edit_mode = False; save_settings(settings); sfx.play("click"); break
                dp = viewport.norm_to_logical(ev.x, ev.y) if ev.type == pygame.FINGERDOWN else (viewport.screen_to_logical(*ev.pos) if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and not getattr(ev, "touch", False) else None)
                if dp:
                    if done_r.collidepoint(*dp):
                        touch_ctrl._drag_role = None; hud_edit_mode = False; save_settings(settings); sfx.play("win"); continue
                    if rst_r.collidepoint(*dp):
                        touch_ctrl._drag_role = None; touch_ctrl.reset_custom_zones(); sfx.play("click"); continue
                touch_ctrl.handle_edit_event(ev)
            clock.tick(60)
            continue

        ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, "SETTINGS & CONTROLS", "< SAVE & BACK", None, CYAN, ppos)
        draw_aaa_btn(canvas, edit_hud_rect, "CUSTOMIZE TOUCH HUD", fonts["small"], GOLD, pressed=bool(ppos and edit_hud_rect.collidepoint(*ppos)))

        row_rects = []
        canvas.set_clip(sv.rect)
        for i, (key, label) in enumerate(rows):
            rect = pygame.Rect(64, int(106 + i * 66 - sv.scroll_y), WIDTH - 148, 56)
            row_rects.append((rect, key))
            pygame.draw.rect(canvas, PANEL_BG, rect, border_radius=12)
            pygame.draw.rect(canvas, CYAN if key == "bg_idx" else GRAY, rect, width=1, border_radius=12)
            canvas.blit(fit_surf(label, fonts["ui_bold"], WHITE, rect.width - 330), (rect.x + 22, rect.centery - 12))
            val = settings.get(key)
            if key == "bg_idx":
                bi = int(settings.get("bg_idx", 0)) % len(bgs) if bgs else 0
                v_txt = f"{bgs[bi][0]} ({bi + 1}/{len(bgs)})" if bgs else "DEFAULT"
            elif isinstance(val, bool):
                v_txt = "ENABLED" if val else "OFF"
            elif isinstance(val, float):
                v_txt = f"{int(round(val * 100))}%"
            elif key == "ad_consent":
                v_txt = "NON-PERSONALIZED" if val == "non_personalized" else "PERSONALIZED"
            else:
                v_txt = str(val).upper()
            vs = fit_surf(f"<  {v_txt}  >", fonts["hud"], CYAN, 300)
            canvas.blit(vs, (rect.right - vs.get_width() - 22, rect.centery - vs.get_height() // 2))
        canvas.set_clip(None)
        sv.draw_scrollbar(canvas, CYAN)

        canvas.blit(fonts["tiny"].render(f"DEV ID: {guard.get_device_id()}", True, GRAY), (54, HEIGHT - 40))
        net_s = fonts["tiny"].render(f"NET: {guard.detect_transport().upper()} | {guard.last_mode.upper()}", True, GREEN if not guard.is_ads_allowed() else GRAY)
        canvas.blit(net_s, (WIDTH - 54 - net_s.get_width(), HEIGHT - 40))
        draw_aaa_btn(canvas, policy_rect, "PRIVACY POLICY", fonts["small"], GRAY, pressed=bool(ppos and policy_rect.collidepoint(*ppos)))

        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx, [sv])
        if quit_req:
            save_settings(settings); return QUIT_TOKEN
        if back_req:
            save_settings(settings); return None
        if tap:
            if hit_tap(back_r, tap):
                save_settings(settings); sfx.play("click"); return None
            if hit_tap(edit_hud_rect, tap):
                hud_edit_mode = True; sfx.play("click"); continue
            if hit_tap(policy_rect, tap):
                open_external_url(PRIVACY_POLICY_URL); sfx.play("click"); continue
            for rect, key in row_rects:
                if hit_tap(rect, tap, slop=4, clip_rect=sv.rect):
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
                        if settings["bgm_volume"] > 0: sfx.play_bgm("menu")
                    elif key == "muted":
                        settings["muted"] = not settings.get("muted", False); sfx.set_muted(settings["muted"])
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
                    touch_ctrl.sync_from_settings(); save_settings(settings); sfx.play("click"); break
        clock.tick(60)


def pause_modal(screen, canvas, viewport, clock, fonts, sfx, settings, touch_ctrl, assets=None, hide_restart=False):
    snapshot = canvas.copy()
    dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dim.fill((4, 6, 14, 190))
    bgs = (assets.get("bgs") or []) if assets else []
    bg_changed, tracker = False, UITapTracker()
    box = pygame.Rect(WIDTH // 2 - 255, HEIGHT // 2 - 225, 510, 450 if bgs else 380)
    res_r = pygame.Rect(box.x + 45, box.y + 84, 420, 56)
    af_r = pygame.Rect(box.x + 45, box.y + 154, 420, 56)
    bg_r = pygame.Rect(box.x + 45, box.y + 224, 420, 56) if bgs else None
    y_off = 294 if bgs else 224
    rst_r = pygame.Rect(box.x + 45, box.y + y_off, 420, 56)
    menu_r = pygame.Rect(box.x + 45, box.y + y_off + 70, 420, 56)

    while True:
        if bg_changed and bgs:
            draw_screen_bg(canvas, assets, settings.get("bg_idx", 0), dim_alpha=155)
        else:
            canvas.blit(snapshot, (0, 0)); canvas.blit(dim, (0, 0))
        ppos = tracker.pressed_pos()
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
        pygame.draw.rect(canvas, CYAN, box, width=2, border_radius=16)
        pt = fonts["h1"].render("SYSTEM PAUSED", True, CYAN)
        canvas.blit(pt, (box.centerx - pt.get_width() // 2, box.y + 22))
        af_on = bool(settings.get("auto_fire", True))
        draw_aaa_btn(canvas, res_r, "RESUME COMBAT", fonts["ui_bold"], GREEN, pressed=bool(ppos and res_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, af_r, f"AUTO-FIRE: {'ON' if af_on else 'OFF'}", fonts["ui_bold"], YELLOW if af_on else GRAY, pressed=bool(ppos and af_r.collidepoint(*ppos)))
        if bg_r is not None:
            bi = int(settings.get("bg_idx", 0)) % len(bgs)
            draw_aaa_btn(canvas, bg_r, f"BG: {bgs[bi][0]} ({bi + 1}/{len(bgs)})", fonts["small"], CYAN, pressed=bool(ppos and bg_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, rst_r, "RESTART MATCH" if not hide_restart else "RESTART (N/A IN LAN)", fonts["ui_bold"] if not hide_restart else fonts["small"], ORANGE if not hide_restart else GRAY)
        draw_aaa_btn(canvas, menu_r, "ABORT TO MENU", fonts["ui_bold"], RED, pressed=bool(ppos and menu_r.collidepoint(*ppos)))
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx)
        if quit_req:
            return QUIT_TOKEN
        if back_req:
            return "RESUME"
        if tap:
            if hit_tap(res_r, tap): sfx.play("click"); return "RESUME"
            if hit_tap(af_r, tap): settings["auto_fire"] = not af_on; save_settings(settings); sfx.play("click")
            elif bg_r is not None and hit_tap(bg_r, tap):
                settings["bg_idx"] = (int(settings.get("bg_idx", 0)) + 1) % len(bgs); save_settings(settings); bg_changed = True; sfx.play("click")
            elif (not hide_restart) and hit_tap(rst_r, tap): sfx.play("click"); return "RESTART"
            elif hit_tap(menu_r, tap): sfx.play("click"); return "MENU"
        clock.tick(60)
