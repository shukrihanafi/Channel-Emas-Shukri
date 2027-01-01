"""Muzik latar ASLI (dijana sendiri, bebas hak cipta) untuk video ulangan TikTok.
Rentak (dram), bass, kord, melodi dan gema, 4 mood. Dicampur di bawah suara dengan sidechain, kelantangan diukur dan dilaras.
Peraturan kelantangan ikut skill muzik-latar-shukri: suara -16 LUFS, muzik -35 LUFS (9 Dis 2026: diturunkan dari -31, Shukri kata terlalu kuat) selepas sidechain."""
import os, re, subprocess, wave, zlib
import numpy as np

SR = 44100
# Muzik motivasi / semangat: piano, string hangat, bass, dram kemas, melodi panjang, reverb.
# prog = senarai (akar MIDI, minor?) setiap kord; semua set dalam kunci major/minor yang menaikkan semangat.
MOODS = {
    "ceria": dict(bpm=112, progs=[[(48, 0), (55, 0), (57, 1), (53, 0)], [(50, 0), (57, 0), (59, 1), (55, 0)], [(55, 0), (50, 0), (52, 1), (48, 0)]],
                  kick="four", clap=1.0, hat=.8, shaker=1, pad=.55, piano=.9, lead=.8, bass=.9, arp="up"),
    "tenang": dict(bpm=70, progs=[[(48, 0), (57, 1), (53, 0), (55, 0)], [(50, 0), (59, 1), (55, 0), (57, 0)], [(53, 0), (48, 0), (50, 1), (55, 0)]],
                   kick="half", clap=.55, hat=.45, shaker=0, pad=.7, piano=1.0, lead=.6, bass=.7, arp="slow"),
    "tegas": dict(bpm=104, progs=[[(57, 1), (53, 0), (48, 0), (55, 0)], [(52, 1), (48, 0), (55, 0), (50, 0)], [(50, 1), (46, 0), (53, 0), (48, 0)]],
                  kick="drive", clap=1.1, hat=.7, shaker=0, pad=.5, piano=.7, lead=.75, bass=1.0, arp="up"),
    "mewah": dict(bpm=82, progs=[[(50, 0), (57, 0), (59, 1), (55, 0)], [(48, 0), (55, 0), (53, 0), (57, 1)], [(53, 0), (50, 1), (55, 0), (48, 0)]],
                  kick="half", clap=.45, hat=.4, shaker=0, pad=.95, piano=.8, lead=.7, bass=.65, arp="slow"),
    # khas video overlay PAGI (Shukri 1/1/2027: mesti lain daripada malam): string penuh, melodi lantang, rentak pop
    "segar": dict(bpm=100, progs=[[(53, 0), (55, 0), (52, 1), (57, 1)], [(48, 0), (52, 1), (53, 0), (55, 0)], [(55, 0), (57, 1), (53, 0), (48, 0)]],
                  kick="half", clap=.95, hat=.85, shaker=1, pad=.95, piano=.65, lead=1.0, bass=.85, arp="slow"),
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


def _lp(x, fc, order=4):
    """Penapis lulus-rendah (domain frekuensi): buang bunyi tajam supaya bunyi hangat, bukan 'plink'."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(X / (1 + (f / fc) ** order), len(x))


def _hp(x, fc):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(X * (1 - 1 / (1 + (f / fc) ** 4)), len(x))


def _reverb(x, rng, decay=.55, length=1.6, wet=.3):
    """Reverb ringkas: konvolusi dengan hingar yang mereput (ruang kecil-sederhana)."""
    m = int(SR * length)
    t = np.arange(m) / SR
    ir = rng.standard_normal(m) * np.exp(-t / decay)
    ir = _lp(ir, 5500, 2) * np.minimum(1, t / .012)
    ir /= np.sqrt((ir ** 2).sum()) + 1e-9
    n = len(x) + m
    sz = 1 << (n - 1).bit_length()
    y = np.fft.irfft(np.fft.rfft(x, sz) * np.fft.rfft(ir, sz), sz)[:len(x)]
    return x * (1 - wet * .5) + y * wet * 1.3


def _make_pagi(gaya, seconds, out, seed=0):
    """Muzik khas video overlay PAGI (Shukri 2/1/2027: rancak, jelas lain daripada malam): alat dan rentak sendiri.
    disko = brass, bass oktaf funky, petikan off-beat, conga. joget = rentak joget laju, akordion, gendang."""
    rng = np.random.default_rng(seed * 7919 + zlib.crc32(gaya.encode()))
    n = int(SR * (seconds + 2))
    L, R = np.zeros(n), np.zeros(n)
    beat = 60 / (124 if gaya == "disko" else 132); bar = 4 * beat
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)

    def put(s, at, g=1.0, pan=0.0):
        a = int(at * SR)
        if a < n:
            e = min(n, a + len(s))
            L[a:e] += s[:e - a] * g * (1 - pan); R[a:e] += s[:e - a] * g * (1 + pan)

    def env(m, dur, att=.008, rel=.04):
        x = np.arange(m) / SR
        return np.minimum(1, x / att) * np.minimum(1, np.maximum(0, (dur - x) / rel))

    def gergaji(f, dur, dets, harm=14):
        m = int(SR * dur); x = np.arange(m) / SR; s = np.zeros(m)
        for d in dets:
            ff = f * 2 ** (d / 1200)
            for k in range(1, harm):
                if ff * k < 10000:
                    s += np.sin(2 * np.pi * ff * k * x) / k
        return s / len(dets)

    def brass(f, dur):
        s = gergaji(f, dur, (-8, 0, 8))
        x = np.arange(len(s)) / SR
        return _lp(s, 3800) * env(len(s), dur, .025, .06) * (1 + .3 * np.exp(-x * 9))

    def akordion(f, dur):
        s = gergaji(f, dur, (-14, 0, 13), 11)
        x = np.arange(len(s)) / SR
        return _lp(s, 3200) * env(len(s), dur, .02, .05) * (1 + .12 * np.sin(2 * np.pi * 6 * x))

    def petik(f):
        s = gergaji(f, .11, (0, 6), 18)
        x = np.arange(len(s)) / SR
        return _hp(s, 500) * np.exp(-x * 32) * env(len(s), .11, .002, .02)

    def bass(f, dur):
        m = int(SR * dur); x = np.arange(m) / SR
        s = np.tanh(2.2 * (np.sin(2 * np.pi * f * x) + .5 * np.sin(4 * np.pi * f * x) + .25 * np.sin(6 * np.pi * f * x)))
        return s * env(m, dur, .004, .03) * (.6 + .4 * np.exp(-x * 7))

    def gendang(f, decay, slap=0.0):
        x = np.arange(int(SR * .3)) / SR
        s = np.sin(2 * np.pi * np.cumsum(f * (1 + .35 * np.exp(-40 * x))) / SR) * np.exp(-x * decay)
        if slap:
            s += _hp(rng.standard_normal(len(x)), 1800) * np.exp(-x * 45) * slap
        return s

    def desis(d, cepat, fc=6000):
        x = np.arange(int(SR * d)) / SR
        return _hp(rng.standard_normal(len(x)), fc) * np.exp(-x * cepat)

    x = np.arange(int(SR * .3)) / SR
    kick = np.sin(2 * np.pi * np.cumsum(50 + 130 * np.exp(-38 * x)) / SR) * np.exp(-9 * x)
    prog = [[(57, 1), (50, 1), (55, 0), (48, 0)], [(50, 1), (55, 0), (48, 0), (57, 1)], [(52, 1), (57, 1), (50, 1), (55, 0)]][seed % 3]
    for b in range(int(seconds / bar) + 2):
        r, minor = prog[b % 4]; t0 = b * bar
        chord = [r + 12, r + 12 + (3 if minor else 4), r + 19]
        if gaya == "disko":
            for i in range(4):
                put(kick, t0 + i * beat, .9)
                put(desis(.16, 22), t0 + (i + .5) * beat, .22, .2)              # hi-hat terbuka off-beat
                put(bass(hz(r - 12), beat * .42), t0 + i * beat, .42)
                put(bass(hz(r), beat * .36), t0 + (i + .5) * beat, .36)          # lompat oktaf
                for nt in chord:
                    put(petik(hz(nt + 12)), t0 + (i + .5) * beat, .17, -.35)
            for i in (1, 3):
                put(desis(.18, 24, 1200), t0 + i * beat, .38)
            for st, f in ((3, 330), (6, 250), (11, 330), (14, 250), (15, 250)):
                put(gendang(f, 18, .15), t0 + st * beat / 4, .30, .45)
            for st, ln in ((0, .5), (.75, .25), (1.5, .6)) if b % 2 == 0 else ((2, .25), (2.5, .25), (3, .25), (3.5, .45)):
                for nt in chord:
                    put(brass(hz(nt + 12), beat * ln), t0 + st * beat, .22, .15)
        else:  # joget: rentak 3 lawan 2 (triplet), gendang "dum tak", gong kecil, akordion berlari
            t3 = beat / 3
            for i in range(4):
                put(kick, t0 + i * beat, .55 if i % 2 else .85)
                put(gendang(105, 14), t0 + i * beat, .55 if i % 2 == 0 else .2, -.2)       # dum
                put(gendang(420, 30, .5), t0 + i * beat + 2 * t3, .42, .3)                 # tak
                if i in (1, 3):
                    put(gendang(420, 30, .6), t0 + i * beat + t3, .30, .3)
                for k in range(3):
                    put(desis(.06, 60), t0 + i * beat + k * t3, .16 if k == 0 else .09, .4)
                put(bass(hz(r - 12 if i % 2 == 0 else r - 5), beat * .6), t0 + i * beat, .42)
                for nt in chord:
                    put(petik(hz(nt + 12)), t0 + i * beat + 2 * t3, .16, -.35)
            nada = [chord[0], chord[1], chord[2], chord[0] + 12]
            corak = [[0, 1, 2, 3, 2, 1, 2, 2, 3, 2, 1, 0], [3, 2, 1, 2, 2, 3, 2, 1, 0, 1, 1, 2]][(b + seed) % 2]
            for k, p in enumerate(corak):
                if k % 6 != 5:
                    put(akordion(hz(nada[p] + 12), t3 * (1.9 if k % 6 == 4 else .95)), t0 + k * t3, .30, .1)
    t = np.arange(n) / SR
    e = np.minimum(1, t / .15) * np.minimum(1, np.maximum(0, (seconds + .8 - t) / 1.6))
    L, R = L * e, R * e
    pk = np.percentile(np.abs(np.concatenate([L, R])), 99.5) + 1e-9
    L, R = np.tanh(L / pk * .9), np.tanh(R / pk * .9)
    pk = max(abs(L).max(), abs(R).max()) + 1e-9
    _write(out, L / pk * .88, R / pk * .88)
    return out


def make_music(mood, seconds, out, seed=0, bpm=None, punch=False):
    """Jana muzik motivasi `seconds` saat ke fail wav stereo."""
    if mood in ("disko", "joget"):
        return _make_pagi(mood, seconds, out, seed)
    M = dict(MOODS[mood])
    if bpm:
        M["bpm"] = float(bpm)
    rng = np.random.default_rng(seed * 7919 + zlib.crc32(mood.encode()))
    n = int(SR * (seconds + 2)); T = seconds
    beat = 60 / M["bpm"]; step = beat / 4; bar = 4 * beat
    prog = M["progs"][seed % len(M["progs"])]
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    bus = {k: [np.zeros(n), np.zeros(n)] for k in ("piano", "pad", "lead", "bass", "drum")}

    def put(name, s, at, pan=0.0, g=1.0):
        a = int(at * SR)
        if a >= n:
            return
        e = min(n, a + len(s))
        bus[name][0][a:e] += s[:e - a] * g * (1 - pan) * .7071 * 1.4
        bus[name][1][a:e] += s[:e - a] * g * (1 + pan) * .7071 * 1.4

    def piano(f, dur):
        m = int(SR * max(dur, .3)); x = np.arange(m) / SR
        s = np.zeros(m)
        tau = 2.2 - min(1.3, max(0, (f - 130) / 700))
        for k in range(1, 9):
            fk = f * k * np.sqrt(1 + .0004 * k * k)
            if fk > 9000:
                break
            s += (1 / k ** .85) * np.sin(2 * np.pi * fk * x + rng.random() * .3) * np.exp(-x / (tau / (1 + .35 * (k - 1))))
        s *= np.minimum(1, x / .004) * np.minimum(1, np.maximum(0, (dur + .5 - x) / .4))
        th = rng.standard_normal(int(SR * .012)); th = th * np.exp(-np.arange(len(th)) / (SR * .003)) * .05
        s[:len(th)] += th
        return s

    def strings(f, dur, det):
        m = int(SR * dur); x = np.arange(m) / SR
        s = np.zeros(m)
        for d in det:
            ff = f * 2 ** (d / 1200)
            for k in range(1, 12):
                s += (1 / k ** 1.1) * np.sin(2 * np.pi * ff * k * x + k * d)
        s *= np.minimum(1, x / .55) * np.minimum(1, np.maximum(0, (dur - x) / .9)) * (1 + .06 * np.sin(2 * np.pi * 4.8 * x))
        return s

    def lead(f, dur):
        m = int(SR * dur); x = np.arange(m) / SR
        vib = 1 + .0045 * np.sin(2 * np.pi * 5.4 * x) * np.minimum(1, np.maximum(0, (x - .25) / .4))
        ph = 2 * np.pi * np.cumsum(f * vib) / SR
        s = sum((1 / k ** .95) * np.sin(k * ph + .2 * k) for k in range(1, 16))
        s += .5 * sum((1 / k ** .95) * np.sin(k * ph * 1.004) for k in range(1, 12))
        return s * np.minimum(1, x / .03) * np.minimum(1, np.maximum(0, (dur - x) / .25)) * (.75 + .25 * np.minimum(1, x / .5))

    def bassnote(f, dur):
        m = int(SR * dur); x = np.arange(m) / SR
        s = np.sin(2 * np.pi * f * x) + .4 * np.sin(2 * np.pi * 2 * f * x) + .15 * np.sin(2 * np.pi * 3 * f * x)
        s = np.tanh(1.6 * s)
        return s * np.minimum(1, x / .006) * np.minimum(1, np.maximum(0, (dur - x) / .06)) * (.75 + .25 * np.exp(-x / .5))

    def kick():
        x = np.arange(int(SR * .38)) / SR
        f = 46 + 110 * np.exp(-32 * x)
        s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-7.5 * x) * 1.15
        s[:int(SR * .004)] += rng.standard_normal(int(SR * .004)) * .15
        return s

    def clap():
        s = np.zeros(int(SR * .32)); x = np.arange(len(s)) / SR
        for off, g in ((0, 1), (.011, .8), (.022, .7)):
            nz = _hp(_lp(rng.standard_normal(len(s)), 4200, 2), 900) * np.exp(-(x - off).clip(0) * 38) * (x >= off) * g
            s += nz
        tail = _hp(_lp(rng.standard_normal(len(s)), 3000, 2), 700) * np.exp(-x * 11) * .35
        return (s + tail) * .8

    def hat(op=False):
        d = .25 if op else .07
        x = np.arange(int(SR * d)) / SR
        return _hp(rng.standard_normal(len(x)), 6500) * np.exp(-x * (16 if op else 70)) * .30

    KK, CL, HH, OH = kick(), clap(), hat(), hat(True)
    sc = [0, 2, 4, 5, 7, 9, 11]
    nbar = int(T / bar) + 2
    kicks = []
    # corak melodi (derajat nota kord, panjang dalam 1/16) berubah lembut setiap 2 bar
    for b in range(nbar):
        r, minor = prog[b % 4]
        t0 = b * bar
        tri = [r % 12 + 60, (r + (3 if minor else 4)) % 12 + 60, (r + 7) % 12 + 60]
        tri = sorted(tri)
        k0 = b + 2 if punch else b  # punch: dram, bass dan melodi penuh dari saat pertama
        intro = k0 < 1
        build = k0 < 2
        full = k0 >= 2
        # string pad: kord penuh + akar rendah
        for i, nt in enumerate(tri):
            for oc in (-12, 0):
                put("pad", strings(hz(nt + oc), bar + 1.4, (-9, 9)), t0, .5 * (i - 1) * (1 if oc else -1), M["pad"] * (.3 if oc else .8) * (0.55 if intro else 1))
        put("pad", strings(hz(r % 12 + 36), bar + 1.4, (-5, 5)), t0, 0, M["pad"] * .3)
        # piano arpeggio
        ext = [tri[0], tri[1], tri[2], tri[0] + 12]
        if M["arp"] == "up":
            pat = [0, 1, 2, 3, 2, 1, 2, 3]
            for k in range(8):
                put("piano", piano(hz(ext[pat[k]]), step * 3.4), t0 + k * 2 * step, .2 * np.sin(k), M["piano"] * (.9 if k % 2 == 0 else .6))
        else:
            pat = [0, 2, 3, 2]
            for k in range(4):
                put("piano", piano(hz(ext[pat[k]]), beat * 1.6), t0 + k * beat, .15 * np.sin(k), M["piano"])
            put("piano", piano(hz(tri[0] - 12), bar), t0, 0, M["piano"] * .55)
        if not intro:
            # bass
            root = r % 12 + 36
            if M["kick"] in ("four", "drive"):
                for st, off in ((0, 0), (3, 0), (6, 12), (8, 0), (11, 0), (14, 7)):
                    put("bass", bassnote(hz(root + off), step * 2.6), t0 + st * step, 0, M["bass"] * .85)
            else:
                for st, off in ((0, 0), (8, 0), (14, 7)):
                    put("bass", bassnote(hz(root + off), step * (7 if st == 0 else 5)), t0 + st * step, 0, M["bass"] * .8)
            # melodi (lead): nota panjang yang membina, sama ada naik atau turun mengikut bar
            if k0 >= 2:
                up = [tri[0] + 12, tri[1] + 12, tri[2] + 12, tri[0] + 24]
                shape = [[0, 1, 2, 1], [1, 2, 3, 2], [2, 1, 0, 1], [1, 2, 1, 3]][(b // 2 + seed) % 4]
                lens = [(0, 6), (6, 4), (10, 4), (14, 2)] if M["arp"] == "up" else [(0, 8), (8, 6), (14, 2)]
                for i, (st, ln) in enumerate(lens):
                    nt = up[shape[i % 4]]
                    put("lead", lead(hz(nt), step * ln + .15), t0 + st * step, .12 * (-1) ** i, M["lead"] * .55)
        if not build:
            pass
        # dram
        if k0 >= 1:
            kpat = {"four": [0, 4, 8, 12], "drive": [0, 3, 8, 10, 12], "half": [0, 8]}[M["kick"]]
            if k0 == 1:  # bar pembinaan: hanya hi-hat + snare roll ringan
                kpat = []
                for st in (8, 10, 12, 13, 14, 15):
                    put("drum", CL, t0 + st * step, .1, M["clap"] * (.25 + .05 * st / 4))
            for st in kpat:
                put("drum", KK, t0 + st * step, 0, .95)
                kicks.append(t0 + st * step)
            if k0 >= 2:
                for st in (4, 12):
                    put("drum", CL, t0 + st * step, .1, M["clap"] * .75)
                for st in range(0, 16, 2):
                    put("drum", HH, t0 + st * step + (step * .1 if st % 4 else 0), .3, M["hat"] * (1 if st % 4 == 0 else .55))
                put("drum", OH, t0 + 14 * step, .3, M["hat"] * .5)
                if M["shaker"]:
                    for st in range(1, 16, 2):
                        put("drum", HH, t0 + st * step, -.3, M["hat"] * .28)
    # pam sidechain: pad / bass menunduk sebentar bila kick berbunyi (rasa moden dan bernafas)
    duck = np.ones(n)
    for kt in kicks:
        a = int(kt * SR); m = int(SR * .3)
        if a < n:
            e = min(n, a + m)
            duck[a:e] = np.minimum(duck[a:e], 1 - .45 * np.exp(-np.arange(e - a) / (SR * .09)))
    out_ch = []
    for c in (0, 1):
        pad = _lp(bus["pad"][c], 3800) * duck
        pia = _lp(bus["piano"][c], 9000)
        led = _lp(bus["lead"][c], 5500)
        bas = _lp(bus["bass"][c], 700, 4) * duck
        drm = bus["drum"][c]
        mel = _reverb(pad * .9 + pia * .85 + led * .9, np.random.default_rng(seed + 5 + c), wet=.33)
        out_ch.append(mel * .8 + bas * .8 + drm * .95)
    L, R = out_ch
    t = np.arange(n) / SR
    env = np.minimum(1, t / .6) * np.minimum(1, np.maximum(0, (seconds + .8 - t) / 2.2))
    L = L * env; R = R * env
    pk = np.percentile(np.abs(np.concatenate([L, R])), 99.5) + 1e-9  # skala ikut puncak biasa, bukan puncak kick tunggal
    L = np.tanh(L / pk * .8); R = np.tanh(R / pk * .8)
    L, R = L[:int(SR * (seconds + 2))], R[:int(SR * (seconds + 2))]
    pk = max(abs(L).max(), abs(R).max()) + 1e-9
    _write(out, L / pk * .88, R / pk * .88)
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
    """Semak sama ada video sudah ada muzik latar. True = pasti ada muzik; False = pasti tiada; None = tak pasti.
    Muzik = bunyi RENDAH yang BERTERUSAN sepanjang jeda suara. Bunyi effect (whoosh, pop) hanyalah letupan pendek dengan senyap di antaranya,
    jadi tidak dikira muzik; bunyi bising / desir pun tidak dikira muzik."""
    ff = _ff()
    r = subprocess.run([ff, "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True, timeout=300)
    a = np.frombuffer(r.stdout, np.float32)
    if len(a) < 16000 * 3:
        return None
    fr = 800; n = len(a) // fr
    db = 20 * np.log10(np.sqrt((a[:n * fr].reshape(n, fr) ** 2).mean(1)) + 1e-9)
    sp = np.percentile(db, 90)
    rel = np.percentile(db, 6) - sp
    quiet = db < sp - 10
    if rel < -38:
        return False
    if rel > -30 and quiet.sum() >= 10:
        cont = float((db[quiet] > sp - 36).mean())  # peratus jeda yang ada lapisan bunyi berterusan
        sd = float(db[quiet].std())
        if cont >= .9 and sd <= 8:
            return True
    return None


def has_audio(path):
    r = subprocess.run([_ff(), "-i", path], capture_output=True, text=True, timeout=60).stderr
    return "Audio:" in r


def add_music(video, mood, seed, out, music_lufs=-35.0, force=False, uncertain_add=False):
    """Campur muzik di bawah suara video; strim video disalin (tiada kehilangan kualiti). Pulangkan (laluan, mesej).
    Semak dulu: sudah ada muzik = tidak ditambah. Tak pasti = tidak ditambah (kecuali uncertain_add). force = tambah tanpa semak."""
    ff = _ff()
    if not has_audio(video):
        return None, "video tiada audio"
    vo = True
    if not force:
        hm = has_music(video)
        if hm is True or (hm is None and not uncertain_add):
            return None, ("video sudah ada muzik" if hm else "tak pasti ada muzik atau tidak")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", subprocess.run([ff, "-i", video], capture_output=True, text=True).stderr)
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    tmp = out + ".tmp"
    os.makedirs(tmp, exist_ok=True)
    bgm = os.path.join(tmp, "bgm.wav")
    make_music(mood, dur + 3, bgm, seed)
    # beri ruang untuk suara: buang dentuman rendah, kurangkan 'lumpur' 250 Hz dan julat jelas suara (2 kHz); sidechain lebih kuat
    CH = "highpass=f=120,equalizer=f=250:t=q:w=1:g=-3,equalizer=f=2200:t=q:w=.8:g=-3"
    SC = "sidechaincompress=threshold=0.02:ratio=6:attack=10:release=400"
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
