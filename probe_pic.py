# -*- coding: utf-8 -*-
"""probe_pic.py —— 缩略图体检
从能出片单的采集站取 vod_pic，逐张实测：
空 / 相对路径 / 直连OK / 403防盗链 / 404 / 非图片 / 域名不通
输出 dist/pic_probe.json
"""
import json, os, glob, urllib.request, urllib.parse, concurrent.futures as cf
from collections import Counter

ROOT = os.path.dirname(os.path.abspath(__file__)); DIST = os.path.join(ROOT, "dist")
UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 Chrome/100 Mobile Safari/537.36"}

def get(u, t=8, headers=None):
    h = dict(UA); h.update(headers or {})
    return urllib.request.urlopen(urllib.request.Request(u, headers=h), timeout=t)

def safe(u): return urllib.parse.quote(u, safe=":/?#[]@!$&'()*+,;=%")

def collect_api():
    """能出片单的采集站"""
    ok = set()
    try:
        for r in json.load(open(os.path.join(DIST, "content_probe.json"), encoding="utf-8"))["rows"]:
            if r["kind"] == "http" and r["status"] == "ok": ok.add((r["key"], r["api"]))
    except Exception: pass
    out = []
    for f in glob.glob(os.path.join(DIST, "collect3", "*.json")) + glob.glob(os.path.join(DIST, "collect", "*.json")):
        d = json.load(open(f, encoding="utf-8"))
        for s in d.get("sites", []):
            if (s.get("key"), s.get("api")) in ok: out.append(s)
    return out

def pics_of(site):
    api = site["api"].strip(); sep = "&" if "?" in api else "?"
    try:
        raw = get(api + sep + "ac=class").read().decode("utf-8", "ignore")
        j = json.loads(raw[raw.find("{"):]) if "{" in raw else {}
        cls = j.get("class") or []
        tid = cls[0].get("type_id", "") if cls else ""
        r2 = get(api + sep + "ac=videolist&t=%s&pg=1" % urllib.parse.quote(str(tid))).read().decode("utf-8", "ignore")
        j2 = json.loads(r2[r2.find("{"):]) if "{" in r2 else {}
        return [(x.get("vod_name", "")[:10], (x.get("vod_pic") or "").strip()) for x in (j2.get("list") or [])][:6]
    except Exception:
        return []

def check(pic):
    if not pic: return "empty"
    if pic.startswith("//"): return "scheme-relative"
    if not pic.startswith("http"): return "relative"
    try:
        r = get(safe(pic), t=8)
        ct = (r.headers.get("Content-Type") or "").lower()
        return "ok" if ct.startswith("image") else "not-image:" + ct[:16]
    except Exception as e:
        code = getattr(e, "code", "")
        return ("http%d" % code) if code else "dead:" + type(e).__name__

def main():
    ss = collect_api()
    print("能出片的采集站", len(ss))
    items = []
    with cf.ThreadPoolExecutor(max_workers=16) as ex:
        for res in ex.map(pics_of, ss[:60]):
            items.extend(res)
    print("取样片数", len(items))
    stat = Counter()
    with cf.ThreadPoolExecutor(max_workers=30) as ex:
        for (nm, pic), st in zip(items, ex.map(lambda x: check(x[1]), items)):
            stat[st] += 1
            if st != "ok": print(f"  {st:20} {nm[:10]:12} {pic[:80]}")
    print("\n汇总:", dict(stat))
    json.dump(dict(stat), open(os.path.join(DIST, "pic_probe.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()
