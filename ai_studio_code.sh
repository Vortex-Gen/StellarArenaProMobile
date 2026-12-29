#!/usr/bin/env bash
set -euo pipefail

if [[ ! -f "main.py" || ! -f "config.py" ]]; then
  echo "[ERROR] Run this script from the repository root (main.py and config.py missing)."
  exit 1
fi

if compgen -G ".backups/deep_upgrade_p2b_*" >/dev/null 2>&1; then
  echo "[WARN] Prior P2B backup found in .backups/. Creating fresh snapshot; earlier backup preserves pre-P2B state."
fi

TS="$(date +%Y%m%d_%H%M%S)"
BKP_DIR=".backups/deep_upgrade_p2b_${TS}"
mkdir -p "$BKP_DIR"

TARGETS=(
  "entities.py"
  "ui_kit.py"
  "progression.py"
  "shop_ui.py"
  "net_lan.py"
  "net_online.py"
  "ui_lan_lobby.py"
  "ui_world_online.py"
)

for f in "${TARGETS[@]}"; do
  if [[ ! -f "$f" ]]; then
    echo "[ERROR] Missing target file: $f"
    exit 1
  fi
  cp -p "$f" "${BKP_DIR}/$(basename "$f")"
done
echo "[BACKUP] Saved ${#TARGETS[@]} files to ${BKP_DIR}"

rollback() {
  echo "[ROLLBACK] Restoring files from ${BKP_DIR}..."
  for f in "${TARGETS[@]}"; do
    if [[ -f "${BKP_DIR}/$(basename "$f")" ]]; then
      cp -p "${BKP_DIR}/$(basename "$f")" "$f"
    fi
  done
  echo "[ROLLBACK] Done. Alternatively run: git checkout -- ."
}
trap 'rollback' ERR

python3 - << 'PYEOF'
from pathlib import Path

def replace_exact(path_str, old, new, marker):
    p = Path(path_str)
    src = p.read_text(encoding="utf-8")
    if marker in src:
        print(f"[SKIP] {path_str}: marker present ({marker[:38]})")
        return
    cnt = src.count(old)
    assert cnt == 1, f"{path_str}: expected 1 anchor match for {marker[:38]}, found {cnt}"
    p.write_text(src.replace(old, new, 1), encoding="utf-8")
    print(f"[PATCH] {path_str}: updated ({marker[:38]})")

replace_exact(
    "entities.py",
    r'''        self.angle = 0.0 if side in ("left", "p1", "p3") else 180.0''',
    r'''        self.angle = 0.0 if is_blue_side(side) else 180.0''',
    "0.0 if is_blue_side(side) else",
)

OLD_SV = r'''class ScrollView:
    def __init__(self, rect): self.rect, self.scroll_y, self.max_scroll, self.vel_y, self.dragging = pygame.Rect(rect), 0.0, 0.0, 0.0, False
    def set_content_height(self, total_h): self.max_scroll = max(0.0, float(total_h) - float(self.rect.height)); self.scroll_y = max(0.0, min(self.max_scroll, self.scroll_y))
    def step_inertia(self):
        if not self.dragging and abs(self.vel_y) > 0.3:
            self.scroll_y = max(0.0, min(self.max_scroll, self.scroll_y + self.vel_y)); self.vel_y *= 0.86
            if self.scroll_y <= 0.0 or self.scroll_y >= self.max_scroll: self.vel_y = 0.0
    def draw_scrollbar(self, canvas, col=CYAN):
        if self.max_scroll <= 2.0: return
        tr = pygame.Rect(self.rect.right - 8, self.rect.y + 6, 5, self.rect.height - 12); pygame.draw.rect(canvas, (24, 34, 58), tr, border_radius=3)
        th = max(28, int(tr.height * (self.rect.height / float(self.rect.height + self.max_scroll))))
        pygame.draw.rect(canvas, col, (tr.x, tr.y + int((tr.height - th) * (self.scroll_y / max(1.0, self.max_scroll))), tr.width, th), border_radius=3)

class UITapTracker:
    def __init__(self): self.active_fid = self.down_pos = self.cur_pos = None; self.last_y = self.last_x = self.drag_dist = self.swipe_dx = 0.0; self.scrolling = False
    def pressed_pos(self): return None if (self.scrolling or self.cur_pos is None) else self.cur_pos
    def _ev_pos(self, ev, vp):
        if ev.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP): return ("f", getattr(ev, "touch_id", 0), ev.finger_id), vp.norm_to_logical(ev.x, ev.y)
        if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
            if getattr(ev, "touch", False) or (ev.type != pygame.MOUSEMOTION and getattr(ev, "button", 1) != 1) or (ev.type == pygame.MOUSEMOTION and not getattr(ev, "buttons", (0,))[0]): return None, None
            return "mouse", vp.screen_to_logical(*ev.pos)
        return None, None
    def process(self, viewport, sfx=None, scroll_views=None):
        sv_list, quit_req, back_req, tap_pair, self.swipe_dx = scroll_views or [], False, False, None, 0.0
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport): quit_req = True; continue
            if is_back_event(ev): back_req = True; continue
            if ev.type == pygame.MOUSEWHEEL:
                mp = viewport.screen_to_logical(*pygame.mouse.get_pos())
                for sv in sv_list:
                    if sv.rect.collidepoint(*mp): sv.scroll_y = max(0.0, min(sv.max_scroll, sv.scroll_y - ev.y * 48))
                continue
            fid, pos = self._ev_pos(ev, viewport)
            if fid is None or pos is None: continue
            lx, ly = pos
            if ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN) and self.active_fid is None:
                self.active_fid, self.down_pos, self.cur_pos, self.last_x, self.last_y, self.drag_dist, self.scrolling = fid, (lx, ly), (lx, ly), float(lx), float(ly), 0.0, False
                for sv in sv_list:
                    sv.dragging = False
                    if sv.rect.collidepoint(lx, ly): sv.vel_y = 0.0
            elif ev.type in (pygame.FINGERMOTION, pygame.MOUSEMOTION) and fid == self.active_fid and self.down_pos:
                self.cur_pos = (lx, ly); self.drag_dist = max(self.drag_dist, math.hypot(lx - self.down_pos[0], ly - self.down_pos[1]))
                dx, dy = float(lx) - self.last_x, float(ly) - self.last_y; self.last_x, self.last_y = float(lx), float(ly); self.swipe_dx += dx
                if self.drag_dist > 20.0:
                    for sv in sv_list:
                        if sv.max_scroll > 0 and sv.rect.collidepoint(*self.down_pos):
                            self.scrolling = sv.dragging = True; sv.scroll_y = max(0.0, min(sv.max_scroll, sv.scroll_y - dy)); sv.vel_y = -dy * 0.75'''

NEW_SV = r'''class ScrollView:
    def __init__(self, rect, horiz=False):
        self.rect, self.horiz = pygame.Rect(rect), bool(horiz)
        self.scroll_y, self.max_scroll, self.vel_y, self.dragging = 0.0, 0.0, 0.0, False
    def set_content_size(self, total_sz):
        span = float(self.rect.width if self.horiz else self.rect.height)
        self.max_scroll = max(0.0, float(total_sz) - span)
        self.scroll_y = max(0.0, min(self.max_scroll, self.scroll_y))
    def set_content_height(self, total_h):
        self.set_content_size(total_h)
    def step_inertia(self):
        if not self.dragging and abs(self.vel_y) > 0.3:
            self.scroll_y = max(0.0, min(self.max_scroll, self.scroll_y + self.vel_y)); self.vel_y *= 0.86
            if self.scroll_y <= 0.0 or self.scroll_y >= self.max_scroll: self.vel_y = 0.0
    def draw_scrollbar(self, canvas, col=CYAN):
        if self.max_scroll <= 2.0: return
        if self.horiz:
            tr = pygame.Rect(self.rect.x + 8, self.rect.bottom - 6, max(12, self.rect.width - 16), 5)
            pygame.draw.rect(canvas, (24, 34, 58), tr, border_radius=3)
            tw = max(36, int(tr.width * (self.rect.width / float(self.rect.width + self.max_scroll))))
            tx = tr.x + int((tr.width - tw) * (self.scroll_y / max(1.0, self.max_scroll)))
            pygame.draw.rect(canvas, col, (tx, tr.y, tw, tr.height), border_radius=3)
            return
        tr = pygame.Rect(self.rect.right - 8, self.rect.y + 6, 5, self.rect.height - 12); pygame.draw.rect(canvas, (24, 34, 58), tr, border_radius=3)
        th = max(28, int(tr.height * (self.rect.height / float(self.rect.height + self.max_scroll))))
        pygame.draw.rect(canvas, col, (tr.x, tr.y + int((tr.height - th) * (self.scroll_y / max(1.0, self.max_scroll))), tr.width, th), border_radius=3)

class UITapTracker:
    def __init__(self): self.active_fid = self.down_pos = self.cur_pos = None; self.last_y = self.last_x = self.drag_dist = self.swipe_dx = 0.0; self.scrolling = False
    def pressed_pos(self): return None if (self.scrolling or self.cur_pos is None) else self.cur_pos
    def _ev_pos(self, ev, vp):
        if ev.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
            if getattr(vp, "sdl_scaled", False): return None, None
            return ("f", getattr(ev, "touch_id", 0), ev.finger_id), vp.norm_to_logical(ev.x, ev.y)
        if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
            if (not getattr(vp, "sdl_scaled", False) and getattr(ev, "touch", False)) or (ev.type != pygame.MOUSEMOTION and getattr(ev, "button", 1) != 1) or (ev.type == pygame.MOUSEMOTION and not getattr(ev, "buttons", (0,))[0]): return None, None
            return "mouse", vp.screen_to_logical(*ev.pos)
        return None, None
    def process(self, viewport, sfx=None, scroll_views=None):
        sv_list, quit_req, back_req, tap_pair, self.swipe_dx = scroll_views or [], False, False, None, 0.0
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport): quit_req = True; continue
            if is_back_event(ev): back_req = True; continue
            if ev.type == pygame.MOUSEWHEEL:
                mp = viewport.screen_to_logical(*pygame.mouse.get_pos())
                for sv in sv_list:
                    if sv.rect.collidepoint(*mp):
                        step = (-getattr(ev, "x", 0) * 64) if (sv.horiz and getattr(ev, "x", 0)) else (ev.y * (64 if sv.horiz else 48))
                        sv.scroll_y = max(0.0, min(sv.max_scroll, sv.scroll_y - step))
                continue
            fid, pos = self._ev_pos(ev, viewport)
            if fid is None or pos is None: continue
            lx, ly = pos
            if ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN) and self.active_fid is None:
                self.active_fid, self.down_pos, self.cur_pos, self.last_x, self.last_y, self.drag_dist, self.scrolling = fid, (lx, ly), (lx, ly), float(lx), float(ly), 0.0, False
                for sv in sv_list:
                    sv.dragging = False
                    if sv.rect.collidepoint(lx, ly): sv.vel_y = 0.0
            elif ev.type in (pygame.FINGERMOTION, pygame.MOUSEMOTION) and fid == self.active_fid and self.down_pos:
                self.cur_pos = (lx, ly); self.drag_dist = max(self.drag_dist, math.hypot(lx - self.down_pos[0], ly - self.down_pos[1]))
                dx, dy = float(lx) - self.last_x, float(ly) - self.last_y; self.last_x, self.last_y = float(lx), float(ly); self.swipe_dx += dx
                if self.drag_dist > 20.0:
                    for sv in sv_list:
                        if sv.max_scroll > 0 and sv.rect.collidepoint(*self.down_pos):
                            step_d = dx if sv.horiz else dy
                            self.scrolling = sv.dragging = True; sv.scroll_y = max(0.0, min(sv.max_scroll, sv.scroll_y - step_d)); sv.vel_y = -step_d * 0.75'''

