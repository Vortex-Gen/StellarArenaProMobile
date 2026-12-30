import math, time, pygame
from assets_loader import draw_screen_bg, get_tinted_ship_pack, get_hero_rot
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GOLD, GREEN, MAGENTA, ORANGE, RED, WHITE, GRAY, PURPLE, SHIP_CONFIG
from lifecycle import QUIT_TOKEN
from net_online import OnlineSession, get_world_lobby
from progression import get_rank_info, get_ship_upgrades, is_ship_unlocked
from storage import save_db, load_settings, save_settings
from platform_android import get_display_cutout_insets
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
    return idx, stg, "", col
_MODE_LBL = {"DUEL": "1V1 DUEL", "COOP_WAVE": "CO-OP WAVES", "BOSS_RAID": "BOSS RAID", "COOP_CAMP": "CO-OP CAMP", "TDM_2V2": "2V2 BRAWL"}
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

def build_online_meta(db, ship, arena_mode, lan_mode, dev_id, ready=True):
    return {
        "name": _callsign(db, dev_id), "ship": ship, "arena": arena_mode, "lan_mode": map_online_mode(lan_mode),
        "skin": db.get("equipped_skin", "default"), "trail": db.get("equipped_trail", "default"),
        "pilot": db.get("equipped_pilot", "pilot_nova"), "pet": db.get("equipped_pet", "wingman"),
        "chips": db.get("equipped_chips", []), "upgrades": get_ship_upgrades(db, ship), "ready": bool(ready),
    }

def sync_lobby_profile(db, ship, status="IDLE", dev_id=""):
    lobby = get_world_lobby(); lobby.start()
    rp = int(db.get("rank_rp", 0) or 0)
    lobby.set_profile(dev_id, _callsign(db, dev_id), ship, get_rank_info(rp)[0], rp, status)
    return lobby

