import pygame
from assets_loader import draw_screen_bg, get_ui_icon
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GREEN, YELLOW, RED, WHITE, GRAY, GOLD, ACHIEVEMENTS, MANUAL_SECTIONS, SHIP_CONFIG
from net_online import get_world_lobby
from lifecycle import QUIT_TOKEN
from progression import ensure_daily_missions, claim_daily_mission, get_rank_info
from storage import load_settings
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, draw_aaa_card, draw_rank_badge, draw_star_row, draw_safe_header, ScrollView, UITapTracker, hit_tap
from ui_menus import main_menu, hangar_select
from ui_settings import settings_and_hud_screen, pause_modal

try: from campaign import CAMPAIGN_SECTORS
except Exception: CAMPAIGN_SECTORS = [{"name": "ORBITAL GATE", "arena_mode": "walls", "boss": False, "desc": "Patrol skirmish", "reward": 120, "enemies": 1}]

def _resolve_bg_idx(settings=None, bg_idx=None):
    if bg_idx is not None: return int(bg_idx)
    if settings is not None: return int(settings.get("bg_idx", 0))
    try: return int(load_settings().get("bg_idx", 0))
    except Exception: return 0

def missions_modal(screen, canvas, viewport, clock, assets, db, sfx, settings=None, bg_idx=None):
    fonts, use_bg, tracker = assets["fonts"], _resolve_bg_idx(settings, bg_idx), UITapTracker()
    sh_i, mis_i = get_ui_icon(assets, "icon_shard", 28), get_ui_icon(assets, "nav_missions", 56)
    sv = ScrollView(pygame.Rect(60, 106, WIDTH - 120, HEIGHT - 128))
    while True:
        tasks = ensure_daily_missions(db); sv.set_content_height(len(tasks) * 144 + 12)
        draw_screen_bg(canvas, assets, use_bg, dim_alpha=115, use_lobby=True); ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, "DAILY TACTICAL MISSIONS", "< BACK", f"SHARDS: {db.get('shards', 0)}", YELLOW, ppos)
        btns = []; canvas.set_clip(sv.rect)
        for i, t in enumerate(tasks):
            box = pygame.Rect(74, int(112 + i * 144 - sv.scroll_y), WIDTH - 168, 126)
            done, claimed = t["progress"] >= t["target"], t.get("claimed", False)
            draw_aaa_card(canvas, box, GREEN if done else CYAN, done, 14, 215)
            tx = box.x + (92 if mis_i else 24)
            if mis_i: canvas.blit(mis_i, (box.x + 22, box.centery - 28))
            canvas.blit(fit_surf(t["title"], fonts["h2"], WHITE, box.width - 340), (tx, box.y + 16))
            if sh_i: canvas.blit(sh_i, (tx, box.y + 58))
            canvas.blit(fit_surf(f"PROGRESS: {t['progress']}/{t['target']}  |  +{t['reward']} SHARDS", fonts["hud"], YELLOW, box.width - 370), (tx + (34 if sh_i else 0), box.y + 62))
            pygame.draw.rect(canvas, (14, 22, 40), (tx, box.y + 96, box.width - 360, 10), border_radius=5)
            pct = min(1.0, t["progress"] / float(max(1, t["target"])))
            if pct > 0: pygame.draw.rect(canvas, GREEN if done else CYAN, (tx, box.y + 96, max(10, int((box.width - 360) * pct)), 10), border_radius=5)
            cr = pygame.Rect(box.right - 224, box.centery - 28, 200, 56)
            draw_aaa_btn(canvas, cr, "CLAIMED" if claimed else ("CLAIM!" if done else "IN PROGRESS"), fonts["ui_bold"], GREEN if (done and not claimed) else GRAY, (16, 56, 42) if (done and not claimed) else PANEL_BG, pressed=bool(ppos and cr.collidepoint(*ppos)))
            if done and not claimed: btns.append((cr, i))
        canvas.set_clip(None); sv.draw_scrollbar(canvas, GREEN); viewport.present(screen, canvas)
        q, b, tap = tracker.process(viewport, sfx, [sv])
        if q: return QUIT_TOKEN
        if b: return None
        if tap:
            if hit_tap(back_r, tap): sfx.play("click"); return None
            for r, idx in btns:
                if hit_tap(r, tap, slop=8, clip_rect=sv.rect) and claim_daily_mission(db, idx): sfx.play("achievement"); break
        clock.tick(60)

