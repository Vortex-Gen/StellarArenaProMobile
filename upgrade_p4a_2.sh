#!/usr/bin/env bash
set -euo pipefail

if [[ ! -f "main.py" || ! -f "config.py" ]]; then
  echo "[ERROR] Run this script from the repository root (main.py and config.py missing)."
  exit 1
fi

if compgen -G ".backups/deep_upgrade_p4a_2_*" >/dev/null 2>&1; then
  echo "[WARN] Prior P4A-2 backup found in .backups/. Preserving earlier snapshot."
fi

TS="$(date +%Y%m%d_%H%M%S)"
BKP_DIR=".backups/deep_upgrade_p4a_2_${TS}"
mkdir -p "$BKP_DIR"

TARGETS=("touch_controls.py" "ui_settings.py" "ui_menus.py" "ui_hangar.py")
for f in "${TARGETS[@]}"; do
  [[ -f "$f" ]] || { echo "[ERROR] Missing target: $f"; exit 1; }
  cp -p "$f" "${BKP_DIR}/$(basename "$f")"
done
echo "[BACKUP] Saved ${#TARGETS[@]} files to ${BKP_DIR}"

rollback() {
  for f in "${TARGETS[@]}"; do
    [[ -f "${BKP_DIR}/$(basename "$f")" ]] && cp -p "${BKP_DIR}/$(basename "$f")" "$f"
  done
  echo "[ROLLBACK] Restored from ${BKP_DIR} (or run: git checkout -- .)"
}
trap 'rollback' ERR

python3 - << 'PYEOF'
from pathlib import Path

def replace_exact(path_str, old, new, marker):
    p = Path(path_str)
    src = p.read_text(encoding="utf-8")
    if marker in src:
        print(f"[SKIP] {path_str}: {marker[:38]}")
        return
    cnt = src.count(old)
    assert cnt == 1, f"{path_str}: expected 1 anchor for {marker[:38]}, got {cnt}"
    p.write_text(src.replace(old, new, 1), encoding="utf-8")
    print(f"[PATCH] {path_str}: {marker[:38]}")

replace_exact(
    "touch_controls.py",
    r'''        self._drag_role, self._drag_off = None, (0.0, 0.0)''',
    r'''        self._drag_role, self._drag_fid, self._drag_off = None, None, (0.0, 0.0)''',
    "self._drag_role, self._drag_fid",
)

replace_exact(
    "touch_controls.py",
    r'''        self._pause_trig = self._af_trig = False; self._buf_ab = self._buf_msl = self._buf_ult = self._buf_dash = 0; self._drag_role = None''',
    r'''        self._pause_trig = self._af_trig = False; self._buf_ab = self._buf_msl = self._buf_ult = self._buf_dash = 0; self._drag_role = self._drag_fid = None''',
    "self._drag_role = self._drag_fid = None",
)

OLD_TC_EV = r'''    def _ev_pos(self, ev):
        if ev.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP): return ("f", getattr(ev, "touch_id", 0), ev.finger_id), self.viewport.norm_to_logical(ev.x, ev.y)
        if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
            if getattr(ev, "touch", False) or (ev.type != pygame.MOUSEMOTION and getattr(ev, "button", 1) != 1) or (ev.type == pygame.MOUSEMOTION and not getattr(ev, "buttons", (0,))[0]): return None, None
            return "mouse", self.viewport.screen_to_logical(*ev.pos)
        return None, None'''

NEW_TC_EV = r'''    def _ev_pos(self, ev):
        sdl_sc = getattr(self.viewport, "sdl_scaled", False)
        if ev.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
            if sdl_sc: return None, None
            return ("f", getattr(ev, "touch_id", 0), ev.finger_id), self.viewport.norm_to_logical(ev.x, ev.y)
        if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
            if (not sdl_sc and getattr(ev, "touch", False)) or (ev.type != pygame.MOUSEMOTION and getattr(ev, "button", 1) != 1) or (ev.type == pygame.MOUSEMOTION and not getattr(ev, "buttons", (0,))[0]): return None, None
            return "mouse", self.viewport.screen_to_logical(*ev.pos)
        return None, None'''

replace_exact("touch_controls.py", OLD_TC_EV, NEW_TC_EV, "sdl_sc = getattr(self.viewport")