def draw_invite_popup(canvas, fonts, incoming, acc_r, dec_r):
    if not incoming: return
    iid, now = str(incoming.get("id", "")), time.monotonic()
    if iid not in _INV_SEEN: _INV_SEEN.clear(); _INV_SEEN[iid] = now
    left = max(0, 15 - int(now - _INV_SEEN[iid]))
    box = pygame.Rect(WIDTH // 2 - 250, HEIGHT // 2 - 115, 500, 230)
    draw_aaa_card(canvas, box, GOLD, True, 16, 250)
    ml = _MODE_LBL.get(map_online_mode(incoming.get("mode")), "1V1 DUEL")
    for txt, fnt, col, yy in (("BATTLE INVITE", fonts["h2"], GOLD, 18),
                              (f"FROM {str(incoming.get('from_name', 'PILOT')).upper()} ({incoming.get('from_rank', 'BRONZE')})", fonts["ui_bold"], WHITE, 58),
                              (f"{ml}  |  {str(incoming.get('arena', 'walls')).upper()}  |  {left}s", fonts["small"], CYAN, 94)):
        s = fit_surf(txt, fnt, col, 456); canvas.blit(s, (box.centerx - s.get_width() // 2, box.y + yy))
    draw_aaa_btn(canvas, acc_r, "ACCEPT", fonts["btn"], GREEN, (18, 76, 48))
    draw_aaa_btn(canvas, dec_r, "DECLINE", fonts["btn"], RED, (78, 22, 28))

def draw_world_drawer(canvas, fonts, snap, sv, panel_r, close_r, mode_r, invite_mode, invite_rects, host_r=None, join_rects=None):
    draw_aaa_card(canvas, panel_r, CYAN, True, 16, 252)
    hdr = f"WORLD PILOTS ({snap['count']})" if snap["online_ok"] else "WORLD OFFLINE"
    canvas.blit(fit_surf(hdr, fonts["h2"], GOLD if snap["online_ok"] else RED, 310), (panel_r.x + 18, panel_r.y + 14))
    draw_aaa_btn(canvas, close_r, "X", fonts["small"], RED)
    draw_aaa_btn(canvas, mode_r, f"MODE: {_MODE_LBL.get(invite_mode, invite_mode)}", fonts["tiny"], GOLD, (28, 38, 66))
    players, rooms = snap["players"], snap.get("rooms", [])
    sv.rect = pygame.Rect(panel_r.x + 14, mode_r.bottom + 8, panel_r.width - 28, panel_r.bottom - mode_r.bottom - (94 if host_r else 52))
    sv.set_content_height(max(1, (len(rooms) + len(players)) * 74)); canvas.set_clip(sv.rect); invite_rects.clear()
    if join_rects is not None: join_rects.clear()
    y_off = 0
    for rm in rooms:
        row = pygame.Rect(sv.rect.x, int(sv.rect.y + y_off - sv.scroll_y), sv.rect.width, 66); y_off += 74
        draw_glass_panel(canvas, row, GOLD, 225, 8)
        canvas.blit(fit_surf(f"ROOM: {rm.get('host_name', 'SQUAD')} [{rm.get('cnt', 1)}/4]", fonts["ui_bold"], GOLD, row.width - 128), (row.x + 12, row.y + 10))
        canvas.blit(fit_surf(f"{_MODE_LBL.get(rm.get('mode'), 'CO-OP')} | {str(rm.get('arena', 'walls')).upper()}", fonts["tiny"], CYAN, row.width - 128), (row.x + 12, row.y + 38))
        jb = pygame.Rect(row.right - 108, row.y + 14, 96, 38); draw_aaa_btn(canvas, jb, "JOIN", fonts["tiny"], GOLD, (46, 36, 16))
        if join_rects is not None: join_rects.append((jb, rm))
    for i, p in enumerate(players):
        row = pygame.Rect(sv.rect.x, int(sv.rect.y + y_off + i * 74 - sv.scroll_y), sv.rect.width, 66)
        draw_glass_panel(canvas, row, CYAN, 220, 8)
        sh_nm = SHIP_CONFIG.get(p.get("ship"), {}).get("name", str(p.get("ship", "")).replace(".png", ""))[:10].upper()
        st = str(p.get("status", "IDLE"))
        canvas.blit(fit_surf(f"{p.get('name', 'PILOT')} [{p.get('rank', 'BRONZE')}]", fonts["ui_bold"], WHITE, row.width - 128), (row.x + 12, row.y + 10))
        canvas.blit(fit_surf(f"{st} | {sh_nm} | {p.get('rp', 0)} RP", fonts["tiny"], GREEN if st == "IDLE" else GOLD, row.width - 128), (row.x + 12, row.y + 38))
        dev, btn = str(p.get("dev", "")), pygame.Rect(row.right - 108, row.y + 14, 96, 38)
        if snap["pending_out"] == dev: draw_aaa_btn(canvas, btn, "SENT", fonts["tiny"], GOLD, PANEL_BG)
        elif st in ("IDLE", "IN ROOM"): draw_aaa_btn(canvas, btn, "INVITE", fonts["tiny"], GREEN if st == "IDLE" else CYAN, (18, 68, 44)); invite_rects.append((btn, dev))
        else: draw_aaa_btn(canvas, btn, "BUSY", fonts["tiny"], GRAY, PANEL_BG)
    canvas.set_clip(None); sv.draw_scrollbar(canvas, CYAN)
    if host_r is not None: draw_aaa_btn(canvas, host_r, "HOST 4P ONLINE ROOM", fonts["small"], GOLD, (36, 32, 16))
    if not players and not rooms:
        msg = "NO OTHER PILOTS ONLINE RIGHT NOW" if snap["online_ok"] else "CONNECT TO INTERNET FOR WORLD PVP"
        em = fit_surf(msg, fonts["small"], GRAY, sv.rect.width - 12); canvas.blit(em, (sv.rect.centerx - em.get_width() // 2, sv.rect.centery - 10))
    foot = snap["toast"] or snap["error"] or ("SEARCHING QUICK MATCH..." if snap.get("mm_waiting") else "TAP INVITE OR QUICK MATCH")
    canvas.blit(fit_surf(foot, fonts["tiny"], GOLD if snap["toast"] else GRAY, panel_r.width - 28), (panel_r.x + 16, panel_r.bottom - 34))

def world_invite_connect_screen(screen, canvas, viewport, clock, assets, db, sfx, info, ship, bg_idx, dev_id):
    fonts, ships, tracker, voice = assets["fonts"], assets["ships"], UITapTracker(), get_voice_chat()
    eff_mode, arena = map_online_mode(info.get("mode")), str(info.get("arena", "walls"))
    unlocked = [k for k in SHIP_CONFIG if k in ships and is_ship_unlocked(db, k)] or [ship]
    cur_ship = ship if ship in unlocked else unlocked[0]
    l_in, _, r_in, _ = get_display_cutout_insets()
    sx_pad = max(44, min(68, l_in + 16 if l_in else 44))
    rx_pad = max(44, min(68, r_in + 16 if r_in else 44))
    my_ready = (info["role"] == "host")
    host_lost, host_lost_msg = False, ""
    lost_ok_r = pygame.Rect(WIDTH // 2 - 140, HEIGHT // 2 + 40, 280, 54)
    sess, my_meta = OnlineSession(), build_online_meta(db, cur_ship, arena, eff_mode, dev_id, ready=my_ready)
    sess.open_room(info["room_id"], info["role"], info["my_slot"], my_meta, eff_mode, arena, hk=str(info.get("hk", "")), jk=str(info.get("jk", "")))
    pending_peer = dict(info["peer_meta"]) if (info["role"] == "host" and info.get("peer_meta")) else None
    if info.get("peer_meta") and info["role"] == "client":
        sess.slots_meta[1] = dict(info["peer_meta"])
    bgs = assets.get("bgs") or []
    cur_bg = int(bg_idx) % len(bgs) if bgs else 0
    is_pub = bool(info.get("public"))
    lobby = sync_lobby_profile(db, cur_ship, "IN ROOM", dev_id)
    lobby.set_fast_poll(True)
    mode_r, map_r, bg_r = pygame.Rect(44, 96, 224, 44), pygame.Rect(276, 96, 152, 44), pygame.Rect(436, 96, 186, 44)
    ship_r, pub_r, inv_r = pygame.Rect(630, 96, 252, 44), pygame.Rect(890, 96, 174, 44), pygame.Rect(1072, 96, 164, 44)
    inv_open, inv_box, last_cnt = False, pygame.Rect(WIDTH // 2 - 250, 156, 500, 390), -1
    inv_cls_r, inv_btns = pygame.Rect(inv_box.right - 54, inv_box.y + 12, 40, 36), []
    mic_r, spk_r, chat_r = pygame.Rect(44, HEIGHT - 72, 160, 50), pygame.Rect(216, HEIGHT - 72, 148, 50), pygame.Rect(376, HEIGHT - 72, 170, 50)
    go_r, cancel_r = pygame.Rect(WIDTH - 414, HEIGHT - 72, 224, 50), pygame.Rect(WIDTH - 178, HEIGHT - 72, 134, 50)
    deadline, wait_host_by, pulse, last_pub, last_sync, chat_log, saw_host = time.monotonic() + 300.0, time.monotonic() + 45.0, 0.0, 0.0, 0.0, [], (1 in sess.clients)
    lobby = get_world_lobby(); lobby.pop_match_ready()
    while time.monotonic() < deadline:
        lobby.pop_match_ready(); pulse += 0.08; sess.poll(); st = sess.poll_connect()
        voice.update(sess, sess.my_slot, my_meta["name"])
        for ch in sess.pop_chat(): chat_log.append((ch["slot"], ch["name"], ch["txt"])); chat_log = chat_log[-3:]
        if 1 in sess.clients: saw_host = True
        elif st in ('WAITING_HOST', 'ROOM_READY', 'CONNECTED') and info['role'] == 'client':
            wait_host_by = min(wait_host_by, time.monotonic() + 10.0)
        if not host_lost and info["role"] == "client" and ((saw_host and 1 not in sess.clients) or (1 not in sess.clients and time.monotonic() > wait_host_by)):
            host_lost = True
            host_lost_msg = "HOST DISCONNECTED FROM ROOM" if saw_host else "ROOM TIMED OUT"
            lobby._set_toast(host_lost_msg, 3.5)
        w_snap = lobby.get_snapshot()
        if is_pub and info["role"] == "host" and st in ("WAITING_HOST", "ROOM_READY", "CONNECTED"):
            if len(sess.clients) != last_cnt: last_cnt = len(sess.clients); last_pub = 0.0
            gap = 8.0 if lobby.room_pub_ok else 2.5
            if time.monotonic() - last_pub > gap:
                last_pub = time.monotonic(); lobby.open_public_room(info["room_id"], eff_mode, arena, 1 + len(sess.clients))
        if info["role"] == "client" and 1 in sess.clients and (1 not in sess.slots_meta or not getattr(sess, "_host_confirmed_me", False)) and time.monotonic() - last_sync > 0.7:
            last_sync = time.monotonic(); sess.send_meta(my_meta)
        if info["role"] == "host" and sess.connected:
            sess.slots_meta[1] = my_meta
            if pending_peer and 2 in sess.clients and 2 not in sess.slots_meta:
                sess.slots_meta[2] = pending_peer
            if time.monotonic() - last_sync > 1.0: last_sync = time.monotonic(); sess._broadcast_lobby()
        if info["role"] == "client" and sess.match_started and sess.start_payload:
            sp = sess.start_payload; slots = {int(k): v for k, v in sp.get("slots", {}).items()}
            if sess.my_slot not in slots: slots[sess.my_slot] = my_meta
            if 1 not in slots: slots[1] = dict(info.get("peer_meta") or {"ship": cur_ship, "name": "HOST"})
            p2_fb = next((v.get("ship", cur_ship) for k, v in slots.items() if k != sess.my_slot), cur_ship)
            pm = dict(slots.get(1, {"ship": p2_fb})); pm["eff_lan_mode"], pm["slots"], pm["my_slot"] = map_online_mode(sp.get("mode", eff_mode)), slots, sess.my_slot
            return sess, "client", p2_fb, sp.get("arena", arena), pm
        draw_screen_bg(canvas, assets, cur_bg, dim_alpha=105, use_lobby=True)
        disp_m = eff_mode if info["role"] == "host" else map_online_mode(sess.lan_mode)
        disp_a = arena if info["role"] == "host" else str(sess.arena_mode)
        back_r = draw_safe_header(canvas, fonts, f"ONLINE SQUAD • {_MODE_LBL.get(disp_m, disp_m)}", "< BACK", f"ROOM: {info['room_id'][:8].upper()}", GOLD)
        draw_aaa_btn(canvas, mode_r, f"MODE: {_MODE_LBL.get(disp_m, disp_m)}", fonts["tiny"], GOLD if info["role"] == "host" else GRAY, (24, 34, 62))
        draw_aaa_btn(canvas, map_r, f"MAP: {disp_a.upper()}", fonts["tiny"], PURPLE if info["role"] == "host" else GRAY)
        bg_nm = (bgs[cur_bg][0] if bgs else "SPACE")[:8]
        draw_aaa_btn(canvas, bg_r, f"BG: {bg_nm}", fonts["tiny"], CYAN)
        draw_aaa_btn(canvas, ship_r, f"SHIP: {SHIP_CONFIG.get(cur_ship, {}).get('name', cur_ship)[:10].upper()} >", fonts["tiny"], CYAN)
        if info["role"] == "host":
            p_lbl = ("PUBLIC: LIVE" if lobby.room_pub_ok else "PUBLIC: SYNC") if is_pub else "ROOM: PRIVATE"
            draw_aaa_btn(canvas, pub_r, p_lbl, fonts["tiny"], GREEN if (is_pub and lobby.room_pub_ok) else (GOLD if is_pub else GRAY))
        else:
            draw_aaa_btn(canvas, pub_r, "PUBLIC ROOM" if is_pub else "SQUAD ROOM", fonts["tiny"], CYAN)
        draw_aaa_btn(canvas, inv_r, f"INVITE ({w_snap['count']})", fonts["tiny"], GREEN if w_snap["count"] > 0 else GRAY)
        os_idx, os_lbl, os_err, os_col = online_stepper_state(sess)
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
            draw_aaa_btn(canvas, pygame.Rect(sr.x + 14, sr.y + 12, sr.width - 28, 32), f"P{sl} • {s_tag}", fonts["small"], scol)
            if smeta:
                sk = smeta.get("ship", cur_ship) if smeta.get("ship", cur_ship) in ships else next(iter(ships))
                rot = get_hero_rot(get_tinted_ship_pack(ships, sk, smeta.get("skin", "default"))[0], math.sin(pulse + sl) * 12.0, 0.85)
                canvas.blit(rot, rot.get_rect(center=(sr.centerx, sr.y + 178)).topleft)
                canvas.blit(fit_surf(str(smeta.get("name", "PILOT")).upper(), fonts["h2"], scol, 240), (sr.x + 22, sr.bottom - 84))
                canvas.blit(fit_surf(SHIP_CONFIG.get(sk, {}).get("name", "FIGHTER"), fonts["small"], WHITE, 240), (sr.x + 22, sr.bottom - 48))
                if sl in spk_map:
                    for bi in range(5): bh = 8 + int((spk_map[sl] / 100.0) * 18 * ((bi % 2) + 1)); pygame.draw.rect(canvas, GREEN, (sr.right - 54 + bi * 7, sr.y + 56 - bh // 2, 4, bh), border_radius=2)
        cbox = pygame.Rect(44, 552, WIDTH - 88, 86); draw_glass_panel(canvas, cbox, CYAN, 195, 10)
        if not chat_log: canvas.blit(fit_surf("SQUAD CHAT: Tap CHAT to message or toggle MIC to talk!", fonts["small"], GRAY, cbox.width - 32), (cbox.x + 18, cbox.centery - 10))
        for ci, (csl, cnm, ctx) in enumerate(chat_log):
            ccol = (CYAN, ORANGE, GOLD, MAGENTA)[max(0, min(3, csl - 1))]
            canvas.blit(fit_surf(f"{cnm}: {ctx}", fonts["small"], ccol, cbox.width - 32), (cbox.x + 18, cbox.y + 8 + ci * 25))
        mic_lbl = "GRANT MIC!" if time.monotonic() < voice.perm_warn_until else f"MIC: {voice.mic_mode}"
        draw_aaa_btn(canvas, mic_r, mic_lbl, fonts["small"], RED if time.monotonic() < voice.perm_warn_until else (GREEN if voice.mic_mode != "OFF" else GRAY))
        draw_aaa_btn(canvas, spk_r, "SPK: OFF" if voice.spk_muted else "SPK: ON", fonts["small"], RED if voice.spk_muted else CYAN)
        draw_aaa_btn(canvas, chat_r, "CHAT KEYBOARD", fonts["small"], GOLD)
        if inv_open:
            draw_aaa_card(canvas, inv_box, GOLD, True, 16, 248); inv_btns.clear()
            canvas.blit(fit_surf(f"INVITE ONLINE PILOTS ({w_snap['count']})", fonts["h2"], GOLD, 400), (inv_box.x + 18, inv_box.y + 14))
            draw_aaa_btn(canvas, inv_cls_r, "X", fonts["small"], RED)
            if not w_snap["players"]:
                em = fit_surf("NO OTHER PILOTS ONLINE RIGHT NOW", fonts["small"], GRAY, 440)
                canvas.blit(em, (inv_box.centerx - em.get_width() // 2, inv_box.centery))
            for idx_p, pl in enumerate(w_snap["players"][:4]):
                pr = pygame.Rect(inv_box.x + 16, inv_box.y + 62 + idx_p * 74, inv_box.width - 32, 64)
                draw_glass_panel(canvas, pr, CYAN, 220, 8)
                canvas.blit(fit_surf(f"{pl.get('name', 'PILOT')} [{pl.get('rank', 'BRONZE')}]", fonts["ui_bold"], WHITE, 310), (pr.x + 12, pr.y + 8))
                canvas.blit(fit_surf(f"{pl.get('status', 'IDLE')} | {pl.get('rp', 0)} RP", fonts["tiny"], GREEN, 310), (pr.x + 12, pr.y + 36))
                ib = pygame.Rect(pr.right - 108, pr.y + 12, 96, 40); p_dev = str(pl.get("dev", ""))
                if w_snap["pending_out"] == p_dev: draw_aaa_btn(canvas, ib, "SENT", fonts["tiny"], GOLD, PANEL_BG)
                else: draw_aaa_btn(canvas, ib, "INVITE", fonts["tiny"], GREEN, (16, 62, 42)); inv_btns.append((ib, p_dev))
        meta_ready = bool(sess.clients) and all(sl in sess.slots_meta for sl in sess.clients)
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
            draw_aaa_btn(canvas, lost_ok_r, "RETURN TO MENU", fonts["ui_bold"], GOLD)
        viewport.present(screen, canvas)
        q, b, tap = tracker.process(viewport, sfx)
        if q:
            if is_pub and info["role"] == "host": lobby.open_public_room(info["room_id"], close=True)
            lobby.set_fast_poll(False); voice.stop(); sess.close(); return QUIT_TOKEN
        if b and inv_open: inv_open = False; sfx.play("click"); continue
        if b or (tap and (hit_tap(cancel_r, tap) or hit_tap(back_r, tap))):
            if is_pub and info["role"] == "host": lobby.open_public_room(info["room_id"], close=True)
            lobby.set_fast_poll(False); sync_lobby_profile(db, cur_ship, "IDLE", dev_id); voice.stop(); sess.close(); return None
        if tap:
            if host_lost:
                if hit_tap(lost_ok_r, tap) or hit_tap(cancel_r, tap) or hit_tap(back_r, tap):
                    break
                continue
            if inv_open:
                if hit_tap(inv_cls_r, tap) or not inv_box.collidepoint(*tap[1]): inv_open = False; sfx.play("click"); continue
                for ib, p_dev in inv_btns:
                    if hit_tap(ib, tap): lobby.send_invite(p_dev, eff_mode, arena, my_meta, room_id=info["room_id"]); sfx.play("click"); break
                continue
            if hit_tap(inv_r, tap): inv_open = True; sfx.play("click"); continue
            if hit_tap(bg_r, tap) and bgs:
                cur_bg = (cur_bg + 1) % len(bgs)
                try: stg = load_settings(); stg["bg_idx"] = cur_bg; save_settings(stg)
                except Exception: pass
                sfx.play("click"); continue
            if info["role"] == "host" and hit_tap(pub_r, tap):
                is_pub = not is_pub; last_pub = 0.0
                if not is_pub: lobby.open_public_room(info["room_id"], close=True)
                sfx.play("click"); continue
            if hit_tap(mic_r, tap): voice.toggle_mic_quick(); sfx.play("click")
            elif hit_tap(spk_r, tap): voice.toggle_speaker(); sfx.play("click")
            elif hit_tap(chat_r, tap):
                sfx.play("click"); txt = chat_keyboard_modal(screen, canvas, viewport, clock, fonts, sfx, "ONLINE SQUAD CHAT")
                if txt == QUIT_TOKEN: voice.stop(); sess.close(); return QUIT_TOKEN
                if txt: sess.send_chat(my_meta["name"], txt)
            elif hit_tap(ship_r, tap):
                cur_ship = unlocked[(unlocked.index(cur_ship) + 1) % len(unlocked)]
                db["last_ship"] = cur_ship; save_db(db); my_meta = build_online_meta(db, cur_ship, arena, eff_mode, dev_id, ready=my_ready)
                sess._my_meta = dict(my_meta); sess.slots_meta[sess.my_slot] = dict(my_meta)
                if info["role"] == "host": sess._broadcast_lobby()
                else: sess._host_confirmed_me = False; sess.send_meta(my_meta)
                sfx.play("click")
            elif info["role"] == "host" and hit_tap(mode_r, tap):
                eff_mode = ONLINE_MODES[(ONLINE_MODES.index(eff_mode) + 1) % len(ONLINE_MODES)]
                sess.lan_mode = eff_mode; sess._broadcast_lobby(); last_pub = 0.0; sfx.play("click")
            elif info["role"] == "host" and hit_tap(map_r, tap):
                arena = "warp" if arena == "walls" else "walls"
                sess.arena_mode = arena; sess._broadcast_lobby(); last_pub = 0.0; sfx.play("click")
            elif st == "FAILED" and hit_tap(go_r, tap):
                my_ready = (info["role"] == "host")
                my_meta["ready"] = my_ready
                sess.open_room(info["room_id"], info["role"], info["my_slot"], my_meta, eff_mode, arena, hk=str(info.get("hk", "")), jk=str(info.get("jk", ""))); sfx.play("click")
            elif info["role"] == "client" and 1 in sess.clients and hit_tap(go_r, tap):
                my_ready = not my_ready
                my_meta["ready"] = my_ready
                sess._my_meta = dict(my_meta); sess.slots_meta[sess.my_slot] = dict(my_meta)
                sess.send_meta(my_meta); sfx.play("click")
            elif can_start and hit_tap(go_r, tap):
                if is_pub: lobby.open_public_room(info["room_id"], close=True)
                lobby.set_fast_poll(False); sync_lobby_profile(db, cur_ship, "IN MATCH", dev_id)
                sess.send_start_match(eff_mode, arena); sess.flush_tx_wait(0.35)
                p2_s = next((v.get("ship", cur_ship) for k, v in sess.slots_meta.items() if k != 1), cur_ship)
                pm = dict(sess.slots_meta.get(2, {"ship": p2_s})); pm["eff_lan_mode"], pm["slots"], pm["my_slot"] = eff_mode, dict(sess.slots_meta), 1
                sfx.play("win"); return sess, "host", p2_s, arena, pm
        clock.tick(60)
    lobby.set_fast_poll(False); sync_lobby_profile(db, cur_ship, "IDLE", dev_id); voice.stop(); sess.close(); return None
