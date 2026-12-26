import time
from paths import is_android

class VoiceChatManager:
    def __init__(self):
        self.mic_mode = "OFF"  # OFF, OPEN, PTT
        self.spk_muted = False
        self.ptt_held = False
        self.perm_warn_until = 0.0
        self.speakers = {}  # slot -> (name, level_0_100, last_ts)
        self._bridge = self._act = None
        self._last_mic_on = False

    def _ensure_bridge(self):
        if self._bridge is not None or not is_android():
            return self._bridge is not None
        try:
            from jnius import autoclass
            self._act = autoclass("org.kivy.android.PythonActivity").mActivity
            self._bridge = autoclass("com.vortexgen.stellararena.VoiceBridge")
            return True
        except Exception:
            return False

    def is_transmitting(self):
        return self.mic_mode == "OPEN" or (self.mic_mode == "PTT" and self.ptt_held)

    def cycle_mic_mode(self):
        order = ("OFF", "OPEN", "PTT")
        self.mic_mode = order[(order.index(self.mic_mode) + 1) % len(order)]
        self.ptt_held = False
        self._sync_hw()
        return self.mic_mode

    def toggle_mic_quick(self):
        self.mic_mode = "OFF" if self.mic_mode != "OFF" else "OPEN"
        self.ptt_held = False
        self._sync_hw()
        return self.mic_mode

    def toggle_speaker(self):
        self.spk_muted = not self.spk_muted
        if self._ensure_bridge():
            try: self._bridge.setSpeakerMuted(self.spk_muted)
            except Exception: pass
        return self.spk_muted

    def _sync_hw(self):
        want = self.is_transmitting()
        if not self._ensure_bridge():
            self._last_mic_on = want
            return
        if want != self._last_mic_on:
            try:
                ok = bool(self._bridge.setMicEnabled(self._act, want))
                if want and not ok:
                    self.mic_mode = "OFF"
                    self.ptt_held = False
                    self.perm_warn_until = time.monotonic() + 3.0
                    self._last_mic_on = False
                    return
                self._last_mic_on = want
            except Exception:
                self._last_mic_on = False

    def stop(self):
        try:
            if getattr(self, '_bridge', None): self._bridge.stopAll()
        except Exception: pass
        self.mic_mode = "OFF"
        self.ptt_held = False
        self._sync_hw()
        self.speakers.clear()

    def update(self, sess, my_slot=1, my_name="PILOT"):
        now = time.monotonic()
        self._sync_hw()
        if sess and getattr(sess, "connected", False):
            if self._ensure_bridge() and self.is_transmitting():
                for _ in range(3):
                    raw = self._bridge.pollFrame()
                    if not raw: break
                    lv_s, b64 = (raw.split("|", 1) + [""])[:2]
                    lv = int(lv_s) if lv_s.isdigit() else 25
                    self.speakers[int(my_slot)] = (str(my_name)[:10], lv, now)
                    if hasattr(sess, "send_audio"):
                        sess.send_audio({"slot": int(my_slot), "name": str(my_name)[:10], "lv": lv, "d": b64})
            if hasattr(sess, "pop_audio"):
                for pkt in sess.pop_audio()[-3:]:
                    sl = int(pkt.get("slot", 0))
                    if sl == int(my_slot): continue
                    nm, lv, d = str(pkt.get("name", f"P{sl}"))[:10], int(pkt.get("lv", 20)), pkt.get("d", "")
                    self.speakers[sl] = (nm, lv, now)
                    if not self.spk_muted and d and self._ensure_bridge():
                        try: self._bridge.playFrameSlot(sl, d)
                        except Exception: pass
        for sl in [k for k, v in self.speakers.items() if now - v[2] > 0.45]:
            del self.speakers[sl]

    def get_active_speakers(self):
        now = time.monotonic()
        return [(sl, nm, lv) for sl, (nm, lv, ts) in sorted(self.speakers.items()) if now - ts <= 0.45]

_VOICE = VoiceChatManager()
def get_voice_chat(): return _VOICE
