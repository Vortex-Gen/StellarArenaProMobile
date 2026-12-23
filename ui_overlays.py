import time, pygame
from assets_loader import draw_screen_bg, get_ui_icon
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GREEN, GOLD, RED, WHITE, GRAY, SHIP_CONFIG
from lifecycle import QUIT_TOKEN
from monetization import get_ad_manager
from progression import get_rank_info, is_ship_unlocked
from ui_kit import fit_surf, draw_aaa_btn, draw_aaa_card, draw_rank_badge, draw_star_row, draw_ribbon_banner, UITapTracker, hit_tap
from ui_lan_lobby import lan_lobby_screen, _resolve_bg_idx

def lan_rematch_wait(screen, canvas, viewport, clock, fonts, sfx, sess, assets=None, settings=None, bg_idx=None):
    sess.send_rematch(True); use_bg = _resolve_bg_idx(settings, bg_idx)
    t0, tracker, cancel_r = time.time(), UITapTracker(), pygame.Rect(WIDTH // 2 - 140, HEIGHT // 2 + 56, 280, 56)
    while time.time() - t0 < 12.0:
        sess.poll()
        if not sess.connected: return False
        if sess.peer_wants_rematch: sess.reset_match_flags(); return True
        if assets is not None: draw_screen_bg(canvas, assets, use_bg, dim_alpha=125)
        else: canvas.fill((6, 10, 22))
        t1 = fit_surf("WAITING FOR SQUADMATES...", fonts["h2"], GOLD, WIDTH - 80)
        t2 = fit_surf(f"TIMEOUT IN {max(0, int(12.0 - (time.time() - t0)))}S", fonts["hud"], CYAN, WIDTH - 80)
        canvas.blit(t1, (WIDTH // 2 - t1.get_width() // 2, HEIGHT // 2 - 44)); canvas.blit(t2, (WIDTH // 2 - t2.get_width() // 2, HEIGHT // 2 + 8))
        draw_aaa_btn(canvas, cancel_r, "BACK TO MENU", fonts["ui_bold"], RED); viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx)
        if quit_req: return QUIT_TOKEN
        if back_req or (tap and hit_tap(cancel_r, tap)): sess.send_rematch(False); return False
        clock.tick(60)
    return False

def second_wind_revive_modal(screen, canvas, viewport, clock, assets, sfx, db):
    fonts, ad_mgr, tracker = assets["fonts"], get_ad_manager(), UITapTracker()
    box = pygame.Rect(WIDTH // 2 - 300, HEIGHT // 2 - 165, 600, 340)
    ad_r, skip_r = pygame.Rect(WIDTH // 2 - 230, HEIGHT // 2 + 16, 460, 58), pygame.Rect(WIDTH // 2 - 150, HEIGHT // 2 + 94, 300, 50)
    snapshot = canvas.copy(); dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA); dim.fill((6, 8, 18, 210)); snapshot.blit(dim, (0, 0))
    while True:
        canvas.blit(snapshot, (0, 0)); ppos = tracker.pressed_pos(); draw_aaa_card(canvas, box, GOLD, True, 16, 238)
        t1 = fit_surf("SECOND WIND?", fonts["h1"], GOLD, box.width - 48)
        t2 = fit_surf("Watch a short ad to restore 75% Hull & Full Shield!", fonts["small"], WHITE, box.width - 48)
        canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 30)); canvas.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 102))
        draw_aaa_btn(canvas, ad_r, "WATCH AD & REVIVE", fonts["ui_bold"], GREEN, (16, 56, 42), pressed=bool(ppos and ad_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, skip_r, "NO THANKS", fonts["ui_bold"], RED, pressed=bool(ppos and skip_r.collidepoint(*ppos)))
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx)
        if quit_req: return QUIT_TOKEN
        if back_req: return False
        if tap:
            if hit_tap(ad_r, tap):
                res = ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, "SECOND WIND REVIVE")
                return QUIT_TOKEN if getattr(ad_mgr, "last_status", "") == "QUIT" else res
            if hit_tap(skip_r, tap): sfx.play("click"); return False
        clock.tick(60)