OLD_TC_EDIT = r'''        if edit_mode:
            if ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN):
                role = self._hit_role(lx, ly, 1.32)
                if role: self._drag_role, self._drag_off = role, (lay[role][0] - lx, lay[role][1] - ly)
            elif ev.type in (pygame.FINGERMOTION, pygame.MOUSEMOTION) and self._drag_role:
                lay[self._drag_role][0] = round(max(52.0, min(float(WIDTH - 52), lx + self._drag_off[0])), 1)
                lay[self._drag_role][1] = round(max(114.0, min(float(HEIGHT - 48), ly + self._drag_off[1])), 1)
            elif ev.type in (pygame.FINGERUP, pygame.MOUSEBUTTONUP) and self._drag_role: self._drag_role = None; save_settings(self.settings)
            return'''

NEW_TC_EDIT = r'''        if edit_mode:
            if ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN):
                if self._drag_fid is None:
                    role = self._hit_role(lx, ly, 1.32)
                    if role:
                        self._drag_role, self._drag_fid = role, fid
                        self._drag_off = (lay[role][0] - lx, lay[role][1] - ly)
            elif ev.type in (pygame.FINGERMOTION, pygame.MOUSEMOTION):
                if self._drag_role and fid == self._drag_fid:
                    lay[self._drag_role][0] = round(max(52.0, min(float(WIDTH - 52), lx + self._drag_off[0])), 1)
                    lay[self._drag_role][1] = round(max(114.0, min(float(HEIGHT - 48), ly + self._drag_off[1])), 1)
            elif ev.type in (pygame.FINGERUP, pygame.MOUSEBUTTONUP):
                if self._drag_role and fid == self._drag_fid:
                    self._drag_role = None
                    self._drag_fid = None
                    save_settings(self.settings)
            return'''

replace_exact("touch_controls.py", OLD_TC_EDIT, NEW_TC_EDIT, "if self._drag_role and fid == self._drag_fid:")

OLD_SET_HDR = r'''from ui_kit import fit_surf, draw_aaa_btn, draw_aaa_card, draw_tactile_slider, draw_ribbon_banner, draw_safe_header, ScrollView, UITapTracker, hit_tap, edit_callsign_modal

def settings_and_hud_screen(screen, canvas, viewport, clock, assets, settings, sfx, touch_ctrl, db=None):
    fonts, bgs, guard = assets["fonts"], (assets.get("bgs") or []), get_ad_guard()
    guard.refresh_async(force=True)
    active_db = db if db is not None else load_db()
    sfx_ic, bgm_ic = get_ui_icon(assets, "ui_sfx_icon", 30), get_ui_icon(assets, "ui_bgm_icon", 30)
    edit_hud_rect, policy_rect = pygame.Rect(WIDTH - 320, 18, 276, 52), pygame.Rect(WIDTH // 2 - 180, HEIGHT - 56, 360, 44)
    sv = ScrollView(pygame.Rect(54, 102, WIDTH - 108, HEIGHT - 170))
    tracker, hud_edit_mode = UITapTracker(), False'''

NEW_SET_HDR = r'''from perks import get_vector_icon
from platform_android import get_display_cutout_insets
from ui_kit import fit_surf, draw_aaa_btn, draw_glass_card, draw_glass_pill, draw_tactile_slider, draw_ribbon_banner, draw_safe_header, ScrollView, UITapTracker, hit_tap, edit_callsign_modal


class PointerLock:
    def __init__(self):
        self.active_id = None
        self.role = None
        self.meta = None
    def try_acquire(self, pid, role, meta=None):
        if self.active_id is not None:
            return False
        self.active_id, self.role, self.meta = pid, role, meta
        return True
    def is_owner(self, pid):
        return self.active_id is not None and pid == self.active_id
    def release(self, pid):
        if self.active_id == pid:
            self.active_id = self.role = self.meta = None
            return True
        return False
    def reset(self):
        self.active_id = self.role = self.meta = None


def settings_and_hud_screen(screen, canvas, viewport, clock, assets, settings, sfx, touch_ctrl, db=None):
    fonts, bgs, guard = assets["fonts"], (assets.get("bgs") or []), get_ad_guard()
    guard.refresh_async(force=True)
    active_db = db if db is not None else load_db()
    sfx_ic, bgm_ic = get_ui_icon(assets, "ui_sfx_icon", 30), get_ui_icon(assets, "ui_bgm_icon", 30)
    l_in, _, r_in, _ = get_display_cutout_insets()
    sx_pad = max(54, min(76, l_in + 18 if l_in else 54))
    rx_pad = max(54, min(76, r_in + 18 if r_in else 54))
    edit_hud_rect, policy_rect = pygame.Rect(WIDTH - rx_pad - 276, 18, 276, 52), pygame.Rect(WIDTH // 2 - 180, HEIGHT - 56, 360, 44)
    sv = ScrollView(pygame.Rect(sx_pad, 102, WIDTH - sx_pad - rx_pad, HEIGHT - 170))
    tracker, hud_edit_mode, edit_lock = UITapTracker(), False, PointerLock()'''

