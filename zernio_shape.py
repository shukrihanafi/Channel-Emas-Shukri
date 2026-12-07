"""Sementara: lihat bentuk jawapan Zernio untuk post yang sudah siar (baca sahaja)."""
import os, json, requests, zernio
os.makedirs("debug", exist_ok=True)
out = {}
for name, zid in (("132", "6b159c87cf055b53a7b6ae75"), ("136", "6b162f659a8a1a601721ff00"), ("142", "6b16477f9c7e06e284d344e7")):
    r = requests.get(f"{zernio.BASE}/posts/{zid}", headers=zernio._h(), timeout=30)
    try:
        out[name] = {"http": r.status_code, "body": r.json()}
    except Exception:
        out[name] = {"http": r.status_code, "body": r.text[:500]}
json.dump(out, open("debug/shape.json", "w"), ensure_ascii=False, indent=1, default=str)
