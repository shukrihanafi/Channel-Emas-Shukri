"""Sandaran: kalau jadual GitHub terlepas, relay (yang sentiasa hidup melalui cron-job.org) hidupkan video overlay harian.
Sentiasa keluar dengan selamat (tidak pernah menjejaskan relay)."""
import os, json, datetime, requests

MYT = datetime.timezone(datetime.timedelta(hours=8))


# slot: (tetingkap sandaran, jam mula kira larian slot itu)
SLOTS = {"pagi": (datetime.time(5, 45), datetime.time(9, 0), 4), "malam": (datetime.time(21, 0), datetime.time(23, 0), 20)}


def slot_now(now):
    for name, (a, b, _) in SLOTS.items():
        if a <= now.time() <= b: return name
    return None


def decide(now, state, runs_slot):
    """Pulang (hantar?, sebab)."""
    slot = slot_now(now)
    if not state.get("live"): return False, "belum dihidupkan"
    if not slot: return False, "di luar tetingkap"
    if state.get("done", {}).get(slot) == now.date().isoformat(): return False, "slot sudah disiar"
    gagal = [x for x in runs_slot if x.get("conclusion") in ("failure", "cancelled", "timed_out", "startup_failure")]
    if len(runs_slot) > len(gagal): return False, "sudah ada larian untuk slot ini"
    if len(gagal) >= 3: return False, "sudah gagal 3 kali"
    return True, "tiada larian untuk slot " + slot


def carousel():
    """Sandaran jadual carousel 12:09: hidupkan workflow jika belum berjalan hari ini."""
    now = datetime.datetime.now(MYT); repo = os.environ.get("GITHUB_REPOSITORY", ""); tok = os.environ.get("GITHUB_TOKEN", "")
    jam = {"2026-12-23": (19, 9)}.get(now.date().isoformat(), (12, 9))  # sama dengan KHAS dalam carousel.py
    sasar = now.replace(hour=jam[0], minute=jam[1], second=0, microsecond=0)
    if not (repo and tok and -5400 <= (now - sasar).total_seconds() <= 6660): return
    st = json.load(open("data/carousel_state.json")) if os.path.exists("data/carousel_state.json") else {}
    if st.get("done") == now.date().isoformat(): return
    H = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    url = f"https://api.github.com/repos/{repo}/actions/workflows/carousel.yml"
    start = (sasar - datetime.timedelta(hours=2)).astimezone(datetime.timezone.utc)
    runs = requests.get(url + "/runs?per_page=10", headers=H, timeout=20).json().get("workflow_runs", [])
    if any(datetime.datetime.fromisoformat(x["created_at"].replace("Z", "+00:00")) >= start for x in runs): return
    r = requests.post(url + "/dispatches", headers=H, json={"ref": "main", "inputs": {"mode": "live"}}, timeout=20); print("sandaran carousel:", r.status_code)


def mesej():
    """Sandaran jadual mesej bergambar 17:09: hidupkan workflow jika belum berjalan hari ini."""
    now = datetime.datetime.now(MYT); repo = os.environ.get("GITHUB_REPOSITORY", ""); tok = os.environ.get("GITHUB_TOKEN", "")
    jam = {"2026-12-23": (23, 30)}.get(now.date().isoformat(), (17, 9))  # sama dengan KHAS dalam mesej.py
    sasar = now.replace(hour=jam[0], minute=jam[1], second=0, microsecond=0)
    if not (repo and tok and -5400 <= (now - sasar).total_seconds() <= 6660): return
    st = json.load(open("data/mesej_state.json")) if os.path.exists("data/mesej_state.json") else {}
    if st.get("done") == now.date().isoformat(): return
    H = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    url = f"https://api.github.com/repos/{repo}/actions/workflows/mesej.yml"
    start = (sasar - datetime.timedelta(hours=2)).astimezone(datetime.timezone.utc)
    runs = requests.get(url + "/runs?per_page=10", headers=H, timeout=20).json().get("workflow_runs", [])
    if any(datetime.datetime.fromisoformat(x["created_at"].replace("Z", "+00:00")) >= start for x in runs): return
    r = requests.post(url + "/dispatches", headers=H, json={"ref": "main", "inputs": {"mode": "live"}}, timeout=20); print("sandaran mesej:", r.status_code)


def alert():
    """Hidupkan semakan komen baharu jika larian terakhir sudah 10 minit atau lebih."""
    repo = os.environ.get("GITHUB_REPOSITORY", ""); tok = os.environ.get("GITHUB_TOKEN", "")
    if not (repo and tok): return
    H = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    url = f"https://api.github.com/repos/{repo}/actions/workflows/alert.yml"
    runs = requests.get(url + "/runs?per_page=1", headers=H, timeout=20).json().get("workflow_runs", [])
    if runs:
        lalu = datetime.datetime.fromisoformat(runs[0]["created_at"].replace("Z", "+00:00"))
        if (datetime.datetime.now(datetime.timezone.utc) - lalu).total_seconds() < 570: return
    r = requests.post(url + "/dispatches", headers=H, json={"ref": "main"}, timeout=20); print("alert komen:", r.status_code)


