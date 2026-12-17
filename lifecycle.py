import webbrowser
import pygame
from assets_loader import draw_screen_bg
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GREEN, GOLD, WHITE, GRAY
from paths import is_android
from storage import save_settings

PRIVACY_POLICY_URL = "https://github.com/Vortex-Gen/StellarArenaProMobile/blob/main/PRIVACY_POLICY.md"
QUIT_TOKEN = "__QUIT__"

_FG_HOOKS = []


def register_foreground_hook(fn):
    if callable(fn) and fn not in _FG_HOOKS:
        _FG_HOOKS.append(fn)


def is_back_event(ev):
    if ev.type != pygame.KEYDOWN:
        return False
    ac_back = getattr(pygame, "K_AC_BACK", None)
    return ev.key == pygame.K_ESCAPE or (ac_back is not None and ev.key == ac_back)


def pause_audio(sfx):
    try:
        if sfx and hasattr(sfx, "pause_all"):
            sfx.pause_all()
        elif pygame.mixer.get_init():
            pygame.mixer.pause()
    except Exception:
        pass


def resume_audio(sfx):
    try:
        if sfx and hasattr(sfx, "resume_all"):
            sfx.resume_all()
        elif pygame.mixer.get_init():
            pygame.mixer.unpause()
    except Exception:
        pass


def handle_common_event(ev, sfx=None, viewport=None):
    if ev.type == pygame.QUIT:
        return True
    if ev.type == pygame.APP_WILLENTERBACKGROUND:
        pause_audio(sfx)
    elif ev.type == pygame.APP_DIDENTERFOREGROUND:
        resume_audio(sfx)
        for _fn in list(_FG_HOOKS):
            try:
                _fn()
            except Exception:
                pass
    elif ev.type == pygame.VIDEORESIZE and viewport is not None and hasattr(viewport, "handle_resize"):
        viewport.handle_resize(ev.w, ev.h)
    return False


def open_external_url(url):
    if is_android():
        try:
            from jnius import autoclass
            Intent = autoclass("android.content.Intent")
            Uri = autoclass("android.net.Uri")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
            PythonActivity.mActivity.startActivity(intent)
            return True
        except Exception:
            pass
    try:
        webbrowser.open(url)
        return True
    except Exception:
        return False


def _draw_modal_btn(canvas, rect, text, font, color):
    pygame.draw.rect(canvas, (18, 26, 44), rect, border_radius=10)
    pygame.draw.rect(canvas, color, rect, width=2, border_radius=10)
    surf = font.render(text, True, color)
    canvas.blit(surf, (rect.centerx - surf.get_width() // 2, rect.centery - surf.get_height() // 2))


def first_run_consent_modal(screen, canvas, viewport, clock, fonts, sfx, settings, assets=None, bg_idx=None):
    if settings.get("privacy_accepted", False):
        return True
    box = pygame.Rect(WIDTH // 2 - 350, HEIGHT // 2 - 210, 700, 420)
    acc_r = pygame.Rect(box.x + 54, box.y + 235, 592, 48)
    npa_r = pygame.Rect(box.x + 54, box.y + 295, 592, 48)
    pol_r = pygame.Rect(box.x + 190, box.y + 356, 320, 42)
    lines = [
        "Saves, ship upgrades, and HUD settings stay locally on your device.",
        "Ads are served via Google AdMob to keep Stellar Arena free.",
        "Choose how you want ads tailored before launching:",
    ]

    while True:
        if assets is not None:
            idx = settings.get("bg_idx", 0) if bg_idx is None else bg_idx
            draw_screen_bg(canvas, assets, idx, dim_alpha=125)
        else:
            canvas.fill((6, 10, 22))
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
        pygame.draw.rect(canvas, CYAN, box, width=2, border_radius=16)
        hdr = fonts["h1"].render("PRIVACY & AD CONSENT", True, GOLD)
        canvas.blit(hdr, (box.centerx - hdr.get_width() // 2, box.y + 26))
        for i, ln in enumerate(lines):
            ts = fonts["small"].render(ln, True, WHITE)
            canvas.blit(ts, (box.centerx - ts.get_width() // 2, box.y + 98 + i * 38))

        _draw_modal_btn(canvas, acc_r, "ACCEPT PERSONALIZED ADS", fonts["ui_bold"], GREEN)
        _draw_modal_btn(canvas, npa_r, "USE NON-PERSONALIZED ADS ONLY", fonts["ui_bold"], CYAN)
        _draw_modal_btn(canvas, pol_r, "READ PRIVACY POLICY", fonts["small"], GRAY)
        viewport.present(screen, canvas)

        clicked = None
        for ev in pygame.event.get():
            if handle_common_event(ev, sfx, viewport) or is_back_event(ev):
                return False
            if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                clicked = viewport.screen_to_logical(*ev.pos)
            elif ev.type == pygame.FINGERUP:
                clicked = viewport.norm_to_logical(ev.x, ev.y)
        if clicked:
            lx, ly = clicked
            if acc_r.collidepoint(lx, ly):
                settings["privacy_accepted"] = True
                settings["ad_consent"] = "personalized"
                save_settings(settings)
                if sfx:
                    sfx.play("click")
                return True
            if npa_r.collidepoint(lx, ly):
                settings["privacy_accepted"] = True
                settings["ad_consent"] = "non_personalized"
                save_settings(settings)
                if sfx:
                    sfx.play("click")
                return True
            if pol_r.collidepoint(lx, ly):
                open_external_url(PRIVACY_POLICY_URL)
                if sfx:
                    sfx.play("click")
        clock.tick(60)
