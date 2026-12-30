# -*- coding: utf-8 -*-
"""pic_health.py —— 每个能出片的采集站，取首条片的图实测
输出 dist/pic_health.json：每站 名称/域名/图状态
"""
import json, os, glob, urllib.request, urllib.parse, concurrent.futures as cf
from collections import Counter

ROOT = os.path.dirname(os.path.abspath(__file__)); DIST = os.path.join(ROOT, "dist")
UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 Chrome/100 Mobile Safari/537.36"}
def safe(u): return urllib.parse.quote(u, safe=":/?#[]@!$&'()*+,;=%")
def get(u, t=8): return urllib.request.urlopen(urllib.request.Request(safe(u), headers=UA), timeout=t)

def sites():
    out, seen = [], set()
    for f in glob.glob(os.path.join(DIST, "collect3", "*.json")):
        d = json.load(open(f, encoding="utf-8"))
        for s in d.get("sites", []):
            if s["api"] in seen: continue
            seen.add(s["api"]); out.append(s)
    return out

def one(s):
    api = s["api"].strip(); sep = "&" if "?" in api else "?"
    r = {"name": s.get("name"), "api": api, "pic": "", "status": "no-list", "cnt": 0}
    try:
        t = get(api + sep + "ac=class").read().decode("utf-8", "ignore")
        j = json.loads(t[t.find("{"):]) if "{" in t else {}
        cl = j.get("class") or []
        tid = cl[0].get("type_id", "") if cl else ""
        t2 = get(api + sep + "ac=videolist&t=%s&pg=1" % urllib.parse.quote(str(tid))).read().decode("utf-8", "ignore")
        j2 = json.loads(t2[t2.find("{"):]) if "{" in t2 else {}
        lst = j2.get("list") or []
        if not lst: return r
        r["cnt"] = len(lst)
        ok = fail = 0
        for x in lst[:3]:
            p = (x.get("vod_pic") or "").strip()
            if not p: fail += 1; continue
            if not p.startswith("http"): p = "http:" + p if p.startswith("//") else urllib.parse.urljoin(api, p)
            r["pic"] = r["pic"] or p
            try:
                rr = get(p)
                ok += 1 if (rr.headers.get("Content-Type") or "").lower().startswith("image") else 0
            except Exception: fail += 1
        n = ok + fail
        r["status"] = "ok" if ok == n and n else ("partial" if ok else "pic-dead")
    except Exception as e:
        r["status"] = "dead:" + type(e).__name__
    return r

def main():
    ss = sites()
    print("待测站", len(ss))
    res = []
    with cf.ThreadPoolExecutor(max_workers=30) as ex:
        for r in ex.map(one, ss): res.append(r)
    c = Counter(r["status"] for r in res)
    print(dict(c))
    json.dump({"total": len(res), "stat": dict(c), "rows": res},
              open(os.path.join(DIST, "pic_health.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    bad = [r for r in res if r["status"] in ("pic-dead", "partial")]
    print("\n图片有问题的站", len(bad), "例：")
    for r in bad[:12]: print("  ", r["status"], r["name"], r["pic"][:70])

if __name__ == "__main__":
    main()
