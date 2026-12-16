import os
import time
from paths import is_android

_last_vibe_t = 0.0
_vibrator = None
_accel_listener = None
_accel_y = 0.0


def init_android():
    """Android par screen wake-lock rakhta hai aur back button trap karta hai."""
    if not is_android():
        return
    try:
        os.environ["SDL_ANDROID_TRAP_BACK_BUTTON"] = "1"
    except Exception:
        pass
    try:
        from jnius import autoclass
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        activity = PythonActivity.mActivity
        WindowManager = autoclass("android.view.WindowManager$LayoutParams")
        flag = WindowManager.FLAG_KEEP_SCREEN_ON
        try:
            from android.runnable import run_on_ui_thread

            @run_on_ui_thread
            def _keep_on():
                activity.getWindow().addFlags(flag)

            _keep_on()
        except Exception:
            from jnius import PythonJavaClass, java_method

            class _KeepOnRunnable(PythonJavaClass):
                __javainterfaces__ = ["java/lang/Runnable"]
                __javacontext__ = "app"

                @java_method("()V")
                def run(self):
                    activity.getWindow().addFlags(flag)

            activity.runOnUiThread(_KeepOnRunnable())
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
    """Native Android SensorManager accelerometer tilt-steering (-1.0..1.0)."""
    global _accel_listener, _accel_y
    if not is_android():
        return 0.0
    try:
        if _accel_listener is None:
            from jnius import autoclass, PythonJavaClass, java_method
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Context = autoclass("android.content.Context")
            Sensor = autoclass("android.hardware.Sensor")
            SensorManager = autoclass("android.hardware.SensorManager")

            class _AccelListener(PythonJavaClass):
                __javainterfaces__ = ["android/hardware/SensorEventListener"]
                __javacontext__ = "app"

                @java_method("(Landroid/hardware/SensorEvent;)V")
                def onSensorChanged(self, event):
                    global _accel_y
                    if event and event.values and len(event.values) >= 2:
                        _accel_y = float(event.values[1])

                @java_method("(Landroid/hardware/Sensor;I)V")
                def onAccuracyChanged(self, sensor, accuracy):
                    pass

            sm = PythonActivity.mActivity.getSystemService(Context.SENSOR_SERVICE)
            sensor = sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
            if sensor is not None:
                _accel_listener = _AccelListener()
                sm.registerListener(_accel_listener, sensor, SensorManager.SENSOR_DELAY_GAME)
        tilt = max(-4.5, min(4.5, _accel_y)) / 4.5
        return 0.0 if abs(tilt) < 0.12 else tilt
    except Exception:
        return 0.0
