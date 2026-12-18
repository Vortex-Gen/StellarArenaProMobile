import time
import pygame
from assets_loader import draw_screen_bg
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GREEN, YELLOW, GOLD, ORANGE, RED, WHITE, GRAY
from lifecycle import handle_common_event, is_back_event, QUIT_TOKEN
from monetization import get_ad_manager
from net_lan import LanSession
from storage import load_settings
from ui_menus import draw_btn
from progression import get_ship_upgrades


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


def lan_lobby_screen(screen, canvas, viewport, clock, assets, db, sfx, p1_ship, arena_mode, settings=None, bg_idx=None):
    fonts = assets["fonts"]
    use_bg = _resolve_bg_idx(settings, bg_idx)
    sess = LanSession()
    sess.start_discovery()
    ip_str = "192.168.43.1"
    status = "HOST A ROOM OR SELECT / TYPE HOST IP"
    role = None
    meta_wait = 0
    connecting = False
    meta_sent = False

    back_r = pygame.Rect(34, 24, 150, 44)
    host_r = pygame.Rect(70, 148, 490, 56)
    join_r = pygame.Rect(70, 294, 490, 52)
    keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", ".", "0", "DEL"]
    key_rects = [pygame.Rect(70 + (i % 3) * 168, 366 + (i // 3) * 62, 154, 52) for i in range(len(keys))]

    my_meta = {
        "ship": p1_ship,
        "arena": arena_mode,
        "skin": db.get("equipped_skin", "default"),
        "trail": db.get("equipped_trail", "default"),
        "upgrades": get_ship_upgrades(db, p1_ship),
    }

    while True:
        sess.poll_discovery()
        if connecting:
            cst = sess.poll_connect()
            if cst == "CONNECTED":
                connecting = False
                role = "client"
                status = "CONNECTED! SYNCING HANGAR..."
            elif cst == "FAILED":
                connecting = False
                status = f"FAILED: {sess.error or 'HOST UNREACHABLE'}"
        if sess.connected:
            sess.poll()
            if not meta_sent:
                sess.send_meta(my_meta)
                meta_sent = True
            meta_wait += 1
            status = f"SYNCING PEER... ({meta_wait // 60 + 1}/3S)"
            if sess.peer_meta or meta_wait >= 180:
                pm = sess.peer_meta or {"ship": p1_ship, "arena": arena_mode, "skin": "default", "trail": "default"}
                eff_ar = pm.get("arena", arena_mode) if role == "client" else arena_mode
                return sess, role or "host", pm.get("ship", p1_ship), eff_ar, pm

        draw_screen_bg(canvas, assets, use_bg, dim_alpha=125)
        draw_btn(canvas, back_r, "< BACK", fonts["ui_bold"], GRAY)
        hdr = _fit_surf("2P WI-FI / LAN LOBBY", fonts["h1"], CYAN, WIDTH - 420, fonts["h2"])
        canvas.blit(hdr, (WIDTH // 2 - hdr.get_width() // 2, 46 - hdr.get_height() // 2))
        sub = _fit_surf(f"YOUR IP: {sess.local_ip}   |   {status}", fonts["hud"], YELLOW, WIDTH - 80, fonts["small"])
        canvas.blit(sub, (WIDTH // 2 - sub.get_width() // 2, 86))

        draw_btn(canvas, host_r, "CREATE ROOM (AUTO-BROADCAST)", fonts["ui_bold"], GREEN)
        ip_box = pygame.Rect(70, 226, 490, 54)
        pygame.draw.rect(canvas, PANEL_BG, ip_box, border_radius=10)
        pygame.draw.rect(canvas, CYAN, ip_box, width=2, border_radius=10)
        it = _fit_surf(ip_str or "_", fonts["hud"], WHITE, ip_box.width - 28)
        canvas.blit(it, (ip_box.centerx - it.get_width() // 2, ip_box.centery - it.get_height() // 2))
        draw_btn(canvas, join_r, "CONNECTING..." if connecting else "JOIN HOST IP >", fonts["ui_bold"], ORANGE if connecting else CYAN)

        for kr, k in zip(key_rects, keys):
            draw_btn(canvas, kr, k, fonts["ui_bold"], RED if k == "DEL" else GRAY)

        rbox = pygame.Rect(620, 148, 590, 480)
        pygame.draw.rect(canvas, PANEL_BG, rbox, border_radius=14)
        pygame.draw.rect(canvas, GOLD, rbox, width=2, border_radius=14)
        rh = _fit_surf("NEARBY ROOMS", fonts["h2"], GOLD, rbox.width - 40)
        canvas.blit(rh, (rbox.centerx - rh.get_width() // 2, rbox.y + 18))

        room_btns = []
        rooms = list(sess.discovered_rooms.items())
        if not rooms:
            nt = _fit_surf("Scanning local Wi-Fi / Hotspot...", fonts["small"], GRAY, rbox.width - 40)
            canvas.blit(nt, (rbox.centerx - nt.get_width() // 2, rbox.y + 110))
        for idx, (rip, (rname, _)) in enumerate(rooms[:5]):
            rr = pygame.Rect(rbox.x + 28, rbox.y + 78 + idx * 72, rbox.width - 56, 56)
            draw_btn(canvas, rr, f"{rname}  [{rip}]  JOIN", fonts["ui_bold"], GREEN)
            room_btns.append((rr, rip))

        viewport.present(screen, canvas)
        clicked = None
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport):
                sess.close()
                return QUIT_TOKEN
            if is_back_event(ev):
                sess.close()
                return None
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked = viewport.norm_to_logical(ev.x, ev.y)
        if clicked:
            lx, ly = clicked
            if back_r.collidepoint(lx, ly):
                sfx.play("click")
                sess.close()
                return None
            if host_r.collidepoint(lx, ly) and not connecting:
                if sess.host("STELLAR DUEL"):
                    role = "host"
                    status = f"WAITING FOR PLAYER 2 ON {sess.local_ip}"
                    sfx.play("win")
                else:
                    status = f"HOST ERROR: {sess.error}"
            elif join_r.collidepoint(lx, ly) and not connecting and ip_str:
                connecting = True
                role = "client"
                status = f"CONNECTING TO {ip_str}..."
                sess.connect_async(ip_str)
                sfx.play("click")
            for rr, rip in room_btns:
                if rr.collidepoint(lx, ly) and not connecting:
                    ip_str = rip
                    connecting = True
                    role = "client"
                    status = f"CONNECTING TO {rip}..."
                    sess.connect_async(rip)
                    sfx.play("click")
            for kr, k in zip(key_rects, keys):
                if kr.collidepoint(lx, ly) and not connecting:
                    if k == "DEL":
                        ip_str = ip_str[:-1]
                    elif len(ip_str) < 15:
                        ip_str += k
                    sfx.play("click")
        clock.tick(60)


def lan_rematch_wait(screen, canvas, viewport, clock, fonts, sfx, sess, assets=None, settings=None, bg_idx=None):
    sess.send_rematch(True)
    use_bg = _resolve_bg_idx(settings, bg_idx)
    t0 = time.time()
    cancel_r = pygame.Rect(WIDTH // 2 - 120, HEIGHT // 2 + 56, 240, 48)
    while time.time() - t0 < 12.0:
        sess.poll()
        if not sess.connected:
            return False
        if sess.peer_wants_rematch:
            sess.reset_match_flags()
            return True
        if assets is not None:
            draw_screen_bg(canvas, assets, use_bg, dim_alpha=125)
        else:
            canvas.fill((6, 10, 22))
        rem = max(0, int(12.0 - (time.time() - t0)))
        t1 = _fit_surf("WAITING FOR OPPONENT REMATCH...", fonts["h2"], GOLD, WIDTH - 80, fonts["ui_bold"])
        t2 = _fit_surf(f"TIMEOUT IN {rem}S", fonts["hud"], CYAN, WIDTH - 80, fonts["small"])
        canvas.blit(t1, (WIDTH // 2 - t1.get_width() // 2, HEIGHT // 2 - 42))
        canvas.blit(t2, (WIDTH // 2 - t2.get_width() // 2, HEIGHT // 2 + 8))
        draw_btn(canvas, cancel_r, "BACK TO MENU", fonts["ui_bold"], RED)
        viewport.present(screen, canvas)
        clicked = None
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport):
                return QUIT_TOKEN
            if is_back_event(ev):
                sess.send_rematch(False)
                return False
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked = viewport.norm_to_logical(ev.x, ev.y)
        if clicked and cancel_r.collidepoint(*clicked):
            sess.send_rematch(False)
            return False
        clock.tick(60)
    return False


def second_wind_revive_modal(screen, canvas, viewport, clock, assets, sfx, db):
    fonts = assets["fonts"]
    ad_mgr = get_ad_manager()
    box = pygame.Rect(WIDTH // 2 - 280, HEIGHT // 2 - 150, 560, 320)
    ad_r = pygame.Rect(WIDTH // 2 - 220, HEIGHT // 2 + 24, 440, 52)
    skip_r = pygame.Rect(WIDTH // 2 - 140, HEIGHT // 2 + 94, 280, 44)
    snapshot = canvas.copy()
    dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dim.fill((6, 8, 18, 210))
    snapshot.blit(dim, (0, 0))

    while True:
        canvas.blit(snapshot, (0, 0))
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
        pygame.draw.rect(canvas, GOLD, box, width=2, border_radius=16)
        t1 = _fit_surf("SECOND WIND?", fonts["h1"], GOLD, box.width - 48, fonts["h2"])
        t2 = _fit_surf("Watch a short ad to restore 75% Hull & Full Shield!", fonts["small"], WHITE, box.width - 48)
        canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 30))
        canvas.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 98))
        draw_btn(canvas, ad_r, "WATCH AD & REVIVE", fonts["ui_bold"], GREEN)
        draw_btn(canvas, skip_r, "NO THANKS", fonts["small"], RED)
        viewport.present(screen, canvas)
        clicked = None
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport) or is_back_event(ev):
                return False
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked = viewport.norm_to_logical(ev.x, ev.y)
        if clicked:
            lx, ly = clicked
            if ad_r.collidepoint(lx, ly):
                res = ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, "SECOND WIND REVIVE")
                if getattr(ad_mgr, "last_status", "") == "QUIT":
                    return QUIT_TOKEN
                return res
            if skip_r.collidepoint(lx, ly):
                sfx.play("click")
                return False
        clock.tick(60)


def round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, title, subtitle, color, lines, is_campaign=False, campaign_won=False, is_final_sector=False, allow_ad_double=False, shards_earned=0, toast_msg=None):
    fonts = assets["fonts"]
    ad_mgr = get_ad_manager()
    doubled = False
    box = pygame.Rect(WIDTH // 2 - 310, HEIGHT // 2 - 210, 620, 420)
    dbl_r = pygame.Rect(box.x + 70, box.bottom - 144, 480, 46)
    btn1_r = pygame.Rect(box.x + 56, box.bottom - 80, 240, 50)
    btn2_r = pygame.Rect(box.right - 296, box.bottom - 80, 240, 50)
    snapshot = canvas.copy()
    dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dim.fill((6, 8, 18, 200))
    snapshot.blit(dim, (0, 0))

    while True:
        canvas.blit(snapshot, (0, 0))
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
        pygame.draw.rect(canvas, color, box, width=2, border_radius=16)
        t1 = _fit_surf(title, fonts["h1"], color, box.width - 48, fonts["h2"])
        t2 = _fit_surf(subtitle, fonts["hud"], GOLD if is_final_sector and campaign_won else CYAN, box.width - 48, fonts["small"])
        canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 24))
        canvas.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 78))
        for i, ln in enumerate(lines[:4]):
            ls = _fit_surf(ln, fonts["small"], WHITE, box.width - 48)
            canvas.blit(ls, (box.centerx - ls.get_width() // 2, box.y + 128 + i * 32))
        if toast_msg:
            tt = _fit_surf(toast_msg, fonts["tiny"], GOLD, box.width - 48)
            canvas.blit(tt, (box.centerx - tt.get_width() // 2, box.y + 252))
        if allow_ad_double and shards_earned > 0 and not doubled:
            draw_btn(canvas, dbl_r, f"WATCH AD: 2X SHARDS (+{shards_earned})", fonts["ui_bold"], GOLD)
        show_next = is_campaign and campaign_won and not is_final_sector
        draw_btn(canvas, btn1_r, "NEXT SECTOR >" if show_next else "PLAY AGAIN", fonts["ui_bold"], GREEN)
        draw_btn(canvas, btn2_r, "MAIN MENU", fonts["ui_bold"], GRAY)
        viewport.present(screen, canvas)
        clicked = None
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport):
                return QUIT_TOKEN
            if is_back_event(ev):
                sfx.play("click")
                return "MENU"
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked = viewport.norm_to_logical(ev.x, ev.y)
        if clicked:
            lx, ly = clicked
            if allow_ad_double and shards_earned > 0 and not doubled and dbl_r.collidepoint(lx, ly):
                def _bonus():
                    db["shards"] = db.get("shards", 0) + shards_earned
                if ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, f"+{shards_earned} BONUS SHARDS", on_reward=_bonus):
                    doubled = True
                elif getattr(ad_mgr, "last_status", "") == "QUIT":
                    return QUIT_TOKEN
            elif btn1_r.collidepoint(lx, ly):
                sfx.play("click")
                return "NEXT_SECTOR" if show_next else "AGAIN"
            elif btn2_r.collidepoint(lx, ly):
                sfx.play("click")
                return "MENU"
        clock.tick(60)