def laporan():
    """Laporan sosmed Ahad & Rabu 20:17. Dicetuskan dari sini kerana jadual GitHub selalu lambat atau terlepas."""
    now = datetime.datetime.now(MYT); repo = os.environ.get("GITHUB_REPOSITORY", ""); tok = os.environ.get("GITHUB_TOKEN", "")
    sasar = now.replace(hour=20, minute=17, second=0, microsecond=0)
    if not (repo and tok) or now.weekday() not in (2, 6) or not 0 <= (now - sasar).total_seconds() <= 3 * 3600: return
    st = json.load(open("laporan_state.json")) if os.path.exists("laporan_state.json") else {}
    lalu = st.get("prev", {}).get("date")
    if lalu and datetime.datetime.fromisoformat(lalu) >= sasar: return
    H = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    url = f"https://api.github.com/repos/{repo}/actions/workflows/laporan-mingguan.yml"
    runs = [x for x in requests.get(url + "/runs?per_page=10", headers=H, timeout=20).json().get("workflow_runs", [])
            if datetime.datetime.fromisoformat(x["created_at"].replace("Z", "+00:00")) >= sasar]
    # jangan hantar dua kali: berhenti jika ada larian sedang jalan atau berjaya, atau sudah gagal 3 kali
    if any(x["status"] != "completed" or x["conclusion"] == "success" for x in runs) or len(runs) >= 3: return
    r = requests.post(url + "/dispatches", headers=H, json={"ref": "main", "inputs": {"mod": "ganti"}}, timeout=20); print("laporan sosmed:", r.status_code)


def teks():
    """Posting teks Threads + FB 9:09 pagi (mula 24/12). Cuba semula sehingga 3 kali jika belum siap."""
    now = datetime.datetime.now(MYT); repo = os.environ.get("GITHUB_REPOSITORY", ""); tok = os.environ.get("GITHUB_TOKEN", "")
    sasar = now.replace(hour=9, minute=9, second=0, microsecond=0)
    if not (repo and tok) or now.date().isoformat() < "2026-12-24" or not 0 <= (now - sasar).total_seconds() <= 3 * 3600 - 300: return
    st = json.load(open("data/teks_state.json")) if os.path.exists("data/teks_state.json") else {}
    h = st.get("hari", {})
    if h.get("tarikh") == now.date().isoformat() and (len(h.get("siap", [])) >= 2 or h.get("cuba", 0) >= 3): return
    H = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    url = f"https://api.github.com/repos/{repo}/actions/workflows/teks.yml"
    runs = [x for x in requests.get(url + "/runs?per_page=10", headers=H, timeout=20).json().get("workflow_runs", [])
            if datetime.datetime.fromisoformat(x["created_at"].replace("Z", "+00:00")) >= sasar]
    if any(x["status"] != "completed" for x in runs) or len(runs) >= 3: return
    if runs and (now - datetime.datetime.fromisoformat(runs[0]["created_at"].replace("Z", "+00:00"))).total_seconds() < 600: return
    r = requests.post(url + "/dispatches", headers=H, json={"ref": "main", "inputs": {"mode": "live"}}, timeout=20); print("posting teks:", r.status_code)


def skrip():
    """Pek skrip mingguan: Ahad selepas laporan 20:17 (tunggu 15 minit supaya data baharu)."""
    now = datetime.datetime.now(MYT); repo = os.environ.get("GITHUB_REPOSITORY", ""); tok = os.environ.get("GITHUB_TOKEN", "")
    sasar = now.replace(hour=20, minute=32, second=0, microsecond=0)
    if not (repo and tok) or now.weekday() != 6 or not 0 <= (now - sasar).total_seconds() <= 3 * 3600: return
    H = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    url = f"https://api.github.com/repos/{repo}/actions/workflows/skrip-minggu.yml"
    runs = [x for x in requests.get(url + "/runs?per_page=10", headers=H, timeout=20).json().get("workflow_runs", [])
            if datetime.datetime.fromisoformat(x["created_at"].replace("Z", "+00:00")) >= sasar]
    if any(x["status"] != "completed" or x["conclusion"] == "success" for x in runs) or len(runs) >= 2: return
    r = requests.post(url + "/dispatches", headers=H, json={"ref": "main", "inputs": {"mod": "sebenar"}}, timeout=20); print("pek skrip:", r.status_code)


