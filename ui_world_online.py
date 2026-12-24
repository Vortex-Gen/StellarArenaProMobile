import time, pygame
from assets_loader import draw_screen_bg
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GOLD, GREEN, RED, WHITE, GRAY, SHIP_CONFIG
from lifecycle import QUIT_TOKEN
from net_online import OnlineSession, get_world_lobby
from progression import get_rank_info, get_ship_upgrades
from ui_kit import UITapTracker, draw_aaa_btn, draw_aaa_card, draw_glass_panel, fit_surf, hit_tap

ONLINE_MODES = ("DUEL", "COOP_WAVE", "BOSS_RAID", "COOP_CAMP", "TDM_2V2")
_MODE_LBL = {
    "DUEL": "1V1 DUEL", "COOP_WAVE": "CO-OP WAVES",
    "BOSS_RAID": "BOSS RAID", "COOP_CAMP": "CO-OP CAMP", "TDM_2V2": "2V2 BRAWL",
}
_INV_SEEN = {}

def map_online_mode(mode_id):
    m = str(mode_id or "").upper()
    if m in ONLINE_MODES: return m
    if m in ("WAVE", "LAN"): return "COOP_WAVE"
    if m == "BOSS_RUSH": return "BOSS_RAID"
    if m == "CAMPAIGN": return "COOP_CAMP"
    return "DUEL"

def _callsign(db, dev_id):
    return str(db.get("callsign") or f"ACE-{dev_id[:4]}")[:12]

def build_online_meta(db, ship, arena_mode, lan_mode, dev_id):
    return {
        "name": _callsign(db, dev_id), "ship": ship, "arena": arena_mode,
        "lan_mode": map_online_mode(lan_mode),
        "skin": db.get("equipped_skin", "default"), "trail": db.get("equipped_trail", "default"),
        "pilot": db.get("equipped_pilot", "pilot_nova"), "pet": db.get("equipped_pet", "wingman"),
        "chips": db.get("equipped_chips", []), "upgrades": get_ship_upgrades(db, ship),
    }

def sync_lobby_profile(db, ship, status="IDLE", dev_id=""):
    lobby = get_world_lobby()
    lobby.start()
    rp = int(db.get("rank_rp", 0) or 0)
    rank = get_rank_info(rp)[0]
    lobby.set_profile(dev_id, _callsign(db, dev_id), ship, rank, rp, status)
    return lobby

