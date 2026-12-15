import math
import pygame
from config import (
    WIDTH, HEIGHT, PANEL_BG, WHITE, CYAN, MAGENTA, GREEN, YELLOW, GRAY,
    DARK_GRAY, ORANGE, RED, PURPLE, SHIP_CONFIG, ACTION_LABELS,
    DEFAULT_CONTROLS, MANUAL_SECTIONS, ACHIEVEMENTS,
)
from storage import save_settings

_HUD_PANEL_CACHE = {}


def get_alpha_panel(w, h, border_col, alpha=185):
    key = (w, h, border_col, alpha)
    if key not in _HUD_PANEL_CACHE:
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(s, (*PANEL_BG, alpha), (0, 0, w, h), border_radius=10)
        pygame.draw.rect(s, border_col, (0, 0, w, h), width=2, border_radius=10)
        _HUD_PANEL_CACHE[key] = s
    return _HUD_PANEL_CACHE[key]


def draw_bar(surface, x, y, w, h, ratio, fg_color, bg_color=(22, 26, 42), border_color=WHITE):
    ratio = max(0.0, min(1.0, ratio))
    pygame.draw.rect(surface, bg_color, (x, y, w, h), border_radius=4)
    if ratio > 0:
        pygame.draw.rect(surface, fg_color, (x, y, max(2, int(w * ratio)), h), border_radius=4)
    if border_color:
        pygame.draw.rect(surface, border_color, (x, y, w, h), width=1, border_radius=4)