replace_exact("ui_kit.py", OLD_SV, NEW_SV, "def set_content_size(")

OLD_PASS_PROG = r'''def claim_pass_tier(db, tier):
    req = tier * 300
    if db.get("pilot_pass_xp", 0) < req: return False, f"NEED {req} PASS XP"
    cl = db.setdefault("claimed_pass_tiers", [])
    if tier in cl: return False, "ALREADY CLAIMED"
    cl.append(tier); mult = 2 if db.get("vip_pass") else 1
    if tier % 5 == 0: g = 15 * mult; db["gems"] = db.get("gems", 0) + g; msg = f"TIER {tier}: +{g} CORES!"
    else: s = (120 + tier * 20) * mult; db["shards"] = db.get("shards", 0) + s; msg = f"TIER {tier}: +{s} SHARDS!"
    save_db(db); return True, msg'''

NEW_PASS_PROG = r'''PILOT_PASS_MAX_TIER = 20


def pass_tier_reward(tier, mult=1):
    t = max(1, int(tier))
    if t % 5 == 0:
        g = (15 if t == 5 else (20 if t == 10 else (25 if t == 15 else 40))) * int(mult)
        return "gems", g, f"+{g} CORES"
    s = (120 + t * 20) * int(mult)
    return "shards", s, f"+{s} SHARDS"


def get_pilot_pass_tiers(db):
    pxp = int(db.get("pilot_pass_xp", 0))
    cl = set(db.get("claimed_pass_tiers", []))
    mult = 2 if db.get("vip_pass") else 1
    tiers = []
    for t in range(1, PILOT_PASS_MAX_TIER + 1):
        req = t * 300
        kind, amt, rtxt = pass_tier_reward(t, mult)
        tiers.append({"tier": t, "req_xp": req, "kind": kind, "amount": amt, "reward_txt": rtxt, "unlocked": pxp >= req, "claimed": t in cl, "milestone": (t % 5 == 0)})
    return tiers


def claim_pass_tier(db, tier):
    t = int(tier)
    if t < 1 or t > PILOT_PASS_MAX_TIER: return False, "INVALID TIER"
    req = t * 300
    if db.get("pilot_pass_xp", 0) < req: return False, f"NEED {req} PASS XP"
    cl = db.setdefault("claimed_pass_tiers", [])
    if t in cl: return False, "ALREADY CLAIMED"
    cl.append(t)
    kind, amt, rtxt = pass_tier_reward(t, 2 if db.get("vip_pass") else 1)
    db[kind] = db.get(kind, 0) + amt
    save_db(db); return True, f"TIER {t}: {rtxt}!"'''

replace_exact("progression.py", OLD_PASS_PROG, NEW_PASS_PROG, "PILOT_PASS_MAX_TIER = 20")

replace_exact(
    "shop_ui.py",
    r'''from progression import unlock_or_equip_skin, unlock_or_equip_trail, unlock_or_equip_kill_fx, get_flash_deal, buy_flash_deal, get_daily_login_status, claim_daily_login, open_supply_crate, luck_royale_spin, claim_pass_tier, redeem_gift_code''',
    r'''from progression import unlock_or_equip_skin, unlock_or_equip_trail, unlock_or_equip_kill_fx, get_flash_deal, buy_flash_deal, get_daily_login_status, claim_daily_login, open_supply_crate, luck_royale_spin, claim_pass_tier, redeem_gift_code, get_pilot_pass_tiers, PILOT_PASS_MAX_TIER

def clamp_pass_scroll(scroll_x, view_w, total_tiers=PILOT_PASS_MAX_TIER, card_w=184, gap=12):
    total_w = max(0, int(total_tiers) * (int(card_w) + int(gap)) - int(gap))
    max_sc = max(0.0, float(total_w - int(view_w)))
    return max(0.0, min(max_sc, float(scroll_x))), max_sc''',
    "def clamp_pass_scroll(",
)

replace_exact(
    "shop_ui.py",
    r'''    sv, skin_sv = ScrollView(pygame.Rect(44, 156, WIDTH - 88, HEIGHT - 208)), ScrollView(pygame.Rect(456, 206, 780, HEIGHT - 258))''',
    r'''    sv, skin_sv = ScrollView(pygame.Rect(44, 156, WIDTH - 88, HEIGHT - 208)), ScrollView(pygame.Rect(456, 206, 780, HEIGHT - 258))
    pass_sv = ScrollView(pygame.Rect(52, 492, WIDTH - 104, 174), horiz=True)
    pass_prev_r, pass_next_r = pygame.Rect(WIDTH - 188, 448, 56, 36), pygame.Rect(WIDTH - 122, 448, 56, 36)''',
    "pass_sv = ScrollView(",
)

OLD_SHOP_PASS = r'''        elif active_tab == "PASS & DAILY":
            sv.set_content_height(560); canvas.set_clip(sv.rect); y0 = int(162 - sv.scroll_y)
            can_claim, next_day, rewards = get_daily_login_status(db); canvas.blit(fonts["h2"].render("7-DAY DAILY CHECK-IN", True, GREEN), (52, y0))
            for idx, (rk_d, _, rlbl) in enumerate(rewards):
                dn = idx + 1; cur, is_7 = (dn == next_day), (dn == 7)
                dr = pygame.Rect(52 + (idx % 3) * 244, y0 + 38 + (idx // 3) * 96, 232, 86) if not is_7 else pygame.Rect(784, y0 + 38, 434, 182)
                col_d = GOLD if is_7 else (GREEN if (cur and can_claim) else (CYAN if (dn < next_day or not can_claim) else GRAY))
                draw_aaa_card(canvas, dr, col_d, cur or is_7, 12, 220)
                if is_7:
                    if mega_ic: canvas.blit(mega_ic, (dr.x + 22, dr.centery - 42))
                    canvas.blit(fonts["h2"].render("DAY 7 MEGA PACK", True, GOLD), (dr.x + 124, dr.y + 34)); canvas.blit(fit_surf(rlbl + " JACKPOT!", fonts["ui_bold"], CYAN, 290), (dr.x + 124, dr.y + 78))
                else:
                    dic = co_34 if rk_d == "gems" else (st_34 if rk_d == "skin" else sh_34)
                    if dic: canvas.blit(dic, (dr.x + 12, dr.centery - 17))
                    canvas.blit(fonts["ui_bold"].render(f"DAY {dn}", True, WHITE), (dr.x + 56, dr.y + 14)); canvas.blit(fit_surf(rlbl, fonts["small"], CYAN, dr.width - 66), (dr.x + 56, dr.y + 44))
            cdl = pygame.Rect(52, y0 + 230, 360, 48); draw_aaa_btn(canvas, cdl, f"CLAIM DAY {next_day}" if can_claim else "CHECK-IN DONE", fonts["ui_bold"], GREEN if can_claim else GRAY, (16, 54, 42) if can_claim else PANEL_BG)
            if can_claim: actions.append((cdl, ("daily_login", None), sv.rect))
            pxp, cl_t = db.get("pilot_pass_xp", 0), db.get("claimed_pass_tiers", []); canvas.blit(fit_surf(f"PILOT PASS (XP: {pxp})", fonts["h2"], GOLD, WIDTH - 120), (52, y0 + 292))
            for tier in range(1, 7):
                tr, unl, is_cl = pygame.Rect(52 + (tier - 1) * 196, y0 + 334, 184, 170), pxp >= tier * 300, tier in cl_t
                draw_aaa_card(canvas, tr, GOLD if unl else GRAY, unl, 12, 210)
                t1, t2, t3 = fonts["ui_bold"].render(f"TIER {tier}", True, GOLD), fonts["hud"].render(f"{tier*300} XP", True, GRAY), fit_surf("+15 CORES" if tier % 5 == 0 else f"+{120+tier*20} SH", fonts["small"], CYAN, 160)
                canvas.blit(t1, (tr.centerx - t1.get_width() // 2, tr.y + 14)); canvas.blit(t2, (tr.centerx - t2.get_width() // 2, tr.y + 44)); canvas.blit(t3, (tr.centerx - t3.get_width() // 2, tr.y + 78))
                cb = pygame.Rect(tr.x + 14, tr.bottom - 48, tr.width - 28, 36); draw_aaa_btn(canvas, cb, "CLAIMED" if is_cl else ("CLAIM" if unl else "LOCKED"), fonts["small"], GREEN if (unl and not is_cl) else GRAY)
                if unl and not is_cl: actions.append((cb, ("pass_tier", tier), sv.rect))
            canvas.set_clip(None); sv.draw_scrollbar(canvas, GOLD)'''

