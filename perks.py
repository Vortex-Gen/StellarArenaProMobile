from lifecycle import handle_common_event, QUIT_TOKEN
import math
import random
import pygame
from config import (
    WIDTH, HEIGHT, PANEL_BG, CYAN, YELLOW, GREEN,
    MAGENTA, ORANGE, RED, WHITE, GRAY, GOLD,
)

PERK_POOL = [
    {
        "id": "split_shot",
        "title": "SPLIT BARREL",
        "tag": "WEAPON MOD",
        "desc": "Fires an extra angled plasma bolt with every shot.",
        "color": CYAN,
    },
    {
        "id": "vampiric",
        "title": "VAMPIRIC HULL",
        "tag": "SURVIVAL",
        "desc": "Absorb +14 Hull HP every time you destroy an enemy.",
        "color": GREEN,
    },
    {
        "id": "crit_core",
        "title": "CRITICAL MATRIX",
        "tag": "OFFENSE",
        "desc": "+22% chance to deal 2.0x CRITICAL hit damage.",
        "color": YELLOW,
    },
    {
        "id": "rapid_core",
        "title": "OVERCLOCK COILS",
        "tag": "FIRE RATE",
        "desc": "Boosts primary weapon fire rate by +18%.",
        "color": ORANGE,
    },
    {
        "id": "shield_siphon",
        "title": "AEGIS SIPHON",
        "tag": "DEFENSE",
        "desc": "Regenerate +3 Shield energy on direct weapon hits.",
        "color": CYAN,
    },
    {
        "id": "missile_rack",
        "title": "SALVO RACK",
        "tag": "ORDNANCE",
        "desc": "+2 Max Missile capacity and +2 instant missiles.",
        "color": RED,
    },
    {
        "id": "hull_plating",
        "title": "TITANIUM PLATING",
        "tag": "ARMOR",
        "desc": "Increases Max Hull HP by +30 and repairs +30 HP.",
        "color": GREEN,
    },
    {
        "id": "overdrive_boost",
        "title": "SOLAR CAPACITOR",
        "tag": "OVERDRIVE",
        "desc": "Charges Hyper-Overdrive gauge +45% faster.",
        "color": GOLD,
    },
]


def pick_random_perks(count=3):
    return random.sample(PERK_POOL, min(count, len(PERK_POOL)))


def apply_perk_to_ship(ship, perk_id):
    perks = getattr(ship, "perks", None)
    if perks is None:
        ship.perks = {}
        perks = ship.perks
    perks[perk_id] = perks.get(perk_id, 0) + 1

    if perk_id == "hull_plating":
        ship.max_hp += 30.0
        ship.health = min(ship.max_hp, ship.health + 30.0)
    elif perk_id == "missile_rack":
        ship.max_missiles += 2
        ship.missiles = min(ship.max_missiles, ship.missiles + 2)


def _draw_perk_emblem(surface, cx, cy, perk_id, color, pulse):
    r = 26 + int(math.sin(pulse) * 2)
    pygame.draw.circle(surface, (18, 28, 50), (cx, cy), r + 6)
    pygame.draw.circle(surface, color, (cx, cy), r + 6, 2)
    if perk_id in ("split_shot", "rapid_core"):
        pygame.draw.polygon(surface, color, [(cx, cy - 16), (cx - 12, cy + 12), (cx, cy + 6), (cx + 12, cy + 12)])
    elif perk_id in ("vampiric", "hull_plating"):
        pygame.draw.rect(surface, color, (cx - 5, cy - 14, 10, 28), border_radius=2)
        pygame.draw.rect(surface, color, (cx - 14, cy - 5, 28, 10), border_radius=2)
    elif perk_id == "shield_siphon":
        pygame.draw.circle(surface, color, (cx, cy), 15, 3)
        pygame.draw.circle(surface, WHITE, (cx, cy), 6)
    elif perk_id == "missile_rack":
        pygame.draw.polygon(surface, color, [(cx + 14, cy - 14), (cx - 12, cy + 4), (cx - 4, cy + 12)])
    else:
        pts = []
        for i in range(8):
            ang = i * (math.pi / 4.0)
            rad = 16 if i % 2 == 0 else 7
            pts.append((int(cx + math.cos(ang) * rad), int(cy + math.sin(ang) * rad)))
        pygame.draw.polygon(surface, color, pts)


