"""Kiraan sahaja (log terbuka): tarikh item dimasukkan ke album, bagi semua item dan yang menunggu semakan."""
import collections, datetime, json
import overlay_auto as OA

MYT = datetime.timezone(datetime.timedelta(hours=8))
try:
    semak = {x["aid"] for x in json.load(open("data/stok_semak.json"))["item"].values()}
    items = OA.album_items()
    for nama, L in (("album", items), ("semakan", [i for i in items if i["id"] in semak])):
        c = collections.Counter(datetime.datetime.fromtimestamp(i["add"] / 1000, MYT).date().isoformat() if i.get("add") else "?" for i in L)
        print("TARIKH", nama, len(L), sorted(c.items())[-12:])
except Exception as e:
    print("gagal", type(e).__name__)
