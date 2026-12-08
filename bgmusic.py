"""Muzik latar ASLI (dijana sendiri, bebas hak cipta) untuk video ulangan TikTok.
Rentak (dram), bass, kord, melodi dan gema, 4 mood. Dicampur di bawah suara dengan sidechain, kelantangan diukur dan dilaras.
Peraturan kelantangan ikut skill muzik-latar-shukri: suara -16 LUFS, muzik kira-kira -27 LUFS selepas sidechain."""
import os, re, subprocess, wave, zlib
import numpy as np

SR = 44100
MOODS = {
    "tenang": dict(bpm=84, prog=[[[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]], [[57, 60, 64], [55, 59, 62], [53, 57, 60], [55, 59, 62]]],
                   pad=.5, bass=.55, lead=.5, drums=.55, hat=.5, shaker=0, snare=.5),
    "ceria": dict(bpm=104, prog=[[[48, 52, 55], [55, 59, 62], [57, 60, 64], [53, 57, 60]], [[53, 57, 60], [48, 52, 55], [55, 59, 62], [57, 60, 64]]],
                  pad=.3, bass=.7, lead=.7, drums=.85, hat=.8, shaker=1, snare=.8),
    "tegas": dict(bpm=100, prog=[[[50, 53, 57], [46, 50, 53], [53, 57, 60], [48, 52, 55]], [[57, 60, 64], [53, 57, 60], [50, 53, 57], [52, 56, 59]]],
                  pad=.35, bass=.9, lead=.55, drums=1.0, hat=.7, shaker=0, snare=1.0),
    "mewah": dict(bpm=78, prog=[[[48, 52, 59], [53, 57, 64], [57, 60, 67], [55, 59, 66]], [[53, 57, 64], [55, 59, 66], [48, 52, 59], [57, 60, 67]]],
                  pad=.55, bass=.5, lead=.6, drums=.5, hat=.55, shaker=0, snare=.5),
}
KEYWORDS = [("tegas", r"jangan|tunggu|rugi|bahaya|scam|menyesal|bocor|miskin|takut|panik|jatuh|turun|susah"),
            ("mewah", r"dinar|emas batang|koleksi|gram|rumah|bar emas|pelan|12 dinar|dealer"),
            ("ceria", r"mudah|tip|mula|auto|sebulan|naik|jimat|hobi|cara|rahsia")]


def pick_mood(title, avoid=None, seed=0):
    t = (title or "").lower()
    for m, rx in KEYWORDS:
        if re.search(rx, t) and m != avoid:
            return m
    order = [m for m in ("tenang", "ceria", "tegas", "mewah") if m != avoid]
    return order[seed % len(order)]


def _write(path, L, R):
    w = wave.open(path, "wb")
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.stack([L, R], 1) * 32767).astype("<i2").tobytes()); w.close()


