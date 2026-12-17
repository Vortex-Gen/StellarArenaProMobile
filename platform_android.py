from collections import deque
from paths import is_android

_UI_RUNNABLES = deque(maxlen=6)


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

    r = _UiRunnable(fn)
    _UI_RUNNABLES.append(r)
    activity.runOnUiThread(r)


def apply_immersive_mode():
    if not is_android():
        return
    try:
        from jnius import autoclass
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        activity = PythonActivity.mActivity
        if not activity:
            return

        def _hide():
            window = activity.getWindow()
            if not window:
                return
            Version = autoclass("android.os.Build$VERSION")
            if int(Version.SDK_INT) >= 30:
                try:
                    window.setDecorFitsSystemWindows(False)
                    ctrl = window.getInsetsController()
                    if ctrl is not None:
                        InsetsType = autoclass("android.view.WindowInsets$Type")
                        Controller = autoclass("android.view.WindowInsetsController")
                        ctrl.hide(InsetsType.systemBars())
                        ctrl.setSystemBarsBehavior(
                            Controller.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
                        )
                        return
                except Exception:
                    pass
            View = autoclass("android.view.View")
            flags = (
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_FULLSCREEN
            )
            decor = window.getDecorView()
            if decor is not None:
                decor.setSystemUiVisibility(flags)

            try:
                BuildVersion = autoclass("android.os.Build$VERSION")
                if int(BuildVersion.SDK_INT) >= 28:
                    LayoutParams = autoclass("android.view.WindowManager$LayoutParams")
                    lp = window.getAttributes()
                    if lp is not None:
                        lp.layoutInDisplayCutoutMode = getattr(LayoutParams, "LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES", 1)
                        window.setAttributes(lp)
            except Exception:
                pass
        _run_on_ui(activity, _hide)
    except Exception:
        pass


def init_android_platform():
    if not is_android():
        return
    try:
        from jnius import autoclass
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        LayoutParams = autoclass("android.view.WindowManager$LayoutParams")
        activity = PythonActivity.mActivity
        if activity:
            def _keep_on():
                window = activity.getWindow()
                if window:
                    window.addFlags(LayoutParams.FLAG_KEEP_SCREEN_ON)
            _run_on_ui(activity, _keep_on)
    except Exception:
        pass
    apply_immersive_mode()
    try:
        from lifecycle import register_foreground_hook
        register_foreground_hook(apply_immersive_mode)
    except Exception:
        pass


def trigger_haptic(enabled, ms=26):
    if not enabled or not is_android():
        return
    try:
        from jnius import autoclass
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        Context = autoclass("android.content.Context")
        Version = autoclass("android.os.Build$VERSION")
        vib = PythonActivity.mActivity.getSystemService(Context.VIBRATOR_SERVICE)
        if not vib:
            return
        if int(Version.SDK_INT) >= 26:
            VibrationEffect = autoclass("android.os.VibrationEffect")
            eff = VibrationEffect.createOneShot(int(ms), VibrationEffect.DEFAULT_AMPLITUDE)
            vib.vibrate(eff)
        else:
            vib.vibrate(int(ms))
    except Exception:
        pass