def draw_button(surface, fonts, rect, text, color, hovered=False, active=False):
    fill = (26, 38, 68) if (hovered or active) else PANEL_BG
    pygame.draw.rect(surface, fill, rect, border_radius=10)
    pygame.draw.rect(surface, color, rect, width=2 if (hovered or active) else 1, border_radius=10)
    txt = fonts["ui_bold"].render(text, True, WHITE if (hovered or active) else color)
    surface.blit(txt, (rect.centerx - txt.get_width() // 2, rect.centery - txt.get_height() // 2))


def draw_bullet(surface, b):
    ang_rad = math.atan2(-b["vy"], b["vx"])
    shape = b.get("shape", "bolt")
    if shape == "orb":
        pygame.draw.circle(surface, b["color"], (int(b["x"]), int(b["y"])), int(b["radius"] + 2))
        pygame.draw.circle(surface, WHITE, (int(b["x"]), int(b["y"])), max(2, int(b["radius"] - 1)))
    elif shape == "tri":
        r = b["radius"] + 3
        p1 = (int(b["x"] + math.cos(ang_rad) * r), int(b["y"] - math.sin(ang_rad) * r))
        p2 = (int(b["x"] + math.cos(ang_rad + 2.3) * r), int(b["y"] - math.sin(ang_rad + 2.3) * r))
        p3 = (int(b["x"] + math.cos(ang_rad - 2.3) * r), int(b["y"] - math.sin(ang_rad - 2.3) * r))
        pygame.draw.polygon(surface, b["color"], [p1, p2, p3])
        pygame.draw.circle(surface, WHITE, p1, 2)
    else:
        length = 14
        x1 = b["x"] - math.cos(ang_rad) * length * 0.55
        y1 = b["y"] + math.sin(ang_rad) * length * 0.55
        x2 = b["x"] + math.cos(ang_rad) * length * 0.65
        y2 = b["y"] - math.sin(ang_rad) * length * 0.65
        pygame.draw.line(surface, b["color"], (int(x1), int(y1)), (int(x2), int(y2)), max(3, int(b["radius"] * 1.4)))
        pygame.draw.circle(surface, WHITE, (int(x2), int(y2)), max(2, int(b["radius"] * 0.65)))


def draw_hud(screen, fonts, p1, p2, p1_rounds, p2_rounds, rounds_to_win, mode_label, arena_mode, sfx_muted, wave_info=None, boss=None):
    screen.blit(get_alpha_panel(374, 98, CYAN), (16, 12))
    screen.blit(p1.hud_img, (24, 20))
    screen.blit(fonts["hud"].render(f"P1: {p1.name.upper()}", True, CYAN), (70, 18))
    draw_bar(screen, 70, 42, 186, 12, p1.health / p1.max_hp, GREEN)
    draw_bar(screen, 70, 60, 186, 9, p1.shield / p1.max_shield, CYAN)
    screen.blit(fonts["tiny"].render(f"HP {int(p1.health)}/{int(p1.max_hp)} | MSL:{p1.missiles}", True, WHITE), (70, 76))

    cd1_ratio = 1.0 - (p1.ability_cd / p1.ability_max_cd)
    cd1_col = YELLOW if p1.ability_cd == 0 else GRAY
    screen.blit(fonts["tiny"].render(p1.ability_name[:13], True, cd1_col), (268, 42))
    draw_bar(screen, 268, 60, 108, 9, cd1_ratio, cd1_col)
    if p1.overdrive_timer > 0:
        screen.blit(fonts["tiny"].render("OVERDRIVE!", True, YELLOW), (268, 76))
    elif p1.drone_timer > 0:
        screen.blit(fonts["tiny"].render("DRONE ON", True, PURPLE), (268, 76))

    rx = WIDTH - 390
    if p2 is not None:
        screen.blit(get_alpha_panel(374, 98, MAGENTA), (rx, 12))
        screen.blit(p2.hud_img, (rx + 8, 20))
        screen.blit(fonts["hud"].render(f"{mode_label}: {p2.name.upper()}", True, MAGENTA), (rx + 54, 18))
        draw_bar(screen, rx + 54, 42, 186, 12, p2.health / p2.max_hp, GREEN)
        draw_bar(screen, rx + 54, 60, 186, 9, p2.shield / p2.max_shield, MAGENTA)
        screen.blit(fonts["tiny"].render(f"HP {int(p2.health)}/{int(p2.max_hp)} | MSL:{p2.missiles}", True, WHITE), (rx + 54, 76))

        cd2_ratio = 1.0 - (p2.ability_cd / p2.ability_max_cd)
        cd2_col = YELLOW if p2.ability_cd == 0 else GRAY
        screen.blit(fonts["tiny"].render(p2.ability_name[:13], True, cd2_col), (rx + 252, 42))
        draw_bar(screen, rx + 252, 60, 108, 9, cd2_ratio, cd2_col)
        if p2.overdrive_timer > 0:
            screen.blit(fonts["tiny"].render("OVERDRIVE!", True, YELLOW), (rx + 252, 76))

    cx = WIDTH // 2
    screen.blit(get_alpha_panel(250, 56, DARK_GRAY), (cx - 125, 12))
    tag = f"{arena_mode.upper()}" + (" | MUTE" if sfx_muted else "")
    mt = fonts["tiny"].render(tag, True, GRAY)
    screen.blit(mt, (cx - mt.get_width() // 2, 17))

    if wave_info:
        wt = fonts["hud"].render(wave_info, True, YELLOW)
        screen.blit(wt, (cx - wt.get_width() // 2, 36))
    else:
        for i in range(rounds_to_win):
            pygame.draw.circle(screen, CYAN if i < p1_rounds else DARK_GRAY, (cx - 28 - i * 20, 48), 6)
            pygame.draw.circle(screen, MAGENTA if i < p2_rounds else DARK_GRAY, (cx + 28 + i * 20, 48), 6)
        vt = fonts["small"].render("VS", True, YELLOW)
        screen.blit(vt, (cx - vt.get_width() // 2, 40))

    if boss and boss.health > 0:
        bx = cx - 210
        screen.blit(get_alpha_panel(420, 38, RED), (bx, 74))
        bt = fonts["tiny"].render(f"{boss.name}  HP {int(boss.health)}/{int(boss.max_hp)}", True, RED)
        screen.blit(bt, (cx - bt.get_width() // 2, 78))
        draw_bar(screen, bx + 16, 95, 388, 10, boss.health / boss.max_hp, RED)


def main_menu(screen, clock, assets, stars, db, sfx):
    fonts = assets["fonts"]
    _, bg_surf = assets["bgs"][0]

    btns = [
        ("quick", pygame.Rect(WIDTH // 2 - 260, 275, 250, 52), "QUICK PLAY (1P AI)", GREEN),
        ("ai", pygame.Rect(WIDTH // 2 + 10, 275, 250, 52), "1P VS AI HANGAR", CYAN),
        ("2p", pygame.Rect(WIDTH // 2 - 260, 340, 250, 52), "2P LOCAL VERSUS", MAGENTA),
        ("wave", pygame.Rect(WIDTH // 2 + 10, 340, 250, 52), "WAVE SURVIVAL + BOSS", ORANGE),
        ("manual", pygame.Rect(WIDTH // 2 - 260, 405, 250, 52), "MANUAL & KEYBINDS", YELLOW),
        ("stats", pygame.Rect(WIDTH // 2 + 10, 405, 250, 52), "CAREER & ACHIEVEMENTS", PURPLE),
        ("settings", pygame.Rect(WIDTH // 2 - 260, 470, 250, 48), "SETTINGS [F11/VOL]", WHITE),
        ("quit", pygame.Rect(WIDTH // 2 + 10, 470, 250, 48), "EXIT GAME", RED),
    ]

    pulse = 0.0
    while True:
        pulse += 0.06
        mx, my = pygame.mouse.get_pos()
        screen.blit(bg_surf, (-20, -20))
        stars.update_and_draw(screen, 0.8, 0.2)

        t1 = fonts["title"].render("STELLAR ARENA", True, CYAN)
        t2 = fonts["h2"].render("NEO-OVERDRIVE PRO EDITION", True, YELLOW)
        screen.blit(t1, (WIDTH // 2 - t1.get_width() // 2, 105 + int(math.sin(pulse) * 4)))
        screen.blit(t2, (WIDTH // 2 - t2.get_width() // 2, 174))

        stats = fonts["hud"].render(
            f"MATCHES: {db['matches']}  |  P1 WINS: {db['p1_wins']}  |  BEST WAVE: {db['best_wave']}  |  ACHIEVEMENTS: {len(db['achievements'])}/{len(ACHIEVEMENTS)}",
            True, WHITE,
        )
        screen.blit(stats, (WIDTH // 2 - stats.get_width() // 2, 226))

        for _, rect, label, col in btns:
            draw_button(screen, fonts, rect, label, col, rect.collidepoint(mx, my))

        foot = fonts["small"].render("TIP: Check 'MANUAL & KEYBINDS' to customize P1 & P2 controls!", True, GRAY)
        screen.blit(foot, (WIDTH // 2 - foot.get_width() // 2, HEIGHT - 48))

        pygame.display.flip()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return "quit"
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_RETURN:
                    sfx.play("click")
                    return "quick"
                if event.key == pygame.K_ESCAPE:
                    return "quit"
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                for key, rect, _, _ in btns:
                    if rect.collidepoint(mx, my):
                        sfx.play("click")
                        return key
        clock.tick(60)


def hangar_select(screen, clock, assets, stars, sfx, settings, initial_mode="1P_PRO", bg_idx=0):
    fonts = assets["fonts"]
    ship_assets = assets["ships"]
    keys_list = list(ship_assets.keys())
    p1_idx = 0
    p2_idx = 1 if len(keys_list) > 1 else 0
    cur_bg = bg_idx % len(assets["bgs"])

    modes = ["1P_PRO", "1P_NORMAL", "2P", "WAVE_1P", "WAVE_2P"]
    mode_idx = modes.index(initial_mode) if initial_mode in modes else 0
    rounds_to_win = 2
    arena_mode = "warp"

    card_rects = []
    start_x, start_y, cw, ch, gap = 290, 128, 114, 114, 12
    for i in range(len(keys_list)):
        col = i % 5
        row = i // 5
        card_rects.append(pygame.Rect(start_x + col * (cw + gap), start_y + row * (ch + gap), cw, ch))

    btn_mode = pygame.Rect(290, 382, 232, 42)
    btn_rounds = pygame.Rect(534, 382, 180, 42)
    btn_arena = pygame.Rect(726, 382, 182, 42)
    btn_events = pygame.Rect(290, 434, 210, 42)
    btn_bg = pygame.Rect(512, 434, 195, 42)
    btn_launch = pygame.Rect(719, 434, 189, 42)
    btn_back = pygame.Rect(290, 490, 200, 40)

    while True:
        bg_name, bg_surf = assets["bgs"][cur_bg]
        mx, my = pygame.mouse.get_pos()
        cur_mode = modes[mode_idx]
        is_wave = cur_mode.startswith("WAVE")

        screen.blit(bg_surf, (-20, -20))
        stars.update_and_draw(screen, 0.3, 0.1)

        title = fonts["h1"].render("HANGAR // SELECT WARPLANE & BATTLE SETUP", True, YELLOW)
        screen.blit(title, (WIDTH // 2 - title.get_width() // 2, 22))
        sub = fonts["small"].render(
            "P1: [WASD] / Left-Click   |   P2/AI: [ARROWS] / Right-Click   |   [TAB] Map   |   [V] Mode   |   [ENTER] Launch",
            True, WHITE,
        )
        screen.blit(sub, (WIDTH // 2 - sub.get_width() // 2, 74))

        p2_title = "AI OPPONENT" if cur_mode in ("1P_PRO", "1P_NORMAL") else ("CO-OP P2" if cur_mode == "WAVE_2P" else ("WAVE BOSS" if cur_mode == "WAVE_1P" else "PLAYER 2"))

        for box_x, s_idx, col, label in [
            (22, p1_idx, CYAN, "PLAYER 1"),
            (WIDTH - 270, p2_idx, MAGENTA, p2_title),
        ]:
            s_key = keys_list[s_idx]
            cfg = SHIP_CONFIG[s_key]
            _, _, prev_img, _ = ship_assets[s_key]
            pygame.draw.rect(screen, PANEL_BG, (box_x, 128, 248, 445), border_radius=12)
            pygame.draw.rect(screen, col, (box_x, 128, 248, 445), width=2, border_radius=12)
            screen.blit(fonts["ui_bold"].render(label, True, col), (box_x + 16, 142))
            screen.blit(prev_img, (box_x + 124 - prev_img.get_width() // 2, 174))

            nm = fonts["hud"].render(cfg["name"].upper(), True, WHITE)
            screen.blit(nm, (box_x + 124 - nm.get_width() // 2, 294))
            screen.blit(fonts["tiny"].render(f"HP: {cfg['max_hp']}  |  SHD: {cfg['max_shield']}", True, GREEN), (box_x + 18, 326))
            draw_bar(screen, box_x + 18, 344, 212, 9, cfg["max_hp"] / 150.0, GREEN)
            draw_bar(screen, box_x + 18, 360, 212, 9, cfg["max_shield"] / 95.0, CYAN)
            screen.blit(fonts["tiny"].render(f"SPEED: {int(cfg['speed'] * 100)}", True, YELLOW), (box_x + 18, 378))
            draw_bar(screen, box_x + 18, 394, 212, 8, cfg["speed"] / 0.90, YELLOW)
            screen.blit(fonts["small"].render(f"WPN: {cfg['weapon'].upper()}", True, WHITE), (box_x + 18, 416))
            screen.blit(fonts["small"].render(f"SKILL: {cfg['ability']}", True, col), (box_x + 18, 438))

            words = cfg["desc"].split()
            line, y_off = "", 468
            for w in words:
                if len(line + w) > 27:
                    screen.blit(fonts["tiny"].render(line, True, GRAY), (box_x + 18, y_off))
                    y_off += 16
                    line = w + " "
                else:
                    line += w + " "
            if line:
                screen.blit(fonts["tiny"].render(line, True, GRAY), (box_x + 18, y_off))

        for i, rect in enumerate(card_rects):
            s_key = keys_list[i]
            _, _, prev_img, _ = ship_assets[s_key]
            thumb = pygame.transform.smoothscale(prev_img, (68, 68))
            is_p1, is_p2, hov = (i == p1_idx), (i == p2_idx), rect.collidepoint(mx, my)

            pygame.draw.rect(screen, (22, 30, 56) if hov else PANEL_BG, rect, border_radius=10)
            border_c = YELLOW if (is_p1 and is_p2) else (CYAN if is_p1 else (MAGENTA if is_p2 else DARK_GRAY))
            pygame.draw.rect(screen, border_c, rect, width=3 if (is_p1 or is_p2) else 1, border_radius=10)

            screen.blit(thumb, (rect.centerx - 34, rect.y + 12))
            nt = fonts["tiny"].render(SHIP_CONFIG[s_key]["name"].split()[0][:10], True, WHITE)
            screen.blit(nt, (rect.centerx - nt.get_width() // 2, rect.bottom - 22))
            if is_p1:
                screen.blit(fonts["tiny"].render("P1", True, CYAN), (rect.x + 6, rect.y + 4))
            if is_p2 and cur_mode != "WAVE_1P":
                tag = "AI" if cur_mode in ("1P_PRO", "1P_NORMAL") else "P2"
                screen.blit(fonts["tiny"].render(tag, True, MAGENTA), (rect.right - 22, rect.y + 4))

        mode_names = {
            "1P_PRO": "MODE: 1P VS AI (PRO)",
            "1P_NORMAL": "MODE: 1P VS AI (EZ)",
            "2P": "MODE: 2P VERSUS",
            "WAVE_1P": "MODE: WAVE SOLO",
            "WAVE_2P": "MODE: WAVE CO-OP",
        }
        draw_button(screen, fonts, btn_mode, mode_names[cur_mode], CYAN, btn_mode.collidepoint(mx, my))
        rnd_txt = "ENDLESS WAVES" if is_wave else f"BEST OF {rounds_to_win * 2 - 1}"
        draw_button(screen, fonts, btn_rounds, rnd_txt, YELLOW, btn_rounds.collidepoint(mx, my))
        draw_button(screen, fonts, btn_arena, f"ARENA: {arena_mode.upper()}", PURPLE, btn_arena.collidepoint(mx, my))
        ev_lbl = f"HAZARDS: {'ON' if settings['arena_events'] else 'OFF'}"
        draw_button(screen, fonts, btn_events, ev_lbl, ORANGE, btn_events.collidepoint(mx, my))
        draw_button(screen, fonts, btn_bg, f"MAP: {bg_name[:12]}", WHITE, btn_bg.collidepoint(mx, my))
        draw_button(screen, fonts, btn_launch, "LAUNCH [ENTER]", GREEN, btn_launch.collidepoint(mx, my))
        draw_button(screen, fonts, btn_back, "< BACK [ESC]", RED, btn_back.collidepoint(mx, my))

        pygame.display.flip()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return None
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_a:
                    p1_idx = (p1_idx - 1) % len(keys_list)
                elif event.key == pygame.K_d:
                    p1_idx = (p1_idx + 1) % len(keys_list)
                elif event.key == pygame.K_w:
                    p1_idx = (p1_idx - 5) % len(keys_list)
                elif event.key == pygame.K_s:
                    p1_idx = (p1_idx + 5) % len(keys_list)
                elif event.key == pygame.K_LEFT:
                    p2_idx = (p2_idx - 1) % len(keys_list)
                elif event.key == pygame.K_RIGHT:
                    p2_idx = (p2_idx + 1) % len(keys_list)
                elif event.key == pygame.K_UP:
                    p2_idx = (p2_idx - 5) % len(keys_list)
                elif event.key == pygame.K_DOWN:
                    p2_idx = (p2_idx + 5) % len(keys_list)
                elif event.key == pygame.K_TAB:
                    cur_bg = (cur_bg + 1) % len(assets["bgs"])
                elif event.key == pygame.K_v:
                    mode_idx = (mode_idx + 1) % len(modes)
                elif event.key == pygame.K_b:
                    arena_mode = "cage" if arena_mode == "warp" else "warp"
                elif event.key == pygame.K_ESCAPE:
                    return None
                elif event.key == pygame.K_RETURN:
                    sfx.play("click")
                    return {
                        "p1": keys_list[p1_idx],
                        "p2": keys_list[p2_idx],
                        "bg_idx": cur_bg,
                        "mode": cur_mode,
                        "rounds_to_win": rounds_to_win,
                        "arena_mode": arena_mode,
                    }
                sfx.play("click")

            if event.type == pygame.MOUSEBUTTONDOWN:
                for idx, r in enumerate(card_rects):
                    if r.collidepoint(mx, my):
                        if event.button == 1:
                            p1_idx = idx
                        elif event.button == 3:
                            p2_idx = idx
                        sfx.play("click")
                if event.button == 1:
                    if btn_mode.collidepoint(mx, my):
                        mode_idx = (mode_idx + 1) % len(modes)
                    elif btn_rounds.collidepoint(mx, my) and not is_wave:
                        rounds_to_win = 1 if rounds_to_win == 2 else (3 if rounds_to_win == 1 else 2)
                    elif btn_arena.collidepoint(mx, my):
                        arena_mode = "cage" if arena_mode == "warp" else "warp"
                    elif btn_events.collidepoint(mx, my):
                        settings["arena_events"] = not settings["arena_events"]
                        save_settings(settings)
                    elif btn_bg.collidepoint(mx, my):
                        cur_bg = (cur_bg + 1) % len(assets["bgs"])
                    elif btn_back.collidepoint(mx, my):
                        return None
                    elif btn_launch.collidepoint(mx, my):
                        sfx.play("click")
                        return {
                            "p1": keys_list[p1_idx],
                            "p2": keys_list[p2_idx],
                            "bg_idx": cur_bg,
                            "mode": cur_mode,
                            "rounds_to_win": rounds_to_win,
                            "arena_mode": arena_mode,
                        }
                    sfx.play("click")
        clock.tick(60)

def manual_and_controls_screen(screen, clock, assets, stars, sfx, settings):
    """Dual-Tab Screen: Pilot Field Manual + Interactive P1/P2 Keybind Remapper."""
    fonts = assets["fonts"]
    _, bg_surf = assets["bgs"][0]
    tab = "manual"
    waiting_bind = None

    btn_tab_manual = pygame.Rect(WIDTH // 2 - 260, 88, 250, 42)
    btn_tab_keys = pygame.Rect(WIDTH // 2 + 10, 88, 250, 42)
    btn_reset = pygame.Rect(WIDTH // 2 - 260, HEIGHT - 76, 250, 44)
    btn_back = pygame.Rect(WIDTH // 2 + 10, HEIGHT - 76, 250, 44)

    while True:
        mx, my = pygame.mouse.get_pos()
        screen.blit(bg_surf, (-20, -20))
        stars.update_and_draw(screen, 0.3, 0.1)

        title = fonts["h1"].render("PILOT MANUAL & CONTROLS CONFIG", True, YELLOW)
        screen.blit(title, (WIDTH // 2 - title.get_width() // 2, 24))

        draw_button(screen, fonts, btn_tab_manual, "FIELD MANUAL (GUIDE)", CYAN, btn_tab_manual.collidepoint(mx, my), active=(tab == "manual"))
        draw_button(screen, fonts, btn_tab_keys, "P1 & P2 KEYBINDS", MAGENTA, btn_tab_keys.collidepoint(mx, my), active=(tab == "keybinds"))

        bind_rects = []
        if tab == "manual":
            for i, (sec_title, col, lines) in enumerate(MANUAL_SECTIONS):
                col_i = i % 2
                row_i = i // 2
                bx = 60 + col_i * 555
                by = 152 + row_i * 270
                box = pygame.Rect(bx, by, 525, 250)
                pygame.draw.rect(screen, PANEL_BG, box, border_radius=12)
                pygame.draw.rect(screen, col, box, width=2, border_radius=12)
                screen.blit(fonts["h2"].render(sec_title, True, col), (bx + 18, by + 14))
                for li, line in enumerate(lines):
                    screen.blit(fonts["small"].render(line, True, WHITE), (bx + 18, by + 60 + li * 34))
        else:
            info = fonts["small"].render(
                "CLICK ANY BUTTON BELOW TO REBIND KEY  |  PRESS [ESC] TO CANCEL BINDING",
                True, YELLOW if waiting_bind else WHITE,
            )
            screen.blit(info, (WIDTH // 2 - info.get_width() // 2, 146))

            for p_idx, (p_key, p_title, p_col, bx) in enumerate([
                ("p1", "PLAYER 1 CONTROLS", CYAN, 75),
                ("p2", "PLAYER 2 CONTROLS", MAGENTA, 625),
            ]):
                panel = pygame.Rect(bx, 180, 500, 515)
                pygame.draw.rect(screen, PANEL_BG, panel, border_radius=12)
                pygame.draw.rect(screen, p_col, panel, width=2, border_radius=12)
                screen.blit(fonts["h2"].render(p_title, True, p_col), (bx + 20, 194))

                for ai, (act_key, act_label) in enumerate(ACTION_LABELS):
                    ry = 246 + ai * 62
                    screen.blit(fonts["hud"].render(act_label, True, WHITE), (bx + 22, ry + 12))
                    b_rect = pygame.Rect(bx + 275, ry, 200, 44)
                    is_waiting = waiting_bind == (p_key, act_key)
                    key_name = "PRESS KEY..." if is_waiting else pygame.key.name(settings["controls"][p_key][act_key]).upper()
                    draw_button(screen, fonts, b_rect, key_name, YELLOW if is_waiting else p_col, b_rect.collidepoint(mx, my), active=is_waiting)
                    bind_rects.append((b_rect, p_key, act_key))

        if tab == "keybinds":
            draw_button(screen, fonts, btn_reset, "RESET DEFAULTS", ORANGE, btn_reset.collidepoint(mx, my))
        draw_button(screen, fonts, btn_back, "< BACK TO MENU [ESC]", GREEN, btn_back.collidepoint(mx, my))

        pygame.display.flip()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return
            if event.type == pygame.KEYDOWN:
                if waiting_bind is not None:
                    if event.key != pygame.K_ESCAPE:
                        p_k, a_k = waiting_bind
                        settings["controls"][p_k][a_k] = event.key
                        save_settings(settings)
                        sfx.play("powerup")
                    waiting_bind = None
                elif event.key == pygame.K_ESCAPE:
                    return
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if waiting_bind is not None:
                    waiting_bind = None
                    continue
                if btn_tab_manual.collidepoint(mx, my):
                    tab = "manual"
                    sfx.play("click")
                elif btn_tab_keys.collidepoint(mx, my):
                    tab = "keybinds"
                    sfx.play("click")
                elif btn_back.collidepoint(mx, my):
                    sfx.play("click")
                    return
                elif tab == "keybinds" and btn_reset.collidepoint(mx, my):
                    settings["controls"]["p1"] = dict(DEFAULT_CONTROLS["p1"])
                    settings["controls"]["p2"] = dict(DEFAULT_CONTROLS["p2"])
                    save_settings(settings)
                    sfx.play("powerup")
                elif tab == "keybinds":
                    for b_rect, p_k, a_k in bind_rects:
                        if b_rect.collidepoint(mx, my):
                            waiting_bind = (p_k, a_k)
                            sfx.play("click")
                            break
        clock.tick(60)


def stats_and_achievements_screen(screen, clock, assets, stars, db, sfx):
    fonts = assets["fonts"]
    _, bg_surf = assets["bgs"][0]
    btn_back = pygame.Rect(WIDTH // 2 - 140, HEIGHT - 72, 280, 46)

    while True:
        mx, my = pygame.mouse.get_pos()
        screen.blit(bg_surf, (-20, -20))
        stars.update_and_draw(screen, 0.25, 0.1)

        title = fonts["h1"].render("CAREER STATS & ACHIEVEMENTS", True, PURPLE)
        screen.blit(title, (WIDTH // 2 - title.get_width() // 2, 24))

        left_box = pygame.Rect(50, 96, 520, 600)
        pygame.draw.rect(screen, PANEL_BG, left_box, border_radius=12)
        pygame.draw.rect(screen, CYAN, left_box, width=2, border_radius=12)
        screen.blit(fonts["h2"].render("COMBAT RECORD", True, CYAN), (72, 112))

        stat_rows = [
            f"TOTAL MATCHES PLAYED : {db['matches']}",
            f"PLAYER 1 VICTORIES   : {db['p1_wins']}",
            f"PLAYER 2 VICTORIES   : {db['p2_wins']}",
            f"AI OPPONENT WINS     : {db['ai_wins']}",
            f"CURRENT / BEST STREAK: {db['p1_streak']} / {db['best_streak']}",
            f"HIGHEST WAVE SURVIVED: WAVE {db['best_wave']}",
            f"ASTEROIDS SHATTERED  : {db['asteroids_destroyed']}",
            f"LIFETIME DAMAGE DEALT: {db['total_damage']}",
        ]
        for idx, row in enumerate(stat_rows):
            screen.blit(fonts["hud"].render(row, True, WHITE), (74, 162 + idx * 34))

        screen.blit(fonts["h2"].render("TOP SHIPS (BY WINS)", True, YELLOW), (74, 462))
        top_ships = sorted(db.get("ship_wins", {}).items(), key=lambda x: x[1], reverse=True)[:5]
        if not top_ships:
            screen.blit(fonts["small"].render("No ship wins recorded yet. Launch a battle!", True, GRAY), (74, 512))
        else:
            for idx, (sname, wins) in enumerate(top_ships):
                screen.blit(fonts["hud"].render(f"{idx + 1}. {sname:<22} {wins} WINS", True, GREEN), (74, 506 + idx * 32))

        right_box = pygame.Rect(600, 96, 550, 600)
        pygame.draw.rect(screen, PANEL_BG, right_box, border_radius=12)
        pygame.draw.rect(screen, YELLOW, right_box, width=2, border_radius=12)
        unlocked_set = set(db.get("achievements", []))
        screen.blit(fonts["h2"].render(f"ACHIEVEMENTS ({len(unlocked_set)}/{len(ACHIEVEMENTS)})", True, YELLOW), (622, 112))

        for idx, (aid, info) in enumerate(ACHIEVEMENTS.items()):
            ry = 162 + idx * 74
            is_un = aid in unlocked_set
            card = pygame.Rect(620, ry, 510, 62)
            pygame.draw.rect(screen, (20, 30, 52) if is_un else (12, 14, 24), card, border_radius=8)
            pygame.draw.rect(screen, info["color"] if is_un else DARK_GRAY, card, width=2 if is_un else 1, border_radius=8)
            tag = "[UNLOCKED]" if is_un else "[LOCKED]"
            screen.blit(fonts["hud"].render(f"{info['title']}  {tag}", True, info["color"] if is_un else GRAY), (636, ry + 10))
            screen.blit(fonts["tiny"].render(info["desc"], True, WHITE if is_un else GRAY), (636, ry + 36))

        draw_button(screen, fonts, btn_back, "< BACK [ESC]", GREEN, btn_back.collidepoint(mx, my))
        pygame.display.flip()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                return
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and btn_back.collidepoint(mx, my):
                sfx.play("click")
                return
        clock.tick(60)


def settings_screen(screen, clock, assets, stars, settings, sfx, fx, apply_display_cb):
    fonts = assets["fonts"]
    _, bg_surf = assets["bgs"][0]

    btn_fs = pygame.Rect(WIDTH // 2 - 200, 190, 400, 48)
    btn_mute = pygame.Rect(WIDTH // 2 - 200, 252, 400, 48)
    btn_vol_down = pygame.Rect(WIDTH // 2 - 200, 314, 110, 48)
    btn_vol_up = pygame.Rect(WIDTH // 2 + 90, 314, 110, 48)
    btn_haz = pygame.Rect(WIDTH // 2 - 200, 376, 400, 48)
    btn_part = pygame.Rect(WIDTH // 2 - 200, 438, 400, 48)
    btn_fps = pygame.Rect(WIDTH // 2 - 200, 500, 400, 48)
    btn_back = pygame.Rect(WIDTH // 2 - 150, 590, 300, 50)

    while True:
        mx, my = pygame.mouse.get_pos()
        screen.blit(bg_surf, (-20, -20))
        stars.update_and_draw(screen, 0.25, 0.1)

        title = fonts["h1"].render("SYSTEM SETTINGS", True, WHITE)
        screen.blit(title, (WIDTH // 2 - title.get_width() // 2, 95))

        draw_button(screen, fonts, btn_fs, f"DISPLAY: {'FULLSCREEN' if settings['fullscreen'] else 'WINDOWED'} [F11]", CYAN, btn_fs.collidepoint(mx, my))
        draw_button(screen, fonts, btn_mute, f"AUDIO: {'MUTED' if settings['muted'] else 'ENABLED'} [M]", YELLOW, btn_mute.collidepoint(mx, my))
        draw_button(screen, fonts, btn_vol_down, "- VOL", WHITE, btn_vol_down.collidepoint(mx, my))
        draw_button(screen, fonts, btn_vol_up, "+ VOL", WHITE, btn_vol_up.collidepoint(mx, my))
        vol_txt = fonts["ui_bold"].render(f"SFX VOL: {int(settings['sfx_volume'] * 100)}%", True, GREEN)
        screen.blit(vol_txt, (WIDTH // 2 - vol_txt.get_width() // 2, 328))

        draw_button(screen, fonts, btn_haz, f"ARENA HAZARDS: {'ON' if settings['arena_events'] else 'OFF'}", PURPLE, btn_haz.collidepoint(mx, my))
        draw_button(screen, fonts, btn_part, f"PARTICLES: {settings['particles']}", ORANGE, btn_part.collidepoint(mx, my))
        draw_button(screen, fonts, btn_fps, f"SHOW FPS COUNTER: {'ON' if settings['show_fps'] else 'OFF'}", WHITE, btn_fps.collidepoint(mx, my))
        draw_button(screen, fonts, btn_back, "< SAVE & BACK [ESC]", GREEN, btn_back.collidepoint(mx, my))

        pygame.display.flip()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return screen
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return screen
                elif event.key == pygame.K_F11:
                    settings["fullscreen"] = not settings["fullscreen"]
                    screen = apply_display_cb(settings["fullscreen"])
                    save_settings(settings)
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if btn_fs.collidepoint(mx, my):
                    settings["fullscreen"] = not settings["fullscreen"]
                    screen = apply_display_cb(settings["fullscreen"])
                elif btn_mute.collidepoint(mx, my):
                    settings["muted"] = not settings["muted"]
                    sfx.muted = settings["muted"]
                elif btn_vol_down.collidepoint(mx, my):
                    settings["sfx_volume"] = max(0.0, round(settings["sfx_volume"] - 0.1, 2))
                    sfx.set_volume(settings["sfx_volume"])
                elif btn_vol_up.collidepoint(mx, my):
                    settings["sfx_volume"] = min(1.0, round(settings["sfx_volume"] + 0.1, 2))
                    sfx.set_volume(settings["sfx_volume"])
                elif btn_haz.collidepoint(mx, my):
                    settings["arena_events"] = not settings["arena_events"]
                elif btn_part.collidepoint(mx, my):
                    settings["particles"] = "LOW" if settings["particles"] == "HIGH" else "HIGH"
                    fx.quality = settings["particles"]
                elif btn_fps.collidepoint(mx, my):
                    settings["show_fps"] = not settings["show_fps"]
                elif btn_back.collidepoint(mx, my):
                    save_settings(settings)
                    sfx.play("click")
                    return screen
                save_settings(settings)
                sfx.play("click")
        clock.tick(60)


def pause_overlay(screen, clock, fonts, world_snapshot, sfx, settings):
    btn_resume = pygame.Rect(WIDTH // 2 - 155, 290, 310, 50)
    btn_restart = pygame.Rect(WIDTH // 2 - 155, 354, 310, 50)
    btn_hangar = pygame.Rect(WIDTH // 2 - 155, 418, 310, 50)
    btn_menu = pygame.Rect(WIDTH // 2 - 155, 482, 310, 50)

    dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dim.fill((4, 8, 18, 178))

    while True:
        mx, my = pygame.mouse.get_pos()
        screen.blit(world_snapshot, (0, 0))
        screen.blit(dim, (0, 0))

        t = fonts["title"].render("SYSTEM PAUSED", True, YELLOW)
        screen.blit(t, (WIDTH // 2 - t.get_width() // 2, 195))

        draw_button(screen, fonts, btn_resume, "RESUME BATTLE [ESC]", GREEN, btn_resume.collidepoint(mx, my))
        draw_button(screen, fonts, btn_restart, "RESTART MATCH", CYAN, btn_restart.collidepoint(mx, my))
        draw_button(screen, fonts, btn_hangar, "BACK TO HANGAR", YELLOW, btn_hangar.collidepoint(mx, my))
        draw_button(screen, fonts, btn_menu, "MAIN MENU", RED, btn_menu.collidepoint(mx, my))

        pygame.display.flip()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return "quit"
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return "resume"
                elif event.key == pygame.K_m:
                    settings["muted"] = not settings["muted"]
                    sfx.muted = settings["muted"]
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if btn_resume.collidepoint(mx, my):
                    return "resume"
                elif btn_restart.collidepoint(mx, my):
                    return "restart"
                elif btn_hangar.collidepoint(mx, my):
                    return "hangar"
                elif btn_menu.collidepoint(mx, my):
                    return "menu"
        clock.tick(60)


def match_summary_screen(screen, clock, fonts, winner_label, winner_col, lines, bg_surf, db, sfx):
    btn_rematch = pygame.Rect(WIDTH // 2 - 280, 520, 260, 54)
    btn_hangar = pygame.Rect(WIDTH // 2 + 20, 520, 260, 54)
    dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dim.fill((4, 8, 18, 185))

    while True:
        mx, my = pygame.mouse.get_pos()
        screen.blit(bg_surf, (-20, -20))
        screen.blit(dim, (0, 0))

        w_surf = fonts["title"].render(winner_label, True, winner_col)
        screen.blit(w_surf, (WIDTH // 2 - w_surf.get_width() // 2, 125))

        card = pygame.Rect(WIDTH // 2 - 350, 225, 700, 240)
        pygame.draw.rect(screen, PANEL_BG, card, border_radius=14)
        pygame.draw.rect(screen, winner_col, card, width=2, border_radius=14)

        for idx, (txt_str, col) in enumerate(lines):
            s = fonts["ui_bold"].render(txt_str, True, col)
            screen.blit(s, (WIDTH // 2 - s.get_width() // 2, 260 + idx * 45))

        draw_button(screen, fonts, btn_rematch, "INSTANT REMATCH [R]", GREEN, btn_rematch.collidepoint(mx, my))
        draw_button(screen, fonts, btn_hangar, "HANGAR / MODE [S]", YELLOW, btn_hangar.collidepoint(mx, my))
        esc_t = fonts["small"].render("PRESS [ESC] FOR MAIN MENU", True, GRAY)
        screen.blit(esc_t, (WIDTH // 2 - esc_t.get_width() // 2, 610))

        pygame.display.flip()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return "quit"
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_r:
                    sfx.play("click")
                    return "rematch"
                elif event.key == pygame.K_s:
                    sfx.play("click")
                    return "hangar"
                elif event.key == pygame.K_ESCAPE:
                    return "menu"
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if btn_rematch.collidepoint(mx, my):
                    sfx.play("click")
                    return "rematch"
                elif btn_hangar.collidepoint(mx, my):
                    sfx.play("click")
                    return "hangar"
        clock.tick(60)
