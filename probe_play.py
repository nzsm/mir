# -*- coding: utf-8 -*-
"""probe_play.py —— 播放链路体检
对能出片的采集站，取首条片的播放地址，实测返回什么：
m3u8正常 / 直链mp4 / 返回图片(提示页) / 404 / 空
输出 dist/play_probe.json
"""
import json, os, glob, re, urllib.request, urllib.parse, concurrent.futures as cf
from collections import Counter

ROOT = os.path.dirname(os.path.abspath(__file__)); DIST = os.path.join(ROOT, "dist")
UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 Chrome/100 Mobile Safari/537.36"}
def safe(u): return urllib.parse.quote(u, safe=":/?#[]@!$&'()*+,;=%")
def get(u, t=10):
    return urllib.request.urlopen(urllib.request.Request(safe(u), headers=UA), timeout=t)

def sites():
    ok = set()
    try:
        for r in json.load(open(os.path.join(DIST, "content_probe.json"), encoding="utf-8"))["rows"]:
            if r["kind"] == "http" and r["status"] == "ok": ok.add(r["api"])
    except Exception: pass
    out, seen = [], set()
    for f in glob.glob(os.path.join(DIST, "collect3", "*.json")):
        d = json.load(open(f, encoding="utf-8"))
        for s in d.get("sites", []):
            if s["api"] in ok and s["api"] not in seen:
                seen.add(s["api"]); out.append(s)
    return out

def first_play(site):
    api = site["api"].strip(); sep = "&" if "?" in api else "?"
    t = get(api + sep + "ac=class").read().decode("utf-8", "ignore")
    j = json.loads(t[t.find("{"):]) if "{" in t else {}
    cl = j.get("class") or []
    tid = cl[0].get("type_id", "") if cl else ""
    t2 = get(api + sep + "ac=videolist&t=%s&pg=1" % urllib.parse.quote(str(tid))).read().decode("utf-8", "ignore")
    j2 = json.loads(t2[t2.find("{"):]) if "{" in t2 else {}
    for x in (j2.get("list") or []):
        pu = x.get("vod_play_url") or ""
        for part in pu.split("#"):
            if "$" in part:
                return x.get("vod_name", ""), part.split("$")[-1], x.get("vod_id", "")
        if pu:
            return x.get("vod_name", ""), pu.split("#")[0], x.get("vod_id", "")
    return "", "", ""

def one(s):
    r = {"name": s.get("name"), "api": s["api"], "url": "", "status": "no-play"}
    try:
        nm, u, vid = first_play(s)
        if not u: return r
        r["url"] = u
        try:
            resp = get(u)
        except Exception as e:
            r["status"] = "dead:" + (str(getattr(e, "code", "")) or type(e).__name__); return r
        ct = (resp.headers.get("Content-Type") or "").lower()
        body = resp.read(4000)
        if "mpegurl" in ct or b"#EXTM3U" in body:
            r["status"] = "m3u8"
            def first_seg(url, body, depth=0):
                txt = body.decode("utf-8", "ignore")
                lines = [l.strip() for l in txt.splitlines() if l.strip() and not l.startswith("#")]
                if not lines: return None
                base = url.rsplit("/", 1)[0] + "/"
                u2 = lines[0] if lines[0].startswith("http") else base + lines[0]
                rb = get(u2)
                b2 = rb.read(6000)
                if u2.endswith(".m3u8") and depth < 1:
                    return first_seg(u2, b2, depth + 1), u2
                return (b2, rb.headers.get("Content-Type") or ""), u2
            try:
                got = first_seg(u, body)
                if not got: r["status"] = "m3u8-空"
                else:
                    (b2, ct2), u2 = got
                    if "image" in ct2.lower(): r["status"] = "image(提示页)"
                    elif len(b2) > 800: r["status"] = "m3u8+seg"
                    else: r["status"] = "m3u8+seg小"
                    r["seg"] = u2[:80]
            except Exception as e:
                r["status"] = "m3u8+segFail:" + (str(getattr(e, "code", "")) or type(e).__name__)
    except Exception as e:
        r["status"] = "err:" + type(e).__name__
    return r

def main():
    ss = sites(); print("待测", len(ss))
    res = []
    with cf.ThreadPoolExecutor(max_workers=25) as ex:
        for r in ex.map(one, ss): res.append(r)
    c = Counter(r["status"].split(":")[0] for r in res)
    print(dict(c))
    json.dump({"total": len(res), "stat": dict(c), "rows": res},
              open(os.path.join(DIST, "play_probe.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for st in ("image(提示页)", "m3u8+segFail", "dead"):
        n = [r for r in res if r["status"].startswith(st)]
        if n:
            print(f"\n{st} {len(n)} 个：")
            for r in n[:8]: print("  ", r["name"], r["url"][:70])

if __name__ == "__main__":
    main()