replace_exact("ui_settings.py", OLD_SET_HDR, NEW_SET_HDR, "class PointerLock:")

OLD_SET_EDIT = r'''        if hud_edit_mode:
            t1 = fonts["h2"].render("DRAG TOUCH BUTTONS TO REPOSITION", True, GOLD); canvas.blit(t1, (WIDTH // 2 - t1.get_width() // 2, 26))
            done_r, rst_r = pygame.Rect(WIDTH // 2 - 210, HEIGHT - 78, 198, 54), pygame.Rect(WIDTH // 2 + 12, HEIGHT - 78, 198, 54)
            draw_aaa_btn(canvas, done_r, "SAVE HUD", fonts["ui_bold"], GREEN, (16, 56, 42)); draw_aaa_btn(canvas, rst_r, "RESET", fonts["ui_bold"], ORANGE)
            touch_ctrl.draw(canvas, fonts, None, edit_mode=True); viewport.present(screen, canvas)
            for ev in pygame.event.get():
                if handle_common_event(ev, sfx, viewport): touch_ctrl._drag_role = None; save_settings(settings); return QUIT_TOKEN
                if is_back_event(ev): touch_ctrl._drag_role = None; hud_edit_mode = False; save_settings(settings); sfx.play("click"); break
                dp = viewport.norm_to_logical(ev.x, ev.y) if ev.type == pygame.FINGERDOWN else (viewport.screen_to_logical(*ev.pos) if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and not getattr(ev, "touch", False) else None)
                if dp:
                    if done_r.collidepoint(*dp): touch_ctrl._drag_role = None; hud_edit_mode = False; save_settings(settings); sfx.play("win"); continue
                    if rst_r.collidepoint(*dp): touch_ctrl._drag_role = None; touch_ctrl.reset_custom_zones(); sfx.play("click"); continue
                touch_ctrl.handle_edit_event(ev)
            clock.tick(60); continue'''

NEW_SET_EDIT = r'''        if hud_edit_mode:
            eb_r = pygame.Rect(WIDTH // 2 - 280, 14, 560, 44)
            draw_glass_pill(canvas, eb_r, GOLD, 215, 220)
            t1 = fit_surf("DRAG TOUCH BUTTONS TO REPOSITION", fonts["h2"], GOLD, 520)
            canvas.blit(t1, (eb_r.centerx - t1.get_width() // 2, eb_r.centery - t1.get_height() // 2))
            done_r, rst_r = pygame.Rect(WIDTH // 2 - 210, HEIGHT - 78, 198, 54), pygame.Rect(WIDTH // 2 + 12, HEIGHT - 78, 198, 54)
            draw_aaa_btn(canvas, done_r, "SAVE HUD", fonts["ui_bold"], GREEN, (16, 56, 42)); draw_aaa_btn(canvas, rst_r, "RESET", fonts["ui_bold"], ORANGE)
            touch_ctrl.draw(canvas, fonts, None, edit_mode=True); viewport.present(screen, canvas)
            for ev in pygame.event.get():
                if handle_common_event(ev, sfx, viewport):
                    edit_lock.reset(); touch_ctrl.reset(); save_settings(settings); return QUIT_TOKEN
                if is_back_event(ev):
                    edit_lock.reset(); touch_ctrl.reset(); hud_edit_mode = False; save_settings(settings); sfx.play("click"); break
                fid, dp = touch_ctrl._ev_pos(ev)
                if fid is not None and dp is not None:
                    if ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN):
                        if edit_lock.active_id is None:
                            if done_r.collidepoint(*dp):
                                edit_lock.reset(); touch_ctrl.reset(); hud_edit_mode = False; save_settings(settings); sfx.play("win"); continue
                            if rst_r.collidepoint(*dp):
                                edit_lock.reset(); touch_ctrl.reset(); touch_ctrl.reset_custom_zones(); sfx.play("click"); continue
                            edit_lock.try_acquire(fid, "hud")
                        else:
                            continue
                    elif ev.type in (pygame.FINGERMOTION, pygame.MOUSEMOTION):
                        if not edit_lock.is_owner(fid):
                            continue
                    elif ev.type in (pygame.FINGERUP, pygame.MOUSEBUTTONUP):
                        if not edit_lock.release(fid):
                            continue
                touch_ctrl.handle_edit_event(ev)
            clock.tick(60); continue'''

