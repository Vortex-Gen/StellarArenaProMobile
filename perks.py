import math
import random
import pygame
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, YELLOW, GREEN, ORANGE, RED, WHITE, GRAY, GOLD
from lifecycle import QUIT_TOKEN
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, UITapTracker, hit_tap

PERK_POOL = [
    {"id": "split_shot", "title": "SPLIT BARREL", "tag": "WEAPON", "desc": "Fires an extra angled plasma bolt.", "color": CYAN},
    {"id": "vampiric", "title": "VAMPIRIC HULL", "tag": "SURVIVAL", "desc": "+14 Hull HP on every enemy kill.", "color": GREEN},
    {"id": "crit_core", "title": "CRITICAL MATRIX", "tag": "OFFENSE", "desc": "+22% chance for 2.0x CRIT hits.", "color": YELLOW},
    {"id": "rapid_core", "title": "OVERCLOCK COILS", "tag": "FIRE RATE", "desc": "+18% primary weapon fire rate.", "color": ORANGE},
    {"id": "shield_siphon", "title": "AEGIS SIPHON", "tag": "DEFENSE", "desc": "+3 Shield energy on direct hits.", "color": CYAN},
    {"id": "missile_rack", "title": "SALVO RACK", "tag": "ORDNANCE", "desc": "+2 Max Missiles & +2 instant ammo.", "color": RED},
    {"id": "hull_plating", "title": "TITANIUM ARMOR", "tag": "ARMOR", "desc": "+30 Max Hull HP & +30 instant heal.", "color": GREEN},
    {"id": "overdrive_boost", "title": "SOLAR CAPACITOR", "tag": "ULTIMATE", "desc": "Charges Ultimate gauge +40% faster.", "color": GOLD},
]

SYNERGY_DEFS = {
    "storm_reactor": {"title": "CHAIN STORM", "reqs": ("crit_core", "rapid_core"), "chip": "lightning", "col": CYAN, "desc": "SYNERGY: Hits chain Arc Lightning!"},
    "blood_nova": {"title": "BLOOD NOVA", "reqs": ("vampiric", "hull_plating"), "chip": "vampire", "col": GREEN, "desc": "SYNERGY: Kills heal Shield & Hull!"},
    "hellfire": {"title": "HELLFIRE SALVO", "reqs": ("missile_rack", "split_shot"), "chip": "double_msl", "col": ORANGE, "desc": "SYNERGY: Bonus auto seeker rockets!"},
    "solar_aegis": {"title": "SOLAR AEGIS", "reqs": ("overdrive_boost", "shield_siphon"), "chip": "overclock", "col": GOLD, "desc": "SYNERGY: +25 Max Shield & Regen!"},
}


def pick_random_perks(count=3):
    return random.sample(PERK_POOL, min(count, len(PERK_POOL)))


def get_ship_synergies(ship, extra_perk_id=None):
    perks = set((getattr(ship, "perks", None) or {}).keys())
    if extra_perk_id: perks.add(extra_perk_id)
    chips = set(getattr(ship, "chips", ()))
    out = []
    for sid, sd in SYNERGY_DEFS.items():
        r1, r2 = sd["reqs"]
        if (r1 in perks and r2 in perks) or (sd["chip"] in chips and (r1 in perks or r2 in perks)):
            out.append(sid)
    return out


def apply_perk_to_ship(ship, perk_id):
    perks = getattr(ship, "perks", None)
    if perks is None: ship.perks = {}; perks = ship.perks
    perks[perk_id] = perks.get(perk_id, 0) + 1
    if perk_id == "hull_plating":
        ship.max_hp += 30.0; ship.health = min(ship.max_hp, ship.health + 30.0)
    elif perk_id == "missile_rack":
        ship.max_missiles += 2; ship.missiles = min(ship.max_missiles, ship.missiles + 2)
    syns = getattr(ship, "synergies", None)
    if syns is None: ship.synergies = set(); syns = ship.synergies
    for sid in get_ship_synergies(ship):
        if sid not in syns:
            syns.add(sid)
            if sid == "storm_reactor": ship.chips.add("lightning")
            elif sid == "blood_nova": ship.chips.add("vampire")
            elif sid == "solar_aegis":
                ship.max_shield += 25.0; ship.shield = min(ship.max_shield, ship.shield + 25.0)