NEW_SHOP_PASS = r'''        elif active_tab == "PASS & DAILY":
            sv.scroll_y = 0.0; sv.set_content_height(sv.rect.height); y0 = 162
            can_claim, next_day, rewards = get_daily_login_status(db); canvas.blit(fonts["h2"].render("7-DAY DAILY CHECK-IN", True, GREEN), (52, y0))
            for idx, (rk_d, _, rlbl) in enumerate(rewards):
                dn = idx + 1; cur, is_7 = (dn == next_day), (dn == 7)
                dr = pygame.Rect(52 + (idx % 3) * 244, y0 + 38 + (idx // 3) * 96, 232, 86) if not is_7 else pygame.Rect(784, y0 + 38, 434, 182)
                col_d = GOLD if is_7 else (GREEN if (cur and can_claim) else (CYAN if (dn < next_day or not can_claim) else GRAY))
                draw_aaa_card(canvas, dr, col_d, cur or is_7, 12, 220)
                if is_7:
                    if mega_ic: canvas.blit(mega_ic, (dr.x + 22, dr.centery - 42))
                    canvas.blit(fonts["h2"].render("DAY 7 MEGA PACK", True, GOLD), (dr.x + 124, dr.y + 34)); canvas.blit(fit_surf(rlbl + " JACKPOT!", fonts["ui_bold"], CYAN, 290), (dr.x + 124, dr.y + 78))
                else:
                    dic = co_34 if rk_d == "gems" else (st_34 if rk_d == "skin" else sh_34)
                    if dic: canvas.blit(dic, (dr.x + 12, dr.centery - 17))
                    canvas.blit(fonts["ui_bold"].render(f"DAY {dn}", True, WHITE), (dr.x + 56, dr.y + 14)); canvas.blit(fit_surf(rlbl, fonts["small"], CYAN, dr.width - 66), (dr.x + 56, dr.y + 44))
            cdl = pygame.Rect(52, y0 + 230, 360, 46); draw_aaa_btn(canvas, cdl, f"CLAIM DAY {next_day}" if can_claim else "CHECK-IN DONE", fonts["ui_bold"], GREEN if can_claim else GRAY, (16, 54, 42) if can_claim else PANEL_BG)
            if can_claim: actions.append((cdl, ("daily_login", None), None))
            pxp, pt_list = db.get("pilot_pass_xp", 0), get_pilot_pass_tiers(db)
            pass_sv.set_content_size(len(pt_list) * 196 - 12)
            pass_sv.scroll_y, _ = clamp_pass_scroll(pass_sv.scroll_y, pass_sv.rect.width, len(pt_list))
            canvas.blit(fit_surf(f"PILOT PASS TIERS 1-{PILOT_PASS_MAX_TIER} (XP: {pxp})", fonts["h2"], GOLD, WIDTH - 280), (52, 450))
            draw_aaa_btn(canvas, pass_prev_r, "<", fonts["ui_bold"], CYAN if pass_sv.scroll_y > 2 else GRAY)
            draw_aaa_btn(canvas, pass_next_r, ">", fonts["ui_bold"], CYAN if pass_sv.scroll_y < pass_sv.max_scroll - 2 else GRAY)
            canvas.set_clip(pass_sv.rect)
            for td in pt_list:
                tier = td["tier"]
                tr = pygame.Rect(int(pass_sv.rect.x + (tier - 1) * 196 - pass_sv.scroll_y), pass_sv.rect.y, 184, 162)
                if tr.right < pass_sv.rect.x or tr.x > pass_sv.rect.right: continue
                unl, is_cl, col_t = td["unlocked"], td["claimed"], (GOLD if td["milestone"] else CYAN)
                draw_aaa_card(canvas, tr, col_t if unl else GRAY, unl or td["milestone"], 12, 215 if unl else 185)
                t1 = fonts["ui_bold"].render(f"TIER {tier}", True, GOLD if td["milestone"] else WHITE)
                t2 = fonts["hud"].render(f"{td['req_xp']} XP", True, GRAY)
                t3 = fit_surf(td["reward_txt"], fonts["small"], GOLD if td["milestone"] else CYAN, 164)
                canvas.blit(t1, (tr.centerx - t1.get_width() // 2, tr.y + 12)); canvas.blit(t2, (tr.centerx - t2.get_width() // 2, tr.y + 42)); canvas.blit(t3, (tr.centerx - t3.get_width() // 2, tr.y + 74))
                cb = pygame.Rect(tr.x + 14, tr.bottom - 46, tr.width - 28, 36)
                draw_aaa_btn(canvas, cb, "CLAIMED" if is_cl else ("CLAIM" if unl else "LOCKED"), fonts["small"], GREEN if (unl and not is_cl) else GRAY)
                if unl and not is_cl: actions.append((cb, ("pass_tier", tier), pass_sv.rect))
            canvas.set_clip(None); pass_sv.draw_scrollbar(canvas, GOLD)'''

replace_exact("shop_ui.py", OLD_SHOP_PASS, NEW_SHOP_PASS, "get_pilot_pass_tiers(db)")

replace_exact(
    "shop_ui.py",
    r'''        quit_req, back_req, tap = tracker.process(viewport, sfx, [active_sv])''',
    r'''        quit_req, back_req, tap = tracker.process(viewport, sfx, [pass_sv] if active_tab == "PASS & DAILY" else [active_sv])''',
    '[pass_sv] if active_tab == "PASS & DAILY"',
)

replace_exact(
    "shop_ui.py",
    r'''            if active_tab == "SKINS & FX":
                for pr, cname in fx_pills:
                    if hit_tap(pr, tap): fx_cat = cname; skin_sv.scroll_y = 0.0; sfx.play("click"); break''',
    r'''            if active_tab == "PASS & DAILY":
                if hit_tap(pass_prev_r, tap): pass_sv.scroll_y, _ = clamp_pass_scroll(pass_sv.scroll_y - 588, pass_sv.rect.width); sfx.play("click"); continue
                if hit_tap(pass_next_r, tap): pass_sv.scroll_y, _ = clamp_pass_scroll(pass_sv.scroll_y + 588, pass_sv.rect.width); sfx.play("click"); continue
            if active_tab == "SKINS & FX":
                for pr, cname in fx_pills:
                    if hit_tap(pr, tap): fx_cat = cname; skin_sv.scroll_y = 0.0; sfx.play("click"); break''',
    "hit_tap(pass_prev_r, tap)",
)

replace_exact(
    "net_lan.py",
    r'''        self._events, self._pings, self._audio, self._chats = [], [], [], []
        self._last_bcast = self._last_state_ts = self._last_rx_ts = self._last_hb_tx = 0.0''',
    r'''        self._events, self._pings, self._audio, self._chats = [], [], [], []
        self.rtt_ms = 0
        self._last_bcast = self._last_state_ts = self._last_rx_ts = self._last_hb_tx = 0.0''',
    "self.rtt_ms = 0\n        self._last_bcast",
)

replace_exact(
    "net_lan.py",
    r'''            if self.clients and now - self._last_hb_tx > 1.2:
                self._last_hb_tx = now
                for sl in list(self.clients.keys()):
                    if not self._client_tx.get(sl) and not self._client_drop.get(sl):
                        self.send_json({"type": "hb"}, slot=sl, droppable=True)''',
    r'''            if self.clients and now - self._last_hb_tx > 1.2:
                self._last_hb_tx = now
                for sl in list(self.clients.keys()):
                    if not self._client_tx.get(sl) and not self._client_drop.get(sl):
                        self.send_json({"type": "hb", "t": round(now, 4)}, slot=sl, droppable=True)''',
    '{"type": "hb", "t": round(now, 4)}, slot=sl',
)

replace_exact(
    "net_lan.py",
    r'''            if now - self._last_hb_tx > 1.2 and not self._tx_buf and not self._tx_drop:
                self._last_hb_tx = now
                self.send_json({"type": "hb"}, droppable=True)''',
    r'''            if now - self._last_hb_tx > 1.2 and not self._tx_buf and not self._tx_drop:
                self._last_hb_tx = now
                self.send_json({"type": "hb", "t": round(now, 4)}, droppable=True)''',
    '{"type": "hb", "t": round(now, 4)}, droppable=True',
)

replace_exact(
    "net_lan.py",
    r'''    def _handle_host_msg(self, slot, msg):
        t = msg.get("type")
        if t == "hb":
            return''',
    r'''    def _handle_host_msg(self, slot, msg):
        t = msg.get("type")
        if t == "hb":
            if "t" in msg:
                self.send_json({"type": "hba", "t": msg["t"]}, slot=slot, droppable=True)
            return
        if t == "hba":
            if "t" in msg:
                self.rtt_ms = max(1, min(999, int((time.monotonic() - float(msg["t"])) * 1000)))
            return''',
    'self.send_json({"type": "hba", "t": msg["t"]}, slot=slot',
)

replace_exact(
    "net_lan.py",
    r'''    def _handle_client_msg(self, msg):
        t = msg.get("type")
        if t == "hb":
            return''',
    r'''    def _handle_client_msg(self, msg):
        t = msg.get("type")
        if t == "hb":
            if "t" in msg:
                self.send_json({"type": "hba", "t": msg["t"]}, droppable=True)
            return
        if t == "hba":
            if "t" in msg:
                self.rtt_ms = max(1, min(999, int((time.monotonic() - float(msg["t"])) * 1000)))
            return''',
    'self.send_json({"type": "hba", "t": msg["t"]}, droppable=True)',
)

replace_exact(
    "net_lan.py",
    r'''        self.connected = self.match_started = False
        self.peer_wants_rematch = self.peer_perk_ready = self.host_wave_go = self._host_rematch = False''',
    r'''        self.connected = self.match_started = False
        self.rtt_ms = 0
        self.peer_wants_rematch = self.peer_perk_ready = self.host_wave_go = self._host_rematch = False

    def get_conn_stage(self, connecting=False):
        if connecting:
            return "CONNECTING"
        if self.role is None:
            return "DISCOVERING" if self.udp_sock else "IDLE"
        if self.role == "client":
            if not self.connected:
                return "DISCOVERING" if self.udp_sock else "IDLE"
            if not self.slots_meta:
                return "HANDSHAKE"
            if self.my_slot not in self.slots_meta:
                return "SYNCING"
            return "LIVE"
        if not self.clients:
            return "DISCOVERING"
        if not all(sl in self.slots_meta for sl in self.clients):
            return "SYNCING"
        return "LIVE"''',
    "def get_conn_stage(self, connecting=False):",
)

replace_exact(
    "net_online.py",
    r'''        self.path = path
        self.state = "CONNECTING"
        self.error = ""''',
    r'''        self.path = path
        self.state = "CONNECTING"
        self.stage = "RESOLVING"
        self.error = ""''',
    'self.stage = "RESOLVING"',
)

replace_exact(
    "net_online.py",
    r'''            self._sock = sock
            rx_buf = self._handshake(sock)
            sock.settimeout(2.0)
            self.state = "OPEN"''',
    r'''            self._sock = sock
            self.stage = "CONNECTING"
            rx_buf = self._handshake(sock)
            sock.settimeout(2.0)
            self.stage = "OPEN"
            self.state = "OPEN"''',
    'self.stage = "OPEN"',
)

import re

def patch_online_rtt_stage():
    p_onl = Path("net_online.py")
    src = p_onl.read_text(encoding="utf-8")
    if "def get_conn_stage(self):" in src and "self._last_hb_ts = 0.0" in src:
        print("[SKIP] net_online.py: OnlineSession rtt/stage already present")
        return
    m_cls = re.search(r"(?m)^class OnlineSession\b", src)
    assert m_cls, "net_online.py: class OnlineSession not found"
    cls_start = m_cls.start()
    m_end = re.search(r"\n(?:class |def |@)", src[cls_start + 1:])
    cls_end = len(src) if not m_end else cls_start + 1 + m_end.start()
    cls_body = src[cls_start:cls_end]

    def _method_span(body, mname):
        m_s = body.find(f"\n    def {mname}(")
        assert m_s >= 0, f"net_online.py: OnlineSession.{mname} not found"
        m_n = body.find("\n    def ", m_s + 1)
        return m_s, (len(body) if m_n == -1 else m_n)

    def _add_rtt(m_txt):
        if "self._last_hb_ts = 0.0" in m_txt:
            return m_txt
        anchor = "        self._next_reconnect_at = 0.0"
        if m_txt.count(anchor) == 1:
            return m_txt.replace(anchor, anchor + "\n        self.rtt_ms = 0\n        self._last_hb_ts = 0.0", 1)
        return m_txt.rstrip("\n") + "\n        self.rtt_ms = 0\n        self._last_hb_ts = 0.0\n"

    i_s, i_e = _method_span(cls_body, "__init__")
    cls_body = cls_body[:i_s] + _add_rtt(cls_body[i_s:i_e]) + cls_body[i_e:]

    c_s, c_e = _method_span(cls_body, "close")
    close_new = _add_rtt(cls_body[c_s:c_e])
    if "def get_conn_stage(self):" not in cls_body:
        stage_method = '''

    def get_conn_stage(self):
        if not self.ws:
            return "IDLE"
        st = self.poll_connect()
        if st == "FAILED":
            return "FAILED"
        if st == "CONNECTING":
            return "CONNECTING" if self._reconnect_tries > 0 else getattr(self.ws, "stage", "RESOLVING")
        if st == "WAITING_HOST":
            return "HANDSHAKE"
        if st == "ROOM_READY":
            if self.role == "host":
                if self.clients and all(sl in self.slots_meta for sl in self.clients):
                    return "LIVE"
            elif 1 in self.slots_meta and getattr(self, "_host_confirmed_me", False):
                return "LIVE"
            return "SYNCING"
        return "IDLE"
'''
        close_new = close_new.rstrip("\n") + stage_method
    cls_body = cls_body[:c_s] + close_new + cls_body[c_e:]
    p_onl.write_text(src[:cls_start] + cls_body + src[cls_end:], encoding="utf-8")
    print("[PATCH] net_online.py: updated (OnlineSession rtt_ms + get_conn_stage)")

