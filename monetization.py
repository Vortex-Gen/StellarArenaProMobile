import math
import time
import pygame
from config import (
    WIDTH, HEIGHT, PANEL_BG, CYAN, YELLOW, GREEN,
    MAGENTA, WHITE, GRAY, GOLD, RED,
)
from paths import is_android
from storage import save_db

ADMOB_APP_ID = "ca-app-pub-3940256099942544~3347511713"
ADMOB_REWARDED_ID = "ca-app-pub-3940256099942544/5224354917"
ADMOB_INTERSTITIAL_ID = "ca-app-pub-3940256099942544/1033173712"

STORE_BUNDLES = [
    {"id": "starter_boost", "title": "STARTER SUPPLY", "desc": "+400 SHARDS + 15 NOVA CORES", "cost_shards": 0, "cost_gems": 0, "ad_required": True, "shards": 120, "gems": 3, "color": GREEN},
    {"id": "core_pack_s", "title": "NOVA CONVERTER", "desc": "CONVERT 600 SHARDS -> 25 CORES", "cost_shards": 600, "cost_gems": 0, "ad_required": False, "shards": 0, "gems": 25, "color": CYAN},
    {"id": "shard_vault", "title": "SHARD OVERLOAD", "desc": "CONVERT 20 CORES -> 900 SHARDS", "cost_shards": 0, "cost_gems": 20, "ad_required": False, "shards": 900, "gems": 0, "color": YELLOW},
    {"id": "vip_pass", "title": "ELITE VIP PASS", "desc": "NO POPUP ADS + 2X SHARDS & XP", "cost_shards": 0, "cost_gems": 120, "ad_required": False, "shards": 300, "gems": 0, "color": GOLD},
]

FREE_CRATE_COOLDOWN = 1800


def can_claim_free_crate(db):
    last_ts = float(db.get("free_crate_ts", 0))
    now = time.time()
    rem = int(FREE_CRATE_COOLDOWN - (now - last_ts))
    if rem <= 0:
        return True, 0
    return False, rem


def mark_free_crate_claimed(db):
    db["free_crate_ts"] = time.time()
    save_db(db)


def purchase_store_bundle(db, bundle_id):
    bundle = next((b for b in STORE_BUNDLES if b["id"] == bundle_id), None)
    if not bundle:
        return False, "INVALID PACK"
    if bundle_id == "vip_pass" and db.get("vip_pass", False):
        return False, "VIP PASS ALREADY ACTIVE"
    if bundle["cost_shards"] > 0:
        if db.get("shards", 0) < bundle["cost_shards"]:
            return False, f"NEED {bundle['cost_shards']} SHARDS"
        db["shards"] -= bundle["cost_shards"]
    if bundle["cost_gems"] > 0:
        if db.get("gems", 0) < bundle["cost_gems"]:
            return False, f"NEED {bundle['cost_gems']} NOVA CORES"
        db["gems"] -= bundle["cost_gems"]
    if bundle_id == "vip_pass":
        db["vip_pass"] = True
    db["shards"] = db.get("shards", 0) + bundle.get("shards", 0)
    db["gems"] = db.get("gems", 0) + bundle.get("gems", 0)
    save_db(db)
    return True, f"ACTIVATED: {bundle['title']}!"