replace_exact("ui_settings.py", OLD_SET_EDIT, NEW_SET_EDIT, "edit_lock.is_owner(fid)")

OLD_SET_ROW = r'''        row_rects = []; canvas.set_clip(sv.rect)
        for i, (key, label) in enumerate(rows):
            rect = pygame.Rect(64, int(106 + i * 66 - sv.scroll_y), WIDTH - 148, 56); row_rects.append((rect, key))
            draw_aaa_card(canvas, rect, GOLD if key == "callsign" else (CYAN if key == "bg_idx" else GRAY), key in slider_keys or key == "callsign", 10, 200)
            ric = sfx_ic if key == "sfx_volume" else (bgm_ic if key == "bgm_volume" else None)
            if ric: canvas.blit(ric, (rect.x + 16, rect.centery - 15))
            canvas.blit(fit_surf(label, fonts["ui_bold"], WHITE, rect.width - 420), (rect.x + (56 if ric else 22), rect.centery - 12))'''

NEW_SET_ROW = r'''        row_rects = []; canvas.set_clip(sv.rect)
        for i, (key, label) in enumerate(rows):
            rect = pygame.Rect(sx_pad + 10, int(106 + i * 66 - sv.scroll_y), sv.rect.width - 28, 56); row_rects.append((rect, key))
            draw_glass_card(canvas, rect, GOLD if key == "callsign" else (CYAN if key == "bg_idx" else GRAY), key in slider_keys or key == "callsign", 10, 200)
            ric = sfx_ic if key == "sfx_volume" else (bgm_ic if key == "bgm_volume" else (get_vector_icon(key, 30, CYAN) if key in ("hud_scale", "hud_opacity") else None))
            if ric: canvas.blit(ric, (rect.x + 16, rect.centery - 15))
            canvas.blit(fit_surf(label, fonts["ui_bold"], WHITE, rect.width - 420), (rect.x + (56 if ric else 22), rect.centery - 12))'''

replace_exact("ui_settings.py", OLD_SET_ROW, NEW_SET_ROW, 'get_vector_icon(key, 30, CYAN)')

replace_exact(
    "ui_settings.py",
    r'''draw_aaa_card(canvas, box, CYAN, True, 16, 238)''',
    r'''draw_glass_card(canvas, box, CYAN, True, 16, 232)''',
    "draw_glass_card(canvas, box, CYAN, True, 16, 232)",
)

replace_exact(
    "ui_menus.py",
    r'''from ui_kit import fit_surf, draw_aaa_btn, draw_aaa_card, draw_glass_panel, draw_rank_badge, draw_volumetric_rays, ScrollView, UITapTracker, hit_tap, edit_callsign_modal''',
    r'''from fx import _get_glow
from perks import get_vector_icon
from platform_android import get_display_cutout_insets
from ui_kit import fit_surf, draw_aaa_btn, draw_glass_card, draw_glass_panel, draw_glass_pill, draw_rank_badge, draw_volumetric_rays, ScrollView, UITapTracker, hit_tap, edit_callsign_modal''',
    "draw_glass_pill, draw_rank_badge",
)

OLD_MENU_HERO = r'''        cx, cy = 465, 314
        if ped_im: canvas.blit(ped_im, ped_im.get_rect(center=(cx, cy + 92)).topleft)
        h_col = SHIP_CONFIG.get(demo_key, {}).get('color', CYAN)
        for k in range(3): pygame.draw.arc(canvas, h_col, (cx - 138, cy + 28, 276, 118), pulse * 0.7 + k * 2.09, pulse * 0.7 + k * 2.09 + 1.25, 2)'''

NEW_MENU_HERO = r'''        cx, cy = 465, 314
        h_col = SHIP_CONFIG.get(demo_key, {}).get("color", CYAN)
        hg = _get_glow(h_col, 92, max_alpha=54)
        canvas.blit(hg, (cx - hg.get_width() // 2, cy + 28 - hg.get_height() // 2))
        if ped_im: canvas.blit(ped_im, ped_im.get_rect(center=(cx, cy + 92)).topleft)
        for k in range(3): pygame.draw.arc(canvas, h_col, (cx - 138, cy + 28, 276, 118), pulse * 0.7 + k * 2.09, pulse * 0.7 + k * 2.09 + 1.05, 1)'''

replace_exact("ui_menus.py", OLD_MENU_HERO, NEW_MENU_HERO, "hg = _get_glow(h_col, 92")

replace_exact(
    "ui_menus.py",
    r'''        draw_aaa_card(canvas, mode_card_r, cur_m_col, True, 14, 222)''',
    r'''        draw_glass_card(canvas, mode_card_r, cur_m_col, True, 14, 218)''',
    "draw_glass_card(canvas, mode_card_r",
)

