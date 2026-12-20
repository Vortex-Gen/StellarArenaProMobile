import array
import math
import random
import threading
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
        self._bgm_raw = {}
        self.current_bgm = None
        self.bgm_channel = None
        self.last_played = {}
        self.sample_rate = 44100
        try:
            if not pygame.mixer.get_init():
                try: pygame.mixer.init(44100, -16, 1, 1024)
                except Exception: pygame.mixer.init(22050, -16, 1, 1024)
            init_cfg = pygame.mixer.get_init()
            if init_cfg: self.sample_rate = int(init_cfg[0])
            pygame.mixer.set_num_channels(16)
            pygame.mixer.set_reserved(1)
            self.bgm_channel = pygame.mixer.Channel(0)
            self.enabled = True

            self.sounds["laser"] = self._synth_sweep(920, 260, 0.08, 0.16, "soft_sq")
            self.sounds["rapid"] = self._synth_sweep(1150, 460, 0.05, 0.12, "sine")
            self.sounds["heavy"] = self._synth_sweep(310, 82, 0.15, 0.24, "soft_saw")
            self.sounds["missile"] = self._synth_noise_sweep(240, 620, 0.17, 0.20)
            self.sounds["hit"] = self._synth_noise(0.07, 0.17, decay=5.5)
            self.sounds["hitmarker"] = self._synth_sweep(1680, 1120, 0.028, 0.14, "sine")
            self.sounds["coin"] = self._synth_arpeggio([988, 1318], 0.035, 0.16)
            self.sounds["shield"] = self._synth_sweep(540, 1180, 0.11, 0.16, "sine")
            self.sounds["explosion"] = self._synth_noise(0.34, 0.28, decay=3.0)
            self.sounds["powerup"] = self._synth_arpeggio([523, 659, 784, 1046], 0.045, 0.18)
            self.sounds["ability"] = self._synth_sweep(280, 1320, 0.18, 0.22, "soft_saw")
            self.sounds["ult"] = self._synth_arpeggio([330, 440, 660, 990, 1320], 0.05, 0.24)
            self.sounds["revive"] = self._synth_arpeggio([440, 587, 784, 1175], 0.06, 0.22)
            self.sounds["warp"] = self._synth_sweep(880, 320, 0.14, 0.18, "sine")
            self.sounds["click"] = self._synth_sweep(760, 1020, 0.03, 0.13, "sine")
            self.sounds["win"] = self._synth_arpeggio([440, 554, 659, 880], 0.09, 0.22)
            self.sounds["boss"] = self._synth_arpeggio([180, 145, 110], 0.13, 0.26)
            self.sounds["achievement"] = self._synth_arpeggio([587, 740, 880, 1175], 0.06, 0.22)
            self.sounds["upgrade"] = self._synth_arpeggio([440, 660, 880, 1100], 0.045, 0.20)
            self.sounds["nuke"] = self._synth_noise_sweep(180, 45, 0.42, 0.30)
            self.sounds["error"] = self._synth_sweep(260, 140, 0.09, 0.16, "soft_sq")

            self.bgm_specs = {
                "menu": ([110.0, 110.0, 87.31, 98.0], [220.0, 261.63, 329.63, 392.0, 329.63, 261.63, 196.0, 246.94], 0.22, 0.22),
                "battle": ([82.41, 82.41, 98.0, 110.0, 82.41, 82.41, 123.47, 98.0], [329.63, 392.0, 493.88, 659.25, 493.88, 392.0, 329.63, 293.66], 0.14, 0.24),
                "boss": ([65.41, 65.41, 73.42, 65.41, 87.31, 82.41, 73.42, 61.74], [261.63, 311.13, 392.0, 523.25, 466.16, 392.0, 311.13, 246.94], 0.125, 0.26),
            }
            self.bgm_tracks["menu"] = pygame.mixer.Sound(buffer=self._synth_bgm_bytes(*self.bgm_specs["menu"]))
            threading.Thread(target=self._prebake_bgms, daemon=True).start()
            self.set_volume(self.volume); self.set_bgm_volume(self.bgm_volume)
        except Exception:
            self.enabled = False

    def _prebake_bgms(self):
        for k in ("battle", "boss"):
            if k not in self.bgm_tracks and k in self.bgm_specs:
                try: self._bgm_raw[k] = self._synth_bgm_bytes(*self.bgm_specs[k])
                except Exception: pass

    def _make_sound(self, samples):
        return pygame.mixer.Sound(buffer=array.array("h", samples).tobytes())

    def _synth_bgm_bytes(self, bass_seq, arp_seq, step_dur, vol):
        sr = self.sample_rate
        dup = 6 if sr >= 44100 else (3 if sr >= 22050 else 1)
        eff_sr, samples, bp, ap = max(4000, sr // dup), [], 0.0, 0.0
        for st in range(len(arp_seq) * 2):
            bf, af, n = bass_seq[(st // 2) % len(bass_seq)], arp_seq[st % len(arp_seq)], int(eff_sr * step_dur)
            for i in range(n):
                t = i / max(1, n)
                bp += 2.0 * math.pi * bf / eff_sr; ap += 2.0 * math.pi * af / eff_sr
                mix = (math.tanh(1.8 * math.sin(bp)) * (1.0 - t * 0.35) * 0.58 + math.sin(ap) * math.exp(-3.2 * t) * 0.42) * vol
                samples.extend([int(max(-32767, min(32767, mix * 32767)))] * dup)
        return array.array("h", samples).tobytes()

    def _synth_sweep(self, f0, f1, dur, vol, wave="sine"):
        sr, n, samples, phase, low = self.sample_rate, int(self.sample_rate * dur), [], 0.0, 0.0
        for i in range(n):
            t = i / max(1, n); phase += 2.0 * math.pi * (f0 + (f1 - f0) * t) / sr
            if wave == "soft_sq": raw = math.tanh(2.2 * math.sin(phase))
            elif wave == "soft_saw":
                low = low * 0.55 + (2.0 * ((phase / (2.0 * math.pi)) % 1.0) - 1.0) * 0.45; raw = low
            else: raw = math.sin(phase)
            samples.append(int(max(-32767, min(32767, raw * min(1.0, t * 18.0) * ((1.0 - t) ** 1.5) * vol * 32767))))
        return self._make_sound(samples)

    def _synth_noise(self, dur, vol, decay=3.2):
        sr, samples, low = self.sample_rate, [], 0.0
        n = int(sr * dur)
        for i in range(n):
            t = i / max(1, n); low = low * 0.68 + random.uniform(-1.0, 1.0) * 0.32
            samples.append(int(max(-32767, min(32767, low * math.exp(-decay * t) * (1.0 - t) * vol * 32767))))
        return self._make_sound(samples)

    def _synth_noise_sweep(self, f0, f1, dur, vol):
        sr, n, samples, phase = self.sample_rate, int(self.sample_rate * dur), [], 0.0
        for i in range(n):
            t = i / max(1, n); phase += 2.0 * math.pi * (f0 + (f1 - f0) * t) / sr
            samples.append(int(max(-32767, min(32767, (math.sin(phase) * 0.6 + random.uniform(-0.4, 0.4)) * min(1.0, t * 10.0) * (1.0 - t) * vol * 32767))))
        return self._make_sound(samples)

    def _synth_arpeggio(self, freqs, note_dur, vol):
        sr, samples = self.sample_rate, []
        for f in freqs:
            n = int(sr * note_dur)
            for i in range(n):
                t = i / max(1, n); env = math.sin(math.pi * min(1.0, t * 5.0)) * (1.0 - t * 0.55)
                samples.append(int(max(-32767, min(32767, math.sin(2.0 * math.pi * f * (i / sr)) * env * vol * 32767))))
        return self._make_sound(samples)

    def set_volume(self, vol):
        self.volume = max(0.0, min(1.0, vol))
        if self.enabled:
            for snd in self.sounds.values():
                try: snd.set_volume(0.0 if self.muted else self.volume)
                except Exception: pass

    def set_bgm_volume(self, vol):
        self.bgm_volume = max(0.0, min(1.0, vol))
        if self.enabled and self.bgm_channel:
            try:
                self.bgm_channel.set_volume(0.0 if self.muted else self.bgm_volume)
                if self.bgm_volume <= 0.01: self.bgm_channel.stop(); self.current_bgm = None
            except Exception: pass

    def set_muted(self, muted):
        self.muted = bool(muted)
        self.set_volume(self.volume)
        if self.enabled and self.bgm_channel:
            try: self.bgm_channel.set_volume(0.0 if self.muted else self.bgm_volume)
            except Exception: pass

    def play_bgm(self, track_name="menu"):
        if not self.enabled or not self.bgm_channel or not pygame.mixer.get_init(): return
        if track_name not in self.bgm_tracks:
            raw = self._bgm_raw.pop(track_name, None)
            if raw:
                try: self.bgm_tracks[track_name] = pygame.mixer.Sound(buffer=raw)
                except Exception: return
            elif track_name in getattr(self, "bgm_specs", {}):
                try: self.bgm_tracks[track_name] = pygame.mixer.Sound(buffer=self._synth_bgm_bytes(*self.bgm_specs[track_name]))
                except Exception: return
        if track_name not in self.bgm_tracks or self.bgm_volume <= 0.01: return
        if self.current_bgm == track_name and self.bgm_channel.get_busy(): return
        try:
            self.current_bgm = track_name
            self.bgm_channel.set_volume(0.0 if self.muted else self.bgm_volume)
            self.bgm_channel.play(self.bgm_tracks[track_name], loops=-1)
        except Exception: pass

    def stop_bgm(self):
        self.current_bgm = None
        if self.enabled and self.bgm_channel:
            try: self.bgm_channel.stop()
            except Exception: pass

    def pause_all(self):
        if self.enabled:
            try: pygame.mixer.pause()
            except Exception: pass

    def resume_all(self):
        if self.enabled:
            try:
                pygame.mixer.unpause()
                if self.bgm_channel: self.bgm_channel.set_volume(0.0 if self.muted else self.bgm_volume)
            except Exception: pass

    def play(self, name, min_gap=0.035):
        if not self.enabled or self.muted or name not in self.sounds: return
        now = time.monotonic()
        if now - self.last_played.get(name, 0.0) < min_gap: return
        self.last_played[name] = now
        try: self.sounds[name].play()
        except Exception: pass
