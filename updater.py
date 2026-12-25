import hashlib
import json
import os
import threading
import urllib.request
from urllib.parse import urlparse
import pygame
from assets_loader import draw_screen_bg
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GOLD, GREEN, RED, WHITE, GRAY, APP_VERSION, VERSION_CODE
from lifecycle import QUIT_TOKEN, open_external_url
from network_guard import AD_GUARD_URL
from paths import is_android, get_user_data_dir
from ui_kit import fit_surf, wrap_text, draw_aaa_btn, UITapTracker, hit_tap

_STATE = {"checked": False, "info": None, "prompted": False, "dl_prog": 0.0, "dl_mb": (0.0, 0.0), "dl_status": "IDLE", "dl_err": ""}



def _get_ssl_ctx():
    try:
        from net_online import _ssl_context
        return _ssl_context()
    except Exception:
        import ssl; return ssl.create_default_context()

def check_for_update_async(force=False):
    if _STATE["checked"] and not force:
        return
    _STATE["checked"] = True
    if is_android():
        try:
            from jnius import autoclass
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            if act and act.getPackageManager().getInstallerPackageName(act.getPackageName()) == "com.android.vending": return
        except Exception: pass
    url = (AD_GUARD_URL or "").rstrip("/") + "/version"
    if not url.startswith("https://"):
        return

    def _worker():
        try:
            req = urllib.request.Request(url, headers={"User-Agent": f"StellarArena/{APP_VERSION}"})
            with urllib.request.urlopen(req, timeout=3.0, context=_get_ssl_ctx()) as resp:
                data = json.loads(resp.read(4096).decode("utf-8", errors="ignore"))
                if isinstance(data, dict) and int(data.get("latest_code", 0)) > int(VERSION_CODE):
                    dl = str(data.get("download_url", ""))
                    pu = urlparse(dl)
                    sha = str(data.get("sha256", "")).strip().lower()
                    if pu.scheme == "https" and pu.hostname == "github.com" and pu.path.startswith(("/Vortex-Gen/StellarArenaProMobile/releases/download/", "/Vortex-Gen/StellarArenaProMobile/releases/latest/download/")) and len(sha) == 64 and all(c in "0123456789abcdef" for c in sha): _STATE["info"] = data
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


def _apk_dest_path():
    if is_android():
        try:
            from jnius import autoclass
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            if act is not None:
                return os.path.join(act.getCacheDir().getAbsolutePath(), "update.apk")
        except Exception:
            pass
    return os.path.join(get_user_data_dir(), "update.apk")


def _start_download(url, expected_sha=''):
    if _STATE["dl_status"] == "DOWNLOADING":
        return
    _STATE["dl_status"], _STATE["dl_prog"], _STATE["dl_err"] = "DOWNLOADING", 0.0, ""
    dest = _apk_dest_path()

    def _worker():
        tmp = dest + ".part"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": f"StellarArena/{APP_VERSION}"})
            with urllib.request.urlopen(req, timeout=15.0, context=_get_ssl_ctx()) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                done, h = 0, hashlib.sha256()
                with open(tmp, "wb") as f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        f.write(chunk); h.update(chunk)
                        done += len(chunk)
                        _STATE["dl_mb"] = (done / 1048576.0, total / 1048576.0)
                        _STATE["dl_prog"] = (done / float(total)) if total > 0 else 0.5
            if len(expected_sha) != 64 or h.hexdigest().lower() != expected_sha.lower(): raise RuntimeError('SHA256 MISMATCH')
            os.replace(tmp, dest)
            _STATE["dl_status"] = "READY"
        except Exception as exc:
            _STATE["dl_status"], _STATE["dl_err"] = "ERROR", str(exc)[:44]
            try:
                if os.path.exists(tmp): os.remove(tmp)
            except OSError:
                pass

    threading.Thread(target=_worker, daemon=True).start()


def _trigger_install(url):
    dest = _apk_dest_path()
    if is_android() and os.path.isfile(dest):
        try:
            from jnius import autoclass
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            bridge = autoclass("com.vortexgen.stellararena.AdMobBridge")
            if bridge.installApk(act, dest):
                return True, "INSTALLER LAUNCHED!"
            err = str(bridge.getLastAdError() or "")
            if err == "upd:sig_mismatch": return False, "SIGNATURE MISMATCH!"
            if err.startswith("upd:"):
                open_external_url(url)
                return False, "OPENED BROWSER FALLBACK"
            return False, "ALLOW 'INSTALL UNKNOWN APPS' & TAP AGAIN!"
        except Exception:
            pass
    open_external_url(url)
    return True, "OPENED DOWNLOAD IN BROWSER"