patch_online_rtt_stage()

replace_exact(
    "net_online.py",
    r'''        for msg in self.ws.pop_all():
            self._handle_ws_msg(msg)''',
    r'''        now = time.monotonic()
        if self.ws.state == "OPEN" and self.clients and (now - self._last_hb_ts) > 1.5:
            self._last_hb_ts = now
            self.send_json({"type": "hb", "t": round(now, 4)})
        for msg in self.ws.pop_all():
            self._handle_ws_msg(msg)''',
    '{"type": "hb", "t": round(now, 4)}',
)

replace_exact(
    "net_online.py",
    r'''        t = msg.get("type")
        if t == "peers":''',
    r'''        t = msg.get("type")
        if t == "hb":
            if "t" in msg and "_slot" in msg:
                self.send_json({"type": "hba", "t": msg["t"]}, slot=int(msg["_slot"]))
            return
        if t == "hba":
            if "t" in msg:
                self.rtt_ms = max(1, min(999, int((time.monotonic() - float(msg["t"])) * 1000)))
            return
        if t == "peers":''',
    'if t == "hba":',
)



OLD_LAN_TOP = r'''from network_guard import get_ad_guard
from progression import get_ship_upgrades, is_ship_unlocked
from storage import load_settings, save_settings, save_db
from ui_kit import fit_surf, draw_aaa_btn, draw_aaa_card, draw_glass_panel, draw_safe_header, UITapTracker, hit_tap, edit_callsign_modal, chat_keyboard_modal

def _resolve_bg_idx(settings=None, bg_idx=None):
    if bg_idx is not None: return int(bg_idx)
    if settings is not None: return int(settings.get("bg_idx", 0))
    try: return int(load_settings().get("bg_idx", 0))
    except Exception: return 0

def _build_local_meta(db, p1_ship, arena_mode, lan_mode):
    return {
        "name": str(db.get("callsign") or f"ACE-{get_ad_guard().get_device_id()[:4]}")[:12], "ship": p1_ship, "arena": arena_mode,
        "lan_mode": lan_mode, "skin": db.get("equipped_skin", "default"), "trail": db.get("equipped_trail", "default"),
        "pilot": db.get("equipped_pilot", "pilot_nova"), "pet": db.get("equipped_pet", "wingman"),
        "chips": db.get("equipped_chips", []), "upgrades": get_ship_upgrades(db, p1_ship),
    }'''

NEW_LAN_TOP = r'''from network_guard import get_ad_guard
from platform_android import get_display_cutout_insets
from progression import get_ship_upgrades, is_ship_unlocked
from storage import load_settings, save_settings, save_db
from ui_kit import fit_surf, draw_aaa_btn, draw_aaa_card, draw_glass_panel, draw_safe_header, UITapTracker, hit_tap, edit_callsign_modal, chat_keyboard_modal

LAN_STEPS = ("DISCOVERING", "CONNECTING", "HANDSHAKE", "SYNCING", "LIVE")


def lan_stepper_state(sess, role, connecting=False, host_dropped=False):
    if host_dropped:
        return -1, "FAILED", "HOST DISCONNECTED", RED
    err = getattr(sess, "error", "")
    if err and role is None and not connecting:
        return -1, "FAILED", err[:34].upper(), RED
    stg = sess.get_conn_stage(connecting)
    idx = LAN_STEPS.index(stg) if stg in LAN_STEPS else 0
    col = GREEN if stg == "LIVE" else (GOLD if stg in ("HANDSHAKE", "SYNCING") else CYAN)
    return idx, stg, "", col


def _resolve_bg_idx(settings=None, bg_idx=None):
    if bg_idx is not None: return int(bg_idx)
    if settings is not None: return int(settings.get("bg_idx", 0))
    try: return int(load_settings().get("bg_idx", 0))
    except Exception: return 0

def _build_local_meta(db, p1_ship, arena_mode, lan_mode, ready=True):
    return {
        "name": str(db.get("callsign") or f"ACE-{get_ad_guard().get_device_id()[:4]}")[:12], "ship": p1_ship, "arena": arena_mode,
        "lan_mode": lan_mode, "skin": db.get("equipped_skin", "default"), "trail": db.get("equipped_trail", "default"),
        "pilot": db.get("equipped_pilot", "pilot_nova"), "pet": db.get("equipped_pet", "wingman"),
        "chips": db.get("equipped_chips", []), "upgrades": get_ship_upgrades(db, p1_ship), "ready": bool(ready),
    }'''

replace_exact("ui_lan_lobby.py", OLD_LAN_TOP, NEW_LAN_TOP, "def lan_stepper_state(")

OLD_LAN_LOOP_VARS = r'''    unlocked = [k for k in SHIP_CONFIG if k in ships and is_ship_unlocked(db, k)] or [p1_ship]
    drawer_open, d_anim, pulse, tracker, lobby_pings, voice = True, 1.0, 0.0, UITapTracker(), {}, get_voice_chat()

    mode_btn, map_btn, bg_btn = pygame.Rect(44, 98, 326, 48), pygame.Rect(382, 98, 178, 48), pygame.Rect(572, 98, 210, 48)
    name_btn, net_tog_btn = pygame.Rect(794, 98, 206, 48), pygame.Rect(1012, 98, 224, 48)
    launch_r = pygame.Rect(790, 628, 446, 62)
    ping_btns = [(pygame.Rect(44 + i * 96, 636, 88, 48), pt) for i, pt in enumerate(("READY!", "BOSS!", "SHIP"))]
    chat_btn = pygame.Rect(332, 636, 168, 48)
    mic_btn, spk_btn = pygame.Rect(512, 636, 134, 48), pygame.Rect(654, 636, 126, 48)
    host_r, join_r = pygame.Rect(58, 174, 440, 52), pygame.Rect(58, 294, 440, 46)
    keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", ".", "0", "DEL"]
    key_rects = [pygame.Rect(58 + (i % 3) * 150, 352 + (i // 3) * 50, 140, 42) for i in range(len(keys))]

    while True:
        pulse += 0.06
        d_anim += ((1.0 if drawer_open else 0.0) - d_anim) * 0.45
        if abs((1.0 if drawer_open else 0.0) - d_anim) < 0.01: d_anim = 1.0 if drawer_open else 0.0
        sess.poll_discovery()
        voice.update(sess, sess.my_slot if role == "client" else 1, db.get("callsign") or "PILOT")
        if connecting:
            cst = sess.poll_connect()
            if cst == "CONNECTED": connecting, role, drawer_open, status = False, "client", False, "CONNECTED TO SQUAD!"
            elif cst == "FAILED": connecting, role, status = False, None, f"FAILED: {sess.error or 'HOST UNREACHABLE'}"
        if role == "host" or sess.connected:
            sess.poll()
            for pg in sess.pop_pings(): lobby_pings[int(pg["slot"])] = [pg["txt"], 160]
            for ch in sess.pop_chat(): lobby_pings[int(ch["slot"])] = [ch["txt"], 220]
            if role == "client" and not meta_sent:
                sess.send_meta(_build_local_meta(db, p1_ship, arenas[ar_idx], lan_modes[lm_idx][0])); meta_sent = True
            if role == "client" and sess.match_started and sess.start_payload:
                sp = sess.start_payload; slots = {int(k): v for k, v in sp.get("slots", {}).items()}
                p2_fb = next((v.get("ship", p1_ship) for k, v in slots.items() if k != sess.my_slot), p1_ship)
                pm = dict(slots.get(1, {"ship": p2_fb})); pm["eff_lan_mode"], pm["slots"], pm["my_slot"] = sp.get("mode", "COOP_WAVE"), slots, sess.my_slot
                return sess, "client", p2_fb, sp.get("arena", arenas[ar_idx]), pm
        elif role == "client" and not connecting:
            role, meta_sent, drawer_open, status = None, False, True, "HOST CLOSED THE ROOM"'''

NEW_LAN_LOOP_VARS = r'''    unlocked = [k for k in SHIP_CONFIG if k in ships and is_ship_unlocked(db, k)] or [p1_ship]
    drawer_open, d_anim, pulse, tracker, lobby_pings, voice = True, 1.0, 0.0, UITapTracker(), {}, get_voice_chat()
    my_ready, last_join_ip, host_dropped = False, "", False
    l_in, _, r_in, _ = get_display_cutout_insets()
    sx_pad = max(44, min(68, l_in + 16 if l_in else 44))
    rx_pad = max(44, min(68, r_in + 16 if r_in else 44))

    mode_btn, map_btn, bg_btn = pygame.Rect(sx_pad, 96, 316, 46), pygame.Rect(sx_pad + 328, 96, 174, 46), pygame.Rect(sx_pad + 514, 96, 206, 46)
    name_btn, net_tog_btn = pygame.Rect(WIDTH - rx_pad - 442, 96, 204, 46), pygame.Rect(WIDTH - rx_pad - 226, 96, 226, 46)
    retry_r = pygame.Rect(WIDTH - rx_pad - 134, 148, 134, 30)
    launch_r = pygame.Rect(WIDTH - rx_pad - 446, 628, 446, 62)
    ping_btns = [(pygame.Rect(sx_pad, 636, 108, 48), "READY!"), (pygame.Rect(sx_pad + 116, 636, 80, 48), "BOSS!"), (pygame.Rect(sx_pad + 204, 636, 76, 48), "SHIP")]
    chat_btn = pygame.Rect(332, 636, 168, 48)
    mic_btn, spk_btn = pygame.Rect(512, 636, 134, 48), pygame.Rect(654, 636, 126, 48)
    host_r, join_r = pygame.Rect(58, 198, 440, 48), pygame.Rect(58, 310, 440, 44)
    keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", ".", "0", "DEL"]
    key_rects = [pygame.Rect(58 + (i % 3) * 150, 366 + (i // 3) * 46, 140, 38) for i in range(len(keys))]

    while True:
        pulse += 0.06
        d_anim += ((1.0 if drawer_open else 0.0) - d_anim) * 0.45
        if abs((1.0 if drawer_open else 0.0) - d_anim) < 0.01: d_anim = 1.0 if drawer_open else 0.0
        sess.poll_discovery()
        voice.update(sess, sess.my_slot if role == "client" else 1, db.get("callsign") or "PILOT")
        if connecting:
            cst = sess.poll_connect()
            if cst == "CONNECTED":
                connecting, role, drawer_open, host_dropped, my_ready = False, "client", False, False, False
                status = "HANDSHAKING WITH SQUAD..."
            elif cst == "FAILED":
                connecting, role = False, None
                status = f"FAILED: {sess.error or 'HOST UNREACHABLE'}"
        if role == "host" or sess.connected:
            sess.poll()
            for pg in sess.pop_pings(): lobby_pings[int(pg["slot"])] = [pg["txt"], 160]
            for ch in sess.pop_chat(): lobby_pings[int(ch["slot"])] = [ch["txt"], 220]
            if role == "client" and not meta_sent:
                sess.send_meta(_build_local_meta(db, p1_ship, arenas[ar_idx], lan_modes[lm_idx][0], ready=my_ready)); meta_sent = True
            if role == "client" and sess.match_started and sess.start_payload:
                sp = sess.start_payload; slots = {int(k): v for k, v in sp.get("slots", {}).items()}
                p2_fb = next((v.get("ship", p1_ship) for k, v in slots.items() if k != sess.my_slot), p1_ship)
                pm = dict(slots.get(1, {"ship": p2_fb})); pm["eff_lan_mode"], pm["slots"], pm["my_slot"] = sp.get("mode", "COOP_WAVE"), slots, sess.my_slot
                return sess, "client", p2_fb, sp.get("arena", arenas[ar_idx]), pm
        elif role == "client" and not connecting:
            role, meta_sent, my_ready, drawer_open, host_dropped = None, False, False, True, True
            status = "HOST DISCONNECTED — RETRY OR PICK ROOM"
            sess.start_discovery()'''

