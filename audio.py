import time
import pygame
from paths import resolve_asset

SFX_KEYS = (
    "laser", "rapid", "heavy", "beam", "chain", "flak", "missile",
    "hit", "hitmarker", "crit", "shield", "shield_break", "explosion", "nuke",
    "ability", "ult_ready", "ult", "revive", "warp", "coin", "powerup",
    "upgrade", "achievement", "win", "boss", "click", "error",
)
BGM_KEYS = ("menu", "battle", "boss")


class SoundBank:
    def __init__(self, volume=0.75, bgm_volume=0.45, muted=False):
        self.enabled = False
        self.muted = bool(muted)
        self.volume = max(0.0, min(1.0, float(volume)))
        self.bgm_volume = max(0.0, min(1.0, float(bgm_volume)))
        self.sounds = {}
        self.bgm_paths = {}
        self.current_bgm = None
        self.last_played = {}
        try:
            if not pygame.mixer.get_init():
                try:
                    pygame.mixer.init(22050, -16, 1, 512)
                except Exception:
                    pygame.mixer.init(44100, -16, 1, 1024)
            pygame.mixer.set_num_channels(16)
            self.enabled = True
            for k in SFX_KEYS:
                p = resolve_asset("audio", f"sfx_{k}.ogg") or resolve_asset("audio", f"sfx_{k}.wav")
                if p:
                    try:
                        self.sounds[k] = pygame.mixer.Sound(p)
                    except Exception:
                        pass
            for bk in BGM_KEYS:
                p = resolve_asset("audio", f"bgm_{bk}.ogg") or resolve_asset("audio", f"bgm_{bk}.wav")
                if p:
                    self.bgm_paths[bk] = p
            self.set_volume(self.volume)
            self.set_bgm_volume(self.bgm_volume)
        except Exception:
            self.enabled = False

    def set_volume(self, vol):
        self.volume = max(0.0, min(1.0, float(vol)))
        if self.enabled:
            v = 0.0 if self.muted else self.volume
            for snd in self.sounds.values():
                snd.set_volume(v)

    def set_bgm_volume(self, vol):
        self.bgm_volume = max(0.0, min(1.0, float(vol)))
        if self.enabled:
            try:
                pygame.mixer.music.set_volume(0.0 if self.muted else self.bgm_volume)
                if self.bgm_volume <= 0.01:
                    pygame.mixer.music.stop()
                    self.current_bgm = None
            except Exception:
                pass

    def set_muted(self, muted):
        self.muted = bool(muted)
        self.set_volume(self.volume)
        if self.enabled:
            try:
                pygame.mixer.music.set_volume(0.0 if self.muted else self.bgm_volume)
            except Exception:
                pass

    def play_bgm(self, track_name="menu"):
        if not self.enabled or self.bgm_volume <= 0.01:
            return
        path = self.bgm_paths.get(track_name)
        if not path:
            return
        try:
            if self.current_bgm == track_name and pygame.mixer.music.get_busy():
                return
            pygame.mixer.music.load(path)
            pygame.mixer.music.set_volume(0.0 if self.muted else self.bgm_volume)
            pygame.mixer.music.play(-1)
            self.current_bgm = track_name
        except Exception:
            pass

    def stop_bgm(self):
        self.current_bgm = None
        if self.enabled:
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass

    def pause_all(self):
        if self.enabled:
            try:
                pygame.mixer.pause()
                pygame.mixer.music.pause()
            except Exception:
                pass

    def resume_all(self):
        if self.enabled:
            try:
                pygame.mixer.unpause()
                pygame.mixer.music.unpause()
                pygame.mixer.music.set_volume(0.0 if self.muted else self.bgm_volume)
            except Exception:
                pass

    def play(self, name, min_gap=0.032):
        if not self.enabled or self.muted:
            return
        snd = self.sounds.get(name)
        if snd is None:
            return
        now = time.monotonic()
        if now - self.last_played.get(name, 0.0) < min_gap:
            return
        self.last_played[name] = now
        try:
            snd.play()
        except Exception:
            pass
