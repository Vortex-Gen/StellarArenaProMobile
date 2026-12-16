from paths import is_android


def init_android_platform():
    if not is_android():
        return
    try:
        from jnius import autoclass
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        LayoutParams = autoclass("android.view.WindowManager$LayoutParams")
        window = PythonActivity.mActivity.getWindow()
        window.addFlags(LayoutParams.FLAG_KEEP_SCREEN_ON)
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
