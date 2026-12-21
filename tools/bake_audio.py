import array
import math
import os
import random
import shutil
import subprocess
import wave

SR = 22050
OUT = os.path.join("assets", "audio")


def _write_wav(name, samples):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"{name}.wav")
    arr = array.array("h", (int(max(-32767, min(32767, math.tanh(s) * 31500))) for s in samples))
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(arr.tobytes())
    return path


def _maybe_ogg(wav_path):
    ff = shutil.which("ffmpeg")
    if not ff:
        return wav_path
    ogg_path = wav_path[:-4] + ".ogg"
    try:
        subprocess.run([ff, "-y", "-loglevel", "error", "-i", wav_path, "-c:a", "libvorbis", "-q:a", "4", ogg_path], check=True)
        os.remove(wav_path)
        return ogg_path
    except Exception:
        return wav_path


def _add(buf, pos, seg, gain=1.0):
    n = len(buf)
    for i, v in enumerate(seg):
        idx = pos + i
        if 0 <= idx < n:
            buf[idx] += v * gain


def _kick(dur=0.22):
    n, out, ph = int(SR * dur), [], 0.0
    for i in range(n):
        t = i / float(n)
        f = 46.0 + 135.0 * math.exp(-18.0 * t)
        ph += 2.0 * math.pi * f / SR
        click = random.uniform(-0.25, 0.25) * math.exp(-60.0 * t)
        out.append((math.sin(ph) * math.exp(-6.5 * t) + click) * 0.95)
    return out


def _snare(dur=0.16):
    n, out, ph, lp = int(SR * dur), [], 0.0, 0.0
    for i in range(n):
        t = i / float(n)
        ph += 2.0 * math.pi * (185.0 - 55.0 * t) / SR
        nz = random.uniform(-1.0, 1.0)
        lp = lp * 0.45 + nz * 0.55
        out.append((math.sin(ph) * math.exp(-14.0 * t) * 0.45 + (nz - lp * 0.4) * math.exp(-11.0 * t) * 0.65))
    return out


def _hat(dur=0.045):
    n, out, prev = int(SR * dur), [], 0.0
    for i in range(n):
        t = i / float(n)
        nz = random.uniform(-1.0, 1.0)
        hp = nz - prev * 0.72
        prev = nz
        out.append(hp * math.exp(-24.0 * t) * 0.36)
    return out


def _synth_note(freq, dur, style="saw", decay=3.5):
    n, out = int(SR * dur), []
    p1 = p2 = lp = 0.0
    f2 = freq * 1.006
    for i in range(n):
        t = i / float(n)
        p1 += 2.0 * math.pi * freq / SR
        p2 += 2.0 * math.pi * f2 / SR
        env = min(1.0, t * 28.0) * math.exp(-decay * t)
        if style == "bass":
            s = (2.0 * ((p1 / (2 * math.pi)) % 1.0) - 1.0) * 0.6 + math.sin(p1 * 0.5) * 0.6
            lp = lp * 0.72 + s * 0.28
            v = lp
        elif style == "pad":
            v = (math.sin(p1) + math.sin(p2) * 0.7 + math.sin(p1 * 2.0) * 0.25) * 0.42
        else:
            s1 = 2.0 * ((p1 / (2 * math.pi)) % 1.0) - 1.0
            s2 = 2.0 * ((p2 / (2 * math.pi)) % 1.0) - 1.0
            lp = lp * 0.55 + (s1 + s2) * 0.22
            v = lp
        out.append(v * env)
    return out


def _apply_echo(buf, delay_s=0.22, fb=0.28):
    d = int(SR * delay_s)
    for i in range(d, len(buf)):
        buf[i] += buf[i - d] * fb


def bake_bgm(name, bpm, bass_roots, arp_notes, boss=False):
    step_s = 60.0 / bpm / 4.0
    steps = 64
    total = int(steps * step_s * SR)
    buf = [0.0] * total
    k_seg, s_seg, h_seg = _kick(0.24), _snare(0.17), _hat(0.05)
    for st in range(steps):
        pos = int(st * step_s * SR)
        bar = st // 16
        root = bass_roots[bar % len(bass_roots)]
        if st % 4 == 0:
            _add(buf, pos, k_seg, 0.72 if boss else 0.62)
        if st % 8 == 4:
            _add(buf, pos, s_seg, 0.52)
        if st % 2 == 1 or (boss and st % 4 == 2):
            _add(buf, pos, h_seg, 0.30)
        b_freq = root * (2.0 if (st % 4 == 2) else 1.0)
        _add(buf, pos, _synth_note(b_freq, step_s * 0.92, "bass", 2.2), 0.48)
        if st % 16 == 0:
            for ratio in (2.0, 2.5, 3.0):
                _add(buf, pos, _synth_note(root * ratio, step_s * 15.0, "pad", 1.1), 0.19)
        arp_f = arp_notes[st % len(arp_notes)]
        _add(buf, pos, _synth_note(arp_f, step_s * 1.4, "saw", 4.5), 0.25 if boss else 0.28)
    _apply_echo(buf, step_s * 3.0, 0.26)
    p = _write_wav(name, [x * 0.62 for x in buf])
    final_p = _maybe_ogg(p)
    print(f"[BGM] {final_p} ({os.path.getsize(final_p) // 1024} KB)")


