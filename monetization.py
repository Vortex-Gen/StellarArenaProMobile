import time
import pygame
from config import WIDTH, HEIGHT, PANEL_BG, CYAN, GOLD, GREEN, MAGENTA, WHITE, RED
from paths import is_android
from storage import save_db
from lifecycle import handle_common_event, pause_audio, resume_audio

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
        self.last_status = "IDLE"
        self._bridge = None
        self._activity = None

    def init(self, settings=None):
        npa = bool(settings and settings.get("ad_consent") == "non_personalized")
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
            self._activity = autoclass("org.kivy.android.PythonActivity").mActivity
            self._bridge = autoclass("com.vortexgen.stellararena.AdMobBridge")
            self._bridge.init(self._activity, npa)
            self.initialized = True
            self.preload_rewarded()
            self.preload_interstitial()
        except Exception:
            self.initialized = False

    def apply_consent(self, settings):
        if self._bridge:
            try:
                self._bridge.setNonPersonalized(settings.get("ad_consent") == "non_personalized")
            except Exception:
                pass

    def preload_rewarded(self):
        if self.initialized and self._bridge:
            try:
                self._bridge.loadRewarded(self._activity, REWARDED_AD_UNIT)
            except Exception:
                pass

    def preload_interstitial(self):
        if self.initialized and self._bridge:
            try:
                self._bridge.loadInterstitial(self._activity, INTERSTITIAL_AD_UNIT)
            except Exception:
                pass

    def _draw_ad_dialog(self, canvas, fonts, snapshot, title, desc, sub, btn_txt, btn_col):
        canvas.blit(snapshot, (0, 0))
        dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        dim.fill((4, 6, 14, 212))
        canvas.blit(dim, (0, 0))
        box = pygame.Rect(WIDTH // 2 - 280, HEIGHT // 2 - 140, 560, 290)
        pygame.draw.rect(canvas, PANEL_BG, box, border_radius=16)
        pygame.draw.rect(canvas, GOLD, box, width=2, border_radius=16)
        t1 = fonts["h2"].render(title, True, GOLD)
        t2 = fonts["hud"].render(desc, True, CYAN)
        t3 = fonts["small"].render(sub, True, WHITE)
        canvas.blit(t1, (box.centerx - t1.get_width() // 2, box.y + 30))
        canvas.blit(t2, (box.centerx - t2.get_width() // 2, box.y + 82))
        canvas.blit(t3, (box.centerx - t3.get_width() // 2, box.y + 132))
        br = pygame.Rect(WIDTH // 2 - 120, HEIGHT // 2 + 92, 240, 44)
        pygame.draw.rect(canvas, (22, 24, 34), br, border_radius=8)
        pygame.draw.rect(canvas, btn_col, br, width=2, border_radius=8)
        bt = fonts["small"].render(btn_txt, True, btn_col)
        canvas.blit(bt, (br.centerx - bt.get_width() // 2, br.centery - bt.get_height() // 2))
        return br

    def _wait_notice(self, screen, canvas, viewport, clock, fonts, sfx, snapshot, title, desc, sub):
        t0 = time.time()
        while time.time() - t0 < 8.0:
            br = self._draw_ad_dialog(canvas, fonts, snapshot, title, desc, sub, "OK", CYAN)
            viewport.present(screen, canvas)
            clicked = None
            for ev in pygame.event.get():
                if handle_common_event(ev, sfx, viewport):
                    return
                if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                    clicked = viewport.screen_to_logical(*ev.pos)
                elif ev.type == pygame.FINGERUP:
                    clicked = viewport.norm_to_logical(ev.x, ev.y)
            if clicked and br.collidepoint(*clicked):
                return
            clock.tick(60)

    def show_rewarded(self, screen, canvas, viewport, clock, fonts, sfx, db, reward_desc, on_reward=None):
        snapshot = canvas.copy()
        pause_audio(sfx)
        used_native = False
        earned = False

        if is_android():
            if not self.initialized:
                self.init()
            self.preload_rewarded()
            wait_t0 = time.time()
            while self.initialized and self._bridge and time.time() - wait_t0 < 3.5:
                try:
                    if self._bridge.isRewardedReady():
                        used_native = bool(self._bridge.showRewarded(self._activity))
                        break
                except Exception:
                    break
                br = self._draw_ad_dialog(canvas, fonts, snapshot, "LOADING SPONSORED AD", reward_desc, "PLEASE WAIT...", "CANCEL", RED)
                viewport.present(screen, canvas)
                clicked = None
                for ev in pygame.event.get():
                    if handle_common_event(ev, sfx, viewport):
                        resume_audio(sfx)
                        self.last_status = "QUIT"
                        return False
                    if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                        clicked = viewport.screen_to_logical(*ev.pos)
                    elif ev.type == pygame.FINGERUP:
                        clicked = viewport.norm_to_logical(ev.x, ev.y)
                if clicked and br.collidepoint(*clicked):
                    resume_audio(sfx)
                    self.last_status = "CANCELLED"
                    return False
                clock.tick(60)

            if not used_native:
                self.last_status = "UNAVAILABLE"
                self._wait_notice(screen, canvas, viewport, clock, fonts, sfx, snapshot, "AD UNAVAILABLE", reward_desc, "NO AD LOADED. CHECK INTERNET & RETRY.")
                resume_audio(sfx)
                return False

        start_t = time.time()
        duration = 3.0
        while True:
            elapsed = time.time() - start_t
            if used_native:
                try:
                    if self._bridge.isRewardedClosed() or elapsed > 60.0:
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
            elif elapsed >= duration:
                earned = True
                break
            rem = max(0, int(duration - elapsed + 0.99)) if not used_native else 0
            msg = "WATCH FULL AD TO CLAIM REWARD..." if used_native else f"DESKTOP AD PREVIEW: {rem}S..."
            br = self._draw_ad_dialog(canvas, fonts, snapshot, "SPONSORED TRANSMISSION", reward_desc, msg, "SKIP (NO REWARD)", RED)
            viewport.present(screen, canvas)
            clicked = None
            for ev in pygame.event.get():
                if handle_common_event(ev, sfx, viewport):
                    resume_audio(sfx)
                    self.preload_rewarded()
                    self.last_status = "QUIT"
                    return False
                if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and not getattr(ev, "touch", False):
                    clicked = viewport.screen_to_logical(*ev.pos)
                elif ev.type == pygame.FINGERUP:
                    clicked = viewport.norm_to_logical(ev.x, ev.y)
            if clicked and br.collidepoint(*clicked):
                resume_audio(sfx)
                self.preload_rewarded()
                self.last_status = "CANCELLED"
                return False
            clock.tick(60)

        resume_audio(sfx)
        self.preload_rewarded()
        if earned:
            db["ads_watched"] = db.get("ads_watched", 0) + 1
            if on_reward:
                on_reward()
            save_db(db)
            sfx.play("achievement")
            self.last_status = "REWARDED"
            return True
        self.last_status = "CANCELLED"
        return False

    def maybe_show_interstitial(self, screen, canvas, viewport, clock, fonts, sfx, db):
        if db.get("vip_pass", False):
            return
        self.matches_since_interstitial += 1
        if self.matches_since_interstitial < 3:
            return
        self.matches_since_interstitial = 0
        if not is_android():
            return
        if not self.initialized:
            self.init()
        shown = False
        if self.initialized and self._bridge:
            try:
                if self._bridge.isInterstitialReady():
                    pause_audio(sfx)
                    shown = bool(self._bridge.showInterstitial(self._activity))
            except Exception:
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
                    handle_common_event(ev, sfx, viewport)
                clock.tick(30)
            resume_audio(sfx)
        self.preload_interstitial()


_AD_MGR = AdMobManager()


def get_ad_manager():
    return _AD_MGR
