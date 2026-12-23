"""Posting teks sahaja ke Threads dan Facebook Page, setiap hari 9:09 pagi (mula 24/12).
100 ayat Shukri (data/teks_ayat.json), ikut turutan; selepas nombor 100 mula semula.  Tiada AI, tiada kos.
Mod: live = siar;  test = hantar ayat seterusnya ke chat Shukri sahaja.
"""
import datetime, json, os, sys
import carousel as C

C.SF = "data/teks_state.json"
AYAT = "data/teks_ayat.json"
MULA = "2026-12-24"
JAM = datetime.time(9, 9)
NAMA = ("Facebook", "Threads")


def main(mode):
    t = C.now(); today = t.date().isoformat()
    ayat = json.load(open(AYAT, encoding="utf-8"))
    st = C.load_state()
    if mode != "live":
        n = st.get("n", 0)
        C.tg("sendMessage", text=f"UJIAN posting teks (anda sahaja yang nampak). Ayat nombor {n % len(ayat) + 1}:\n\n{ayat[n % len(ayat)]}")
        return
    if today < MULA or not 0 <= (t - t.replace(hour=JAM.hour, minute=JAM.minute, second=0, microsecond=0)).total_seconds() <= 3 * 3600:
        print("di luar waktu"); return

    # pilih ayat hari ini sekali sahaja, dan kira cubaan
    def mula(s):
        h = s.get("hari", {})
        if h.get("tarikh") != today:
            h = {"tarikh": today, "nombor": s.get("n", 0), "siap": [], "cuba": 0}
            s["n"] = h["nombor"] + 1
        h["cuba"] += 1
        s["hari"] = h
    if st.get("hari", {}).get("tarikh") == today and (set(NAMA) <= set(st["hari"]["siap"]) or st["hari"]["cuba"] >= 3):
        print("sudah selesai hari ini"); return
    if not C.save_state(mula):
        C.tg("sendMessage", text="Posting teks: tak dapat simpan keadaan, tidak disiar."); return
    h = C.load_state()["hari"]
    teks = ayat[h["nombor"] % len(ayat)]
    print("ayat nombor", h["nombor"] % len(ayat) + 1, "cubaan", h["cuba"])

    import fb, threads
    siar = {"Facebook": lambda: fb.post(teks), "Threads": lambda: threads.post(json.load(open("data/state.json")), teks)}
    gagal = []
    for nama in NAMA:
        if nama in h["siap"]:
            continue
        try:
            siar[nama]()
            C.save_state(lambda s: s["hari"]["siap"].append(nama))
        except Exception as e:
            print(nama, "gagal:", str(e)[:200], flush=True); gagal.append(f"{nama} ({str(e)[:120]})")
    C.lapor_siar("POSTING TEKS", C.load_state()["hari"]["siap"], gagal)


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else "live")
    except Exception as e:
        C.tg("sendMessage", text=f"Posting teks: ralat, tidak disiar: {str(e)[:200]}"); raise