class AdManager:
    def __init__(self):
        self.sdk_ready = False
        self.rewarded_ad = None
        self.interstitial_ad = None
        self.reward_earned_flag = False
        self.ad_closed_flag = False
        self.matches_since_interstitial = 0
        self.last_interstitial_ts = 0.0
        self._callbacks = []

    def init(self):
        if not is_android():
            return
        try:
            from jnius import autoclass
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            MobileAds = autoclass("com.google.android.gms.ads.MobileAds")
            MobileAds.initialize(PythonActivity.mActivity)
            self.sdk_ready = True
            self.preload_rewarded()
            self.preload_interstitial()
        except Exception:
            self.sdk_ready = False

    def preload_rewarded(self):
        if not self.sdk_ready or not is_android():
            return
        try:
            from jnius import autoclass, PythonJavaClass, java_method
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            AdRequestBuilder = autoclass("com.google.android.gms.ads.AdRequest$Builder")
            RewardedAd = autoclass("com.google.android.gms.ads.rewarded.RewardedAd")
            mgr = self

            class _LoadCb(PythonJavaClass):
                __javainterfaces__ = ["com/google/android/gms/ads/rewarded/RewardedAdLoadCallback"]
                __javacontext__ = "app"

                @java_method("(Lcom/google/android/gms/ads/rewarded/RewardedAd;)V")
                def onAdLoaded(self, ad):
                    mgr.rewarded_ad = ad

                @java_method("(Lcom/google/android/gms/ads/LoadAdError;)V")
                def onAdFailedToLoad(self, err):
                    mgr.rewarded_ad = None

            cb = _LoadCb()
            self._callbacks.append(cb)
            req = AdRequestBuilder().build()
            RewardedAd.load(PythonActivity.mActivity, ADMOB_REWARDED_ID, req, cb)
        except Exception:
            self.rewarded_ad = None

    def preload_interstitial(self):
        if not self.sdk_ready or not is_android():
            return
        try:
            from jnius import autoclass, PythonJavaClass, java_method
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            AdRequestBuilder = autoclass("com.google.android.gms.ads.AdRequest$Builder")
            InterstitialAd = autoclass("com.google.android.gms.ads.interstitial.InterstitialAd")
            mgr = self

            class _InterCb(PythonJavaClass):
                __javainterfaces__ = ["com/google/android/gms/ads/interstitial/InterstitialAdLoadCallback"]
                __javacontext__ = "app"

                @java_method("(Lcom/google/android/gms/ads/interstitial/InterstitialAd;)V")
                def onAdLoaded(self, ad):
                    mgr.interstitial_ad = ad

                @java_method("(Lcom/google/android/gms/ads/LoadAdError;)V")
                def onAdFailedToLoad(self, err):
                    mgr.interstitial_ad = None

            cb = _InterCb()
            self._callbacks.append(cb)
            req = AdRequestBuilder().build()
            InterstitialAd.load(PythonActivity.mActivity, ADMOB_INTERSTITIAL_ID, req, cb)
        except Exception:
            self.interstitial_ad = None

    def _trigger_native_rewarded(self):
        if not self.sdk_ready or self.rewarded_ad is None:
            return False
        try:
            from jnius import autoclass, PythonJavaClass, java_method
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            mgr = self

            class _RewardListener(PythonJavaClass):
                __javainterfaces__ = ["com/google/android/gms/ads/OnUserEarnedRewardListener"]
                __javacontext__ = "app"

                @java_method("(Lcom/google/android/gms/ads/rewarded/RewardItem;)V")
                def onUserEarnedReward(self, item):
                    mgr.reward_earned_flag = True

            listener = _RewardListener()
            self._callbacks.append(listener)
            ad_obj = self.rewarded_ad
            self.rewarded_ad = None
            ad_obj.show(PythonActivity.mActivity, listener)
            self.preload_rewarded()
            return True
        except Exception:
            self.rewarded_ad = None
            return False

    def show_rewarded(self, screen, canvas, viewport, clock, fonts, sfx, db, reward_label, on_reward=None):
        self.reward_earned_flag = False
        native_started = self._trigger_native_rewarded()
        sfx.pause_all()
        total_frames = 180 if native_started else 240
        frame = 0
        box = pygame.Rect(WIDTH // 2 - 270, HEIGHT // 2 - 150, 540, 300)
        skip_rect = pygame.Rect(box.centerx - 110, box.bottom - 58, 220, 42)
        snapshot = canvas.copy()

        while frame < total_frames:
            frame += 1
            canvas.blit(snapshot, (0, 0))
            dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            dim.fill((4, 6, 14, 210))
            canvas.blit(dim, (0, 0))

            pygame.draw.rect(canvas, PANEL_BG, box, border_radius=14)
            pygame.draw.rect(canvas, GOLD, box, width=2, border_radius=14)

            t1 = fonts["h1"].render("SPONSORED TRANSMISSION", True, GOLD)
            t2 = fonts["h2"].render(reward_label, True, CYAN)
            sec_left = max(1, (total_frames - frame + 59) // 60)
            t3 = fonts["hud"].render(f"VERIFYING REWARD IN {sec_left}s...", True, WHITE)
            canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 24))
            canvas.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 78))
            canvas.blit(t3, (box.centerx - t3.get_width() // 2, box.y + 124))

            bar_w = 420
            bx = box.centerx - bar_w // 2
            by = box.y + 168
            pygame.draw.rect(canvas, (22, 28, 48), (bx, by, bar_w, 16), border_radius=6)
            fill_w = max(4, int(bar_w * (frame / float(total_frames))))
            pygame.draw.rect(canvas, GREEN, (bx, by, fill_w, 16), border_radius=6)

            pygame.draw.rect(canvas, (35, 20, 30), skip_rect, border_radius=8)
            pygame.draw.rect(canvas, GRAY, skip_rect, width=1, border_radius=8)
            st = fonts["small"].render("CANCEL", True, GRAY)
            canvas.blit(st, (skip_rect.centerx - st.get_width() // 2, skip_rect.centery - st.get_height() // 2))

            viewport.present(screen, canvas)
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    sfx.resume_all()
                    return False
                if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                    lx, ly = viewport.screen_to_logical(*ev.pos)
                    if skip_rect.collidepoint(lx, ly):
                        sfx.resume_all()
                        return False
                elif ev.type == pygame.FINGERUP:
                    lx, ly = viewport.norm_to_logical(ev.x, ev.y)
                    if skip_rect.collidepoint(lx, ly):
                        sfx.resume_all()
                        return False
            clock.tick(60)

        sfx.resume_all()
        db["ads_watched"] = db.get("ads_watched", 0) + 1
        save_db(db)
        if on_reward:
            on_reward()
        sfx.play("achievement")
        return True

    def maybe_show_interstitial(self, screen, canvas, viewport, clock, fonts, sfx, db):
        if db.get("vip_pass", False):
            return
        self.matches_since_interstitial += 1
        now = time.time()
        if self.matches_since_interstitial < 3 or (now - self.last_interstitial_ts) < 120:
            return
        self.matches_since_interstitial = 0
        self.last_interstitial_ts = now
        if self.sdk_ready and self.interstitial_ad is not None:
            try:
                from jnius import autoclass
                PythonActivity = autoclass("org.kivy.android.PythonActivity")
                ad_obj = self.interstitial_ad
                self.interstitial_ad = None
                ad_obj.show(PythonActivity.mActivity)
                self.preload_interstitial()
                return
            except Exception:
                self.interstitial_ad = None


_AD_MGR = AdManager()


def get_ad_manager():
    return _AD_MGR
