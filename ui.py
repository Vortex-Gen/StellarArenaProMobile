import pygame
from assets_loader import draw_screen_bg
from config import (
    WIDTH, HEIGHT, PANEL_BG, CYAN, GREEN, YELLOW,
    RED, WHITE, GRAY, GOLD,
    ACHIEVEMENTS, MANUAL_SECTIONS,
)
from lifecycle import handle_common_event, is_back_event, QUIT_TOKEN
from progression import ensure_daily_missions, claim_daily_mission
from storage import load_settings
from ui_menus import draw_btn, main_menu, hangar_select
from ui_settings import settings_and_hud_screen, pause_modal

try:
    from campaign import CAMPAIGN_SECTORS
except Exception:
    CAMPAIGN_SECTORS = [
        {"name": "ORBITAL GATE", "enemy_ship": "ship_blue.png", "arena_mode": "walls", "boss": False, "desc": "Patrol interceptor skirmish", "reward": 120, "enemies": 1},
        {"name": "ASTEROID BELT", "enemy_ship": "ship_cyan.png", "arena_mode": "warp", "boss": False, "desc": "Warp-space dogfight", "reward": 150, "enemies": 2},
        {"name": "SOLAR FORGE", "enemy_ship": "ship_golg.png", "arena_mode": "walls", "boss": False, "desc": "Heavy solar flak", "reward": 180, "enemies": 2},
        {"name": "NEBULA RIFT", "enemy_ship": "ship_magenta.png", "arena_mode": "warp", "boss": False, "desc": "Stealth assassin ambush", "reward": 220, "enemies": 3},
        {"name": "OMEGA CORE", "enemy_ship": "suyg-removebg-preview.png", "arena_mode": "warp", "boss": True, "desc": "FINAL MOTHERSHIP BOSS", "reward": 500, "enemies": 1},
    ]


def _resolve_bg_idx(settings=None, bg_idx=None):
    if bg_idx is not None:
        return int(bg_idx)
    if settings is not None:
        return int(settings.get("bg_idx", 0))
    try:
        return int(load_settings().get("bg_idx", 0))
    except Exception:
        return 0


def _draw_fit(canvas, text, font, fallback_font, color, x, y, max_w):
    surf = font.render(text, True, color)
    if surf.get_width() > max_w and fallback_font is not None:
        surf = fallback_font.render(text, True, color)
    if surf.get_width() > max_w:
        f_use = fallback_font if fallback_font is not None else font
        t = text
        while len(t) > 4 and f_use.size(t + "..")[0] > max_w:
            t = t[:-1]
        surf = f_use.render(t + "..", True, color)
    canvas.blit(surf, (x, y))


def missions_modal(screen, canvas, viewport, clock, assets, db, sfx, settings=None, bg_idx=None):
    fonts = assets["fonts"]
    use_bg = _resolve_bg_idx(settings, bg_idx)
    back_rect = pygame.Rect(34, 24, 140, 44)
    while True:
        tasks = ensure_daily_missions(db)
        draw_screen_bg(canvas, assets, use_bg, dim_alpha=125)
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
            _draw_fit(canvas, t["title"], fonts["h2"], fonts["ui_bold"], WHITE, box.x + 24, box.y + 18, box.width - 245)
            prog_txt = f"PROGRESS: {t['progress']} / {t['target']}   |   REWARD: +{t['reward']} SHARDS"
            _draw_fit(canvas, prog_txt, fonts["hud"], fonts["small"], YELLOW, box.x + 24, box.y + 62, box.width - 245)
            c_rect = pygame.Rect(box.right - 200, box.centery - 24, 174, 48)
            lbl = "CLAIMED" if claimed else ("CLAIM!" if done else "IN PROGRESS")
            draw_btn(canvas, c_rect, lbl, fonts["ui_bold"], GREEN if (done and not claimed) else GRAY)
            if done and not claimed:
                btns.append((c_rect, i))

        viewport.present(screen, canvas)
        clicked = None
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport):
                return QUIT_TOKEN
            if is_back_event(ev):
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
            for r, idx in btns:
                if r.collidepoint(lx, ly):
                    if claim_daily_mission(db, idx):
                        sfx.play("achievement")
                    break
        clock.tick(60)


