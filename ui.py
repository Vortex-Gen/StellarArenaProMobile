import pygame
from config import (
    WIDTH, HEIGHT, PANEL_BG, CYAN, MAGENTA, GREEN, YELLOW,
    ORANGE, RED, WHITE, GRAY, GOLD,
    ACHIEVEMENTS, MANUAL_SECTIONS,
)
from progression import ensure_daily_missions, claim_daily_mission
from net_lan import LanSession, LanRoomScanner, get_local_ip, TCP_GAME_PORT
from monetization import get_ad_manager
from storage import save_db
from ui_menus import draw_btn, main_menu, hangar_select
from ui_settings import settings_and_hud_screen, pause_modal

try:
    from campaign import CAMPAIGN_SECTORS
except Exception:
    CAMPAIGN_SECTORS = [
        {"title": "SECTOR 1: ORBITAL GATE", "enemy_ship": "ship_blue.png", "arena": "walls", "is_boss": False, "desc": "Patrol interceptor skirmish", "shard_reward": 120, "gem_reward": 1},
        {"title": "SECTOR 2: ASTEROID BELT", "enemy_ship": "ship_cyan.png", "arena": "warp", "is_boss": False, "desc": "Warp-space dogfight", "shard_reward": 150, "gem_reward": 1},
        {"title": "SECTOR 3: SOLAR FORGE", "enemy_ship": "ship_golg.png", "arena": "walls", "is_boss": False, "desc": "Heavy solar flak", "shard_reward": 180, "gem_reward": 2},
        {"title": "SECTOR 4: NEBULA RIFT", "enemy_ship": "ship_magenta.png", "arena": "warp", "is_boss": False, "desc": "Stealth assassin ambush", "shard_reward": 220, "gem_reward": 2},
        {"title": "SECTOR 5: TITAN BASTION", "enemy_ship": "ship_water.png", "arena": "walls", "is_boss": False, "desc": "Armored dreadnought", "shard_reward": 260, "gem_reward": 3},
        {"title": "SECTOR 6: OMEGA CORE", "enemy_ship": "suyg-removebg-preview.png", "arena": "warp", "is_boss": True, "desc": "FINAL MOTHERSHIP BOSS", "shard_reward": 500, "gem_reward": 10},
    ]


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
            canvas.blit(fonts["h2"].render(t["title"], True, WHITE), (box.x + 24, box.y + 18))
            canvas.blit(fonts["hud"].render(f"PROGRESS: {t['progress']} / {t['target']}   |   REWARD: +{t['reward']} SHARDS", True, YELLOW), (box.x + 24, box.y + 62))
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
    total = len(CAMPAIGN_SECTORS)
    page = 0
    per_page = 6
    back_rect = pygame.Rect(34, 24, 140, 44)
    page_rect = pygame.Rect(WIDTH - 240, 24, 200, 44)
    cards = [pygame.Rect(64 + (i % 3) * 395, 118 + (i // 3) * 280, 368, 250) for i in range(per_page)]
    stars_map = db.get("campaign_stars", {})

    while True:
        canvas.fill((6, 10, 22))
        draw_btn(canvas, back_rect, "< MENU", fonts["ui_bold"], GRAY)
        hdr = fonts["h1"].render(f"CAMPAIGN SECTORS ({total} MISSIONS)", True, GOLD)
        canvas.blit(hdr, (WIDTH // 2 - hdr.get_width() // 2, 22))
        if total > per_page:
            draw_btn(canvas, page_rect, f"SECTORS {page * per_page + 1}-{min(total, (page + 1) * per_page)} >", fonts["small"], CYAN)

        start_i = page * per_page
        visible = CAMPAIGN_SECTORS[start_i:start_i + per_page]
        for idx, (rect, sec) in enumerate(zip(cards, visible)):
            real_i = start_i + idx
            st_cnt = int(stars_map.get(str(real_i), 0))
            is_boss = bool(sec.get("is_boss", False))
            col = RED if is_boss else (GOLD if st_cnt >= 3 else CYAN)
            pygame.draw.rect(canvas, PANEL_BG, rect, border_radius=14)
            pygame.draw.rect(canvas, col, rect, width=2, border_radius=14)
            title = sec.get("title", f"SECTOR {real_i + 1}")
            desc = sec.get("desc", sec.get("briefing", "Sector engagement"))
            ar = sec.get("arena", "walls").upper()
            rew = sec.get("shard_reward", 150)
            canvas.blit(fonts["ui_bold"].render(title[:26], True, col), (rect.x + 18, rect.y + 18))
            canvas.blit(fonts["small"].render(desc[:34], True, WHITE), (rect.x + 18, rect.y + 56))
            canvas.blit(fonts["tiny"].render(f"ARENA: {ar}  |  REWARD: +{rew} SH", True, YELLOW), (rect.x + 18, rect.y + 92))
            canvas.blit(fonts["small"].render(f"RANK: {'*' * st_cnt}{'-' * (3 - st_cnt)}", True, GOLD), (rect.x + 18, rect.y + 124))
            draw_btn(canvas, pygame.Rect(rect.x + 24, rect.bottom - 58, rect.width - 48, 42), "DEPLOY >", fonts["ui_bold"], col)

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
            if total > per_page and page_rect.collidepoint(lx, ly):
                page = (page + 1) % ((total + per_page - 1) // per_page)
                sfx.play("click")
            for idx, rect in enumerate(cards[:len(visible)]):
                if rect.collidepoint(lx, ly):
                    sfx.play("click")
                    return start_i + idx
        clock.tick(60)