replace_exact("ui_lan_lobby.py", OLD_LAN_LOOP_VARS, NEW_LAN_LOOP_VARS, "my_ready, last_join_ip, host_dropped")

OLD_LAN_CARDS = r'''        spk_map = {sl_s: lv for sl_s, _, lv in voice.get_active_speakers()}
        for sl in range(1, 5):
            sr = pygame.Rect(44 + (sl - 1) * 304, 162, 286, 450)
            smeta = sess.slots_meta.get(sl) if (role is not None) else (_build_local_meta(db, p1_ship, arenas[ar_idx], lan_modes[lm_idx][0]) if sl == 1 else None)
            scol = GREEN if sl in spk_map else (CYAN, GREEN, GOLD, MAGENTA)[sl - 1]
            draw_aaa_card(canvas, sr, scol if smeta else GRAY, bool(smeta), 16, 210 if smeta else 135)
            tag = "HOST" if sl == 1 else ("YOU" if (role == "client" and sl == sess.my_slot) else ("READY" if smeta else "OPEN SLOT"))
            draw_aaa_btn(canvas, pygame.Rect(sr.x + 14, sr.y + 12, sr.width - 28, 34), f"P{sl} • {tag}", fonts["small"], scol if smeta else GRAY, (18, 28, 52))'''

NEW_LAN_CARDS = r'''        stp_idx, stp_lbl, stp_err, stp_col = lan_stepper_state(sess, role, connecting, host_dropped)
        bar_r = pygame.Rect(sx_pad, 148, WIDTH - sx_pad - rx_pad - (144 if (last_join_ip and role is None and not connecting) else 0), 30)
        draw_glass_panel(canvas, bar_r, stp_col, 200, 8)
        sx_cur = bar_r.x + 12
        for si, snm in enumerate(LAN_STEPS):
            sc_i = RED if stp_idx < 0 else (GREEN if si < stp_idx else (stp_col if si == stp_idx else GRAY))
            st_s = fit_surf(snm, fonts["tiny"], sc_i, 120)
            canvas.blit(st_s, (sx_cur, bar_r.centery - st_s.get_height() // 2))
            sx_cur += st_s.get_width() + 8
            if si < len(LAN_STEPS) - 1:
                arr = fonts["tiny"].render(">", True, GRAY)
                canvas.blit(arr, (sx_cur, bar_r.centery - arr.get_height() // 2))
                sx_cur += 16
        rtt_txt = f"RTT: {sess.rtt_ms}MS" if getattr(sess, "rtt_ms", 0) > 0 else "RTT: --"
        rtt_col = GREEN if 0 < getattr(sess, "rtt_ms", 0) < 60 else (GOLD if getattr(sess, "rtt_ms", 0) < 140 else GRAY)
        rt_s = fit_surf(stp_err or rtt_txt, fonts["tiny"], RED if stp_err else rtt_col, max(80, bar_r.right - sx_cur - 16))
        canvas.blit(rt_s, (bar_r.right - rt_s.get_width() - 14, bar_r.centery - rt_s.get_height() // 2))
        if last_join_ip and role is None and not connecting:
            draw_aaa_btn(canvas, retry_r, "RETRY >", fonts["tiny"], GOLD, (42, 34, 18))

        spk_map = {sl_s: lv for sl_s, _, lv in voice.get_active_speakers()}
        for sl in range(1, 5):
            sr = pygame.Rect(44 + (sl - 1) * 304, 188, 286, 424)
            smeta = sess.slots_meta.get(sl) if (role is not None) else (_build_local_meta(db, p1_ship, arenas[ar_idx], lan_modes[lm_idx][0]) if sl == 1 else None)
            is_rdy = smeta.get("ready", True) if smeta else False
            scol = GREEN if sl in spk_map else (ORANGE if (smeta and not is_rdy and sl != 1) else (CYAN, GREEN, GOLD, MAGENTA)[sl - 1])
            draw_aaa_card(canvas, sr, scol if smeta else GRAY, bool(smeta), 16, 210 if smeta else 135)
            tag = "HOST" if sl == 1 else (("YOU • RDY" if is_rdy else "YOU • WAIT") if (role == "client" and sl == sess.my_slot) else (("READY" if is_rdy else "NOT READY") if smeta else "OPEN SLOT"))
            draw_aaa_btn(canvas, pygame.Rect(sr.x + 14, sr.y + 12, sr.width - 28, 34), f"P{sl} • {tag}", fonts["small"], scol if smeta else GRAY, (18, 28, 52))'''

replace_exact("ui_lan_lobby.py", OLD_LAN_CARDS, NEW_LAN_CARDS, "bar_r = pygame.Rect(sx_pad, 148")

OLD_LAN_BTNS = r'''        for pr, pt in ping_btns: draw_aaa_btn(canvas, pr, pt, fonts["tiny"], CYAN if pt == "SHIP" else GOLD)
        draw_aaa_btn(canvas, chat_btn, "CHAT KEYBOARD", fonts["tiny"], GOLD)
        mic_w = time.monotonic() < voice.perm_warn_until
        draw_aaa_btn(canvas, mic_btn, "GRANT MIC!" if mic_w else f"MIC:{voice.mic_mode}", fonts["tiny"], RED if mic_w else (GREEN if voice.mic_mode != "OFF" else GRAY))
        draw_aaa_btn(canvas, spk_btn, "SPK:OFF" if voice.spk_muted else "SPK:ON", fonts["tiny"], RED if voice.spk_muted else CYAN)
        if role == "host":
            can_go = len(sess.clients) >= 1
            draw_aaa_btn(canvas, launch_r, f"START {1 + len(sess.clients)}P SQUAD MATCH >" if can_go else "WAITING FOR 1+ SQUADMATE...", fonts["h2"], GREEN if can_go else GRAY, (20, 128, 74) if can_go else PANEL_BG, shimmer_t=pulse if can_go else 0.0)
        elif role == "client": draw_aaa_btn(canvas, launch_r, "WAITING FOR HOST TO START...", fonts["ui_bold"], CYAN)
        else: draw_aaa_btn(canvas, launch_r, status, fonts["small"], GOLD)

        room_btns, cls_d = [], None
        if d_anim > 0.04:
            dx_n = int((1.0 - d_anim) * -510); dbox = pygame.Rect(38 + dx_n, 160, 480, 536)
            canvas.blit(dim_veil, (0, 0)); draw_aaa_card(canvas, dbox, CYAN, True, 16, 252)
            cls_d = pygame.Rect(dbox.right - 98, dbox.y + 12, 82, 36); draw_aaa_btn(canvas, cls_d, "HIDE", fonts["tiny"], GRAY)
            if role != "host":
                draw_aaa_btn(canvas, host_r.move(dx_n, 0), "CREATE 4P SQUAD ROOM", fonts["ui_bold"], GREEN, (16, 54, 42), icon="wifi", icon_surf=lan_ic)
                ip_box = pygame.Rect(58 + dx_n, 236, 440, 48); draw_glass_panel(canvas, ip_box, CYAN, 220, 10)
                it = fit_surf(ip_str or "_", fonts["h2"], WHITE, ip_box.width - 24); canvas.blit(it, (ip_box.centerx - it.get_width() // 2, ip_box.centery - it.get_height() // 2))
                draw_aaa_btn(canvas, join_r.move(dx_n, 0), "CONNECTING..." if connecting else "JOIN HOST IP >", fonts["ui_bold"], ORANGE if connecting else CYAN)
                for kr, k in zip(key_rects, keys): draw_aaa_btn(canvas, kr.move(dx_n, 0), k, fonts["ui_bold"], RED if k == "DEL" else GRAY)
                nb = pygame.Rect(58 + dx_n, 560, 440, 122); draw_aaa_card(canvas, nb, GREEN, False, 12, 210)'''

NEW_LAN_BTNS = r'''        for pr, pt in ping_btns:
            if pt == "READY!" and role == "client":
                draw_aaa_btn(canvas, pr, "READY: ON" if my_ready else "READY: OFF", fonts["tiny"], GREEN if my_ready else ORANGE, (16, 58, 42) if my_ready else PANEL_BG)
            else:
                draw_aaa_btn(canvas, pr, pt, fonts["tiny"], CYAN if pt == "SHIP" else GOLD)
        draw_aaa_btn(canvas, chat_btn, "CHAT KEYBOARD", fonts["tiny"], GOLD)
        mic_w = time.monotonic() < voice.perm_warn_until
        draw_aaa_btn(canvas, mic_btn, "GRANT MIC!" if mic_w else f"MIC:{voice.mic_mode}", fonts["tiny"], RED if mic_w else (GREEN if voice.mic_mode != "OFF" else GRAY))
        draw_aaa_btn(canvas, spk_btn, "SPK:OFF" if voice.spk_muted else "SPK:ON", fonts["tiny"], RED if voice.spk_muted else CYAN)
        if role == "host":
            rdy_cnt = sum(1 for sl in sess.clients if sl in sess.slots_meta and sess.slots_meta[sl].get("ready", True))
            can_go = len(sess.clients) >= 1 and rdy_cnt == len(sess.clients)
            hlbl = f"START {1 + len(sess.clients)}P SQUAD MATCH >" if can_go else (f"WAIT READY ({rdy_cnt}/{len(sess.clients)})" if sess.clients else "WAITING FOR 1+ SQUADMATE...")
            draw_aaa_btn(canvas, launch_r, hlbl, fonts["h2"], GREEN if can_go else (GOLD if sess.clients else GRAY), (20, 128, 74) if can_go else PANEL_BG, shimmer_t=pulse if can_go else 0.0)
        elif role == "client":
            draw_aaa_btn(canvas, launch_r, "READY ✓ (TAP UNREADY)" if my_ready else "TAP READY TO LOCK IN >", fonts["ui_bold"], GOLD if my_ready else GREEN, (42, 34, 18) if my_ready else (16, 62, 44), shimmer_t=0.0 if my_ready else pulse)
        else:
            draw_aaa_btn(canvas, launch_r, status, fonts["small"], RED if ("FAILED" in status or host_dropped) else GOLD)

        room_btns, cls_d = [], None
        if d_anim > 0.04:
            dx_n = int((1.0 - d_anim) * -510); dbox = pygame.Rect(38 + dx_n, 184, 480, 512)
            canvas.blit(dim_veil, (0, 0)); draw_aaa_card(canvas, dbox, CYAN, True, 16, 252)
            cls_d = pygame.Rect(dbox.right - 98, dbox.y + 8, 82, 32); draw_aaa_btn(canvas, cls_d, "HIDE", fonts["tiny"], GRAY)
            if role != "host":
                draw_aaa_btn(canvas, host_r.move(dx_n, 0), "CREATE 4P SQUAD ROOM", fonts["ui_bold"], GREEN, (16, 54, 42), icon="wifi", icon_surf=lan_ic)
                ip_box = pygame.Rect(58 + dx_n, 256, 440, 44); draw_glass_panel(canvas, ip_box, CYAN, 220, 10)
                it = fit_surf(ip_str or "_", fonts["h2"], WHITE, ip_box.width - 24); canvas.blit(it, (ip_box.centerx - it.get_width() // 2, ip_box.centery - it.get_height() // 2))
                draw_aaa_btn(canvas, join_r.move(dx_n, 0), "CONNECTING..." if connecting else "JOIN HOST IP >", fonts["ui_bold"], ORANGE if connecting else CYAN)
                for kr, k in zip(key_rects, keys): draw_aaa_btn(canvas, kr.move(dx_n, 0), k, fonts["ui_bold"], RED if k == "DEL" else GRAY)
                nb = pygame.Rect(58 + dx_n, 560, 440, 122); draw_aaa_card(canvas, nb, GREEN, False, 12, 210)'''

