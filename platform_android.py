import threading
from paths import is_android

_UI_LOCK = threading.Lock()
_UI_RUNNABLES = []
_MULTICAST_LOCK = None


def _run_on_ui(activity, fn):
    if not activity:
        return
    try:
        from jnius import PythonJavaClass, java_method

        holder = [None]

        class _UiRunnable(PythonJavaClass):
            __javainterfaces__ = ["java/lang/Runnable"]

            def __init__(self, cb):
                super().__init__()
                self._cb = cb

            @java_method("()V")
            def run(self):
                try:
                    self._cb()
                except Exception:
                    pass
                finally:
                    with _UI_LOCK:
                        ref = holder[0]
                        if ref in _UI_RUNNABLES:
                            _UI_RUNNABLES.remove(ref)

        r = _UiRunnable(fn)
        holder[0] = r
        with _UI_LOCK:
            _UI_RUNNABLES.append(r)
        activity.runOnUiThread(r)
    except Exception:
        pass


def apply_immersive_mode():
    if not is_android():
        return
    try:
        from jnius import autoclass
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        if not activity:
            return

        def _hide():
            window = activity.getWindow()
            if not window:
                return
            Version = autoclass("android.os.Build$VERSION")
            sdk = int(Version.SDK_INT)
            try:
                if sdk >= 28:
                    LP = autoclass("android.view.WindowManager$LayoutParams")
                    lp = window.getAttributes()
                    if lp is not None:
                        lp.layoutInDisplayCutoutMode = getattr(LP, "LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES", 1)
                        window.setAttributes(lp)
            except Exception:
                pass
            if sdk >= 30:
                try:
                    ctrl = window.getInsetsController()
                    if ctrl is not None:
                        ctrl.hide(autoclass("android.view.WindowInsets$Type").systemBars())
                        ctrl.setSystemBarsBehavior(autoclass("android.view.WindowInsetsController").BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE)
                        return
                except Exception:
                    pass
            View = autoclass("android.view.View")
            decor = window.getDecorView()
            if decor is not None:
                decor.setSystemUiVisibility(
                    View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                    | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_FULLSCREEN
                )

        _run_on_ui(activity, _hide)
    except Exception:
        pass


def init_android_platform():
    if not is_android():
        return
    try:
        from jnius import autoclass
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        LP = autoclass("android.view.WindowManager$LayoutParams")
        if activity:
            def _keep_on():
                w = activity.getWindow()
                if w:
                    w.addFlags(LP.FLAG_KEEP_SCREEN_ON)
            _run_on_ui(activity, _keep_on)
    except Exception:
        pass
    apply_immersive_mode()
    try:
        from lifecycle import register_foreground_hook
        register_foreground_hook(apply_immersive_mode)
    except Exception:
        pass


def acquire_multicast_lock():
    global _MULTICAST_LOCK
    if not is_android() or _MULTICAST_LOCK is not None:
        return
    try:
        from jnius import autoclass
        act = autoclass("org.kivy.android.PythonActivity").mActivity
        wm = act.getApplicationContext().getSystemService(autoclass("android.content.Context").WIFI_SERVICE)
        if wm is not None:
            lk = wm.createMulticastLock("stellar_lan")
            lk.setReferenceCounted(False)
            lk.acquire()
            _MULTICAST_LOCK = lk
    except Exception:
        pass


def release_multicast_lock():
    global _MULTICAST_LOCK
    if _MULTICAST_LOCK is not None:
        try:
            _MULTICAST_LOCK.release()
        except Exception:
            pass
        _MULTICAST_LOCK = None


def trigger_haptic(enabled, ms=26):
    if not enabled or not is_android():
        return
    try:
        from jnius import autoclass
        act = autoclass("org.kivy.android.PythonActivity").mActivity
        vib = act.getSystemService(autoclass("android.content.Context").VIBRATOR_SERVICE)
        if not vib or not vib.hasVibrator():
            return
        if int(autoclass("android.os.Build$VERSION").SDK_INT) >= 26:
            vib.vibrate(autoclass("android.os.VibrationEffect").createOneShot(int(ms), -1))
        else:
            vib.vibrate(int(ms))
    except Exception:
        pass