def make_music(mood, seconds, out, seed=0):
    """Jana muzik `seconds` saat ke fail wav stereo."""
    M = MOODS[mood]
    rng = np.random.default_rng(seed * 7919 + zlib.crc32(mood.encode()))
    n = int(SR * seconds); L = np.zeros(n); R = np.zeros(n)
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    beat = 60 / M["bpm"]; step = beat / 4; bar = 4 * beat
    prog = M["prog"][seed % len(M["prog"])]

    def put(s, at, pan=0.0, g=1.0):
        a = int(at * SR)
        if a >= n:
            return
        e = min(n, a + len(s))
        L[a:e] += s[:e - a] * g * (1 - pan) / 2 * 2 ** 0.5 / 1.0
        R[a:e] += s[:e - a] * g * (1 + pan) / 2 * 2 ** 0.5 / 1.0

    def tone(f, dur, kind):
        m = int(SR * dur); x = np.arange(m) / SR
        if kind == "pad":
            s = sum(np.sin(2 * np.pi * f * (1 + d) * x + p) for d, p in [(0, 0), (.004, 1), (-.004, 2)]) + .25 * np.sin(2 * np.pi * 2 * f * x)
            e = np.minimum(1, x / .7) * np.minimum(1, np.maximum(0, (dur - x) / 1.2))
        elif kind == "bass":
            s = np.sin(2 * np.pi * f * x) + .45 * np.sin(2 * np.pi * 2 * f * x) + .2 * np.sin(2 * np.pi * 3 * f * x)
            e = np.exp(-4.0 * x) * np.minimum(1, x / .004) * .8 + .2 * np.minimum(1, x / .004) * np.minimum(1, np.maximum(0, (dur - x) / .05))
        else:  # lead: petikan cerah dengan sedikit saw
            s = sum((1 / k) * np.sin(2 * np.pi * k * f * x) for k in range(1, 7)) * (1 + .15 * np.sin(2 * np.pi * 5.5 * x))
            e = np.exp(-4.2 * x) * np.minimum(1, x / .004)
        return s * e

    def kick(dur=.34):
        x = np.arange(int(SR * dur)) / SR
        f = 48 + 90 * np.exp(-28 * x)
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-9 * x) * 1.2

    def snare(dur=.22):
        x = np.arange(int(SR * dur)) / SR
        nz = rng.standard_normal(len(x))
        nz = nz - np.convolve(nz, np.ones(8) / 8, "same")  # buang bahagian rendah
        return (nz * .7 * np.exp(-17 * x) + np.sin(2 * np.pi * 190 * x) * .5 * np.exp(-22 * x))

    def hat(dur=.06, op=False):
        d = .22 if op else dur
        x = np.arange(int(SR * d)) / SR
        nz = rng.standard_normal(len(x))
        nz = nz - np.convolve(nz, np.ones(4) / 4, "same")
        return nz * np.exp(-(14 if op else 60) * x) * .35

    kk, sn = kick(), snare()
    hh, oh = hat(), hat(op=True)
    # corak melodi 2 bar (dalam nada kord / pentatonik), berulang dengan sedikit ubahan
    motif = [rng.choice([0, 1, 2, 2, 4]) for _ in range(8)]
    for b in range(int(seconds / bar) + 2):
        ch = prog[b % 4]; t0 = b * bar; root = ch[0]
        intro = b < 2
        # kord pad
        for i, m in enumerate(ch):
            put(tone(hz(m - 12), bar + 1.2, "pad"), t0, .35 * (i - 1), M["pad"] * .6)
            put(tone(hz(m), bar + 1.2, "pad"), t0, .35 * (1 - i), M["pad"] * .3)
        # bass bergerak
        for k, (st, off) in enumerate([(0, 0), (6, 0), (8, 12), (11, 7), (14, 0)]):
            if intro and k > 1:
                continue
            put(tone(hz(root - 24 + off), step * 3.2, "bass"), t0 + st * step, 0, M["bass"] * .85)
        # dram bermula bar ke-2
        if not intro:
            for st in ([0, 7, 10] if M["drums"] > .8 else [0, 10]):
                put(kk, t0 + st * step, 0, M["drums"] * .9)
            for st in (4, 12):
                put(sn, t0 + st * step, .1, M["snare"] * .55)
            for st in range(0, 16, 2):
                put(hh, t0 + st * step + (step * .12 if st % 4 else 0), .3, M["hat"] * (.9 if st % 4 == 0 else .55))
            put(oh, t0 + 14 * step, .3, M["hat"] * .45)
            if M["shaker"]:
                for st in range(1, 16, 2):
                    put(hh, t0 + st * step, -.3, M["hat"] * .3)
        # melodi (lead) dengan gema
        if b >= 1:
            sc = [0, 2, 4, 7, 9, 12]  # pentatonik besar relatif akar
            for k in range(8):
                if (b + k) % 3 == 2 and rng.random() < .6:
                    continue
                idx = (motif[k] + (b // 2) % 2 * (1 if k % 4 == 3 else 0)) % len(ch)
                mnote = ch[idx] + 24 + (12 if k in (3, 7) and rng.random() < .3 else 0)
                put(tone(hz(mnote), 1.0, "lead"), t0 + k * 2 * step, .45 * np.sin(k + b), M["lead"] * .32)
    # gema ringan pada seluruh campuran
    d = int(beat * .75 * SR)
    for ch_ in (L, R):
        e = ch_.copy()
        ch_[d:] += e[:-d] * .28
        ch_[2 * d:] += e[:-d * 2] * .12
    env = np.minimum(1, np.arange(n) / SR / 1.5) * np.minimum(1, (seconds - np.arange(n) / SR) / 2.5)
    L *= env; R *= env
    k = 5
    L = np.pad((np.cumsum(np.insert(L, 0, 0))[k:] - np.cumsum(np.insert(L, 0, 0))[:-k]) / k, (0, k))[:n]  # lembutkan puncak tajam
    R = np.pad((np.cumsum(np.insert(R, 0, 0))[k:] - np.cumsum(np.insert(R, 0, 0))[:-k]) / k, (0, k))[:n]
    pk = max(abs(L).max(), abs(R).max()); L /= pk; R /= pk
    _write(out, L * .85, R * .85)
    return out


def _ff():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def _lufs(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r)[-1])


def has_music(path):
    """Semak sama ada video sudah ada muzik latar (jeda suara tak senyap). True / False / None (tak pasti)."""
    ff = _ff()
    r = subprocess.run([ff, "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True, timeout=300)
    a = np.frombuffer(r.stdout, np.float32)
    if len(a) < 16000 * 3:
        return None
    fr = 800; n = len(a) // fr
    db = 20 * np.log10(np.sqrt((a[:n * fr].reshape(n, fr) ** 2).mean(1) + 1e-12))
    rel = np.percentile(db, 6) - np.percentile(db, 90)
    if rel > -30:
        return True
    if rel < -38:
        return False
    return None


def has_audio(path):
    r = subprocess.run([_ff(), "-i", path], capture_output=True, text=True, timeout=60).stderr
    return "Audio:" in r


def add_music(video, mood, seed, out, music_lufs=-27.0, force=False):
    """Campur muzik di bawah suara video; strim video disalin (tiada kehilangan kualiti). Pulangkan (laluan, mesej).
    Tidak menambah jika video sudah ada muzik / tak pasti (kecuali force)."""
    ff = _ff()
    if not has_audio(video):
        info = "video tiada audio: muzik sahaja"
        vo = False
    else:
        vo = True
        if not force:
            hm = has_music(video)
            if hm is not False:
                return None, ("video sudah ada muzik" if hm else "tak pasti ada muzik atau tidak")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", subprocess.run([ff, "-i", video], capture_output=True, text=True).stderr)
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    tmp = out + ".tmp"
    os.makedirs(tmp, exist_ok=True)
    bgm = os.path.join(tmp, "bgm.wav")
    make_music(mood, dur + 3, bgm, seed)
    CH = "highpass=f=150,equalizer=f=2500:t=q:w=1:g=4"
    SC = "sidechaincompress=threshold=0.03:ratio=3:attack=20:release=500"
    run = lambda a: subprocess.run([ff, "-v", "error", "-y"] + a, check=True, timeout=600)
    if vo:
        base = os.path.join(tmp, "voice.wav")
        run(["-i", video, "-vn", "-ac", "2", "-ar", "44100", base])
        vb = _lufs([ff, "-nostats", "-i", base, "-af", "ebur128", "-f", "null", "-"])
        vg = max(-12.0, min(12.0, -16 - vb))

        def mo(g):
            p = os.path.join(tmp, "mo.wav")
            run(["-i", base, "-i", bgm, "-filter_complex", f"[0:a]volume={vg}dB,asplit=2[v][vk];[v]anullsink;[1:a]{CH},volume={g}dB[m];[m][vk]{SC}[mc]", "-map", "[mc]", "-t", "40", p])
            return _lufs([ff, "-nostats", "-i", p, "-af", "ebur128", "-f", "null", "-"])
        g = music_lufs - mo(0)
        m1 = mo(g)
        fc = f"[0:a]volume={vg}dB,asplit=2[v][vk];[1:a]{CH},volume={g}dB[m];[m][vk]{SC}[mc];[v][mc]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.89[o]"
        run(["-i", base, "-i", bgm, "-filter_complex", fc, "-map", "[o]", "-ac", "2", "-ar", "44100", os.path.join(tmp, "mix.wav")])
        info = f"suara {vb:.1f}->-16 LUFS, muzik {m1:.1f} LUFS ({mood})"
    else:
        run(["-i", bgm, "-af", "volume=-12dB", os.path.join(tmp, "mix.wav")])
    run(["-i", video, "-i", os.path.join(tmp, "mix.wav"), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out])
    tot = _lufs([ff, "-nostats", "-i", out, "-af", "ebur128", "-f", "null", "-"])
    return out, f"{info}, jumlah {tot:.1f} LUFS"
