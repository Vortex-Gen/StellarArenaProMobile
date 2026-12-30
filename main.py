import math, os, random, traceback, pygame
from config import (
    WIDTH, HEIGHT, ARENA_W, ARENA_H, FPS, APP_TITLE,
    CYAN, MAGENTA, GREEN, GOLD, ORANGE, RED, WHITE, PURPLE, SHARD_REWARDS, SHIP_CONFIG, BOSS_KEYS, DAILY_MODIFIERS,
    UPGRADE_CONFIG, CHIPS_CONFIG, SKINS_CONFIG, TRAILS_CONFIG, PILOTS_CONFIG, PETS_CONFIG,
)
from storage import load_db, save_db, load_settings, save_settings, unlock_achievement
from progression import get_ship_upgrades, advance_daily_mission, add_pilot_xp, apply_ranked_result, get_ship_evo_level
from assets_loader import load_all_assets, load_splash_surface, prewarm_ship_rot, get_ui_icon
from audio import SoundBank
from fx import ParallaxStarfield, FXManager, wrapped_delta, wrapped_dist
from entities import Spaceship, BossShip
from entities_world import AnimatedAsteroid, PowerUp, resolve_asteroid_collisions, ArenaHazards, CaptureBeacon
from touch_controls import TouchControls
from perks import perk_draft_overlay, pick_random_perks, apply_perk_to_ship
from monetization import get_ad_manager
from platform_android import init_android_platform, apply_immersive_mode, trigger_haptic
from ai import update_ai_ship
from camera import Camera2D, draw_tactical_minimap, draw_radar_arrows
from voice_chat import get_voice_chat
from lifecycle import handle_common_event, first_run_consent_modal, is_back_event, is_backgrounded, QUIT_TOKEN
from paths import is_android, get_user_data_dir
from tutorial_ui import run_combat_onboarding
from ui import main_menu, hangar_select, settings_and_hud_screen, missions_modal, records_and_manual_screen, campaign_select_screen, pause_modal, CAMPAIGN_SECTORS
from ui_overlays import lan_lobby_screen, lan_rematch_wait, second_wind_revive_modal, round_or_match_overlay
from viewport import Viewport
from updater import check_for_update_async, maybe_show_update_modal
from match_helpers import (
    get_arena_bg, handle_ship_pair_collision, draw_match_hud, draw_bullet_fx,
    draw_announcer_banner, draw_tutorial_banner, apply_powerup_pickup,
    spawn_wave_enemies, emit_lan_fx, apply_lan_fx, sync_lan_ship_visuals,
    unpack_lan_state, step_lan_client_interp,
    draw_lan_asteroids, draw_lan_powerups, draw_lan_missiles, draw_lan_orbs,
    trigger_killstreak, draw_threat_arrows,
    VOICE_MIC_RECT, VOICE_SPK_RECT, draw_voice_hud,
)
from match_combat import step_bullets_and_missiles, step_coop_revive_and_orbs, pack_lan_state, draw_lan_enemies
from match_deep import spawn_test_targets, maybe_spawn_wave_event, step_deep_combat, draw_deep_hud, grant_bounty_reward, TestFlightSandbox

class _HudEnemyProxy:
    def __init__(self, e):
        et = str(e.get("et", "") or "")
        self.name = "BOUNTY ACE" if et == "BOUNTY" else (f"ELITE {et}" if et else ("OVERLORD BOSS" if e.get("b") else "ENEMY ACE"))
        self.health, self.max_hp = float(e.get("hp", 1)), float(e.get("mhp", 1))
        self.shield = float(e.get("sh", 0))
        self.max_shield = max(50.0, float(e.get("msh", self.shield)))
        self.is_boss = bool(e.get("b"))
        self.boss_phase = int(e.get("bp", 1))
        self.stagger_timer = int(e.get("sg", 0))

def _warm_list(ships):
    for s in ships[:8]:
        if s:
            rhi, rfl = prewarm_ship_rot((s.high_img, s.flash_img, s.prev_img, s.hud_img, s.rot_hi, s.rot_fl))[4:6]
            s.rot_hi, s.rot_fl = rhi, rfl