replace_exact("ui_lan_lobby.py", OLD_LAN_BTNS, NEW_LAN_BTNS, "rdy_cnt = sum(1 for sl in sess.clients")

OLD_LAN_EVENTS = r'''            elif role == "host" and hit_tap(launch_r, tap) and len(sess.clients) >= 1:
                sess.send_start_match(lan_modes[lm_idx][0], arenas[ar_idx])
                p2_s = next((v.get("ship", p1_ship) for k, v in sess.slots_meta.items() if k != 1), p1_ship)
                pm = dict(sess.slots_meta.get(2, {"ship": p2_s})); pm["eff_lan_mode"], pm["slots"], pm["my_slot"] = lan_modes[lm_idx][0], dict(sess.slots_meta), 1
                sfx.play("win"); return sess, "host", p2_s, arenas[ar_idx], pm
            elif drawer_open:
                if cls_d and hit_tap(cls_d, tap): drawer_open = False; sfx.play("click"); continue
                if role != "host" and hit_tap(host_r, tap) and not connecting:
                    hm = _build_local_meta(db, p1_ship, arenas[ar_idx], lan_modes[lm_idx][0])
                    if sess.host(f"{hm['name']}'S SQUAD", hm, lan_modes[lm_idx][0], arenas[ar_idx]):
                        role, drawer_open, status = "host", False, f"HOSTING ON {sess.local_ip}"; sfx.play("win")
                    else: status = f"HOST ERR: {sess.error}"
                elif role is None and hit_tap(join_r, tap) and not connecting and ip_str:
                    connecting, status = True, f"CONNECTING TO {ip_str}..."; sess.connect_async(ip_str); sfx.play("click")
                for rr, rip in room_btns:
                    if hit_tap(rr, tap) and not connecting: ip_str, connecting, status = rip, True, f"CONNECTING TO {rip}..."; sess.connect_async(rip); sfx.play("click")
                for kr, k in zip(key_rects, keys):
                    if role is None and hit_tap(kr, tap) and not connecting: ip_str = ip_str[:-1] if k == "DEL" else (ip_str + k if len(ip_str) < 15 else ip_str); sfx.play("click")
            elif hit_tap(mic_btn, tap): voice.toggle_mic_quick(); sfx.play("click")
            elif hit_tap(spk_btn, tap): voice.toggle_speaker(); sfx.play("click")
            elif hit_tap(chat_btn, tap):
                sfx.play("click"); txt = chat_keyboard_modal(screen, canvas, viewport, clock, fonts, sfx, "LAN SQUAD CHAT")
                if txt == QUIT_TOKEN: voice.stop(); sess.close(); return QUIT_TOKEN
                if txt and sess.connected: sess.send_chat(db.get("callsign") or "PILOT", txt)
                elif txt: lobby_pings[1] = [txt, 220]
            else:
                for pr, pt in ping_btns:
                    if hit_tap(pr, tap):
                        if pt == "SHIP":
                            p1_ship = unlocked[(unlocked.index(p1_ship) + 1) % len(unlocked)]; db["last_ship"] = p1_ship; save_db(db)
                            hm = _build_local_meta(db, p1_ship, arenas[ar_idx], lan_modes[lm_idx][0])
                            if role == "host": sess.slots_meta[1] = hm; sess._broadcast_lobby()
                            elif role == "client" and sess.connected: sess.send_meta(hm)
                        elif sess.connected: sess.send_ping(pt)
                        sfx.play("click"); break'''

NEW_LAN_EVENTS = r'''            elif last_join_ip and role is None and not connecting and hit_tap(retry_r, tap):
                host_dropped, connecting, status = False, True, f"RETRYING {last_join_ip}..."
                sess.connect_async(last_join_ip); sfx.play("click")
            elif role == "host" and hit_tap(launch_r, tap) and len(sess.clients) >= 1 and all(sl in sess.slots_meta and sess.slots_meta[sl].get("ready", True) for sl in sess.clients):
                sess.send_start_match(lan_modes[lm_idx][0], arenas[ar_idx])
                p2_s = next((v.get("ship", p1_ship) for k, v in sess.slots_meta.items() if k != 1), p1_ship)
                pm = dict(sess.slots_meta.get(2, {"ship": p2_s})); pm["eff_lan_mode"], pm["slots"], pm["my_slot"] = lan_modes[lm_idx][0], dict(sess.slots_meta), 1
                sfx.play("win"); return sess, "host", p2_s, arenas[ar_idx], pm
            elif role == "client" and hit_tap(launch_r, tap):
                my_ready = not my_ready
                sess.send_meta(_build_local_meta(db, p1_ship, arenas[ar_idx], lan_modes[lm_idx][0], ready=my_ready))
                sfx.play("click")
            elif drawer_open:
                if cls_d and hit_tap(cls_d, tap): drawer_open = False; sfx.play("click"); continue
                if role != "host" and hit_tap(host_r, tap) and not connecting:
                    host_dropped = False
                    hm = _build_local_meta(db, p1_ship, arenas[ar_idx], lan_modes[lm_idx][0], ready=True)
                    if sess.host(f"{hm['name']}'S SQUAD", hm, lan_modes[lm_idx][0], arenas[ar_idx]):
                        role, drawer_open, status = "host", False, f"HOSTING ON {sess.local_ip}"; sfx.play("win")
                    else: status = f"HOST ERR: {sess.error}"
                elif role is None and hit_tap(join_r, tap) and not connecting and ip_str:
                    host_dropped, last_join_ip, connecting, status = False, ip_str, True, f"CONNECTING TO {ip_str}..."
                    sess.connect_async(ip_str); sfx.play("click")
                for rr, rip in room_btns:
                    if hit_tap(rr, tap) and not connecting:
                        host_dropped, last_join_ip, ip_str, connecting, status = False, rip, rip, True, f"CONNECTING TO {rip}..."
                        sess.connect_async(rip); sfx.play("click")
                for kr, k in zip(key_rects, keys):
                    if role is None and hit_tap(kr, tap) and not connecting: ip_str = ip_str[:-1] if k == "DEL" else (ip_str + k if len(ip_str) < 15 else ip_str); sfx.play("click")
            elif hit_tap(mic_btn, tap): voice.toggle_mic_quick(); sfx.play("click")
            elif hit_tap(spk_btn, tap): voice.toggle_speaker(); sfx.play("click")
            elif hit_tap(chat_btn, tap):
                sfx.play("click"); txt = chat_keyboard_modal(screen, canvas, viewport, clock, fonts, sfx, "LAN SQUAD CHAT")
                if txt == QUIT_TOKEN: voice.stop(); sess.close(); return QUIT_TOKEN
                if txt and sess.connected: sess.send_chat(db.get("callsign") or "PILOT", txt)
                elif txt: lobby_pings[1] = [txt, 220]
            else:
                for pr, pt in ping_btns:
                    if hit_tap(pr, tap):
                        if pt == "READY!" and role == "client":
                            my_ready = not my_ready
                            sess.send_meta(_build_local_meta(db, p1_ship, arenas[ar_idx], lan_modes[lm_idx][0], ready=my_ready))
                        elif pt == "SHIP":
                            p1_ship = unlocked[(unlocked.index(p1_ship) + 1) % len(unlocked)]; db["last_ship"] = p1_ship; save_db(db)
                            hm = _build_local_meta(db, p1_ship, arenas[ar_idx], lan_modes[lm_idx][0], ready=True if role == "host" else my_ready)
                            if role == "host": sess.slots_meta[1] = hm; sess._broadcast_lobby()
                            elif role == "client" and sess.connected: sess.send_meta(hm)
                        elif sess.connected: sess.send_ping(pt)
                        sfx.play("click"); break'''

replace_exact("ui_lan_lobby.py", OLD_LAN_EVENTS, NEW_LAN_EVENTS, "elif last_join_ip and role is None and not connecting")

OLD_ONL_HDR = r'''from ui_kit import UITapTracker, draw_aaa_btn, draw_aaa_card, draw_glass_panel, draw_safe_header, fit_surf, hit_tap, chat_keyboard_modal
from voice_chat import get_voice_chat

ONLINE_MODES = ("DUEL", "COOP_WAVE", "BOSS_RAID", "COOP_CAMP", "TDM_2V2")'''

NEW_ONL_HDR = r'''from platform_android import get_display_cutout_insets
from ui_kit import UITapTracker, draw_aaa_btn, draw_aaa_card, draw_glass_panel, draw_safe_header, fit_surf, hit_tap, chat_keyboard_modal
from voice_chat import get_voice_chat

ONLINE_MODES = ("DUEL", "COOP_WAVE", "BOSS_RAID", "COOP_CAMP", "TDM_2V2")
ONLINE_STEPS = ("RESOLVING", "CONNECTING", "HANDSHAKE", "SYNCING", "LIVE")


def online_stepper_state(sess):
    err = str(getattr(sess, "error", "") or "")
    stg = sess.get_conn_stage()
    if stg == "FAILED":
        return -1, "FAILED", err[:34].upper() or "CONNECTION FAILED", RED
    if err.startswith("RECONNECTING"):
        return 1, "CONNECTING", err[:34].upper(), ORANGE
    idx = ONLINE_STEPS.index(stg) if stg in ONLINE_STEPS else 0
    col = GREEN if stg == "LIVE" else (GOLD if stg in ("HANDSHAKE", "SYNCING") else CYAN)
    return idx, stg, "", col'''

replace_exact("ui_world_online.py", OLD_ONL_HDR, NEW_ONL_HDR, "def online_stepper_state(")

