import time
import pygame
from config import (
    WIDTH, HEIGHT, PANEL_BG, CYAN, GOLD,
    GREEN, MAGENTA, WHITE, RED,
)
from paths import is_android
from storage import save_db, load_settings
from network_guard import get_ad_guard
from lifecycle import (
    handle_common_event, is_back_event, pause_audio,
    resume_audio, register_foreground_hook,
)

ADMOB_APP_ID = "ca-app-pub-7293846721000268~9196581044"
REWARDED_AD_UNIT = "ca-app-pub-7293846721000268/4985873299"
INTERSTITIAL_AD_UNIT = "ca-app-pub-7293846721000268/1796603171"
ADMOB_TEST_DEVICE_IDS = ""

STORE_BUNDLES = [
    {
        "id": "free_ad_pack",
        "title": "SPONSORED SUPPLY DROP",
        "desc": "Watch short ad for +150 Star Shards!",
        "cost_shards": 0,
        "cost_gems": 0,
        "ad_required": True,
        "shards": 150,
        "gems": 0,
        "color": CYAN,
    },
    {
        "id": "starter_supply",
        "title": "STARTER SUPPLY CACHE",
        "desc": "+250 STAR SHARDS (15m COOLDOWN)",
        "cost_shards": 0,
        "cost_gems": 0,
        "ad_required": False,
        "shards": 250,
        "gems": 0,
        "color": GREEN,
    },
    {
        "id": "shard_vault",
        "title": "HYPER SHARD VAULT",
        "desc": "Convert 25 Nova Cores -> 1,500 Shards",
        "cost_shards": 0,
        "cost_gems": 25,
        "ad_required": False,
        "shards": 1500,
        "gems": 0,
        "color": GOLD,
    },
    {
        "id": "vip_pass",
        "title": "GALACTIC VIP PASS",
        "desc": "Permanent No-Ads + 2X Shards & Pilot XP",
        "cost_shards": 0,
        "cost_gems": 90,
        "ad_required": False,
        "shards": 500,
        "gems": 0,
        "color": MAGENTA,
    },
]


def _fit_surf(text, font, color, max_w, alt_font=None):
    surf = font.render(text, True, color)
    if max_w > 0 and surf.get_width() > max_w:
        if alt_font is not None:
            surf = alt_font.render(text, True, color)
        if surf.get_width() > max_w:
            sc = max_w / float(surf.get_width())
            nh = max(10, int(round(surf.get_height() * sc)))
            surf = pygame.transform.smoothscale(surf, (max(1, int(max_w)), nh))
    return surf


def _dim_copy(canvas, alpha=212):
    snap = canvas.copy()
    dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dim.fill((4, 6, 14, alpha))
    snap.blit(dim, (0, 0))
    return snap


def _click_pos(ev, viewport):
    is_m = ev.type == pygame.MOUSEBUTTONUP and ev.button == 1
    if is_m and not getattr(ev, "touch", False):
        return viewport.screen_to_logical(*ev.pos)
    if ev.type == pygame.FINGERUP:
        return viewport.norm_to_logical(ev.x, ev.y)
    return None


def can_claim_free_crate(db):
    last_ts = float(db.get("last_free_crate_ts", 0.0))
    rem = int(max(0.0, 3600.0 - (time.time() - last_ts)))
    return rem == 0, rem


def mark_free_crate_claimed(db):
    db["last_free_crate_ts"] = time.time()
    save_db(db)


def can_claim_ad_pack(db):
    today = time.strftime("%Y-%m-%d")
    if db.get("ad_pack_day") != today:
        db["ad_pack_day"] = today
        db["ad_pack_count"] = 0
    cnt = int(db.get("ad_pack_count", 0))
    if cnt >= 8:
        return False, -1
    last_ts = float(db.get("last_ad_pack_ts", 0.0))
    rem = int(max(0.0, 300.0 - (time.time() - last_ts)))
    return rem == 0, rem


def mark_ad_pack_claimed(db):
    today = time.strftime("%Y-%m-%d")
    if db.get("ad_pack_day") != today:
        db["ad_pack_day"] = today
        db["ad_pack_count"] = 0
    db["ad_pack_count"] = int(db.get("ad_pack_count", 0)) + 1
    db["last_ad_pack_ts"] = time.time()
    save_db(db)