def draw_invite_popup(canvas, fonts, incoming, acc_r, dec_r):
    if not incoming: return
    iid = str(incoming.get("id", ""))
    now = time.monotonic()
    if iid not in _INV_SEEN:
        _INV_SEEN.clear(); _INV_SEEN[iid] = now
    left = max(0, 15 - int(now - _INV_SEEN[iid]))
    box = pygame.Rect(WIDTH // 2 - 250, HEIGHT // 2 - 115, 500, 230)
    draw_aaa_card(canvas, box, GOLD, True, 16, 248)
    ml = _MODE_LBL.get(map_online_mode(incoming.get("mode")), "1V1 DUEL")
    t1 = fit_surf("BATTLE INVITE", fonts["h2"], GOLD, 456)
    t2 = fit_surf(f"FROM {str(incoming.get('from_name', 'PILOT')).upper()} ({incoming.get('from_rank', 'BRONZE')})", fonts["ui_bold"], WHITE, 456)
    t3 = fit_surf(f"{ml}  •  {str(incoming.get('arena', 'walls')).upper()}  •  {left}s", fonts["small"], CYAN, 456)
    canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 18))
    canvas.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 58))
    canvas.blit(t3, (box.centerx - t3.get_width() // 2, box.y + 94))
    draw_aaa_btn(canvas, acc_r, "ACCEPT", fonts["btn"], GREEN, (18, 76, 48))
    draw_aaa_btn(canvas, dec_r, "DECLINE", fonts["btn"], RED, (78, 22, 28))

def draw_world_drawer(canvas, fonts, snap, sv, panel_r, close_r, mode_r, invite_mode, invite_rects):
    draw_aaa_card(canvas, panel_r, CYAN, True, 16, 244)
    hdr = f"WORLD PLAYERS ({snap['count']})" if snap["online_ok"] else "WORLD OFFLINE"
    canvas.blit(fit_surf(hdr, fonts["h2"], GOLD if snap["online_ok"] else RED, 310), (panel_r.x + 18, panel_r.y + 14))
    draw_aaa_btn(canvas, close_r, "X", fonts["small"], RED)
    draw_aaa_btn(canvas, mode_r, f"INVITE MODE: {_MODE_LBL.get(invite_mode, invite_mode)}", fonts["tiny"], GOLD, (28, 38, 66))
    players = snap["players"]
    sv.rect = pygame.Rect(panel_r.x + 14, mode_r.bottom + 8, panel_r.width - 28, panel_r.bottom - mode_r.bottom - 52)
    sv.set_content_height(max(1, len(players) * 74))
    canvas.set_clip(sv.rect)
    invite_rects.clear()
    for i, p in enumerate(players):
        row = pygame.Rect(sv.rect.x, int(sv.rect.y + i * 74 - sv.scroll_y), sv.rect.width, 66)
        draw_glass_panel(canvas, row, CYAN, 195, 8)
        sh_nm = SHIP_CONFIG.get(p.get("ship"), {}).get("name", str(p.get("ship", "")).replace(".png", ""))[:10].upper()
        nm = fit_surf(f"{p.get('name', 'PILOT')}  [{p.get('rank', 'BRONZE')}]", fonts["ui_bold"], WHITE, row.width - 128)
        st = str(p.get("status", "IDLE"))
        sub = fit_surf(f"{st} • {sh_nm} • {p.get('rp', 0)} RP", fonts["tiny"], GREEN if st == "IDLE" else GOLD, row.width - 128)
        canvas.blit(nm, (row.x + 12, row.y + 10)); canvas.blit(sub, (row.x + 12, row.y + 38))
        dev = str(p.get("dev", ""))
        btn = pygame.Rect(row.right - 108, row.y + 14, 96, 38)
        if snap["pending_out"] == dev: draw_aaa_btn(canvas, btn, "SENT", fonts["tiny"], GOLD, PANEL_BG)
        elif st == "IDLE":
            draw_aaa_btn(canvas, btn, "INVITE", fonts["tiny"], GREEN, (18, 68, 44)); invite_rects.append((btn, dev))
        else: draw_aaa_btn(canvas, btn, "BUSY", fonts["tiny"], GRAY, PANEL_BG)
    canvas.set_clip(None)
    sv.draw_scrollbar(canvas, CYAN)
    if not players:
        msg = "NO OTHER PILOTS ONLINE" if snap["online_ok"] else "CHECK INTERNET CONNECTION"
        em = fit_surf(msg, fonts["small"], GRAY, sv.rect.width - 12)
        canvas.blit(em, (sv.rect.centerx - em.get_width() // 2, sv.rect.centery - 10))
    foot = snap["toast"] or snap["error"] or "AUTO-REFRESH 2.8S"
    canvas.blit(fit_surf(foot, fonts["tiny"], GOLD if snap["toast"] else GRAY, panel_r.width - 28), (panel_r.x + 16, panel_r.bottom - 34))

def world_invite_connect_screen(screen, canvas, viewport, clock, assets, db, sfx, info, ship, bg_idx, dev_id):
    fonts, tracker = assets["fonts"], UITapTracker()
    eff_mode = map_online_mode(info.get("mode"))
    arena = str(info.get("arena", "walls"))
    sess = OnlineSession()
    my_meta = build_online_meta(db, ship, arena, eff_mode, dev_id)
    sess.open_room(info["room_id"], info["role"], info["my_slot"], my_meta, eff_mode, arena)
    sync_lobby_profile(db, ship, "IN MATCH", dev_id)
    deadline, conn_at = time.monotonic() + 20.0, None
    cancel_r = pygame.Rect(WIDTH // 2 - 110, HEIGHT // 2 + 78, 220, 48)
    while time.monotonic() < deadline:
        sess.poll()
        st = sess.poll_connect()
        if st == "FAILED": break
        if st == "CONNECTED" and info["role"] == "host" and sess.connected:
            if conn_at is None: conn_at = time.monotonic()
            if 2 in sess.slots_meta or (time.monotonic() - conn_at > 1.8):
                sess.slots_meta[1] = my_meta
                if 2 not in sess.slots_meta:
                    sess.slots_meta[2] = dict(info.get("peer_meta") or {"ship": ship})
                sess.send_start_match(eff_mode, arena); sess.flush_tx_wait(0.08)
                p2_s = next((v.get("ship", ship) for k, v in sess.slots_meta.items() if k != 1), ship)
                pm = dict(sess.slots_meta.get(2, {"ship": p2_s}))
                pm["eff_lan_mode"], pm["slots"], pm["my_slot"] = eff_mode, dict(sess.slots_meta), 1
                return sess, "host", p2_s, arena, pm
        if info["role"] == "client" and sess.match_started and sess.start_payload:
            sp = sess.start_payload
            slots = {int(k): v for k, v in sp.get("slots", {}).items()}
            if sess.my_slot not in slots: slots[sess.my_slot] = my_meta
            p2_fb = next((v.get("ship", ship) for k, v in slots.items() if k != sess.my_slot), ship)
            pm = dict(slots.get(1, {"ship": p2_fb}))
            pm["eff_lan_mode"] = map_online_mode(sp.get("mode", eff_mode))
            pm["slots"], pm["my_slot"] = slots, sess.my_slot
            return sess, "client", p2_fb, sp.get("arena", arena), pm
        msg = "CONNECTING..." if st != "CONNECTED" else ("SYNCING LOADOUT..." if conn_at else ("WAITING FOR RIVAL..." if info["role"] == "host" else "WAITING FOR HOST..."))
        draw_screen_bg(canvas, assets, bg_idx, dim_alpha=125, use_lobby=True)
        box = pygame.Rect(WIDTH // 2 - 240, HEIGHT // 2 - 110, 480, 248)
        draw_aaa_card(canvas, box, CYAN, True, 16, 240)
        t1 = fit_surf("CONNECTING WORLD ROOM", fonts["h2"], GOLD, 436)
        t2 = fit_surf(f"{_MODE_LBL.get(eff_mode, eff_mode)}  •  {msg}", fonts["small"], WHITE, 436)
        canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 34))
        canvas.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 84))
        draw_aaa_btn(canvas, cancel_r, "CANCEL", fonts["btn"], RED)
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx)
        if quit_req: sess.close(); return QUIT_TOKEN
        if back_req or (tap and hit_tap(cancel_r, tap)): sess.close(); return None
        clock.tick(60)
    sess.close()
    return None