OLD_MENU_CMD = r'''        if l_anim > 0.04:
            dx_l = int((1.0 - l_anim) * -320); cbox = pygame.Rect(16 + dx_l, 110, 312, 464); canvas.blit(dim_veil, (0, 0)); draw_aaa_card(canvas, cbox, CYAN, True, 16, 252)
            canvas.blit(fonts["h2"].render("COMMANDER LOADOUT", True, GOLD), (cbox.x + 18, cbox.y + 16))
            pil_nm, pet_nm = PILOTS_CONFIG.get(eq_p, {}).get("name", ""), PETS_CONFIG.get(eq_pet, {}).get("name", "")
            canvas.blit(fit_surf(f"PILOT: {pil_nm}", fonts["small"], CYAN, 276), (cbox.x + 18, cbox.y + 58))
            canvas.blit(fit_surf(f"DRONE: {pet_nm}", fonts["small"], GREEN, 276), (cbox.x + 18, cbox.y + 88))
            ch_l = db.get("equipped_chips", []); canvas.blit(fit_surf(f"TECH CHIPS ({len(ch_l)}/4):", fonts["small"], MAGENTA, 276), (cbox.x + 18, cbox.y + 124))
            for ci, cid in enumerate(ch_l[:4]):
                cr_i = pygame.Rect(cbox.x + 18 + ci * 68, cbox.y + 158, 60, 60); draw_glass_panel(canvas, cr_i, CHIPS_CONFIG.get(cid, {}).get("col", CYAN), 220, 8)
                cic = get_ui_icon(assets, f"chip_{cid}", 46)
                if cic: canvas.blit(cic, cic.get_rect(center=cr_i.center).topleft)'''

NEW_MENU_CMD = r'''        if l_anim > 0.04:
            dx_l = int((1.0 - l_anim) * -320); cbox = pygame.Rect(16 + dx_l, 110, 312, 464); canvas.blit(dim_veil, (0, 0)); draw_glass_card(canvas, cbox, CYAN, True, 16, 246)
            canvas.blit(fonts["h2"].render("COMMANDER LOADOUT", True, GOLD), (cbox.x + 18, cbox.y + 16))
            pil_nm, pet_nm = PILOTS_CONFIG.get(eq_p, {}).get("name", ""), PETS_CONFIG.get(eq_pet, {}).get("name", "")
            canvas.blit(fit_surf(f"PILOT: {pil_nm}", fonts["small"], CYAN, 276), (cbox.x + 18, cbox.y + 58))
            canvas.blit(fit_surf(f"DRONE: {pet_nm}", fonts["small"], GREEN, 276), (cbox.x + 18, cbox.y + 88))
            ch_l = db.get("equipped_chips", []); canvas.blit(fit_surf(f"TECH CHIPS ({len(ch_l)}/4):", fonts["small"], MAGENTA, 276), (cbox.x + 18, cbox.y + 124))
            for ci, cid in enumerate(ch_l[:4]):
                ccol = CHIPS_CONFIG.get(cid, {}).get("col", CYAN)
                cr_i = pygame.Rect(cbox.x + 18 + ci * 68, cbox.y + 158, 60, 60); draw_glass_panel(canvas, cr_i, ccol, 220, 8)
                cic = get_ui_icon(assets, f"chip_{cid}", 46) or get_vector_icon(cid, 44, ccol)
                canvas.blit(cic, cic.get_rect(center=cr_i.center).topleft)'''

replace_exact("ui_menus.py", OLD_MENU_CMD, NEW_MENU_CMD, "or get_vector_icon(cid, 44, ccol)")

replace_exact(
    "ui_menus.py",
    r'''        if r_anim > 0.04:
            dx_m = int((1.0 - r_anim) * 490); md_box = pygame.Rect(776 + dx_m, 110, 474, 448); canvas.blit(dim_veil, (0, 0)); draw_aaa_card(canvas, md_box, GOLD, True, 16, 252)''',
    r'''        if r_anim > 0.04:
            dx_m = int((1.0 - r_anim) * 490); md_box = pygame.Rect(776 + dx_m, 110, 474, 448); canvas.blit(dim_veil, (0, 0)); draw_glass_card(canvas, md_box, GOLD, True, 16, 246)''',
    "draw_glass_card(canvas, md_box",
)