def purchase_store_bundle(db, bundle_id):
    b = next((x for x in STORE_BUNDLES if x["id"] == bundle_id), None)
    if not b:
        return False, "INVALID BUNDLE"
    if bundle_id == "free_ad_pack":
        ok_ad, rem_ad = can_claim_ad_pack(db)
        if not ok_ad:
            if rem_ad < 0:
                return False, "DAILY LIMIT REACHED (8/8)"
            return False, f"READY IN {rem_ad // 60}M {rem_ad % 60:02d}S"
        mark_ad_pack_claimed(db)
    if bundle_id == "vip_pass" and db.get("vip_pass", False):
        return False, "VIP PASS ALREADY ACTIVE"
    if bundle_id == "starter_supply":
        last_s = float(db.get("last_starter_ts", 0.0))
        rem = int(max(0.0, 900.0 - (time.time() - last_s)))
        if rem > 0:
            return False, f"READY IN {rem // 60}M {rem % 60:02d}S"
        db["last_starter_ts"] = time.time()
    if b["cost_shards"] > 0 and db.get("shards", 0) < b["cost_shards"]:
        return False, "NOT ENOUGH STAR SHARDS"
    if b["cost_gems"] > 0 and db.get("gems", 0) < b["cost_gems"]:
        return False, "NOT ENOUGH NOVA CORES"
    db["shards"] = db.get("shards", 0) - b["cost_shards"] + b["shards"]
    db["gems"] = db.get("gems", 0) - b["cost_gems"] + b["gems"]
    if bundle_id == "vip_pass":
        db["vip_pass"] = True
    save_db(db)
    return True, f"CLAIMED: {b['title']}!"


