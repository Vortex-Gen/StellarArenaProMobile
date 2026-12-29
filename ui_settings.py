import pygame
from assets_loader import draw_screen_bg, get_ui_icon
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GREEN, YELLOW, ORANGE, RED, WHITE, GRAY, GOLD
from net_lan import get_active_lan_sessions
from storage import save_settings, load_db
from monetization import get_ad_manager
from network_guard import get_ad_guard
from lifecycle import PRIVACY_POLICY_URL, handle_common_event, is_back_event, open_external_url, QUIT_TOKEN
from perks import get_vector_icon
from platform_android import get_display_cutout_insets
from ui_kit import fit_surf, draw_aaa_btn, draw_glass_card, draw_glass_pill, draw_tactile_slider, draw_ribbon_banner, draw_safe_header, ScrollView, UITapTracker, hit_tap, edit_callsign_modal


class PointerLock:
    def __init__(self):
        self.active_id = None
        self.role = None
        self.meta = None
    def try_acquire(self, pid, role, meta=None):
        if self.active_id is not None:
            return False
        self.active_id, self.role, self.meta = pid, role, meta
        return True
    def is_owner(self, pid):
        return self.active_id is not None and pid == self.active_id
    def release(self, pid):
        if self.active_id == pid:
            self.active_id = self.role = self.meta = None
            return True
        return False
    def reset(self):
        self.active_id = self.role = self.meta = None