replace_exact(
    "ui_menus.py",
    r'''            draw_glass_panel(canvas, tp, GOLD, 230, cut=10)''',
    r'''            draw_glass_pill(canvas, tp, GOLD, 230)''',
    "draw_glass_pill(canvas, tp, GOLD, 230)",
)

replace_exact(
    "ui_hangar.py",
    r'''from ui_kit import fit_surf, wrap_text, draw_aaa_btn, draw_aaa_card, draw_glass_panel, draw_stat_bar, draw_volumetric_rays, ScrollView, UITapTracker, hit_tap''',
    r'''from fx import _get_glow
from perks import get_vector_icon
from platform_android import get_display_cutout_insets
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, draw_glass_card, draw_glass_panel, draw_glass_pill, draw_stat_bar, draw_volumetric_rays, ScrollView, UITapTracker, hit_tap''',
    "from perks import get_vector_icon",
)

OLD_HAN_STAGE = r'''        draw_glass_panel(canvas, stage_box, scol, 128, cut=16)
        pack = get_tinted_ship_pack(ships, sel_key, eq_skin)
        bob = math.sin(pulse * 1.4) * 5.0; show_ang = (h_ang + math.sin(pulse * 0.75) * 12.0) % 360.0
        scx, scy = int(stage_box.centerx + slide_off), stage_box.y + 236
        if ped_im: canvas.blit(ped_im, ped_im.get_rect(center=(scx, scy + 92)).topleft)
        for k in range(3):
            a0 = pulse * 0.8 + k * 2.09
            pygame.draw.arc(canvas, scol, (scx - 140, scy + 24, 280, 114), a0, a0 + 1.2, 2)'''

NEW_HAN_STAGE = r'''        draw_glass_card(canvas, stage_box, scol, True, cut=16, alpha=145)
        pack = get_tinted_ship_pack(ships, sel_key, eq_skin)
        bob = math.sin(pulse * 1.4) * 5.0; show_ang = (h_ang + math.sin(pulse * 0.75) * 12.0) % 360.0
        scx, scy = int(stage_box.centerx + slide_off), stage_box.y + 236
        sg = _get_glow(scol, 96, max_alpha=58)
        canvas.blit(sg, (scx - sg.get_width() // 2, scy + 24 - sg.get_height() // 2))
        if ped_im: canvas.blit(ped_im, ped_im.get_rect(center=(scx, scy + 92)).topleft)
        for k in range(3):
            a0 = pulse * 0.8 + k * 2.09
            pygame.draw.arc(canvas, scol, (scx - 140, scy + 24, 280, 114), a0, a0 + 1.0, 1)'''

replace_exact("ui_hangar.py", OLD_HAN_STAGE, NEW_HAN_STAGE, "sg = _get_glow(scol, 96")

OLD_HAN_UPG = r'''        draw_glass_panel(canvas, spec_box, scol, 165, cut=14)
        bx, bw = spec_box.x + 24, spec_box.width - 48
        canvas.blit(fit_surf(f"WEAPON: {sel_cfg.get('weapon', '').upper()}  |  SKILL: {sel_cfg.get('ability', '')}", fonts["hud"], GOLD, bw), (bx, spec_box.y + 20))
        canvas.blit(fit_surf(f"ULTIMATE: {sel_cfg.get('ult', '').replace('_', ' ').upper()}  |  WINS: {wins}/{nxt_w}", fonts["tiny"], CYAN, bw), (bx, spec_box.y + 52))
        draw_stat_bar(canvas, bx, spec_box.y + 84, bw, 10, sel_cfg.get("max_hp", 110) / 160.0, GREEN, "HULL ARMOR", str(sel_cfg.get("max_hp", 110)), fonts["small"])
        draw_stat_bar(canvas, bx, spec_box.y + 128, bw, 10, sel_cfg.get("max_shield", 65) / 105.0, CYAN, "ENERGY SHIELD", str(sel_cfg.get("max_shield", 65)), fonts["small"])
        draw_stat_bar(canvas, bx, spec_box.y + 172, bw, 10, sel_cfg.get("speed", 0.7) / 0.9, YELLOW, "THRUSTER SPEED", f"{int(sel_cfg.get('speed', 0.7) * 100)}", fonts["small"])
        dy = spec_box.y + 224
        for ln in wrap_text(sel_cfg.get("desc", ""), fonts["small"], bw, 2): canvas.blit(fit_surf(ln, fonts["small"], WHITE, bw), (bx, dy)); dy += 24
        upgs, upg_rects = get_ship_upgrades(db, sel_key), []
        for i, (sk_u, slbl) in enumerate(upg_stats):
            ur = pygame.Rect(bx + i * 111, spec_box.y + 306, 103, 92); upg_rects.append((ur, sk_u))
            lv, mlv = upgs.get(sk_u, 0), UPGRADE_CONFIG["max_level"]
            draw_aaa_btn(canvas, ur, "", fonts["tiny"], GREEN if lv >= mlv else CYAN, (18, 30, 56))
            t1, t2 = fonts["small"].render(f"{slbl} {lv}/{mlv}", True, WHITE), fonts["tiny"].render("MAX" if lv >= mlv else f"{get_upgrade_cost(lv)}SH", True, GOLD if lv >= mlv else YELLOW)
            canvas.blit(t1, (ur.centerx - t1.get_width() // 2, ur.y + 16)); canvas.blit(t2, (ur.centerx - t2.get_width() // 2, ur.y + 52))'''

