import math, time, pygame
from assets_loader import draw_screen_bg, get_tinted_ship_pack, get_ui_icon, get_hero_rot
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, MAGENTA, GREEN, YELLOW, GOLD, ORANGE, RED, WHITE, GRAY, PURPLE, SHIP_CONFIG
from lifecycle import QUIT_TOKEN
from net_lan import LanSession
from voice_chat import get_voice_chat
from network_guard import get_ad_guard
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


def compute_lobby_bar_rects(sx_pad, rx_pad):
    avail_w = WIDTH - sx_pad - rx_pad
    gap_top = 10
    top_u = avail_w - gap_top * 4
    tw = [int(top_u * 0.27), int(top_u * 0.15), int(top_u * 0.18), int(top_u * 0.19)]
    tw.append(top_u - sum(tw))
    tx = sx_pad
    top_r = []
    for w in tw:
        top_r.append(pygame.Rect(tx, 96, w, 46))
        tx += w + gap_top
    launch_w = min(446, int(avail_w * 0.36))
    launch_r = pygame.Rect(WIDTH - rx_pad - launch_w, 628, launch_w, 62)
    gap_bot = 8
    left_u = (launch_r.x - 10) - sx_pad - gap_bot * 5
    bw = [int(left_u * 0.17), int(left_u * 0.13), int(left_u * 0.12), int(left_u * 0.22), int(left_u * 0.18)]
    bw.append(left_u - sum(bw))
    bx = sx_pad
    bot_r = []
    for w in bw:
        bot_r.append(pygame.Rect(bx, 636, w, 48))
        bx += w + gap_bot
    return (top_r[0], top_r[1], top_r[2], top_r[3], top_r[4],
            [(bot_r[0], "READY!"), (bot_r[1], "BOSS!"), (bot_r[2], "SHIP")],
            bot_r[3], bot_r[4], bot_r[5], launch_r)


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
    }

def _make_beam(col):
    s = pygame.Surface((164, 175), pygame.SRCALPHA)
    for y in range(175):
        a = int(68 * (y / 174.0))
        pygame.draw.line(s, (*col[:3], a), (int(26 * (1 - y / 174.0)), y), (164 - int(26 * (1 - y / 174.0)), y))
    return s