def settings_and_hud_screen(screen, canvas, viewport, clock, assets, settings, sfx, touch_ctrl, db=None):
    fonts, bgs, guard = assets["fonts"], (assets.get("bgs") or []), get_ad_guard()
    guard.refresh_async(force=True)
    active_db = db if db is not None else load_db()
    sfx_ic, bgm_ic = get_ui_icon(assets, "ui_sfx_icon", 30), get_ui_icon(assets, "ui_bgm_icon", 30)
    l_in, _, r_in, _ = get_display_cutout_insets()
    sx_pad = max(54, min(76, l_in + 18 if l_in else 54))
    rx_pad = max(54, min(76, r_in + 18 if r_in else 54))
    edit_hud_rect, policy_rect = pygame.Rect(WIDTH - rx_pad - 276, 18, 276, 52), pygame.Rect(WIDTH // 2 - 180, HEIGHT - 56, 360, 44)
    sv = ScrollView(pygame.Rect(sx_pad, 102, WIDTH - sx_pad - rx_pad, HEIGHT - 170))
    tracker, hud_edit_mode, edit_lock = UITapTracker(), False, PointerLock()
    rows = [
        ("callsign", "PILOT CALLSIGN / NAME"),
        ("bg_idx", "BACKGROUND SECTOR"), ("sfx_volume", "SFX VOLUME"), ("bgm_volume", "MUSIC (BGM) VOLUME"),
        ("muted", "MUTE ALL AUDIO"), ("auto_fire", "AUTO-FIRE WEAPONS"), ("aim_assist", "SMART AIM ASSIST"),
        ("joystick_type", "JOYSTICK MODE"), ("haptics", "VIBRATION HAPTICS"), ("arena_events", "SPACE HAZARDS"),
        ("show_fps", "SHOW FPS COUNTER"), ("gfx_quality", "GRAPHICS QUALITY"), ("screen_fit", "SCREEN DISPLAY"),
        ("hud_scale", "TOUCH HUD SIZE"), ("hud_opacity", "TOUCH HUD OPACITY"), ("replay_tut", "REPLAY GAME GUIDE"),
        ("ad_consent", "AD PREFERENCES"),
    ]
    sv.set_content_height(len(rows) * 66 + 10)
    slider_keys = {"sfx_volume": (0.0, 1.0, CYAN), "bgm_volume": (0.0, 1.0, GOLD), "hud_scale": (0.8, 1.35, GREEN), "hud_opacity": (0.45, 0.95, YELLOW)}

    while True:
        draw_screen_bg(canvas, assets, settings.get("bg_idx", 0), dim_alpha=115, use_lobby=True)
        if hud_edit_mode:
            eb_r = pygame.Rect(WIDTH // 2 - 280, 14, 560, 44)
            draw_glass_pill(canvas, eb_r, GOLD, 215, 220)
            t1 = fit_surf("DRAG TOUCH BUTTONS TO REPOSITION", fonts["h2"], GOLD, 520)
            canvas.blit(t1, (eb_r.centerx - t1.get_width() // 2, eb_r.centery - t1.get_height() // 2))
            done_r, rst_r = pygame.Rect(WIDTH // 2 - 210, HEIGHT - 78, 198, 54), pygame.Rect(WIDTH // 2 + 12, HEIGHT - 78, 198, 54)
            draw_aaa_btn(canvas, done_r, "SAVE HUD", fonts["ui_bold"], GREEN, (16, 56, 42)); draw_aaa_btn(canvas, rst_r, "RESET", fonts["ui_bold"], ORANGE)
            touch_ctrl.draw(canvas, fonts, None, edit_mode=True); viewport.present(screen, canvas)
            for ev in pygame.event.get():
                if handle_common_event(ev, sfx, viewport):
                    edit_lock.reset(); touch_ctrl.reset(); save_settings(settings); return QUIT_TOKEN
                if is_back_event(ev):
                    edit_lock.reset(); touch_ctrl.reset(); hud_edit_mode = False; save_settings(settings); sfx.play("click"); break
                fid, dp = touch_ctrl._ev_pos(ev)
                if fid is not None and dp is not None:
                    if ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN):
                        if edit_lock.active_id is None:
                            if done_r.collidepoint(*dp):
                                edit_lock.reset(); touch_ctrl.reset(); hud_edit_mode = False; save_settings(settings); sfx.play("win"); continue
                            if rst_r.collidepoint(*dp):
                                edit_lock.reset(); touch_ctrl.reset(); touch_ctrl.reset_custom_zones(); sfx.play("click"); continue
                            edit_lock.try_acquire(fid, "hud")
                        else:
                            continue
                    elif ev.type in (pygame.FINGERMOTION, pygame.MOUSEMOTION):
                        if not edit_lock.is_owner(fid):
                            continue
                    elif ev.type in (pygame.FINGERUP, pygame.MOUSEBUTTONUP):
                        if not edit_lock.release(fid):
                            continue
                touch_ctrl.handle_edit_event(ev)
            clock.tick(60); continue

        ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, "SETTINGS & CONTROLS", "< SAVE & BACK", None, CYAN, ppos)
        draw_aaa_btn(canvas, edit_hud_rect, "CUSTOMIZE TOUCH HUD", fonts["small"], GOLD, pressed=bool(ppos and edit_hud_rect.collidepoint(*ppos)))
        row_rects = []; canvas.set_clip(sv.rect)
        for i, (key, label) in enumerate(rows):
            rect = pygame.Rect(sx_pad + 10, int(106 + i * 66 - sv.scroll_y), sv.rect.width - 28, 56); row_rects.append((rect, key))
            draw_glass_card(canvas, rect, GOLD if key == "callsign" else (CYAN if key == "bg_idx" else GRAY), key in slider_keys or key == "callsign", 10, 200)
            ric = sfx_ic if key == "sfx_volume" else (bgm_ic if key == "bgm_volume" else (get_vector_icon(key, 30, CYAN) if key in ("hud_scale", "hud_opacity") else None))
            if ric: canvas.blit(ric, (rect.x + 16, rect.centery - 15))
            canvas.blit(fit_surf(label, fonts["ui_bold"], WHITE, rect.width - 420), (rect.x + (56 if ric else 22), rect.centery - 12))
            val = settings.get(key)
            if key in slider_keys:
                smin, smax, scol = slider_keys[key]; ratio = (float(val) - smin) / max(0.01, smax - smin)
                draw_tactile_slider(canvas, rect.right - 320, rect.centery - 8, 210, ratio, scol)
                vs = fit_surf(f"{int(round(float(val) * 100))}%", fonts["hud"], scol, 90)
                canvas.blit(vs, (rect.right - vs.get_width() - 22, rect.centery - vs.get_height() // 2))
            else:
                if key == "callsign": v_txt, v_col = f"{str(active_db.get('callsign') or 'ACE PILOT').upper()}  [EDIT]", GOLD
                elif key == "replay_tut":
                    done_t = settings.get("menu_tut_done", False) and settings.get("tutorial_done", False)
                    v_txt, v_col = ("TAP TO RE-ENABLE" if done_t else "ACTIVE FOR NEXT RUN"), CYAN if not done_t else GREEN
                elif key == "bg_idx":
                    bi = int(settings.get("bg_idx", 0)) % len(bgs) if bgs else 0
                    v_txt, v_col = (f"{bgs[bi][0]} ({bi + 1}/{len(bgs)})" if bgs else "DEFAULT"), CYAN
                elif isinstance(val, bool): v_txt, v_col = ("ENABLED" if val else "OFF"), (CYAN if val else GRAY)
                elif key == "ad_consent": v_txt, v_col = ("NON-PERSONALIZED" if val == "non_personalized" else "PERSONALIZED"), CYAN
                elif key == "screen_fit": v_txt, v_col = ("FULLSCREEN" if val != "SAFE_FIT" else "SAFE FIT (16:9)"), CYAN
                else: v_txt, v_col = str(val).upper(), CYAN
                vs = fit_surf(f"<  {v_txt}  >" if key not in ("callsign", "replay_tut") else v_txt, fonts["hud"], v_col, 340)
                canvas.blit(vs, (rect.right - vs.get_width() - 22, rect.centery - vs.get_height() // 2))
        canvas.set_clip(None); sv.draw_scrollbar(canvas, CYAN)
        canvas.blit(fonts["tiny"].render(f"DEV ID: {guard.get_device_id()}", True, GRAY), (54, HEIGHT - 38))
        net_s = fonts["tiny"].render(f"NET: {guard.detect_transport().upper()} | {guard.last_mode.upper()}", True, GREEN if not guard.is_ads_allowed() else GRAY)
        canvas.blit(net_s, (WIDTH - 54 - net_s.get_width(), HEIGHT - 38))
        draw_aaa_btn(canvas, policy_rect, "PRIVACY POLICY", fonts["small"], GRAY, pressed=bool(ppos and policy_rect.collidepoint(*ppos)))
        viewport.present(screen, canvas)
        q, b, tap = tracker.process(viewport, sfx, [sv])
        if q: save_settings(settings); return QUIT_TOKEN
        if b: save_settings(settings); return None
        if tap:
            if hit_tap(back_r, tap): save_settings(settings); sfx.play("click"); return None
            if hit_tap(edit_hud_rect, tap): hud_edit_mode = True; sfx.play("click"); continue
            if hit_tap(policy_rect, tap): open_external_url(PRIVACY_POLICY_URL); sfx.play("click"); continue
            for rect, key in row_rects:
                if hit_tap(rect, tap, slop=4, clip_rect=sv.rect):
                    ux = tap[1][0]
                    if key == "callsign":
                        sfx.play("click")
                        if edit_callsign_modal(screen, canvas, viewport, clock, fonts, sfx, active_db, first_run=False) == QUIT_TOKEN: return QUIT_TOKEN
                        break
                    if key == "replay_tut":
                        settings["menu_tut_done"] = False; settings["tutorial_done"] = False; save_settings(settings); sfx.play("win"); break
                    if key in slider_keys:
                        smin, smax, _ = slider_keys[key]; sx0 = rect.right - 320
                        if sx0 - 14 <= ux <= sx0 + 224: nv = round(smin + max(0.0, min(1.0, (ux - sx0) / 210.0)) * (smax - smin), 2)
                        else:
                            opts = [0.0, 0.25, 0.5, 0.75, 1.0] if smax == 1.0 else ([0.8, 1.0, 1.2, 1.35] if key == "hud_scale" else [0.45, 0.65, 0.80, 0.95])
                            cur = float(settings.get(key, opts[1])); nv = opts[(min(range(len(opts)), key=lambda i: abs(opts[i] - cur)) + 1) % len(opts)]
                        settings[key] = nv
                        if key == "sfx_volume": sfx.set_volume(nv)
                        elif key == "bgm_volume":
                            sfx.set_bgm_volume(nv)
                            if nv > 0: sfx.play_bgm("menu")
                    elif key == "bg_idx" and bgs: settings["bg_idx"] = (int(settings.get("bg_idx", 0)) + 1) % len(bgs)
                    elif key == "muted": settings["muted"] = not settings.get("muted", False); sfx.set_muted(settings["muted"])
                    elif key in ("auto_fire", "aim_assist", "haptics", "arena_events", "show_fps"): settings[key] = not bool(settings.get(key, True))
                    elif key == "joystick_type": settings[key] = "FIXED" if settings.get(key) == "FLOATING" else "FLOATING"
                    elif key == "screen_fit": settings[key] = "SAFE_FIT" if settings.get(key, "FULLSCREEN") != "SAFE_FIT" else "FULLSCREEN"; viewport.set_fill(settings[key] != "SAFE_FIT")
                    elif key == "gfx_quality":
                        order = ["HIGH", "ULTRA", "BATTERY"]; cur = settings.get(key, "HIGH"); settings[key] = order[(order.index(cur) + 1) % len(order)] if cur in order else "HIGH"
                    elif key == "ad_consent":
                        am = get_ad_manager()
                        if am.is_privacy_options_required(): am.show_privacy_options()
                        else: settings[key] = "non_personalized" if settings.get(key) != "non_personalized" else "personalized"; am.apply_consent(settings)
                    touch_ctrl.sync_from_settings(); save_settings(settings); sfx.play("click"); break
        clock.tick(60)

def pause_modal(screen, canvas, viewport, clock, fonts, sfx, settings, touch_ctrl, assets=None, hide_restart=False, lan_sess=None):
    snapshot = canvas.copy(); dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA); dim.fill((4, 6, 14, 195))
    bgs, bg_changed, tracker = ((assets.get("bgs") or []) if assets else []), False, UITapTracker()
    box = pygame.Rect(WIDTH // 2 - 255, HEIGHT // 2 - 225, 510, 450 if bgs else 380)
    res_r, af_r = pygame.Rect(box.x + 45, box.y + 84, 420, 56), pygame.Rect(box.x + 45, box.y + 154, 420, 56)
    bg_r = pygame.Rect(box.x + 45, box.y + 224, 420, 56) if bgs else None
    y_off = 294 if bgs else 224
    rst_r, menu_r = pygame.Rect(box.x + 45, box.y + y_off, 420, 56), pygame.Rect(box.x + 45, box.y + y_off + 70, 420, 56)
    while True:
        if lan_sess is not None:
            lan_sess.poll()
        elif hide_restart:
            for _ls in get_active_lan_sessions():
                _ls.poll()
        if bg_changed and bgs: draw_screen_bg(canvas, assets, settings.get("bg_idx", 0), dim_alpha=155)
        else: canvas.blit(snapshot, (0, 0)); canvas.blit(dim, (0, 0))
        ppos = tracker.pressed_pos(); draw_glass_card(canvas, box, CYAN, True, 16, 232)
        draw_ribbon_banner(canvas, box.centerx, box.y + 34, 340, 48, "SYSTEM PAUSED", fonts["h2"], CYAN)
        af_on = bool(settings.get("auto_fire", True))
        draw_aaa_btn(canvas, res_r, "RESUME COMBAT", fonts["ui_bold"], GREEN, (16, 56, 42), pressed=bool(ppos and res_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, af_r, f"AUTO-FIRE: {'ON' if af_on else 'OFF'}", fonts["ui_bold"], YELLOW if af_on else GRAY)
        if bg_r: bi = int(settings.get("bg_idx", 0)) % len(bgs); draw_aaa_btn(canvas, bg_r, f"BG: {bgs[bi][0]} ({bi + 1}/{len(bgs)})", fonts["small"], CYAN)
        draw_aaa_btn(canvas, rst_r, "RESTART MATCH" if not hide_restart else "RESTART (N/A IN LAN)", fonts["ui_bold"] if not hide_restart else fonts["small"], ORANGE if not hide_restart else GRAY)
        draw_aaa_btn(canvas, menu_r, "ABORT TO MENU", fonts["ui_bold"], RED, pressed=bool(ppos and menu_r.collidepoint(*ppos)))
        viewport.present(screen, canvas)
        q, b, tap = tracker.process(viewport, sfx)
        if q: return QUIT_TOKEN
        if b: return "RESUME"
        if tap:
            if hit_tap(res_r, tap): sfx.play("click"); return "RESUME"
            if hit_tap(af_r, tap): settings["auto_fire"] = not af_on; save_settings(settings); sfx.play("click")
            elif bg_r and hit_tap(bg_r, tap): settings["bg_idx"] = (int(settings.get("bg_idx", 0)) + 1) % len(bgs); save_settings(settings); bg_changed = True; sfx.play("click")
            elif (not hide_restart) and hit_tap(rst_r, tap): sfx.play("click"); return "RESTART"
            elif hit_tap(menu_r, tap): sfx.play("click"); return "MENU"
        clock.tick(60)
