import math, random, pygame
from assets_loader import LRUDict
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, YELLOW, GREEN, ORANGE, RED, WHITE, GRAY, GOLD
from lifecycle import QUIT_TOKEN
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, draw_glass_card, draw_ribbon_banner, UITapTracker, hit_tap

_VEC_ICON_CACHE = LRUDict(128)


def get_vector_icon(icon_id, size=56, accent=CYAN):
    sz = max(16, int(size))
    col = tuple(accent[:3])
    ck = (str(icon_id), sz, col)
    hit = _VEC_ICON_CACHE.get_hit(ck)
    if hit is not None:
        return hit
    s = pygame.Surface((sz, sz), pygame.SRCALPHA)
    cx, cy = sz // 2, sz // 2
    r = max(6, int(sz * 0.42))
    hex_pts = [(int(cx + math.cos(i * math.pi / 3.0) * r), int(cy + math.sin(i * math.pi / 3.0) * r)) for i in range(6)]
    pygame.draw.polygon(s, (12, 20, 38, 225), hex_pts)
    pygame.draw.polygon(s, (*col, 210), hex_pts, 1)
    k = str(icon_id).lower()
    u = max(4, int(sz * 0.25))
    if k in ("split_shot", "rapid", "twin"):
        pygame.draw.polygon(s, col, [(cx - u, cy + u), (cx - u // 3, cy - u), (cx, cy - u // 3)])
        pygame.draw.polygon(s, col, [(cx + u, cy + u), (cx + u // 3, cy - u), (cx, cy - u // 3)])
        pygame.draw.line(s, WHITE, (cx, cy + u), (cx, cy - u - 2), 2)
    elif k in ("vampiric", "vampire"):
        pygame.draw.polygon(s, col, [(cx, cy - u - 1), (cx + u, cy - 2), (cx, cy + u + 2), (cx - u, cy - 2)])
        pygame.draw.line(s, WHITE, (cx - u // 2, cy - 2), (cx + u // 2, cy - 2), 2)
        pygame.draw.line(s, WHITE, (cx, cy - u // 2), (cx, cy + u // 2), 2)
    elif k in ("crit_core", "ricochet", "crit"):
        pygame.draw.polygon(s, col, [(cx, cy - u), (cx + u, cy), (cx, cy + u), (cx - u, cy)], 2)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            pygame.draw.line(s, WHITE, (cx + dx * (u // 2), cy + dy * (u // 2)), (cx + dx * (u + 3), cy + dy * (u + 3)), 2)
    elif k in ("rapid_core", "overclock", "cd", "speed"):
        for off in (-u // 2, 1, u // 2 + 2):
            pygame.draw.lines(s, WHITE if off == 1 else col, False, [(cx - u + 2, cy + off + 3), (cx, cy + off - 4), (cx + u - 2, cy + off + 3)], 2)
    elif k in ("shield_siphon", "shield", "phoenix"):
        sh_pts = [(cx, cy - u - 2), (cx + u, cy - u // 2), (cx + u - 2, cy + u // 2), (cx, cy + u + 2), (cx - u + 2, cy + u // 2), (cx - u, cy - u // 2)]
        pygame.draw.polygon(s, (*col, 85), sh_pts)
        pygame.draw.polygon(s, WHITE, sh_pts, 2)
        pygame.draw.polygon(s, col, [(cx, cy - u // 2), (cx + u // 2, cy), (cx, cy + u // 2), (cx - u // 2, cy)])
    elif k in ("missile_rack", "double_msl", "missile"):
        for sx in (-u // 2, u // 2):
            pygame.draw.polygon(s, WHITE, [(cx + sx, cy - u - 1), (cx + sx + 4, cy + 2), (cx + sx - 4, cy + 2)])
            pygame.draw.polygon(s, col, [(cx + sx - 5, cy + u), (cx + sx + 5, cy + u), (cx + sx, cy + 1)])
    elif k in ("hull_plating", "hp", "thorns"):
        ap = [(cx - u, cy - u // 2), (cx, cy - u - 1), (cx + u, cy - u // 2), (cx + u, cy + u // 2), (cx, cy + u + 1), (cx - u, cy + u // 2)]
        pygame.draw.polygon(s, col, ap, 2)
        pygame.draw.line(s, WHITE, (cx - u + 3, cy), (cx + u - 3, cy), 2)
        pygame.draw.line(s, WHITE, (cx, cy - u + 3), (cx, cy + u - 3), 2)
    elif k in ("overdrive_boost", "lightning", "sfx_volume", "bgm_volume"):
        pts = [(cx + 2, cy - u - 2), (cx - u // 2 - 2, cy + 1), (cx + 1, cy + 1), (cx - 2, cy + u + 2), (cx + u // 2 + 2, cy - 1), (cx - 1, cy - 1)]
        pygame.draw.polygon(s, WHITE, pts)
        pygame.draw.polygon(s, col, pts, 1)
    elif k in ("magnet_pro", "hud_scale", "hud_opacity"):
        pygame.draw.lines(s, col, False, [(cx - u + 2, cy - u // 2), (cx - u + 2, cy + u // 2), (cx + u - 2, cy + u // 2), (cx + u - 2, cy - u // 2)], 3)
        pygame.draw.line(s, WHITE, (cx - u + 2, cy - u + 2), (cx - u + 2, cy - u // 2), 2)
        pygame.draw.line(s, WHITE, (cx + u - 2, cy - u + 2), (cx + u - 2, cy - u // 2), 2)
    else:
        pygame.draw.polygon(s, WHITE, [(cx, cy - u), (cx + u // 2, cy - u // 2), (cx + u, cy), (cx + u // 2, cy + u // 2), (cx, cy + u), (cx - u // 2, cy + u // 2), (cx - u, cy), (cx - u // 2, cy - u // 2)], 2)
        pygame.draw.polygon(s, col, [(cx, cy - u // 2), (cx + u // 2, cy), (cx, cy + u // 2), (cx - u // 2, cy)])
    if pygame.display.get_surface() is not None:
        s = s.convert_alpha()
    _VEC_ICON_CACHE[ck] = s
    return s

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

def pick_random_perks(count=3): return random.sample(PERK_POOL, min(count, len(PERK_POOL)))

def get_ship_synergies(ship, extra_perk_id=None):
    perks = set((getattr(ship, "perks", None) or {}).keys())
    if extra_perk_id: perks.add(extra_perk_id)
    chips = set(getattr(ship, "chips", ()))
    return [sid for sid, sd in SYNERGY_DEFS.items() if (sd["reqs"][0] in perks and sd["reqs"][1] in perks) or (sd["chip"] in chips and (sd["reqs"][0] in perks or sd["reqs"][1] in perks))]

def apply_perk_to_ship(ship, perk_id):
    perks = getattr(ship, "perks", None)
    if perks is None: ship.perks = {}; perks = ship.perks
    perks[perk_id] = perks.get(perk_id, 0) + 1
    if perk_id == "hull_plating": ship.max_hp += 30.0; ship.health = min(ship.max_hp, ship.health + 30.0)
    elif perk_id == "missile_rack": ship.max_missiles += 2; ship.missiles = min(ship.max_missiles, ship.missiles + 2)
    syns = getattr(ship, "synergies", None)
    if syns is None: ship.synergies = set(); syns = ship.synergies
    for sid in get_ship_synergies(ship):
        if sid not in syns:
            syns.add(sid)
            if sid == "storm_reactor": ship.chips.add("lightning")
            elif sid == "blood_nova": ship.chips.add("vampire")
            elif sid == "solar_aegis": ship.max_shield += 25.0; ship.shield = min(ship.max_shield, ship.shield + 25.0)

def perk_draft_overlay(screen, canvas, viewport, clock, fonts, sfx, players):
    choices = pick_random_perks(3)
    snapshot = canvas.copy(); dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA); dim.fill((4, 6, 14, 205)); snapshot.blit(dim, (0, 0))
    cards = [pygame.Rect(102 + i * 364, HEIGHT // 2 - 145, 336, 330) for i in range(len(choices))]
    p1 = players[0] if players else None; p1_perks = getattr(p1, "perks", {}) if p1 else {}
    cur_syns = set(getattr(p1, "synergies", ())) if p1 else set()
    pygame.event.clear(); pulse, tracker = 0.0, UITapTracker()

    while True:
        pulse += 0.08; canvas.blit(snapshot, (0, 0)); ppos = tracker.pressed_pos()
        draw_ribbon_banner(canvas, WIDTH // 2, 58, 540, 52, "TACTICAL OVERDRIVE MODULE", fonts["h1"], GOLD)
        sub = fonts["hud"].render("SELECT ONE UPGRADE  |  COMBINE MODS FOR SYNERGIES!", True, CYAN); canvas.blit(sub, (WIDTH // 2 - sub.get_width() // 2, 98))
        for idx, (r, perk) in enumerate(zip(cards, choices)):
            col = perk["color"]; new_syns = [s for s in get_ship_synergies(p1, perk["id"]) if s not in cur_syns] if p1 else []
            draw_glass_card(canvas, r, GOLD if new_syns else col, True, 16, 224)
            tt = fit_surf(f"{perk['tag']}  |  LV.{p1_perks.get(perk['id'], 0) + 1}", fonts["tiny"], col, r.width - 28); canvas.blit(tt, (r.centerx - tt.get_width() // 2, r.y + 18))
            ic_v = get_vector_icon(perk["id"], 64, GOLD if new_syns else col)
            canvas.blit(ic_v, ic_v.get_rect(center=(r.centerx, int(r.y + 84 + math.sin(pulse + idx) * 2))).topleft)
            ts = fit_surf(perk["title"], fonts["h2"], WHITE, r.width - 28); canvas.blit(ts, (r.centerx - ts.get_width() // 2, r.y + 134))
            dy = r.y + 174
            for ln in wrap_text(perk["desc"], fonts["small"], r.width - 36, 2):
                ls = fit_surf(ln, fonts["small"], GRAY, r.width - 36); canvas.blit(ls, (r.centerx - ls.get_width() // 2, dy)); dy += 22
            if new_syns:
                sb = fit_surf(f"+ UNLOCKS: {SYNERGY_DEFS[new_syns[0]]['title']}!", fonts["tiny"], GOLD, r.width - 24)
                canvas.blit(sb, (r.centerx - sb.get_width() // 2, r.bottom - 84))
            draw_aaa_btn(canvas, pygame.Rect(r.x + 30, r.bottom - 56, r.width - 60, 42), "EQUIP MODULE", fonts["small"], GOLD if new_syns else col, (18, 44, 48), pressed=bool(ppos and r.collidepoint(*ppos)))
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