NEW_HAN_UPG = r'''        draw_glass_card(canvas, spec_box, scol, True, cut=14, alpha=175)
        bx, bw = spec_box.x + 24, spec_box.width - 48
        canvas.blit(fit_surf(f"WEAPON: {sel_cfg.get('weapon', '').upper()}  |  SKILL: {sel_cfg.get('ability', '')}", fonts["hud"], GOLD, bw), (bx, spec_box.y + 20))
        canvas.blit(fit_surf(f"ULTIMATE: {sel_cfg.get('ult', '').replace('_', ' ').upper()}  |  WINS: {wins}/{nxt_w}", fonts["tiny"], CYAN, bw), (bx, spec_box.y + 52))
        draw_stat_bar(canvas, bx, spec_box.y + 84, bw, 10, sel_cfg.get("max_hp", 110) / 160.0, GREEN, "HULL ARMOR", str(sel_cfg.get("max_hp", 110)), fonts["small"])
        draw_stat_bar(canvas, bx, spec_box.y + 128, bw, 10, sel_cfg.get("max_shield", 65) / 105.0, CYAN, "ENERGY SHIELD", str(sel_cfg.get("max_shield", 65)), fonts["small"])
        draw_stat_bar(canvas, bx, spec_box.y + 172, bw, 10, sel_cfg.get("speed", 0.7) / 0.9, YELLOW, "THRUSTER SPEED", f"{int(sel_cfg.get('speed', 0.7) * 100)}", fonts["small"])
        dy = spec_box.y + 224
        for ln in wrap_text(sel_cfg.get("desc", ""), fonts["small"], bw, 2): canvas.blit(fit_surf(ln, fonts["small"], WHITE, bw), (bx, dy)); dy += 24
        upgs, upg_rects = get_ship_upgrades(db, sel_key), []
        for i, (sk_u, slbl) in enumerate(upg_stats):
            ur = pygame.Rect(bx + i * 111, spec_box.y + 306, 103, 92); upg_rects.append((ur, sk_u))
            lv, mlv = upgs.get(sk_u, 0), UPGRADE_CONFIG["max_level"]
            uc = GREEN if lv >= mlv else CYAN
            draw_aaa_btn(canvas, ur, "", fonts["tiny"], uc, (18, 30, 56))
            uic = get_vector_icon(sk_u, 26, uc)
            canvas.blit(uic, (ur.centerx - 13, ur.y + 7))
            t1, t2 = fonts["small"].render(f"{slbl} {lv}/{mlv}", True, WHITE), fonts["tiny"].render("MAX" if lv >= mlv else f"{get_upgrade_cost(lv)}SH", True, GOLD if lv >= mlv else YELLOW)
            canvas.blit(t1, (ur.centerx - t1.get_width() // 2, ur.y + 36)); canvas.blit(t2, (ur.centerx - t2.get_width() // 2, ur.y + 62))'''

replace_exact("ui_hangar.py", OLD_HAN_UPG, NEW_HAN_UPG, "get_vector_icon(sk_u, 26, uc)")

replace_exact(
    "ui_hangar.py",
    r'''            draw_aaa_card(canvas, dr_box, GOLD, True, 16, 252); canvas.blit(fonts["h2"].render("STARFLEET DRAWER", True, GOLD), (dr_box.x + 20, dr_box.y + 14))''',
    r'''            draw_glass_card(canvas, dr_box, GOLD, True, 16, 246); canvas.blit(fonts["h2"].render("STARFLEET DRAWER", True, GOLD), (dr_box.x + 20, dr_box.y + 14))''',
    "draw_glass_card(canvas, dr_box, GOLD",
)
PYEOF

python3 -m py_compile *.py
if command -v node >/dev/null 2>&1; then
  node --check cloudflare_online/worker.js
  node --check cloudflare_worker/worker.js
