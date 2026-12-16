import time
import pygame
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GOLD, GREEN, MAGENTA, WHITE, GRAY, RED
from paths import is_android
from storage import save_db

ADMOB_APP_ID = "ca-app-pub-3940256099942544~3347511713"
REWARDED_AD_UNIT = "ca-app-pub-3940256099942544/5224354917"
INTERSTITIAL_AD_UNIT = "ca-app-pub-3940256099942544/1033173712"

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
        "desc": "+250 SHARDS + 5 NOVA CORES (15m CD)",
        "cost_shards": 0,
        "cost_gems": 0,
        "ad_required": False,
        "shards": 250,
        "gems": 5,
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


def can_claim_free_crate(db):
    last_ts = float(db.get("last_free_crate_ts", 0.0))
    rem = int(max(0.0, 3600.0 - (time.time() - last_ts)))
    return rem == 0, rem


def mark_free_crate_claimed(db):
    db["last_free_crate_ts"] = time.time()
    save_db(db)


def purchase_store_bundle(db, bundle_id):
    b = next((x for x in STORE_BUNDLES if x["id"] == bundle_id), None)
    if not b:
        return False, "INVALID BUNDLE"
    if bundle_id == "vip_pass" and db.get("vip_pass", False):
        return False, "VIP PASS ALREADY ACTIVE"
    if bundle_id == "starter_supply":
        last_s = float(db.get("last_starter_ts", 0.0))
        rem = int(max(0.0, 900.0 - (time.time() - last_s)))
        if rem > 0:
            return False, f"READY IN {rem // 60}M {rem % 60}S"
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
        self.rewarded_ready = False
        self.interstitial_ready = False
        self.reward_earned_flag = False
        self.ad_closed_flag = False
        self.matches_since_interstitial = 0
        self._rewarded_ad = None
        self._interstitial_ad = None

    def init(self):
        if self.initialized or not is_android():
            return
        try:
            from android.runnable import run_on_ui_thread
            from jnius import autoclass
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            MobileAds = autoclass("com.google.android.gms.ads.MobileAds")

            @run_on_ui_thread
            def _init_ui():
                try:
                    MobileAds.initialize(PythonActivity.mActivity)
                except Exception:
                    pass

            _init_ui()
            self.initialized = True
            self.preload_rewarded()
            self.preload_interstitial()
        except Exception:
            self.initialized = False

    def preload_rewarded(self):
        if not is_android():
            return
        try:
            from android.runnable import run_on_ui_thread
            from jnius import autoclass, PythonJavaClass, java_method
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            AdRequestBuilder = autoclass("com.google.android.gms.ads.AdRequest$Builder")
            RewardedAd = autoclass("com.google.android.gms.ads.rewarded.RewardedAd")
            mgr = self

            class _LoadCb(PythonJavaClass):
                __javabases__ = ["com/google/android/gms/ads/rewarded/RewardedAdLoadCallback"]
                __javacontext__ = "app"

                @java_method("(Lcom/google/android/gms/ads/rewarded/RewardedAd;)V")
                def onAdLoaded(self, ad):
                    mgr._rewarded_ad = ad
                    mgr.rewarded_ready = True

                @java_method("(Lcom/google/android/gms/ads/LoadAdError;)V")
                def onAdFailedToLoad(self, err):
                    mgr._rewarded_ad = None
                    mgr.rewarded_ready = False

            self._rew_cb = _LoadCb()

            @run_on_ui_thread
            def _load_ui():
                try:
                    req = AdRequestBuilder().build()
                    RewardedAd.load(PythonActivity.mActivity, REWARDED_AD_UNIT, req, self._rew_cb)
                except Exception:
                    pass

            _load_ui()
        except Exception:
            self.rewarded_ready = False

    def preload_interstitial(self):
        if not is_android():
            return
        try:
            from android.runnable import run_on_ui_thread
            from jnius import autoclass, PythonJavaClass, java_method
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            AdRequestBuilder = autoclass("com.google.android.gms.ads.AdRequest$Builder")
            InterstitialAd = autoclass("com.google.android.gms.ads.interstitial.InterstitialAd")
            mgr = self

            class _IntCb(PythonJavaClass):
                __javabases__ = ["com/google/android/gms/ads/interstitial/InterstitialAdLoadCallback"]
                __javacontext__ = "app"

                @java_method("(Lcom/google/android/gms/ads/interstitial/InterstitialAd;)V")
                def onAdLoaded(self, ad):
                    mgr._interstitial_ad = ad
                    mgr.interstitial_ready = True

                @java_method("(Lcom/google/android/gms/ads/LoadAdError;)V")
                def onAdFailedToLoad(self, err):
                    mgr._interstitial_ad = None
                    mgr.interstitial_ready = False

            self._int_cb = _IntCb()

            @run_on_ui_thread
            def _load_ui():
                try:
                    req = AdRequestBuilder().build()
                    InterstitialAd.load(PythonActivity.mActivity, INTERSTITIAL_AD_UNIT, req, self._int_cb)
                except Exception:
                    pass

            _load_ui()
        except Exception:
            self.interstitial_ready = False

    def show_rewarded(self, screen, canvas, viewport, clock, fonts, sfx, db, reward_desc, on_reward=None):
        self.reward_earned_flag = False
        self.ad_closed_flag = False
        used_native = False

        if is_android() and self._rewarded_ad is not None:
            try:
                from android.runnable import run_on_ui_thread
                from jnius import autoclass, PythonJavaClass, java_method
                PythonActivity = autoclass("org.kivy.android.PythonActivity")
                mgr = self

                class _EarnListener(PythonJavaClass):
                    __javabases__ = ["com/google/android/gms/ads/OnUserEarnedRewardListener"]
                    __javacontext__ = "app"

                    @java_method("(Lcom/google/android/gms/ads/rewarded/RewardItem;)V")
                    def onUserEarnedReward(self, item):
                        mgr.reward_earned_flag = True

                class _FsCb(PythonJavaClass):
                    __javabases__ = ["com/google/android/gms/ads/FullScreenContentCallback"]
                    __javacontext__ = "app"

                    @java_method("()V")
                    def onAdDismissedFullScreenContent(self):
                        mgr.ad_closed_flag = True

                    @java_method("(Lcom/google/android/gms/ads/AdError;)V")
                    def onAdFailedToShowFullScreenContent(self, err):
                        mgr.ad_closed_flag = True

                self._earn_l = _EarnListener()
                self._fs_cb = _FsCb()
                ad_obj = self._rewarded_ad
                self._rewarded_ad = None
                self.rewarded_ready = False

                @run_on_ui_thread
                def _show_ui():
                    try:
                        ad_obj.setFullScreenContentCallback(self._fs_cb)
                        ad_obj.show(PythonActivity.mActivity, self._earn_l)
                    except Exception:
                        mgr.ad_closed_flag = True

                _show_ui()
                used_native = True
            except Exception:
                used_native = False

        start_t = time.time()
        duration = 5.0
        snapshot = canvas.copy()
        cancel_r = pygame.Rect(WIDTH // 2 - 110, HEIGHT // 2 + 95, 220, 42)

        while True:
            elapsed = time.time() - start_t
            if used_native and (self.ad_closed_flag or elapsed > 45.0):
                break
            if not used_native and elapsed >= duration:
                self.reward_earned_flag = True
                break

            canvas.blit(snapshot, (0, 0))
            dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            dim.fill((4, 6, 14, 210))
            canvas.blit(dim, (0, 0))
            box = pygame.Rect(WIDTH // 2 - 270, HEIGHT // 2 - 140, 540, 290)
            pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
            pygame.draw.rect(canvas, GOLD, box, width=2, border_radius=16)

            t1 = fonts["h2"].render("SPONSORED TRANSMISSION", True, GOLD)
            t2 = fonts["hud"].render(reward_desc, True, CYAN)
            rem = max(0, int(math.ceil(duration - elapsed))) if not used_native else 0
            msg = "WATCH FULL AD TO CLAIM REWARD..." if used_native else f"COMPLETE BRIEFING IN {rem}S (DO NOT SKIP)"
            t3 = fonts["small"].render(msg, True, WHITE)
            canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 28))
            canvas.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 78))
            canvas.blit(t3, (box.centerx - t3.get_width() // 2, box.y + 128))

            pygame.draw.rect(canvas, (30, 18, 24), cancel_r, border_radius=8)
            pygame.draw.rect(canvas, RED, cancel_r, width=2, border_radius=8)
            ct = fonts["small"].render("SKIP (NO REWARD)", True, RED)
            canvas.blit(ct, (cancel_r.centerx - ct.get_width() // 2, cancel_r.centery - ct.get_height() // 2))

            viewport.present(screen, canvas)
            clicked = None
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    self.preload_rewarded()
                    return False
                if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                    clicked = viewport.screen_to_logical(*ev.pos)
                elif ev.type == pygame.FINGERUP:
                    clicked = viewport.norm_to_logical(ev.x, ev.y)
            if clicked and cancel_r.collidepoint(*clicked):
                self.preload_rewarded()
                return False
            clock.tick(60)

        self.preload_rewarded()
        if self.reward_earned_flag:
            if on_reward:
                on_reward()
            save_db(db)
            sfx.play("achievement")
            return True
        return False

    def maybe_show_interstitial(self, screen, canvas, viewport, clock, fonts, sfx, db):
        if db.get("vip_pass", False):
            return
        self.matches_since_interstitial += 1
        if self.matches_since_interstitial < 3:
            return
        self.matches_since_interstitial = 0
        if is_android() and self._interstitial_ad is not None:
            try:
                from android.runnable import run_on_ui_thread
                from jnius import autoclass
                PythonActivity = autoclass("org.kivy.android.PythonActivity")
                ad_obj = self._interstitial_ad
                self._interstitial_ad = None
                self.interstitial_ready = False

                @run_on_ui_thread
                def _show_int():
                    try:
                        ad_obj.show(PythonActivity.mActivity)
                    except Exception:
                        pass

                _show_int()
            except Exception:
                pass
        self.preload_interstitial()


_AD_MGR = AdMobManager()


def get_ad_manager():
    return _AD_MGR
