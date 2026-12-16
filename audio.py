import array
import math
import random
import time
import pygame


class SoundBank:
    def __init__(self, volume=0.75, bgm_volume=0.45, muted=False):
        self.enabled = False
        self.muted = muted
        self.volume = max(0.0, min(1.0, volume))
        self.bgm_volume = max(0.0, min(1.0, bgm_volume))
        self.sounds = {}
        self.bgm_tracks = {}
        self.current_bgm = None
        self.bgm_channel = None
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
            pygame.mixer.set_reserved(1)
            self.bgm_channel = pygame.mixer.Channel(0)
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

            self.bgm_tracks["menu"] = self._synth_bgm_loop(
                bass_seq=[110.0, 110.0, 87.31, 98.0],
                arp_seq=[220.0, 261.63, 329.63, 392.0, 329.63, 261.63, 196.0, 246.94],
                step_dur=0.22,
                vol=0.22,
            )
            self.bgm_tracks["battle"] = self._synth_bgm_loop(
                bass_seq=[82.41, 82.41, 98.0, 110.0, 82.41, 82.41, 123.47, 98.0],
                arp_seq=[329.63, 392.0, 493.88, 659.25, 493.88, 392.0, 329.63, 293.66],
                step_dur=0.14,
                vol=0.24,
            )
            self.bgm_tracks["boss"] = self._synth_bgm_loop(
                bass_seq=[65.41, 65.41, 73.42, 65.41, 87.31, 82.41, 73.42, 61.74],
                arp_seq=[261.63, 311.13, 392.0, 523.25, 466.16, 392.0, 311.13, 246.94],
                step_dur=0.125,
                vol=0.26,
            )

            self.set_volume(self.volume)
            self.set_bgm_volume(self.bgm_volume)
        except Exception:
            self.enabled = False

    def _make_sound(self, samples):
        buf = array.array("h", samples).tobytes()
        return pygame.mixer.Sound(buffer=buf)

    def _synth_bgm_loop(self, bass_seq, arp_seq, step_dur, vol):
        sr = self.sample_rate
        dup = 2 if sr >= 44100 else 1
        eff_sr = sr // dup
        total_steps = len(arp_seq) * 2
        samples = []
        b_phase = 0.0
        a_phase = 0.0
        for st in range(total_steps):
            b_freq = bass_seq[(st // 2) % len(bass_seq)]
            a_freq = arp_seq[st % len(arp_seq)]
            n = int(eff_sr * step_dur)
            for i in range(n):
                t = i / max(1, n)
                b_phase += 2.0 * math.pi * b_freq / eff_sr
                a_phase += 2.0 * math.pi * a_freq / eff_sr
                bass_w = math.tanh(1.8 * math.sin(b_phase)) * (1.0 - t * 0.35)
                arp_w = math.sin(a_phase) * math.exp(-3.2 * t)
                mix = (bass_w * 0.58 + arp_w * 0.42) * vol
                val = int(max(-32767, min(32767, mix * 32767)))
                if dup == 2:
                    samples.append(val)
                    samples.append(val)
                else:
                    samples.append(val)
        return self._make_sound(samples)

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

    def set_bgm_volume(self, vol):
        self.bgm_volume = max(0.0, min(1.0, vol))
        if self.enabled and self.bgm_channel:
            self.bgm_channel.set_volume(0.0 if self.muted else self.bgm_volume)
            if self.bgm_volume <= 0.01:
                self.bgm_channel.stop()
                self.current_bgm = None

    def set_muted(self, muted):
        self.muted = bool(muted)
        if self.enabled and self.bgm_channel:
            self.bgm_channel.set_volume(0.0 if self.muted else self.bgm_volume)

    def play_bgm(self, track_name="menu"):
        if not self.enabled or not self.bgm_channel or track_name not in self.bgm_tracks:
            return
        if self.bgm_volume <= 0.01:
            return
        if self.current_bgm == track_name and self.bgm_channel.get_busy():
            return
        try:
            self.current_bgm = track_name
            self.bgm_channel.set_volume(0.0 if self.muted else self.bgm_volume)
            self.bgm_channel.play(self.bgm_tracks[track_name], loops=-1)
        except Exception:
            pass

    def stop_bgm(self):
        self.current_bgm = None
        if self.enabled and self.bgm_channel:
            try:
                self.bgm_channel.stop()
            except Exception:
                pass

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
                if self.bgm_channel:
                    self.bgm_channel.set_volume(0.0 if self.muted else self.bgm_volume)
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
