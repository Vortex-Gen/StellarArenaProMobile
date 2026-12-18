import pygame
from assets_loader import draw_screen_bg
from config import (
    WIDTH, HEIGHT, PANEL_BG, CYAN, GREEN, YELLOW,
    RED, WHITE, GRAY, GOLD, ACHIEVEMENTS, MANUAL_SECTIONS,
)
from lifecycle import QUIT_TOKEN
from progression import ensure_daily_missions, claim_daily_mission
from storage import load_settings
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, draw_safe_header, ScrollView, UITapTracker, hit_tap
from ui_menus import main_menu, hangar_select
from ui_settings import settings_and_hud_screen, pause_modal

try:
    from campaign import CAMPAIGN_SECTORS
except Exception:
    CAMPAIGN_SECTORS = [{"name": "ORBITAL GATE", "arena_mode": "walls", "boss": False, "desc": "Patrol skirmish", "reward": 120, "enemies": 1}]


def _resolve_bg_idx(settings=None, bg_idx=None):
    if bg_idx is not None:
        return int(bg_idx)
    if settings is not None:
        return int(settings.get("bg_idx", 0))
    try:
        return int(load_settings().get("bg_idx", 0))
    except Exception:
        return 0


def missions_modal(screen, canvas, viewport, clock, assets, db, sfx, settings=None, bg_idx=None):
    fonts = assets["fonts"]
    use_bg = _resolve_bg_idx(settings, bg_idx)
    tracker = UITapTracker()
    sv = ScrollView(pygame.Rect(60, 106, WIDTH - 120, HEIGHT - 128))

    while True:
        tasks = ensure_daily_missions(db)
        sv.set_content_height(len(tasks) * 142 + 12)
        draw_screen_bg(canvas, assets, use_bg, dim_alpha=125)
        ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, "DAILY TACTICAL MISSIONS", "< BACK", f"SHARDS: {db.get('shards', 0)}", YELLOW, ppos)

        btns = []
        canvas.set_clip(sv.rect)
        for i, t in enumerate(tasks):
            box = pygame.Rect(74, int(112 + i * 142 - sv.scroll_y), WIDTH - 168, 124)
            done = t["progress"] >= t["target"]
            claimed = t.get("claimed", False)
            pygame.draw.rect(canvas, PANEL_BG, box, border_radius=14)
            pygame.draw.rect(canvas, GREEN if done else CYAN, box, width=2, border_radius=14)
            canvas.blit(fit_surf(t["title"], fonts["h2"], WHITE, box.width - 260), (box.x + 24, box.y + 18))
            pt = f"PROGRESS: {t['progress']} / {t['target']}   |   REWARD: +{t['reward']} SHARDS"
            canvas.blit(fit_surf(pt, fonts["hud"], YELLOW, box.width - 260), (box.x + 24, box.y + 68))
            c_rect = pygame.Rect(box.right - 220, box.centery - 28, 196, 56)
            lbl = "CLAIMED" if claimed else ("CLAIM!" if done else "IN PROGRESS")
            draw_aaa_btn(canvas, c_rect, lbl, fonts["ui_bold"], GREEN if (done and not claimed) else GRAY, pressed=bool(ppos and c_rect.collidepoint(*ppos)))
            if done and not claimed:
                btns.append((c_rect, i))
        canvas.set_clip(None)
        sv.draw_scrollbar(canvas, GREEN)

        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx, [sv])
        if quit_req:
            return QUIT_TOKEN
        if back_req:
            return None
        if tap:
            if hit_tap(back_r, tap):
                sfx.play("click"); return None
            for r, idx in btns:
                if hit_tap(r, tap, slop=8, clip_rect=sv.rect):
                    if claim_daily_mission(db, idx):
                        sfx.play("achievement")
                    break
        clock.tick(60)


