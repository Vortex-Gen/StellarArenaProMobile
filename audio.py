import array
import math
import random
import time
import pygame


class SoundBank:
    def __init__(self, volume=0.75, muted=False):
        self.enabled = False
        self.muted = muted
        self.volume = max(0.0, min(1.0, volume))
        self.sounds = {}
        self.last_played = {}
        self.sample_rate = 44100
        try:
            if not pygame.mixer.get_init():
                try:
                    pygame.mixer.init(44100, -16, 1, 1024)
                except Exception:
                    pygame.mixer.init(22050, -16, 1, 1024)
            init_cfg = pygame.mixer.get_init()
            if init_cfg:
                self.sample_rate = int(init_cfg[0])
            pygame.mixer.set_num_channels(16)
            self.enabled = True
            self.sounds["laser"] = self._synth_sweep(920, 260, 0.085, 0.16, "soft_sq")
            self.sounds["rapid"] = self._synth_sweep(1150, 460, 0.055, 0.12, "sine")
            self.sounds["heavy"] = self._synth_sweep(310, 82, 0.16, 0.24, "soft_saw")
            self.sounds["missile"] = self._synth_noise_sweep(240, 620, 0.18, 0.20)
            self.sounds["hit"] = self._synth_noise(0.075, 0.18, decay=5.5)
            self.sounds["shield"] = self._synth_sweep(540, 1180, 0.12, 0.16, "sine")
            self.sounds["explosion"] = self._synth_noise(0.36, 0.30, decay=3.0)
            self.sounds["powerup"] = self._synth_arpeggio([523, 659, 784, 1046], 0.05, 0.18)
            self.sounds["ability"] = self._synth_sweep(280, 1320, 0.20, 0.22, "soft_saw")
            self.sounds["warp"] = self._synth_sweep(880, 320, 0.15, 0.18, "sine")
            self.sounds["click"] = self._synth_sweep(720, 940, 0.035, 0.13, "sine")
            self.sounds["win"] = self._synth_arpeggio([440, 554, 659, 880], 0.10, 0.22)
            self.sounds["boss"] = self._synth_arpeggio([180, 145, 110], 0.14, 0.26)
            self.sounds["achievement"] = self._synth_arpeggio([587, 740, 880, 1175], 0.065, 0.22)
            self.sounds["upgrade"] = self._synth_arpeggio([440, 660, 880, 1100], 0.045, 0.20)
            self.sounds["nuke"] = self._synth_noise_sweep(180, 45, 0.45, 0.32)
            self.sounds["error"] = self._synth_sweep(260, 140, 0.10, 0.16, "soft_sq")
            self.set_volume(self.volume)
        except Exception:
            self.enabled = False

    def _make_sound(self, samples):
        buf = array.array("h", samples).tobytes()
        return pygame.mixer.Sound(buffer=buf)

    def _synth_sweep(self, f0, f1, dur, vol, wave="sine"):
        sr = self.sample_rate
        n = int(sr * dur)
        samples = []
        phase = 0.0
        low = 0.0
        for i in range(n):
            t = i / max(1, n)
            freq = f0 + (f1 - f0) * t
            phase += 2.0 * math.pi * freq / sr
            if wave == "soft_sq":
                raw = math.tanh(2.2 * math.sin(phase))
            elif wave == "soft_saw":
                raw = 2.0 * ((phase / (2.0 * math.pi)) % 1.0) - 1.0
                low = low * 0.55 + raw * 0.45
                raw = low
            else:
                raw = math.sin(phase)
            env = min(1.0, t * 18.0) * ((1.0 - t) ** 1.5)
            samples.append(int(max(-32767, min(32767, raw * env * vol * 32767))))
        return self._make_sound(samples)

    def _synth_noise(self, dur, vol, decay=3.2):
        sr = self.sample_rate
        n = int(sr * dur)
        samples = []
        low = 0.0
        for i in range(n):
            t = i / max(1, n)
            raw = random.uniform(-1.0, 1.0)
            low = low * 0.68 + raw * 0.32
            env = math.exp(-decay * t) * (1.0 - t)
            samples.append(int(max(-32767, min(32767, low * env * vol * 32767))))
        return self._make_sound(samples)

    def _synth_noise_sweep(self, f0, f1, dur, vol):
        sr = self.sample_rate
        n = int(sr * dur)
        samples = []
        phase = 0.0
        for i in range(n):
            t = i / max(1, n)
            freq = f0 + (f1 - f0) * t
            phase += 2.0 * math.pi * freq / sr
            val = math.sin(phase) * 0.6 + random.uniform(-0.4, 0.4)
            env = min(1.0, t * 10.0) * (1.0 - t)
            samples.append(int(max(-32767, min(32767, val * env * vol * 32767))))
        return self._make_sound(samples)

    def _synth_arpeggio(self, freqs, note_dur, vol):
        sr = self.sample_rate
        samples = []
        for f in freqs:
            n = int(sr * note_dur)
            for i in range(n):
                t = i / max(1, n)
                env = math.sin(math.pi * min(1.0, t * 5.0)) * (1.0 - t * 0.55)
                val = math.sin(2.0 * math.pi * f * (i / sr))
                samples.append(int(max(-32767, min(32767, val * env * vol * 32767))))
        return self._make_sound(samples)

    def set_volume(self, vol):
        self.volume = max(0.0, min(1.0, vol))
        if self.enabled:
            for snd in self.sounds.values():
                snd.set_volume(self.volume)

    def pause_all(self):
        if self.enabled:
            try:
                pygame.mixer.pause()
            except Exception:
                pass

    def resume_all(self):
        if self.enabled:
            try:
                pygame.mixer.unpause()
            except Exception:
                pass

    def play(self, name, min_gap=0.035):
        if not self.enabled or self.muted or name not in self.sounds:
            return
        now = time.monotonic()
        if now - self.last_played.get(name, 0.0) < min_gap:
            return
        self.last_played[name] = now
        try:
            self.sounds[name].play()
        except Exception:
            pass
