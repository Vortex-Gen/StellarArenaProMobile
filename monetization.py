import os
import time
import pygame
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GOLD, GREEN, MAGENTA, WHITE, RED
from paths import is_android
from storage import save_db, load_settings
from network_guard import get_ad_guard
from lifecycle import handle_common_event, is_back_event, pause_audio, resume_audio, register_foreground_hook

ADMOB_APP_ID = "ca-app-pub-7293846721000268~9196581044"
REWARDED_AD_UNIT = "ca-app-pub-7293846721000268/4985873299"
INTERSTITIAL_AD_UNIT = "ca-app-pub-7293846721000268/1796603171"
ADMOB_TEST_DEVICE_IDS = ""

STORE_BUNDLES = [
    {"id": "free_ad_pack", "title": "SPONSORED SUPPLY DROP", "desc": "Watch short ad for +150 Star Shards!",
     "cost_shards": 0, "cost_gems": 0, "ad_required": True, "shards": 150, "gems": 0, "color": CYAN},
    {"id": "starter_supply", "title": "STARTER SUPPLY CACHE", "desc": "+250 STAR SHARDS (15m COOLDOWN)",
     "cost_shards": 0, "cost_gems": 0, "ad_required": False, "shards": 250, "gems": 0, "color": GREEN},
    {"id": "shard_vault", "title": "HYPER SHARD VAULT", "desc": "Convert 25 Nova Cores -> 1,500 Shards",
     "cost_shards": 0, "cost_gems": 25, "ad_required": False, "shards": 1500, "gems": 0, "color": GOLD},
    {"id": "vip_pass", "title": "GALACTIC VIP PASS", "desc": "Permanent No-Ads + 2X Shards & Pilot XP",
     "cost_shards": 0, "cost_gems": 90, "ad_required": False, "shards": 500, "gems": 0, "color": MAGENTA},
]


def _fit(text, font, color, max_w, alt=None):
    s = font.render(text, True, color)
    if max_w > 0 and s.get_width() > max_w:
        if alt is not None: s = alt.render(text, True, color)
        if s.get_width() > max_w:
            sc = max_w / float(s.get_width())
            s = pygame.transform.smoothscale(s, (max(1, int(max_w)), max(10, int(round(s.get_height() * sc)))))
    return s


def _format_ad_error(raw):
    s = str(raw or "").split("<http")[0].strip().rstrip(".")
    low = s.lower()
    if "not approved" in low: return "ADMOB ACCOUNT REVIEW PENDING"
    if "no fill" in low or low.startswith("rwd_3") or low.startswith("int_3"): return "NO AD INVENTORY RIGHT NOW"
    if "network" in low or low.startswith("rwd_2"): return "CHECK INTERNET CONNECTION"
    return s[:42].upper() if s else "TRY AGAIN IN A MOMENT"


def _dim_copy(canvas, alpha=212):
    snap = canvas.copy()
    d = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA); d.fill((4, 6, 14, alpha))
    snap.blit(d, (0, 0)); return snap


def _click_pos(ev, viewport):
    if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and (viewport.sdl_scaled or not getattr(ev, "touch", False)): return viewport.screen_to_logical(*ev.pos)
    if ev.type == pygame.FINGERUP and not viewport.sdl_scaled: return viewport.norm_to_logical(ev.x, ev.y)
    return None


def can_claim_free_crate(db):
    rem = int(max(0.0, 3600.0 - (time.time() - float(db.get("last_free_crate_ts", 0.0)))))
    return rem == 0, rem


def mark_free_crate_claimed(db):
    db["last_free_crate_ts"] = time.time(); save_db(db)


def can_claim_free_spin(db):
    rem = int(max(0.0, 1800.0 - (time.time() - float(db.get("last_free_spin_ts", 0.0)))))
    return rem == 0, rem


def can_claim_ad_pack(db):
    today = time.strftime("%Y-%m-%d")
    if db.get("ad_pack_day") != today: db["ad_pack_day"] = today; db["ad_pack_count"] = 0
    if int(db.get("ad_pack_count", 0)) >= 8: return False, -1
    rem = int(max(0.0, 300.0 - (time.time() - float(db.get("last_ad_pack_ts", 0.0)))))
    return rem == 0, rem


