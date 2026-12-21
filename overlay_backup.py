"""Sandaran: kalau jadual GitHub terlepas, relay (yang sentiasa hidup melalui cron-job.org) hidupkan video overlay harian.
Sentiasa keluar dengan selamat (tidak pernah menjejaskan relay)."""
import os, json, datetime, requests

MYT = datetime.timezone(datetime.timedelta(hours=8))


def decide(now, state, runs_today):
    """Pulang (hantar?, sebab)."""
    if not state.get("live"): return False, "belum dihidupkan"
    if state.get("last_date") == now.date().isoformat(): return False, "sudah disiar hari ini"
    if not (datetime.time(18, 45) <= now.time() <= datetime.time(20, 15)): return False, "di luar tetingkap"
    if runs_today: return False, "sudah ada larian hari ini"
    return True, "tiada larian hari ini"


def main():
    now = datetime.datetime.now(MYT); repo = os.environ.get("GITHUB_REPOSITORY", ""); tok = os.environ.get("GITHUB_TOKEN", "")
    st = json.load(open("data/overlay_state.json")) if os.path.exists("data/overlay_state.json") else {}
    if not (repo and tok): print("tiada repo/token"); return
    H = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    if not (datetime.time(18, 45) <= now.time() <= datetime.time(20, 15)) or not st.get("live"): print("sandaran: tidak perlu"); return
    r = requests.get(f"https://api.github.com/repos/{repo}/actions/workflows/overlay-harian.yml/runs?per_page=10", headers=H, timeout=20)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(datetime.timezone.utc)
    today = [x for x in r.json().get("workflow_runs", []) if datetime.datetime.fromisoformat(x["created_at"].replace("Z", "+00:00")) >= start]
    go, why = decide(now, st, today); print("sandaran:", go, why)
    if go:
        d = requests.post(f"https://api.github.com/repos/{repo}/actions/workflows/overlay-harian.yml/dispatches", headers=H, json={"ref": "main", "inputs": {"mode": "live"}}, timeout=20)
        print("dispatch", d.status_code)


if __name__ == "__main__":
    try: main()
    except Exception as e: print("sandaran ralat (diabaikan):", str(e)[:150])
