import pygame
from assets_loader import draw_screen_bg
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GREEN, YELLOW, RED, WHITE, GRAY, GOLD, ACHIEVEMENTS, MANUAL_SECTIONS
from lifecycle import QUIT_TOKEN
from progression import ensure_daily_missions, claim_daily_mission, get_rank_info
from storage import load_settings
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, draw_rank_badge, draw_safe_header, ScrollView, UITapTracker, hit_tap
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
    fonts, use_bg, tracker = assets["fonts"], _resolve_bg_idx(settings, bg_idx), UITapTracker()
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
            done, claimed = t["progress"] >= t["target"], t.get("claimed", False)
            pygame.draw.rect(canvas, PANEL_BG, box, border_radius=14)
            pygame.draw.rect(canvas, GREEN if done else CYAN, box, 2, border_radius=14)
            canvas.blit(fit_surf(t["title"], fonts["h2"], WHITE, box.width - 260), (box.x + 24, box.y + 18))
            sh_i = (assets.get("ui_icons") or {}).get("icon_shard")
            if sh_i: canvas.blit(pygame.transform.smoothscale(sh_i, (28, 28)), (box.x + 24, box.y + 64))
            canvas.blit(fit_surf(f"PROGRESS: {t['progress']}/{t['target']}  |  +{t['reward']} SHARDS", fonts["hud"], YELLOW, box.width - 300), (box.x + (58 if sh_i else 24), box.y + 68))
            cr = pygame.Rect(box.right - 220, box.centery - 28, 196, 56)
            draw_aaa_btn(canvas, cr, "CLAIMED" if claimed else ("CLAIM!" if done else "IN PROGRESS"), fonts["ui_bold"], GREEN if (done and not claimed) else GRAY, pressed=bool(ppos and cr.collidepoint(*ppos)))
            if done and not claimed:
                btns.append((cr, i))
        canvas.set_clip(None)
        sv.draw_scrollbar(canvas, GREEN)
        viewport.present(screen, canvas)
        q, b, tap = tracker.process(viewport, sfx, [sv])
        if q: return QUIT_TOKEN
        if b: return None
        if tap:
            if hit_tap(back_r, tap): sfx.play("click"); return None
            for r, idx in btns:
                if hit_tap(r, tap, slop=8, clip_rect=sv.rect) and claim_daily_mission(db, idx):
                    sfx.play("achievement"); break
        clock.tick(60)