def records_and_manual_screen(screen, canvas, viewport, clock, assets, db, sfx, settings=None, bg_idx=None):
    fonts, use_bg, tab, tracker, ui_icons = assets["fonts"], _resolve_bg_idx(settings, bg_idx), "RECORDS", UITapTracker(), assets.get("ui_icons")
    rec_ic = get_ui_icon(assets, "nav_records", 52)
    sv = ScrollView(pygame.Rect(44, 106, WIDTH - 88, HEIGHT - 128))
    t1_r, t2_r, t3_r = pygame.Rect(WIDTH // 2 - 268, 18, 172, 52), pygame.Rect(WIDTH // 2 - 86, 18, 172, 52), pygame.Rect(WIDTH // 2 + 96, 18, 172, 52)
    while True:
        draw_screen_bg(canvas, assets, use_bg, dim_alpha=115, use_lobby=True); ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, "", "< BACK", None, GOLD, ppos)
        draw_aaa_btn(canvas, t1_r, "RECORDS", fonts["btn"], CYAN if tab == "RECORDS" else GRAY, (24, 42, 76) if tab == "RECORDS" else PANEL_BG)
        draw_aaa_btn(canvas, t2_r, "GLOBAL TOP", fonts["btn"], GREEN if tab == "GLOBAL" else GRAY, (24, 42, 76) if tab == "GLOBAL" else PANEL_BG)
        draw_aaa_btn(canvas, t3_r, "MANUAL", fonts["btn"], GOLD if tab == "MANUAL" else GRAY, (24, 42, 76) if tab == "MANUAL" else PANEL_BG)
        canvas.set_clip(sv.rect); y0 = int(112 - sv.scroll_y)
        if tab == "RECORDS":
            s_box = pygame.Rect(52, y0, WIDTH - 124, 198); draw_aaa_card(canvas, s_box, CYAN, True, 14, 215)
            rn, rc, _, _ = get_rank_info(db.get("rank_rp", 0))
            draw_rank_badge(canvas, s_box.right - 90, s_box.centery, rn, rc, 44, ui_icons=ui_icons)
            if rec_ic: canvas.blit(rec_ic, (s_box.right - 180, s_box.centery - 26))
            for i, line in enumerate((f"RANK: {rn} ({db.get('rank_rp', 0)} RP)  |  PEAK: {db.get('peak_rp', 0)} RP",
                                      f"MATCHES: {db.get('matches', 0)}  |  WINS: {db.get('p1_wins', 0)}  |  BEST WAVE: {db.get('best_wave', 0)}",
                                      f"BEST STREAK: {db.get('best_streak', 0)}  |  BEST COMBO: {db.get('best_combo', 0)}x",
                                      f"ASTEROIDS: {db.get('asteroids_destroyed', 0)}  |  TOTAL DMG: {db.get('total_damage', 0)}")):
                canvas.blit(fit_surf(line, fonts["hud"], WHITE, s_box.width - 230), (s_box.x + 24, s_box.y + 18 + i * 42))
            unlocked, ach_items = set(db.get("achievements", [])), list(ACHIEVEMENTS.items())
            for idx, (aid, info) in enumerate(ach_items):
                abox = pygame.Rect(52 + (idx % 2) * 590, y0 + 216 + (idx // 2) * 114, 572, 98); has_it = aid in unlocked
                draw_aaa_card(canvas, abox, info["color"] if has_it else GRAY, has_it, 12, 215 if has_it else 170)
                canvas.blit(fit_surf(f"{'[UNLOCKED] ' if has_it else '[LOCKED] '}{info['title']}", fonts["ui_bold"], info["color"] if has_it else GRAY, abox.width - 36), (abox.x + 18, abox.y + 14))
                canvas.blit(fit_surf(info["desc"], fonts["small"], WHITE if has_it else GRAY, abox.width - 36), (abox.x + 18, abox.y + 52))
            sv.set_content_height(226 + ((len(ach_items) + 1) // 2) * 114)
        elif tab == "GLOBAL":
            lb = get_world_lobby(); lb.fetch_top_async(); tlist = lb.get_top_players()
            sv.set_content_height(max(220, len(tlist) * 74 + 24))
            if not tlist:
                em = fit_surf({"ERROR": "LEADERBOARD OFFLINE - TRY LATER", "OK": "NO PILOTS YET"}.get(lb.top_status, "FETCHING GLOBAL TOP 20 PILOTS..."), fonts["h2"], CYAN, WIDTH - 140); canvas.blit(em, (WIDTH // 2 - em.get_width() // 2, y0 + 110))
            for idx, tp in enumerate(tlist):
                row = pygame.Rect(52, y0 + idx * 74, WIDTH - 124, 62); col_t = GOLD if idx == 0 else (CYAN if idx < 3 else GRAY)
                draw_aaa_card(canvas, row, col_t, idx < 3, 12, 220 if idx < 3 else 190)
                draw_rank_badge(canvas, row.x + 112, row.centery, str(tp.get("rank", "BRONZE")), col_t, 20, ui_icons=ui_icons)
                canvas.blit(fit_surf(f"#{idx + 1}", fonts["h2"], col_t, 64), (row.x + 22, row.centery - 14))
                snm = SHIP_CONFIG.get(tp.get("ship"), {}).get("name", "FIGHTER").upper()
                canvas.blit(fit_surf(f"{str(tp.get('name', 'PILOT')).upper()}  •  {snm}", fonts["ui_bold"], WHITE, row.width - 360), (row.x + 156, row.centery - 12))
                rps = fit_surf(f"{tp.get('rank', 'BRONZE')}  |  {int(tp.get('rp', 0))} RP", fonts["hud"], col_t, 260); canvas.blit(rps, (row.right - rps.get_width() - 22, row.centery - 11))
        else:
            for idx, (sec_title, col, lines) in enumerate(MANUAL_SECTIONS):
                mbox = pygame.Rect(52, y0 + idx * 246, WIDTH - 124, 228); draw_aaa_card(canvas, mbox, col, True, 14, 210)
                canvas.blit(fonts["h2"].render(sec_title, True, col), (mbox.x + 22, mbox.y + 16))
                for li, ln in enumerate(lines): canvas.blit(fit_surf(ln, fonts["small"], WHITE, mbox.width - 44), (mbox.x + 22, mbox.y + 58 + li * 40))
            sv.set_content_height(len(MANUAL_SECTIONS) * 246 + 10)
        canvas.set_clip(None); sv.draw_scrollbar(canvas, CYAN if tab == "RECORDS" else GOLD); viewport.present(screen, canvas)
        q, b, tap = tracker.process(viewport, sfx, [sv])
        if q: return QUIT_TOKEN
        if b: return None
        if tap:
            if hit_tap(back_r, tap): sfx.play("click"); return None
            if hit_tap(t1_r, tap): tab = "RECORDS"; sv.scroll_y = 0.0; sfx.play("click")
            elif hit_tap(t2_r, tap): tab = "GLOBAL"; sv.scroll_y = 0.0; sfx.play("click")
            elif hit_tap(t3_r, tap): tab = "MANUAL"; sv.scroll_y = 0.0; sfx.play("click")
        clock.tick(60)

def campaign_select_screen(screen, canvas, viewport, clock, assets, db, sfx, settings=None, bg_idx=None):
    fonts, use_bg, total, tracker = assets["fonts"], _resolve_bg_idx(settings, bg_idx), len(CAMPAIGN_SECTORS), UITapTracker()
    bs_i, ui_icons = get_ui_icon(assets, "boss_skull", 44), assets.get("ui_icons")
    stars_map, max_unl = db.get("campaign_stars", {}), int(db.get("campaign_unlocked", 0))
    tot_stars = sum(min(3, int(stars_map.get(str(i), 0))) for i in range(total))
    sv = ScrollView(pygame.Rect(44, 104, WIDTH - 88, HEIGHT - 122)); sv.set_content_height(((total + 1) // 2) * 212 + 12)
    while True:
        draw_screen_bg(canvas, assets, use_bg, dim_alpha=115, use_lobby=True); ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, f"SECTOR CAMPAIGN ({total} MISSIONS)", "< MENU", f"STARS: {tot_stars} / {total * 3}", GOLD, ppos)
        cards = []; canvas.set_clip(sv.rect)
        for idx, sec in enumerate(CAMPAIGN_SECTORS):
            rect = pygame.Rect(52 + (idx % 2) * 594, int(110 + (idx // 2) * 212 - sv.scroll_y), 576, 194)
            unlocked, st_cnt = (idx <= max_unl), max(0, min(3, int(stars_map.get(str(idx), 0))))
            is_boss = bool(sec.get("boss", sec.get("is_boss", False)))
            col = GRAY if not unlocked else (RED if is_boss else (GOLD if st_cnt >= 3 else CYAN))
            if unlocked: cards.append((rect, idx))
            draw_aaa_card(canvas, rect, col, unlocked, 14, 215 if unlocked else 160)
            ar = "WALLS" if sec.get("arena_mode", "walls").upper() == "CAGE" else sec.get("arena_mode", "walls").upper()
            canvas.blit(fit_surf(f"S{idx + 1}: {sec.get('name', 'SECTOR')}", fonts["h2"], col, rect.width - 140), (rect.x + 20, rect.y + 16))
            for li, ln in enumerate(wrap_text(sec.get("desc", ""), fonts["small"], rect.width - 210, 2)):
                canvas.blit(fit_surf(ln, fonts["small"], WHITE if unlocked else GRAY, rect.width - 210), (rect.x + 20, rect.y + 56 + li * 26))
            canvas.blit(fit_surf(f"FOES: {sec.get('enemies', 1)} | {ar} | +{sec.get('reward', 150)} SH", fonts["small"], YELLOW if unlocked else GRAY, rect.width - 210), (rect.x + 20, rect.y + 116))
            draw_star_row(canvas, rect.x + 76, rect.y + 162, st_cnt if unlocked else 0, 3, 28, ui_icons=ui_icons)
            if is_boss and bs_i: canvas.blit(bs_i, (rect.right - 122, rect.y + 14))
            draw_aaa_btn(canvas, pygame.Rect(rect.right - 178, rect.bottom - 72, 158, 52), "DEPLOY >" if unlocked else f"CLEAR S{idx}", fonts["ui_bold"], col, (16, 52, 42) if unlocked else PANEL_BG, icon="play" if unlocked else "lock")
        canvas.set_clip(None); sv.draw_scrollbar(canvas, GOLD); viewport.present(screen, canvas)
        q, b, tap = tracker.process(viewport, sfx, [sv])
        if q: return QUIT_TOKEN
        if b: return None
        if tap:
            if hit_tap(back_r, tap): sfx.play("click"); return None
            for rect, idx in cards:
                if hit_tap(rect, tap, slop=4, clip_rect=sv.rect): sfx.play("click"); return idx
        clock.tick(60)