def perk_draft_overlay(screen, canvas, viewport, clock, fonts, sfx, players):
    choices = pick_random_perks(3)
    snapshot = canvas.copy()
    dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA); dim.fill((4, 6, 14, 200)); snapshot.blit(dim, (0, 0))
    cards = [pygame.Rect(102 + i * 364, HEIGHT // 2 - 145, 336, 330) for i in range(len(choices))]
    p1 = players[0] if players else None
    p1_perks = getattr(p1, "perks", {}) if p1 else {}
    cur_syns = set(getattr(p1, "synergies", ())) if p1 else set()
    pygame.event.clear()
    pulse, tracker = 0.0, UITapTracker()

    while True:
        pulse += 0.08
        canvas.blit(snapshot, (0, 0))
        ppos = tracker.pressed_pos()
        hdr = fonts["h1"].render("TACTICAL OVERDRIVE MODULE", True, GOLD)
        sub = fonts["hud"].render("SELECT ONE UPGRADE  |  COMBINE MODS FOR SYNERGIES!", True, CYAN)
        canvas.blit(hdr, (WIDTH // 2 - hdr.get_width() // 2, 46))
        canvas.blit(sub, (WIDTH // 2 - sub.get_width() // 2, 96))

        for idx, (r, perk) in enumerate(zip(cards, choices)):
            col = perk["color"]
            new_syns = [s for s in get_ship_synergies(p1, perk["id"]) if s not in cur_syns] if p1 else []
            pygame.draw.rect(canvas, PANEL_BG, r, border_radius=14)
            pygame.draw.rect(canvas, GOLD if new_syns else col, r, width=3 if new_syns else 2, border_radius=14)
            tt = fit_surf(f"{perk['tag']}  |  LV.{p1_perks.get(perk['id'], 0) + 1}", fonts["tiny"], col, r.width - 28)
            canvas.blit(tt, (r.centerx - tt.get_width() // 2, r.y + 18))
            rad = 24 + int(math.sin(pulse + idx) * 2)
            pygame.draw.circle(canvas, (18, 28, 50), (r.centerx, r.y + 84), rad + 6)
            pygame.draw.circle(canvas, GOLD if new_syns else col, (r.centerx, r.y + 84), rad + 6, 2)
            ts = fit_surf(perk["title"], fonts["h2"], WHITE, r.width - 28)
            canvas.blit(ts, (r.centerx - ts.get_width() // 2, r.y + 134))
            dy = r.y + 174
            for ln in wrap_text(perk["desc"], fonts["small"], r.width - 36, 2):
                ls = fit_surf(ln, fonts["small"], GRAY, r.width - 36)
                canvas.blit(ls, (r.centerx - ls.get_width() // 2, dy)); dy += 22
            if new_syns:
                sd = SYNERGY_DEFS[new_syns[0]]
                sb = fit_surf(f"+ UNLOCKS: {sd['title']}!", fonts["tiny"], GOLD, r.width - 24)
                canvas.blit(sb, (r.centerx - sb.get_width() // 2, r.bottom - 84))
            btn_r = pygame.Rect(r.x + 30, r.bottom - 56, r.width - 60, 42)
            draw_aaa_btn(canvas, btn_r, "EQUIP MODULE", fonts["small"], GOLD if new_syns else col, pressed=bool(ppos and r.collidepoint(*ppos)))

        viewport.present(screen, canvas)
        quit_req, _, tap = tracker.process(viewport, sfx)
        if quit_req: return QUIT_TOKEN
        if tap:
            for i, r in enumerate(cards):
                if hit_tap(r, tap, slop=4):
                    for p in players:
                        if p and (p.health > 0 or getattr(p, "downed_timer", 0) > 0): apply_perk_to_ship(p, choices[i]["id"])
                    sfx.play("upgrade"); return choices[i]
        clock.tick(60)
