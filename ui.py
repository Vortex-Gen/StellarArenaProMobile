import pygame
from config import (
    WIDTH, HEIGHT, PANEL_BG, CYAN, MAGENTA, GREEN, YELLOW,
    ORANGE, RED, WHITE, GRAY, GOLD, PURPLE,
    SHIP_CONFIG, ACHIEVEMENTS, MANUAL_SECTIONS,
)
from progression import ensure_daily_missions, claim_daily_mission
from net_lan import LanSession, LanRoomScanner, get_local_ip, TCP_GAME_PORT
from monetization import get_ad_manager
from storage import save_db
from ui_menus import draw_btn, main_menu, hangar_select
from ui_settings import settings_and_hud_screen, pause_modal


def missions_modal(screen, canvas, viewport, clock, assets, db, sfx):
    fonts = assets["fonts"]
    back_rect = pygame.Rect(34, 24, 140, 44)
    while True:
        tasks = ensure_daily_missions(db)
        canvas.fill((6, 10, 22))
        draw_btn(canvas, back_rect, "< BACK", fonts["ui_bold"], GRAY)
        hdr = fonts["h1"].render("DAILY TACTICAL MISSIONS", True, GREEN)
        canvas.blit(hdr, (WIDTH // 2 - hdr.get_width() // 2, 22))

        btns = []
        for i, t in enumerate(tasks):
            box = pygame.Rect(110, 118 + i * 135, WIDTH - 220, 112)
            done = t["progress"] >= t["target"]
            claimed = t.get("claimed", False)
            pygame.draw.rect(canvas, PANEL_BG, box, border_radius=12)
            pygame.draw.rect(canvas, GREEN if done else CYAN, box, width=2, border_radius=12)
            tt = fonts["h2"].render(t["title"], True, WHITE)
            pt = fonts["hud"].render(f"PROGRESS: {t['progress']} / {t['target']}   |   REWARD: +{t['reward']} SHARDS", True, YELLOW)
            canvas.blit(tt, (box.x + 24, box.y + 18))
            canvas.blit(pt, (box.x + 24, box.y + 62))
            c_rect = pygame.Rect(box.right - 200, box.centery - 24, 174, 48)
            lbl = "CLAIMED" if claimed else ("CLAIM!" if done else "IN PROGRESS")
            draw_btn(canvas, c_rect, lbl, fonts["ui_bold"], GREEN if (done and not claimed) else GRAY)
            if done and not claimed:
                btns.append((c_rect, i))

        viewport.present(screen, canvas)
        clicked = None
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE):
                return
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked = viewport.norm_to_logical(ev.x, ev.y)
        if clicked:
            lx, ly = clicked
            if back_rect.collidepoint(lx, ly):
                sfx.play("click")
                return
            for r, idx in btns:
                if r.collidepoint(lx, ly):
                    if claim_daily_mission(db, idx):
                        sfx.play("achievement")
                    break
        clock.tick(60)


def records_and_manual_screen(screen, canvas, viewport, clock, assets, db, sfx):
    fonts = assets["fonts"]
    tab = "RECORDS"
    back_rect = pygame.Rect(34, 24, 140, 44)
    t1_rect = pygame.Rect(WIDTH // 2 - 220, 24, 200, 44)
    t2_rect = pygame.Rect(WIDTH // 2 + 20, 24, 200, 44)

    while True:
        canvas.fill((6, 10, 22))
        draw_btn(canvas, back_rect, "< BACK", fonts["ui_bold"], GRAY)
        draw_btn(canvas, t1_rect, "PILOT RECORDS", fonts["ui_bold"], CYAN if tab == "RECORDS" else GRAY)
        draw_btn(canvas, t2_rect, "FLIGHT MANUAL", fonts["ui_bold"], GOLD if tab == "MANUAL" else GRAY)

        if tab == "RECORDS":
            stats = [
                f"TOTAL MATCHES: {db.get('matches', 0)}",
                f"VERSUS WINS: {db.get('p1_wins', 0)}   |   BEST STREAK: {db.get('best_streak', 0)}",
                f"BEST WAVE: {db.get('best_wave', 0)}   |   BEST COMBO: {db.get('best_combo', 0)}x",
                f"ASTEROIDS SHATTERED: {db.get('asteroids_destroyed', 0)}   |   TOTAL DMG: {db.get('total_damage', 0)}",
            ]
            s_box = pygame.Rect(60, 96, WIDTH - 120, 175)
            pygame.draw.rect(canvas, PANEL_BG, s_box, border_radius=12)
            pygame.draw.rect(canvas, CYAN, s_box, width=2, border_radius=12)
            for i, line in enumerate(stats):
                canvas.blit(fonts["ui_bold"].render(line, True, WHITE), (s_box.x + 28, s_box.y + 18 + i * 38))

            unlocked = set(db.get("achievements", []))
            for idx, (aid, info) in enumerate(ACHIEVEMENTS.items()):
                c, r = idx % 2, idx // 2
                abox = pygame.Rect(60 + c * 590, 294 + r * 98, 570, 84)
                has_it = aid in unlocked
                pygame.draw.rect(canvas, (18, 28, 48) if has_it else PANEL_BG, abox, border_radius=10)
                pygame.draw.rect(canvas, info["color"] if has_it else GRAY, abox, width=2 if has_it else 1, border_radius=10)
                t1 = fonts["ui_bold"].render(f"{'[UNLOCKED] ' if has_it else '[LOCKED] '}{info['title']}", True, info["color"] if has_it else GRAY)
                t2 = fonts["small"].render(info["desc"], True, WHITE if has_it else GRAY)
                canvas.blit(t1, (abox.x + 18, abox.y + 14))
                canvas.blit(t2, (abox.x + 18, abox.y + 48))
        else:
            for idx, (sec_title, col, lines) in enumerate(MANUAL_SECTIONS):
                c, r = idx % 2, idx // 2
                mbox = pygame.Rect(52 + c * 600, 102 + r * 290, 576, 268)
                pygame.draw.rect(canvas, PANEL_BG, mbox, border_radius=12)
                pygame.draw.rect(canvas, col, mbox, width=2, border_radius=12)
                canvas.blit(fonts["h2"].render(sec_title, True, col), (mbox.x + 20, mbox.y + 16))
                for li, ln in enumerate(lines):
                    canvas.blit(fonts["small"].render(ln, True, WHITE), (mbox.x + 20, mbox.y + 64 + li * 44))

        viewport.present(screen, canvas)
        clicked = None
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE):
                return
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked = viewport.norm_to_logical(ev.x, ev.y)
        if clicked:
            lx, ly = clicked
            if back_rect.collidepoint(lx, ly):
                sfx.play("click")
                return
            if t1_rect.collidepoint(lx, ly):
                tab = "RECORDS"
                sfx.play("click")
            elif t2_rect.collidepoint(lx, ly):
                tab = "MANUAL"
                sfx.play("click")
        clock.tick(60)


def campaign_select_screen(screen, canvas, viewport, clock, assets, db, sfx):
    fonts = assets["fonts"]
    sectors = [
        ("SECTOR 1: ORBITAL GATE", "ship_blue.png", "walls", False, "Patrol interceptor skirmish"),
        ("SECTOR 2: ASTEROID BELT", "ship_cyan.png", "warp", False, "High-speed warp-space dogfight"),
        ("SECTOR 3: SOLAR FORGE", "ship_golg.png", "walls", False, "Solar bomber & heavy flak"),
        ("SECTOR 4: NEBULA RIFT", "ship_magenta.png", "warp", False, "Stealth assassin ambush"),
        ("SECTOR 5: TITAN BASTION", "ship_water.png", "walls", False, "Armored dreadnought blockade"),
        ("SECTOR 6: OMEGA CORE", "suyg-removebg-preview.png", "warp", True, "FINAL MOTHERSHIP BOSS"),
    ]
    back_rect = pygame.Rect(34, 24, 140, 44)
    cards = [pygame.Rect(64 + (i % 3) * 395, 118 + (i // 3) * 280, 368, 250) for i in range(6)]
    stars_map = db.get("campaign_stars", {})

    while True:
        canvas.fill((6, 10, 22))
        draw_btn(canvas, back_rect, "< MENU", fonts["ui_bold"], GRAY)
        hdr = fonts["h1"].render("GALACTIC CAMPAIGN SECTORS", True, GOLD)
        canvas.blit(hdr, (WIDTH // 2 - hdr.get_width() // 2, 22))

        for i, (rect, (title, _, ar, is_boss, desc)) in enumerate(zip(cards, sectors)):
            st_cnt = int(stars_map.get(str(i), 0))
            col = RED if is_boss else (GOLD if st_cnt >= 3 else CYAN)
            pygame.draw.rect(canvas, PANEL_BG, rect, border_radius=14)
            pygame.draw.rect(canvas, col, rect, width=2, border_radius=14)
            canvas.blit(fonts["ui_bold"].render(title, True, col), (rect.x + 18, rect.y + 20))
            canvas.blit(fonts["small"].render(desc, True, WHITE), (rect.x + 18, rect.y + 62))
            canvas.blit(fonts["tiny"].render(f"ARENA: {ar.upper()}   |   STARS: {'*' * st_cnt}{'-' * (3 - st_cnt)}", True, YELLOW), (rect.x + 18, rect.y + 98))
            draw_btn(canvas, pygame.Rect(rect.x + 24, rect.bottom - 62, rect.width - 48, 44), "DEPLOY >", fonts["ui_bold"], col)

        viewport.present(screen, canvas)
        clicked = None
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE):
                return None
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked = viewport.norm_to_logical(ev.x, ev.y)
        if clicked:
            lx, ly = clicked
            if back_rect.collidepoint(lx, ly):
                sfx.play("click")
                return None
            for i, rect in enumerate(cards):
                if rect.collidepoint(lx, ly):
                    sfx.play("click")
                    return i
        clock.tick(60)


def lan_lobby_screen(screen, canvas, viewport, clock, assets, db, sfx, selected_ship, arena_mode):
    fonts = assets["fonts"]
    session = LanSession()
    scanner = LanRoomScanner()
    local_ip = get_local_ip()
    ip_input = local_ip.rsplit(".", 1)[0] + "." if "." in local_ip else "192.168.43.1"
    status = "SCANNING WI-FI / HOTSPOT FOR ROOMS..."

    back_rect = pygame.Rect(34, 24, 140, 44)
    host_rect = pygame.Rect(64, 118, 520, 74)
    join_rect = pygame.Rect(64, 495, 520, 62)
    keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", ".", "0", "DEL"]
    pad_rects = [pygame.Rect(64 + (i % 6) * 88, 286 + (i // 6) * 62, 80, 52) for i in range(12)]

    while True:
        rooms = scanner.poll()
        session.poll()
        if session.connected:
            session.send_meta(selected_ship, db.get("equipped_skin", "default"), db.get("equipped_trail", "default"), arena_mode)
            wait_f = 0
            while wait_f < 45 and not session.peer_meta:
                session.poll()
                wait_f += 1
                clock.tick(60)
            scanner.close()
            peer_ship = session.peer_meta.get("ship", "ship_blue.png")
            eff_arena = session.peer_meta.get("arena", arena_mode) if session.role == "client" else arena_mode
            return session, session.role, peer_ship, eff_arena, session.peer_meta

        canvas.fill((6, 10, 22))
        draw_btn(canvas, back_rect, "< BACK", fonts["ui_bold"], GRAY)
        hdr = fonts["h1"].render("2P LAN WI-FI LOBBY", True, GREEN)
        canvas.blit(hdr, (WIDTH // 2 - hdr.get_width() // 2, 22))
        ip_s = fonts["ui_bold"].render(f"YOUR IP: {local_ip}", True, CYAN)
        canvas.blit(ip_s, (WIDTH - ip_s.get_width() - 40, 32))

        draw_btn(canvas, host_rect, "CREATE ROOM (AUTO-BROADCAST)" if session.role != "host" else f"HOSTING ON {local_ip}... WAITING FOR P2", fonts["ui_bold"], GREEN)
        ip_box = pygame.Rect(64, 214, 520, 54)
        pygame.draw.rect(canvas, PANEL_BG, ip_box, border_radius=10)
        pygame.draw.rect(canvas, CYAN, ip_box, width=2, border_radius=10)
        canvas.blit(fonts["h2"].render(f"HOST IP: {ip_input}", True, WHITE), (ip_box.x + 18, ip_box.y + 14))

        for pr, k in zip(pad_rects, keys):
            draw_btn(canvas, pr, k, fonts["ui_bold"], ORANGE if k == "DEL" else CYAN)
        draw_btn(canvas, join_rect, "JOIN HOST IP >", fonts["ui_bold"], GOLD)

        r_panel = pygame.Rect(630, 118, 586, 440)
        pygame.draw.rect(canvas, PANEL_BG, r_panel, border_radius=14)
        pygame.draw.rect(canvas, GREEN, r_panel, width=2, border_radius=14)
        canvas.blit(fonts["h2"].render(f"NEARBY ROOMS ({len(rooms)})", True, GREEN), (r_panel.x + 22, r_panel.y + 18))

        room_btns = []
        if not rooms:
            canvas.blit(fonts["hud"].render("No rooms detected yet. Tap CREATE ROOM on Host phone!", True, GRAY), (r_panel.x + 22, r_panel.y + 84))
        for idx, rm in enumerate(rooms[:5]):
            rr = pygame.Rect(r_panel.x + 22, r_panel.y + 68 + idx * 70, r_panel.width - 44, 58)
            draw_btn(canvas, rr, f"{rm['host']}  |  {rm['ip']}  [{rm['arena']}]  - TAP TO JOIN", fonts["small"], CYAN)
            room_btns.append((rr, rm))

        canvas.blit(fonts["small"].render(session.error or status, True, YELLOW), (64, HEIGHT - 42))
        viewport.present(screen, canvas)

        clicked = None
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE):
                scanner.close()
                session.close()
                return None
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_BACKSPACE:
                    ip_input = ip_input[:-1]
                elif ev.unicode in "0123456789." and len(ip_input) < 15:
                    ip_input += ev.unicode
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked = viewport.norm_to_logical(ev.x, ev.y)

        if clicked:
            lx, ly = clicked
            if back_rect.collidepoint(lx, ly):
                scanner.close()
                session.close()
                sfx.play("click")
                return None
            if host_rect.collidepoint(lx, ly):
                if session.start_host(TCP_GAME_PORT, f"PILOT-LV{db.get('level', 1)}", arena_mode):
                    status = f"BROADCASTING ROOM AT {local_ip}..."
                    sfx.play("win")
            elif join_rect.collidepoint(lx, ly) and len(ip_input) >= 7:
                if session.connect_to(ip_input, TCP_GAME_PORT):
                    sfx.play("win")
            for pr, k in zip(pad_rects, keys):
                if pr.collidepoint(lx, ly):
                    ip_input = ip_input[:-1] if k == "DEL" else (ip_input + k if len(ip_input) < 15 else ip_input)
                    sfx.play("click")
                    break
            for rr, rm in room_btns:
                if rr.collidepoint(lx, ly):
                    if session.connect_to(rm["ip"], rm["port"]):
                        sfx.play("win")
                    break
        clock.tick(60)


def second_wind_revive_modal(screen, canvas, viewport, clock, assets, sfx, db):
    fonts = assets["fonts"]
    ad_mgr = get_ad_manager()
    snapshot = canvas.copy()
    box = pygame.Rect(WIDTH // 2 - 270, HEIGHT // 2 - 165, 540, 330)
    ad_r = pygame.Rect(box.x + 45, box.y + 125, 450, 52)
    gem_r = pygame.Rect(box.x + 45, box.y + 190, 450, 52)
    end_r = pygame.Rect(box.centerx - 120, box.bottom - 56, 240, 42)
    revived = False

    while True:
        canvas.blit(snapshot, (0, 0))
        dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        dim.fill((4, 6, 14, 195))
        canvas.blit(dim, (0, 0))
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
        pygame.draw.rect(canvas, RED, box, width=3, border_radius=16)
        t1 = fonts["h1"].render("HULL CRITICAL!", True, RED)
        t2 = fonts["hud"].render("DEPLOY EMERGENCY SECOND WIND?", True, WHITE)
        canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 22))
        canvas.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 72))

        draw_btn(canvas, ad_r, "WATCH AD: FREE REVIVE (75% HP)", fonts["ui_bold"], GOLD, (34, 30, 56), GOLD)
        has_gems = db.get("gems", 0) >= 10
        draw_btn(canvas, gem_r, f"10 NOVA CORES: INSTANT REVIVE ({db.get('gems', 0)})", fonts["ui_bold"], CYAN if has_gems else GRAY)
        draw_btn(canvas, end_r, "END RUN", fonts["small"], GRAY)

        viewport.present(screen, canvas)
        clicked = None
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return False
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked = viewport.norm_to_logical(ev.x, ev.y)
        if clicked:
            lx, ly = clicked
            if ad_r.collidepoint(lx, ly):
                def _on_rev():
                    nonlocal revived
                    revived = True
                if ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, "EMERGENCY SECOND WIND REVIVE", on_reward=_on_rev) and revived:
                    return True
            elif gem_r.collidepoint(lx, ly) and has_gems:
                db["gems"] -= 10
                save_db(db)
                sfx.play("powerup")
                return True
            elif end_r.collidepoint(lx, ly):
                sfx.play("click")
                return False
        clock.tick(60)


def round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, title, subtitle, accent_col, rewards_lines=None, is_campaign=False, campaign_won=False, allow_ad_double=False, shards_earned=0):
    fonts = assets["fonts"]
    ad_mgr = get_ad_manager()
    snapshot = canvas.copy()
    doubled = False

    box = pygame.Rect(WIDTH // 2 - 310, HEIGHT // 2 - 205, 620, 410)
    ad_btn = pygame.Rect(box.centerx - 220, box.bottom - 134, 440, 48)
    primary_btn = pygame.Rect(box.x + 40, box.bottom - 68, 255, 50)
    menu_btn = pygame.Rect(box.right - 295, box.bottom - 68, 255, 50)

    while True:
        canvas.blit(snapshot, (0, 0))
        dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        dim.fill((4, 6, 14, 195))
        canvas.blit(dim, (0, 0))
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
        pygame.draw.rect(canvas, accent_col, box, width=3, border_radius=16)

        t1 = fonts["h1"].render(title, True, accent_col)
        t2 = fonts["ui_bold"].render(subtitle, True, WHITE)
        canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 24))
        canvas.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 74))

        for i, line in enumerate((rewards_lines or [])[:5]):
            rl = fonts["hud"].render(line, True, GOLD if "SHARD" in line or "LEVEL" in line else CYAN)
            canvas.blit(rl, (box.centerx - rl.get_width() // 2, box.y + 118 + i * 28))

        if allow_ad_double and shards_earned > 0 and not doubled:
            draw_btn(canvas, ad_btn, f"WATCH AD: 2X SHARDS (+{shards_earned} BONUS)", fonts["ui_bold"], GOLD, (34, 30, 56), GOLD)

        p_lbl = "NEXT SECTOR >" if (is_campaign and campaign_won) else "PLAY AGAIN"
        draw_btn(canvas, primary_btn, p_lbl, fonts["ui_bold"], GREEN)
        draw_btn(canvas, menu_btn, "MAIN MENU", fonts["ui_bold"], CYAN)

        viewport.present(screen, canvas)
        clicked = None
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return "MENU"
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked = viewport.norm_to_logical(ev.x, ev.y)

        if clicked:
            lx, ly = clicked
            if allow_ad_double and shards_earned > 0 and not doubled and ad_btn.collidepoint(lx, ly):
                def _grant_2x():
                    db["shards"] = db.get("shards", 0) + int(shards_earned)
                    save_db(db)
                if ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, f"+{shards_earned} BONUS STAR SHARDS", on_reward=_grant_2x):
                    doubled = True
                    if rewards_lines is not None:
                        rewards_lines.append(f"2X AD BONUS: +{shards_earned} SHARDS!")
            elif primary_btn.collidepoint(lx, ly):
                sfx.play("click")
                return "NEXT_SECTOR" if (is_campaign and campaign_won) else "AGAIN"
            elif menu_btn.collidepoint(lx, ly):
                sfx.play("click")
                return "MENU"
        clock.tick(60)
