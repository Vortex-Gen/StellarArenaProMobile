import time
import pygame
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GOLD, GREEN, MAGENTA, WHITE, RED
from paths import is_android
from storage import save_db
from network_guard import get_ad_guard

ADMOB_APP_ID = "ca-app-pub-7293846721000268~9196581044"
REWARDED_AD_UNIT = "ca-app-pub-7293846721000268/4985873299"
INTERSTITIAL_AD_UNIT = "ca-app-pub-7293846721000268/1796603171"

STORE_BUNDLES = [
    {"id": "free_ad_pack", "title": "SPONSORED SUPPLY DROP", "desc": "Watch short ad for +150 Star Shards!", "cost_shards": 0, "cost_gems": 0, "ad_required": True, "shards": 150, "gems": 0, "color": CYAN},
    {"id": "starter_supply", "title": "STARTER SUPPLY CACHE", "desc": "+250 SHARDS + 5 NOVA CORES (15m CD)", "cost_shards": 0, "cost_gems": 0, "ad_required": False, "shards": 250, "gems": 5, "color": GREEN},
    {"id": "shard_vault", "title": "HYPER SHARD VAULT", "desc": "Convert 25 Nova Cores -> 1,500 Shards", "cost_shards": 0, "cost_gems": 25, "ad_required": False, "shards": 1500, "gems": 0, "color": GOLD},
    {"id": "vip_pass", "title": "GALACTIC VIP PASS", "desc": "Permanent No-Ads + 2X Shards & Pilot XP", "cost_shards": 0, "cost_gems": 90, "ad_required": False, "shards": 500, "gems": 0, "color": MAGENTA},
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
        self.matches_since_interstitial = 0
        self._bridge = None
        self._activity = None

    def init(self, settings=None):
        guard = get_ad_guard(settings)
        guard.refresh_async(force=True)
        if self.initialized or not is_android() or guard.should_block_real_ads():
            return
        try:
            from jnius import autoclass
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            self._activity = PythonActivity.mActivity
            self._bridge = autoclass("com.vortexgen.stellararena.AdMobBridge")
            self._bridge.init(self._activity)
            self.initialized = True
            self.preload_rewarded()
            self.preload_interstitial()
        except Exception:
            self.initialized = False

    def preload_rewarded(self):
        if get_ad_guard().should_block_real_ads():
            return
        if not self.initialized:
            self.init()
        if self.initialized and self._bridge:
            try:
                self._bridge.loadRewarded(self._activity, REWARDED_AD_UNIT)
            except Exception:
                pass

    def preload_interstitial(self):
        if get_ad_guard().should_block_real_ads():
            return
        if not self.initialized:
            self.init()
        if self.initialized and self._bridge:
            try:
                self._bridge.loadInterstitial(self._activity, INTERSTITIAL_AD_UNIT)
            except Exception:
                pass

    def show_rewarded(self, screen, canvas, viewport, clock, fonts, sfx, db, reward_desc, on_reward=None):
        guard = get_ad_guard()
        guard.refresh_async()
        safe_zone = guard.should_block_real_ads()

        if hasattr(sfx, "pause_all"):
            sfx.pause_all()
        else:
            pygame.mixer.pause()

        used_native = False
        earned = False
        if not safe_zone and is_android():
            if not self.initialized:
                self.init()
            if self.initialized and self._bridge:
                try:
                    if self._bridge.isRewardedReady():
                        used_native = bool(self._bridge.showRewarded(self._activity))
                except Exception:
                    used_native = False
            if not used_native:
                self.preload_rewarded()
                if hasattr(sfx, "resume_all"):
                    sfx.resume_all()
                else:
                    pygame.mixer.unpause()
                return False

        start_t = time.time()
        duration = 2.5 if safe_zone else 4.0
        snapshot = canvas.copy()
        cancel_r = pygame.Rect(WIDTH // 2 - 110, HEIGHT // 2 + 95, 220, 42)

        while True:
            elapsed = time.time() - start_t
            if used_native:
                try:
                    if self._bridge.isAdClosed() or elapsed > 60.0:
                        earned = bool(self._bridge.isRewardEarned())
                        break
                except Exception:
                    break
            elif elapsed >= duration:
                earned = True
                break

            canvas.blit(snapshot, (0, 0))
            dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            dim.fill((4, 6, 14, 210))
            canvas.blit(dim, (0, 0))
            box = pygame.Rect(WIDTH // 2 - 270, HEIGHT // 2 - 140, 540, 290)
            pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
            pygame.draw.rect(canvas, GOLD, box, width=2, border_radius=16)

            hdr_txt = "HOME WI-FI SAFE PASS" if safe_zone else "SPONSORED TRANSMISSION"
            t1 = fonts["h2"].render(hdr_txt, True, GOLD)
            t2 = fonts["hud"].render(reward_desc, True, CYAN)
            rem = max(0, int(duration - elapsed + 0.99)) if not used_native else 0
            msg = "WATCH FULL AD TO CLAIM REWARD..." if used_native else f"GRANTING SAFE REWARD IN {rem}S..."
            t3 = fonts["small"].render(msg, True, WHITE)
            canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 28))
            canvas.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 78))
            canvas.blit(t3, (box.centerx - t3.get_width() // 2, box.y + 128))

            pygame.draw.rect(canvas, (30, 18, 24), cancel_r, border_radius=8)
            pygame.draw.rect(canvas, RED, cancel_r, width=2, border_radius=8)
            ct = fonts["small"].render("CANCEL", True, RED)
            canvas.blit(ct, (cancel_r.centerx - ct.get_width() // 2, cancel_r.centery - ct.get_height() // 2))

            viewport.present(screen, canvas)
            clicked = None
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    if hasattr(sfx, "resume_all"):
                        sfx.resume_all()
                    else:
                        pygame.mixer.unpause()
                    return False
                if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                    clicked = viewport.screen_to_logical(*ev.pos)
                elif ev.type == pygame.FINGERUP:
                    clicked = viewport.norm_to_logical(ev.x, ev.y)
            if clicked and cancel_r.collidepoint(*clicked):
                if hasattr(sfx, "resume_all"):
                    sfx.resume_all()
                else:
                    pygame.mixer.unpause()
                return False
            clock.tick(60)

        if hasattr(sfx, "resume_all"):
            sfx.resume_all()
        else:
            pygame.mixer.unpause()
        if not safe_zone:
            self.preload_rewarded()
        if earned:
            db["ads_watched"] = db.get("ads_watched", 0) + 1
            if on_reward:
                on_reward()
            save_db(db)
            sfx.play("achievement")
            return True
        return False

    def maybe_show_interstitial(self, screen, canvas, viewport, clock, fonts, sfx, db):
        guard = get_ad_guard()
        guard.refresh_async()
        if db.get("vip_pass", False) or guard.should_block_real_ads():
            return
        self.matches_since_interstitial += 1
        if self.matches_since_interstitial < 3:
            return
        self.matches_since_interstitial = 0
        if not self.initialized:
            self.init()
        if self.initialized and self._bridge:
            try:
                self._bridge.showInterstitial(self._activity)
            except Exception:
                pass
        self.preload_interstitial()


_AD_MGR = AdMobManager()


def get_ad_manager():
    return _AD_MGR