def round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, title, subtitle, color, lines,
                           is_campaign=False, campaign_won=False, is_final_sector=False, allow_ad_double=False,
                           shards_earned=0, toast_msg=None, rp_info=None):
    fonts, ad_mgr, doubled, tracker = assets["fonts"], get_ad_manager(), False, UITapTracker()
    ui_icons = assets.get("ui_icons")
    crown_ic = get_ui_icon(assets, "ui_crown_victory", (128, 96))
    is_win = color in (GREEN, GOLD) or "VICTORY" in title.upper() or "CLEAR" in title.upper() or "COMPLETE" in title.upper() or "PLAYER 1 WINS" in title.upper()
    stars_cnt = 3 if (is_win and is_final_sector) else (3 if (is_win and shards_earned >= 150) else (2 if is_win else 0))
    box = pygame.Rect(WIDTH // 2 - 350, HEIGHT // 2 - 245, 700, 510)
    dbl_r = pygame.Rect(box.x + 75, box.bottom - 152, 550, 52)
    btn1_r, btn2_r = pygame.Rect(box.x + 56, box.bottom - 86, 276, 56), pygame.Rect(box.right - 332, box.bottom - 86, 276, 56)
    snapshot = canvas.copy(); dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA); dim.fill((6, 8, 18, 205)); snapshot.blit(dim, (0, 0))
    locked_sh = sorted([(int(c.get("unlock_cost", 9999)), c.get("name", k), c.get("color", CYAN))
                        for k, c in SHIP_CONFIG.items() if c.get("unlock_currency") == "shards" and not is_ship_unlocked(db, k)])

    while True:
        canvas.blit(snapshot, (0, 0)); ppos = tracker.pressed_pos(); draw_aaa_card(canvas, box, color, True, 18, 238)
        draw_ribbon_banner(canvas, box.centerx, box.y + 12, 430, 54, title, fonts["h1"], color, crown_ic if is_win else None)
        draw_star_row(canvas, box.centerx, box.y + 84, stars_cnt, 3, 46, ui_icons=ui_icons)
        t2 = fit_surf(subtitle, fonts["hud"], GOLD if is_final_sector and campaign_won else CYAN, box.width - 48)
        canvas.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 124))
        for i, ln in enumerate(lines[:5]):
            ls = fit_surf(ln, fonts["small"], WHITE, box.width - 48); canvas.blit(ls, (box.centerx - ls.get_width() // 2, box.y + 156 + i * 24))
        if rp_info:
            delta, new_rp, promoted = rp_info; rn, rc, _, _ = get_rank_info(new_rp)
            draw_rank_badge(canvas, box.x + 92, box.y + 286, rn, rc, 22, ui_icons=ui_icons)
            r_txt = f"{rn} ({new_rp} RP)  {'+' if delta >= 0 else ''}{delta} RP" + ("  [PROMOTED!]" if promoted else "")
            canvas.blit(fit_surf(r_txt, fonts["ui_bold"], GOLD if promoted else rc, 490), (box.x + 128, box.y + 274))
        elif toast_msg:
            tt = fit_surf(toast_msg, fonts["small"], GOLD, box.width - 48); canvas.blit(tt, (box.centerx - tt.get_width() // 2, box.y + 280))
        if locked_sh:
            cost_n, nm_n, col_n = locked_sh[0]; cur_sh = int(db.get("shards", 0)); pct = min(1.0, cur_sh / float(max(1, cost_n)))
            ntxt = f"UNLOCK READY: {nm_n.upper()} IN HANGAR!" if cur_sh >= cost_n else f"NEXT SHIP: {nm_n.upper()} ({cur_sh}/{cost_n} SH)"
            ns = fit_surf(ntxt, fonts["tiny"], GREEN if cur_sh >= cost_n else col_n, 550); canvas.blit(ns, (box.centerx - ns.get_width() // 2, box.y + 308))
            pygame.draw.rect(canvas, (18, 28, 50), (box.x + 75, box.y + 330, 550, 12), border_radius=6)
            pygame.draw.rect(canvas, GREEN if cur_sh >= cost_n else col_n, (box.x + 75, box.y + 330, max(10, int(550 * pct)), 12), border_radius=6)
        if allow_ad_double and shards_earned > 0 and not doubled:
            draw_aaa_btn(canvas, dbl_r, f"WATCH AD: 2X SHARDS (+{shards_earned})", fonts["ui_bold"], GOLD, (42, 34, 18), pressed=bool(ppos and dbl_r.collidepoint(*ppos)))
        show_next = is_campaign and campaign_won and not is_final_sector
        draw_aaa_btn(canvas, btn1_r, "NEXT SECTOR >" if show_next else "PLAY AGAIN", fonts["ui_bold"], GREEN, (16, 56, 42), pressed=bool(ppos and btn1_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, btn2_r, "MAIN MENU", fonts["ui_bold"], GRAY, pressed=bool(ppos and btn2_r.collidepoint(*ppos)))
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx)
        if quit_req: return QUIT_TOKEN
        if back_req: sfx.play("click"); return "MENU"
        if tap:
            if allow_ad_double and shards_earned > 0 and not doubled and hit_tap(dbl_r, tap):
                if ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, f"+{shards_earned} BONUS SHARDS", on_reward=lambda: db.__setitem__("shards", db.get("shards", 0) + shards_earned)):
                    doubled = True
                elif getattr(ad_mgr, "last_status", "") == "QUIT": return QUIT_TOKEN
            elif hit_tap(btn1_r, tap): sfx.play("click"); return "NEXT_SECTOR" if show_next else "AGAIN"
            elif hit_tap(btn2_r, tap): sfx.play("click"); return "MENU"
        clock.tick(60)