def run_match(screen, canvas, viewport, clock, assets, db, sfx, settings, touch_ctrl, mode, p1_ship, p2_ship, ai_diff, arena_mode, bg_idx, lan_info=None, sector_idx=0):
    fonts, ships_assets, bgs = assets["fonts"], assets["ships"], assets["bgs"]
    vfx_assets, proj_assets, ui_icons = assets.get("vfx") or {}, assets.get("projectiles") or {}, assets.get("ui_icons") or {}
    pets_assets = assets.get("pets") or {}
    fx, stars, hazards = FXManager(fonts, vfx_assets, ui_icons), ParallaxStarfield(ARENA_W, ARENA_H), ArenaHazards(vfx_assets, ui_icons)
    fx.quality = settings.get("gfx_quality", "HIGH")
    if mode == "LAN" and lan_info and lan_info[1] == "host": fx._lan_hook = lambda ev: emit_lan_fx(lan_info[0], ev)
    cam, haptics_on = Camera2D(WIDTH, HEIGHT, ARENA_W, ARENA_H), bool(settings.get("haptics", True))
    voice = get_voice_chat() if mode == "LAN" else None
    is_lan_client = bool(mode == "LAN" and lan_info and lan_info[1] == "client")
    is_lan_host = bool(mode == "LAN" and lan_info and lan_info[1] == "host")
    lan_sess, pm = (lan_info[0] if lan_info else None), (lan_info[4] if lan_info else {})
    lan_sub = pm.get("eff_lan_mode", "COOP_WAVE") if mode == "LAN" else "DUEL"
    is_coop, is_tdm, is_ffa = bool(mode == "LAN" and lan_sub in ("COOP_WAVE", "BOSS_RAID", "COOP_CAMP")), bool(mode == "LAN" and lan_sub == "TDM_2V2"), bool(mode == "LAN" and lan_sub == "DUEL")
    eff_mode, allow_meta = (lan_sub if mode == "LAN" else mode), (mode not in ("LOCAL2P", "TEST_FLIGHT"))
    eq_sk, eq_tr, eq_pil, eq_pet, eq_ch = db.get("equipped_skin", "default"), db.get("equipped_trail", "default"), db.get("equipped_pilot", "pilot_nova"), db.get("equipped_pet", "wingman"), db.get("equipped_chips", [])
    evo_p1, players_map = get_ship_evo_level(db, p1_ship)[0], {}

    if mode == "LAN":
        slots = {int(k): v for k, v in (pm.get("slots") or {}).items()} or {1: pm, 2: pm}
        if is_lan_host and lan_sess:
            for csl in list(lan_sess.clients.keys()):
                if int(csl) not in slots:
                    slots[int(csl)] = dict((getattr(lan_sess, "slots_meta", None) or {}).get(int(csl)) or {"ship": p2_ship, "name": f"P{csl}"})
        my_slot, n_sl = int(pm.get("my_slot", 1 if is_lan_host else 2)), len(slots)
        coop_pos = {1: (180, 175), 2: (180, 315), 3: (180, 455), 4: (180, 595)}
        pvp_pos = {1: (180, 220), 2: (ARENA_W - 180, 220), 3: (180, ARENA_H - 160), 4: (ARENA_W - 180, ARENA_H - 160)}
        for sl in sorted(slots.keys()):
            sm = slots[sl]; sd = "left" if is_coop else (("left" if sl in (1, 3) else "right") if (is_tdm or n_sl <= 2) else f"p{sl}")
            sx, sy = (coop_pos if is_coop else pvp_pos).get(sl, (220, 360))
            if sl == my_slot: shp = Spaceship(ships_assets, sx, sy, p1_ship, sd, get_ship_upgrades(db, p1_ship), eq_sk, eq_tr, eq_pil, eq_pet, pets_assets, eq_ch, evo_p1, vfx_assets, proj_assets)
            else:
                mlv = UPGRADE_CONFIG["max_level"]; r_sh = sm.get("ship", p2_ship)
                v_sh = r_sh if (r_sh in SHIP_CONFIG and r_sh in ships_assets and r_sh not in BOSS_KEYS) else next((k for k in SHIP_CONFIG if k in ships_assets and k not in BOSS_KEYS), p1_ship)
                r_up = sm.get("upgrades") if isinstance(sm.get("upgrades"), dict) else {}
                v_up = {k: max(0, min(mlv, int(r_up.get(k, 0) or 0))) for k in ("hp", "shield", "speed", "cd")}
                v_sk = sm.get("skin") if sm.get("skin") in SKINS_CONFIG else "default"
                v_tr = sm.get("trail") if sm.get("trail") in TRAILS_CONFIG else "default"
                v_pl = sm.get("pilot") if sm.get("pilot") in PILOTS_CONFIG else "pilot_nova"
                v_pt = sm.get("pet") if sm.get("pet") in PETS_CONFIG else "none"
                v_ch = [c for c in (sm.get("chips") or []) if c in CHIPS_CONFIG][:4]
                shp = Spaceship(ships_assets, sx, sy, v_sh, sd, v_up, v_sk, v_tr, v_pl, v_pt, pets_assets, v_ch, 0, vfx_assets, proj_assets)
            players_map[sl] = shp
        p1, p2 = players_map.get(1) or next(iter(players_map.values())), players_map.get(2); me_ship = players_map.get(my_slot, p1)
        opp_ship = next((s for s in players_map.values() if s.side != me_ship.side), None) if not is_coop else None
    else:
        my_slot = 1; p1 = Spaceship(ships_assets, 180, ARENA_H // 2, p1_ship, "left", get_ship_upgrades(db, p1_ship), eq_sk, eq_tr, eq_pil, eq_pet, pets_assets, eq_ch, evo_p1, vfx_assets, proj_assets); p2 = None
        if eff_mode in ("ARCADE", "RANKED", "LOCAL2P"):
            p2_u, use_diff = (get_ship_upgrades(db, p2_ship) if mode == "LOCAL2P" else {}), ai_diff
            if mode in ("ARCADE", "RANKED"):
                pool_p2 = [k for k in SHIP_CONFIG if k in ships_assets and k not in BOSS_KEYS] or list(ships_assets.keys())
                if mode == "RANKED":
                    rp_v = int(db.get("rank_rp", 0)); use_diff = "EASY" if rp_v < 300 else ("NORMAL" if rp_v < 1000 else ("HARD" if rp_v < 2200 else "INSANE"))
                    wt = ("STARTER", "PRO", "SPECIAL") if rp_v < 400 else (("PRO", "ELITE") if rp_v < 1500 else ("ELITE", "MYTHIC", "CELESTIAL"))
                    p2_ship = random.choice([k for k in pool_p2 if SHIP_CONFIG.get(k, {}).get("tier") in wt] or pool_p2)
                else: p2_ship = random.choice([k for k in pool_p2 if k != p1_ship] or pool_p2)
            p2 = Spaceship(ships_assets, ARENA_W - 180, ARENA_H // 2, p2_ship, "right", p2_u, "default", "default", "pilot_nova", "none", pets_assets, [], 0, vfx_assets, proj_assets)
            if mode in ("ARCADE", "RANKED"):
                p2.personality = random.choice(("BALANCED", "RUSHER", "SNIPER", "TANK"))
                if use_diff == "EASY": p2.max_hp *= 0.85; p2.health = p2.max_hp; p2.speed *= 0.86
                elif use_diff == "NORMAL": p2.max_hp *= 0.94; p2.health = p2.max_hp; p2.speed *= 0.92
        players_map = {1: p1}
        if p2: players_map[2] = p2
        me_ship, opp_ship = p1, p2

    me_ship.fever_timer, daily_timer, beacons, lan_pings = 0, (3600 if eff_mode == "DAILY" else 0), [], {}
    daily_mod = DAILY_MODIFIERS[int(__import__("datetime").date.today().toordinal()) % len(DAILY_MODIFIERS)] if eff_mode == "DAILY" else None
    if daily_mod:
        me_ship.dmg_mult = daily_mod.get("dmg", 1.0); me_ship.max_hp *= daily_mod.get("hp", 1.0); me_ship.health = me_ship.max_hp
        me_ship.overdrive_charge = 0.0; me_ship.ability_max_cd = int(me_ship.ability_max_cd * daily_mod.get("cd", 1.0))
        me_ship.max_missiles += daily_mod.get("msl", 0); me_ship.missiles = min(me_ship.max_missiles, me_ship.missiles + daily_mod.get("msl", 0))

    wave_num, score, combo, combo_timer, shards_run, revive_used, lan_bonus = 1, 0, 0, 0, 0, False, 0
    kill_streak, ann_txt, ann_col, ann_timer, kill_feed, pending_end, end_delay_t = 0, "", GOLD, 0, [], None, 0
    sec_cfg = CAMPAIGN_SECTORS[sector_idx % len(CAMPAIGN_SECTORS)]; sec_title = f"S{sector_idx + 1}: {sec_cfg.get('name', 'SECTOR')}"
    eff_ai_diff = sec_cfg.get("ai_diff", ai_diff) if eff_mode in ("CAMPAIGN", "COOP_CAMP") else ai_diff
    if eff_mode == "RANKED": rp_v = int(db.get("rank_rp", 0)); eff_ai_diff = "EASY" if rp_v < 300 else ("NORMAL" if rp_v < 1000 else ("HARD" if rp_v < 2200 else "INSANE"))
    if eff_mode in ("CAMPAIGN", "COOP_CAMP"): arena_mode = "walls" if sec_cfg.get("arena_mode", arena_mode) == "cage" else sec_cfg.get("arena_mode", arena_mode)
    sandbox = TestFlightSandbox() if eff_mode == "TEST_FLIGHT" else None
    if eff_mode == "TEST_FLIGHT":
        enemies = spawn_test_targets(ships_assets, 2, stationary=True, vfx_assets=vfx_assets, proj_assets=proj_assets)
        opp_ship = enemies[0]
    elif eff_mode in ("ARCADE", "RANKED", "LOCAL2P"): enemies = [p2] if p2 else []
    elif mode == "LAN" and (is_tdm or is_ffa): enemies = [s for s in players_map.values() if s.side != me_ship.side]
    else:
        enemies = [] if is_lan_client else spawn_wave_enemies(ships_assets, 1, sector_idx if eff_mode in ("CAMPAIGN", "COOP_CAMP") else None, boss_raid=(eff_mode in ("BOSS_RAID", "BOSS_RUSH") or (daily_mod and daily_mod.get("boss"))), vfx_assets=vfx_assets, proj_assets=proj_assets)
        if enemies: opp_ship = enemies[0]
    _warm_list(list(players_map.values()) + list(enemies))
    for _en in enemies:
        fx.add_spawn_portal(_en.x, _en.y, RED if isinstance(_en, BossShip) else CYAN, 72 if isinstance(_en, BossShip) else 44, 44)
    allies = [s for s in players_map.values() if s.side == me_ship.side] if (is_coop or is_tdm) else [me_ship]
    has_boss = any(isinstance(e, BossShip) for e in enemies) or (eff_mode in ("BOSS_RAID", "BOSS_RUSH"))
    sfx.play_bgm("boss" if has_boss else "battle")
    if daily_mod: ann_txt, ann_col, ann_timer = f"DAILY: {daily_mod['name']} ({daily_mod['desc']})", PURPLE, 110
    elif has_boss: ann_txt, ann_col, ann_timer = "WARNING: OVERLORD INBOUND!", RED, 100
    if has_boss:
        fx.trigger_edge_flash(RED, 24)
        fx.trigger_shake(10, 2); sfx.play("boss")
    bullets, missiles, powerups, lan_ast, lan_msl, lan_pu, lan_en, lan_orbs, lan_pu_c = [], [], [], [], [], [], [], [], {}
    asteroids = [AnimatedAsteroid(assets["ast_large"], assets["ast_small"]) for _ in range(3)]
    pu_timer, accum, step_dt, slow_div, lock_pulse, low_fps_t, hi_fps_t, last_lan_st = 300, 0.0, 1.0 / 60.0, 0, 0.0, 0, 0, None
    lan_st_age = 0
    tut_timer = 0
    lan_q_btns = [(pygame.Rect(420 + pi * 112, HEIGHT - 48, 102, 34), fonts['tiny'].render(pt, True, WHITE)) for pi, pt in enumerate(('HELP!', 'BOSS!', 'ULT!', 'NICE!'))]
    if mode not in ("LOCAL2P", "LAN") and not settings.get("tutorial_done", False):
        def _bg_onb():
            canvas.blit(get_arena_bg(bgs[bg_idx % len(bgs)][1], (WIDTH, HEIGHT)), (0, 0)) if bgs else canvas.fill((6, 10, 22))
            for _s in list(players_map.values()) + list(enemies):
                if _s and _s.health > 0: _s.draw(canvas, arena_mode, 0, 0)
            draw_match_hud(canvas, fonts, me_ship, opp_ship, eff_mode, wave_num, score, combo, sec_title, bgs[bg_idx % len(bgs)][0] if bgs else "SPACE", [], 0)
        if run_combat_onboarding(screen, canvas, viewport, clock, fonts, sfx, touch_ctrl, get_ui_icon(assets, "ui_tap_hand", 76), _bg_onb) == QUIT_TOKEN:
            return QUIT_TOKEN, sector_idx
        settings["tutorial_done"] = True; save_settings(settings); tut_timer = 180; accum = 0.0
    touch_ctrl.reset()

    def _add_sh(amt):
        nonlocal shards_run
        shards_run += int(amt)

    def _on_enemy_kill(en):
        nonlocal score, combo, combo_timer, shards_run, kill_streak, ann_txt, ann_col, ann_timer
        for ps in players_map.values():
            if ps.side != en.side and ps.health > 0: ps.on_enemy_destroyed(fx)
        combo += 1; combo_timer = 210; kill_streak += 1; is_b = isinstance(en, BossShip)
        fx.add_kill_fx(en.x, en.y, db.get("equipped_kill_fx", "default")); fx.spawn_orbs(en.x, en.y, 7 if is_b else 3, 2 if is_b else 1)
        fx.trigger_shake(15 if is_b else 8, 6 if is_b else 2); sfx.play("explosion")
        kill_feed.append([f"DESTROYED {en.name.upper()}", GOLD if is_b else CYAN, 200])
        ks_msg = trigger_killstreak(me_ship, kill_streak, enemies, missiles, fx, sfx, arena_mode)
        if ks_msg: kill_feed.append([ks_msg, GOLD, 210])
        if ks_msg or is_b: fx.trigger_edge_flash(GOLD, 12)
        ann_txt, ann_col = ("BOSS OBLITERATED!", GOLD) if is_b else {1: ("FIRST BLOOD!", CYAN), 2: ("DOUBLE KILL!", GREEN), 3: ("TRIPLE KILL!", GOLD)}.get(kill_streak, ("GODLIKE!", MAGENTA))
        ann_timer = 75
        if is_lan_host: emit_lan_fx(lan_sess, {"t": "exp", "x": round(en.x, 1), "y": round(en.y, 1), "c": list(ORANGE), "r": 120, "sh": 10}); emit_lan_fx(lan_sess, {"t": "sfx", "k": "explosion"})
        trigger_haptic(haptics_on, 45 if is_b else 24)
        grant_bounty_reward(en, fx, db, allow_meta)
        if allow_meta:
            db["best_combo"] = max(db.get("best_combo", 0), combo); mult = 2 if getattr(me_ship, "fever_timer", 0) > 0 else 1
            shards_run += (SHARD_REWARDS["boss_kill"] if is_b else (22 + combo * 3)) * mult; score += (1000 if is_b else 150) * max(1, combo); advance_daily_mission(db, "kills", 1)
            if getattr(en, "elite_tag", None): db["gems"] = db.get("gems", 0) + 2; fx.add_text(en.x, en.y - 36, "+2 CORES (ELITE!)", CYAN)
            if is_b: db["gems"] = db.get("gems", 0) + SHARD_REWARDS["boss_gems"]; advance_daily_mission(db, "boss", 1); unlock_achievement(db, "wave_5", fx.add_achievement_toast)

    def _finish_match(won):
        if mode == "LOCAL2P":
            sfx.play("win"); return round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, "PLAYER 1 WINS!" if won else "PLAYER 2 WINS!", "LOCAL DUEL COMPLETE", GREEN if won else MAGENTA, [f"P1 DMG: {p1.damage_dealt} | P2 DMG: {p2.damage_dealt if p2 else 0}"])
        if is_lan_client or is_lan_host:
            earned = ((SHARD_REWARDS["match_win"] if won else SHARD_REWARDS["match_loss"]) + lan_bonus) * (2 if db.get("vip_pass") else 1)
            db["matches"] = db.get("matches", 0) + 1; db["total_damage"] = db.get("total_damage", 0) + int(me_ship.damage_dealt)
            is_onl = bool(getattr(lan_sess, 'is_online', False))
            rp_info = apply_ranked_result(db, won) if (is_onl and eff_mode in ('DUEL', 'TDM_2V2')) else None
            if won:
                db["p1_wins"] = db.get("p1_wins", 0) + 1
                db.setdefault("ship_wins", {})[p1_ship] = db.get("ship_wins", {}).get(p1_ship, 0) + 1
            db["shards"] = db.get("shards", 0) + earned; add_pilot_xp(db, 180 if won else 90); save_db(db)
            is_cc = (eff_mode == "COOP_CAMP"); is_cf = (is_cc and sector_idx == len(CAMPAIGN_SECTORS) - 1)
            return round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, "VICTORY!" if won else "DEFEAT", sec_title if is_cc else f"{len(players_map)}P LAN {eff_mode}", GREEN if won else RED, [f"REWARD: +{earned} SHARDS", f"DAMAGE: {int(me_ship.damage_dealt)} | WAVE: {wave_num}"], is_campaign=is_cc, campaign_won=won, is_final_sector=is_cf, allow_ad_double=True, shards_earned=earned, rp_info=rp_info)
        rp_info = apply_ranked_result(db, won) if mode == "RANKED" else None
        db["matches"] = db.get("matches", 0) + 1; db["total_damage"] = db.get("total_damage", 0) + me_ship.damage_dealt
        if won:
            db["p1_wins"] = db.get("p1_wins", 0) + 1; db["p1_streak"] = db.get("p1_streak", 0) + 1; db["best_streak"] = max(db.get("best_streak", 0), db["p1_streak"])
            db.setdefault("ship_wins", {})[p1_ship] = db.get("ship_wins", {}).get(p1_ship, 0) + 1; advance_daily_mission(db, "wins", 1); unlock_achievement(db, "first_blood", fx.add_achievement_toast)
            if me_ship.health >= me_ship.max_hp * 0.99: unlock_achievement(db, "untouchable", fx.add_achievement_toast)
            if db["p1_streak"] >= 3: unlock_achievement(db, "streak_3", fx.add_achievement_toast)
        else: db["p1_streak"] = 0; db["ai_wins"] = db.get("ai_wins", 0) + 1
        stars_e = (3 if me_ship.health > me_ship.max_hp * 0.7 else (2 if me_ship.health > me_ship.max_hp * 0.35 else 1)) if won else 0
        is_final = (mode == "CAMPAIGN" and sector_idx == len(CAMPAIGN_SECTORS) - 1); sec_b = int(sec_cfg.get("reward", 150)) if (mode == "CAMPAIGN" and won) else 0
        if mode == "CAMPAIGN" and won:
            db.setdefault("campaign_stars", {})[str(sector_idx)] = max(int(db.get("campaign_stars", {}).get(str(sector_idx), 0)), stars_e)
            db["campaign_unlocked"] = max(int(db.get("campaign_unlocked", 0)), min(len(CAMPAIGN_SECTORS) - 1, sector_idx + 1))
            if is_final: sec_b += 500
        earned = ((SHARD_REWARDS["match_win"] if won else SHARD_REWARDS["match_loss"]) + shards_run + sec_b) * (2 if db.get("vip_pass") else 1)
        db["shards"] = db.get("shards", 0) + earned; lvl_ups = add_pilot_xp(db, (180 + stars_e * 40) if won else (90 + wave_num * 20)); save_db(db)
        lines = [f"STAR SHARDS: +{earned}", f"DMG: {me_ship.damage_dealt} | CRITS: {getattr(me_ship, 'crit_count', 0)} | GRAZE: {getattr(me_ship, 'graze_count', 0)}"] + [f"LEVEL UP -> LV.{lv} (+{bs} SH)" for lv, bs, _ in lvl_ups]
        sfx.play("win" if won else "explosion")
        hdr = "CAMPAIGN COMPLETE!" if (won and is_final) else ("SECTOR CLEARED!" if (won and mode == "CAMPAIGN") else ("VICTORY!" if won else "DEFEAT"))
        return round_or_match_overlay(screen, canvas, viewport, clock, assets, sfx, db, hdr, sec_title if mode == "CAMPAIGN" else f"{mode} COMPLETE", GOLD if (won and is_final) else (GREEN if won else RED), lines, is_campaign=(mode == "CAMPAIGN"), campaign_won=won, is_final_sector=is_final, allow_ad_double=True, shards_earned=earned, rp_info=rp_info)

    while True:
        dt = min(0.034, clock.tick(FPS) / 1000.0)
        if 0.010 <= dt <= 0.026 and accum < step_dt: accum = step_dt
        else: accum += dt
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport): return QUIT_TOKEN, sector_idx
            if is_back_event(ev) or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_p):
                touch_ctrl.reset(); act = pause_modal(screen, canvas, viewport, clock, fonts, sfx, settings, touch_ctrl, assets, hide_restart=(mode == "LAN"))
                bg_idx = int(settings.get("bg_idx", bg_idx)); touch_ctrl.reset()
                if act != "RESUME": return act, sector_idx
            if mode == "LAN" and lan_sess:
                lp = None
                if ev.type == pygame.FINGERDOWN and not viewport.sdl_scaled:
                    lp = viewport.norm_to_logical(ev.x, ev.y)
                elif ev.type == pygame.MOUSEBUTTONDOWN and getattr(ev, "button", 1) == 1 and (viewport.sdl_scaled or not getattr(ev, "touch", False)):
                    lp = viewport.screen_to_logical(*ev.pos)
                if lp is not None:
                    if voice and VOICE_MIC_RECT.inflate(16, 12).collidepoint(*lp):
                        voice.toggle_mic_quick(); sfx.play("click"); continue
                    if voice and VOICE_SPK_RECT.inflate(16, 12).collidepoint(*lp):
                        voice.toggle_speaker(); sfx.play("click"); continue
                    hit_q = False
                    for pi, pt in enumerate(("HELP!", "BOSS!", "ULT!", "NICE!")):
                        if pygame.Rect(420 + pi * 112, HEIGHT - 48, 102, 34).collidepoint(*lp):
                            lan_sess.send_ping(pt); sfx.play("click"); hit_q = True; break
                    if hit_q: continue
            if sandbox is not None and sandbox.handle_event(ev, viewport, me_ship, ships_assets, enemies, fx, sfx, vfx_assets, proj_assets):
                _warm_list(enemies)
                if enemies:
                    opp_ship = enemies[0]
                continue
            touch_ctrl.handle_event(ev)
        if is_backgrounded(): accum = 0.0; continue
        if touch_ctrl.consume_pause():
            touch_ctrl.reset(); act = pause_modal(screen, canvas, viewport, clock, fonts, sfx, settings, touch_ctrl, assets, hide_restart=(mode == "LAN"))
            bg_idx = int(settings.get("bg_idx", bg_idx)); touch_ctrl.reset()
            if act != "RESUME": return act, sector_idx
        if touch_ctrl.consume_autofire(): sfx.play("click")
        for _sim_step in range(1 if clock.get_fps() and clock.get_fps() < 48 else 2):
            if accum < step_dt: break
            accum -= step_dt; lock_pulse += 0.12
            if getattr(me_ship, "fever_timer", 0) > 0: me_ship.fever_timer -= 1
            if fx.slowmo_timer > 0:
                slow_div = (slow_div + 1) % 3
                if slow_div != 0: fx.update(); continue
            if end_delay_t > 0:
                end_delay_t -= 1; fx.update()
                if end_delay_t == 0 and pending_end is not None:
                    res = _finish_match(pending_end)
                    return res, (sector_idx if (mode == "CAMPAIGN" and sector_idx == len(CAMPAIGN_SECTORS) - 1) else (sector_idx + 1 if (mode == "CAMPAIGN" and pending_end) else sector_idx))
                continue
            if tut_timer > 0: tut_timer -= 1
            if ann_timer > 0: ann_timer -= 1
            for kf in kill_feed[:]:
                kf[2] -= 1
                if kf[2] <= 0: kill_feed.remove(kf)
            if fx.hitstop > 0: fx.hitstop -= 1; continue
            if combo_timer > 0:
                combo_timer -= 1
                if combo_timer == 0: combo = 0

            keys, c1, t_act = pygame.key.get_pressed(), settings["controls"]["p1"], touch_ctrl.get_p1_actions(me_ship)
            kb_trn = (1.0 if keys[c1["left"]] else 0.0) - (1.0 if keys[c1["right"]] else 0.0)
            aim_a = t_act.get("aim_angle")
            trn_val = kb_trn if abs(kb_trn) > 0.01 else (max(-1.5, min(1.5, ((aim_a - me_ship.angle + 180) % 360 - 180) / 14.0)) if aim_a is not None else t_act["turn"])
            if mode == "LAN" and lan_sess:
                if voice: voice.update(lan_sess, my_slot, db.get("callsign") or "PILOT")
                for pg in lan_sess.pop_pings(): lan_pings[int(pg["slot"])] = [pg["txt"], 150]
                for ks_p in list(lan_pings):
                    lan_pings[ks_p][1] -= 1
                    if lan_pings[ks_p][1] <= 0: del lan_pings[ks_p]
            if is_lan_client:
                lan_sess.poll()
                for ev_fx in lan_sess.pop_events(): apply_lan_fx(ev_fx, fx, sfx)
                if lan_sess.latest_match_over:
                    ov = lan_sess.latest_match_over; lan_bonus = int(ov.get("sh", 0)); wave_num = int(ov.get("w", wave_num))
                    won = (ov.get("winner") == "coop") if is_coop else ((ov.get("winner_side") == me_ship.side) if is_tdm else (ov.get("winner_slot") == my_slot if "winner_slot" in ov else (ov.get("winner") == "p2" and my_slot == 2)))
                    return _finish_match(won), int(ov.get("next_sec", sector_idx))
                if not lan_sess.connected:
                    et = fonts["h2"].render("CONNECTION LOST" + (f": {lan_sess.error[:24]}" if getattr(lan_sess, "error", "") else ""), True, RED)
                    canvas.blit(et, (WIDTH // 2 - et.get_width() // 2, HEIGHT // 2 - 14)); viewport.present(screen, canvas); pygame.time.wait(900)
                    return "MENU", sector_idx
                t_act["thrust"] = max(1.0 if keys[c1["thrust"]] else 0.0, t_act["thrust"]); t_act["turn"] = trn_val
                for ka in ("brake", "fire", "ability", "missile"): t_act[ka] = bool(keys[c1[ka]]) or t_act[ka]
                t_act["ult"] = bool(keys[pygame.K_r]) or t_act.get("ult", False)
                lan_sess.send_input(t_act); raw_st = lan_sess.latest_state
                if raw_st and raw_st is not last_lan_st:
                    last_lan_st = raw_st; lan_st_age = 0; st = unpack_lan_state(raw_st); pl_snap = st.get("pl") or {}
                    for sl, shp in players_map.items():
                        if pl_snap and str(sl) not in pl_snap: shp.health = 0.0; continue
                        sd = pl_snap.get(str(sl)) or (st.get("p1") if sl == 1 else st.get("p2"))
                        if sd: sync_lan_ship_visuals(shp, sd, fx)
                    bullets = st.get("b", []); lan_ast, lan_msl, lan_pu, lan_en, lan_orbs = st.get("ast", []), st.get("msl", []), st.get("pu", []), [dict(e) for e in st.get("en", [])], st.get("orbs", [])
                    wave_num, score = int(st.get("w", wave_num)), int(st.get("sc", score)); hz = st.get("hz"); hazards.pulse += 0.08
                    if hz: hazards.active_kind, hazards.timer, hazards.pos1, hazards.pos2, hazards.flare_y, hazards.mines = hz.get("k"), hz.get("t", 0), tuple(hz.get("p1", (ARENA_W // 2, ARENA_H // 2))), tuple(hz.get("p2", (ARENA_W // 2, ARENA_H // 2))), hz.get("fy", ARENA_H // 2), hz.get("m", [])
                    else: hazards.active_kind = None
                elif raw_st:
                    lan_st_age += 1
                    step_lan_client_interp(players_map, lan_en, bullets, lan_st_age)
                fx.update(); continue
            if p1.health > 0:
                p1.move(max(1.0 if keys[c1["thrust"]] else 0.0, t_act["thrust"]), bool(keys[c1["brake"]]) or t_act["brake"], trn_val, arena_mode, fx)
                p1_tgts = enemies if is_coop else [o for o in (list(players_map.values()) + enemies) if o.side != p1.side and o.health > 0]
                if p1.downed_timer == 0:
                    if bool(keys[c1["fire"]]) or t_act["fire"]:
                        if aim_a is None and settings.get("aim_assist", True) and p1_tgts:
                            tgt = min(p1_tgts, key=lambda e: wrapped_dist(p1.x, p1.y, e.x, e.y, arena_mode))
                            adx, ady = wrapped_delta(p1.x, p1.y, tgt.x, tgt.y, arena_mode)
                            diff = (math.degrees(math.atan2(-ady, adx)) % 360 - p1.angle + 180) % 360 - 180
                            if abs(diff) < 16: p1.angle = (p1.angle + diff * 0.30) % 360
                        p1.shoot(bullets, fx, sfx, p1_tgts, missiles, arena_mode, asteroids=asteroids)
                    if bool(keys[c1["ability"]]) or t_act["ability"]: p1.activate_ability(bullets, p1_tgts, fx, sfx, arena_mode, missiles=missiles)
                    if bool(keys[c1["missile"]]) or t_act["missile"]: p1.shoot_missile(missiles, p1_tgts, fx, sfx, arena_mode)
                    if bool(keys[pygame.K_r]) or t_act.get("ult"): p1.activate_ultimate(bullets, missiles, p1_tgts, fx, sfx, arena_mode, asteroids=asteroids)
                    if bool(keys[pygame.K_LSHIFT]) or t_act.get("dash"): p1.activate_dash(fx, sfx, (aim_a if aim_a is not None else (touch_ctrl.joy_angle if touch_ctrl.joy_mag > 0.1 else None)))
                if p1.drone: p1.drone.update(p1_tgts, bullets, arena_mode, sfx, fx, missiles)
            if is_lan_host:
                lan_sess.poll()
                for pg in lan_sess.pop_pings(): lan_pings[int(pg["slot"])] = [pg["txt"], 150]
                for ks_p in list(lan_pings):
                    lan_pings[ks_p][1] -= 1
                    if lan_pings[ks_p][1] <= 0: del lan_pings[ks_p]
                if not lan_sess.connected:
                    et = fonts["h2"].render("SQUAD DISCONNECTED" + (f": {lan_sess.error[:24]}" if getattr(lan_sess, "error", "") else ""), True, RED)
                    canvas.blit(et, (WIDTH // 2 - et.get_width() // 2, HEIGHT // 2 - 14)); viewport.present(screen, canvas); pygame.time.wait(900)
                    return "MENU", sector_idx
                for dead_sl in [k for k in list(players_map) if k != 1 and k not in lan_sess.clients]:
                    rm = players_map.pop(dead_sl, None)
                    if rm in allies: allies.remove(rm)
                    if rm in enemies: enemies.remove(rm)
                    if rm is opp_ship: opp_ship = None
                for sl, shp in players_map.items():
                    if sl == 1 or shp.health <= 0: continue
                    rin = lan_sess.client_inputs.get(sl) or (lan_sess.latest_input if sl == 2 else {})
                    if rin:
                        ra = rin.get("aim_angle"); rt = max(-1.5, min(1.5, ((ra - shp.angle + 180) % 360 - 180) / 14.0)) if ra is not None else rin.get("turn", 0.0)
                        shp.move(rin.get("thrust", 0.0), rin.get("brake", False), rt, arena_mode, fx)
                        tgts = enemies if is_coop else [o for o in players_map.values() if o.side != shp.side and o.health > 0]
                        if shp.downed_timer == 0:
                            if rin.get("fire"): shp.shoot(bullets, fx, sfx, tgts, missiles, arena_mode, asteroids=asteroids)
                            if rin.get("ability"): shp.activate_ability(bullets, tgts, fx, sfx, arena_mode, missiles=missiles)
                            if rin.get("missile"): shp.shoot_missile(missiles, tgts, fx, sfx, arena_mode)
                            if rin.get("ult"): shp.activate_ultimate(bullets, missiles, tgts, fx, sfx, arena_mode, asteroids=asteroids)
                            if rin.get("dash"): shp.activate_dash(fx, sfx)
                        if shp.drone: shp.drone.update(tgts, bullets, arena_mode, sfx, fx, missiles)
            elif mode == "LOCAL2P" and p2 and p2.health > 0:
                c2 = settings["controls"]["p2"]
                p2.move(1.0 if keys[c2["thrust"]] else 0.0, bool(keys[c2["brake"]]), (1.0 if keys[c2["left"]] else 0.0) - (1.0 if keys[c2["right"]] else 0.0), arena_mode, fx)
                if keys[c2["fire"]]: p2.shoot(bullets, fx, sfx, [p1], missiles, arena_mode, asteroids=asteroids)
                if keys[c2["ability"]]: p2.activate_ability(bullets, [p1], fx, sfx, arena_mode, missiles=missiles)
                if keys[c2["missile"]]: p2.shoot_missile(missiles, [p1], fx, sfx, arena_mode)
                if p2.drone: p2.drone.update([p1], bullets, arena_mode, sfx, fx, missiles)
            if sandbox is not None:
                sandbox.apply_god_mode(me_ship)
                sandbox.record_damage(me_ship.damage_dealt, pygame.time.get_ticks())
            if not is_lan_client and mode != "LOCAL2P":
                pl_humans = set(players_map.values()) if mode == "LAN" else {p1}
                for en in enemies:
                    if en.health > 0 and en not in pl_humans:
                        if isinstance(en, BossShip): en.update_boss(allies, bullets, fx, sfx, arena_mode)
                        elif getattr(en, "is_dummy", False):
                            en.vx = en.vy = 0.0
                            en.move(0.0, False, 0.0, arena_mode, fx)
                        else: update_ai_ship(en, min((a for a in allies if a.health > 0 and a.downed_timer == 0), key=lambda a: wrapped_dist(en.x, en.y, a.x, a.y, arena_mode), default=p1), asteroids, powerups, bullets, missiles, arena_mode, eff_ai_diff, fx, sfx, getattr(en, "personality", "BALANCED"), hazards=hazards)

            if is_coop or is_tdm:
                for ps in players_map.values():
                    if ps.health <= 0 and ps.downed_timer == 0 and not getattr(ps, '_bled_out', False) and any(o.health > 0 and o.downed_timer == 0 for o in players_map.values() if o is not ps and o.side == ps.side):
                        ps.health, ps.downed_timer, ps.revive_prog = 1.0, 720, 0; fx.add_text(ps.x, ps.y - 28, "DOWNED! FLY NEAR TO REVIVE", RED)
            all_ships = list(dict.fromkeys([s for s in (list(players_map.values()) + enemies) if s and s.health > 0]))
            for i in range(len(all_ships)):
                for j in range(i + 1, len(all_ships)): handle_ship_pair_collision(all_ships[i], all_ships[j], fx, sfx, arena_mode)
            if settings.get("arena_events", True): hazards.update(all_ships, bullets, missiles, arena_mode, fx, sfx)
            if eff_mode in ("WAVE", "COOP_WAVE", "CAMPAIGN", "COOP_CAMP", "DAILY"):
                if len(beacons) < 1 and random.random() < 0.0025: beacons.append(CaptureBeacon())
                beacons[:] = [bc for bc in beacons if bc.update(allies, enemies, bullets, fx, sfx, arena_mode)]
            step_bullets_and_missiles(bullets, missiles, all_ships, asteroids, assets, fx, sfx, db, allow_meta, is_lan_host, lan_sess, haptics_on, p1, p2, arena_mode, _add_sh)
            step_coop_revive_and_orbs(list(players_map.values()) if mode == "LAN" else allies, fx, sfx, arena_mode, _add_sh, shard_sides={me_ship.side})
            step_deep_combat(me_ship, enemies, missiles, fx, sfx, db, allow_meta, arena_mode)
            for en in enemies:
                if en.health <= 0 and not getattr(en, "_kill_counted", False): en._kill_counted = True; _on_enemy_kill(en)
            for ast in asteroids: ast.update(arena_mode)
            resolve_asteroid_collisions(asteroids, arena_mode)
            if len(asteroids) < 3 and random.random() < 0.01: asteroids.append(AnimatedAsteroid(assets["ast_large"], assets["ast_small"]))
            pu_timer -= 1
            if pu_timer <= 0 and len(powerups) < 3: powerups.append(PowerUp(fonts, ui_icons=ui_icons)); pu_timer = 400
            for pu in powerups[:]:
                if not pu.update(): powerups.remove(pu); continue
                for shp in all_ships:
                    if shp.downed_timer == 0 and shp.hits_point(pu.x, pu.y, pu.radius, arena_mode):
                        apply_powerup_pickup(shp, pu, enemies, asteroids, bullets, fx, sfx, db, _on_enemy_kill, allow_meta); powerups.remove(pu); break
            fx.update()
            if is_lan_host and (is_tdm or is_ffa):
                if is_tdm:
                    la = any(s.health > 0 and s.downed_timer == 0 for s in players_map.values() if s.side == "left")
                    ra = any(s.health > 0 and s.downed_timer == 0 for s in players_map.values() if s.side == "right")
                    if not la or not ra: ws = "left" if la else "right"; lan_sess.send_match_over({"winner_side": ws}); lan_sess.flush_tx_wait(0.4); return _finish_match(ws == me_ship.side), sector_idx
                else:
                    alive_s = [sl for sl, s in players_map.items() if s.health > 0]
                    if len(alive_s) <= 1: ws = alive_s[0] if alive_s else 1; lan_sess.send_match_over({"winner_slot": ws, "winner": "p1" if ws == 1 else "p2"}); lan_sess.flush_tx_wait(0.4); return _finish_match(ws == my_slot), sector_idx
                continue
            team_dead = all(a.health <= 0 or a.downed_timer > 0 for a in allies) if is_coop else (me_ship.health <= 0)
            if team_dead:
                if eff_mode == "TEST_FLIGHT": me_ship.health, me_ship.shield, me_ship.invuln_timer = me_ship.max_hp, me_ship.max_shield, 90; fx.add_text(me_ship.x, me_ship.y - 30, "SANDBOX REPAIR!", GREEN); continue
                if is_lan_host:
                    lan_bonus = shards_run + (max(0, wave_num - 1) * 35 if is_coop else 0)
                    lan_sess.send_match_over({"winner": "lose" if is_coop else "p2", "next_sec": sector_idx, "sh": lan_bonus, "w": wave_num}); lan_sess.flush_tx_wait(0.4); return _finish_match(False), sector_idx
                if eff_mode in ("WAVE", "CAMPAIGN", "BOSS_RUSH") and not revive_used:
                    revive_used = True; touch_ctrl.reset(); rev_res = second_wind_revive_modal(screen, canvas, viewport, clock, assets, sfx, db)
                    if rev_res == QUIT_TOKEN: return QUIT_TOKEN, sector_idx
                    if rev_res: me_ship.health, me_ship.shield, me_ship.invuln_timer = me_ship.max_hp * 0.75, me_ship.max_shield, 150; me_ship._bled_out = False; touch_ctrl.reset(); continue
                return _finish_match(False), sector_idx
            if daily_timer > 0:
                daily_timer -= 1
                if daily_timer <= 0: shards_run += 200; db["gems"] = db.get("gems", 0) + (5 if daily_mod.get("boss") else 3); pending_end, end_delay_t = True, 12; continue
            if all(e.health <= 0 for e in enemies):
                if eff_mode == "TEST_FLIGHT":
                    if sandbox is not None:
                        sandbox.respawn_dummy(ships_assets, enemies, fx, sfx, toggle_mode=False, vfx_assets=vfx_assets, proj_assets=proj_assets)
                    else:
                        enemies = spawn_test_targets(ships_assets, 3)
                    _warm_list(enemies); opp_ship = enemies[0]; me_ship.ult_ready = True; continue
                if eff_mode in ("WAVE", "COOP_WAVE", "BOSS_RUSH", "DAILY"):
                    shards_run += (140 if eff_mode == "BOSS_RUSH" else SHARD_REWARDS["wave_clear"])
                    if eff_mode == "DAILY": shards_run += 90
                    elif eff_mode == "BOSS_RUSH":
                        db["gems"] = db.get("gems", 0) + 4
                        if wave_num >= 3: shards_run += 300; db["gems"] = db.get("gems", 0) + 4; save_db(db); ann_txt, ann_col, ann_timer = "ALL 3 OVERLORDS OBLITERATED!", GOLD, 90; pending_end, end_delay_t, fx.slowmo_timer = True, 18, 54; continue
                    else: db["best_wave"] = max(db.get("best_wave", 0), wave_num)
                    save_db(db); wave_num += 1
                    for ps_w in allies:
                        if ps_w and ps_w.health > 0 and ps_w.downed_timer == 0:
                            ps_w.health = min(ps_w.max_hp, ps_w.health + ps_w.max_hp * 0.18)
                            ps_w.shield = min(ps_w.max_shield, ps_w.shield + ps_w.max_shield * 0.50)
                    if is_coop:
                        pk = pick_random_perks(1)[0]
                        for a in allies:
                            a._bled_out = False
                            if a.downed_timer > 0: a.downed_timer = 0; a.health = a.max_hp * 0.6
                            apply_perk_to_ship(a, pk["id"])
                        ann_txt, ann_col, ann_timer = f"WAVE {wave_num}! SQUAD +{pk['title']}", GOLD, 95
                        if is_lan_host: emit_lan_fx(lan_sess, {"t": "txt", "x": WIDTH // 2, "y": 140, "s": ann_txt, "c": list(GOLD)})
                    else:
                        touch_ctrl.reset()
                        if perk_draft_overlay(screen, canvas, viewport, clock, fonts, sfx, [me_ship]) == QUIT_TOKEN: return QUIT_TOKEN, sector_idx
                        touch_ctrl.reset(); pygame.event.clear()
                    fx.hitstop = fx.slowmo_timer = 0; accum = 0.0; clock.tick(FPS)
                    bullets.clear(); missiles.clear(); powerups.clear(); hazards.reset()
                    enemies = spawn_wave_enemies(ships_assets, wave_num, boss_raid=(eff_mode == "BOSS_RUSH"), vfx_assets=vfx_assets, proj_assets=proj_assets); _warm_list(enemies); opp_ship = enemies[0]
                    for _en in enemies:
                        fx.add_spawn_portal(_en.x, _en.y, RED if isinstance(_en, BossShip) else (GOLD if getattr(_en, "elite_tag", None) else CYAN), 72 if isinstance(_en, BossShip) else 46, 44)
                    sfx.play("warp", min_gap=0.15)
                    has_b = any(isinstance(e, BossShip) for e in enemies); sfx.play_bgm("boss" if has_b else "battle")
                    if has_b: ann_txt, ann_col, ann_timer = (f"BOSS RUSH MK-{wave_num}! +4 CORES!" if eff_mode == "BOSS_RUSH" else f"WARNING: WAVE {wave_num} OVERLORD!"), RED, 100
                    else:
                        ev_res = maybe_spawn_wave_event(wave_num, ships_assets, enemies, powerups, fonts, ui_icons, fx, sfx); _warm_list(enemies)
                        if ev_res: ann_txt, ann_col, ann_timer = ev_res[0], ev_res[1], 95
                    continue
                if is_lan_host:
                    lan_bonus = shards_run; nxt_s = (sector_idx + 1) if (eff_mode == "COOP_CAMP" and sector_idx < len(CAMPAIGN_SECTORS) - 1) else 0
                    lan_sess.send_match_over({"winner": "coop" if is_coop else "p1", "next_sec": nxt_s, "sh": lan_bonus, "w": wave_num}); lan_sess.flush_tx_wait(0.4); return _finish_match(True), nxt_s
                pending_end, end_delay_t, fx.slowmo_timer = True, 18, 54
        if accum >= step_dt: accum = 0.0
        if is_lan_host and not is_lan_client: lan_sess.send_state(pack_lan_state(p1, p2, enemies, bullets, asteroids, missiles, powerups, fx, hazards, wave_num, score, players_map=players_map))
        cur_fps = clock.get_fps()
        if settings.get("gfx_quality") != "BATTERY" and cur_fps > 0:
            if cur_fps < 44: low_fps_t += 1; hi_fps_t = 0
            elif cur_fps >= 48: hi_fps_t += 1; low_fps_t = 0
            if low_fps_t >= 12: fx.quality = "BATTERY"
            elif hi_fps_t >= 90: fx.quality = settings.get("gfx_quality", "HIGH")
        cx, cy, _ = cam.update(allies, "FOLLOW", fx.shake)
        canvas.blit(get_arena_bg(bgs[bg_idx % len(bgs)][1], (WIDTH, HEIGHT)), (0, 0)) if bgs else canvas.fill((6, 10, 22))
        stars.update_and_draw(canvas, me_ship.vx * 0.12, me_ship.vy * 0.12); hazards.draw(canvas, cx, cy)
        if is_lan_client:
            draw_lan_asteroids(canvas, assets, lan_ast, arena_mode); draw_lan_powerups(canvas, fonts, lan_pu, lan_pu_c, ui_icons=ui_icons)
            draw_lan_orbs(canvas, lan_orbs); draw_lan_enemies(canvas, ships_assets, lan_en, arena_mode)
        else:
            for ast in asteroids: ast.draw(canvas, arena_mode, cx, cy)
            for bc in beacons: bc.draw(canvas, cx, cy)
            for pu in powerups: pu.draw(canvas, cx, cy)
        fast_b = (fx.quality == 'BATTERY') or (is_android() and len(bullets) > 40)
        for b in bullets: draw_bullet_fx(canvas, b, proj_assets, fast_b)
        if is_lan_client: draw_lan_missiles(canvas, lan_msl, fx, proj_assets=proj_assets)
        else:
            for m in missiles: m.draw(canvas, cx, cy)
            for en in enemies:
                if en and en.health > 0 and en not in players_map.values():
                    if getattr(en, "elite_tag", None):
                        er = en.radius + 14; eb = (int(en.x - cx - er), int(en.y - cy - er), er * 2, er * 2)
                        for k in range(3): pygame.draw.arc(canvas, GOLD, eb, lock_pulse + k * 2.09, lock_pulse + k * 2.09 + 1.2, 2)
                    en.draw(canvas, arena_mode, cx, cy)
        for sl_k, ps in players_map.items():
            if ps and ps.health > 0:
                ps.draw(canvas, arena_mode, cx, cy)
                if sl_k in lan_pings: pt = fonts["tiny"].render(lan_pings[sl_k][0], True, GOLD); canvas.blit(pt, (int(ps.x - cx - pt.get_width() // 2), int(ps.y - cy - 52)))
        if (not opp_ship or opp_ship.health <= 0 or (not is_lan_client and opp_ship not in enemies)) and enemies: opp_ship = next((e for e in enemies if e.health > 0), None)
        hud_opp = _HudEnemyProxy(lan_en[0]) if (is_lan_client and is_coop and lan_en) else opp_ship
        if hud_opp and getattr(hud_opp, "health", 0) > 0 and not is_lan_client and settings.get("aim_assist", True) and mode != "LOCAL2P":
            lr = int(34 + math.sin(lock_pulse) * 4); lx_t, ly_t = int(hud_opp.x - cx), int(hud_opp.y - cy)
            pygame.draw.polygon(canvas, GOLD, [(lx_t, ly_t - lr), (lx_t + lr, ly_t), (lx_t, ly_t + lr), (lx_t - lr, ly_t)], 2)
            if hasattr(hud_opp, 'vx'):
                lt = min(18.0, wrapped_dist(me_ship.x, me_ship.y, hud_opp.x, hud_opp.y, arena_mode) / 15.0)
                pygame.draw.circle(canvas, CYAN, (int(hud_opp.x + hud_opp.vx * lt - cx), int(hud_opp.y + hud_opp.vy * lt - cy)), 5, 2)
        fx.draw(canvas, cx, cy); fx.draw_low_hp_edge(canvas, me_ship.health / max(1.0, me_ship.max_hp)); draw_threat_arrows(canvas, me_ship, missiles, arena_mode)
        draw_match_hud(canvas, fonts, me_ship, hud_opp, eff_mode, wave_num, score, combo, sec_title, bgs[bg_idx % len(bgs)][0] if bgs else "SPACE", kill_feed, clock.get_fps() if settings.get("show_fps") else 0)
        draw_deep_hud(canvas, fonts, me_ship, enemies, eff_mode, sandbox=sandbox)
        if daily_timer > 0: dt_s = fonts["ui_bold"].render(f"DAILY: {daily_timer // 60 + 1}S | {daily_mod['name']}", True, PURPLE); canvas.blit(dt_s, (WIDTH // 2 - dt_s.get_width() // 2, 76))
        radar_tgts = (lan_en if is_coop else enemies) if is_lan_client else enemies
        draw_radar_arrows(canvas, fonts, me_ship, radar_tgts, cx, cy, WIDTH, HEIGHT, 1.0, arena_mode)
        draw_tactical_minimap(canvas, me_ship, allies, radar_tgts, lan_pu if is_lan_client else powerups, hazards)
        if mode == "LAN" and voice: draw_voice_hud(canvas, fonts, voice)
        draw_announcer_banner(canvas, fonts, ann_txt, ann_col, ann_timer, ui_icons=ui_icons); draw_tutorial_banner(canvas, fonts, tut_timer)
        if mode != "LOCAL2P": touch_ctrl.draw(canvas, fonts, me_ship, edit_mode=False)
        if mode == 'LAN':
            for pr, ps_t in lan_q_btns:
                pygame.draw.rect(canvas, (14, 22, 42), pr, border_radius=8)
                pygame.draw.rect(canvas, GOLD, pr, 1, border_radius=8)
                canvas.blit(ps_t, (pr.centerx - ps_t.get_width() // 2, pr.centery - ps_t.get_height() // 2))
        fx.draw_toast(canvas); viewport.present(screen, canvas)

def _cleanup_net(lan_sess=None, db=None, stop_lobby=False):
    if lan_sess is not None:
        try: lan_sess.close()
        except Exception: pass
    try: get_voice_chat().stop()
    except Exception: pass
    if lan_sess is not None and getattr(lan_sess, "is_online", False) and db is not None:
        try:
            from network_guard import get_ad_guard as _gag_c
            from ui_world_online import sync_lobby_profile as _slp_c
            _slp_c(db, db.get("last_ship", "ship_first.png"), "IDLE", _gag_c().get_device_id())
        except Exception: pass
    if stop_lobby:
        try:
            from net_online import get_world_lobby
            get_world_lobby().stop()
        except Exception: pass


def _log_crash(exc):
    try:
        with open(os.path.join(get_user_data_dir(), "crash.log"), "a", encoding="utf-8") as f: f.write("\n--- CRASH ---\n" + traceback.format_exc())
    except Exception: pass

def main():
    try: _run_app()
    except Exception as exc: _log_crash(exc)

def _run_app():
    if is_android():
        os.environ["SDL_ANDROID_TRAP_BACK_BUTTON"] = "1"; os.environ["SDL_TOUCH_MOUSE_EVENTS"] = "0"; os.environ["SDL_MOUSE_TOUCH_EVENTS"] = "0"
        os.environ.setdefault("SDL_HINT_RENDER_DRIVER", "opengles2"); os.environ.setdefault("SDL_HINT_RENDER_SCALE_QUALITY", "1")
    pygame.init(); init_android_platform(); settings, db = load_settings(), load_db()
    screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN) if is_android() else pygame.display.set_mode((pygame.display.Info().current_w or WIDTH, pygame.display.Info().current_h or HEIGHT), pygame.RESIZABLE)
    pygame.display.set_caption(APP_TITLE); apply_immersive_mode()
    viewport = Viewport(WIDTH, HEIGHT, sdl_scaled=False, fill_screen=(settings.get("screen_fit", "FULLSCREEN") != "SAFE_FIT"))
    for _ in range(6):
        for _ev in pygame.event.get(): handle_common_event(_ev, None, viewport)
        screen = pygame.display.get_surface() or screen; screen.fill((6, 10, 22)); pygame.display.flip(); pygame.time.wait(28)
    viewport.handle_resize(*screen.get_size()); canvas = pygame.Surface((WIDTH, HEIGHT)).convert()
    clock, splash_surf, load_font = pygame.time.Clock(), load_splash_surface(WIDTH, HEIGHT), pygame.font.Font(None, 28)
    def _on_prog(pct, msg):
        nonlocal screen
        for _ev in pygame.event.get(): handle_common_event(_ev, None, viewport)
        screen = pygame.display.get_surface() or screen; canvas.blit(splash_surf, (0, 0)) if splash_surf else canvas.fill((6, 10, 22))
        bx, by, bw = (WIDTH - 520) // 2, HEIGHT - 84, 520
        pygame.draw.rect(canvas, (16, 24, 44), (bx, by, bw, 18), border_radius=9); pygame.draw.rect(canvas, CYAN, (bx, by, max(12, int(bw * max(0.0, min(1.0, pct)))), 18), border_radius=9)
        pygame.draw.rect(canvas, WHITE, (bx, by, bw, 18), 1, border_radius=9); ts = load_font.render(str(msg), True, WHITE); canvas.blit(ts, (WIDTH // 2 - ts.get_width() // 2, by - 32)); viewport.present(screen, canvas)
    assets = load_all_assets(progress_cb=_on_prog)
    if assets.get("icon"): pygame.display.set_icon(assets["icon"])
    sfx = SoundBank(settings.get("sfx_volume", 0.75), settings.get("bgm_volume", 0.45), settings.get("muted", False))
    if not first_run_consent_modal(screen, canvas, viewport, clock, assets["fonts"], sfx, settings, assets=assets, bg_idx=settings.get("bg_idx", 0)): pygame.quit(); return
    touch_ctrl, ad_mgr = TouchControls(viewport, settings), get_ad_manager(); ad_mgr.init(settings); check_for_update_async()
    ai_diffs, arenas, menu_diff, menu_arena = ["EASY", "NORMAL", "HARD", "INSANE"], ["walls", "warp"], 1, 0
    bg_idx = int(settings.get("bg_idx", 0)) % len(assets["bgs"]) if assets.get("bgs") else 0
    while True:
        try:
            if maybe_show_update_modal(screen, canvas, viewport, clock, assets, sfx, bg_idx) == QUIT_TOKEN: break
            mode, ai_diff, arena_mode, bg_idx = main_menu(screen, canvas, viewport, clock, assets, db, sfx, settings, menu_diff, menu_arena, bg_idx)
            menu_diff = ai_diffs.index(ai_diff) if ai_diff in ai_diffs else (ai_diff if isinstance(ai_diff, int) else 1)
            menu_arena = arenas.index(arena_mode) if arena_mode in arenas else (arena_mode if isinstance(arena_mode, int) else 0)
            if mode in ("QUIT", QUIT_TOKEN): break
            if mode == "ONLINE_INVITE":
                from network_guard import get_ad_guard as _gag
                from ui_world_online import sync_lobby_profile as _slp, world_invite_connect_screen as _wics
                _dev = _gag().get_device_id()
                _sh = db.get('last_ship') if db.get('last_ship') in assets['ships'] else next(iter(assets['ships']), 'ship_first.png')
                oi = _wics(screen, canvas, viewport, clock, assets, db, sfx, ai_diff, _sh, bg_idx, _dev)
                if oi == QUIT_TOKEN: _slp(db, _sh, 'IDLE', _dev); break
                if oi:
                    o_sess, o_ar, o_sec = oi[0], oi[3], 0
                    _sh = db.get('last_ship') if db.get('last_ship') in assets['ships'] else _sh
                    bg_idx = int(load_settings().get('bg_idx', bg_idx))
                    settings['bg_idx'] = bg_idx
                    try:
                        while True:
                            o_sess.reset_match_flags()
                            act, o_sec = run_match(screen, canvas, viewport, clock, assets, db, sfx, settings, touch_ctrl, 'LAN', _sh, oi[2], 'NORMAL', o_ar, bg_idx, oi, o_sec)
                            bg_idx = int(settings.get('bg_idx', bg_idx))
                            if act == QUIT_TOKEN: o_sess.close(); get_voice_chat().stop(); _slp(db, _sh, 'IDLE', _dev); pygame.quit(); return
                            if act in ('AGAIN', 'RESTART', 'NEXT_SECTOR'):
                                rm = lan_rematch_wait(screen, canvas, viewport, clock, assets['fonts'], sfx, o_sess, assets, settings, bg_idx)
                                if rm == QUIT_TOKEN: o_sess.close(); get_voice_chat().stop(); _slp(db, _sh, 'IDLE', _dev); pygame.quit(); return
                                if not rm: break
                                continue
                            break
                    finally:
                        o_sess.close(); get_voice_chat().stop(); _slp(db, _sh, 'IDLE', _dev); sfx.play_bgm('menu')
                else:
                    _slp(db, _sh, 'IDLE', _dev)
                continue
            if mode == "SETTINGS":
                if settings_and_hud_screen(screen, canvas, viewport, clock, assets, settings, sfx, touch_ctrl, db=db) == QUIT_TOKEN: break
                bg_idx = int(settings.get("bg_idx", bg_idx)); continue
            if mode == "MISSIONS":
                if missions_modal(screen, canvas, viewport, clock, assets, db, sfx, settings, bg_idx) == QUIT_TOKEN: break
                continue
            if mode == "RECORDS":
                if records_and_manual_screen(screen, canvas, viewport, clock, assets, db, sfx, settings, bg_idx) == QUIT_TOKEN: break
                continue
            sec = 0
            if mode == "CAMPAIGN":
                sec = campaign_select_screen(screen, canvas, viewport, clock, assets, db, sfx, settings, bg_idx)
                if sec == QUIT_TOKEN: break
                if sec is None: continue
            while True:
                sel = hangar_select(screen, canvas, viewport, clock, assets, db, sfx, (mode == "LOCAL2P"), mode, arena_mode, bg_idx, settings, lock_arena=(mode == "CAMPAIGN"))
                if sel == QUIT_TOKEN: break
                bg_idx = int(settings.get("bg_idx", bg_idx))
                if not sel: p1_s = None; break
                p1_s, p2_s, ar, bg_idx = sel
                if p2_s == "__TEST__":
                    t_act, _ = run_match(screen, canvas, viewport, clock, assets, db, sfx, settings, touch_ctrl, "TEST_FLIGHT", p1_s, p1_s, "NORMAL", ar, bg_idx, None, 0)
                    if t_act == QUIT_TOKEN: sel = QUIT_TOKEN; break
                    sfx.play_bgm("menu"); continue
                break
            if sel == QUIT_TOKEN: break
            if not sel or not p1_s: continue
            lan_info = None
            if mode == "LAN":
                lan_info = lan_lobby_screen(screen, canvas, viewport, clock, assets, db, sfx, p1_s, ar, settings, bg_idx)
                if lan_info == QUIT_TOKEN: break
                if not lan_info: continue
                ar = lan_info[3]
            while True:
                if lan_info: lan_info[0].reset_match_flags()
                act, sec = run_match(screen, canvas, viewport, clock, assets, db, sfx, settings, touch_ctrl, mode, p1_s, lan_info[2] if lan_info else p2_s, ai_diff or "NORMAL", ar, bg_idx, lan_info, sec)
                bg_idx = int(settings.get("bg_idx", bg_idx))
                if act == QUIT_TOKEN:
                    if lan_info: lan_info[0].close(); get_voice_chat().stop()
                    pygame.quit(); return
                if act in ("AGAIN", "RESTART", "NEXT_SECTOR"):
                    if lan_info:
                        rm_res = lan_rematch_wait(screen, canvas, viewport, clock, assets["fonts"], sfx, lan_info[0], assets, settings, bg_idx)
                        if rm_res == QUIT_TOKEN: lan_info[0].close(); get_voice_chat().stop(); pygame.quit(); return
                        if not rm_res: break
                    continue
                if mode not in ("LOCAL2P", "LAN") and ad_mgr.maybe_show_interstitial(screen, canvas, viewport, clock, assets["fonts"], sfx, db) == "QUIT": pygame.quit(); return
                sfx.play_bgm("menu"); break
            if lan_info: lan_info[0].close(); get_voice_chat().stop(); sfx.play_bgm("menu")
        except Exception as exc:
            _li = locals().get("lan_info")
            _cleanup_net(_li[0] if _li else None, db=db, stop_lobby=False)
            _log_crash(exc)
            try:
                canvas.fill((12, 10, 22)); et = assets["fonts"]["small"].render(f"RECOVERED FROM ERROR: {str(exc)[:68]}", True, RED)
                canvas.blit(et, (WIDTH // 2 - et.get_width() // 2, HEIGHT // 2 - 12)); viewport.present(screen, canvas); pygame.time.wait(1400)
            except Exception: pass
            sfx.play_bgm("menu"); pygame.time.wait(250)
    _cleanup_net(None, db=db, stop_lobby=True)
    pygame.quit()

if __name__ == "__main__": main()