def lan_lobby_screen(screen, canvas, viewport, clock, assets, db, sfx, p1_ship, arena_mode, settings=None, bg_idx=None):
    fonts, ships, bgs = assets["fonts"], assets["ships"], (assets.get("bgs") or [])
    use_bg = _resolve_bg_idx(settings, bg_idx)
    lan_ic = get_ui_icon(assets, "nav_lan", 28)
    pad_ic = get_ui_icon(assets, "pad_squad", (250, 146)) or get_ui_icon(assets, "pedestal_holo", (240, 140))
    beams = {c: _make_beam(c) for c in (CYAN, GREEN, GOLD, MAGENTA)}
    dim_veil = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA); dim_veil.fill((4, 8, 18, 130))
    sess = LanSession(); sess.start_discovery()
    lip = sess.local_ip or ""
    default_ip = (lip.rsplit(".", 1)[0] + ".1") if (lip.count(".") == 3 and not lip.startswith("127.") and not lip.endswith(".1")) else "192.168.43.1"
    ip_str, status, role, connecting, meta_sent = default_ip, "HOST OR JOIN 4-PLAYER WI-FI SQUAD", None, False, False
    lan_modes = [("COOP_WAVE", "4P CO-OP WAVES"), ("BOSS_RAID", "4P BOSS RAID"), ("TDM_2V2", "2V2 SQUAD BRAWL"), ("DUEL", "4P FFA / 1V1"), ("COOP_CAMP", "4P CAMPAIGN")]
    arenas = ["walls", "warp"]
    ar_idx, lm_idx = (arenas.index(arena_mode) if arena_mode in arenas else 0), 0
    unlocked = [k for k in SHIP_CONFIG if k in ships and is_ship_unlocked(db, k)] or [p1_ship]
    drawer_open, d_anim, pulse, tracker, lobby_pings, voice = True, 1.0, 0.0, UITapTracker(), {}, get_voice_chat()
    my_ready, last_join_ip, host_dropped = False, "", False
    l_in, _, r_in, _ = get_display_cutout_insets()
    sx_pad = max(44, min(68, l_in + 16 if l_in else 44))
    rx_pad = max(44, min(68, r_in + 16 if r_in else 44))

    mode_btn, map_btn, bg_btn, name_btn, net_tog_btn, ping_btns, chat_btn, mic_btn, spk_btn, launch_r = compute_lobby_bar_rects(sx_pad, rx_pad)
    retry_r = pygame.Rect(WIDTH - rx_pad - 134, 148, 134, 30)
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
            sess.start_discovery()
        for k_p in list(lobby_pings):
            lobby_pings[k_p][1] -= 1
            if lobby_pings[k_p][1] <= 0: del lobby_pings[k_p]

        draw_screen_bg(canvas, assets, use_bg, dim_alpha=88, use_lobby=True); ppos = tracker.pressed_pos()
        back_r = draw_safe_header(canvas, fonts, "4P SQUAD LOBBY", "< BACK", f"IP: {sess.local_ip}", CYAN, ppos)
        bg_name = bgs[use_bg % len(bgs)][0] if bgs else "SPACE"
        cur_m_lbl = lan_modes[lm_idx][1] if role != "client" else sess.lan_mode
        cur_ar_lbl = arenas[ar_idx].upper() if role != "client" else str(sess.arena_mode).upper()
        draw_aaa_btn(canvas, mode_btn, f"MODE: {cur_m_lbl}", fonts["small"], GOLD, (24, 34, 62))
        draw_aaa_btn(canvas, map_btn, f"MAP: {cur_ar_lbl}", fonts["small"], PURPLE)
        draw_aaa_btn(canvas, bg_btn, f"BG: {bg_name[:10]}", fonts["small"], CYAN)
        draw_aaa_btn(canvas, name_btn, f"NAME: {str(db.get('callsign') or 'PILOT')[:8].upper()}", fonts["small"], GREEN)
        draw_aaa_btn(canvas, net_tog_btn, "CLOSE DRAWER" if drawer_open else "HOST / JOIN IP", fonts["small"], ORANGE if drawer_open else CYAN, icon_surf=lan_ic)

        stp_idx, stp_lbl, stp_err, stp_col = lan_stepper_state(sess, role, connecting, host_dropped)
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
            draw_aaa_btn(canvas, pygame.Rect(sr.x + 14, sr.y + 12, sr.width - 28, 34), f"P{sl} • {tag}", fonts["small"], scol if smeta else GRAY, (18, 28, 52))
            if smeta: canvas.blit(beams[scol], (sr.centerx - 82, sr.y + 62))
            if pad_ic: canvas.blit(pad_ic, pad_ic.get_rect(center=(sr.centerx, sr.y + 244)).topleft)
            if smeta:
                sk = smeta.get("ship", "ship_first.png")
                if sk not in ships: sk = next(iter(ships))
                pack = get_tinted_ship_pack(ships, sk, smeta.get("skin", "default"))
                rot_s = get_hero_rot(pack[0], math.sin(pulse + sl) * 14.0, 0.88)
                canvas.blit(rot_s, rot_s.get_rect(center=(sr.centerx, int(sr.y + 168 + math.sin(pulse * 1.6 + sl) * 5))).topleft)
                pet_p = (assets.get("pets") or {}).get(smeta.get("pet", "none"))
                if pet_p: canvas.blit(pet_p["hud"], (sr.right - 66, int(sr.y + 114 + math.sin(pulse * 2 + sl) * 6)))
                nc_r = pygame.Rect(sr.x + 12, sr.bottom - 134, sr.width - 24, 120); draw_glass_panel(canvas, nc_r, scol, 225, 10)
                p_im = (assets.get("pilots") or {}).get(smeta.get("pilot", "pilot_nova"), {}).get("sm")
                if p_im: canvas.blit(p_im, (nc_r.x + 10, nc_r.y + 14))
                snm = SHIP_CONFIG.get(sk, {}).get("name", "FIGHTER").upper()
                canvas.blit(fit_surf(str(smeta.get("name", "PILOT")).upper(), fonts["h2"], scol, 178), (nc_r.x + 70, nc_r.y + 14))
                canvas.blit(fit_surf(snm, fonts["small"], WHITE, 178), (nc_r.x + 70, nc_r.y + 46))
                canvas.blit(fit_surf(f"{SHIP_CONFIG.get(sk, {}).get('weapon', '').upper()} • {SHIP_CONFIG.get(sk, {}).get('ability', '')}", fonts["tiny"], GOLD, nc_r.width - 20), (nc_r.x + 10, nc_r.bottom - 30))
            else:
                wt = fit_surf("WAITING FOR SQUADMATE...", fonts["small"], GRAY, sr.width - 28); canvas.blit(wt, (sr.centerx - wt.get_width() // 2, sr.bottom - 76))
            if sl in spk_map:
                for bi in range(5):
                    bh = 6 + int((spk_map[sl] / 100.0) * 18 * ((bi % 2) + 1))
                    pygame.draw.rect(canvas, GREEN, (sr.right - 52 + bi * 7, sr.y + 62 - bh // 2, 4, bh), border_radius=2)
            if sl in lobby_pings:
                pb_r = pygame.Rect(sr.x + 28, sr.y + 54, sr.width - 56, 36); draw_glass_panel(canvas, pb_r, GOLD, 235, 8)
                pt = fit_surf(lobby_pings[sl][0], fonts["small"], GOLD, pb_r.width - 12); canvas.blit(pt, (pb_r.centerx - pt.get_width() // 2, pb_r.centery - pt.get_height() // 2))

        for pr, pt in ping_btns:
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
                nb = pygame.Rect(58 + dx_n, 560, 440, 122); draw_aaa_card(canvas, nb, GREEN, False, 12, 210)
                rooms = list(sess.discovered_rooms.items())
                if not rooms: nt = fit_surf("Scanning Wi-Fi for Squad Rooms...", fonts["small"], GRAY, 410); canvas.blit(nt, (nb.centerx - nt.get_width() // 2, nb.centery - 10))
                for idx, (rip, rinfo) in enumerate(rooms[:2]):
                    rr = pygame.Rect(nb.x + 12, nb.y + 12 + idx * 52, nb.width - 24, 44)
                    draw_aaa_btn(canvas, rr, f"{rinfo['name']} [{rinfo['cnt']}/{rinfo['max']}] {rip} >", fonts["small"], GREEN, icon_surf=lan_ic); room_btns.append((rr, rip))
            else:
                canvas.blit(fonts["h2"].render("SQUAD ROOM ACTIVE!", True, GREEN), (dbox.x + 24, dbox.y + 74))
                canvas.blit(fonts["h2"].render(f"HOST IP: {sess.local_ip}", True, GOLD), (dbox.x + 24, dbox.y + 126))
                canvas.blit(fit_surf("Friends on same Wi-Fi/Hotspot can tap Auto-Join!", fonts["small"], WHITE, 430), (dbox.x + 24, dbox.y + 180))

        viewport.present(screen, canvas)
        quit_req, back_req, tap = tracker.process(viewport, sfx)
        if quit_req: voice.stop(); sess.close(); return QUIT_TOKEN
        if back_req:
            if drawer_open and role is not None: drawer_open = False; sfx.play("click")
            else: voice.stop(); sess.close(); return None
        if tap:
            if hit_tap(back_r, tap): sfx.play("click"); voice.stop(); sess.close(); return None
            if hit_tap(net_tog_btn, tap): drawer_open = not drawer_open; sfx.play("click"); continue
            if hit_tap(name_btn, tap):
                sfx.play("click")
                if edit_callsign_modal(screen, canvas, viewport, clock, fonts, sfx, db) == QUIT_TOKEN: voice.stop(); sess.close(); return QUIT_TOKEN
                hm = _build_local_meta(db, p1_ship, arenas[ar_idx], lan_modes[lm_idx][0], ready=my_ready)
                if role == "host": sess.slots_meta[1] = hm; sess._broadcast_lobby()
                elif role == "client" and sess.connected: sess.send_meta(hm)
            elif hit_tap(mode_btn, tap) and role != "client":
                lm_idx = (lm_idx + 1) % len(lan_modes)
                if role == "host": sess.lan_mode = lan_modes[lm_idx][0]; sess._broadcast_lobby()
                sfx.play("click")
            elif hit_tap(map_btn, tap) and role != "client":
                ar_idx = (ar_idx + 1) % len(arenas)
                if role == "host": sess.arena_mode = arenas[ar_idx]; sess._broadcast_lobby()
                sfx.play("click")
            elif hit_tap(bg_btn, tap) and bgs:
                use_bg = (use_bg + 1) % len(bgs)
                if settings is not None: settings["bg_idx"] = use_bg; save_settings(settings)
                sfx.play("click")
            elif last_join_ip and role is None and not connecting and hit_tap(retry_r, tap):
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
                        sfx.play("click"); break
        clock.tick(60)