def perk_draft_overlay(screen, canvas, viewport, clock, fonts, sfx, players):
    choices = pick_random_perks(3)
    snapshot = canvas.copy()
    dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dim.fill((4, 6, 14, 200))
    snapshot.blit(dim, (0, 0))

    cw, ch, gap = 336, 330, 28
    sx = (WIDTH - (3 * cw + 2 * gap)) // 2
    cy_top = HEIGHT // 2 - 145
    cards = [pygame.Rect(sx + i * (cw + gap), cy_top, cw, ch) for i in range(len(choices))]

    p1_perks = getattr(players[0], "perks", {}) if players else {}
    pulse = 0.0
    hovered = -1

    while True:
        pulse += 0.08
        canvas.blit(snapshot, (0, 0))

        hdr = fonts["h1"].render("TACTICAL OVERDRIVE UPGRADE", True, GOLD)
        sub = fonts["hud"].render("SELECT ONE COMBAT MODULE FOR YOUR SQUADRON", True, CYAN)
        canvas.blit(hdr, (WIDTH // 2 - hdr.get_width() // 2, 46))
        canvas.blit(sub, (WIDTH // 2 - sub.get_width() // 2, 96))

        for idx, (rect, perk) in enumerate(zip(cards, choices)):
            col = perk["color"]
            is_hov = (idx == hovered)
            draw_r = rect.inflate(6, 6) if is_hov else rect
            pygame.draw.rect(canvas, (20, 30, 54) if is_hov else PANEL_BG, draw_r, border_radius=14)
            pygame.draw.rect(canvas, WHITE if is_hov else col, draw_r, width=3 if is_hov else 2, border_radius=14)

            lvl = p1_perks.get(perk["id"], 0)
            tag_txt = f"{perk['tag']}  |  LV.{lvl + 1}"
            tt = fonts["tiny"].render(tag_txt, True, col)
            canvas.blit(tt, (draw_r.centerx - tt.get_width() // 2, draw_r.y + 18))

            _draw_perk_emblem(canvas, draw_r.centerx, draw_r.y + 94, perk["id"], col, pulse + idx)

            title_s = fonts["h2"].render(perk["title"], True, WHITE)
            canvas.blit(title_s, (draw_r.centerx - title_s.get_width() // 2, draw_r.y + 148))

            words = perk["desc"].split()
            line, ly = "", draw_r.y + 190
            for w in words:
                if len(line + w) > 28:
                    ls = fonts["small"].render(line.strip(), True, GRAY)
                    canvas.blit(ls, (draw_r.centerx - ls.get_width() // 2, ly))
                    ly += 22
                    line = w + " "
                else:
                    line += w + " "
            if line:
                ls = fonts["small"].render(line.strip(), True, GRAY)
                canvas.blit(ls, (draw_r.centerx - ls.get_width() // 2, ly))

            btn_r = pygame.Rect(draw_r.x + 36, draw_r.bottom - 54, draw_r.width - 72, 38)
            pygame.draw.rect(canvas, (28, 44, 76), btn_r, border_radius=8)
            pygame.draw.rect(canvas, col, btn_r, width=2, border_radius=8)
            bt = fonts["small"].render("EQUIP MODULE", True, WHITE)
            canvas.blit(bt, (btn_r.centerx - bt.get_width() // 2, btn_r.centery - bt.get_height() // 2))

        viewport.present(screen, canvas)
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport):
                return QUIT_TOKEN
            if False:
                chosen = choices[0]
                for p in players:
                    if p and p.health > 0:
                        apply_perk_to_ship(p, chosen["id"])
                return chosen
            if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                idx = ev.key - pygame.K_1
                chosen = choices[idx]
                for p in players:
                    if p and p.health > 0:
                        apply_perk_to_ship(p, chosen["id"])
                sfx.play("upgrade")
                return chosen
            if ev.type == pygame.FINGERDOWN:
                lx, ly = viewport.norm_to_logical(ev.x, ev.y)
                for i, r in enumerate(cards):
                    if r.collidepoint(lx, ly):
                        hovered = i
            elif ev.type == pygame.FINGERUP:
                lx, ly = viewport.norm_to_logical(ev.x, ev.y)
                for i, r in enumerate(cards):
                    if r.collidepoint(lx, ly):
                        chosen = choices[i]
                        for p in players:
                            if p and p.health > 0:
                                apply_perk_to_ship(p, chosen["id"])
                        sfx.play("upgrade")
                        return chosen
                hovered = -1
            elif ev.type == pygame.MOUSEMOTION and not getattr(ev, "touch", False):
                lx, ly = viewport.screen_to_logical(*ev.pos)
                hovered = next((i for i, r in enumerate(cards) if r.collidepoint(lx, ly)), -1)
            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                lx, ly = viewport.screen_to_logical(*ev.pos)
                for i, r in enumerate(cards):
                    if r.collidepoint(lx, ly):
                        chosen = choices[i]
                        for p in players:
                            if p and p.health > 0:
                                apply_perk_to_ship(p, chosen["id"])
                        sfx.play("upgrade")
                        return chosen

        clock.tick(60)