def maybe_show_update_modal(screen, canvas, viewport, clock, assets, sfx, bg_idx=0):
    info = _STATE.get("info")
    if not info or _STATE["prompted"]:
        return None
    _STATE["prompted"] = True
    fonts, tracker = assets["fonts"], UITapTracker()
    ver = str(info.get("latest_version", "NEW"))
    force = bool(info.get("force", False))
    notes = str(info.get("changelog", "New features, bug fixes & performance boost!"))
    dl_url = str(info.get("download_url", ""))
    box = pygame.Rect(WIDTH // 2 - 350, HEIGHT // 2 - 205, 700, 410)
    upd_r = pygame.Rect(box.x + 48, box.bottom - 82, 360, 56) if not force else pygame.Rect(box.x + 120, box.bottom - 82, 460, 56)
    lat_r = pygame.Rect(box.right - 252, box.bottom - 82, 204, 56)
    msg_txt = ""

    while True:
        if _STATE["dl_status"] == "READY":
            ok, msg_txt = _trigger_install(dl_url)
            _STATE["dl_status"] = "DONE" if ok else "WAIT_PERM"
        draw_screen_bg(canvas, assets, bg_idx, dim_alpha=150, use_lobby=True)
        ppos = tracker.pressed_pos()
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
        pygame.draw.rect(canvas, GOLD, box, 2, border_radius=16)
        t1 = fit_surf(f"UPDATE AVAILABLE: v{ver}", fonts["h1"], GOLD, box.width - 48)
        t2 = fit_surf(f"CURRENT: v{APP_VERSION}  ->  LATEST: v{ver}", fonts["small"], CYAN, box.width - 48)
        canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 24))
        canvas.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 72))
        dy = box.y + 118
        for ln in wrap_text(notes, fonts["hud"], box.width - 64, 4):
            ls = fit_surf(ln, fonts["hud"], WHITE, box.width - 64)
            canvas.blit(ls, (box.centerx - ls.get_width() // 2, dy)); dy += 28
        if _STATE["dl_status"] == "DOWNLOADING":
            done_mb, tot_mb = _STATE["dl_mb"]
            bar = pygame.Rect(box.x + 60, box.bottom - 134, box.width - 120, 16)
            pygame.draw.rect(canvas, (18, 28, 48), bar, border_radius=8)
            pygame.draw.rect(canvas, GREEN, (bar.x, bar.y, max(12, int(bar.width * _STATE["dl_prog"])), bar.height), border_radius=8)
            pt = fit_surf(f"DOWNLOADING... {done_mb:.1f} / {tot_mb:.1f} MB", fonts["small"], GREEN, box.width - 60)
            canvas.blit(pt, (box.centerx - pt.get_width() // 2, bar.y - 26))
        elif msg_txt or _STATE["dl_err"]:
            mt = fit_surf(_STATE["dl_err"] or msg_txt, fonts["small"], RED if _STATE["dl_err"] else GOLD, box.width - 60)
            canvas.blit(mt, (box.centerx - mt.get_width() // 2, box.bottom - 126))
        btn_lbl = "DOWNLOADING..." if _STATE["dl_status"] == "DOWNLOADING" else ("INSTALL UPDATE" if _STATE["dl_status"] in ("WAIT_PERM", "DONE") else "UPDATE NOW >")
        draw_aaa_btn(canvas, upd_r, btn_lbl, fonts["ui_bold"], GREEN, pressed=bool(ppos and upd_r.collidepoint(*ppos)))
        if not force:
            draw_aaa_btn(canvas, lat_r, "LATER", fonts["ui_bold"], GRAY, pressed=bool(ppos and lat_r.collidepoint(*ppos)))
        viewport.present(screen, canvas)
        q, b, tap = tracker.process(viewport, sfx)
        if q: return QUIT_TOKEN
        if b and not force: return None
        if tap:
            if not force and hit_tap(lat_r, tap): sfx.play("click"); return None
            if hit_tap(upd_r, tap) and _STATE["dl_status"] != "DOWNLOADING":
                sfx.play("click")
                if not is_android(): open_external_url(dl_url); return None
                if _STATE["dl_status"] in ("WAIT_PERM", "DONE"):
                    _, msg_txt = _trigger_install(dl_url)
                else:
                    _start_download(dl_url, str(info.get('sha256', '')).strip())
        clock.tick(60)
