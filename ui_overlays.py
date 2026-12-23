import time
import pygame
from assets_loader import draw_screen_bg
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, MAGENTA, GREEN, YELLOW, GOLD, ORANGE, RED, WHITE, GRAY, SHIP_CONFIG
from lifecycle import QUIT_TOKEN
from monetization import get_ad_manager
from net_lan import LanSession
from progression import get_ship_upgrades, get_rank_info, is_ship_unlocked
from storage import load_settings, save_db
from ui_kit import fit_surf, draw_aaa_btn, draw_rank_badge, draw_safe_header, UITapTracker, hit_tap


def _resolve_bg_idx(settings=None, bg_idx=None):
    if bg_idx is not None:
        return int(bg_idx)
    if settings is not None:
        return int(settings.get("bg_idx", 0))
    try:
        return int(load_settings().get("bg_idx", 0))
    except Exception:
        return 0


def _build_local_meta(db, p1_ship, arena_mode, lan_mode):
    return {
        "name": str(db.get("callsign") or f"ACE-{__import__('network_guard').get_ad_guard().get_device_id()[:4]}")[:12], "ship": p1_ship, "arena": arena_mode,
        "lan_mode": lan_mode, "skin": db.get("equipped_skin", "default"), "trail": db.get("equipped_trail", "default"),
        "pilot": db.get("equipped_pilot", "pilot_nova"), "pet": db.get("equipped_pet", "wingman"),
        "chips": db.get("equipped_chips", []), "upgrades": get_ship_upgrades(db, p1_ship),
    }