fi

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
            elif isinstance(x, (tuple, list)): self.x, self.y, self.width, self.height = int(x[0]), int(x[1]), int(x[2]), int(x[3])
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
        def clip(self, o):
            x0, y0 = max(self.x, o.x), max(self.y, o.y)
            x1, y1 = min(self.right, o.right), min(self.bottom, o.bottom)
            return _Rect(x0, y0, max(0, x1 - x0), max(0, y1 - y0))
        def collidepoint(self, px, py): return self.x <= px < self.x + self.width and self.y <= py < self.y + self.height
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
    pg.mixer = types.SimpleNamespace(get_init=lambda: None, music=types.SimpleNamespace(**{k: (lambda *a: None) for k in ("load", "play", "stop", "set_volume", "get_busy", "pause", "unpause", "fadeout")}), Sound=lambda *a: types.SimpleNamespace(play=lambda *x: None, set_volume=lambda *x: None))
    pg.image = types.SimpleNamespace(fromstring=lambda *a: _Surf(a[1]), load=lambda *a: _Surf((64, 64)))
    pg.error = RuntimeError
    sys.modules["pygame"] = pg
    pygame = pg

import touch_controls
import ui_settings
import ui_menus
import ui_hangar
import storage
from config import DEFAULT_SETTINGS, WIDTH, HEIGHT
from copy import deepcopy

orig_save = storage.save_settings
touch_controls.save_settings = lambda *a: None
ui_settings.save_settings = lambda *a: None
try:
    vp = types.SimpleNamespace(
        sdl_scaled=False,
        norm_to_logical=lambda nx, ny: (float(nx) * WIDTH, float(ny) * HEIGHT),
        screen_to_logical=lambda sx, sy: (float(sx), float(sy)),
    )
    st = deepcopy(DEFAULT_SETTINGS)
    tc = touch_controls.TouchControls(vp, st)
    fire_x0, fire_y0, _ = tc.get_layout()["fire"]

    ev_down1 = types.SimpleNamespace(type=pygame.FINGERDOWN, touch_id=0, finger_id=1, x=fire_x0 / WIDTH, y=fire_y0 / HEIGHT)
    ev_down2 = types.SimpleNamespace(type=pygame.FINGERDOWN, touch_id=0, finger_id=2, x=0.15, y=0.25)
    ev_move2 = types.SimpleNamespace(type=pygame.FINGERMOTION, touch_id=0, finger_id=2, x=0.20, y=0.20)
    ev_up2 = types.SimpleNamespace(type=pygame.FINGERUP, touch_id=0, finger_id=2, x=0.20, y=0.20)
    ev_move1 = types.SimpleNamespace(type=pygame.FINGERMOTION, touch_id=0, finger_id=1, x=(fire_x0 - 60) / WIDTH, y=(fire_y0 - 40) / HEIGHT)
    ev_up1 = types.SimpleNamespace(type=pygame.FINGERUP, touch_id=0, finger_id=1, x=(fire_x0 - 60) / WIDTH, y=(fire_y0 - 40) / HEIGHT)

    tc.handle_edit_event(ev_down1)
    assert tc._drag_role == "fire" and tc._drag_fid == ("f", 0, 1)
    tc.handle_edit_event(ev_down2)
    tc.handle_edit_event(ev_move2)
    tc.handle_edit_event(ev_up2)
    assert tc._drag_role == "fire" and tc.get_layout()["fire"][0] == fire_x0
    tc.handle_edit_event(ev_move1)
    assert tc.get_layout()["fire"][0] < fire_x0
    tc.handle_edit_event(ev_up1)
    assert tc._drag_role is None and tc._drag_fid is None

    pl = ui_settings.PointerLock()
    assert pl.try_acquire(1, "hud")
    assert not pl.try_acquire(2, "hud")
    assert pl.is_owner(1) and not pl.is_owner(2)
    assert not pl.release(2) and pl.is_owner(1)
    assert pl.release(1) and pl.active_id is None
    print("[PASS] touch_controls + ui_settings PointerLock strict multi-finger isolation")
finally:
    touch_controls.save_settings = orig_save
    ui_settings.save_settings = orig_save

assert callable(ui_menus.main_menu) and callable(ui_hangar.hangar_select) and callable(ui_settings.settings_and_hud_screen)
print("[PASS] ui_menus, ui_hangar, ui_settings imports & symbols verified")
if not has_real_pygame:
    print("[SKIP] needs pygame for live interactive SDL2 screen rendering")
PYEOF

trap - ERR
echo "[DONE] upgrade_p4a_2_screens.sh completed."