class AdMobManager:
    def __init__(self):
        self.initialized = False
        self.matches_since_interstitial = 0
        self.last_status = "IDLE"
        self._bridge = None
        self._activity = None
        self._fg_registered = False
        self._dim_surf = None

    def _get_npa(self, settings=None):
        if settings is None:
            try:
                settings = load_settings()
            except Exception:
                settings = {}
        return settings.get("ad_consent") == "non_personalized"

    def _on_foreground(self):
        guard = get_ad_guard()
        guard.on_foreground()
        if self.initialized and guard.is_ads_allowed():
            self.preload_rewarded()
            self.preload_interstitial()

    def init(self, settings=None):
        guard = get_ad_guard()
        guard.refresh_async(force=True)
        if not self._fg_registered:
            register_foreground_hook(self._on_foreground)
            self._fg_registered = True
        npa = self._get_npa(settings)
        if self.initialized:
            if self._bridge:
                try:
                    self._bridge.setNonPersonalized(npa)
                except Exception:
                    pass
            return
        if not is_android():
            return
        try:
            from jnius import autoclass
            py_act = autoclass("org.kivy.android.PythonActivity")
            self._activity = py_act.mActivity
            bridge_cls = "com.vortexgen.stellararena.AdMobBridge"
            self._bridge = autoclass(bridge_cls)
            self._bridge.init(self._activity, npa, ADMOB_TEST_DEVICE_IDS)
            self.initialized = True
            if guard.is_ads_allowed():
                self.preload_rewarded()
                self.preload_interstitial()
        except Exception:
            self.initialized = False

    def apply_consent(self, settings):
        if self._bridge:
            npa = self._get_npa(settings)
            try:
                self._bridge.setNonPersonalized(npa)
            except Exception:
                pass

    def preload_rewarded(self):
        if not get_ad_guard().is_ads_allowed():
            return
        if self.initialized and self._bridge:
            try:
                self._bridge.loadRewarded(self._activity, REWARDED_AD_UNIT)
            except Exception:
                pass

    def preload_interstitial(self):
        if not get_ad_guard().is_ads_allowed():
            return
        if self.initialized and self._bridge:
            try:
                self._bridge.loadInterstitial(self._activity, INTERSTITIAL_AD_UNIT)
            except Exception:
                pass

    def _draw_ad_dialog(
        self, canvas, fonts, snapshot,
        title, desc, sub, btn_txt, btn_col,
        pre_dimmed=False,
    ):
        canvas.blit(snapshot, (0, 0))
        if not pre_dimmed:
            if self._dim_surf is None:
                self._dim_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
                self._dim_surf.fill((4, 6, 14, 212))
            canvas.blit(self._dim_surf, (0, 0))
        box = pygame.Rect(WIDTH // 2 - 280, HEIGHT // 2 - 140, 560, 290)
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
        pygame.draw.rect(canvas, GOLD, box, width=2, border_radius=16)
        t1 = _fit_surf(title, fonts["h2"], GOLD, box.width - 40, fonts["ui_bold"])
        t2 = _fit_surf(desc, fonts["hud"], CYAN, box.width - 40, fonts["small"])
        t3 = _fit_surf(sub, fonts["small"], WHITE, box.width - 40, fonts["tiny"])
        cx = box.centerx
        canvas.blit(t1, (cx - t1.get_width() // 2, box.y + 30))
        canvas.blit(t2, (cx - t2.get_width() // 2, box.y + 82))
        canvas.blit(t3, (cx - t3.get_width() // 2, box.y + 132))
        br = pygame.Rect(WIDTH // 2 - 120, HEIGHT // 2 + 92, 240, 44)
        pygame.draw.rect(canvas, (22, 24, 34), br, border_radius=8)
        pygame.draw.rect(canvas, btn_col, br, width=2, border_radius=8)
        bt = _fit_surf(btn_txt, fonts["small"], btn_col, br.width - 16)
        canvas.blit(bt, (br.centerx - bt.get_width() // 2, br.centery - bt.get_height() // 2))
        return br

    def _wait_notice(
        self, screen, canvas, viewport, clock,
        fonts, sfx, snapshot, title, desc, sub,
        pre_dimmed=False,
    ):
        t0 = time.time()
        while time.time() - t0 < 6.0:
            br = self._draw_ad_dialog(
                canvas, fonts, snapshot, title, desc, sub, "OK", CYAN,
                pre_dimmed=pre_dimmed,
            )
            viewport.present(screen, canvas)
            clicked = None
            for ev in pygame.event.get():
                if handle_common_event(ev, sfx, viewport) or is_back_event(ev):
                    return
                pos = _click_pos(ev, viewport)
                if pos:
                    clicked = pos
            if clicked and br.collidepoint(*clicked):
                return
            clock.tick(60)

    def show_rewarded(
        self, screen, canvas, viewport, clock, fonts,
        sfx, db, reward_desc, on_reward=None,
    ):
        dim_snap = _dim_copy(canvas, 212)
        guard = get_ad_guard()
        guard._sync_transport_transition()
        if guard._bypass_url_active() and guard.detect_transport() != "none" and not guard.settled:
            chk_t0 = time.monotonic()
            while (time.monotonic() - chk_t0) < 1.8 and not guard.settled:
                br = self._draw_ad_dialog(
                    canvas, fonts, dim_snap,
                    "CHECKING NETWORK", reward_desc,
                    "PLEASE WAIT...", "CANCEL", RED,
                    pre_dimmed=True,
                )
                viewport.present(screen, canvas)
                clicked = None
                for ev in pygame.event.get():
                    if handle_common_event(ev, sfx, viewport):
                        self.last_status = "QUIT"
                        return False
                    if is_back_event(ev):
                        self.last_status = "CANCELLED"
                        return False
                    pos = _click_pos(ev, viewport)
                    if pos:
                        clicked = pos
                if clicked and br.collidepoint(*clicked):
                    self.last_status = "CANCELLED"
                    return False
                clock.tick(60)
        home_bypass = guard.is_home_bypass()
        pause_audio(sfx)
        used_native = False
        earned = False

        if not home_bypass and is_android():
            if not self.initialized:
                self.init()
            self.preload_rewarded()
            wait_t0 = time.time()
            while self.initialized and self._bridge:
                if time.time() - wait_t0 >= 7.5:
                    break
                try:
                    if self._bridge.isRewardedReady():
                        ok = self._bridge.showRewarded(self._activity)
                        used_native = bool(ok)
                        break
                except Exception:
                    break
                br = self._draw_ad_dialog(
                    canvas, fonts, dim_snap,
                    "LOADING SPONSORED AD", reward_desc,
                    "PLEASE WAIT...", "CANCEL", RED,
                    pre_dimmed=True,
                )
                viewport.present(screen, canvas)
                clicked = None
                for ev in pygame.event.get():
                    if handle_common_event(ev, sfx, viewport):
                        resume_audio(sfx)
                        self.last_status = "QUIT"
                        return False
                    if is_back_event(ev):
                        resume_audio(sfx)
                        self.last_status = "CANCELLED"
                        return False
                    pos = _click_pos(ev, viewport)
                    if pos:
                        clicked = pos
                if clicked and br.collidepoint(*clicked):
                    resume_audio(sfx)
                    self.last_status = "CANCELLED"
                    return False
                clock.tick(60)

            if not used_native:
                self.last_status = "UNAVAILABLE"
                self._wait_notice(
                    screen, canvas, viewport, clock, fonts, sfx,
                    dim_snap, "AD UNAVAILABLE", reward_desc,
                    "NO AD LOADED. CHECK INTERNET & RETRY.",
                    pre_dimmed=True,
                )
                resume_audio(sfx)
                return False

        start_t = time.time()
        duration = 1.6 if home_bypass else 3.0
        while True:
            elapsed = time.time() - start_t
            if used_native:
                try:
                    done = self._bridge.isRewardedClosed()
                    if done or elapsed > 120.0:
                        earned = bool(self._bridge.isRewardEarned())
                        break
                except Exception:
                    break
                for ev in pygame.event.get():
                    if handle_common_event(ev, sfx, viewport):
                        resume_audio(sfx)
                        self.preload_rewarded()
                        self.last_status = "QUIT"
                        return False
                clock.tick(15)
                continue
            if elapsed >= duration:
                earned = True
                break
            rem = max(0, int(duration - elapsed + 0.99))
            if home_bypass:
                title = "HOME NETWORK TEST PASS"
                msg = f"NO AD SENT ON HOME WI-FI ({rem}S)..."
            else:
                title = "SPONSORED TRANSMISSION"
                msg = f"DESKTOP AD PREVIEW: {rem}S..."
            br = self._draw_ad_dialog(
                canvas, fonts, dim_snap, title,
                reward_desc, msg, "CANCEL", RED,
                pre_dimmed=True,
            )
            viewport.present(screen, canvas)
            clicked = None
            for ev in pygame.event.get():
                if handle_common_event(ev, sfx, viewport):
                    resume_audio(sfx)
                    if not home_bypass:
                        self.preload_rewarded()
                    self.last_status = "QUIT"
                    return False
                if is_back_event(ev):
                    resume_audio(sfx)
                    if not home_bypass:
                        self.preload_rewarded()
                    self.last_status = "CANCELLED"
                    return False
                pos = _click_pos(ev, viewport)
                if pos:
                    clicked = pos
            if clicked and br.collidepoint(*clicked):
                resume_audio(sfx)
                if not home_bypass:
                    self.preload_rewarded()
                self.last_status = "CANCELLED"
                return False
            clock.tick(60)

        resume_audio(sfx)
        if not home_bypass:
            self.preload_rewarded()
        if earned:
            if not home_bypass:
                db["ads_watched"] = db.get("ads_watched", 0) + 1
            if on_reward:
                on_reward()
            save_db(db)
            if sfx:
                sfx.play("achievement")
            self.last_status = "REWARDED"
            return True
        self.last_status = "CANCELLED"
        return False

    def maybe_show_interstitial(
        self, screen, canvas, viewport, clock, fonts, sfx, db,
    ):
        if db.get("vip_pass", False):
            return
        guard = get_ad_guard()
        guard.refresh_async()
        if not guard.is_ads_allowed():
            return
        cnt = int(db.get("matches_since_interstitial", self.matches_since_interstitial)) + 1
        self.matches_since_interstitial = cnt
        db["matches_since_interstitial"] = cnt
        if cnt < 3:
            save_db(db)
            return False
        self.matches_since_interstitial = 0
        db["matches_since_interstitial"] = 0
        save_db(db)
        if not is_android():
            return
        if not self.initialized:
            self.init()
        shown = False
        if self.initialized and self._bridge:
            try:
                if self._bridge.isInterstitialReady():
                    pause_audio(sfx)
                    ok = self._bridge.showInterstitial(self._activity)
                    shown = bool(ok)
                    if not shown:
                        resume_audio(sfx)
            except Exception:
                resume_audio(sfx)
                shown = False
        if shown:
            t0 = time.time()
            while time.time() - t0 < 45.0:
                try:
                    if self._bridge.isInterstitialClosed():
                        break
                except Exception:
                    break
                for ev in pygame.event.get():
                    if handle_common_event(ev, sfx, viewport):
                        resume_audio(sfx)
                        self.preload_interstitial()
                        return "QUIT"
                clock.tick(15)
            resume_audio(sfx)
        self.preload_interstitial()


_AD_MGR = AdMobManager()


def get_ad_manager():
    return _AD_MGR