OLD_ONL_META = r'''def build_online_meta(db, ship, arena_mode, lan_mode, dev_id):
    return {
        "name": _callsign(db, dev_id), "ship": ship, "arena": arena_mode, "lan_mode": map_online_mode(lan_mode),
        "skin": db.get("equipped_skin", "default"), "trail": db.get("equipped_trail", "default"),
        "pilot": db.get("equipped_pilot", "pilot_nova"), "pet": db.get("equipped_pet", "wingman"),
        "chips": db.get("equipped_chips", []), "upgrades": get_ship_upgrades(db, ship),
    }'''

NEW_ONL_META = r'''def build_online_meta(db, ship, arena_mode, lan_mode, dev_id, ready=True):
    return {
        "name": _callsign(db, dev_id), "ship": ship, "arena": arena_mode, "lan_mode": map_online_mode(lan_mode),
        "skin": db.get("equipped_skin", "default"), "trail": db.get("equipped_trail", "default"),
        "pilot": db.get("equipped_pilot", "pilot_nova"), "pet": db.get("equipped_pet", "wingman"),
        "chips": db.get("equipped_chips", []), "upgrades": get_ship_upgrades(db, ship), "ready": bool(ready),
    }'''

replace_exact("ui_world_online.py", OLD_ONL_META, NEW_ONL_META, 'ready=True):')

OLD_ONL_INIT = r'''    sess, my_meta = OnlineSession(), build_online_meta(db, cur_ship, arena, eff_mode, dev_id)'''
NEW_ONL_INIT = r'''    l_in, _, r_in, _ = get_display_cutout_insets()
    sx_pad = max(44, min(68, l_in + 16 if l_in else 44))
    rx_pad = max(44, min(68, r_in + 16 if r_in else 44))
    my_ready = (info["role"] == "host")
    host_lost, host_lost_msg = False, ""
    lost_ok_r = pygame.Rect(WIDTH // 2 - 140, HEIGHT // 2 + 40, 280, 54)
    sess, my_meta = OnlineSession(), build_online_meta(db, cur_ship, arena, eff_mode, dev_id, ready=my_ready)'''

replace_exact("ui_world_online.py", OLD_ONL_INIT, NEW_ONL_INIT, "host_lost, host_lost_msg = False")

OLD_ONL_DROP = r'''        if info["role"] == "client" and ((saw_host and 1 not in sess.clients) or (1 not in sess.clients and time.monotonic() > wait_host_by)):
            lobby._set_toast("HOST LEFT ROOM" if saw_host else "ROOM TIMED OUT", 3.5); break'''

NEW_ONL_DROP = r'''        if not host_lost and info["role"] == "client" and ((saw_host and 1 not in sess.clients) or (1 not in sess.clients and time.monotonic() > wait_host_by)):
            host_lost = True
            host_lost_msg = "HOST DISCONNECTED FROM ROOM" if saw_host else "ROOM TIMED OUT"
            lobby._set_toast(host_lost_msg, 3.5)'''

replace_exact("ui_world_online.py", OLD_ONL_DROP, NEW_ONL_DROP, 'host_lost_msg = "HOST DISCONNECTED')

OLD_ONL_DRAW_SLOTS = r'''        spk_map = {sl: lv for sl, _, lv in voice.get_active_speakers()}
        for sl in range(1, 5):
            sr = pygame.Rect(44 + (sl - 1) * 304, 150, 286, 392); smeta = sess.slots_meta.get(sl)
            scol = GREEN if sl in spk_map else ((CYAN, ORANGE, GOLD, MAGENTA)[sl - 1] if smeta else GRAY)
            draw_aaa_card(canvas, sr, scol, bool(smeta), 16, 232 if smeta else 150)
            draw_aaa_btn(canvas, pygame.Rect(sr.x + 14, sr.y + 12, sr.width - 28, 32), f"P{sl} • {'SPEAKING' if sl in spk_map else ('READY' if smeta else 'OPEN')}", fonts["small"], scol)'''

NEW_ONL_DRAW_SLOTS = r'''        os_idx, os_lbl, os_err, os_col = online_stepper_state(sess)
        sbar = pygame.Rect(sx_pad, 146, WIDTH - sx_pad - rx_pad, 30)
        draw_glass_panel(canvas, sbar, os_col, 200, 8)
        ox_c = sbar.x + 12
        for si, snm in enumerate(ONLINE_STEPS):
            sc_i = RED if os_idx < 0 else (GREEN if si < os_idx else (os_col if si == os_idx else GRAY))
            ss = fit_surf(snm, fonts["tiny"], sc_i, 120)
            canvas.blit(ss, (ox_c, sbar.centery - ss.get_height() // 2))
            ox_c += ss.get_width() + 8
            if si < len(ONLINE_STEPS) - 1:
                arr = fonts["tiny"].render(">", True, GRAY)
                canvas.blit(arr, (ox_c, sbar.centery - arr.get_height() // 2))
                ox_c += 16
        rtt_o = f"RTT: {sess.rtt_ms}MS" if getattr(sess, "rtt_ms", 0) > 0 else "RTT: --"
        rtt_oc = GREEN if 0 < getattr(sess, "rtt_ms", 0) < 90 else (GOLD if getattr(sess, "rtt_ms", 0) < 180 else GRAY)
        rs_s = fit_surf(os_err or rtt_o, fonts["tiny"], RED if os_idx < 0 else (ORANGE if os_err else rtt_oc), max(80, sbar.right - ox_c - 16))
        canvas.blit(rs_s, (sbar.right - rs_s.get_width() - 14, sbar.centery - rs_s.get_height() // 2))

        spk_map = {sl: lv for sl, _, lv in voice.get_active_speakers()}
        for sl in range(1, 5):
            sr = pygame.Rect(44 + (sl - 1) * 304, 184, 286, 358); smeta = sess.slots_meta.get(sl)
            rdy_s = smeta.get("ready", True) if smeta else False
            scol = GREEN if sl in spk_map else (ORANGE if (smeta and not rdy_s and sl != 1) else ((CYAN, ORANGE, GOLD, MAGENTA)[sl - 1] if smeta else GRAY))
            draw_aaa_card(canvas, sr, scol, bool(smeta), 16, 232 if smeta else 150)
            s_tag = "SPEAKING" if sl in spk_map else ("HOST" if sl == 1 else (("READY" if rdy_s else "NOT READY") if smeta else "OPEN"))
            draw_aaa_btn(canvas, pygame.Rect(sr.x + 14, sr.y + 12, sr.width - 28, 32), f"P{sl} • {s_tag}", fonts["small"], scol)'''

replace_exact("ui_world_online.py", OLD_ONL_DRAW_SLOTS, NEW_ONL_DRAW_SLOTS, "sbar = pygame.Rect(sx_pad, 146")

OLD_ONL_GO = r'''        meta_ready = bool(sess.clients) and all(sl in sess.slots_meta for sl in sess.clients)
        can_start = info["role"] == "host" and st == "ROOM_READY" and len(sess.clients) >= 1 and meta_ready
        if can_start:
            draw_aaa_btn(canvas, go_r, "START MATCH >", fonts["ui_bold"], GREEN, (16, 68, 44), shimmer_t=pulse)
        elif st == "FAILED":
            draw_aaa_btn(canvas, go_r, f"RETRY ({sess.error[:12]})", fonts["tiny"], ORANGE, (48, 28, 16))
        elif info["role"] == "host" and len(sess.clients) >= 1 and not meta_ready:
            draw_aaa_btn(canvas, go_r, "SYNCING SQUAD...", fonts["small"], GOLD)
        else:
            draw_aaa_btn(canvas, go_r, "WAITING FOR FRIEND..." if st in ("WAITING_HOST", "ROOM_READY", "CONNECTED") else "CONNECTING...", fonts["small"], CYAN)
        draw_aaa_btn(canvas, cancel_r, "LEAVE", fonts["ui_bold"], RED)'''

NEW_ONL_GO = r'''        meta_ready = bool(sess.clients) and all(sl in sess.slots_meta for sl in sess.clients)
        rdy_cnt = sum(1 for sl in sess.clients if sl in sess.slots_meta and sess.slots_meta[sl].get("ready", True))
        all_ready = meta_ready and rdy_cnt == len(sess.clients)
        can_start = info["role"] == "host" and st == "ROOM_READY" and len(sess.clients) >= 1 and all_ready
        if can_start:
            draw_aaa_btn(canvas, go_r, "START MATCH >", fonts["ui_bold"], GREEN, (16, 68, 44), shimmer_t=pulse)
        elif st == "FAILED":
            draw_aaa_btn(canvas, go_r, "RETRY CONNECT", fonts["small"], ORANGE, (48, 28, 16))
        elif info["role"] == "host" and len(sess.clients) >= 1 and not meta_ready:
            draw_aaa_btn(canvas, go_r, "SYNCING SQUAD...", fonts["small"], GOLD)
        elif info["role"] == "host" and len(sess.clients) >= 1 and not all_ready:
            draw_aaa_btn(canvas, go_r, f"WAIT READY ({rdy_cnt}/{len(sess.clients)})", fonts["small"], GOLD)
        elif info["role"] == "client" and 1 in sess.clients:
            draw_aaa_btn(canvas, go_r, "READY ✓ (UNREADY)" if my_ready else "TAP TO READY >", fonts["small"], GOLD if my_ready else GREEN, (42, 34, 18) if my_ready else (16, 62, 44))
        else:
            draw_aaa_btn(canvas, go_r, "WAITING FOR FRIEND..." if st in ("WAITING_HOST", "ROOM_READY", "CONNECTED") else "CONNECTING...", fonts["small"], CYAN)
        draw_aaa_btn(canvas, cancel_r, "LEAVE", fonts["ui_bold"], RED)
        if host_lost:
            mbox = pygame.Rect(WIDTH // 2 - 270, HEIGHT // 2 - 110, 540, 220)
            draw_aaa_card(canvas, mbox, RED, True, 16, 248)
            ht = fit_surf(host_lost_msg, fonts["h2"], RED, 490)
            canvas.blit(ht, (mbox.centerx - ht.get_width() // 2, mbox.y + 42))
            draw_aaa_btn(canvas, lost_ok_r, "RETURN TO MENU", fonts["ui_bold"], GOLD)'''

replace_exact("ui_world_online.py", OLD_ONL_GO, NEW_ONL_GO, "all_ready = meta_ready and rdy_cnt")

OLD_ONL_TAP = r'''        if tap:
            if inv_open:'''

NEW_ONL_TAP = r'''        if tap:
            if host_lost:
                if hit_tap(lost_ok_r, tap) or hit_tap(cancel_r, tap) or hit_tap(back_r, tap):
                    break
                continue
            if inv_open:'''

replace_exact("ui_world_online.py", OLD_ONL_TAP, NEW_ONL_TAP, "if hit_tap(lost_ok_r, tap)")

OLD_ONL_REJOIN = r'''                cur_ship = unlocked[(unlocked.index(cur_ship) + 1) % len(unlocked)]
                db["last_ship"] = cur_ship; save_db(db); my_meta = build_online_meta(db, cur_ship, arena, eff_mode, dev_id)'''

NEW_ONL_REJOIN = r'''                cur_ship = unlocked[(unlocked.index(cur_ship) + 1) % len(unlocked)]
                db["last_ship"] = cur_ship; save_db(db); my_meta = build_online_meta(db, cur_ship, arena, eff_mode, dev_id, ready=my_ready)'''