def records_and_manual_screen(screen, canvas, viewport, clock, assets, db, sfx, settings=None, bg_idx=None):
    fonts, use_bg, tab, tracker = assets["fonts"], _resolve_bg_idx(settings, bg_idx), "RECORDS", UITapTracker()
    ui_icons = assets.get("ui_icons")
    sv = ScrollView(pygame.Rect(44, 106, WIDTH - 88, HEIGHT - 128))
    t1_r, t2_r = pygame.Rect(WIDTH // 2 - 220, 18, 210, 52), pygame.Rect(WIDTH // 2 + 10, 18, 210, 52)
    while True:
        draw_screen_bg(canvas, assets, use_bg, dim_alpha=125)
        ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, "", "< BACK", None, GOLD, ppos)
        draw_aaa_btn(canvas, t1_r, "PILOT RECORDS", fonts["ui_bold"], CYAN if tab == "RECORDS" else GRAY)
        draw_aaa_btn(canvas, t2_r, "FLIGHT MANUAL", fonts["ui_bold"], GOLD if tab == "MANUAL" else GRAY)
        canvas.set_clip(sv.rect)
        y0 = int(112 - sv.scroll_y)
        if tab == "RECORDS":
            s_box = pygame.Rect(52, y0, WIDTH - 124, 198)
            pygame.draw.rect(canvas, PANEL_BG, s_box, border_radius=14)
            pygame.draw.rect(canvas, CYAN, s_box, 2, border_radius=14)
            rn, rc, _, _ = get_rank_info(db.get("rank_rp", 0))
            draw_rank_badge(canvas, s_box.right - 90, s_box.centery, rn, rc, 44, ui_icons=ui_icons)
            for i, line in enumerate((
                f"RANK: {rn} ({db.get('rank_rp', 0)} RP)  |  PEAK: {db.get('peak_rp', 0)} RP",
                f"MATCHES: {db.get('matches', 0)}  |  WINS: {db.get('p1_wins', 0)}  |  BEST WAVE: {db.get('best_wave', 0)}",
                f"BEST STREAK: {db.get('best_streak', 0)}  |  BEST COMBO: {db.get('best_combo', 0)}x",
                f"ASTEROIDS: {db.get('asteroids_destroyed', 0)}  |  TOTAL DMG: {db.get('total_damage', 0)}",
            )):
                canvas.blit(fit_surf(line, fonts["hud"], WHITE, s_box.width - 190), (s_box.x + 24, s_box.y + 18 + i * 42))
            unlocked, ach_items = set(db.get("achievements", [])), list(ACHIEVEMENTS.items())
            for idx, (aid, info) in enumerate(ach_items):
                abox = pygame.Rect(52 + (idx % 2) * 590, y0 + 216 + (idx // 2) * 114, 572, 98)
                has_it = aid in unlocked
                pygame.draw.rect(canvas, (18, 30, 52) if has_it else PANEL_BG, abox, border_radius=12)
                pygame.draw.rect(canvas, info["color"] if has_it else GRAY, abox, 2 if has_it else 1, border_radius=12)
                canvas.blit(fit_surf(f"{'[UNLOCKED] ' if has_it else '[LOCKED] '}{info['title']}", fonts["ui_bold"], info["color"] if has_it else GRAY, abox.width - 36), (abox.x + 18, abox.y + 14))
                canvas.blit(fit_surf(info["desc"], fonts["small"], WHITE if has_it else GRAY, abox.width - 36), (abox.x + 18, abox.y + 52))
            sv.set_content_height(226 + ((len(ach_items) + 1) // 2) * 114)
        else:
            for idx, (sec_title, col, lines) in enumerate(MANUAL_SECTIONS):
                mbox = pygame.Rect(52, y0 + idx * 246, WIDTH - 124, 228)
                pygame.draw.rect(canvas, PANEL_BG, mbox, border_radius=14)
                pygame.draw.rect(canvas, col, mbox, 2, border_radius=14)
                canvas.blit(fonts["h2"].render(sec_title, True, col), (mbox.x + 22, mbox.y + 16))
                for li, ln in enumerate(lines):
                    canvas.blit(fit_surf(ln, fonts["small"], WHITE, mbox.width - 44), (mbox.x + 22, mbox.y + 58 + li * 40))
            sv.set_content_height(len(MANUAL_SECTIONS) * 246 + 10)
        canvas.set_clip(None)
        sv.draw_scrollbar(canvas, CYAN if tab == "RECORDS" else GOLD)
        viewport.present(screen, canvas)
        q, b, tap = tracker.process(viewport, sfx, [sv])
        if q: return QUIT_TOKEN
        if b: return None
        if tap:
            if hit_tap(back_r, tap): sfx.play("click"); return None
            if hit_tap(t1_r, tap): tab = "RECORDS"; sv.scroll_y = 0.0; sfx.play("click")
            elif hit_tap(t2_r, tap): tab = "MANUAL"; sv.scroll_y = 0.0; sfx.play("click")
        clock.tick(60)


def campaign_select_screen(screen, canvas, viewport, clock, assets, db, sfx, settings=None, bg_idx=None):
    fonts, use_bg, total, tracker = assets["fonts"], _resolve_bg_idx(settings, bg_idx), len(CAMPAIGN_SECTORS), UITapTracker()
    stars_map, max_unl = db.get("campaign_stars", {}), int(db.get("campaign_unlocked", 0))
    tot_stars = sum(min(3, int(stars_map.get(str(i), 0))) for i in range(total))
    sv = ScrollView(pygame.Rect(44, 104, WIDTH - 88, HEIGHT - 122))
    sv.set_content_height(((total + 1) // 2) * 212 + 12)
    while True:
        draw_screen_bg(canvas, assets, use_bg, dim_alpha=125)
        ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, f"SECTOR CAMPAIGN ({total} MISSIONS)", "< MENU", f"STARS: {tot_stars} / {total * 3}", GOLD, ppos)
        cards = []
        canvas.set_clip(sv.rect)
        for idx, sec in enumerate(CAMPAIGN_SECTORS):
            rect = pygame.Rect(52 + (idx % 2) * 594, int(110 + (idx // 2) * 212 - sv.scroll_y), 576, 194)
            unlocked = (idx <= max_unl)
            st_cnt = max(0, min(3, int(stars_map.get(str(idx), 0))))
            is_boss = bool(sec.get("boss", sec.get("is_boss", False)))
            col = GRAY if not unlocked else (RED if is_boss else (GOLD if st_cnt >= 3 else CYAN))
            if unlocked: cards.append((rect, idx))
            pygame.draw.rect(canvas, PANEL_BG, rect, border_radius=14)
            pygame.draw.rect(canvas, col, rect, 2 if unlocked else 1, border_radius=14)
            ar = "WALLS" if sec.get("arena_mode", "walls").upper() == "CAGE" else sec.get("arena_mode", "walls").upper()
            canvas.blit(fit_surf(f"S{idx + 1}: {sec.get('name', 'SECTOR')}", fonts["h2"], col, rect.width - 36), (rect.x + 20, rect.y + 16))
            for li, ln in enumerate(wrap_text(sec.get("desc", ""), fonts["small"], rect.width - 210, 2)):
                canvas.blit(fit_surf(ln, fonts["small"], WHITE if unlocked else GRAY, rect.width - 210), (rect.x + 20, rect.y + 56 + li * 26))
            canvas.blit(fit_surf(f"FOES: {sec.get('enemies', 1)} | {ar} | +{sec.get('reward', 150)} SH", fonts["small"], YELLOW if unlocked else GRAY, rect.width - 210), (rect.x + 20, rect.y + 116))
            canvas.blit(fonts["hud"].render(f"RANK: {'*' * st_cnt}{'-' * (3 - st_cnt)}", True, GOLD if unlocked else GRAY), (rect.x + 20, rect.y + 150))
            dep_r = pygame.Rect(rect.right - 178, rect.bottom - 72, 158, 52)
            bs_i = (assets.get("ui_icons") or {}).get("boss_skull") if is_boss else None
            if bs_i: canvas.blit(pygame.transform.smoothscale(bs_i, (44, 44)), (rect.right - 122, rect.y + 14))
            bs_i = (assets.get("ui_icons") or {}).get("boss_skull") if is_boss else None
            if bs_i: canvas.blit(pygame.transform.smoothscale(bs_i, (44, 44)), (rect.right - 122, rect.y + 14))
            draw_aaa_btn(canvas, dep_r, "DEPLOY >" if unlocked else f"CLEAR S{idx}", fonts["ui_bold"], col, icon="play" if unlocked else "lock")
        canvas.set_clip(None)
        sv.draw_scrollbar(canvas, GOLD)
        viewport.present(screen, canvas)
        q, b, tap = tracker.process(viewport, sfx, [sv])
        if q: return QUIT_TOKEN
        if b: return None
        if tap:
            if hit_tap(back_r, tap): sfx.play("click"); return None
            for rect, idx in cards:
                if hit_tap(rect, tap, slop=4, clip_rect=sv.rect): sfx.play("click"); return idx
        clock.tick(60)
