"""Terima video siri dari cabang outbox-siri/*: simpan di chat bot (senyap, untuk dapat file_id) dan daftar dalam data/siri.json.
TIADA apa disiar di sini; siri.py menyiar pada tarikh masing-masing."""
import kumpulan  # alert ralat -> kumpulan BOT SHUKRI
import datetime, json, os, subprocess, sys, time
import requests
import send_for_approval as sfa

HERE = os.path.dirname(os.path.abspath(__file__))
git = lambda *a: subprocess.run(["git", *a], cwd=HERE, capture_output=True, text=True)


def main(folder):
    token, chat = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
    items = json.load(open(os.path.join(folder, "job.json"), encoding="utf-8"))
    for it in items:
        video = os.path.join(folder, it.pop("video"))
        d = datetime.date.fromisoformat(it["date"])
        th = sfa._thumb(video)
        r = requests.post(f"https://api.telegram.org/bot{token}/sendVideo",
                          data={"chat_id": chat, "disable_notification": "true", "supports_streaming": "true",
                                "caption": f"📼 Simpanan siri: Episod {it['ep']}\nAkan disiar {d.day}/{d.month} jam 8:45 malam (FB, Threads, IG, TikTok, YouTube).",
                                **sfa._probe(video)},
                          files={"video": open(video, "rb"), **({"thumbnail": open(th, "rb")} if th else {})}, timeout=(60, 600))
        r.raise_for_status()
        it["file_id"] = r.json()["result"]["video"]["file_id"]
        print("disimpan episod", it["ep"])
    for _ in range(10):
        git("fetch", "-q", "origin", "main")
        git("reset", "-q", "--hard", "origin/main")
        p = os.path.join(HERE, "data", "siri.json")
        old = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else []
        eps = {x["ep"] for x in items}
        new = sorted([x for x in old if x["ep"] not in eps] + items, key=lambda x: x["date"])
        json.dump(new, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        git("add", "data/siri.json")
        git("-c", "user.name=channel-bot", "-c", "user.email=bot@users.noreply.github.com", "commit", "-q", "-m", "daftar siri video")
        if git("push", "-q", "origin", "HEAD:main").returncode == 0:
            return
        time.sleep(3)
    sys.exit("gagal simpan data/siri.json")


if __name__ == "__main__":
    main(sys.argv[1])