def _sweep(f0, f1, dur, mode="fm", vol=0.5):
    n, out, p1, p2, lp = int(SR * dur), [], 0.0, 0.0, 0.0
    for i in range(n):
        t = i / float(n)
        f = f0 + (f1 - f0) * (t ** 0.7)
        p1 += 2.0 * math.pi * f / SR
        p2 += 2.0 * math.pi * (f * 2.02) / SR
        env = min(1.0, t * 24.0) * ((1.0 - t) ** 1.4)
        if mode == "fm":
            v = math.sin(p1 + math.sin(p2) * 1.3 * (1.0 - t))
        elif mode == "noise":
            lp = lp * 0.62 + random.uniform(-1.0, 1.0) * 0.38
            v = lp * 0.7 + math.sin(p1) * 0.45
        else:
            v = math.tanh(1.8 * math.sin(p1)) * 0.6 + math.sin(p2) * 0.25
        out.append(v * env * vol)
    return out


def _arp(freqs, ndur, vol=0.42):
    out = []
    for f in freqs:
        out.extend(_synth_note(f, ndur, "saw", 2.8))
    return [x * vol for x in out]


def bake_all_sfx():
    sfx_map = {
        "sfx_laser": _sweep(1080, 240, 0.09, "fm", 0.46),
        "sfx_rapid": _sweep(1320, 440, 0.055, "fm", 0.36),
        "sfx_heavy": [a + b for a, b in zip(_kick(0.18) + [0.0]*100, _sweep(360, 75, 0.18, "saw", 0.55))],
        "sfx_beam": _sweep(620, 480, 0.12, "saw", 0.40),
        "sfx_chain": _sweep(1850, 720, 0.10, "noise", 0.44),
        "sfx_flak": _sweep(280, 68, 0.16, "noise", 0.56),
        "sfx_missile": _sweep(220, 880, 0.22, "noise", 0.48),
        "sfx_hit": _sweep(240, 70, 0.08, "noise", 0.42),
        "sfx_hitmarker": _sweep(2200, 1450, 0.032, "fm", 0.48),
        "sfx_crit": _arp([1175, 1760], 0.04, 0.45),
        "sfx_shield": _sweep(480, 1320, 0.14, "fm", 0.42),
        "sfx_shield_break": _sweep(1200, 160, 0.24, "noise", 0.55),
        "sfx_explosion": _sweep(190, 38, 0.42, "noise", 0.72),
        "sfx_nuke": _sweep(160, 28, 0.65, "noise", 0.85),
        "sfx_ability": _sweep(290, 1480, 0.20, "fm", 0.52),
        "sfx_ult_ready": _arp([523, 659, 988, 1318], 0.06, 0.48),
        "sfx_ult": _arp([220, 330, 554, 880, 1318], 0.055, 0.58),
        "sfx_revive": _arp([440, 587, 784, 1175], 0.075, 0.50),
        "sfx_warp": _sweep(960, 260, 0.16, "fm", 0.46),
        "sfx_coin": _arp([1046, 1568], 0.045, 0.44),
        "sfx_powerup": _arp([523, 659, 784, 1046], 0.05, 0.46),
        "sfx_upgrade": _arp([440, 659, 880, 1175], 0.05, 0.48),
        "sfx_achievement": _arp([587, 740, 880, 1175, 1480], 0.065, 0.52),
        "sfx_win": _arp([523, 659, 784, 1046, 1318], 0.095, 0.54),
        "sfx_boss": _arp([146.8, 138.6, 110.0], 0.18, 0.62),
        "sfx_click": _sweep(920, 1280, 0.025, "fm", 0.34),
        "sfx_error": _arp([260, 185], 0.08, 0.44),
    }
    for k, samp in sfx_map.items():
        _write_wav(k, samp)
    print(f"[SFX] Baked {len(sfx_map)} crisp SFX files into {OUT}/")


def main():
    bake_bgm("bgm_menu", 116, [110.0, 87.31, 130.81, 98.0],
             [440.0, 523.25, 659.25, 523.25, 392.0, 493.88, 587.33, 659.25], boss=False)
    bake_bgm("bgm_battle", 136, [82.41, 130.81, 146.83, 123.47],
             [329.63, 493.88, 659.25, 587.33, 493.88, 392.0, 440.0, 587.33], boss=False)
    bake_bgm("bgm_boss", 142, [73.42, 116.54, 98.0, 110.0],
             [293.66, 349.23, 440.0, 587.33, 523.25, 440.0, 349.23, 277.18], boss=True)
    bake_all_sfx()


if __name__ == "__main__":
    main()