def mark_ad_pack_claimed(db):
    today = time.strftime("%Y-%m-%d")
    if db.get("ad_pack_day") != today: db["ad_pack_day"] = today; db["ad_pack_count"] = 0
    db["ad_pack_count"] = int(db.get("ad_pack_count", 0)) + 1; db["last_ad_pack_ts"] = time.time(); save_db(db)


def purchase_store_bundle(db, bundle_id):
    b = next((x for x in STORE_BUNDLES if x["id"] == bundle_id), None)
    if not b: return False, "INVALID BUNDLE"
    if bundle_id == "free_ad_pack":
        ok_ad, rem_ad = can_claim_ad_pack(db)
        if not ok_ad: return False, ("DAILY LIMIT (8/8)" if rem_ad < 0 else f"READY IN {rem_ad // 60}M {rem_ad % 60:02d}S")
        mark_ad_pack_claimed(db)
    if bundle_id == "vip_pass" and db.get("vip_pass", False): return False, "VIP PASS ALREADY ACTIVE"
    if bundle_id == "starter_supply":
        rem = int(max(0.0, 900.0 - (time.time() - float(db.get("last_starter_ts", 0.0)))))
        if rem > 0: return False, f"READY IN {rem // 60}M {rem % 60:02d}S"
        db["last_starter_ts"] = time.time()
    if b["cost_shards"] > 0 and db.get("shards", 0) < b["cost_shards"]: return False, "NOT ENOUGH STAR SHARDS"
    if b["cost_gems"] > 0 and db.get("gems", 0) < b["cost_gems"]: return False, "NOT ENOUGH NOVA CORES"
    db["shards"] = db.get("shards", 0) - b["cost_shards"] + b["shards"]
    db["gems"] = db.get("gems", 0) - b["cost_gems"] + b["gems"]
    if bundle_id == "vip_pass": db["vip_pass"] = True
    save_db(db); return True, f"CLAIMED: {b['title']}!"