def records_and_manual_screen(screen, canvas, viewport, clock, assets, db, sfx, settings=None, bg_idx=None):
    fonts = assets["fonts"]
    use_bg = _resolve_bg_idx(settings, bg_idx)
    tab = "RECORDS"
    back_rect = pygame.Rect(34, 24, 140, 44)
    t1_rect = pygame.Rect(WIDTH // 2 - 220, 24, 200, 44)
    t2_rect = pygame.Rect(WIDTH // 2 + 20, 24, 200, 44)

    while True:
        draw_screen_bg(canvas, assets, use_bg, dim_alpha=125)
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
                _draw_fit(canvas, line, fonts["hud"], fonts["small"], WHITE, s_box.x + 28, s_box.y + 20 + i * 38, s_box.width - 56)

            unlocked = set(db.get("achievements", []))
            for idx, (aid, info) in enumerate(ACHIEVEMENTS.items()):
                c, r = idx % 2, idx // 2
                abox = pygame.Rect(60 + c * 590, 294 + r * 98, 570, 84)
                has_it = aid in unlocked
                pygame.draw.rect(canvas, (18, 28, 48) if has_it else PANEL_BG, abox, border_radius=10)
                pygame.draw.rect(canvas, info["color"] if has_it else GRAY, abox, width=2 if has_it else 1, border_radius=10)
                title_txt = f"{'[UNLOCKED] ' if has_it else '[LOCKED] '}{info['title']}"
                _draw_fit(canvas, title_txt, fonts["ui_bold"], fonts["small"], info["color"] if has_it else GRAY, abox.x + 18, abox.y + 14, abox.width - 36)
                _draw_fit(canvas, info["desc"], fonts["small"], fonts["tiny"], WHITE if has_it else GRAY, abox.x + 18, abox.y + 48, abox.width - 36)
        else:
            for idx, (sec_title, col, lines) in enumerate(MANUAL_SECTIONS):
                c, r = idx % 2, idx // 2
                mbox = pygame.Rect(52 + c * 600, 102 + r * 290, 576, 268)
                pygame.draw.rect(canvas, PANEL_BG, mbox, border_radius=12)
                pygame.draw.rect(canvas, col, mbox, width=2, border_radius=12)
                canvas.blit(fonts["h2"].render(sec_title, True, col), (mbox.x + 20, mbox.y + 16))
                for li, ln in enumerate(lines):
                    _draw_fit(canvas, ln, fonts["small"], fonts["tiny"], WHITE, mbox.x + 20, mbox.y + 64 + li * 44, mbox.width - 40)

        viewport.present(screen, canvas)
        clicked = None
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport):
                return QUIT_TOKEN
            if is_back_event(ev):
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
            if t1_rect.collidepoint(lx, ly):
                tab = "RECORDS"
                sfx.play("click")
            elif t2_rect.collidepoint(lx, ly):
                tab = "MANUAL"
                sfx.play("click")
        clock.tick(60)


def campaign_select_screen(screen, canvas, viewport, clock, assets, db, sfx, settings=None, bg_idx=None):
    fonts = assets["fonts"]
    use_bg = _resolve_bg_idx(settings, bg_idx)
    total = len(CAMPAIGN_SECTORS)
    page = 0
    per_page = 6
    back_rect = pygame.Rect(34, 24, 140, 44)
    page_rect = pygame.Rect(WIDTH - 244, 24, 210, 44)
    cards = [pygame.Rect(64 + (i % 3) * 395, 118 + (i // 3) * 280, 368, 250) for i in range(per_page)]
    stars_map = db.get("campaign_stars", {})

    while True:
        draw_screen_bg(canvas, assets, use_bg, dim_alpha=125)
        draw_btn(canvas, back_rect, "< MENU", fonts["ui_bold"], GRAY)
        hdr_txt = f"CAMPAIGN SECTORS ({total} MISSIONS)"
        hdr = fonts["h1"].render(hdr_txt, True, GOLD)
        if hdr.get_width() > 820:
            hdr = fonts["h2"].render(hdr_txt, True, GOLD)
        canvas.blit(hdr, (WIDTH // 2 - hdr.get_width() // 2, 46 - hdr.get_height() // 2))
        if total > per_page:
            draw_btn(canvas, page_rect, f"SECTORS {page * per_page + 1}-{min(total, (page + 1) * per_page)} >", fonts["small"], CYAN)

        start_i = page * per_page
        visible = CAMPAIGN_SECTORS[start_i:start_i + per_page]
        for idx, (rect, sec) in enumerate(zip(cards, visible)):
            real_i = start_i + idx
            st_cnt = max(0, min(3, int(stars_map.get(str(real_i), 0))))
            is_boss = bool(sec.get("boss", sec.get("is_boss", False)))
            col = RED if is_boss else (GOLD if st_cnt >= 3 else CYAN)
            pygame.draw.rect(canvas, PANEL_BG, rect, border_radius=14)
            pygame.draw.rect(canvas, col, rect, width=2, border_radius=14)
            title = sec.get("name", sec.get("title", f"SECTOR {real_i + 1}"))
            desc = sec.get("desc", "Sector engagement")
            ar = sec.get("arena_mode", sec.get("arena", "walls")).upper()
            if ar == "CAGE":
                ar = "WALLS"
            rew = sec.get("reward", sec.get("shard_reward", 150))
            en_cnt = sec.get("enemies", 1)
            _draw_fit(canvas, f"S{real_i + 1}: {title}", fonts["ui_bold"], fonts["small"], col, rect.x + 18, rect.y + 18, rect.width - 36)
            _draw_fit(canvas, desc, fonts["small"], fonts["tiny"], WHITE, rect.x + 18, rect.y + 58, rect.width - 36)
            _draw_fit(canvas, f"HOSTILES: {en_cnt}  |  {ar}  |  +{rew} SH", fonts["tiny"], None, YELLOW, rect.x + 18, rect.y + 96, rect.width - 36)
            canvas.blit(fonts["small"].render(f"RANK: {'*' * st_cnt}{'-' * (3 - st_cnt)}", True, GOLD), (rect.x + 18, rect.y + 128))
            draw_btn(canvas, pygame.Rect(rect.x + 24, rect.bottom - 58, rect.width - 48, 42), "DEPLOY >", fonts["ui_bold"], col)

        viewport.present(screen, canvas)
        clicked = None
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport):
                return QUIT_TOKEN
            if is_back_event(ev):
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
