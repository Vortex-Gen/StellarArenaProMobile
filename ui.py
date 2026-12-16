import math
import pygame
from config import (
    WIDTH, HEIGHT, SAFE_MARGIN_X, SAFE_MARGIN_Y, PANEL_BG, WHITE, CYAN,
    MAGENTA, GREEN, YELLOW, GRAY, DARK_GRAY, ORANGE, RED, PURPLE,
    SHIP_CONFIG, UPGRADE_CONFIG, MANUAL_SECTIONS, ACHIEVEMENTS,
)
from storage import save_settings, save_db

try:
    from progression import (
        get_ship_upgrades, upgrade_ship_stat, get_upgrade_cost,
        ensure_daily_missions, claim_daily_mission,
    )
except ImportError:
    def get_ship_upgrades(db, key):
        return db.get("ship_upgrades", {}).get(key, {"hp": 0, "shield": 0, "speed": 0, "cd": 0})

    def get_upgrade_cost(lvl):
        return UPGRADE_CONFIG["base_cost"] + lvl * UPGRADE_CONFIG["cost_step"]

    def upgrade_ship_stat(db, key, stat):
        upgs = db.setdefault("ship_upgrades", {}).setdefault(key, {"hp": 0, "shield": 0, "speed": 0, "cd": 0})
        lvl = upgs.get(stat, 0)
        cost = get_upgrade_cost(lvl)
        if lvl >= UPGRADE_CONFIG["max_level"] or db.get("shards", 0) < cost:
            return False
        db["shards"] -= cost
        upgs[stat] = lvl + 1
        save_db(db)
        return True

    def ensure_daily_missions(db):
        return db.setdefault("daily_missions", {"date": "", "tasks": []})["tasks"]

    def claim_daily_mission(db, idx):
        return False

try:
    from campaign import CAMPAIGN_SECTORS
except ImportError:
    CAMPAIGN_SECTORS = []

_HUD_PANEL_CACHE = {}


def get_alpha_panel(w, h, border_col, alpha=185):
    key = (w, h, border_col, alpha)
    if key not in _HUD_PANEL_CACHE:
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(s, (*PANEL_BG, alpha), (0, 0, w, h), border_radius=10)
        pygame.draw.rect(s, border_col, (0, 0, w, h), width=2, border_radius=10)
        _HUD_PANEL_CACHE[key] = s
    return _HUD_PANEL_CACHE[key]


def iter_ui_taps(events, viewport):
    taps = []
    for event in events:
        if event.type == pygame.FINGERDOWN:
            taps.append(("down", *viewport.norm_to_logical(event.x, event.y)))
        elif event.type == pygame.FINGERMOTION:
            taps.append(("move", *viewport.norm_to_logical(event.x, event.y)))
        elif event.type == pygame.FINGERUP:
            taps.append(("up", *viewport.norm_to_logical(event.x, event.y)))
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and not getattr(event, "touch", False):
            taps.append(("down", *viewport.screen_to_logical(*event.pos)))
        elif event.type == pygame.MOUSEMOTION and not getattr(event, "touch", False):
            taps.append(("move", *viewport.screen_to_logical(*event.pos)))
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1 and not getattr(event, "touch", False):
            taps.append(("up", *viewport.screen_to_logical(*event.pos)))
    return taps


def draw_bar(surface, x, y, w, h, ratio, fg_color, bg_color=(22, 26, 42), border_color=WHITE):
    ratio = max(0.0, min(1.0, ratio))
    pygame.draw.rect(surface, bg_color, (x, y, w, h), border_radius=4)
    if ratio > 0:
        pygame.draw.rect(surface, fg_color, (x, y, max(2, int(w * ratio)), h), border_radius=4)
    if border_color:
        pygame.draw.rect(surface, border_color, (x, y, w, h), width=1, border_radius=4)