class AdMobManager:
    def __init__(self):
        self.initialized, self.matches_since_interstitial, self.last_status = False, 0, "IDLE"
        self._bridge = self._activity = None
        self._fg_registered = self._preloaded_once = False

    def _get_test_ids(self, settings=None):
        if settings is None:
            try: settings = load_settings()
            except Exception: settings = {}
        return (os.environ.get('ADMOB_TEST_DEVICE_IDS', '') or str(settings.get('admob_test_ids', '') or '') or ADMOB_TEST_DEVICE_IDS).strip()

    def is_privacy_options_required(self):
        if not (self.initialized and self._bridge): return False
        try: return bool(self._bridge.isPrivacyOptionsRequired())
        except Exception: return False

    def show_privacy_options(self):
        if self.initialized and self._bridge and self._activity:
            try: self._bridge.showPrivacyOptionsForm(self._activity); return True
            except Exception: pass
        return False

    def _get_npa(self, settings=None):
        if settings is None:
            try: settings = load_settings()
            except Exception: settings = {}
        return settings.get("ad_consent") == "non_personalized"

    def _on_foreground(self):
        self._preloaded_once = False; get_ad_guard().on_foreground(); self.poll_preload()

    def poll_preload(self):
        if self._preloaded_once or not self.initialized: return
        guard = get_ad_guard()
        if guard.settled and guard.is_ads_allowed():
            if self._bridge:
                try:
                    if not self._bridge.canRequestAds(): return
                except Exception: return
            self._preloaded_once = True; self.preload_rewarded(); self.preload_interstitial()

    def init(self, settings=None):
        guard = get_ad_guard(); guard.refresh_async(force=True)
        if not self._fg_registered: register_foreground_hook(self._on_foreground); self._fg_registered = True
        npa = self._get_npa(settings)
        if self.initialized:
            if self._bridge:
                try: self._bridge.setNonPersonalized(npa)
                except Exception: pass
            self.poll_preload(); return
        if not is_android(): return
        try:
            from jnius import autoclass
            self._activity = autoclass("org.kivy.android.PythonActivity").mActivity
            self._bridge = autoclass("com.vortexgen.stellararena.AdMobBridge")
            self._bridge.init(self._activity, npa, self._get_test_ids(settings))
            self.initialized = True; self.poll_preload()
        except Exception: self.initialized = False

    def apply_consent(self, settings):
        if self._bridge:
            try: self._bridge.setNonPersonalized(self._get_npa(settings))
            except Exception: pass

    def preload_rewarded(self):
        if not get_ad_guard().is_ads_allowed(): return
        if self.initialized and self._bridge:
            try: self._bridge.loadRewarded(self._activity, REWARDED_AD_UNIT)
            except Exception: pass

    def preload_interstitial(self):
        if not get_ad_guard().is_ads_allowed(): return
        if self.initialized and self._bridge:
            try: self._bridge.loadInterstitial(self._activity, INTERSTITIAL_AD_UNIT)
            except Exception: pass

    def _draw_dialog(self, canvas, fonts, snap, title, desc, sub, btn_txt, btn_col):
        canvas.blit(snap, (0, 0)); box = pygame.Rect(WIDTH // 2 - 300, HEIGHT // 2 - 145, 600, 300)
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16); pygame.draw.rect(canvas, GOLD, box, width=2, border_radius=16)
        for txt, fnt, col, yoff in ((title, fonts["h2"], GOLD, 30), (desc, fonts["hud"], CYAN, 84), (sub, fonts["small"], WHITE, 136)):
            s = _fit(txt, fnt, col, box.width - 40, fonts["tiny"]); canvas.blit(s, (box.centerx - s.get_width() // 2, box.y + yoff))
        br = pygame.Rect(WIDTH // 2 - 120, HEIGHT // 2 + 94, 240, 46)
        pygame.draw.rect(canvas, (22, 24, 34), br, border_radius=8); pygame.draw.rect(canvas, btn_col, br, width=2, border_radius=8)
        bt = _fit(btn_txt, fonts["small"], btn_col, br.width - 16); canvas.blit(bt, (br.centerx - bt.get_width() // 2, br.centery - bt.get_height() // 2))
        return br

    def _wait_notice(self, screen, canvas, viewport, clock, fonts, sfx, snap, title, desc, sub):
        t0 = time.time()
        while time.time() - t0 < 5.0:
            br = self._draw_dialog(canvas, fonts, snap, title, desc, sub, "OK", CYAN); viewport.present(screen, canvas)
            for ev in pygame.event.get():
                if handle_common_event(ev, sfx, viewport) or is_back_event(ev): return
                pos = _click_pos(ev, viewport)
                if pos and br.collidepoint(*pos): return
            clock.tick(60)

    def show_rewarded(self, screen, canvas, viewport, clock, fonts, sfx, db, reward_desc, on_reward=None):
        snap, guard = _dim_copy(canvas, 212), get_ad_guard(); guard._sync_transport_transition()
        if guard._bypass_url_active() and guard.detect_transport() != "none" and not guard.settled:
            t0 = time.monotonic()
            while (time.monotonic() - t0) < 1.8 and not guard.settled:
                br = self._draw_dialog(canvas, fonts, snap, "CHECKING NETWORK", reward_desc, "PLEASE WAIT...", "CANCEL", RED); viewport.present(screen, canvas)
                for ev in pygame.event.get():
                    if handle_common_event(ev, sfx, viewport): self.last_status = "QUIT"; return False
                    pos = _click_pos(ev, viewport)
                    if is_back_event(ev) or (pos and br.collidepoint(*pos)): self.last_status = "CANCELLED"; return False
                clock.tick(60)

        home_bypass = guard.is_home_bypass(); pause_audio(sfx); used_native = earned = False
        if not home_bypass and is_android():
            if not self.initialized: self.init()
            if self._bridge:
                try: self._bridge.loadRewarded(self._activity, REWARDED_AD_UNIT)
                except Exception: pass
            wt0 = time.time()
            while self.initialized and self._bridge and (time.time() - wt0) < 7.0:
                try:
                    if self._bridge.isRewardedReady(): used_native = bool(self._bridge.showRewarded(self._activity)); break
                    if not self._bridge.isRewardedLoading() and str(self._bridge.getLastAdError() or ""): break
                except Exception: break
                br = self._draw_dialog(canvas, fonts, snap, "LOADING SPONSORED AD", reward_desc, "PLEASE WAIT...", "CANCEL", RED); viewport.present(screen, canvas)
                for ev in pygame.event.get():
                    if handle_common_event(ev, sfx, viewport): resume_audio(sfx); self.last_status = "QUIT"; return False
                    pos = _click_pos(ev, viewport)
                    if is_back_event(ev) or (pos and br.collidepoint(*pos)): resume_audio(sfx); self.last_status = "CANCELLED"; return False
                clock.tick(60)
            if not used_native:
                err = ""
                try: err = self._bridge.getLastAdError() if self._bridge else "NO_BRIDGE"
                except Exception: pass
                self.last_status = "UNAVAILABLE"; self._wait_notice(screen, canvas, viewport, clock, fonts, sfx, snap, "AD UNAVAILABLE", reward_desc, _format_ad_error(err))
                resume_audio(sfx); self.preload_rewarded(); return False

        start_t, dur = time.time(), (1.4 if home_bypass else 3.0)
        while True:
            el = time.time() - start_t
            if used_native:
                try:
                    if self._bridge.isRewardedClosed() or el > 120.0: earned = bool(self._bridge.isRewardEarned()); break
                except Exception: break
                for ev in pygame.event.get():
                    if handle_common_event(ev, sfx, viewport): resume_audio(sfx); self.preload_rewarded(); self.last_status = "QUIT"; return False
                clock.tick(15); continue
            if el >= dur: earned = True; break
            rem = max(0, int(dur - el + 0.99))
            ttl = "HOME NETWORK TEST PASS" if home_bypass else "SPONSORED TRANSMISSION"
            msg = f"NO AD SENT ON HOME WI-FI ({rem}S)..." if home_bypass else f"DESKTOP AD PREVIEW: {rem}S..."
            br = self._draw_dialog(canvas, fonts, snap, ttl, reward_desc, msg, "CANCEL", RED); viewport.present(screen, canvas)
            for ev in pygame.event.get():
                if handle_common_event(ev, sfx, viewport): resume_audio(sfx); self.last_status = "QUIT"; return False
                pos = _click_pos(ev, viewport)
                if is_back_event(ev) or (pos and br.collidepoint(*pos)): resume_audio(sfx); self.last_status = "CANCELLED"; return False
            clock.tick(60)

        resume_audio(sfx)
        if not home_bypass: self.preload_rewarded()
        if earned:
            if not home_bypass: db["ads_watched"] = db.get("ads_watched", 0) + 1
            if on_reward: on_reward()
            save_db(db)
            if sfx: sfx.play("achievement")
            self.last_status = "REWARDED"; return True
        self.last_status = "CANCELLED"; return False

    def maybe_show_interstitial(self, screen, canvas, viewport, clock, fonts, sfx, db):
        if db.get("vip_pass", False): return False
        guard = get_ad_guard(); guard.refresh_async(); self.poll_preload()
        if not guard.is_ads_allowed(): return False
        cnt = int(db.get("matches_since_interstitial", self.matches_since_interstitial)) + 1
        self.matches_since_interstitial = db["matches_since_interstitial"] = cnt
        if cnt < 3: save_db(db); return False
        self.matches_since_interstitial = db["matches_since_interstitial"] = 0; save_db(db)
        if not is_android(): return False
        if not self.initialized: self.init()
        shown = False
        if self.initialized and self._bridge:
            try:
                if self._bridge.isInterstitialReady():
                    pause_audio(sfx); shown = bool(self._bridge.showInterstitial(self._activity))
                    if not shown: resume_audio(sfx)
            except Exception: resume_audio(sfx); shown = False
        if shown:
            t0 = time.time()
            while time.time() - t0 < 45.0:
                try:
                    if self._bridge.isInterstitialClosed(): break
                except Exception: break
                for ev in pygame.event.get():
                    if handle_common_event(ev, sfx, viewport): resume_audio(sfx); self.preload_interstitial(); return "QUIT"
                clock.tick(15)
            resume_audio(sfx)
        self.preload_interstitial(); return False


_AD_MGR = AdMobManager()


def get_ad_manager():
    return _AD_MGR
