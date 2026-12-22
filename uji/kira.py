import os, sys, json
sys.path.insert(0, os.getcwd())
import overlay_auto as OA
OA.prep_pool()
P = json.load(open("out/pool.json")); exa = set(json.load(open("data/exclude.json"))); apr = set(json.load(open("data/approved.json")))
P = [x for x in P if x["aid"] not in exa]
clip = {x["aid"] for x in P if x["kind"] == "v" and any(s["b"] - s["a"] >= 3.5 and s["shu"] >= 0.6 for s in x["segs"])}
pic = {x["aid"] for x in P if x["kind"] == "p" and x["ok"] and x["shu"]}
free = {x["aid"] for x in P if x["kind"] == "p" and x["ok"] and x["nf"] == 0} | {x["aid"] for x in P if x["kind"] == "v" and x["nfaces"] == 0 and any(s["b"] - s["a"] >= 3.5 for s in x["segs"])}
print("KIRA muka lulus", len((clip | pic) & apr), "muka belum disemak", len((clip | pic) - apr), "(klip", len(clip - apr), "gambar", len(pic - apr), ") tanpa muka", len(free))
