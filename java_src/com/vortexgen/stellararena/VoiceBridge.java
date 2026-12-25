package com.vortexgen.stellararena;

import android.Manifest;
import android.app.Activity;
import android.content.pm.PackageManager;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.AudioTrack;
import android.media.MediaRecorder;
import android.media.audiofx.AcousticEchoCanceler;
import android.media.audiofx.NoiseSuppressor;
import android.os.Build;
import android.util.Base64;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.atomic.AtomicBoolean;

public class VoiceBridge {
    private static final int SR = 8000, FRAME = 320;
    private static final AtomicBoolean running = new AtomicBoolean(false);
    private static final ConcurrentLinkedQueue<String> txQ = new ConcurrentLinkedQueue<>();
    private static volatile boolean spkMuted = false;
    private static volatile AudioTrack track = null;
    private static Thread capThread = null;
    private static final Object AUDIO_LOCK = new Object();

    public static boolean hasMicPerm(Activity a) {
        if (a == null) return false;
        return ContextCompat.checkSelfPermission(a, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
    }

    public static void requestMicPerm(Activity a) {
        if (a != null && !hasMicPerm(a)) {
            ActivityCompat.requestPermissions(a, new String[]{Manifest.permission.RECORD_AUDIO}, 901);
        }
    }

    private static byte lin2ulaw(int pcm) {
        int sign = (pcm < 0) ? 0x80 : 0;
        if (pcm < 0) pcm = -pcm;
        if (pcm > 32635) pcm = 32635;
        pcm += 0x84;
        int exp = 7;
        for (int m = 0x4000; (pcm & m) == 0 && exp > 0; m >>= 1) exp--;
        int mant = (pcm >> (exp + 3)) & 0x0F;
        return (byte) (~(sign | (exp << 4) | mant));
    }

    private static short ulaw2lin(byte u) {
        int b = (~u) & 0xFF, sign = b & 0x80, exp = (b >> 4) & 0x07, mant = b & 0x0F;
        int s = (((mant << 3) + 0x84) << exp) - 0x84;
        return (short) (sign != 0 ? -s : s);
    }

    public static boolean setMicEnabled(Activity a, boolean on) {
        if (!on) { running.set(false); return true; }
        if (!hasMicPerm(a)) { requestMicPerm(a); return false; }
        synchronized (AUDIO_LOCK) {
            if (capThread != null && capThread.isAlive()) { running.set(false); try { capThread.join(140); } catch (InterruptedException ignored) {} }
            if (running.compareAndSet(false, true)) {
                capThread = new Thread(VoiceBridge::captureLoop, "StellarMic");
                capThread.setDaemon(true);
                capThread.start();
            }
        }
        return true;
    }

    public static void setSpeakerMuted(boolean muted) { spkMuted = muted; }
    public static void stopAll() { running.set(false); synchronized (AUDIO_LOCK) { if (track != null) { try { track.stop(); track.release(); } catch (Throwable ignored) {} track = null; } } txQ.clear(); }
    public static String pollFrame() { return txQ.poll(); }

    private static void captureLoop() {
        int minB = AudioRecord.getMinBufferSize(SR, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
        AudioRecord rec = null;
        AcousticEchoCanceler aec = null;
        NoiseSuppressor ns = null;
        try {
            int sz = Math.max(minB, FRAME * 4);
            rec = new AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, SR, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, sz);
            if (rec.getState() != AudioRecord.STATE_INITIALIZED) {
                rec.release();
                rec = new AudioRecord(MediaRecorder.AudioSource.MIC, SR, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, sz);
            }
            if (rec.getState() != AudioRecord.STATE_INITIALIZED) { running.set(false); return; }
            try { if (AcousticEchoCanceler.isAvailable()) { aec = AcousticEchoCanceler.create(rec.getAudioSessionId()); if (aec != null) aec.setEnabled(true); } } catch (Throwable ignored) {}
            try { if (NoiseSuppressor.isAvailable()) { ns = NoiseSuppressor.create(rec.getAudioSessionId()); if (ns != null) ns.setEnabled(true); } } catch (Throwable ignored) {}
            rec.startRecording();
            short[] pcm = new short[FRAME];
            byte[] ulaw = new byte[FRAME];
            int hang = 0;
            while (running.get()) {
                int n = rec.read(pcm, 0, FRAME);
                if (n <= 0) continue;
                long sum = 0;
                for (int i = 0; i < n; i++) sum += Math.abs((int) pcm[i]);
                int rms = (int) Math.min(100, (sum / n) / 110);
                if (rms >= 2) hang = 10;
                else if (hang > 0) hang--;
                else continue;
                for (int i = 0; i < n; i++) ulaw[i] = lin2ulaw(pcm[i]);
                String b64 = Base64.encodeToString(ulaw, 0, n, Base64.NO_WRAP);
                while (txQ.size() > 6) txQ.poll();
                txQ.offer(rms + "|" + b64);
            }
        } catch (Throwable ignored) {
        } finally {
            running.set(false);
            try { if (aec != null) aec.release(); } catch (Throwable ignored) {}
            try { if (ns != null) ns.release(); } catch (Throwable ignored) {}
            try { if (rec != null) { rec.stop(); rec.release(); } } catch (Throwable ignored) {}
        }
    }

    private static void ensureTrack() {
        if (track != null || Build.VERSION.SDK_INT < 21) return;
        int minOut = AudioTrack.getMinBufferSize(SR, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT);
        track = new AudioTrack.Builder()
            .setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_GAME).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            .setAudioFormat(new AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT).setSampleRate(SR).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
            .setBufferSizeInBytes(Math.max(minOut, FRAME * 8))
            .setTransferMode(AudioTrack.MODE_STREAM).build();
        track.play();
    }

    public static void playFrame(String b64) {
        if (spkMuted || b64 == null || b64.isEmpty()) return;
        try {
            byte[] u = Base64.decode(b64, Base64.NO_WRAP);
            short[] pcm = new short[u.length];
            for (int i = 0; i < u.length; i++) pcm[i] = ulaw2lin(u[i]);
            synchronized (AUDIO_LOCK) {
                ensureTrack();
                if (track != null) track.write(pcm, 0, pcm.length, AudioTrack.WRITE_NON_BLOCKING);
            }
        } catch (Throwable ignored) {}
    }
}