def draw_button(surface, fonts, rect, text, color, pressed=False, active=False, font_key="ui_bold"):
    draw_rect = rect.inflate(-4, -3) if pressed else rect
    fill = (28, 42, 74) if (pressed or active) else PANEL_BG
    pygame.draw.rect(surface, fill, draw_rect, border_radius=10)
    pygame.draw.rect(surface, color, draw_rect, width=2 if (pressed or active) else 1, border_radius=10)
    txt = fonts[font_key].render(text, True, WHITE if (pressed or active) else color)
    surface.blit(txt, (draw_rect.centerx - txt.get_width() // 2, draw_rect.centery - txt.get_height() // 2))


def draw_bullet(surface, b, cam_x=0, cam_y=0):
    bx = b["x"] - cam_x
    by = b["y"] - cam_y
    if bx < -30 or bx > WIDTH + 30 or by < -30 or by > HEIGHT + 30:
        return
    ang_rad = math.atan2(-b["vy"], b["vx"])
    shape = b.get("shape", "bolt")
    if shape == "orb":
        pygame.draw.circle(surface, b["color"], (int(bx), int(by)), int(b["radius"] + 2))
        pygame.draw.circle(surface, WHITE, (int(bx), int(by)), max(2, int(b["radius"] - 1)))
    elif shape == "tri":
        r = b["radius"] + 3
        p1 = (int(bx + math.cos(ang_rad) * r), int(by - math.sin(ang_rad) * r))
        p2 = (int(bx + math.cos(ang_rad + 2.3) * r), int(by - math.sin(ang_rad + 2.3) * r))
        p3 = (int(bx + math.cos(ang_rad - 2.3) * r), int(by - math.sin(ang_rad - 2.3) * r))
        pygame.draw.polygon(surface, b["color"], [p1, p2, p3])
        pygame.draw.circle(surface, WHITE, p1, 2)
    else:
        length = 14
        x1 = bx - math.cos(ang_rad) * length * 0.55
        y1 = by + math.sin(ang_rad) * length * 0.55
        x2 = bx + math.cos(ang_rad) * length * 0.65
        y2 = by - math.sin(ang_rad) * length * 0.65
        pygame.draw.line(surface, b["color"], (int(x1), int(y1)), (int(x2), int(y2)), max(3, int(b["radius"] * 1.4)))
        pygame.draw.circle(surface, WHITE, (int(x2), int(y2)), max(2, int(b["radius"] * 0.65)))


def draw_hud(
    screen, fonts, p1, p2, p1_rounds, p2_rounds, rounds_to_win,
    mode_label, arena_mode, sfx_muted, wave_info=None, boss=None,
    shards=0, combo=1, auto_fire=False,
):
    lx = SAFE_MARGIN_X
    ty = SAFE_MARGIN_Y
    screen.blit(get_alpha_panel(354, 92, CYAN), (lx, ty))
    screen.blit(p1.hud_img, (lx + 8, ty + 8))
    screen.blit(fonts["hud"].render(f"P1: {p1.name[:14].upper()}", True, CYAN), (lx + 52, ty + 8))
    draw_bar(screen, lx + 52, ty + 30, 174, 11, p1.health / p1.max_hp, GREEN)
    draw_bar(screen, lx + 52, ty + 46, 174, 8, p1.shield / max(1.0, p1.max_shield), CYAN)
    screen.blit(fonts["tiny"].render(f"HP {int(p1.health)}/{int(p1.max_hp)} | MSL:{p1.missiles}", True, WHITE), (lx + 52, ty + 62))

    cd1_ratio = 1.0 - (p1.ability_cd / max(1, p1.ability_max_cd))
    cd1_col = YELLOW if p1.ability_cd == 0 else GRAY
    screen.blit(fonts["tiny"].render(p1.ability_name[:12], True, cd1_col), (lx + 236, ty + 30))
    draw_bar(screen, lx + 236, ty + 46, 104, 8, cd1_ratio, cd1_col)
    if p1.overdrive_timer > 0:
        screen.blit(fonts["tiny"].render("OVERDRIVE!", True, YELLOW), (lx + 236, ty + 62))
    elif p1.drone_timer > 0:
        screen.blit(fonts["tiny"].render("DRONE ON", True, PURPLE), (lx + 236, ty + 62))
    elif combo > 1:
        screen.blit(fonts["tiny"].render(f"COMBO x{combo}!", True, ORANGE), (lx + 236, ty + 62))

    rx = WIDTH - SAFE_MARGIN_X - 354
    if p2 is not None:
        screen.blit(get_alpha_panel(354, 92, MAGENTA), (rx, ty))
        screen.blit(p2.hud_img, (rx + 8, ty + 8))
        screen.blit(fonts["hud"].render(f"{mode_label}: {p2.name[:13].upper()}", True, MAGENTA), (rx + 52, ty + 8))
        draw_bar(screen, rx + 52, ty + 30, 174, 11, p2.health / p2.max_hp, GREEN)
        draw_bar(screen, rx + 52, ty + 46, 174, 8, p2.shield / max(1.0, p2.max_shield), MAGENTA)
        screen.blit(fonts["tiny"].render(f"HP {int(p2.health)}/{int(p2.max_hp)} | MSL:{p2.missiles}", True, WHITE), (rx + 52, ty + 62))

        cd2_ratio = 1.0 - (p2.ability_cd / max(1, p2.ability_max_cd))
        cd2_col = YELLOW if p2.ability_cd == 0 else GRAY
        screen.blit(fonts["tiny"].render(p2.ability_name[:12], True, cd2_col), (rx + 236, ty + 30))
        draw_bar(screen, rx + 236, ty + 46, 104, 8, cd2_ratio, cd2_col)
    else:
        screen.blit(get_alpha_panel(200, 48, YELLOW), (WIDTH - SAFE_MARGIN_X - 200, ty))
        st = fonts["hud"].render(f"SHARDS: {shards}", True, YELLOW)
        screen.blit(st, (WIDTH - SAFE_MARGIN_X - 188, ty + 14))

    cx = WIDTH // 2
    screen.blit(get_alpha_panel(264, 54, DARK_GRAY), (cx - 132, ty))
    tag = f"{arena_mode.upper()}" + (" | MUTE" if sfx_muted else "")
    mt = fonts["tiny"].render(tag, True, GRAY)
    screen.blit(mt, (cx - mt.get_width() // 2, ty + 6))

    if wave_info:
        wt = fonts["hud"].render(wave_info, True, YELLOW)
        screen.blit(wt, (cx - wt.get_width() // 2, ty + 26))
    else:
        for i in range(rounds_to_win):
            pygame.draw.circle(screen, CYAN if i < p1_rounds else DARK_GRAY, (cx - 28 - i * 20, ty + 36), 6)
            pygame.draw.circle(screen, MAGENTA if i < p2_rounds else DARK_GRAY, (cx + 28 + i * 20, ty + 36), 6)
        vt = fonts["small"].render("VS", True, YELLOW)
        screen.blit(vt, (cx - vt.get_width() // 2, ty + 27))

    pause_rect = pygame.Rect(cx - 118, ty + 60, 108, 30)
    auto_rect = pygame.Rect(cx + 10, ty + 60, 108, 30)
    draw_button(screen, fonts, pause_rect, "|| PAUSE", WHITE, font_key="tiny")
    draw_button(screen, fonts, auto_rect, f"AUTO: {'ON' if auto_fire else 'OFF'}", GREEN if auto_fire else GRAY, active=auto_fire, font_key="tiny")

    if boss and boss.health > 0:
        bx = cx - 200
        by = ty + 96
        screen.blit(get_alpha_panel(400, 36, RED), (bx, by))
        bt = fonts["tiny"].render(f"{boss.name}  HP {int(boss.health)}/{int(boss.max_hp)}", True, RED)
        screen.blit(bt, (cx - bt.get_width() // 2, by + 4))
        draw_bar(screen, bx + 14, by + 20, 372, 10, boss.health / boss.max_hp, RED)

    return pause_rect, auto_rect


def main_menu(screen, canvas, viewport, clock, assets, stars, db, sfx, settings):
    fonts = assets["fonts"]
    _, bg_surf = assets["bgs"][0]

    bw, bh, gap = 278, 48, 12
    lx = WIDTH // 2 - bw - gap // 2
    rx = WIDTH // 2 + gap // 2
    btns = [
        ("quick", pygame.Rect(lx, 206, bw, bh), "QUICK PLAY (1P AI)", GREEN),
        ("ai", pygame.Rect(rx, 206, bw, bh), "HANGAR & VERSUS", CYAN),
        ("wave", pygame.Rect(lx, 266, bw, bh), "WAVE SURVIVAL + BOSS", ORANGE),
        ("campaign", pygame.Rect(rx, 266, bw, bh), "CAMPAIGN (10 SECTORS)", YELLOW),
        ("lan", pygame.Rect(lx, 326, bw, bh), "2P WI-FI / HOTSPOT LAN", MAGENTA),
        ("daily", pygame.Rect(rx, 326, bw, bh), "DAILY MISSIONS", GREEN),
        ("manual", pygame.Rect(lx, 386, bw, bh), "CONTROLS & MANUAL", CYAN),
        ("stats", pygame.Rect(rx, 386, bw, bh), "CAREER & ACHIEVEMENTS", PURPLE),
        ("settings", pygame.Rect(lx, 446, bw, bh), "SETTINGS & HUD EDITOR", WHITE),
        ("quit", pygame.Rect(rx, 446, bw, bh), "EXIT GAME", RED),
    ]

    pulse = 0.0
    pressed_key = None
    back_warn_timer = 0

    while True:
        pulse += 0.06
        canvas.blit(bg_surf, (-15, -15))
        stars.update_and_draw(canvas, 0.8, 0.2)

        t1 = fonts["title"].render("STELLAR ARENA", True, CYAN)
        t2 = fonts["h2"].render("NEO-OVERDRIVE MOBILE PRO", True, YELLOW)
        canvas.blit(t1, (WIDTH // 2 - t1.get_width() // 2, 48 + int(math.sin(pulse) * 3)))
        canvas.blit(t2, (WIDTH // 2 - t2.get_width() // 2, 110))

        shard_box = pygame.Rect(WIDTH - SAFE_MARGIN_X - 210, 18, 210, 38)
        pygame.draw.rect(canvas, PANEL_BG, shard_box, border_radius=10)
        pygame.draw.rect(canvas, YELLOW, shard_box, width=2, border_radius=10)
        sh_t = fonts["hud"].render(f"SHARDS: {db.get('shards', 0)}", True, YELLOW)
        canvas.blit(sh_t, (shard_box.centerx - sh_t.get_width() // 2, shard_box.y + 9))

        stats = fonts["hud"].render(
            f"MATCHES: {db['matches']}  |  WINS: {db['p1_wins']}  |  BEST WAVE: {db['best_wave']}  |  ACH: {len(db['achievements'])}/{len(ACHIEVEMENTS)}",
            True, WHITE,
        )
        canvas.blit(stats, (WIDTH // 2 - stats.get_width() // 2, 160))

        for key, rect, label, col in btns:
            draw_button(canvas, fonts, rect, label, col, pressed=(pressed_key == key))

        if back_warn_timer > 0:
            back_warn_timer -= 1
            wt = fonts["hud"].render("TAP BACK AGAIN TO EXIT", True, RED)
            canvas.blit(wt, (WIDTH // 2 - wt.get_width() // 2, HEIGHT - 84))

        foot = fonts["small"].render("TAP 'SETTINGS & HUD EDITOR' TO CUSTOMIZE TOUCH BUTTONS & QUALITY", True, GRAY)
        canvas.blit(foot, (WIDTH // 2 - foot.get_width() // 2, HEIGHT - 42))

        viewport.present(screen, canvas)

        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                return "quit"
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_RETURN:
                    sfx.play("click")
                    return "quick"
                if event.key in (pygame.K_ESCAPE, pygame.K_AC_BACK):
                    if back_warn_timer > 0:
                        return "quit"
                    back_warn_timer = 120
                    sfx.play("click")

        for kind, tx, ty in iter_ui_taps(events, viewport):
            if kind == "down":
                pressed_key = None
                for key, rect, _, _ in btns:
                    if rect.collidepoint(tx, ty):
                        pressed_key = key
                        break
            elif kind == "up":
                for key, rect, _, _ in btns:
                    if key == pressed_key and rect.collidepoint(tx, ty):
                        sfx.play("click")
                        return key
                pressed_key = None

        clock.tick(60)


def hangar_select(screen, canvas, viewport, clock, assets, stars, db, sfx, settings, initial_mode="1P_PRO", bg_idx=0):
    fonts = assets["fonts"]
    ship_assets = assets["ships"]
    keys_list = list(ship_assets.keys())
    p1_idx = 0
    p2_idx = 1 if len(keys_list) > 1 else 0
    cur_bg = bg_idx % len(assets["bgs"])
    editing_target = "p1"

    modes = ["CAMPAIGN"] if initial_mode == "CAMPAIGN" else ["1P_PRO", "1P_NORMAL", "2P_TABLETOP", "2P_LAN", "WAVE_1P", "WAVE_2P"]
    mode_idx = modes.index(initial_mode) if initial_mode in modes else 0
    rounds_to_win = 2
    arena_mode = "warp"

    card_rects = []
    start_x, start_y, cw, ch, gap = 316, 94, 120, 102, 12
    for i in range(len(keys_list)):
        col = i % 5
        row = i // 5
        card_rects.append(pygame.Rect(start_x + col * (cw + gap), start_y + row * (ch + gap), cw, ch))

    upg_stats = [("hp", "HULL"), ("shield", "SHIELD"), ("speed", "THRUST"), ("cd", "COOL-CD")]
    upg_rects = {
        stat: pygame.Rect(322 + idx * 160, 412, 148, 36)
        for idx, (stat, _) in enumerate(upg_stats)
    }

    target_btn = pygame.Rect(316, 466, 210, 42)
    mode_btn = pygame.Rect(538, 466, 210, 42)
    round_btn = pygame.Rect(760, 466, 198, 42)
    arena_btn = pygame.Rect(316, 518, 210, 42)
    bg_btn = pygame.Rect(538, 518, 210, 42)
    back_btn = pygame.Rect(SAFE_MARGIN_X, HEIGHT - 68, 175, 48)
    launch_btn = pygame.Rect(WIDTH - SAFE_MARGIN_X - 250, HEIGHT - 68, 250, 48)

    while True:
        bg_name, bg_surf = assets["bgs"][cur_bg]
        canvas.blit(bg_surf, (-15, -15))
        stars.update_and_draw(canvas, 0.35, 0.08)

        hdr = fonts["h1"].render("HANGAR & LOADOUT", True, CYAN)
        canvas.blit(hdr, (SAFE_MARGIN_X, 24))
        sh_txt = fonts["h2"].render(f"SHARDS: {db.get('shards', 0)}", True, YELLOW)
        canvas.blit(sh_txt, (WIDTH - SAFE_MARGIN_X - sh_txt.get_width(), 30))

        for side_tag, idx, px, col in (("P1", p1_idx, SAFE_MARGIN_X, CYAN), ("P2 / AI", p2_idx, WIDTH - SAFE_MARGIN_X - 256, MAGENTA)):
            skey = keys_list[idx]
            cfg = SHIP_CONFIG[skey]
            upgs = get_ship_upgrades(db, skey)
            box = pygame.Rect(px, 94, 256, 466)
            pygame.draw.rect(canvas, PANEL_BG, box, border_radius=12)
            pygame.draw.rect(canvas, col, box, width=2, border_radius=12)

            canvas.blit(fonts["h2"].render(side_tag, True, col), (box.x + 14, box.y + 10))
            prev = ship_assets[skey][2]
            canvas.blit(prev, (box.centerx - prev.get_width() // 2, box.y + 44))
            nm = fonts["ui_bold"].render(cfg["name"][:18].upper(), True, WHITE)
            canvas.blit(nm, (box.centerx - nm.get_width() // 2, box.y + 156))
            ab = fonts["small"].render(f"WPN: {cfg['weapon'].upper()} | {cfg['ability']}", True, YELLOW)
            canvas.blit(ab, (box.centerx - ab.get_width() // 2, box.y + 182))

            hp_v = cfg["max_hp"] + upgs.get("hp", 0) * UPGRADE_CONFIG["bonuses"]["hp"]
            sh_v = cfg["max_shield"] + upgs.get("shield", 0) * UPGRADE_CONFIG["bonuses"]["shield"]
            sp_v = cfg["speed"] + upgs.get("speed", 0) * UPGRADE_CONFIG["bonuses"]["speed"]
            for r_idx, (lbl, val, ratio, bar_c) in enumerate([
                (f"HULL: {hp_v}", hp_v / 220.0, hp_v / 220.0, GREEN),
                (f"SHIELD: {sh_v}", sh_v / 145.0, sh_v / 145.0, col),
                (f"SPEED: {sp_v:.2f}", sp_v / 1.05, sp_v / 1.05, ORANGE),
            ]):
                yy = box.y + 216 + r_idx * 44
                canvas.blit(fonts["small"].render(lbl, True, WHITE), (box.x + 16, yy))
                draw_bar(canvas, box.x + 16, yy + 20, 224, 10, ratio, bar_c)

            lvl_str = f"UPG LV: HP {upgs.get('hp',0)} | SH {upgs.get('shield',0)} | SP {upgs.get('speed',0)} | CD {upgs.get('cd',0)}"
            canvas.blit(fonts["tiny"].render(lvl_str, True, CYAN), (box.x + 14, box.y + 356))

            words = cfg["desc"].split()
            line, ly = "", box.y + 382
            for w in words:
                if len(line + w) > 28:
                    canvas.blit(fonts["tiny"].render(line, True, GRAY), (box.x + 14, ly))
                    ly += 16
                    line = w + " "
                else:
                    line += w + " "
            if line:
                canvas.blit(fonts["tiny"].render(line, True, GRAY), (box.x + 14, ly))

        for i, rect in enumerate(card_rects):
            skey = keys_list[i]
            sel1 = i == p1_idx
            sel2 = i == p2_idx
            border = YELLOW if (sel1 and sel2) else (CYAN if sel1 else (MAGENTA if sel2 else DARK_GRAY))
            pygame.draw.rect(canvas, (22, 32, 56) if (sel1 or sel2) else PANEL_BG, rect, border_radius=10)
            pygame.draw.rect(canvas, border, rect, width=2 if (sel1 or sel2) else 1, border_radius=10)
            prev = pygame.transform.smoothscale(ship_assets[skey][2], (64, 64))
            canvas.blit(prev, (rect.centerx - 32, rect.y + 8))
            st = fonts["tiny"].render(SHIP_CONFIG[skey]["name"][:12].upper(), True, WHITE)
            canvas.blit(st, (rect.centerx - st.get_width() // 2, rect.y + 78))
            if sel1:
                canvas.blit(fonts["tiny"].render("P1", True, CYAN), (rect.x + 6, rect.y + 4))
            if sel2:
                canvas.blit(fonts["tiny"].render("P2", True, MAGENTA), (rect.right - 22, rect.y + 4))

        # Ship upgrade bar for P1's selected ship
        p1_key = keys_list[p1_idx]
        p1_upgs = get_ship_upgrades(db, p1_key)
        upg_panel = pygame.Rect(316, 376, 644, 80)
        pygame.draw.rect(canvas, PANEL_BG, upg_panel, border_radius=10)
        pygame.draw.rect(canvas, YELLOW, upg_panel, width=1, border_radius=10)
        canvas.blit(fonts["small"].render(f"UPGRADE P1 ({SHIP_CONFIG[p1_key]['name'].upper()}):", True, YELLOW), (326, 384))
        for stat, label in upg_stats:
            lvl = p1_upgs.get(stat, 0)
            if lvl >= UPGRADE_CONFIG["max_level"]:
                b_txt = f"{label} MAX"
                b_col = GREEN
            else:
                cost = get_upgrade_cost(lvl)
                b_txt = f"+{label} L{lvl} ({cost})"
                b_col = YELLOW if db.get("shards", 0) >= cost else GRAY
            draw_button(canvas, fonts, upg_rects[stat], b_txt, b_col, font_key="tiny")

        draw_button(canvas, fonts, target_btn, f"SELECTING: {editing_target.upper()}", CYAN if editing_target == "p1" else MAGENTA, font_key="small")
        draw_button(canvas, fonts, mode_btn, f"MODE: {modes[mode_idx]}", GREEN, font_key="small")
        is_wave_m = modes[mode_idx].startswith("WAVE")
        draw_button(canvas, fonts, round_btn, "MODE: ENDLESS" if is_wave_m else f"FIRST TO: {rounds_to_win} WINS", GRAY if is_wave_m else YELLOW, font_key="small")
        draw_button(canvas, fonts, arena_btn, f"ARENA: {arena_mode.upper()}", ORANGE, font_key="small")
        draw_button(canvas, fonts, bg_btn, f"SECTOR: {bg_name[:10].upper()}", PURPLE, font_key="small")
        draw_button(canvas, fonts, back_btn, "< BACK", RED)
        draw_button(canvas, fonts, launch_btn, "LAUNCH BATTLE >", GREEN)

        viewport.present(screen, canvas)
        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                return None
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_AC_BACK):
                return None

        for kind, tx, ty in iter_ui_taps(events, viewport):
            if kind != "up":
                continue
            for i, rect in enumerate(card_rects):
                if rect.collidepoint(tx, ty):
                    if editing_target == "p1":
                        p1_idx = i
                    else:
                        p2_idx = i
                    sfx.play("click")
            for stat, rect in upg_rects.items():
                if rect.collidepoint(tx, ty):
                    if upgrade_ship_stat(db, p1_key, stat):
                        sfx.play("upgrade")
                    else:
                        sfx.play("error")
            if target_btn.collidepoint(tx, ty):
                editing_target = "p2" if editing_target == "p1" else "p1"
                sfx.play("click")
            elif mode_btn.collidepoint(tx, ty):
                mode_idx = (mode_idx + 1) % len(modes)
                sfx.play("click")
            elif round_btn.collidepoint(tx, ty) and not modes[mode_idx].startswith("WAVE"):
                rounds_to_win = (rounds_to_win % 3) + 1
                sfx.play("click")
            elif arena_btn.collidepoint(tx, ty):
                arena_mode = "cage" if arena_mode == "warp" else "warp"
                sfx.play("click")
            elif bg_btn.collidepoint(tx, ty):
                cur_bg = (cur_bg + 1) % len(assets["bgs"])
                sfx.play("click")
            elif back_btn.collidepoint(tx, ty):
                sfx.play("click")
                return None
            elif launch_btn.collidepoint(tx, ty):
                sfx.play("win")
                return keys_list[p1_idx], keys_list[p2_idx], modes[mode_idx], rounds_to_win, arena_mode, cur_bg

        clock.tick(60)


def campaign_screen(screen, canvas, viewport, clock, assets, stars, db, sfx, settings):
    fonts = assets["fonts"]
    _, bg_surf = assets["bgs"][0]
    sectors = CAMPAIGN_SECTORS or [
        {"id": i + 1, "name": f"SECTOR {i + 1:02d}", "desc": "Clear hostile squadron & secure sector.", "reward": 100 + i * 25}
        for i in range(10)
    ]

    cards = []
    cw, ch, gap = 224, 175, 16
    sx = (WIDTH - (5 * cw + 4 * gap)) // 2
    for idx in range(min(10, len(sectors))):
        c, r = idx % 5, idx // 5
        cards.append(pygame.Rect(sx + c * (cw + gap), 130 + r * (ch + gap), cw, ch))

    back_btn = pygame.Rect(SAFE_MARGIN_X, HEIGHT - 68, 180, 48)
    stars_map = db.get("campaign_stars", {})

    while True:
        canvas.blit(bg_surf, (-15, -15))
        stars.update_and_draw(canvas, 0.3, 0.1)

        t = fonts["h1"].render("GALACTIC CAMPAIGN", True, YELLOW)
        canvas.blit(t, (WIDTH // 2 - t.get_width() // 2, 34))
        sub = fonts["hud"].render("CLEAR EACH SECTOR TO UNLOCK NEXT & EARN STAR SHARDS", True, GRAY)
        canvas.blit(sub, (WIDTH // 2 - sub.get_width() // 2, 82))

        for idx, rect in enumerate(cards):
            sec = sectors[idx]
            sid = str(sec.get("id", idx + 1))
            earned = int(stars_map.get(sid, 0))
            unlocked = (idx == 0) or (int(stars_map.get(str(idx), 0)) > 0)
            col = GREEN if earned >= 3 else (CYAN if unlocked else DARK_GRAY)
            pygame.draw.rect(canvas, PANEL_BG, rect, border_radius=12)
            pygame.draw.rect(canvas, col, rect, width=2, border_radius=12)

            canvas.blit(fonts["h2"].render(f"0{idx+1}" if idx < 9 else "10", True, col), (rect.x + 14, rect.y + 12))
            canvas.blit(fonts["small"].render(sec["name"][:18].upper(), True, WHITE if unlocked else GRAY), (rect.x + 14, rect.y + 48))
            star_str = "*" * earned + "-" * (3 - earned)
            canvas.blit(fonts["hud"].render(f"STARS: [{star_str}]", True, YELLOW if earned > 0 else GRAY), (rect.x + 14, rect.y + 76))
            canvas.blit(fonts["tiny"].render(f"+{sec.get('reward', 120)} SHARDS", True, YELLOW), (rect.x + 14, rect.y + 104))
            status = "TAP TO DEPLOY" if unlocked else "LOCKED"
            canvas.blit(fonts["tiny"].render(status, True, GREEN if unlocked else RED), (rect.x + 14, rect.y + 142))

        draw_button(canvas, fonts, back_btn, "< BACK", RED)
        viewport.present(screen, canvas)

        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                return None
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_AC_BACK):
                return None

        for kind, tx, ty in iter_ui_taps(events, viewport):
            if kind != "up":
                continue
            if back_btn.collidepoint(tx, ty):
                sfx.play("click")
                return None
            for idx, rect in enumerate(cards):
                if rect.collidepoint(tx, ty):
                    unlocked = (idx == 0) or (int(stars_map.get(str(idx), 0)) > 0)
                    if unlocked:
                        sfx.play("win")
                        return sectors[idx]
                    sfx.play("error")

        clock.tick(60)


def daily_missions_screen(screen, canvas, viewport, clock, assets, stars, db, sfx):
    fonts = assets["fonts"]
    _, bg_surf = assets["bgs"][0]
    tasks = ensure_daily_missions(db)
    back_btn = pygame.Rect(SAFE_MARGIN_X, HEIGHT - 68, 180, 48)

    while True:
        canvas.blit(bg_surf, (-15, -15))
        stars.update_and_draw(canvas, 0.25, 0.08)

        t = fonts["h1"].render("DAILY PILOT MISSIONS", True, GREEN)
        canvas.blit(t, (WIDTH // 2 - t.get_width() // 2, 36))
        sh = fonts["h2"].render(f"SHARDS: {db.get('shards', 0)}", True, YELLOW)
        canvas.blit(sh, (WIDTH - SAFE_MARGIN_X - sh.get_width(), 42))

        claim_btns = []
        for idx, task in enumerate(tasks[:4]):
            box = pygame.Rect(WIDTH // 2 - 420, 125 + idx * 118, 840, 98)
            done = task.get("progress", 0) >= task.get("target", 1)
            claimed = task.get("claimed", False)
            col = GRAY if claimed else (GREEN if done else CYAN)
            pygame.draw.rect(canvas, PANEL_BG, box, border_radius=12)
            pygame.draw.rect(canvas, col, box, width=2, border_radius=12)

            canvas.blit(fonts["h2"].render(task.get("title", "MISSION").upper(), True, WHITE), (box.x + 20, box.y + 14))
            prog = min(task.get("progress", 0), task.get("target", 1))
            tgt = max(1, task.get("target", 1))
            draw_bar(canvas, box.x + 20, box.y + 54, 460, 16, prog / tgt, col)
            canvas.blit(fonts["small"].render(f"{prog}/{tgt}  |  REWARD: +{task.get('reward', 100)} SHARDS", True, YELLOW), (box.x + 20, box.y + 74))

            c_rect = pygame.Rect(box.right - 190, box.y + 24, 166, 50)
            if claimed:
                draw_button(canvas, fonts, c_rect, "CLAIMED", GRAY, font_key="small")
            elif done:
                draw_button(canvas, fonts, c_rect, "CLAIM REWARD", GREEN, active=True, font_key="small")
            else:
                draw_button(canvas, fonts, c_rect, "IN PROGRESS", CYAN, font_key="small")
            claim_btns.append((idx, c_rect, done and not claimed))

        draw_button(canvas, fonts, back_btn, "< BACK", RED)
        viewport.present(screen, canvas)

        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                return
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_AC_BACK):
                return

        for kind, tx, ty in iter_ui_taps(events, viewport):
            if kind != "up":
                continue
            if back_btn.collidepoint(tx, ty):
                sfx.play("click")
                return
            for idx, rect, can_claim in claim_btns:
                if rect.collidepoint(tx, ty) and can_claim:
                    if claim_daily_mission(db, idx):
                        sfx.play("upgrade")

        clock.tick(60)


def manual_and_controls_screen(screen, canvas, viewport, clock, assets, stars, sfx, settings):
    fonts = assets["fonts"]
    _, bg_surf = assets["bgs"][0]
    back_btn = pygame.Rect(SAFE_MARGIN_X, HEIGHT - 68, 180, 48)
    ctrl_btn = pygame.Rect(245, HEIGHT - 68, 250, 48)
    joy_btn = pygame.Rect(510, HEIGHT - 68, 240, 48)
    auto_btn = pygame.Rect(765, HEIGHT - 68, 220, 48)
    aim_btn = pygame.Rect(1000, HEIGHT - 68, 236, 48)

    c_modes = ["JOYSTICK", "DPAD", "GYRO"]

    while True:
        canvas.blit(bg_surf, (-15, -15))
        stars.update_and_draw(canvas, 0.25, 0.08)

        t = fonts["h1"].render("TACTICAL MANUAL & TOUCH CONTROLS", True, CYAN)
        canvas.blit(t, (WIDTH // 2 - t.get_width() // 2, 28))

        cw, ch, gap = 580, 235, 24
        sx = (WIDTH - (2 * cw + gap)) // 2
        for idx, (sec_title, col, lines) in enumerate(MANUAL_SECTIONS[:4]):
            c, r = idx % 2, idx // 2
            box = pygame.Rect(sx + c * (cw + gap), 96 + r * (ch + gap), cw, ch)
            pygame.draw.rect(canvas, PANEL_BG, box, border_radius=12)
            pygame.draw.rect(canvas, col, box, width=2, border_radius=12)
            canvas.blit(fonts["h2"].render(sec_title, True, col), (box.x + 18, box.y + 14))
            for li, line in enumerate(lines):
                canvas.blit(fonts["small"].render(line, True, WHITE), (box.x + 18, box.y + 56 + li * 38))

        draw_button(canvas, fonts, back_btn, "< BACK", RED)
        draw_button(canvas, fonts, ctrl_btn, f"INPUT: {settings.get('control_mode', 'JOYSTICK')}", CYAN, font_key="small")
        draw_button(canvas, fonts, joy_btn, f"STICK: {settings.get('joystick_type', 'FLOATING')}", YELLOW, font_key="small")
        af = settings.get("auto_fire", True)
        draw_button(canvas, fonts, auto_btn, f"AUTO-FIRE: {'ON' if af else 'OFF'}", GREEN if af else GRAY, active=af, font_key="small")
        aa = settings.get("aim_assist", True)
        draw_button(canvas, fonts, aim_btn, f"AIM ASSIST: {'ON' if aa else 'OFF'}", MAGENTA if aa else GRAY, active=aa, font_key="small")

        viewport.present(screen, canvas)
        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                return
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_AC_BACK):
                return

        for kind, tx, ty in iter_ui_taps(events, viewport):
            if kind != "up":
                continue
            if back_btn.collidepoint(tx, ty):
                sfx.play("click")
                return
            elif ctrl_btn.collidepoint(tx, ty):
                cur = settings.get("control_mode", "JOYSTICK")
                settings["control_mode"] = c_modes[(c_modes.index(cur) + 1) % len(c_modes)]
                save_settings(settings)
                sfx.play("click")
            elif joy_btn.collidepoint(tx, ty):
                settings["joystick_type"] = "FIXED" if settings.get("joystick_type") == "FLOATING" else "FLOATING"
                save_settings(settings)
                sfx.play("click")
            elif auto_btn.collidepoint(tx, ty):
                settings["auto_fire"] = not settings.get("auto_fire", True)
                save_settings(settings)
                sfx.play("click")
            elif aim_btn.collidepoint(tx, ty):
                settings["aim_assist"] = not settings.get("aim_assist", True)
                save_settings(settings)
                sfx.play("click")

        clock.tick(60)


def stats_and_achievements_screen(screen, canvas, viewport, clock, assets, stars, db, sfx):
    fonts = assets["fonts"]
    _, bg_surf = assets["bgs"][0]
    back_btn = pygame.Rect(SAFE_MARGIN_X, HEIGHT - 68, 180, 48)
    unlocked = set(db.get("achievements", []))

    stat_items = [
        ("TOTAL MATCHES", str(db.get("matches", 0)), CYAN),
        ("P1 VICTORIES", str(db.get("p1_wins", 0)), GREEN),
        ("BEST STREAK", str(db.get("best_streak", 0)), YELLOW),
        ("BEST WAVE", str(db.get("best_wave", 0)), ORANGE),
        ("MAX COMBO", f"x{db.get('best_combo', 0)}", MAGENTA),
        ("ASTEROIDS MINED", str(db.get("asteroids_destroyed", 0)), PURPLE),
    ]

    while True:
        canvas.blit(bg_surf, (-15, -15))
        stars.update_and_draw(canvas, 0.25, 0.08)

        t = fonts["h1"].render("PILOT CAREER & ACHIEVEMENTS", True, PURPLE)
        canvas.blit(t, (WIDTH // 2 - t.get_width() // 2, 28))

        sw, sh, gap = 186, 86, 14
        sx = (WIDTH - (6 * sw + 5 * gap)) // 2
        for i, (lbl, val, col) in enumerate(stat_items):
            box = pygame.Rect(sx + i * (sw + gap), 92, sw, sh)
            pygame.draw.rect(canvas, PANEL_BG, box, border_radius=10)
            pygame.draw.rect(canvas, col, box, width=2, border_radius=10)
            vt = fonts["h1"].render(val, True, col)
            canvas.blit(vt, (box.centerx - vt.get_width() // 2, box.y + 10))
            lt = fonts["tiny"].render(lbl, True, WHITE)
            canvas.blit(lt, (box.centerx - lt.get_width() // 2, box.y + 58))

        aw, ah, agap = 580, 92, 24
        asx = (WIDTH - (2 * aw + agap)) // 2
        for idx, (aid, info) in enumerate(ACHIEVEMENTS.items()):
            c, r = idx % 2, idx // 2
            box = pygame.Rect(asx + c * (aw + agap), 204 + r * (ah + 14), aw, ah)
            is_on = aid in unlocked
            col = info["color"] if is_on else DARK_GRAY
            pygame.draw.rect(canvas, PANEL_BG, box, border_radius=10)
            pygame.draw.rect(canvas, col, box, width=2, border_radius=10)
            badge = "UNLOCKED" if is_on else "LOCKED"
            canvas.blit(fonts["h2"].render(f"{info['title']} [{badge}]", True, col if is_on else GRAY), (box.x + 16, box.y + 14))
            canvas.blit(fonts["small"].render(info["desc"], True, WHITE if is_on else GRAY), (box.x + 16, box.y + 52))

        draw_button(canvas, fonts, back_btn, "< BACK", RED)
        viewport.present(screen, canvas)

        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                return
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_AC_BACK):
                return

        for kind, tx, ty in iter_ui_taps(events, viewport):
            if kind == "up" and back_btn.collidepoint(tx, ty):
                sfx.play("click")
                return

        clock.tick(60)


def lan_lobby_screen(screen, canvas, viewport, clock, assets, stars, db, sfx, settings):
    fonts = assets["fonts"]
    _, bg_surf = assets["bgs"][0]
    try:
        from net_lan import get_local_ip, LANRoom
    except ImportError:
        get_local_ip = lambda: "192.168.43.1"
        LANRoom = None

    local_ip = get_local_ip()
    ip_input = "192.168.43.1"
    status_msg = "TURN ON PHONE HOTSPOT OR SAME WI-FI, THEN HOST OR JOIN"
    room = None

    host_btn = pygame.Rect(WIDTH // 2 - 420, 210, 380, 62)
    join_btn = pygame.Rect(WIDTH // 2 + 40, 210, 380, 62)
    back_btn = pygame.Rect(SAFE_MARGIN_X, HEIGHT - 68, 180, 48)

    keypad_chars = ["1", "2", "3", "4", "5", "6", "7", "8", "9", ".", "0", "DEL"]
    pad_rects = []
    kw, kh, kg = 86, 48, 10
    ksx = WIDTH // 2 - (3 * kw + 2 * kg) // 2
    for i, ch in enumerate(keypad_chars):
        c, r = i % 3, i // 3
        pad_rects.append((ch, pygame.Rect(ksx + c * (kw + kg), 360 + r * (kh + kg), kw, kh)))

    while True:
        canvas.blit(bg_surf, (-15, -15))
        stars.update_and_draw(canvas, 0.25, 0.08)

        t = fonts["h1"].render("LOCAL WI-FI / HOTSPOT MULTIPLAYER", True, MAGENTA)
        canvas.blit(t, (WIDTH // 2 - t.get_width() // 2, 34))
        ip_t = fonts["h2"].render(f"YOUR DEVICE IP: {local_ip}  (PORT 5577)", True, CYAN)
        canvas.blit(ip_t, (WIDTH // 2 - ip_t.get_width() // 2, 92))
        st_t = fonts["small"].render(status_msg, True, YELLOW)
        canvas.blit(st_t, (WIDTH // 2 - st_t.get_width() // 2, 142))

        draw_button(canvas, fonts, host_btn, "CREATE ROOM (HOST P1)", GREEN)
        draw_button(canvas, fonts, join_btn, "JOIN ROOM (CLIENT P2)", CYAN)

        ip_box = pygame.Rect(WIDTH // 2 - 210, 294, 420, 48)
        pygame.draw.rect(canvas, PANEL_BG, ip_box, border_radius=10)
        pygame.draw.rect(canvas, CYAN, ip_box, width=2, border_radius=10)
        it = fonts["h2"].render(f"HOST IP: {ip_input}_", True, WHITE)
        canvas.blit(it, (ip_box.centerx - it.get_width() // 2, ip_box.y + 10))

        for ch, rect in pad_rects:
            draw_button(canvas, fonts, rect, ch, RED if ch == "DEL" else WHITE, font_key="small")

        if room is not None and getattr(room, "connected", False):
            sfx.play("win")
            return room
        if room is not None and getattr(room, "connect_error", ""):
            status_msg = room.connect_error + " — CHECK IP & HOTSPOT!"
            room.connect_error = ""
            sfx.play("error")

        draw_button(canvas, fonts, back_btn, "< BACK", RED)
        viewport.present(screen, canvas)

        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                if room:
                    room.close()
                return None
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_AC_BACK):
                if room:
                    room.close()
                return None

        for kind, tx, ty in iter_ui_taps(events, viewport):
            if kind != "up":
                continue
            if back_btn.collidepoint(tx, ty):
                if room:
                    room.close()
                sfx.play("click")
                return None
            for ch, rect in pad_rects:
                if rect.collidepoint(tx, ty):
                    if ch == "DEL":
                        ip_input = ip_input[:-1]
                    elif len(ip_input) < 15:
                        ip_input += ch
                    sfx.play("click")
            if host_btn.collidepoint(tx, ty) and LANRoom is not None:
                if room:
                    room.close()
                room = LANRoom(is_host=True)
                room.start_host()
                status_msg = f"HOSTING ON {local_ip}:5577 — WAITING FOR P2 TO JOIN..."
                sfx.play("click")
            elif join_btn.collidepoint(tx, ty) and LANRoom is not None:
                if room:
                    room.close()
                room = LANRoom(is_host=False)
                room.start_connect(ip_input)
                status_msg = f"CONNECTING TO {ip_input}:5577..."
                sfx.play("click")

        clock.tick(60)


def settings_and_hud_screen(screen, canvas, viewport, clock, assets, stars, sfx, settings, touch_hud=None):
    fonts = assets["fonts"]
    _, bg_surf = assets["bgs"][0]
    editing_hud = False
    dragging_btn = None

    qualities = ["ULTRA", "HIGH", "BATTERY"]
    cam_modes = ["FOLLOW", "FIT"]

    btns = {
        "gfx": pygame.Rect(WIDTH // 2 - 440, 120, 410, 52),
        "cam": pygame.Rect(WIDTH // 2 + 30, 120, 410, 52),
        "vol": pygame.Rect(WIDTH // 2 - 440, 190, 410, 52),
        "mute": pygame.Rect(WIDTH // 2 + 30, 190, 410, 52),
        "haptics": pygame.Rect(WIDTH // 2 - 440, 260, 410, 52),
        "fps": pygame.Rect(WIDTH // 2 + 30, 260, 410, 52),
        "events": pygame.Rect(WIDTH // 2 - 440, 330, 410, 52),
        "scale": pygame.Rect(WIDTH // 2 + 30, 330, 410, 52),
        "hud_edit": pygame.Rect(WIDTH // 2 - 220, 415, 440, 58),
    }
    back_btn = pygame.Rect(SAFE_MARGIN_X, HEIGHT - 68, 200, 48)
    reset_hud_btn = pygame.Rect(WIDTH - SAFE_MARGIN_X - 240, HEIGHT - 68, 240, 48)

    while True:
        canvas.blit(bg_surf, (-15, -15))
        stars.update_and_draw(canvas, 0.25, 0.08)

        if not editing_hud:
            t = fonts["h1"].render("SETTINGS & PERFORMANCE", True, WHITE)
            canvas.blit(t, (WIDTH // 2 - t.get_width() // 2, 34))

            gfx = settings.get("gfx_quality", "HIGH")
            cam = settings.get("camera_mode", "FOLLOW")
            vol = int(round(settings.get("sfx_volume", 0.75) * 100))
            muted = settings.get("muted", False)
            hap = settings.get("haptics", True)
            fps_on = settings.get("show_fps", False)
            ev_on = settings.get("arena_events", True)
            sc = settings.get("hud_scale", 1.0)

            draw_button(canvas, fonts, btns["gfx"], f"GRAPHICS QUALITY: {gfx}", CYAN)
            draw_button(canvas, fonts, btns["cam"], f"CAMERA MODE: {cam}", YELLOW)
            draw_button(canvas, fonts, btns["vol"], f"SFX VOLUME: {vol}%", GREEN)
            draw_button(canvas, fonts, btns["mute"], f"AUDIO MUTE: {'YES' if muted else 'NO'}", RED if muted else GREEN)
            draw_button(canvas, fonts, btns["haptics"], f"VIBRATION HAPTICS: {'ON' if hap else 'OFF'}", MAGENTA)
            draw_button(canvas, fonts, btns["fps"], f"SHOW FPS COUNTER: {'ON' if fps_on else 'OFF'}", WHITE)
            draw_button(canvas, fonts, btns["events"], f"ARENA HAZARDS: {'ON' if ev_on else 'OFF'}", ORANGE)
            draw_button(canvas, fonts, btns["scale"], f"TOUCH BUTTON SIZE: {int(sc * 100)}%", CYAN)
            draw_button(canvas, fonts, btns["hud_edit"], "CUSTOMIZE TOUCH HUD LAYOUT >", YELLOW, active=True)
            draw_button(canvas, fonts, back_btn, "< SAVE & BACK", GREEN)
        else:
            t = fonts["h1"].render("DRAG TOUCH BUTTONS TO REPOSITION", True, YELLOW)
            canvas.blit(t, (WIDTH // 2 - t.get_width() // 2, 34))
            if touch_hud is not None:
                touch_hud.draw_editor(canvas, fonts)
            draw_button(canvas, fonts, back_btn, "< DONE EDITING", GREEN)
            draw_button(canvas, fonts, reset_hud_btn, "RESET DEFAULT HUD", RED)

        viewport.present(screen, canvas)
        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                save_settings(settings)
                return
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_AC_BACK):
                if editing_hud:
                    editing_hud = False
                else:
                    save_settings(settings)
                    return

        for kind, tx, ty in iter_ui_taps(events, viewport):
            if editing_hud and touch_hud is not None:
                if kind == "down":
                    if back_btn.collidepoint(tx, ty):
                        editing_hud = False
                        save_settings(settings)
                        sfx.play("win")
                    elif reset_hud_btn.collidepoint(tx, ty):
                        settings["custom_hud"] = {}
                        touch_hud.apply_custom_layout(settings)
                        save_settings(settings)
                        sfx.play("click")
                    else:
                        dragging_btn = touch_hud.hit_button(tx, ty)
                elif kind == "move" and dragging_btn:
                    touch_hud.move_button(dragging_btn, tx, ty, settings)
                elif kind == "up":
                    dragging_btn = None
                continue

            if kind != "up":
                continue
            if back_btn.collidepoint(tx, ty):
                save_settings(settings)
                sfx.play("click")
                return
            elif btns["gfx"].collidepoint(tx, ty):
                cur = settings.get("gfx_quality", "HIGH")
                settings["gfx_quality"] = qualities[(qualities.index(cur) + 1) % len(qualities)]
                sfx.play("click")
            elif btns["cam"].collidepoint(tx, ty):
                cur = settings.get("camera_mode", "FOLLOW")
                settings["camera_mode"] = cam_modes[(cam_modes.index(cur) + 1) % len(cam_modes)]
                sfx.play("click")
            elif btns["vol"].collidepoint(tx, ty):
                nv = round((settings.get("sfx_volume", 0.75) + 0.25) % 1.25, 2)
                settings["sfx_volume"] = nv
                sfx.set_volume(nv)
                sfx.play("click")
            elif btns["mute"].collidepoint(tx, ty):
                settings["muted"] = not settings.get("muted", False)
                sfx.muted = settings["muted"]
                sfx.play("click")
            elif btns["haptics"].collidepoint(tx, ty):
                settings["haptics"] = not settings.get("haptics", True)
                sfx.play("click")
            elif btns["fps"].collidepoint(tx, ty):
                settings["show_fps"] = not settings.get("show_fps", False)
                sfx.play("click")
            elif btns["events"].collidepoint(tx, ty):
                settings["arena_events"] = not settings.get("arena_events", True)
                sfx.play("click")
            elif btns["scale"].collidepoint(tx, ty):
                sc = settings.get("hud_scale", 1.0)
                settings["hud_scale"] = 0.85 if sc >= 1.25 else round(sc + 0.15, 2)
                if touch_hud is not None:
                    touch_hud.apply_custom_layout(settings)
                sfx.play("click")
            elif btns["hud_edit"].collidepoint(tx, ty):
                editing_hud = True
                sfx.play("click")

        clock.tick(60)


def pause_overlay(screen, canvas, viewport, clock, fonts, sfx, settings):
    dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dim.fill((4, 6, 14, 185))
    snapshot = canvas.copy()
    snapshot.blit(dim, (0, 0))

    box = pygame.Rect(WIDTH // 2 - 230, HEIGHT // 2 - 190, 460, 380)
    btns = [
        ("resume", pygame.Rect(box.x + 50, box.y + 92, 360, 52), "RESUME BATTLE", GREEN),
        ("restart", pygame.Rect(box.x + 50, box.y + 158, 360, 52), "RESTART MATCH", YELLOW),
        ("autofire", pygame.Rect(box.x + 50, box.y + 224, 360, 52), f"AUTO-FIRE: {'ON' if settings.get('auto_fire', True) else 'OFF'}", CYAN),
        ("menu", pygame.Rect(box.x + 50, box.y + 290, 360, 52), "EXIT TO MAIN MENU", RED),
    ]

    while True:
        canvas.blit(snapshot, (0, 0))
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=14)
        pygame.draw.rect(canvas, CYAN, box, width=2, border_radius=14)
        t = fonts["h1"].render("GAME PAUSED", True, CYAN)
        canvas.blit(t, (box.centerx - t.get_width() // 2, box.y + 24))

        for key, rect, label, col in btns:
            if key == "autofire":
                label = f"AUTO-FIRE: {'ON' if settings.get('auto_fire', True) else 'OFF'}"
            draw_button(canvas, fonts, rect, label, col)

        viewport.present(screen, canvas)
        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                return "menu"
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_AC_BACK):
                return "resume"

        for kind, tx, ty in iter_ui_taps(events, viewport):
            if kind != "up":
                continue
            for key, rect, _, _ in btns:
                if rect.collidepoint(tx, ty):
                    sfx.play("click")
                    if key == "autofire":
                        settings["auto_fire"] = not settings.get("auto_fire", True)
                        save_settings(settings)
                    else:
                        return key
        clock.tick(60)


def round_or_match_overlay(screen, canvas, viewport, clock, fonts, title, subtitle, stats_lines, is_match_end=False):
    dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dim.fill((4, 6, 14, 190))
    snapshot = canvas.copy()
    snapshot.blit(dim, (0, 0))

    box = pygame.Rect(WIDTH // 2 - 280, HEIGHT // 2 - 195, 560, 390)
    primary_btn = pygame.Rect(box.x + 40, box.bottom - 74, 230, 50)
    menu_btn = pygame.Rect(box.right - 270, box.bottom - 74, 230, 50)

    while True:
        canvas.blit(snapshot, (0, 0))
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=14)
        pygame.draw.rect(canvas, YELLOW, box, width=2, border_radius=14)

        t = fonts["h1"].render(title, True, YELLOW)
        st = fonts["h2"].render(subtitle, True, CYAN)
        canvas.blit(t, (box.centerx - t.get_width() // 2, box.y + 24))
        canvas.blit(st, (box.centerx - st.get_width() // 2, box.y + 74))

        for i, line in enumerate(stats_lines[:5]):
            lt = fonts["hud"].render(line, True, WHITE)
            canvas.blit(lt, (box.centerx - lt.get_width() // 2, box.y + 126 + i * 32))

        draw_button(canvas, fonts, primary_btn, "PLAY AGAIN" if is_match_end else "NEXT ROUND >", GREEN)
        draw_button(canvas, fonts, menu_btn, "MAIN MENU", RED)
        viewport.present(screen, canvas)

        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                return "menu"
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_RETURN:
                    return "rematch" if is_match_end else "next"
                if event.key in (pygame.K_ESCAPE, pygame.K_AC_BACK):
                    return "menu"

        for kind, tx, ty in iter_ui_taps(events, viewport):
            if kind != "up":
                continue
            if primary_btn.collidepoint(tx, ty):
                return "rematch" if is_match_end else "next"
            if menu_btn.collidepoint(tx, ty):
                return "menu"

        clock.tick(60)