def records_and_manual_screen(screen, canvas, viewport, clock, assets, db, sfx, settings=None, bg_idx=None):
    fonts = assets["fonts"]
    use_bg = _resolve_bg_idx(settings, bg_idx)
    tab, tracker = "RECORDS", UITapTracker()
    sv = ScrollView(pygame.Rect(44, 106, WIDTH - 88, HEIGHT - 128))
    t1_r = pygame.Rect(WIDTH // 2 - 220, 20, 210, 52)
    t2_r = pygame.Rect(WIDTH // 2 + 10, 20, 210, 52)

    while True:
        draw_screen_bg(canvas, assets, use_bg, dim_alpha=125)
        ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, "", "< BACK", None, GOLD, ppos)
        draw_aaa_btn(canvas, t1_r, "PILOT RECORDS", fonts["ui_bold"], CYAN if tab == "RECORDS" else GRAY, pressed=bool(ppos and t1_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, t2_r, "FLIGHT MANUAL", fonts["ui_bold"], GOLD if tab == "MANUAL" else GRAY, pressed=bool(ppos and t2_r.collidepoint(*ppos)))

        canvas.set_clip(sv.rect)
        y0 = int(112 - sv.scroll_y)
        if tab == "RECORDS":
            s_box = pygame.Rect(52, y0, WIDTH - 124, 194)
            pygame.draw.rect(canvas, PANEL_BG, s_box, border_radius=14)
            pygame.draw.rect(canvas, CYAN, s_box, width=2, border_radius=14)
            stats = [
                f"TOTAL MATCHES: {db.get('matches', 0)}   |   VERSUS WINS: {db.get('p1_wins', 0)}",
                f"BEST STREAK: {db.get('best_streak', 0)}   |   BEST WAVE: {db.get('best_wave', 0)}",
                f"BEST COMBO: {db.get('best_combo', 0)}x   |   ASTEROIDS: {db.get('asteroids_destroyed', 0)}",
                f"TOTAL DAMAGE DEALT: {db.get('total_damage', 0)}",
            ]
            for i, line in enumerate(stats):
                canvas.blit(fit_surf(line, fonts["hud"], WHITE, s_box.width - 48), (s_box.x + 24, s_box.y + 18 + i * 42))

            unlocked = set(db.get("achievements", []))
            ach_items = list(ACHIEVEMENTS.items())
            for idx, (aid, info) in enumerate(ach_items):
                c, r = idx % 2, idx // 2
                abox = pygame.Rect(52 + c * 590, y0 + 214 + r * 114, 572, 98)
                has_it = aid in unlocked
                pygame.draw.rect(canvas, (18, 30, 52) if has_it else PANEL_BG, abox, border_radius=12)
                pygame.draw.rect(canvas, info["color"] if has_it else GRAY, abox, width=2 if has_it else 1, border_radius=12)
                canvas.blit(fit_surf(f"{'[UNLOCKED] ' if has_it else '[LOCKED] '}{info['title']}", fonts["ui_bold"], info["color"] if has_it else GRAY, abox.width - 36), (abox.x + 18, abox.y + 14))
                canvas.blit(fit_surf(info["desc"], fonts["small"], WHITE if has_it else GRAY, abox.width - 36), (abox.x + 18, abox.y + 52))
            sv.set_content_height(224 + ((len(ach_items) + 1) // 2) * 114)
        else:
            for idx, (sec_title, col, lines) in enumerate(MANUAL_SECTIONS):
                mbox = pygame.Rect(52, y0 + idx * 246, WIDTH - 124, 228)
                pygame.draw.rect(canvas, PANEL_BG, mbox, border_radius=14)
                pygame.draw.rect(canvas, col, mbox, width=2, border_radius=14)
                canvas.blit(fonts["h2"].render(sec_title, True, col), (mbox.x + 22, mbox.y + 16))
                for li, ln in enumerate(lines):
                    canvas.blit(fit_surf(ln, fonts["small"], WHITE, mbox.width - 44), (mbox.x + 22, mbox.y + 58 + li * 40))
            sv.set_content_height(len(MANUAL_SECTIONS) * 246 + 10)
        canvas.set_clip(None)
        sv.draw_scrollbar(canvas, CYAN if tab == "RECORDS" else GOLD)

        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx, [sv])
        if quit_req:
            return QUIT_TOKEN
        if back_req:
            return None
        if tap:
            if hit_tap(back_r, tap):
                sfx.play("click"); return None
            if hit_tap(t1_r, tap):
                tab = "RECORDS"; sv.scroll_y = 0.0; sfx.play("click")
            elif hit_tap(t2_r, tap):
                tab = "MANUAL"; sv.scroll_y = 0.0; sfx.play("click")
        clock.tick(60)


def campaign_select_screen(screen, canvas, viewport, clock, assets, db, sfx, settings=None, bg_idx=None):
    fonts = assets["fonts"]
    use_bg = _resolve_bg_idx(settings, bg_idx)
    total, tracker = len(CAMPAIGN_SECTORS), UITapTracker()
    stars_map = db.get("campaign_stars", {})
    sv = ScrollView(pygame.Rect(44, 104, WIDTH - 88, HEIGHT - 122))
    rows_n = (total + 1) // 2
    sv.set_content_height(rows_n * 212 + 12)

    while True:
        draw_screen_bg(canvas, assets, use_bg, dim_alpha=125)
        ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, f"SECTOR CAMPAIGN ({total} MISSIONS)", "< MENU", "SCROLL TO EXPLORE", CYAN, ppos)

        cards = []
        canvas.set_clip(sv.rect)
        for idx, sec in enumerate(CAMPAIGN_SECTORS):
            c, r = idx % 2, idx // 2
            rect = pygame.Rect(52 + c * 594, int(110 + r * 212 - sv.scroll_y), 576, 194)
            cards.append((rect, idx))
            st_cnt = max(0, min(3, int(stars_map.get(str(idx), 0))))
            is_boss = bool(sec.get("boss", sec.get("is_boss", False)))
            col = RED if is_boss else (GOLD if st_cnt >= 3 else CYAN)
            pygame.draw.rect(canvas, PANEL_BG, rect, border_radius=14)
            pygame.draw.rect(canvas, col, rect, width=2, border_radius=14)
            title = sec.get("name", sec.get("title", f"SECTOR {idx + 1}"))
            ar = sec.get("arena_mode", sec.get("arena", "walls")).upper()
            ar = "WALLS" if ar == "CAGE" else ar
            rew, en_cnt = sec.get("reward", 150), sec.get("enemies", 1)
            canvas.blit(fit_surf(f"S{idx + 1}: {title}", fonts["h2"], col, rect.width - 36), (rect.x + 20, rect.y + 16))
            for li, ln in enumerate(wrap_text(sec.get("desc", ""), fonts["small"], rect.width - 210, max_lines=2)):
                canvas.blit(fit_surf(ln, fonts["small"], WHITE, rect.width - 210), (rect.x + 20, rect.y + 56 + li * 26))
            canvas.blit(fit_surf(f"HOSTILES: {en_cnt}  |  {ar}  |  +{rew} SH", fonts["small"], YELLOW, rect.width - 210), (rect.x + 20, rect.y + 116))
            canvas.blit(fonts["hud"].render(f"RANK: {'*' * st_cnt}{'-' * (3 - st_cnt)}", True, GOLD), (rect.x + 20, rect.y + 150))
            dep_r = pygame.Rect(rect.right - 178, rect.bottom - 72, 158, 52)
            draw_aaa_btn(canvas, dep_r, "DEPLOY >", fonts["ui_bold"], col, pressed=bool(ppos and dep_r.collidepoint(*ppos)))
        canvas.set_clip(None)
        sv.draw_scrollbar(canvas, GOLD)

        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx, [sv])
        if quit_req:
            return QUIT_TOKEN
        if back_req:
            return None
        if tap:
            if hit_tap(back_r, tap):
                sfx.play("click"); return None
            for rect, idx in cards:
                if hit_tap(rect, tap, slop=4, clip_rect=sv.rect):
                    sfx.play("click"); return idx
        clock.tick(60)
