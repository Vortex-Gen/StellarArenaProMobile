from paths import is_android

_ACTIVE_RUNNABLES = set()
_MULTICAST_LOCK = None


def _run_on_ui(activity, fn):
    from jnius import PythonJavaClass, java_method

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
                _ACTIVE_RUNNABLES.discard(self)

    if len(_ACTIVE_RUNNABLES) > 32:
        _ACTIVE_RUNNABLES.clear()
    r = _UiRunnable(fn)
    _ACTIVE_RUNNABLES.add(r)
    try:
        activity.runOnUiThread(r)
    except Exception:
        _ACTIVE_RUNNABLES.discard(r)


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
            if int(Version.SDK_INT) >= 30:
                try:
                    ctrl = window.getInsetsController()
                    if ctrl is not None:
                        ctrl.hide(autoclass("android.view.WindowInsets$Type").systemBars())
                        ctrl.setSystemBarsBehavior(
                            autoclass("android.view.WindowInsetsController").BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
                        )
                        return
                except Exception:
                    pass
            View = autoclass("android.view.View")
            decor = window.getDecorView()
            if decor is not None:
                decor.setSystemUiVisibility(
                    View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                    | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_FULLSCREEN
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


def trigger_haptic(enabled, ms=24):
    if not enabled or not is_android():
        return
    try:
        from jnius import autoclass
        act = autoclass("org.kivy.android.PythonActivity").mActivity
        vib = act.getSystemService(autoclass("android.content.Context").VIBRATOR_SERVICE)
        if not vib:
            return
        if int(autoclass("android.os.Build$VERSION").SDK_INT) >= 26:
            vib.vibrate(autoclass("android.os.VibrationEffect").createOneShot(int(ms), -1))
        else:
            vib.vibrate(int(ms))
    except Exception:
        pass