def awal():
    """Pratonton video overlay pagi dihantar 11:45 malam sebelumnya (dicuba sehingga 4 pagi jika terlepas)."""
    now = datetime.datetime.now(MYT); repo = os.environ.get("GITHUB_REPOSITORY", ""); tok = os.environ.get("GITHUB_TOKEN", "")
    if now.time() >= datetime.time(23, 45): tarikh = (now + datetime.timedelta(days=1)).date().isoformat()
    elif now.time() < datetime.time(4, 0): tarikh = now.date().isoformat()
    else: return
    st = json.load(open("data/overlay_state.json")) if os.path.exists("data/overlay_state.json") else {}
    key = f"{tarikh}-pagi"
    if not (repo and tok and st.get("live")) or key in st.get("siap", {}): return
    H = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    url = f"https://api.github.com/repos/{repo}/actions/workflows/overlay-pratonton.yml"
    mula = datetime.datetime.fromisoformat(tarikh).replace(tzinfo=MYT) - datetime.timedelta(minutes=15)
    runs = [x for x in requests.get(url + "/runs?per_page=10", headers=H, timeout=20).json().get("workflow_runs", [])
            if datetime.datetime.fromisoformat(x["created_at"].replace("Z", "+00:00")) >= mula]
    if any(x["status"] != "completed" for x in runs) or len(runs) >= 3: return
    r = requests.post(url + "/dispatches", headers=H, json={"ref": "main", "inputs": {"kod": key}}, timeout=20); print("pratonton awal:", r.status_code)


def stok():
    """Semakan stok album (gambar/video baharu) 8:00 malam setiap hari. Cuba semula jika gagal (paling banyak 3 kali)."""
    now = datetime.datetime.now(MYT); repo = os.environ.get("GITHUB_REPOSITORY", ""); tok = os.environ.get("GITHUB_TOKEN", "")
    sasar = now.replace(hour=20, minute=0, second=0, microsecond=0)
    if not (repo and tok) or not 0 <= (now - sasar).total_seconds() <= 3 * 3600: return
    H = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    url = f"https://api.github.com/repos/{repo}/actions/workflows/overlay-analisis.yml"
    runs = [x for x in requests.get(url + "/runs?per_page=10", headers=H, timeout=20).json().get("workflow_runs", [])
            if datetime.datetime.fromisoformat(x["created_at"].replace("Z", "+00:00")) >= sasar]
    if any(x["status"] != "completed" or x.get("conclusion") == "success" for x in runs) or len(runs) >= 3: return
    r = requests.post(url + "/dispatches", headers=H, json={"ref": "main", "inputs": {"auto": "1"}}, timeout=20); print("semakan stok:", r.status_code)


def main():
    now = datetime.datetime.now(MYT); repo = os.environ.get("GITHUB_REPOSITORY", ""); tok = os.environ.get("GITHUB_TOKEN", "")
    st = json.load(open("data/overlay_state.json")) if os.path.exists("data/overlay_state.json") else {}
    if not (repo and tok): print("tiada repo/token"); return
    H = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    slot = slot_now(now)
    if not slot or not st.get("live") or st.get("done", {}).get(slot) == now.date().isoformat(): print("sandaran: tidak perlu"); return
    r = requests.get(f"https://api.github.com/repos/{repo}/actions/workflows/overlay-harian.yml/runs?per_page=10", headers=H, timeout=20)
    start = now.replace(hour=SLOTS[slot][2], minute=0, second=0, microsecond=0).astimezone(datetime.timezone.utc)
    runs = [x for x in r.json().get("workflow_runs", []) if datetime.datetime.fromisoformat(x["created_at"].replace("Z", "+00:00")) >= start]
    go, why = decide(now, st, runs); print("sandaran:", go, why)
    if go:
        d = requests.post(f"https://api.github.com/repos/{repo}/actions/workflows/overlay-harian.yml/dispatches", headers=H, json={"ref": "main", "inputs": {"mode": "live"}}, timeout=20)
        print("dispatch", d.status_code)


if __name__ == "__main__":
    try: main()
    except Exception as e: print("sandaran ralat (diabaikan):", str(e)[:150])
    try: carousel()
    except Exception as e: print("sandaran carousel ralat (diabaikan):", str(e)[:150])
    try: mesej()
    except Exception as e: print("sandaran mesej ralat (diabaikan):", str(e)[:150])
    try: laporan()
    except Exception as e: print("laporan ralat (diabaikan):", str(e)[:150])
    try: skrip()
    except Exception as e: print("pek skrip ralat (diabaikan):", str(e)[:150])
    try: awal()
    except Exception as e: print("pratonton awal ralat (diabaikan):", str(e)[:150])
    try: teks()
    except Exception as e: print("teks ralat (diabaikan):", str(e)[:150])
    try: alert()
    except Exception as e: print("alert ralat (diabaikan):", str(e)[:150])
    try: stok()
    except Exception as e: print("semakan stok ralat (diabaikan):", str(e)[:150])