def _edit_callsign_modal(screen, canvas, viewport, clock, fonts, sfx, db):
    nm, tracker = str(db.get("callsign") or "")[:10], UITapTracker()
    snap = canvas.copy(); dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA); dim.fill((4, 6, 14, 210)); snap.blit(dim, (0, 0))
    box = pygame.Rect(WIDTH // 2 - 420, HEIGHT // 2 - 245, 840, 490)
    kbtns = [(pygame.Rect(box.centerx - (len(r) * 74) // 2 + ci * 74, box.y + 150 + ri * 60, 66, 50), ch)
             for ri, r in enumerate(("1234567890", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM")) for ci, ch in enumerate(r)]
    del_r, ok_r, cls_r = pygame.Rect(box.x + 60, box.bottom - 72, 160, 50), pygame.Rect(box.x + 310, box.bottom - 72, 220, 50), pygame.Rect(box.right - 210, box.bottom - 72, 150, 50)
    while True:
        canvas.blit(snap, (0, 0)); ppos = tracker.pressed_pos()
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16); pygame.draw.rect(canvas, CYAN, box, 2, border_radius=16)
        t1 = fonts["h2"].render("PILOT CALLSIGN", True, GOLD); canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 18))
        ib = pygame.Rect(box.x + 140, box.y + 68, box.width - 280, 54)
        pygame.draw.rect(canvas, (10, 16, 30), ib, border_radius=10); pygame.draw.rect(canvas, GOLD, ib, 2, border_radius=10)
        cs = fit_surf(nm or "TYPE NAME...", fonts["h2"], WHITE if nm else GRAY, ib.width - 24)
        canvas.blit(cs, (ib.centerx - cs.get_width() // 2, ib.centery - cs.get_height() // 2))
        for kr, ch in kbtns: draw_aaa_btn(canvas, kr, ch, fonts["ui_bold"], CYAN, pressed=bool(ppos and kr.collidepoint(*ppos)))
        draw_aaa_btn(canvas, del_r, "DEL", fonts["small"], ORANGE); draw_aaa_btn(canvas, ok_r, "SAVE NAME", fonts["ui_bold"], GREEN); draw_aaa_btn(canvas, cls_r, "CANCEL", fonts["small"], RED)
        viewport.present(screen, canvas)
        q, b, tap = tracker.process(viewport, sfx)
        if q: return QUIT_TOKEN
        if b: return None
        if tap:
            if hit_tap(cls_r, tap): sfx.play("click"); return None
            if hit_tap(del_r, tap): nm = nm[:-1]; sfx.play("click")
            elif hit_tap(ok_r, tap) and nm.strip(): db["callsign"] = nm.strip()[:10]; save_db(db); sfx.play("win"); return db["callsign"]
            else:
                for kr, ch in kbtns:
                    if hit_tap(kr, tap, slop=4) and len(nm) < 10: nm += ch; sfx.play("click"); break
        clock.tick(60)


def lan_lobby_screen(screen, canvas, viewport, clock, assets, db, sfx, p1_ship, arena_mode, settings=None, bg_idx=None):
    fonts, use_bg = assets["fonts"], _resolve_bg_idx(settings, bg_idx)
    sess = LanSession()
    sess.start_discovery()
    ip_str, status, role, connecting, meta_sent = "192.168.43.1", "CREATE 4P SQUAD OR JOIN NEARBY ROOM", None, False, False
    lan_modes = [("COOP_WAVE", "4P CO-OP WAVES"), ("BOSS_RAID", "4P BOSS RAID"), ("TDM_2V2", "2V2 SQUAD BRAWL"), ("DUEL", "4P FFA / 1V1"), ("COOP_CAMP", "4P CAMPAIGN")]
    lm_idx, tracker = 0, UITapTracker()
    host_r, join_r, mode_btn, name_btn = pygame.Rect(52, 134, 510, 52), pygame.Rect(52, 260, 510, 48), pygame.Rect(610, 134, 424, 48), pygame.Rect(1046, 134, 180, 48)
    launch_r = pygame.Rect(610, 624, 616, 56)
    keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", ".", "0", "DEL"]
    key_rects = [pygame.Rect(52 + (i % 3) * 174, 322 + (i // 3) * 56, 162, 48) for i in range(len(keys))]

    while True:
        sess.poll_discovery()
        if connecting:
            cst = sess.poll_connect()
            if cst == "CONNECTED":
                connecting, role, status = False, "client", "CONNECTED! JOINING SQUAD..."
            elif cst == "FAILED":
                connecting, status = False, f"FAILED: {sess.error or 'HOST UNREACHABLE'}"
        if sess.connected:
            sess.poll()
            if role == "client" and not meta_sent:
                sess.send_meta(_build_local_meta(db, p1_ship, arena_mode, lan_modes[lm_idx][0]))
                meta_sent = True
            if role == "client" and sess.match_started and sess.start_payload:
                sp = sess.start_payload
                slots = {int(k): v for k, v in sp.get("slots", {}).items()}
                p2_fallback = next((v.get("ship", p1_ship) for k, v in slots.items() if k != sess.my_slot), p1_ship)
                pm = dict(slots.get(1, {"ship": p2_fallback}))
                pm["eff_lan_mode"] = sp.get("mode", "COOP_WAVE")
                pm["slots"] = slots
                pm["my_slot"] = sess.my_slot
                return sess, "client", p2_fallback, sp.get("arena", arena_mode), pm
        elif role == "client" and not connecting:
            role, meta_sent, status = None, False, "HOST CLOSED THE ROOM"

        draw_screen_bg(canvas, assets, use_bg, dim_alpha=125)
        ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, "4P WI-FI / LAN SQUAD LOBBY", "< BACK", f"IP: {sess.local_ip}", CYAN, ppos)
        sub = fit_surf(status, fonts["hud"], YELLOW, WIDTH - 100)
        canvas.blit(sub, (WIDTH // 2 - sub.get_width() // 2, 94))

        if role != "host":
            draw_aaa_btn(canvas, host_r, "CREATE 4-PLAYER SQUAD ROOM", fonts["ui_bold"], GREEN, pressed=bool(ppos and host_r.collidepoint(*ppos)), icon="wifi")
            ip_box = pygame.Rect(52, 198, 510, 50)
            pygame.draw.rect(canvas, PANEL_BG, ip_box, border_radius=12)
            pygame.draw.rect(canvas, CYAN, ip_box, 2, border_radius=12)
            it = fit_surf(ip_str or "_", fonts["h2"], WHITE, ip_box.width - 28)
            canvas.blit(it, (ip_box.centerx - it.get_width() // 2, ip_box.centery - it.get_height() // 2))
            draw_aaa_btn(canvas, join_r, "CONNECTING..." if connecting else "JOIN HOST IP >", fonts["ui_bold"], ORANGE if connecting else CYAN)
            for kr, k in zip(key_rects, keys):
                draw_aaa_btn(canvas, kr, k, fonts["ui_bold"], RED if k == "DEL" else GRAY)
        else:
            rbox = pygame.Rect(52, 134, 510, 408)
            pygame.draw.rect(canvas, PANEL_BG, rbox, border_radius=14)
            pygame.draw.rect(canvas, GREEN, rbox, 2, border_radius=14)
            canvas.blit(fit_surf("HOSTING SQUAD ROOM", fonts["h2"], GREEN, 460), (rbox.x + 24, rbox.y + 24))
            canvas.blit(fit_surf(f"SHARE IP: {sess.local_ip}", fonts["h2"], GOLD, 460), (rbox.x + 24, rbox.y + 72))
            canvas.blit(fit_surf("Up to 4 phones can Auto-Join on Wi-Fi!", fonts["small"], WHITE, 460), (rbox.x + 24, rbox.y + 124))
            canvas.blit(fit_surf(f"PLAYERS READY: {len(sess.slots_meta)} / 4", fonts["ui_bold"], CYAN, 460), (rbox.x + 24, rbox.y + 178))

        room_btns = []
        if role is None:
            nb = pygame.Rect(52, 554, 510, 126)
            pygame.draw.rect(canvas, PANEL_BG, nb, border_radius=12)
            pygame.draw.rect(canvas, CYAN, nb, 1, border_radius=12)
            rooms = list(sess.discovered_rooms.items())
            if not rooms:
                nt = fit_surf("Scanning Wi-Fi for Squad Rooms...", fonts["small"], GRAY, 480)
                canvas.blit(nt, (nb.centerx - nt.get_width() // 2, nb.centery - 10))
            for idx, (rip, rinfo) in enumerate(rooms[:2]):
                rr = pygame.Rect(nb.x + 12, nb.y + 12 + idx * 54, nb.width - 24, 46)
                draw_aaa_btn(canvas, rr, f"{rinfo['name']} [{rinfo['cnt']}/{rinfo['max']}] {rip} >", fonts["small"], GREEN)
                room_btns.append((rr, rip))

        sq_box = pygame.Rect(594, 192, 648, 420)
        pygame.draw.rect(canvas, PANEL_BG, sq_box, border_radius=16)
        pygame.draw.rect(canvas, GOLD, sq_box, 2, border_radius=16)
        draw_aaa_btn(canvas, mode_btn, f"MODE: {lan_modes[lm_idx][1]} >" if role != "client" else f"MODE: {sess.lan_mode}", fonts["ui_bold"], GOLD, (24, 34, 62))
        draw_aaa_btn(canvas, name_btn, f"ID: {str(db.get('callsign') or 'RENAME')[:8].upper()}", fonts["small"], CYAN)
        for sl in range(1, 5):
            sr = pygame.Rect(sq_box.x + 20, sq_box.y + 16 + (sl - 1) * 96, sq_box.width - 40, 84)
            smeta = sess.slots_meta.get(sl)
            scol = (CYAN, GREEN, GOLD, MAGENTA)[sl - 1]
            pygame.draw.rect(canvas, (22, 34, 60) if smeta else (12, 18, 34), sr, border_radius=10)
            pygame.draw.rect(canvas, scol if smeta else GRAY, sr, 2 if smeta else 1, border_radius=10)
            if smeta:
                snm = SHIP_CONFIG.get(smeta.get("ship", ""), {}).get("name", "FIGHTER")
                tag = "HOST" if sl == 1 else ("YOU" if (role == "client" and sl == sess.my_slot) else "READY")
                p_im = (assets.get("pilots") or {}).get(smeta.get("pilot", "pilot_nova"), {}).get("sm")
                s_pk = (assets.get("ships") or {}).get(smeta.get("ship", "ship_first.png"))
                if p_im: canvas.blit(p_im, (sr.x + 14, sr.centery - 26))
                if s_pk: canvas.blit(s_pk[3], (sr.right - 64, sr.centery - 20))
                tx = sr.x + (78 if p_im else 18)
                canvas.blit(fit_surf(f"P{sl} [{tag}] {smeta.get('name', 'PILOT')}", fonts["ui_bold"], scol, 340), (tx, sr.y + 14))
                canvas.blit(fit_surf(f"SHIP: {snm.upper()}", fonts["small"], WHITE, 340), (tx, sr.y + 48))
            else:
                canvas.blit(fit_surf(f"P{sl} — OPEN SQUAD SLOT (WAITING...)", fonts["hud"], GRAY, 500), (sr.x + 18, sr.centery - 12))

        if role == "host":
            can_go = len(sess.clients) >= 1
            draw_aaa_btn(canvas, launch_r, f"LAUNCH {1 + len(sess.clients)}P SQUAD MATCH >" if can_go else "WAITING FOR AT LEAST 1 PLAYER...",
                         fonts["h2"], GREEN if can_go else GRAY)
        elif role == "client":
            draw_aaa_btn(canvas, launch_r, "WAITING FOR HOST TO START...", fonts["ui_bold"], CYAN)
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx)
        if quit_req:
            sess.close()
            return QUIT_TOKEN
        if back_req:
            sess.close()
            return None
        if tap:
            if hit_tap(back_r, tap):
                sfx.play("click")
                sess.close()
                return None
            if hit_tap(name_btn, tap):
                sfx.play("click")
                if _edit_callsign_modal(screen, canvas, viewport, clock, fonts, sfx, db) == QUIT_TOKEN:
                    sess.close(); return QUIT_TOKEN
                hm = _build_local_meta(db, p1_ship, arena_mode, lan_modes[lm_idx][0])
                if role == "host": sess.slots_meta[1] = hm; sess._broadcast_lobby()
                elif role == "client" and sess.connected: sess.send_meta(hm)
            elif hit_tap(mode_btn, tap) and role != "client":
                lm_idx = (lm_idx + 1) % len(lan_modes)
                if role == "host":
                    sess.lan_mode = lan_modes[lm_idx][0]
                    sess._broadcast_lobby()
                sfx.play("click")
            elif role != "host" and hit_tap(host_r, tap) and not connecting:
                hm = _build_local_meta(db, p1_ship, arena_mode, lan_modes[lm_idx][0])
                if sess.host(f"{hm['name']}'S SQUAD", hm, lan_modes[lm_idx][0], arena_mode):
                    role, status = "host", f"SQUAD OPEN ON {sess.local_ip} (1/4)"
                    sfx.play("win")
                else:
                    status = f"HOST ERROR: {sess.error}"
            elif role == "host" and hit_tap(launch_r, tap) and len(sess.clients) >= 1:
                sess.send_start_match(lan_modes[lm_idx][0], arena_mode)
                p2_s = next((v.get("ship", p1_ship) for k, v in sess.slots_meta.items() if k != 1), p1_ship)
                pm = dict(sess.slots_meta.get(2, {"ship": p2_s}))
                pm["eff_lan_mode"] = lan_modes[lm_idx][0]
                pm["slots"] = dict(sess.slots_meta)
                pm["my_slot"] = 1
                sfx.play("win")
                return sess, "host", p2_s, arena_mode, pm
            elif role is None and hit_tap(join_r, tap) and not connecting and ip_str:
                connecting, role, status = True, "client", f"CONNECTING TO {ip_str}..."
                sess.connect_async(ip_str)
                sfx.play("click")
            for rr, rip in room_btns:
                if hit_tap(rr, tap) and not connecting:
                    ip_str, connecting, role, status = rip, True, "client", f"CONNECTING TO {rip}..."
                    sess.connect_async(rip)
                    sfx.play("click")
            for kr, k in zip(key_rects, keys):
                if role is None and hit_tap(kr, tap) and not connecting:
                    ip_str = ip_str[:-1] if k == "DEL" else (ip_str + k if len(ip_str) < 15 else ip_str)
                    sfx.play("click")
        clock.tick(60)


def lan_rematch_wait(screen, canvas, viewport, clock, fonts, sfx, sess, assets=None, settings=None, bg_idx=None):
    sess.send_rematch(True)
    use_bg = _resolve_bg_idx(settings, bg_idx)
    t0, tracker = time.time(), UITapTracker()
    cancel_r = pygame.Rect(WIDTH // 2 - 140, HEIGHT // 2 + 56, 280, 56)
    while time.time() - t0 < 12.0:
        sess.poll()
        if not sess.connected:
            return False
        if sess.peer_wants_rematch:
            sess.reset_match_flags()
            return True
        if assets is not None:
            draw_screen_bg(canvas, assets, use_bg, dim_alpha=125)
        else:
            canvas.fill((6, 10, 22))
        t1 = fit_surf("WAITING FOR SQUADMATES...", fonts["h2"], GOLD, WIDTH - 80)
        t2 = fit_surf(f"TIMEOUT IN {max(0, int(12.0 - (time.time() - t0)))}S", fonts["hud"], CYAN, WIDTH - 80)
        canvas.blit(t1, (WIDTH // 2 - t1.get_width() // 2, HEIGHT // 2 - 44))
        canvas.blit(t2, (WIDTH // 2 - t2.get_width() // 2, HEIGHT // 2 + 8))
        draw_aaa_btn(canvas, cancel_r, "BACK TO MENU", fonts["ui_bold"], RED)
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx)
        if quit_req:
            return QUIT_TOKEN
        if back_req or (tap and hit_tap(cancel_r, tap)):
            sess.send_rematch(False)
            return False
        clock.tick(60)
    return False


def second_wind_revive_modal(screen, canvas, viewport, clock, assets, sfx, db):
    fonts, ad_mgr, tracker = assets["fonts"], get_ad_manager(), UITapTracker()
    box = pygame.Rect(WIDTH // 2 - 300, HEIGHT // 2 - 165, 600, 340)
    ad_r, skip_r = pygame.Rect(WIDTH // 2 - 230, HEIGHT // 2 + 16, 460, 58), pygame.Rect(WIDTH // 2 - 150, HEIGHT // 2 + 94, 300, 50)
    snapshot = canvas.copy()
    dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dim.fill((6, 8, 18, 210))
    snapshot.blit(dim, (0, 0))
    while True:
        canvas.blit(snapshot, (0, 0))
        ppos = tracker.pressed_pos()
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
        pygame.draw.rect(canvas, GOLD, box, 2, border_radius=16)
        t1 = fit_surf("SECOND WIND?", fonts["h1"], GOLD, box.width - 48)
        t2 = fit_surf("Watch a short ad to restore 75% Hull & Full Shield!", fonts["hud"], WHITE, box.width - 48)
        canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 30))
        canvas.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 102))
        draw_aaa_btn(canvas, ad_r, "WATCH AD & REVIVE", fonts["ui_bold"], GREEN, pressed=bool(ppos and ad_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, skip_r, "NO THANKS", fonts["ui_bold"], RED, pressed=bool(ppos and skip_r.collidepoint(*ppos)))
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx)
        if quit_req:
            return QUIT_TOKEN
        if back_req:
            return False
        if tap:
            if hit_tap(ad_r, tap):
                res = ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, "SECOND WIND REVIVE")
                return QUIT_TOKEN if getattr(ad_mgr, "last_status", "") == "QUIT" else res
            if hit_tap(skip_r, tap):
                sfx.play("click")
                return False
        clock.tick(60)


def round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, title, subtitle, color, lines,
                           is_campaign=False, campaign_won=False, is_final_sector=False, allow_ad_double=False,
                           shards_earned=0, toast_msg=None, rp_info=None):
    fonts, ad_mgr, doubled, tracker = assets["fonts"], get_ad_manager(), False, UITapTracker()
    ui_icons = assets.get("ui_icons")
    box = pygame.Rect(WIDTH // 2 - 340, HEIGHT // 2 - 245, 680, 490)
    dbl_r = pygame.Rect(box.x + 70, box.bottom - 156, 540, 52)
    btn1_r, btn2_r = pygame.Rect(box.x + 54, box.bottom - 88, 266, 56), pygame.Rect(box.right - 320, box.bottom - 88, 266, 56)
    snapshot = canvas.copy()
    dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dim.fill((6, 8, 18, 200))
    snapshot.blit(dim, (0, 0))
    locked_sh = sorted([(int(c.get("unlock_cost", 9999)), c.get("name", k), c.get("color", CYAN))
                        for k, c in SHIP_CONFIG.items() if c.get("unlock_currency") == "shards" and not is_ship_unlocked(db, k)])

    while True:
        canvas.blit(snapshot, (0, 0))
        ppos = tracker.pressed_pos()
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
        pygame.draw.rect(canvas, color, box, 2, border_radius=16)
        t1 = fit_surf(title, fonts["h1"], color, box.width - 48)
        t2 = fit_surf(subtitle, fonts["hud"], GOLD if is_final_sector and campaign_won else CYAN, box.width - 48)
        canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 20))
        canvas.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 70))
        for i, ln in enumerate(lines[:5]):
            ls = fit_surf(ln, fonts["small"], WHITE, box.width - 48)
            canvas.blit(ls, (box.centerx - ls.get_width() // 2, box.y + 106 + i * 25))
        if rp_info:
            delta, new_rp, promoted = rp_info
            rn, rc, _, _ = get_rank_info(new_rp)
            draw_rank_badge(canvas, box.x + 92, box.y + 244, rn, rc, 22, ui_icons=ui_icons)
            r_txt = f"{rn} ({new_rp} RP)  {'+' if delta >= 0 else ''}{delta} RP" + ("  [PROMOTED!]" if promoted else "")
            canvas.blit(fit_surf(r_txt, fonts["ui_bold"], GOLD if promoted else rc, 480), (box.x + 128, box.y + 232))
        elif toast_msg:
            tt = fit_surf(toast_msg, fonts["small"], GOLD, box.width - 48)
            canvas.blit(tt, (box.centerx - tt.get_width() // 2, box.y + 236))
        if locked_sh:
            cost_n, nm_n, col_n = locked_sh[0]
            cur_sh = int(db.get("shards", 0))
            pct = min(1.0, cur_sh / float(max(1, cost_n)))
            ntxt = f"UNLOCK READY: {nm_n.upper()} IN HANGAR!" if cur_sh >= cost_n else f"NEXT SHIP: {nm_n.upper()} ({cur_sh}/{cost_n} SH)"
            ns = fit_surf(ntxt, fonts["tiny"], GREEN if cur_sh >= cost_n else col_n, 540)
            canvas.blit(ns, (box.centerx - ns.get_width() // 2, box.y + 272))
            pygame.draw.rect(canvas, (20, 30, 52), (box.x + 70, box.y + 296, 540, 12), border_radius=6)
            pygame.draw.rect(canvas, GREEN if cur_sh >= cost_n else col_n, (box.x + 70, box.y + 296, max(10, int(540 * pct)), 12), border_radius=6)
        if allow_ad_double and shards_earned > 0 and not doubled:
            draw_aaa_btn(canvas, dbl_r, f"WATCH AD: 2X SHARDS (+{shards_earned})", fonts["ui_bold"], GOLD, pressed=bool(ppos and dbl_r.collidepoint(*ppos)))
        show_next = is_campaign and campaign_won and not is_final_sector
        draw_aaa_btn(canvas, btn1_r, "NEXT SECTOR >" if show_next else "PLAY AGAIN", fonts["ui_bold"], GREEN, pressed=bool(ppos and btn1_r.collidepoint(*ppos)))
        draw_aaa_btn(canvas, btn2_r, "MAIN MENU", fonts["ui_bold"], GRAY, pressed=bool(ppos and btn2_r.collidepoint(*ppos)))
        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx)
        if quit_req:
            return QUIT_TOKEN
        if back_req:
            sfx.play("click")
            return "MENU"
        if tap:
            if allow_ad_double and shards_earned > 0 and not doubled and hit_tap(dbl_r, tap):
                if ad_mgr.show_rewarded(screen, canvas, viewport, clock, fonts, sfx, db, f"+{shards_earned} BONUS SHARDS",
                                        on_reward=lambda: db.__setitem__("shards", db.get("shards", 0) + shards_earned)):
                    doubled = True
                elif getattr(ad_mgr, "last_status", "") == "QUIT":
                    return QUIT_TOKEN
            elif hit_tap(btn1_r, tap):
                sfx.play("click")
                return "NEXT_SECTOR" if show_next else "AGAIN"
            elif hit_tap(btn2_r, tap):
                sfx.play("click")
                return "MENU"
        clock.tick(60)
