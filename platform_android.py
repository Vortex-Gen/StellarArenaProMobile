import os
import time
from paths import is_android

_last_vibe_t = 0.0
_vibrator = None


def init_android():
    """Android par screen wake-lock rakhta hai aur vibrator hook init karta hai."""
    if not is_android():
        return
    try:
        from jnius import autoclass
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        activity = PythonActivity.mActivity
        WindowManager = autoclass("android.view.WindowManager$LayoutParams")
        activity.runOnUiThread(lambda: activity.getWindow().addFlags(WindowManager.FLAG_KEEP_SCREEN_ON))
    except Exception:
        pass
    try:
        os.environ["SDL_ANDROID_TRAP_BACK_BUTTON"] = "1"
    except Exception:
        pass


def _get_vibrator():
    global _vibrator
    if _vibrator is not None:
        return _vibrator
    if not is_android():
        return None
    try:
        from jnius import autoclass
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        Context = autoclass("android.content.Context")
        _vibrator = PythonActivity.mActivity.getSystemService(Context.VIBRATOR_SERVICE)
        return _vibrator
    except Exception:
        return None


def vibrate(ms=25, enabled=True):
    global _last_vibe_t
    if not enabled or not is_android():
        return
    now = time.monotonic()
    if now - _last_vibe_t < 0.055:
        return
    _last_vibe_t = now
    vib = _get_vibrator()
    if vib is None:
        return
    try:
        from jnius import autoclass
        Build = autoclass("android.os.Build$VERSION")
        if Build.SDK_INT >= 26:
            VibrationEffect = autoclass("android.os.VibrationEffect")
            vib.vibrate(VibrationEffect.createOneShot(int(ms), VibrationEffect.DEFAULT_AMPLITUDE))
        else:
            vib.vibrate(int(ms))
    except Exception:
        pass


def get_gyro_turn():
    """Optional tilt-steering helper (returns -1.0..1.0 on Android if accelerometer enabled)."""
    if not is_android():
        return 0.0
    try:
        from plyer import accelerometer
        if not accelerometer.enabled:
            accelerometer.enable()
        val = accelerometer.acceleration
        if val and val[1] is not None:
            tilt = max(-4.5, min(4.5, float(val[1]))) / 4.5
            return 0.0 if abs(tilt) < 0.12 else tilt
    except Exception:
        pass
    return 0.0
