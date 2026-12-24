import math, pygame
from config import WIDTH, HEIGHT, CYAN, GOLD, GREEN, WHITE, GRAY, PANEL_BG
from lifecycle import QUIT_TOKEN
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, draw_aaa_card, UITapTracker, hit_tap

_DIM_ROW = None

def _fill_dim(canvas, rect, alpha=168):
    r = rect.clip(pygame.Rect(0, 0, WIDTH, HEIGHT))
    if r.width <= 0 or r.height <= 0: return
    s = pygame.Surface((r.width, r.height), pygame.SRCALPHA)
    s.fill((4, 8, 20, alpha)); canvas.blit(s, r.topleft)

def draw_spotlight_overlay(canvas, fonts, target_rect, title, desc, pulse, hand_ic=None, skip_rect=None, step_lbl="", arrow_dir="down"):
    tr = pygame.Rect(target_rect).inflate(14, 14).clip(pygame.Rect(0, 0, WIDTH, HEIGHT))
    _fill_dim(canvas, pygame.Rect(0, 0, WIDTH, tr.top))
    _fill_dim(canvas, pygame.Rect(0, tr.bottom, WIDTH, HEIGHT - tr.bottom))
    _fill_dim(canvas, pygame.Rect(0, tr.top, tr.left, tr.height))
    _fill_dim(canvas, pygame.Rect(tr.right, tr.top, WIDTH - tr.right, tr.height))
    pr = tr.inflate(int(6 + math.sin(pulse * 2.2) * 5), int(6 + math.sin(pulse * 2.2) * 5))
    pygame.draw.rect(canvas, GOLD, pr, 3, border_radius=14)
    pygame.draw.rect(canvas, CYAN, tr, 2, border_radius=12)
    bob = int(math.sin(pulse * 3.0) * 9)
    hx, hy = tr.centerx, (tr.top - 48 + bob) if tr.centery > HEIGHT // 2 else (tr.bottom + 48 - bob)
    rip = 14 + int(((pulse * 22) % 24))
    pygame.draw.circle(canvas, CYAN, (tr.centerx, tr.centery), rip, 2)
    if hand_ic:
        canvas.blit(hand_ic, hand_ic.get_rect(center=(hx, hy)).topleft)
    else:
        pygame.draw.circle(canvas, GOLD, (hx, hy), 14, 3)
    cw, ch = 460, 128
    cx = max(24, min(WIDTH - cw - 24, tr.centerx - cw // 2))
    cy = (tr.top - ch - 82) if tr.top > ch + 100 else min(HEIGHT - ch - 24, tr.bottom + 82)
    card = pygame.Rect(cx, cy, cw, ch); draw_aaa_card(canvas, card, GOLD, True, 14, 232)
    if step_lbl:
        st = fonts["tiny"].render(step_lbl, True, CYAN); canvas.blit(st, (card.right - st.get_width() - 16, card.y + 12))
    canvas.blit(fit_surf(title, fonts["h2"], GOLD, cw - 110), (card.x + 18, card.y + 12))
    dy = card.y + 48
    for ln in wrap_text(desc, fonts["small"], cw - 36, 3):
        canvas.blit(fit_surf(ln, fonts["small"], WHITE, cw - 36), (card.x + 18, dy)); dy += 24
    if skip_rect is not None:
        draw_aaa_btn(canvas, skip_rect, "SKIP GUIDE", fonts["small"], GRAY, PANEL_BG)

def run_combat_onboarding(screen, canvas, viewport, clock, fonts, sfx, touch_ctrl, hand_ic, bg_draw_fn):
    zones = touch_ctrl.get_all_zones()
    steps = [
        ("joy", "STEER & AFTERBURNER", "Drag Left Stick to steer. Push outer GOLD rim for Turbo Sprint!"),
        ("fire", "360 AIM & AUTO-FIRE", "Hold to Auto-Fire, OR drag 360 deg on Fire Stick to Manual Aim!"),
        ("ability", "SKILL, MISSILE & ULT", "Tap SKILL & MSL anytime. When ULT ring hits 100%, unleash Superpower!"),
        ("center", "DODGE & GRAZE FOR +ULT", "Fly close to enemy bullets without getting hit to trigger GRAZE (+ULT & Shards)!"),
    ]
    idx, pulse, tracker = 0, 0.0, UITapTracker()
    skip_r, next_r = pygame.Rect(WIDTH - 196, 18, 162, 46), pygame.Rect(WIDTH // 2 - 120, HEIGHT - 76, 240, 52)
    while idx < len(steps):
        pulse += 0.08; key, ttl, dsc = steps[idx]
        if key == "center": tgt = pygame.Rect(WIDTH // 2 - 120, HEIGHT // 2 - 70, 240, 140)
        else:
            zx, zy, zr = zones.get(key, (WIDTH // 2, HEIGHT // 2, 60))
            tgt = pygame.Rect(int(zx - zr - 12), int(zy - zr - 12), int(zr * 2 + 24), int(zr * 2 + 24))
        bg_draw_fn(); touch_ctrl.draw(canvas, fonts, None, False)
        draw_spotlight_overlay(canvas, fonts, tgt, ttl, dsc, pulse, hand_ic, skip_r, f"STEP {idx + 1}/{len(steps)}")
        draw_aaa_btn(canvas, next_r, "NEXT >" if idx < len(steps) - 1 else "FIGHT NOW! >", fonts["ui_bold"], GREEN, (16, 56, 42))
        viewport.present(screen, canvas)
        q, b, tap = tracker.process(viewport, sfx)
        if q: return QUIT_TOKEN
        if b: return True
        if tap:
            if hit_tap(skip_r, tap): sfx.play("click"); return True
            if hit_tap(next_r, tap) or hit_tap(tgt, tap, slop=24):
                sfx.play("click"); idx += 1
        clock.tick(60)
    return True