replace_exact("ui_world_online.py", OLD_ONL_REJOIN, NEW_ONL_REJOIN, "save_db(db); my_meta = build_online_meta(db, cur_ship, arena, eff_mode, dev_id, ready=my_ready)")

OLD_ONL_RETRY = r'''            elif st == "FAILED" and hit_tap(go_r, tap):
                sess.open_room(info["room_id"], info["role"], info["my_slot"], my_meta, eff_mode, arena, hk=str(info.get("hk", ""))); sfx.play("click")'''

NEW_ONL_RETRY = r'''            elif st == "FAILED" and hit_tap(go_r, tap):
                my_ready = (info["role"] == "host")
                my_meta["ready"] = my_ready
                sess.open_room(info["room_id"], info["role"], info["my_slot"], my_meta, eff_mode, arena, hk=str(info.get("hk", ""))); sfx.play("click")
            elif info["role"] == "client" and 1 in sess.clients and hit_tap(go_r, tap):
                my_ready = not my_ready
                my_meta["ready"] = my_ready
                sess._my_meta = dict(my_meta); sess.slots_meta[sess.my_slot] = dict(my_meta)
                sess.send_meta(my_meta); sfx.play("click")'''

replace_exact("ui_world_online.py", OLD_ONL_RETRY, NEW_ONL_RETRY, 'elif info["role"] == "client" and 1 in sess.clients and hit_tap(go_r, tap):')
PYEOF

echo "[COMPILE] Compiling all root Python files..."
python3 -m py_compile *.py
echo "[PASS] py_compile passed on all root .py files"

if command -v node >/dev/null 2>&1; then
  node --check cloudflare_online/worker.js
  node --check cloudflare_worker/worker.js
  echo "[PASS] node --check passed on Cloudflare workers"
else
  echo "[SKIP] node not installed; skipped worker.js syntax check"
fi

echo "[TEST] Running Termux-safe P2B behavioral smoke tests..."
python3 - << 'PYEOF'
import sys
import types

has_real_pygame = True
try:
    import pygame
except ImportError:
    has_real_pygame = False
    pg = types.ModuleType("pygame")
    pg.K_w, pg.K_s, pg.K_a, pg.K_d = 119, 115, 97, 100
    pg.K_SPACE, pg.K_e, pg.K_q = 32, 101, 113
    pg.K_UP, pg.K_DOWN, pg.K_LEFT, pg.K_RIGHT = 273, 274, 276, 275
    pg.K_RETURN, pg.K_SLASH, pg.K_PERIOD = 13, 47, 46
    pg.K_ESCAPE, pg.K_LSHIFT, pg.K_r, pg.K_p = 27, 304, 114, 112
    pg.QUIT, pg.KEYDOWN, pg.KEYUP = 256, 768, 769
    pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP, pg.MOUSEMOTION, pg.MOUSEWHEEL = 1025, 1026, 1024, 1027
    pg.FINGERDOWN, pg.FINGERUP, pg.FINGERMOTION = 1792, 1793, 1794
    pg.VIDEORESIZE = 32770
    pg.APP_WILLENTERBACKGROUND, pg.APP_DIDENTERBACKGROUND = 260, 261
    pg.APP_WILLENTERFOREGROUND, pg.APP_DIDENTERFOREGROUND = 262, 263
    pg.SRCALPHA, pg.BLEND_RGB_ADD = 65536, 1
    class _Rect:
        def __init__(self, x, y=0, w=0, h=0):
            if isinstance(x, _Rect): self.x, self.y, self.width, self.height = x.x, x.y, x.width, x.height
            elif isinstance(x, (tuple, list)): self.x, self.y, self.width, self.height = x
            else: self.x, self.y, self.width, self.height = int(x), int(y), int(w), int(h)
        w = property(lambda s: s.width)
        h = property(lambda s: s.height)
        right = property(lambda s: s.x + s.width)
        bottom = property(lambda s: s.y + s.height)
        centerx = property(lambda s: s.x + s.width // 2)
        centery = property(lambda s: s.y + s.height // 2)
        center = property(lambda s: (s.centerx, s.centery))
        topleft = property(lambda s: (s.x, s.y))
        size = property(lambda s: (s.width, s.height))
        def move(self, dx, dy): return _Rect(self.x + dx, self.y + dy, self.width, self.height)
        def inflate(self, dx, dy): return _Rect(self.x - dx // 2, self.y - dy // 2, self.width + dx, self.height + dy)
        def collidepoint(self, px, py): return self.x <= px < self.x + self.width and self.y <= py < self.y + self.height
        def clip(self, o):
            x0, y0 = max(self.x, o.x), max(self.y, o.y)
            return _Rect(x0, y0, max(0, min(self.right, o.right) - x0), max(0, min(self.bottom, o.bottom) - y0))
    class _Surf:
        def __init__(self, sz=(64, 64), flags=0): self._sz = tuple(sz)
        def get_size(self): return self._sz
        def get_width(self): return self._sz[0]
        def get_height(self): return self._sz[1]
        def get_rect(self, **kw):
            r = _Rect(0, 0, *self._sz)
            if "center" in kw: r.x, r.y = kw["center"][0] - r.width // 2, kw["center"][1] - r.height // 2
            return r
        def fill(self, *a, **kw): pass
        def blit(self, *a, **kw): pass
        def copy(self): return _Surf(self._sz)
        def convert(self): return self
        def convert_alpha(self): return self
        def set_alpha(self, *a): pass
        def set_clip(self, *a): pass
        def get_clip(self): return None
        def subsurface(self, r): return _Surf((r[2], r[3]))
    pg.Rect, pg.Surface = _Rect, _Surf
    pg.draw = types.SimpleNamespace(**{fn: (lambda *a, **kw: None) for fn in ("rect", "circle", "line", "lines", "polygon", "arc", "ellipse")})
    pg.transform = types.SimpleNamespace(smoothscale=lambda s, sz: _Surf(sz), scale=lambda s, sz, d=None: _Surf(sz), rotate=lambda s, a: _Surf(s.get_size()), rotozoom=lambda s, a, sc: _Surf(s.get_size()))
    pg.font = types.SimpleNamespace(Font=lambda *a: types.SimpleNamespace(render=lambda *x: _Surf((40, 20)), size=lambda t: (len(t) * 10, 20)), match_font=lambda *a, **kw: None)
    pg.time = types.SimpleNamespace(get_ticks=lambda: 1000, wait=lambda ms: None, Clock=lambda: None)
    pg.display = types.SimpleNamespace(get_surface=lambda: None)
    pg.event = types.SimpleNamespace(get=lambda: [], clear=lambda: None)
    pg.mixer = types.SimpleNamespace(get_init=lambda: None)
    pg.image = types.SimpleNamespace(fromstring=lambda *a: _Surf((64, 64)))
    pg.mask = types.SimpleNamespace(from_surface=lambda s: types.SimpleNamespace(to_surface=lambda **kw: _Surf(s.get_size())))
    pg.error = RuntimeError
    sys.modules["pygame"] = pg
    pygame = pg

from entities import Spaceship
from net_lan import LanSession
from net_online import OnlineSession
from ui_lan_lobby import lan_stepper_state
from ui_world_online import online_stepper_state
import progression
from shop_ui import clamp_pass_scroll
from ui_kit import ScrollView, hit_tap

ds = pygame.Surface((210, 210))
fa = {"ship_first.png": (ds, ds, ds, ds, {}, {})}
for sd_b in ("left", "p1", "p3"):
    assert Spaceship(fa, 100, 100, "ship_first.png", sd_b).angle == 0.0
for sd_r in ("right", "p2", "p4"):
    assert Spaceship(fa, 100, 100, "ship_first.png", sd_r).angle == 180.0
print("[PASS] entities.Spaceship angle uses is_blue_side for left/p1/p3 vs right/p2/p4")

ls = LanSession()
ls.udp_sock = object()
assert lan_stepper_state(ls, None, False)[1] == "DISCOVERING"
assert lan_stepper_state(ls, None, True)[1] == "CONNECTING"
ls.role, ls.connected, ls.my_slot = "client", True, 2
assert lan_stepper_state(ls, "client", False)[1] == "HANDSHAKE"
ls.slots_meta[1] = {"name": "HOST"}
assert lan_stepper_state(ls, "client", False)[1] == "SYNCING"
ls.slots_meta[2] = {"name": "P2"}
assert lan_stepper_state(ls, "client", False)[1] == "LIVE"
assert lan_stepper_state(ls, None, False, host_dropped=True)[1] == "FAILED"
ls.close()
assert ls.rtt_ms == 0 and ls.role is None
print("[PASS] ui_lan_lobby stepper states + close() teardown")

osess = OnlineSession()
osess.role, osess.my_slot = "client", 2
osess.ws = types.SimpleNamespace(state="CONNECTING", stage="RESOLVING", error="", close=lambda: None)
assert online_stepper_state(osess)[1] == "RESOLVING"
osess.ws.stage = "CONNECTING"
assert online_stepper_state(osess)[1] == "CONNECTING"
osess.ws.state = "OPEN"
assert online_stepper_state(osess)[1] == "HANDSHAKE"
osess.connected = True
assert online_stepper_state(osess)[1] == "SYNCING"
osess.slots_meta[1] = {"name": "HOST"}
osess._host_confirmed_me = True
assert online_stepper_state(osess)[1] == "LIVE"
osess._manual_close = True
osess.ws.state, osess.ws.error = "FAILED", "TIMEOUT"
assert online_stepper_state(osess)[1] == "FAILED"
osess.close()
assert osess.get_conn_stage() == "IDLE" and osess.rtt_ms == 0
print("[PASS] ui_world_online stepper states + close() teardown")

orig_save = progression.save_db
progression.save_db = lambda *a: None
try:
    db_p = {"pilot_pass_xp": 6000, "claimed_pass_tiers": [1], "shards": 0, "gems": 0, "vip_pass": False}
    tiers = progression.get_pilot_pass_tiers(db_p)
    assert len(tiers) == 20 and tiers[0]["claimed"] and not tiers[19]["claimed"] and tiers[19]["amount"] == 40
    ok_20, _ = progression.claim_pass_tier(db_p, 20)
    assert ok_20 and db_p["gems"] == 40
finally:
    progression.save_db = orig_save

sc_0, max_sc = clamp_pass_scroll(-50, 1176, 20)
sc_end, _ = clamp_pass_scroll(99999, 1176, 20)
assert sc_0 == 0.0 and sc_end == max_sc and max_sc > 2000.0
psv = ScrollView(pygame.Rect(52, 492, 1176, 174), horiz=True)
psv.set_content_size(20 * 196 - 12)
assert psv.max_scroll == max_sc
offscreen_btn = pygame.Rect(-100, 520, 150, 36)
assert not hit_tap(offscreen_btn, ((20, 535), (20, 535)), slop=6, clip_rect=psv.rect)
print("[PASS] progression + shop_ui Pilot Pass Tiers 1..20 scroll & clip guard")

if not has_real_pygame:
    print("[SKIP] Full SDL2 lobby/shop render frames (needs real pygame)")
PYEOF

trap - ERR
echo "[DONE] upgrade_p2b_lobbies_pass.sh completed cleanly."