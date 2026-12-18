import time
import pygame
from assets_loader import draw_screen_bg
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GREEN, YELLOW, GOLD, ORANGE, RED, WHITE, GRAY
from lifecycle import QUIT_TOKEN
from monetization import get_ad_manager
from net_lan import LanSession
from progression import get_ship_upgrades
from storage import load_settings
from ui_kit import fit_surf, draw_aaa_btn, draw_safe_header, UITapTracker, hit_tap


def _resolve_bg_idx(settings=None, bg_idx=None):
    if bg_idx is not None:
        return int(bg_idx)
    if settings is not None:
        return int(settings.get("bg_idx", 0))
    try:
        return int(load_settings().get("bg_idx", 0))
    except Exception:
        return 0


def lan_lobby_screen(screen, canvas, viewport, clock, assets, db, sfx, p1_ship, arena_mode, settings=None, bg_idx=None):
    fonts = assets["fonts"]
    use_bg = _resolve_bg_idx(settings, bg_idx)
    sess = LanSession()
    sess.start_discovery()
    ip_str = "192.168.43.1"
    status = "HOST A ROOM OR SELECT / TYPE HOST IP"
    role, meta_wait, connecting, meta_sent = None, 0, False, False
    tracker = UITapTracker()

    host_r = pygame.Rect(64, 146, 510, 60)
    join_r = pygame.Rect(64, 294, 510, 56)
    keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", ".", "0", "DEL"]
    key_rects = [pygame.Rect(64 + (i % 3) * 174, 370 + (i // 3) * 68, 162, 58) for i in range(len(keys))]
    my_meta = {
        "ship": p1_ship, "arena": arena_mode,
        "skin": db.get("equipped_skin", "default"), "trail": db.get("equipped_trail", "default"),
        "upgrades": get_ship_upgrades(db, p1_ship),
    }

    while True:
        sess.poll_discovery()
        if connecting:
            cst = sess.poll_connect()
            if cst == "CONNECTED":
                connecting, role, status = False, "client", "CONNECTED! SYNCING HANGAR..."
            elif cst == "FAILED":
                connecting, status = False, f"FAILED: {sess.error or 'HOST UNREACHABLE'}"
        if sess.connected:
            sess.poll()
            if not meta_sent:
                sess.send_meta(my_meta); meta_sent = True
            meta_wait += 1
            status = f"SYNCING PEER... ({meta_wait // 60 + 1}/3S)"
            if sess.peer_meta or meta_wait >= 180:
                pm = sess.peer_meta or {"ship": p1_ship, "arena": arena_mode, "skin": "default", "trail": "default"}
                eff_ar = pm.get("arena", arena_mode) if role == "client" else arena_mode
                return sess, role or "host", pm.get("ship", p1_ship), eff_ar, pm

        draw_screen_bg(canvas, assets, use_bg, dim_alpha=125)
        ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, "2P WI-FI / LAN LOBBY", "< BACK", f"IP: {sess.local_ip}", CYAN, ppos)
        sub = fit_surf(status, fonts["hud"], YELLOW, WIDTH - 100)
        canvas.blit(sub, (WIDTH // 2 - sub.get_width() // 2, 100))

        draw_aaa_btn(canvas, host_r, "CREATE ROOM (AUTO-BROADCAST)", fonts["ui_bold"], GREEN, pressed=bool(ppos and host_r.collidepoint(*ppos)))
        ip_box = pygame.Rect(64, 224, 510, 56)
        pygame.draw.rect(canvas, PANEL_BG, ip_box, border_radius=12)
        pygame.draw.rect(canvas, CYAN, ip_box, width=2, border_radius=12)
        it = fit_surf(ip_str or "_", fonts["h2"], WHITE, ip_box.width - 28)
        canvas.blit(it, (ip_box.centerx - it.get_width() // 2, ip_box.centery - it.get_height() // 2))
        draw_aaa_btn(canvas, join_r, "CONNECTING..." if connecting else "JOIN HOST IP >", fonts["ui_bold"], ORANGE if connecting else CYAN, pressed=bool(ppos and join_r.collidepoint(*ppos)))
        for kr, k in zip(key_rects, keys):
            draw_aaa_btn(canvas, kr, k, fonts["ui_bold"], RED if k == "DEL" else GRAY, pressed=bool(ppos and kr.collidepoint(*ppos)))

        rbox = pygame.Rect(616, 146, 600, 496)
        pygame.draw.rect(canvas, PANEL_BG, rbox, border_radius=16)
        pygame.draw.rect(canvas, GOLD, rbox, width=2, border_radius=16)
        rh = fit_surf("NEARBY ROOMS", fonts["h2"], GOLD, rbox.width - 40)
        canvas.blit(rh, (rbox.centerx - rh.get_width() // 2, rbox.y + 20))
        room_btns, rooms = [], list(sess.discovered_rooms.items())
        if not rooms:
            nt = fit_surf("Scanning local Wi-Fi / Hotspot...", fonts["hud"], GRAY, rbox.width - 40)
            canvas.blit(nt, (rbox.centerx - nt.get_width() // 2, rbox.y + 130))
        for idx, (rip, (rname, _)) in enumerate(rooms[:5]):
            rr = pygame.Rect(rbox.x + 28, rbox.y + 82 + idx * 78, rbox.width - 56, 62)
            draw_aaa_btn(canvas, rr, f"{rname}  [{rip}]  JOIN", fonts["ui_bold"], GREEN, pressed=bool(ppos and rr.collidepoint(*ppos)))
            room_btns.append((rr, rip))

        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx)
        if quit_req:
            sess.close(); return QUIT_TOKEN
        if back_req:
            sess.close(); return None
        if tap:
            if hit_tap(back_r, tap):
                sfx.play("click"); sess.close(); return None
            if hit_tap(host_r, tap) and not connecting:
                if sess.host("STELLAR DUEL"):
                    role, status = "host", f"WAITING FOR PLAYER 2 ON {sess.local_ip}"; sfx.play("win")
                else:
                    status = f"HOST ERROR: {sess.error}"
            elif hit_tap(join_r, tap) and not connecting and ip_str:
                connecting, role, status = True, "client", f"CONNECTING TO {ip_str}..."
                sess.connect_async(ip_str); sfx.play("click")
            for rr, rip in room_btns:
                if hit_tap(rr, tap) and not connecting:
                    ip_str, connecting, role, status = rip, True, "client", f"CONNECTING TO {rip}..."
                    sess.connect_async(rip); sfx.play("click")
            for kr, k in zip(key_rects, keys):
                if hit_tap(kr, tap) and not connecting:
                    ip_str = ip_str[:-1] if k == "DEL" else (ip_str + k if len(ip_str) < 15 else ip_str)
                    sfx.play("click")
        clock.tick(60)


def lan_rematch_wait(screen, canvas, viewport, clock, fonts, sfx, sess, assets=None, settings=None, bg_idx=None):
    sess.send_rematch(True)
    use_bg = _resolve_bg_idx(settings, bg_idx)
    t0, tracker = time.time(), UITapTracker()
    cancel_r = pygame.Rect(WIDTH // 2 - 140, HEIGHT // 2 + 56, 280, 56)
    while time.time() - t0 < 12.0:
        sess.poll()
        if not sess.connected:
            return False
        if sess.peer_wants_rematch:
            sess.reset_match_flags(); return True
        if assets is not None:
            draw_screen_bg(canvas, assets, use_bg, dim_alpha=125)
        else:
            canvas.fill((6, 10, 22))
        rem = max(0, int(12.0 - (time.time() - t0)))
        t1 = fit_surf("WAITING FOR OPPONENT REMATCH...", fonts["h2"], GOLD, WIDTH - 80)
        t2 = fit_surf(f"TIMEOUT IN {rem}S", fonts["hud"], CYAN, WIDTH - 80)
        canvas.blit(t1, (WIDTH // 2 - t1.get_width() // 2, HEIGHT // 2 - 44))
        canvas.blit(t2, (WIDTH // 2 - t2.get_width() // 2, HEIGHT // 2 + 8))
        draw_aaa_btn(canvas, cancel_r, "BACK TO MENU", fonts["ui_bold"], RED)
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx)
        if quit_req:
            return QUIT_TOKEN
        if back_req or (tap and hit_tap(cancel_r, tap)):
            sess.send_rematch(False); return False
        clock.tick(60)
    return False


def second_wind_revive_modal(screen, canvas, viewport, clock, assets, sfx, db):
    fonts, ad_mgr, tracker = assets["fonts"], get_ad_manager(), UITapTracker()
    box = pygame.Rect(WIDTH // 2 - 300, HEIGHT // 2 - 165, 600, 340)
    ad_r = pygame.Rect(WIDTH // 2 - 230, HEIGHT // 2 + 16, 460, 58)
    skip_r = pygame.Rect(WIDTH // 2 - 150, HEIGHT // 2 + 94, 300, 50)
    snapshot = canvas.copy()
    dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dim.fill((6, 8, 18, 210))
    snapshot.blit(dim, (0, 0))

    while True:
        canvas.blit(snapshot, (0, 0))
        ppos = tracker.pressed_pos()
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
        pygame.draw.rect(canvas, GOLD, box, width=2, border_radius=16)
        t1 = fit_surf("SECOND WIND?", fonts["h1"], GOLD, box.width - 48)
        t2 = fit_surf("Watch a short ad to restore 75% Hull & Full Shield!", fonts["hud"], WHITE, box.width - 48)
        canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 30))
        canvas.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 102))
        draw_aaa_btn(canvas, ad_r, "WATCH AD & REVIVE", fonts["ui_bold"], GREEN, pressed=bool(ppos and ad_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, skip_r, "NO THANKS", fonts["ui_bold"], RED, pressed=bool(ppos and skip_r.collidepoint(*ppos)))
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx)
        if quit_req or back_req:
            return False
        if tap:
            if hit_tap(ad_r, tap):
                res = ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, "SECOND WIND REVIVE")
                return QUIT_TOKEN if getattr(ad_mgr, "last_status", "") == "QUIT" else res
            if hit_tap(skip_r, tap):
                sfx.play("click"); return False
        clock.tick(60)


def round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, title, subtitle, color, lines, is_campaign=False, campaign_won=False, is_final_sector=False, allow_ad_double=False, shards_earned=0, toast_msg=None):
    fonts, ad_mgr, doubled, tracker = assets["fonts"], get_ad_manager(), False, UITapTracker()
    box = pygame.Rect(WIDTH // 2 - 330, HEIGHT // 2 - 225, 660, 450)
    dbl_r = pygame.Rect(box.x + 70, box.bottom - 154, 520, 52)
    btn1_r = pygame.Rect(box.x + 54, box.bottom - 86, 260, 56)
    btn2_r = pygame.Rect(box.right - 314, box.bottom - 86, 260, 56)
    snapshot = canvas.copy()
    dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dim.fill((6, 8, 18, 200))
    snapshot.blit(dim, (0, 0))

    while True:
        canvas.blit(snapshot, (0, 0))
        ppos = tracker.pressed_pos()
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
        pygame.draw.rect(canvas, color, box, width=2, border_radius=16)
        t1 = fit_surf(title, fonts["h1"], color, box.width - 48)
        t2 = fit_surf(subtitle, fonts["hud"], GOLD if is_final_sector and campaign_won else CYAN, box.width - 48)
        canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 24))
        canvas.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 78))
        for i, ln in enumerate(lines[:4]):
            ls = fit_surf(ln, fonts["small"], WHITE, box.width - 48)
            canvas.blit(ls, (box.centerx - ls.get_width() // 2, box.y + 128 + i * 34))
        if toast_msg:
            tt = fit_surf(toast_msg, fonts["small"], GOLD, box.width - 48)
            canvas.blit(tt, (box.centerx - tt.get_width() // 2, box.y + 260))
        if allow_ad_double and shards_earned > 0 and not doubled:
            draw_aaa_btn(canvas, dbl_r, f"WATCH AD: 2X SHARDS (+{shards_earned})", fonts["ui_bold"], GOLD, pressed=bool(ppos and dbl_r.collidepoint(*ppos)))
        show_next = is_campaign and campaign_won and not is_final_sector
        draw_aaa_btn(canvas, btn1_r, "NEXT SECTOR >" if show_next else "PLAY AGAIN", fonts["ui_bold"], GREEN, pressed=bool(ppos and btn1_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, btn2_r, "MAIN MENU", fonts["ui_bold"], GRAY, pressed=bool(ppos and btn2_r.collidepoint(*ppos)))
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx)
        if quit_req:
            return QUIT_TOKEN
        if back_req:
            sfx.play("click"); return "MENU"
        if tap:
            if allow_ad_double and shards_earned > 0 and not doubled and hit_tap(dbl_r, tap):
                def _bonus():
                    db["shards"] = db.get("shards", 0) + shards_earned
                if ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, f"+{shards_earned} BONUS SHARDS", on_reward=_bonus):
                    doubled = True
                elif getattr(ad_mgr, "last_status", "") == "QUIT":
                    return QUIT_TOKEN
            elif hit_tap(btn1_r, tap):
                sfx.play("click"); return "NEXT_SECTOR" if show_next else "AGAIN"
            elif hit_tap(btn2_r, tap):
                sfx.play("click"); return "MENU"
        clock.tick(60)
